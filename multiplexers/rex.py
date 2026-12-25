"""Native Rex ownership checks for standalone Forge skills. No call here types into a terminal."""

import json
import os
import re
import secrets
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness
import tmux  # the process rules a pane and a block share: start time, descent, and a Codex with a server of its own

start_time = tmux.start_time
KINDS = ('claude', 'codex', 'pi', 'omp')
FIELDS = ('server', 'instance_id', 'host_id', 'block_id', 'pid', 'started')
SESSION = re.compile(r'forge-(claude|codex|pi|omp)-[0-9a-f]{8}')
ERRORS = (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError, TypeError)


class LaunchUncertain(Exception):
    pass


def command(*args, env=None, deadline=None):
    timeout = 10 if deadline is None else min(10, deadline - time.monotonic())
    if timeout <= 0:
        raise subprocess.TimeoutExpired(args, timeout)
    # Never start a server: each call asks the one that is already there.
    return subprocess.run(['rex', '--autostart=false', *args], capture_output=True, text=True, env=env, timeout=timeout)


def answer(done, stage):
    """The JSON a call printed, or a refusal that names only its stage."""
    try:
        if done.returncode == 0:
            return json.loads(done.stdout)
    except ValueError:
        pass
    raise ValueError(f'rex: {stage}')


def server(endpoint=None):
    data = answer(command(*(['-S', endpoint] if endpoint else []), 'whoami', '--json'), 'server identity')
    row = {'server': data['endpoint'], 'instance_id': data['instance_id'], 'host_id': data['host_id']}
    if not all(isinstance(value, str) and value for value in row.values()):
        raise ValueError('rex: server identity')
    return row


def process(endpoint, block):
    return command('-S', endpoint, 'block', 'call', '-b', block, 'process')


def ended(data):
    """The `process` answer of a block Rex still lists after its program ended."""
    return isinstance(data, dict) and 'child' not in data and bool(data.get('last_exit'))


def exited(row):
    """The row's block is still listed and its program has ended; observe checked the server first."""
    done = process(row['server'], row['block_id'])
    return done.returncode != 3 and ended(answer(done, 'block process'))


def block_row(identity, block):
    pid = answer(process(identity['server'], block), 'block process')['child']['pid']
    if type(pid) is not int or pid <= 1:
        raise ValueError('rex: block process')
    return {**identity, 'block_id': block, 'pid': pid, 'started': start_time(pid)}


def observe(row):
    """The row while its block still holds that child, None when the block or the child is gone; else unknown."""
    if (not isinstance(row, dict) or set(row) != set(FIELDS) or type(row['pid']) is not int or row['pid'] <= 1
            or not all(isinstance(row[key], str) and row[key] for key in FIELDS if key != 'pid')):
        raise ValueError('rex: address')
    identity = server(row['server'])
    if identity != {key: row[key] for key in identity}:
        raise ValueError('rex: server changed')
    done = command('-S', row['server'], 'block', 'inspect', row['block_id'], '--json')
    if done.returncode == 3:
        return None
    try:
        block = answer(done, 'block inspection')['block']
        if block['block_id'] != row['block_id'] or block['host_id'] != row['host_id']:
            raise ValueError('rex: block identity')
        done = process(row['server'], row['block_id'])
        if done.returncode == 3:
            return None
        data = answer(done, 'block process')
        if ended(data):
            return None
        pid = data['child']['pid']
    except (KeyError, TypeError):
        raise ValueError('rex: block answer') from None
    if pid != row['pid']:
        return None
    try:
        started = start_time(pid)
    except subprocess.CalledProcessError:
        raise ValueError('rex: process identity unavailable') from None  # the child ended between the two reads
    return dict(row) if started == row['started'] else None


def owned(row, kind, reporter=None):
    """The rule of tmux.py owned: the block's child is the agent, and it alone holds the terminal."""
    try:
        table = {}
        for line in tmux.command('ps', '-ww', '-A', '-o', 'pid=,ppid=,pgid=,tpgid=,command=').splitlines():
            pid, parent, group, foreground, words = line.split(None, 4)
            table[int(pid)] = (int(parent), int(group), int(foreground), words)
        root = row['pid']
        _, group, foreground, words = table[root]
        words = words.split()
        program = os.path.basename(words[0])
        direct = program == kind or (re.fullmatch(r'node|bun|python[0-9.]*', program) and len(words) > 1
                                     and os.path.basename(words[1]).split('.', 1)[0] == kind)
        current = int(reporter) if reporter is not None else root
        seen = set()
        while current != root and current in table and current not in seen:
            seen.add(current)
            current = table[current][0]
        members = []
        for pid, (parent, pgid, _, words) in table.items():
            if kind == 'claude' and parent == root and os.path.basename(words.split()[0]) == 'caffeinate':
                continue  # Claude's own child, which keeps the Mac awake through a turn and reads no terminal input
            ancestor, visited = pid, set()
            while ancestor != root and ancestor in table and ancestor not in visited:
                visited.add(ancestor)
                ancestor = table[ancestor][0]
            if ancestor == root and pgid == foreground:
                members.append(pid)
        others = [pid for pid in members if pid != root]
        own_server = (kind == 'codex' and len(others) == 1 and table[others[0]][0] == root
                      and tmux.OWN_SERVER.fullmatch(tmux.codex_endpoint(others[0]) or '') is not None)
        return bool(direct and current == root and foreground > 0 and group == foreground and root in members
                    and (not others or own_server) and observe(row) == row)
    except ERRORS:
        return False


def detect(kind, reporter):
    block = os.environ.get('REX_BLOCK', '')
    if kind not in KINDS or not block:
        return None
    try:
        row = block_row(server(), block)
    except ERRORS:
        return None
    return row if owned(row, kind, reporter) else None


def launch_argv(endpoint, cwd, argv, label):
    """A new session whose one terminal runs argv; its block id. With --shell=none the program would get the Rex
    server's PATH, so the caller's goes along. A block has REX_SERVER only when the server's own environment has it,
    so the address goes along too, or the worker would ask the default server."""
    try:
        data = answer(command('-S', endpoint, 'new', label, '--shell=none', '--env', 'PATH',
                              '--env', f'REX_SERVER={endpoint}', '-c', cwd, '--json', '--', *argv),
                      'native create')
        (block,) = data['initial_windows'][0]['block_ids']
        return block
    except ERRORS:
        raise LaunchUncertain(f'{label}; native create') from None


def launch(endpoint, cwd, kind, model, brief, *, mode=None, verify=None):
    if kind not in KINDS or not endpoint or not os.path.isabs(cwd) or mode not in (None, 'ask', 'auto', 'yolo'):
        raise ValueError('rex: invalid launch')
    args = [kind]
    if kind == 'codex':
        args.append('--dangerously-bypass-approvals-and-sandbox')
    if model:
        args.extend(['--model', model])
    args.extend(['--', brief])
    if kind == 'codex':
        args = ['sh', str(tmux.START), *args]  # an app-server of its own, in one block
    # Forge's hook denies a never-ask Claude's permission requests (#880). At `ask`, unset it, as tmux.py does.
    if kind == 'claude' and mode:
        args = ['env', *(['-u', 'FORGE_NEVER_ASK'] if mode == 'ask' else ['FORGE_NEVER_ASK=1']), *args]
    label = f'forge-{kind}-{secrets.token_hex(4)}'
    block = launch_argv(endpoint, cwd, args, label)
    stage = 'server identity'
    try:
        identity = server(endpoint)
        end = time.monotonic() + (35 if kind == 'codex' else 5)  # codex-start.sh waits up to 30 s for its server
        while True:
            stage = 'block observation'
            try:
                row = block_row(identity, block)
                stage = 'direct owner unproved'
                if owned(row, kind):
                    break
            except ERRORS:
                pass  # the child may not be there yet
            if time.monotonic() >= end:
                raise ValueError('rex: launch')
            time.sleep(0.05)
        stage = 'dispatcher changed'
        if verify:
            verify()
        return row
    except ERRORS:
        raise LaunchUncertain(f'{label}; {stage}') from None


def sweep(endpoint):
    """A session stays listed after its block is gone: end each forge session that has no block."""
    try:
        for session in answer(command('-S', endpoint, 'ls', '--json', '--short=false'), 'session list')['sessions']:
            if SESSION.fullmatch(session['label']):
                done = command('-S', endpoint, 'block', 'ls', '-s', session['session_id'], '--json', '--short=false')
                if answer(done, 'block list')['blocks'] == []:
                    command('-S', endpoint, 'kill', session['session_id'])
    except ERRORS:
        pass  # the block is closed; an empty session left behind does no harm


def guarded(row, kind):
    if kind not in KINDS:
        raise ValueError('rex: invalid kind')
    if observe(row) is not None:
        if not owned(row, kind):
            raise ValueError('rex: close uncertain')
        command('-S', row['server'], 'block', 'close', row['block_id'])
        if observe(row) is not None:  # absence is the proof, not the exit status of the close
            raise ValueError('rex: close uncertain')
    if exited(row):  # observe calls it absent; close it, or its session is never swept
        command('-S', row['server'], 'block', 'close', row['block_id'])
        if command('-S', row['server'], 'block', 'inspect', row['block_id'], '--json').returncode != 3:
            raise ValueError('rex: close uncertain')
    sweep(row['server'])


def verify_dispatcher(row, kind, address):
    if observe(row) != row or not owned(row, kind):
        raise ValueError('rex: ownership unavailable')
    if kind == 'codex':  # a Codex dispatcher's address is its own app-server, a child of its block's process
        pid = tmux.validate_codex_address(address)['server_pid']
    else:
        found = harness.validate(address)
        if found['kind'] != kind:
            raise ValueError('rex: return address unavailable')
        pid = found['pid']
    if not tmux.descends(pid, row['pid']):
        raise ValueError('rex: return address unavailable')


def main():
    options = {}
    # Counted from the command's own length, so a brief that is the text `--mode` stays a brief.
    if len(sys.argv) == 11 and sys.argv[1] == 'launch-worker' and sys.argv[-2] == '--mode':
        sys.argv, options = sys.argv[:-2], {'mode': sys.argv[-1]}
    action, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ('', [])
    try:
        if action == 'detect' and len(args) == 2:
            row = detect(*args)
            if row is None:
                raise ValueError('rex: ownership unavailable')
            print(json.dumps(row, separators=(',', ':')))
        elif action == 'observe' and len(args) == 1:
            row = json.loads(args[0])
            if observe(row) != row:
                raise ValueError('rex: identity changed')
            print('live')
        elif action == 'launch-worker' and len(args) == 7:
            dispatcher, kind, address, checkout, worker, model, brief = args
            dispatcher = json.loads(dispatcher)

            def verify():
                verify_dispatcher(dispatcher, kind, address)

            verify()
            row = launch(dispatcher['server'], checkout, worker, model, brief, verify=verify, **options)
            print(json.dumps(row, separators=(',', ':')))
        elif action == 'close' and len(args) == 2:
            guarded(json.loads(args[0]), args[1])
        elif action == 'send':
            print('rex: send is unsupported; work in-session', file=sys.stderr)
            return 1
        else:
            raise ValueError('rex: invalid arguments')
    except LaunchUncertain as error:
        print(f'rex: launch outcome uncertain; inspect session {error}', file=sys.stderr)
        return 1
    except ERRORS:
        print('rex: operation refused or outcome uncertain', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
