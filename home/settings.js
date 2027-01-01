import { randomUUID } from "node:crypto";
import { realpath } from "node:fs/promises";
import { hostname } from "node:os";
import { isAbsolute, join } from "node:path";
import { releasePage } from "./page.js";
import { repoSettings } from "./repo-settings.js";

const general = ["label", "bug_label", "approver_login", "auto_approvers", "clone_root", "agent_kind", "multiplexer", "agent_model",
  "branch_prefix", "coordinator_name", "gh_config_dir", "notes_dir", "worktrees", "srt_bin", "sandbox_reads", "role_prepare_domains", "role_agent_domains", "model_names",
  "assistant_enabled", "assistant_model", "assistant_access"];
const labels = {
  merge_rule: "Merge a pull request", merge_paths: "Paths eligible for automatic merge", deploy_branch: "Deploy branch",
  release_rule: "Release merged work", live_check: "Command to verify the live version", rollback_rule: "If deployment fails",
  review_rule: "Approve on the Merge tap",
  role_prepare: "Setup command", reviewer_model: "Reviewer model", path: "Local checkout", base: "Base branch",
};
const policy = ["merge_rule", "merge_paths", "review_rule", "deploy_branch", "release_rule", "live_check", "rollback_rule"];
const actions = {
  inspect: ["path", "slug", "clone"], add: ["path", "slug", "clone", "base", "version", "repoVersion", "values", "share", "approver_login", "multiplexer"],
  repo: ["path", "version", "values", "share"], general: ["version", "values"], service: ["service", "previous"],
  checkout: ["slug", "version", "path", "base", "role_prepare", "reviewer_model"], release: ["slug", "version", "values"],
};
const machine = hostname();
const fail = (error, extra) => { throw Object.assign(new Error(error), { publicMessage: error, ...extra }); };
const stale = () => fail("These settings changed while you were editing. Review the latest values before saving again.", { stale: true });
const object = (v) => !!v && typeof v === "object" && !Array.isArray(v);
const only = (v, keys) => { if (!object(v) || Object.keys(v).some((k) => !keys.includes(k))) fail("Unexpected settings. Reload and try again."); };
const line = (s) => typeof s === "string" && !/[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/.test(s);
const slugOK = (s) => typeof s === "string" && /^[a-z0-9][a-z0-9-]*\/[a-z0-9_.-]+$/i.test(s) && !/\/\.{1,2}$/.test(s);
const matches = (slug) => (item) => item.toLowerCase().startsWith(slug.toLowerCase() + "=");
const valueOf = (values, key, slug) => values[key]?.find(matches(slug))?.slice(slug.length + 1).trim() || "";
const display = (key, value) => {
  if (!value) return key === "base" ? "GitHub default" : "Not set";
  if (key.endsWith("_rule")) return ({ "by-itself": "Automatically", "ask-me": "Ask me", never: "Never", "on-tap": "On my Merge tap" })[value];
  return value;
};
const diff = (key, old, next) => labels[key] + " · " + display(key, old) + " → " + display(key, next);

// muster's own multiplexer setting; null: no muster, a read that failed, or no settings file (its value is then the engine's default, which nobody chose).
export async function multiplexerOf(A) {
  try {
    const r = await A.exec("muster", ["settings"], { input: "{}" });
    const out = r.code === 0 ? JSON.parse(r.stdout) : null;
    return (out && out.exists !== false && out.values?.multiplexer) || null;
  } catch { return null; }
}

export function settings({ A, core, script, repositories = repoSettings(A, script), refresh, service, saveService }) {
  const pending = new Map();
  const home = () => A.home();
  const absolute = (p) => {
    if (!line(p) || !(isAbsolute(p) || p.startsWith("~/"))) fail("Enter a full path or start with ~/.");
    if (p.split("/").includes("..")) fail("Enter the full path without .. folder steps.");
    return p.startsWith("~/") ? join(home(), p.slice(2)) : p;
  };
  async function engine(request = {}) {
    let r;
    const values = request.values;
    const verifiesAssistant = values && (values.assistant_enabled === true || "assistant_model" in values);
    try { r = await A.exec("muster", ["settings"], { input: JSON.stringify(request), ...(verifiesAssistant && { timeout: 60000 }) }); }
    catch (e) {
      if (e.code === "ENOENT" && !request.values) return { available: false, exists: false, values: {}, repos: [], user: null, version: null };
      fail("This machine didn’t respond. Check the saved settings before retrying.");
    }
    const data = JSON.parse(r.stdout);
    if (data.stale) stale();
    if (r.code || data.error) {
      if (/needs a merge_paths/.test(data.error)) fail("Add at least one file or folder before allowing automatic merges.");
      if (/no deploy_branch/.test(data.error)) fail("Choose a deploy branch before adding a live check or release rule.");
      if (/needs gh_config_dir/.test(data.error)) fail("Set up a bot login before approving on the Merge tap.");
      if (/needs a live_check/.test(data.error)) fail("Add a verification command before allowing automatic rollback.");
      if (/reuses label/.test(data.error)) fail("Choose a bot label different from the issue approval label.");
      if (/Forge setup/.test(data.error)) fail("Run Forge setup on this machine to verify the assistant’s provider login and model.");
      if (/assistant_model/.test(data.error)) fail("Enter the assistant model as provider/model.");
      if (/assistant_access/.test(data.error)) fail("Choose from the listed assistant permissions.");
      if (/model_names|provider\/model/.test(data.error)) fail("Check the model names. For pi and omp, include a provider like openai/gpt-5.4.");
      fail(request.values ? "Couldn’t save the machine settings. Check the values and file permissions." : "Couldn’t read the machine settings. Check the configuration on this machine.");
    }
    return { ...data, available: true };
  }
  async function account(login) {
    if (!line(login) || !/^[\w-]+(?:\[bot\])?$/i.test(login)) fail("Enter a GitHub username.");
    const r = await A.exec("gh", ["api", "users/" + encodeURIComponent(login)]);
    const user = !r.code && JSON.parse(r.stdout);
    if (!Number.isSafeInteger(user.id) || user.id <= 0 || user.login.toLowerCase() !== login.toLowerCase()) fail("GitHub couldn’t verify this account.");
    return user.id;
  }
  async function branch(slug, name) {
    if (!name) return;
    if (!line(name) || name.includes("@") || (await A.exec("git", ["check-ref-format", "--branch", name])).code ||
        (await A.exec("gh", ["api", "repos/" + slug + "/branches/" + encodeURIComponent(name)])).code) fail("Choose an existing branch on GitHub.");
  }
  const folders = async () => (core.discoverRepos ? (await core.discoverRepos()).repos : core.repos).filter((r) => !r.on).map((r) => r.root);
  const known = async (path, state) => {
    if (!state.repos.some((r) => r.path === path) && !(await folders()).includes(path)) fail("This folder is no longer in Home.");
  };
  async function inspect(d, state) {
    if (typeof d.clone !== "boolean" || ((d.slug || d.clone) && !slugOK(d.slug))) fail("Enter a GitHub repo as owner/name.");
    const path = absolute(d.path);
    if (path.includes("@")) fail("Choose a checkout path without @.");
    const info = await repositories.inspect({ path, slug: d.slug, clone: d.clone }).catch((e) => {
      if (e.message === "The destination already exists.") fail("This folder already exists. Choose a new folder or use Enter folder path.");
      fail("Couldn’t verify this checkout with GitHub. Check the repo, folder and signed-in account.");
    });
    if (!slugOK(info.slug) || !line(info.path) || info.path.includes("@")) fail("Choose a valid GitHub checkout.");
    const registered = state.repos.find((r) => r.slug.toLowerCase() === info.slug.toLowerCase() || r.path === info.path)?.path ?? null;
    return { ...info, registered };
  }
  const saveRepo = async ({ path, version, values, share }) => {
    if (!object(values) || typeof share !== "boolean") fail("Check the repository settings.");
    return repositories.save({ path, version, values, share });
  };
  async function add(d, state) {
    const { path, slug, registered } = await inspect(d, state);
    if (registered) fail("This repo is already in Home.", { path: registered });
    if (slug !== d.slug || typeof d.base !== "string" || !object(d.values) || typeof d.share !== "boolean") fail("Check the repository details.");
    await branch(slug, d.base);
    const values = { repos: [...state.values.repos, slug + "=" + path + (d.base ? "@" + d.base : "")] };
    if (!state.exists) {
      values.approver_login = d.approver_login;
      values.approver_id = await account(d.approver_login);
      if (!line(d.multiplexer) || !d.multiplexer) fail("Choose where automated runs open.");
      values.multiplexer = d.multiplexer;
    }
    const request = { version: d.version, values };
    await engine({ ...request, check: true });
    if (d.clone) await repositories.clone({ slug, path });
    let registeredNow = false;
    try {
      const repo = await repositories.read(path);
      if (!d.clone && d.repoVersion !== repo.version) stale();
      const edit = d.share || Object.keys(d.values).length;
      if (d.clone && edit && (repo.shared || repo.sharedLenses)) fail("Review the shared settings in the new checkout.");
      await engine(request);
      registeredNow = true;
      return { path, ...(edit ? await saveRepo({ ...d, path, version: repo.version }) : {}) };
    } catch (e) {
      if (registeredNow || d.clone) fail((registeredNow ? "The repo was added to Home, but its settings didn’t save. Open the repo to finish setup." :
        "The clone succeeded, but the settings didn’t save. Choose the new checkout to finish setup.") + (e.publicMessage ? " " + e.publicMessage : ""), { path, pr: e.pr, stale: e.stale || e.code === "STALE" });
      throw e;
    } finally { if (registeredNow) await refresh(); }
  }

  async function verifyCheckout({ path, slug }) {
    const actual = await repositories.inspect({ path, slug, clone: false }).catch(() => null);
    const root = actual && (actual.path === path || await realpath(path).catch(() => null) === actual.path);
    if (!root || actual.slug.toLowerCase() !== slug.toLowerCase()) fail("Couldn’t verify the main checkout for this repo. Check its folder and GitHub origin.");
  }

  async function prepare(d, state) {
    const old = state.values, values = {}, changes = [], targets = [];
    let protectedSave = false, title = "Review settings", button = "Save changes", back = "/settings", savedBack;
    if (d.action === "general") {
      only(d.values, general);
      Object.assign(values, d.values);
      for (const [key, v] of Object.entries(values)) {
        if (typeof v === "string" && !line(v)) fail("Enter one line for each setting.");
        if (["clone_root", "worktrees", "gh_config_dir", "notes_dir"].includes(key) && (v || ["clone_root", "worktrees"].includes(key))) absolute(v);
        if (key === "srt_bin" && !/^[\w.-]+$/.test(v)) absolute(v);
        if (key === "sandbox_reads") v.forEach(absolute);
        if (key === "approver_login") values.approver_id = await account(v);
        if (key === "auto_approvers") values[key] = await Promise.all(v.map(async (bot) => {
          only(bot, ["login", "id", "label", "repos"]);
          return { ...bot, id: await account(bot.login) };
        }));
      }
      if ("clone_root" in values && old.clone_root !== values.clone_root) {
        for (const [i, r] of state.repos.entries()) {
          const entry = r.base ? old.repos[i].slice(0, -r.base.length - 1) : old.repos[i];
          if ((entry !== r.slug && entry !== r.slug + "=") || !valueOf(old, "deploy_branch", r.slug)) continue;
          const path = join(absolute(values.clone_root), r.slug.split("/")[1]);
          targets.push({ slug: r.slug, path });
          protectedSave = true;
          changes.push(r.slug + " · " + diff("path", r.path, path));
        }
        if (protectedSave && Object.keys(values).length !== 1) fail("Save the default clone folder separately. It changes a checkout used for releases.");
      }
    } else {
      const { slug } = d, i = state.repos.findIndex((r) => r.slug === slug), r = state.repos[i];
      if (!r || !slugOK(slug)) fail("Choose a registered repository.");
      changes.push(slug + " · " + machine);
      back += "?" + new URLSearchParams({ repo: r.path, tab: d.action === "release" ? "release" : "branch" });
      let fields;
      if (d.action === "checkout") {
        const base = d.base ?? r.base ?? "", path = absolute(d.path ?? r.path);
        if (base !== (r.base || "") || path !== r.path) {
          if (typeof base !== "string" || path.includes("@")) fail("Check the checkout and branch.");
          if (path !== r.path) {
            await verifyCheckout({ path, slug });
            changes.push(diff("path", r.path, path));
            savedBack = "/settings?" + new URLSearchParams({ repo: path, tab: "branch" });
          }
          if (base !== (r.base || "")) { await branch(slug, base); changes.push(diff("base", r.base, base)); }
          values.repos = old.repos.slice();
          values.repos[i] = (path === r.path ? old.repos[i].replace(/@[^@]+$/, "") : slug + "=" + path) + (base ? "@" + base : "");
          protectedSave = !!valueOf(old, "deploy_branch", slug);
          if (protectedSave) targets.push({ slug, path });
        }
        fields = Object.fromEntries(["role_prepare", "reviewer_model"].filter((k) => k in d).map((k) => [k, d[k]]));
      } else {
        fields = d.values;
        only(fields, policy);
        // The form shows an explicit ask-me and an absent rule as the same choice.
        if (fields.deploy_branch === "" && !("release_rule" in fields) && valueOf(old, "release_rule", slug) === "ask-me") fields = { ...fields, release_rule: "" };
        targets.push({ slug, path: r.path });
        protectedSave = true;
        if (fields.deploy_branch) await branch(slug, fields.deploy_branch);
        if (fields.release_rule === "by-itself") {
          title = "Allow automatic releases for " + slug.split("/")[1] + "?";
          button = "Allow automatic releases";
          changes.push("Forge will advance " + (fields.deploy_branch || valueOf(old, "deploy_branch", slug)) + " to the tested commit on " + (r.base || "the default branch") + " after CI passes without asking each time. This can also release earlier changes awaiting approval.");
        }
      }
      for (const [key, v] of Object.entries(fields)) {
        if (!line(v) || (v && !v.trim())) fail("Enter a single line or leave the field blank to clear it.");
        const choices = key === "review_rule" ? ["", "never", "on-tap"] : ["", "ask-me", "by-itself", ...(key === "release_rule" ? ["never"] : [])];
        if (key.endsWith("_rule") && !choices.includes(v)) fail("Choose an available rule.");
        const before = valueOf(old, key, slug);
        if (before === v) continue;
        values[key] = (old[key] ?? []).filter((entry) => !matches(slug)(entry));
        if (v) values[key].push(slug + "=" + v);
        changes.push(diff(key, before, v));
      }
    }
    return { request: { version: state.version, values }, protectedSave, targets, title, button, text: changes.join("\n\n"), back, savedBack };
  }

  async function post(d, other) {
    if (typeof d?.action !== "string" || !Object.hasOwn(actions, d.action)) fail("Choose a settings action.");
    only(d, ["action", ...actions[d.action]]);
    if (d.action === "service") return saveService(d, other);
    const state = await engine();
    if (d.action === "inspect") {
      const info = await inspect(d, state);
      return { ...info, repo: d.clone ? null : await repositories.read(info.path) };
    }
    if (d.action === "repo") {
      await known(d.path, state);
      const result = await saveRepo(d);
      await refresh();
      return result;
    }
    if (!state.available) fail("Machine settings are unavailable. Check the Forge installation.");
    if (d.version !== state.version) stale();
    if (d.action === "add") return add(d, state);
    const change = await prepare(d, state);
    if (!Object.keys(change.request.values).length) return {};
    if (change.protectedSave) {
      await engine({ ...change.request, check: true });
      for (const [id, item] of pending) if (Date.now() >= item.until) pending.delete(id);
      const id = randomUUID();
      pending.set(id, { ...change, until: Date.now() + 10 * 60000 });
      return { location: other + "/settings-review?id=" + id };
    }
    await engine(change.request);
    await refresh();
    return {};
  }

  async function review({ method, form, query, other }) {
    const id = (method === "GET" ? query : form).get("id"), item = pending.get(id);
    const back = other + (item?.back ?? "/settings");
    const result = (text, retry = false, done = false) => releasePage({ title: "Settings", back: done && item.savedBack ? other + item.savedBack : back, said: { text, again: retry ? "/settings-review?id=" + id : null }, returnAfterSave: done });
    if (!item || Date.now() >= item.until) return result("This review expired. Review the settings again.");
    if (method === "GET") return releasePage({ title: item.title, text: item.text, label: item.button, fields: { id }, action: "/settings-review", code: true, back });
    if ([...form.keys()].sort().join() !== "code,id") return result("Unexpected fields. No settings changed.");
    try {
      const state = await engine();
      if (state.version !== item.request.version) stale();
      const code = await A.checkCode(form.get("code"));
      if (code !== "ok") return result(({ wrong: "Incorrect release code. No settings changed.", locked: "Too many incorrect attempts. Try again in 15 minutes.", unset: "Set a release code in the terminal before approving this change." })[code] ?? "Couldn’t check the release code.", code === "wrong");
      pending.delete(id);
      for (const target of item.targets) await verifyCheckout(target);
      await engine(item.request);
      await refresh();
      return result("Settings saved on " + machine + ".", false, true);
    } catch (e) { return result(e.publicMessage || "Couldn’t save these changes. Check the saved settings before trying again."); }
  }

  async function api({ path, query, form, other }) {
    try {
      if (path === "/settings") return { ok: true, ...await post(JSON.parse(form.get("data")), other) };
      const state = await engine();
      if (path === "/api/settings/repo") {
        const root = query.get("path");
        await known(root, state);
        return await repositories.read(root);
      }
      return { ...state, folders: await folders(), service, machine, home: home() };
    } catch (e) {
      const changed = e.stale || e.code === "STALE";
      const error = e.pr ? "The branch was pushed, but GitHub couldn’t open the pull request." : e.publicMessage ||
        (changed ? "These settings changed while you were editing. Review the latest values before saving again." : "Couldn’t complete this change. Check the settings and your access to the repo.");
      return { ok: false, error, ...(changed && { stale: true }), ...(e.pr && { pr: e.pr }), ...(e.publicMessage && e.path && { path: e.path }) };
    }
  }
  return { api, review };
}
