// forge-open: web Home's "Open agent" reaches this Herdr window (docs/decisions/2026-12-16-p1-give-web-home-a-reliable-cross-machin.md).
// mod.json docks it as a 1 px strip at the bottom of the layout, so Herdr starts it with the window: no tab to show first.
// It draws nothing, and starts no timer under `herdr-app check` (which runs init() for real).
import { View, div } from "gpui-kit";
import { checking, terminals, run, exec } from "herdr";
import { openMarks } from "./marks.js";

const OPEN_LOOK = 1000; // ms between looks for a new forge.open mark: terminals() is in memory, so a look runs no program

export default class ForgeOpen extends View {
  init(_p, cx) {
    this.seen = new Map(); // terminal address -> its last forge.open value (marks.js openMarks)
    if (checking()) return;
    cx.timer.every(OPEN_LOOK, () => this.look()); // a timer and no render: a block that is not repainted does not render, and its timer still runs
  }
  // Show the agent of the newest tap and bring Herdr in front of the browser. open -b is macOS's; where it cannot run, the agent is still shown.
  look() {
    try { // a timer's callback: a throw from Herdr (a terminal that closed, a restart) loses this look only, never the next one
      const r = openMarks(this.seen, terminals()); this.seen = r.seen;
      const address = r.go.at(-1);
      if (!address) return;
      run("agent.focus", { terminal: address });
      exec("open", ["-b", "dev.herdr.app"]).catch(() => {});
    } catch {}
  }
  render() { return div(); }
}
