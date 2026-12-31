# Spike: phone and Mac notifications from Home

A discovery spike. It ends with a recommendation, not with a feature. It replaces the "push notifications" cut of `2026-12-22-home-redesign.md` only if its findings are approved later.

## Problem

An agent that asks a question waits until the person looks at Home. We do not know if Web Push is good enough to tell them on iPhone and Mac, or if that needs a native app.

What the code says today:

- **The source.** `muster status --json` lists `requests`. Each has a stable `id` (16 hex characters) and a `kind` (`question`, `permission`, `build`, `feedback`, `cleanup`; a Release request is a `question` with `release`). Home reads them in `runs()` of `home/model.js`. A run can also hold `ask` (an agent's question) and `approve` (a Codex approval), each with its own `id`. An agent that stopped with a plain-text question has no id.
- **The gap.** Home follows the engine only while a page is open (`GET /events` in `home/server.js`). With every page closed, nothing in Home sees a new request.
- **No address.** `/track?repo=&path=` names a track. No address names one request.

## Chosen approach

**Declarative Web Push**, with no service worker, against a disposable Home. The other approaches: classic Web Push with a service worker (more code, and Safari takes the subscription away when the worker shows nothing), and a native app (its buttons are the one clear gain; compared on paper only).

Evidence:

- Documented: Safari on iOS 18.4 (Home Screen apps only) and macOS 18.5 shows a `{"web_push": 8030, "notification": {title, body, navigate}}` message with no script, and a tap opens `navigate`. No Apple developer account is needed ([WebKit](https://webkit.org/blog/16535/meet-declarative-web-push/), [Apple](https://developer.apple.com/documentation/usernotifications/sending-web-push-notifications-in-web-apps-and-browsers)).
- Documented: Safari has no notification buttons (`actions`) on iOS or macOS ([caniuse](https://caniuse.com/mdn-api_notification_actions)). A native app has them, and can ask for an unlocked phone first ([Apple](https://developer.apple.com/documentation/usernotifications/unnotificationactionoptions/authenticationrequired)).
- Third party, an iPhone with Safari 27.0.1: a second push with the same `tag` shows a second notification, and a page cannot close a declarative one ([findings](https://github.com/rexdotsh/declarative-web-push/blob/main/docs/findings/2026-10-27-ios.md)). So the sender must remove duplicates.
- Third party, open: one report of pushes that Apple accepted (201) and never showed on iOS 18.7 ([bug 319865](https://bugs.webkit.org/show_bug.cgi?id=319865)). So "accepted" is not "shown".

**The prototype** is one folder, `prototypes/home-push/`. Nothing under `home/`, `engine/` or `scripts/` changes.

- It starts the real Home app (`createApp`, `serve`) on `fakeCore` and `seed` of `home/fake.js`, on a free port of its own, with its files in a temporary folder. It never reads `~/.muster` and never runs `muster`.
- It wraps that app with a few routes: a page with one button, **Turn on notifications**, and **Send a test request**; the save and delete of a subscription; and `/request?id=<id>`.
- The same lock holds: the port listens on `127.0.0.1`, the tailnet port takes only the `--allow` login, and each POST needs Home's own `Origin`.
- The sender uses `node:crypto` only (RFC 8291 encryption, RFC 8292 keys), held to the RFC's own test vector. It sends only to `https://*.push.apple.com`, because the address comes from a browser.
- **What is sent:** the title `Forge needs you`; the body `A question is waiting.` or `A permission request is waiting.`; and the address with the request's id. No command, question text, repository, branch or person. Apple carries it encrypted.
- **Once per request and device:** the pair is written to a file before the send. A crash can lose one notification and can never repeat one. `Topic` is the request's id, so Apple also joins copies that wait for an offline phone.
- **A tap** opens `/request?id=<id>`. An open request leads to the track that shows it. An answered one says so. An unknown one says that this Home does not have it. Answers stay in Home, behind its lock.
- **Three facts are logged apart:** *accepted* (Apple said 201), *shown* (the person says so), *opened* (Home got the tap).

**Checks an agent does alone:** the encryption vector, the payload holds nothing private, one send for each request and device (also after a restart and with two at once), an answered and an unknown request, a dead subscription (410) is deleted, a wrong login or `Origin` is refused.

**Checks that need the person and their devices.** Each is reported as passed, failed or not run, never guessed:

1. iPhone, Home Screen app closed: is it shown?
2. Mac Safari, Home's tab closed: is it shown?
3. iPhone on mobile data, Tailscale on: is it shown, and does the tap open the exact request?
4. iPhone on mobile data, Tailscale off: is it shown, and what does the tap show?
5. iPhone in flight mode while the same request is sent twice, then online: is it shown once?
6. The request is answered before the tap: does the page say so?

They need the person's yes, because they enrol real devices and add one temporary `tailscale serve` port. Afterwards the port, the subscriptions and the keys are removed.

**The result** is `docs/decisions/2026-12-30-home-push-findings.md`: the results, the table of what each platform can do with buttons, Web Push or native, and the smallest plan. The prototype is deleted before the merge; the findings name the commit that holds it.

## Cut and why

- A service worker: the notification shows without one. Check 4 says if a "Home cannot be reached" page is worth one.
- Allow and Deny in the notification: Safari has no buttons, and the brief keeps answers in Home.
- A native test app: the documents answer the button question.
- Chrome and Firefox: the brief names iOS and Safari.
- A watch of the real engine with every page closed: the spike sends a synthetic request. The plan in the findings must solve this gap.
- Badges, quiet hours, a choice of kinds: nothing in the spike's questions needs them.

## Open questions

- Which kinds notify in the real feature? Default: `question` and `permission` only.
- The Mac must be awake and online to send. The findings state this limit; the spike does not solve it.

## Deviations

- T1 commit 323a3c94 — deviation: the code was copied from the plan by script, with no coder agent, because the plan held the whole tested code; one reviewer read T1 and T2 together — not fixed: none
- T2 commit fee4c2aa, 7ff64c94 — deviation: the review found that Home's Refresh emptied the fake repository; the prototype now does nothing on Refresh, and the test presses it — not fixed: none
- T3 commit f4d25a89 — deviation: the first Mac check was a copy of the iPhone's notification (the log showed no Mac device), so it was done again; the versions of the Mac and of Safari were not recorded — not fixed: none
- T4 commit 7df559c2 — deviation: none — not fixed: none
- review commit 1eaf049b — deviation: the findings name five sources (the design named three with an id), and the plan starts with one list in the engine. Check 5 showed that Apple's `Topic` does not join waiting copies, as the chosen approach expected — not fixed: none
