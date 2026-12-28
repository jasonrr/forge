# Explain finished Full access tracks and keep their next actions safe in Home

**Design:** `docs/decisions/2026-12-28-end-of-run-lifecycle.md`
Branch fix/run-lifecycle-home. PR 4 only, closes #1023. Verify with `node --test home/*.test.js`.
Read home/AGENTS.md and linked rules. Use fake commands or temporary repositories exclusively. No engine changes, user worktree removal or release.

## Task 1
**Identify retained, omitted and retired worktrees**
**Exists because:** #1042 drops an observed removal but a sweep between polls can retire a run without that observation, and a retained folder looks unused.
**Model:** sonnet
**Files and interfaces:** home/model.js REPO_SCRIPT, parseRepo, tracks, home/load.js loadRepo/loadMuster/homeModel, home/actions.js step guards, home/server.js as needed, corresponding home/*.test.js, home/docs/lists.md. Follow #1042 and the 2026-12-11 reused branch and 12-16 unavailable worktree decisions, docs/learnings/home.md on empty PR lists and shared ownership guards.
**Steps, test first:**
1. Extend load.test.js and model.test.js with a complete disappearance between polls, retained archive, failed read, replacement and incomplete status. Assert git is reread on retirement, no ghost, no dropping replacement paths. Keep #1042's newer read protection. Use existing loader refresh on disappearance from successful status, respecting machine and overlapping reads. Test visible → incomplete → retired, Git failure/retry and retirement during refreshHome. Avoid recursive refresh.
2. Read the Git admin muster-card.json card safely alongside @@age (track.make), plus dirty status including untracked files, in the existing scan. Pass facts to tracks. A linked card absent from successful complete status indicates archived, never infer that from an error. Block Start for omitted cards (status.records emits card-prefixed errors), including stale taps, preserve unrelated rows. Treat unassignable runs: errors as affecting every linked folder. Recheck current link on incomplete reads for stale Start, single and bulk removal, including card replacement on same path. Expose archived and dirty facts to Task 2.
3. Test owned Full access rows with newer HEAD, missing PR list and matching merged PR through homeGroups, plus unrelated reused branches. Honor explicit ownership over time guesses, retain identity checks. Fetch closed PRs alongside current reads without crowding out open PRs, attach only the owning run's matching closed PR, preserve paused drafts and open precedence. Verify cached and fresh reads.
**Verify:** `node --test home/load.test.js home/model.test.js home/row-action.test.js`

## Task 2
**Show why a track needs attention and confirm removal**
**Exists because:** a merged track asks for attention without saying what to do, and Archive promises cleanup that never runs.
**Model:** sonnet
**Files and interfaces:** home/model.js rowAction, headline and track facts, home/actions.js archive and step, home/load.js, home/server.js /next and /archive, home/app/{logic,views,main}.js, home/machines.js, home/states.js and related home/*.test.js and home/docs/*.md. Use Task 1 archived and dirty facts. Follow 2026-12-26-remove-finished-worktrees, 12-16-worktree-unavailable and docs/learnings/home.md on shared action checks.
**Steps, test first:**
1. Test rendered list, Track and linkedRow projection. Show Quiet for 40 min from engine text, closed PR reason, archived with Start and secondary Remove worktree even with commits, and merged with explicit Remove worktree guidance when that action is available. Dirty merged folders explain uncommitted files and how to commit or stash then retry. Keep linked rows Open only with actionable explanation on owning Home. Preserve requests including Live plus asking (#1045), unavailable and release precedence.
2. Test archivable and fresh action checks. Unavailable with any open request cannot archive. For available Full access waiting with only stuck merge request and no reply or live chat evidence offer Archive alongside request, preserving engine final live refusal, pending release guards and ordinary questions. Bind confirmation to card, presence and current request id and contents. Reject replacement and newly arrived stuck requests on confirmation. Cover ended sessions. Correct Full access confirmation and success toast, preserve Sandboxed text and failures.
3. Exercise single removal through /next including track and secondary button. Require confirmation sharing bulk warning (ignored files, agent, branch, dirty files), bind to shown target, recheck stale actions, preserve bulk and git safeguards and keyboard exclusions. Test cancel and confirmed fake execution. Update list rules.
**Verify:** `node --test home/row-action.test.js home/model.test.js home/api.test.js home/server.test.js home/app.test.js home/list.test.js home/machines.test.js home/load.test.js`
