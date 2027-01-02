// The app's rules with no DOM: tests import them in node. main.js does what they say.

// What a warning about changed code says. The app and the Track page (page.js) both draw it.
export const CODE_CHANGED = "Home is running different code than its checkout. Restart Home on the server machine: run forge restart home (for launchd; the same as launchctl kickstart -k gui/$(id -u)/com.forge.home); for a manually started server, stop and rerun its original command.";

export const TRACK_PATH = "/track";
const PAGES = { "/": "home", "/backlog": "backlog", "/done": "done", "/assistant": "assistant", "/start": "start", [TRACK_PATH]: "track" }, SELF = "http://home.invalid";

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

// What a pressed button says from the tap until the first step or the answer: the doing form of its own label. A label that is not Home's own (a request's choice) keeps its words. It names no outcome.
const DOING = new Map([["Merge", "Merging…"], ["Allow", "Allowing…"], ["Deny", "Denying…"], ["Send", "Sending…"], ["Send answers", "Sending…"], ["Reply", "Sending…"], ["Answer", "Answering…"], ["Send note", "Sending…"], ["Pause", "Pausing…"], ["Done", "Recording…"], ["Remove worktree", "Removing worktree…"], ["Archive", "Archiving…"], ["Stop", "Stopping…"], ["Retry stop", "Stopping…"], ["Try again", "Trying again…"]]);
export const doing = (label) => DOING.get(label) ?? (/^Start( work| review| it with Full access)?$/.test(label) ? "Starting…" : /^Remove \d+ worktrees?$/.test(label) ? label.replace("Remove", "Removing") + "…" : label + "…");

export const SCROLLS = ["ArrowUp", "ArrowDown", "PageUp", "PageDown", "Home", "End", " "];
// Home's keys. rows: the rows drawn, top to bottom, as { key, lane }; cur: the selected row's key.
// Gives { cur } for a move, { act } for an act ("run", "open", "refresh", "start", "toast", "view", "peek", "close", "fold", "leave"), {} for a key that is taken and does nothing, null for a key that is not Home's.
// A row of the Floor has its line and its column too: h, l and the arrows to the sides go to the nearest row in that direction, first in the same line.
// reading: it was pressed in a track, where the keys that scroll are the browser's: the person is in the track's text, not in the list. open: a row's open part is drawn.
// inside: the key was pressed in the open part of a row or in a track, whose own controls take Enter: the selected row may be another one. typing: it was pressed in a text field, which has every key but Escape. track: one is open, beside the list or alone.
export function homeKey(key, rows, cur, { held = false, toast = false, inside = false, reading = false, typing = false, open = false, track = false, chat = false } = {}) {
  if (typing) return key === "Escape" ? { act: "leave" } : null;
  if (reading && SCROLLS.includes(key)) return null;
  if (key === "Escape") return toast ? { act: "toast" } : open ? { act: "fold" } : track ? { act: "close" } : null;
  const direct = { "/": "search", "?": "help", "1": "home", "2": "backlog", "3": "done", "[": "previousTab", "]": "nextTab", x: "full", g: "group", t: "theme", "\\": "rail" }[key];
  if (chat && (["/", "f", "g"].includes(key) || (!direct && !["r", "n"].includes(key)))) return null;
  if (direct) return held ? {} : { act: direct };
  if (key === "r") return held ? {} : { act: "refresh" };
  if (key === "n") return held ? {} : { act: "start" };
  if (key === "f") return held ? {} : { act: "view" }; // List or Floor, where the switch is drawn
  if (key === " ") return held ? {} : rows.length ? { act: "peek" } : null;
  if (!rows.length || (inside && key === "Enter")) return null;
  const i = rows.findIndex((r) => r.key === cur), to = (n) => ({ cur: rows[Math.max(0, Math.min(rows.length - 1, n))].key }); // no selected row (the open track has none here): the first step gives the first row
  const step = { j: 1, ArrowDown: 1, k: -1, ArrowUp: -1 }[key];
  if (step) return to(i + step);
  const side = { h: -1, ArrowLeft: -1, l: 1, ArrowRight: 1 }[key];
  if (side) {
    if (rows[0].column === undefined || (reading && key.length > 1)) return null; // the list has no columns
    if (i < 0) return to(0);
    const far = (r) => [Math.abs(r.line - rows[i].line), Math.abs(r.column - rows[i].column)], [near] = rows.filter((r) => (r.column - rows[i].column) * side > 0).sort((a, b) => far(a)[0] - far(b)[0] || far(a)[1] - far(b)[1]);
    return near ? { cur: near.key } : {};
  }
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

// Two routes with other data under them: another track, or one of them is a Track page. The lists share one read of Home, whatever their filter, and Start is a dialog over them; another tab of a track is the same too.
// first: the repository the server shows for an address that names none.
// A track beside the list is the same place as that track alone: only its worktree says which one it is.
export const elsewhere = (a, b, first) => { const [x, y] = [a, b].map(openOf); return !!x !== !!y || (!!x && (x.path !== y.path || (a.page === "track" && b.page === "track" && (x.repo ?? first) !== (y.repo ?? first)))); };

// What a POST that got no JSON answer says. The server refuses a text that is too long (413) before it runs anything. Else the network cannot tell a POST that never left from one
// whose answer was lost (lost). status: undefined when nothing answered.
export const UNREACHED = "Could not reach web Home.";
export const unanswered = (status) => (status === 413 ? { ok: false, toast: { tone: "stop", title: "The text is too long. Nothing ran.", text: "", sticky: true } }
  : { ok: false, lost: true, toast: { tone: "stop", title: status ? "That failed." : UNREACHED, text: "It may have run: look at Home before you try again.", sticky: true } });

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
// when it is a person's message; known: its id was drawn before; in a replay a copy with its words is only remembered, as seen), { open: true } (the stream opened, and replays), { ready: true } (the replay is over: pending loses its replay mark, and pieces match again), { ok: true } or { refused: why, lost } (the post's answer; lost: none came, so it may have been sent). Gives the next pending, the same object when nothing changes.
const sameList = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
export function settle(pending, { piece, open, ready, refused, lost }) {
  if (!pending || (pending.state === "failed" && !pending.lost)) return pending; // a refused one goes on the next send; a lost one also when the stream shows it
  if (refused !== undefined) return { ...pending, state: "failed", why: refused, ...(lost ? { lost } : {}) };
  if (open) return pending.state === "sent" ? null : { ...pending, replay: true }; // the replay has a sent message; one on its way or lost cannot be told from an older message with the same words, so from here no piece matches it
  if (ready) { const { replay, ...live } = pending; return replay ? live : pending; }
  if (!piece) return pending.seen ? null : { ...pending, state: "sent" }; // seen: its copy came in the replay before the answer, so nothing is left to wait for
  if (piece.said === undefined || piece.known) return pending;
  if (pending.state === "sent" && !pending.replay) return null; // a terminal chat can rewrite the text
  const files = pending.pics ?? [], text = pending.text + files.map((f) => f.block ?? "").join("");
  const same = norm(piece.said) === norm(text) && sameList(piece.pics ?? [], files.filter((t) => !t.block).map((t) => t.id)); // a message of only pictures has no words: its pictures tell it from another
  if (!pending.replay || pending.state === "sent") return same ? null : pending; // a sent one in a replay: an older message with other words is not it
  return pending.state === "sending" && !pending.seen && same ? { ...pending, seen: true } : pending; // a replay: the bubble stays until the post answers
}

// The pictures of a chat message or of a start. MAX_PICTURE is the page's copy of the limit in pictures.js, which a browser cannot import: app.test.js holds them equal. The server still decides.
export const MAX_PICTURE = 7 * 1024 * 1024;
const MAX_PICTURES = 4, PICTURE_TYPES = ["image/png", "image/jpeg", "image/gif", "image/webp"];
// files: { name, type, size }; have: how many it has already. one: what they go along with, in the person's words. Gives the files it takes and the reason of each refusal.
export function takeable(files, have, one = "message") {
  const take = [], refused = [];
  for (const f of files) {
    if (!PICTURE_TYPES.includes(f.type) && (one === "start" || f.type.startsWith("image/"))) refused.push("Not a PNG, JPEG, GIF or WebP picture: " + f.name);
    else if (f.size > MAX_PICTURE) refused.push("A picture is at most 7 MiB: " + f.name);
    else take.push(f);
  }
  const room = Math.max(0, MAX_PICTURES - have);
  return { take: take.slice(0, room), refused: take.length > room ? [...refused, `At most 4 ${one === "start" ? "pictures" : "files"} in one ${one}.`] : refused };
}

// The one rule that decides whether a chat message can go. thumbs: its pictures, { state: "up" (it uploads) | "ok" | "bad" }. No why: there is nothing to send yet.
export function sendable(text, thumbs) {
  if (thumbs.some((t) => t.state === "up")) return { ok: false, why: "A file is still uploading." };
  if (thumbs.some((t) => t.state === "bad")) return { ok: false, why: "Remove the file that failed." };
  if (thumbs.length > MAX_PICTURES) return { ok: false, why: "At most 4 files in one message." };
  return { ok: !!text.trim() || thumbs.length > 0 };
}

// True when a POST's answer asks first while the confirm of another tap is open: the open one stays, or a tap meant for it would hit the new one. own: the confirm this POST was sent from, or null.
export const confirmWaits = (result, open, own) => !!result.confirm && !!open && open !== own;

// What the app does after a POST's JSON answer: { toast?, confirm?, go?: a route, reload }. route: where the app is now, whose repository stays when the answer names none.
// under: the last list. An answer that leads Home names the repository of the form, which is no filter: a person on a list stays there, any other page goes back to that list.
// moved: the person went elsewhere while the POST ran, so the answer only says what happened.
export function afterPost({ ok, toast, confirm, location }, route, moved = false, waits = false, under = listRoute()) {
  const out = { reload: false, ...(toast ? { toast } : {}) };
  if (moved) return confirm ? { ...out, toast: { tone: "stop", title: waits ? "Another question is open." : "Not done: it asks first.", text: waits ? "Answer or close it, then tap again." : "Go back to where you tapped and tap again.", sticky: true } } : out;
  if (confirm) return { ...out, confirm };
  if (!ok) return out;
  out.reload = true;
  const to = location ? routeOf(location) : null, repo = route?.params.repo;
  if (to && isList(to.page)) { if (!isList(route.page)) out.go = under; } else if (to) out.go = { ...to, params: { ...(repo ? { repo } : {}), ...to.params } };
  return out;
}

// What main.js does with a POST's answer: the toast, the confirm, the way on, the new data, and whether a Start form stays. The walk of states.test.js calls it too. main.js itself still ends the tap and resets a form that ran.
// at, now: the place (leftPlace) the form was sent from, and the one the person is at. openConfirm: the confirm that is open now. own: the confirm this POST was sent from, or null.
// start: it is the Start form; offScreen: that form is not on the screen any more.
// Gives { toast?, confirm?, go?, load, away, closes, stays }: go, a route to another place; load, read the data again; away, the answer only says what happened; closes, the open confirm goes;
// stays, the Start form stays and says why.
export function answered(result, { at, now, openConfirm, own, route, under, start = false, offScreen = false }) {
  const gone = offScreen || leftPlace(at, now), waits = !gone && confirmWaits(result, openConfirm, own), away = gone || waits, { go, reload, ...next } = afterPost(result, route, away, waits, under);
  return { ...next, away, closes: !next.confirm && !!own && openConfirm === own, stays: start && !away && !result.ok,
    // The repository or the track on screen needs no new address, only new data.
    ...(go && leftPlace(now, { page: go.page, repo: go.params.repo ?? now.repo, path: go.params.path }) ? { go } : {}),
    load: reload || (away && !!result.ok && (!at.repo || !now.repo || now.repo === at.repo)) }; // elsewhere on the same repository, or on a list, which has every repository's rows: its data is new
}

// --- Where the person is: a view, a repository filter, a grouping, "only what needs me" and List or Floor. The address holds all five; main.js, the components and the walk of states.test.js (table 3) use these functions and no others. ---
export const VIEWS = [["home", "Home"], ["backlog", "Backlog"], ["done", "Done this week"]];
export const NAV_VIEWS = [...VIEWS, ["assistant", "Assistant"]];
export const isList = (page) => VIEWS.some(([v]) => v === page);
// repo: a repository's root, or null for all. needs is Home's only. shape: "list" or "floor", the address's `view`; not there when the address names none (named).
// peek and tab are there only while a track is open beside the list: they stay when the list is filtered or grouped, and go with a change of the view.
const SHAPES = ["list", "floor"];
const trackParams = (view, params) => {
  const fields = {};
  if ((view === "home" || view === "done") && params.q) fields.q = params.q;
  if (view === "home") for (const { key } of FILTERS) if (params[key]) fields[key] = params[key];
  return fields;
};
export const placeOf = ({ page, params = {} }) => ({ view: page, ...trackParams(page, params), repo: params.repo ?? null, group: params.group === "status" ? "status" : "repo", needs: page === "home" && params.needs === "1", ...(SHAPES.includes(params.view) ? { shape: params.view } : {}), ...(params.peek === undefined ? {} : { peek: params.peek, tab: params.tab }) });
// find: the Backlog's search, { q, by, label }: it stays while the view and the repository stay.
export const placeHref = ({ view, repo, group, needs, shape, peek, tab, ...filters }, find = {}) => hrefOf({ page: view, params: { repo, group: group === "status" ? "status" : null, needs: needs && view === "home" ? "1" : null, view: shape, ...trackParams(view, filters), ...find, peek, tab } });
// The steps. The filter and the grouping survive a change of the view.
export const toView = ({ repo, group, shape }, view) => ({ view, repo, group, needs: false, ...(shape ? { shape } : {}) });
export const clearFilters = (at) => ({ ...toView(at, at.view), repo: null, ...(at.peek === undefined ? {} : { peek: at.peek, tab: at.tab }) });
export const toRepo = (at, repo) => ({ ...at, repo });
export const toGroup = (at) => ({ ...at, group: at.group === "repo" ? "status" : "repo" });
export const toNeeds = (at) => ({ ...(at.view === "home" ? at : toView(at, "home")), needs: !at.needs }); // from another view it goes to Home with it on
export const toShape = (at) => ({ ...at, shape: at.shape === "floor" ? "list" : "floor" });
// The route of Home with its view named: an address that names none takes the one this browser chose last (saved). So the address alone always gives the view again.
export const named = (route, saved) => (route?.page === "home" && !SHAPES.includes(route.params.view) && SHAPES.includes(saved) ? { ...route, params: { ...route.params, view: saved } } : route);
// The address that a switch of the view leaves, with the view that it drew in its name: a bare one would take the new choice, and Back would change nothing. to: where the switch goes.
export const leftAs = (route, to) => ({ ...route, params: { ...route.params, view: to.params.view === "floor" ? "list" : "floor" } });
// List and Floor take each other's place with this draw. was: { view, floor }, what was drawn before it. next: shownAt's. From another view it is no swap: the row that is marked there is not one of Home's.
export const swapped = (was, next) => was.view === "home" && next.at.view === "home" && next.floor !== was.floor;
// What Home draws. width: the highest of WIDTHS that the window reaches. offered: the Floor has room, so the switch is there: FLOOR px beside the narrow rail (56 px), which gives its six columns about 145 px each. An open peek takes no room from it: the Floor stays at its width and the peek hides its right end.
// floor: it is drawn. A Floor that was chosen and has no room is the list, and the address keeps the choice. The Floor is always by repository, so it has no Group switch.
export const FLOOR = 1044;
export function drawnOf(at, width) {
  const offered = at.view === "home" && width - 56 >= FLOOR, floor = offered && at.shape === "floor";
  return { offered, floor, group: floor ? "repo" : at.group };
}
// The rail. chosen: "full" or "slim", the person's choice in this browser. floor: the Floor is drawn. peek: a track is open beside the list. forced: the width leaves no room for the full rail, so the button is off.
export const RAIL_PEEK = 1280, RAIL_FLOOR = 1512; // px of window from which the full rail has room beside a peek, and beside the Floor
export const railOf = ({ chosen, width, floor, peek }) => { const forced = floor ? width < RAIL_FLOOR : !!peek && width < RAIL_PEEK; return { slim: forced || chosen === "slim", forced }; };

// The list under a dialog, and the one that a track goes back to: the address of the last list, which main.js keeps for the tab.
export const listRoute = (href) => { const r = routeOf(href ?? "/"); return r && isList(r.page) ? r : { page: "home", params: {} }; };
export const underOf = (route, under) => (isList(route.page) ? hrefOf({ page: route.page, params: { ...route.params, gone: null, auto: null } }) : under);
export const themeOf = (saved, dark) => (saved === "light" || saved === "dark" ? saved : dark ? "dark" : "light");
// The filter that holds: a repository that Home does not know (an old address) filters nothing.
export const filterOf = (at, home) => (home?.loaded && !home.repos.some((r) => r.root === at.repo) ? null : at.repo);
const nameOf = (root, home) => home?.repos.find((r) => r.root === root)?.label ?? root.split("/").pop();

// The rows of a view, before the filter. A row with no `t` is only an issue: the Backlog has it.
const LANES = { home: ["needs", "flight"], done: ["done"] };
const lanesOf = (home, view) => {
  const own = (home?.lanes ?? []).filter((l) => LANES[view].includes(l.key)).flatMap((l) => l.rows), far = (home?.machines ?? []).flatMap((m) => m.rows).filter((r) => LANES[view].includes(r.lane)); // far: the rows of other machines (home/machines.js)
  const rows = [...own, ...far].filter((r) => r.t);
  return view === "done" && far.length ? rows.sort((a, b) => (b.t.last ?? 0) - (a.t.last ?? 0)) : rows;
};
const inRepo = (rows, repo) => (repo ? rows.filter((r) => r.t.repo?.root === repo) : rows);
export const rowsOf = (home, view, repo = null) => inRepo(lanesOf(home, view), repo);
export const needsMe = ({ t }) => t.status.group === "needs" || t.status.group === "stuck";
const atWork = ({ t }) => t.status.group === "work" || t.status.group === "wrap";
export const talliesOf = (home, repo = null) => { const rows = rowsOf(home, "home", repo); return { needs: rows.filter(needsMe).length, working: rows.filter(atWork).length }; };
const shownRepos = (home, repo) => (home?.repos ?? []).filter((r) => !repo || r.root === repo);
// Why Home cannot know what is on this machine (a gh that failed, a run list that is not complete), or null. Then no text says that nothing is.
export const unsure = (home) => (home && !home.countKnown ? home.warns[0] ?? (home.loaded ? "a read failed" : "Home is still loading") : null);
// This machine is read and a linked one is not, or not in full: what the counts leave out, or null. Then a text that says nothing is there names this machine, and a count has a plus.
export const partial = (home) => {
  const names = unsure(home) === null ? (home?.machines ?? []).filter((m) => m.why || m.note || m.reading || m.old).map((m) => m.name) : []; // old with no why: nobody had a page open, and the next read is on its way
  return names.length ? `Counts may leave out work of ${names.join(", ")}` : null;
};
export const atLeast = (n, home) => (partial(home) === null ? n : n + "+");
// Home has something to filter and to group: a repository here, or work of another machine.
export const hasWork = (home) => !!home && (home.repos.length > 0 || (home.machines ?? []).some((m) => m.rows.length));
// What Home says about a machine it reads (--link), or null when its rows are new and whole. m: an entry of home.machines.
export const machineSays = (m, now = Date.now()) => {
  const when = ago(m.at, now), from = !m.at ? m.old ? " Its rows are old." : " Its activity is not available." : ` Its rows are old: last read ${when === "now" ? "just now" : when + " ago"}.`;
  return m.why ? `Can’t read ${m.name}: ${m.why}${from}` : m.reading || m.old ? `Reading the work of ${m.name}…` : m.note ? `${m.name} can’t read all of its work: ${m.note}` : null;
};
// How many tracks need the person, as [number, what to say beside it or null]. n: talliesOf's.
export const needsSay = (n, home) => { const why = unsure(home); return why === null ? [String(atLeast(n, home)), partial(home)] : n ? [n + "+", "Can't tell if more needs you: " + why] : ["?", "Can't tell what needs you: " + why]; };
// The number beside a view in the rail, or null while it is not known. backlogs: root -> GET /api/backlog's data, or "failed"; a root with no entry is still loading.
export function countOf(view, repo, home, backlogs = {}) {
  if (!home) return null;
  if (view !== "backlog") { const n = rowsOf(home, view, filterOf({ repo }, home)).length; return home.loaded && (n || unsure(home) === null) ? n : null; }
  const all = shownRepos(home, repo).map((r) => backlogs[r.root]);
  return all.length && all.every((b) => b?.total !== undefined && !b.stale) ? all.reduce((n, b) => n + b.total, 0) : null;
}
// countOf as it is drawn. The Backlog is of this machine only, so it never has a plus.
export const countSay = (view, repo, home, backlogs) => { const n = countOf(view, repo, home, backlogs); return n === null || view === "backlog" ? n : atLeast(n, home); };

// The groups of Home by status, in their order: [key, heading, icon]. "Needs you" is its six sub-groups.
const GROUPS = [["answer", "Answer", "s-answer"], ["review", "Review", "s-review"], ["merge", "Merge", "s-merge"], ["release", "Release", "s-release"], ["agent-idle", "Agent idle", "s-you"], ["other", "Other", "s-you"], ["stuck", "Stuck", "s-stuck"], ["wrap", "Wrapping up", "s-wrap"], ["work", "Working", "s-work"], ["idle", "Idle", null]];
const groupKey = ({ t: { status } }) => (status.group === "needs" ? status.sub ?? "other" : status.group === "done" ? "idle" : status.group);
const FILTERS = [
  { key: "phase", label: "Phase", value: ({ t }) => PHASES[t.phase?.at]?.toLowerCase(), choices: () => PHASES.map((p) => [p.toLowerCase(), p]) },
  { key: "status", label: "Status", value: groupKey, choices: () => GROUPS.map(([k, label]) => [k, label]) },
  { key: "runsIn", label: "Runs in", value: ({ t }) => t.runs?.where, choices: () => Object.entries(WHERE) },
  { key: "pr", label: "Pull request", value: ({ t }) => t.pr ? "yes" : "no", choices: () => [["yes", "Has PR"], ["no", "No PR"]] },
];
export const filtersOf = (home) => {
  const rows = rowsOf(home, "home");
  return FILTERS.map(({ key, label, value, choices }) => {
    const values = new Set(rows.map(value));
    return { key, label, choices: choices().filter(([v]) => values.has(v)) };
  });
};
export const iconOf = (row) => GROUPS.find(([k]) => k === groupKey(row))?.[2] ?? null;
// Inside a repository: what needs the person first (a release after the rest), then stuck, wrapping up, working, idle.
const RANK = ["answer", "review", "merge", "other", "release", "agent-idle", "stuck", "wrap", "work", "idle"];
const ranked = (rows) => rows.map((r, i) => [RANK.indexOf(groupKey(r)), i, r]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(([, , r]) => r);
const byStatus = (rows, needs, why, here) => { // here: partial, so what is empty is only known to be empty on this machine
  const groups = GROUPS.map(([key, label, icon]) => ({ key, label, icon, rows: rows.filter((r) => groupKey(r) === key) })), mine = rows.some(needsMe);
  return [...(mine || needs ? [] : [{ key: "needs", label: "Needs you", icon: "s-you", rows: [], none: why !== null ? "Can't tell: " + why : here ? "Nothing on this machine needs you." : "Nothing needs you." }]),
    ...groups.map((g) => (g.key === "work" && !g.rows.length && !needs ? { ...g, none: why !== null ? "Can't tell: " + why : here ? "No agent is working on this machine." : "No agent is working." } : g)).filter((g) => g.rows.length || g.none)];
};
const byRepo = (rows, repos, needs, why, here) => { // idle: what a heading with no count says
  const known = new Set(repos.map((r) => r.root)), other = rows.filter((r) => !known.has(r.t.repo?.root)), names = [...new Set(other.map((r) => r.t.repo?.label ?? "No repo"))];
  return [...repos.map((r) => ({ key: r.root, root: r.root, label: r.label, icon: r.icon, rows: ranked(rows.filter((x) => x.t.repo?.root === r.root)) })),
    ...names.map((label) => ({ key: "other:" + label, root: null, label, icon: null, rows: ranked(other.filter((r) => (r.t.repo?.label ?? "No repo") === label)) }))].filter((g) => g.rows.length || !needs)
    .map((g) => ({ ...g, needs: g.rows.filter(needsMe).length, working: g.rows.filter(atWork).length, idle: why !== null || (here && !g.root && g.rows.every((r) => r.machine)) ? "Can't tell" : here ? "Idle on this machine" : "Idle" })); // rows of other machines only, and no root: that repository is not on this machine
};

// What the list of a view shows: { kind: "rows", groups } or one empty state, { kind, title, text?, act? }. The one place that decides it, so a page is never blank.
// failed: the last read of Home's own data failed. act: { label, start } (Start work; start is a repository or null), { label, href } or { label, again }.
const GONE = { kind: "engine", title: "Home can’t reach your agents.", text: "Check that Forge is running on this machine.", act: { label: "Try again", again: true } };
const UNREAD = { kind: "unreached", title: "Web Home does not answer.", text: "Home cannot read its data, so it cannot show what your agents are doing.", act: GONE.act };
export function screenOf(at, { home = null, backlogs = {}, failed = false, find = {} }) {
  if (!home) return failed ? UNREAD : { kind: "loading", title: "Loading" };
  const repo = filterOf(at, home), known = repo && nameOf(repo, home);
  if (!home.repos.length && (at.view === "backlog" || !rowsOf(home, at.view).length)) return !home.loaded ? { kind: "loading", title: "Loading" } : home.engineDown ? GONE : { kind: "norepos", title: "No repos found.", text: "Add a repo to see its issues and start work in Home.", act: { label: "Add repo", href: "/settings?add=found" } };
  if (at.view === "backlog") {
    const all = shownRepos(home, repo).map((r) => ({ ...r, b: backlogs[r.root] })), lost = (r) => r.b === "failed" || r.b.stale;
    if (all.some((r) => !r.b)) return { kind: "loading", title: "Loading issues" };
    if (all.every(lost)) return { kind: "unread", title: `Home cannot read the issues${known ? " of " + known : ""}.`, text: "GitHub did not answer, so Home cannot show what is open.", act: { label: "Try again", again: true } };
    // failed: the issues of this repository could not be read. It is drawn with its name, never left out.
    const groups = all.filter((r) => lost(r) || r.b.rows.length).map((r) => ({ key: r.root, root: r.root, label: r.label, icon: r.icon, failed: !!lost(r), rows: lost(r) ? [] : r.b.rows }));
    if (groups.length) return { kind: "rows", groups };
    const invite = all.find((r) => r.b.total)?.b.invite;
    if (invite) return { kind: "nomatch", title: invite + ".", act: { label: "Clear the search", href: placeHref(at, find.q ? { ...find, q: null } : {}) } };
    return { kind: "noissues", title: `No open issues in ${known ?? "any repo"}.`, text: "You can describe the work instead.", act: { label: "Start work", start: repo }, link: all.length === 1 && all[0].b.issuesUrl ? { label: "Open issues on GitHub", href: all[0].b.issuesUrl } : null };
  }
  const all = rowsOf(home, at.view, repo), why = unsure(home), here = partial(home) !== null, where = known ? ` in ${known}` : "", again = { label: "Try again", again: true };
  const picks = at.view === "home" ? FILTERS.filter(({ key }) => at[key]) : [];
  const narrowed = !!at.q || picks.length > 0;
  const rows = !narrowed ? all : all.filter((row) => {
    const { t } = row;
    return (!at.needs || needsMe(row)) && picks.every(({ key, value }) => value(row) === at[key]) &&
      (!at.q || matches([t.title, t.branch, t.repo?.label, t.issue, ...(t.issues ?? []), t.pr?.number, row.machine].join(" ").toLowerCase(), at.q));
  });
  if (!rows.length && !home.loaded) return { kind: "loading", title: "Loading" };
  if (!rows.length && home.engineDown) return GONE;
  if (!rows.length && why !== null) return { kind: "unknown", title: at.view === "done" ? `Can't tell what was merged${where} this week.` : `Can't tell if an agent is at work${where}.`, text: why, act: again };
  if (narrowed && !rows.length) return { kind: "nomatch", title: at.q ? `No tracks ${here ? "on this machine " : ""}match “${at.q}”` : here ? "No track on this machine matches." : "No track matches.", ...(known ? { text: "Searching in " + known } : {}), act: at.q
    ? { label: "Clear the search", href: placeHref({ ...at, q: "" }) }
    : { label: "Clear filters", href: placeHref(clearFilters(at)) } };
  if (at.view === "done") return rows.length ? { kind: "rows", groups: [{ key: "done", rows }] }
    : { kind: "nodone", title: `Nothing ${here ? "from this machine " : ""}was merged${where} this week.`, text: "A track shows here after its change is merged and live.", act: { label: "See what is running now", href: placeHref(toView(at, "home")) } };
  const shown = at.needs && !narrowed ? rows.filter(needsMe) : rows;
  if (at.needs && !shown.length) return { kind: "quiet", ...(why === null ? { title: here ? "Nothing on this machine needs you." : "Nothing needs you." } : { title: "Can't tell what needs you.", text: why }), act: { label: "Show all tracks", href: placeHref(toNeeds(at)) } };
  return { kind: "rows", groups: at.group === "status" ? byStatus(shown, at.needs || narrowed, why, here) : byRepo(shown, shownRepos(home, repo), at.needs || narrowed, why, here) };
}
// The done tracks whose worktree can go, as the list's lines. A track of another machine has no acts here. value: what the page showed, for POST /remove-worktrees to check.
export const removables = (rows) => rows.flatMap((row) => { const a = row.machine ? null : row.acts.find((x) => x.label === "Remove worktree" && x.post === "/next" && !x.off);
  return a ? [{ value: JSON.stringify([a.fields.key, a.fields.branch ?? "", !!a.waiting]), title: row.title, repo: row.t.repo?.label ?? "", ref: row.t.pr?.number ? `#${row.t.pr.number}` : "", last: row.t.last, waiting: !!a.waiting }] : []; });
export const removeWords = (n) => `Remove ${n} worktree${n === 1 ? "" : "s"}`;
export const REMOVE_WARNING = "This deletes each folder, and its branch when git says it is merged, and stops its agent in Forge. A folder with changes that are not committed is kept. Files that git ignores, such as .env, go with their folder.";
// The confirm that main.js opens for them: it is made here and not by the server, and it stays as it was when it opened, whatever the page reads meanwhile.
export const removeAsk = (rows, repo) => { const list = removables(rows); return list.length ? { action: "/remove-worktrees", fields: { repo }, label: removeWords(list.length), title: removeWords(list.length) + "?",
  text: REMOVE_WARNING, list } : null; };
// The Floor: the list's own groups by repository, each with its rows in six columns by phase. A row whose phase is not known stands in the first one, and says so.
export const columnOf = (row) => row.t.phase?.at ?? 0;
export const floorOf = (groups) => groups.map((g) => ({ ...g, columns: PHASES.map((_, i) => g.rows.filter((r) => columnOf(r) === i)) }));
// Why Start work is off, or null. home.up: some place, a terminal or Forge, can open an agent. An engine that does not answer turns nothing off: a start in a terminal needs none.
export const NOWHERE = "No agent can open on this machine now: no terminal program answers and Forge can’t reach agents.";
export const startOff = (home) => (!home ? "Home has not loaded yet" : !home.repos.length ? "No repo to start work in" : home.up ? null : NOWHERE);

// --- Start work: what the person has chosen in the dialog (a pick), and what follows from it. main.js keeps the pick, the dialog draws startSays, and the walk of states.test.js (table 4) calls these and no others. ---
// pick: { repo, first, text, pics, also, issue, q, filled, place, mode, kind, model }. first: the text box's first state, which only an opened dialog gives: Preact must never write over typing. q: the words that search the issues. swaps: how often another repository's own text took the place of this one's: the text box and its tick box are then new ones, because a field that was used keeps its own state over a new default.
// pics: its pictures, each { key, name, url, state: "up" (on its way to the server) | "ok" | "bad", id (the server's, when it is ok), why (when it is bad) }. An end of an upload makes a new list, so two lists are compared by their keys.
// filled: the repository whose own choices place, mode, kind and model are. model: a model's name, or "" for the agent's own default. data: GET /api/start's.
const modelName = (m) => m.value.split(":")[0];
// Whose typed text a dialog has. at: the repository that is picked in it. Work on an issue or a draft has its own; every other text is its repository's ("": none is picked yet).
export const startKey = ({ repo = null, draft, issue }, at = repo) => (draft || (issue && at === repo) ? JSON.stringify([repo, draft, issue]) : at ?? "");
export const withPicture = (pick, key, patch) => ({ ...pick, pics: pick.pics.map((p) => (p.key === key ? { ...p, ...patch } : p)) });
// The typed texts and their pictures, kept while the page is open: closing the dialog loses nothing, and only a start that ran with that same text and those same pictures ends it. title and brief in an address are a start that was refused with no app.
export function startDrafts() {
  const kept = new Map(), has = (p) => !!(p?.text || p?.pics.length), keys = (p) => p.pics.map((x) => x.key).join();
  let last = null; // the repository whose text was kept last: the dialog that names none opens with it, unless nothing is left there and a text or a picture waits that was put in with no repository picked: that one has no other way back
  return {
    any: () => [...kept.values()].some(has),
    open(params) { // the issue of the address was tapped now, so it is the picked one, whatever was picked there before
      const repo = params.repo ?? (has(kept.get("")) && !has(kept.get(last)) && !kept.get(last)?.issue ? null : last), was = kept.get(startKey(params, repo)), text = was ? was.text : [params.title, params.brief].filter(Boolean).join("\n");
      return { repo, first: text, text, pics: was?.pics ?? [], also: was ? was.also : !!params.also, issue: Number(params.issue) || was?.issue || null, q: "", filled: null, place: null, mode: null, kind: null, model: "", swaps: 0 };
    },
    // was: the pick before this choice. For another repository the text and the pictures go along, unless that one has a text or a picture of its own: then its own come, and these stay where they were put in.
    keep(params, pick, was = pick) {
      const key = startKey(params, pick.repo), from = startKey(params, was.repo), own = key === from ? null : kept.get(key);
      if (has(own)) { kept.set(from, was); pick = { ...pick, first: own.text, text: own.text, pics: own.pics, also: own.also, issue: own.issue, swaps: (pick.swaps ?? 0) + 1 }; } else if (key !== from) kept.delete(from);
      kept.set(key, pick);
      if (key === (pick.repo ?? "")) last = pick.repo;
      return pick;
    },
    // An upload ended. The dialog can be closed by then, or be at another repository: so each kept pick that has the picture gets it.
    uploaded(key, patch) { for (const [k, pick] of kept) if (pick.pics.some((p) => p.key === key)) kept.set(k, withPicture(pick, key, patch)); },
    // The picked repository is not there any more: none is picked, and what was typed and its pictures stay on the screen.
    gone(params, pick) { return this.keep(params, { ...pick, repo: null, issue: null, q: "" }, pick); },
    ran(params, pick) {
      const key = startKey(params, pick.repo), now = kept.get(key);
      if (now?.text !== pick.text || keys(now) !== keys(pick)) return; // typed since, or a picture came or went
      kept.delete(key);
      if (last === pick.repo) last = null;
    },
  };
}
// What the person chose last in each repository: saved is localStorage's text (null: nothing, or storage is refused).
const LAST = ["place", "mode", "kind", "model"];
const lasts = (saved) => { try { return JSON.parse(saved) ?? {}; } catch { return {}; } };
// The first answer for a repository fills choices from remembered picks, then its defaults. Full access keeps an unavailable wanted agent until another is picked; Sandboxed keeps its own fallback. A later answer never moves a choice.
// The place is never swapped: when the wanted one (the last, else the server's) is off, none is picked, because another place can have more reach (tools and logins) than the person asked for. The agent is then the wanted place's.
export function startFill(data, pick, saved = null) {
  const root = data.repo?.root ?? null;
  if (!root || pick.filled === root) return pick;
  const last = lasts(saved)[root] ?? {}, find = (list, key) => list.find((x) => x.key === key), wanted = find(data.places, last.place ?? data.place), place = wanted && !wanted.off ? wanted.key : null, kinds = wanted?.kinds ?? [];
  const kind = wanted?.key === "sandboxed" ? [find(kinds, last.kind), kinds.find((k) => k.on), kinds[0]].find((k) => k && (!place || !k.off))?.key ?? null : last.kind ?? data.defaultHarness ?? kinds.find((k) => k.on)?.key ?? kinds[0]?.key ?? null;
  const model = kind === (last.modelKind ?? last.kind) && kinds.find((k) => k.key === kind)?.models.some((m) => modelName(m) === last.model) ? last.model : "";
  return { ...pick, repo: root, filled: root, place, kind, model, mode: data.modes.some(([k]) => k === last.mode) ? last.mode : data.mode };
}
// One choice, typed text and the search words among them: the next pick, what stands beside the button or a field (a refusal goes, it was about the old choice; a lost answer stays), and what is remembered.
// The place, the agent and the like are a repository's own: before its data is here there is none to choose from, and a tap must not save another repository's choices as its last ones.
export function startChoose({ pick, said = null, saved = null, data = null }, name, value) {
  if (LAST.includes(name) && (!pick.repo || pick.filled !== pick.repo)) return { pick, said, saved };
  const crossing = name === "place" && (pick.place === "sandboxed") !== (value === "sandboxed"), last = lasts(saved)[pick.repo] ?? {};
  const kinds = data?.repo?.root === pick.repo ? data.places?.find((p) => p.key === value)?.kinds : null;
  const implicit = crossing && kinds && !last.kind ? (value === "sandboxed" ? kinds.find((k) => k.on)?.key ?? null : data.defaultHarness ?? kinds.find((k) => k.on)?.key ?? null) : pick.kind;
  const next = { ...pick, ...(implicit !== pick.kind ? { kind: implicit, model: "" } : {}), [name]: name === "issue" && pick.issue === value ? null : value, ...(name === "repo" && value !== pick.repo ? { issue: null, q: "" } : {}), ...(name === "kind" && value !== pick.kind ? { model: "" } : {}) };
  return { pick: next, said: said?.lost ? said : null, saved: LAST.includes(name) ? JSON.stringify({ ...lasts(saved), [next.repo]: { ...lasts(saved)[next.repo], ...(name === "kind" ? { kind: next.kind, model: next.model, modelKind: next.kind } : name === "model" ? { model: next.model, modelKind: next.kind } : { [name]: value }) } }) : saved }; // only what the person chose: a default is the server's, and can be another one next time. A model is its agent's
}
// What the dialog says: the choice of each question as the server's own entry, the issues to draw (none: no one matches the words), and the button. need: what is missing before it can start, or null. A choice that is off now counts as missing, and is not made for the person.
// issue: the picked one, always among the issues to draw, also while the list is not read, so what is sent is what is shown. closed: a list that was read does not have it. Only the person's tap lets it go.
const NEED = { load: "Start", repo: "Pick a repo first", what: "Say what to do first", place: "Pick where it works", kind: "Pick another agent", model: "Pick another model", up: "A picture is still uploading", bad: "Remove the picture that failed" }, SHOWN = 50;
export function startSays(data, pick) {
  const own = !!data?.repo && data.repo.root === pick.repo && pick.filled === pick.repo, find = (list, key) => list.find((x) => x.key === key) ?? null;
  const at = data?.places ? find(data.places, pick.place) : null, place = at?.off ? null : at, kinds = (at ?? data?.places?.[0])?.kinds ?? [], kind = find(kinds, pick.kind);
  const plain = !!data?.draft && place?.key === "sandboxed", model = plain ? null : kind?.models.find((m) => modelName(m) === pick.model) ?? null; // plain: that run takes no model
  const all = own ? data.issues ?? [] : [], issue = pick.issue === null || data?.draft ? null : all.find((i) => i.number === pick.issue) ?? { number: pick.issue, title: "", meta: "", closed: own && !!data.issues };
  const hits = all.filter((i) => matches((i.number + " " + i.title).toLowerCase(), pick.q)), shown = hits.slice(0, SHOWN);
  const pics = data?.draft ? [] : pick.pics, waits = ["up", "bad"].find((state) => pics.some((p) => p.state === state)) ?? null; // a draft's start sends no picture
  const need = !data || (pick.repo && !own) ? "load" : !own ? "repo" : issue?.closed ? "issue" : !data.draft && !issue && !pick.text.trim() ? "what" : !place ? "place" : !kind || kind.off ? "kind" : pick.model && !model && !plain ? "model" : waits;
  return { need, label: need === "issue" ? `Pick an open issue, or remove #${issue.number}` : NEED[need] ?? "Start", place, kinds, kind, model, plain, issue, issues: issue && !shown.includes(issue) ? [issue, ...shown] : shown, none: all.length > 0 && !hits.length };
}
// The fields of POST /start, or null while something is missing. The first line of the text is the title (it names the branch), the rest the brief; with an issue the whole text goes along with it. image: the pictures' ids in the order they are drawn, a list (pairsOf).
export function startBody(data, pick) {
  const { need, place, kind, model, issue } = startSays(data, pick);
  if (need) return null;
  const text = pick.text.trim(), [title, ...rest] = text.split("\n");
  return { repo: pick.repo, ...(data.draft ? { draft: data.draft.slug } : issue ? { from: "issue", issue: issue.number, ...(text ? { brief: text } : {}) } : { from: "scratch", title: title.trim(), brief: rest.join("\n").trim(), ...(pick.also ? { also: "on" } : {}) }),
    ...(place.key === "sandboxed" ? { way: "sandboxed" } : { way: "full-access", how: place.key }), mode: pick.mode, agent: kind.key, ...(model ? { custom: "1", ["model." + kind.key]: model.value } : {}),
    ...(!data.draft && pick.pics.length ? { image: pick.pics.map((p) => p.id) } : {}) };
}
// Fields as the pairs that URLSearchParams takes: a list is one pair for each value, because URLSearchParams would join it with commas.
export const pairsOf = (fields) => Object.entries(fields).flatMap(([k, v]) => [v].flat().map((x) => [k, x]));
// What a refused or lost start says. field: the question it is about, whose row says it; null: beside the button.
export const startSaid = ({ lost = false, field = null, toast: { title, text } }) => ({ text: lost ? title + " " + text : text || title, bad: true, lost, field });

// The height of the page's foot that a phone's keyboard hides. high: innerHeight, which the keyboard does not change. v: window.visualViewport; a page that is zoomed in shows less of it too, and has no keyboard to clear.
export const covered = (high, v) => (v.scale > 1 ? 0 : Math.max(0, high - v.height - v.offsetTop));

// --- An open track: beside the list (the peek) or alone (the page). main.js, the components and the walk of states.test.js (table 5) use these functions and no others. ---
// Two addresses show one: /track, and a list's own address with `peek` (the track's worktree; empty: the selected row has none) and `tab`. The width decides only how the second is drawn, so a resize loses nothing.
export const PEEK_MIN = 1100; // px of window: the narrow rail, the list's least width and the peek
export const WIDTHS = [...new Set([PEEK_MIN, FLOOR + 56, RAIL_PEEK, RAIL_FLOOR])].sort((a, b) => a - b); // the widths of a window at which another thing is drawn (frameOf, drawnOf, railOf)
export const widthAt = (fits) => WIDTHS.findLast(fits) ?? 0; // the highest of them that fits. fits(px): the window is at least so wide
// The list that an address stands for (under: the one under a dialog or a track) and what of it is drawn in this window. main.js asks it at each draw, so a resize changes no address and no choice.
export const shownAt = (route, under, fits) => { const at = placeOf(isList(route.page) ? route : listRoute(under)), width = widthAt(fits); return { at, width, ...drawnOf(at, width) }; };
export const openOf = ({ page, params }) => (page === "track" ? { repo: params.repo, path: params.path, tab: params.tab, edit: params.edit } : isList(page) && params.peek !== undefined ? { repo: params.repo, path: params.peek || null, tab: params.tab, edit: params.edit } : null);
export const frameOf = (route, width) => (!openOf(route) ? "list" : route.page === "track" || width < PEEK_MIN ? "page" : "peek");
// The steps. The tab stays from track to track; an open editor does not.
export const toPeek = ({ page, params }, path) => ({ page, params: { ...params, peek: path ?? "", edit: undefined } });
export const toTab = ({ page, params }, tab, edit) => ({ page, params: { ...params, tab, edit } });
// True when the step from a to b only opens or closes the editor of the same tab. That is no new place: it takes the place of a in the history, so one Back leaves the tab, whatever was typed.
export const onlyEdit = (a, b) => { const bare = ({ page, params }) => hrefOf({ page, params: { ...params, edit: null } }); return a.params.edit !== b.params.edit && bare(a) === bare(b); };
export const toFull = (route, own) => { const { repo, path, tab, edit } = openOf(route); return { page: "track", params: { repo: own ?? repo, path, tab, edit } }; }; // own: the track's repository; a list's is only its filter
export const toClosed = (route, under = "/") => { const { page, params: { peek, tab, edit, ...params } } = isList(route.page) ? route : listRoute(under); return { page, params }; };
export const rowAt = (home, path) => (path && home?.lanes.flatMap((l) => l.rows).find((r) => r.href && routeOf(r.href).params.path === path)) || null; // the track's row of Home
export const toggled = (route, path) => (openOf(route) ? toClosed(route) : path ? toPeek(route, path) : null); // Space on the selected row; path: its track's, or null
// The selected row: with a track open the row of that track, so Enter never acts on another one than the person looks at. rows: { key, path }. saved: the last one that the person selected.
export const selectedOf = (rows, route, saved) => { const { path } = openOf(route) ?? {}; return path ? rows.find((r) => r.path === path)?.key ?? "" : saved; }; // "": the open track has no row here, so no row is selected and Enter does nothing
// What stands where the track is drawn: the track itself or one screen that says why not, so it is never blank and never another track. data: GET /api/track's last answer for this track. gone: the server said that it is not there. failed: the last read got no answer.
export function trackScreen({ path, data = null, gone = false, failed = false }) {
  if (!path) return { kind: "none", title: "Nothing to show here.", text: "This row has no track page on this machine. What you can do with it is in the row." };
  if (gone) return { kind: "gone", title: "This track is gone.", text: "It was paused, merged or removed." };
  if (data) return { kind: "track" };
  return failed ? { kind: "failed", title: "Could not load the track.", text: "Web Home did not answer." } : { kind: "loading", title: "Loading" };
}
// Which chat is mounted, as its name, or null. It mounts when its tab is first shown, not before: each mounted chat holds a stream open, and a browser gives one address 6. It then stays while the same track is open, hidden on the other tabs. was: the one that is mounted now.
export const chatShown = (was, d) => { const key = d?.chat?.id ? d.place.track + "|" + d.chat.id : null; return key && (d.pane.kind === "chat" || was === key) ? key : null; };
// The address of the page's own stream, or null before its data came. There is one, also with a track open: the server's digest of a track holds Home's too.
// loading: the open track's data is on its way. Then the page keeps the stream it has (was): j and k pass many tracks, and each stream costs the server a read.
export const streamOf = ({ home = null, track = null, assistant = false, loading = false, was = null }) => {
  if (assistant) return "/events?at=assistant";
  if (loading) return was;
  if (track) { const { repo, track: path, tab } = track.place; return "/events?" + new URLSearchParams({ repo, path, tab, at: "track" }); }
  return home && "/events?" + (home.here ? "repo=" + encodeURIComponent(home.here.root) + "&" : "") + "at=home";
};

// The six phases of a track, as its header names them, and its status in words: the list's own group, and what is asked of the person.
export const PHASES = ["Design", "Plan", "Build", "Review", "Merge", "Live"];
export const stepLabel = (step) => step.post === "/next" && step.label === "Review" ? "Start review" : step.label;
export const pendingMerge = (row) => row.t.pr?.checks === "running" && !!row.ask?.requests?.some((q) => q.questions.some((x) => x.choices.some((c) => c.merge)));
export const statusWords = (row) => {
  const { group, sub } = row.t.status;
  if (sub === "agent-idle") return ["Agent idle", null];
  if ((group === "wrap" && row.t.line?.startsWith("Waiting for checks")) || (sub === "merge" || group === "wrap") && pendingMerge(row)) return ["Waiting for checks", null];
  const [, label] = GROUPS.find(([k]) => k === groupKey(row)); return group === "needs" ? ["Needs you", label === "Other" ? null : label] : [group === "done" ? "Done" : label, null]; };
// The 24 pieces of an activity as texts: the time, then what happened in it. a: { step, end (seconds), tools, failed, waiting, commits }.
export const bucketsOf = (a) => a.tools.map((n, i) => { const at = (k) => new Date((a.end - (24 - k) * a.step) * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }), some = (k, one) => (k ? `${k} ${one}${k === 1 ? "" : "s"}` : null), waited = Math.round(a.waiting[i] / 60);
  return at(i) + " to " + at(i + 1) + ": " + ([some(n, "tool"), a.failed[i] ? a.failed[i] + " failed" : null, some(a.commits[i], "commit"), waited ? `waited ${waited} min for you` : null].filter(Boolean).join(", ") || "quiet"); });

// What the open tab of a track says when it has nothing to show, or null when it has something. The one place that decides it, so a tab is never blank. d: GET /api/track's data.
// Gives { key, title, text, act, step }: act is { label, tab } or { label, href }; step: the row's own step fills the tab, so its button stands there too.
export function tabEmpty({ tabs, t, pane, rail }) {
  const tab = tabs.find((x) => x.on), has = (key) => !tabs.find((x) => x.key === key).empty;
  if (!tab.empty || pane.edit) return null;
  const at = t.phase?.at ?? 0, boxed = t.runs.where === "sandbox", busy = ["work", "wrap", "needs"].includes(t.status.group), over = { label: "See the overview", tab: "overview" };
  const look = has("chat") ? { label: "Open the chat", tab: "chat" } : boxed && tab.key !== "chat" ? { label: "See its steps", tab: "chat" } : over, plan = has("plan") ? { label: "Read the plan", tab: "plan" } : look;
  const writes = busy ? "The agent is" : "No agent is", small = "This work went straight to the build.";
  const says = {
    chat: boxed ? ["No chat yet.", "The assistant opens when this run has a track.", over] : ["No chat.", "No agent on this track can chat now.", over],
    plan: ["No plan.", at === 0 ? "The design comes first." : at === 1 ? writes + " writing it now." : small, at === 0 && has("design") ? { label: "Read the design", tab: "design" } : look],
    design: ["No design.", at === 0 ? (busy ? "The agent is still working on it." : writes + " writing it now.") : has("plan") ? "This work was small enough to start with a plan." : small, plan],
    pr: ["No pull request.", "The agent opens a draft when it starts to build.", plan],
    terminal: ["No terminal.", pane.why, look],
  };
  const [title, text, act] = says[tab.key];
  return { key: tab.key, title, text, act, step: !!pane.step };
}

// The heading of the page and the title of its tab. n: how many tracks need the person, when known.
export const headOf = (at, home) => { const repo = filterOf(at, home); return { view: VIEWS.find(([v]) => v === at.view)[1], repo: repo && nameOf(repo, home) }; };
export const titleOf = (at, home, n = 0) => { const { view, repo } = headOf(at, home); return (n ? `(${n}) ` : "") + view + (repo ? " · " + repo : ""); };

// The word of the button that goes to an agent: the page's copy of the one in model.js, which a browser cannot import (app.test.js holds them equal).
export const OPEN_AGENT = "Open agent";
export const NOT_IN_HERDR = "The agent's terminal opens only inside Herdr, and this agent has no live chat.";
// The buttons of a row as this browser can run them. herdr: Home is shown inside Herdr (main.js). Elsewhere nobody sees a Herdr terminal open, so Open agent leads to the track's chat.
// raise: the agent's program comes to the front on the Mac (server.js), so with no chat the button stays as it is.
export const actsHere = (acts, herdr) => (herdr ? acts : acts.map((a) => (a.label !== OPEN_AGENT || a.href || (a.raise && !a.chat) ? a : a.chat ? { label: a.label, cls: "btn", href: a.chat } : { label: a.label, off: NOT_IN_HERDR })));

// What the foot of an open track holds, or null for no foot. acts: rail.acts. ask: rail.ask. chat: the track has one. edit: a document is edited. talks: the chat is on screen, with its own box.
// A question is answered in the card, so its box is not here too. A link of Open agent leads to the chat, as Message the agent does: one of them is enough.
export function footOf({ acts, ask, chat, edit, talks }) {
  if (edit || talks) return null;
  const open = acts.find((a) => a.label === OPEN_AGENT) ?? null, inCard = !!ask && !!(ask.requests || ask.approve || ask.reply?.questions.length);
  const reply = ask && !inCard && (ask.reply || !chat) ? ask : null, message = !reply && !!chat, stop = acts.find((a) => a.post === "/stop") ?? null, foot = { reply, message, open: message && open?.href ? null : open, stop };
  return reply || message || foot.open || stop ? foot : null;
}

// The one button of a row, and whether the rest stands behind the row's open part, which draws today's Ask and Acts.
// kind: "post" ({ action, fields, name?, value? }), "link" ({ href, keep?: drawn in the open row too, which has no such link }), "open" (opens the row: a question or a command must be read first) or "off" ({ why }). button null: none. more: the open part has something the button does not do.
export function buttonOf(row, repo = "") {
  if (row.machine) return { button: { kind: "link", label: "Open ↗", title: "Open on " + row.machine, href: row.href, out: true }, more: false }; // its own Home has the buttons
  const { requests, approve, reply, noReply } = row.ask ?? {}, step = row.acts.find((a) => !a.done && !a.nokey && !["/archive", "/retry"].includes(a.post)), rest = row.acts.filter((a) => !a.done && a !== step);
  const said = !!row.card?.parts || row.deliveries.length > 0, mine = needsMe(row), open = (label) => ({ button: { kind: "open", label }, more: false });
  if (requests) {
    // Only a merge acts at once, and only Release now is a link: every other answer (a send-back's text, a design, a Roll back) is read in the open row first.
    const [q] = requests, choices = requests.length === 1 ? q.questions[0]?.choices ?? [] : [], c = choices.find((x) => x.rec && x.merge && !x.disabled), release = choices.find((x) => x.href && x.label === "Release now");
    if (release) return { button: { kind: "link", label: release.label, href: release.href }, more: true };
    if (c && !pendingMerge(row)) return { button: { kind: "post", label: "Merge", action: "/answer", fields: { id: q.id, repo }, name: "pick", value: c.label }, more: true };
    return open(requests.every((x) => x.permission) ? "Allow…" : "Answer…");
  }
  if (approve) return open("Allow…");
  if (reply?.questions.length) return open("Answer…");
  if (row.t.status.sub === "review" && row.href) return { button: { kind: "link", label: "Review PR", href: hrefOf({ page: "track", params: { ...routeOf(row.href).params, tab: "pr" } }), keep: true }, more: true };
  if (reply && mine) return open(row.t.status.sub === "agent-idle" ? "Reply or end" : "Reply…");
  const more = rest.length > 0 || said || !!reply || !!noReply || !!step?.pick;
  if (step?.off) return { button: { kind: "off", label: stepLabel(step), why: step.off }, more: true }; // the open part says why
  if (step) return { button: step.href ? { kind: "link", label: stepLabel(step), href: step.href } : { kind: "post", label: stepLabel(step), action: step.focus ? "/focus" : step.post, fields: { repo, ...(step.focus ?? step.fields) } }, more };
  if (noReply && mine) return { button: { kind: "off", label: "Reply", why: noReply.why }, more: true };
  return mine && more ? open("Details…") : { button: null, more };
}

// A row's small texts.
const SHORT = { Designing: "Design", Planning: "Plan", Building: "Build", Debugging: "Debug", Reviewing: "Review", Merging: "Merge" };
export const phaseWord = (phase) => (phase ? SHORT[phase.word] ?? phase.word : "");
const WHERE = { terminal: "Terminal", forge: "Forge", sandbox: "Sandbox" };
export const whereOf = ({ runs }) => ({ place: WHERE[runs?.where] ?? "", model: runs?.model ?? "" });
export const ago = (ms, now = Date.now()) => { if (!ms) return ""; const m = Math.max(0, Math.floor((now - ms) / 60000)); return m < 1 ? "now" : m < 60 ? m + "m" : m < 1440 ? Math.floor(m / 60) + "h" : Math.floor(m / 1440) + "d"; };
// The activity strip as SVG path data. a: `t.activity` or null; bars: how many bars one bucket gets. A bar is 2 wide and 1 apart, the strip 20 high: marks in the top 5, bars in the lower 14. Yellow: the run waited for the person most of the bucket. now: the work bars of the newest bucket, which grow in when they change (motion.js).
export function traceOf(a, bars = 1) {
  const n = 24, w = 3 * bars, p = { base: "", quiet: "", work: "", now: "", wait: "", commit: "", failed: "" }, top = a ? Math.max(4, ...a.tools) : 1;
  const seen = a ? a.tools.findIndex((v, i) => v || a.waiting[i] || a.commits[i]) : -1; // before the first sign of life there is only the line
  for (let i = 0; i < n; i++) {
    const x = i * w, wait = !!a && a.waiting[i] >= a.step / 2, h = !a || seen < 0 || i < seen ? 1 : a.tools[i] ? Math.max(4, Math.round(14 * Math.sqrt(a.tools[i] / top))) : 3;
    if (wait) { let j = i + 1; while (a.waiting[j] >= a.step / 2) j++; if (!(a.waiting[i - 1] >= a.step / 2)) p.wait += `M${x} 15h${(j - i) * w - 1}v5H${x}z`; } // one block for a wait of any length
    else for (let b = 0; b < bars; b++) p[h === 1 ? "base" : !a.tools[i] ? "quiet" : i === n - 1 ? "now" : "work"] += `M${x + 3 * b} ${20 - h}h2v${h}h-2z`;
    const c = Math.min(Math.max(x + w / 2, 3), n * w - 3);
    if (a?.failed[i]) p.failed += `M${c - 2} .5l4 4M${c + 2} .5l-4 4`;
    if (a?.commits[i]) p.commit += `M${a.failed[i] ? (c < n * w - 6 ? c + 3 : c - 5) : c - 1} 0h2v5h-2z`; // beside the cross of the same bucket
  }
  return { width: n * w, paths: Object.entries(p).filter(([, d]) => d) };
}
