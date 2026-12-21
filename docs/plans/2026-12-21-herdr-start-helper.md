# Stage 3c-forge, first part: a herdr start that types nothing, and start-argument probes

Goal: forge gets `multiplexers/harness.py herdr-start`, which starts an agent in a new herdr TUI tab by herdr's socket method `layout.apply`, so the agent is the pane's own program and nothing is typed; and one live task shows, for claude, pi and omp, whether a first prompt given as the start argument (a plain line and a slash line) is taken. Plan B (the second part of stage 3c-forge) moves the multiplexer files and Home onto both; this plan changes no multiplexer file, no Home file and nothing under `engine/`.

**Design:** `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`

Branch: `chore/herdr-start-helper`

Whole-feature verify: `python3 multiplexers/harness_test.py && bash hooks/multiplexers.test.sh`

## What every task must know

- **Repository and order.** The repository is `/Users/jasonrosoff/Code/forge`. This branch starts from `main` as it is now (debf8e57, after plan Stage 3c-engine, PR #834). PR #831 (`feat/codex-server-start-forge`, stage 3b forge side) is not merged, and this plan needs nothing of it: not `multiplexers/codex-start.sh`, not its text in `multiplexers/`. PR #831 also edits `multiplexers/harness.py` (its `main()` error handler and `report`). If `main` moved before this branch merges, rebase onto it and keep both changes: the `herdr-start` branch at the top of `main()` and #831's handler and report.
- Read `AGENTS.md`. This plan names code by function, test and phrase, never by line number.
- **Rules from `AGENTS.md`:**
  - The forge side and the engine never import each other: `herdr-start` copies the engine's pattern, it does not import it.
  - Write the test first, run it, and see it fail.
  - Use `GLOSSARY.md` words. Say "run", never "card", in new prose. Say "multiplexer", never "host". Never say "mailbox". `bash hooks/glossary.test.sh <path>` checks one file.
- **Each task ends green:** `python3 multiplexers/harness_test.py`, `bash hooks/multiplexers.test.sh`, `bash hooks/glossary.test.sh`.
- **Record line.** After each task's own commit, append one line at the end of `## Deviations` in the design and commit it alone as `Record stage 3c-forge task <T>`. The record numbers are the stage's, not this plan's: Task 1 writes `T2`, Task 2 writes `T3`. Keep these prefixes exactly: plan B reads the `- Stage 3c-forge T3 ` line for its start-argument set, checks that both lines exist before it starts, and writes T1 and T4 to T7 itself.

  `- Stage 3c-forge T<T> commit <short sha> — deviation: <what differed from this task's text, or none> — not fixed: <what is left, or none>`

  Task 2's line also holds `start argument: claude=<pass|not shown>, pi=<pass|not shown>, omp=<pass|not shown>`.
- **Start-argument set.** `P` (the passed set) is the kinds whose value in the T3 line is `pass`; `NP` is the others of claude, pi and omp. Codex is not in either set: it takes its first prompt as its start argument everywhere since 3b. Plan B uses P and NP; this plan only records them.
- **Live rules (Task 2 only):**
  - If "Hooks need review", a folder-trust dialog or any other dialog opens, decline it once (`hc keys <name> esc`, the person stand-in's one press, for a claude trust dialog; else press nothing), record it, and stop that case: its result is "not shown". Never answer a dialog any other way. Do not ask the human mid-run more than once.
  - Only terminals of this task's own `hc run` names; each is killed and removed at the end.
  - The flags that load no extensions, tools, context files or session stay on every start.
  - Never print an environment value.
  - Never change `~/.codex`.
  - Never start a herdr server, and never run `herdr-app do <command>`.
- **Learnings followed** (`docs/learnings.md`):
  - "direct-start-herdr": walk every identity check when a tree changes; ask what a lookup answers when the thing is gone; repeat a live start case.
  - "direct-start-herdr-app": compare environments by key names only.
  - "codex-server-client": a socket path that exists is no proof of a live server.
- **Decisions followed:**
  - the human's decisions on the stage 3c reviews (2026-12-21): one early live task decides each kind's start argument;
  - the design (six operations, origin, Migration).

## Task 1

**`harness.py herdr-start`: start an agent in a new herdr tab with nothing typed**

- **Exists because:** on herdr TUI, `multiplexers/herdr.md` starts an agent with `herdr agent start` and then types its first prompt with `herdr agent prompt`, and starts reviewers with `herdr pane run`, which types a line into a shell. `herdr agent start` cannot be kept: it needs "an existing pane at an interactive shell prompt" (`herdr agent start --help`, herdr 0.9.5) and runs the canonical executable. herdr's socket method `layout.apply` makes a pane whose own program is the argv (proved live 2026-12-21, herdr 0.9.5; the engine's `herdr.make`). The forge side may not import the engine.
- **Model:** sonnet
- **Files:** `multiplexers/harness.py`, `multiplexers/harness_test.py`
- **Interfaces taken/given:**
  - Gives `python3 harness.py herdr-start [--session <name>] <workspace> <cwd> <label> -- <argv>…`:
    - prints the pane id and exits 0;
    - exit 1 prints `start refused: <reason>` (nothing made);
    - exit 2 prints `start uncertain: …` (the tab may exist; never start again on a guess).
  - Request: `{"id","method":"layout.apply","params":{"workspace_id","tab_label":<label>,"focus":false,"root":{"type":"pane","command":[*HERDR_WRAP,*argv],"cwd","label":<label>}}}`. No `env`: forge sets none.
  - The answer's `result.layout.root.pane_id` is the pane. An error names herdr's `code` only, because its message may quote the params.
  - Pattern: the engine's `herdr.api`/`make`/`socket_path` (read, not imported) and `start_line`'s wrapper.
- **Steps, test first:**
  1. In `harness_test.py`, add `import socket` after `import shutil`, then:

     ```python
     class FakeHerdr:
         """herdr's socket for one request: it records the JSON line it got and answers answer(request): bytes, or None to
         close with no answer."""

         def __init__(self, test, answer):
             self.root = tempfile.mkdtemp(dir='/tmp')
             self.path, self.got = self.root + '/s', []
             self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
             try:
                 self.server.bind(self.path)
             except PermissionError:
                 self.close()
                 test.skipTest('this sandbox refuses a Unix socket')
             self.server.listen(1)
             threading.Thread(target=self.serve, args=(answer,), daemon=True).start()

         def serve(self, answer):
             conn, _ = self.server.accept()
             with conn:
                 request = json.loads(conn.makefile('rb').readline())
                 self.got.append(request)
                 out = answer(request)
                 if out is not None:
                     conn.sendall(out)

         def close(self):
             self.server.close()
             shutil.rmtree(self.root, ignore_errors=True)


     def made(pane):
         return lambda request: json.dumps({'id': request['id'], 'result': {'layout': {'root': {'pane_id': pane}}}}).encode() + b'\n'


     class HerdrStartTest(unittest.TestCase):
         ARGV = ['claude', '--model', 'sonnet', '--', 'Read .forge-brief.md']

         def herdr(self, answer):
             fake = FakeHerdr(self, answer)
             self.addCleanup(fake.close)
             status = patch.object(harness, 'command', return_value=json.dumps({'socket': fake.path}))
             self.command = status.start()
             self.addCleanup(status.stop)
             return fake

         def test_one_layout_apply_runs_the_argv_as_the_panes_own_program(self):
             fake = self.herdr(made('w1:p3'))
             self.assertEqual(harness.herdr_start('w1', '/tmp/c', 'build-x', self.ARGV), 'w1:p3')
             (request,) = fake.got
             self.assertEqual(request['method'], 'layout.apply')
             self.assertEqual(request['params'], {'workspace_id': 'w1', 'tab_label': 'build-x', 'focus': False, 'root': {
                 'type': 'pane', 'command': [*harness.HERDR_WRAP, *self.ARGV], 'cwd': '/tmp/c', 'label': 'build-x'}})
             self.command.assert_called_once_with('herdr', 'status', 'server', '--json')

         def test_a_named_session_asks_its_own_server(self):
             self.herdr(made('w1:p3'))
             harness.herdr_start('w1', '/tmp/c', 'build-x', self.ARGV, session='fx3c-ab12cd')
             self.command.assert_called_once_with('herdr', '--session', 'fx3c-ab12cd', 'status', 'server', '--json')

         def test_an_error_is_a_refusal_by_its_code_only(self):
             self.herdr(lambda r: json.dumps({'id': r['id'], 'error': {'code': 'workspace_not_found', 'message': 'SECRET'}}).encode() + b'\n')
             with self.assertRaises(ValueError) as caught:
                 harness.herdr_start('w1', '/tmp/c', 'build-x', self.ARGV)
             self.assertIn('workspace_not_found', str(caught.exception))
             self.assertNotIn('SECRET', str(caught.exception))

         def test_no_answer_or_another_id_after_the_send_is_uncertain(self):
             for answer in (lambda r: None, lambda r: b'{"id": "other", "result": {}}\n'):
                 with self.subTest(answer):
                     self.herdr(answer)
                     with self.assertRaises(harness.StartUncertain):
                         harness.herdr_start('w1', '/tmp/c', 'build-x', self.ARGV)

         def test_no_server_or_no_socket_is_a_refusal(self):
             for status, why in ((json.dumps({'socket': '/tmp/none-such-herdr/s'}), 'no server'), ('not json', 'names no socket')):
                 with self.subTest(why), patch.object(harness, 'command', return_value=status):
                     with self.assertRaisesRegex(ValueError, why):
                         harness.herdr_start('w1', '/tmp/c', 'build-x', self.ARGV)

         def test_bad_arguments_ask_nothing(self):
             with patch.object(harness, 'command', side_effect=AssertionError('asked herdr')):
                 for args in (('', '/tmp/c', 'x', self.ARGV), ('w1', 'rel', 'x', self.ARGV), ('w1', '/tmp/c', '', self.ARGV),
                              ('w1', '/tmp/c', 'x', [])):
                     with self.subTest(args), self.assertRaisesRegex(ValueError, 'invalid arguments'):
                         harness.herdr_start(*args)

         def run_main(self, *args):
             out, err = io.StringIO(), io.StringIO()
             with patch.object(sys, 'argv', ['harness.py', 'herdr-start', *args]), contextlib.redirect_stdout(out), \
                     contextlib.redirect_stderr(err):
                 code = harness.main()
             return code, out.getvalue(), err.getvalue()

         def test_main_prints_the_pane_or_why_not(self):
             with patch.object(harness, 'herdr_start', return_value='w1:p3') as start:
                 self.assertEqual(self.run_main('--session', 's1', 'w1', '/tmp/c', 'build-x', '--', *self.ARGV), (0, 'w1:p3\n', ''))
                 start.assert_called_once_with('w1', '/tmp/c', 'build-x', self.ARGV, 's1')
                 code, _, err = self.run_main('w1', '/tmp/c', 'build-x', *self.ARGV)  # no "--"
                 self.assertEqual(code, 1)
                 self.assertIn('start refused: usage', err)
             with patch.object(harness, 'herdr_start', side_effect=harness.StartUncertain('build-x')):
                 code, out, err = self.run_main('w1', '/tmp/c', 'build-x', '--', *self.ARGV)
                 self.assertEqual((code, out), (2, ''))
                 self.assertIn('start uncertain', err)
             with patch.object(harness, 'herdr_start', side_effect=ValueError('herdr refused: workspace_not_found')):
                 code, _, err = self.run_main('w1', '/tmp/c', 'build-x', '--', *self.ARGV)
                 self.assertEqual((code, err), (1, 'start refused: herdr refused: workspace_not_found\n'))
     ```

     Run `python3 multiplexers/harness_test.py` and see it fail.
  2. In `harness.py`, add `import socket` (sorted). Update the module docstring's first line to "…, and a herdr start that types nothing." After `CONTROL`, add:

     ```python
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
         if not workspace or not label or not os.path.isabs(cwd) or not argv:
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
             raise ValueError(f"herdr refused: {(error.get('code') if isinstance(error, dict) else None) or 'no result'}")
         try:
             return got['result']['layout']['root']['pane_id']
         except (KeyError, TypeError):
             raise StartUncertain(label) from None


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
     ```

     In `main()`, right after `kind = …` and before its `try:`, add `if kind == 'herdr-start':` / `return herdr_main(sys.argv[2:])`.
  3. Run the verify and `bash hooks/multiplexers.test.sh`. Commit as "harness.py herdr-start: a herdr tab whose program is the agent", then write the record line `- Stage 3c-forge T2 …`.

**Verify:** `python3 multiplexers/harness_test.py`

## Task 2

**Start-argument probes: whether claude, pi and omp take a first prompt and a slash line given as the start argument**

- **Exists because:** plan B (its multiplexer-file and Home tasks) would move the first prompt of claude, pi and omp from typed input (hc's `--task`, `herdr agent prompt`) to the start argument after `--`, for /forge:plan (a plain line: "Read .forge-brief.md in this folder, delete it, then follow it."), for /forge:start (a slash line: `/forge:start …`, `/skill:start …`) and for reviewers (a plain line). No record shows that each kind takes either from its start argument: `claude --help` shows `claude [options] [command] [prompt]`, `pi --help` `pi [options] [--] [@files...] [messages...]` and "Interactive mode with initial prompt", `omp --help` `MESSAGES`, and none says whether a slash line there runs as a command or skill, or how `omp`'s parser (`omp [COMMAND]`) reads `--`. This one live task decides each kind once, before any file moves.
- **Model:** sonnet
- **Files:** `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md` (its `## Deviations` only)
- **Interfaces taken/given:**
  - Takes nothing of Task 1.
  - Gives the start-argument set (see "What every task must know") in this task's record line, which must hold exactly this part: `start argument: claude=<pass|not shown>, pi=<pass|not shown>, omp=<pass|not shown>`. A kind is `pass` only when both its cases pass. The line is the record plan B reads; `docs/plans/` is removed before merge, so no other file carries it.
- **Names:**
  - `S=$(mktemp -d /tmp/fx3c.XXXXXX) && chmod 700 "$S"`, written out literally wherever `<S>` stands below.
  - `<random>` = `$(printf %s "$S" | shasum | cut -c1-6)`; `<rev>` = `<random>` reversed (`printf %s <random> | rev`).
- **Rules:** the live rules above. Each case is one model turn: its start argument, and nothing sent after it. Only `$S` and these names. Never print an environment value. A terminal is named `fx3c-<random>-<kind>-<case>` and nothing else is touched. At most two attempts per case. Nothing is sent to a terminal after its start, except the one Esc of a declined claude trust dialog.
- **Steps:**
  1. **Is there a Herdr app?** Run `herdr-app status >/dev/null 2>&1`. If it fails, every kind is `not shown` ("not shown: no Herdr app"): skip to step 5. For each kind, `command -v <kind>` must find it, else that kind is `not shown: <kind> not installed`.
  2. **Scratch folders** (your file tool):
     - `$S/c/.claude/commands/fx3c-probe.md` (claude's project command; claude reads `.claude/commands/` of its working folder):

       ```markdown
       ---
       description: A stage 3c probe. Use only when it is invoked by name.
       ---
       Reply with exactly the text PROBE- followed by $ARGUMENTS reversed, and nothing else. Use no tool.
       ```

     - `$S/skills/fx3c-probe/SKILL.md` (for pi and omp, loaded with `--skill`):

       ```markdown
       ---
       name: fx3c-probe
       description: A stage 3c probe. Use only when it is invoked by name.
       ---
       Reply with exactly the text PROBE- followed by the argument you were given, reversed, and nothing else. Use no tool.
       ```

     - `$S/p` (empty, for pi and omp).
  3. **Start each case** with `hc run --bg --no-notify --no-parent --name <name> --cwd <dir> --json -- <argv>`, one terminal per case. `<argv>` is the kind's line below, then `--`, then the case's text. Check each flag against `claude --help`, `pi --help` and `omp --help` before the first start; drop none silently (a missing flag is a deviation).
     - claude, `--cwd "$S/c"`: `claude --model haiku`.
     - pi, `--cwd "$S/p"`: `pi --no-extensions --no-tools --no-context-files --no-session --skill "$S/skills/fx3c-probe"` (nothing of the person's extensions, tools or context files loads).
     - omp, `--cwd "$S/p"`: `omp --no-tools --no-context-files --no-session --skill="$S/skills/fx3c-probe"` (`--no-tools` also loads no extensions; `--skill` loads under it).
     - Case (i), plain: the text `Reply with exactly: PLAIN-<random>`. Name `fx3c-<random>-<kind>-plain`.
     - Case (ii), slash: claude `/fx3c-probe <random>`; pi and omp `/skill:fx3c-probe <random>`. Name `fx3c-<random>-<kind>-slash`.

     These are the shapes Home's Start work, `multiplexers/herdr-app.md` and `herdr-start` give (the agent's argv, `--`, the first prompt), with a scratch command or skill in place of `start`, so no probe reads a repository or starts work.
  4. **Read each** with `hc read --lines 60 <name>` every 5 s, for up to 120 s.
     - Plain passes when the screen shows `PLAIN-<random>` in the agent's answer (not only in the prompt line it echoes).
     - Slash passes when the screen shows `PROBE-<rev>`: the model knows that text only if the command's or skill's body reached it.
     - Anything else fails, as "not shown: <what was seen>": the slash line answered as plain words, an error, a refusal of `--`, a dialog, or nothing by 120 s. A claude folder-trust dialog is declined with `hc keys <name> esc` once, recorded, and the case is "not shown: trust dialog".
     - Record one line per case, and `claude --version`, `pi --version` and `omp --version`.
     - End each terminal with `hc kill <name>` and `hc rm <name>`; `hc ls --json` must name none of them. Remove `$S`; `pgrep -f fx3c-<random>` must show nothing.
  5. **The record.** This task changes no file but the design's `## Deviations`: plan B writes `## What still types` and, from this line, its bullet for the kinds not `pass`. Write the record line and commit it alone as `Record stage 3c-forge task 3`. Its deviation part holds each case's line, the versions, what step 4 saw for each kind not `pass` (a few words each), and then `start argument: claude=<…>, pi=<…>, omp=<…>` exactly as in **Interfaces taken/given**.

**Verify:** `grep -E '^- Stage 3c-forge T3 .*start argument: claude=(pass|not shown), pi=(pass|not shown), omp=(pass|not shown)' docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`

## Not in this plan

- **Plan B, the second part of stage 3c-forge** (branch `chore/remove-typed-input-forge`; it starts after this plan and PR #831 are merged): the gate on the three Codex conditions and the design's "What still types" (with the bullet for NP), the multiplexer files and `hooks/multiplexers.test.sh`'s `ALLOWED_TYPED`, Home's Start work, `AGENTS.md` and `home/model.js`, the live proof of a Codex started through `herdr-start`, and the `docs/learnings.md` section.
- Every change under `engine/`: plan Stage 3c-engine (merged).
