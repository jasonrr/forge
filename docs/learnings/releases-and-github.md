# Releases, installation, and GitHub

Sections whose heading starts `muster:` came from `jasonrr/hermes-muster` before it was merged into this repository. Issue and pull request numbers in them are that repository's, and code paths are relative to `engine/`.

## forge-owned-guidance (PR #8, 2026-11-01)

- `codex plugin marketplace upgrade` only refreshes Git marketplace snapshots → the installed plugin stays on its versioned cache until `codex plugin add forge@forge` runs again; and upgrade on a local marketplace exits 1. Verify a CLI refresh path end-to-end in a throwaway CODEX_HOME before writing it into a plan.

## herdr-work-panel (PR #11, 2026-11-02)

- `gh pr view` on a branch falls back to a CLOSED or MERGED PR when no open one exists → any "no PR yet → create" check built on it silently never fires for a reused branch; use `gh pr list --head <br> --state open`.
- `git ls-remote --exit-code --heads origin <name>` matches path suffixes and returns 128 on a network failure → ask for `refs/heads/<name>` and treat only exit 2 as "absent", or a flaky network silently turns a resume into a fresh branch.
- `gh issue view <n>` happily resolves a PR number → check the URL contains `/issues/` before treating `#n` from prose as an issue.

## issue-cleanup (#38, 2026-11-07)

- `git symbolic-ref refs/remotes/origin/HEAD` happily returns a dangling target after the default branch was renamed → verify the ref it names like any other candidate before using it as the base.

## forge-show (PR #53, 2026-11-21)

- A release-time check on a file shared with another tool (Codex reads `hooks/hooks.json`) cannot be run from a feature branch → list it in the PR as a step before the release is relied on, and say it is untested.

## import-muster (PR #80, 2026-11-29)

- Importing a tree with a `pyproject.toml` one level down makes `dev_scripts/setup-worktree.sh` run `uv sync` in it, leaving an untracked lockfile in every new worktree → the install proof's "engine/ is clean" check and the shelve and cleanup gates failed; when a branch adds a manifest, start a second session in the worktree and read `git status` before calling it done.
- `gh pr view` prints a multi-line hint to stderr when its output is captured → a body read with stderr merged gets the hint pasted into the pull request on the next edit; read it with `2>/dev/null`.

## muster: muster (PR #1, 2026-10-07)

- The plan inventoried scripts, not the live crontab: the source ran a third every-minute job (`rc_run.py flush`) the plan never named → read `crontab -l` (or the scheduler) when porting cron-driven code; muster-flush.sh was added at Task 7.

## muster: automatic approvers (issue #2, 2026-10-08)

- A rule that requires "both labels" from one dict keyed by label name → an entry whose label equals the main label collapses it to one label event, silently weakening the rule; reject the collision in `config.require()`, and reject unknown entry keys so a typo (`lable`) cannot silently fall back to the default.

## muster: Project status (issue #3, 2026-10-08)

- The issue named `gh project field-list` as the source of the ids, but `item-edit --project-id` needs the Project's node id, which only `gh project view` returns → read the real `gh` JSON (`--format json` against a live Project) before writing a fake, not the issue's sketch.

## muster: actionable decisions (issue #17, 2026-10-08)

- `gh pr checks` (with or without `--required`) exits 1 with "no checks reported" on a repository without checks → a merge gate built on it refuses every merge there; gate on `gh pr view --json mergeStateStatus` and let `gh pr merge --match-head-commit` stay GitHub's authority.

## muster: duplicate error reports (issue #34, 2026-10-16)

- Hermes's kanban `create --idempotency-key` returns only a non-archived card (kanban_db.py:1201) → an archived card's issue, still open and labeled, gets a fresh card on the next tick; record a resolved approval event (`held.json` closed, `launch.json` retired) and skip it in intake, so only a new label event re-authorizes.

## muster: activation-after-merge (2026-10-21)

- A side step after an irreversible action caught only the exceptions its author listed, while `core.subscribe` raises `core.LaunchError` → a merge that landed would have been recorded as failed; after the irreversible part, guard a follow-on step with `except Exception`, log it (and the log write itself), and let a later pass retry it.

## muster: codex-roles (PR #120, 2026-11-29)

- `gh pr view` prints a hint to stdout in some states → take fields with `--json … -q` and never the last line.

## muster-cutover (PR #84, 2026-11-29)

- Moving a plugin's manual out of the folder the plugin installs from leaves its error messages and setting descriptions pointing at files an install does not have → text a running program prints names a URL, not a path relative to the repository.
- `gh pr create` at the end of a `set -o pipefail` script piped through `tail` failed with no output while the push before it had worked → check the remote state before re-running an outward step.

## agent-models (PR #200, 2026-12-02)

- `gh pr view --json body` read through a tool that merges stderr into stdout picks up gh's "hint: … gh event listen" notice, and writing that back with `gh pr edit --body-file -` stacks the notice into the PR body each tick → read the body with `2>/dev/null` before editing it.

## muster-configure (PR #212, 2026-12-02)
- A "use your gh login?" confirm that defaults to yes when a value is already set lets Enter replace the approver → default a replacing confirm to no when the file already has a value.
- tomlkit `doc[key] = list` drops the comments inside the old array → a configure step that promises to keep comments must edit arrays in place (issue #213).

## dev-loop-main-ref (PR #273, 2026-12-03)

- A remote that is not `origin` or `upstream` can be a contributor's fork or a push target, even when it is the only one → never read a permission from its `main`.

## hand-off-clean-up (2026-12-03)

- `git log --find-object` on a branch also matches the base's old history → use the range `origin/<base>..<branch>` to ask what the branch itself added.

## ci-and-production-releases (PR #279, 2026-12-04)

- A next version committed after each release gives two merged changes one number → let Claude Code use the commit id.

## release-dont-release (PR #417, 2026-12-08)

- A plan's verify that names only some engine test files → a golden card in tests/test_cards.py changed with the request text and only the full suite caught it; a change to request text or choices names tests/test_cards.py (regenerate with MUSTER_REGOLD=1).
- A new choice on a request that muster keeps open → requests made by the old code stay open without it; make the pass re-make a request whose choices are out of date.

## publish-codex-list-hangs (2026-12-08)

- `codex plugin list` with no `-m` also reads its remote marketplaces over the network → it took minutes and `scripts/publish.sh` looked hung after the Claude Code update; name the marketplace (`-m forge`, 50 ms) in any script that only asks about forge.

## one-run-id (PR #481, 2026-12-10)

- A run keeps the pull request url it saw when it opened → after a repository rename every url compare (worktree match, merged dedup, release word) splits one pull request into two rows; match by number inside a repo, else by card or node id.

## engine-watches-github (PR #513, 2026-12-11)

- Removing a "this never changes" early return (a merged pull request) turns a one-time read into polling until archive → bound the new read by the fact that makes it useful (the worktree still exists), not by the archive.

## web-home-track-page (PR #542, 2026-12-12)

- `gh` can print `hint:` lines on stderr → a body read with stderr merged and then written back puts them in the pull request; read with `2>/dev/null`.

## full-access-release (PR #589, 2026-12-14)

- A plan said that a run "can ask once" for a release that is already out, and its tests had one run → with three runs there were three requests, because GitHub lists no commits for a branch that holds them already and the roll-up reads that list. Test a "one request" rule with three runs.
- A change that takes the place of an older one was removed from the deploy's card list → the list could be empty, which no code before it met, and a late change read the default "deploying" without end. When a list can now become empty, read each place that takes its first entry.
- `gh pr view` can print a hint on stderr, and a shell tool that merges stderr into stdout put that hint into the pull request body → read the body with `2>/dev/null` before it is written back.

## full-access-release-faults (PR #594, 2026-12-14)

- A guard that asks "is there another run" through `track.records()` does not see a run whose retirement is finished → name in the plan whether an archived run counts, and test the guard with the other run archived first (issue #595).
- A guard that stops a read to prevent a double take-in can make a thing nobody's → when two runs share one branch, give each pull request to one run by a rule with no gap (here: time), and test the moment before, at and after the change of run.

## install-script (PR #621, 2026-12-15)

- A check that parses a command's JSON through a run that joins stdout and stderr (`Machine.run`) fails when the tool also writes to stderr (`omp auth export` does, ~17 KB) → parse only the leading JSON value, and prove each JSON check once against the real command with `--check`.
- A check written for one of a set ("crontab holds `muster tick`" standing for tick, flush and cleanup) passes when the others are missing → a done check over a set tests every member, as the launchd branch did.
- A plan that copies one agent's install commands from the README misses a refresh step a learning names for another (`codex plugin marketplace upgrade`, `docs/learnings.md:8`) → when a plan lists commands per agent, check each agent's line in `docs/learnings.md` and `scripts/publish.sh`, which hold the refresh paths.

## roll-back-asks-release-code (PR #631, 2026-12-15)

- A lock named for one answer (Release now) left the other answer that moves the deploy branch (Roll back) open → name a lock by what it protects (the deploy branch), and list every label the engine has that moves it.

## forge-keys-web-home (PR #654, 2026-12-15)

- A "this binding is ours" rule that matches on one field (a script path suffix) also takes the person's edits of that binding (another direction, another page) → match the whole action we write, letting only the fields that legitimately vary (checkout path, address) differ.
- `printf '%02X' "'c"` on macOS /bin/bash 3.2 sign-extends a byte over 0x7F (`%FFFFFFFFFFFFFFC3`) → mask with `& 255`, and keep `LC_ALL=C` local to the function so an exec'd program keeps the person's locale.
- An install flag whose value is written into a config (`--home-url` into keys.json) is lost on the next run without the flag, and `scripts/install.py` reruns installers with no flags → a rerun with no flag keeps the value the config already holds.

## web-home-native-gaps (PR #659, 2026-12-15)

- A shell regex that pre-checks a value the server later parses (`--link` in install-home.sh vs `new URL` in linksOf) drifts from it → a value the regex lets through crash-loops a launchd agent; have the script run the server's own parser.

## forge-update (PR #672, 2026-12-16)

- Porcelain status can hide index-marked edits and execute clean filters; legacy grafts can make distinct histories look related → guard those inputs before authorizing a read-only Git preview or fast-forward.
- uv can honor a configured pip prefix even with `--python` set, and an interrupted uninstall can leave a second `.dist-info` after a retry → isolate the destination and prove which incomplete metadata belongs to the prior attempt.
- Named plugin upgrades can replace complete cache trees, and native inventory can migrate a registry selected by dotenv → use disposable native profiles to verify writes as well as response formats; check ownership of the whole replacement destination.
- An absolute CLI path does not fix a relative `PATH` for its `env` shebang → keep interpreter lookup anchored to the caller for harness probes, but exclude relative entries from isolated Git calls.
- A fixed launcher path can hold the command the installer refused to replace → check its symlink and marker before running either preview or apply, even when the path is absolute.
- A clean cache can hold unpublished commits outside its checked-out branch, even in a remote-tracking namespace → verify the refs a native directory replacement will discard, not just the working tree and `HEAD`.
- omp rewrites tracked symlinks to paths in a temporary install directory → use regular copies so the links cannot dangle and fresh installs pass the updater's clean-cache check.
- omp's native marketplace refresh replaces a separate checkout, and even a scoped upgrade can overwrite an existing cache for another version → check both caches and rule out other versions and project installs before manual recovery.

## merge-button-only-when-mergeable (PR #677, 2026-12-16)

- muster: a request was made from one fact (the pull request is ready; the change is merged) while its tap checked more (checks, the merge state, CI's result) → Home showed a Merge or Release button that was refused. Hiding the request until the tap can work was the wrong fix: it needs a take-back, a re-make and time limits, and has no place for the reason. The request stays, and the engine says in one key (`unready`) which choice cannot work now and why; the row's actor and the answer's refusal read the same function.

## p1-give-web-home-a-reliable-cross-machin (PR #703, 2026-12-16)

- `/forge:update` (`checkout_mods`) only reports a mod with no link as "not installed" → a new mod reaches an existing machine only through `scripts/install-herdr-mod.sh` or `scripts/install.sh`; say so in the plan's human steps (#704).
## release-request-carries-hand-pushed (2026-12-16)

- muster: a release request listed only the commits GitHub's compare of the deploy branch gave → after a push by hand moved the branch past an asked change, the next request did not carry that change, so its own request stayed open beside it; `release.carries` now adds the waiting changes the branch already holds, as `begin_deploy` releases them with the move.

## merge-release-consistency (PR #706, 2026-12-16)

- Check failure words also reach sandboxed run status, inbox and automatic merge rules → verify those consumers when the check sentence changes.

## harness-env-and-xdist-loadgroup (PR #708, 2026-12-16)

- An integration step that wrote ran for every checkout state, because `main` calls `checkout_integrations` even when the update refused the checkout → a write that enables code must check the state that verified it, not only the link evidence beside it; `checkout_mods` now links only from `current`/`updated` (`pending` previews) (PR #708 review).

## forge-update-check-previews-a-mod-lin (PR #727, 2026-12-17)

- A `--check` preview that reads the checkout's files to say what the update will do → it describes the old revision, and is wrong each time the update itself adds or removes that file. Ask the target revision's tree (`git ls-tree <sha> -- <path>`), and say "the update decides" when that object is not local.

## muster: engine-lose-work (PR #764, 2026-12-17)

- A temporary Git index protects live files but ordinary commit can attach its old tree to a concurrently advanced HEAD → use native commit-tree plus update-ref with the expected parent, and Git’s locked two-tree merge to advance only baseline index entries.

## release-edges (PR #757, 2026-12-17)

- GitHub compare without a paging query stays capped even with CLI pagination → send per_page and consume every page, including commit-to-PR associations.
- A deploy’s run ids cannot identify multiple PRs from that run after a manual push → record exact PR commit membership at deployment creation and preserve it through takeover, enrollment and rollback; leave ambiguous legacy links unknown.
- A release-code preflight and verification read can disagree → verify once and treat unreadable records separately from a wrong code.

## muster: state names (PR #761, 2026-12-17)

- Guarding only the selected release → a held younger target starves a safe older approval; filter candidates before selection and before ask-me request creation.
- A release read-back can be newer than the requested commit → check the installed tip against held changes before completing the existing journal.
- A release carrier can be merged but not enrolled yet → include its existing run lock in the final release check.
- A hold can be confirmed during a GitHub or workspace read → guard the actual write under the existing run locks, including every request producer and late-enrollment lookup.
- A saved release result can be ahead of its stored run state after a crash → replay its local state projection before the initial check, without finishing another pending journal or bypassing an existing confirmed hold.

## engine-small (PR #768, 2026-12-17)

- A saved open pull request is evidence that a run is not yet a merged carrier → preserve that evidence when handling unknown ownership, or an unrelated held run can starve safe releases.

## record-facts-only (PR #772, 2026-12-17)

- A release answer may publish successfully before local completion → make the existing completion journal durable before acknowledgment; direct owners retain their existing request outcome before acknowledgment.
- Shared deployment identity includes branch as well as commit → update branch-specific test targets and exercise every caller, golden card and derived Full access row in the full suite.

- A canonical same-repository workflow URL can still name the wrong observed run → validate its numeric identity independently of its displayed check label.
- A URL endpoint substring can also be a repository name → match the endpoint after the canonical repository prefix.

## forge-restart (PR #787, 2026-12-18)

- muster: a relay's socket answers before its session is loaded → a command that reports a restart must wait for the load (`launch(settle=True)`), or it reports a dead agent as restarted
- muster: `muster serve` keeps the environment of the shell that started it and gives it to every agent → a new command that starts the server from an agent's shell must not pass on that session's own variables (`SESSION_VARS`)

## web-home-client-app-3 (PR #793, 2026-12-18)

- `gh` prints hint lines on stderr, and a shell helper that merges stderr into stdout put them in the pull request's text → read a body with `2>/dev/null` before you write it back.

## web-home-client-app-7 (PR #802, 2026-12-18)

- A `muster serve` from before an update goes on ending relays with its old code → a file that a new relay makes must also be found and removed later by the new code, not only at the end of its own relay.

## split-show (PR #842, 2026-12-21)

- A part of the installer that is "old" on every check, by design → `--check` could never exit 0 on a complete machine. When a part gets a new kind of end state, walk every reader of the state (`work`, `settled`, `--check`), not only the one the plan names.
- A folder leaves the plugin payload, and `forge update` compares payload folders by a list → the updater that is running still has the old list, so the first update after the release says that a good Codex plugin differs and exits 1. The second run passes. Say so in the pull request and at the release.
- A script retires an old link, but the installer runs that script only when its check says missing → the check must look for the old link too, or the retirement never runs on a machine that is otherwise done.

## home-pr-read (#873, 2026-12-23)

- Home read the first 100 open pull requests of a repository to find the few of its own tracks → on a large public repository GitHub answered 502 every time, with any field list, and the warning never ended. Ask GitHub for the rows that are drawn (here: by head branch, in one GraphQL call), not for a page of everything to filter here.
- A failed gh call said "gh unavailable" whatever gh printed → a 502 of GitHub read as a missing program. A warning says the reason the failed command gave.
- The by-branch read asked for 20 pull requests of each head name → two popular names (main, patch-1: forks of strangers) brought 40 heavy rows and the same 502. The weight of a GitHub read is the rows it returns with their checks, not the rows it searches: measure with the worst names, and keep the page small.
- gh api graphql asks github.com unless --hostname is given, and gh pr list asks the host of the folder → a swap of one for the other changes the host. Name the host and the repository in the call.

## pr-body-hint (PR #879, 2026-12-22)

- "Read the body with `2>/dev/null`" was written here three times and in the skill's own command, and the hint still got into pull request bodies, because an agent writes such a command again in its own words → when a rule only holds if each agent copies a command exactly, put the command in a script (`hooks/pr-tasks.sh`).
- `gh pr list --head <branch>` matches the branch's name only and lists a fork's pull request too → before you write to one, check that it is this repository's (`isCrossRepository`) or that its `headRefOid` is in the branch. To sort the own one first is not enough: with no own one open, the fork's is taken.

## a queued merge that GitHub drops: #852 (2026-12-23)

- A pull request that waits in a GitHub merge queue has `autoMergeRequest: null` (7 of 7 read live in nixpkgs, kibana and servo), and `gh pr view --json` 2.108 has no field for the queue → "open with no auto-merge" does not mean that the queue dropped it. Read `isInMergeQueue` and `autoMergeRequest` together by GraphQL (`decisions.queue_state`).
