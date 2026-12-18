# Record engine facts only (#385)

## Problem

PR #761 shipped with Leave it unchanged; #385 and #728 remain open. The publication experiment could expose secrets. Jason chose on 2026-12-17: publish no command or script text, only engine facts. Once approved, this replaces the publication part of `2026-12-17-stops-states-and-rechecks.md`. It follows the facts-in-fields, stored-state and own-secret-redaction decisions and the state-names learnings.

## Chosen approach

Select fields explicitly. No freeform evidence enters publication arguments. This approach needs no shell parser or redactor.

- **Which check:** an engine-owned label (`deploy workflow` plus its numeric GitHub run ID, or `live check`). Never a configured command, workflow title or agent-supplied name.
- **When:** the UTC time muster observed that result, recorded at the observation boundary.
- **Exit code:** the integer returned by a process muster actually ran. Capture it as a structured fact at the process boundary; never extract it from diagnostic text. A timeout, failed launch, old record or GitHub workflow with no captured integer says `not captured`.
- **Link:** a canonical GitHub workflow-run, pull-request or issue URL, validated against the run's repository and numeric ID. No query string, arbitrary URL or local path. Missing facts say `not observed` or `not captured`; they are never guessed. A debugger report alone has no engine-observed check result: publish that explicit absence and its engine receipt time, with an associated link only when known. Do not execute a reproduction to fill the gap.

Trade-off: diagnosis and reproduction stay local. Exclude root-cause prose, configuration values, commands, scripts, stdout/stderr, logs, prompts, arbitrary titles and filenames from publication.

```text
Root cause
Record it: Publish engine check facts in an issue.
[ Fix it ] [ Record it ] [ Dismiss it ] [ Roll back* ]

Not live
[ Roll back ] [ Record it ] [ Dismiss it ]
* Only for a failed release, as today.
```

Record it comments on the existing issue or opens one with an engine-written title; the issue stays open. Reuse `publish.issue_comment` / `publish.open_issue`, stable markers and existing request/move records. Save the facts and original target before posting; lost responses cannot duplicate issues. Existing supersession rules apply. GitHub failure leaves Record it pending; Stop/Archive remain usable. Dismiss it posts nothing. Stored runs end in `recorded`/`dismissed` with null steps; Full access gains no lifecycle. Preserve approved yolo permissions: Fix it or Record it, never Dismiss it or Roll back.

Tests: forbidden text never reaches publication; missing facts stay explicit; interrupted posts deduplicate; Dismiss it posts nothing; Stop/Archive work; both answer paths replay. Use isolated test homes.

## Cut and why

No redaction changes, shell parsing, evidence execution, report splitting, new process/store or publication-specific admission/hold. Existing retry records and #389 holds suffice. No implementation before approval.

## Open questions

None. Jason approved this design as written, including the dialog mockup and explicit missing-fact words, on 2026-12-17.

## Deviations

- T1 commits cb18c81b, 106801ab, e59a82ea, 94ada518 — deviation: none. Structured subprocess status, engine observations and selected-fact publication use existing records/helpers. Review fixed inconsistent workflow links and malformed snapshots; real-helper lost-response tests and repository-path collision tests are permanent. Parent verification: 498 scoped tests passed; final scoped review clean — not fixed: none.

### Existing controls clarified

Jason chose to preserve existing availability: Archive on already-merged Not live runs, and Stop/Archive on pre-merge debugger runs. This work adds no post-merge Stop behavior. Existing request-retention and supersession rules still apply.

- T2 commit fa2e0f64 — deviation: completed Root answer walks early, forwarded subprocess result capture in their fake, and projected pending publication/completion from one existing snapshot. Review restored advisory mismatch precedence; no hold or new Stop behavior. Parent verification: 541 scoped tests plus 355 after the precedence correction; independent focused review: 15 passed. — not fixed: none

- T3 commit dfaf3542 — deviation: reuse the existing request outcome to finish direct Record/Dismiss acknowledgment after a crash; persist stored-owner local finalization before acknowledgment. Corrected branch-inconsistent rollback fixtures and completed golden/minimal-request/Full access callers found by the full suite. Parent scoped verification: 903 engine, 215 Home and 228 caller tests; two independent task reviews clean. — not fixed: none


### Record it recovery correction

Jason chose to open a new issue in the run’s own repository when the saved target is invalid. Valid targets stay frozen; the shared publisher also handles invalid targets frozen by older versions. New launches reject nonpositive issue numbers before reading GitHub or starting a run.

The Not live fallback uses the existing failed-command records and the same `TRIES` cap as the Root cause move. Both paths use `recording()` for the human’s recovery/archive line. Recover clears the existing failure record and replays the same saved request; Archive retains its existing release-request behavior. This includes direct Full access completion and adds no run lifecycle or retry mechanism.

Review correction e09889b1: a counted failure can precede saving the selected facts. Status and Recover recognize that existing counter even when the request has no publication record; no additional marker or state is needed.
