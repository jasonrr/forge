# Show when Full access worktrees can be removed

**Design:** `docs/decisions/2027-01-01-optional-worktree-cleanup.md`
Branch `feat/this-run-is-in-an-odd-state-bug-investig`
Verify with `node --test home/*.test.js`.

## Task 1
**Show optional cleanup and keep decisions actionable**

**Exists because:** A stopped investigation offers only Reply, and a merge without a release asks for action when only optional removal remains.
**Model:** sonnet
**Files:** home/model.js, home/server.js, home/app/logic.js, home/app/views.js, home/states.js, home/docs/lists.md, home/*.test.js. Use home/actions.js if needed for confirmation safety.
**Interfaces:** group, statusOf, rowAction, actsOf, statusWords, buttonOf, existing /next confirmation and Done list.

1. Test both #1096 cases through tracks and row actions first. Follow docs/learnings/home.md on missing GitHub PR lists. Verify merged Full access human with no pending work lands in Done even without GitHub data, retaining manual removal. Keep pending requests, unavailable worktrees, real questions, working agents and release waits distinct. Follow the releasing exception in group and 2026-12-28-end-of-run-lifecycle. Keep engine ownership unchanged.
2. Test idle terminal chat with no listed agent and idle agents including relay. Use one predicate for available owned waiting Full access, human, replyable idle chat, matching path/branch, clean, zero ahead, no PR on run or track, no pending request, ask, approval, blocked state, stop, delivery, release, or non-idle agent. Check negative cases and a change to working or asking after confirmation. Follow rowAction.remove and removeAct, deriving key/repo/branch from the row when Open agent is a link, focus or absent. Preserve Reply and Open agent. Keep removal nokey, individually confirmed through actions.step. Keep bulk restricted to Done per 2026-12-26-remove-finished-worktrees. Test the actual form and stale refusal. For this new idle action only, recheck zero ahead against the repository base and no open PR at confirmation using core.git and uncached core.gh pr list --head, since the row can be stale. Refuse failed reads or changed facts. Bind the idle confirmation to the chat id and keep the existing folder/branch checks. Test changed commits, new PR, failed lookup and changed session. Keep the existing REMOVE_WARNING and Git refusal for edits and untracked files. Ignored files go with their folder per home/model.js and the December 26 manual removal decision.
3. Test and show Agent idle and Reply or remove… on compact rows, with explicit Reply or Remove worktree guidance in expanded text and track. Follow needsWhat, GROUPS and statusWords, including grouping, filter, state map/walk and compact header. Preserve real decision labels. Show optional cleanup guidance in collapsed DoneRow when applicable, including the no-release case. Document in lists.md.
**Verify:** `node --test home/model.test.js home/row-action.test.js home/app.test.js home/load.test.js home/states.test.js`
