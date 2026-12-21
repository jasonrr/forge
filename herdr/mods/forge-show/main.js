// forge-show: the helper forge's show script calls with `herdr-app do mod.open --name forge-show`. It reads
// ~/.cache/forge/show/request.json, writes Herdr's theme colours where the script can read them, opens each asked
// terminal as a floating window, writes ack.json, then closes itself. It draws nothing, and does nothing under
// `herdr-app check` (which runs init() for real).
// With `props().header` it is instead the header of a remote show window (show.mjs watch): the page title, Show workspace and Close.
import { View, div } from "gpui-kit";
import { h_flex } from "gpui-base";
import { checking, props, openOverlay, closeOverlay, readTextFile, writeTextFile, home, theme, settings, run, hc } from "herdr";
const DIR = `${home()}/.cache/forge/show`;
// writeTextFile(path, text, expected) rejects unless expected is the file's current content (null creates)
const put = async (path, text) => writeTextFile(path, text, await readTextFile(path));
// A remote show window (show.mjs watch): a header block above the local mirror terminal.
const layoutOf = (f) => {
  if (!f.header || typeof f.header !== "object") return { type: "block", content: { terminal: f.terminal } };
  return { id: "root", type: "column", children: [
    { id: "head", type: "block", size: { px: 28 }, content: { mod: "forge-show", props: { header: f.header } } },
    { id: "body", type: "block", content: { terminal: f.terminal } },
  ] };
};
// "yes" while terminal t runs a program whose argv holds every word; "no" once hc says it is gone, finished or
// reused; "unknown" when hc could not say (its machine unreachable). Same rule as show.mjs runs().
const check = async (t, words) => {
  let r;
  try { r = await hc(["get", String(t), "--json"]); } catch { return "unknown"; }
  let g;
  try { g = JSON.parse(r.code === 0 ? r.stdout : r.stderr); } catch { return "unknown"; }
  if (g?.error) return g.error.kind === "not_found" ? "no" : "unknown";
  if (g.exit_code != null || g.finished_ms != null) return "no";
  return g.state === "live" && Array.isArray(g.argv) && words.every((w) => g.argv.includes(w)) ? "yes" : "no";
};
// Close: the remote page first (like closing a local page pane), then the mirror. A machine that cannot be reached
// keeps the window: closing it would strand a hidden page nobody can see.
const endPage = async (h, overlay) => {
  const serve = await check(h.serve, ["serve", h.stem]);
  if (serve === "unknown") return;
  if (serve === "yes" && (await hc(["kill", String(h.serve)])).code !== 0) return;
  if ((await check(h.mirror, ["mirror", h.serve])) === "yes") await hc(["kill", String(h.mirror)]);
  closeOverlay(overlay);
};
export default class ForgeShow extends View {
  init(_p, cx) {
    const h = props()?.header;
    if (h) {
      // A kept window reopens after a restart: its mirror may be gone, or its id reused by another program.
      cx.spawn(async () => { if (!checking() && (await check(h.mirror, ["mirror", h.serve])) === "no") closeOverlay(props().overlay); });
      return;
    }
    cx.spawn(async () => {
      if (checking()) return; // `herdr-app check` runs init() for real: don't act on a stale request.json
      let id = "";
      try {
        const req = JSON.parse((await readTextFile(`${DIR}/request.json`)) ?? "{}");
        id = String(req.id ?? "");
        if (req.theme) {
          try { await put(`${DIR}/theme.json`, JSON.stringify({ key: req.key ?? "", theme: theme(), settings: settings() })); } catch (e) { }
        }
        for (const f of Array.isArray(req.floats) ? req.floats : []) {
          if (typeof f?.terminal !== "string" || typeof f.key !== "string" || !Number.isFinite(f.width) || !Number.isFinite(f.height) || f.width <= 0 || f.height <= 0) continue;
          openOverlay({ kind: "window", key: f.key, keep: f.keep === true, layout: layoutOf(f), width: f.width, height: f.height });
        }
      } catch (e) { /* a bad request draws nothing; the script falls back to its default palette */ }
      try { await put(`${DIR}/ack.json`, JSON.stringify({ id })); } catch (e) { }
      if (props()?.overlay) closeOverlay(props().overlay); // only this overlay, by its captured id (docs/learnings.md, "`props()` read after an await")
    });
  }
  render() {
    const h = props()?.header;
    if (!h) return div();
    const c = theme();
    const button = (id, label, act) => div().id(id).px(8).py(2).rounded_md().text_xs().text_color(c.foreground).cursor_pointer().hover((s) => s.bg(c.hover))
      .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
      .on_click((_e, cx) => { cx.stop_propagation(); const o = props()?.overlay; cx.spawn(async () => { try { await act(o); } catch { } }); })
      .child(label);
    let row = h_flex().size_full().px(10).gap(6).items_center().bg(c.chrome).border_b_1().border_color(c.border)
      .child(div().flex_1().min_w(0).truncate().text_xs().text_color(c.muted).child(String(h.title ?? "")));
    if (typeof h.agent === "string") row = row.child(button("show-workspace", "Show workspace", () => run("agent.focus", { terminal: h.agent })));
    return row.child(button("show-close", "Close", (o) => endPage(h, o)));
  }
}
