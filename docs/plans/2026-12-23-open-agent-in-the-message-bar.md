# Open agent stands beside Send, in a bar that is always at the bottom

Goal: on an open track in web Home, "Open agent" stands right of Send in a foot that always ends at the bottom of the window. Inside Herdr it opens the agent's terminal; elsewhere it opens the Chat tab.

**Design:** `docs/decisions/2026-12-23-open-agent-in-the-message-bar.md`

Issue: #911. Branch: `feat/the-open-agent-button-should-move-down-t`

Whole feature: `node --test home/*.test.js && bash scripts/web-home.test.sh && bash hooks/glossary.test.sh && node home/layout-check.mjs --require`

Rules for each task:

- Lines in `home/` are long and dense. Keep that style, change only the named fragments, and find them by the quoted text, not by line number.
- Read the rules of `home/AGENTS.md` for the part you change. The CSP refuses a `style` attribute and inline scripts. A tap marks a button with `aria-disabled`, never `disabled`. A target on a phone is at least 44 px high.
- Commit messages carry no AI attribution.

Followed: `docs/decisions/2026-12-12-web-home-track-page.md`, `2026-12-22-home-redesign.md`, `2026-12-16-web-home-agent-link.md`; `docs/learnings.md` ("any row gaining a control needs its text cell `min_w(0)`", checked with real widths; "one row can have two such forms").

## Task 1
**The open track fills the window on a phone**

**Exists because:** under 640 px `.hm` is a flex column and `.track` has no `flex`, so a short tab leaves the foot and the chat's box in the middle of the screen.

**Model:** sonnet

**Files:** `home/page.js` (CSS), `home/layout-check.mjs`, `home/AGENTS.md`. Interfaces: none.

**Steps:**

1. In `inPage` of `home/layout-check.mjs`, inside `if (label.startsWith("track")) {`, after the line that begins `if (!track || box(track).bottom > innerHeight + 0.5`, add the failing rule:

   ```js
   if (track && box(track).bottom < innerHeight - 0.5) out.push("j: the open track ends at " + Math.round(box(track).bottom) + ", above the end of the window (" + innerHeight + "): .track");
   for (const e of document.querySelectorAll(".track > .tft, .track .compose")) if (visible(e) && Math.abs(box(e).bottom - innerHeight) > 1) out.push("j: the message bar ends at " + Math.round(box(e).bottom) + ", not at the end of the window (" + innerHeight + "): " + name(e));
   ```

   Run `node home/layout-check.mjs --require`. It must fail with lines for `390 track plan` and other short tabs.
2. In `home/page.js`, in the base rule that starts `.track{--bg:var(--f-hi)` (the same declarations also stand in an earlier rule: leave that one), change `display:flex;flex-direction:column;min-width:0;min-height:0` to `display:flex;flex-direction:column;flex:1;min-width:0;min-height:0`. From 640 px up `.hm` is a grid and `flex` does nothing there.
3. Run the layout check again until it passes. If a rule still fails at one size, find the cause in the CSS; do not loosen the rule.
4. In `home/AGENTS.md`, in the paragraph that starts "The Track page (`GET /track", after the sentence that ends "The page ends above a phone's keyboard (`--kb`).", add: "The track fills the window at every size, so its foot and the chat's box always end at the bottom of the window; `layout-check.mjs` holds this on every tab."

**Verify:** `node home/layout-check.mjs --require`

## Task 2
**Open agent leads to the chat outside Herdr**

**Exists because:** away from Herdr a tap on "Open agent" shows the person nothing, and the page cannot tell where it is shown nor whether a row has a chat.

**Model:** sonnet

**Files:** `scripts/web-home.sh`, `scripts/web-home.test.sh`, `home/server.js`, `home/app/logic.js`, `home/app/main.js`, `home/focus.test.js`, `home/app.test.js`, `home/AGENTS.md`, `home/README.md`, `docs/install.md`.

**Interfaces given to Tasks 3 and 4**, exported from `home/app/logic.js`:

- `OPEN_AGENT` = `"Open agent"`, the same text as `OPEN_AGENT` of `home/model.js`.
- `actsHere(acts, herdr)`: the acts as this browser can run them. An act is `{ label, focus }` (a `POST /focus`), `{ label, off }` (disabled, with its reason) or `{ label, href, cls }` (a link). The acts in `home.lanes[].rows[].acts` and in `track.rail.acts` have passed through it before any component sees them.

**Steps, tests first:**

1. `scripts/web-home.test.sh`: every expected path gets the mark. An address with a query ends in `&in=herdr`, one with none in `?in=herdr` (`"/?in=herdr"`, `"/start?in=herdr"`). In `scripts/web-home.sh`, after the `esac` of `case "$page"`, add:

   ```bash
   # The mark: this Home is shown inside Herdr, so its Open agent can show the agent's terminal (home/app/main.js keeps it for the tab)
   case "$path" in *\?*) path+="&in=herdr" ;; *) path+="?in=herdr" ;; esac
   ```
2. `home/focus.test.js`, a new test. After `setup()`, and before the first request, push a run with a terminal chat, as `setup` in `home/track.test.js` does: `f.store.get("forge.muster.").files.runs.push({ card: "c9", backend: "files", state: "reviewed", title: "Feature x", repo: "o/forge", clone: "/r/forge", branch: "feat/x", base: "main", chat: { id: "s1", agent: "claude", lines: true, interrupt: true } })`. The row's key is then `run::c9:/r/forge`, not `KEY`. Assert that this row's Open agent act of `/api/home` is `{ label: "Open agent", focus: { key: "run::c9:/r/forge", repo: "/r/forge" }, chat: "/track?repo=%2Fr%2Fforge&path=%2Fw%2Ffeat-x&tab=chat" }`, and that with the terminal off (`up` as in the test "Open agent needs the terminal, also when the server's default place is Forge") it is `{ label, off, chat }`. The existing test with no chat stays as it is: no `chat` key.
3. `home/server.js`:
   - `actsOf` takes one more option, `chat = null`. The first element of its returned array, `offAct(step, step?.focus ? tab : off)`, becomes `withChat(offAct(step, step?.focus ? tab : off))`, with `const withChat = (a) => (chat && step?.focus ? { ...a, chat } : a);` inside `actsOf`. Say in the comment above `actsOf`: "chat: on Open agent only, the address of the track's Chat tab when it has a chat: what the button does in a browser outside Herdr."
   - `rowActs` passes `chat: here && row.item?.path && (chatOf(row)?.state ?? "gone") !== "gone" ? trackHref(here.root, row.item.path, "chat") : null`. A relay that has ended is not this agent's chat.
4. `home/app.test.js`, a new test for `actsHere` (import `OPEN_AGENT` of `home/model.js` under another name, as the test does for `MAX_PICTURE`, and assert that both are equal):

   ```js
   test("Open agent: the terminal inside Herdr, the chat elsewhere, and off with its reason when there is neither", () => {
     const focus = { label: OPEN_AGENT, focus: { key: "k", repo: "/r" } }, chat = "/track?repo=r&path=p&tab=chat", link = { label: OPEN_AGENT, cls: "btn", href: chat }, stop = { label: "Stop", post: "/stop", fields: {} };
     assert.deepEqual(actsHere([{ ...focus, chat }, stop], true), [{ ...focus, chat }, stop]);
     assert.deepEqual(actsHere([{ ...focus, chat }, stop], false), [link, stop]);
     assert.deepEqual(actsHere([{ label: OPEN_AGENT, off: "No Herdr window is open on this machine.", chat }], false), [link]);
     assert.deepEqual(actsHere([focus], false), [{ label: OPEN_AGENT, off: NOT_IN_HERDR }]);
     assert.deepEqual(actsHere([link], false), [link]);
   });
   ```
5. `home/app/logic.js`, before `buttonOf`:

   ```js
   // The word of the button that goes to an agent: the page's copy of the one in model.js, which a browser cannot import (app.test.js holds them equal).
   export const OPEN_AGENT = "Open agent";
   export const NOT_IN_HERDR = "The agent's terminal opens only inside Herdr, and this agent has no chat.";
   // The buttons of a row as this browser can run them. herdr: Home is shown inside Herdr (main.js). Elsewhere nobody sees a terminal open, so Open agent leads to the track's chat.
   export const actsHere = (acts, herdr) => (herdr ? acts : acts.map((a) => (a.label !== OPEN_AGENT || a.href ? a : a.chat ? { label: a.label, cls: "btn", href: a.chat } : { label: a.label, off: NOT_IN_HERDR })));
   ```
6. `home/app/main.js`:
   - Above the comment that starts `// home: the last data drawn.` (so before `let state`, whose `here()` reads the address):

     ```js
     // Home is shown inside Herdr: scripts/web-home.sh opens it with ?in=herdr. The tab of the browser keeps that (sessionStorage), and the address loses it, so no link and no kept address carries it. It says only what Open agent does here; POST /focus has its own checks.
     const HERDR = "forge.herdr";
     const inHerdr = (() => {
       const at = new URL(location.href), marked = at.searchParams.get("in") === "herdr";
       if (marked) { store(HERDR, "1"); at.searchParams.delete("in"); history.replaceState(history.state, "", at.pathname + at.search); }
       return marked || read(HERDR) === "1";
     })();
     ```
   - Where the answer of `/api/home` is read (`home = await r.json();`), then map the acts: `for (const l of home.lanes) for (const row of l.rows) row.acts = actsHere(row.acts, inHerdr);`. Read the code around it first: an answer that is an error or has no `lanes` must stay as it is handled today.
   - Do the same for `/api/track`, on `data.rail.acts`, directly before `data = docKeep(…)`, so after the line `if (r.status === 404) return update(…)`: a 404 has no `rail`, and mapping it earlier would throw and keep the page of a track that is gone. Any other place in `main.js` that stores a `track` or `home` that came from the server must be mapped too: look at every `track:` and `home:` in the file.
   - `/chat`'s own event stream carries no acts.
7. Docs. `home/AGENTS.md`: after the sentence that ends "so Open agent works on another machine with no Forge tab shown", add that this holds inside Herdr, that `scripts/web-home.sh` marks the address with `in=herdr`, that `main.js` keeps the mark in `sessionStorage["forge.herdr"]`, and that elsewhere `actsHere` in `logic.js` makes the button a link to the Chat tab, or disabled with its reason when the track has no chat. In the sentence "so does Open agent, which needs the terminal, while no Herdr window is open", say "inside Herdr". `home/README.md`, the table row "Open agent": "Inside Herdr, sets the label `forge.open` on the agent's terminal and runs `agent.focus`. In another browser, opens the track's Chat tab". `docs/install.md`, the sentence "It lets **Open agent** in web Home show that agent in this window": say "in web Home inside Herdr (opened with the Forge keys)". In `docs/decisions/2026-12-16-web-home-agent-link.md`, under its title, add one line: `> Superseded in part (2026-12-23): outside Herdr, "Open agent" opens the track's Chat tab (docs/decisions/2026-12-23-open-agent-in-the-message-bar.md).`

**Verify:** `node --test home/focus.test.js home/app.test.js home/row-action.test.js home/api.test.js home/list.test.js home/track.test.js && bash scripts/web-home.test.sh`

## Task 3
**The foot holds Open agent on every tab**

**Exists because:** the button is in the Overview's card, far from the message box, and it scrolls away.

**Model:** sonnet

**Files:** `home/app/logic.js`, `home/app/views.js`, `home/page.js` (CSS), `home/app.test.js`, `home/layout-check.mjs`, `home/AGENTS.md`.

**Interfaces:** takes `OPEN_AGENT` from `home/app/logic.js` (Task 2). An Open agent act is `{ label, focus }`, `{ label, off }` or `{ label, href, cls }`; at most one is in `d.rail.acts`. Gives `footOf` (below) and the const `open` in `Track`, which Task 4 uses.

**Steps, tests first:**

1. `home/app.test.js`, a table test of `footOf`:

   | acts has | ask | chat | edit / talks | result |
   |---|---|---|---|---|
   | focus | `{ reply: { questions: [] } }` | yes | no | `{ reply: ask, message: false, open: focus }` |
   | focus | null | yes | no | `{ reply: null, message: true, open: focus }` |
   | href | null | yes | no | `{ reply: null, message: true, open: null }` |
   | href | `{ reply: { questions: [] } }` | yes | no | `{ reply: ask, message: false, open: href }` |
   | focus | `{ noReply: {…} }` | yes | no | `{ reply: null, message: true, open: focus }` |
   | focus | `{ noReply: {…} }` | no | no | `{ reply: ask, message: false, open: focus }` |
   | focus | `{ requests: […] }` or `{ approve: {…} }` or a reply with questions | yes | no | `{ reply: null, message: true, open: focus }` |
   | off | null | no | no | `{ reply: null, message: false, open: off }` |
   | none | null | no | no | `null` |
   | focus | any | yes | edit or talks | `null` |

2. `home/app/logic.js`:

   ```js
   // What the foot of an open track holds, or null for no foot. acts: rail.acts. ask: rail.ask. chat: the track has one. edit: a document is edited. talks: the chat is on screen, with its own box.
   // A question is answered in the card, so its box is not here too. A link of Open agent leads to the chat, as Message the agent does: one of them is enough.
   export function footOf({ acts, ask, chat, edit, talks }) {
     if (edit || talks) return null;
     const open = acts.find((a) => a.label === OPEN_AGENT) ?? null, inCard = !!ask && !!(ask.requests || ask.approve || ask.reply?.questions.length);
     const reply = ask && !inCard && (ask.reply || !chat) ? ask : null, message = !reply && !!chat, foot = { reply, message, open: message && open?.href ? null : open };
     return reply || message || foot.open ? foot : null;
   }
   ```
3. `home/app/views.js`:
   - `Card`: draw `acts` without the Open agent act (`acts.filter((a) => a.label !== OPEN_AGENT)`), also in the test for whether there is a card at all. Its yellow button stays for a card with no Open agent: `you=${mine && !ask && !open}`, with `open` the act that was filtered out. Everything else of the card stays.
   - `Track`: `const open = d.rail.acts.find((a) => a.label === OPEN_AGENT) ?? null, foot = footOf({ acts: d.rail.acts, ask, chat: d.chat, edit: d.pane.edit, talks });`, after `talks` is known. The end of the last `return box(…)`, from `${talks || d.pane.edit || asks ? null : ask ? …` to its end, becomes:

     ```js
     ${foot ? html`<div class="tft">${foot.reply ? html`<${Ask} ask=${foot.reply} place=${d.place} unfold=${true} />` : foot.message ? html`<a class="btn" href=${hrefOf(toTab(route, "chat"))}>Message the agent</a>` : null}${foot.open ? html`<${Acts} row=${{ acts: [foot.open] }} repo=${d.place.repo} you=${mine && !ask} />` : null}</div>` : null}
     ```

     The Reply box must keep its text when the foot is drawn again with or without Open agent: `Ask` keeps its key, and stays the first child.
   - `steps` (the buttons of an empty tab) stays as it is: an empty tab draws them only when the row's step starts an agent (`tabStep` in `home/model.js`), and a row with such a step has no Open agent, so the button is never drawn twice.
4. CSS in `TRACK_CSS` of `home/page.js`. Add `display:flex;flex-wrap:wrap;align-items:center;gap:8px` to the base rule `.tft{flex:none;padding:11px 20px 13px;…}` (the later `.tft{padding:…}` rules stay). Directly after it add:

   ```css
   .tft .reply[open]{flex:1 1 0;min-width:0;max-width:850px}.tft .reply form{gap:8px}.tft .reply input[type=text]{min-width:0}.tft .acts{padding:0}.tft>.hints{flex:1 0 100%}.tft .acts .btn{height:32px}
   ```

   The last rule is for the link form of Open agent. On a phone the 44 px rule `:is(.tft,.tcd) :is(input[type=text],button,.btn){height:44px…}` must still win for it: add `.tft .acts .btn` to that rule's selector.

   Change `.tft .reply form{margin:0}` in place, not with a second rule. The limit moves from the text box to the box with Send, so that Open agent stands directly right of Send on a wide window. The rule `:is(.hopen,.tft) .reply[open]{order:0}` stays. If the layout check or the picture shows that an older rule wins (`.reply[open]{order:9;flex:1 0 100%}`), raise the specificity of the new rule. At 390 px the text box, Send and Open agent are on one line, each at least 44 px high.
5. `home/app.test.js`:
   - In "every form of a track posts its place…": the expected `.tcd` forms leave out the act with the label `OPEN_AGENT`. The expected `.tft` forms are the listed ones, and after them `"/focus"` when `data.rail.acts` has an act with that label and `focus`. Every form still carries its place.
   - In "with a chat and no reply that the run takes…": the expected links stay. Add a case that puts the act in by hand: `{ ...d, rail: { ...d.rail, acts: [{ label: OPEN_AGENT, focus: { key: "k", repo: "/r/forge", track: "/w/feat-x", tab: "plan" } }] } }`. Its foot has the link "Message the agent" and then one form to `/focus`; with `acts: [{ label: OPEN_AGENT, cls: "btn", href: "/track?…&tab=chat" }]` it has the link "Message the agent" only.
6. `home/layout-check.mjs`. The seed's Open agent act is `focus` (terminal agent t3) and `/w/feat-x` has a chat, so without the mark the page gives a link.
   - In `inPage`'s track rules: no visible element of `.track .tcd` has the text "Open agent"; and every visible `button, a, input` of `.tft` ends inside the window at the right (`box(e).right <= innerWidth + 0.5`).
   - Directly after the line `const go = async (path, ready = …), size = …` (it and `sure`, `until`, `run` are then defined; the size is put back and touch emulation is turned off at the end, else the Floor checks after it fail), a walk at 390x844 (touch, mobile) and 1280x844: open `/track?repo=/r/forge&path=/w/feat-x&tab=plan&in=herdr` with `seeded.run.reply = true`; wait for `.tft form[action='/reply']` and `.tft form[action='/focus'] button`; push a line (`lines.push("foot " + width + ": <what is wrong>")`) when the address still has `in=`, when Open agent does not start right of Send's right edge, or when their middles differ by more than 2 px in height. Save a picture `track-foot-<width>.png` when `shots` is set. Then `sessionStorage.removeItem('forge.herdr')`, load the same address without the mark, and push a line when `.tft a[href*='tab=chat']` with the text "Open agent" is not there. Put `seeded.run.reply` back to what it was, and leave no mark for the checks after it.
   - A check further down counts the buttons of one request in the row and the card (`both + ".length >= 3"`). It counted Merge and Send back in the card and Merge in the row, so it should still hold. If it fails, count what is drawn and correct the number, not the rule.
7. `home/AGENTS.md`, the paragraph on the Track page: the sentence on the foot now says that the foot is on every tab but under an open editor and over a chat, and holds the Reply box, or "Message the agent" (with a chat and no reply that the run takes, or while a question is answered in the card), and right of it Open agent, unless that would lead to the chat too (`footOf` in `logic.js`). The sentence on the card says that it has the row's buttons but Open agent.

**Verify:** `node --test home/app.test.js home/list.test.js home/track.test.js home/design.test.js home/states.test.js && node home/layout-check.mjs --require`

## Task 4
**Open agent stands right of Send on the Chat tab, inside Herdr**

**Exists because:** the Chat tab has its own message box and no foot, so without this the button is on every tab but the one where the person writes to the agent.

**Model:** sonnet

**Files:** `home/chat-page.js`, `home/app/chat.js`, `home/app/taps.js`, `home/app/views.js`, `home/page.js` (CSS), `home/chat-page.test.js`, `home/app.test.js`, `home/layout-check.mjs`, `home/AGENTS.md`.

**Interfaces:** takes `open` in `Track` (`home/app/views.js`, Task 3): the track's Open agent act or null. It is `{ label, focus }` or `{ label, off }` for a terminal inside Herdr; a link (`href`) is never drawn on this tab. `Post` in `views.js` draws `<form method="post" action>` with hidden fields.

The chat's box is a form of its own, drawn once by the server (`chatTab`), and a form cannot stand in a form. So the button in the box names another form by its `form` attribute, and Preact draws that form in `.track`, outside the chat.

**Steps, tests first:**

1. `home/chat-page.test.js`: after the chat's form, inside `.shell`, stands `<p class="hints whyoff" hidden></p>` (the reason in words, for a touch screen that shows no title). The markup of `chatTab`, for a relay and for a terminal chat, has `<button form="openagent" class="toagent" hidden>Open agent</button>` directly after the Send button, and no new `<form`. In `home/chat-page.js` add it there (`OPEN_AGENT` comes from `model.js`; look how the file imports from it).
2. `home/app.test.js`, taps: a form whose `elements` holds an input and a button that is not among its descendants; a tap on that button sets `aria-disabled` and the end of the tap removes it. In `home/app/taps.js`:

   ```js
   const buttons = (form) => (form.elements ? [...form.elements].filter((e) => e.tagName === "BUTTON") : [...form.querySelectorAll("button")]); // elements: also a button that names the form from outside it (Open agent in the chat's box)
   ```

   The plain objects of the tests have no `elements`: they take the second way.
3. `home/app.test.js`, `Track` on the Chat tab with a chat: with a `focus` act (put into `rail.acts` by hand, as in Task 3) there is one form with `id="openagent"` and `action="/focus"` that carries the place, and it is not inside `.tpane`; with a link act, or no act, or on another tab, there is none.
   - `Post` takes an optional `id` and `hidden`: `const Post = ({ action, fields, children, id = null, hidden = null }) => html`<form method="post" action=${action} id=${id} hidden=${hidden}>…`.
   - In `Track`: `const inBox = talks && open && !open.href ? open : null;`. After the foot: `${inBox?.focus ? html`<${Post} id="openagent" hidden action="/focus" fields=${withRepo(inBox.focus, d.place.repo)} />` : null}`. Give `Chat` the prop `agent=${inBox}`.
4. `home/app/chat.js`, `Chat`: after the effect that mounts the markup, one more. `off` alone is not enough to run it again, so both values are its dependencies:

   ```js
   const there = !!agent, off = agent?.off ?? null;
   useEffect(() => { const b = root.current.querySelector(".toagent"); b.hidden = !there; b.disabled = off !== null; b.title = off ?? ""; const why = root.current.querySelector(".whyoff"); why.hidden = off === null; why.textContent = off ?? ""; }, [there, off]); // the markup is drawn once, and the button comes and goes with the agent
   ```
5. CSS. In `home/chat-page.js` add `.keyrow .toagent{flex:none;height:28px;padding:0 10px;font-size:12px}`, with no `display`; the rule `:is(.hopen,.tcd,.tft,.tpane) :is(button,.btn)` in `home/page.js` gives it the look of the track's other buttons. (`[hidden]{display:none!important}` hides it.) Add `.keyrow #meta{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}`, so that "claude · terminal · 42%" stays on one line at 360 px, and `.whyoff{margin:0;padding:0 8px}`. In a low window `.shell form` is a grid (`home/page.js`, `.low .shell form{display:grid;grid-template-columns:auto minmax(0,1fr) auto auto`): add one more `auto` column and `.low .shell .toagent{grid-area:2/5}`. It is 44 px high on a phone by the existing rule for `.track :is(button,…)`.
6. `home/layout-check.mjs` (the seed has a relay chat and a terminal agent t3; the button belongs to the terminal agent, whichever chat is shown): in the walk of Task 3, inside Herdr at both widths, also open `&tab=chat&in=herdr` and at 390 with a height of 500: `.toagent` is visible, starts right of the Send button (`.round`), ends inside the window, is on one line with Send (their middles differ by at most 2 px), and `.compose` ends at the bottom of the window. A click sends one POST to `/focus` (stub `fetch` as the check "one request is off in both places" does) and the button then has `aria-disabled="true"`. Without the mark `.toagent` is not visible. Save `track-chat-herdr-<width>x<height>.png` when `shots` is set.
7. `home/AGENTS.md`, the paragraph on the Track page: one sentence. On the Chat tab Open agent stands right of Send in the chat's own box, only inside Herdr and only for a terminal agent: the button is in the server's markup and names the form `openagent`, which `Track` draws; `Chat` shows it, hides it and turns it off.

**Verify:** `node --test home/app.test.js home/chat-page.test.js home/chat.test.js home/states.test.js home/design.test.js && node home/layout-check.mjs --require`

## Not in this plan

- A deep link into Herdr: Herdr has none.
- Any change to `POST /focus`, the `forge.open` label or the `forge-open` mod.
