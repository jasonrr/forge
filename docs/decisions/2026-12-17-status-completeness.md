# Status tells readers when its run list is incomplete

Issue: #763. Approved by Jason through the dispatcher on 2026-12-17.

## Problem

`engine/muster/status.py` skips unreadable `run.json` files in `records()` and failed rows in `snapshot()`. JSON and exit 0 cannot distinguish absence from unreadability. One bad record must not hide readable runs. PR #759's finished-track checks require successful readers but cannot detect today's successful partial response.

## Chosen approach

Jason chose the smaller response contract: add top-level `complete: true|false` and `omitted` to status. Keep exit 0 and all readable rows. Report unreadable records and failed row projections, including a file disappearing during projection. Preserve deliberate exclusions of archived runs and unrelated records. Diagnostics follow existing display/redaction rules.

Home shows one health line, for example `Run list incomplete — 1 run could not be read`, and keeps its buttons. Consumers that conclude no run owns a worktree from a missing row must check completeness and stop on false: the skills' finished-track checks and any equivalent engine readers found by the caller audit. Keep API 3 with additive fields. Audit direct readers of `status.records()` in relay and release separately; use a completeness check wherever a missing row authorizes an ownership decision.

Follow the surface boundary in `2026-11-29-forge-muster-merge.md`, record ownership in `2026-12-10-one-stored-run-state.md`, and existing status/consumer test patterns. Tests cover readable and unreadable records together, projection failure/disappearance, a complete empty list, recovery, unchanged CLI exit 0, Home health with buttons retained, and ownership readers stopping on explicit false.

## Cut and why

No exit code change and no disabled Home actions, per Jason. No automatic repair, retry loop, new store or cache: they do not establish completeness. Do not hide healthy rows because another record failed.

## Open questions

None. Jason approved this smaller design and instructed plan, build, review, rebase, CI and merge for all twelve issues.

## Deviations

- T1 commits c1fda096, 462c3620 — deviation: queue saturation also propagates enqueue failure so Send, Allow and Cancel cannot falsely report success; review regressions cover these callers — not fixed: none
- T2 commits 35a21ebb, c43535a9, ea63166c, 147d0e21 — deviation: dead-code removal (#109) has no failing behavioral regression; delivered ensure no-op verified before and after. Non-dialog missing-agent failure retains retry semantics — not fixed: none
- T3 commits 47bb0948, 93c4b3f8, 76159b70, 7b638d2f, d73d4da2, 45175de2, 416c0ec0, deb5c600, c8a709a3 — deviation: draft text uses the existing Home file reader; archive notice is derived from retained files instead of stored as a problem. Review preserved formatted/list closing references and old publication evidence; uncertain copies have neutral wording — not fixed: none
- T4 commits ba1d98d2, c939a88f — deviation: preserves the later stored-state design's reopen observation for closed unmerged PRs; shared PR reads retain bot credentials and an actual idle nudge rechecks waits freshly — not fixed: none
- T5 commit dc198b73 — deviation: removed the remaining live old_reading fallback too, so no reader of legacy words survives the authorized migration deletion — not fixed: none
- T6 commits c92f0ac0, 1f83c0da, 45102194, ba9ab130, 01542fdd, b25a61a9, 947455f9 — deviation: ownership scans retain legacy raw records while display projections report omissions; auxiliary malformed problem rows and permission-suppressed file probes are covered. The cross-repository regression was also run against the restored original condition after the initial fix to establish its red result. API documentation updated — not fixed: none
- T7 commits f47aa273, b078bdfa, 75d5d5e9, 8d9c9718, a5bb2e34 — deviation: the same stalled-write path includes serve forwarding and ordinary replies, now bounded by the existing request timeout. Replay uses an append-only prefix instead of duplicating history; idle watches and healthy final events remain. Handler regressions were also checked against the restored original timeout reset — not fixed: none
- integration commit 3ef59b95 — deviation: rebase preserves upstream archived-release rows, carrier holds and debugger fallback. Problem display uses raw records so stricter live-row validation does not hide archived retained-document notices — not fixed: none
- Review fixes commits 061cda8c, 8ac08d5d — deviation: conflict ownership scans use raw records and refuse a matching branch with no usable clone; revision test fakes follow the shared PR read required for close/reopen observation. Release carrier checks refuse incomplete raw scans, use Full access saved merged PRs and conservatively retain uncertain carrier locks. A dangling run-record symlink is an omission, while status remains API 3 and exits 0. The new carrier and symlink regressions failed before their fixes; targeted conflict, decision and revision suites passed 262 tests, release and status suites passed 442 tests, and Ruff passed — not fixed: none
- Follow-up review commit 2f30f2ce — deviation: a saved Full access PR reading with no merged PR does not hold an unrelated release; an absent reading still retains the lock, and saved merged PR identity still identifies a carrier. The unrelated-release regression failed before the fix; the release suite passed 359 tests and Ruff passed — not fixed: none
- Integration test fix commit 572e21b0 — deviation: two shared state-walk record fakes forward scan arguments and omission collectors to the real reader while retaining their extra fixture row. The full-run log exposed the failures; selected state walks and crash walks passed 16 tests with 16 later crash points skipped, and Ruff passed — not fixed: none
