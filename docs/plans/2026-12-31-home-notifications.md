# Home notifications

**Goal:** Home tells the person's iPhone and Mac that an agent waits, once for each question, with every page closed.
**Design:** `docs/decisions/2026-12-31-home-notifications.md`
**Branch:** `feat/home-notifications`
**Verify all:** the suites that `bash scripts/ci-scope.sh origin/main HEAD` names.

The code was written with this plan, to prove it, and stands in the worktree. Each task names its files and is committed by itself in this order. Review the code there as this plan's code.

Constraints: `node:crypto` only, no package. The lock keeps each control (`home/docs/server-and-safety.md`). No question, command or repository name leaves the machine. Nothing here uses a real device or Apple: tests give their own `post`.

What the build must still prove by hand: a server with the real engine, a stand-in for Apple and one real question sends one notification, and its address opens that question.

## Task 1

**The engine's list**

**Exists because:** Home must learn of every way an agent waits from one place, or it re-makes the engine's rules and rings twice.

**Files:** `engine/muster/inbox.py`, `engine/muster/track.py`, `engine/tests/test_waiting.py`, `docs/surfaces.md`, `docs/muster/reference.md`

`waiting()` gives `[{id, kind, run_card, request}]`; `list_` prints it under `--json` only. An id is 16 hex characters and is of one occurrence. `sent_back(card)` counts the send-backs, which with the pull request's address make a merge's id. `track.noted` counts a message to a Full access agent on its open Merge request. Follows `track.approval_id` for the fingerprint and `blocked()` for the waits.

**Model:** opus

**Verify:** `bash scripts/test-engine.sh tests/test_waiting.py tests/test_inbox.py`

## Task 2

**The sender and its watch**

**Exists because:** with every page closed, nothing else looks, encrypts and sends.

**Files:** `home/push.js`, `home/push.test.js`

`makePush({dir, origin, waiting, post, now, log})` gives `key`, `origin`, `on`, `off`, `test`, `look`, `start`, `stop`. `waitingOf(exec)` reads Task 1's list, null when it cannot tell. The rules are in the design under 2 and 3, one test for each. The folder follows `uploadsDir` in `home/pictures.js`.

**Model:** opus

**Verify:** `node --test home/push.test.js`

## Task 3

**The routes and the tap**

**Exists because:** a notification that opens only Home leaves the person to search for the question.

**Files:** `home/server.js`, `home/server.test.js`, `home/app/main.js`, `home/app/views.js`

`POST /push/on|off|test`, `GET /request?id=`, `push` in `GET /api/settings`; `serve` makes the sender only with a tailnet address, starts it after it listens and stops it in `close`. The app opens `#q-<request>` on a track and `#r-<row>` on Home once; the older `wantQuestion` becomes the same step.

**Model:** opus

**Verify:** `node --test home/server.test.js home/app.test.js`

## Task 4

**The row in Settings**

**Exists because:** a person must allow notifications by a tap in the browser.

**Files:** `home/app/settings.js`, `home/settings-page.js`, `home/settings-page.test.js`, `home/layout-check.mjs`

The row of the mockup, each state. `window.pushManager.subscribe` is the first call of the tap. The walk in `layout-check.mjs` turns on, tests and turns off at 390 and 1280 px, and opens a question by its address on a track and on Home.

**Model:** opus

**Verify:** `node --test home/settings-page.test.js home/design.test.js && node home/layout-check.mjs --require --part interactions`

## Task 5

**The documents**

**Exists because:** the lock's controls and the limits (awake machine, Tailscale) are not visible in the code.

**Files:** `home/README.md`, `home/AGENTS.md`, `home/docs/server-and-safety.md`, `docs/decisions/2026-12-22-home-redesign.md`

**Model:** opus

**Verify:** `bash hooks/standards.test.sh && bash hooks/glossary.test.sh`
