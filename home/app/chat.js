// The chat of a track: mountChat runs the markup the server drew (chatTab in chat-page.js), and Chat is its component, the one outside main.js with hooks.
// The event stream draws the log piece by piece; the app never draws it again. The rules of the message shown at once are settle's, in logic.js.
import { html, useEffect, useRef } from "../vendor/htm-preact.mjs";
import { settle, unanswered } from "./logic.js";

const WAIT = 5000; // ms between two reopenings of the stream by itself
const atEnd = (log) => log.scrollHeight - log.scrollTop - log.clientHeight < 40;
const toEnd = (log, latest) => { log.scrollTop = log.scrollHeight; latest.hidden = true; };

// Text a person typed outlives its chat: what is in the box when the chat goes (another agent took the track, the engine did not answer once, the person left) waits here for the track's next one.
const drafts = new Map(), boxes = new Map(); // the track -> the text; the track -> what puts text back in the box on screen
const giveBack = (track, text) => { const put = boxes.get(track); if (put) put(text); else drafts.set(track, text + (drafts.has(track) ? "\n" + drafts.get(track) : "")); };

// root holds chatTab's markup. Every listener is on root or inside it. onToast(toast): a refusal. onChanged(): the track must be read again; its promise ends when that is drawn. Gives the function that unmounts.
export function mountChat(root, { onToast, onChanged }) {
  const el = (id) => root.querySelector("#" + id);
  const log = el("log"), chat = el("chat"), queued = el("queued"), latest = el("latest"), reconnecting = el("reconnecting"), said = el("said");
  const form = root.querySelector('form[action="/chat/send"]'), box = form.querySelector("textarea"), btn = form.querySelector("button.round"), place = (name) => form.querySelector(`[name=${name}]`).value;
  const track = place("track"), over = new AbortController(), listen = { signal: over.signal };

  // A known id replaces its element, empty html removes it, a new id goes at the end of #chat (a queued message, "q-", at the end of #queued).
  const draw = ({ id, html: text }, old) => {
    if (text === "") { old?.remove(); return; }
    if (old) { const open = old.open === true; old.outerHTML = text; if (open) el(id).open = true; return; } // a group the reader opened stays open
    const div = document.createElement("div");
    div.innerHTML = text;
    (id.startsWith("q-") ? queued : chat).append(div.firstElementChild);
  };

  // The message shown at once: settle says what becomes of it, and it is always the last child of #chat.
  let pending = null, bubble = null, lostToast = null; // lostToast: closes the toast of a send with no answer
  const move = (next) => {
    if (next === pending) { if (bubble && chat.lastElementChild !== bubble) chat.append(bubble); return; }
    pending = next;
    bubble?.remove();
    bubble = null;
    if (!pending) return;
    const text = document.createElement("div"), line = document.createElement("span");
    bubble = document.createElement("div");
    bubble.className = "user " + (pending.state === "failed" ? "failed" : "pend");
    text.textContent = pending.text;
    bubble.append(text);
    line.className = "mono";
    line.textContent = { sending: "Sending…", sent: "", failed: pending.why }[pending.state];
    if (line.textContent) bubble.append(line);
    chat.append(bubble);
  };

  // A terminal chat's status piece says why Send is off (data-send-off, empty when it can run); a relay's has no such attribute.
  let held = false; // a send's post is on its way: the button stays off, whatever the status says
  const sendOff = () => {
    const off = el("status")?.dataset.sendOff;
    if (off === undefined) return;
    box.dataset.ph ??= box.placeholder;
    box.disabled = !!off;
    btn.disabled = !!off || held;
    box.placeholder = off || box.dataset.ph;
  };

  let events;
  const connect = () => {
    events?.close(); // the server gives a chat at most 4 streams
    const on = events = new EventSource("/chat/events?" + new URLSearchParams({ repo: place("repo"), path: track, tab: "chat", chat: chat.dataset.chat })); // chat: the relay this was drawn for; a newer one in the same worktree is not this chat
    on.addEventListener("piece", (e) => {
      reconnecting.hidden = true;
      const stay = log.clientHeight > 0 && atEnd(log), p = JSON.parse(e.data), old = el(p.id); // no height: another tab shows, and Chat puts the place back
      draw(p, old);
      const was = pending;
      move(settle(was, { piece: { ...p, known: !!old } }));
      if (was?.lost && !pending) { // the answer was lost, but the message was sent: its text must not go twice. Anything typed since stays.
        if (box.value === was.text) box.value = "";
        else if (box.value.startsWith(was.text + "\n")) box.value = box.value.slice(was.text.length + 1); // what giveBack put in front of it
        if (said.textContent === was.why) said.hidden = true;
        lostToast?.();
        lostToast = null;
      }
      if (p.id === "status") sendOff();
      if (stay) toEnd(log, latest); else latest.hidden = false;
    });
    // A piece's id counts from the start of its own connection, and a terminal chat's replay starts at a later event each time (the last 200).
    // So each connection draws from nothing: an id of the stream before is never a box for this one's text (#742).
    on.addEventListener("open", () => { reconnecting.hidden = true; chat.replaceChildren(); queued.replaceChildren(); move(settle(pending, { open: true })); });
    // The browser reconnects by itself, and a reconnect replays every piece. A source it closed for good (a 403, 404 or 429) does not.
    // After a Home restart the first answer can be a 404 (its data is not loaded): the chat reads the track and tries again after 5 s.
    on.addEventListener("error", () => { reconnecting.textContent = "Reconnecting…"; reconnecting.hidden = false; if (on.readyState === 2) reopen(WAIT); });
    // The relay ended: the status piece says so; asking again would only start a watch that ends at once.
    // changed: the chat of this track is another one now, and no piece says so: this chat's forms would only be refused (#603).
    on.addEventListener("gone", (e) => {
      on.close();
      const changed = JSON.parse(e.data || "{}").changed === true;
      reconnecting.textContent = "Reconnecting…";
      reconnecting.hidden = !changed;
      if (changed) reopen(0);
    });
  };
  // The app reads the track: another chat id mounts another chat, and this one is over. Still here: it is the same chat (a relay that was restarted keeps its id), so its stream opens again.
  // One rule for the reopening: the first after a gone is at once, a later one no sooner than 5 s after the last (a chat that /api/track still names would loop), and there is never more than one timer.
  let last = -Infinity, timer = null;
  const again = async () => { clearTimeout(timer); timer = null; last = Date.now(); await onChanged(); if (!over.signal.aborted) connect(); };
  const reopen = (least) => {
    if (timer) return;
    const wait = Math.max(least, last + WAIT - Date.now());
    if (wait <= 0) again(); else timer = setTimeout(again, wait);
  };
  latest.onclick = () => toEnd(log, latest);

  const sending = new Set(); // the forms with a post on its way: Enter again sends nothing (#743)
  root.addEventListener("submit", async (e) => {
    const f = e.target, send = f === form, text = send ? box.value : "";
    if (f.action.endsWith("/chat/end")) return; // main.js posts it: it asks first, in the app's dialog
    e.preventDefault();
    if (sending.has(f) || (send && !text.trim())) return;
    const body = new URLSearchParams(new FormData(f));
    sending.add(f);
    said.hidden = true; // the refusal of the send before is not this one's
    if (send) {
      held = btn.disabled = true;
      box.value = ""; // it stays usable: what is typed now is the next message
      move({ text, state: "sending", why: null });
      toEnd(log, latest);
    }
    let r, status;
    try {
      const answer = await fetch(f.action, { method: "POST", body, headers: { accept: "application/json" } });
      status = answer.status;
      r = await answer.json();
    } catch { // no JSON: a 4xx ran nothing; a 5xx, or no answer, can be a post that ran
      r = status === 413 ? { said: unanswered(status).toast.title } : status >= 400 && status < 500 ? { said: `Nothing ran: the server refused it (${status}). Load the page again.` }
        : { lost: true, said: "No answer came: it may have been sent. Look at the chat before you try again." };
    }
    sending.delete(f);
    const echoed = send && !pending; // the stream has shown the message already
    if (send) { held = btn.disabled = false; sendOff(); }
    if (r.ok || (r.lost && echoed)) {
      if (send) move(settle(pending, { ok: true }));
      if (f.action.endsWith("/chat/restart") && !over.signal.aborted) await again();
      return;
    }
    const stay = log.clientHeight > 0 && atEnd(log); // before the reason and the line below take room
    if (send && !echoed) { move(settle(pending, { refused: r.said, lost: r.lost })); giveBack(track, text); }
    said.textContent = r.said;
    said.hidden = false;
    if (stay) toEnd(log, latest);
    const close = onToast({ tone: "stop", title: r.lost ? "That may have been sent" : "That did not run", text: r.said, sticky: true });
    if (r.lost && send && !echoed) lostToast = close;
  }, listen);

  // Which key sends: Enter (Shift Enter is a new line) or Cmd/Ctrl Enter. A touch screen never sends on a key.
  const KEY = "forge.send";
  let mode = "enter";
  try { if (localStorage.getItem(KEY) === "mod") mode = "mod"; } catch { /* storage refused: the pick lasts as long as the chat */ }
  const showMode = () => { for (const k of root.querySelectorAll("[data-k]")) k.hidden = k.dataset.k !== mode; };
  root.addEventListener("click", (e) => {
    if (!e.target.closest("[data-send-toggle]")) return;
    mode = mode === "mod" ? "enter" : "mod";
    try { localStorage.setItem(KEY, mode); } catch { /* as above */ }
    showMode();
  }, listen);
  root.addEventListener("keydown", (e) => {
    if (e.target !== box || e.key !== "Enter" || e.shiftKey || e.isComposing || !box.value.trim()) return;
    if (mode === "mod" && !e.metaKey && !e.ctrlKey) return;
    if (matchMedia("(pointer:coarse)").matches) return;
    e.preventDefault();
    form.requestSubmit();
  }, listen);

  const put = (text) => { box.value = text + (box.value ? "\n" + box.value : ""); };
  boxes.set(track, put);
  if (drafts.has(track)) { put(drafts.get(track)); drafts.delete(track); }
  showMode();
  connect();
  return () => {
    over.abort();
    clearTimeout(timer);
    events.close();
    if (boxes.get(track) === put) boxes.delete(track);
    if (box.value.trim()) giveBack(track, box.value);
  };
}

// chat: { id, html } of GET /api/track. The parent keys it by the id, so its markup goes in once and a later html is never drawn: the stream has what is newer. hidden: another tab of the track shows.
export function Chat({ chat, hidden, onToast, onChanged }) {
  const root = useRef(null), shown = useRef(!hidden), place = useRef({ end: true, top: 0 }), el = (id) => root.current?.querySelector("#" + id);
  if (hidden && shown.current && el("log")) place.current = { end: atEnd(el("log")), top: el("log").scrollTop }; // now, before it is hidden: a hidden log has no scroll place
  shown.current = !hidden;
  useEffect(() => { root.current.innerHTML = chat.html; return mountChat(root.current, { onToast, onChanged }); }, []);
  useEffect(() => { if (!hidden) { if (place.current.end) toEnd(el("log"), el("latest")); else el("log").scrollTop = place.current.top; } }, [hidden]);
  return html`<div class="tpane" hidden=${hidden} ref=${root}></div>`;
}
