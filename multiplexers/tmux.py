"""Native tmux ownership checks for standalone Forge skills."""

import os
import json
import secrets
import sys
import re
import subprocess
from pathlib import Path

PROC = Path("/proc")


def command(*args, env=None):
    return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL, env=env, timeout=10).strip()


def start_time(pid):
    return command('ps', '-o', 'lstart=', '-p', str(pid), env={**os.environ, 'LC_ALL': 'C', 'TZ': 'UTC0'})


def observe(socket, pane):
    if not os.path.isabs(socket) or not re.fullmatch(r'%[0-9]+', pane):
        raise ValueError('invalid tmux address')
    output = command('tmux', '-S', socket, '-f', '/dev/null', 'display-message', '-p', '-t', pane,
                     '-F', '#{pid}\t#{pane_id}\t#{pane_pid}\t#{pane_dead}')
    server, target, pid, dead = output.split('\t')
    if target != pane or dead != '0' or not server.isdecimal() or not pid.isdecimal():
        raise ValueError('invalid pane observation')
    server, pid = int(server), int(pid)
    if server <= 0 or pid <= 0:
        raise ValueError('invalid process identity')
    return {'socket': socket, 'server_pid': server, 'server_started': start_time(server),
            'pane_id': pane, 'pid': pid, 'started': start_time(pid)}


def server_sockets(pid):
    if sys.platform == 'linux':
        inodes = {entry.readlink().name[8:-1] for entry in (PROC / str(pid) / 'fd').iterdir()
                  if entry.is_symlink() and str(entry.readlink()).startswith('socket:[')}
        return [parts[7] for line in (PROC / 'net/unix').read_text().splitlines()
                if len(parts := line.split(None, 7)) == 8 and parts[6] in inodes and parts[7].startswith('/')]
    return [line[1:] for line in command('lsof', '-a', '-U', '-p', str(pid), '-Fn').splitlines()
            if line.startswith('n/')]


def detect(kind, reporter):
    if kind not in ('claude', 'codex', 'pi', 'omp'):
        return None
    hint = os.environ.get('TMUX', '').rsplit(',', 2)
    pane = os.environ.get('TMUX_PANE', '')
    if len(hint) == 3 and hint[1].isdecimal():
        try:
            row = observe(hint[0], pane)
            if row['server_pid'] == int(hint[1]) and owned(row, kind, reporter):
                return row
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError):
            pass
    try:
        table = {}
        for line in command('ps', '-A', '-o', 'pid=,ppid=').splitlines():
            pid, parent = map(int, line.split())
            table[pid] = parent
        current = int(reporter)
        seen, matches = set(), {}
        while current in table and current > 1 and current not in seen and len(seen) < 64:
            seen.add(current)
            try:
                for socket in server_sockets(current):
                    panes = command('tmux', '-S', socket, '-f', '/dev/null', 'list-panes', '-a', '-F', '#{pane_id}').splitlines()
                    for target in set(panes):
                        row = observe(socket, target)
                        if row['server_pid'] == current and owned(row, kind, reporter):
                            matches[json.dumps(row, sort_keys=True)] = row
            except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError):
                pass
            current = table[current]
        return next(iter(matches.values())) if len(matches) == 1 else None
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError):
        return None


def owned(row, kind, reporter=None):
    try:
        table = {}
        for line in command('ps', '-ww', '-A', '-o', 'pid=,ppid=,pgid=,tpgid=,command=').splitlines():
            pid, parent, group, foreground, process = line.split(None, 4)
            table[int(pid)] = (int(parent), int(group), int(foreground), process)
        root = row['pid']
        parent, group, foreground, process = table[root]
        words = process.split()
        program = os.path.basename(words[0])
        direct = program == kind or (re.fullmatch(r'node|bun|python[0-9.]*', program) and len(words) > 1 and os.path.basename(words[1]).split('.', 1)[0] == kind)
        current = int(reporter) if reporter is not None else root
        seen = set()
        while current != root and current in table and current not in seen:
            seen.add(current)
            current = table[current][0]
        members = []
        for pid, (_, pgid, tpgid, _) in table.items():
            ancestor, visited = pid, set()
            while ancestor != root and ancestor in table and ancestor not in visited:
                visited.add(ancestor)
                ancestor = table[ancestor][0]
            if ancestor == root and tpgid > 0 and pgid == foreground:
                members.append(pid)
        if direct and current == root and foreground > 0 and group == foreground and members == [root] and observe(row['socket'], row['pane_id']) == row:
            return True
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError):
        pass
    return False


def guarded(address, kind):
    row = json.loads(address)
    fields = {'socket', 'server_pid', 'server_started', 'pane_id', 'pid', 'started'}
    if not isinstance(row, dict) or set(row) != fields or kind not in ('claude', 'codex', 'pi', 'omp'):
        raise ValueError('invalid address')
    if observe(row['socket'], row['pane_id']) != row or not owned(row, kind):
        raise ValueError('ownership unavailable')
    target = row['pane_id']
    condition = (f"#{{&&:#{{==:#{{pid}},{row['server_pid']}}},"
                 f"#{{&&:#{{==:#{{pane_id}},{target}}},"
                 f"#{{&&:#{{==:#{{pane_pid}},{row['pid']}}},"
                 "#{==:#{synchronize-panes},0}}}}}")

    def run(action):
        return command('tmux', '-S', row['socket'], '-f', '/dev/null', 'if-shell', '-F', '-t', target,
                       condition, f'{action} ; display-message -p forge-sent', 'display-message -p forge-refused')

    if run(f'kill-pane -t {target}') != 'forge-sent':
        raise ValueError('close uncertain')



class LaunchUncertain(Exception):
    pass


def launch(socket, cwd, kind, model, brief):
    if kind not in ('claude', 'codex', 'pi', 'omp') or not os.path.isabs(socket) or not os.path.isabs(cwd):
        raise ValueError('invalid launch')
    name = 'forge-' + secrets.token_hex(12)
    args = [kind]
    if kind == 'codex':
        args.append('--dangerously-bypass-approvals-and-sandbox')
    if model:
        args.extend(['--model', model])
    args.extend(['--', brief])
    stage = 'native create'
    try:
        pane = command('tmux', '-S', socket, '-f', '/dev/null', 'new-session', '-d', '-s', name,
                       '-P', '-F', '#{pane_id}', '-c', cwd.replace('#', '##'), *args,
                       ';', 'set-option', '-pF', '-t', f'={name}:', '@forge-origin', '#{pid}/#{pane_id}/#{pane_pid}')
        stage = 'pane observation'
        row = observe(socket, pane)
        stage = 'origin read'
        origin = command('tmux', '-S', socket, '-f', '/dev/null', 'display-message', '-p', '-t', pane,
                         '-F', '#{session_name}\t#{pane_start_path}\t#{@forge-origin}')
        stage = 'origin mismatch: malformed'
        session, sep, rest = origin.partition('\t')
        checkout, sep2, native = rest.rpartition('\t')
        if not sep or not sep2:
            raise ValueError('launch outcome uncertain')
        stage = 'origin mismatch: session mismatch'
        if session != name:
            raise ValueError('launch outcome uncertain')
        stage = 'origin mismatch: checkout mismatch'
        if checkout != cwd:
            raise ValueError('launch outcome uncertain')
        stage = 'origin mismatch: native origin mismatch'
        if native != f"{row['server_pid']}/{pane}/{row['pid']}":
            raise ValueError('launch outcome uncertain')
        stage = 'direct owner unproved'
        if not owned(row, kind):
            raise ValueError('launch outcome uncertain')
        return row
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        raise LaunchUncertain(f"{name}; {stage}") from None

def main():
    try:
        if len(sys.argv) == 4 and sys.argv[1] == 'detect':
            row = detect(sys.argv[2], sys.argv[3])
            if row is None:
                raise ValueError('ownership unavailable')
            print(json.dumps(row, separators=(',', ':')))
        elif len(sys.argv) == 3 and sys.argv[1] == 'observe':
            row = json.loads(sys.argv[2])
            if observe(row['socket'], row['pane_id']) != row:
                raise ValueError('identity changed')
            print('live')
        elif len(sys.argv) == 7 and sys.argv[1] == 'launch':
            print(json.dumps(launch(*sys.argv[2:]), separators=(',', ':')))
        elif len(sys.argv) == 5 and sys.argv[1] == 'send':
            print('tmux: send is unsupported; work in-session', file=sys.stderr)
            return 1
        elif len(sys.argv) == 4 and sys.argv[1] == 'close':
            guarded(sys.argv[2], sys.argv[3])
        else:
            raise ValueError('invalid arguments')
    except LaunchUncertain as error:
        print(f"tmux: launch outcome uncertain; inspect session {error}", file=sys.stderr)
        return 1
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        print('tmux: operation refused or outcome uncertain', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
