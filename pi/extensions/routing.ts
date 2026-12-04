import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

// Single copy of the routing block, shared with hooks/session-start.sh.
// Read at import so a wrong path fails loudly at load, not silently per turn.
// Assumes pi loads this file in place (it does today); a bundler would break the relative path.
const DEV_LOOP_BLOCK = readFileSync(new URL("../../hooks/routing.md", import.meta.url), "utf8").trimEnd();
const SCRIPT = fileURLToPath(new URL("../../hooks/dev-loop.sh", import.meta.url));

// The dev-loop file's text as hooks/dev-loop.sh prints it, the one reader the hook and the skills use too; "" when there is none.
// ponytail: one script run per turn (~50 ms); cache per cwd if it ever shows up in profiles.
export function devLoop(cwd: string): string {
  try {
    return execFileSync("bash", [SCRIPT], { cwd, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"], timeout: 5000 });
  } catch {
    return "";
  }
}

export const routingOn = (text: string): boolean => text.split("\n").includes("routing: on");

// The line the hook adds after the block, only for auto or yolo; "" otherwise.
export function levelLine(text: string): string {
  const level = text.split("\n").find((l) => l.startsWith("decide: "))?.slice("decide: ".length);
  return level === "auto" || level === "yolo" ? `This repository's level is ${level}.` : "";
}

export default function (pi: ExtensionAPI) {
  pi.on("before_agent_start", async (event, ctx) => {
    // Injected every turn (not once per session): pi resets systemPrompt to
    // base before each call, so a once-per-session flag would only ever fire
    // on turn 1. Content-guarded instead, so re-injection is a no-op if pi
    // ever starts accumulating systemPrompt across turns.
    const text = devLoop(ctx.cwd);
    if (!routingOn(text)) return;
    const line = levelLine(text), block = line ? `${DEV_LOOP_BLOCK}\n${line}` : DEV_LOOP_BLOCK;
    // omp passes systemPrompt as string[] blocks, plain pi as a string: append a block, don't join them.
    const blocks: string[] | undefined = Array.isArray(event.systemPrompt) ? (event.systemPrompt as string[]) : undefined;
    if (blocks ? blocks.some((b) => b.includes(DEV_LOOP_BLOCK)) : event.systemPrompt.includes(DEV_LOOP_BLOCK)) return;
    // Framework-free test marker: greppable on stderr in -p mode. Only there —
    // in the interactive TUI, stderr paints over the "Working" line every turn.
    if (!ctx.hasUI) console.error("[loop-routing] dev-loop routing injected");
    return { systemPrompt: blocks ? [...blocks, block] : `${event.systemPrompt}\n\n${block}` };
  });
}
