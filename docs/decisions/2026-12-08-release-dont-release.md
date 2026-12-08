# Don't release: close a Release request for good

## Problem

When the human taps **Hold for later** on a merged change, muster puts the change in one standing Release request ("Release what is waiting"). That request has one choice, **Release now**. The text says "To keep holding, do nothing", so the request stays in Home's needs-you list until the human releases. The human has no way to say "not this lot" and clear it.

Also, the needs-you row takes its title from the newest change only. On 2026-12-08 the request carried three changes: PR #404, and 11dad1b (#399) and 9e1a40c (#403), which were merged by hand and have no run. The row showed only PR #404's title, so the human could not see the other two were part of the release.

## Chosen approach

Followed: `docs/decisions/2026-12-04-ci-and-production-releases.md`, `docs/decisions/2026-12-07-one-run-state.md`, the human's answers on 2026-12-08.

1. **A second choice on the standing request: `Don't release`.** In `engine/muster/release.py` `standing()`, add it beside `Release now` (description: "Nothing is released. This request closes and does not come back for these changes."). Drop "To keep holding, do nothing." from the text.
2. **What the tap does** (`settle_standing`): every held change moves to a new change state (a newer standing request replaces an older one, so the human saw them all), `unreleased`. The request ends `done` with the outcome "Not released\nIt closes. The next merge asks again, and lists these too." `rec["standing"]` becomes None. production does not move.
3. **It does not come back by itself.** `newest_held` only reads `held` changes, so no new standing request is made for `unreleased` ones. The next merged change gets its own ask ("Release now" / "Hold for later"), whose list already names every commit not released (`waiting()` compares production to that commit), so the `unreleased` changes show there. Holding that new change makes a standing request again, naming only what is `held`; its commit list still carries the `unreleased` ones because production only moves forward to main.
4. **A later release carries them.** When a release moves production past an `unreleased` change's commit, that change moves on like a held one (deploying, then live). `unreleased` joins `WAITING` for "carried by this release" and stays out of `OWNED` so cleanup can remove its worktree.
5. **Run state.** `engine/muster/states.py`: `CHANGE["unreleased"] = "unreleased"`, and a new row `not-released`, who acts `None` (nobody waits on it), for a held run card after the run with change `unreleased`. Add the moves `merged -> not-released` (the tap) and `not-released -> releasing` (a later release). Add `not-released` to `GLOSSARY.md` under **Run state**. Per the learning "state rules need a walk": the same PR adds a test that drives a change through hold, Don't release, a next merge, and Release now through the real code.
6. **The needs-you row names what it carries.** In `herdr/mods/forge/model.js`, a row whose open request has `release.ask === "waiting"` (the standing request) or `"release"` with more than one change takes the title "Release N changes to <branch>", and its second line names each change from `release.changes` ("PR #404 A check for…", "11dad1b Ruff in CI…"), cut to fit like other meta lines. A one-change request keeps today's row. Web Home reads the same model, so it follows.

Mockup, needs-you row (Herdr Home and web Home):

```
Today:
  ?  A check for a test defined twice in one engine test file
     Your decision: release · since 08:24

After:
  ?  Release 3 changes to production
     PR #404 A check for a test defined twice… · 11dad1b Ruff in CI for the engine · 9e1a40c Blame skips the engine lint…
     [ Release now ]  [ Don't release ]
```

Docs: `docs/muster/setup.md` (the "Release what is waiting" lines) and `docs/muster/reference.md` (the choices table and the change states).

## Cut and why

- **Don't release on the one-change ask.** It already has Hold for later; the complaint is the standing request. Nothing breaks without it.
- **Never releasing a change.** production only fast-forwards to main; skipping a commit needs a revert. The human chose "stop waiting".
- **A Home button to ask for a release later.** The next merge asks again (the human's choice). Without a merge, `muster decisions` and `scripts/publish.sh` still release.

## Open questions

None.

## Deviations

- T1 commit e2c55c6 — deviation: the plan wrote `shipped["gh"].branches`; `shipped` is the fake GitHub itself, so the test reads `shipped.branches` — not fixed: none
- T2 commit 2a6947f, f8ad857 — deviation: lines re-wrapped to the files' width; reviewed by the build agent, not a separate reviewer (docs only) — not fixed: none
- T3 commit 02ef14f, bf32a8e — deviation: the test expects the fixture's repo label `R · …` (the plan wrote `r · …`) and sets the run's title to `Faster list` for the one-change comparison — not fixed: none
- review commit c5da0c3, 5b25e5a — deviation: shown() re-makes an old-shape standing request; Don't release checks moved(); outcome text is "A later release carries these too." (true in a by-itself repo too); coordinate skill names the choice — not fixed: https://github.com/jasonrr/forge/issues/419
- review commit 0c932da — deviation: regenerated the standing request's golden card — not fixed: none
