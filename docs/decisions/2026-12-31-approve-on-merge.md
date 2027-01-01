# Design: approve on the Merge tap

Date: 2026-12-31. Branch: `feat/approve-on-merge`. Status: built in PR #1093; the merge is the human's.

## Problem

A repository can require one approving review on its base branch, from a login that did not write the pull request
(`Radical-Candor-LLC/radicalcandorai` does, by a ruleset on `main`). Muster has two logins: the human's own `gh`
(Full access runs write their pull requests with it) and the bot in `gh_config_dir` (Sandboxed runs write theirs
with it). The Merge tap only merges, with the human's login (`decisions._merge_locked`, `human_gh_env`). On such a
repository GitHub reports `mergeStateStatus: BLOCKED`, the tap stops with "the merge state is BLOCKED, not clean", and
the human approves by hand as the other login first. Verified here on 2026-12-31: radicalcandorai PR #763 read
`reviewDecision: REVIEW_REQUIRED`, `mergeStateStatus: BLOCKED` until a hand approval.

Followed: `docs/muster/setup.md` "Merge, release and the live check" (every rule is off by default, and lives in the
human's settings, not the repository); `docs/decisions/2026-11-29-forge-muster-merge.md` (GitHub's check state is the
authority; branch protection is never bypassed); the lesson in `docs/learnings/releases-and-github.md` that a request
must not show a button its tap then refuses.

## Chosen approach

**One new per-repository rule**, read like the others (`config.REPO_RULES`, `REPO_KEYS`):
`review_rule = ["owner/name=on-tap"]`. Values: `never` (the default when not set) and `on-tap`. The name says "review", not "approve": `GLOSSARY.md` gives Approval another meaning (a Codex agent's command). Muster refuses to
start when a repository has `on-tap` and `gh_config_dir` is empty: with one login nothing can approve.

**When it acts.** Only in `_merge_locked`, only for an answer a human tapped (never for `by in BY_ITSELF`: the
repository's `merge_rule` or a yolo run's orchestrator), and only after every refusal check that exists today has
passed (still the run's own pull request, at the reviewed head, not a draft, and for a Full access run its checks
green and its agent not working). Then, when all three hold:

1. the repository's `review_rule` is `on-tap`;
2. GitHub says `reviewDecision == "REVIEW_REQUIRED"` (this is how a protected base branch is detected: GitHub
   reports it per pull request, muster reads no ruleset; an empty value means no review is required and nothing is
   approved);
3. `mergeStateStatus == "BLOCKED"`,

muster submits one approving review pinned to the reviewed commit:
`gh api repos/<repo>/pulls/<n>/reviews -f event=APPROVE -f commit_id=<head> -f body=<text>`. The login: the human's
own, unless the human wrote the pull request (`author.login` equals `approver_login`, compared without case); then the
bot's (`publish.bot_env`). The body says who decided, for the audit trail:
"Approved on <approver_login>'s Merge tap in forge, at <head 12 chars>." Then it reads the pull request again with the
existing read-back loop (GitHub recomputes the merge state) and goes on to the existing merge, unchanged: a squash
pinned to the reviewed head, with the human's login.

**Guards** (each closes a way to an approval nobody decided; found by the plan's review):

- *An approval must not outlive a push.* Before it approves, muster reads GitHub's own rules for the base branch
  (`gh api repos/<repo>/rules/branches/<base>`) and approves only when a `pull_request` rule there has
  `dismiss_stale_reviews_on_push: true`. Otherwise the tap stops and says to turn that on. Without it a tap that
  approved commit A and then did not merge would let a later commit B merge with no tap. Classic branch protection
  is not read and so refuses. Verified on radicalcandorai on 2026-12-31: the setting was off, and is now on.
- *Only a person.* No approval when the answer came from an agent (`core.agent_calling()`), from the repository's
  `merge_rule`, or from a yolo run's orchestrator. Known limit: an agent that muster did not mark as one (a Full
  access agent in a plain terminal running `muster decisions answer`) still looks like a person.
- *No auto-merge.* No approval while the pull request has auto-merge on: GitHub would merge without the pinned commit.
- *All checks are read.* The tap reads `statusCheckRollup` for every kind of run, so a failed or running check is
  seen before the approval.
- *After the approval everything is read again:* the run's own pull request and head, a stop asked meanwhile, and for
  a Full access run the checks and the agent-at-work test. A state GitHub still works out returns the same request
  for another tap; a pull request GitHub merged meanwhile is recorded as merged.

**When the approval is not enough.** `REVIEW_REQUESTED_CHANGES`, a failed required check, a rule that wants the last
pusher's approval or two approvals: the state stays `BLOCKED` after the read-back and the tap stops as today, with
GitHub's state as the reason. A failed review call stops the same way with its last line. Muster never retries with
the other login and never dismisses a review. The approving review stays on the pull request for that commit only:
GitHub dismisses it at the next push (the first guard).

**No button that is then refused.** Three places read the state before the tap and today turn `BLOCKED` into "no":
`release.checks` (through `decisions.reading`), `decisions.unready` (it disables the button on `BLOCKED`) and the
merge-state gate at the top of `_merge_locked`. `CHECK_FIELDS` gains `reviewDecision`. One helper,
`release.review_only(repo, pr)`, is true when the rule is `on-tap`, GitHub says `REVIEW_REQUIRED` and `BLOCKED`, and
no check failed or still runs. Where it is true, the saved reading is green and carries `"review": true`,
`unready` lets the button work, and the gate lets a human's tap through to the approval. In a repository with `on-tap`, a merge by itself reads
`REVIEW_REQUIRED` as "ask": "this repository requires a review, so it waits for your tap".

**Order in the tap.** The review is submitted last, after the Full access checks, the agent-at-work test and the
presence test, directly before the merge. GitHub cannot tell muster every reason for `BLOCKED` (a required check
that never started looks the same), so after the review muster reads again and merges only on a mergeable state.

**Home.** The Settings screens list the rule keys by name (`home/settings.js`, `home/app/settings.js`); the new key
is added there like `rollback_rule`, so a save from Home keeps it.

**Docs:** the rule's row and a short "Approving on the tap" part in `docs/muster/setup.md`; "Branch protection is never bypassed" stays true and the text says why: the rule adds a
real review by a second login on the human's decision; it sets no bypass and changes no repository rule.

**Tests** (in `engine/tests`, following `test_merge_unknown.py` and `test_github_walk.py`, with the fake `gh`): a tap
on a blocked, review-required pull request with `on-tap` approves as the bot when the human wrote it, as the human
when the bot wrote it, then merges; with the rule unset nothing is approved and the tap stops as today; a by-itself
merge never approves; still `BLOCKED` after the approval stops with no second review; the saved reading is green
only with `on-tap`; `on-tap` with no `gh_config_dir` is a config error.

## Cut and why

- **Always on when two logins exist:** it would change every repository at once; the human chose a per-repo rule.
- **Approving for a merge by itself or a yolo run:** an agent would approve its own work; the human said never.
- **Reading rulesets or branch protection through the API:** `reviewDecision` already answers per pull request, with
  no extra permission.
- **Approving early, when the request is made:** the review would then exist before the human decided.
- **A third login or a GitHub App:** the two logins muster has are enough for one required approval.
- **Muster dismissing its own review when the merge then fails:** GitHub's "dismiss stale approvals on push" does it
  natively and also covers a crash between the two steps; the human chose it.
- **Approving when a check GitHub does not require failed or still runs:** muster cannot tell required from optional
  in one read; the button stays off until the checks are green or a person approves by hand.

- **A line on the request that says "Merge approves it as <login> first":** the rule is the human's own setting,
  and the review's body records the tap. Add it when a person is surprised by an approval.

## Open questions

1. radicalcandorai's ruleset has `require_extra_approval_for_unattributed_changes: true`. Its effect on a bot's
   approval is not documented where I looked and is not verified. The build must try one real pull request there
   before the rule is called done; if GitHub still blocks, the tap stops with the reason and nothing is lost.
2. Audit: with `on-tap` the same person decides and a login they control approves. That is what happens by hand
   today. If an auditor needs a second human, this rule does not give one.

## Deviations

- T1 commit f86dcf97 — deviation: the manual no longer says "Muster reads no ruleset", because the tap reads one to see that stale approvals are dismissed — not fixed: none
- T2 commit ac7e2f6c — deviation: unready also lets a review-only BLOCKED past its next state check; reading also catches core.CommandError (run_of raises it for a missing run); checks_due reads a review-only reading again after CHECKS_OLD, not CHECKS_STUCK — not fixed: none
- T3 commit c558034d — deviation: answer_part saves agent_answered, so an agent answer that a flush carries out approves nothing; the ownership and head check runs on every read-back that is not merged; a read-back that always fails says so; the tap reads statusCheckRollup for a Full access run or with the rule on, not for every run, because a token may read a pull request and not its checks — not fixed: none
- T4 commit d00ed1ca — deviation: the server check in home/settings.js takes the values of this rule (it refused on-tap); a save without a bot login says what is missing — not fixed: none
- review commit 64db7d08 — deviation: muster saves the approved commit in the run's checks.json, so a commit is approved once and the Merge button goes off when that did not help (a failed read of GitHub keeps the mark); the pull request is read again right before the review (head, auto-merge, checks); a failed check is named before a missing review. Known limit: a push in the moment between that read and the review call leaves a review on the old commit, and how GitHub counts it was not verified — not fixed: https://github.com/jasonrr/forge/issues/1094
- CI fix — deviation: the browser check of a notification's address (`home/layout-check.mjs`) waits until the chat is loaded; it looked while the chat drew its messages, and so failed on `main` too (#1095) — not fixed: none
