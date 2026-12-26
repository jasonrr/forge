// The small motions of Home. Each explains one thing: what went where, what changed, what opened. They run on elements that are already drawn in their end state (Element.animate, only transform and opacity), so nothing waits for one, and a browser that asks for no motion shows the same without them.
// look: what is on the screen before a draw. play: after it, the motions from there to what is on the screen now. main.js calls the one in update() and the other in a layout effect; the first draw has nothing before it, so nothing moves then.
const EASE = "cubic-bezier(.2,0,0,1)";
export const TIME = { move: 220, change: 160 }; // ms, both under 250

// was, now: { place, rows: Map of a row's key -> { group, left, top } }. The rows that go to a new place, each with the way back to its old one. Only at the same address and width, when a row changed its group or its column, or while rows still move (moving: they go on from where they are): a sort, a filter or a resize just draws.
export function movesOf(was, now, moving) {
  if (was.place !== now.place || (!moving && ![...now.rows].some(([key, r]) => was.rows.has(key) && was.rows.get(key).group !== r.group))) return [];
  return [...now.rows].flatMap(([key, r]) => { const w = was.rows.get(key), x = w ? w.left - r.left : 0, y = w ? w.top - r.top : 0; return Math.abs(x) > 0.5 || Math.abs(y) > 0.5 ? [{ key, x, y }] : []; });
}
// The newest bar of an activity strip, as the path data that traceOf gives: the part of its height that was there before, or null when it did not change. A lower bar is a new bucket: the clock went on, and it starts from nothing.
export function grownFrom(was, now) {
  const high = (d) => +(/v(\d+)/.exec(d ?? "")?.[1] ?? 0), a = high(was), b = high(now);
  return a === b || !b ? null : a < b ? a / b : 0;
}

const rowsIn = (root) => new Map([...root.querySelectorAll(".hrow[data-row], .ftok")].map((el) => {
  const { left, top } = el.getBoundingClientRect(), icon = el.querySelector(".hgl"), css = icon && getComputedStyle(icon);
  return [el.dataset.row, { el, group: /\bg-\w+/.exec(el.className)?.[0] + (el.dataset.column ?? ""), left, top, icon, was: icon?.cloneNode(true), at: icon?.getBoundingClientRect(), style: css && { width: css.width, height: css.height, color: css.color }, bar: el.querySelector(".x-now")?.getAttribute("d") }];
}));
// track: one is drawn, beside the list or alone. peek: it is the one beside the list. leaves: this draw closes it, so a copy is kept (Preact takes the parts out of what it removes), how far its parts are scrolled, and where it stands, if it still slides in; with reduced motion nothing moves, so no copy. dialog: one is open. open: the row whose open part is drawn.
const TOPS = ".tbd, .tpane, .clog";
export const look = (root, place, rows = false, leaves = false) => {
  const peek = root.querySelector(".track.peek"), copied = leaves && peek && !peek.querySelector(".terminal iframe") && !matchMedia("(prefers-reduced-motion:reduce)").matches ? peek : null;
  return { place, rows: rows ? rowsIn(root) : null, track: !!root.querySelector(".track"), peek: !!peek, leaves, copy: copied?.cloneNode(true) ?? null, from: copied ? getComputedStyle(copied).transform : null, tops: copied ? [...copied.querySelectorAll(TOPS)].map((e) => e.scrollTop) : [], dialog: !!root.querySelector(".dlg"), open: root.querySelector(".hopen")?.closest("[data-row]").dataset.row };
};

const run = (el, frames, duration, id) => el.animate(frames, { duration, easing: EASE, id });
// What is gone from the page is drawn once more, over it, for the time of its motion. It takes no tap and no focus.
const ghost = (el, frames) => {
  el.classList.add("ghost"); el.inert = true; el.setAttribute("aria-hidden", "true"); document.body.append(el);
  const gone = () => el.remove();
  run(el, frames, TIME.change, "ghost").finished.then(gone, gone); // it ended, or was cancelled
};
export function play(root, was, place) {
  if (matchMedia("(prefers-reduced-motion:reduce)").matches) return;
  const { peek, dialog, open } = look(root, place), aside = { transform: "translateX(100%)" }, here = { transform: "none" };
  if (peek && !was.peek && !was.track) { // from where its copy stands, if that still slides out
    const old = document.querySelector(".ghost.track"), from = old ? { transform: getComputedStyle(old).transform } : aside;
    old?.remove();
    run(root.querySelector(".track.peek"), [from, here], TIME.move, "peek");
  }
  if (was.copy && !root.querySelector(".track")) { ghost(was.copy, [{ transform: was.from }, aside]); was.copy.querySelectorAll(TOPS).forEach((e, i) => { e.scrollTop = was.tops[i]; }); }
  if (dialog && !was.dialog) { const el = root.querySelector(".dlg"), at = getComputedStyle(el).transform.replace("none", ""); run(el, [{ transform: "translateY(8px) " + at, opacity: 0 }, { transform: at || "none", opacity: 1 }], TIME.change, "dialog"); } // its place is a transform of its own
  if (open !== undefined && open !== was.open) run(root.querySelector(".hopen"), [{ transform: "translateY(-4px)", opacity: 0 }, { transform: "none", opacity: 1 }], TIME.change, "open");
  if (!was.rows) return;
  let moving = false;
  for (const a of document.getAnimations()) if (a.id === "move") a.cancel(), moving = true; // else the end of a row would be measured on its way
  const now = look(root, place, true);
  for (const { key, x, y } of movesOf(was, now, moving)) run(now.rows.get(key).el, [{ transform: `translate(${x}px,${y}px)` }, { transform: "none" }], TIME.move, "move");
  for (const [key, r] of now.rows) {
    const w = was.rows.get(key), from = w ? grownFrom(w.bar, r.bar) : null;
    if (from !== null) for (const bar of r.el.querySelectorAll(".x-now")) run(bar, [{ transform: `scaleY(${from})` }, { transform: "none" }], TIME.change, "grow");
    if (!w?.was || !r.icon || w.was.isEqualNode(r.icon) || was.place !== place) continue;
    run(r.icon, [{ opacity: 0 }, { opacity: 1 }], TIME.change, "icon");
    const at = ({ left, top }) => `translate(${left}px,${top}px)`;
    // Outside its row the copy has none of the row's CSS, so it takes the size and colour that it had there.
    if (w.at.width && w.was.matches("svg")) Object.assign(w.was.style, w.style), ghost(w.was, [{ transform: at(w.at), opacity: 1 }, { transform: at(r.at), opacity: 0 }]);
  }
}
