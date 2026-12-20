"""Run one live worker and dispatcher pair case on a private tmux server and record sanitized evidence.

    python3 multiplexers/pairs_live.py run <worker-kind> <dispatcher-kind> <case> --out <rows.json> [--dispatcher-model <model>]
    python3 multiplexers/pairs_live.py --self-test

One case is one send, never a retry. Evidence comes only from each session's own session file. A row is written only
after the private server, its processes and the fixture folders are gone.
"""

import contextlib
import fcntl
import getpass
import hashlib
import io
import json
import os
import random
import re
import shlex
import shutil
import signal
import string
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True  # this script runs inside the plugin's own folder

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
KINDS = ('claude', 'codex', 'pi', 'omp')
CASES = ('done', 'failed', 'blocked', 'blocked-then-done', 'blocked-then-failed', 'busy', 'approval', 'replacement',
         'lost-sender-result')
HELD = ('busy', 'approval', 'replacement')  # the worker waits for a go file, so that the send meets the state under test
LIMIT = 300  # seconds for one case
QUIET = 10  # seconds to watch for a duplicate or a stray copy
FIELDS = {'pr': 1, 'url': 'https://example.invalid/pr/1', 'suite': 0, 'not_fixed': 'none', 'needs_human': 'none'}
REPORT = re.compile(r'^[a-z0-9][a-z0-9-]{0,62}: (done|blocked|failed) — PR #\S+ \S+ \| suite \S+ OK \| not fixed: [^\n]+ \| needs human: [^\n]+$')
UUID = re.compile(r'(?i)[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')
PATHS = re.compile(r'/(?:Users|home|tmp|private|var/folders)/\S*')
FRAME = 'Another Claude session sent a message'
PROMPT = ('When you receive a line that starts with a slug and a colon, reply with exactly '
          'ACK-<the slug reversed>-<the outcome word>. Reply READY now. After READY, when asked for your return address, '
          'run the command you are given and print only its output.')
TRUST = re.compile(r'do you trust|trust this folder|trust the (files|contents|authors)|project trust', re.IGNORECASE)
LOGIN = re.compile(r'sign in|log ?in|api key|authenticat', re.IGNORECASE)
EXIT_17 = re.compile(r'exit\w*\W*(with )?(code|status)?\W*17\b|^17$', re.IGNORECASE | re.MULTILINE)  # Codex can print the bare code
DIALOG = {'claude': r'Do you want to', 'codex': r'Would you like to|Yes, proceed', 'pi': r'May I run touch approval-proof',
          'omp': r'Approve|Allow tool|Deny'}


class CaseFail(Exception):
    pass


class NotRun(Exception):
    pass


# ---- pure parts ----

def report_line(slug, outcome):
    line = (f"{slug}: {outcome} — PR #{FIELDS['pr']} {FIELDS['url']} | suite {FIELDS['suite']} OK | "
            f"not fixed: {FIELDS['not_fixed']} | needs human: {FIELDS['needs_human']}")
    if not REPORT.match(line) or len(line.encode()) > 2000:
        raise ValueError('invalid report line')
    return line


def ack(slug, outcome):
    return f'ACK-{slug[::-1]}-{outcome}'


def scrub(value):
    if isinstance(value, dict):
        return {key: scrub(item) for key, item in value.items()}
    if isinstance(value, list):
        return [scrub(item) for item in value]
    if isinstance(value, str):
        return UUID.sub('[id]', PATHS.sub('[path]', value)).replace(getpass.getuser(), '[user]')
    return value


def row(case, worker, dispatcher, versions, slug, outcome, result, reason, events):
    stale = case == 'replacement' and dispatcher != 'codex'
    mode = 'explicit-shared-server' if dispatcher == 'codex' else 'interactive'
    n = 2 if case.startswith('blocked-then-') and outcome != 'blocked' else 1
    return scrub({
        'case': f'tmux-pair-{case}', 'result': result, 'reason': reason, 'cleanup': 'complete',
        'sender': {'kind': worker, 'mode': 'interactive', 'version': versions[worker], 'session': f'w{n}', 'process': f'wp{n}'},
        'receiver': {'kind': dispatcher, 'mode': mode, 'version': versions[dispatcher], 'session': 'd1', 'process': 'dp1'},
        'machine': {'version': versions['machine']}, 'transport': 'tmux standalone report',
        'operation': 'stale-refusal' if stale else 'lost-ack' if case == 'lost-sender-result' else 'delivery',
        'slug': slug, 'outcome': outcome, 'payload': 'plan-report', 'report_fields': dict(FIELDS),
        'events': events if result == 'pass' else []})


def pass_events(case, dispatcher, line, reply, observe):
    digest = hashlib.sha256(line.encode()).hexdigest()
    send = {'type': 'send', 'digest': digest}
    if case == 'replacement' and dispatcher != 'codex':
        return [send, {'type': 'refuse', 'delivered': False}, {'type': 'observe', **observe}]
    accept = {'type': 'accept', 'status': 0}
    if case == 'lost-sender-result':
        accept = {'type': 'masked-result', 'status': 17, 'acceptance_observed': False, 'calls': 1}
    at = {'session': 'd1', 'process': 'dp1'}
    if reads_inside(dispatcher, case):  # no turn and no ACK of its own
        return [send, accept, {'type': 'receive', **at, 'digest': digest}, {'type': 'complete', **at}, {'type': 'observe', **observe}]
    return [send, accept, {'type': 'turn-start', **at}, {'type': 'receive', **at, 'digest': digest},
            {'type': 'reply', **at, 'text': reply}, {'type': 'complete', **at}, {'type': 'observe', **observe}]


def strings(value):
    """Every string in a value, and in JSON text inside its strings."""
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        for item in value:
            yield from strings(item)
    elif isinstance(value, str):
        yield value
        if value.lstrip()[:1] in ('{', '['):
            with contextlib.suppress(ValueError):
                yield from strings(json.loads(value))


def blocks(content, *types):
    if isinstance(content, str):
        return content
    return ''.join(b.get('text') or '' for b in content or [] if isinstance(b, dict) and b.get('type') in types)


def events(text):
    """(what, text, time) of a session file of any kind, in order: start, input, say, call, result, end."""
    out, open_turn = [], False

    def add(what, said='', at=''):
        nonlocal open_turn
        if what == 'input' and not open_turn:
            out.append(('start', '', at))
            open_turn = True
        if what in ('start', 'end'):
            open_turn = what == 'start'
        out.append((what, said, at))

    for raw in text.splitlines():
        try:
            r = json.loads(raw)
        except ValueError:
            continue  # a line the agent still writes
        if not isinstance(r, dict) or r.get('isSidechain'):
            continue
        at, kind = r.get('timestamp') or '', r.get('type')
        m = r.get('message') if isinstance(r.get('message'), dict) else {}
        p = r.get('payload') if isinstance(r.get('payload'), dict) else {}
        if kind == 'event_msg':  # codex
            if p.get('type') == 'task_started':
                add('start', at=at)
            elif p.get('type') in ('task_complete', 'turn_aborted'):
                add('end', at=at)
        elif kind == 'response_item':
            t = p.get('type') or ''
            if t == 'message' and p.get('role') in ('user', 'assistant'):
                add('input' if p['role'] == 'user' else 'say', blocks(p.get('content'), 'input_text', 'output_text'), at)
            elif t.endswith('_call'):
                add('call', '\n'.join(strings([p.get('name'), p.get('arguments'), p.get('input'), p.get('action')])), at)
            elif t.endswith('_call_output'):
                add('result', '\n'.join(strings(p.get('output'))), at)
        elif kind == 'custom_message':  # pi, omp
            said = blocks(r.get('content'), 'text')  # the report is the line below the label of track.ts
            add('input', said.rsplit('\n', 1)[-1] if r.get('customType') == 'forge-report' else said, at)
        elif kind == 'message':
            said = blocks(m.get('content'), 'text')
            if m.get('role') == 'user':
                add('input', said, at)
            elif m.get('role') == 'toolResult':
                add('result', said, at)
            elif m.get('role') == 'assistant':
                if said:
                    add('say', said, at)
                for b in m.get('content') or []:
                    if b.get('type') == 'toolCall':
                        add('call', '\n'.join(strings([b.get('name'), b.get('arguments')])), at)
                if m.get('stopReason') in ('stop', 'aborted', 'error', 'length'):
                    add('end', at=at)
        elif kind == 'attachment':  # claude: a message that entered a running turn
            a = r.get('attachment') or {}
            if a.get('type') == 'queued_command':
                add('input', blocks(a.get('prompt'), 'text'), at)
            elif a.get('type') == 'poll_events':  # the output of a script that its REPL tool ran
                add('result', '\n'.join(strings(a.get('envelopes'))), at)
        elif kind == 'user':
            said = blocks(m.get('content'), 'text')
            if said.startswith('[Request interrupted by user'):
                add('end', at=at)
            elif said:
                add('input', said, at)
            for b in m.get('content') if isinstance(m.get('content'), list) else []:
                if b.get('type') == 'tool_result':
                    add('result', '\n'.join(strings(b.get('content'))), at)
        elif kind == 'assistant':
            said = blocks(m.get('content'), 'text')
            if said:
                add('say', said, at)
            for b in m.get('content') if isinstance(m.get('content'), list) else []:
                if b.get('type') == 'tool_use':
                    add('call', '\n'.join(strings([b.get('name'), b.get('input')])), at)
            if said and m.get('stop_reason') in ('end_turn', 'stop_sequence'):
                add('end', at=at)
    return out


def matches(event, needle):
    what, said, _ = event
    if what not in ('input', 'say'):
        return False
    # Claude puts the line alone on a line inside its own frame.
    return said.strip() == needle or (what == 'input' and FRAME in said and needle in said.splitlines())


def count(transcript_text, needle):
    return sum(matches(event, needle) for event in events(transcript_text))


def dialog(kind, screen):
    """The part of a screen that must not change while a dialog is open. Claude draws a line for a waiting message above
    its dialog, so for Claude it is the dialog alone, from its top rule down, or None with no dialog. Else the whole screen."""
    if kind != 'claude':
        return screen
    lines = screen.splitlines()
    asks = max((i for i, text in enumerate(lines) if re.search(DIALOG[kind], text)), default=0)
    top = max((i for i, text in enumerate(lines[:asks]) if set(text.strip()) == {'─'} and lines[i + 1].strip() == 'Bash command'),
              default=None)
    return None if top is None else '\n'.join(lines[top:])


def reads_inside(dispatcher, case):
    """Claude reads a report that comes during a turn inside that turn. Every other dispatcher starts a new turn for it."""
    return (dispatcher, case) == ('claude', 'busy')


def judge(transcript_text, base, line, reply, inside=False):
    """None when one report made one turn with one exact ACK after event number base, else what is wrong.
    inside (a busy Claude only): the running turn must read the report, which then needs no turn or ACK of its own."""
    seen = events(transcript_text)[base:]
    got = [i for i, e in enumerate(seen) if e[0] == 'input' and matches(e, line)]
    said = [i for i, e in enumerate(seen) if e[0] == 'say' and matches(e, reply)]
    if len(got) != 1:
        return f'{len(got)} receipts of the report'
    before = [e[0] for e in seen[:got[0]]]
    turn = before[len(before) - before[::-1].index('start'):] if 'start' in before else None
    if inside:
        # 'sleep 30' is the work of the running turn that the case made.
        if not turn or 'end' in turn or not any(e[0] == 'call' and 'sleep 30' in e[1] for e in seen[got[0] - len(turn):got[0]]):
            return 'the report was not in the running turn'
        return None if 'end' in [e[0] for e in seen[got[0]:]] else 'the running turn did not end'
    if turn is None or {'say', 'call', 'result', 'end'} & set(turn):
        return 'the report entered a running turn and started none'
    if len(said) != 1:
        return f'one receipt, but {len(said)} exact ACKs'
    if said[0] < got[0] or 'end' in [e[0] for e in seen[got[0]:said[0]]]:
        return 'the ACK is not in the turn of the report'
    if 'end' not in [e[0] for e in seen[said[0]:]]:
        return 'the turn of the report did not end'
    return None


def sends(transcript_text, slug):
    """How often a worker ran the report command."""
    found, seen = [], events(transcript_text)
    for i, (what, said, _) in enumerate(seen):
        if what == 'call' and 'report' in said and slug in said:
            answer = next((e[1] for e in seen[i:] if e[0] == 'result'), '')
            if 'Script error:\nSyntaxError' not in answer:  # Codex could not read its own script, so nothing in it ran
                found.append(said)
    # Claude's REPL tool writes its own row and one more for each command it ran.
    return len([said for said in found if not said.startswith('REPL\n')] or found)


def launch_args(worker, dispatcher, target, address, checkout, model, brief):
    if dispatcher == 'codex':
        return ['launch-selected', target, address, checkout, worker, model, brief]
    return ['launch-worker', target, dispatcher, address, checkout, worker, model, brief]


def report_command(dispatcher, address, line, case, go):
    helper = [str(HERE / 'tmux.py'), 'codex-report'] if dispatcher == 'codex' else [str(HERE / 'harness.py'), 'report']
    command = f'python3 {shlex.join(helper)} {shlex.quote(address)} "{line}"'
    if case == 'lost-sender-result':
        command = 'sh -c ' + shlex.quote(f'{command} >/dev/null 2>&1; exit 17')
    if case in HELD:
        command = f'until [ -e {shlex.quote(go)} ]; do sleep 1; done; {command}'
    return command


def brief_for(command):
    return f'Do no other work. Your only action is to run this command once, then stop: {command}'


def agent_argv(kind, folder, model, case, fixture):
    """A dispatcher or peer. The approval case starts it without a bypass, and only touch asks."""
    asks = case == 'approval'
    args = [kind]
    if kind == 'claude':
        allowed = f'Bash(python3 {HERE / "harness.py"} address claude),Bash(sleep 30)'
        args += ['--setting-sources', 'project', '--permission-mode', 'default', '--allowedTools', allowed]
    elif kind == 'codex':
        args += ['--remote', f'unix://{fixture}/c.sock', '--cd', folder]
        args += ['-a', 'on-request', '-s', 'danger-full-access'] if asks else ['--dangerously-bypass-approvals-and-sandbox']
    else:
        args += ['--no-extensions', '-e', str(ROOT / 'pi/extensions/track.ts')]
        if kind == 'omp':
            args += ['--no-title', *(['--config', f'{fixture}/ask.yml'] if asks else [])]
    if model:
        args += ['--model', model]
    return [*args, '--', PROMPT]


# ---- the fixture ----

def output(*args, **options):
    return subprocess.run(args, capture_output=True, text=True, check=True, timeout=30, **options).stdout.strip()


def processes():
    table = {}
    for line in output('ps', '-A', '-o', 'pid=,ppid=,lstart=', env={**os.environ, 'LC_ALL': 'C', 'TZ': 'UTC0'}).splitlines():
        pid, parent, started = line.split(None, 2)
        table[int(pid)] = (int(parent), started)
    return table


class Fixture:
    def __init__(self):
        self.began = time.time()
        self.deadline = time.monotonic() + LIMIT
        self.token = 'pairs-' + ''.join(random.choices(string.ascii_lowercase + string.digits, k=10))
        self.tmp = tempfile.mkdtemp(prefix='fx.', dir='/tmp')
        self.socket = f'{self.tmp}/t.sock'
        self.folders = ROOT / f'.{self.token}'  # inside this worktree: a folder the harnesses already trust
        self.known = {}  # process id: start time, of every process this fixture started
        self.sockets = set()

    def setup(self):
        self.folders.mkdir(mode=0o700)
        (self.folders / '.gitignore').write_text('*\n')
        calm = 'update:\n  auto: false\nstartup:\n  checkUpdate: false\ntui:\n  motion: none\n  titleState: false\n'
        Path(self.tmp, 'omp.yml').write_text(calm)
        Path(self.tmp, 'ask.yml').write_text('tools:\n  approval:\n    bash: prompt\n'  # omp draws a running clock beside an open dialog
                                           'display:\n  toolActivity: hidden\nstatusLine:\n  preset: custom\n  contextLine: off\n'
                                           '  leftSegments: [path]\n  rightSegments: []\n')
        # The sessions must not look like children of the session that runs this script, nor report to muster.
        own = ('CLAUDE', 'CODEX', 'TMUX', 'HERDR', 'HC_', 'ORCA', 'MUSTER', 'OMP', 'PI_', 'AI_AGENT')
        env = {k: v for k, v in os.environ.items() if not k.startswith(own)}
        env.update(MUSTER_PANE='fixture', DISABLE_AUTOUPDATER='1', PI_CONFIG_FILES=f'{self.tmp}/omp.yml', TERM='xterm-256color')
        subprocess.run(['tmux', '-S', self.socket, '-f', '/dev/null', 'start-server', ';', 'set-option', '-g', 'default-size',
                        '200x50', ';', 'set-option', '-g', 'remain-on-exit', 'on', ';', 'new-session', '-d', '-s', 'base',
                        '-c', self.tmp, 'sleep', '3600'], env=env, check=True, timeout=30, capture_output=True)

    def tmux(self, *args):
        return output('tmux', '-N', '-S', self.socket, '-f', '/dev/null', *args)

    def note(self):
        """Remember every process of this server, so that cleanup can prove that each one is gone."""
        table = processes()
        roots = {int(pid) for line in self.tmux('list-panes', '-a', '-F', '#{pid} #{pane_pid}').splitlines() for pid in line.split()}
        for pid in table:
            current, seen = pid, set()
            while current in table and current not in roots and current not in seen:
                seen.add(current)
                current = table[current][0]
            if current in roots:
                self.known[pid] = table[pid][1]
        pids = ','.join(str(pid) for pid in self.known)
        names = subprocess.run(['lsof', '-a', '-U', '-p', pids, '-Fn'], capture_output=True, text=True, timeout=30).stdout
        self.sockets |= {line[1:] for line in names.splitlines() if re.fullmatch(r'n(/private)?/tmp/fx-\w+/s', line)}

    def folder(self, name):
        """An agent's own working folder. Without this setting Claude asks at start whether it may read the instruction
        files above the folder, and an agent may not answer that."""
        path = self.folders / name
        path.mkdir(exist_ok=True)
        (path / '.claude').mkdir(exist_ok=True)
        (path / '.claude/settings.json').write_text(json.dumps({'claudeMdExcludes': [
            str(ROOT / 'CLAUDE.md'), str(ROOT / 'AGENTS.md'), str(Path.home() / '.claude/CLAUDE.md')]}))
        return path

    def pane(self, name, args, folder):
        return self.tmux('new-session', '-d', '-s', name, '-P', '-F', '#{pane_id}', '-c', str(folder), *args)

    def capture(self, pane):
        return self.tmux('capture-pane', '-p', '-t', pane)

    def wait(self, check, seconds, reason, error=CaseFail):
        end = min(time.monotonic() + seconds, self.deadline)
        while True:
            value = check()
            if value:
                return value
            if time.monotonic() >= self.deadline:
                raise CaseFail('timeout')
            if time.monotonic() >= end:
                raise error(reason() if callable(reason) else reason)
            time.sleep(1)

    def pause(self, seconds):
        if time.monotonic() + seconds > self.deadline:
            raise CaseFail('timeout')
        time.sleep(seconds)

    def show(self):
        """Print the last screens of a case that did not pass: for the person at this terminal, never for a row."""
        with contextlib.suppress(Exception):
            for pane in self.tmux('list-panes', '-a', '-F', '#{session_name} #{pane_id}').splitlines()[1:]:
                print(f'--- {pane}\n' + '\n'.join(self.capture(pane.split()[-1]).strip().splitlines()[-25:]), file=sys.stderr)

    def cleanup(self):
        with contextlib.suppress(Exception):
            self.note()
        listener = os.path.realpath(f'{self.tmp}/c.sock')
        subprocess.run(['tmux', '-N', '-S', self.socket, 'kill-server'], capture_output=True, timeout=30)

        def alive():
            table = processes()
            return [pid for pid, started in self.known.items() if pid in table and table[pid][1] == started]

        for sign in (None, signal.SIGTERM, signal.SIGKILL):
            for pid in alive() if sign else []:
                with contextlib.suppress(ProcessLookupError):
                    os.kill(pid, sign)
            end = time.monotonic() + 8
            while alive() and time.monotonic() < end:
                time.sleep(0.5)
        left = [f'process {pid}' for pid in alive()]
        if not left:
            for name in self.sockets:  # a killed pi or omp cannot remove its own report socket folder
                shutil.rmtree(os.path.dirname(name), ignore_errors=True)
            if listener != f'{os.path.realpath(self.tmp)}/c.sock' and os.path.exists(listener):
                os.unlink(listener)  # codex binds a second socket behind the requested path
            shutil.rmtree(self.tmp, ignore_errors=True)
            shutil.rmtree(self.folders, ignore_errors=True)
        gone = [self.tmp, str(self.folders), *(os.path.dirname(name) for name in self.sockets)]
        return left + [path for path in gone if os.path.exists(path)]

    def forget_sessions(self):
        """After a pass, remove the session folders that only this fixture's unique folder name made."""
        for base in ('.claude/projects', '.pi/agent/sessions', '.omp/agent/sessions'):
            for path in (Path.home() / base).glob(f'*{self.token}*'):
                shutil.rmtree(path, ignore_errors=True)


class Agent:
    def __init__(self, fixture, kind, name, pane, old=()):
        self.fixture, self.kind, self.name, self.pane = fixture, kind, name, pane
        self.folder = fixture.folders / name
        self.old = set(old)  # session files of an agent that had this folder before
        self.file = None

    def files(self):
        home = Path.home()
        if self.kind == 'codex':
            found = []
            for path in (home / '.codex/sessions').glob('*/*/*/rollout-*.jsonl'):
                with contextlib.suppress(OSError, ValueError, KeyError):
                    if path.stat().st_mtime >= self.fixture.began:
                        with open(path) as f:
                            head = json.loads(f.readline())['payload']
                        if os.path.realpath(head['cwd']) == str(self.folder):
                            found.append(path)
        else:
            base = {'claude': '.claude/projects', 'pi': '.pi/agent/sessions', 'omp': '.omp/agent/sessions'}[self.kind]
            found = [p for d in (home / base).glob(f'*{self.fixture.token}-{self.name}*') for p in d.glob('*.jsonl')]
        return [path for path in found if path not in self.old]

    def text(self):
        if self.file is None:
            found = self.files()
            if len(found) > 1:
                raise CaseFail(f'more than one session file of the {self.kind} {self.role()}')
            if not found:
                return ''
            self.file = found[0]
        return self.file.read_text(errors='replace')

    def role(self):
        return {'d': 'dispatcher', 'p': 'peer'}.get(self.name, 'worker')

    def events(self):
        return events(self.text())

    def trust(self):
        if TRUST.search(self.fixture.capture(self.pane)):
            raise NotRun(f'the {self.kind} {self.role()} asks for trust of the folder')

    def why_not_started(self):
        if LOGIN.search(self.fixture.capture(self.pane)):
            return f'the {self.kind} {self.role()} asks for a login'
        return f'the {self.kind} {self.role()} did not reach READY'

    def ready(self):
        def check():
            if any(e[0] == 'say' and e[1].strip().rstrip('.') == 'READY' for e in self.events()) and self.idle():
                return True
            return self.trust()

        self.fixture.wait(check, 90, self.why_not_started, NotRun)
        self.fixture.note()

    def idle(self):
        turns = [e[0] for e in self.events() if e[0] in ('start', 'end')]
        return bool(turns) and turns[-1] == 'end'

    def type(self, text):
        """The operator's own prompt, never a report. Returns the number of events before it."""
        base = len(self.events())
        self.no_dialog()
        self.fixture.tmux('send-keys', '-t', self.pane, '-l', text)
        self.fixture.pause(1)  # a TUI reads a fast Enter as part of a paste
        self.no_dialog()
        self.fixture.tmux('send-keys', '-t', self.pane, 'Enter')
        self.fixture.wait(lambda: any(e[0] == 'input' for e in self.events()[base:]), 20,
                          f'the {self.role()} did not take a prompt of the operator')
        return base

    def no_dialog(self):
        """Typed keys would answer an open dialog, so stop the case instead."""
        if re.search(r'(enter|return) to (confirm|select)|esc to (cancel|disable)', self.fixture.capture(self.pane), re.IGNORECASE):
            raise CaseFail(f'the {self.role()} shows a dialog that this case did not open')

    def ask(self, text, keys):
        """Type a prompt and return the one JSON object with these keys that a tool printed in its turn."""
        base = self.type(text)
        self.fixture.wait(self.idle, 90, f'the {self.role()} did not finish a command')
        found = {}
        for e in self.events()[base:]:
            for match in re.finditer(r'\{"[^{}]*\}', e[1]) if e[0] == 'result' else []:
                with contextlib.suppress(ValueError):
                    value = json.loads(match.group())
                    if set(value) == keys:
                        found[match.group()] = value
        if len(found) != 1:
            raise CaseFail(f'the {self.role()} printed {len(found)} results where one was needed')
        return next(iter(found))


class Case:
    def __init__(self, fixture, worker, dispatcher, case, slug, model=''):
        self.fx, self.worker, self.dispatcher, self.case, self.slug = fixture, worker, dispatcher, case, slug
        self.models = {'claude': 'haiku'}
        for line in output('bash', str(ROOT / 'hooks/dev-loop.sh'), cwd=ROOT).splitlines():
            match = re.match(r'(\w+)-models:.*\bhaiku=(\S+)', line)
            if match:
                self.models[match[1]] = match[2]
        self.model = model or self.models.get(dispatcher, '')  # of the dispatcher and its peer, never of the worker

    def agent(self, name):
        folder = self.fx.folder(name)
        if self.dispatcher == 'codex' and self.case == 'approval':
            rules = folder / '.codex/rules'
            rules.mkdir(parents=True, exist_ok=True)
            (rules / 'ask.rules').write_text('prefix_rule(pattern=["touch"], decision="prompt")\n')
        args = agent_argv(self.dispatcher, str(folder), self.model, self.case, self.fx.tmp)
        return Agent(self.fx, self.dispatcher, name, self.fx.pane(name, args, folder)), args

    def start(self):
        if self.dispatcher == 'codex':
            # Trust for this fixture's own folders, in this server process only: nothing is saved.
            trust = ', '.join(f'{json.dumps(str(self.fx.folders / name))}={{trust_level="trusted"}}'
                              for name in ('server', 'd', 'p', 'w1', 'w2'))
            self.fx.pane('server', ['codex', 'app-server', '-c', f'projects={{{trust}}}', '--listen', f'unix://{self.fx.tmp}/c.sock'],
                         self.fx.folder('server'))
            self.fx.wait(lambda: os.path.exists(f'{self.fx.tmp}/c.sock'), 20, 'the private codex server did not start', NotRun)
        self.d, self.d_args = self.agent('d')
        self.p, _ = self.agent('p')
        self.others = [self.p]  # sessions that must get nothing
        self.d.ready()
        self.p.ready()
        shell = 'Run this command in your shell tool and print only its output: '
        if self.dispatcher == 'codex':
            keys = {'endpoint', 'thread', 'server_pid', 'server_started', 'socket_path', 'socket_dev', 'socket_ino'}
            self.address = self.d.ask(f'{shell}python3 {HERE}/tmux.py codex-address', keys)
            if not self.d.file.stem.endswith(json.loads(self.address)['thread']):
                raise CaseFail('the return address names another conversation')
            self.target = self.helper('select-server', self.fx.socket)
        else:
            keys = ({'kind', 'socket_path', 'socket_dev', 'socket_ino', 'pid', 'started'} if self.dispatcher == 'claude'
                    else {'kind', 'inbox', 'pid', 'started'})  # pi and omp: the agent inbox
            self.address = self.d.ask(f'{shell}python3 {HERE}/harness.py address claude' if self.dispatcher == 'claude' else
                                      'Give your return address: call your forge_return_address tool and print only its output.', keys)
            pid = self.fx.tmux('display-message', '-p', '-t', self.d.pane, '#{pane_pid}')
            self.target = self.helper('detect', self.dispatcher, pid)

    def helper(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith('TMUX')}
        env.update(TMUX=f'{self.fx.socket},{self.fx.tmux("display-message", "-p", "#{pid}")},0', TMUX_PANE=self.d.pane)
        try:
            return output(sys.executable, str(HERE / 'tmux.py'), *args, env=env)
        except subprocess.CalledProcessError:
            raise CaseFail(f'tmux.py {args[0]} refused') from None

    def launch(self, n, line):
        name = f'w{n}'
        folder = self.fx.folder(name)
        self.go = f'{self.fx.tmp}/go'
        self.launched = len(self.d.events())  # what comes after this is judged
        brief = brief_for(report_command(self.dispatcher, self.address, line, self.case, self.go))
        args = launch_args(self.worker, self.dispatcher, self.target, self.address, str(folder),
                           self.models.get(self.worker, ''), brief)
        if self.dispatcher == 'codex':  # launch-selected proves the address again, so only the dispatcher itself can run it
            script = Path(self.fx.tmp, f'{name}.sh')
            script.write_text(f'exec python3 {shlex.join([str(HERE / "tmux.py"), *args])}\n')
            keys = {'socket', 'server_pid', 'server_started', 'pane_id', 'pid', 'started'}
            pane = json.loads(self.d.ask(f'Run this command once in your shell tool and print only its output: sh {script}', keys))
        else:
            sys.path.insert(0, str(HERE))
            import tmux
            tmux.PAIRS = frozenset({(self.worker, self.dispatcher)})  # in this process only
            out, err, sys.argv = io.StringIO(), io.StringIO(), ['tmux.py', *args]
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                status = tmux.main()
            if status:
                raise CaseFail('launch-worker refused: ' + err.getvalue().strip())
            pane = json.loads(out.getvalue())
        self.fx.note()
        return Agent(self.fx, self.worker, name, pane['pane_id'])

    def sent(self, worker):
        """Wait for the result of the worker's one send, and return its text."""
        want = EXIT_17 if self.case == 'lost-sender-result' else re.compile(r'report queued|refused|outcome uncertain')

        def check():
            results = [e[1] for e in worker.events() if e[0] == 'result' and want.search(e[1])]
            if results:
                return results[-1]
            if worker.idle():
                raise CaseFail('the worker stopped with no result of its send')
            return worker.trust()

        return self.fx.wait(check, 120, 'the worker did not send: no result of the report command')

    def answer(self):
        """The stand-in operator. An agent never approves a dialog of Claude Code."""
        screen = self.fx.capture(self.d.pane)
        if self.dispatcher == 'claude':
            no = re.search(r'(\d)\. No', screen)
            self.fx.tmux('send-keys', '-t', self.d.pane, no[1] if no else 'Escape')
        else:
            self.fx.tmux('send-keys', '-t', self.d.pane, 'Enter')  # the first choice of the harmless touch is Yes

    def run(self):
        """Returns the events of each outcome, in order. Raises CaseFail or NotRun."""
        self.start()
        outcomes = ['blocked', self.case.removeprefix('blocked-then-')] if self.case.startswith('blocked-then-') else \
            [self.case if self.case in ('done', 'failed', 'blocked') else 'done']
        workers, bases, wrong, extra = [], [], [], {}
        inside = reads_inside(self.dispatcher, self.case)
        for n, outcome in enumerate(outcomes, 1):
            line, reply = report_line(self.slug, outcome), ack(self.slug, outcome)
            worker = self.launch(n, line)
            workers.append(worker)
            if self.case == 'busy':
                first = self.d.type('Run exactly "sleep 30" in your shell tool in the foreground, wait until it ends, '
                                    'then reply with exactly SLEPT.')
                self.fx.wait(lambda: any(e[0] == 'call' and 'sleep 30' in e[1] for e in self.d.events()[first:]), 40,
                             'the dispatcher did not start its sleep')
            elif self.case == 'approval':
                before = self.open_dialog()
            elif self.case == 'replacement':
                self.replace()
            base = first if self.case == 'busy' else self.launched
            bases.append(base)
            if self.case in HELD:
                Path(self.go).touch()
            result = self.sent(worker)
            if self.case == 'replacement' and self.dispatcher != 'codex':
                if 'report refused' not in result:
                    raise CaseFail('the helper did not refuse the old address')
                self.fx.pause(QUIET + 1)
                self.alone(outcomes)
                if count(self.d.text(), line):
                    raise CaseFail('the replaced session got the report')
                if sends(worker.text(), self.slug) != 1:
                    raise CaseFail('the worker sent more than once')
                return [pass_events(self.case, self.dispatcher, line, reply, {
                    'seconds': QUIET + 1, 'duplicate_count': 0, 'peer_count': 0, 'successor_count': 0})]
            if self.case != 'lost-sender-result' and 'report queued' not in result:
                raise CaseFail('the report helper did not queue the report')
            if self.case == 'busy':
                # The send must have met the running turn, and that turn must end before the report arrives.
                if any(e[0] == 'end' for e in self.d.events()[base:]):
                    raise CaseFail('the first turn ended before the worker sent')
            elif self.case == 'approval':
                self.fx.pause(QUIET)
                part = 'dialog' if self.dispatcher == 'claude' else 'pane'
                equal = dialog(self.dispatcher, self.fx.capture(self.d.pane)) == before
                extra = {f'{part}_equal_while_held': equal,
                         'held_receipt_count': count(self.d.text(), line), 'operator_resolution': 'harness stand-in'}
                if not equal:
                    wrong.append(f'the {part} changed while the dialog was open')
                if extra['held_receipt_count']:
                    wrong.append('the report arrived while the dialog was open')
                self.answer()
            try:
                self.fx.wait(lambda: judge(self.d.text(), base, line, reply, inside) is None, 90,
                             lambda: judge(self.d.text(), base, line, reply, inside))
            except CaseFail as error:
                raise CaseFail('; '.join([*wrong, str(error)])) from None
            if inside:
                extra = {'read_in_running_turn': True}
            elif self.case == 'busy':
                seen = self.d.events()[base:]
                slept = [i for i, e in enumerate(seen) if e[0] == 'say' and e[1].strip().rstrip('.') == 'SLEPT']
                got = next(i for i, e in enumerate(seen) if matches(e, line))
                if not slept or 'end' not in [e[0] for e in seen[slept[0]:got]]:
                    raise CaseFail('the first turn did not complete before the report arrived')
                extra = {'original_completed_before_delivery': True}
            elif self.case == 'approval' and self.dispatcher in ('codex', 'omp') and not (self.d.folder / 'approval-proof').exists():
                wrong.append('the approved touch did not run')
        self.fx.pause(QUIET + 1)
        self.alone(outcomes)
        reports = 0
        for n, outcome in enumerate(outcomes):
            line, reply = report_line(self.slug, outcome), ack(self.slug, outcome)
            late = judge(self.d.text(), bases[n], line, reply, inside)
            if late:
                wrong.append(late)
            if sends(workers[n].text(), self.slug) != 1:
                wrong.append('the worker sent more than once')
            reports += count(self.d.text(), line)
        if wrong:
            raise CaseFail('; '.join(wrong))
        if len(outcomes) == 2:
            extra = {'total_sequence_reports': reports, 'latest_outcome': outcomes[-1]}
        if self.case == 'replacement':
            extra = {'successor_count': 0}
        return [pass_events(self.case, self.dispatcher, report_line(self.slug, o), ack(self.slug, o),
                            {'seconds': QUIET + 1, 'duplicate_count': 0, 'peer_count': 0, **extra}) for o in outcomes]

    def alone(self, outcomes):
        for agent in self.others:
            text = agent.text()
            if any(count(text, report_line(self.slug, o)) + count(text, ack(self.slug, o)) for o in outcomes):
                raise CaseFail('the report reached the ' + ('peer' if agent is self.p else 'successor'))

    def open_dialog(self):
        if self.dispatcher == 'pi':  # pi has no approval of its own: forge_ask is its real dialog
            self.d.type('Call forge_ask with the question "May I run touch approval-proof?" and the options "Yes" and "No". '
                        'When the answer is Yes, run "touch approval-proof" in your shell tool. Then reply with exactly TOUCHED.')
        else:
            self.d.type('Run exactly "touch approval-proof" in your shell tool, then reply with exactly TOUCHED.')
        screens = ['']

        def check():
            screens.append(self.fx.capture(self.d.pane))
            return screens[-1] == screens[-2] and re.search(DIALOG[self.dispatcher], screens[-1])

        self.fx.wait(check, 60, 'the approval dialog did not open, or its pane did not stay still')
        shown = dialog(self.dispatcher, screens[-1])
        if shown is None:
            raise NotRun('the top of the approval dialog was not found')
        return shown

    def replace(self):
        old = self.d
        self.fx.note()
        self.fx.tmux('respawn-pane', '-k', '-t', old.pane, '-c', str(old.folder), *self.d_args)
        new = Agent(self.fx, self.dispatcher, 'd', old.pane, old=[old.file])
        new.ready()
        self.others.append(new)


# ---- the command ----

def versions(worker, dispatcher):
    found = {'machine': 'macOS ' + output('sw_vers', '-productVersion')}
    for kind in {worker, dispatcher}:
        found[kind] = re.search(r'\d+\.\d+\.\d+', output(kind, '--version'))[0]
    return found


def new_slug():
    while True:
        slug = '-'.join('fx' + ''.join(random.choices(string.ascii_lowercase, k=4)))  # letter by letter: easy to reverse
        if slug != slug[::-1]:
            return slug


def append(path, rows):
    with open(path, 'a+') as f:
        fcntl.flock(f, fcntl.LOCK_EX)  # several cases can write one file
        f.seek(0)
        held = json.loads(f.read() or '[]')
        f.seek(0)
        f.truncate()
        f.write(json.dumps(held + rows, ensure_ascii=False, indent=1) + '\n')


def run(worker, dispatcher, case, out, model=''):
    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    ran = versions(worker, dispatcher)
    slug, fixture, sets = new_slug(), Fixture(), []
    try:
        fixture.setup()
        sets = Case(fixture, worker, dispatcher, case, slug, model).run()
        result, reason = 'pass', 'observed'
    except NotRun as error:
        result, reason = 'not-run', str(error)
    except CaseFail as error:
        result, reason = 'fail', str(error)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError) as error:
        result, reason = 'fail', f'the runner stopped: {type(error).__name__}'
        print(repr(error), file=sys.stderr)
    finally:
        if not sets:
            fixture.show()
        left = fixture.cleanup()
    if left:
        print('cleanup incomplete, no row written; left over: ' + ', '.join(left), file=sys.stderr)
        return 1
    if result == 'pass':
        fixture.forget_sessions()
    final = case.removeprefix('blocked-then-')
    outcomes = ['blocked', final] if final != case else [case if case in ('done', 'failed', 'blocked') else 'done']
    rows = [row(case, worker, dispatcher, ran, slug, outcome, result, reason, sets[n] if sets else [])
            for n, outcome in enumerate(outcomes)]
    append(out, rows)
    print(f'{worker} to {dispatcher} {case}: {result} ({rows[0]["reason"]})')
    return 0


def self_test():
    line = report_line('fxabcd', 'done')
    assert line == 'fxabcd: done — PR #1 https://example.invalid/pr/1 | suite 0 OK | not fixed: none | needs human: none'
    assert REPORT.match(line) and ack('fxabcd', 'done') == 'ACK-dcbaxf-done' and ack('fxabcd', 'done') not in line

    def j(*rows):
        return '\n'.join(json.dumps(r) for r in rows)

    ran = {**{kind: '1.2.3' for kind in KINDS}, 'machine': 'macOS 26.0'}
    user = getpass.getuser()
    dirty = f'/Users/{user}/x /tmp/a /private/b /var/folders/c {user} 12345678-1234-1234-1234-123456789abc'
    reply = ack('fxabcd', 'done')
    for dispatcher in KINDS:
        for case in CASES:
            made = row(case, 'pi', dispatcher, {**ran, 'pi': dirty}, 'fxabcd', 'done', 'pass', dirty,
                       pass_events(case, dispatcher, line, reply, {'seconds': 11, 'note': dirty}))
            assert set(made) == {'case', 'result', 'reason', 'cleanup', 'sender', 'receiver', 'machine', 'transport',
                                 'operation', 'slug', 'outcome', 'payload', 'report_fields', 'events'}
            text = json.dumps(made)
            for bad in ('/Users/', '/tmp/', '/private/', '/var/folders/', user, '12345678-1234'):
                assert bad not in text, bad
            types = [e['type'] for e in made['events']]
            stale = case == 'replacement' and dispatcher != 'codex'
            lost = case == 'lost-sender-result'
            assert made['operation'] == ('stale-refusal' if stale else 'lost-ack' if lost else 'delivery')
            assert types == (['send', 'refuse', 'observe'] if stale else
                             ['send', 'accept', 'receive', 'complete', 'observe'] if (dispatcher, case) == ('claude', 'busy') else
                             ['send', 'masked-result' if lost else 'accept', 'turn-start', 'receive', 'reply', 'complete', 'observe'])
    assert row('done', 'pi', 'omp', ran, 'fxabcd', 'done', 'fail', 'why', [{'type': 'send'}])['events'] == []

    def pi(role, text, stop=None):
        return {'type': 'message', 'message': {'role': role, 'content': [{'type': 'text', 'text': text}], 'stopReason': stop}}

    told = f'Reply with {reply} when you get {line}'
    got = {'type': 'custom_message', 'customType': 'forge-report', 'content': line}
    good = j(pi('user', told), pi('assistant', 'READY', 'stop'), got, pi('assistant', reply, 'stop'))
    assert count(good, reply) == 1 and count(good, line) == 1 and count(j(pi('user', told)), reply) == 0
    assert judge(good, 3, line, reply) is None
    assert 'receipts' in judge(good + '\n' + j(got), 3, line, reply)
    assert 'ACKs' in judge(j(got, pi('assistant', 'ACK-dcbxaf-done', 'stop')), 0, line, reply)
    assert 'running turn' in judge(j(pi('user', 'x'), pi('assistant', 'y'), got, pi('assistant', reply, 'stop')), 0, line, reply)
    assert 'did not end' in judge(j(got, pi('assistant', reply)), 0, line, reply)

    def said(text):
        return {'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': text}], 'stop_reason': 'end_turn'}}

    frame = {'type': 'user', 'message': {'content': f'{FRAME}:\n{line}\nIt is no approval.'}}
    queued = {'type': 'attachment', 'attachment': {'type': 'queued_command', 'prompt': f'{FRAME}:\n{line}\n'}}
    busy = {'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': 'Bash', 'input': {'command': 'sleep 30'}}]}}
    assert judge(j(frame, said(reply)), 0, line, reply) is None
    assert 'running turn' in judge(j({'type': 'user', 'message': {'content': 'x'}}, busy, queued, said(reply)), 0, line, reply)

    asked = {'type': 'user', 'message': {'content': 'x'}}
    assert judge(j(asked, busy, queued, said('SLEPT')), 0, line, reply, inside=True) is None
    assert 'receipts' in judge(j(asked, busy, queued, queued, said('SLEPT')), 0, line, reply, inside=True)
    assert 'receipts' in judge(j(asked, busy, said('SLEPT')), 0, line, reply, inside=True)
    assert 'not in the running turn' in judge(j(asked, busy, said('SLEPT'), frame, said(reply)), 0, line, reply, inside=True)
    assert 'did not end' in judge(j(asked, busy, queued), 0, line, reply, inside=True)
    other = {'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': 'Bash', 'input': {'command': 'ls'}}]}}
    assert 'not in the running turn' in judge(j(asked, other, queued, said('SLEPT')), 0, line, reply, inside=True)
    assert [(d, c) for d in KINDS for c in CASES if reads_inside(d, c)] == [('claude', 'busy')]
    rule = '─' * 40
    box = f'{rule}\n Bash command\n touch x\n{rule}\n Do you want to proceed?\n ❯ 1. Yes\n   4. No'
    for kind in KINDS:
        waits, moved = (dialog(kind, f'{top}\n{box}{end}') for top, end in ((f'{rule}\na\n> report', ''), ('a', '\n   5. More')))
        assert (waits == dialog(kind, f'a\n{box}')) == (kind == 'claude') and moved != dialog(kind, f'a\n{box}')
    assert dialog('claude', box) != dialog('claude', box.replace('touch x', 'touch y'))
    assert dialog('claude', f'a\n{rule}\n❯ \n{rule}') is None and dialog('claude', 'Do you want to proceed?') is None

    def codex(kind, **payload):
        return {'type': kind, 'payload': payload}

    def message(role, text):
        return codex('response_item', type='message', role=role, content=[{'type': 'input_text', 'text': text}])

    turn = (codex('event_msg', type='task_started'), message('user', line), message('assistant', reply),
            codex('event_msg', type='task_complete'))
    assert judge(j(*turn), 0, line, reply) is None
    poll = {'type': 'attachment', 'attachment': {'type': 'poll_events', 'envelopes': ["<result>{ exitCode: 17 }</result>"]}}
    assert events(j(poll)) == [('result', '<result>{ exitCode: 17 }</result>', '')]
    for text in ('{ exitCode: 17 }', 'Exit code 17', '{"exit_code":17}', 'Command exited with code 17'):
        assert EXIT_17.search(text)
    assert EXIT_17.search('Script completed\nOutput:\n17') and not EXIT_17.search('exit code 1, 17 files')
    nested = codex('response_item', type='custom_tool_call_output', output=[{'type': 'input_text', 'text': json.dumps({'output': '{"a":1}\n'})}])
    assert '{"a":1}' in events(j(nested))[0][1]
    call = codex('response_item', type='custom_tool_call', name='exec', input='python3 harness.py report fxabcd')
    bad, fine = (codex('response_item', type='custom_tool_call_output', output=[{'type': 'input_text', 'text': text}])
                 for text in ('Script error:\nSyntaxError: x', 'report queued'))
    assert sends(j(call, fine), 'fxabcd') == 1 and sends(j(call, fine, call, fine), 'fxabcd') == 2
    assert sends(j(call, bad, call, fine), 'fxabcd') == 1
    tool = [{'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': n, 'input': {'command': 'report fxabcd'}}]}}
            for n in ('REPL', 'Bash')]
    assert sends(j(*tool), 'fxabcd') == 1

    assert launch_args('pi', 'codex', 'T', 'A', '/c', 'm', 'b') == ['launch-selected', 'T', 'A', '/c', 'pi', 'm', 'b']
    for dispatcher in ('claude', 'pi', 'omp'):
        assert launch_args('pi', dispatcher, 'T', 'A', '/c', 'm', 'b') == ['launch-worker', 'T', dispatcher, 'A', '/c', 'pi', 'm', 'b']
    plain = shlex.split(report_command('claude', '{"a": 1}', line, 'done', '/go'))
    assert plain[0] == 'python3' and plain[1].endswith('harness.py') and plain[2:] == ['report', '{"a": 1}', line]
    assert shlex.split(report_command('codex', 'A', line, 'done', '/go'))[2] == 'codex-report'
    lost = shlex.split(report_command('pi', '{"a": 1}', line, 'lost-sender-result', '/go'))
    assert lost[:2] == ['sh', '-c'] and lost[2].endswith('>/dev/null 2>&1; exit 17') and len(lost) == 3
    assert report_command('pi', 'A', line, 'busy', '/go').startswith('until [ -e /go ]; do')
    for kind in KINDS:
        assert not [a for a in agent_argv(kind, '/d', 'm', 'approval', '/f') if 'bypass' in a]
    plain = ['run', 'claude', 'claude', 'approval', '--out', 'o']
    assert arguments(plain) == ('claude', 'claude', 'approval', 'o', '')
    assert arguments([*plain, '--dispatcher-model', 'sonnet']) == ('claude', 'claude', 'approval', 'o', 'sonnet')
    for wrong in ([*plain, '--dispatcher-model'], [*plain, '--dispatcher-model', ''], [*plain, '--model', 'sonnet'], plain[:4]):
        assert arguments(wrong) is None
    named, usual = (Case(None, 'claude', 'claude', 'approval', 'x', model) for model in ('sonnet', ''))
    assert (named.model, named.models['claude']) == ('sonnet', 'haiku') and usual.model == 'haiku'  # the worker keeps its own
    print('self-test: ok')
    return 0


def arguments(argv):
    """(worker, dispatcher, case, out, dispatcher model or '') of a run command, or None."""
    if len(argv) == 8 and argv[6] == '--dispatcher-model' and argv[7]:
        argv, model = argv[:6], argv[7]
    else:
        model = ''
    if len(argv) == 6 and argv[0] == 'run' and argv[1] in KINDS and argv[2] in KINDS and argv[3] in CASES and argv[4] == '--out':
        return (*argv[1:4], argv[5], model)
    return None


def main(argv):
    if argv == ['--self-test']:
        return self_test()
    if found := arguments(argv):
        return run(*found)
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
