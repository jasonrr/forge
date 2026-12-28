# Keep Full access sessions present until there is evidence they ended

**Design:** `docs/decisions/2026-12-28-end-of-run-lifecycle.md`

Branch `fix/run-liveness`. Verify with `bash scripts/test-engine.sh tests/test_track_sweep.py tests/test_track_reply.py tests/test_track_sessions.py && bash hooks/track.test.sh`.

PR 1 only (#1020, #1021, #1022, #1034), Full access here. PR 0 (#1031) landed. Merge 1 then 2 then 3, then separate Home PR 4 after both 2 and 3. Preserve sibling deviations. No release.
At 13:51 ET Dec 28 the accessible journals spanned about 104 minutes today (49 lines). Three gone=true, no reversal or ps-failed. This short window cannot establish frequency or rule out #1022.

## Task 1
**Decide presence once and journal changes under the session lock**

**Exists because:** A nested agent hides a living parent, a replacement masks a quiet death and repeating ps misreports transient failures (#1020, #1022, #1034).

**Model:** sonnet

**Files and interfaces:** engine/muster/track.py, multiplexers/{__init__,herdr_core,orca,relay}.py there, engine/tests/test_track_sweep.py and affected engine tests. Follow session_owns_track(unknown_raises=True), multiplexers.Unknown and journal.write. Shared track_owner serves herdr.py:484, orca.py:619, tmux.py:294 and rex.py:372. Follow docs/learnings/multiplexers.md on transient foreground loss and the 2026-12-20 agent inbox decision on delivery proof.

**Steps, test first:**
1. Use sweep_with, NOW, fake os.kill and start_time. Assert a matching process wins without checking a nested owner, dead/reused quiet working and asking lose even with a replacement, fresh working waits, stopped checks immediately. Cover /clear with live process and no new wait, stopped recovery only with own process, no recovery for gone working. Update obsolete pane-first expectations. Test no pid/address at 86399 and 86400 seconds. Confirm actual row reads ended-session.
2. Fail ps twice then recover alive or dead, assert one read per check, unchanged gone during uncertainty and exactly one unknown start and end with ps-failed at onset, exact gone reasons and receipt only on change. Exercise both shared owner start samples and Herdr desktop through pidless sweep, genuine mismatch, adapter failure and failed journal write followed by receipt.
3. Replace why_not_alive with one process reading returning verdict and reason. Keep alive returning True/False/None for existing truth tests and fail closed on delivery. Propagate failed owner ps distinctly via Unknown, including process table failures. Preserve other adapter uncertainty. Test and propagate failed ps from pidless relay agent lookup without weakening delivery checks or changing ordinary relay callers. Under gone's lock prefer valid pid, else check pane, else expire at one day. Persist only an unknown flag in existing session JSON for transition logging, never read journal for state. Preserve recovery restrictions and receipt guards. No status writes.
4. In test_track_reply.py change the failed ps expectation to None and verify delivery refuses it. Cover blank ps output as failure. Include Orca foreground ps in owner failures. Test a hook that saved a pid without started and a later unrelated process at that pid. Absence still proves death, but existence alone cannot reverse gone or prove identity. Use pane evidence if available for this incomplete identity, otherwise leave the mark unchanged while the pid exists. Keep existing alive(pid) behavior for other callers. Reopen session JSON on the second unknown sweep to prove deduplication after restart. A lost journal append stays best effort.

**Verify:** `bash scripts/test-engine.sh tests/test_track_sweep.py tests/test_track_reply.py tests/test_track_sessions.py`

## Task 2
**Report proven Codex pids and restore sessions on ask and stop**

**Exists because:** Non-relay Codex sessions can lack process identity (#1021) and fresh evidence can leave a session gone.

**Model:** sonnet

**Files and interfaces:** hooks/track.sh, hooks/track.test.sh, hooks/AGENTS.md, engine/muster/track.py and engine/tests/test_track_sessions.py or test_track_sweep.py. Follow docs/learnings/harnesses.md on parent identity and docs/decisions/2026-12-23-relay-codex-hooks.md.

**Steps, test first:**
1. Extend hook fixtures to assert a proven non-relay Codex reporter supplies pid, unproven does not, numeric payload survives and relay still works. Remove only the relay condition around reporter_proven pid injection. Update hook comment and rules.
2. Test accepted ask and stop on gone sessions clear the mark and journal one hook reversal each. Include nowait Stop retaining the question. Set gone=False in hooked after stale-event guards, as for prompt, outside the nowait exception. Preserve session-end semantics. Assert older ask and stop events cannot reverse gone, session-end does not restore it, and a journal append failure still allows the hook receipt.

**Verify:** `bash hooks/track.test.sh && bash scripts/test-engine.sh tests/test_track_sessions.py tests/test_track_sweep.py`
