# Test relay replay and terminal ownership across changes

**Design:** `docs/decisions/2026-12-26-audit-relay-replay.md`
Branch `feat/audit-relay-replay`
Verify with `bash scripts/test-engine.sh tests/test_relay.py tests/test_orca.py -n 4`.

## Task 1
**Check replay boundaries and ownership on the second observation**

**Exists because:** One initial historical event cannot expose a later false live event and an unchanged process tree cannot expose stale ownership.
**Model:** sonnet
**Files and interfaces:** engine/tests/test_relay.py and engine/tests/test_orca.py, using Relay.watch, emit and multiplexers.track_owner.
**Steps:** In test_watch_replays_more_than_live_queue_capacity keep the 300 ordered events but put another track at the end. Check both historical track markers. Emit a new live track under the relay lock after reading history and assert its identity, sequence and absence of a true replay marker. Set a bounded socket read like the healthy watcher case. Close reader and stream, join and assert exit and empty watchers. In the existing process table pattern test the same agent start time with two distinct children, one reporter and one foreground. Validate a successful control then reparent only one of them between reads, in both variants, and require refusal. Follow December 17 relay and December 18 multiplexer decisions. The lead repeats isolated faults marking only the first event and checking only the agent ancestry and records results beside the audit.
**Verify:** `bash scripts/test-engine.sh tests/test_relay.py tests/test_orca.py -n 4`
