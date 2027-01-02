import { html, render, useState, useEffect, useRef } from "../vendor/htm-preact.mjs";
import { Icon } from "./views.js";
import { themeOf } from "./logic.js";
import { REPO_ICONS, iconByName, addArt, isRepoIcon } from "./icons.js";

const general = { agents: "Agents & models", github: "GitHub & approvals", folders: "Folders & branches", sandbox: "Sandbox", home: "Home" };
const tabs = { hooks: "Hooks & skills", models: "Models & review", branch: "Branch & setup", release: "Merge & release" };
const agents = { claude: "Claude Code", codex: "Codex", pi: "pi", omp: "omp" };
const multiplexers = { "herdr-core": "Herdr desktop", herdr: "Herdr terminal", orca: "Orca", tmux: "tmux", rex: "Rex", relay: "In Forge (Full access only)" };
const modes = { ask: "Ask · Check each decision", auto: "Auto · Ask before merging", yolo: "Yolo · Merge after review" };
const approvals = {
  ask: "The agent checks with you before making decisions. You choose when to merge.",
  auto: "You approve the design. The agent makes routine decisions and waits for you to merge.",
  yolo: "You approve the design. The agent makes routine decisions and merges the pull request once tests and review pass.",
};
const policy = ["merge_rule", "merge_paths", "review_rule", "deploy_branch", "release_rule", "live_check", "rollback_rule"];
const url = (params) => "/settings?" + new URLSearchParams(params);
const repoUrl = (repo, tab = "hooks") => url({ repo, tab });
const last = (path) => path.split("/").pop();
const equal = (a, b) => JSON.stringify(a) === JSON.stringify(b);
export const changed = (before, draft) => Object.fromEntries(Object.entries(draft).filter(([key, value]) => !equal(before[key], value)));
export const modelChanges = (values) => Object.entries(values).filter(([key]) => ["start-harness", "start-place", "codex-models", "pi-models", "omp-models"].includes(key));
export const personalPreview = (before, changes) => Object.entries(before).filter(([key, value]) => value && !(key in changes));
export const initialHooks = (repo) => repo?.configured ? repo.values : { ...repo?.values, tracking: "on", routing: "off", mode: "ask", "build-with": "full-access" };
const defaultPrefix = "muster/";
const hookKeys = ["tracking", "routing", "mode", "build-with"];
const entries = (list) => Object.fromEntries(list.map((pair) => pair.split("=").map((s) => s.trim())));
const lines = (s) => s.split("\n").map((v) => v.trim()).filter(Boolean);
const note = (text) => html`<div class="snote">${text}</div>`;
const button = (label, click, primary = false, off = false) => html`<button type="button" class=${primary ? "hb pri" : "hb key"} disabled=${off} onClick=${click}>${label}</button>`;
const link = (href, text) => html`<a class="hb key" href=${href}>${text}</a>`;
const requestLink = (pr) => /^https:\/\/github\.com\//.test(pr) && html`<a href=${pr} target="_blank" rel="noreferrer">View pull request ↗</a>`;
const choice = (title, hint, checked, set, radio) => html`<label class="schoice">
  <input type=${radio ? "radio" : "checkbox"} name=${radio} checked=${checked} onChange=${(e) => set(e.target.checked)} />
  <span><b>${title}</b><small>${hint}</small></span></label>`;
const field = (title, hint, value, set, options, props = {}) => {
  const base = { "aria-label": title, value: value ?? "", onInput: (e) => set(e.target.value), ...props };
  return html`<label class="setting"><span>${title}<small>${hint}</small></span>
    ${options === "long" ? html`<textarea rows="3" ...${base} />` :
      options ? html`<select ...${base}>${Object.entries(options).map(([key, name]) => html`<option value=${key}>${name}</option>`)}</select>` :
      html`<input ...${base} />`}</label>`;
};
const navigate = (list, active, href, pick) => html`<nav>${Object.entries(list).map(([key, label]) => html`<a href=${href(key)} onClick=${pick && ((e) => { e.preventDefault(); pick(key); })} aria-current=${key === active ? "page" : null}>${label}</a>`)}</nav>`;

export const setMapping = (text, name, value) => Object.entries({ ...entries(text.split(/\s+/).filter(Boolean)), [name]: value }).filter(([, v]) => v).map(([k, v]) => k + "=" + v).join(" ");

function ModelPicker({ agent, name, value, set, list }) {
  const [custom, setCustom] = useState(false);
  const models = list?.models || [], options = [...new Set([...(value ? [value] : []), ...models])];
  return html`<label class="setting"><span>${name}<small>${list?.error || (list?.loading ? "Reading models…" : "Choose a model or enter one yourself.")}</small></span><span>
    <select aria-label=${agents[agent] + " " + name} value=${custom ? "<custom>" : value || ""} onChange=${(e) => { if (e.target.value === "<custom>") setCustom(true); else { setCustom(false); set(e.target.value); } }}>
      <option value="">Harness default</option>${options.map((model) => html`<option value=${model}>${model}</option>`)}<option value="<custom>">Custom entry</option>
    </select>${custom && html`<input aria-label=${agents[agent] + " " + name + " custom"} value=${value || ""} onInput=${(e) => set(e.target.value)} />`}</span></label>`;
}
function ModelGroup({ agent, values, edit }) {
  const [list, setList] = useState(null), requested = useRef(false), key = agent + "-models";
  async function load() {
    if (requested.current) return;
    requested.current = true;
    setList({ loading: true });
    try {
      const response = await fetch("/api/settings/models?" + new URLSearchParams({ kind: agent }));
      const data = await response.json();
      setList(response.ok && (Array.isArray(data.models) || data.error) ? data : { error: "Models could not be read. Enter a model yourself." });
    } catch { setList({ error: "Models could not be read. Enter a model yourself." }); }
  }
  useEffect(() => { if (agent === "codex") load(); }, []);
  const pairs = entries((values[key] || "").split(/\s+/).filter(Boolean));
  return html`<details open=${agent === "codex"} onToggle=${(e) => { if (e.currentTarget.open) load(); }}><summary>${agents[agent]}</summary>
    ${["haiku", "sonnet", "opus", "fable"].map((name) => html`<${ModelPicker} agent=${agent} name=${name} value=${pairs[name]} list=${list} set=${(s) => edit(key, setMapping(values[key] || "", name, s))} />`)}</details>`;
}

function mappings(values, edit, local) {
  if (local) return ["codex", "pi", "omp"].map((agent) => html`<${ModelGroup} key=${agent} agent=${agent} values=${values} edit=${edit} />`);
  return ["codex", "pi", "omp", ""].map((agent) => {
    const key = "model_names", title = agents[agent] || "Shared model names";
    const pairs = entries(values[key] || []);
    const names = ["haiku", "sonnet", "opus"];
    return html`<details open=${agent === "codex"}><summary>${title}</summary>${names.map((name) => {
      const id = (!agent ? "" : agent + ":") + name;
      const provider = agent === "pi" || agent === "omp";
      const set = (s) => {
        const next = Object.entries({ ...pairs, [id]: s }).filter(([, v]) => v).map(([k, v]) => k + "=" + v);
        edit(key, next);
      };
      return field(name, "", pairs[id], set, null, { "aria-label": title + " " + name, ...(provider && { pattern: "[^/ ]+/[^/ ]+", title: "Enter a provider and model, like openai/gpt-5.4." }) });
    })}</details>`;
  });
}

function lenses(text, edit) {
  const rows = text ? text.split("\n").map((line) => line.replace(/^\s*[-*] /, "").split(/: (.*)/s).slice(0, 2)) : [];
  const save = (list) => edit("lenses", list.map(([a, b]) => "- " + a + ": " + b).join("\n"));
  return html`<h2>What reviewers check</h2><p>Each reviewer checks one part of a change. Forge uses the first three entries in order. Describe what to look for and what should block a merge.</p>
    ${rows.map(([name, body], i) => html`<div>
      ${field("Review name", i + 1 + " of " + rows.length, name, (s) => { rows[i][0] = s; save(rows); }, null, { required: true, pattern: "[^:]+" })}
      ${field(name || "Instructions", "Write the instructions on one line.", body, (s) => { rows[i][1] = s.replace(/\n/g, " "); save(rows); }, "long", { required: true })}
      ${button("Remove review", () => save(rows.filter((_, j) => j !== i)))}</div>`)}
    ${button("＋ Add review", () => save([...rows, ["", ""]]))}`;
}

function bots(list, repos, edit) {
  const save = (bots) => edit("auto_approvers", bots);
  return html`<h2>Bot approvals</h2><p>A bot can start debugging on issues it opens. It must be the last account to apply each of two labels, the approval label and its own bot label.</p>
    ${list.map((bot, i) => {
      const change = (patch) => save(list.map((b, j) => j === i ? { ...bot, ...patch } : b));
      return html`<details open><summary>${bot.login || "New bot"} · ${bot.repos.join(", ")}</summary>
        ${field("GitHub bot account", bot.id ? "Account ID " + bot.id : "Forge checks the account on GitHub.", bot.login, (login) => change({ login, id: undefined }), null, { required: true })}
        ${field("Bot label", "Use a different label from the approval label.", bot.label ?? "automatic-approval", (label) => change({ label }), null, { required: true })}
        <h2>Allowed repos</h2><p>Choose at least one repo.</p>
        ${repos.map(({ slug }) => choice(slug, "", bot.repos.includes(slug), (on) => change({ repos: on ? [...bot.repos, slug] : bot.repos.filter((r) => r !== slug) })))}
        ${button("Remove bot", () => { if (confirm("Remove this bot’s permission to start work on " + (bot.repos.join(", ") || "these repos") + "?")) save(list.filter((_, j) => i !== j)); })}</details>`;
    })}
    ${button("＋ Add bot", () => save([...list, { login: "", repos: [] }]))}`;
}

// The row "Notifications on this device". device: what this browser can do, from deviceOf; note: what the last tap did.
export function deviceOf(push, { origin, manager, permission, phone, standalone }) {
  if (!push) return { why: "Set up access from other devices first (below). A notification needs an address that your devices can open." };
  if (!push.key) return { why: "Home cannot read its notification files on this machine. Its error log says why." };
  if (origin !== push.origin) return { why: "Open Home at its Tailscale address to turn this on. A tap on a notification opens that address.", href: push.origin + "/settings?section=home" };
  if (!manager) return { why: phone && !standalone ? "Add Home to the Home Screen first: tap Share, then Add to Home Screen. Then open it there." : phone ? "This iPhone needs iOS 18.4 or later." : "This browser cannot do this. Use Safari on a Mac, or Home on the Home Screen of an iPhone." };
  if (permission === "denied") return { why: "Safari blocks notifications from Home. Allow them in the device’s settings, under Notifications." };
  return { can: true };
}
// has: the key of the browser's subscription, as bytes; a browser that does not tell it is believed.
export const sameKey = (has, key) => !has || btoa(String.fromCharCode(...new Uint8Array(has))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "") === key;
const SENT = { blind: "Test sent. But Home cannot read what waits for you, so nothing else comes. Update Forge on this machine.", accepted: "Test sent. It can take a few seconds.", gone: "Apple no longer knows this device. Turn it on again.", unsent: "Not sent: Apple could not be reached. Try again.", refused: "Not sent: Apple refused it. Turn this off and on again.", unknown: "Apple did not answer. The test can still come." };
const pushRow = ({ device, on, said, busy }, act) => html`<div class="setting push"><span>Notifications on this device<small>${device.why ?? (on ? "On. To answer, Tailscale must be on. If your Mac also shows iPhone notifications, you can get two."
    : "Get told when an agent asks you something or a pull request is ready to merge. The message shows no code, question or repo name. To answer, Tailscale must be on.")}</small><small role="status">${said}</small></span>
  <span class="sbtns">${device.href ? link(device.href, "Open") : on ? html`${button("Send a test", () => act("test"), false, busy)}${button("Turn off", () => act("off"), false, busy)}` : button("Turn on", () => act("on"), false, busy || !device.can)}</span></div>`;

function machineFields(section, state, v, edit, push) {
  const f = (key, title, hint, options, props) => field(title, hint, v[key], (s) => edit(key, s), options, props);
  const multi = (key, title, hint) => field(title, hint, (v[key] || []).join("\n"), (s) => edit(key, s.split("\n")), "long");
  const { machine, service } = state;
  if (section === "home") {
    const theme = themeOf(document.documentElement.dataset.theme, matchMedia("(prefers-color-scheme:dark)").matches);
    return html`<h2>This browser</h2>
      ${field("Theme", "Other devices keep their own theme.", theme, (s) => {
        document.documentElement.dataset.theme = s;
        try { localStorage.setItem("forge.theme", s); } catch { /* This page only. */ }
      }, { light: "Light", dark: "Dark" })}
      ${push}
      <h2>${machine}</h2>${service.off && note(service.off)}
      <fieldset disabled=${!service.enabled}>
      ${f("multiplexer", "Start work in", "The first choice in Start work when both are available.", { "herdr-app": "Terminal", relay: "In Forge" })}
      <h2>Links to other Homes</h2><p>Show another machine’s work here. Its rows open that machine’s Home in a separate tab. The two machines keep their settings separate.</p>
      ${v.links.map((item, i) => {
        const change = (patch) => edit("links", v.links.map((l, j) => j === i ? { ...item, ...patch } : l));
        return html`<div>${field("Name", "", item.name, (name) => change({ name }), null, { required: true })}
          ${field("Address", "", item.url, (url) => change({ url }), null, { required: true, type: "url" })}
          ${button("Remove link", () => edit("links", v.links.filter((_, j) => j !== i)))}</div>`;
      })}
      ${button("＋ Add link", () => edit("links", [...v.links, { name: "", url: "" }]))}
      <h2>Access from other devices</h2>
      ${f("port", "Local port", "Changing the port changes the address you use to open Home.", null, { type: "number", min: 1, max: 65532, required: true })}
      ${f("name", "Tailscale hostname", "The name of this machine on your network.")}
      ${multi("allow", "Allowed Tailscale accounts", "These users can start agents and change settings. Enter one account per line. Leave empty for local access only.")}
      ${note("Saving server changes restarts Home. Open the new address after the restart. Your agents keep running.")}</fieldset>`;
  }
  if (section === "agents") return html`<p>These defaults apply across repos on ${machine}. Sessions already in progress keep their settings.</p>
    <h2>Agent defaults for automated runs</h2>
    ${f("agent_kind", "Default agent", "Used for work started by GitHub labels. In Home you can pick an agent each time.", agents)}
    ${f("agent_model", "Default model for " + agents[v.agent_kind], "Leave blank to use the model you set in " + agents[v.agent_kind] + ".")}
    ${f("multiplexer", "Terminal multiplexer", "Where automated runs open. A terminal agent that you start in Home opens there too, or in the Herdr app with In Forge. Existing sessions stay where they are.", multiplexers)}
    ${f("coordinator_name", "Name in progress updates", "For example, “Coordinator is reviewing”.")}
    <h2>Models for sandboxed work</h2><p>A plan can specify a model by name. An agent’s own mapping wins over a shared one. Claude Code uses the names directly. For pi and omp, include the provider, for example openai/gpt-5.4.</p>
    ${mappings(v, edit, false)}
    <h2>Assistant</h2>
    <p>Responds to messages and reviews Sandboxed pull requests when they’re ready.</p>
    ${choice("Enable Assistant", "Set up the private provider login in the terminal on " + machine + ".", v.assistant_enabled, (on) => edit("assistant_enabled", on))}
    ${f("assistant_model", "Assistant model", "Enter provider/model, for example openai/gpt-5.4. Forge verifies the model when you enable the assistant or change its model.")}
    <h3>Access</h3><p>These choices apply to Assistant and Sandboxed run chats.</p>
    ${[
      ["runs", "Forge runs", "Read progress, message agents and record reviews."],
      ["project", "Local project", "Read branches, worktrees, changed paths and recent commits for reports."],
      ["github", "GitHub", "Read issues, pull requests and checks for connected repos. Apply issue changes only after you approve them."],
      ["tests", "Local tests", "Run commands in a temporary copy without your logins."],
      ["browser", "Browser", "Test pages in a separate browser profile."],
      ["web", "Public web", "Search and read public pages."],
    ].map(([key, title, hint]) => {
      const access = v.assistant_access || [];
      return choice(title, hint, access.includes(key), (on) => edit("assistant_access", on ? [...access, key] : access.filter((item) => item !== key)));
    })}`;
  if (section === "github") return html`<p>Choose who can start work by adding labels to GitHub issues across your repos.</p><h2>Issue labels</h2>
    ${f("approver_login", "Approver", "Forge checks the GitHub account ID as well as the username.", null, { required: true })}
    ${f("label", "Approval label", "The approver must be the last person to apply this label.")}
    ${f("bug_label", "Bug label", "Approved issues with this label start debugging. Other approved issues wait for a design.")}
    ${bots(v.auto_approvers || [], state.repos, edit)}
    <h2>GitHub account for agent sessions</h2>
    ${f("gh_config_dir", "GitHub CLI configuration folder", "Leave blank to use your account. To use another account for pushes and pull requests, choose its folder containing hosts.yml.")}`;
  if (section === "folders") return html`<p>Paths refer to ${machine}, even when you open Home on another device.</p>
    ${f("clone_root", "Default folder for clones", "Forge looks here for repos without an explicit path. Changing this won’t move any files.")}
    ${f("worktrees", "Folder for new worktrees", "Forge creates a checkout for each new branch. Orca uses its own workspace folder.")}
    ${f("branch_prefix", "Branch prefix for GitHub issues", "Forge appends the issue number, for example fix-issue/42. Reserve this prefix for Forge so cleanup can identify its branches.", null, { placeholder: "Use the default" })}
    ${f("notes_dir", "Production notes folder", "Leave blank to keep notes in the default folder on this machine.")}`;
  const paths = v.sandbox_reads || [];
  return html`<p>These permissions apply to sandboxed work across all repos on ${machine}.</p>
    ${f("srt_bin", "Sandbox runtime", "Enter the command or full path for Anthropic’s sandbox runtime.")}
    <h2>Extra paths agents can read</h2><p>Include only the tools agents need. Use a path like /opt/tools or ~/.local/share/uv.</p>
    ${paths.map((path, i) => html`<div>${field("Path", "", path, (s) => edit("sandbox_reads", paths.with(i, s)), null, { required: true })}
      ${button("Remove path", () => edit("sandbox_reads", paths.filter((_, j) => i !== j)))}</div>`)}
    ${button("＋ Add path", () => edit("sandbox_reads", [...paths, ""]))}
    <h2>Network access</h2>
    ${multi("role_prepare_domains", "Hosts for installing dependencies", "Only the repo’s setup command can reach these hosts. Enter one hostname per line.")}
    ${multi("role_agent_domains", "Model API hosts for pi and omp", "List each hostname without https:// or wildcards. Without a host, these agents can’t reach their models.")}`;
}

export const iconHits = (set, text) => {
  const words = text.toLowerCase().split(/\s+/).filter(Boolean);
  const hits = Object.keys(set).filter((name) => words.every((w) => name.includes(w) || set[name][1].toLowerCase().includes(w)));
  const named = (name) => words.every((w) => name.includes(w));
  return words.length ? [...hits.filter(named), ...hits.filter((n) => !named(n))] : hits;
};
let lucide = null; // every icon, read when a picker opens first
function IconPicker({ path, value, set }) {
  const [open, setOpen] = useState(false), [text, setText] = useState(""), [failed, setFailed] = useState(""), [, drawn] = useState(0);
  const now = isRepoIcon(value) ? value : iconByName(path), hits = lucide && iconHits(lucide, text), search = !!text.trim();
  const read = async () => {
    setFailed("");
    try {
      const r = await fetch("/vendor/lucide.json");
      if (!r.ok) throw new Error("Home answered " + r.status + ".");
      const all = await r.json();
      addArt(Object.fromEntries(Object.entries(all).map(([name, [markup]]) => [name, markup])));
      lucide = all;
      drawn((n) => n + 1);
    } catch (e) { setFailed(e instanceof TypeError ? "Home did not answer." : e.message); }
  };
  const cells = (names) => html`<div class="igrid">${names.map((name) => html`<label key=${name} title=${name}><input type="radio" name="repo-icon" aria-label=${name} checked=${name === value} onChange=${() => set(name)} /><${Icon} name=${name} /></label>`)}</div>`;
  return html`<div class="setting"><span>Repository icon in Home<small>${isRepoIcon(value) ? "Shown beside the repo’s name in Home." : "Chosen from the repo’s name."}</small></span>
      <span class="inow"><${Icon} name=${now} /><b>${now}</b>${button(open ? "Close" : "Change", () => { setOpen(!open); if (!open && !lucide) read(); })}</span></div>
    ${open && html`<div class="ipick" onKeyDown=${(e) => { if (e.key === "Enter" && e.target.tagName === "INPUT") e.preventDefault(); }}>${failed ? html`<div class="snote" role="alert">The icons could not be read. ${failed} ${button("Try again", read)}</div>` : !lucide ? html`<p role="status">Reading the icons…</p>` : html`
      <input type="search" aria-label="Find an icon" placeholder="Find an icon, for example rocket or mail" value=${text} onInput=${(e) => setText(e.target.value)} />
      ${search ? cells(hits) : html`<h3>Used when you choose none</h3>${cells(REPO_ICONS)}<h3>All icons</h3>${cells(hits.filter((n) => !REPO_ICONS.includes(n)))}`}
      <p role="status">${search ? hits.length + (hits.length === 1 ? " icon matches." : " icons match.") : Object.keys(lucide).length + " icons from Lucide."}</p>`}
      ${button("Choose from repo name", () => set("")) /* always there: a button that goes takes the focus with it */}</div>`}`;
}

function hooks(v, edit, setup, path) {
  const mode = v.mode || "ask", access = v["build-with"] || "full-access", model = v["build-model"];
  const codex = entries((v["codex-models"] || "").split(/\s+/))[model];
  return html`<h2>Agent hooks for this repo</h2>
    ${choice("Show agent progress and questions in Home", "Full access agents working in linked worktrees send updates to Home. Turn this off to follow those agents in their sessions instead. The repo stays in Home.", v.tracking === "on", (on) => edit("tracking", on ? "on" : "off"))}
    ${choice("Tell agents when to use Forge skills", "Forge adds instructions to the agent’s prompt. For example, when you report a bug, the agent starts with the debugging skill. With this off, you can still call skills by name or use Start work in Home.", v.routing === "on", (on) => edit("routing", on ? "on" : "off"))}
    <h2>Defaults for Forge skills</h2>
    ${field("When the agent needs your approval", approvals[mode], mode, (s) => edit("mode", s), modes)}
    ${field("Default access", access === "sandboxed" ? "The agent works on a copy with limited network access and no signed-in accounts." : "With full access, the agent can use your tools and signed-in accounts. You can choose a sandbox when you start work.", access, (s) => edit("build-with", s), { "full-access": "Full access", sandboxed: "Sandboxed" })}
    ${!setup && html`${field("Model for new build sessions", codex ? "When you start a separate session to carry out a plan, Codex uses " + codex + " for “" + model + "”." : "This model applies when you start a separate session to carry out a plan.", model, (s) => edit("build-model", s), { "": "Use the default", haiku: "haiku", sonnet: "sonnet", opus: "opus", fable: "fable" })}
      <${IconPicker} path=${path} value=${v.icon} set=${(s) => edit("icon", s)} />`}`;
}

export function repoDefaults(v, edit) {
  return html`<h2>Defaults for Full access</h2>
    ${field("Default harness", "Used when starting Full access work in this repo. A choice you make in Start work is remembered in this browser.", v["start-harness"], (s) => edit("start-harness", s), { "": "Use the default", ...agents })}
    ${field("Full access opens in", "Choose where the agent opens when you start work. A choice you make in Start work is remembered in this browser.", v["start-place"], (s) => edit("start-place", s), { "": "Use the default", terminal: "Terminal", forge: "In Forge" })}`;
}

function repoFields(tab, state, item, v, edit, path) {
  const f = (key, title, hint, options) => field(title, hint, v[key], (s) => edit(key, s), options);
  if (tab === "hooks") return hooks(v, edit, false, path);
  if (tab === "models") return html`${repoDefaults(v, edit)}<h2>Models for Full access sessions</h2>
    <p>Choose the model each harness uses when a Forge skill asks for a model by name. The names haiku, sonnet, opus and fable refer to Claude models. Choose what each other harness uses for them.</p>
    ${mappings(v, edit, true)}${lenses(v.lenses, edit)}`;
  if (tab === "branch") return html`<h2>Local checkout</h2><p>These settings apply to ${state.machine}. Other people using this repo keep their own settings.</p>
    ${f("path", "Repo folder", "Choose an existing clone of " + item.slug + ". Changing this path doesn’t move your files.")}
    ${f("base", "Base branch", "New branches start here and pull requests target this branch. Leave blank for the GitHub default.")}
    <h2>Sandboxed work</h2>
    ${f("role_prepare", "Install dependencies", "Runs once in each new worktree before the agent starts. Network access is limited to the setup hosts in Sandbox.", "long")}
    ${f("reviewer_model", "Model for reviewing a plan’s code changes", "Leave blank to use sonnet. For other harnesses, check the mapping under Agents & models.")}`;
  return html`<p>These rules apply on ${state.machine}. Saving them won’t change the repo’s files.</p>
    <h2>Merging sandboxed work</h2>
    ${f("merge_rule", "Merge a pull request", "Automatic merges require a complete review with no major findings, passing checks and a recommendation to merge. Otherwise Forge asks you.", { "": "Ask me", "by-itself": "Automatically for allowed paths" })}
    ${f("merge_paths", "Paths eligible for automatic merge", "All changed files must match. Separate paths with commas. End folder names with a slash. Avoid allowing workflow changes under .github/.")}
    ${f("review_rule", "Approve on the Merge tap", "For a repository that requires a review. Your Merge tap approves with the login that did not write the pull request, then merges. Needs a bot login.", { "": "Never", "on-tap": "On my Merge tap" })}
    <h2>Releasing merged work</h2>
    ${f("deploy_branch", "Deploy branch", "Choose an existing branch. Leave blank if Forge shouldn’t manage releases.")}
    ${v.deploy_branch && v.deploy_branch === item.base && note("This repo deploys from " + item.base + ". Merging releases the change immediately.")}
    ${f("release_rule", "Move " + (v.deploy_branch || "the deploy branch") + " forward", "Ask me requires your approval. Automatic releases wait for CI and include earlier changes without asking for a code each time. Choose Never to keep Forge from advancing the deploy branch.", { "": "Ask me", "by-itself": "Automatically after CI passes", never: "Never" })}
    ${f("live_check", "Command to verify the live version", "Runs outside the sandbox in an empty folder with your GitHub login. Exit 0 means the expected commit is live. Leave blank to skip verification.", "long")}
    ${f("rollback_rule", "If deployment or verification fails", "Automatic rollback requires a verification command. Forge opens a revert pull request, merges it if checks pass and releases the revert.", { "": "Ask me", "by-itself": "Roll back automatically" })}`;
}

const names = { "start-harness": "Default harness", "start-place": "Full access opens in", mode: "Agent approval", "build-model": "Build model", "build-with": "Default access", tracking: "Show progress in Home", routing: "Choose Forge skills automatically", approver_login: "Approver", label: "Approval label", auto_approvers: "Bot approvals", gh_config_dir: "GitHub CLI folder", agent_kind: "Default agent", agent_model: "Default model", role_prepare: "Install dependencies", allow: "Allowed Tailscale accounts", name: "Tailscale hostname", multiplexer: "Where work opens", links: "Links to other Homes", port: "Local port" };
const titleOf = (key) => names[key] || key[0].toUpperCase() + key.slice(1).replace(/[-_]/g, " ");
export function display(key, value) {
  if (Array.isArray(value)) return value.map((v) => v.login ? v.login + " · " + (v.label || "automatic-approval") + " · " + v.repos.join(", ") : v.url ? v.name + " · " + v.url : v).join("\n") || "None";
  const labels = { "start-harness": agents, "start-place": { terminal: "Terminal", forge: "In Forge" }, mode: modes, agent_kind: agents, multiplexer: { ...multiplexers, "herdr-app": "Terminal" }, "build-with": { "full-access": "Full access", sandboxed: "Sandboxed" } };
  if (key === "review_rule") return value === "on-tap" ? "On my Merge tap" : "Never";
  return labels[key]?.[value] || (key.endsWith("_rule") && ({ "by-itself": "Automatically", never: "Never", "": "Ask me" })[value]) || value || "Use the default";
}
function valuesFor(state, action, item, repo) {
  if (action === "service") return state.service;
  if (action === "repo") return repo.values;
  if (action === "general") return { ...state.values, branch_prefix: state.values.branch_prefix === defaultPrefix ? "" : state.values.branch_prefix };
  const read = (k) => state.values[k]?.find((s) => s.toLowerCase().startsWith(item.slug.toLowerCase() + "="))?.slice(item.slug.length + 1).trim() || "";
  if (action === "checkout") return { path: item.path, base: item.base || "", role_prepare: read("role_prepare"), reviewer_model: read("reviewer_model") };
  return Object.fromEntries(policy.map((k) => [k, k.endsWith("_rule") && read(k) === (k === "review_rule" ? "never" : "ask-me") ? "" : read(k)]));
}
async function api(path, data) {
  try {
    const response = await fetch(path, { headers: { accept: "application/json" }, ...(data && { method: "POST", body: new URLSearchParams({ data: JSON.stringify(data) }) }) });
    const result = await response.json();
    if (response.ok && (result.ok === false || (data ? result.ok : result.version !== undefined))) return result;
  } catch { /* A save may have reached Home. */ }
  return { ok: false, error: "This machine didn’t respond. Check the saved settings before retrying." };
}
const readRepo = (path) => api("/api/settings/repo?" + new URLSearchParams({ path }));
const post = (data) => api("/settings", data);

function settings(root) {
  const query = new URLSearchParams(location.search);
  const path = query.get("repo"), tab = Object.hasOwn(tabs, query.get("tab")) ? query.get("tab") : "hooks";
  let add = query.get("add"), clone = add === "clone";
  let state, section, action, item, repo, before, draft, error, busy, result, review, compare, inspected, first, share;
  let setup = {}, source = { path: query.get("path") || "", slug: "", clone };
  const edited = () => changed(before, draft);
  const railIcon = (name) => { state.icons = { ...state.icons, [path]: isRepoIcon(name) ? name : iconByName(path) }; };
  const dirty = () => !result && before && (Object.keys(edited()).length || share || (action === "add" && (inspected || source.path || source.slug || setup.approver_login !== state.user?.login && setup.approver_login)));
  const guard = (e) => { if (dirty() || busy) { e.preventDefault(); e.returnValue = true; } };
  window.addEventListener("beforeunload", guard);
  function go(href) {
    window.removeEventListener("beforeunload", guard);
    location.assign(href);
  }
  function edit(key, value) {
    draft = { ...draft, [key]: value };
    error = null;
    draw();
  }
  let push = null; // { device, sub, on, said, busy }, on the Home section
  const pushTo = async (what, sub) => {
    const { endpoint, keys } = sub.toJSON();
    try { return await (await fetch("/push/" + what, { method: "POST", headers: { accept: "application/json" }, body: new URLSearchParams({ endpoint, ...keys }) })).json(); } catch { return { ok: false, said: "Home did not answer. Try again." }; }
  };
  const pushSet = (patch) => { push = { ...push, ...patch }; draw(); };
  // A device that this browser still has is given to Home again, so a Home that lost it sends to it.
  async function pushLoad() {
    const phone = /iPhone|iPad/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
    push = { device: deviceOf(state.push, { origin: location.origin, manager: window.pushManager, permission: window.Notification?.permission, phone, standalone: matchMedia("(display-mode:standalone)").matches }), sub: null, on: false, said: "", busy: true };
    if (!push.device.can) return pushSet({ busy: false });
    let sub = await window.pushManager.getSubscription().catch(() => null);
    // Home has another key (its folder was lost): Apple refuses each send to the old one, and a new Turn on needs it gone.
    if (sub && !sameKey(sub.options?.applicationServerKey, state.push.key)) { await sub.unsubscribe().catch(() => {}); sub = null; }
    const r = sub && await pushTo("on", sub);
    pushSet({ sub, on: !!r?.ok, busy: false, said: r && !r.ok ? r.said : "" });
  }
  async function pushAct(what) {
    if (what === "on") {
      let sub;
      const asked = window.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: state.push.key }); // the first thing in the tap: Safari asks for permission here
      pushSet({ busy: true, said: "" });
      try { sub = await asked; } catch (e) {
        const denied = window.Notification?.permission === "denied";
        return pushSet({ busy: false, ...(denied ? { device: deviceOf(state.push, { origin: location.origin, manager: true, permission: "denied" }) } : { said: `Not turned on: ${e.name}` }) });
      }
      const r = await pushTo("on", sub);
      return pushSet({ sub, on: !!r.ok, busy: false, said: r.ok ? "" : r.said });
    }
    pushSet({ busy: true, said: "" });
    const r = await pushTo(what, push.sub);
    if (!r.ok) return pushSet({ busy: false, said: r.said });
    if (what === "off" || r.sent === "gone") { await push.sub.unsubscribe().catch(() => {}); return pushSet({ sub: null, on: false, busy: false, said: what === "off" ? "" : SENT.gone }); }
    pushSet({ busy: false, said: SENT[r.sent] });
  }
  const known = (s) => s.repos.find((r) => r.path === path);
  const short = (s) => s.startsWith(state.home + "/") ? "~" + s.slice(state.home.length) : s;
  const signedIn = () => state.user && html`<p><strong>✓ Signed in to GitHub as ${state.user.login}</strong></p>`;
  async function load() {
    state = await api("/api/settings");
    if (state.error) { error = state; state = null; return draw(); }
    addArt(state.art);
    section = Object.hasOwn(general, query.get("section")) ? query.get("section") : state.exists ? "agents" : state.available ? "add" : "home";
    if (add) section = "add";
    item = known(state);
    if (path) {
      section = "repo";
      action = !item ? "repo" : tab === "release" ? "release" : tab === "branch" ? "checkout" : "repo";
      draw();
      if (action === "repo") {
        repo = await readRepo(path);
        if (repo.error) { error = repo; return draw(); }
        addArt(repo.art);
      }
    } else action = section === "home" ? "service" : section === "add" ? "add" : "general";
    if (action === "add") {
      first = !state.exists;
      setup = { approver_login: state.user?.login || "", multiplexer: state.values.multiplexer || "herdr" };
      before = draft = {};
      if (!first && source.path && !clone) return inspect(source.path);
    } else before = draft = valuesFor(state, action, item, repo);
    draw();
    if (section === "home") pushLoad();
  }
  async function inspect(folder) {
    busy = "Checking GitHub access…";
    error = null;
    draw();
    const r = await post({ action: "inspect", clone, slug: clone ? source.slug : "", path: folder });
    busy = null;
    if (r.error) { error = r; return draw(); }
    inspected = r;
    repo = r.repo;
    before = repo?.values || {};
    draft = initialHooks(repo);
    setup.base = r.base;
    share = false;
    draw(true);
  }
  function scope() {
    if (repo?.shared || (repo?.sharedLenses && "lenses" in edited())) return note(html`<b>These settings apply to everyone using Forge in this repo.</b><br/>Changes apply to sessions started after your pull request merges into ${repo.base}.`);
    return html`<h2>Who uses these hook and skill settings?</h2>
      ${choice("Just me in this checkout", "Git ignores the settings file, so your changes stay on " + state.machine + ".", !share, () => { share = false; draw(); }, "scope")}
      ${choice("Everyone using Forge in this repo", "Open a pull request to share the settings. They take effect when it merges.", !!share, () => { share = true; draw(); }, "scope")}`;
  }
  function switchSource(key) {
    add = key;
    clone = key === "clone";
    source.clone = clone;
    error = null;
    draw();
  }
  function firstFields() {
    return html`
      ${field("GitHub approver", "This account can approve work by applying the agent-ready label. You can change the label in GitHub & approvals.", setup.approver_login, (s) => { setup.approver_login = s; }, null, { required: true })}
      ${field("Terminal multiplexer", "Choose where automated runs open on " + state.machine + ".", setup.multiplexer, (s) => { setup.multiplexer = s; }, multiplexers)}
    `;
  }
  function adding() {
    const machine = state.machine;
    if (first) return html`<h1>Add your first repo</h1><p>Add a repo to see its issues and start work in Home.</p>
      ${firstFields()}
      ${note("You can start work without a release code. Set one in the terminal before approving releases or rollbacks.")}`;
    const found = state.folders.filter((p) => !state.repos.some((r) => r.path === p));
    return html`<h1>Add repo</h1><p>Choose a repo on ${machine} or clone one from GitHub. It will appear in Home as soon as you add it.</p>
      ${inspected ? html`<h2>Set up ${last(inspected.slug)}</h2><p>${inspected.slug} · ${short(inspected.path)}</p>${signedIn()}
        ${inspected.registered ? html`<p>This repo is already in Home.</p>${link(repoUrl(inspected.registered), "Open settings")}` :
          html`${field("Base branch", "New branches start here and pull requests target it. The GitHub default is " + inspected.base + ".", setup.base, (s) => { setup.base = s; }, null, { required: true })}
          ${!state.exists && firstFields()}
          ${hooks(draft, edit, true)}${repoDefaults(draft, edit)}<h2>Models for Full access sessions</h2><p>Forge names haiku, sonnet, opus and fable refer to Claude models; choose what each other harness uses for them.</p>${mappings(draft, edit, true)}${scope()}`}` :
        html`${navigate({ found: "Found on " + machine, path: "Enter folder path", clone: "Clone from GitHub" }, add || "found", (add) => url({ add }), switchSource)}
          ${clone && field("GitHub repo", "Enter the owner and repo name.", source.slug, (s) => { source.slug = s; }, null, { required: true, placeholder: "owner/name" })}
          ${clone || add === "path" ? field(clone ? "Clone into" : "Repo folder", clone ? "Choose a new folder on " + machine + ". Forge will clone the repo after you confirm." : "Enter the path on " + machine + ". Forge checks the GitHub remote and finds the main checkout.", source.path, (s) => { source.path = s; }, null, { required: true, placeholder: "~/Code/website" }) :
            found.length ? found.map((p) => html`<div class="setting"><span><b>${last(p)}</b><small>${short(p)}</small></span>${button("Choose", () => inspect(p))}</div>`) : html`<p>No new repos found. Enter a folder path or clone from GitHub.</p>`}`}`;
  }

  const shared = () => share || repo?.shared || (repo?.sharedLenses && "lenses" in edited());
  function payload() {
    const version = state.version, values = edited();
    if (action === "repo") return { action, path, version: repo.version, values, share: !!shared() };
    if (action === "add") {
      if (!repo?.configured) for (const k of hookKeys) values[k] = draft[k];
      return { action, version, slug: inspected.slug, path: inspected.path, clone, base: setup.base, repoVersion: repo?.version,
        ...(!state.exists && setup), values, share: !!(share || (repo?.shared && Object.keys(values).length)) };
    }
    if (action === "checkout") return { action, version, slug: item.slug, ...values };
    if (action === "release") return { action, version, slug: item.slug, values };
    if (action === "service") return { action, previous: state.service, service: { ...draft, port: Number(draft.port), allow: lines(draft.allow.join("\n")) } };
    if (values.branch_prefix === "") values.branch_prefix = defaultPrefix;
    if (values.auto_approvers) values.auto_approvers = values.auto_approvers.map(({ login, label, repos }) => ({ login, label, repos }));
    for (const key of ["role_prepare_domains", "role_agent_domains"]) if (values[key]) values[key] = lines(values[key].join("\n"));
    return { action, version, values };
  }
  function reviewPage() {
    const isAdd = action === "add", service = action === "service", team = !!payload().share;
    const machine = state.machine, slug = inspected?.slug || item?.slug || last(path || "");
    return html`<h1>${isAdd ? "Add " + slug + " to Home?" : service ? "Restart Home on " + machine + "?" : "Review changes to " + (section === "repo" ? last(slug) : general[section])}</h1>
      ${isAdd && html`${signedIn()}<h2>On ${machine}</h2><p>${clone ? "Clone " + slug + " into " : "Use "}${short(inspected.path)} and use ${setup.base} as the base branch. Show ${last(slug)} in Home.</p>
        ${!state.exists && html`<p>${setup.approver_login} can approve work. Automated runs open in ${multiplexers[setup.multiplexer]}.</p>`}
        ${modelChanges(edited()).map(([k, v]) => html`<p><b>${titleOf(k)}</b> · ${display(k, v)}</p>`)}
        ${!team && html`<h2>In this checkout only</h2><p>${repo?.configured && !Object.keys(edited()).length ? "Keep the existing hook and skill settings." : "Save the hook and skill settings in " + (repo?.file || ".claude/dev-loop.md") + ". Git will ignore this file, the worktrees folder and the local dispatch log."}</p>`}
        ${note([draft.tracking === "on" ? "Home will show progress and questions." : "Follow progress in agent sessions.", draft.routing === "on" ? "Agents will choose Forge skills automatically." : "Agents won’t receive instructions to choose Forge skills automatically.", approvals[draft.mode || "ask"], "Default access · " + display("build-with", draft["build-with"] || "full-access")].join(" "))}`}
      ${team && html`<p>These changes affect everyone using Forge in this repo after the pull request merges into ${repo?.base || inspected?.base}.</p>
        ${!repo?.shared && html`<h2>Existing settings to share</h2><p>Check the choices and review instructions from this checkout before sharing them.</p>
          ${personalPreview(before, edited()).map(([k, v]) => html`<p><b>${titleOf(k)}</b> · ${display(k, v)}</p>`)}`}`}
      ${service && String(before.port) !== String(draft.port) && html`<p>The local address will change from http://127.0.0.1:${before.port} to http://127.0.0.1:${draft.port}. Open the new address after the restart.</p>`}
      ${!isAdd && Object.entries(edited()).map(([k, v]) => html`<h2>${titleOf(k)}</h2><p>${display(k, before[k])} → ${display(k, v)}</p>${k === "mode" && html`<p>${approvals[v]}</p>`}`)}
      ${team && note("Your checkout and uncommitted work stay as they are. Current settings apply until the pull request merges.")}
      ${service && note("Agents keep working while Home restarts. Other devices will need the updated address too.")}`;
  }
  async function checkLatest() {
    busy = "Reading saved settings…";
    draw();
    const local = action === "repo";
    const latest = local ? await readRepo(path) : await api("/api/settings");
    const fresh = action === "add" && !latest.error ? await post({ action: "inspect", path: inspected.path, slug: inspected.slug, clone }) : null;
    busy = null;
    if (fresh?.error) { error = { ...fresh, stale: true }; return draw(); }
    if (fresh?.registered) { error = { error: "This repo is already in Home.", path: fresh.registered }; return draw(); }
    if (fresh && (fresh.path !== inspected.path || fresh.slug !== inspected.slug)) { error = { error: "The checkout changed. Choose the repo again." }; return draw(); }
    if (latest.error) { error = { ...latest, stale: true }; return draw(); }
    addArt(latest.art);
    if (local) railIcon(latest.values.icon);
    if (!local && item && known(latest)?.slug !== item.slug) { error = { error: "This checkout changed. Reload settings before editing it." }; return draw(); }
    const saved = fresh ? fresh.repo?.values || {} : local ? latest.values : valuesFor(latest, action, item && known(latest));
    compare = { latest, fresh, saved, useMine: {} };
    error = review = null;
    draw(true);
  }
  function conflicts() {
    const { saved, useMine } = compare;
    return html`<h1>The saved settings changed</h1><p>Choose which values to keep before saving. Other changes stay as saved.</p>
      ${Object.entries(edited()).map(([k, v]) => {
        const conflict = !equal(saved[k], before[k]) && !equal(saved[k], v);
        if (!conflict) return html`<h2>${titleOf(k)}</h2><p>${display(k, saved[k])} → ${display(k, v)}</p>`;
        return html`<h2>${titleOf(k)}</h2><p>When you started editing · ${display(k, before[k])}</p>
          ${choice("Keep saved value", display(k, saved[k]), !useMine[k], () => { useMine[k] = false; draw(); }, k)}
          ${choice("Use my change", display(k, v), useMine[k] === true, () => { useMine[k] = true; draw(); }, k)}`;
      })}`;
  }
  function applyChoices() {
    const { saved, latest, fresh, useMine } = compare;
    const keep = Object.entries(edited()).filter(([k]) => equal(saved[k], before[k]) || useMine[k]);
    if (action === "repo") repo = latest;
    else { state = latest; item = known(state); }
    if (fresh) { inspected = fresh; repo = fresh.repo; }
    before = saved;
    draft = { ...saved, ...Object.fromEntries(keep) };
    compare = null;
    review = dirty();
    draw(true);
  }
  async function restart() {
    if (new URL(result.address).origin !== location.origin) return;
    for (let i = 0; i < 60; i++) {
      await new Promise((done) => setTimeout(done, 1000));
      try {
        const r = await (await fetch("/api/update", { signal: AbortSignal.timeout(3000) })).json();
        if (r.boot && r.boot !== result.boot) { result.message = "Home restarted."; return draw(); }
        if (r.run?.done && r.run.bad) { result.message = r.run.title; return draw(); }
      } catch { /* Home is restarting. */ }
    }
    result.message = "Home couldn’t reconnect. Try the previous address or check that " + state.machine + " is online.";
    draw();
  }
  async function submit(e) {
    e.preventDefault();
    if (busy || result || !before) return;
    error = null;
    if (compare) return applyChoices();
    if (action === "add" && !inspected) {
      if (first) {
        first = false;
        if (!source.path) return draw(true);
      }
      return inspect(source.path);
    }
    if (!dirty()) return;
    if (section === "github") {
      const bots = draft.auto_approvers || [];
      if (bots.some((b) => !b.repos.length)) error = { error: "Choose at least one repo for each bot." };
      if (bots.some((b) => (b.label || "automatic-approval") === draft.label)) error = { error: "Choose a bot label different from " + draft.label + "." };
      if (error) return draw();
    }
    if (!review && (action === "add" || action === "service" || section === "github" || shared())) {
      review = true;
      return draw(true);
    }
    const data = payload();
    busy = clone ? "Cloning " + inspected.slug + " into " + inspected.path + "…" : data.share ? "Opening pull request…" : "Saving changes…";
    draw();
    const r = await post(data);
    busy = null;
    if (!r.ok) { error = r; draw(); root.querySelector("[role=alert]")?.focus(); return; }
    if (r.location) return go(r.location);
    result = r;
    if (action === "repo" && !r.pr && "icon" in data.values) railIcon(draft.icon);
    if (action === "add") state.repos.push({ path: r.path, slug: inspected.slug, base: setup.base });
    if (r.address) {
      result.message = "Restarting Home. Open the new address after the restart.";
      restart();
    }
    draw(true);
  }
  function saved() {
    const destination = action === "checkout" ? draft.path.replace(/^~\//, state.home + "/") : result.path || path;
    return html`<h1>${action === "add" ? last(inspected.slug) + " is now in Home." : result.pr ? "Pull request opened" : "Saved on " + state.machine + "."}</h1>
      ${result.pr && html`<p>Your current settings still apply until it merges.</p>${requestLink(result.pr)}`}
      ${result.address && html`<p role="status">${result.message}</p>${link(result.address, "Open Home")}`}
      <footer>${!result.address && link(destination ? repoUrl(destination, tab) : location.href, "Open settings")}
      ${action === "add" && html`<a class="hb pri" href=${"/start?" + new URLSearchParams({ repo: destination })}>Start work</a>`}</footer>`;
  }
  function failure() {
    return error && html`<div class="snote" role="alert" tabindex="-1">${error.error} ${requestLink(error.pr)}
      ${error.stale && before && !error.path && (action !== "add" || inspected) ? button("Compare changes", checkLatest) :
        error.path ? link(error.error.includes("clone succeeded") ? url({ add: "path", path: error.path }) : repoUrl(error.path), "Open settings") :
        link(location.href, "Reload settings")}</div>`;
  }
  function editor() {
    if (!before) return failure() || html`<p role="status">Reading settings…</p>`;
    if (result) return saved();
    const addingRepo = action === "add", local = action === "repo";
    const unavailable = action !== "service" && !local && (!state.available || (!addingRepo && !state.exists));
    if (unavailable) return html`<h1>${general[section] || "Add repo"}</h1>${state.available ? html`<p>Add your first repo before editing these settings.</p>${link(url({ add: "found" }), "Add repo")}` : note("Machine settings are unavailable. Check the Forge installation.")}`;
    const body = compare ? conflicts() : review ? reviewPage() : addingRepo ? adding() : path ?
      html`<h1>${last(item?.slug || path)}</h1><p>${item && item.slug + " · "}${short(path)}</p>
        ${navigate(item ? tabs : { hooks: tabs.hooks, models: tabs.models }, tab, (key) => repoUrl(path, key))}
        ${repo?.pending && note(html`A settings pull request is open. Current settings still apply. ${requestLink(repo.pending)}`)}
        ${repoFields(tab, state, item, draft, edit, path)}
        ${local && tab === "models" && repo.sharedLenses && note("This repo shares review instructions in docs/review-lenses.md. Changes to those instructions go through a pull request.")}
        ${local && scope()}` : html`<h1>${general[section]}</h1>${machineFields(section, state, draft, edit, push && pushRow(push, pushAct))}`;
    const submitText = compare ? "Review changes…" : review ? addingRepo ? clone ? "Clone and add repo" : "Add repo" : shared() ? "Open pull request" : action === "service" ? "Save and restart Home" : "Save changes" :
      addingRepo ? first ? "Choose repo…" : inspected ? "Review setup…" : "Check repo" : action === "release" || shared() || ["home", "github"].includes(section) ? "Review changes…" : "Save changes";
    const canSubmit = !addingRepo || first || (inspected ? !inspected.registered : clone || add === "path");
    return html`<form onSubmit=${submit}><fieldset key=${compare ? "conflict" : review ? "review" : "edit"} disabled=${!!busy}>${body}
      ${busy && html`<p role="status">${busy}</p>`}${failure()}
      ${(action !== "service" || state.service.enabled) && html`<footer>
        ${compare || review ? button(compare || action === "service" ? "Keep editing" : addingRepo ? "Back to setup" : "Back to settings", () => { review = compare = error = null; draw(true); }) :
          addingRepo && inspected ? button("Choose another repo", () => { inspected = repo = error = share = null; before = draft = {}; draw(true); }) :
          button(addingRepo ? first ? "Back to Home" : "Cancel" : "Discard changes", () => go(addingRepo ? "/" : location.href))}
        ${canSubmit && html`<button class="hb pri" type="submit" disabled=${!addingRepo && !dirty()}>${submitText}</button>`}
      </footer>`}</fieldset></form>`;
  }
  function draw(top = false) {
    const destinations = Object.entries(general).map(([key, label]) => [url({ section: key }), label, key === section]);
    const repos = (state?.repos || []).map((r) => [repoUrl(r.path), last(r.slug), path === r.path, false, r.path]);
    for (const p of state?.folders || []) {
      if (state.repos.some((r) => r.path === p)) continue;
      repos.push([state.available ? url({ add: "found", path: p }) : repoUrl(p), last(p), path === p, state.available, p]);
    }
    repos.push([url({ add: "found" }), "＋ Add repo", section === "add"]);
    const links = (rows) => rows.map(([href, label, active, setup, folder]) => html`<a href=${href} aria-current=${active ? "page" : null}>${folder && html`<${Icon} name=${state.icons?.[folder] ?? iconByName(folder)} />`}${label}${setup && html`<small>Set up</small>`}</a>`);
    const menu = [...destinations, ...repos];
    render(html`<div class="settings">
      <header><a href="/" aria-label="Back to Home">←</a> Settings <small>Forge　 /　 ${state?.machine}</small>
        <select aria-label="Settings menu" value=${menu.find((r) => r[2])?.[0]} onChange=${(e) => location.assign(e.target.value)}>
          ${menu.map(([href, label, , setup]) => html`<option value=${href}>${label}${setup && " · Set up"}</option>`)}</select>
      </header>
      <aside><h3>General</h3>${links(destinations)}<hr/><h3>Repositories</h3>${links(repos)}</aside>
      <main><article>${editor()}</article></main></div>`, root);
    if (top) {
      root.querySelector("main").scrollTop = 0;
      const h = root.querySelector("h1");
      if (h) { h.tabIndex = -1; h.focus({ preventScroll: true }); }
    }
  }
  draw();
  load();
}

if (typeof document !== "undefined") settings(document.getElementById("app"));
