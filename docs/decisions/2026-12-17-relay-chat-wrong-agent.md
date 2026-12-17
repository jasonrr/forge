# Relay and terminal track ownership

Status: approved by Jason on 2026-12-17 through dispatcher t3zk. Explicit moves transfer ownership; shell visits do not.

## Problem and evidence

Read issues #752 (including its comment), #725, #669, #726, #753, #754 and #613 in full.

Code inspection supports these hypotheses; none has yet been reproduced live:

- `relay.tracks` chooses the newest matching session report across runs. Main-checkout reports never enter those runs, so a visit can persist as the relay's track. Its session filter also cannot follow a new Claude session id after `/clear`.
- `hooks/track.sh` deliberately replaces a non-Claude main-checkout cwd with `forge.track`. An intentional session move and a stale label have the same inputs at this boundary. This behavior implements the accepted worktree-from-the-start design, rather than being an accidental fallback.
- `track.reply_to` checks worktree presence but not the checked-out branch. Presence intentionally permits another branch or detached HEAD.
- `track.own_run` includes branch in its recovery identity although the nonce belongs to the worktree. A damaged link and a changed branch can therefore lose the existing run.
- `home/server.js` `agentOf` permits cwd to match even when track names another folder. Its chat watcher checks ownership when the child ends, rather than throughout the stream.
- `serve.folder_busy` resolves every live relay's start cwd with git, ignoring its track and repeating a potentially slow lookup.

## Chosen approach

Make track ownership an explicit session move, rather than inferring it from arbitrary tool activity. A shell visiting another worktree must not transfer its chat or reply address. Returning explicitly to the main checkout must remove the binding. A session reset must preserve the same agent's binding while rejecting child-agent reports.

This changes the accepted implicit relay movement behavior and requires recording a relay's explicit current binding alongside its start folder in the existing registry. It adds no service or credential. The cost is maintaining that binding through move, return, reset and restart; the benefit is distinguishing ownership from visits. Terminal moves must update the existing native label, and stale-label handling needs independent evidence of a move or an explicit unbind; a repeated start-folder cwd alone cannot establish that evidence.

Alternative: continue treating the newest observed folder as ownership and add main-checkout reports. This is smaller, but a tool visit or same-session subagent can still take another track, so it does not satisfy #752 in full.

#669 is superseded by this approved ownership rule: an explicit binding remains authoritative until an explicit move or unbind. Returning with a shell command alone is a visit, not a transfer. A missed explicit unbind cannot be inferred from a repeated launch-folder report. Document this behavior and test that tool visits never transfer ownership; do not claim to detect an unreported intent.

## Scope after approval

Trace every caller and add failing regressions before each fix. Reach relay registry/listing/hooks, terminal track reporting and native labels, run identity recovery and reply eligibility, Home agent matching and open stream ownership, and folder-start/restart exclusion. Reuse the existing registry, nonce, labels and server stream machinery. Audit related actions in these touched paths so approval, interrupt and chat do not inherit a routing error.

Preserve one run per worktree across branch changes; refuse branch-dependent delivery with an explanation naming the actual branch or detached HEAD. Recover damaged links by worktree identity without reviving archived runs. Record canonical start-folder identity once; compare explicit current bindings without a git call for each existing relay. Define migration behavior for old registry entries in the implementation plan.

## Verification and delivery

Each implemented issue needs a regression observed failing before the fix, followed by its focused checks. Run the full engine suite and lint, Home suite and relevant hook/pi tests, plus repository standards and glossary checks. Test move, visit, return, child session, reset, restart, missing folder, damaged link, changed branch and detached HEAD. Rebase on origin/main, review the branch, then merge the single PR under yolo's review gate. Its body must carry one `Closes #n` line for each fixed issue. Do not claim fixes or close issues from this proposal alone.

## Deviations

- T1 commit 179ac51a (follow-up 2984f650) — deviation: task review caught that multiplexer refresh alone cannot discover a replacement terminal session; chat and page streams now share the engine read. Regression failed before follow-up. Scoped suite: 104 passed. — not fixed: none
- T2 commit 3d59a56e (fixture follow-up 41712749) — deviation: a synthetic inbox status fixture also needed a matching-branch stub because it has no Git worktree. Nonce recovery preserves the existing run metadata; branch mismatch keeps physical worktree presence available. Focused suite: 169 passed. — not fixed: none

- T2 commit f686f696 — deviation: valid JSON can name another live run too; shared Git-dir nonce/worktree validation now rejects foreign links at the hook boundary and lets explicit tracking recover its own run. Both regressions failed before the fix; 250 focused tests passed. — not fixed: none
- T3 commit 6824085a (surface follow-ups 77868d3c, 80476dd6) — deviation: caller audit also reached stale row/decision/held/queued delivery, terminal chat tails, process-bound native labels and Start's in-session Track step. Native lookup precedes opt-in in the effective owning checkout; an unbound routing-off checkout still sends nothing. Focused engine caller suite: 489 passed; Home subset: 258 passed; affected shell checks and lint passed. — not fixed: none

- review commit 2c49f8dd — deviation: the full engine run exposed synthetic row fixtures without a Git branch and old relay fixtures without an explicit binding; fixtures now supply the identities they simulate, with production checks unchanged. — not fixed: none
- review commits 68980951, d4dbfb79 — deviation: six confirmed findings extended the same ownership invariant to normal-hook link recovery, every Chat action, proof retention and restart-safe queue/permission tokens. All regressions failed first and scoped re-reviews passed. Rebase preserved #766's early-End child cancellation and checks ownership before recording it; combined relay/serve files passed 96 tests. — not fixed: none
- review commit 3e166be2 — deviation: a missing legacy launch cwd cannot prove which Git boundary was removed, so migration reports unknown instead of guessing an ancestor; new canonical registry entries still survive subfolder deletion. The deleted nested-root regression failed first; 123 focused tests passed. — not fixed: none
- review commit e40f1d51 — deviation: native explicit Return reuses the proof setter targeting main, so an initial linked-worktree cwd cannot regain ownership through fallback. Manual label deletion is distinct from Return. The instruction contract failed first; focused model/proof and shell checks passed. — not fixed: none

## Final verification

The full local engine rerun passed 4,940 tests, with 353 skips and two expected failures. Full forge checks and engine lint passed. Final legacy migration and native Return follow-ups passed focused checks; final-head CI covers them before merge. ACP lifecycle behavior was tested with the adapter harness; native ancestry was checked read-only in Herdr. No live model call or label mutation was made for verification.

- review commit 5974eaed — deviation: native and relay Return now resolve Git common dir and main inside the same shell call, because variables from an earlier tool call need not survive. The Track-section-only contract failed first; scoped fresh-shell re-review passed. — not fixed: none

- review commit 36be4d95 — deviation: rebasing #765 introduced a phase caller of the removed inferred-location function. Phase now follows the explicit binding and verified hook session/PID/start across reset and explicit moves. Rebase preserved question-occurrence rechecks and native activity timestamps alongside ownership proof. Integration tests passed 228 engine and 272 Home cases, full tracking hooks and Ruff; scoped integration review is clean. Both approved designs require routing-off owners to send no reports. — not fixed: none

- CI fixture correction — deviation: phase tests now supply the absent native label binding they simulate, rather than calling the host Herdr CLI. Linux CI exposed the missing host dependency (one failure, 5,011 passes); the corrected status file passed all 55 tests and Ruff. Production checks are unchanged. — not fixed: none
