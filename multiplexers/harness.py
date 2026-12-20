"""Harness-neutral return address and report helper for claude, pi, omp and codex sessions."""

import json
import os
import re
import socket
import stat
import struct
import subprocess
import sys
import time

KEYS = {'kind', 'socket_path', 'socket_dev', 'socket_ino', 'pid', 'started'}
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


def validate(address):
    try:
        row = json.loads(address)
        if (not isinstance(row, dict) or set(row) != KEYS or row['kind'] not in ('claude', 'pi', 'omp')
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
    if 'thread' in json.loads(address):
        from tmux import codex_report
        try:
            return codex_report(address, message)
        except subprocess.SubprocessError:  # the queue command may have sent it before it failed or timed out
            raise ReportUncertain from None
    row = validate(address)
    # The check and the write are not atomic, as with codex_report.
    try:
        conn = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        conn.settimeout(timeout)
        conn.connect(row['socket_path'])
    except OSError:
        raise ReportRefused('connect refused') from None
    with conn:
        try:
            if row['kind'] == 'claude':
                line = {'type': 'user', 'from': 'forge', 'message': {'role': 'user', 'content': message}}
            else:
                line = {'type': 'forge-report', 'text': message}
            # The pi and omp socket takes 4096 bytes, so a non-English letter must stay short there.
            ascii_only = row['kind'] == 'claude'
            conn.sendall(json.dumps(line, separators=(',', ':'), ensure_ascii=ascii_only).encode() + b'\n')
            if row['kind'] == 'claude':
                return  # Claude answers nothing: a clean write is queued, receipt unconfirmed.
            buffer, end = b'', time.monotonic() + timeout
            while b'\n' not in buffer and len(buffer) < 256:
                conn.settimeout(max(0.01, end - time.monotonic()))
                chunk = conn.recv(256)
                if not chunk:
                    break
                buffer += chunk
            answer = json.loads(buffer.split(b'\n')[0])
        except (OSError, ValueError):
            raise ReportUncertain from None
    if not isinstance(answer, dict) or answer.get('accepted') not in (True, False):
        raise ReportUncertain
    if answer['accepted'] is not True:
        raise ReportRefused('refused')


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
    except ReportUncertain:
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
