# Make merge and release readiness consistent across requests, status and execution

**Design:** `docs/decisions/2026-12-16-merge-release-consistency.md`
Branch: `feat/p2-a-sandboxed-run-stays-under-your-move`
Whole-feature verification: `bash scripts/test-engine.sh` then `cd engine && uv run ruff check muster tests`, and `node --test home/*.test.js`.

Prior art: progress.who_acts already consults decisions.unready for merged requests; release.carried proves commit ancestry through waiting; checks.json keeps polling independent of request change times. Follow docs/decisions/2026-12-16-merge-button-only-when-mergeable.md and docs/learnings.md sections merge-button-only-when-mergeable and release-request-carries-hand-pushed. Preserve all five requested fixes; no unresolved finding in scope is replaced by a follow-up issue.

## Task 1
**Align Sandboxed ownership and release CI waits with request readiness**

**Exists because:** a disabled action must not claim the human can act unless intervention is needed, and CI reads cannot wait forever without asking for help.
**Model:** sonnet
**Files:** engine/muster/progress.py, engine/muster/states.py, engine/muster/decisions.py, engine/muster/release.py; engine/tests/test_state_walk.py, engine/tests/test_release.py and related existing progress/state-word tests if their contracts change.
**Interfaces:** keep unready's {label, why, stuck} shape; retain checks.json and release record storage; who_acts is the shared status/told actor. Follow who_acts' existing merged-release override and ci_read's saved since field.
**Steps, test first:** add a recommended-run walk with running checks, stuck checks, then recovery; assert actor, why and words agree and the request remains open. Preserve explicit independent human questions and automatic merge ownership. Add clock-driven CI tests for none/unread/runs aging, transitions among non-passing kinds without timer reset, pass recovery and legacy records. Use RUN_GRACE for none/unread, DEPLOY_WAIT for runs; keep Release now disabled when stuck. Retain since across continuous non-passing kinds, reset on passing/new commit. For legacy CI missing a finite numeric since, initialize from a valid numeric at, otherwise now, and persist it on the next ci_read; never restart an initialized clock merely because kind changes. Implement human recommended to nobody only for temporary unready with no independent human wait; add WHY and told for that pair including actual reason. Inspect calls to who_acts, told and why_line, and keep actor/text consistent.
**Verify:** `bash scripts/test-engine.sh tests/test_state_walk.py tests/test_release.py`

## Task 2
**Back off stuck merge-check polling without delaying running checks**

**Exists because:** failed checks and conflicts currently ask GitHub every minute indefinitely.
**Model:** sonnet
**Files:** engine/muster/decisions.py; engine/tests/test_track_merge.py, engine/tests/test_decisions.py.
**Interfaces:** read_checks still returns (reading, asked); polling metadata stays in checks.json and never refreshes the request's last-change clock. Follow current same-head cache invalidation and tried timestamp handling.
**Steps, test first:** write boundary tests for failed checks, DIRTY/BEHIND and other permanently blocked states, running checks, failed reads, new heads and repaired checks. Stuck conditions take 600 seconds; running/progressing checks retain 60 seconds; successful green and unread attempts retain existing CHECKS_OLD behavior. A failed check remains stuck even when another check runs; derive it from saved facts rather than busy-agent presentation. Preserve failed-read cooldown independently of the old verdict. Update existing tests that explicitly expect stuck states to refresh at 60/200 seconds to the approved timing. Keep the tap's fresh GitHub verification unchanged. Audit track.read_pr and decisions.obsolete, which can also refresh readings; test actual sweep call counts.
**Verify:** `bash scripts/test-engine.sh tests/test_track_merge.py tests/test_decisions.py`

## Task 3
**Make check names literal and safe across current and saved readings**

**Exists because:** PR-controlled check names enter terminal output and request Markdown through both result and failed.
**Model:** sonnet
**Files:** engine/muster/release.py, engine/muster/decisions.py; engine/tests/test_release.py, engine/tests/test_decisions.py, engine/tests/test_track_merge.py, engine/tests/test_cards.py if output fixtures need updates.
**Interfaces:** keep rollup/checks return shapes and old_reading's fixed result prefix/suffix; preserve secret redaction. Follow core.display for hidden-character neutralization and adhoc.said for whitespace collapse. Do not add dependencies.
**Steps, test first:** cover tabs/newlines, ANSI escapes, invisible formatting, Markdown delimiters/links and token shapes in CheckRun.name and status context. Test both result and failed, newly persisted and old checks.json; repeated read/render must be idempotent. Trace every consumer of rollup, checks, checks_file, verdict_of and unready; normalize names at the shared boundary and old saved reading boundary, and ensure Markdown punctuation is rendered literally at the prose boundary without adding escaping on every read. Use normalized plain names in rollup and saved failed; make prose names Markdown inline-code spans, with a backtick delimiter longer than any run in the name and padding for edge spaces/backticks. Keep the fixed result prefix/suffix. At checks_file, reconstruct failed-check result from normalized failed rather than escaping an already-formatted result; legacy result-only sentences use old_reading extraction before rendering. This makes repeated reads stable without a new record version. Preserve fixed machine-parsed sentences and names used for GitHub calls. Execute a CLI refusal test and inspect Home/herdr rendering consumers; keep policy in engine rather than surface-specific readiness branches.
**Verify:** `bash scripts/test-engine.sh tests/test_track_merge.py tests/test_decisions.py tests/test_release.py tests/test_cards.py`

## Task 4
**Use proven ancestry for tied release membership in requests and deploy records**

**Exists because:** comparing production to a target omits ancestors already on production; including all timestamp ties wrongly includes descendants.
**Model:** sonnet
**Files:** engine/muster/release.py; engine/tests/test_release.py.
**Interfaces:** carries and begin_deploy must agree on exact carried changes; upto's refuse and advance callers must retain their intended behavior. Follow release.carried: waiting(repo, target_sha, candidate_sha) status identical/behind proves target contains candidate.
**Steps, test first:** reproduce #702 with tied merges and a manual production push. Pair it with existing descendant exclusion test at test_release.py's test_a_change_merged_in_the_same_second_is_carried_only_when_the_move_carried_its_commit. Cover three tied changes, production identical/ahead/behind target, list order changes, already answered older requests, rollback cards, and interrupted replay. Centralize tied-membership proof for carries and begin_deploy while preserving earlier-timestamp behavior. Do ancestry reads before local membership mutation; failed reads leave local release records and requests unmodified for retry. A read failure after GitHub accepted a branch push must retain existing moving evidence, retry membership on the next pass, and finish recording the accepted move without pushing again; do not claim the external branch was unmodified. Inspect every upto caller rather than replacing <= for ties. Assert request contents, closed requests, deploy cards and retained later requests after execution, not merely helper output.
**Verify:** `bash scripts/test-engine.sh tests/test_release.py`
