import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { execFileSync } from "node:child_process";
import { readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

// Single copy of the routing block, shared with hooks/session-start.sh.
// Read at import so a wrong path fails loudly at load, not silently per turn.
// Assumes pi loads this file in place (it does today); a bundler would break the relative path.
const DEV_LOOP_BLOCK = readFileSync(new URL("../../hooks/routing.md", import.meta.url), "utf8").trimEnd();
const LEVEL = fileURLToPath(new URL("../../hooks/level.sh", import.meta.url));

// Mirrors hooks/session-start.sh: look in cwd first, then its git toplevel; in each,
// .claude/dev-loop.md then the older .claude/tally-dev-loop.md. The first that is a
// regular file (`[ -f ]`) decides alone — an unreadable one means off, never a
// fall-through. null: no such file; "": it could not be read.
function devLoopText(cwd: string): string | null {
  for (const dir of [cwd, gitToplevel(cwd)]) {
    if (!dir) continue;
    for (const name of ["dev-loop.md", "tally-dev-loop.md"]) {
      const p = join(dir, ".claude", name);
      if (!isFile(p)) continue;
      try {
        return readFileSync(p, "utf8");
      } catch {
        return "";
      }
    }
  }
  return null;
}

// A `routing: on` line, exact (no CRLF).
export function routingEnabled(cwd: string): boolean {
  return (devLoopText(cwd) ?? "").split("\n").some((line) => line === "routing: on");
}

// The line the hook adds after the block (docs/decisions/2026-12-01-decide-together.md): the level hooks/level.sh
// prints, named only when it is auto or yolo; "" otherwise.
export function levelLine(cwd: string): string {
  let level = "";
  try {
    level = execFileSync("bash", [LEVEL], { cwd, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
  } catch {} // no level is ask
  return level === "auto" || level === "yolo" ? `This repository's level is ${level}.` : "";
}

// Like `[ -f ]`: any stat error (ENOENT, EACCES on an unsearchable .claude) is just false.
const isFile = (p: string) => {
  try {
    return statSync(p).isFile();
  } catch {
    return false;
  }
};

// ponytail: one git call per turn (~ms); cache per cwd if it ever shows up in profiles.
function gitToplevel(cwd: string): string {
  try {
    return execFileSync("git", ["rev-parse", "--show-toplevel"], { cwd, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"], timeout: 2000 }).replace(/\n+$/, "");
  } catch {
    return "";
  }
}

export default function (pi: ExtensionAPI) {
  pi.on("before_agent_start", async (event, ctx) => {
    // Injected every turn (not once per session): pi resets systemPrompt to
    // base before each call, so a once-per-session flag would only ever fire
    // on turn 1. Content-guarded instead, so re-injection is a no-op if pi
    // ever starts accumulating systemPrompt across turns.
    if (!routingEnabled(ctx.cwd)) return;
    const line = levelLine(ctx.cwd), block = line ? `${DEV_LOOP_BLOCK}\n${line}` : DEV_LOOP_BLOCK;
    // omp passes systemPrompt as string[] blocks, plain pi as a string: append a block, don't join them.
    const blocks: string[] | undefined = Array.isArray(event.systemPrompt) ? (event.systemPrompt as string[]) : undefined;
    if (blocks ? blocks.some((b) => b.includes(DEV_LOOP_BLOCK)) : event.systemPrompt.includes(DEV_LOOP_BLOCK)) return;
    // Framework-free test marker: greppable on stderr in -p mode. Only there —
    // in the interactive TUI, stderr paints over the "Working" line every turn.
    if (!ctx.hasUI) console.error("[loop-routing] dev-loop routing injected");
    return { systemPrompt: blocks ? [...blocks, block] : `${event.systemPrompt}\n\n${block}` };
  });
}
