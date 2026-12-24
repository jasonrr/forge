# Web Home shows a saved chat at once

## Problem

Each open of the Chat tab, page load and reconnect empties the chat and draws it again from the first event. Measured 24 December 2026 on the longest live relay chat (7,246 events): the last piece arrives after 4.1 s through `GET /chat/events`. `muster relay watch` takes 3.6 s of it and `pieces()` 0.1 s. A terminal chat (the last 200 events) takes 0.2 to 0.3 s. The person waits for text that this browser drew before.

## Chosen approach

Approved 24 December 2026: show the saved copy, then replace it (stale-while-revalidate).

```
Opens at once                      About 4 seconds later

  Fix the login test                 Fix the login test
  > Read 2 files · Ran 1 check       > Read 2 files · Ran 1 check
  Done. All tests pass.              Done. All tests pass.
                                     Now I will open the PR.
  Catching up…
  [ + Message claude…       ↑ ]      [ + Message claude…       ↑ ]
```

- **Save.** `home/app/chat.js` saves the markup of `#chat` (that chat: 300 pieces, 0.9 MB) after it has caught up, and again after changes, at most once every few seconds. The message shown at once (the pending bubble) is not saved. `#queued`, `#status` and `#live` are not saved: they are only true now.
- **Where.** The browser's Cache API (`caches`), one entry for each repository, track and chat id. `sessionStorage` is too small and IndexedDB needs more code. Keep the 20 chats saved last. When storage is missing, refused or full, the chat loads as it does today.
- **Show.** On mount the saved copy is drawn at once, `inert`, so an old Allow, link or form in it cannot be used. The log scrolls, and the message box, Send and Stop work. The line above the box says "Catching up…". A message sent in this time shows below the copy.
- **Replace.** The stream draws into a fresh container out of sight. When it has caught up, the fresh one takes the copy's place in one step. A reader at the end stays at the end; another reader keeps the scroll position. A fresh stream that catches up before the saved copy is read wins.
- **Reconnect.** The same path: the chat on screen becomes the copy until the new stream has caught up, so it does not go blank.
- **Caught up.** `home/server.js` sends one new stream event, `ready`, after the pieces of the replay. For a relay: at the first event whose `at` is not before the stream opened. For a terminal: at its first `state` event (the watch sends it after the first read). For both: also after 1 s with no new line (5 s while a relay's event number is under the `seq` in its record), and before the `gone` of an ended agent. `seq` alone never says ready: the relay saves it only on a state change, so it can lag in a long turn. No engine change.
- **Accepted.** Chat text stays on each device, a phone too, also after that device loses access to Home. It is the text the engine has already redacted. The markup is the server's own escaped output, and the page's `script-src 'self'` holds for it as for a piece.
- **Followed.** Piece ids belong to one connection (terminal-chat-follow-ups learning, #742), so no piece is matched between the copy and the stream. relay-chat-slow-replay learning: measure with a long real chat. Design of 23 December 2026, Web Home chat.
- **Prior art.** This repository has none for chats. Third parties describe the pattern: [web.dev, IndexedDB for application state](https://web.dev/articles/indexeddb-best-practices-app-state) and [Stream, offline chat state](https://getstream.io/blog/sync-chat-state-offline/). [matrix-rust-sdk #3058](https://github.com/matrix-org/matrix-rust-sdk/issues/3058) shows the cost of the other way: a client that adds only new messages must track the gaps.
- **Check.** Tests for save, show, replace, reconnect, a send while catching up, the limit of 20, refused storage and each `ready` rule. Then a timed open of a long real chat, and `node home/layout-check.mjs`. Update `home/docs/track-page.md` and `home/docs/server-and-safety.md`.

## Cut and why

- **Fetch only the new events.** It needs piece ids that hold between connections, drawing state kept across them and a rule for a relay that restarts. The person sees the chat at once without it. The full read still runs in the background.
- **A faster first open on a device.** Not asked; a saved copy cannot help it.
- **A button that clears saved chats, or an age limit.** The limit of 20 bounds it, and the browser's own "clear site data" removes it.

## Open questions

None.

## Deviations

- T1 commits 451fdc34, a8d1e521 — deviation: `ready` has two more rules, both from the review. A terminal watch that says only that its session is gone gives none. A restarted relay gives none while its state is `starting`, because it sends its history as new events then; a restart that fails gives none at all. In each case the saved copy would give way to an almost empty chat. — not fixed: none
- T2 commits 28ebaa90, 5833f70a — deviation: at `ready`, a chat that another tab hides also gets the jump button, for a reader who had scrolled up (found in the review) — not fixed: none
- T3 commits b661cb7c, 47f619c6 — deviation: none — not fixed: none. Measured on relay 13933854 (7,246 events), three runs: the last piece of the replay at 3.8 to 3.9 s, `ready` at 4.8 s (this relay is idle, so `ready` waits 1 s). The saved copy of the small chat of the layout check shows 58 to 65 ms after navigation.
- review commit c2a812b6 — deviation: when an agent has ended and no `ready` came, the copy loses its forms and is no longer `inert`, so its text, links and tool groups work; the design had it `inert` always. A message sent while the copy shows matches the stream again after `ready`. A reconnect saves a change that waited. — not fixed: none
- review commit 3ea67577 — deviation: none in the app; the new walk scrolled before the copy's pictures had loaded, which failed on the slower CI machine — not fixed: none
