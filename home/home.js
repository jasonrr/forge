// The script of the Track page and of a confirm page (an ES module): toasts, the reload when there is no stream, and the document save. The app (app/main.js) has its own toasts in the same store. A sticky toast outlives a load until it is closed; the others go after 6 seconds.
// Every form still works with no script: the toast's close link loads the page again.
export const TOAST_KEY = "forge.toasts";

// The list to store: what is stored plus the sticky toasts shown, no key twice, without the closed key.
export function keep(stored, shown, closedKey) {
  const out = new Map();
  for (const t of [...(Array.isArray(stored) ? stored : []), ...shown.filter((t) => t.sticky)]) if (t.key !== closedKey && !out.has(t.key)) out.set(t.key, t);
  return [...out.values()];
}

// A Reply being typed is never lost to the page's reload: true when a details.reply is open or one of its inputs holds text.
// anyOpen: a reply is open, or an agent menu is open (the same selector as live.js's busy).
export const holdReload = (anyOpen, hasText, live = false) => anyOpen || hasText || live;

// The forge-refresh tag's content ("60" or "60;url=/x") as the wait in ms and the address to load (null: the same one); null for a tag that says no wait.
export function refreshPlan(content) {
  const m = /^(\d+)(?:;url=(.+))?$/.exec(content ?? "");
  return m && +m[1] > 0 ? { ms: +m[1] * 1000, url: m[2] ?? null } : null;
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
    if (holdReload(!!document.querySelector("details.reply[open], details.menu.pick[open]"), [...document.querySelectorAll("details.reply input[type=text]")].some((i) => i.value), document.documentElement.dataset.live === "1")) return; // try again on the next tick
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
}
