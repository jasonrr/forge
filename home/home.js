// The script of every page (an ES module): toasts. A sticky toast outlives a load until it is closed; the others go after 6 seconds.
// Every form still works with no script: the toast's close link loads the page again.
export const TOAST_KEY = "forge.toasts";

// The list to store: what is stored plus the sticky toasts shown, no key twice, without the closed key.
export function keep(stored, shown, closedKey) {
  const out = new Map();
  for (const t of [...(Array.isArray(stored) ? stored : []), ...shown.filter((t) => t.sticky)]) if (t.key !== closedKey && !out.has(t.key)) out.set(t.key, t);
  return [...out.values()];
}

// A Reply being typed is never lost to the page's reload: true when a details.reply is open or one of its inputs holds text.
// anyOpen: a reply is open, or an agent menu is open or has a pick (the same selector as live.js's busy: a reload would reset the pick).
export const holdReload = (anyOpen, hasText, live = false) => anyOpen || hasText || live;

// The forge-refresh tag's content ("60" or "60;url=/x") as the wait in ms and the address to load (null: the same one); null for a tag that says no wait.
export function refreshPlan(content) {
  const m = /^(\d+)(?:;url=(.+))?$/.exec(content ?? "");
  return m && +m[1] > 0 ? { ms: +m[1] * 1000, url: m[2] ?? null } : null;
}

// True when every word of q (lower case, split on spaces) is in text; an empty q matches all. A leading # on a word is dropped: data-text holds the bare number.
export const matches = (text, q) => String(q ?? "").toLowerCase().split(" ").map((w) => w.replace(/^#/, "")).filter(Boolean).every((w) => String(text).includes(w));

// The Start button's words: it names the issue picked on the issue tab.
export const startLabel = (issue) => (issue ? "Start on #" + issue : "Start");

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

if (typeof document !== "undefined") {
  document.documentElement.dataset.toasts = "1";
  const box = () => document.getElementById("toasts") ?? document.body.appendChild(Object.assign(document.createElement("div"), { id: "toasts", className: "toasts", ariaLive: "polite" }));
  const read = () => { try { return JSON.parse(sessionStorage.getItem(TOAST_KEY)); } catch { return null; } };
  const write = (list) => { try { sessionStorage.setItem(TOAST_KEY, JSON.stringify(list)); } catch { /* storage refused: the toast still shows */ } };
  const shown = () => [...document.querySelectorAll(".toast")].map((e) => ({ tone: e.classList.contains("t-stop") ? "stop" : "done", title: e.querySelector("b").textContent, text: e.querySelector("p").textContent, sticky: e.dataset.sticky === "1", key: e.dataset.key }));
  const draw = ({ tone, title, text = "", sticky }) => {
    const key = title + text;
    if ([...document.querySelectorAll(".toast")].some((e) => e.dataset.key === key)) return;
    const el = document.createElement("output"), b = document.createElement("b"), p = document.createElement("p"), x = document.createElement("a");
    el.className = "toast t-" + (tone === "stop" ? "stop" : "done");
    el.dataset.sticky = sticky ? "1" : "0";
    el.dataset.key = key;
    b.textContent = title; p.textContent = text;
    x.className = "x"; x.href = ""; x.setAttribute("aria-label", "Close"); x.textContent = "×";
    el.append(b, p, x);
    box().append(el);
    if (!sticky) setTimeout(() => el.remove(), 6000);
  };
  for (const t of read() ?? []) if (t && typeof t.title === "string") draw(t);
  write(keep(read(), shown(), null));
  for (const e of document.querySelectorAll(".toast[data-sticky='0']")) setTimeout(() => e.remove(), 6000);
  document.addEventListener("click", (e) => {
    const x = e.target.closest?.(".toast .x");
    if (!x) return;
    e.preventDefault();
    const t = x.closest(".toast");
    write(keep(read(), [], t.dataset.key));
    t.remove();
  });
  const plan = refreshPlan(document.querySelector("meta[name=forge-refresh]")?.content);
  if (plan) setInterval(() => {
    if (holdReload(!!document.querySelector("details.reply[open], details.menu.pick[open], .pick input:checked"), [...document.querySelectorAll("details.reply input[type=text]")].some((i) => i.value), document.documentElement.dataset.live === "1")) return; // try again on the next tick
    if (plan.url) location.assign(plan.url); else location.reload();
  }, plan.ms);
  document.addEventListener("forge-toast", (e) => { draw(e.detail); write(keep(read(), shown(), null)); });
  const saving = new WeakSet();
  document.addEventListener("submit", async (e) => {
    const form = e.target;
    if (!form.matches?.(".docedit")) return;
    e.preventDefault();
    if (saving.has(form)) return;
    const keys = ["text", "base", "file"], before = keys.map((key) => form.querySelector(`[name=${key}]`).value);
    const data = new URLSearchParams(new FormData(form)), button = form.querySelector("button.primary");
    const toast = (text, tone = "stop") => document.dispatchEvent(new CustomEvent("forge-toast", { detail: { tone, title: "Save needs attention", text, sticky: true } }));
    if (["text", "base"].some((key) => new TextEncoder().encode((data.get(key) ?? "").replaceAll("\r\n", "\n")).length > 1048576)) return toast("The document and its original version must each be at most 1 MiB UTF-8.");
    saving.add(form); button.disabled = true;
    try {
      const response = await fetch(form.action, { method: "POST", body: data, headers: { accept: "application/json" } });
      if (!response.ok) return toast(response.status === 413 ? "The request is too large. Your edit is still here." : "The save could not be completed. Your edit is still here.");
      const result = await response.json();
      if (!result.ok) return toast(result.said);
      if (keys.some((key, i) => form.querySelector(`[name=${key}]`).value !== before[i])) {
        if (keys.slice(1).every((key, i) => form.querySelector(`[name=${key}]`).value === before[i + 1])) form.querySelector("[name=base]").value = before[0];
        return toast(`${result.said} Newer typing remains unsaved.`);
      }
      const location = "/track?" + new URLSearchParams({ repo: data.get("repo"), path: data.get("track"), tab: data.get("tab") });
      if (typeof result.location !== "string" || !result.location.startsWith("/track?") || new URLSearchParams(result.location.slice(7)).toString() !== location.slice(7)) return toast(`${result.said} Open the track to see it.`);
      globalThis.location.assign(location);
    } catch { toast("The save could not be confirmed. Your edit is still here."); }
    finally { saving.delete(form); button.disabled = false; }
  });
  // A [data-filter] box hides each row of its target whose data-text misses the words, and shows the target's .invite when none is left.
  document.addEventListener("input", (e) => {
    const box = e.target.closest?.("[data-filter]"), target = box && document.querySelector(box.dataset.filter);
    if (!target) return;
    let left = 0;
    for (const row of target.querySelectorAll("[data-text]")) { row.hidden = !matches(row.dataset.text, box.value); if (!row.hidden) left++; }
    const invite = target.querySelector(".invite");
    if (invite) invite.hidden = left > 0;
  });
  // Start work: the button names the issue picked on the issue tab.
  const form = document.querySelector("form.start"), go = form?.querySelector("button.primary");
  if (go) {
    const sync = () => { go.textContent = startLabel(form.querySelector("input[name=from]:checked")?.value === "issue" ? form.querySelector("input[name=issue]:checked")?.value : null); };
    form.addEventListener("change", sync);
    sync();
  }
  // Home's keys. The selection is the row's key in sessionStorage, so a load and a live swap keep it.
  if (document.querySelector("[data-home]")) { // Home only (homePage's <main>), also when it loads with no rows and a live swap brings them
    const CUR = "forge.cur";
    const rowEls = () => [...document.querySelectorAll("[data-row]")].filter((e) => !e.closest("details:not([open])")); // a row in the closed Done fold is not walked
    const curKey = () => { try { return sessionStorage.getItem(CUR); } catch { return null; } };
    const mark = (key, moved = false) => { // moved: the person moved the selection; only then is it stored and scrolled to, so a swap that drops the row for a moment does not forget it
      const els = rowEls(), el = els.find((e) => e.dataset.row === key) ?? (key === null ? els[0] : null);
      for (const e of document.querySelectorAll(".cur")) e.classList.remove("cur");
      if (!el) return;
      el.classList.add("cur");
      if (!moved) return;
      try { sessionStorage.setItem(CUR, el.dataset.row); } catch { /* storage refused: the selection lasts until the next load */ }
      el.scrollIntoView({ block: "nearest" });
    };
    // live.js has its own busy() (it also holds a swap for a checked agent pick; keys do not). Same as it, plus an open menu: a field or a menu has the keyboard.
    const busy = () => !!document.querySelector("details.reply[open], details.menu[open]") || [...document.querySelectorAll("input, textarea")].some((f) =>
      f === document.activeElement || (f.value && !["hidden", "radio", "checkbox", "submit"].includes(f.type) && !f.hasAttribute("hidden")));
    mark(curKey());
    document.addEventListener("forge-swap", () => mark(curKey()));
    document.addEventListener("keydown", (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey || busy()) return;
      if (e.key !== "Escape" && e.target.closest?.("a, button, summary, select, [contenteditable]")) return; // a control that has the focus keeps its own Enter and its own keys
      const els = rowEls(), cur = document.querySelector(".cur"), toast = [...document.querySelectorAll(".toast")].at(-1);
      const r = homeKey(e.key, els.map((x) => ({ key: x.dataset.row, lane: x.dataset.lane })), cur?.dataset.row ?? null, { held: e.repeat, toast: !!toast });
      if (!r) return;
      e.preventDefault();
      if (r.cur) mark(r.cur, true);
      if (r.act === "run") cur?.querySelector(".acts form:not([action='/archive']):not([action='/retry']) > button:not(.nokey), .acts > a.btn:not(.icon)")?.click();
      if (r.act === "open") cur?.querySelector(".acts a.icon[target=_blank]")?.click();
      if (r.act === "refresh") document.querySelector("form[action='/refresh'] button")?.click();
      if (r.act === "toast") toast.querySelector(".x").click(); // the click listener above closes it and forgets it
    });
  }
}
