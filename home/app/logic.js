// The app's rules with no DOM: tests import them in node. main.js does what they say.

// What a warning about changed code says. The app and the Track page (page.js) both draw it.
export const CODE_CHANGED = "Home is running different code than its checkout. Restart Home on the server machine: run forge restart home (for launchd; the same as launchctl kickstart -k gui/$(id -u)/com.forge.home); for a manually started server, stop and rerun its original command.";

export const TRACK_PATH = "/track";
const PAGES = { "/": "home", "/backlog": "backlog", "/start": "start", [TRACK_PATH]: "track" }, SELF = "http://home.invalid";

// An address of this server (a path and query) as the app's route, or null: the browser loads it. params: name -> value; label is a list.
export function routeOf(url) {
  let u;
  try { u = new URL(url, SELF); } catch { return null; }
  if (u.origin !== SELF) return null;
  if (!Object.hasOwn(PAGES, u.pathname)) return null;
  const params = {};
  for (const [k, v] of u.searchParams) { if (k === "label") (params.label ??= []).push(v); else params[k] = v; }
  return { page: PAGES[u.pathname], params };
}

// A param with no value (null, undefined) is left out.
export function hrefOf({ page, params = {} }) {
  const path = { home: "", track: TRACK_PATH }[page] ?? "/" + page;
  const q = Object.entries(params).flatMap(([k, v]) => [v].flat().filter((x) => x != null).map((x) => `${k}=${encodeURIComponent(x)}`)).join("&");
  return (path || "/") + (q ? "?" + q : "");
}

// True when every word of q (lower case, split on spaces) is in text; an empty q matches all. A leading # on a word is dropped: a row's data-text holds the bare number.
export const matches = (text, q) => String(q ?? "").toLowerCase().split(" ").map((w) => w.replace(/^#/, "")).filter(Boolean).every((w) => String(text).includes(w));

// The query of a GET /api/home. auto: nobody asked (a timer or the stream). The address's own auto=1 (a Track page that loaded itself led here) counts the same: maybe nobody reads Home,
// so the server keeps its one-time message. gone is the address's own, shown once, and a later auto load leaves it out.
export const homeAsk = ({ repo, gone, auto: addr }, auto) => ({ repo, gone: auto ? undefined : gone, auto: auto || addr === "1" ? "1" : undefined });

// The Start button's words: it names the issue picked on the issue tab.
export const startLabel = (issue) => (issue ? "Start on #" + issue : "Start");

// What a pressed button says from the tap until the first step or the answer: the doing form of its own label. A label that is not Home's own (a request's choice) keeps its words. It names no outcome.
const DOING = new Map([["Merge", "Merging…"], ["Allow", "Allowing…"], ["Deny", "Denying…"], ["Send", "Sending…"], ["Send answers", "Sending…"], ["Reply", "Sending…"], ["Answer", "Answering…"], ["Send note", "Sending…"], ["Pause", "Pausing…"], ["Done", "Recording…"], ["Remove worktree", "Removing worktree…"], ["Archive", "Archiving…"], ["Stop", "Stopping…"], ["Retry stop", "Stopping…"], ["Try again", "Trying again…"]]);
export const doing = (label) => DOING.get(label) ?? (/^Start( work| on #\d+| it with Full access)?$/.test(label) ? "Starting…" : label + "…");

// Home's keys. rows: the rows drawn, top to bottom, as { key, lane }; cur: the selected row's key.
// Gives { cur } for a move, { act } for an act ("run", "open", "refresh", "toast"), {} for a key that is taken and does nothing, null for a key that is not Home's.
export function homeKey(key, rows, cur, { held = false, toast = false } = {}) {
  if (key === "Escape") return toast ? { act: "toast" } : null;
  if (key === "r") return held ? {} : { act: "refresh" };
  if (!rows.length) return null;
  const i = Math.max(0, rows.findIndex((r) => r.key === cur)), to = (n) => ({ cur: rows[Math.max(0, Math.min(rows.length - 1, n))].key });
  const step = { j: 1, ArrowDown: 1, k: -1, ArrowUp: -1 }[key];
  if (step) return to(i + step);
  if (!["Home", "End", "Enter", "o"].includes(key)) return null;
  if (held) return {}; // a held key only moves: it never runs an action twice
  if (key === "Home") return to(0);
  if (key === "End") return to(rows.length - 1);
  if (!rows.some((r) => r.key === cur)) return null;
  if (key === "o") return { act: "open" };
  return rows[i].lane === "done" ? {} : { act: "run" }; // never "Remove worktree" from the keyboard
}

// True while new data must wait: a field has the focus or holds text, or a menu or a Reply is open. fields: { type, value, hidden, focused, left }.
// left: what the field held when its request was answered; with that same text it holds nothing back.
export const busy = ({ fields = [], openMenus = 0 }) => openMenus > 0 || fields.some((f) => f.value !== f.left && (f.focused || (!!f.value && !["hidden", "radio", "checkbox", "submit"].includes(f.type) && !f.hidden)));

// The person left the page, the repository or the track a form was sent from: its answer then only says what happened. at, now: { page, repo, path }; path is a track's. Another tab of it is the same place.
export const leftPlace = (at, now) => at.page !== now.page || at.repo !== now.repo || at.path !== now.path;

// Two routes with other data under them: another repository, another track, or one of them is a Track page. A dialog over Home, or another tab of a track, is the same.
// first: the repository the server shows for an address that names none.
export const elsewhere = (a, b, first) => { const place = ({ page, params }) => ({ page: page === "track", repo: params.repo ?? first, path: params.path }); return leftPlace(place(a), place(b)); };

// What a POST that got no JSON answer says. The server refuses a text that is too long (413) before it runs anything. Else the network cannot tell a POST that never left from one
// whose answer was lost (lost). status: undefined when nothing answered.
export const UNREACHED = "Could not reach web Home.";
export const unanswered = (status) => (status === 413 ? { ok: false, toast: { tone: "stop", title: "The text is too long. Nothing ran.", text: "", sticky: true } }
  : { ok: false, lost: true, toast: { tone: "stop", title: status ? "That failed." : UNREACHED, text: "It may have run: look at Home before you try again.", sticky: true } });

// The Start form's picks that its new choices do not have any more, as a line for the person, or "". on: name -> value of the picked radios; was, now: GET /api/start's data.
export function dropped(on, was, now) {
  const says = (gone, to) => `${gone} is not offered now: ${to} is picked.`, wayOf = (d, key) => d.ways.find(([k]) => k === key)?.[1], kindOf = (d, key) => d.kinds.find((k) => k.key === key);
  const out = [], kind = kindOf(now, on.agent), named = (d) => kindOf(d, on.agent)?.models.find((m) => m.value.split(":")[0] === on["model." + on.agent]?.split(":")[0]);
  if (!wayOf(now, on.way)) out.push(says(wayOf(was, on.way), wayOf(now, now.way)));
  if (!kind) out.push(says(kindOf(was, on.agent).name, kindOf(now, now.agent).name));
  else if (on.custom === "1" && named(was) && !named(now)) out.push(kind.models.length ? says(named(was).label, kind.models.find((m) => m.on).label) : `${named(was).label} is not offered now: ${kind.name} starts with its own model.`);
  return out.join(" ");
}

// The document editor's save. Each text is at most 1 MiB UTF-8 with its line ends as \n, the way the server counts.
const MIB = 1048576, bytes = (s) => new TextEncoder().encode(String(s ?? "").replaceAll("\r\n", "\n")).length;
export const docTooBig = (text, base) => bytes(text) > MIB || bytes(base) > MIB;

// What the editor does when a save is answered. result: POST /doc's JSON ({ ok, said }), or null when the request failed. before: the text that was sent; now: the textarea's text now.
// Gives { toast, base?, go? }: base, newer typing stays and the sent text is the next merge base; go, the editor closes.
export function afterSave(result, before, now) {
  const stop = (text) => ({ tone: "stop", title: "Save needs attention", text, sticky: true });
  if (!result) return { toast: stop("The save could not be confirmed. Your edit is still here.") };
  if (!result.ok) return { toast: stop(result.said) };
  if (now !== before) return { toast: stop(result.said + " Newer typing remains unsaved."), base: before };
  return { toast: { tone: "done", title: result.said, text: "", sticky: false }, go: true }; // the same toast the server's own message makes (toastOf), so the next load's copy is dropped as a duplicate
}

// New data of a track while its editor is open (the address has edit): the pane stays as it was, so a live update never changes the base under the text being typed, and the form never goes
// because the newer answer has none. data: the new answer; old: the one on screen.
export const docKeep = (old, data, editing) => (editing && old?.pane?.edit && old.place.track === data.place.track && old.place.tab === data.place.tab ? { ...data, pane: old.pane } : data);

// A message's words, whatever its white space: the stream's copy can have other line ends and edges than the text that was typed.
export const norm = (text) => text.replace(/\s+/g, " ").trim();

// The chat message shown at once, from Send to the stream's copy of it. pending: { text, state: "sending" | "sent" | "failed", why }, or null. event: { piece: { id, said, known } } (a piece of the stream; said: the text
// when it is a person's message; known: its id was drawn before; in a replay a copy with its words is only remembered, as seen), { open: true } (the stream opened, and replays), { ok: true } or { refused: why, lost } (the post's answer; lost: none came, so it may have been sent). Gives the next pending, the same object when nothing changes.
const sameList = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
export function settle(pending, { piece, open, refused, lost }) {
  if (!pending || (pending.state === "failed" && !pending.lost)) return pending; // a refused one goes on the next send; a lost one also when the stream shows it
  if (refused !== undefined) return { ...pending, state: "failed", why: refused, ...(lost ? { lost } : {}) };
  if (open) return pending.state === "sent" ? null : { ...pending, replay: true }; // the replay has a sent message; one on its way or lost cannot be told from an older message with the same words, so from here no piece matches it
  if (!piece) return pending.seen ? null : { ...pending, state: "sent" }; // seen: its copy came in the replay before the answer, so nothing is left to wait for
  if (piece.said === undefined || piece.known) return pending;
  if (pending.state === "sent") return null; // a terminal chat can rewrite the text
  const same = norm(piece.said) === norm(pending.text) && sameList(piece.pics ?? [], (pending.pics ?? []).map((t) => t.id)); // a message of only pictures has no words: its pictures tell it from another
  if (!pending.replay) return same ? null : pending;
  return pending.state === "sending" && !pending.seen && same ? { ...pending, seen: true } : pending; // a replay: the bubble stays until the post answers
}

// The pictures of a chat message. MAX_PICTURE is the page's copy of the limit in pictures.js, which a browser cannot import: app.test.js holds them equal. The server still decides.
export const MAX_PICTURE = 7 * 1024 * 1024;
const MAX_PICTURES = 4, PICTURE_TYPES = ["image/png", "image/jpeg", "image/gif", "image/webp"];
// files: { name, type, size }; have: how many the message has already. Gives the files it takes and the reason of each refusal.
export function takeable(files, have) {
  const take = [], refused = [];
  for (const f of files) {
    if (!PICTURE_TYPES.includes(f.type)) refused.push("Not a PNG, JPEG, GIF or WebP picture: " + f.name);
    else if (f.size > MAX_PICTURE) refused.push("A picture is at most 7 MiB: " + f.name);
    else take.push(f);
  }
  const room = Math.max(0, MAX_PICTURES - have);
  return { take: take.slice(0, room), refused: take.length > room ? [...refused, "At most 4 pictures in one message."] : refused };
}

// The one rule that decides whether a chat message can go. thumbs: its pictures, { state: "up" (it uploads) | "ok" | "bad" }. No why: there is nothing to send yet.
export function sendable(text, thumbs) {
  if (thumbs.some((t) => t.state === "up")) return { ok: false, why: "A picture is still uploading." };
  if (thumbs.some((t) => t.state === "bad")) return { ok: false, why: "Remove the picture that failed." };
  if (thumbs.length > MAX_PICTURES) return { ok: false, why: "At most 4 pictures in one message." };
  return { ok: !!text.trim() || thumbs.length > 0 };
}

// True when a POST's answer asks first while the confirm of another tap is open: the open one stays, or a tap meant for it would hit the new one. own: the confirm this POST was sent from, or null.
export const confirmWaits = (result, open, own) => !!result.confirm && !!open && open !== own;

// What the app does after a POST's JSON answer: { toast?, confirm?, go?: a route, reload }. route: where the app is now, whose repository stays when the answer names none.
// moved: the person went to another repository while the POST ran, so the answer only says what happened.
export function afterPost({ ok, toast, confirm, location }, route, moved = false, waits = false) {
  const out = { reload: false, ...(toast ? { toast } : {}) };
  if (moved) return confirm ? { ...out, toast: { tone: "stop", title: waits ? "Another question is open." : "Not done: it asks first.", text: waits ? "Answer or close it, then tap again." : "Go back to where you tapped and tap again.", sticky: true } } : out;
  if (confirm) return { ...out, confirm };
  if (!ok) return out;
  out.reload = true;
  const to = location ? routeOf(location) : null, repo = route?.params.repo;
  if (to) out.go = { ...to, params: { ...(repo ? { repo } : {}), ...to.params } };
  return out;
}

// What main.js does with a POST's answer: the toast, the confirm, the way on, the new data, and what becomes of a Start form. The walk of states.test.js calls it too. main.js itself still ends the tap and resets a form that ran.
// at, now: the place (leftPlace) the form was sent from, and the one the person is at. openConfirm: the confirm that is open now. own: the confirm this POST was sent from, or null.
// start: it is the Start form; offScreen: that form is not on the screen any more.
// Gives { toast?, confirm?, go?, load, away, closes, unsent, stays }: go, a route to another place; load, read the data again; away, the answer only says what happened; closes, the open confirm goes;
// unsent, the text of a Start is kept for the next time it opens; stays, the Start form stays and says why.
export function answered(result, { at, now, openConfirm, own, route, start = false, offScreen = false }) {
  const gone = offScreen || leftPlace(at, now), waits = !gone && confirmWaits(result, openConfirm, own), away = gone || waits, { go, reload, ...next } = afterPost(result, route, away, waits);
  return { ...next, away, closes: !next.confirm && !!own && openConfirm === own, unsent: start && away && !result.ok, stays: start && !away && !result.ok,
    // The repository or the track on screen needs no new address, only new data.
    ...(go && leftPlace(now, { page: go.page, repo: go.params.repo ?? now.repo, path: go.params.path }) ? { go } : {}),
    load: reload || (away && !!result.ok && now.repo === at.repo) }; // elsewhere on the same repository: Home's data is still new
}
