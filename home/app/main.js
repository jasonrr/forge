// The app in the browser: it draws Home from GET /api/home and sends every form as a POST that answers JSON. The server keeps every rule; logic.js holds the app's own.
import { html, render, useState, useEffect } from "../vendor/htm-preact.mjs";
import { routeOf, hrefOf, homeKey, busy, afterPost } from "./logic.js";
import { Home, Toasts, Confirm } from "./views.js";

const root = document.getElementById("app"), base = location.pathname.startsWith("/app") ? "/app" : "";
const CUR = "forge.cur", TOASTS = "forge.toasts"; // TOASTS is home.js's store too: a sticky toast goes along to a Track page and back until it is closed
const JSON_HEAD = { accept: "application/json" }, UNREACHED = "Could not reach web Home.", MAY_HAVE_RUN = "It may have run: look at Home before you try again.";
const read = (key) => { try { return sessionStorage.getItem(key); } catch { return null; } };
const store = (key, value) => { try { sessionStorage.setItem(key, value); } catch { /* storage refused: it lasts until the next load */ } };
const storedToasts = () => { try { return JSON.parse(read(TOASTS)).filter((t) => typeof t?.title === "string"); } catch { return []; } };
const here = () => routeOf(location.pathname + location.search, base);

// home: the last data drawn. pending: newer data, held while a person types. The listeners read state; draw is App's setter.
let state = { route: here(), home: null, pending: null, confirm: null, toasts: storedToasts() }, draw = () => {};
const update = (patch) => {
  state = { ...state, ...patch };
  if (patch.toasts) store(TOASTS, JSON.stringify(state.toasts.filter((t) => t.sticky)));
  draw(state);
};

const closeToast = (toast) => update({ toasts: state.toasts.filter((t) => t !== toast) });
const say = (t) => {
  const toast = { text: "", ...t, key: t.title + (t.text ?? "") };
  if (state.toasts.some((x) => x.key === toast.key)) return;
  update({ toasts: [...state.toasts, toast] });
  if (!toast.sticky) setTimeout(() => closeToast(toast), 6000);
};

// A field of an answered request -> the text left in it, which holds no new data back; the person who goes back into the field takes it up again (focusin).
const left = new WeakMap();
// menus: which open menus count. New data waits for a Reply and an agent menu (as in live.js); for the keys, any open menu has the keyboard.
const isBusy = (menus) => busy({
  fields: [...root.querySelectorAll("input, textarea")].map((f) => ({ type: f.type, value: f.value, hidden: f.hasAttribute("hidden"), focused: f === document.activeElement, left: left.get(f) })),
  openMenus: root.querySelectorAll(menus).length,
});

// Every fetch takes the next number, and an answer older than the one applied last is dropped. auto: nobody asked for it, so the server keeps its one-time message.
let asked = 0, applied = 0, failed = false, first; // first: the repository the server shows for an address that names none
const repoNow = () => state.route.params.repo ?? first;
const load = async (auto = false) => {
  const n = ++asked, { repo, gone } = state.route.params, q = new URLSearchParams(Object.entries({ repo, gone: auto ? undefined : gone, auto: auto ? "1" : undefined }).filter(([, v]) => v !== undefined));
  let home;
  try {
    const r = await fetch("/api/home?" + q, { headers: JSON_HEAD });
    if (r.status !== 200) throw new Error(r.status);
    home = await r.json();
  } catch {
    if (n > applied) { failed = true; say({ tone: "stop", title: UNREACHED }); }
    return;
  }
  home.toasts.forEach(say); // also from an answer that is dropped: the server gives each message once
  if (n < applied || repo !== state.route.params.repo) return;
  applied = n; failed = false;
  if (!repo) first = home.here?.root;
  const same = state.home && state.home.here?.root === home.here?.root;
  if (home.countKnown || !same) document.title = home.title; // also while a field holds the data back; an unknown count keeps the last title of the same repository
  const held = same && isBusy("details.reply[open], details.menu.pick[open]");
  update(held ? { pending: home, home: { ...state.home, codeChanged: home.codeChanged } } : { home, pending: null });
  if (gone && !auto && state.route.params.gone) { // its toast shows once
    const { gone: _, ...params } = state.route.params, route = { ...state.route, params };
    history.replaceState(null, "", hrefOf(route, base));
    update({ route });
  }
};

let running = null; // the confirm whose POST is on its way: closing it would look like a cancel
const closeConfirm = () => { if (state.confirm !== running) update({ confirm: null }); };
const show = (route) => {
  const moved = route.params.repo !== state.route.params.repo;
  if (moved) update({ route, confirm: null, pending: null }); else { update({ route }); closeConfirm(); }
  if (moved || failed) load(); // failed: the same repository again is a retry
};
// Only Home is the app's yet: the browser loads Backlog and Start, the server's own pages.
const go = (route) => {
  if (route.page !== "home") return location.assign(hrefOf(route));
  const href = hrefOf(route, base);
  if (href !== hrefOf(state.route, base)) history.pushState(null, "", href);
  show(route);
};

// The network cannot tell a POST that never left from one whose answer was lost.
const send = async (action, body) => {
  let title = UNREACHED;
  try {
    const r = await fetch(action, { method: "POST", headers: JSON_HEAD, body });
    title = "That failed.";
    if (r.status === 200 && r.headers.get("content-type")?.startsWith("application/json")) return await r.json();
  } catch { /* said below */ }
  return { ok: false, toast: { tone: "stop", title, text: MAY_HAVE_RUN, sticky: true } };
};

const fieldsOf = (el) => [...el.querySelectorAll("input:not([type=hidden]), textarea")];
const onSubmit = async (e) => {
  const form = e.target, by = e.submitter, body = new URLSearchParams(new FormData(form)), action = form.getAttribute("action"); // getAttribute: a field named "action" would hide form.action
  e.preventDefault();
  if (by?.name) body.append(by.name, by.value);
  const from = repoNow(), confirm = form.closest(".dlg") ? state.confirm : null, request = confirm ? confirm.request : form.closest(".rq");
  if (!body.has("repo") || action === "/refresh") body.set("repo", from ?? ""); // Refresh is for the address's repository, also when its data did not load
  const sent = fieldsOf(form).map((f) => [f, f.value, f.checked]), buttons = [...form.querySelectorAll("button:not(:disabled)")];
  for (const b of buttons) b.disabled = true;
  if (confirm) running = confirm;
  const result = await send(action, body);
  if (confirm && running === confirm) running = null;
  for (const b of buttons) b.disabled = false;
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
  const next = afterPost(result, state.route, repoNow() !== from);
  if (next.confirm) update({ confirm: { ...next.confirm, request } });
  else if (confirm && state.confirm === confirm) update({ confirm: null });
  if (next.toast) say(next.toast);
  if (next.leave) return location.assign(next.leave);
  // The repository on screen needs no new address, only new data.
  if (next.go && (next.go.page !== "home" || (next.go.params.repo ?? repoNow()) !== repoNow())) return go(next.go);
  if (next.reload) load();
};

const onClick = (e) => {
  if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  const a = e.target.closest("a");
  if (!a || a.target || a.origin !== location.origin) return;
  if (a.matches(".toast .x")) { e.preventDefault(); return closeToast(state.toasts.find((t) => t.key === a.closest(".toast").dataset.key)); }
  if (a.hasAttribute("data-close")) { e.preventDefault(); return closeConfirm(); }
  const route = routeOf(a.pathname + a.search, base);
  if (route?.page !== "home") return;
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
  if (state.confirm) { if (e.key === "Escape") { e.preventDefault(); closeConfirm(); } return; }
  if (state.route.page !== "home" || isBusy("details.reply[open], details.menu[open]")) return;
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

let live = null; // the open stream, or null

function App() {
  const [{ route, home, pending, confirm, toasts }, set] = useState(state);
  const repo = home && (home.here?.root ?? ""); // null until Home has loaded once
  useEffect(() => {
    draw = set;
    root.addEventListener("submit", onSubmit);
    root.addEventListener("click", onClick);
    root.addEventListener("focusin", (e) => left.delete(e.target));
    document.addEventListener("keydown", onKey);
    addEventListener("popstate", () => { const to = here(); if (to?.page === "home") show(to); else location.reload(); });
    setInterval(() => { if (failed || live?.readyState !== EventSource.OPEN) load(true); }, 60000);
    for (const t of state.toasts) if (!t.sticky) setTimeout(() => closeToast(t), 6000);
    load();
  }, []);
  useEffect(() => {
    if (repo === null) return;
    const es = live = new EventSource("/events?" + (repo ? "repo=" + encodeURIComponent(repo) + "&" : "") + "at=home");
    let opened = false;
    es.addEventListener("open", () => { if (opened) load(true); opened = true; }); // again after a break: what changed meanwhile was not said
    es.addEventListener("changed", () => load(true));
    return () => es.close();
  }, [repo]);
  useEffect(() => { if (home) mark(read(CUR)); }); // each draw can bring, drop or repaint the row
  useEffect(() => { // behind a confirm nothing takes the focus or a tap
    for (const e of root.querySelectorAll(":scope > header, :scope > main")) e.inert = !!confirm;
    if (confirm) root.querySelector(".dlg .line [data-close]").focus();
  }, [confirm]);
  return html`${home ? html`<${Home} home=${home} base=${base} />` : html`<header class="bar"><h1>Forge</h1></header><main data-home><p class="note">Loading…</p></main>`}
    <${Toasts} list=${toasts} />${pending && !confirm ? html`<button type="button" id="newdata" class="pill" onClick=${() => update({ home: state.pending, pending: null })}>New data</button>` : null}
    ${confirm ? html`<${Confirm} confirm=${confirm} back=${hrefOf(route, base)} />` : null}`;
}

// An address the app does not draw yet (/app/backlog, /app/start) goes to the server's own page.
if (state.route?.page === "home") render(html`<${App} />`, root);
else location.replace(state.route ? hrefOf(state.route) : "/");
