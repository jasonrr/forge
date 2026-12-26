// A name belongs to the worktree's run, even when its HEAD moves. The multiplexer keeps the shell alive.
import { resolve } from "node:path";
import { parseWorktrees, unavailable } from "./model.js";

const ownsTree = (it) => it.run?.worktreeOwn && it.run.worktree === it.path;

export async function terminalFor(A, it) {
  if (!it?.path || !it.root || it.on || it.worktreeUnavailable || unavailable(it.run)) return { why: "This worktree is unavailable." };
  const id = [it.root, it.path, it.run?.card ?? null];
  if (ownsTree(it)) id.push(null);
  else {
    const directory = await A.directoryId(it.path).catch(() => null);
    if (!directory) return { why: "This worktree is unavailable." };
    id.push(it.branch, directory);
  }
  return { key: A.digest(JSON.stringify(id)) };
}

function result(r) {
  let data;
  try { data = JSON.parse(r.stdout || r.stderr); } catch { throw new Error(r.stderr?.trim() || "The terminal did not answer."); }
  if (r.code || data.error) throw Object.assign(new Error(data.error?.message || "The terminal refused."), { kind: data.error?.kind });
  return data;
}

async function desktop(exec, name, path) {
  const found = await exec("hc", ["get", name]);
  let live;
  try { live = result(found); } catch (e) {
    if (found.code !== 3 || e.kind !== "not_found") throw e;
    live = result(await exec("hc", ["run", "--bg", "--rm", "--no-notify", "--no-parent", "--name", name, "--cwd", path]));
  }
  if (live.name !== name || live.state !== "live") throw new Error("Herdr did not confirm the shell.");
}

async function tmux(exec, name, path) {
  // ttyd uses the default socket even when Home runs inside a different tmux server.
  const run = (...args) => exec("env", ["-u", "TMUX", "-u", "TMUX_TMPDIR", "tmux", "-L", "default", ...args]);
  const found = await run("has-session", "-t", "=" + name);
  if (!found.code) return;
  // tmux expands formats in -c, including #S in a literal directory name.
  const start = await run("new-session", "-d", "-s", name, "-c", path.replaceAll("#", "##"));
  if (start.code) throw new Error(start.stderr.trim() || "tmux could not start the shell.");
}

async function workspace(exec, name, path) {
  const run = async (...args) => result(await exec("herdr", ["workspace", ...args])).result;
  const { workspaces } = await run("list");
  if (workspaces.some((w) => w.label === name)) return;
  const created = await run("create", "--cwd", path, "--label", name, "--no-focus");
  if (!created.workspace?.workspace_id) throw new Error("Herdr did not confirm the workspace.");
}

export async function openShell(A, it, key, origins) {
  const mux = [A.terminal()?.name, "herdr-app", "tmux", "herdr"].find((m) => origins.has(m));
  if (!mux) return { ok: false, why: "Set up the browser terminal with scripts/install.sh, then reload this page." };
  const git = await A.exec("git", ["worktree", "list", "--porcelain"], { cwd: it.root });
  const tree = !git.code && parseWorktrees(git.stdout).find((w) => !w.main && w.path === it.path);
  if (!tree || (!ownsTree(it) && (tree.branch ?? "(detached)") !== it.branch)) return { ok: false, why: "This worktree changed or is unavailable. Reopen the track." };
  // Git can retain a registration after an ordinary folder or another checkout takes its place.
  const exec = (cmd, args) => A.exec(cmd, args, { cwd: it.path });
  const checkout = await exec("git", ["rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir", "--absolute-git-dir"]);
  const [top, common, admin] = checkout.stdout.split("\n");
  const replaced = { ok: false, why: "This folder is no longer the track’s worktree." };
  if (checkout.code || top !== it.path || common?.replace(/\/\.git$/, "") !== it.root || !admin) return replaced;
  // Two folders swapped within one repository still share the same common directory.
  const backlink = await A.readText(admin + "/gitdir", null, 8192).catch(() => "");
  if (resolve(admin, backlink.trimEnd()) !== it.path + "/.git") return replaced;
  const name = "forge-" + key.slice(0, 16), url = new URL(origins.get(mux));
  if (mux === "herdr") {
    await workspace(exec, name, it.path);
    return { ok: true, url: url.href, hint: "Pick the workspace " + name + " in Herdr." };
  }
  await (mux === "tmux" ? tmux : desktop)(exec, name, it.path);
  url.searchParams.set("arg", mux === "tmux" ? "=" + name : name);
  return { ok: true, url: url.href };
}
