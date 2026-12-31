// node prototypes/home-push/serve.mjs --port <n> --allow <tailscale login> --origin https://<this machine>.ts.net:<public port> [--dir <folder>]
import { mkdtempSync, realpathSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { serve } from "../../home/server.js";
import { makeApp } from "./app.mjs";

const argv = process.argv.slice(2), arg = (name) => { const i = argv.indexOf(name); return i < 0 ? undefined : argv[i + 1]; };
const port = Number(arg("--port")), allow = arg("--allow"), origin = arg("--origin");
if (!Number.isInteger(port) || port < 1024 || port > 65532 || !allow || !/^https:\/\/[^/]+:\d+$/.test(origin ?? "")) { console.error("usage: serve.mjs --port <n> --allow <login> --origin https://<name>:<port> [--dir <folder>]"); process.exit(2); }
const dir = arg("--dir") ?? mkdtempSync(join(realpathSync(tmpdir()), "home-push-"));
await serve({ port, allow: [allow], origin, app: makeApp({ dir, origin }).app });
console.log(`Test Home: ${origin}/push\nPoint tailscale serve at http://127.0.0.1:${port + 1}\nRecords: ${dir}`);
