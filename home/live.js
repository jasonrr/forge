// A page follows GET /events: on "changed" it gets itself again and swaps <main> in place (on the Chat tab, which has its own stream, only the rail and the tab bar). Without it the page loads itself again each minute (home.js).
const tag = document.querySelector("meta[name=forge-events]");
if (tag && typeof EventSource !== "undefined") {
  const es = new EventSource(tag.content), newdata = document.getElementById("newdata");
  let opened = false;
  es.addEventListener("open", () => { document.documentElement.dataset.live = "1"; if (opened) swap(); opened = true; }); // the 60 s reload stops
  es.addEventListener("error", () => { if (es.readyState === 2) delete document.documentElement.dataset.live; }); // closed for good: the reload runs again; else the browser connects again by itself
  // A field being typed in is never lost to a swap.
  // an open agent menu is lost to a swap, as typed text is; home.js has its own busy for the keys
  const busy = () => !!document.querySelector("details.reply[open]") || !!document.querySelector("details.menu.pick[open]") || [...document.querySelectorAll("input, textarea")].some((f) =>
    f === document.activeElement || (f.value && !["hidden", "radio", "checkbox", "submit"].includes(f.type) && !f.hasAttribute("hidden")));
  const SCROLLERS = ".tpane, .twork, [data-scroll]";
  // A reload would empty a field being typed in: hold and show the pill instead, unless the person asked for the new data.
  const reload = (force) => { if (!force && busy()) newdata.hidden = false; else location.reload(); };
  const once = async (force) => {
    const url = new URL(location.href);
    url.searchParams.set("auto", "1");
    const response = await fetch(url, { headers: { accept: "text/html" } });
    if (!response.ok || new URL(response.url).pathname !== location.pathname) return reload(force); // a redirect: the track is gone
    const fresh = new DOMParser().parseFromString(await response.text(), "text/html");
    if (!fresh.querySelector("meta[name=forge-count][content=unknown]")) document.title = fresh.title; // the count is known also while a field holds the swap back; an unknown count keeps the last title
    const warning = document.querySelector("[data-code-warning]"), nextWarning = fresh.querySelector("[data-code-warning]");
    if (warning && nextWarning) { warning.innerHTML = nextWarning.innerHTML; warning.hidden = nextWarning.hidden; }
    if (!force && busy()) { newdata.hidden = false; return; } // typing began during the fetch: hold, as on changed
    const pairs = (new URLSearchParams(location.search).get("tab") === "chat" ? ["aside.rail", "nav.tabs"] : ["main"]).map((s) => [document.querySelector(s), fresh.querySelector(s)]);
    if (pairs.some(([a, b]) => !a || !b)) return reload(force);
    for (const [old, next] of pairs) {
      const top = old.scrollTop, scrolls = [...old.querySelectorAll(SCROLLERS)].map((e) => e.scrollTop);
      const opened = [...old.querySelectorAll("details")].flatMap((d, i) => (d.open ? [i] : []));
      old.innerHTML = next.innerHTML;
      const ds = [...old.querySelectorAll("details")];
      for (const i of opened) if (ds[i]) ds[i].open = true;
      [...old.querySelectorAll(SCROLLERS)].forEach((e, i) => { if (i < scrolls.length) e.scrollTop = scrolls[i]; });
      old.scrollTop = top;
    }
    newdata.hidden = true;
    document.dispatchEvent(new Event("forge-swap")); // home.js puts the key selection back
  };
  let swapping = false, more = false;
  const swap = async (force = false) => { // force: the person asked for it (the pill)
    if (swapping) { more = true; return; } // one more after this one, however many came
    swapping = true;
    try {
      do { more = false; await once(force); } while (more);
    } catch { reload(force); } finally { swapping = false; }
  };
  es.addEventListener("changed", () => { swap(); }); // once() holds the swap back while a field is busy, after it has set the title
  newdata.addEventListener("click", () => {
    if (document.querySelector("[data-keep]") && !confirm("Your text is not saved. Load the new data and lose it?")) return;
    swap(true);
  });
}
