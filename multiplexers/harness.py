"""Harness-neutral return address and report helper for claude, pi, omp and codex sessions."""

import json
import os
import re
import secrets
import socket
import stat
import struct
import subprocess
import sys
import time

KEYS = {'kind', 'socket_path', 'socket_dev', 'socket_ino', 'pid', 'started'}
INBOX_KEYS = {'kind', 'inbox', 'pid', 'started'}
REPORT = re.compile(r'[a-z0-9][a-z0-9-]{0,62}: (done|blocked|failed) — PR #\S+ \S+ \| suite [^|\n]+ \| not fixed: [^\n]+ \| needs human: [^\n]+')


CONTROL = re.compile(r'[\x00-\x1f\x7f-\x9f]')  # an escape code in a report would reach the dispatcher's terminal


class ReportInvalid(ValueError):
    pass


class ReportRefused(ValueError):
    pass


class ReportUncertain(Exception):
    pass


def command(*args, env=None):
    return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL, env=env, timeout=10).strip()


def start_time(pid):
    return command('ps', '-o', 'lstart=', '-p', str(pid), env={**os.environ, 'LC_ALL': 'C', 'TZ': 'UTC0'})


def peer_pid(path):
    # A connect that writes nothing does not disturb a Claude session (README, "Claude inbox on macOS", Listener).
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
        peer.settimeout(1)
        peer.connect(path)
        if sys.platform == 'darwin':
            # SOL_LOCAL, LOCAL_PEERPID
            return struct.unpack('=i', peer.getsockopt(0, 2, 4))[0]
        if sys.platform == 'linux':
            return struct.unpack('=iII', peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[0]
    raise ValueError('unsupported peer identity')


def socket_identity(path):
    info = os.stat(path)
    if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid():
        raise ValueError('not an own socket')
    return info.st_dev, info.st_ino


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True  # EPERM: the process exists
    return True


def send(address, op, origin=None, text=None, turn=None, session=None, wait=10.0):
    """Write one command into the agent's inbox and wait for its answer: ('ok', answer), ('refused', reason) or ('uncertain', 'no answer'). Never resend."""
    folder_in, folder_out = address['inbox'] + '/in', address['inbox'] + '/out'
    try:
        with open(folder_out + '/ready.json') as handle:
            ready = json.load(handle)
        if not alive(ready['pid']) or (ready['started'] is not None and start_time(ready['pid']) != ready['started']):
            raise ValueError('no live agent')
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return 'refused', 'no live agent at this inbox'
    ident = f'{int(time.time() * 1000):013d}-{secrets.token_hex(4)}'
    body = {'id': ident, 'op': op, 'origin': origin, 'text': text, 'turn': turn, 'session': session}
    body = {key: value for key, value in body.items() if value is not None}
    path, answer_path = f'{folder_in}/{ident}.json', f'{folder_out}/{ident}.json'
    try:
        with open(path + '.tmp', 'w') as handle:
            json.dump(body, handle)
        os.rename(path + '.tmp', path)
    except OSError:
        return 'refused', 'no live agent at this inbox'
    answer, end = None, time.monotonic() + wait
    while answer is None:
        try:
            with open(answer_path) as handle:
                answer = json.load(handle)
        except (OSError, ValueError):
            if time.monotonic() >= end:
                break
            time.sleep(0.1)
    for name in (path, answer_path):  # the command first, then the answer
        try:
            os.unlink(name)
        except OSError:
            pass
    if not isinstance(answer, dict) or answer.get('ok') not in (True, False):
        return 'uncertain', 'no answer'
    if answer['ok']:
        return 'ok', answer
    return 'refused', CONTROL.sub(' ', str(answer.get('refused', 'refused')))[:200]  # the answer is only the agent's own words


def validate_inbox(row):
    if (set(row) != INBOX_KEYS or not isinstance(row['inbox'], str) or not os.path.isabs(row['inbox'])
            or row['inbox'] != os.path.realpath(row['inbox']) or not os.path.isdir(row['inbox'])
            or type(row['pid']) is not int or row['pid'] <= 1
            or not isinstance(row['started'], str) or not row['started']):
        raise ValueError('invalid address')
    if start_time(row['pid']) != row['started']:
        raise ValueError('address changed')


def validate(address):
    try:
        row = json.loads(address)
        if isinstance(row, dict) and row.get('kind') in ('pi', 'omp'):
            validate_inbox(row)
            return row
        if (not isinstance(row, dict) or set(row) != KEYS or row['kind'] != 'claude'
                or not isinstance(row['socket_path'], str) or not os.path.isabs(row['socket_path'])
                or row['socket_path'] != os.path.realpath(row['socket_path'])
                or type(row['socket_dev']) is not int or type(row['socket_ino']) is not int
                or type(row['pid']) is not int or row['pid'] <= 1
                or not isinstance(row['started'], str) or not row['started']):
            raise ValueError('invalid address')
        path, pid = row['socket_path'], row['pid']
        identity = (row['socket_dev'], row['socket_ino'])
        if socket_identity(path) != identity or start_time(pid) != row['started'] or peer_pid(path) != pid:
            raise ValueError('address changed')
        if socket_identity(path) != identity or start_time(pid) != row['started']:
            raise ValueError('address changed')
    except (OSError, subprocess.SubprocessError, KeyError, TypeError) as error:
        raise ValueError('address refused') from error
    return row


def address(kind):
    if kind == 'codex':
        from tmux import codex_address
        return codex_address()
    if kind in ('pi', 'omp'):
        raise ValueError('use the forge_return_address tool')
    if kind != 'claude':
        raise ValueError('invalid kind')
    try:
        path = os.environ.get('CLAUDE_CODE_MESSAGING_SOCKET', '')
        path = os.path.realpath(path[4:] if path.startswith('uds:') else path)
        if not path or not os.path.isabs(path):
            raise ValueError('no claude socket')
        dev, ino = socket_identity(path)
        pid = peer_pid(path)
        table = {}
        for line in command('ps', '-A', '-o', 'pid=,ppid=').splitlines():
            child, parent = map(int, line.split())
            table[child] = parent
        current, seen = os.getpid(), set()
        while current in table and current > 1 and current not in seen and current != pid:
            seen.add(current)
            current = table[current]
        if current != pid:
            raise ValueError('listener is not an ancestor')
        row = {'kind': 'claude', 'socket_path': path, 'socket_dev': dev, 'socket_ino': ino, 'pid': pid,
               'started': start_time(pid)}
        return validate(json.dumps(row))
    except (OSError, subprocess.SubprocessError, KeyError, TypeError) as error:
        raise ValueError('address refused') from error


def report(address, message, timeout=5):
    if (not isinstance(message, str) or not REPORT.fullmatch(message) or CONTROL.search(message)
            or len(message.encode()) > 2000):
        raise ReportInvalid('invalid message')
    row = json.loads(address)
    if 'thread' in row:
        from tmux import codex_report
        try:
            return codex_report(address, message)
        except subprocess.SubprocessError:  # the queue command may have sent it before it failed or timed out
            raise ReportUncertain from None
    row = validate(address)
    if row['kind'] in ('pi', 'omp'):
        status, detail = send(row, 'follow_up', origin='worker', text=message)
        if status == 'refused':
            raise ReportRefused(detail)
        if status == 'uncertain':
            raise ReportUncertain(detail)
        return
    # The check and the write are not atomic, as with codex_report.
    try:
        conn = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        conn.settimeout(timeout)
        conn.connect(row['socket_path'])
    except OSError:
        raise ReportRefused('connect refused') from None
    with conn:
        try:
            line = {'type': 'user', 'from': 'forge', 'message': {'role': 'user', 'content': message}}
            conn.sendall(json.dumps(line, separators=(',', ':')).encode() + b'\n')  # Claude answers nothing: a clean write is queued, receipt unconfirmed.
        except OSError:
            raise ReportUncertain from None


def main():
    kind = sys.argv[1] if len(sys.argv) > 1 else ''
    try:
        if len(sys.argv) == 3 and kind == 'address':
            print(json.dumps(address(sys.argv[2]), separators=(',', ':')))
        elif len(sys.argv) == 3 and kind == 'validate':
            validate(sys.argv[2])
            print('valid')
        elif len(sys.argv) == 4 and kind == 'report':
            report(sys.argv[2], sys.argv[3])
            print('report queued; receipt unconfirmed')
        else:
            raise ValueError('invalid arguments')
    except ReportRefused as error:
        print(f'report refused: {error}', file=sys.stderr)
        return 1
    except ReportUncertain as error:
        if error.args:
            print(f'uncertain: {error}', file=sys.stderr)
            return 2
        print('report outcome uncertain; do not send again', file=sys.stderr)
        return 2
    except ReportInvalid:
        print('report not sent: the line does not have the report shape; correct it and send it', file=sys.stderr)
        return 1
    except Exception:
        print(f'{kind if kind in ("address", "validate") else "report"} refused', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
