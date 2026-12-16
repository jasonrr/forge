# Fix Home identity, information and ownership boundaries

**Design:** `docs/decisions/2026-12-16-home-boundary-fixes.md`
Branch: feat/p3-enter-on-home-can-run-the-first-row-w
Whole verification: `node --test home/*.test.js`; `bash hooks/glossary.test.sh`; `bash hooks/standards.test.sh`.

## Task 1
**Keep keyboard and paused-issue identity**

**Exists because:** missing selection and truncated Branch metadata start the wrong work.
**Model:** sonnet
**Files:** home/home.js, home/home.test.js, home/model.js, home/model.test.js, home/AGENTS.md.
**Interfaces:** homeKey receives a key or null; mark uses sessionStorage; slimIssue feeds pausedBranch/branchFor.
Follow existing pure homeKey and VM browser tests and slimIssue tests. Test first: a live swap drops selected row, Enter/open clicks nothing, explicit movement restores selection, returned row restores remembered selection, fresh session initializes as before. homeKey itself must refuse Enter/o when current key is absent. Preserve validated paused branch independently of capped body in slimIssue, let pausedBranch consume it only for paused issues; test >100 issues, Branch beyond both caps, malformed branch, ordinary Branch ignored, repeated slimming/serialization. Do not grow capped prose or alter search behavior. Update keys documentation.
**Verify:** `node --test home/home.test.js home/model.test.js`

## Task 2
**Preserve blocked and cleanup facts and answer output**

**Exists because:** orphan failures disappear and cleanup locations and answer summaries lose information.
**Model:** sonnet
**Files:** home/model.js, home/model.test.js, home/actions.js, home/load.test.js, home/page.js, home/server.test.js, home/AGENTS.md.
**Interfaces:** runs normalizes status; problems produce existing Needs-you rows; cleanup requests carry run.worktree/workspace; requestBlock escapes HTML; engine returns done {text,bad}.
Follow existing status problem rows and requestBlock. Read engine/muster/inbox.py blocked() and cleanup.py ask() for actual payloads. Test first unmatched START FAILED and activation facts with no run appear once; blocked cards already represented by runs or persisted problems do not duplicate. Keep distinct activation cards. Carry cleanup locations through normalization, render escaped fields and guidance with these exact rules: question containing "cannot preserve:" says "Resolve the preservation problem above in this folder, then retry cleanup."; other cleanup questions say "Commit and push work you want to keep, then retry cleanup.", preserve choices/confirmation. Test missing fields and HTML-like paths. Empty successful answer shows Answered: <choice> only; retain stdout/stderr warnings, nonzero and thrown errors. Other actions retain messages.
**Verify:** `node --test home/model.test.js home/load.test.js home/server.test.js`

## Task 3
**Scope backlog errors and align Review stage**

**Exists because:** late repo errors contaminate another repo, complete draft checklists disagree with start routing.
**Model:** sonnet
**Files:** home/load.js, home/load.test.js, home/model.js, home/model.test.js, skills/pause/SKILL.md.
**Interfaces:** homeIssues/homeLanes use issuesKey(on,root); nextLabel uses progress(pr.body); Pause records stage.
Follow issuesFor keyed map; replace scalar hereErr with keyed errors and test late failure A while B succeeds, same path/different machine, only selected repo error shown. Nonempty fully ticked T checklist means Review for draft nextLabel, empty/partial stays Resume. Pause uses same criterion including uppercase X. No-PR design alone stays Plan because no review evidence exists; paused routing's Stage/Done remains authoritative. Test nextLabel cases and add an instruction check in load.test.js requiring the exact sentence "Review if the PR is open and either not draft or has a nonempty T checklist with every task ticked (x or X)" to appear in Pause. Native badge/widgets are retired; restore none.
**Verify:** `node --test home/load.test.js home/model.test.js`

## Task 4
**Protect engine-owned track documents**

**Exists because:** saves and conflict-agent launch bypass run ownership.
**Model:** sonnet
**Files:** home/load.js, home/load.test.js, home/page.js, home/server.test.js, home/AGENTS.md.
**Interfaces:** existing model ownership semantics, saveDoc refusal preserves editor, loadMuster refreshes engine, Track hides Edit.
Follow startAgent/unread/moved checks and atomic document-save tests. Read all saveDoc callers and /doc flow. Test first owned Edit absent, stale POST refuses before write/scratch/agent, failed engine read refuses, ownership acquired during merge prevents publication or conflict agent as appropriate. Refresh engine before each target write and before conflict agent; resolve current run/worktree association via existing model semantics, never stale it.run alone. Refuse moved branch before writing. Retain text/base/file/repo after refusal. Before any write, engine-read or ownership refusal returns {refused: <reason>}, performs no target write, and starts no agent. After conflicts have been published, a refused agent start returns done {bad:true,text:"Saved with conflict markers. No agent started: <reason>"}, including the existing recovery location. Fresh reads provide the same bounded precondition checks as startAgent, not an atomic exclusion against external run acquisition immediately after the check; preserve atomic exchange recovery for that race. Do not introduce a lock protocol or claim atomic ownership exclusion. Preserve atomic exchange/recovery behavior and readable document view. Verify existing #131 engine-state/reused-branch tests and #657 background retry coverage. Update Home ownership docs.
**Verify:** `node --test home/load.test.js home/server.test.js`
