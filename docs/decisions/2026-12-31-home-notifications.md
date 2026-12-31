# Home tells your phone and Mac that an agent waits

Follows the spike `2026-12-30-home-push-findings.md` (all facts about Apple's push are from there) and replaces the "push notifications" cut of `2026-12-22-home-redesign.md`. Also followed: `2026-12-15-web-home-native-gaps.md`, `home/docs/server-and-safety.md`, `engine/AGENTS.md`.

## Problem

An agent that asks waits until the person looks at Home. With every Home page closed, nothing looks for a new question. The spike showed that Declarative Web Push reaches a closed iPhone app and a closed Mac tab.

## Chosen approach

**What rings (the person's choices, 2026-12-31).** A question, a permission request, a dialog that only the terminal can answer, a Sandboxed agent that waits, and a pull request that is ready to merge. Not: a Full access agent that only stopped, a Release request, a blocked run, cleanup.

**1. The engine gives one list.** `muster decisions list --json` gets a key `waiting`: `[{id, kind, run_card, request}]`. `kind` is `question`, `permission`, `wait` or `merge`. `request` is the id of the open request, or null. API 3 stays: the key is new and Home reads an engine without it as "cannot tell".
- One entry for each open request of kind `question` (with no `release`) or `permission`, under the request's own id. Not one that the run's orchestrator holds.
- One for each Full access session whose file says `asking`, when its run has no such request. This holds a question that does not hold the agent, a Codex approval, a Codex started by hand and a helper's dialog. Its id is a fingerprint of the run, the session and the time stamp of that ask, so the same command asked twice rings twice. A new stamp is saved for a helper's ask too. The session files are read first and `track.answer` runs only for a session that asks: 0.3 s for 315 runs here, where the answer for all of them took 11 s.
- One for each open wait of a Sandboxed run that has no such request.
- One for each open `build` request whose merge can work now (`unready` is null) and that nobody else holds. Its id is a fingerprint of the pull request and of how many times the person sent it back: it rings once, and again only after a send-back. An agent at work makes a merge unready, so a `yolo` agent that merges by itself does not ring; one that could not merge and stopped does.

**2. The sender** is `home/push.js`, from the prototype (`git fetch origin pull/1084/head`, commit 7ff64c94), with its tests: `node:crypto` only, no package. No `Topic` header. Its folder is `~/.forge/push/` (mode 0700): the key, one file for each device, one empty file for each entry and device that was sent. Each device file names the address of the Home where it was turned on, and a Home sends only to its own.
- The sent file is written before the send. A refusal by 429 or 5xx, or a send that never connected, takes it away again, so the next read tries again. No answer after a connection does not: it can have arrived. 404 and 410 delete the device.
- Sent files of entries that a good read no longer lists are deleted after 7 days.

**3. The watch.** While a device of this Home is on, the server reads `waiting` every 10 s, also with no page open, one read at a time. It sends for an entry that two good reads in a row hold, so an answer given at once in the terminal rings nothing. A failed or partial read sends nothing and forgets nothing. Turning on a device marks for it what is open now.

**4. The tap.** `GET /request?id=<id>` reads the engine fresh. It leads to the track (or the chat, or Home's list at the row, when the run has no worktree) with that one request open and in view, by the address's hash, as a mockup's link does today. An entry that is gone leads to Home with "That was answered, or it ended." A failed read says that Home cannot tell now and offers Try again. It is a GET and changes nothing.

**5. Settings, Home, This browser:** a row under Theme. Mockup: `docs/decisions/2026-12-31-home-notifications-mockup/settings.html`; the row in each state ships, and the lock-screen words ship. "On" is shown only when the browser and the server both have the device. "Send a test" sends a fixed text to this device only. It is there because iOS can drop a device without telling anyone.

**What leaves the machine:** the title `Forge needs you`, one of four fixed sentences, and Home's address with the id, encrypted for the device. Never a question, a command, a repository or a name.

**The lock is not loosened.** No new port and no change to the content policy. The three new POST routes (`/push/on`, `/push/off`, `/push/test`) pass the same gate as every other. Each new control and the threat it stops, for `server-and-safety.md`:
- The server sends only to `https://*.push.apple.com`. Threat: a script in the page makes Home post to an address of its choice.
- Fixed words only. Threat: a person near the locked phone reads a command or a question.
- Answers stay in Home. Threat: a lock-screen button would pass Home's lock.

**Added parts, for the person's yes:** one timer in Home's server that runs while a device is on, one private folder with a key, and outgoing calls from Home to Apple. Without them there is no notification when Home is closed.

**Proof.** Node and engine tests; a walk that drives each way an agent can wait through the real engine code and counts one ring for each; then, on the released Home, the person's iPhone and Mac: a real question with every page closed.

## Cut and why

- A service worker, badges, quiet hours, a choice of kinds for each device: nothing breaks without them; the phone's own Focus does quiet hours.
- Chrome and Firefox: the request is iPhone and Mac Safari. The row says so.
- A notification that goes away after the answer: Safari cannot close a declarative one. The tap says that it was answered.
- One switch for several machines: each machine's Home is turned on by itself.

## Open questions

- The Mac must be awake and online to send. Default: accepted, and said in `home/README.md`.

## Deviations

- plan — deviation: a permission that is allowed in the terminal still rings when its command runs for more than about 10 s. No hook says that the person allowed it, and a longer delay would hold back each real one. `home/README.md` says so. — not fixed: none
- plan — deviation: a message to a Full access agent (Reply, chat or a note) while its Merge request is open counts as a send-back, and the merge waits again only after an event of the agent. Words typed in the terminal do not count. — not fixed: none
- plan — deviation: a Sandboxed wait is also listed beside a Merge request that is stuck, or that a rule makes when the agent asks something. — not fixed: none
- review — deviation: a Sandboxed run has one open wait at most. When a permission request opened it and the agent then stops with no tool call, a later ask that has no request rings nothing: the person was told once, and Home shows the run as waiting. — not fixed: none
- review — deviation: "Send a test" also reads the engine's list, and says so when Home cannot read it. — not fixed: none
- plan — deviation: a partial read of the engine's records still sends what it names; a mark is kept until 7 days after the engine last named its entry. A held ask with no open request is not listed. — not fixed: none
- plan — deviation: a tap on an entry that is not listed says "That does not wait for you now.", which is true also for a merge whose checks run again. A helper's ask uses its own time stamp, so no new one is saved. — not fixed: none
