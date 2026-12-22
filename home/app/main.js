// The app in the browser: it draws Home from GET /api/home and a track from GET /api/track, and sends every form as a POST that answers JSON. The server keeps every rule; logic.js holds the app's own.
import { html, render, useState, useEffect } from "../vendor/htm-preact.mjs";
import { routeOf, hrefOf, homeAsk, homeKey, busy, afterPost, confirmWaits, docTooBig, afterSave, docKeep, matches, leftPlace, startLabel, dropped, elsewhere, unanswered, UNREACHED } from "./logic.js";
import { Home, Toasts, Confirm, Backlog, Start, Track } from "./views.js";
import { tapsOf } from "./taps.js";

const root = document.getElementById("app");
const CUR = "forge.cur", TOASTS = "forge.toasts"; // TOASTS is sessionStorage: a sticky toast survives a load until it is closed
const JSON_HEAD = { accept: "application/json" };
const read = (key) => { try { return sessionStorage.getItem(key); } catch { return null; } };
const store = (key, value) => { try { sessionStorage.setItem(key, value); } catch { /* storage refused: it lasts until the next load */ } };
const storedToasts = () => { try { return JSON.parse(read(TOASTS)).filter((t) => typeof t?.title === "string"); } catch { return []; } };
const here = () => routeOf(location.pathname + location.search);

// Which Start form an address is: the same one keeps every field (a search changes only its issue list), another one is drawn new.
const formOf = ({ params: { repo, draft, issue } }) => JSON.stringify([repo, draft, issue]);
// home: the last data drawn. homeTitle: Home's own title. track: the open track's data (null: loading). pending: newer data of the page on screen (Home or the track), held while a person types. backlog, start: that dialog's data (null: loading); dlgFailed: its last fetch, or the track's, failed.
// unsent: { form, params }: a Start the server refused after the person had left it; the same form opens with it once.
// said: the line beside the Start button. The listeners read state; draw is App's setter.
let state = { route: here(), home: null, homeTitle: "Home", track: null, pending: null, backlog: null, start: null, dlgFailed: false, said: null, unsent: null, confirm: null, toasts: storedToasts() }, draw = () => {};
const unsentOf = (route) => (state.unsent?.form === formOf(route) ? state.unsent.params : {});
// The tab's title is the title of the page on screen.
const titleOf = ({ route, homeTitle, track, backlog, start }) => {
  if (route.page === "track") return track?.title ?? "Track";
  const name = { backlog: backlog?.here.name, start: start?.repo?.name }[route.page];
  return route.page === "home" ? homeTitle : { backlog: "Backlog", start: "Start work" }[route.page] + (name ? " · " + name : "");
};
const update = (patch) => {
  state = { ...state, ...patch };
  document.title = titleOf(state);
  if (patch.toasts) store(TOASTS, JSON.stringify(state.toasts.filter((t) => t.sticky)));
  draw(state);
};

const closeToast = (toast) => update({ toasts: state.toasts.filter((t) => t !== toast) });
const say = (t) => {
  const toast = { text: "", ...t, key: t.title + (t.text ?? "") }, same = state.toasts.find((x) => x.key === toast.key);
  if (same) return () => closeToast(same);
  update({ toasts: [...state.toasts, toast] });
  if (!toast.sticky) setTimeout(() => closeToast(toast), 6000);
  return () => closeToast(toast); // what the chat calls when the toast is no longer true
};

const onTrack = () => state.route.page === "track";

// A field of an answered request -> the text left in it, which holds no new data back; the person who goes back into the field takes it up again (focusin).
const left = new WeakMap();
// menus: which open menus count. New data waits for a Reply and an agent menu; for the keys, any open menu has the keyboard.
// A field inside a dialog holds Home's data back no more: Home is inert behind it. On a Track page only the rail's fields count: new data never draws the chat box or the editor again.
const isBusy = (menus) => busy({
  fields: [...root.querySelectorAll(onTrack() ? "aside.rail :is(input, textarea)" : "input, textarea")].filter((f) => !f.closest(".dlg")).map((f) => ({ type: f.type, value: f.value, hidden: f.hasAttribute("hidden"), focused: f === document.activeElement, left: left.get(f) })),
  openMenus: root.querySelectorAll(menus).length,
});

// Every fetch takes the next number, and an answer older than the one applied last is dropped. auto: nobody asked for it, so the server keeps its one-time message.
let asked = 0, applied = 0, failed = false, first; // first: the repository the server shows for an address that names none
const repoNow = () => state.route.params.repo ?? first;
const isElsewhere = (route) => elsewhere(route, state.route, first);
const placeNow = () => ({ page: state.route.page, repo: repoNow(), path: state.route.params.path });
const load = (auto = false) => (onTrack() ? loadTrack(auto) : loadHome(auto));
const loadHome = async (auto) => {
  const n = ++asked, { route: at } = state, { repo, gone, auto: addr } = at.params, q = new URLSearchParams(Object.entries(homeAsk(state.route.params, auto)).filter(([, v]) => v !== undefined));
  let home;
  try {
    const r = await fetch("/api/home?" + q, { headers: JSON_HEAD });
    if (r.status !== 200) throw new Error(r.status);
    home = await r.json();
  } catch {
    if (n > applied && !isElsewhere(at)) { failed = true; say({ tone: "stop", title: UNREACHED }); }
    return;
  }
  home.toasts.forEach(say); // also from an answer that is dropped: the server gives each message once
  if (n < applied || isElsewhere(at)) return;
  applied = n; failed = false;
  if (!repo) first = home.here?.root;
  const same = state.home && state.home.here?.root === home.here?.root;
  if (home.countKnown || !same) update({ homeTitle: home.title }); // also while a field holds the data back; an unknown count keeps the last title of the same repository
  const held = same && isBusy("details.reply[open], details.menu.pick[open]");
  update(held ? { pending: home, home: { ...state.home, codeChanged: home.codeChanged } } : { home, pending: null });
  if ((gone || addr) && !auto) { // its toast shows once, and the address asks no more
    const { gone: _, auto: __, ...params } = state.route.params, route = { ...state.route, params };
    history.replaceState(null, "", hrefOf(route));
    update({ route });
  }
};

// An answer for a tab the person has left is dropped too: each tap on a tab is a route of its own.
// The open editor holds text that is not its base: the track going away must not take it.
const draftKept = () => {
  const form = state.route.params.edit && root.querySelector("form.docedit");
  return !!form && form.querySelector("[name=text]").value !== form.querySelector("[name=base]").value;
};
let closeGone = null; // closes the toast that says typed text is still here: not true any more when the person leaves the track
const loadTrack = async (auto) => {
  const n = ++asked, { route } = state, { repo, path, tab, edit } = route.params;
  const q = new URLSearchParams(Object.entries({ repo, path, tab, edit, auto: auto ? "1" : undefined }).filter(([, v]) => v !== undefined));
  let r, data;
  try {
    r = await fetch("/api/track?" + q, { headers: JSON_HEAD });
    data = await r.json();
    if (r.status !== 200 && r.status !== 404) throw new Error(r.status);
  } catch {
    if (n > applied && state.route === route) { failed = true; update({ dlgFailed: true }); say({ tone: "stop", title: data?.error ?? UNREACHED }); }
    return;
  }
  data.toasts?.forEach(say); // also from an answer that is dropped: the server gives each message once
  if (n < applied || state.route !== route) return;
  applied = n; failed = false;
  if (r.status === 404 && (draftKept() || isBusy("details.reply[open], details.menu.pick[open]"))) return void (closeGone = say({ tone: "stop", title: "That track is gone", text: "Paused, merged or removed. Your text is still here; sending or saving it will be refused.", sticky: true })); // typed text, in the editor or the rail, is never taken away
  if (r.status === 404) { // the track is gone: Home says so
    const to = routeOf(data.location);
    history.replaceState(null, "", hrefOf(to));
    return show(to);
  }
  if (!repo) first = data.place.repo;
  data = docKeep(state.track, data, edit === "1"); // an open editor keeps its pane: the text and the base it began from stay together
  const held = state.track && isBusy("details.reply[open], details.menu.pick[open]"); // only the rail waits: its forms and their agent menus stay as they are
  update({ track: held ? { ...data, rail: state.track.rail, picks: state.track.picks } : data, pending: held ? data : null, dlgFailed: false });
};

// The open dialog's own fetch: an answer older than the last ask, or for a route the person has left, is dropped.
let askedD = 0;
// What the dialog's address names is not there (404: the repository, 410: only the draft): say so and go to Home.
const notThere = (status, data) => {
  say({ tone: "stop", title: data.error ?? "That failed." });
  const { repo } = state.route.params, to = { page: "home", params: status === 410 && repo !== undefined ? { repo } : {} };
  history.replaceState(null, "", hrefOf(to));
  show(to);
};
const loadBacklog = async () => {
  const n = ++askedD, { repo, by, q, label = [] } = state.route.params;
  const params = new URLSearchParams([["repo", repo], ["by", by], ["q", q], ...label.map((l) => ["label", l])].filter(([, v]) => v !== undefined));
  let r, data;
  try {
    r = await fetch("/api/backlog?" + params, { headers: JSON_HEAD });
    if (r.status !== 200 && r.status !== 404) throw new Error(r.status);
    data = await r.json();
  } catch {
    if (n === askedD) { update({ dlgFailed: true }); say({ tone: "stop", title: UNREACHED }); }
    return;
  }
  if (n !== askedD) return;
  if (r.status === 404) return notThere(404, data);
  update({ backlog: data, dlgFailed: false });
};

const startForm = () => root.querySelector("form.start"), picksNow = (form) => Object.fromEntries([...form.querySelectorAll("input[type=radio]:checked")].map((f) => [f.name, f.value]));
// The Start dialog's fetch. With its form on screen this is a search or a retry: the picks go along and come back as the defaults, so new data never moves a pick.
// after: what the line beside the button says already (a refusal); it stays, and a choice that is gone is added to it.
const loadStart = async (after = "") => {
  const n = ++askedD, form = startForm(), drawn = form && state.start;
  const { title: _, brief: __, ...picks } = unsentOf(state.route); // the text stays here: a long brief does not fit in an address
  const params = new URLSearchParams(Object.entries({ ...state.route.params, ...picks, ...(drawn ? { repo: drawn.repo.root, ...picksNow(form) } : {}) }));
  let r, data;
  try {
    r = await fetch("/api/start?" + params, { headers: JSON_HEAD });
    data = await r.json();
    if (![200, 404, 410].includes(r.status)) throw new Error(r.status);
  } catch {
    if (n === askedD) { update({ dlgFailed: true }); say({ tone: "stop", title: UNREACHED }); }
    return;
  }
  if (n !== askedD) return;
  if (r.status !== 200) return drawn ? update({ said: { text: after || data.error, bad: true }, dlgFailed: false }) : notThere(r.status, data); // a form on screen is never taken away with its text
  const on = drawn ? picksNow(form) : {}, picked = on.issue, row = state.start?.issues?.find((i) => String(i.number) === picked);
  if (row && data.issues && !data.issues.some((i) => i.number === row.number)) data.issues.unshift(row); // picked while the search ran
  const gone = drawn ? dropped(on, state.start, data) : "";
  update({ start: data, dlgFailed: false, ...(gone ? { said: { text: [after, gone].filter(Boolean).join(" "), bad: true } } : {}) });
};
// After each draw and each change: a group whose picked choice is gone falls back to its default, and the button names the picked issue.
const syncStart = () => {
  const form = startForm();
  if (!form) return;
  for (const seg of form.querySelectorAll(".seg")) {
    const radios = [...seg.querySelectorAll("input")];
    if (!radios.some((f) => f.checked)) (radios.find((f) => f.defaultChecked) ?? radios[0]).checked = true;
  }
  const on = picksNow(form);
  form.querySelector("button.primary").firstChild.data = startLabel(on.from === "issue" ? on.issue : null); // the text node is Preact's own: it stays
};

// Typing hides the rows that miss the words at once; after each draw the box's text applies again.
const filterBacklog = () => {
  const box = root.querySelector(".bsearch [name=q]"), list = root.querySelector("#bl");
  if (!box || !list) return;
  let left = 0;
  for (const row of list.querySelectorAll("[data-text]")) { row.hidden = !matches(row.dataset.text, box.value); if (!row.hidden) left++; }
  const invite = list.querySelector(".invite");
  if (invite) invite.hidden = left > 0;
};

let running = null, starting = null; // the confirm, and the Start form, whose POST is on its way: closing it would look like a cancel
const closeConfirm = () => { if (state.confirm !== running) update({ confirm: null }); };
const dialogOn = ({ confirm, route }) => !!confirm || route.page === "backlog" || route.page === "start";
// ✕, the shade and Escape: a confirm closes, else the Backlog or Start goes back to the Home route of its own repository address.
const closeDialog = () => {
  if (state.confirm) return closeConfirm();
  if (!dialogOn(state) || (starting && starting === startForm())) return;
  const { repo } = state.route.params, to = { page: "home", params: repo === undefined ? {} : { repo } };
  history.pushState(null, "", hrefOf(to));
  show(to);
};
// Escape and the shade are easy to hit by accident: they never throw away a typed title or brief. ✕ and Cancel do.
const dismiss = () => { if (state.confirm || ![...(startForm()?.querySelectorAll("[name=title], [name=brief]") ?? [])].some((f) => f.value)) closeDialog(); };
const show = (route) => {
  const prev = state.route, moved = isElsewhere(route), { page } = route;
  if (moved) { closeGone?.(); closeGone = null; }
  if (page === "backlog") {
    const repo = route.params.repo ?? first, drawn = state.backlog?.here.root;
    if (drawn && repo !== undefined && repo !== drawn) update({ backlog: null, dlgFailed: false }); // another repository's rows (and Start links) are never drawn: Loading, or the failure
  }
  const dialogStays = page === prev.page && (page !== "start" || formOf(route) === formOf(prev));
  if (dialogStays && (route.params.q ?? "") !== (prev.params.q ?? "")) { const box = root.querySelector(".dlg [name=q]"); if (box) box.value = route.params.q ?? ""; } // another search: the box says it; typing after this stays
  if (!dialogStays) { askedD++; update({ route, backlog: page === "backlog" ? state.backlog : null, start: null, dlgFailed: false, said: null, ...(prev.page === "start" && state.unsent?.form === formOf(prev) ? { unsent: null } : {}) }); } // the other dialog, or the other form, is closed: no answer for it is drawn
  if (moved) update({ route, confirm: null, pending: null, track: null, dlgFailed: false }); else { update({ route, ...(page === "track" ? { pending: null } : {}) }); closeConfirm(); } // a track's held data is the tab's it was read for: the load below brings this tab's, and the rail's
  if (moved || failed || page === "track") load(); // failed: the same repository again is a retry. track: another tab, or the same one again
  loadDialog();
};
const loadDialog = () => ({ backlog: loadBacklog, start: () => loadStart() })[state.route.page]?.();
const go = (route) => {
  const href = hrefOf(route);
  if (href !== hrefOf(state.route)) history.pushState(null, "", href);
  show(route);
};

// tap: the id of this tap, which the server's progress events name.
const send = async (action, body, tap) => {
  let status;
  try {
    const r = await fetch(action, { method: "POST", headers: JSON_HEAD, body: new URLSearchParams([...body, ["tap", tap]]) });
    status = r.status;
    if (status === 200 && r.headers.get("content-type")?.startsWith("application/json")) return await r.json();
  } catch { /* said below */ }
  return unanswered(status);
};

// The document editor's save: the form stays (its own text, its own base), so nothing here resets a field.
const saving = new WeakSet();
const saveDoc = async (e) => {
  e.preventDefault();
  const form = e.target;
  if (saving.has(form)) return;
  const text = form.querySelector("[name=text]"), base = form.querySelector("[name=base]"), button = form.querySelector("button.primary"), body = new URLSearchParams(new FormData(form)), before = text.value, at = placeNow();
  if (docTooBig(body.get("text"), body.get("base"))) return say({ tone: "stop", title: "Save needs attention", text: "The document and its original version must each be at most 1 MiB UTF-8.", sticky: true });
  saving.add(form); button.disabled = true;
  let result = null;
  try {
    const r = await fetch("/doc", { method: "POST", headers: JSON_HEAD, body });
    if (r.ok) result = await r.json();
  } catch { /* null: said below */ }
  saving.delete(form); button.disabled = false;
  const out = afterSave(result, before, text.value);
  say(out.toast);
  if (!form.isConnected || leftPlace(at, placeNow())) return; // the person left: only the toast
  if (out.base !== undefined) { base.defaultValue = out.base; text.defaultValue = out.base; } // the typed text stays; the saved text is what it is merged against next
  if (out.go) {
    if (state.track) update({ track: { ...state.track, pane: { ...state.track.pane, edit: null } } }); // nothing typed since: the form goes now, not when the track is read again
    const { edit: _, ...params } = state.route.params, route = { ...state.route, params };
    history.replaceState(null, "", hrefOf(route));
    show(route);
  }
};

const taps = tapsOf(root); // the pressed buttons whose POST is on its way
const fieldsOf = (el) => [...el.querySelectorAll("input:not([type=hidden]), textarea")];
const onSubmit = async (e) => {
  if (/^\/chat\/(?!end$)/.test(e.target.getAttribute("action"))) return; // chat.js posts the chat's forms; End session asks first, so it and its confirm are posted here
  if (e.target.matches(".docedit")) return saveDoc(e);
  if (e.target.matches(".bsearch")) { e.preventDefault(); return go(routeOf("/backlog?" + new URLSearchParams(new FormData(e.target)))); } // Enter in the search box: a new route
  if (e.target.id === "sf") { // Start's search: the same form, so the address changes in place and Back does not walk through searches
    e.preventDefault();
    const { q: _, ...params } = state.route.params, q = new FormData(e.target).get("q"), route = { page: "start", params: q ? { ...params, q } : params };
    history.replaceState(null, "", hrefOf(route));
    return show(route);
  }
  const form = e.target, start = form === startForm(), startOf = start && formOf(state.route), focused = document.activeElement, by = e.submitter, body = new URLSearchParams(new FormData(form)), action = form.getAttribute("action"); // getAttribute: a field named "action" would hide form.action
  e.preventDefault();
  if (by?.name) body.append(by.name, by.value);
  const at = placeNow(), from = at.repo, confirm = form.closest(".dlg") ? state.confirm : null, request = confirm ? confirm.request : form.closest(".rq");
  if (!body.has("repo") || action === "/refresh") body.set("repo", from ?? ""); // Refresh is for the address's repository, also when its data did not load
  const sent = fieldsOf(form).map((f) => [f, f.value, f.checked]), tap = crypto.randomUUID();
  taps.begin(tap, form, by); // the look of the tap, before anything is awaited; every button of the form is off
  if (confirm) running = confirm;
  if (start) { starting = form; form.inert = true; update({ said: { text: "Starting…" } }); } // inert: what is typed now would go with the form
  const result = await send(action, body, tap);
  taps.end(tap);
  if (confirm && running === confirm) running = null;
  if (start) { form.inert = false; if (starting === form) starting = null; }
  for (const d of form.querySelectorAll("details[open]")) d.open = false; // the agent menu it was picked from
  if (result.ok) {
    const kept = sent.filter(([f, value, checked]) => f.value !== value || f.checked !== checked).map(([f]) => f); // changed while the POST ran: the person's next text
    for (const [f] of sent) if (!kept.includes(f)) { if (["radio", "checkbox"].includes(f.type)) f.checked = f.defaultChecked; else f.value = f.defaultValue; }
    if (!kept.length) {
      if (form.contains(document.activeElement)) document.activeElement.blur();
      const reply = form.closest("details.reply");
      if (reply) reply.open = false;
    }
    if (request) for (const f of fieldsOf(request)) if (!kept.includes(f)) left.set(f, f.value);
  }
  const gone = (start && !form.isConnected) || leftPlace(at, placeNow()), waits = !gone && confirmWaits(result, state.confirm, confirm), away = gone || waits, next = afterPost(result, state.route, away, waits);
  if (start && away && !result.ok) update({ unsent: { form: startOf, params: Object.fromEntries(body) } });
  if (next.confirm) update({ confirm: { ...next.confirm, request } });
  else if (confirm && state.confirm === confirm) update({ confirm: null });
  if (start && !away && !result.ok) { // the form stays as it is and says why; its choices are read again, because the refusal can be about one that changed
    const { title, text } = result.toast;
    update({ said: { text: result.lost ? title + " " + text : text || title, bad: true } });
    if (document.activeElement === document.body) focused.focus();
    if (!result.lost) loadStart(state.said.text);
    return;
  }
  if (next.toast) say(next.toast);
  // The repository or the track on screen needs no new address, only new data.
  if (next.go && leftPlace(placeNow(), { page: next.go.page, repo: next.go.params.repo ?? repoNow(), path: next.go.params.path })) {
    const moves = isElsewhere(next.go); // then show loads the data
    go(next.go);
    if (!moves) load();
    return;
  }
  if (next.reload || (away && result.ok && repoNow() === from)) load(); // elsewhere on the same repository: Home's data is still new
};

const onClick = (e) => {
  if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  const a = e.target.closest("a");
  if (!a || a.target || a.origin !== location.origin) return;
  if (a.matches(".toast .x")) { e.preventDefault(); return closeToast(state.toasts.find((t) => t.key === a.closest(".toast").dataset.key)); }
  if (a.hasAttribute("data-close")) { e.preventDefault(); return a.matches(".shade") ? dismiss() : closeDialog(); }
  const route = routeOf(a.pathname + a.search);
  if (!route) return;
  e.preventDefault();
  const menu = a.closest("details.menu");
  if (menu) menu.open = false;
  go(route);
};

// Home's keys. The selection is the row's key in sessionStorage, so a load and new data keep it.
const rowEls = () => [...root.querySelectorAll("[data-row]")].filter((e) => !e.closest("details:not([open])")); // a row in the closed Done fold is not walked
const mark = (key, moved = false) => { // moved: the person moved the selection; only then is it stored and scrolled to, so data that drops the row for a moment does not forget it
  const els = rowEls(), el = els.find((e) => e.dataset.row === key) ?? (key === null ? els[0] : null);
  for (const e of root.querySelectorAll(".cur")) if (e !== el) e.classList.remove("cur");
  if (!el) return;
  el.classList.add("cur");
  if (!moved) return;
  store(CUR, el.dataset.row);
  el.scrollIntoView({ block: "nearest" });
};
const onKey = (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  if (dialogOn(state)) { if (e.key === "Escape") { e.preventDefault(); dismiss(); } return; }
  if (state.route.page !== "home") return;
  if (isBusy("details.reply[open], details.menu[open]")) return;
  if (e.key !== "Escape" && e.target.closest?.("a, button, summary, select, [contenteditable]")) return; // a control that has the focus keeps its own Enter and its own keys
  const cur = root.querySelector(".cur"), toast = state.toasts.at(-1);
  const r = homeKey(e.key, rowEls().map((x) => ({ key: x.dataset.row, lane: x.dataset.lane })), cur?.dataset.row ?? null, { held: e.repeat, toast: !!toast });
  if (!r) return;
  e.preventDefault();
  if (r.cur) mark(r.cur, true);
  if (r.act === "run") cur?.querySelector(".acts form:not([action='/archive']):not([action='/retry']) > button:not(.nokey), .acts > a.btn:not(.icon)")?.click();
  if (r.act === "open") cur?.querySelector(".acts a.icon[target=_blank]")?.click();
  if (r.act === "refresh") root.querySelector("form[action='/refresh'] button")?.click();
  if (r.act === "toast") closeToast(toast);
};

// The address of the stream of the page on screen, or null before its data has loaded once.
const streamOf = ({ route, home, track }) => {
  const { repo, track: path, tab } = track?.place ?? {}, root = home?.here?.root;
  if (route.page === "track") return track && "/events?" + new URLSearchParams({ repo, path, tab, at: "track" });
  return home && "/events?" + (root ? "repo=" + encodeURIComponent(root) + "&" : "") + "at=home";
};
let live = null;
// The server says "changed" on each stream once it has its first digest, also after a break: what changed before it is read then.
const follow = (url) => {
  live?.close();
  live = url && new EventSource(url);
  live?.addEventListener("changed", () => load(true));
  live?.addEventListener("progress", (e) => { // every page gets every tap's steps: taps.step knows this page's own
    const { tap, text } = JSON.parse(e.data), form = taps.step(tap, text);
    if (form && form === startForm()) update({ said: { text } });
  });
};

let chatOpen = null; // "<track>|<chat id>" of the chat whose tab was shown
function App() {
  const [{ route, home, track, pending, backlog, start, dlgFailed, said, confirm, toasts }, set] = useState(state);
  const stream = streamOf({ route, home, track });
  // The chat mounts when its tab is first shown for this track and chat, and stays until the person leaves the track.
  const chatKey = route.page === "track" && track?.chat ? track.place.track + "|" + track.chat.id : null;
  if (chatKey && track.pane.kind === "chat") chatOpen = chatKey; else if (chatOpen !== chatKey) chatOpen = null;
  useEffect(() => {
    draw = set;
    root.addEventListener("submit", onSubmit);
    root.addEventListener("click", onClick);
    root.addEventListener("focusin", (e) => left.delete(e.target));
    document.addEventListener("keydown", onKey);
    addEventListener("popstate", () => { const to = here(); if (to) show(to); else location.reload(); });
    root.addEventListener("input", (e) => { if (e.target.matches(".bsearch [name=q]")) filterBacklog(); });
    root.addEventListener("change", syncStart);
    setInterval(() => {
      if (failed || live?.readyState !== EventSource.OPEN) load(true);
      if (live?.readyState === EventSource.CLOSED) follow(streamOf(state)); // one bad answer closes it for good
    }, 60000);
    for (const t of state.toasts) if (!t.sticky) setTimeout(() => closeToast(t), 6000);
    load();
    loadDialog();
  }, []);
  useEffect(() => follow(stream), [stream]);
  useEffect(() => { for (const e of root.querySelectorAll(".twork, .tpane")) e.scrollTop = 0; }, [track?.place.tab]); // another tab starts at its top; one of the two scrolls (CSS)
  useEffect(() => { if (home) mark(read(CUR)); }); // each draw can bring, drop or repaint the row
  useEffect(() => { if (route.page === "backlog") filterBacklog(); if (route.page === "start") syncStart(); });
  useEffect(() => taps.draw()); // after syncStart, which writes the Start button's label: a draw can also repaint a pressed button, or draw its row anew
  const dialog = dialogOn({ confirm, route }), filled = !!(backlog || start);
  useEffect(() => { // behind a dialog nothing takes the focus or a tap; the dialog takes the focus when it opens
    root.querySelector("#page").inert = dialog;
    if (confirm) root.querySelector(".dlg .line [data-close]").focus();
    else if (dialog && !root.querySelector(".dlg").contains(document.activeElement)) root.querySelector(".dlg [data-close]").focus();
  }, [confirm, dialog, route.page, filled, dlgFailed]); // a link that was tapped in a dialog can go with its part
  // #page stays the same element when Home's first data replaces Loading: else Preact moves the dialog after it, and a field that is moved loses the focus.
  return html`<div id="page">${route.page === "track" ? html`<${Track} data=${track} repo=${route.params.repo} failed=${dlgFailed} retry=${hrefOf(route)} opened=${chatKey !== null && chatOpen === chatKey} onToast=${say} onChanged=${() => load(true)} />` : home ? html`<${Home} home=${home} />` : html`<header class="bar"><h1>Forge</h1></header><main data-home><p class="note">Loading…</p></main>`}</div>
    <${Toasts} list=${toasts} />${pending && !dialog ? html`<button type="button" id="newdata" class="pill" onClick=${() => update({ [onTrack() ? "track" : "home"]: state.pending, pending: null })}>New data</button>` : null}
    ${route.page === "backlog" ? html`<${Backlog} data=${backlog} failed=${dlgFailed} retry=${hrefOf(route)} />` : null}${route.page === "start" ? html`<${Start} data=${start} failed=${dlgFailed} retry=${hrefOf(route)} said=${said} form=${formOf(route)} params=${{ ...route.params, ...unsentOf(route) }} />` : null}${confirm ? html`<${Confirm} confirm=${confirm} back=${hrefOf(route)} />` : null}`;
}

if (state.route) { update({}); render(html`<${App} />`, root); } // update: the title
else location.replace("/");
