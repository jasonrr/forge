# Web Home shows a saved chat at once

Goal: the Chat tab shows the copy this browser drew last, then replaces it with the fresh chat.

**Design:** `docs/decisions/2026-12-24-cache-chat-on-the-client.md`

Branch: `feat/cache-transcripts-on-the-client-so-the-u` (this worktree; make no other).

Whole feature: `node --test home/*.test.js && node home/layout-check.mjs --require`

Followed: "Draw from nothing on each connection" (terminal-chat-follow-ups, `docs/learnings/home.md`, #742); "Measure a replay of a long real chat" (relay-chat-slow-replay); `savedMap` in `home/app/taps.js` for storage that can be refused; `docs/decisions/2026-12-23-home-chat.md` for the stream and the pending message. No Cache API use exists in this repository: it is new here, chosen in the design.

Read `home/AGENTS.md` first. No AI attribution in a commit. No engine file changes.

## Task 1
**The stream says when the replay is over**

**Exists because:** the browser cannot tell old events from new ones, so it would swap the saved copy for half a chat.

**Model:** sonnet

**Files:** `home/server.js` (the `GET /chat/events` handler), `home/server.test.js`.

**Interface given to Task 2:** one stream event, `event: ready\ndata: {}\n\n`, at most once for a connection, after the pieces of the replay. It is not sent when the chat changed owner, nor when the watch ended while the relay still runs (the browser connects again and that connection sends its own).

Rules:
- Relay: before the pieces of the first event whose `at` (seconds, float) is not before the moment the stream opened. The relay sends its whole replay before any newer event (`Relay.watch` in `engine/muster/relay.py`).
- Terminal (`relay.term`): after the pieces of the first event with `kind: "state"`. `muster chat watch` stamps each event with the time it prints it, so `at` says nothing there, and it prints its first `state` after the first read of the file.
- Both: 1 s after the last line, when a line came; 5 s while a relay's event number `n` is still under `relay.seq`, the count in its record (a slow machine can stall in the middle of a replay; the record can lag, so the count alone never says ready).
- The watch ended and the chat's state is `gone`: before the `gone` event, when a line came.
- No line that parses: never `ready`, also for a `gone` chat. The saved copy then stays.

Steps:

1. Add these tests to `home/server.test.js`, after "a watch that ends first writes gone" (they use `chatSetup`, `open`, `ev`, `said`, `wait`, `RELAY` of that file):

```js
const readyAt = (c) => { const t = c.texts(); return [t.split("event: ready\n").length - 1, dataOf(t.split("event: ready\n")[0]).map((p) => p.id)]; };

test("ready comes once, after the replay and before the pieces of the first new event of a relay", async () => {
  const { app } = chatSetup({ lines: [said(1, "old"), ev({ kind: "said", q: 2, text: "new", queued: false, at: Date.now() / 1000 + 60 }), ev({ kind: "said", q: 3, text: "newer", queued: false, at: Date.now() / 1000 + 61 })] });
  const c = await open(app);
  await wait(30);
  assert.deepEqual(readyAt(c), [1, ["u-1"]]);
  assert.equal(dataOf(c.texts()).filter((p) => p.said !== undefined).length, 3);
  c.close();
});

test("a relay with no new event is ready 1 s after its last line; a watch that printed nothing never is", async () => {
  const quiet = await open(chatSetup({ lines: [said(1, "old")] }).app), empty = await open(chatSetup().app);
  await wait(300);
  assert.equal(readyAt(quiet)[0], 0);
  await wait(1000);
  assert.deepEqual([readyAt(quiet), readyAt(empty)[0]], [[1, ["u-1"]], 0]);
  quiet.close(); empty.close();
});

test("a watch that ends says ready only when its agent is gone: else the browser connects again", async () => {
  const gone = await open(chatSetup({ relays: [{ ...RELAY, state: "gone" }], lines: [said(1, "x")], end: true }).app);
  const lost = await open(chatSetup({ lines: [said(1, "x")], end: true }).app);
  await wait(30);
  assert.deepEqual([readyAt(gone)[0], gone.out.at(-1)[0], readyAt(lost)[0]], [1, "event: gone\ndata: {}\n\n", 0]);
  const none = await open(chatSetup({ relays: [{ ...RELAY, state: "gone" }], lines: ["refused: plain text"], end: true }).app);
  await wait(30);
  assert.deepEqual([readyAt(none)[0], none.out.at(-1)[0]], [0, "event: gone\ndata: {}\n\n"]);
  gone.close(); lost.close(); none.close();
});

test("a replay that stalls before the relay's own count is not ready after 1 s", async () => {
  const c = await open(chatSetup({ relays: [{ ...RELAY, seq: 9 }], lines: [said(1, "old")] }).app);
  await wait(1300);
  assert.equal(readyAt(c)[0], 0);
  c.close();
});
```

   Add one terminal test beside the other `termSetup` tests, in their style (`termSetup`, `loadMuster`, `TEQ()`): the lines are `said(1, "a")` with `at: Date.now() / 1000 + 60`, then `ev({ kind: "state", state: "idle", why: null })`. Assert after `wait(30)` that `ready` came once, and that the piece `u-1` and the `status` piece are before it. Check how `termSetup` takes its lines before you write it.
   If an id in these assertions differs from what `pieces` gives, print `dataOf(c.texts())` and use the real ids; do not change `pieces`.
2. Run `node --test home/server.test.js`: the new tests fail.
3. In the `stream` function of `/chat/events`:

```js
let timer = null, poll = null, child = null, ended = false, quiet = null, caught = false, heard = false;
const opened = Date.now();
```

   `cleanup` also runs `clearTimeout(quiet);`. After `push`, add:

```js
// ready: the replay is over, so the page can put this chat in place of its saved copy. Once for a connection.
const ready = () => {
  clearTimeout(quiet);
  if (caught) return;
  flush();
  if (!check()) return;
  caught = true;
  write("event: ready\ndata: {}\n\n");
};
```

   The last line of `child.onLine`'s callback (`pieces(state, ev, at).forEach(push);`) becomes:

```js
heard = true;
if (!relay.term && ev.at * 1000 >= opened) ready(); // a relay sends its whole replay first
pieces(state, ev, at).forEach(push);
if (relay.term && ev.kind === "state") ready(); // a terminal's watch sends its state after its first read
if (!caught && !ended) { clearTimeout(quiet); quiet = setTimeout(ready, ev.n < relay.seq ? 5000 : 1000); quiet.unref(); }
```

   In `child.onEnd`, after `const now = current();` add `if (now.state === "gone" && heard) ready();`.
4. Run the tests again. Existing assertions on `out.at(-1)` and "a moved relay emits no queued pieces" must pass unchanged.

**Verify:** `node --test home/server.test.js`

## Task 2
**The chat draws its saved copy, then the fresh one takes its place**

**Exists because:** without it a long chat is empty for about 4 s on each load and reconnect.

**Model:** sonnet

**Files:** `home/app/taps.js` (`savedChats`), `home/app/chat.js`, `home/chat-page.js` (one CSS rule), `home/chat.test.js`.

**Interface taken from Task 1:** the stream event `ready` (data `{}`), at most once for a connection, after the replay. No `ready` means the connection was lost, or the agent is gone and its watch printed nothing: keep the copy. The `gone` listener needs no change: with `changed` it connects again and `open` keeps the copy; without it the copy stays, inert, until Restart opens the stream again.

Steps:

1. `home/app/taps.js`, after `savedMap`:

```js
// The markup of the chats this browser drew last, by address. The Cache API: a long chat is about 1 MB, more than sessionStorage has room for. Refused, missing or full: nothing is saved, and a chat loads from its stream alone.
export function savedChats(open = () => caches.open("forge.chats"), limit = 20) {
  return {
    async get(key) { try { return (await (await (await open()).match(key))?.text()) ?? null; } catch { return null; } },
    async set(key, text) {
      try {
        const cache = await open();
        await cache.delete(key); // so keys() is in the order of saving
        await cache.put(key, new Response(text));
        for (const old of (await cache.keys()).slice(0, -limit)) await cache.delete(old);
      } catch { /* storage refused or full: the next load reads the stream alone */ }
    },
  };
}
```

2. `home/chat.test.js`: extend the fake page (`page()`).
   - Its options get `chats = new Map()`. The `createContext` object gets `savedChats: () => ({ get: async (k) => chats.get(k) ?? null, set: async (k, v) => { chats.set(k, v); } })`.
   - `el` gets `querySelectorAll() { return [...this.children]; }` and `removeAttribute(k) { if (k === "id") { byId.delete(this.id); this.id = ""; } }`. Its `innerHTML` setter becomes `set innerHTML(x) { this.markup = x; this.firstElementChild = el(/id="([^"]*)"/.exec(x)?.[1] ?? "", x); }`.
   - In `mount`: `let copy = null; byId.get("chat").before = (n) => { copy = n; const go = n.remove; n.remove = function () { go.call(this); copy = null; }; };`.
   - The object `mount` returns gets `copy: () => copy` and `ready: () => sources.at(-1).on.ready()`. Its `bubble` looks in `[...(copy?.children ?? []), ...ids.get("chat").children]`.

3. Write the failing tests in `home/chat.test.js`. The key of the default page is `KEY = "/saved-chat?repo=%2Fr&path=%2Fw&chat=ab12cd34"`; `row = (id, text) => ({ id, html: '<div id="' + id + '">' + text + "</div>" })`.
   - Saved copy: `page({ chats: new Map([[KEY, "<div>old</div>"]]) })`, `await tick()`: `copy().markup` is the saved text, `copy().inert` is true, `#chat` is hidden, `#reconnecting` is shown with "Catching up…". After `open()` and `send(row("m-1", "new"))` the copy is still there. After `ready()` the copy is null, `#chat` is not hidden and holds `m-1`, and `#reconnecting` is hidden.
   - Place: at the end before `ready` gives `scrollTop === scrollHeight` after it; a reader at `scrollTop = 100` stays at 100 and gets the jump button (`latest.hidden === false`).
   - A copy that is read after `ready` is not drawn: call `open()`, `send`, `ready()` before the first `await tick()`; then `copy()` is null.
   - Reconnect: `open()`, `send(row("m-1", "a"))`, `ready()`, `open()`: `copy().children.length` is 1, `#chat` is empty, `byId.get("m-1")` is undefined. A second `open()` with no `ready` keeps the same copy. `ready()` removes it.
   - Save: after `open()`, `send(row("m-1", "a"))` nothing is in `chats`, also after `advance(3000)`; `ready()` saves `<div id="m-1">a</div>` under `KEY`; a later `send(row("m-2", "b"))` is saved after `advance(3000)`, not before; `unmount()` before that time saves at once. The bubble of a refused send is not in the saved text. `ready()` on an empty chat saves nothing and leaves an older saved text.
   - A send while catching up: with a copy shown, `type("hello")` puts the bubble in the copy. When the stream's `said("u-9", "hello")` comes before `ready`, the bubble stays in the copy; after `ready` `bubble()` is null and `#chat` holds `u-9`. A refused send still shows as `user failed` after `ready`.
   - Typed text is never lost: with a copy shown, `type("continue")` with the post held (`later(p)`), then the replay's `said("u-1", "continue")` (an older message of the same words), then the post is refused: `box.value` is "continue" again and `bubble()` is `user failed`.
   - A reader at the end stays there when a piece makes the log lower while the copy shows: with a copy shown and the log at its end, make `log.scrollHeight` 200 more inside a piece's draw (the fake's `append` adds 100), then `ready()`: `scrollTop === scrollHeight` and `latest.hidden` is true.
   - `savedChats` itself, with a fake cache made from a `Map` (`delete`, `put`, `match`, `keys`): the 21st chat drops the oldest; a chat saved again is the newest; an `open` that throws gives `null` from `get` and no error from `set`; Node has no `caches`, so `savedChats().get("/x")` is `null`.

4. `home/app/chat.js`. Import `savedChats` with `savedMap`. Beside `WAIT`: `const SAVE = 3000; // ms between two savings of a chat that changes`. Beside `drafts`: `const saved = savedChats();`. In `mountChat`, before the pending message part:

```js
// The copy: the chat as this browser drew it last, or as it was when the stream was lost. It shows while the stream draws #chat out of sight, and ready swaps the two.
// inert: an old Allow, link or form in it acts on nothing. Its ids go, because a piece is found by its id and an id belongs to one connection (#742).
let copy = null, caught = false, saving = null, bubble = null;
const key = "/saved-chat?" + new URLSearchParams({ repo: place("repo"), path: track, chat: chat.dataset.chat });
const catching = () => { reconnecting.textContent = "Catching up…"; reconnecting.hidden = false; };
const hold = (fill) => {
  copy = document.createElement("div");
  copy.className = "chat";
  copy.inert = true;
  chat.before(copy);
  fill(copy);
  for (const n of copy.querySelectorAll("[id]")) n.removeAttribute("id");
  chat.hidden = true;
};
const rows = () => [...chat.children].filter((n) => n !== bubble);
const keepChat = () => {
  clearTimeout(saving);
  saving = null;
  if (caught && rows().length) saved.set(key, rows().map((n) => n.outerHTML).join(""));
};
saved.get(key).then((old) => {
  if (!old || copy || caught || over.signal.aborted) return;
  hold((c) => { c.innerHTML = old; });
  if (bubble) copy.append(bubble);
  catching();
  if (log.clientHeight > 0) toEnd(log, latest);
});
```

   The existing `let pending = null, bubble = null, lostToast = null;` loses its `bubble`. `move` becomes:

```js
const move = (next) => {
  const shown = copy ?? chat;
  if (next === pending) { if (bubble && shown.lastElementChild !== bubble) shown.append(bubble); return; }
  pending = next;
  if (next || !copy) bubble?.remove(); // else the stream has it, out of sight: the bubble stays in the copy and goes with it
  bubble = null;
  freeUrls();
  if (!pending) return;
  // … the lines that build the bubble stay as they are …
  shown.append(bubble); // was chat.append(bubble)
};
```

   The comment above `move` says that the message is the last child of `#chat`, or of the copy while that shows.

   In the submit handler, `move({ text, pics, state: "sending", why: null });` becomes `move({ text, pics, state: "sending", why: null, ...(copy ? { replay: true } : {}) });`: an older message of the same words in the replay must not take it (`settle` in `logic.js` has the rule for `replay`). Use `copy`, not `!caught`.

   In the `piece` listener: `reconnecting.hidden = true` runs only when `!copy`; `stay` does not change; the last line becomes `if (stay) toEnd(log, latest); else if (!copy) latest.hidden = false;` (a status piece can take room from the log while the copy shows), and after it `if (caught) saving ??= setTimeout(keepChat, SAVE);`.

   The `open` listener becomes (keep the comment above it, and add that the chat on screen becomes the copy):

```js
on.addEventListener("open", () => {
  clearTimeout(saving);
  saving = null;
  caught = false;
  reconnecting.hidden = true;
  if (!copy && rows().length) hold((c) => c.append(...chat.children)); // a sent message goes with it: the replay has it
  chat.replaceChildren();
  queued.replaceChildren();
  el("live").hidden = true;
  if (copy) catching();
  move(settle(pending, { open: true }));
});
on.addEventListener("ready", () => {
  caught = true;
  if (copy) {
    const seen = log.clientHeight > 0, stay = atEnd(log), at = log.scrollTop, old = copy; // read before the log changes
    copy = null;
    chat.hidden = false;
    if (bubble) chat.append(bubble);
    old.remove();
    reconnecting.hidden = true;
    if (seen && stay) toEnd(log, latest);
    else if (seen) { log.scrollTop = at; latest.hidden = false; }
  }
  keepChat();
});
```

   A stream that is lost before its first `ready`, on a device whose saved copy was not read yet, makes a copy of the part it drew. That is accepted: the read takes milliseconds. In the function that unmounts, first line: `if (saving) keepChat();`.
   When only the bubble is in `#chat` at `open`, `rows()` is empty, no copy is made, and `chat.replaceChildren()` then `move` draw it again as today.

5. `home/chat-page.js`, in `CHAT_CSS` inside the `@scope (.chatbox)` block, one rule: `:scope:has(.chat[inert]) :is(#live,#queued){display:none}` (the replay changes both many times; the copy shows neither). `#nomsg:has(+ .chat:not(:empty))` needs no change: the copy stands between `#nomsg` and `#chat`.
6. Run the tests. One existing test changes: "an error on the stream shows Reconnecting, and the next connection or piece hides it". Its second pass opens a stream while `#chat` has a row, so there the line now stays and says "Catching up…"; `ready()` hides it. Assert that. For every other existing test change the fake, not the assertion.

**Verify:** `node --test home/chat.test.js home/app.test.js home/chat-page.test.js home/design.test.js`

## Task 3
**A real browser proves it, and the docs say it**

**Exists because:** the fake page has no layout, no Cache API and no `inert`; a scroll jump or a tap on an old Allow shows only in a browser.

**Model:** sonnet

**Files:** `home/layout-check.mjs`, `home/docs/track-page.md`, `home/docs/server-and-safety.md`.

**Interface:** the copy is `.clog > .chat[inert]`; the cache is `forge.chats`; the stream sends `ready` 1 s after its last line in this check's fake stream.

Steps:

1. In `home/layout-check.mjs` every walk before the new one must see no saved copy, else it can press a control in a copy that is about to go. Before the first navigation send `Page.addScriptToEvaluateOnNewDocument` with `if (!sessionStorage["walk.saved"]) Object.defineProperty(window, "caches", { value: { open: () => Promise.reject(new Error("off")) } });` (put it in the script the file already adds this way, when there is one).
2. Add a walk at the end of the chat walks (after the one that uses `chat9` and `seeded.emit`), with the file's own helpers `size`, `go`, `run` (it awaits a promise), `sure`, at 390 x 500, where the seeded chat is higher than its log (`sure` that `scrollHeight > clientHeight` first). To hold the swap while you look at the copy, call `seeded.emit(JSON.stringify({ n: 6, at: 1, kind: "update", update: { sessionUpdate: "session_info_update" } }))` every 400 ms from a `setInterval` started before `go`: each line starts the 1 s again and draws nothing. Clear it to let the swap come:
   - Set `sessionStorage["walk.saved"] = "1"`, `go(chat9, …)` until `.chat .user` is there, then `sure` that `caches.open("forge.chats").then((c) => c.keys()).then((k) => k.length === 1)` is true (it is saved about 1 s after the last line).
   - `go` to `chat9` again and wait for `.chat[inert] .user`. Then `sure`: no element in `.chat[inert]` has an id, "Catching up…" is visible, and the message box is enabled. Clear the interval.
   - `sure` that `.chat[inert]` goes, `#chat .user` is visible, the log is at its end (`scrollHeight - scrollTop - clientHeight < 40`) and `#reconnecting` is hidden.
   - Load once more with the interval, set `#log`'s `scrollTop` to 10 while the copy shows, clear the interval, and `sure` it is within 2 px of 10 after the swap.
   - Remove `walk.saved` and delete the cache.
3. `home/docs/track-page.md`, "The stream and mounting": the first paragraph says that a piece's id counts from the start of its own connection, so each connection draws `#chat` from nothing and no piece is matched with the saved copy. Then say: the copy (`savedChats` in `taps.js`, Cache API `forge.chats`, one entry for each repository, track and chat id, the 20 saved last), inert and with no ids; `ready` and its rules from Task 1; the swap; a reconnect uses the chat on screen as the copy; when it is saved (at `ready`, then at most each 3 s, and at unmount). The paragraph under "Send and Stop" that calls a sent message the last child of `#chat` also says that it is in the copy while that shows. Add `ready` to the paragraph on `GET /chat/events`.
4. `home/docs/server-and-safety.md`, beside the other accepted items of the lock: the browser of each device keeps the text of its last 20 chats, also after the device loses access. Accepted 24 December 2026: the engine has redacted the text, and the browser's "clear site data" removes it. The markup is the server's own, and `script-src 'self'` holds for it.
5. Measure, and put the numbers in the pull request. `muster relay list --json` gives the relays; take the one with the highest `seq` whose `state` is not `gone`. Start this branch's server with `node home/server.js --port 8931 --multiplexer relay` (it reads the same data as the person's Home; send it only GET requests, and stop only this process). With `curl -sN` on `/chat/events?repo=<main checkout>&path=<the relay's track>&tab=chat&chat=<its id>` (URL-encoded), time the first piece, the last piece of the replay and `event: ready`. On 24 December 2026, before this change, relay `13933854` (7,246 events) had its last piece at 4.1 s. In the browser walk, log the milliseconds from navigation to `.chat[inert]` (`performance.now()` in the page). If the server does not start or no long relay chat runs, say so in the pull request.

**Verify:** `node --test home/load.test.js && node home/layout-check.mjs --require`

## Not in this plan

A stream that sends only new events, a faster first load, and a button to clear saved chats: the design cuts them.
