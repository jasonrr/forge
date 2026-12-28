"""Native tmux ownership checks for standalone Forge skills."""

import os
import ctypes
import struct
import json
import secrets
import shlex
import sys
import uuid
import re
import subprocess
import socket
import stat
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness

PROC = Path("/proc")
START = Path(__file__).with_name('codex-start.sh')  # a Codex with an app-server of its own, in one pane
# The two endpoints of a Codex server of its own: codex-start.sh's, and the engine's (relay.sockets(), engine plan).
OWN_SERVER = re.compile(r'unix:///tmp/(fcx\.[A-Za-z0-9]+/s|muster-[0-9]+-[0-9a-f]{8}/codex-[0-9a-f]{16}\.sock)')
KINDS = ('claude', 'codex', 'pi', 'omp')
PANES = '\t'.join(('#{socket_path}', '#{pid}', '#{pane_id}', '#{pane_pid}', '#{pane_dead}', '#{pane_current_path}'))
ERRORS = (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError, TypeError)


class Refused(Exception):
    """A refusal whose one line a person may read."""


def command(*args, env=None, deadline=None, errors=None):
    timeout = 10 if deadline is None else min(10, deadline - time.monotonic())
    if timeout <= 0:
        raise subprocess.TimeoutExpired(args, timeout)
    return subprocess.check_output(args, text=True, errors=errors, stderr=subprocess.DEVNULL, env=env, timeout=timeout).strip()


def start_time(pid, deadline=None):
    return command('ps', '-o', 'lstart=', '-p', str(pid), env={**os.environ, 'LC_ALL': 'C', 'TZ': 'UTC0'}, deadline=deadline)


def select_server(socket):
    if not isinstance(socket, str) or not os.path.isabs(socket):
        raise ValueError('invalid server')
    pids = command('tmux', '-N', '-S', socket, '-f', '/dev/null', 'list-panes', '-a', '-F', '#{pid}').splitlines()
    if not pids or any(not pid.isdecimal() or int(pid) <= 0 for pid in pids) or len(set(pids)) != 1:
        raise ValueError('invalid server')
    pid = int(pids[0])
    started = start_time(pid)
    if not started or start_time(pid) != started:
        raise ValueError('server changed')
    return {'socket': socket, 'server_pid': pid, 'server_started': started}


def observe(socket, pane, deadline=None):
    if not os.path.isabs(socket) or not re.fullmatch(r'%[0-9]+', pane):
        raise ValueError('invalid tmux address')
    output = command('tmux', '-u', '-S', socket, '-f', '/dev/null', 'display-message', '-p', '-t', pane,
                     '-F', '#{pid}\t#{pane_id}\t#{pane_pid}\t#{pane_dead}', deadline=deadline)
    server, target, pid, dead = output.split('\t')
    if target != pane or dead != '0' or not server.isdecimal() or not pid.isdecimal():
        raise ValueError('invalid pane observation')
    server, pid = int(server), int(pid)
    if server <= 0 or pid <= 0:
        raise ValueError('invalid process identity')
    return {'socket': socket, 'server_pid': server, 'server_started': start_time(server, deadline),
            'pane_id': pane, 'pid': pid, 'started': start_time(pid, deadline)}


def processes():
    """{pid: (parent, process group, the terminal's foreground group, command line)} of every process."""
    table = {}
    for line in command('ps', '-ww', '-A', '-o', 'pid=,ppid=,pgid=,tpgid=,command=',
                        errors='replace').split('\n'):  # any process may have non-UTF-8 arguments, or U+2028, where splitlines cuts
        pid, parent, group, foreground, words = line.split(None, 4)
        table[int(pid)] = (int(parent), int(group), int(foreground), words)
    return table


def within(pid, root, table):
    """pid is root or a descendant of it."""
    seen = set()
    while pid != root and pid in table and pid not in seen:
        seen.add(pid)
        pid = table[pid][0]
    return pid == root


def program_is(row, kind, table):
    """The pane's or block's own program runs `kind`. It says nothing about who else holds the terminal: `owned` does."""
    words = table[row['pid']][3].split() if row['pid'] in table else []
    if not words:
        return False
    program = os.path.basename(words[0])
    return bool(program == kind or (re.fullmatch(r'node|bun|[Pp]ython[0-9.]*', program) and len(words) > 1
                                    and os.path.basename(words[1]).split('.', 1)[0] == kind))


def panes():
    """The panes of the server that tmux itself picks, each once; None when no server runs. Never starts one (-N)."""
    end = secrets.token_hex(8)  # ends each row: a folder's name may hold a newline, but cannot hold this
    try:  # -u: with no UTF-8 locale (Home under launchd) tmux writes _ for each other letter of a path
        done = subprocess.run(['tmux', '-u', '-N', '-f', '/dev/null', 'list-panes', '-a', '-F', PANES + end],
                              capture_output=True, encoding='utf-8', errors='replace', timeout=10)
    except FileNotFoundError:
        return None
    if done.returncode:
        if re.search(r'no server running|No such file or directory|Connection refused', done.stderr):
            return None
        if 'no current target' in done.stderr:  # a server with no session (exit-empty off)
            return []
        raise ValueError('pane list')
    rows = {}
    for line in done.stdout.split(end + '\n'):
        if line:
            socket, server, pane, pid, dead, cwd = line.split('\t', 5)
            if dead == '0':
                rows[pane] = (socket, int(server), pane, int(pid), cwd)  # a window linked into two sessions lists twice
    return list(rows.values())


def agents():
    """Every live pane whose own program is an agent. A failed read raises: never a shorter list."""
    found = panes()
    if found is None:
        return {'up': False, 'agents': []}
    if not found:
        return {'up': True, 'agents': []}
    server = select_server(found[0][0])
    table = processes()
    listed = []
    for socket, _, pane, pid, cwd in found:
        kinds = [kind for kind in KINDS if program_is({'pid': pid}, kind, table)]
        if len(kinds) != 1:
            continue
        try:
            row = observe(socket, pane)
        except (subprocess.CalledProcessError, ValueError):
            continue  # the pane ended during the walk
        if (row['server_pid'], row['server_started']) != (server['server_pid'], server['server_started']):
            raise ValueError('server changed')
        if row['pid'] == pid:
            listed.append({'address': 'tmux:' + json.dumps(row, separators=(',', ':')), 'kind': kinds[0], 'cwd': cwd,
                           'status': 'unknown', 'pid': pid})  # tmux has no status for an agent
    if select_server(server['socket']) != server:
        raise ValueError('server changed')
    return {'up': True, 'agents': listed}


def focus(address, kind):
    """Show the pane on the terminal that was used last; 0, or 1 with one line of why."""
    try:
        if not address.startswith('tmux:') or kind not in KINDS:
            raise ValueError('address')
        row = json.loads(address[len('tmux:'):])
        if observe(row['socket'], row['pane_id']) != row or not program_is(row, kind, processes()):
            raise ValueError('identity changed')
    except ERRORS:
        raise Refused('identity changed') from None

    def run(*args):
        return command('tmux', '-u', '-N', '-S', row['socket'], '-f', '/dev/null', *args)

    clients = [line.split('\t', 2) for line in run('list-clients', '-F', '#{client_control_mode}\t#{client_activity}\t#{client_name}').splitlines()]
    clients = [(int(activity), name) for control, activity, name in clients if control != '1']
    if not clients:
        raise Refused('no terminal shows this tmux server now; run: tmux attach')
    run('switch-client', '-c', max(clients)[1], '-t', row['pane_id'])


def server_sockets(pid):
    if sys.platform == 'linux':
        inodes = {entry.readlink().name[8:-1] for entry in (PROC / str(pid) / 'fd').iterdir()
                  if entry.is_symlink() and str(entry.readlink()).startswith('socket:[')}
        return [parts[7] for line in (PROC / 'net/unix').read_text().splitlines()
                if len(parts := line.split(None, 7)) == 8 and parts[6] in inodes and parts[7].startswith('/')]
    return [line[1:] for line in command('lsof', '-a', '-U', '-p', str(pid), '-Fn').splitlines()
            if line.startswith('n/')]


def parse_procargs(data):
    if len(data) < 4:
        raise ValueError('truncated process arguments')
    argc = struct.unpack_from('=i', data)[0]
    if argc < 1 or argc > 65536:
        raise ValueError('invalid process arguments')
    end = data.find(b'\0', 4)
    if end < 0:
        raise ValueError('truncated process arguments')
    start = end + 1
    while start < len(data) and data[start] == 0:
        start += 1
    args = []
    for _ in range(argc):
        end = data.find(b'\0', start)
        if end < 0:
            raise ValueError('truncated process arguments')
        args.append(os.fsdecode(data[start:end]))
        start = end + 1
    return args


def process_argv(pid):
    if sys.platform == 'linux':
        data = (PROC / str(pid) / 'cmdline').read_bytes()
        if not data.endswith(b'\0'):
            raise ValueError('truncated process arguments')
        return [os.fsdecode(arg) for arg in data[:-1].split(b'\0')]
    if sys.platform != 'darwin':
        raise ValueError('unsupported platform')
    libc = ctypes.CDLL(None, use_errno=True)
    mib = (ctypes.c_int * 3)(1, 49, pid)
    size = ctypes.c_size_t()
    if libc.sysctl(mib, 3, None, ctypes.byref(size), None, 0) != 0 or not size.value:
        raise OSError('process arguments unavailable')
    buffer = ctypes.create_string_buffer(size.value)
    if libc.sysctl(mib, 3, buffer, ctypes.byref(size), None, 0) != 0:
        raise OSError('process arguments unavailable')
    return parse_procargs(buffer.raw[:size.value])


def codex_endpoint(pid):
    args = process_argv(pid)
    if not args or os.path.basename(args[0]) != 'codex' or args[1:2] != ['app-server']:
        return None
    rest = args[2:]
    # A configuration setting cannot move the listener, whose socket and owner are proved apart from these words.
    while len(rest) > 1 and rest[0] in ('-c', '--config') and '=' in rest[1] and not rest[1].startswith('-'):
        rest = rest[2:]
    if len(rest) == 2 and rest[0] == '--listen' and rest[1].startswith('unix:///'):
        return rest[1]
    return None


def codex_socket_identity(endpoint):
    path = os.path.realpath(endpoint[7:])
    info = os.stat(path)
    if not stat.S_ISSOCK(info.st_mode):
        raise ValueError('not a socket')
    return {'socket_path': path, 'socket_dev': info.st_dev, 'socket_ino': info.st_ino}


def codex_listener(pid, endpoint, expected=None):
    identity = codex_socket_identity(endpoint)
    if expected is not None and identity != expected:
        raise ValueError('listener changed')
    path = identity['socket_path']
    if path not in {os.path.realpath(name) for name in server_sockets(pid)}:
        raise ValueError('listener ownership unavailable')
    if codex_socket_identity(endpoint) != identity:
        raise ValueError('listener changed')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
        peer.settimeout(1)
        peer.connect(path)
        if sys.platform == 'darwin':
            # SOL_LOCAL, LOCAL_PEERPID
            peer_pid = struct.unpack('=i', peer.getsockopt(0, 2, 4))[0]
        elif sys.platform == 'linux':
            peer_pid, _, _ = struct.unpack('=iII', peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        else:
            raise ValueError('unsupported peer identity')
    if peer_pid != pid or codex_socket_identity(endpoint) != identity:
        raise ValueError('listener changed')
    return identity


class CodexAddressRefused(ValueError):
    pass


class CodexEnded(ValueError):
    pass


def codex_address():
    thread = os.environ.get('CODEX_THREAD_ID', '')
    if not os.environ.get('CODEX_TOOL_CALL_ID'):
        raise CodexAddressRefused('tool context missing')
    if thread != os.environ.get('CODEX_SESSION_ID'):
        raise CodexAddressRefused('thread identity mismatch')
    stage = 'thread identity invalid'
    try:
        if str(uuid.UUID(thread)) != thread:
            raise ValueError('invalid thread')
        stage = 'ancestry inspection unavailable'
        table = {}
        for line in command('ps', '-A', '-o', 'pid=,ppid=,uid=').splitlines():
            pid, parent, uid = map(int, line.split())
            table[pid] = (parent, uid)
        current, seen, matches = os.getpid(), set(), []
        refusal = 'explicit app-server ancestor unavailable'
        while current in table and current > 1 and current not in seen and len(seen) < 64:
            seen.add(current)
            stage = 'ancestor arguments unavailable'
            # macOS refuses the arguments of another user's process (a root-owned login above Codex): it cannot be our server.
            endpoint = codex_endpoint(current) if table[current][1] == os.getuid() else None
            if endpoint:
                stage = refusal = 'listener ownership unavailable'
                started = start_time(current)
                if started:
                    identity = codex_listener(current, endpoint)
                    stage = refusal = 'app-server identity changed'
                    if codex_endpoint(current) == endpoint and start_time(current) == started:
                        matches.append({'endpoint': endpoint, 'thread': thread, 'server_pid': current,
                                        'server_started': started, **identity})
            current = table[current][0]
        if len(matches) != 1:
            stage = 'ambiguous app-server ancestry' if matches else refusal
            raise ValueError('server unavailable')
        return matches[0]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        raise CodexAddressRefused(stage) from None


def validate_codex_address(address):
    row = json.loads(address)
    if not isinstance(row, dict) or set(row) != {'endpoint', 'thread', 'server_pid', 'server_started', 'socket_path', 'socket_dev', 'socket_ino'}:
        raise ValueError('invalid address')
    endpoint, thread, pid = row['endpoint'], row['thread'], row['server_pid']
    if (not isinstance(endpoint, str) or not endpoint.startswith('unix:///')
            or not isinstance(thread, str) or str(uuid.UUID(thread)) != thread
            or type(pid) is not int or pid <= 1 or not isinstance(row['server_started'], str)
            or not row['server_started'] or not isinstance(row['socket_path'], str)
            or not os.path.isabs(row['socket_path']) or type(row['socket_dev']) is not int
            or row['socket_dev'] < 0 or type(row['socket_ino']) is not int or row['socket_ino'] <= 0):
        raise ValueError('invalid address')
    identity = {key: row[key] for key in ('socket_path', 'socket_dev', 'socket_ino')}
    try:
        started = start_time(pid)
    except subprocess.CalledProcessError:  # ps knows no such process
        raise CodexEnded('the Codex of this address has ended') from None
    if (started != row['server_started'] or codex_endpoint(pid) != endpoint
            or codex_listener(pid, endpoint, identity) != identity or codex_endpoint(pid) != endpoint
            or start_time(pid) != row['server_started']):
        raise ValueError('server changed')
    if OWN_SERVER.fullmatch(endpoint):
        # A server of its own stays, with parent pid 1, when its Codex screen ends and the pane's shell stays (seen live
        # 2026-12-21). A message there would land in a thread that no pane shows.
        parents = {}
        for line in command('ps', '-A', '-o', 'pid=,ppid=').splitlines():
            child, parent = map(int, line.split())
            parents[child] = parent
        screen = parents.get(pid, 1)
        if screen <= 1:
            raise CodexEnded('the Codex of this address has ended')
        if os.path.basename((process_argv(screen) or [''])[0]) != 'codex':
            raise CodexEnded('the parent of this Codex server is no codex program')
    return row


def codex_report(address, message):
    if not isinstance(message, str):
        raise ValueError('invalid message')
    try:
        row = validate_codex_address(address)
    except (OSError, subprocess.SubprocessError):  # nothing is sent yet, so this is no uncertain outcome
        raise ValueError('the Codex of this address could not be checked') from None
    # The native CLI opens its own connection, so this check and queue are not atomic.
    try:
        command('codex', 'queue', '--remote', 'unix://' + row['socket_path'], '--thread', row['thread'], '--message', message)
    except ValueError:  # it ran, but its output is no text: the report may be sent, so this is no refusal
        raise subprocess.SubprocessError('unreadable output') from None


class CodexSettlementRefused(ValueError):
    pass


SETTLEMENT_READER_STAGES = {
    'input invalid', 'ws client unavailable', 'endpoint connection refused',
    'native transport refused', 'native reply invalid', 'native reply unexpected',
    'initialize RPC refused', 'checkout list RPC refused', 'loaded list RPC refused',
    'loaded thread read RPC refused', 'checkout thread read RPC refused',
    'checkout path unavailable', 'checkout list incomplete', 'checkout list ambiguous',
    'loaded list incomplete', 'loaded list ambiguous', 'checkout activity uncertain',
    'loaded turns list incomplete', 'loaded turns list ambiguous', 'loaded turns list RPC refused',
    'unlisted loaded thread unsettled',
    'worker not listed', 'loaded metadata unavailable', 'loaded checkout unresolved',
    'loaded checkout activity uncertain', 'checkout thread unsettled', 'checkout changed',
    'reader failed',
}


def codex_settled(address, cwd, worker, outcome, ws_package):
    try:
        if (outcome not in ('done', 'failed') or not os.path.isabs(cwd)
                or str(uuid.UUID(worker)) != worker or not os.path.isabs(ws_package)
                or not os.path.isdir(ws_package)):
            raise ValueError('settlement evidence unavailable')
    except (OSError, ValueError, TypeError):
        raise CodexSettlementRefused('input invalid') from None
    try:
        row = validate_codex_address(address)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        raise CodexSettlementRefused('endpoint precheck refused') from None
    if worker == row['thread']:
        raise CodexSettlementRefused('worker is original conversation')
    # The client opens a separate connection, as with native queue.
    reader = Path(__file__).with_name('tmux-settlement.mjs')
    try:
        result = json.loads(command('node', str(reader), row['socket_path'], cwd, worker, ws_package))
    except subprocess.TimeoutExpired:
        raise CodexSettlementRefused('reader timed out') from None
    except subprocess.CalledProcessError as error:
        # Never print subprocess output or errors. Accept only a known fixed stage.
        stage = 'reader refused'
        try:
            refusal = json.loads(error.output)
            if (isinstance(refusal, dict) and set(refusal) == {'refused'}
                    and isinstance(refusal['refused'], str) and refusal['refused'] in SETTLEMENT_READER_STAGES):
                stage = refusal['refused']
        except (ValueError, TypeError):
            pass
        raise CodexSettlementRefused(stage) from None
    except OSError:
        raise CodexSettlementRefused('reader unavailable') from None
    except (ValueError, KeyError, TypeError):
        raise CodexSettlementRefused('reader result invalid') from None
    try:
        if validate_codex_address(address) != row:
            raise ValueError('endpoint changed')
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        raise CodexSettlementRefused('endpoint postcheck refused') from None
    if not isinstance(result, dict) or type(result.get('settled')) is not int or result['settled'] < 1:
        raise CodexSettlementRefused('reader result invalid')
    return result['settled']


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


def owned(row, kind, reporter=None, deadline=None):
    try:
        table = {}
        for line in command('ps', '-ww', '-A', '-o', 'pid=,ppid=,pgid=,tpgid=,command=', deadline=deadline).splitlines():
            pid, parent, group, foreground, process = line.split(None, 4)
            table[int(pid)] = (int(parent), int(group), int(foreground), process)
        root = row['pid']
        parent, group, foreground, process = table[root]
        words = process.split()
        program = os.path.basename(words[0])
        direct = program == kind or (re.fullmatch(r'node|bun|[Pp]ython[0-9.]*', program) and len(words) > 1 and os.path.basename(words[1]).split('.', 1)[0] == kind)
        current = int(reporter) if reporter is not None else root
        seen = set()
        while current != root and current in table and current not in seen:
            seen.add(current)
            current = table[current][0]
        members = []
        for pid, (parent, pgid, tpgid, process) in table.items():
            if kind == 'claude' and parent == root and os.path.basename(process.split()[0]) == 'caffeinate':
                continue  # Claude's own child, which keeps the Mac awake through a turn and reads no terminal input
            ancestor, visited = pid, set()
            while ancestor != root and ancestor in table and ancestor not in visited:
                visited.add(ancestor)
                ancestor = table[ancestor][0]
            if ancestor == root and tpgid > 0 and pgid == foreground:
                members.append(pid)
        others = [pid for pid in members if pid != root]
        # A Codex that codex-start.sh started has its own app-server as a direct child in its foreground group, and
        # nothing else may be there (the human's decision, 2026-12-21).
        server = (kind == 'codex' and len(others) == 1 and table[others[0]][0] == root
                  and OWN_SERVER.fullmatch(codex_endpoint(others[0]) or '') is not None)
        if (direct and current == root and foreground > 0 and group == foreground and root in members
                and (not others or server) and observe(row['socket'], row['pane_id'], deadline=deadline) == row):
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


# (worker, dispatcher) pairs with a full pass in engine/tests/contract/messaging/gate.json (a codex dispatcher's rows must have receiver mode own-server). Cut test: without this gate a dispatcher makes a checkout for a worker that cannot report back.
PAIRS = frozenset({('claude', 'claude'), ('codex', 'claude'), ('pi', 'claude'), ('omp', 'claude'),
                   ('claude', 'pi'), ('codex', 'pi'), ('pi', 'pi'), ('omp', 'pi'),
                   ('claude', 'omp'), ('codex', 'omp'), ('pi', 'omp'), ('omp', 'omp'),
                   ('claude', 'codex'), ('codex', 'codex'), ('pi', 'codex'), ('omp', 'codex')})


class PairUnproved(Exception):
    pass


def pair_proven(worker, dispatcher):
    return dispatcher in ('claude', 'codex', 'pi', 'omp') and worker in ('claude', 'codex', 'pi', 'omp') and (worker, dispatcher) in PAIRS


def descends(pid, root):
    table = {}
    for line in command('ps', '-A', '-o', 'pid=,ppid=').splitlines():
        child, parent = line.split()
        table[int(child)] = int(parent)
    for _ in range(64):
        if pid == root:
            return True
        if pid not in table:
            return False
        pid = table[pid]
    return False


def verify_dispatcher(pane, kind, address):
    if observe(pane['socket'], pane['pane_id']) != pane or not owned(pane, kind):
        raise ValueError('ownership unavailable')
    if kind == 'codex':  # a Codex dispatcher's address is its own app-server, a child of its pane's process
        pid = validate_codex_address(address)['server_pid']
    else:
        row = harness.validate(address)
        if row['kind'] != kind:
            raise ValueError('return address unavailable')
        pid = row['pid']
    if not descends(pid, pane['pid']):
        raise ValueError('return address unavailable')


def launch(socket, cwd, kind, model, brief, selected=None, *, remote=None, mode=None):
    if (kind not in ('claude', 'codex', 'pi', 'omp') or not os.path.isabs(socket) or not os.path.isabs(cwd)
            or mode not in (None, 'ask', 'auto', 'yolo')):
        raise ValueError('invalid launch')
    args = [kind]
    if remote is not None:
        if selected is None or kind != 'codex':
            raise ValueError('invalid remote launch')
        # The shared app-server otherwise inherits its original working directory.
        args.extend(['--remote', remote, '--cd', cwd])
    if kind == 'codex':
        args.append('--dangerously-bypass-approvals-and-sandbox')
    if model:
        args.extend(['--model', model])
    args.extend(['--', brief])
    if kind == 'codex' and remote is None:
        # An app-server of its own; a selected shared server keeps --remote. No --cd: the pane starts in the checkout,
        # and --cd with --remote makes Codex ask for trust of a linked worktree of a trusted repository (2026-12-21).
        args = ['sh', str(START), *args]
    # Forge's hook denies a never-ask Claude's permission requests (#880). At `ask`, unset it: a tmux server that a
    # never-ask agent started passes the variable on. `env` execs the agent, so `owned` sees the same process.
    if kind == 'claude' and mode:
        args = ['env', *(['-u', 'FORGE_NEVER_ASK'] if mode == 'ask' else ['FORGE_NEVER_ASK=1']), *args]
    return new_session(socket, cwd, args, selected, lambda row, **options: owned(row, kind, **options), kind,
                       observing=remote is not None)


def tmux_words(words):
    """`words` as tmux reads them again from the string it gets from if-shell. In single quotes it strips the indent of a
    line, drops `# ...` lines and joins at backslash-newline, so each word goes in double quotes."""
    escapes = str.maketrans({'\\': r'\\', '"': r'\"', '$': r'\$', '~': r'\~', '\n': r'\n', '\r': r'\r', '\t': r'\t'})
    return ' '.join(f'"{word.translate(escapes)}"' for word in words)


def new_session(socket, cwd, command_line, selected, proved, kind, *, path=None, observing=False):
    """A detached session whose pane runs `command_line`; its row, once `proved` holds for it. `observing` is the
    bounded strict startup watch of a remote Codex; `path` is the PATH the pane gets."""
    name = 'forge-' + secrets.token_hex(12)
    environment = [] if path is None else ['-e', f'PATH={path}']
    create = ['new-session', '-d', '-s', name, *environment, '-P', '-F', '#{pane_id}', '-c', cwd.replace('#', '##'), *command_line]
    metadata = ['set-option', '-pF', '-t', f'={name}:', '@forge-origin', '#{pid}/#{pane_id}/#{pane_pid}']
    native = tmux_words(create) + ' ; ' + tmux_words(metadata)
    if selected is not None and len(native.encode()) > 16200:  # tmux refuses a command over 16,384 bytes, if-shell's own words with it
        raise Refused('the task is too long to start in tmux')
    stage = 'native create'
    try:
        if selected is None:
            pane = command('tmux', '-S', socket, '-f', '/dev/null', *create, ';', *metadata)
        else:
            pane = command('tmux', '-N', '-S', socket, '-f', '/dev/null', 'if-shell', '-F',
                           f"#{{==:#{{pid}},{selected['server_pid']}}}", native, 'display-message -p forge-refused')
            if pane == 'forge-refused':
                raise ValueError('server changed')
        deadline = time.monotonic() + 2 if observing else None
        stage = 'pane observation'
        row = observe(socket, pane, deadline=deadline)
        if selected is not None and (row['server_pid'] != selected['server_pid'] or row['server_started'] != selected['server_started']):
            raise ValueError('server changed')
        stage = 'origin read'
        def read_origin():
            return command('tmux', '-u', '-S', socket, '-f', '/dev/null', 'display-message', '-p', '-t', pane,
                           '-F', '#{session_name}\t#{pane_start_path}\t#{@forge-origin}', deadline=deadline)

        origin = read_origin()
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
        if deadline is None:
            end = time.monotonic() + (35 if kind == 'codex' else 5)  # codex-start.sh waits up to 30 s for its server
            while not proved(row):
                if time.monotonic() >= end:
                    raise ValueError('launch outcome uncertain')
                time.sleep(0.05)
            return row

        # Remote Codex can briefly have extra foreground children while starting.
        # Only the unchanged strict owner predicate can establish readiness.
        while time.monotonic() < deadline:
            ready = proved(row, deadline=deadline)
            stage = 'startup identity changed'
            if observe(socket, pane, deadline=deadline) != row or read_origin() != origin:
                raise ValueError('launch outcome uncertain')
            stage = 'direct owner unproved'
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            if ready:
                return row
            time.sleep(min(0.05, remaining))
            if time.monotonic() >= deadline:
                break
            stage = 'startup identity changed'
            if observe(socket, pane, deadline=deadline) != row or read_origin() != origin:
                raise ValueError('launch outcome uncertain')
            stage = 'direct owner unproved'
        raise ValueError('launch outcome uncertain')
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        raise LaunchUncertain(f"{name}; {stage}") from None

def start(cwd, kind, argv):
    """A new session on the running server whose pane's own program is `argv`, the whole command line; its row. Not tied
    to a dispatcher."""
    argv = json.loads(argv)
    if (kind not in KINDS or not os.path.isabs(cwd) or not os.path.isdir(cwd) or not isinstance(argv, list) or not argv
            or not all(isinstance(word, str) and word for word in argv)):
        raise ValueError('invalid launch')
    try:  # display-message answers on a server with no session too, where select_server has no pane to read
        socket, pid = command('tmux', '-u', '-N', '-f', '/dev/null', 'display-message', '-p', '#{socket_path}\t#{pid}').split('\t')
    except (FileNotFoundError, subprocess.CalledProcessError):
        raise Refused('no tmux server runs') from None
    selected = {'socket': socket, 'server_pid': int(pid), 'server_started': start_time(int(pid))}
    if len(argv) == 1:
        argv = ['env', *argv]  # tmux gives a command of one word to a shell

    def proved(row):
        return program_is(row, kind, processes()) and observe(row['socket'], row['pane_id']) == row

    return new_session(selected['socket'], cwd, argv, selected, proved, kind, path=os.environ.get('PATH', os.defpath))


def main():
    options = {}
    # Counted from the command's own length, so a brief that is the text `--mode` stays a brief.
    own = {'launch': 7, 'launch-selected': 8, 'launch-worker': 9}.get(sys.argv[1] if len(sys.argv) > 1 else None)
    if own and len(sys.argv) == own + 2 and sys.argv[-2] == '--mode':
        sys.argv, options = sys.argv[:-2], {'mode': sys.argv[-1]}
    try:
        if len(sys.argv) == 3 and sys.argv[1] == 'select-server':
            print(json.dumps(select_server(sys.argv[2]), separators=(',', ':')))
        elif len(sys.argv) == 4 and sys.argv[1] == 'detect':
            row = detect(sys.argv[2], sys.argv[3])
            if row is None:
                raise ValueError('ownership unavailable')
            print(json.dumps(row, separators=(',', ':')))
        elif len(sys.argv) == 3 and sys.argv[1] == 'observe':
            row = json.loads(sys.argv[2])
            if observe(row['socket'], row['pane_id']) != row:
                raise ValueError('identity changed')
            print('live')
        elif len(sys.argv) == 8 and sys.argv[1] == 'launch-selected':
            selected = json.loads(sys.argv[2])
            address = validate_codex_address(sys.argv[3])
            if not isinstance(selected, dict) or set(selected) != {'socket', 'server_pid', 'server_started'}:
                raise ValueError('invalid server')
            if (type(selected['server_pid']) is not int or selected['server_pid'] <= 0
                    or not isinstance(selected['server_started'], str) or not selected['server_started']
                    or select_server(selected['socket']) != selected or codex_address() != address):
                raise ValueError('context changed')
            if select_server(selected['socket']) != selected:
                raise ValueError('server changed')
            options['selected'] = selected
            if sys.argv[5] == 'codex':
                options['remote'] = 'unix://' + address['socket_path']
            print(json.dumps(launch(selected['socket'], *sys.argv[4:], **options), separators=(',', ':')))
        elif len(sys.argv) == 4 and sys.argv[1] == 'pair':
            if not pair_proven(sys.argv[2], sys.argv[3]):
                raise PairUnproved()
            print('proven')
        elif len(sys.argv) == 9 and sys.argv[1] == 'launch-worker':
            pane = json.loads(sys.argv[2])
            dispatcher, address, checkout, worker, model, brief = sys.argv[3:]
            if not pair_proven(worker, dispatcher):
                raise PairUnproved()
            if not isinstance(pane, dict) or set(pane) != {'socket', 'server_pid', 'server_started', 'pane_id', 'pid', 'started'}:
                raise ValueError('invalid pane')
            if len(shlex.quote(brief).encode()) > 12000:  # tmux refuses a command over about 16 KB
                raise ValueError('brief too long')
            verify_dispatcher(pane, dispatcher, address)
            verify_dispatcher(pane, dispatcher, address)
            selected = {key: pane[key] for key in ('socket', 'server_pid', 'server_started')}
            print(json.dumps(launch(pane['socket'], checkout, worker, model, brief, selected, **options), separators=(',', ':')))
        elif len(sys.argv) == 2 and sys.argv[1] == 'list':
            print(json.dumps(agents(), separators=(',', ':')))
        elif len(sys.argv) == 5 and sys.argv[1] == 'launch':
            print('tmux:' + json.dumps(start(*sys.argv[2:]), separators=(',', ':')))
        elif len(sys.argv) == 4 and sys.argv[1] == 'focus':
            focus(*sys.argv[2:])
        elif len(sys.argv) == 7 and sys.argv[1] == 'launch':
            print(json.dumps(launch(*sys.argv[2:], **options), separators=(',', ':')))
        elif len(sys.argv) == 2 and sys.argv[1] == 'codex-address':
            print(json.dumps(codex_address(), separators=(',', ':')))
        elif len(sys.argv) == 4 and sys.argv[1] == 'codex-report':
            codex_report(sys.argv[2], sys.argv[3])
            print('tmux: report queued; receipt unconfirmed')
        elif len(sys.argv) == 7 and sys.argv[1] == 'codex-settled':
            count = codex_settled(*sys.argv[2:])
            print(f'tmux: settled checkout snapshot ({count} threads)')
        elif len(sys.argv) == 5 and sys.argv[1] == 'send':
            print('tmux: send is unsupported; work in-session', file=sys.stderr)
            return 1
        elif len(sys.argv) == 4 and sys.argv[1] == 'close':
            guarded(sys.argv[2], sys.argv[3])
        else:
            raise ValueError('invalid arguments')
    except PairUnproved:
        print('tmux: pair unproved; work in-session', file=sys.stderr)
        return 1
    except CodexSettlementRefused as error:
        print(f"tmux: Codex settlement refused; {error}", file=sys.stderr)
        return 1
    except CodexAddressRefused as error:
        print(f"tmux: Codex address refused; {error}", file=sys.stderr)
        return 1
    except CodexEnded as error:
        print(f"tmux: operation refused; {error}", file=sys.stderr)
        return 1
    except LaunchUncertain as error:
        print(f"tmux: launch outcome uncertain; inspect session {error}", file=sys.stderr)
        # 2 (only `launch CWD KIND ARGV_JSON`): the pane may be running; the caller must not start another.
        return 2 if sys.argv[1] == 'launch' and len(sys.argv) == 5 else 1
    except Refused as error:
        print(f'tmux: {error}', file=sys.stderr)
        return 1
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        print('tmux: operation refused or outcome uncertain', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
