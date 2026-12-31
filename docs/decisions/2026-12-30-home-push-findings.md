# Findings: phone and Mac notifications from Home

The result of the spike in `2026-12-30-home-push-spike.md`.

**Recommendation: Web Push, sent by Home itself. No native app now.** It reached a closed iPhone app and a closed Mac tab, needed no Apple account, and a tap opened the request. The one thing that only a native app gives is a button in the notification, and answers stay in Home for now.

Prototype: commit 7ff64c943a50aafa19a9af6174d82d821d6714ee

That commit is in pull request #1084, which deletes the folder again. In this file, **verified** means seen here on 2026-12-30 and 31 with test data, **documented** means the vendor says so, and **third party** means somebody else's test.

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
- **Nobody joins duplicates for us** (verified, check 5). Apple documents `Topic` as joining waiting messages; it did not here. Safari also ignores `tag` ([third party](https://github.com/rexdotsh/declarative-web-push/blob/main/docs/findings/2026-10-27-ios.md)). So the sender must send once for each request and device. The prototype's sent-file did that in its tests, also after a restart and with two sends at once.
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

- **Requests** (verified in code): `muster status --json` and `muster decisions list --json` list the same open `requests`, each with its own `id` and `kind`. The list took 0.17 s here and the status 1.8 s.
- **A Codex approval** is not a request. It is the run's `approve`, and its `id` is a hash of the command (`engine/muster/status.py`). The same command asked twice has the same id, so "once for each id" would drop the second one.
- **A plain-text question** has no id at all. The agent only stops.
- **With every page closed, Home reads none of these.** It follows the engine only while a page is open (`GET /events` in `home/server.js`).

## The smallest plan

1. **Sender:** move `push.mjs` and its test to `home/push.js`. Keep the key, the devices and the sent-files in a private folder of the Home that owns them. Keep the lock as it is: no new port and no change to the content policy.
2. **Watch with no page open:** while at least one device is on, Home runs `muster decisions list --json` every 10 s and sends for each new `question` and `permission`. It leaves out a request that the run's orchestrator still holds (`with`). Turning the first device on marks what is open now as sent, so nobody gets a pile. A failed read sends nothing and forgets nothing.
3. **Address:** `GET /request?id=<id>` finds the run that holds the request, in any repository, and opens its track (or its chat, when it has no worktree) with that one request in view. An ended one says so.
4. **Settings:** "Notifications on this device", on and off, with one line that says Tailscale must be on to answer.
5. **Codex approvals:** give each `approve` an id of its own in the engine, then send for it as for a permission request.

Steps 1 to 4 ship together. Step 5 is a second change, in the engine. Until it ships, Settings says that Codex approvals do not notify.

## Open questions

- Must a finished build or a Release request notify too? Default: a Release request does, because it is a `question`; a finished build does not.
- An agent that stops with a plain-text question: leave it out (default), or have the engine make a request of it?
