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
KINDS = tmux.KINDS
FIELDS = ('server', 'instance_id', 'host_id', 'block_id', 'pid', 'started')
SHELLS = ('zsh', 'bash', 'sh', 'fish')  # as engine/muster/multiplexers/__init__.py
SESSION = re.compile(r'forge-(claude|codex|pi|omp)-[0-9a-f]{8}')
ERRORS = (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError, TypeError)


class LaunchUncertain(Exception):
    pass


class Restarted(ValueError):
    """The address's server and host answer, as a new server process."""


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


def server(endpoint=None, done=None):
    """Which server process answers; `done` is a `whoami` answer that was already read."""
    done = done or command(*(['-S', endpoint] if endpoint else []), 'whoami', '--json')
    data = answer(done, 'server identity')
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
    return row_of(identity, block, pid)


def row_of(identity, block, pid):
    return {**identity, 'block_id': block, 'pid': pid, 'started': start_time(pid)}


def observe(row):
    """The row while its block still holds that child, None when the block or the child is gone; else unknown."""
    if (not isinstance(row, dict) or set(row) != set(FIELDS) or type(row['pid']) is not int or row['pid'] <= 1
            or not all(isinstance(row[key], str) and row[key] for key in FIELDS if key != 'pid')):
        raise ValueError('rex: address')
    identity = server(row['server'])
    if identity != {key: row[key] for key in identity}:
        raise (Restarted if identity['host_id'] == row['host_id'] else ValueError)('rex: server changed')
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


processes = tmux.processes
within = tmux.within
program_is = tmux.program_is


def owned(row, kind, reporter=None):
    """The rule of tmux.py owned: the block's child is the agent, and it alone holds the terminal."""
    try:
        table = processes()
        root = row['pid']
        _, group, foreground, _ = table[root]
        direct = program_is(row, kind, table)
        reported = within(int(reporter) if reporter is not None else root, root, table)
        members = []
        for pid, (parent, pgid, _, words) in table.items():
            if kind == 'claude' and parent == root and os.path.basename(words.split()[0]) == 'caffeinate':
                continue  # Claude's own child, which keeps the Mac awake through a turn and reads no terminal input
            if pgid == foreground and within(pid, root, table):
                members.append(pid)
        others = [pid for pid in members if pid != root]
        own_server = (kind == 'codex' and len(others) == 1 and table[others[0]][0] == root
                      and tmux.OWN_SERVER.fullmatch(tmux.codex_endpoint(others[0]) or '') is not None)
        return bool(direct and reported and foreground > 0 and group == foreground and root in members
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
    row = confirmed(endpoint, block, kind, label, lambda row: owned(row, kind))
    try:
        if verify:
            verify()
    except ERRORS:
        raise LaunchUncertain(f'{label}; dispatcher changed') from None
    return row


def confirmed(endpoint, block, kind, label, proved):
    """The new block's row, once `proved` holds for it; else the launch is uncertain."""
    stage = 'server identity'
    try:
        identity = server(endpoint)
        end = time.monotonic() + (35 if kind == 'codex' else 5)  # codex-start.sh waits up to 30 s for its server
        while True:
            stage = 'block observation'
            try:
                row = block_row(identity, block)
                stage = 'direct owner unproved'
                if proved(row):
                    return row
            except ERRORS:
                pass  # the child may not be there yet
            if time.monotonic() >= end:
                raise ValueError('rex: launch')
            time.sleep(0.05)
    except ERRORS:
        raise LaunchUncertain(f'{label}; {stage}') from None


def start(cwd, kind, argv):
    """A new block whose own program is `argv`, the whole command line; its row. Not tied to a dispatcher."""
    argv = json.loads(argv)
    if (kind not in KINDS or not os.path.isabs(cwd) or not isinstance(argv, list) or not argv
            or not all(isinstance(word, str) and word for word in argv)):
        raise ValueError('rex: invalid launch')
    endpoint = server()['server']
    label = f'forge-{kind}-{secrets.token_hex(4)}'
    block = launch_argv(endpoint, cwd, argv, label)
    return confirmed(endpoint, block, kind, label,
                     lambda row: observe(row) == row and program_is(row, kind, processes()))


def agents():
    """Every terminal block of this host whose own program is an agent. A failed read raises: never a shorter list."""
    try:
        done = command('whoami', '--json')
    except FileNotFoundError:
        done = None
    if done is None or done.returncode == 4:
        return {'up': False, 'agents': []}
    identity = server(done=done)
    endpoint = identity['server']

    def read(stage, *args):
        """The answer, or None when its target is gone."""
        done = command('-S', endpoint, *args)
        return None if done.returncode == 3 else answer(done, stage)

    running = []
    for session in answer(command('-S', endpoint, 'ls', '--json', '--short=false'), 'session list')['sessions']:
        listed = read('block list', 'block', 'ls', '-s', session['session_id'], '--json', '--short=false')
        for block in (listed or {'blocks': []})['blocks']:
            # Another flavor of block has no process to ask about.
            if (not block.get('flavor', 'com.superlogical.terminal').startswith('com.superlogical.terminal')
                    or block.get('host_id', identity['host_id']) != identity['host_id']):
                continue
            data = read('block process', 'block', 'call', '-b', block['block_id'], 'process')
            if data is not None and not ended(data):
                running.append((block['block_id'], data['child']['pid'], data['child'].get('cwd') or ''))
    table = processes()
    found = []
    for block, pid, cwd in running:
        kinds = [kind for kind in KINDS if program_is({'pid': pid}, kind, table)]
        if len(kinds) != 1:
            continue
        data = read('program status', 'block', 'call', '-b', block, 'program_status')
        if data is None:
            continue
        state = next((record['state'] for record in data['records']
                      if within((record.get('owner') or {}).get('pid'), pid, table)), 'idle')  # no owner: nobody's
        try:
            row = row_of(identity, block, pid)
        except subprocess.CalledProcessError as error:
            if error.returncode != 1:  # 1: ps has no such process, so the program ended during the walk
                raise
            continue
        found.append({'address': 'rex:' + json.dumps(row, separators=(',', ':')), 'kind': kinds[0], 'cwd': cwd,
                      'status': state if state in ('working', 'blocked') else 'idle', 'pid': pid})
    if server(endpoint) != identity:  # a restarted server answers "gone" for every block of the old one
        raise ValueError('rex: server changed')
    return {'up': True, 'agents': found}


def focus(address, kind):
    """Bring the block to the front; 0 when Rex took it, else 1 with one line of why."""
    try:
        if not address.startswith('rex:') or kind not in KINDS:
            raise ValueError('rex: address')
        row = json.loads(address[len('rex:'):])
        if observe(row) != row or not program_is(row, kind, processes()):
            raise ValueError('rex: identity changed')
    except ERRORS:
        print('rex: identity changed', file=sys.stderr)
        return 1
    done = command('-S', row['server'], 'focus', row['block_id'])
    if done.returncode:
        print(' '.join(done.stderr.split()) or 'rex: focus refused', file=sys.stderr)
        return 1
    return 0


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


def restored_shell(pid, table):
    """An idle shell with no argument, alone or as the one child of macOS's `login`: what a restarted Rex server puts in
    a restored block, whose program it does not run again."""
    def children(parent):
        return [child for child, entry in table.items() if entry[0] == parent]

    if pid in table and os.path.basename(table[pid][3].split()[0]) == 'login' and len(children(pid)) == 1:
        (pid,) = children(pid)
    words = table[pid][3].split() if pid in table else []
    return len(words) == 1 and os.path.basename(words[0]).lstrip('-') in SHELLS and not children(pid)


def close_restored(row, kind):
    """After a restart of the Rex server: close the address's block. Rex keeps its id and its session. Only an idle
    shell in a forge session of this kind is closed; anything else there is a person's."""
    def ask(*args):
        return command('-S', row['server'], *args)

    done = ask('block', 'inspect', row['block_id'], '--json')
    if done.returncode == 3:
        return
    session = answer(done, 'block inspection')['session_id']
    (label,) = [each['label'] for each in answer(ask('ls', '--json', '--short=false'), 'session list')['sessions']
                if each['session_id'] == session]
    if not SESSION.fullmatch(label) or not label.startswith(f'forge-{kind}-'):
        raise ValueError('rex: close uncertain')
    data = answer(process(row['server'], row['block_id']), 'block process')
    if not ended(data) and not restored_shell(data['child']['pid'], processes()):
        raise ValueError('rex: close uncertain')
    ask('block', 'close', row['block_id'])
    if ask('block', 'inspect', row['block_id'], '--json').returncode != 3:
        raise ValueError('rex: close uncertain')


def guarded(row, kind):
    if kind not in KINDS:
        raise ValueError('rex: invalid kind')
    try:
        found = observe(row)
    except Restarted:
        close_restored(row, kind)
        return sweep(row['server'])
    if found is not None:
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
        elif action == 'list' and not args:
            print(json.dumps(agents(), separators=(',', ':')))
        elif action == 'launch' and len(args) == 3:
            print('rex:' + json.dumps(start(*args), separators=(',', ':')))
        elif action == 'focus' and len(args) == 2:
            return focus(*args)
        elif action == 'close' and len(args) == 2:
            guarded(json.loads(args[0]), args[1])
        elif action == 'send':
            print('rex: send is unsupported; work in-session', file=sys.stderr)
            return 1
        else:
            raise ValueError('rex: invalid arguments')
    except LaunchUncertain as error:
        print(f'rex: launch outcome uncertain; inspect session {error}', file=sys.stderr)
        return 2 if action == 'launch' else 1  # 2: the block may be running; the caller must not start another
    except ERRORS:
        print('rex: operation refused or outcome uncertain', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
