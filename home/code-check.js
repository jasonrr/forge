import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

export function codeChecker(root) {
  const snapshot = () => {
    const files = [];
    const walk = (dir) => {
      for (const entry of readdirSync(join(root, dir), { withFileTypes: true })) {
        const path = join(dir, entry.name);
        if (entry.isDirectory()) walk(path);
        else if (entry.isFile() && !entry.name.endsWith(".test.js") && entry.name !== "AGENTS.md" && !(dir === join("home", "docs") && entry.name.endsWith(".md"))) files.push(path);
      }
    };
    walk("home");
    files.push("hooks/dev-loop.sh");
    return JSON.stringify(files.sort().map((path) => [path, readFileSync(join(root, path)).toString("base64")]));
  };
  let baseline;
  try { baseline = snapshot(); } catch { return () => true; }
  return () => { try { return snapshot() !== baseline; } catch { return true; } };
}

export const codeChanged = codeChecker(fileURLToPath(new URL("..", import.meta.url)));
