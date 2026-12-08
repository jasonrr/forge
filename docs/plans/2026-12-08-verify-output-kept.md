# Keep the verify command's output

Goal: when a verify command fails, in a single role run or in a pipeline run, muster keeps its whole stdout and stderr (GitHub tokens hidden) in `<data dir>/runs/<card>/verify.log`. The page then shows the line that says why it failed, with each secret hidden, and names that file. It no longer shows the header `srt --settings …: exit 1`. A pipeline's fix coder gets a tail of each stream. After a timeout, the page and the brief still say `no answer in N s`. A turn end (stop) that does not publish writes its reason to muster's runs log. Fixes issue #364.

**Design:** `docs/decisions/2026-12-08-verify-output-kept.md`

Branch: `fix/verify-output-kept`

Whole-feature verify: `bash scripts/test-engine.sh tests/test_core.py tests/test_role_sandbox.py tests/test_role_runs.py tests/test_pipeline_loop.py tests/test_pipeline_branch.py tests/test_cards.py tests/test_no_duplicate_tests.py`

Run every command from the worktree root. `bash scripts/test-engine.sh` changes into `engine/` itself, so test paths are relative to `engine/` (`tests/test_core.py`). Never run pytest from the repo root.

## How the design's parts map to tasks

- Save the whole output, redacted, in the run folder: Task 1 (keep both streams, also after a timeout) and Task 2 (`sandbox.check` writes `verify.log`).
- `finish()`'s why names the file and shows the real failure line: Task 2 (`sandbox.failure_line`) and Task 3.
- Do not add stdout to every `CommandError`'s text: Task 1 keeps the text as it is. The output goes in two new attributes only.
- Log why in `deliver()`'s stop branch: Task 4.
- The same bug in pipeline runs (their checks call the same `sandbox.run`): Task 5.

## The repro script after this plan

The design says the fix makes the repro script stop showing the failure. After all five tasks, the run's `scratch/repro.sh` gives `1 failed, 3 passed`. This was run on a copy with all five tasks built:

- `test_the_finish_reason_names_what_failed`: passes (Task 3).
- `test_the_verify_output_is_kept_in_the_run_folder`: passes. The repro replaces `sandbox.run`, so the log must be written by the code that calls `sandbox.run`, not inside it. That is why Task 2 adds `sandbox.check` around `sandbox.run`, and does not change `sandbox.run`.
- `test_a_stop_that_does_not_publish_logs_why`: passes (Task 4).
- `test_core_run_keeps_stdout_of_a_failed_command`: stays red, on purpose. It asks for stdout in every `CommandError`'s text. The design's orchestrator note rejects that. Do not change `core.run`'s message to make it pass.

## Rules followed

- The design's orchestrator note: keep `CommandError`'s text unchanged for every command; keep the change narrow to the verify path.
- `docs/decisions/2026-12-04-own-secret-redaction.md`: agent-written text goes through `core.display` before a card shows it. A check's output is agent-written. `stalled()` (`engine/muster/adhoc.py:186`) and `engine/muster/conflicts.py:159` already do `core.display(decisions.redact(...))`; Task 3 does the same.
- `docs/learnings.md` line 587: hide secrets first, then cap the text.
- `docs/learnings.md` line 470: each Verify names whole test files that pass inside the wall.
- `docs/learnings.md` line 743: a change to a page's text names `tests/test_cards.py` (it is in the whole-feature verify).
- `docs/decisions/2026-11-28-role-contracts.md` and `2026-11-28-role-pipeline.md`: `sandbox.run` is the one path for a walled command; `core.run` is the one subprocess seam (tests replace it).

## Why no new package

What was inspected: `core.run` (`engine/muster/core.py:191-219`) already reads both streams with `proc.communicate()` and drops stdout. Redaction exists: `core.SECRET` (GitHub tokens, for logs) and `core.display` (every gitleaks shape, for cards). Python's `subprocess` keeps a timed-out child's partial output inside the `Popen` object, and a second `communicate()` returns it (tried: `echo 'FAILED x'; sleep 30` with a 1 s timeout gives `'FAILED x\n'`). A kill can cut a character in two; `bytes.decode(..., "replace")` keeps the rest of the text. So the fix only keeps text that muster now drops, with the standard library. `Popen(..., errors="replace")` would be one word shorter, but it changes every command: `engine/muster/release.py:1005` and `:1230` handle `UnicodeDecodeError` from `core.run` on purpose. So Task 1 reads bytes and decodes them in `core.decoded`, strict except for the output kept on a `CommandError`.

The one new rule is "pick the line that says why from any command's output". No maintained package does that for arbitrary test runners and shells; pytest, node and TAP each print their own summary shape. The rule is two regular expressions and about twenty lines (`failure_line`, `hung`, `output`), and Task 2 pins it with thirteen real output shapes. Owning it costs less than a dependency.

## Task 1

**`CommandError` carries the failed command's stdout and stderr, redacted, also after a timeout**

- **Exists because:** `core.run` (`engine/muster/core.py:213-218`) drops stdout for every command but `orca`, and on a timeout (`core.py:204-210`) it drops both streams. So no caller can keep the verify command's failure text.
- **Model:** `sonnet`
- **Files:** `engine/muster/core.py`, `engine/tests/test_core.py`.
- **Interfaces given:**
  - `core.CommandError(message="", stdout="", stderr="")`. `error.stdout` and `error.stderr` are strings, never None. Every existing one-argument `CommandError("…")` call still works and gets `""` for both.
  - `core.run` fills both on a non-zero exit and on a timeout, each passed through `SECRET.sub("[redacted]", …)`. The error's text (`str(error)`) stays exactly as now in both cases. After a timeout, the error is always a `CommandError`. When a grandchild holds the pipes, both attributes are `""`.
  - A byte that is not text does not lose the kept output. Python writes to a pipe in blocks, so a kill can cut a two-byte character in two. The attributes put U+FFFD (the replacement mark `�`) in place of such a byte, so the failure printed first stays.
  - Everything else stays strict, as today: the text `core.run` returns, and the stderr in an error's text, still raise `UnicodeDecodeError` when they are not text. `engine/muster/release.py:1005` and `:1230` handle that error from `core.run` on purpose ("not text"). So `Popen` does not get `errors="replace"`: that would change every command. `core.run` reads bytes and decodes them itself.
  - `core.decoded(data, errors="strict")`: bytes as `text=True` gives them (the locale's encoding, UTF-8 here; `\r\n` and `\r` become `\n`).
  - `core.KILLED_WAIT = 2`: seconds `core.run` waits to read a timed-out command's output after it kills the process group.

### Steps, test first

1. In `engine/tests/test_core.py`, right after `test_a_command_error_never_carries_a_token` (about line 885), add the tests below. The file already imports `sys`, `time`, `pytest` and `core`.

   ```python
   def test_a_command_error_keeps_the_commands_own_output_redacted_and_its_text_unchanged():
       """Issue 364: a verify command prints its failures on stdout. The error keeps both streams for the verify
       path (sandbox.check), and its text stays stderr only, as every other caller reads it."""
       with pytest.raises(core.CommandError) as e:
           core.run(["sh", "-c", "echo '1 failed, 3 passed'; echo ghp_ABCDEF0123; echo oops >&2; exit 1"])
       assert e.value.stdout == "1 failed, 3 passed\n[redacted]\n"
       assert e.value.stderr == "oops\n"
       # argv[:3] holds the whole script, so the message's token is hidden too; stdout is not in the message
       assert str(e.value) == "sh -c echo '1 failed, 3 passed'; echo [redacted]; echo oops >&2; exit 1: exit 1\noops"


   def test_a_command_error_made_by_hand_has_empty_output():
       error = core.CommandError("gh issue create: printed no issue URL")
       assert (str(error), error.stdout, error.stderr) == ("gh issue create: printed no issue URL", "", "")


   def test_a_timed_out_command_keeps_what_it_printed_before_it_hung():
       """Issue 364: a check that prints its failure and then hangs. Its group is killed, then its output is read."""
       with pytest.raises(core.CommandError) as e:
           core.run(["sh", "-c", "echo 'FAILED x'; echo ghp_ABCDEF0123 >&2; sleep 30"], timeout=1)
       assert str(e.value) == "sh -c echo 'FAILED x'; echo [redacted] >&2; sleep 30: no answer in 1 s"
       assert (e.value.stdout, e.value.stderr) == ("FAILED x\n", "[redacted]\n")


   def test_a_timed_out_command_whose_grandchild_holds_the_pipes_still_ends(monkeypatch):
       """A grandchild that left the group (setsid) keeps the pipes open: the read gives up after KILLED_WAIT."""
       monkeypatch.setattr(core, "KILLED_WAIT", 1)
       script = ("import os, time\nprint('FAILED x', flush=True)\n"
                 "if os.fork() == 0:\n    os.setsid()\n    time.sleep(5)\n    os._exit(0)\ntime.sleep(30)")
       started = time.monotonic()
       with pytest.raises(core.CommandError, match="no answer in 1 s") as e:
           core.run([sys.executable, "-c", script], timeout=1)
       assert time.monotonic() - started < 4
       assert (e.value.stdout, e.value.stderr) == ("", "")


   def test_a_timed_out_command_killed_inside_a_character_keeps_what_it_printed():
       """Python writes to a pipe in blocks, so the kill can cut a two-byte character in two. The failure printed first
       must stay (issue 364): the cut byte becomes U+FFFD, and the error is still a CommandError."""
       with pytest.raises(core.CommandError, match="no answer in 1 s") as e:
           core.run(["sh", "-c", r"printf 'FAILED t.py::x\nok \342\234'; sleep 30"], timeout=1)
       assert (e.value.stdout, e.value.stderr) == ("FAILED t.py::x\nok �", "")


   def test_a_failed_command_keeps_a_stdout_that_is_not_text():
       with pytest.raises(core.CommandError) as e:
           core.run(["sh", "-c", r"printf 'FAILED t.py::x\n\377\n'; exit 1"])
       assert e.value.stdout == "FAILED t.py::x\n�\n"


   @pytest.mark.parametrize("script", [r"printf '\377'", r"printf '\377' >&2", r"printf '\377' >&2; exit 1"])
   def test_a_command_whose_returned_text_or_error_text_is_not_text_still_raises_unicode_decode_error(script):
       """release.py reads these as "not text": what core.run returns, and the stderr in an error's text, stay strict."""
       with pytest.raises(UnicodeDecodeError):
           core.run(["sh", "-c", script])


   def test_run_still_turns_carriage_returns_into_newlines():
       assert core.run(["sh", "-c", r"printf 'a\r\nb\rc\n'"]) == "a\nb\nc\n"
   ```

   Also change the fake `Popen` in `fake_exit` (about line 1005, `def communicate(self, timeout=None):`). `core.run` now reads bytes, so the fake returns bytes. Replace its one `return` line with:

   ```python
               return b'{"ok": false, "error": {"code": "x_y"}}', b""  # core.run reads bytes and decodes them
   ```

   This is the only fake `Popen` in `engine/tests/` (checked with `grep -rn '"Popen"' engine/tests`).

2. Run `bash scripts/test-engine.sh tests/test_core.py`. The new tests about output fail (`CommandError` has no `stdout`; `core` has no `KILLED_WAIT`). The two tests of `fake_exit` still pass with the bytes fake. The test of `UnicodeDecodeError` and the test of carriage returns pass already. They are there so that steps 5 and 6 cannot change what every other caller gets.

3. In `engine/muster/core.py`, replace the class `CommandError` (about line 184) with:

   ```python
   class CommandError(Exception):
       """A command exited non-zero; the message names the command and its exit code.

       stdout and stderr: the command's own output, redacted, for the verify path (sandbox.check writes them to
       verify.log, issue 364). The message does not hold stdout: it reaches card bodies and logs for every command."""

       def __init__(self, message="", stdout="", stderr=""):
           super().__init__(message)
           self.stdout, self.stderr = stdout, stderr
   ```

4. Add `import locale` to the imports at the top of `engine/muster/core.py`, between `import json` and `import os`.

5. Replace the whole function `def run(argv, env=None, timeout=300, cwd=None):` (about lines 191-219, up to and including `return result.stdout`) with the code below. It keeps the docstring, the comment, the process group and the kill. What changes: `Popen` has no `text=True`; the timed-out output is read after the kill; the error carries both streams.

   ```python
   # Seconds to read a timed-out command's output after its group is killed.
   KILLED_WAIT = 2


   def decoded(data, errors="strict"):
       """A command's output bytes as text=True gives them: the locale's encoding (UTF-8), universal newlines.
       errors="replace" puts U+FFFD in place of a byte that is not text: a kill can cut a character in two (issue 364)."""
       text = data.decode(locale.getpreferredencoding(False), errors)
       return text.replace("\r\n", "\n").replace("\r", "\n")


   def run(argv, env=None, timeout=300, cwd=None):
       """Run one command and return its stdout. The only subprocess seam; tests replace it.
       `env` replaces the environment when given (the human's own gh login for a merge). `timeout`: seconds. `cwd`: the
       folder the command starts in (default: muster's own)."""
       # cron starts a tick every minute; a hung command must not let ticks pile up. Its own process group, stopped
       # whole on a timeout (or on muster's own exit): a sandbox wrapper killed alone leaves its child running, holding
       # its locks (srt's bash and uv, seen 2026-12-01), and the retry hangs on them.
       # Bytes, decoded below: what a command returns, and the text of its error, stay strict (a caller such as
       # release.read_log handles UnicodeDecodeError); only the output kept on a CommandError is decoded with "replace".
       with subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=cwd,
                             start_new_session=True) as proc:
           try:
               out, err = proc.communicate(timeout=timeout)
           except BaseException as error:
               try:
                   os.killpg(proc.pid, signal.SIGKILL)
               except ProcessLookupError:
                   pass
               if not isinstance(error, subprocess.TimeoutExpired):
                   proc.wait()  # not communicate(): a grandchild that left the group (setsid) may hold the pipes for ever
                   raise
               try:  # what it printed before it hung (issue 364): the group is dead, so the pipes close at once
                   out, err = proc.communicate(timeout=KILLED_WAIT)
               except subprocess.TimeoutExpired:  # a grandchild that left the group (setsid) holds the pipes
                   proc.wait()
                   out, err = b"", b""
               raise CommandError(SECRET.sub("[redacted]", f"{' '.join(argv[:3])}: no answer in {timeout} s"),
                                  stdout=SECRET.sub("[redacted]", decoded(out or b"", "replace")),
                                  stderr=SECRET.sub("[redacted]", decoded(err or b"", "replace"))) from None
       if proc.returncode != 0:
           stderr = decoded(err)  # strict, as before: release.py's live check reports stderr that is not text
           stdout = decoded(out, "replace")  # a failed check's stdout is kept even when it holds a byte that is not text
           # Redacted here, where every CommandError is made: its text reaches card bodies and logs.
           detail = stderr.strip()
           if not detail and argv[0] == "orca":  # Orca prints its JSON error on stdout: keep it, for its error code
               detail = stdout.strip()[:2000]
           raise CommandError(SECRET.sub("[redacted]", f"{' '.join(argv[:3])}: exit {proc.returncode}\n{detail}"),
                              stdout=SECRET.sub("[redacted]", stdout), stderr=SECRET.sub("[redacted]", stderr))
       stdout, _ = decoded(out), decoded(err)  # both strict on success, as text=True decoded them
       return stdout
   ```

   Do not change how `detail` is built: `test_run_does_not_add_stdout_for_other_commands` must still pass. The second `communicate()` gives the bytes the first one already read too: `subprocess` keeps them inside the `Popen` object.

   One behaviour changes for other callers, on purpose: a command that exits non-zero with a stdout that is not text now raises `CommandError`, not `UnicodeDecodeError`. No caller depends on the old error: the only one that handles it for a failed command, the live check at `engine/muster/release.py:1003`, sends its stdout to `/dev/null`.

6. Run the verify. It passes. This was run on a copy with this task built: `122 passed`.

**Verify:** `bash scripts/test-engine.sh tests/test_core.py tests/test_no_duplicate_tests.py`

## Task 2

**`sandbox.check` runs a verify command and writes its whole output to `verify.log`; `failure_line` and `output` read the error**

- **Exists because:** nothing writes the verify command's output anywhere; the run folder holds only `verify.srt.json`, so a person cannot see why a check failed.
- **Model:** `sonnet`
- **Files:** `engine/muster/sandbox.py`, `engine/tests/test_role_sandbox.py`.
- **Interfaces taken:** `core.CommandError(message, stdout="", stderr="")` with `error.stdout` and `error.stderr` (redacted by `core.run`, also after a timeout). Read them with `getattr(error, "stdout", "")`, so an `OSError` works too.
- **Interfaces given:**
  - `sandbox.check(command, cwd, contract, directory)`: returns `run(command, cwd, contract, directory, "verify")`. It deletes `<directory>/verify.log` first. When `run` raises `CommandError` and the error's stdout or stderr is not empty, it writes `<directory>/verify.log`, then raises the same error object again. When both are empty (a hang with no output, a missing runtime), it writes no file.
  - `sandbox.check` calls `run` by its module name at call time. A test that replaces `sandbox.run` still gets the log. `sandbox.run` itself does not change.
  - `sandbox.hung(error)`: `"no answer in N s"` when the error's first line ends with it (a timeout in `core.run`), else `None`.
  - `sandbox.failure_line(error)`: the line of the output that says why, or `None` when the error holds no output. After a timeout it is `"no answer in N s; it printed: <line>"`, so a page still says that the check hung.
  - `sandbox.output(error, lines=40, chars=4000)`: at most `lines` lines and at most `chars` characters, for a coder's brief. After a timeout, the first line is `no answer in N s`. Then a tail of each stream: stdout's last lines, then stderr's last lines. Each stream gets half of the lines and half of the characters, and a stream that needs less gives the rest to the other one. Each stream is cut from its start, so its last lines stay. So 45 warning lines on stderr, or long lines on stdout, cannot push the test failure or stderr out. When both streams are empty: the end (last `chars` characters) of the last `lines` lines of `str(error)`.
  - `sandbox.tail(text, size)`: the last `size` characters of `text`.

### Steps, test first

1. In `engine/tests/test_role_sandbox.py`, under `from muster import config, core, sandbox`, add one line:

   ```python
   REAL_RUN = core.run  # the real subprocess seam, kept before any test replaces it
   ```

   Then add at the end of the file (fixture `installed` and constant `CONTRACT` are the file's own):

   ```python
   def failing(script):
       """sandbox.run replaced by the real core.run on a plain `sh -c`: the same capture and redaction, with no srt."""
       def run(command, cwd, contract, directory, name):
           assert name == "verify"
           return REAL_RUN(["sh", "-c", script])
       return run


   def test_a_failed_check_leaves_its_whole_output_redacted_in_the_run_folder(tmp_path, monkeypatch):
       monkeypatch.setattr(sandbox, "run", failing(
           "echo 'FAILED tests/test_x.py::test_y'; echo 'token ghp_ABCDEF0123'; echo '1 failed, 3 passed in 0.2s';"
           " echo 'a note' >&2; exit 1"))
       with pytest.raises(core.CommandError) as e:
           sandbox.check("pytest -q", "/wt", CONTRACT, tmp_path)
       log = (tmp_path / "verify.log").read_text()
       assert log.startswith("sh -c ")
       assert "--- stdout ---\nFAILED tests/test_x.py::test_y\ntoken [redacted]\n1 failed, 3 passed in 0.2s\n" in log
       assert log.endswith("--- stderr ---\na note\n") and "ghp_" not in log
       assert e.value.stdout.endswith("1 failed, 3 passed in 0.2s\n")  # the same error object goes on


   def test_a_check_runs_in_the_wall_under_the_name_verify(tmp_path, monkeypatch):
       calls = []
       monkeypatch.setattr(sandbox, "run", lambda *args: calls.append(args) or "ok\n")
       assert sandbox.check("pytest -q", "/wt", CONTRACT, tmp_path) == "ok\n"
       assert calls == [("pytest -q", "/wt", CONTRACT, tmp_path, "verify")]


   def test_a_passing_check_leaves_no_older_failure_behind(tmp_path, monkeypatch):
       (tmp_path / "verify.log").write_text("an old failure")
       monkeypatch.setattr(sandbox, "run", lambda *args: "ok\n")
       assert sandbox.check("pytest -q", "/wt", CONTRACT, tmp_path) == "ok\n"
       assert not (tmp_path / "verify.log").exists()


   @pytest.mark.parametrize("error", [
       core.CommandError("srt --settings /r/verify.srt.json: no answer in 300 s"),  # hung and printed nothing
       core.CommandError("srt: the sandbox runtime is not installed"),  # never started
   ])
   def test_a_check_that_printed_nothing_leaves_no_log(tmp_path, monkeypatch, error):
       (tmp_path / "verify.log").write_text("an old failure")

       def fail(*args):
           raise error
       monkeypatch.setattr(sandbox, "run", fail)
       with pytest.raises(core.CommandError):
           sandbox.check("pytest -q", "/wt", CONTRACT, tmp_path)
       assert not (tmp_path / "verify.log").exists()


   def test_a_check_that_hangs_after_printing_leaves_what_it_printed(tmp_path, monkeypatch):
       def hung(command, cwd, contract, directory, name):
           return REAL_RUN(["sh", "-c", "echo 'FAILED x'; sleep 30"], timeout=1)
       monkeypatch.setattr(sandbox, "run", hung)
       with pytest.raises(core.CommandError, match="no answer in 1 s"):
           sandbox.check("pytest -q", "/wt", CONTRACT, tmp_path)
       assert "--- stdout ---\nFAILED x\n" in (tmp_path / "verify.log").read_text()


   @pytest.mark.parametrize("stdout, stderr, line", [
       ("..F.\nE   assert 1 == 2\nFAILED t.py::x\n1 failed, 3 passed in 0.2s\n", "", "1 failed, 3 passed in 0.2s"),
       ("1 failed, 3 passed\n", "Installed 3 packages in 5ms\n", "1 failed, 3 passed"),  # uv's note on stderr
       ("3 passed\n", "bash: nosuch: command not found\n", "bash: nosuch: command not found"),
       ("", "Traceback (most recent call last):\nValueError: bad\n", "ValueError: bad"),
       ("ℹ tests 4\nℹ fail 1\nℹ duration_ms 12\n", "", "ℹ fail 1"),  # node --test: the summary ends with a duration
       # `node --test && nosuchlinter .`: "fail 0" says nothing failed, the missing program does
       ("ℹ tests 4\nℹ pass 4\nℹ fail 0\nℹ duration_ms 12\n", "bash: nosuchlinter: command not found\n",
        "bash: nosuchlinter: command not found"),
       # a passing test file whose name holds "error", then a linter's finding on stderr
       ("tests/test_error_paths.py .... [100%]\n4 passed in 0.1s\n", "x.py: line too long\n", "x.py: line too long"),
       ("=== 1 failed, 2 errors in 1s ===\n", "", "=== 1 failed, 2 errors in 1s ==="),
       ("", "error[E0308]: mismatched types\n  --> src/main.rs:4:5\n", "error[E0308]: mismatched types"),
       # mocha: its failures on stdout, an npm note on stderr
       ("  3 passing (5ms)\n  1 failing\n\n  1) adds:\n     AssertionError [ERR_ASSERTION]: 1 == 2\n      at t.js:3:1\n",
        "npm warn config x\n", "AssertionError [ERR_ASSERTION]: 1 == 2"),
       # tsc: its finding on stdout, an npm note on stderr
       ("src/a.ts(1,7): error TS2322: Type 'string' is not assignable to type 'number'.\n", "npm warn config x\n",
        "src/a.ts(1,7): error TS2322: Type 'string' is not assignable to type 'number'."),
       ("done\n", "last words\n", "last words"),  # no line says why: stderr's last line
       ("only stdout\n", "", "only stdout"),
   ])
   def test_the_failure_line_is_the_last_line_that_says_why(stdout, stderr, line):
       assert sandbox.failure_line(core.CommandError("srt --settings /r/verify.srt.json: exit 1", stdout, stderr)) == line


   def test_an_error_with_no_output_has_no_failure_line():
       assert sandbox.failure_line(core.CommandError("srt --settings /r/verify.srt.json: no answer in 300 s")) is None
       assert sandbox.failure_line(OSError("no such file")) is None


   def test_a_hung_check_still_says_it_hung_after_it_printed_something():
       error = core.CommandError("srt --settings /r/verify.srt.json: no answer in 300 s",
                                 "collected 40 items\n....... [ 17%]\n", "")
       assert sandbox.hung(error) == "no answer in 300 s"
       assert sandbox.failure_line(error) == "no answer in 300 s; it printed: ....... [ 17%]"
       assert sandbox.output(error) == "no answer in 300 s\ncollected 40 items\n....... [ 17%]"
       assert sandbox.hung(core.CommandError("srt --settings /r/verify.srt.json: exit 1\nno answer in 3 s")) is None


   def test_the_output_is_both_streams_or_the_errors_text():
       assert sandbox.output(core.CommandError("srt: exit 1\nnote", "1 failed\n", "note\n")) == "1 failed\nnote"
       assert sandbox.output(core.CommandError("srt: exit 1\nE assert 1 == 2")) == "srt: exit 1\nE assert 1 == 2"
       long = core.CommandError("\n".join(f"line {i}" for i in range(60)))
       assert sandbox.output(long).splitlines() == [f"line {i}" for i in range(20, 60)]


   def test_the_output_keeps_a_tail_of_each_stream():
       """Issue 364 again: 45 warnings on stderr must not push the test failure on stdout out of the brief."""
       warnings = "".join(f"DeprecationWarning {i}\n" for i in range(45))
       lines = sandbox.output(core.CommandError("srt: exit 1", "FAILED t.py::x\n1 failed in 1s\n", warnings)).splitlines()
       assert lines == ["FAILED t.py::x", "1 failed in 1s"] + [f"DeprecationWarning {i}" for i in range(7, 45)]
       out, err = ("".join(f"{name} {i}\n" for i in range(45)) for name in ("out", "err"))
       lines = sandbox.output(core.CommandError("srt: exit 1", out, err)).splitlines()
       assert lines == [f"out {i}" for i in range(25, 45)] + [f"err {i}" for i in range(25, 45)]


   def test_the_output_gives_each_stream_its_share_of_the_characters():
       """Issue 364 again: long lines on stdout must not push the failure, or stderr, out of the 4000 characters."""
       stdout = "".join("x" * 200 + "\n" for _ in range(30)) + "FAILED t.py::x\n1 failed in 0.1s\n"
       text = sandbox.output(core.CommandError("srt: exit 1", stdout, "Error: boom on stderr\n"))
       assert len(text) <= 4000 and text.endswith("FAILED t.py::x\n1 failed in 0.1s\nError: boom on stderr")
       stderr = "".join("y" * 200 + "\n" for _ in range(30)) + "Error: boom on stderr\n"
       text = sandbox.output(core.CommandError("srt --settings /r/verify.srt.json: no answer in 300 s", stdout, stderr))
       assert len(text) <= 4000 and text.startswith("no answer in 300 s\n")
       assert "\n1 failed in 0.1s\n" in text and text.endswith("\nError: boom on stderr")
       assert len(sandbox.output(core.CommandError("x" * 5000))) == 4000
   ```

2. Run `bash scripts/test-engine.sh tests/test_role_sandbox.py`. The new tests fail (`sandbox` has no `check`, `hung`, `failure_line` or `output`).

3. In `engine/muster/sandbox.py`, add `import re` above `import shlex`. Right under the `SYSTEM = [...]` line add:

   ```python
   # A line that says why a check failed. Word shapes, not bare words: "fail 0" and a file named test_error_paths.py
   # say nothing failed.
   FAILURE = re.compile(
       r"\b[1-9]\d* (?:failed|failing|errors?|failures?)\b"  # pytest "1 failed, 2 errors", mocha "1 failing"
       r"|^(?:ℹ|#) fail [1-9]"  # node --test, TAP
       r"|^(?:FAIL|FAILED|ERROR)\b"  # pytest "FAILED t.py::x", go "FAIL", unittest "FAILED (failures=1)"
       r"|^[\w.]*(?:Error|Exception)\b(?: \[\w+\])?:"  # "ValueError: bad", node "AssertionError [ERR_ASSERTION]: ..."
       r"|^(?i:error|fatal)(?:\[\w+\])?:"  # rustc "error[E0308]:", git "fatal:"
       r"|: (?:fatal )?error\b"  # tsc "src/a.ts(1,7): error TS2322: ...", gcc "a.c:1:2: error: ..."
       r"|command not found|No such file or directory")
   # The end of core.run's text for a command that timed out: "<argv[:3]>: no answer in 300 s".
   HUNG = re.compile(r": (no answer in \S+ s)$")
   ```

4. Leave `run()` unchanged. Add at the end of the file:

   ```python
   def check(command, cwd, contract, directory):
       """stdout of a run's verify command, run as `run` runs it. On a failure, its whole output (redacted by core.run)
       is in `<directory>/verify.log` before the same error goes on (issue 364): a card shows one line of it. The file is
       deleted before each check, so it never holds an older failure, and is written only when the command printed
       something: an empty file is no "whole output"."""
       log = Path(directory) / "verify.log"
       log.unlink(missing_ok=True)
       try:
           return run(command, cwd, contract, directory, "verify")
       except core.CommandError as error:
           stdout, stderr = getattr(error, "stdout", ""), getattr(error, "stderr", "")
           if stdout or stderr:
               header = (str(error).splitlines() or [""])[0]
               log.write_text(f"{header}\n\n--- stdout ---\n{stdout}\n--- stderr ---\n{stderr}")
           raise


   def hung(error):
       """The text "no answer in N s" when core.run stopped the command at its timeout, else None."""
       found = HUNG.search((str(error).splitlines() or [""])[0])
       return found.group(1) if found else None


   def tail(text, size):
       """The last `size` characters of text: a cut from its start keeps its last lines."""
       return text[max(0, len(text) - max(0, size)):]


   def output(error, lines=40, chars=4000):
       """At most `lines` lines and `chars` characters of a failed command's output, for a coder's brief: "no answer in
       N s" first after a timeout, then stdout's tail, then stderr's tail. Each stream gets half of the lines and half of
       the characters, and a stream that needs less gives the rest to the other. Each stream is cut from its start, so
       its last lines stay: 45 warnings on stderr, or long lines on stdout, cannot push a failure out (issue 364). With
       no output (a missing runtime, an error muster made): the end of the error's text."""
       out, err = ((getattr(error, stream, "") or "").strip("\n").splitlines() for stream in ("stdout", "stderr"))
       if not "".join(out + err).strip():
           return tail("\n".join(str(error).strip().splitlines()[-lines:]), chars)
       head = [hung(error)] if hung(error) else []
       room = lines - len(head)
       keep_err = min(len(err), max(room // 2, room - len(out)))
       keep_out = min(len(out), room - keep_err)
       out, err = "\n".join(out[len(out) - keep_out:]), "\n".join(err[len(err) - keep_err:])
       space = chars - sum(len(line) + 1 for line in head) - (1 if out and err else 0)  # the newlines between parts
       size_err = min(len(err), max(space // 2, space - len(out)))
       return "\n".join(head + [text for text in (tail(out, space - size_err), tail(err, size_err)) if text])


   def failure_line(error):
       """The line of a failed command's output that says why it failed, or None when it printed nothing. The last line
       FAILURE matches, stdout read after stderr: a test runner's summary on stdout wins over a tool's note on stderr.
       With no such line: stderr's last line, else stdout's. After a timeout, "no answer in N s; it printed: " comes
       first: the page must still say that the check hung."""
       err, out = ([line.strip() for line in (getattr(error, stream, "") or "").splitlines() if line.strip()]
                   for stream in ("stderr", "stdout"))
       found = [line for line in err + out if FAILURE.search(line)]
       line = found[-1] if found else (err or out or [None])[-1]
       return f"{hung(error)}; it printed: {line}" if line and hung(error) else line
   ```

   `failure_line` returns the raw line. It does not hide secrets beyond `core.SECRET`; the caller that puts it on a page does that (Task 3).

5. Run the verify. It passes. The file's existing tests must still pass unchanged.

**Verify:** `bash scripts/test-engine.sh tests/test_role_sandbox.py tests/test_no_duplicate_tests.py`

## Task 3

**`finish()` runs the check through `sandbox.check` and shows the real failure line, secrets hidden, with the path of `verify.log`**

- **Exists because:** `finish()` (`engine/muster/adhoc.py:594-598`) gives the card `last_line(error)`, which is the header `srt --settings …/verify.srt.json: exit 1` when the check printed its failures on stdout. A check's output can hold a password, and today nothing but GitHub tokens is hidden from it.
- **Model:** `sonnet`
- **Files:** `engine/muster/adhoc.py`, `engine/tests/test_role_runs.py`, `docs/muster/reference.md`.
- **Interfaces taken:**
  - `sandbox.check(command, cwd, contract, directory)`: runs `sandbox.run(command, cwd, contract, directory, "verify")`; on a `CommandError` with output, writes `<directory>/verify.log` and raises the same error; deletes that file before each run.
  - `sandbox.failure_line(error)`: the line that says why, or `None` when the error holds no output. After a timeout it starts with `no answer in N s; it printed: `.
  - `core.CommandError(message, stdout="", stderr="")`.
  - `core.display(text)` and `decisions.redact(text)`: the secret hiders that `stalled()` (`adhoc.py:186`) already uses.
- **Interfaces given:** `adhoc.verify_failure(run, error)`: the text a page shows for a failed check: `said(core.display(decisions.redact(line)))`, where `line` is `sandbox.failure_line(error)` or, when that is `None`, `last_line(error)`. Then ` (whole output: <run dir>/verify.log)` when that file exists. `finish(run)` on a failed check returns `(None, f"the verify command failed: {verify_failure(run, error)}")`. Task 5 calls `adhoc.verify_failure` for a pipeline's check.

### Steps, test first

1. In `engine/tests/test_role_runs.py`:
   - Change the import line `from tests.test_runs import CARD, PR, RUN, board, calls, clone, fire, run1  # noqa: F401 - fixtures` to also import `block_text` (keep the names in alphabetical order: `CARD, PR, RUN, block_text, board, calls, clone, fire, run1`).
   - Under that import add: `REAL_RUN = core.run  # the real subprocess seam, kept before the coder fixture replaces it`
   - After `test_a_failing_verify_publishes_nothing_and_stays_quiet` (about line 275; fixtures `board` and `coder`), add:

   ```python
   def printing(monkeypatch, script):
       """The check is a real process that prints and fails: the real core.run on `sh -c`, with no srt."""
       monkeypatch.setattr(sandbox, "run", lambda command, cwd, contract, directory, name: REAL_RUN(["sh", "-c", script]))


   def test_a_failing_verify_shows_its_real_failure_line_and_names_its_whole_output(board, coder, monkeypatch):
       """Issue 364: pytest prints its failures on stdout, and the card said only "srt --settings ...: exit 1"."""
       printing(monkeypatch, "echo 'FAILED tests/test_x.py::test_y'; echo '1 failed, 3 passed in 0.2s'; exit 1")
       log = coder["dir"] / "verify.log"
       assert adhoc.finish(coder["run"]) == (
           None, f"the verify command failed: 1 failed, 3 passed in 0.2s (whole output: {log})")
       assert "FAILED tests/test_x.py::test_y" in log.read_text()
       assert "publish" not in coder["steps"] and coder["steps"][-1] == "exclude_untracked"


   def test_a_secret_in_the_failure_line_is_hidden_before_it_reaches_a_page(board, coder, monkeypatch):
       printing(monkeypatch, "echo 'Error: connect postgres://admin:hunter2pw@db.internal/app failed'; exit 1")
       pr, why = adhoc.finish(coder["run"])
       assert why.startswith("the verify command failed: Error: connect postgres://admin:[redacted]@db.internal/app failed")
       assert "hunter2pw" not in why


   def test_a_verify_that_hangs_after_printing_still_says_it_hung(board, coder, monkeypatch):
       """The check printed its progress, then hung: the page says it timed out, and shows what it printed last."""
       monkeypatch.setattr(sandbox, "run", lambda command, cwd, contract, directory, name: REAL_RUN(
           ["sh", "-c", "echo 'collected 40 items'; echo '....... [ 17%]'; sleep 30"], timeout=1))
       log = coder["dir"] / "verify.log"
       assert adhoc.finish(coder["run"]) == (
           None, f"the verify command failed: no answer in 1 s; it printed: ....... [ 17%] (whole output: {log})")
       assert "collected 40 items" in log.read_text()


   def test_a_verify_error_with_no_output_keeps_its_last_line_and_names_no_file(board, coder, monkeypatch):
       def fail(*args):
           raise core.CommandError("srt --settings /r/verify.srt.json: no answer in 300 s")
       monkeypatch.setattr(sandbox, "run", fail)
       assert adhoc.finish(coder["run"]) == (
           None, "the verify command failed: srt --settings /r/verify.srt.json: no answer in 300 s")
       assert not (coder["dir"] / "verify.log").exists()


   def test_a_session_end_block_hides_a_secret_from_the_check(board, coder, monkeypatch):
       printing(monkeypatch, "echo 'Error: connect postgres://admin:hunter2pw@db.internal/app failed'; exit 1")
       fire(monkeypatch, "session-end")
       runs.drain(CARD)
       assert "failed: Error: connect postgres://admin:[redacted]@db.internal/app failed (whole output: " in block_text(
           board, CARD)
       assert "hunter2pw" not in json.dumps(board)
   ```

   `test_a_failing_verify_publishes_nothing_and_stays_quiet` must still pass unchanged: its fake raises an error with no output, so no log is written and the why stays `"the verify command failed: 1 failed, 3 passed"`. The `coder` fixture replaces `sandbox.run`; `sandbox.check` calls that replacement, so every existing test keeps working.

2. Run `bash scripts/test-engine.sh tests/test_role_runs.py`. The new tests fail: `finish()` shows the header `sh -c …: exit 1` (or the password), and the why has no ` (whole output: …)`.

3. In `engine/muster/adhoc.py`, right after `def last_line(error):` and its one-line body (about line 551), add:

   ```python
   def verify_failure(run, error):
       """A failed check, as a page shows it: the line that says why (sandbox.failure_line), else the error's last line,
       then where its whole output is. The line is the check's own output, so a secret in it is hidden first
       (core.display, as stalled and conflicts do), then it is capped (said)."""
       line = said(core.display(decisions.redact(sandbox.failure_line(error) or last_line(error))))
       log = runs.run_dir(run["card"]) / "verify.log"  # sandbox.check writes it only when the check printed something
       return f"{line} (whole output: {log})" if log.is_file() else line
   ```

4. In `finish()`, replace:

   ```python
           sandbox.run(run["verify"], run["worktree"], contract, runs.run_dir(run["card"]), "verify")
       except (core.CommandError, OSError) as error:
           publish.exclude_untracked(run)
           return None, f"the verify command failed: {last_line(error)}"
   ```

   with:

   ```python
           sandbox.check(run["verify"], run["worktree"], contract, runs.run_dir(run["card"]))
       except (core.CommandError, OSError) as error:
           publish.exclude_untracked(run)
           return None, f"the verify command failed: {verify_failure(run, error)}"
   ```

   Every place that shows `finish()`'s why (the idle wait card, the session-end block, `stalled()`, the runs log) now gets the hidden line. `stalled()` runs `core.display` again; that changes nothing on text that is already hidden.

5. In `docs/muster/reference.md`, in the `#### Roles` section (about line 114), replace `you are paged after ten idle minutes with the last line of the command's output.` with:

   ```
   you are paged after ten idle minutes with the line of the command's output that says why it failed (secrets
   hidden). The page names `<data dir>/runs/<card>/verify.log`, which holds the command's whole stdout and stderr
   (GitHub tokens hidden). A pipeline's check writes the same file.
   ```

6. Run the verify. It passes.

**Verify:** `bash scripts/test-engine.sh tests/test_role_runs.py tests/test_role_sandbox.py tests/test_cards.py tests/test_no_duplicate_tests.py`

## Task 4

**A stop that does not publish logs why, as the done branch does**

- **Exists because:** `deliver()`'s stop branch (`engine/muster/adhoc.py:272-273`, `if event == "stop": return None`) drops `why`, so muster's runs log shows nothing about a failed check until the idle page ten minutes later.
- **Model:** `sonnet`
- **Files:** `engine/muster/adhoc.py`, `engine/tests/test_role_runs.py`.
- **Interfaces taken:** `runs.log(line)` and `runs.log_path()` (`engine/muster/runs.py:32-37`); `why` from `finish(run)` or `verify(run)` (the line `pr, why = finish(run) if role else verify(run)` just above). The pattern to follow is the done branch (about line 242): `runs.log(f"{card} {event}: the revision is not published and verified yet: {why}")`.
- **Interfaces given:** on a `stop` event that does not complete, muster's runs log (`<data dir>/logs/runs.log`) gets one line: `<card> stop: not finished yet: <why>`. The return value stays `None`.

### Steps, test first

1. In `engine/tests/test_role_runs.py`, after `test_a_failing_verify_publishes_nothing_and_stays_quiet` (fixtures `board`, `coder`, `run1`; helpers `flush_stop`, `fire`; constants `CARD`, `RUN`, all already in the file), add:

   ```python
   def test_a_stop_that_does_not_publish_logs_why(board, coder, monkeypatch):
       def fail(*args):
           raise core.CommandError("srt --settings: exit 1\n1 failed,   3 passed")
       monkeypatch.setattr(sandbox, "run", fail)
       flush_stop(monkeypatch)
       assert not runs.pending(CARD)  # still delivered: a turn end is not a page
       assert f"{CARD} stop: not finished yet: the verify command failed: 1 failed, 3 passed" in runs.log_path().read_text()


   def test_a_stop_with_no_pull_request_yet_logs_why(board, run1, monkeypatch):
       core.save_json(run1 / "run.json", RUN)
       fire(monkeypatch, "stop")
       runs.drain(CARD)
       assert not runs.pending(CARD)
       assert f"{CARD} stop: not finished yet: there is no open pull request yet" in runs.log_path().read_text()
   ```

   The `board` fixture (`engine/tests/test_runs.py:38`) starts with `"prs": []`, so `verify()` returns `"there is no open pull request yet"` (`engine/muster/adhoc.py:86`).

2. Run `bash scripts/test-engine.sh tests/test_role_runs.py`. Both new tests fail: the log has no such line.

3. In `engine/muster/adhoc.py`, `deliver()`, replace:

   ```python
       if event == "stop":
           return None  # a turn end is not success, and not a wait: the flush pages if it stays idle
   ```

   with:

   ```python
       if event == "stop":  # a turn end is not success, and not a wait: the flush pages if it stays idle
           runs.log(f"{card} {event}: not finished yet: {why}")  # issue 364: as the done branch logs it
           return None
   ```

4. Run the verify. It passes.

**Verify:** `bash scripts/test-engine.sh tests/test_role_runs.py tests/test_no_duplicate_tests.py`

## Task 5

**A pipeline's check keeps its output too: the fix coder gets both streams, and the branch-check page names the failure line and `verify.log`**

- **Exists because:** a pipeline task's check calls `sandbox.run` directly (`engine/muster/pipeline.py:1205` and `:1303`). When pytest prints its failures on stdout, the fix coder gets only `> srt --settings …: exit 1` (`pipeline.py:1208` reads `str(error)`), and the human's page after the branch fix says `the check of task N failed: srt --settings …: exit 1` (`pipeline.py:1306`). `deliver()` returns early for pipeline runs, so Task 3 never reaches them.
- **Model:** `sonnet`
- **Files:** `engine/muster/pipeline.py`, `engine/tests/test_pipeline_loop.py`, `engine/tests/test_pipeline_branch.py`.
- **Interfaces taken:**
  - `sandbox.check(command, cwd, contract, directory)`: runs `sandbox.run(command, cwd, contract, directory, "verify")`; on a `CommandError` with output, writes `<directory>/verify.log` and raises the same error.
  - `sandbox.output(error, lines=40, chars=4000)`: at most `lines` lines and `chars` characters. After a timeout, `no answer in N s` first. Then a tail of stdout, then a tail of stderr. Each stream gets half of the lines and half of the characters, and a stream that needs less gives the rest to the other. Each stream is cut from its start, so its last lines stay. With no output: the end of the last 40 lines of `str(error)`.
  - `adhoc.verify_failure(run, error)`: the failure line with secrets hidden, then ` (whole output: <run dir>/verify.log)` when the file exists.
  - `core.CommandError(message, stdout="", stderr="")`.
- **Interfaces given:** none new. The fix coder's brief keeps its shape (`The check '<cmd>' failed. Its output ends:` and up to 40 quoted lines, at most 4000 characters). `sandbox.output` now makes both cuts, so `coder_step()` no longer cuts with `[-40:]` or `[:4000]`. A `[:4000]` after the `> ` marks would cut the end of the two-stream tail: the test failure and stderr. `coder_step()` asks for 3900 characters instead: the `> ` marks add 2 characters to each of at most 40 lines, so the quote stays under 4000. The coder cannot read the run folder (its contract hides it, `engine/muster/roles.py`), so its brief holds the output itself and does not name `verify.log`. The human's page does name it.

### Steps, test first

1. In `engine/tests/test_pipeline_loop.py`, fixture helper `fakes` (about line 94), the inner `check` raises `core.CommandError(p["fail"])`. Replace that one line with:

   ```python
               # a CommandError as given carries the check's own stdout and stderr (sandbox.check, issue 364)
               raise p["fail"] if isinstance(p["fail"], core.CommandError) else core.CommandError(p["fail"])
   ```

   Then add these three tests right before `test_a_long_check_output_is_cut_to_its_last_40_lines` (fixture `pipe`; helpers `settle`, `advance`, `brief` are the file's own):

   ```python
   def test_a_check_that_prints_its_failures_on_stdout_gives_the_new_coder_that_output(pipe):
       """Issue 364: pytest prints its failures on stdout, and the error's own text holds only srt's header. 45 warnings
       on stderr must not push them out of the 40 lines."""
       warnings = "".join(f"DeprecationWarning {i}\n" for i in range(45))
       pipe["fail"] = core.CommandError("srt --settings /r/verify.srt.json: exit 1\n",
                                        "E assert 1 == 2\nFAILED tests/test_1.py::test_x\n1 failed in 0.1s\n", warnings)
       settle(pipe)
       advance(pipe)
       text = brief(pipe)
       assert ("The check 'pytest -q tests/test_1.py' failed. Its output ends:\n\n> E assert 1 == 2\n"
               "> FAILED tests/test_1.py::test_x\n> 1 failed in 0.1s\n> DeprecationWarning 8\n") in text
       assert text.count("> DeprecationWarning ") == 37 and "srt --settings" not in text
       assert "FAILED tests/test_1.py::test_x" in (runs.run_dir(pipe["card"]) / "verify.log").read_text()


   def test_a_check_that_hangs_tells_the_new_coder_it_hung(pipe):
       pipe["fail"] = core.CommandError("srt --settings /r/verify.srt.json: no answer in 300 s",
                                        "collected 40 items\n....... [ 17%]\n", "")
       settle(pipe)
       advance(pipe)
       assert "Its output ends:\n\n> no answer in 300 s\n> collected 40 items\n> ....... [ 17%]" in brief(pipe)


   def test_long_check_lines_do_not_push_the_failure_or_stderr_out_of_the_brief(pipe):
       """Issue 364 again: 30 long lines on stdout, then the failure, and an error on stderr. All of it must reach the
       new coder within the 4000-character cap."""
       stdout = "".join("x" * 200 + "\n" for _ in range(30)) + "FAILED tests/test_1.py::test_x\n1 failed in 0.1s\n"
       pipe["fail"] = core.CommandError("srt --settings /r/verify.srt.json: exit 1\n", stdout, "Error: boom on stderr\n")
       settle(pipe)
       advance(pipe)
       quoted = "\n".join(line for line in brief(pipe).splitlines() if line.startswith("> "))
       assert len(quoted) <= 4000
       assert quoted.endswith("> FAILED tests/test_1.py::test_x\n> 1 failed in 0.1s\n> Error: boom on stderr")
   ```

2. In `engine/tests/test_pipeline_branch.py` (it imports `core` and `runs`; fixture `br`; helpers `built`, `reviewed`, `settle`, `requests` are already imported), add right before `test_a_failing_check_after_the_fix_stops_and_retry_restarts_the_fix_coder`:

   ```python
   def test_a_failing_check_after_the_fix_names_its_failure_line_and_its_whole_output(br):
       """Issue 364: the page said only "srt --settings ...: exit 1" when the check printed its failures on stdout."""
       built(br)
       reviewed(br, ["p1"], [])
       br["fail"] = core.CommandError("srt --settings /r/verify.srt.json: exit 1\n",
                                      "FAILED tests/test_1.py::test_x\n1 failed in 0.1s\n", "")
       settle(br)
       [req] = requests(br)
       log = runs.run_dir(br["card"]) / "verify.log"
       assert (f"after the branch fix, the check of task 1 failed: 1 failed in 0.1s (whole output: {log})"
               in req["questions"][0]["text"])
       assert "FAILED tests/test_1.py::test_x" in log.read_text()
   ```

3. Run `bash scripts/test-engine.sh tests/test_pipeline_loop.py tests/test_pipeline_branch.py`. The four new tests fail: the brief quotes `srt --settings …: exit 1` (or only `no answer in 300 s`, or no `FAILED` line and no stderr line), the page has no `(whole output: …)`, and no `verify.log` exists.

4. In `engine/muster/pipeline.py`, `coder_step()`, replace:

   ```python
           sandbox.run(task["verify"], run["worktree"], walls, directory, "verify")
       except (core.CommandError, OSError) as error:
           publish.exclude_untracked(run)
           tail = "\n".join("> " + line for line in str(error).strip().splitlines()[-40:])[:4000]
   ```

   with:

   ```python
           sandbox.check(task["verify"], run["worktree"], walls, directory)
       except (core.CommandError, OSError) as error:
           publish.exclude_untracked(run)
           # A tail of both streams (issue 364): pytest prints its failures on stdout, the error's text holds stderr
           # only. sandbox.output makes the cut: 40 lines, and 3900 characters, so with the "> " marks (2 on each of 40
           # lines) the quote stays under 4000. It cuts each stream from its start and keeps "no answer in N s" first.
           tail = "\n".join("> " + line for line in sandbox.output(error, chars=3900).splitlines())
   ```

   Do not keep a `[:4000]` after it: that cut takes the end of the text, where the test failure and stderr are.

5. In `branch_fix_step()`, replace:

   ```python
               sandbox.run(task["verify"], run["worktree"], walls, directory, "verify")
           except (core.CommandError, OSError) as error:  # one fix round only: the human chooses
               publish.exclude_untracked(run)
               return stop(run, state, f"after the branch fix, the check of task {task['n']} failed: "
                                       f"{adhoc.last_line(error)}", "branch-check")
   ```

   with:

   ```python
               sandbox.check(task["verify"], run["worktree"], walls, directory)
           except (core.CommandError, OSError) as error:  # one fix round only: the human chooses
               publish.exclude_untracked(run)
               return stop(run, state, f"after the branch fix, the check of task {task['n']} failed: "
                                       f"{adhoc.verify_failure(run, error)}", "branch-check")
   ```

   `test_a_failing_check_starts_a_new_coder_with_its_output`, `test_a_long_check_output_is_cut_to_its_last_40_lines` and `test_a_failing_check_after_the_fix_stops_and_retry_restarts_the_fix_coder` must still pass unchanged: their errors hold no output, so `sandbox.output` gives the end of the last 40 lines of `str(error)` and `verify_failure` gives the last line with no file.

6. Run the verify. It passes.

**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_loop.py tests/test_pipeline_branch.py tests/test_cards.py tests/test_no_duplicate_tests.py`

## Not in this plan

- `test_core_run_keeps_stdout_of_a_failed_command` in the repro stays red. The design's orchestrator note rejects stdout in every `CommandError`'s text. See "The repro script after this plan" above.
- A check that exits non-zero with a stderr that is not text still raises `UnicodeDecodeError`, as today. `engine/muster/release.py:1005` reports exactly that case as "its error output is not text", so Task 1 keeps the stderr in the error's text strict. A stdout that is not text, and any output cut by a timeout's kill, is kept (Task 1).
- The other walled commands (`role_prepare` at `engine/muster/adhoc.py:524`, the untracked listing at `:530`) keep calling `sandbox.run` and write no log. The design asks for the verify command's output only.
