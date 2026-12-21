"""Harness-neutral return address and report helper: an inbox for claude, pi and omp sessions, a conversation for codex, and a herdr start that types nothing."""

import json
import os
import re
import secrets
import socket
import subprocess
import sys
import time

INBOX_KEYS = {'kind', 'inbox', 'pid', 'started'}
REPORT = re.compile(r'[a-z0-9][a-z0-9-]{0,62}: (done|blocked|failed) — PR #\S+ \S+ \| suite [^|\n]+ \| not fixed: [^\n]+ \| needs human: [^\n]+')


CONTROL = re.compile(r'[\x00-\x1f\x7f-\x9f]')  # an escape code in a report would reach the dispatcher's terminal


# The engine's start_line wrapper (engine/muster/multiplexers/__init__.py, not imported: the forge side never imports the
# engine): the agent runs with a login shell's PATH as the pane's own program, and a login shell stays when it exits.
HERDR_WRAP = ['/bin/zsh', '-lic', '"$@"; exec "$0" -li', '/bin/zsh']


class StartUncertain(Exception):
    """herdr may have made the tab: the request went out and no answer to it came back."""


def herdr_socket(session=None):
    """The socket that `herdr status server --json` names under "socket"; a named session's own with --session."""
    try:
        path = json.loads(command('herdr', *(['--session', session] if session else []), 'status', 'server', '--json')).get('socket')
    except (ValueError, AttributeError):
        path = None
    if not isinstance(path, str) or not path.startswith('/'):
        raise ValueError('herdr names no socket')
    return path


def herdr_start(workspace, cwd, label, argv, session=None):
    """A new tab labelled label in workspace whose one pane, labelled label too, runs argv in cwd as its own program:
    herdr's layout.apply, one JSON line out and one back (live 2026-12-21, herdr 0.9.5). Nothing is typed. Returns the
    pane id. Refused (ValueError) before anything is sent; StartUncertain once it was sent with no answer of it.
    Never sent again."""
    if not workspace or not label or CONTROL.search(label) or not os.path.isabs(cwd) or not argv or not argv[0]:
        raise ValueError('invalid arguments')
    request = {'id': secrets.token_hex(4), 'method': 'layout.apply',
               'params': {'workspace_id': workspace, 'tab_label': label, 'focus': False,
                          'root': {'type': 'pane', 'command': [*HERDR_WRAP, *argv], 'cwd': cwd, 'label': label}}}
    path, sent = herdr_socket(session), False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(10)
            s.connect(path)
            sent = True
            s.sendall(json.dumps(request).encode() + b'\n')
            got = json.loads(s.makefile('rb').readline())
    except (OSError, ValueError):
        if sent:
            raise StartUncertain(label) from None
        raise ValueError('herdr: no server at its socket') from None
    if not isinstance(got, dict) or got.get('id') != request['id']:
        raise StartUncertain(label)
    if 'result' not in got:  # herdr's code only: its message may quote the params
        error = got.get('error')
        code = error.get('code') if isinstance(error, dict) else None
        raise ValueError(f"herdr refused: {CONTROL.sub(' ', code) if code and isinstance(code, str) else 'no result'}")
    try:
        pane = got['result']['layout']['root']['pane_id']
    except (KeyError, TypeError):
        pane = None
    if not pane or not isinstance(pane, str):
        raise StartUncertain(label)
    return pane


def herdr_main(args):
    session = None
    if args[:1] == ['--session'] and len(args) > 1:
        session, args = args[1], args[2:]
    if len(args) < 5 or args[3] != '--':
        print('start refused: usage: herdr-start [--session <name>] <workspace> <cwd> <label> -- <argv>...', file=sys.stderr)
        return 1
    try:
        print(herdr_start(args[0], args[1], args[2], args[4:], session))
    except StartUncertain:
        print(f'start uncertain: herdr may have made the tab {args[2]}; look for it before you start again', file=sys.stderr)
        return 2
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(f'start refused: {error}', file=sys.stderr)
        return 1
    return 0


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
        if not isinstance(row, dict) or row.get('kind') not in ('claude', 'pi', 'omp'):
            raise ValueError('invalid address')
        validate_inbox(row)
    except (OSError, subprocess.SubprocessError, KeyError, TypeError) as error:
        raise ValueError('address refused') from error
    return row


def address(kind):
    if kind == 'codex':
        from tmux import codex_address
        return codex_address()
    if kind in ('claude', 'pi', 'omp'):
        raise ValueError('use the forge_return_address tool')
    raise ValueError('invalid kind')


def report(address, message):
    if (not isinstance(message, str) or not REPORT.fullmatch(message) or CONTROL.search(message)
            or len(message.encode()) > 2000):
        raise ReportInvalid('invalid message')
    row = json.loads(address)
    if 'thread' in row:
        from tmux import codex_report
        try:
            return codex_report(address, message)
        except ValueError as error:  # the address was refused, with a fixed reason, never the session's data
            raise ReportRefused(str(error)) from None
        except subprocess.SubprocessError:  # the queue command may have sent it before it failed or timed out
            raise ReportUncertain from None
    row = validate(address)
    status, detail = send(row, 'follow_up', origin='worker', text=message)
    if status == 'refused':
        raise ReportRefused(detail)
    if status == 'uncertain':
        raise ReportUncertain(detail)


def main():
    kind = sys.argv[1] if len(sys.argv) > 1 else ''
    if kind == 'herdr-start':
        return herdr_main(sys.argv[2:])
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
    except Exception as error:
        if kind == 'address' and isinstance(error, ValueError) and error.args:
            print(f'address refused: {error}', file=sys.stderr)  # a fixed reason, never the session's data
            return 1
        print(f'{kind if kind in ("address", "validate") else "report"} refused', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
