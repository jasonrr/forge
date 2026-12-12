# Type only into a ready agent

**Goal:** Muster types into an agent only when the agent is ready. And an agent's own ask command never closes the wait card it opened (the card that tells the human "the agent waits for you"), on whatever line of the shell command the ask is.

**Design:** `docs/decisions/2026-12-11-type-only-into-a-ready-agent.md`

**Branch:** `fix/type-only-into-a-ready-agent`

**Whole feature check:** `bash scripts/test-engine.sh` (the full engine suite; run it once, after both tasks. It takes about 25 minutes, or about 5 minutes as `bash scripts/test-engine.sh -n 6`, which uses 6 processes)

## What each part of the design became

| Part of the design | Task |
|---|---|
| `decisions.type_prompt` and `adhoc.catch_up` go on only for a state in `multiplexers.READY`, in one commit | 1 |
| `BUSY` is removed | 1 |
| An unknown state gets its own words, not "the agent was busy" | 1 |
| The `catch_up` docstring is updated | 1 |
| Tests: `done` in place of `unknown`, the worktree stays for `unknown`, `type_prompt` types nothing for an unknown state | 1 |
| `claude.asked_by_shell` checks every line, but not the text inside here-documents | 2 |
| The comment "on the command's first line" is updated | 2 |
| Tests: the `echo hi` row is True, rows for `set -e` and for a file that only names the ask command | 2 |
| The full suite runs at the end | Whole feature check, above |

The two tasks share no code. Either one can land without the other.

## Why this code

Both fixes must exist: the design's script shows each fault in the real code.

- **Ready check: reuse.** `multiplexers.READY` (`engine/muster/multiplexers/__init__.py`) is the list that exists. `hold.deliver` (`engine/muster/hold.py`), `pipeline.heard` and `adhoc.reconcile` already use it the same way. There is nothing new to own.
- **Ask check: one small pattern of our own.** These are the options:

| Option | Fit | Cost |
|---|---|---|
| Check every line, nothing more | Wrong for a file that only names the ask command | None |
| Python's `shlex` (standard library) | Splits words, but does not know here-documents | More code around it, and the same gap |
| A shell parser package, such as `bashlex` | Would know here-documents | The engine's first parser dependency, for one yes or no. Its health and license were not checked: there was no network |
| One short regular expression that removes here-documents, beside the pattern it helps | Hides a real ask when quoted text holds `<<WORD` and a later line is `WORD` | One line to own, but it can lose a question |
| The same, but it also steps over quoted text, comments and `<<<` (picked) | Right for each case in the tests, and it lost no ask in the check against real bash below | One pattern of a few lines to own |

The picked one is worth owning: it is one pattern in one file, with a test row for each shape it must know. No installed package reads shell commands.

## Issues #88 and #111 were not read

The design says to read issues #88 and #111 "if you can". The planner could not, and the coder cannot: these agents have no network. For #88, the debugger's notes name the cause and the fix, and the design's script shows the fault. For #111, this is what Task 2 rests on:

- **What is known.** The debugger's notes give the failing shape of #111: `set -e` on line 1, the ask on line 2. The debugger ran it through the real hook code: the wait card closed. Task 2 has that exact case as a test, in `test_claude.py` and in `test_runs.py`.
- **What was added.** Task 2 also tests the shapes a reviewer asked about: Windows line ends (CRLF), and a space after the end word.
- **What an unknown shape does.** If the pattern does not see the end of a here-document, the file's text stays in the command. An ask named in that text then counts as an ask, so the card stays **open**. It does not close. The real ask is still seen, because nothing was removed.

**For the human, before the merge:** read both issues with `gh issue view 88 --repo jasonrr/forge --comments` and `gh issue view 111 --repo jasonrr/forge --comments`. If #111 shows a command of another shape, send the pull request back with that command. It becomes one more row in the test list of Task 2.

## What was tried

The planner made both changes in a scratch copy of `engine/`.

- Each task's new tests failed on the old code and passed on the new code. Each Verify's test files took under 30 seconds.
- The design's script printed `FIXED: no fault found`.
- The ask pattern was compared with real bash on 18,000 random scripts, made from quoted text, comments, here-documents and asks. It missed no ask that bash ran, and it saw no ask that bash did not run. The shorter pattern missed an ask in about 2 of each 100 scripts.
- The full suite, with both changes: 4207 passed, 439 skipped, 1 failed. The one failure (`test_every_prompt_the_code_names_ships_in_git_and_none_is_orphaned`) runs `git ls-files`, and the scratch copy has no git.

## Records followed

- `docs/decisions/2026-12-04-sendback-delivery-confirmed.md`: the hook's evidence decides if a prompt arrived. This plan does not change that.
- `docs/decisions/2026-12-11-blocked-coder-gets-a-request.md`: a send that does not arrive gives the human the request again, with the reason on top. A new reason text flows through the same path.
- `docs/learnings.md`: "A herdr prompt to an idle agent with a muster wait card open" closes the wait. That is why a wrong close in Task 2 loses a real question.

## Task 1

**Type and move the worktree only when the agent is ready**

**Exists because:** `BUSY` names only two bad states, so Muster types into an agent whose state it does not know, and moves the files under it.

**Model:** `haiku`

**Files:**
- `engine/muster/decisions.py` (`BUSY`, `type_prompt`)
- `engine/muster/adhoc.py` (`catch_up`)
- `engine/tests/test_decisions.py`
- `engine/tests/test_send_back_follows.py`
- `engine/tests/state_known.py`

**Interfaces:**
- Takes: `multiplexers.READY`, which is `("idle", "done")`, and `multiplexers.DELIVERED`, which is `("working", "blocked", "done")`. Both modules already import `multiplexers`.
- Gives: `decisions.type_prompt(rid, run, text, since=0)` keeps its signature. It returns `None` when the text arrived, else a sentence that says why not. One new sentence is possible: `Not sent: Muster cannot tell if the agent is ready, so Muster did not send it`. Its callers show or log any sentence, so they do not change.
- Removes: `decisions.BUSY`. Only the two places in this task use it. Do not touch `BUSY_TAP` or `BUSY_RUN`: they are about the run's lock.

**Pattern to follow:** `hold.deliver` in `engine/muster/hold.py`, which checks `agent.get("agent_status") not in launcher.READY`.

**Background:** A multiplexer is the terminal program an agent runs in (herdr, Orca or herdr-core). Each one passes on a state it does not know, as `unknown`, `orca-<state>` or `hc-<state>`. The contract in `engine/muster/multiplexers/__init__.py` says that such a state is "neither ready nor delivered". `adhoc.catch_up` moves the run's worktree to the branch's newest commit just before a send-back is typed. So it must skip exactly the agents that `type_prompt` does not type to. Change both together.

**Steps:**

1. In `engine/tests/test_decisions.py`, find the `parametrize` list above `test_a_send_back_that_does_not_land_says_what_is_known_and_offers_a_retry`. Replace its last row:

   ```python
       ({"agent_status": "working"}, True, "Not sent: the agent was busy, so Muster did not send it")])
   ```

   with:

   ```python
       ({"agent_status": "working"}, True, "Not sent: the agent was busy, so Muster did not send it"),
       ({"agent_status": "unknown"}, True,
        "Not sent: Muster cannot tell if the agent is ready, so Muster did not send it")])
   ```

2. In the same file, add this test directly above `def test_a_gone_agent_fails(world):`, with two blank lines on each side:

   ```python
   @pytest.mark.parametrize("status", ["unknown", "orca-thinking", "hc-paused", None])
   def test_an_agent_in_a_state_muster_does_not_know_gets_nothing(world, status):
       """Each multiplexer passes on a state it does not know (multiplexers/__init__.py): neither ready nor delivered."""
       world.agent = {"agent_status": status}
       rid = feedback(world, {"action": "send"})
       decisions.execute(rid)
       assert state(rid)[0] == "failed" and world.prompts == []
       assert "Muster cannot tell if the agent is ready" in state(rid)[1] and "busy" not in state(rid)[1]
       assert len(decisions.for_run_card("t_1", "feedback")) == 2  # a retry request
   ```

3. In `engine/tests/test_send_back_follows.py`, in `test_the_worktree_follows_in_any_state_the_send_types_into`, change `"unknown"` to `"done"`. Keep the test's name. Then add this test directly after `test_the_worktree_of_an_agent_at_work_stays`, with two blank lines on each side:

   ```python
   def test_the_worktree_of_an_agent_in_an_unknown_state_stays(outside, send):
       outside["board"]["agent"] = "unknown"
       push(outside)
       assert send() == outside["old"]
   ```

4. In `engine/tests/state_known.py`, add the new test to `DIFFERS_ARTIFICIAL`, the list that holds the other `test_send_back_follows.py` tests. Put the line directly after the `test_the_worktree_of_an_agent_at_work_stays[role]` line. These tests write a run's records by hand, and a check in `engine/tests/conftest.py` fails any such test that this list does not name:

   ```python
       "tests/test_send_back_follows.py::test_the_worktree_of_an_agent_in_an_unknown_state_stays[role]": _HAND,
   ```

5. Run the Verify command. Seven tests must fail:
   - `test_a_send_back_that_does_not_land_says_what_is_known_and_offers_a_retry`: the new `unknown` case
   - `test_an_agent_in_a_state_muster_does_not_know_gets_nothing`: all four cases
   - `test_the_worktree_of_an_agent_in_an_unknown_state_stays`: both cases (`plain`, `role`)

6. In `engine/muster/decisions.py`, delete this line and the two blank lines after it:

   ```python
   BUSY = ("working", "blocked")  # an agent in one of these is not typed to
   ```

   Two blank lines must stay between the function above it (`delivered`) and `type_prompt`.

7. In `type_prompt`, replace the docstring with:

   ```python
       """Type text into the run's pane as its next prompt, once, and wait for the prompt hook's evidence: None once it
       is seen, else why not. Typed only to an agent that is there and ready (multiplexers.READY): not at work, not at a
       dialog, not in a state Muster does not know. Text the hook already saw (at or after `since`, epoch seconds) is
       never typed again. run carries evidence_dir."""
   ```

   Then replace these two lines:

   ```python
           if agent.get("agent_status") in BUSY:
               return "Not sent: the agent was busy, so Muster did not send it"
   ```

   with:

   ```python
           status = agent.get("agent_status")
           if status not in multiplexers.READY:
               if status in multiplexers.DELIVERED:  # at work or at a dialog: "done" is ready, so it is not here
                   return "Not sent: the agent was busy, so Muster did not send it"
               return "Not sent: Muster cannot tell if the agent is ready, so Muster did not send it"
   ```

8. In `engine/muster/adhoc.py`, in `catch_up`, replace the docstring with:

   ```python
       """Before a send-back is typed: the agent starts from its branch's newest commit on GitHub, or its push is
       refused. It skips only the agents the send does not type to: gone, or not ready (multiplexers.READY), so busy or in
       a state Muster does not know. Never raises: the send goes on, and the log says why the worktree stayed."""
   ```

   Then replace this line:

   ```python
           if agent is None or agent.get("agent_status") in decisions.BUSY:
   ```

   with:

   ```python
           if agent is None or agent.get("agent_status") not in multiplexers.READY:
   ```

9. Run `grep -rnw "BUSY" engine/muster engine/tests`. It must print nothing. Then run the Verify command. All tests must pass.

**Verify:** `bash scripts/test-engine.sh tests/test_decisions.py tests/test_send_back_follows.py`

## Task 2

**See the agent's own ask on every line of its shell command**

**Exists because:** with `set -e` on line 1 and the ask on line 2, Muster takes the ask command's result as the human's answer and closes the wait card, so nobody answers the question.

**Model:** `haiku`

**Files:**
- `engine/muster/claude.py` (the comment above `ASKED_BY_SHELL`, a new `HERE_DOCUMENT`, `asked_by_shell`)
- `engine/tests/test_claude.py`
- `engine/tests/test_runs.py`

**Interfaces:**
- Gives: `claude.asked_by_shell(event, payload) -> bool` keeps its signature. Its two callers, `adhoc.handle` (`engine/muster/adhoc.py`) and the issue-run hook in `engine/muster/events.py`, do not change.
- Takes: nothing from another task.

**Pattern to follow:** `ASKED_BY_SHELL` in `engine/muster/claude.py`: a compiled pattern at module level, with a comment above it that says what it matches and what it does not.

**Background:** Codex, pi and omp agents have no dialog tool. They ask the human with a shell command: `muster hook notification <<'MUSTER_QUESTION'`, then the question, then `MUSTER_QUESTION` on its own line. That opens a wait card. When the shell command ends, the agent sends a `PostToolUse` event. `asked_by_shell` must see that this event belongs to the ask, so that the card stays open. A here-document is the block of text between `<<'WORD'` and the line `WORD`. It is data and not a command. So a file written that way, which only names the ask command, is not an ask.

The two possible mistakes are not equal. If Muster takes other text for an ask, the card stays open a little longer. If Muster misses a real ask, the card closes and the human's question is lost. So the pattern must never remove a real ask. For example, `git commit -m 'x <<END'` opens no here-document: the `<<END` is inside quotes. The pattern therefore steps over quoted text, comments, `((...))` sums and `<<<` before it looks for `<<`.

**Steps:**

1. In `engine/tests/test_claude.py`, in the `parametrize` list above `test_asked_by_shell_matches_only_the_ask_commands_shape`, replace this row:

   ```python
       ("echo hi\nmuster hook notification <<'X'\nWhy?\nX", False),
   ```

   with these rows (`ASK` is defined just above the list):

   ```python
       ("echo hi\nmuster hook notification <<'X'\nWhy?\nX", True),
       ("set -e\n" + ASK, True),
       ("cat > q.txt <<'EOF'\nWhy?\nEOF\nmuster hook notification < q.txt", True),
       ("cat > q.txt <<'EOF' && muster hook notification < q.txt\nWhy?\nEOF", True),
       ("echo $((1 << n))\n" + ASK, True),
       ("cat > notes.md <<'EOF'\nTo ask, run:\nmuster hook notification\nEOF", False),
       ("cat > notes.md <<-EOF\n\tmuster hook notification < q.txt\n\tEOF\nls", False),
       ('cat > "my notes.md" <<"EOF"\nmuster hook notification\nEOF', False),
       ("git commit -m \"$(cat <<'EOF'\nmuster hook notification\nEOF\n)\"", False),
       # `<<END` opens no here-document in these, so the ask before the line END is run
       ("git commit -m 'x <<END'\nmuster hook notification < q.txt\nEND", True),
       ('git commit -m "x <<END"\nmuster hook notification < q.txt\nEND', True),
       ("git commit -m 'x\n<<END\n'\nmuster hook notification < q.txt\nEND", True),
       ('echo "$(date) <<END now"\nmuster hook notification < q.txt\nEND', True),
       ("git commit -m \"$(cat <<'EOF'\nWhy\nEOF\n)\"\necho \"a <<END b\"\nmuster hook notification < q.txt\nEND", True),
       ("# don't <<END\nmuster hook notification < q.txt\nEND", True),
       ("cat <<< END\nmuster hook notification < q.txt\nEND", True),
       ("echo $((1 << n))\nmuster hook notification < q.txt\nn", True),
       # Windows line ends, and a space after the end word: no end is seen, so nothing is removed
       ("set -e\r\n" + ASK.replace("\n", "\r\n"), True),
       ("cat > notes.md <<'EOF'\nWhy?\nEOF \n" + ASK, True),
   ```

2. In `engine/tests/test_runs.py`, replace the decorator and the first line of `test_an_ask_by_shell_keeps_its_wait_open_until_the_answer_is_typed`:

   ```python
   @pytest.mark.parametrize("kind, kept", [("codex", True), ("claude", False)])
   def test_an_ask_by_shell_keeps_its_wait_open_until_the_answer_is_typed(board, run1, monkeypatch, kind, kept):
   ```

   with:

   ```python
   @pytest.mark.parametrize("kind, command, kept", [
       ("codex", ASKED, True), ("codex", "set -e\n" + ASKED, True), ("codex", "ls", False), ("claude", ASKED, False)])
   def test_an_ask_by_shell_keeps_its_wait_open_until_the_answer_is_typed(board, run1, monkeypatch, kind, command, kept):
   ```

   In the body of that test, change `tool_input={"command": ASKED}` to `tool_input={"command": command}`. Change nothing else in the test.

3. Run the Verify command. These 15 tests must fail:
   - In `test_claude.py`, 14 cases: each new or changed row above that says `True`, except the row with `&&`, which has the ask on line 1.
   - In `test_runs.py`, 1 case: `set -e`, then the ask.

   The other new rows pass already. They keep the fix from going too far.

4. In `engine/muster/claude.py`, in the comment above `ASKED_BY_SHELL`, replace the words `on the command's first line:` with `on any line of the command:`.

5. Directly below the `ASKED_BY_SHELL = ...` line, add:

   ```python
   # A here-document's text is data (a question, a file being written), so an ask it names is not run. Group 1 is the
   # rest of the line that opens it: still a command. The first two lines of the pattern step over what can hold a `<<`
   # that opens none: an escape, quoted text, a comment, a sum, a `<<<`. Quoted text with a here-document inside it,
   # "$(cat <<'EOF', is not stepped over, so the `)"` that ends it is. With no end word there is no match and the text
   # is kept: a wrong ask only keeps a wait card open, a missed one loses a question.
   HERE_DOCUMENT = re.compile(r"""
       \\. | '[^']*' | "(?:\\[\s\S]|\$(?!\([^()"']*<<)|[^"\\$])*" | ^[ \t]*\)"
       | (?<!\S)\#.* | \(\(.*?\)\) | <<<
       | (<<-?[ \t]*(['"]?)\\?(\w+)\2(?![^\s;&|<>)]).*)\n(?:.*\n)*?\t*\3$""", re.M | re.X)
   ```

6. In `asked_by_shell`, keep the docstring and replace the `return` statement:

   ```python
       return (event == "prompt" and payload.get("hook_event_name") in ("PostToolUse", "PostToolUseFailure")
               and isinstance(command, str) and bool(ASKED_BY_SHELL.search(command.split("\n", 1)[0])))
   ```

   with:

   ```python
       if event != "prompt" or payload.get("hook_event_name") not in ("PostToolUse", "PostToolUseFailure") \
               or not isinstance(command, str):
           return False
       commands = HERE_DOCUMENT.sub(lambda found: found[1] or found[0], command)  # what was only stepped over stays
       return any(ASKED_BY_SHELL.search(line) for line in commands.split("\n"))
   ```

7. Run the Verify command. All tests must pass.

**Verify:** `bash scripts/test-engine.sh tests/test_claude.py tests/test_runs.py`

## Known limit

- **An ask too many.** A quoted text of more than one line, such as a commit message, with the ask command alone on one of its lines still counts as an ask. So does the text of a here-document whose end Muster does not see. An open wait card then stays open until the agent's next event. That is the safer mistake.
- **An ask missed.** This loses the question, so the pattern avoids it. It is still a pattern and not a full shell parser. Quotes inside quotes can put it out of step. To lose an ask, the command then also needs a bare `<<WORD` in quoted text before the ask, and a line that is only `WORD` after it. The old code missed every ask after line 1.

## Not in this plan

- `muster reply` (`engine/muster/track.py`) also types into an agent in an unknown state. The design does not name it. It does not use `type_prompt`, and it sends words that the human typed just then.
