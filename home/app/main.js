// The app in the browser: it draws Home from GET /api/home and a track from GET /api/track, and sends every form as a POST that answers JSON. The server keeps every rule; logic.js holds the app's own.
import { html, render, useState, useEffect, useLayoutEffect } from "../vendor/htm-preact.mjs";
import { routeOf, hrefOf, homeAsk, homeKey, busy, answered, docTooBig, afterSave, docKeep, matches, leftPlace, covered, startKey, startDrafts, startFill, startChoose, startBody, startSaid, takeable, pairsOf, withPicture, elsewhere, unanswered, UNREACHED, isList, placeOf, listRoute, underOf, filterOf, talliesOf, themeOf, titleOf as listTitle, named, leftAs, shownAt, swapped, WIDTHS, widthAt, openOf, frameOf, toClosed, toPeek, toggled, SCROLLS, onlyEdit, selectedOf, rowAt, toTab, trackScreen, chatShown, streamOf, actsHere, screenOf, removeAsk, removeWords } from "./logic.js";
import { Assistant, Lists, Toasts, Confirm, Start, UpdateBox, Shortcuts } from "./views.js";
import { visibleLogHeight, drafts as chatDrafts, waitForChatPosts, pastedFrom, uploadPicture } from "./chat.js";
import { tapsOf, held, typedOf, fieldsOf, nameOf, sentOf } from "./taps.js";
import { look, play } from "./motion.js";
import { addArt } from "./icons.js";

const root = document.getElementById("app");
const CUR = "forge.cur", LIST = "forge.list", TOASTS = "forge.toasts"; // sessionStorage: the selected row, the address of the last list, and the sticky toasts, which survive a load until they are closed
const THEME = "forge.theme"; // localStorage: the theme the person picked. theme.js sets it before the first paint
const systemDark = matchMedia("(prefers-color-scheme:dark)");
const themeNow = () => { try { return themeOf(localStorage.getItem(THEME), systemDark.matches); } catch { return themeOf(null, systemDark.matches); } };
const setTheme = (theme) => { document.documentElement.dataset.theme = theme; try { localStorage.setItem(THEME, theme); } catch { /* storage refused: it lasts until the next load */ } update({}); };
const RAIL = "forge.rail"; // localStorage: "slim" when the person made the rail icons only
let railKept = null; // the choice of this page, only while storage is refused
const railNow = () => { if (railKept) return railKept; try { return localStorage.getItem(RAIL) === "slim" ? "slim" : "full"; } catch { return "full"; } }; // railKept first: a storage that is full can be read and not written
const setRail = (to) => { try { localStorage.setItem(RAIL, to); railKept = null; } catch { railKept = to; /* storage refused: it lasts until the next load */ } update({}); };
const SHAPE = "forge.view"; // localStorage: List or Floor, as the person chose it last
const shapeNow = () => { try { return localStorage.getItem(SHAPE); } catch { return null; } };
const LAST = "forge.start"; // localStorage: what the person chose last in each repository's Start work (startFill)
const lastStart = () => { try { return localStorage.getItem(LAST); } catch { return null; } };
const JSON_HEAD = { accept: "application/json" };
const read = (key) => { try { return sessionStorage.getItem(key); } catch { return null; } };
const store = (key, value) => { try { sessionStorage.setItem(key, value); } catch { /* storage refused: it lasts until the next load */ } };
const storedToasts = () => { try { return JSON.parse(read(TOASTS)).filter((t) => typeof t?.title === "string"); } catch { return []; } };
// The mockup that a link asked for, as the address's hash (#m-<folder>/<file>): scrolled to once, after the draw that has it (an effect of App).
// Read before the address is rewritten below.
const MOCK_HASH = "#m-";
let wantMock = location.hash.startsWith(MOCK_HASH) ? location.hash : "", wantFrom = 0; // wantFrom: the read that the click or the load started
// What a notification opened, as the address's hash: #q-<request's id, or nothing> on a track, #r-<row's key> on Home. Shown once, after the draw that has it (an effect of App).
const decoded = (s) => { try { return decodeURIComponent(s); } catch { return ""; } };
let wantAsk = /^#[qr]-/.test(location.hash) ? { key: decoded(location.hash.slice(3)), row: location.hash[1] === "r" } : null; // went: its tab is asked for, once
const here = () => { const route = routeOf(location.pathname + location.search), to = named(route, shapeNow()); if (to !== route) history.replaceState(history.state, "", hrefOf(to)); return to; }; // the address says what is drawn from the first draw on

const drafts = startDrafts(); // the typed text of each Start dialog, also of one that was closed
const pickOf = ({ page, params }) => (page === "start" ? drafts.open(params) : null);
// Home is shown inside Herdr: scripts/web-home.sh opens it with ?in=herdr. The tab of the browser keeps that (sessionStorage), and the address loses it, so no link and no kept address carries it. It says only what Open agent does here; POST /focus has its own checks.
const HERDR = "forge.herdr";
const inHerdr = (() => {
  const at = new URL(location.href), marked = at.searchParams.get("in") === "herdr";
  if (marked) { store(HERDR, "1"); at.searchParams.delete("in"); history.replaceState(history.state, "", at.pathname + at.search + at.hash); }
  return marked || read(HERDR) === "1";
})();
// home: the last data drawn. counted: the last one whose Needs-you count was known, for the title. lost: the last read of Home failed. under: the address of the last list, which a dialog lies over and a track goes back to. backlogs: root -> GET /api/backlog's data or "failed". open: the key of the row whose open part is drawn. track: the open track's data (null: loading, or it is gone). gone: the server said that it is not there. lostTrack: its last read failed. pending, pendingTrack: newer data of Home and of the track, each held while a person types in its own part. start: the dialog's data (null: loading); pick: what is chosen in it; dlgFailed: its last fetch failed.
// box: the Update box (open, phase and what UpdateBox draws), or null before it was asked for. said: what a start says, beside its button or at the question it is about ({ text, bad, field }). The listeners read state; draw is App's setter.
let state = { route: here(), home: null, counted: null, lost: false, under: underOf(here(), hrefOf(named(listRoute(read(LIST)), shapeNow()))), backlogs: {}, open: null, track: null, assistant: null, gone: false, lostTrack: false, pending: null, pendingTrack: null, start: null, pick: pickOf(here() ?? {}), dlgFailed: false, said: null, confirm: null, box: null, shortcuts: null, toasts: storedToasts() }, draw = () => {};
const wides = new Map(WIDTHS.map((px) => [px, matchMedia(`(min-width:${px}px)`)])), fits = (px) => wides.get(px).matches, widthNow = () => widthAt(fits); // the width that frameOf takes
// List and Floor draw every row anew when one takes the other's place. The row that was drawn as selected stays it, also when the person selected none, and the field that a person types in has the focus again, at the same place in its text (an effect of App).
const FIELDS = ".hopen :is(input, select, textarea)";
let field = null; // { i, from, to }: which of the FIELDS, and what is selected in it
let chatFocus = null, returnChatFocus = null;
const rememberChatFocus = (el) => {
  if (!el?.matches?.(".chatbox textarea, .replybox textarea")) return;
  chatFocus = { path: state.track?.place.track, repo: state.track?.place.repo, selector: el.closest("#answer") ? "#answer textarea" : el.closest(".replybox") ? ".replybox textarea" : ".chatbox #entry textarea", from: el.selectionStart, to: el.selectionEnd };
};
const keepPlace = () => {
  const row = root.querySelector(".cur")?.dataset.row, f = document.activeElement, i = [...root.querySelectorAll(FIELDS)].indexOf(f);
  if (row) store(CUR, row);
  if (i >= 0) field = { i, from: f.selectionStart, to: f.selectionEnd };
};
const baseOf = (route) => (route.page === "start" ? history.state?.fromAssistant ? { page: "assistant", params: {} } : listRoute(state.under) : route), openNow = () => openOf(baseOf(state.route));
// The tab's title is the title of the page on screen.
const titleOf = ({ route, home, counted, track, start }) => {
  if (route.page === "assistant") return "Assistant";
  if (frameOf(route, widthNow()) === "page") return track?.title ?? "Track";
  if (route.page === "start") return "Start work" + (start?.repo ? " · " + start.repo.name : "");
  const at = placeOf(route);
  return listTitle(at, home, counted ? talliesOf(counted, filterOf(at, counted)).needs : 0);
};
let shot = null; // what is on the screen, as motion.js reads it, before the draws that are on their way; its rows only when new data of Home comes
const placeKey = () => hrefOf(state.route) + " " + widthNow() + " " + innerWidth;
const update = (patch) => {
  const rows = !!(patch.home || shot?.rows), leaves = !!(shot?.leaves || (patch.route && !openOf(baseOf(patch.route))));
  if (state.home && (!shot || (rows && !shot.rows) || (leaves && !shot.leaves))) shot = look(root, shot?.place ?? placeKey(), rows, leaves); // two updates can be one draw
  state = { ...state, ...patch };
  if (patch.route && isList(state.route.page)) store(LIST, state.under = underOf(state.route, state.under));
  if (swapped({ view: onScreen, floor: !!root.querySelector(".floor") }, shownAt(baseOf(state.route), state.under, fits))) keepPlace();
  document.title = titleOf(state);
  if (patch.toasts) store(TOASTS, JSON.stringify(state.toasts.filter((t) => t.sticky && !t.pageOnly)));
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

// A field of an answered request -> the text left in it, which holds no new data back; the person who goes back into the field takes it up again (focusin).
const left = new WeakMap();
// part: the list (.hmain) or the open track (.track); new data waits for each alone. menus: which open menus in it count.
// Only a field that can lose something counts: the Backlog's search box never did, and new data never draws the chat's box or the editor again.
const isBusy = (part, menus) => busy({
  fields: [...root.querySelectorAll(part + " :is(input, textarea)")].filter((f) => !f.closest("form[inert]") && (!f.closest(".hsearch, .hlookup, .chatbox, .docedit") || !!f.closest("#decision, #answer"))).map((f) => ({ type: f.type, value: f.value, hidden: f.hasAttribute("hidden"), focused: f === document.activeElement, left: left.get(f) })),
  openMenus: root.querySelectorAll(part + " " + menus).length,
});

// Every fetch takes the next number, and an answer older than the one applied last is dropped. auto: nobody asked for it, so the server keeps its one-time message.
let asked = 0, applied = 0, failed = false, first; // first: the repository the server shows for an address that names none
const isElsewhere = (route) => elsewhere(baseOf(route), baseOf(state.route), first);
// Where a form was sent from (leftPlace). track: it stands in the open track, whose place is its worktree. A list's filter is no place: the data under it is the same.
const placeNow = (track = false) => (track ? { page: "track", repo: state.track?.place.repo, path: openNow()?.path } : { page: state.route.page, repo: undefined, path: undefined });
const load = (auto = false) => Promise.all([loadHome(auto), loadTrack(auto), loadAssistant()]); // the rail is beside the track and Assistant too
let askedA = 0;
const loadAssistant = async () => {
  if (baseOf(state.route).page !== "assistant") return;
  const n = ++askedA;
  let chat;
  try {
    const r = await fetch("/api/assistant", { headers: JSON_HEAD });
    if (!r.ok) throw new Error(r.status);
    ({ chat } = await r.json());
  } catch { chat = { off: UNREACHED }; }
  if (n === askedA && baseOf(state.route).page === "assistant") update({ assistant: chat });
};
const loadHome = async (auto) => {
  const n = ++asked, { route: at } = state, { repo, gone, auto: addr } = at.params, q = new URLSearchParams(Object.entries(homeAsk(state.route.params, auto)).filter(([, v]) => v !== undefined));
  let home;
  try {
    const r = await fetch("/api/home?" + q, { headers: JSON_HEAD });
    if (r.status !== 200) throw new Error(r.status);
    home = await r.json();
    addArt(home.art);
  } catch {
    if (n > applied) { failed = true; update({ lost: true }); say({ tone: "stop", title: UNREACHED }); }
    return;
  }
  home.toasts.forEach(say); // also from an answer that is dropped: the server gives each message once
  if (n < applied) return;
  for (const l of home.lanes) for (const row of l.rows) row.acts = actsHere(row.acts, inHerdr);
  applied = n; failed = false;
  if (!repo) first = home.here?.root;
  const was = state.home?.repos.map((r) => r.root).join("\n"), held = state.home && isBusy(".hmain", "details.menu.pick[open]");
  update({ lost: false, ...(home.countKnown && !home.machines.some((m) => m.reading) ? { counted: home } : {}), ...(held ? { pending: home, home: { ...state.home, codeChanged: home.codeChanged } } : { home, pending: null }) }); // counted: also while a field holds the data back; an unknown count keeps the last one
  if (!auto || state.route.page === "backlog" || was !== home.repos.map((r) => r.root).join("\n")) loadBacklogs();
  if ((gone || addr) && !auto && state.route === at) { // its toast shows once, and the address asks no more
    const { gone: _, auto: __, ...params } = state.route.params, route = { ...state.route, params };
    history.replaceState(null, "", hrefOf(route));
    update({ route });
  }
};

// The issues of each repository Home knows, for the Backlog and its count. One that did not answer keeps what it had.
let askedB = 0;
const searchOf = new WeakMap(); // a repository's backlog data -> the search it answers
const findOf = ({ page, params: { q, by, label } }) => (page === "backlog" ? Object.fromEntries(Object.entries({ q, by, label }).filter(([, v]) => v !== undefined)) : {});
const loadBacklogs = async () => {
  const n = ++askedB, find = findOf(listRoute(state.under)), search = JSON.stringify(find), got = await Promise.all((state.home?.repos ?? []).map(async ({ root }) => {
    try {
      const r = await fetch("/api/backlog?" + new URLSearchParams(Object.entries({ repo: root, ...find }).flatMap(([k, v]) => [v].flat().map((x) => [k, x]))), { headers: JSON_HEAD });
      if (r.status === 200) {
        const data = await r.json();
        searchOf.set(data, search);
        return [root, data];
      }
    } catch { /* said on the page */ }
    const had = state.backlogs[root];
    return [root, searchOf.get(had) === search ? had : "failed"]; // rows of another search are never kept
  }));
  if (n === askedB) update({ backlogs: Object.fromEntries(got) });
};

// The open track has its own numbers. An answer for a track or a tab that the person has left is dropped too.
let askedT = 0, appliedT = 0;
const loadTrack = async (auto = false) => {
  const which = () => { const o = openNow(); return o?.path ? JSON.stringify([o.path, o.tab, o.edit]) : null; }, at = which();
  if (!at) return;
  const n = ++askedT, { repo, path, tab, edit } = openNow(), root = state.route.page === "track" ? repo : null;
  const q = new URLSearchParams(Object.entries({ repo: root ?? rowAt(state.home, path)?.root ?? repo, path, tab, edit, auto: auto ? "1" : undefined }).filter(([, v]) => v != null));
  let r, data;
  try {
    r = await fetch("/api/track?" + q, { headers: JSON_HEAD });
    data = await r.json();
    addArt(data?.art);
    if (r.status !== 200 && r.status !== 404) throw new Error(r.status);
  } catch {
    if (n > appliedT && which() === at) { update({ lostTrack: true }); say({ tone: "stop", title: data?.error ?? UNREACHED }); }
    return;
  }
  data.toasts?.forEach(say); // also from an answer that is dropped: the server gives each message once
  if (n < appliedT || which() !== at) return;
  appliedT = n;
  if (r.status === 404) return update({ gone: true, track: null, pendingTrack: null, lostTrack: false }); // its page says so; what was typed on it is kept, and shown there
  // Old Overview addresses return to Chat in a narrow track; a wide explicit link still opens Overview.
  if (data.place.tab === "overview" && data.chat?.id && (document.querySelector(".track")?.clientWidth ?? (frameOf(state.route, innerWidth) === "peek" ? 410 : innerWidth)) < 860) { go(toTab(state.route, "chat"), true); return; }
  if (tab === undefined) {
    const route = toTab(state.route, data.place.tab, edit);
    history.replaceState(history.state, "", hrefOf(route) + location.hash);
    state = { ...state, route };
  }
  if (!root) first ??= data.place.repo;
  data.rail.acts = actsHere(data.rail.acts, inHerdr);
  data = docKeep(state.track, data, edit === "1"); // an open editor keeps its pane: the text and the base it began from stay together
  const held = state.track && isBusy(".track", "details.menu.pick[open]"); // only its questions and buttons wait: its forms and their agent menus stay as they are
  update({ track: held ? { ...data, rail: state.track.rail, picks: state.track.picks } : data, pendingTrack: held ? data : null, gone: false, lostTrack: false });
};

// The open dialog's own fetch: an answer older than the last ask, or for a route the person has left, is dropped.
let askedD = 0;
// What the dialog's address names is not there (404: the repository, 410: only the draft): say so and go to the list.
const notThere = (data) => {
  say({ tone: "stop", title: data.error ?? "That failed." });
  const to = listRoute(state.under);
  history.replaceState(null, "", hrefOf(to));
  show(to);
};
const startForm = () => root.querySelector("form.start");
// The Start dialog's fetch: when it opens, for another repository, and again after a refusal, which can be about something that changed. It never moves a choice that was made.
// left: the picked repository was not there. Then none is picked for the person, also when only one is left.
const loadStart = async (left = false) => {
  const n = ++askedD, drawn = !!state.start, { title: _, brief: __, repo: ___, ...params } = state.route.params, { repo } = state.pick; // the text stays here: a long one does not fit in an address
  let r, data;
  try {
    r = await fetch("/api/start?" + new URLSearchParams({ ...params, ...(repo ? { repo } : {}) }), { headers: JSON_HEAD });
    data = await r.json();
    addArt(data?.art);
    if (![200, 404, 410].includes(r.status)) throw new Error(r.status);
  } catch {
    if (n === askedD) { update({ dlgFailed: true }); say({ tone: "stop", title: UNREACHED }); }
    return;
  }
  if (n !== askedD) return;
  if (r.status === 404 && repo && !params.draft) { // forgotten at once, so the dialog never opens with it again; what was typed stays
    update({ start: null, dlgFailed: false, pick: drafts.gone(state.route.params, state.pick), said: { text: repo.split("/").pop() + " is not here any more. Pick another repo.", bad: true, field: "repo" } });
    return loadStart(true);
  }
  if (r.status !== 200) return drawn ? update({ said: { text: data.error, bad: true, field: r.status === 404 ? "repo" : null }, dlgFailed: false }) : notThere(data); // a dialog on screen is never taken away with its text
  if (left) return update({ start: { repo: null, repos: data.repos }, dlgFailed: false });
  const pick = startFill(data, state.pick, lastStart());
  update({ start: data, pick: pick.repo === repo ? pick : drafts.keep(state.route.params, pick, state.pick), dlgFailed: false }); // the one repository there is was not named
};
// One choice in the dialog, typed text too (startChoose).
const choose = (name, value) => {
  const saved = lastStart(), next = startChoose({ pick: state.pick, said: state.said, saved, data: state.start }, name, value);
  if (next.saved !== saved) try { localStorage.setItem(LAST, next.saved); } catch { /* storage refused: it is not remembered */ }
  const pick = drafts.keep(state.route.params, next.pick, state.pick); // another repository can have its own text
  update({ pick, said: next.said });
  if (name === "repo") loadStart();
};
// A phone's keyboard hides the foot of the page: --kb is its height, so the Start dialog ends above it (START_CSS). Only a resize, the keyboard that comes or goes, brings the field back into sight: a person who scrolls away from it stays there. The CSP forbids a style attribute, not this.
const seen = window.visualViewport, LOW = 640; // px of what the person sees: Track gives the chat more room (Track's low)
const lowNow = () => (seen ? seen.height * seen.scale : innerHeight) < LOW; // a page that is zoomed in shows less of it and is not low
let low = lowNow();
const keyboard = ({ type }) => {
  if (low !== lowNow()) { low = !low; update({}); }
  document.documentElement.style.setProperty("--kb", covered(innerHeight, seen) + "px");
  if (type === "resize" && startForm()?.contains(document.activeElement)) document.activeElement.scrollIntoView({ block: "nearest" });
};
for (const name of ["resize", "scroll"]) seen?.addEventListener(name, keyboard);
const pickBy = (el) => choose(el.dataset.pick, el.type === "checkbox" ? el.checked : el.dataset.pick === "issue" ? Number(el.value) : el.value);

// Pictures for a start, from its button, a paste or a drop. None for a draft's start (the server drops them), and none while the form is on its way.
const addPictures = (files) => {
  if (!state.pick || state.route.params.draft || startForm()?.inert) return;
  const { take, refused } = takeable(files, state.pick.pics.length, "start");
  for (const title of refused) say({ tone: "stop", title, sticky: false });
  if (!take.length) return;
  // ponytail: the blob address of a start that ran is not let go, as the same dialog can hold it again when something was added since. Ceiling: it goes with the page.
  const more = take.map((file) => ({ file, pic: { key: crypto.randomUUID(), name: file.name, url: URL.createObjectURL(file), state: "up" } }));
  choose("pics", [...state.pick.pics, ...more.map((x) => x.pic)]);
  for (const { file, pic: { key } } of more) uploadPicture("/start/upload", file).then((r) => {
    const patch = r.ok ? { state: "ok", id: r.id } : { state: "bad", why: r.said };
    drafts.uploaded(key, patch); // the dialog can be closed by now, or at another repository
    if (state.pick?.pics.some((p) => p.key === key)) update({ pick: withPicture(state.pick, key, patch) });
  });
};
const removePicture = (key) => {
  const gone = state.pick.pics.find((p) => p.key === key);
  choose("pics", state.pick.pics.filter((p) => p !== gone));
  URL.revokeObjectURL(gone.url);
  root.querySelector("input[data-pics]").focus(); // the focus does not go with the button
};
// Listened for on document: with nothing in the focus, a paste is the body's.
const onPaste = (e) => {
  const paste = startForm() && !state.confirm && pastedFrom(e.clipboardData);
  if (!paste) return;
  if (paste.only || !e.target.matches?.("textarea, input:not([type=file], [type=checkbox])")) e.preventDefault();
  addPictures(paste.files);
};
// A file dragged over a Start dialog: not prevented, the browser leaves Home for the file, wherever on the page it falls.
const onDrag = (e) => {
  if (!startForm() || !e.dataTransfer.types.includes("Files")) return;
  e.preventDefault();
  if (e.type === "drop" && e.target.closest?.(".dlg.wk")) addPictures([...e.dataTransfer.files]);
};

// Typing hides the rows that miss the words at once; after each draw the box's text applies again.
const filterBacklog = () => {
  const box = searchInput(), list = root.querySelector("#bl");
  if (!box || !list) return;
  let left = 0;
  for (const row of list.querySelectorAll("[data-text]")) { row.hidden = !matches(row.dataset.text, box.value); if (!row.hidden) left++; }
  const active = !!(box.value || state.route.params.repo || state.route.params.by || state.route.params.label);
  for (const count of root.querySelectorAll(".hresult>span")) {
    count.hidden = !active;
    count.querySelector("span").firstChild.nodeValue = String(left);
  }
  root.querySelector(".hclear").hidden = !active;
  list.querySelector("#nomatch").hidden = left > 0 || !box.value;
};

let running = null, starting = null; // the confirm, and the Start form, whose POST is on its way: closing it would look like a cancel
const closeConfirm = () => { if (state.confirm !== running) update({ confirm: null }); };
const dialogOn = ({ confirm, box, shortcuts, route }) => !!confirm || !!box?.open || !!shortcuts || route.page === "start";
// ✕, the shade and Escape: a confirm closes, else Start goes back to the list under it. What was typed in Start is there when it opens again.
const closeDialog = () => {
  if (state.confirm) return closeConfirm();
  if (state.box?.open) return update({ box: { ...state.box, open: false } });
  if (state.shortcuts) return update({ shortcuts: null });
  if (!dialogOn(state) || (starting && starting === startForm())) return;
  const to = baseOf(state.route);
  history.pushState(null, "", hrefOf(to));
  show(to);
};
// The Update box. It asks the server for the step each second, one loop at a time, also while it is closed: a request of minutes would be cut off by a phone's browser, and the server that began the work is not the one that ends it.
const HOME_LOG = "~/Library/Logs/forge-home.log", SECOND = 1000, AWAY = "Waiting for Home…";
let askedU = 0, polling = false;
const box = (patch) => update({ box: { ...state.box, ...patch } });
const updateState = async () => { try { const r = await fetch("/api/update", { headers: JSON_HEAD, signal: AbortSignal.timeout(3000) }); return r.status === 200 ? await r.json() : null; } catch { return null; } };
const openUpdate = async () => {
  if (state.box?.phase === "running" || state.box?.phase === "reload") return box({ open: true });
  const n = ++askedU;
  update({ box: { open: true, phase: "checking" } });
  const now = await updateState();
  if (n !== askedU) return;
  if (!now) return box({ phase: "failed", said: UNREACHED });
  if (now.run && !now.run.done) return watchUpdate(now.boot, now.run.step);
  const r = await send("/update", [["act", "check"]], crypto.randomUUID());
  if (n !== askedU) return;
  box({ boot: now.boot, off: now.off, ...(r.ok ? { phase: "ready", check: r.check } : { phase: "failed", said: r.said ?? r.toast?.title }) });
};
const runUpdate = async (act) => {
  const { boot } = state.box;
  askedU++;
  box({ phase: "running", step: act === "update" ? "Updating Forge…" : "Restarting…", hand: [] });
  const r = await send("/update", [["act", act]], crypto.randomUUID());
  if (!r.ok && !r.lost) return popUp({ phase: "failed", said: r.said ?? r.toast?.title });
  watchUpdate(r.boot ?? boot, state.box.step); // lost: the answer did not come, so the loop finds out what runs
};
const watchUpdate = async (boot, step) => {
  box({ phase: "running", step, boot });
  if (polling) return;
  polling = true;
  try {
    let result = null, missed = 0;
    for (;;) {
      const asked = Date.now();
      const now = await updateState();
      if (now && now.boot !== boot) { await waitForChatPosts(say); return restarted(result); }
      if (now) {
        missed = 0;
        if (!now.run) return popUp({ phase: "failed", said: "Nothing ran. Try again." });
        if (now.run.done) return popUp({ phase: "failed", said: now.run.title, hand: now.run.hand });
        result = now.run.result ?? result;
        if (now.run.step !== state.box.step) box({ step: now.run.step });
      } else if ((missed += Math.min(Date.now() - asked, 3000) + SECOND) >= 60 * SECOND) return popUp({ phase: "failed", boot: null, said: "Home does not answer. On its machine, look at " + HOME_LOG + "." });
      else if (missed >= 2 * SECOND && state.box.step !== AWAY) box({ step: AWAY });
      await new Promise((r) => setTimeout(r, SECOND));
    }
  } finally { polling = false; }
};
// Another server answers. The page loads again for the new code of the app. Its toast is a sticky one, which a reload keeps, as it keeps what was typed in a row, on a track and in a chat (savedMap); only a Start work text, and pictures that wait in a chat, are lost.
const restarted = (result) => {
  const { title, hand, bad } = result ?? { title: "Home restarted. Open Update to see what is left.", hand: [], bad: true }; // no result: this page slept while the work ended
  if (drafts.any() || root.querySelector("#thumbs:not([hidden])")) return popUp({ phase: "reload", said: title, hand });
  say({ tone: bad ? "stop" : "done", title, text: hand.length ? "By hand: " + hand.join(" · ") : "", sticky: true });
  location.reload();
};
// The box opens by itself, but never over a confirm or an open Start dialog.
const popUp = (patch) => {
  if (!state.confirm && state.route.page !== "start") return update({ shortcuts: null, box: { ...state.box, ...patch, open: true } });
  box(patch);
  say({ tone: "stop", title: patch.said, text: [patch.phase === "reload" ? "Load the page again when you have sent it." : "", ...(patch.hand ?? [])].filter(Boolean).join(" · "), sticky: true });
};
let opener = null, startOpen = false, boxOpen = false, shortcutsOpen = false, removalsOpen = false; // the link that opened Start work (or the button that opened the Update box or the list of worktrees), and whether each is drawn
// Start work closed, whatever closed it: the focus goes back to what opened it, else (that is gone, hidden, or it was opened by an address) to the page's heading.
const focusBack = () => {
  if (opener?.isConnected) opener.focus();
  if (!opener || document.activeElement !== opener) root.querySelector("#page h1")?.focus();
  opener = null;
};
// An edit that was not saved opens its editor again, whatever way the person comes back to its tab.
const reopened = (route) => { const o = openOf(route); return o?.path && !o.edit && typed.edits(o.path, o.tab) ? { ...route, params: { ...route.params, edit: "1" } } : route; };
const REST = 150; // ms: j and k pass many tracks. One is read, and its streams open, when the steps rest
let resting = null;
const show = (to, rest = false) => {
  root.querySelector(".hpicker[open]")?.close();
  if (root.querySelector(".hbar.editing")) finishSearch();
  const route = reopened(named(to, shapeNow()));
  if (route !== to) history.replaceState(null, "", hrefOf(route));
  const prev = state.route, moved = isElsewhere(route), { page } = route, before = openOf(baseOf(prev)), after = openOf(baseOf(route));
  returnChatFocus = before?.path === after?.path && before?.tab !== "chat" && after?.tab === "chat" && chatFocus?.path === after.path ? chatFocus : null;
  if (state.shortcuts) update({ shortcuts: null });
  const dialogStays = page === prev.page && (page !== "start" || hrefOf(route) === hrefOf(prev));
  if (dialogStays && (route.params.q ?? "") !== (prev.params.q ?? "")) { const box = searchInput(); if (box) box.value = route.params.q ?? ""; } // another search: the box says it; typing after this stays
  if (!dialogStays) { askedD++; update({ route, start: null, pick: pickOf(route), dlgFailed: false, said: null, ...(page === "start" && state.box ? { box: { ...state.box, open: false } } : {}) }); } // the dialog, or the other one, is closed: no answer for it is drawn
  if (moved) update({ route, confirm: null, track: null, gone: false, lostTrack: false, pendingTrack: null }); else { update({ route, pendingTrack: null }); closeConfirm(); } // the track's held data is the tab's it was read for: the load below brings this tab's
  clearTimeout(resting);
  if (rest) resting = setTimeout(loadTrack, REST); else loadTrack(); // another track, another tab, or the same one again
  if (page === "assistant") loadAssistant();
  if (failed || !state.home || (moved && !openNow())) loadHome(); // failed: the same address again is a retry
  else if (page === "backlog" && !(prev.page === page && hrefOf({ page, params: findOf(prev) }) === hrefOf({ page, params: findOf(route) }))) loadBacklogs(); // opened, or another search
  if (page === "start") loadStart();
};
// replace: a step of the arrow keys or of j and k: Back does not walk them again. rest: one of j and k.
const go = (to, replace = false, rest = false) => {
  wantMock = ""; wantAsk = null; // the person went on: nothing scrolls later
  const route = named(to, shapeNow()), href = hrefOf(route);
  const fromAssistant = route.page === "start" && baseOf(state.route).page === "assistant";
  if (href !== hrefOf(state.route)) history[replace ? "replaceState" : "pushState"](fromAssistant ? { fromAssistant } : null, "", href);
  show(route, rest);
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
const saving = new Set(); // the names (nameOf) of the documents whose save runs: an editor that was opened again meanwhile is another form of the same document
const saveDoc = async (e) => {
  e.preventDefault();
  const form = e.target, sentAs = nameOf(form);
  if (saving.has(sentAs)) return say({ tone: "stop", title: "The save before still runs", text: "Press Save again when it has ended.", sticky: false }); // sent now, it would be merged against the text before that save
  const text = form.querySelector("[name=text]"), button = form.querySelector("button.primary"), body = new URLSearchParams(new FormData(form)), before = text.value, sent = sentOf(form), at = placeNow(true);
  if (docTooBig(body.get("text"), body.get("base"))) return say({ tone: "stop", title: "Save needs attention", text: "The document and its original version must each be at most 1 MiB UTF-8.", sticky: true });
  saving.add(sentAs); button.disabled = true;
  let result = null;
  try {
    const r = await fetch("/doc", { method: "POST", headers: JSON_HEAD, body });
    if (r.ok) result = await r.json();
  } catch { /* null: said below */ }
  saving.delete(sentAs); button.disabled = false;
  const drawn = form.isConnected ? form : typed.find(sentAs, sent) ?? form, now = drawn.querySelector("[name=text]"), base = drawn.querySelector("[name=base]"); // the tab can be left and opened again while the save runs
  const out = afterSave(result, before, now.value);
  say(out.toast);
  if (result?.ok) typed.forget(sentAs, sent); // also when the person left: it is saved, and a newer text is merged against it
  if (!drawn.isConnected || leftPlace(at, placeNow(true))) return; // the person left: only the toast
  if (out.base !== undefined) { base.defaultValue = out.base; now.defaultValue = out.base; typed.note(now); } // the typed text stays; the saved text is what it is merged against next
  if (out.go) {
    if (state.track) update({ track: { ...state.track, pane: { ...state.track.pane, edit: null } } }); // nothing typed since: the form goes now, not when the track is read again
    const { edit: _, ...params } = state.route.params, route = { ...state.route, params };
    history.replaceState(null, "", hrefOf(route));
    show(route);
  }
};

const taps = tapsOf(root); // the pressed buttons whose POST is on its way
const typed = typedOf(root); // what a person typed or picked in an open row or on a track
const onSubmit = async (e) => {
  if (e.target.inert || held(e.submitter)) return e.preventDefault(); // a tap that answers the same thing is on its way
  if (/^\/chat\/(?!end$)/.test(e.target.getAttribute("action"))) return; // chat.js posts the chat's forms; End session asks first, so it and its confirm are posted here
  if (e.target.matches(".docedit")) return saveDoc(e);
  if (e.target.matches(".hsearch")) { e.preventDefault(); finishSearch(true); if (state.route.page !== "backlog") return; return go(routeOf("/backlog?" + new URLSearchParams([...new FormData(e.target)].filter(([, v]) => v)))); } // Enter in the search box: a new route
  const form = e.target, start = form === startForm(), typing = start && { params: state.route.params, pick: state.pick }, focused = document.activeElement, by = e.submitter, body = new URLSearchParams(start ? pairsOf(startBody(state.start, state.pick) ?? {}) : new FormData(form)), action = form.getAttribute("action"); // getAttribute: a field named "action" would hide form.action
  e.preventDefault();
  const filesSent = form.replyFiles?.(body);
  if (filesSent === false) return;
  if (start && !body.has("repo")) return; // something is missing: the button says what
  if (by?.name) body.append(by.name, by.value);
  const confirm = form.closest(".dlg") ? state.confirm : null, track = confirm ? confirm.track : !!form.closest(".track"), at = placeNow(track), from = at.repo ?? state.home?.here?.root, request = confirm ? confirm.request : form.closest(".rq");
  if (!body.has("repo") || action === "/refresh") body.set("repo", from ?? ""); // Refresh is for the address's repository, also when its data did not load
  const sent = sentOf(form), sentAs = nameOf(form), rowKey = (request ?? form).closest("[data-row]")?.dataset.row, tap = crypto.randomUUID();
  taps.begin(tap, form, by); // the look of the tap, before anything is awaited; every button of the form is off
  if (confirm) running = confirm;
  if (confirm?.list) for (const box of form.querySelectorAll("input[type=checkbox]")) box.disabled = true; // the ticks are sent: one more would change nothing
  if (start) { starting = form; form.inert = true; update({ said: null }); } // inert: what is typed now would go with the form. said: the last refusal goes, and the button alone says the step
  const result = await send(action, body, tap);
  taps.end(tap, result.ok); // directly after the answer, whatever it is; a question that was answered stays off
  if (confirm && running === confirm) running = null;
  if (start) { form.inert = false; if (starting === form) starting = null; if (result.ok) drafts.ran(typing.params, typing.pick); }
  for (const d of form.querySelectorAll("details[open]")) d.open = false; // the agent menu it was picked from
  if (result.ok) {
    const drawn = form.isConnected ? form : typed.find(sentAs, sent) ?? form, fields = fieldsOf(drawn); // the row can be closed and opened again, or drawn anew, while the POST runs
    const kept = fields.filter((f, i) => f.value !== sent[i][1] || f.checked !== sent[i][2]); // changed while the POST ran: the person's next text
    for (const f of fields) if (!kept.includes(f)) { if (["radio", "checkbox"].includes(f.type)) f.checked = f.defaultChecked; else f.value = f.defaultValue; }
    filesSent?.();
    typed.forget(sentAs, sent);
    if (kept.length && drawn.isConnected) typed.note(kept[0]); // a form that is gone may hold less than what was typed since
    if (!kept.length) {
      if (drawn.contains(document.activeElement)) document.activeElement.blur();
      const reply = drawn.closest("details.reply");
      if (reply) reply.open = false;
      if (rowKey && rowKey === state.open) update({ open: null }); // answered: the row closes, and no other one that was opened since
    }
    if (request) for (const f of fieldsOf(form.isConnected ? request : drawn.closest(".rq") ?? request)) if (!kept.includes(f)) left.set(f, f.value);
  }
  // Refresh leads nowhere: the rail beside a track has one too, and its answer names a list.
  const base = baseOf(state.route), next = answered(action === "/refresh" ? { ...result, location: null } : result, { at, now: placeNow(track), openConfirm: state.confirm, own: confirm, route: track ? { page: "track", params: { repo: at.repo } } : state.route, under: track ? toClosed(base, state.under) : listRoute(state.under), start, offScreen: start && !form.isConnected });
  if (next.confirm) update({ confirm: { ...next.confirm, request, track }, shortcuts: null });
  else if (next.closes) update({ confirm: null });
  if (next.stays) { // the form stays as it is and says why; its choices are read again, because the refusal can be about one that changed
    update({ said: startSaid(result) });
    if (document.activeElement === document.body) focused.focus();
    if (!result.lost) loadStart();
    return;
  }
  if (next.toast) say(next.toast);
  if (next.go) {
    const moves = isElsewhere(next.go); // then show loads the data
    go(next.go);
    if (!moves) load();
    return;
  }
  if (next.load) load();
};

const onClick = (e) => {
  if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  const expandSheet = e.target.closest("[data-expand-sheet]");
  if (expandSheet) { const expanded = expandSheet.closest(".track").classList.toggle("sheet-expanded"); expandSheet.setAttribute("aria-expanded", String(expanded)); expandSheet.setAttribute("aria-label", expanded ? "Shrink sheet" : "Expand sheet"); return; }
  if (e.target.closest("[data-question]")) {
    const target = state.track?.chat?.id ? "chat" : "overview";
    if (state.track?.place.tab !== target) { go(toTab(baseOf(state.route), target)); wantAsk = { key: "", went: true }; }
    else { const card = root.querySelector(".track .tpane:not(.chatheld) .tfo"); if (card) { card.open = true; card.scrollIntoView({ block: "start" }); } }
    return;
  }
  const picker = e.target.closest(".hpicker");
  if (picker && e.target.closest("[data-dismiss]")) return picker.close();
  if (e.target === picker) {
    const b = picker.getBoundingClientRect();
    if (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom) picker.close();
    return;
  }
  const pick = e.target.closest("[data-picker]");
  if (pick) return openPicker(pick);
  if (e.target.closest(".hglass")) return focusSearch();
  if (e.target.closest(".herase")) {
    const box = searchInput();
    box.value = "";
    searchChanged(box);
    if (box.checkVisibility()) box.focus();
    return;
  }
  const help = e.target.closest("button[data-shortcuts]");
  if (help) return openShortcuts(picker?.id === "controls" ? root.querySelector('[data-picker="controls"]') : help);
  const many = e.target.closest("button[data-remove-worktrees]");
  if (many) return openRemovals(many);
  const b = e.target.closest("button[data-open], button[data-theme-to], button[data-rail-to]");
  if (b?.dataset.themeTo) return setTheme(b.dataset.themeTo);
  if (b?.dataset.railTo) return setRail(b.dataset.railTo);
  if (b?.dataset.open) { select(b.dataset.open); return update({ open: state.open === b.dataset.open ? null : b.dataset.open }); } // the row a person opens is the selected one: Enter never acts on another
  const up = e.target.closest("button[data-update]");
  if (up) {
    if (up.dataset.update === "open") { opener = picker?.id === "controls" ? root.querySelector('[data-picker="controls"]') : up; return openUpdate(); }
    return up.dataset.update === "reload" ? location.reload() : runUpdate(up.dataset.update);
  }
  const unpic = e.target.closest("button[data-unpic]");
  if (unpic) return removePicture(unpic.dataset.unpic);
  const made = e.target.closest("button[data-pick]");
  if (made) { pickBy(made); const box = made.dataset.pick === "q" && root.querySelector(".wq"); if (box) { box.value = ""; box.focus(); } return; }
  const bare = e.detail < 2 && getSelection().isCollapsed && !e.target.closest("a, button, .hopen") && e.target.closest("[data-row]:is(.his, .hdn, :not(:has(a.htt, a.hti)))")?.querySelector("[data-open]"); // a row whose title leads nowhere (a release): a tap on it is one on what opens it, its chevron or its button. The second click of a double click may be on another row by now, and a drag that marked text is no tap
  if (bare) return bare.click();
  const a = e.target.closest("a");
  if (!a || a.target || a.origin !== location.origin) return;
  rememberChatFocus(document.activeElement);
  if (a.matches(".toast .x")) { e.preventDefault(); return closeToast(state.toasts.find((t) => t.key === a.closest(".toast").dataset.key)); }
  if (a.hasAttribute("data-close")) { e.preventDefault(); return closeDialog(); }
  const route = routeOf(a.pathname + a.search);
  if (!route) return;
  e.preventDefault();
  if (a.matches(".hclear, .hreset")) searchInput().value = "";
  const cancelled = a.closest("form.docedit");
  if (cancelled) typed.forget(nameOf(cancelled), sentOf(cancelled));
  const menu = a.closest("details.menu");
  if (menu) menu.open = false;
  if (a.closest("[data-flip=View]")) {
    history.replaceState(history.state, "", hrefOf(leftAs(state.route, route)));
    try { localStorage.setItem(SHAPE, route.params.view); } catch { /* storage refused: the address still says it */ }
  }
  if (route.page === "start" && state.route.page !== "start") opener = a;
  if (a.hash.startsWith(MOCK_HASH) && openNow()) { // a mockup's link in the chat: the Design tab of the track that is open, in the same frame
    go(toTab(state.route, "design"));
    history.replaceState(history.state, "", location.pathname + location.search + a.hash);
    wantMock = a.hash;
    wantFrom = askedT; // go has just asked
    return;
  }
  if (!a.matches(".htt, .hti")) return go(route, onlyEdit(state.route, route)); // Edit and Cancel: the same place
  if (e.detail) a.blur(); // a click, no key: the keys stay the list's, so a second Space closes and Enter acts on the row
  mark(a.closest("[data-row]").dataset.row, true);
  go(toPeek(state.route, route.params.path)); // its href is the track's own page, for another tab of the browser
};

const visible = (selector) => [...root.querySelectorAll(selector)].find((el) => el.checkVisibility());
const shortcutActions = () => ({ search: !!searchInput(), list: !!visible(".hmain") && !!rowEls().length, peek: !!visible(".hmain") && rowEls().some((row) => (row.dataset.href || row.querySelector("a.htt, a.hti"))), tabs: !!visible('[role=tab][tabindex="0"]'), full: !!visible('.track a[title="Open full page"]'), view: !!visible('[data-flip=View] .hsw'), group: !!visible('[data-flip=Group] .hsw'), theme: true, rail: !!visible('[data-rail-to]:not(:disabled)') });
const openShortcuts = (from) => {
  if (dialogOn(state)) return;
  opener = from;
  update({ shortcuts: shortcutActions() });
};

// The list of the finished tracks that still have a worktree, made from the rows on screen (Done this week).
const openRemovals = (from) => {
  if (dialogOn(state)) return;
  const rows = screenOf(shownAt(baseOf(state.route), state.under, fits).at, { home: state.home }).groups?.[0].rows ?? [], confirm = removeAsk(rows, state.home?.here?.root ?? "");
  if (!confirm) return;
  opener = from;
  update({ confirm });
};
// A tick of that list. It is written to the page only, never to state.confirm: answered compares that object, and the focus moves when it changes.
const tick = (box) => {
  const dlg = box.closest(".dlg"), all = dlg.querySelector("[data-all]"), boxes = [...dlg.querySelectorAll("input[name=track]")];
  if (box === all) for (const b of boxes) b.checked = all.checked;
  const n = boxes.filter((b) => b.checked).length, button = dlg.querySelector("button.danger");
  all.checked = n === boxes.length;
  all.indeterminate = n > 0 && n < boxes.length;
  button.disabled = !n;
  button.firstChild.nodeValue = removeWords(n); // the text nodes are Preact's own: they stay
  dlg.querySelector("h1").firstChild.nodeValue = removeWords(n) + "?";
};

// Home's keys. The selection is the row's key in sessionStorage, so a load and new data keep it.
const rowEls = () => [...root.querySelectorAll("[data-row]:not(.fopen)")].filter((e) => !e.hidden); // a row that the search box hides is not walked; .fopen is the open part of a token of the Floor
const mark = (key, moved = false) => { // moved: the person moved the selection; only then is it stored and scrolled to, so data that drops the row for a moment does not forget it
  const els = rowEls(), el = els.find((e) => e.dataset.row === key) ?? (key === null ? els[0] : null);
  for (const e of root.querySelectorAll(".cur")) if (e !== el) e.classList.remove("cur");
  if (!el) return;
  el.classList.add("cur");
  if (!moved) return;
  store(CUR, el.dataset.row);
  el.scrollIntoView({ block: "nearest" });
};
// The rows that are drawn, as homeKey and selectedOf read them. line and column: on the Floor. path: the row's worktree, from its title's link, or null.
const rowsNow = () => rowEls().map((e) => { const href = e.dataset.href || e.querySelector("a.htt, a.hti")?.getAttribute("href"); return { key: e.dataset.row, lane: e.dataset.lane, ...(e.dataset.column ? { line: +e.dataset.line, column: +e.dataset.column } : {}), path: (href && routeOf(href)?.params.path) || null }; });
const selected = () => selectedOf(rowsNow(), baseOf(state.route), read(CUR));
// The person moved the selection: an open peek goes with it, so the row that Enter acts on is the one that is shown.
const select = (key) => { mark(key, true); if (isList(state.route.page) && openNow()) go(toPeek(state.route, rowsNow().find((r) => r.key === key)?.path), true, true); };
// What the keys that scroll move in an open track: the part the person is in, else the log of its chat or the open tab.
const paneOf = (el) => { const own = el.closest(".clog, .tfx, .tpane"); return own && !own.querySelector(".clog") ? own : root.querySelector(".track .tpane:not(.chatheld) .clog") ?? root.querySelector(".track .tpane:not(.chatheld)"); };
// The tabs of a track are a tablist: the arrows, Home and End move and open, Space opens.
const moveTab = (tab, to) => {
  const all = [...tab.parentElement.children], i = all.indexOf(tab), next = all.at((to === "first" ? 0 : to === "last" ? -1 : i + to) % all.length);
  next.focus();
  go(routeOf(next.getAttribute("href")), true);
};
const onTabKey = (e, tab) => {
  const to = { ArrowRight: 1, ArrowLeft: -1, Home: "first", End: "last", " ": 0 }[e.key];
  if (to === undefined) return false;
  e.preventDefault();
  moveTab(tab, to);
  return true;
};
const onKey = (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey || e.isComposing) return;
  if (root.querySelector(".hpicker[open]")) return;
  if (dialogOn(state)) { if (e.key === "Escape") { e.preventDefault(); closeDialog(); } if (e.key === "Enter" && e.target.matches?.(".wq")) e.preventDefault(); if (e.key === "Enter" && e.target.matches?.(".dlg.many input")) e.preventDefault(); return; } // Enter in the issue search would press Start, and on a tick of the list of worktrees it would remove them
  const at = (sel) => e.target.closest?.(sel) ?? null, tab = at("[role=tab]"), search = at(".hsearch input");
  if (search && e.key === "Escape") {
    if (!search.value) { e.preventDefault(); finishSearch(); }
    return;
  }
  if (tab && onTabKey(e, tab)) return;
  const menu = root.querySelector("details.menu[open]"), toast = state.toasts.at(-1), bare = e.key === "Escape" && !!toast; // bare: this Escape is the toast's, which lies over everything
  if (menu && e.key === "Escape" && !bare) { e.preventDefault(); menu.open = false; menu.querySelector("summary").focus(); } // the innermost open thing closes first
  if (menu && !bare) return;
  if (e.key !== "Escape" && at("summary")) return; // a control that has the focus keeps its own keys
  if ((e.key === "Enter" && at("a, button")) || (e.key === " " && (at("button") || (at("a") && !at(".cur"))))) return; // and a link or a button its own; Space on the selected row's title is the row's
  const cur = root.querySelector(".cur"), rows = rowsNow(), reading = !!at(".track") || (!rows.length && !!openNow()), typing = !!at("input, textarea, select, [contenteditable]"); // a track that is alone has the keys wherever the focus is. A field keeps its keys, and Escape leaves it, but not the search box
  if (e.key === "Escape" && reading && !typing && !toast && state.track) {
    const target = state.track.chat?.id ? "chat" : "overview";
    // The address changes before the new sheet arrives. Escape cancels that navigation too.
    if ((openNow()?.tab ?? state.track.place.tab) !== target) { e.preventDefault(); go(toTab(baseOf(state.route), target)); return; }
  }
  const chat = state.route.page === "assistant" || reading && state.track?.chat?.assistant && state.track.pane.kind === "chat";
  const r = homeKey(e.key, rows, cur?.dataset.row ?? null, { held: e.repeat, toast: !!toast, inside: !!at(".hopen, .track"), reading, typing, open: !!root.querySelector(".hopen"), track: !!openNow(), chat });
  if (!r && reading && !typing && SCROLLS.includes(e.key)) { const pane = paneOf(e.target); if (!pane?.contains(e.target)) pane?.focus({ preventScroll: true }); } // the browser scrolls what has the focus
  if (!r) return;
  e.preventDefault();
  if (r.cur) { if (document.activeElement?.closest("[data-row], .track")) document.activeElement.blur(); select(r.cur); } // the keys leave the open part, and a row that had the focus
  if (r.act === "fold") { const { row } = root.querySelector(".hopen").closest("[data-row]").dataset; update({ open: null }); rowEls().find((x) => x.dataset.row === row)?.focus({ preventScroll: true }); }
  if (r.act === "leave") e.target.blur();
  if (r.act === "search") focusSearch();
  if (r.act === "help") openShortcuts(document.activeElement);
  if (["home", "backlog", "done"].includes(r.act)) (visible(`[data-view=${r.act}]`) ?? root.querySelector(`[data-view=${r.act}]`))?.click();
  if (r.act === "previousTab" || r.act === "nextTab") { const selected = visible('[role=tab][aria-selected=true]'), tab = selected ?? visible('[role=tab][tabindex="0"]'); if (tab) moveTab(tab, selected ? (r.act === "previousTab" ? -1 : 1) : (r.act === "previousTab" ? "last" : "first")); }
  if (r.act === "full") visible('.track a[title="Open full page"]')?.click();
  if (r.act === "group") visible('[data-flip=Group] .hsw')?.click();
  if (r.act === "theme") setTheme(themeNow() === "dark" ? "light" : "dark");
  if (r.act === "rail") visible('[data-rail-to]:not(:disabled)')?.click();
  if (r.act === "view") root.querySelector("[data-flip=View] .hsw")?.click();
  if (r.act === "peek" || r.act === "close") { const to = r.act === "close" ? toClosed(state.route, state.under) : toggled(state.route, rows.find((x) => x.key === cur?.dataset.row)?.path); if (to) go(to); }
  if (r.act === "run") cur?.querySelector("[data-do]")?.click();
  if (r.act === "open") cur?.querySelector("[data-out]")?.click();
  if (r.act === "start") root.querySelector("a[data-start]")?.click();
  if (r.act === "refresh") (root.querySelector(".track form[action='/refresh'] button") ?? root.querySelector("form[action='/refresh'] button"))?.click();
  if (r.act === "toast") closeToast(toast);
};

let live = null, followed = null; // followed: the address of the stream
// A page that stays open through a restart of Home keeps the stylesheet and the app of the old code, and the new server draws parts they do not know (a card with no padding). So each time the stream opens, also after a break, the page asks which server answers, and loads again for another one, as the page that ran the update does.
const sameHome = async () => {
  const mine = () => polling || state.box?.phase === "reload" || !!state.box?.hand?.length; // this page runs the update: its own loop says the end, and its box keeps the steps left to do by hand, also after an update that failed
  const BOOT = document.querySelector("meta[name=forge-boot]")?.content; // the server that sent this page
  if (!BOOT || mine()) return;
  const now = await updateState();
  if (!now?.boot || now.boot === BOOT) return;
  await waitForChatPosts(say);
  if (!mine()) restarted({ title: "Home restarted.", hand: [], bad: false });
};
// The server says "changed" on each stream once it has its first digest, also after a break: what changed before it is read then.
const follow = (url) => {
  live?.close();
  followed = url;
  live = url && new EventSource(url);
  live?.addEventListener("open", sameHome);
  live?.addEventListener("changed", () => load(true));
  live?.addEventListener("progress", (e) => { // every page gets every tap's steps: taps.step knows this page's own
    const { tap, text } = JSON.parse(e.data);
    taps.step(tap, text); // the button says the step, in the Start dialog too: one place
  });
};

const searchInput = () => root.querySelector(".hsearch [name=q]");
const focusSearch = () => {
  const box = searchInput();
  if (!box) return;
  box.closest(".hbar").classList.add("editing");
  box.focus();
};
const finishSearch = (submitted = false) => {
  const form = root.querySelector(".hsearch");
  form.closest(".hbar").classList.remove("editing");
  if (form.contains(document.activeElement)) document.activeElement.blur();
  if (!submitted) restoreHiddenSearch();
};
const restoreHiddenSearch = () => {
  if (state.route.page !== "backlog") return;
  const box = searchInput();
  if (box && !box.checkVisibility() && box.value !== (state.route.params.q ?? "")) {
    box.value = state.route.params.q ?? "";
    filterBacklog();
  }
};
const searchChanged = (box) => {
  if (state.route.page !== "backlog") return searchTracks(box);
  if (box.value || !state.route.params.q) return filterBacklog();
  const focused = box === document.activeElement;
  go({ ...state.route, params: { ...state.route.params, q: null } });
  if (focused) focusSearch();
};
// A live track search has one Back step and does not reload an open peek on each keystroke.
const searchTracks = (box) => {
  const { page, params } = state.route, route = { page, params: { ...params, q: box.value || null } };
  if (hrefOf(route) === hrefOf(state.route)) return;
  history[box.dataset.typing ? "replaceState" : "pushState"](null, "", hrefOf(route));
  box.dataset.typing = "1";
  update({ route });
};
const findRepo = (box) => {
  const picker = box.closest("dialog");
  for (const a of picker.querySelectorAll("a")) a.hidden = !matches(a.dataset.repo.toLowerCase(), box.value);
  picker.querySelector("p").hidden = !!picker.querySelector("a:not([hidden])");
};
const openPicker = (button) => {
  const picker = document.getElementById(button.dataset.picker);
  picker.style.setProperty("--left", button.getBoundingClientRect().left + "px");
  for (const d of picker.querySelectorAll("details")) d.open = false;
  const box = picker.querySelector(".hlookup input");
  if (box) { box.value = ""; findRepo(box); }
  button.focus();
  picker.showModal();
  picker.scrollTop = 0;
};

const watchClicks = () => {
  addEventListener("mousedown", (e) => { if (e.target.matches?.(".shade") || (e.detail > 1 && e.target.closest?.(".upd"))) e.preventDefault(); }); // the press beside a dialog, and the second one of a double click that opened or changed the Update box, take the focus out of it
  let hit = null; // the second click of a double click on a title can land on a button that this tap put there: another row's Merge, or a button of the peek that opened there, the shade or ✕ of a box that opened there, or the rail's button moved from under it. It presses nothing and picks nothing: a choice's label and its radio are one thing here
  addEventListener("click", (e) => { const on = e.target.closest("label") ?? e.target.closest("a, button, input"); if (e.detail > 1 && on !== hit && (on?.closest("[data-row], .track, .shade, .upd") || hit?.matches(".hrb"))) { e.preventDefault(); e.stopPropagation(); } else hit = on; }, true);
};

// Where the list was scrolled to, by its address: the track that is alone takes the place of the list, and the way back brings the same place.
let listed = null, scrolled = { at: null, top: 0 };
const listAt = () => hrefOf(toClosed(listRoute(state.under)));
const keepScroll = () => { const el = root.querySelector(".hlist"); if (el && el !== listed && scrolled.at === listAt()) el.scrollTop = scrolled.top; listed = el; };

let closing = null; // the open track, until it is closed
let chatOpen = null; // chatShown's: the chat that is mounted
let onScreen = null; // the view of the list that was drawn last, null for a track alone. The state is ahead of the screen: two updates can come before one draw
function App() {
  const [{ route, home, under, backlogs, lost, open, track, assistant, gone, lostTrack, pending, pendingTrack, start, pick, dlgFailed, said, confirm, box, shortcuts, toasts }, set] = useState(state);
  const base = baseOf(route), at = openOf(base), screen = at && trackScreen({ path: at.path, data: track, gone, failed: lostTrack }), general = base.page === "assistant", stream = streamOf({ home, track, assistant: general, loading: screen?.kind === "loading", was: followed });
  const { at: place, width, floor } = shownAt(base, under, fits);
  const shellPath = at?.tab === "terminal" ? at.path : null;
  const shellKey = track?.pane.kind === "terminal" && track.pane.key;
  useEffect(() => {
    if (!shellPath) {
      if (state.shell) update({ shell: null });
      return;
    }
    if (track?.pane.kind !== "terminal" || track.place.track !== shellPath) return;
    const { repo, track: path } = track.place;
    // A refresh can replace the run at the same address. Only a new visit can open its shell.
    if (!shellKey || state.shell?.path === path) {
      update({ shell: { kind: "terminal", path, key: shellKey, why: "This track changed. Reopen Terminal to open its shell." } });
      return;
    }
    const open = async () => {
      const shell = { kind: "terminal", path, key: shellKey };
      update({ shell });
      let result;
      try {
        const body = new URLSearchParams({ repo, track: path, key: shellKey });
        result = await (await fetch("/terminal", { method: "POST", headers: JSON_HEAD, body })).json();
      } catch { result = { why: UNREACHED }; }
      if (state.shell === shell && state.track?.pane.key === shellKey) update({ shell: { ...shell, ...result, retry: open } });
    };
    open();
  }, [shellPath, shellKey]);
  chatOpen = chatShown(chatOpen, track);
  onScreen = general || route.page === "track" ? null : place.view;
  useLayoutEffect(() => { // in the same step as the first draw: a tap or a key before the next frame is heard too (#948)
    draw = set;
    root.addEventListener("submit", onSubmit);
    root.addEventListener("click", onClick);
    root.addEventListener("focusin", (e) => {
      left.delete(e.target);
      if (e.target.closest(".hsearch")) e.target.closest(".hbar").classList.add("editing");
      else if (root.querySelector(".hbar.editing")) finishSearch();
    });
    document.addEventListener("keydown", onKey);
    addEventListener("popstate", () => { wantMock = ""; const to = here(); if (to) show(to); else location.reload(); });
    root.addEventListener("input", ({ target }) => {
      if (target.matches(".hsearch [name=q]")) return searchChanged(target);
      if (target.matches(".hlookup input")) return findRepo(target);
      typed.note(target);
      if (target.matches("textarea[data-pick], .wq")) pickBy(target);
    });
    watchClicks();
    root.addEventListener("focusout", (e) => { rememberChatFocus(e.target); if (e.target.matches(".hsearch [name=q]")) delete e.target.dataset.typing; });
    addEventListener("resize", () => requestAnimationFrame(() => {
      restoreHiddenSearch();
      const open = openNow(), track = root.querySelector(".track");
      if (state.route.page !== "start" && open?.tab === "overview" && state.track?.place.tab === "overview" && open.path === state.track.place.track && state.track.chat?.id && track?.clientWidth < 860) { go(toTab(state.route, "chat"), true); return; }
      if (state.shortcuts) update({ shortcuts: shortcutActions() });
      const picker = root.querySelector(".hpicker[open]");
      if (picker?.id === "controls" && innerWidth >= 640) return picker.close();
      if (picker && (!picker.contains(document.activeElement) || !document.activeElement.checkVisibility())) visible(".hpicker[open] :is(button,input,a,summary)")?.focus();
    }));
    root.addEventListener("scroll", (e) => {
      if (e.target.matches?.(".hlist")) scrolled = { at: listAt(), top: e.target.scrollTop };
      const track = e.target.closest?.(".track"), owner = track?.classList.contains("talks") ? track.querySelector(".clog") : track?.classList.contains("t-overview") && track.clientWidth < 860 ? track.querySelector(".tbd") : track?.querySelector(".tpane:not(.chatheld)");
      if (owner !== e.target || track.contains(document.activeElement?.closest("input, textarea"))) return;
      const slot = owner.querySelector("#decision"), question = slot?.firstElementChild && slot.offsetHeight > visibleLogHeight(owner) && slot.getBoundingClientRect().top - owner.getBoundingClientRect().top < 40;
      const chat = owner.classList.contains("clog"), compact = track.classList.contains("compact");
      const top = owner.scrollTop, height = owner.clientHeight;
      const distance = chat ? owner.scrollHeight - top - height : top;
      const edge = chat ? 20 : parseFloat(track.style.getPropertyValue("--fold"));
      if (!compact) {
        const header = track.querySelector(".thd").offsetHeight;
        // Only fold with room to reveal earlier lines, or at the very start of a long log.
        if (top > 0 && top <= header) return;
        if (chat && owner.scrollHeight - height < 160 + header) return;
      }
      if (compact === (!question && distance > (compact ? edge : 160))) return;
      track.classList.toggle("compact", !compact);
      const gained = owner.clientHeight - height;
      if (!chat) {
        if (!compact) track.style.setProperty("--fold", gained + "px");
        owner.scrollTop = top;
      } else if (!question) {
        // Keep the same line above the composer, including at the very end.
        owner.scrollTop = top - gained;
      }
    }, true);
    for (const m of [systemDark, ...wides.values()]) m.addEventListener("change", () => update({}));
    root.addEventListener("change", (e) => { if (e.target.matches(".dlg.many input[type=checkbox]")) tick(e.target); if (e.target.matches("[type=radio], [type=checkbox]")) typed.note(e.target); /* a text says each change by input; its last change comes while its form is being taken away, half of it gone, and would be kept under no form's name */ if (e.target.matches("select[data-pick], [type=checkbox][data-pick]")) pickBy(e.target); if (e.target.matches("input[data-pics]")) { addPictures([...e.target.files]); e.target.value = ""; /* the same file can be picked again */ } });
    document.addEventListener("paste", onPaste);
    for (const type of ["dragover", "drop"]) document.addEventListener(type, onDrag);
    setInterval(() => {
      if (failed || state.lostTrack || live?.readyState !== EventSource.OPEN || state.home?.up === false) load(true); // no place is up: one can come up with no "changed"
      if (live?.readyState === EventSource.CLOSED) follow(followed); // one bad answer closes it for good
      loadBacklogs();
    }, 60000);
    for (const t of state.toasts) if (!t.sticky) setTimeout(() => closeToast(t), 6000);
    load();
    if (state.route.page === "start") loadStart();
  }, []);
  useEffect(() => { if (stream === followed) return; const t = setTimeout(() => follow(stream), live ? REST : 0); return () => clearTimeout(t); }, [stream]); // the rows with no track are passed too
  useLayoutEffect(() => { root.querySelector(".track")?.classList.remove("sheet-expanded"); root.querySelector(".track:not(.talks)")?.classList.remove("compact"); for (const e of root.querySelectorAll(".tbd, .tpane:not(.chatpane)")) e.scrollTop = 0; }, [track?.place.track, track?.place.tab]); // the chat keeps its own reading position
  useEffect(() => {
    if (!wantAsk) return;
    const want = wantAsk, { key } = want;
    if (want.row) {
      if (!home || !rowsNow().some((r) => r.key === key)) return;
      wantAsk = null; mark(key, true); return update({ open: key });
    }
    if (!track) return;
    const tab = track.chat?.id ? "chat" : "overview";
    if (track.place.tab !== tab) { if (!want.went) { go(toTab(baseOf(state.route), tab), true); wantAsk = { key, went: true }; } return; }
    const el = (key && document.getElementById("q-" + key)) || root.querySelector(".track .tpane:not(.chatheld) .tfo");
    if (!el) return; // the chat's card comes with a later draw
    wantAsk = null;
    const card = el.closest("details");
    if (card) card.open = true;
    el.scrollIntoView({ block: "start" });
  });
  useEffect(() => { // after it: the mockup that a link asked for comes into view, once
    const el = wantMock && document.getElementById(wantMock.slice(1)); // an id is A-Za-z0-9._-/ and so is not encoded
    if (!el) {
      if (track?.place.tab === "design" && appliedT >= wantFrom) wantMock = ""; // that read is drawn without it: a later one does not pull the reader
      return;
    }
    wantMock = "";
    el.scrollIntoView({ block: "start" });
  });
  useLayoutEffect(() => { const was = shot; shot = null; if (was) play(root, was, placeKey()); });
  useEffect(() => { if (home) mark(selected()); }); // each draw can bring, drop or repaint the row
  useEffect(() => {
    if (dialogOn(state)) root.querySelector(".hpicker[open]")?.close();
    const lookup = root.querySelector("#repos[open] input");
    if (lookup) findRepo(lookup);
    filterBacklog(); keepScroll();
  });
  useEffect(() => {
    if (!at && closing && !floor && scrolled.at === listAt()) return; // keepScroll just restored the list
    root.querySelector(".cur")?.scrollIntoView({ block: "nearest" });
  }, [at?.path, !!at && !!home, floor]);
  useEffect(() => { // the track closed: its row is the selected one, however the track was opened, and has the focus when the track took it along
    if (at) { closing = at.path; return; }
    const row = rowsNow().find((r) => r.path && r.path === closing), el = row && rowEls().find((e) => e.dataset.row === row.key);
    closing = null;
    if (!el) return;
    store(CUR, row.key); mark(row.key);
    if (document.activeElement === document.body) el.focus({ preventScroll: true });
  }, [at?.path, !at, !!home]);
  useEffect(() => { // the part of an opened row takes the focus, never its text box: a phone would raise its keyboard, new data would wait while the person only reads, and a second Enter would press an answer
    if (!open) return;
    root.querySelector(".hopen")?.focus({ preventScroll: true });
    const part = root.querySelector(".hopen")?.closest("[data-row]"), row = part && rowEls().find((e) => e.dataset.row === part.dataset.row); // on the Floor the open part stands beside its token, not in it
    part?.scrollIntoView({ block: "nearest" });
    row?.querySelector(".htt, .hin").scrollIntoView({ block: "nearest" }); // the title last: when the browser puts the list back past the top of a row taller than the list, "nearest" shows that row's end
  }, [open]);
  useEffect(() => typed.draw());
  useEffect(() => {
    if (!returnChatFocus || track?.place.tab !== "chat" || track.place.track !== returnChatFocus.path || track.place.repo !== returnChatFocus.repo) return;
    const f = root.querySelector(".track " + returnChatFocus.selector), saved = returnChatFocus;
    returnChatFocus = null;
    if (f && !f.disabled) { f.focus({ preventScroll: true }); if (saved.from != null) f.setSelectionRange(saved.from, saved.to); }
  });
  useEffect(() => { // after typed.draw: the text is there again
    const { i, from, to } = field ?? {}, f = root.querySelectorAll(FIELDS)[i];
    field = null;
    if (!f || document.activeElement !== document.body) return;
    f.focus({ preventScroll: true });
    if (from != null) f.setSelectionRange(from, to);
  });
  useEffect(() => taps.draw()); // a draw can repaint a pressed button, or draw its row anew
  useLayoutEffect(() => { if (shortcuts) { const available = shortcutActions(); if (JSON.stringify(available) !== JSON.stringify(shortcuts)) update({ shortcuts: available }); } }, [shortcuts, home, track, backlogs, width, route, open, gone, lostTrack]);
  const dialog = dialogOn({ confirm, box, shortcuts, route }), filled = !!start, list = isList(base.page) ? base : listRoute(under);
  useEffect(() => { // behind a dialog nothing takes the focus or a tap; the dialog takes the focus when it opens
    root.querySelector("#page").inert = dialog;
    if (startOpen && route.page !== "start") focusBack();
    startOpen = route.page === "start";
    if (boxOpen && !box?.open && !dialog) focusBack();
    boxOpen = !!box?.open;
    if (shortcutsOpen && !shortcuts && !dialog) focusBack();
    shortcutsOpen = !!shortcuts;
    if (removalsOpen && !dialog) focusBack();
    removalsOpen = !!confirm?.list;
    if (confirm) root.querySelector(".dlg:not(.upd) .line [data-close]").focus(); // the Update box is drawn before it
    else if (dialog && !root.querySelector(".dlg").contains(document.activeElement)) (root.querySelector(".dlg [data-first]") ?? root.querySelector(".dlg [data-close]")).focus(); // Start's text box, else what closes the dialog
    if (dialog && filled) root.querySelector(".wis [aria-pressed=true]")?.scrollIntoView({ block: "nearest" }); // the issue it was opened for
  }, [confirm, dialog, route.page, filled, dlgFailed, box?.open, box?.phase, shortcuts]); // a link that was tapped in a dialog can go with its part
  useEffect(() => { root.querySelector(".wbad")?.scrollIntoView({ block: "nearest" }); }, [said]); // a refusal can be about a question that is not on a phone's screen
  // #page stays the same element when Home's first data replaces Loading: else Preact moves the dialog after it, and a field that is moved loses the focus.
  const data = shellKey && state.shell?.key === shellKey ? { ...track, pane: state.shell } : track;
  const open1 = at && { route: base, frame: frameOf(base, width), under, screen, data, opened: !!chatOpen, low, kept: gone ? [...typed.of(at.path), chatDrafts.get(at.path)].filter(Boolean) : [], onToast: say, onChanged: () => load(true) };
  const chrome = { home, backlogs, theme: themeNow(), rail: railNow(), width };
  return html`<div id="page">${general ? html`<${Assistant} ...${chrome} chat=${assistant} onToast=${say} onChanged=${loadAssistant} />` : html`<${Lists} ...${chrome} at=${place} find=${findOf(list)} failed=${lost} open=${open} track=${open1} />`}</div>
    <${Toasts} list=${toasts} />${(pending || pendingTrack) && !dialog ? html`<button type="button" id="newdata" class="pill" onClick=${() => update({ ...(pending ? { home: pending, pending: null } : {}), ...(pendingTrack ? { track: pendingTrack, pendingTrack: null } : {}) })}>New data</button>` : null}
    ${route.page === "start" ? html`<${Start} data=${start} pick=${pick} failed=${dlgFailed} retry=${hrefOf(route)} said=${said} form=${startKey(route.params)} draft=${!!route.params.draft} />` : null}${box?.open ? html`<${UpdateBox} box=${box} back=${hrefOf(route)} />` : null}${confirm ? html`<${Confirm} confirm=${confirm} back=${hrefOf(route)} />` : null}${shortcuts ? html`<${Shortcuts} available=${shortcuts} back=${hrefOf(route)} />` : null}`;
}

if (state.route) { update({}); render(html`<${App} />`, root); } // update: the title
else location.replace("/");
