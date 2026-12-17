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

- T1 commits 9caf558d, 18d4ae7e — deviation: queue saturation also propagates enqueue failure so Send, Allow and Cancel cannot falsely report success; review regressions cover these callers — not fixed: none
- T2 commits 6bec994b, ec90ed8f, 3880a21c, 78a355bd — deviation: dead-code removal (#109) has no failing behavioral regression; delivered ensure no-op verified before and after. Non-dialog missing-agent failure retains retry semantics — not fixed: none
- T3 commits 9c5229c6, 4c6f10f9, ad67731e, ed4351f5, c8cf8814, bdfeccee, 7cb9a22d, 5539b499, 2530d855 — deviation: draft text uses the existing Home file reader; archive notice is derived from retained files instead of stored as a problem. Review preserved formatted/list closing references and old publication evidence; uncertain copies have neutral wording — not fixed: none
- T4 commits d8dcb11e, 2be8f910 — deviation: preserves the later stored-state design's reopen observation for closed unmerged PRs; shared PR reads retain bot credentials and an actual idle nudge rechecks waits freshly — not fixed: none
- T5 commit cbb55104 — deviation: removed the remaining live old_reading fallback too, so no reader of legacy words survives the authorized migration deletion — not fixed: none
- T6 commits 5fad6b80, 5fbe285a, d1e0f392, 2705ed60, e6d95e93, a073457d, a767cfba — deviation: ownership scans retain legacy raw records while display projections report omissions; auxiliary malformed problem rows and permission-suppressed file probes are covered. The cross-repository regression was also run against the restored original condition after the initial fix to establish its red result. API documentation updated — not fixed: none
- T7 commits e8877cbe, 8f81b3ee, bdd5efbe, 2a9979f3, 5de11509 — deviation: the same stalled-write path includes serve forwarding and ordinary replies, now bounded by the existing request timeout. Replay uses an append-only prefix instead of duplicating history; idle watches and healthy final events remain. Handler regressions were also checked against the restored original timeout reset — not fixed: none
