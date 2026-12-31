# Findings: phone and Mac notifications from Home

The result of the spike in `2026-12-30-home-push-spike.md`.

**Recommendation: Declarative Web Push (no service worker), sent by Home itself. No native app now.** It reached a closed iPhone app and a closed Mac tab, needed no Apple account, and a tap opened the request. The one thing that only a native app gives is a button in the notification, and answers stay in Home for now.

Prototype: commit 7ff64c943a50aafa19a9af6174d82d821d6714ee

That commit is in pull request #1084, which deletes the folder again: `git fetch origin pull/1084/head` brings it back. In this file, **verified** means seen here on 2026-12-30 and 31 with test data, **documented** means the vendor says so, and **third party** means somebody else's test.

## What the devices did

iPhone with iOS 27 (exact version not recorded), "Push test" on the Home Screen; Safari on a Mac (version not recorded). *Accepted* and *opened* come from the log of the test Home, *shown* from the person.

| Check | Accepted by Apple | Shown | Opened in Home |
|---|---|---|---|
| 1. iPhone, app closed | yes | yes | yes, 8 s after the send |
| 2. Mac Safari, tab closed | yes | yes | yes (in check 6) |
| 3. iPhone on mobile data, Tailscale on | yes | yes | yes, the exact question, 6 s after the send |
| 4. iPhone on mobile data, Tailscale off | yes | yes | **no: the tap gave an error page** |
| 5. iPhone offline, two copies of one request with one `Topic` | yes, twice | **two notifications** | not tapped |
| 6. Answered on the Mac, then tapped on the iPhone | yes | yes | yes, "Request ended" |

- **Delivery is not reachability** (verified, check 4). Apple brings the notification to a phone that cannot reach Home. The answer needs Tailscale on the phone.
- **Nobody joins duplicates for us** (verified, check 5). Apple documents `Topic` as joining waiting messages; it did not here. Safari also ignores `tag` ([third party](https://github.com/rexdotsh/declarative-web-push/blob/main/docs/findings/2026-10-27-ios.md)). So the sender must send once for each request and device. The prototype's sent-file did that in its tests, also after a restart and with two sends at once. Its price: it is written before the send, so a send that fails is never tried again.
- **A Mac can show two** (verified). A Mac that also shows the iPhone's notifications gets its own and the iPhone's copy. The first run of check 2 was only such a copy: the Mac had not been turned on. The person turns one of the two off.
- **Not tested:** a sleeping Mac (it cannot send), a phone in Low Power Mode or Focus, a subscription after weeks, Chrome and Firefox. One third-party report says that Apple accepted pushes that iOS never showed ([bug 319865](https://bugs.webkit.org/show_bug.cgi?id=319865)); it did not happen here.
- **Limit of the prototype:** a tap opened a track that held one request. A real run can hold more, and the address must then name the one.

## What leaves the machine

The title `Forge needs you`, one of two fixed sentences, and an address with the request's id, encrypted for the device (the code gives the example of RFC 8291). Apple can see the time, the size, the device and the topic, which is the request's id. The plan below leaves out `Topic`, because it did nothing.

## Buttons in a notification

| | Buttons | Ask for an unlocked phone | What the button would need |
|---|---|---|---|
| Safari on iOS, Home Screen app | none ([documented by caniuse](https://caniuse.com/mdn-api_notification_actions)) | – | – |
| Safari on macOS | none (the same table) | – | – |
| Native iOS or macOS app | yes ([documented](https://developer.apple.com/documentation/usernotifications/declaring-your-actionable-notification-types)) | yes, on iOS ([documented](https://developer.apple.com/documentation/usernotifications/unnotificationactionoptions/authenticationrequired)) | a call from the app to Home over Tailscale, in the background; it fails as check 4 did when Tailscale is off |

A native app also needs the paid Apple Developer Program for push, an Apple signing key on each machine that runs Home (or a server between them), and its own builds and updates. Build one only if a tap that opens Home proves too slow, and design who may answer first: a button on a lock screen is a new way past Home's lock.

## Where the questions are

Read in the code of the engine. An agent can wait for a person in five ways, and no single list holds them all:

| What waits | Where it shows | Its id |
|---|---|---|
| A question, a permission request, a Release request, a build | `requests` of `muster decisions list --json` and of `muster status --json` | one for each |
| A Sandboxed agent that stopped or waits (a "wait") | `blocked` of both, with `block_kind: needs_input` | its `card`, one for each |
| A Full access question that does not hold the agent | only `muster status`: the run's `ask` | one for each |
| A Codex approval | only `muster status`: the run's `approve` | a hash of the command: the same command asked twice has the same id |
| A Full access agent that stopped with a plain-text question | only `muster status`: the run's state | none |

- `decisions list` took about 0.2 s here, `status` about 1.8 s.
- **With every page closed, Home reads none of these.** It reads the engine on a timer only while a page is open (`GET /events` in `home/server.js`).

## The smallest plan

1. **One list, in the engine:** `muster decisions list --json` also gives the `ask` and the `approve` of a Full access run, each with an id for that one occurrence (the engine already stamps each ask: `ask_opened` in `engine/muster/track.py`). Then Home can read everything that has an id in one quick call.
2. **Sender:** `push.mjs` becomes `home/push.js` and its test `home/push.test.js`. The key, the devices and the sent-files stay in a private folder of that Home. A send that Apple refused with 429 or 5xx is tried again at the next read. A send with no answer is not: it can have arrived.
3. **Watch with no page open:** while a device is on, Home reads the list every 10 s and sends for each new question, permission request, wait, `ask` and `approve`. It leaves out what the run's orchestrator still holds (`with`), and does not mark it, because the same id can come to the person later. Turning on any device marks for that device what would be sent now, so nobody gets a pile. It sends only for what two reads in a row show, so an answer given at once in the terminal makes no phone ring. A failed read sends nothing and forgets nothing.
4. **Address:** `GET /request?id=<id>`. It first makes a fresh read of the engine, because with every page closed Home's own copy is old. It opens the track or the chat with that one request in view; a request with neither (a Release request for several changes, a run whose worktree is gone) opens Home's list at its row. An id that is gone says "answered or ended". A failed read says that Home cannot tell.
5. **Settings:** "Notifications on this device", on and off. The browser half is `client.js` and the two POST routes of the prototype: `window.pushManager.subscribe` is the first act of the tap, and the server takes only an Apple push address. The address in the message is Home's `--origin`, so a Home with no `--allow` cannot offer it and says why. It says the same in a browser with no `window.pushManager`. It needs iOS 18.4 with Home on the Home Screen, or Safari 18.5 on a Mac. One line says that Tailscale must be on to answer. Each machine's Home is turned on by itself.

All five ship together. No step needs a new port or a change to the content policy. The step that no test here covered is 4: the prototype read its requests from memory.

## Open questions

- Must a finished build or a Release request notify too? Default: neither, because each merge can make a new Release request.
- A Full access agent that stopped with a plain-text question has no id. Leave it out (default: the agents are told to ask with their question dialog), or have the engine make a wait for it, as it does for a Sandboxed agent?
