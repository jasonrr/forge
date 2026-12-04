# Muster recognises its own message when it has two wrappers (jasonrr/forge#292)

**Goal:** Muster confirms a send-back (the human's feedback, typed to the builder) when both `hc send` and Claude Code wrapped the message. Then it does not send the message twice, and the re-review can start.

**Design:** `docs/decisions/2026-12-04-sendback-delivery-confirmed.md`

**Branch:** `fix/sendback-delivery-confirmed`

**Verify the whole feature:** run the command on Task 1's Verify line. It runs the design's script, then the tests.

**Why this change, and not another:**

- The code must exist. Muster already removes each wrapper, with `PASTED` and `HC_SENT` in `engine/muster/launcher.py`. It only fails to use both on one message.
- The plan reuses those two patterns. It adds no new pattern and no package. The wrappers are private formats of two tools, and Python's `re` already reads them.
- Rejected: a longer wait, or a different retry. The saved hash is wrong, so no wait can make it match.

**Followed:**

- `docs/learnings.md`, the entry that starts "Hashing the UserPromptSubmit `prompt` as delivery evidence": save the hash of the text inside the exact wrapper, and test with a prompt wrapped as Claude Code wraps it.
- `docs/decisions/2026-12-03-send-back-module.md`: the send-back rules stay in `engine/muster/sendback.py`. This plan does not change them.

## Task 1

**Remove both wrappers in `prompt_seen`**

**Exists because:** without it, the saved hash is of `<hc …>message</hc>`, so muster never finds its own message, sends it again, and opens no re-review card.

**Model:** sonnet

**Files:**

- `engine/muster/launcher.py` (the function `prompt_seen`)
- `engine/tests/test_runs.py` (one new test)

**Interfaces:** `prompt_seen(directory, payload)` keeps its arguments. It still adds one line to `prompt-seen.jsonl`, with `sha256` (the hash of the whole prompt) and, for a wrapped prompt, `inner` (the hash of the text inside). Only the value of `inner` changes, and only when there are two wrappers. `seen`, `seen_at` and `other_prompt_since` read these fields and need no change.

**Pattern to follow:** `test_a_prompt_claude_wrapped_as_a_paste_is_seen_as_the_exact_text_sent` in `engine/tests/test_runs.py`. The new test uses the same `pasted` helper and the same `run1` fixture.

**Steps:**

1. Write the failing test. In `engine/tests/test_runs.py`, add it directly after `test_a_prompt_claude_wrapped_as_a_paste_is_seen_as_the_exact_text_sent`:

   ```python
   def test_a_prompt_hc_wrapped_and_claude_then_wrapped_as_a_paste_is_seen_as_the_exact_text_sent(run1):
       sha = lambda text: __import__("hashlib").sha256(text.encode()).hexdigest()  # noqa: E731
       brief = "the brief\nwith a second line"
       launcher.prompt_seen(run1, {"prompt": pasted(f'<hc from="t48">{brief}</hc>')})
       assert launcher.seen(run1, sha(brief))
       assert not launcher.seen(run1, sha(brief + " "))
   ```

2. Run `bash scripts/test-engine.sh tests/test_runs.py` from the repository root. The new test fails on its first `assert`.

3. In `engine/muster/launcher.py`, in `prompt_seen`, replace these three lines:

   ```python
       wrapped = PASTED.fullmatch(payload["prompt"]) or HC_SENT.fullmatch(payload["prompt"])
       if wrapped:
           record["inner"] = hashlib.sha256(wrapped.group("inner").encode()).hexdigest()
   ```

   with:

   ```python
       inner = payload["prompt"]
       for wrapper in (PASTED, HC_SENT):  # outermost first: Claude wraps what hc already wrapped
           wrapped = wrapper.fullmatch(inner)
           if wrapped:
               inner = wrapped.group("inner")
       if inner != payload["prompt"]:
           record["inner"] = hashlib.sha256(inner.encode()).hexdigest()
   ```

4. In the same function, replace the docstring (the text in triple quotes) with:

   ```python
       """A UserPromptSubmit hook's evidence that a prompt reached Claude: its sha256, kept beside the record,
       and for a prompt Claude wrapped as a paste, hc wrapped as sent from a terminal, or both, the sha256 of the text
       inside the wrappers as `inner`."""
   ```

5. Run the Verify command below from the repository root. It copies the script out of the design and runs it. Before the fix, the script prints `BUG hc_inside_paste` and exits 1. After the fix, it prints four `ok` lines. Then the tests run, and all pass.

**Verify:** `awk '/^~~~~sh$/{f=1;next} /^~~~~$/{f=0} f' docs/decisions/2026-12-04-sendback-delivery-confirmed.md > "${TMPDIR:-/tmp}/repro-292.sh" && sh "${TMPDIR:-/tmp}/repro-292.sh" && bash scripts/test-engine.sh tests/test_runs.py tests/test_launch.py tests/test_decisions.py`
