// launchd keeps its loaded arguments across kickstart. Read the installed arguments on each launch.
import { createServer } from "node:net";
import { isDeepStrictEqual } from "node:util";

const plist = (home) => home + "/Library/LaunchAgents/com.forge.home.plist";
const refuse = (message) => { throw Object.assign(new Error(message), { publicMessage: message }); };
export async function installedArgs(exec, home) {
  const r = await exec("plutil", ["-extract", "ProgramArguments", "json", "-o", "-", plist(home)]);
  if (r.code) refuse("Couldn’t read the installed Home service.");
  return JSON.parse(r.stdout);
}

const tailPorts = ({ port, allow }) => allow.length ? [port + 1, port + 3] : [];
const loopback = (p) => "http://127.0.0.1:" + p;
const ports = (s) => [s.port, s.port + 2, ...tailPorts(s)];
async function checkPort(port) {
  const server = createServer();
  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(port, "127.0.0.1", () => server.close(resolve));
  }).catch(() => refuse("One of the new Home ports is already in use. Choose another port."));
}

function argumentsFor({ port, allow, links, name, multiplexer }, linksOf) {
  if (!Number.isInteger(port) || port < 1 || port > 65532 || (allow.length && [440, 442].includes(port))) refuse("Choose a local port from 1 to 65532 that leaves room for the release page.");
  if (!["relay", "herdr-app"].includes(multiplexer)) refuse("Choose where to start work.");
  if (!Array.isArray(allow) || allow.some((v) => typeof v !== "string" || !/^[^,\s@*]+@[^,\s@*]+$/.test(v))) refuse("Enter the Tailscale accounts that may open Home.");
  if (typeof name !== "string" || ((name || allow.length) && (name.length > 253 || !name.split(".").every((part) => /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/i.test(part))))) refuse("Enter this machine’s Tailscale hostname.");
  const argv = ["--port", String(port), "--multiplexer", multiplexer];
  for (const link of links) {
    if (typeof link.name !== "string" || link.name.includes("=") || typeof link.url !== "string") refuse("Check the names and addresses of the links.");
    argv.push("--link", link.name + "=" + link.url);
  }
  try { linksOf(argv); } catch { refuse("Each Home needs a name and an HTTP or HTTPS address without credentials."); }
  if (allow.length) argv.push("--allow", allow.join(","), "--origin", "https://" + name + ":" + (port + 1));
  else if (name) argv.push("--name", name);
  return argv;
}

async function forwards(exec, current, next) {
  const from = tailPorts(current), to = tailPorts(next);
  if (!from.length && !to.length) return [];
  if (to.length) {
    const status = await exec("tailscale", ["status", "--json"]).catch(() => null);
    if (status?.code !== 0 || JSON.parse(status.stdout).Self?.DNSName?.replace(/\.$/, "") !== next.name) refuse("Use this machine’s Tailscale hostname. Check that Tailscale is running.");
  }
  const r = await exec("tailscale", ["serve", "status", "--json"]).catch(() => null);
  if (r?.code !== 0) refuse("Couldn’t check Tailscale Serve. Check that Tailscale is running.");
  const { TCP, Web, AllowFunnel } = JSON.parse(r.stdout);
  const changes = [];
  for (const p of new Set([...from, ...to])) {
    const keys = Object.keys(Web ?? {}).filter((k) => k.endsWith(":" + p));
    if (!TCP?.[p] && !keys.length) {
      if (to.includes(p)) changes.push([p, true]);
      continue;
    }
    // Removing a port removes every path on it. Only touch Home's sole loopback forward.
    const key = current.name + ":" + p;
    if (!from.includes(p) || !TCP?.[p]?.HTTPS || AllowFunnel?.[key] || keys.length !== 1 || keys[0] !== key ||
        !isDeepStrictEqual(Web[key].Handlers, { "/": { Proxy: loopback(p) } })) refuse("Another service uses a Tailscale port. Its settings were left in place.");
    if (!to.includes(p)) changes.push([p, false]);
  }
  return changes;
}

export async function saveInstalled(A, current, { previous, service }, linksOf, probe = checkPort) {
  if (!current.enabled) refuse(current.off);
  if (!isDeepStrictEqual(previous, current)) throw Object.assign(new Error("Home settings changed."), { code: "STALE" });
  const argv = argumentsFor(service, linksOf), exec = A.exec;
  // An open app page keeps its origin across a restart, including on Tailscale.
  if ((service.port & 2) !== (current.port & 2)) {
    const next = current.port + 4;
    const example = next > 65532 || [440, 442].includes(next) ? current.port - 4 : next;
    refuse("Keep the app and release page on separate origins. Try port " + example + ".");
  }
  const args = await installedArgs(exec, A.home());
  const arg = (k) => args.includes(k) ? args[args.indexOf(k) + 1] : "";
  if (Number(arg("--port")) !== current.port || (arg("--multiplexer") || "herdr-app") !== current.multiplexer ||
      arg("--allow") !== current.allow.join(",") || !isDeepStrictEqual(linksOf(args), current.links) ||
      (arg("--origin") ? new URL(arg("--origin")).hostname : arg("--name")) !== current.name) refuse("The installed service changed. Restart Home before saving.");
  for (const p of ports(service)) if (!ports(current).includes(p)) await probe(p);
  const changes = await forwards(exec, current, service);
  const toggle = async (p, on) => {
    const r = await exec("tailscale", ["serve", ...(on ? ["--bg"] : []), "--https=" + p, on ? loopback(p) : "off"]);
    if (r.code) refuse("Couldn’t change Tailscale Serve.");
  };
  const applied = [];
  try {
    for (const [p, on] of changes) { await toggle(p, on); applied.push([p, !on]); }
    const r = await exec("plutil", ["-replace", "ProgramArguments", "-json", JSON.stringify([...args.slice(0, 2), ...argv]), plist(A.home())]);
    if (r.code) refuse("Couldn’t update the installed service.");
  } catch {
    const failures = [];
    for (const change of applied.reverse()) await toggle(...change).catch(() => failures.push(change));
    refuse(failures.length ? "Home didn’t restart. Check both Tailscale forwards before trying again." : "Couldn’t change the installed service. Home didn’t restart.");
  }
  return loopback(service.port);
}
