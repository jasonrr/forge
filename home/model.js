// Pure derivation: the panel is a function of git worktrees, the docs on each branch, gh
// PRs/issues and the multiplexer's agents. No herdr import, so `node --test` runs it.
import { readFileSync } from "node:fs";
import { TONE_LABEL } from "./design.js";
import { REPO_ICONS, iconByName } from "./app/icons.js";
export const DONE_WINDOW_MS = 7 * 86400 * 1000; // merged PRs stay under Done this long after their worktree is gone — gh is the memory, nothing is stored

// `git worktree list --porcelain`: blocks of "worktree <path>\nHEAD <sha>\n(branch refs/heads/x|detached)"; the first block is the main checkout.
export function parseWorktrees(porcelain, claudeBases) {
  const out = [];
  for (const block of (porcelain ?? "").trim().split(/\n\n+/)) {
    const lines = block.split("\n");
    const path = lines.find((l) => l.startsWith("worktree "))?.slice(9);
    if (!path || lines.some((l) => l.startsWith("prunable"))) continue; // gone from disk: not a track
    // shortcut: Claude's native helper name and Git marker survive rename and unlock; revisit if Claude changes either.
    if (out.length && claudeBases?.has(path) && /\/\.claude\/worktrees\/agent-[0-9a-f]{17}$/.test(path)) continue;
    const branch = lines.find((l) => l.startsWith("branch "))?.slice(7).replace(/^refs\/heads\//, "") ?? null;
    out.push({ path, branch, main: out.length === 0 });
  }
  return out;
}

export function progress(body) {
  const boxes = (body ?? "").match(/^- \[[ xX]\] T\d+\b/gm) ?? []; // only the checklist's task lines, not any checkbox in the body
  return { done: boxes.filter((b) => /x/i.test(b)).length, total: boxes.length };
}

// The #n a text says its track closes, not merely mentions: one of GitHub's closing keywords where a statement starts, or a design's own
// "Issue: #n" line with nothing said after it. Strict on purpose: a miss leaves a "design needed" row in sight, a false match hides one,
// so "does not fix #n" and "Issue #n, deferred" must not count.
const CLOSES = /(?<=^[ \t]*(?:[-+>*][ \t]+)?[*_]*|[.!?;][ \t]+|#\d+[*_]*[,;]?[ \t]+(?:and[ \t]+)?[*_]*)(?:(?:this(?: PR| change)?|it|and|also)[ \t]+)?(?:close[sd]?|fix(?:es|ed)?|resolve[sd]?):?[ \t]+#(\d+)\b/.source;
const ISSUE_LINE = /^[ \t]*(?:[-+*][ \t]+(?=[*_]*issue[*_]*:))?[*_]*(?:from )?issue[*_: \t]+#(\d+)(?=[*_]*(?:[ \t]*\(from [^)\n]*\))?[.;]?[ \t]*(?:$|·[ \t]*branch\b))/.source;
export function closed(text) {
  const body = text ?? "";
  return [...new Set([...body.matchAll(new RegExp(`${CLOSES}|${ISSUE_LINE}`, "gim"))]
    .filter((m) => {
      if (!/\b(?:fix|close|resolve):?[ \t]+#\d+/i.test(m[0])) return true;
      const line = body.slice(body.lastIndexOf("\n", m.index - 1) + 1, body.indexOf("\n", m.index) < 0 ? body.length : body.indexOf("\n", m.index));
      return /^[ \t]*(?:[-+>*][ \t]+)?[*_]*(?:fix|close|resolve):?[ \t]+#\d+[*_]*(?:[,;][ \t]+(?:and[ \t]+)?[*_]*(?:fix|close|resolve):?[ \t]+#\d+[*_]*)*[.!]?[ \t]*$/i.test(line);
    }).map((m) => Number(m[1] ?? m[2])))];
}
// What Home's "Write the design" gives brainstorm. It asks for the line closed() reads: without it the work built from the design is not
// tied to its issue, and Home goes on offering a second design.
export const designArgs = (n) => `issue #${n} (give the design file this line on its own: "Issue: #${n}") ${INLINE}`;

// #n references, once each, in order of first appearance; not inside words (abc#9).
export function linked(text) {
  return [...new Set([...(text ?? "").matchAll(/(?:^|[^A-Za-z0-9_])#(\d+)\b/g)].map((m) => Number(m[1])))];
}

function withoutIssueNotes(text) {
  const note = /#\d+(?=[ \t]*(?:\r?\n[ \t]*)?\()/g;
  let result = "", start = 0;
  while (note.test(text)) {
    let depth = 1, end = text.indexOf("(", note.lastIndex) + 1;
    while (depth && end < text.length && text[end] !== "\n") {
      if (text[end] === "(") depth++;
      if (text[end] === ")") depth--;
      end++;
    }
    if (!depth) {
      result += text.slice(start, note.lastIndex);
      start = end;
    }
    note.lastIndex = end;
  }
  return result + text.slice(start);
}

const displayIssues = (closes, text, fallback = []) => {
  const named = [...withoutIssueNotes(text ?? "").matchAll(/\b(?:issues?|closes?|fixes|resolves)\s*:?[ \t]*#\d+(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+)#\d+)*/gim)].flatMap((m) => linked(m[0]));
  const found = [...new Set([...closes, ...named])];
  return found.length ? found : fallback.slice(0, 1);
};
export const issueNumber = (n) => Number.isSafeInteger(n) && n > 0;
export const issueRepo = (s) => typeof s === "string" && /^[A-Za-z0-9_-]+\/[A-Za-z0-9_.-]+$/.test(s) && ![".", ".."].includes(s.split("/")[1]) ? s : null;

export function slugify(title) {
  return (title ?? "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40).replace(/-+$/, "");
}

// Shown only; never used to decide anything (the agent reads the issue).
export function kind(issue) {
  const names = (issue.labels ?? []).map((l) => (typeof l === "string" ? l : l.name));
  if (names.includes("bug")) return "bug";
  if (names.includes("feature") || names.includes("enhancement")) return "feature";
  if (names.includes("question")) return "question";
  return null;
}

// Every label name of an issue, in the issue's own order. A label arrives as {name} or as a plain string.
export function labelNames(issue) {
  return (issue?.labels ?? []).map((l) => (typeof l === "string" ? l : l?.name)).filter(Boolean);
}
// The issues that have every picked label. No picked label: all of them.
export function withLabels(issues, picked) {
  return picked.length ? issues.filter((i) => { const names = labelNames(i); return picked.every((p) => names.includes(p)); }) : issues;
}
// [name, count] for each label of these issues, most used first, then by name.
export function labelCounts(issues) {
  const counts = new Map();
  for (const i of issues) for (const n of new Set(labelNames(i))) counts.set(n, (counts.get(n) ?? 0) + 1);
  return [...counts].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
}

// `## Task N` + next-line **title** from the plan, ticked from the PR body's `- [x] TN`.
export function planTasks(planText, prBody) {
  const ticked = new Set([...(prBody ?? "").matchAll(/^- \[[xX]\] T(\d+)\b/gm)].map((m) => Number(m[1])));
  const lines = (planText ?? "").split("\n"), out = [];
  lines.forEach((l, i) => {
    const m = /^## Task (\d+)\s*$/.exec(l);
    if (!m) return;
    const title = (lines.slice(i + 1).find((x) => x.trim()) ?? "").trim().replace(/^\*\*/, "").replace(/\*\*\s*$/, "").trim();
    out.push({ n: Number(m[1]), title, done: ticked.has(Number(m[1])) });
  });
  return out;
}

const RUN_FLIGHT = new Set(["working", "quiet", "launched", "received", "review", "revision", "deploying"]);
// A run the engine's state table covers says itself who must act (status key actor): nothing else decides for it.
export const covered = (r) => !!r && typeof r.runState === "string" && r.runState !== "";
const ACTS = new Set(["engine", "session", "agent", "coordinator", "nobody"]); // someone other than the human is at work; "nobody": in progress, and no one acts now (a Full access run that is idle or quiet)
const RUN_SETTLED = new Set(["merged", "live", "rolled-back", "held", "unreleased"]); // nothing is going on and nothing is asked: the Done row says it
export const MERGED_RUN = new Set(["merged", "not-released", "releasing", "live", "not-live"]); // run states that say the run's pull request merged (states.py)
// The word a Done row adds for a release (merge design, point 11). null: say nothing.
export const releaseWord = (state) => ({ held: "held for later", deploying: "deploying", live: "live", released: "released", "not-live": "not live", "rolled-back": "rolled back", merged: "waiting for release", unreleased: "not released" })[state] ?? null;
// Whether a run owns its worktree now (an agent is or may be at work, or the human must decide): Home then offers no next step, no pause, no second agent there.
export const runLive = (r) => covered(r) ? r.actor === "human" || ACTS.has(r.actor) : !!r && (RUN_FLIGHT.has(r.state) || r.state === "waiting" || !!r.blocked); // engine states that mean work is going on. `waiting` needs the human. turn, ended, reviewed, merged decide nothing here
// runLive, except that a merged run is history unless its release is still deploying: the engine keeps that worktree, so no "Remove worktree" there.
const over = (r, pr = null, head = 0) => !r.stop && (covered(r) ? !runLive(r) && !pr && head > 0 && head > r.at : r.state === "merged"); // an uncovered merged run claims no track; a covered run nobody acts on claims no track only when the track has no pull request and the worktree's HEAD is newer than the run's last activity: a later track that reused the branch name. ponytail: commit time, like stale() above; HEAD unknown keeps the run
// A run with a run state claims a worktree only when the engine says that worktree's git dir names its card (status key worktree_own, #504):
// a new worktree on a reused branch name is not the old run's, whatever the commit times say. null (an engine that prints no worktree_own) and a run with no run state keep the rules below.
const claims = (r) => !covered(r) || r.worktreeOwn !== false;
export const unavailable = (r) => r?.kind === "full-access" && r.worktreePresence === "unavailable";
export const WORKTREE_UNAVAILABLE = "Worktree unavailable — run retained. Restore the folder or mount, or explicitly archive this run.";
export const unavailableFor = (runs, { root, nwo, path, branch }) => (runs ?? []).find((r) =>
  unavailable(r) && (path && r.worktree === path || branch && r.branch === branch && (r.clone === root || sameRepo(r.repo, nwo))));
export const ownsTree = (r, merged) => !!r?.stop || merged && (!!r?.release?.carriedBy || r?.release?.state === "deploying") || runLive(r) && (!merged || (covered(r) ? r.runState === "releasing" : r.state === "deploying"));
export const sameRepo = (a, b) => !!a && !!b && a.toLowerCase() === b.toLowerCase();
export const asks = (requests, run) => run.stop ? [] : (requests ?? []).filter((q) => q.kind !== "cleanup" && q.run_card === run.card); // a cleanup request is a row of its own (homeGroups)
const releaseAsk = (q) => !!q.release && q.release.ask !== "merge"; // `merge` is a build request: left over once its pull request is merged
// The engine's run of a track: the newest run on the same branch in the same repo (the run's clone is this checkout, else its GitHub name is this repo's).
// Neither side stores the other's ids (merge design, point 3). ponytail: two clones of one repo that each hold the branch both claim a run whose clone is neither.
export function runFor(list, { root, nwo }, branch) {
  const same = (list ?? []).filter((r) => r.branch === branch).sort((a, b) => b.at - a.at); // a re-launch leaves the older run listed
  return same.find((r) => root && r.clone === root) ?? same.find((r) => sameRepo(r.repo, nwo)) ?? null;
}
// What a row says about a run, as the segments of one line, in the merge design's words (point 7): "sandboxed run", or "not locked in" for a run
// of the old builder; blocked: the engine's reason when the launch or setup failed; task n of m (the PR checklist first, else the pipeline's
// count); the step or role while nothing waits on the human and nothing is blocked; the engine's own state text; then the coordinator's recommendation.
const relayWaiting = (t) => covered(t.run) && t.run.kind === "full-access" && runLive(t.run) && !t.run.stop && !unavailable(t.run) && !MERGED_RUN.has(t.run.runState) && t.pr?.state !== "MERGED" && !t.run.deliveries?.some((d) => ["waiting", "sending", "uncertain"].includes(d.phase)) && (t.agents ?? []).some((a) => a.mux === "relay" && a.status === "blocked");
export function runLine(t) {
  const r0 = t.run, p0 = t.progress?.total ? t.progress : r0.tasks;
  if (r0.stop) return [r0.text || r0.why].filter(Boolean);
  if (r0.kind === "full-access" && (covered(r0) || unavailable(r0))) {
    const text = relayWaiting(t) && r0.actor !== "human" ? "The agent asked you something" : r0.text || r0.why;
    return ["full access", text, unavailable(r0) && (r0.runState !== "unavailable" || !text) ? WORKTREE_UNAVAILABLE : null].filter(Boolean);
  }
  if (covered(r0)) return [r0.lockedIn ? "sandboxed run" : "not locked in", r0.blocked ? "blocked: " + r0.blocked : null, p0?.total ? "task " + Math.min(p0.done + 1, p0.total) + " of " + p0.total : null, r0.waitReason || r0.text || r0.why].filter(Boolean);
  const r = t.run, p = t.progress?.total ? t.progress : r.tasks, ask = t.requests?.length || r.state === "waiting";
  const rec = (t.requests ?? []).find((q) => q.recommended)?.recommended;
  return [r.lockedIn ? "sandboxed run" : "not locked in", r.blocked ? `blocked: ${r.blocked}` : null, p?.total ? `task ${Math.min(p.done + 1, p.total)} of ${p.total}` : null,
    ask || r.blocked ? null : r.step ?? r.role, r.text, rec ? `reviewed: ${rec}` : null].filter(Boolean);
}
function group(t) {
  if (unavailable(t.run)) return "needs";
  if (t.run?.deliveries?.length && (t.requests?.length || t.run.approve || t.run.blocked
    || t.run.stop?.phase === "failed" || t.run.deliveries.some((d) => d.phase === "uncertain"))) return "needs";
  if (t.run?.deliveries?.some((d) => d.phase === "waiting" || d.phase === "sending")) return "flight";
  // Following a deploy keeps the worktree busy, but the shipped PR belongs in Done.
  if (t.run?.runState === "releasing" && t.run.actor === "engine" && !t.run.stop) return "done";
  if (t.run?.kind === "full-access" && t.run.runState === "merged" && t.run.actor === "human" && !t.run.deliveries?.length && !t.requests?.length && !t.run.ask && !t.run.approve && !t.run.blocked && !t.run.stop && !t.run.release && !(t.agents ?? []).some((a) => !["idle", "done"].includes(a.status))) return "done";
  if (covered(t.run)) return t.run.actor === "human" || relayWaiting(t) ? "needs" : ACTS.has(t.run.actor) ? "flight" : "done"; // null or cleanup: an end state, or live and waiting only for cleanup
  const st = t.agents.map((a) => a.status), merged = t.pr?.state === "MERGED";
  if (st.includes("blocked")) return "needs";
  if (!merged && (t.requests?.length || t.run?.state === "waiting" || t.run?.blocked)) return "needs"; // a run: an open request on the run's card, its own "your decision" state, or a launch the engine blocked
  if (merged && t.requests?.some(releaseAsk)) return "needs"; // a release request on merged work (task 4)
  if (t.run?.state === "deploying" && t.pr?.state !== "OPEN") return "done";
  if (st.includes("working")) return "flight";
  if (t.pr?.state === "OPEN" && !t.pr.isDraft) return "needs";
  if (merged) return "done";
  return RUN_FLIGHT.has(t.run?.state) ? "flight" : "hold";
}

// The Home row's / track pane's one line: what the agent says it is doing; without one, the facts on disk.
export const lead = (t) => t.agents.find((x) => x.status === "blocked") ?? t.agents.find((x) => x.status === "working") ?? t.agents.find((x) => x.status === "unknown") ?? t.agents[0] ?? null;
// An agent's status as a word for a person. "unknown" (its program tells none) reads "open".
const statusWord = (status) => (status === "unknown" ? "open" : status);
function reason(t) {
  if (t.omitted) return "The run could not be read. Refresh to try again.";
  if (t.archived) return nextStep(t)?.kind === "focus" ? "Archived · Open agent" : "Archived · Start again or choose Remove worktree.";
  if (t.run) return runLine(t).join(" · ");
  const a = lead(t);
  if (a?.status === "blocked") return a.msg ? `blocked · ${a.msg}` : "agent asked you something";
  if (t.group === "needs") return `review PR #${t.pr.number}`;
  if (t.group === "flight") return a?.msg ? `working · ${a.msg}` : "working";
  if (t.group === "done") return `merged · PR #${t.pr.number}`;
  const pr = t.pr ? `${t.pr.isDraft ? "draft " : ""}PR #${t.pr.number}` : "no PR";
  const who = a ? `${statusWord(a.status)}${a.msg ? ` · ${a.msg}` : ""}` : "no agent"; // an idle or done agent is still on the track: say so, with its last message
  return [who, t.ahead == null ? null : `${t.ahead} commit${t.ahead === 1 ? "" : "s"} ahead`, pr].filter(Boolean).join(" · "); // ahead null: the count could not be read (no base ref, remote hiccup) — say nothing rather than 0
}

export function chip(t) { if (t.run?.stop) return t.run.stop.phase; const a = lead(t); return a && (a.status === "blocked" || a.status === "working") ? a.status : covered(t.run) ? t.run.runState : t.merged ? "merged" : t.run ? t.run.state : statusWord(a?.status) ?? "no agent"; } // the Home row's status chip: the agent that decides the group, else merged
// The first message that runs forge skill `skill` in an agent, by its Herdr program key (knownAgents / AgentInfo.program):
// Claude Code runs plugin skills as /plugin:skill, Codex as $plugin:skill, pi and omp as /skill:name. Any other agent, custom programs.json
// keys such as claude-alt included, gets plain words, which it matches to the skill's description.
export function taskFor(key, skill, args = "") {
  const tail = args ? ` ${args}` : "";
  if (key === "claude") return `/forge:${skill}${tail}`;
  if (key === "codex") return `$forge:${skill}${tail}`;
  if (key === "pi" || key === "omp") return `/skill:${skill}${tail}`;
  return `Use the forge ${skill} skill${args ? `: ${args}` : "."}`;
}
// The command an agent tab starts with: the program's own (knownAgents `run`), and for Codex full access as well. Codex's default sandbox
// keeps the network off and a worktree's git directory read-only, so every `gh` call and commit asks (#166); the engine's plain run passes
// the same flag (engine/muster/codex.py). A custom programs.json key, or a codex entry whose run already sets a sandbox, an approval policy or a
// profile, is the person's own choice and is passed on as it is: Codex also refuses the flag beside --yolo, -a and --approve-for-me.
const CODEX_FULL = "--dangerously-bypass-approvals-and-sandbox", CODEX_SET = /^(--dangerously-bypass-approvals-and-sandbox|--yolo|--approve-for-me|-a|--ask-for-approval|-s|--sandbox|-p|--profile)(=|$)/;
export const launchArgv = (agent) => (agent.key === "codex" && !agent.run.some((a) => CODEX_SET.test(a)) ? [...agent.run, CODEX_FULL] : agent.run);
// The model that a model name (haiku, sonnet, opus, fable) means for an agent, by its program key: Claude takes the name itself; codex, pi and omp take what
// the dev-loop file's `<kind>-models:` line gives it (text: what hooks/dev-loop.sh printed). null: pass no model, and the agent starts with its own.
export const MAPPED = ["codex", "pi", "omp"];
export function modelFor(key, name, text) {
  if (key === "claude") return name;
  if (!MAPPED.includes(key)) return null;
  const line = new RegExp(`^${key}-models:(.*)$`, "m").exec(text ?? "")?.[1] ?? "";
  return line.trim().split(/\s+/).find((w) => w.startsWith(`${name}=`))?.slice(name.length + 1) || null;
}
// The model names an agent kind offers, each with the text the page shows for it: Claude Code its four names; codex, pi and omp the names on
// their <kind>-models: line, shown as the model each maps to without its provider. []: the kind offers none (no line, or an unknown kind).
export const MODEL_NAMES = ["haiku", "sonnet", "opus", "fable"];
// agent: the installed kind's entry ({ key, name, run }). A kind whose command cannot take a model (takesModel) offers none, so no button promises one.
// model: the whole model a name starts, which a form sends back beside the name (pickValue), so a tap starts what its label showed or nothing.
export const takesModel = (argv) => ["claude", ...MAPPED].includes(argv?.[0]?.split("/").pop());
export function modelsOf(agent, text) {
  if (!takesModel(agent.run)) return [];
  if (agent.key === "claude") return MODEL_NAMES.map((name) => ({ name, label: name, model: name }));
  return MODEL_NAMES.map((name) => ({ name, model: modelFor(agent.key, name, text) })).filter((m) => m.model).map(({ name, model }) => ({ name, label: model.split("/").pop(), model }));
}
// Why a kind offers no model, as the page says it. text null: the dev-loop file was not read, which is not "no line".
export function noModels(agent, text) {
  if (!takesModel(agent.run)) return `${agent.name} takes no model from Home: its command starts with ${agent.run?.[0] ?? "another program"}.`;
  if (text == null) return "The dev-loop file could not be read.";
  return `${agent.name} has no ${agent.key}-models line in .claude/dev-loop.md.`;
}
// What a model's button or radio sends, and the check of what came back: the name must still be offered and still start the model the page showed.
export const pickValue = (m) => `${m.name}:${m.model}`;
export function pickedModel(agent, value, text) {
  const i = value.indexOf(":"), name = i < 0 ? value : value.slice(0, i), shown = i < 0 ? null : value.slice(i + 1);
  if (shown === null) return { refused: "That button is from an older page. Nothing started. Load the page again." };
  if (text == null && takesModel(agent.run) && agent.key !== "claude") return { refused: "The dev-loop file could not be read, so the model is not known. Nothing started. Try again." };
  const m = modelsOf(agent, text).find((x) => x.name === name);
  if (!m) return { refused: `${agent.name} has no model ${name} now. Nothing started. Pick again.` };
  if (m.model !== shown) return { refused: `${name} is now ${m.model} for ${agent.name}, not the model the page showed. Nothing started. Pick again.` };
  return { name };
}
// The command with this model in place of one it already names: Codex refuses --model given twice, and a pi run can name a provider and a model.
// A command that starts another program first (ollama launch claude, python3 -m wrapper) is the person's own choice and is passed on as it is.
export function withModel(argv, model) {
  if (!model || !takesModel(argv)) return argv;
  const named = /^(-m|--(model|provider)(=|$))/, kept = argv.filter((a, i) => !named.test(a) && !/^(-m|--model|--provider)$/.test(argv[i - 1] ?? ""));
  return [...kept, "--model", model];
}
// The agent a launch defaults to: the one on the track (its lead first, as the row's chip picks it), when this machine has it installed;
// else Herdr's most-picked installed one (knownAgents is ordered that way); null when nothing is installed or the list is unknown.
export function pickAgent(list, agents = []) {
  const ok = (list ?? []).filter((a) => a.installed);
  for (const a of [lead({ agents }), ...agents]) { const m = a && ok.find((x) => x.key === a.key); if (m) return m; }
  return ok[0] ?? null;
}

// --- the run engine (muster). Surface API 3: `status --json`. Another API number is refused, never guessed at.
export const MUSTER_API = 3;
const BACKENDS = ["files"]; // `files` is the one value `muster status --json` gives `backend`
// One exec per machine. When muster is configured: "@@<backend> <exit code>" then what `status --json` printed, then one "@@<backend>-has <flag>"
// line for each of --bug, --issue and --mode that its `launch --help` names (they arrive with phase 7). Nothing configured prints nothing.
// Configured: the command plus its settings file. Always exits 0.
export const MUSTER_SCRIPT = `one() { n=$1; shift; out=$("$@" status --json 2>&1); printf '@@%s %s\\n%s\\n' "$n" "$?" "$out"
  h=$("$@" launch --help 2>/dev/null); for f in bug issue mode; do case $h in *"--$f "*|*"--$f]"*|*"--$f="*) printf '@@%s-has %s\\n' "$n" "$f";; esac; done; }
command -v muster >/dev/null 2>&1 && [ -f "\${MUSTER_HOME:-$HOME/.muster}/config.toml" ] && one files muster
exit 0`;
// The status as plain data, every run and request tagged with its backend. { ok: false, error }: this Forge cannot read it.
// lockedIn: only an explicit true counts, so a status that leaves the key out is never shown as shut in.
// worktreeOwn: the engine's worktree_own when it prints a boolean; null when it prints none (an engine older than #504), which keeps the rules tracks() had before.
const DELIVERY_LABELS = new Map([
  ["waiting", "Answer waiting for delivery"],
  ["sending", "Sending answer"],
  ["uncertain", "Answer delivery unconfirmed"],
  ["failed", "Answer delivery failed"], // a delivered answer gets no line: an older engine still lists one
]);

export function deliveryLines(run) {
  return (run?.deliveries ?? []).map(({ phase, reason, action }) => {
    const label = DELIVERY_LABELS.get(phase);
    return label ? [label, reason !== label && reason, action].filter(Boolean).join(" · ") : "";
  }).filter(Boolean);
}

export function runs(status, backend) {
  if (!status || typeof status !== "object") return { ok: false, error: "status printed no JSON object" };
  if (status.api !== MUSTER_API) return { ok: false, error: `it speaks surface API ${status.api ?? "?"} and this Forge reads ${MUSTER_API}: update forge` };
  const str = (v) => (typeof v === "string" && v ? v : null), list = (v) => (Array.isArray(v) ? v : []);
  const askOf = (ask) => str(ask?.id) && Array.isArray(ask.questions) && ask.questions.length
    && ask.questions.every((q) => str(q?.text) && Array.isArray(q.options) && q.options.every((o) => typeof o === "string"))
    ? { ask: { id: ask.id, questions: ask.questions.map(({ text, options }) => ({ text, options })) } } : null;

  const statusState = (r) => {
    const state = String(r.state ?? "").split(":")[0];
    return state === "finished" && !str(r.run_state) ? "merged" : state;
  };
  const replyWhy = (v) => (typeof v === "string" && v ? v.slice(0, 200) : null); // the engine's reason a message cannot be sent; bounded, drawn escaped
  // The run's last 2 hours in 24 buckets. It moves with the clock, the lists too: what draws it keeps all of it out of the page streams' digest (server.js, draw), or the open pages redraw at most reads.
  const activityOf = (a) => {
    const lists = ["tools", "failed", "waiting", "commits"];
    return Number.isInteger(a?.step) && Number.isInteger(a.end) && lists.every((k) => Array.isArray(a[k]) && a[k].length === 24 && a[k].every(Number.isInteger))
      ? { activity: { step: a.step, end: a.end, ...Object.fromEntries(lists.map((k) => [k, a[k]])) } } : null;
  };
  const why = new Map(list(status.blocked).filter((b) => b && str(b.card)).map((b) => [b.card, str(b.reason) ?? "blocked"])); // card -> why its launch or setup failed
  const waits = new Map(list(status.blocked).filter((b) => b?.block_kind === "needs_input" && str(b.run_card) && str(b.reason)).map((b) => [b.run_card, b.reason]));
  const rs = list(status.runs).filter((r) => r && str(r.card) && (str(r.branch) || r.kind === "full-access" && r.worktree_presence === "unavailable")).map((r) => ({
    backend, card: r.card, repo: str(r.repo), clone: str(r.clone), branch: str(r.branch), worktree: str(r.worktree), agent: str(r.agent),
    lockedIn: r.locked_in === true, role: str(r.role),
    kind: str(r.kind), ...(str(r.phase) ? { phase: r.phase } : null), reply: r.reply === true, replyWhy: replyWhy(r.reply_why),
    ...(r.run_state === "asking" && waits.has(r.card) ? { waitReason: waits.get(r.card) } : {}),
    ...(r.reply === true && r.kind === "full-access" ? askOf(r.ask) : null),
    canStop: r.can_stop === true,
    stop: ["requested", "stopping", "failed", "stopped", "merged"].includes(r.stop?.phase) ? { phase: r.stop.phase, error: str(r.stop.error) } : null,
    stopPr: str(r.stop_pr),
    ...(Array.isArray(r.deliveries) ? { deliveries: r.deliveries.filter((d) => str(d?.id) && DELIVERY_LABELS.has(d.phase))
      .map((d) => ({ id: d.id, phase: d.phase, reason: str(d.reason) ?? "", action: str(d.action) ?? "" })) } : {}),
    chat: r.chat && typeof r.chat === "object" && str(r.chat.id) && str(r.chat.agent) ? { id: r.chat.id, agent: r.chat.agent, lines: r.chat.lines === true, interrupt: r.chat.interrupt === true, state: ["working", "blocked"].includes(r.chat.state) ? r.chat.state : "idle", reply: typeof r.chat.reply === "boolean" ? r.chat.reply : null, replyWhy: replyWhy(r.chat.reply_why) } : null, // state: the engine's own word (chat.state_of); Home never works it out from the run's state (#740)
    approve: r.approve && typeof r.approve === "object" && typeof r.approve.text === "string" && typeof r.approve.id === "string" && r.approve.id ? { text: r.approve.text, id: r.approve.id } : null,
    worktreeOwn: typeof r.worktree_own === "boolean" ? r.worktree_own : null, state: statusState(r), text: str(r.text) ?? "", step: str(r.step), runState: str(r.run_state), actor: str(r.actor), why: str(r.why),
    ...(["available", "unavailable", "removed"].includes(r.worktree_presence) ? { worktreePresence: r.worktree_presence } : {}),
    tasks: r.tasks?.total > 0 ? { done: Number(r.tasks.done) || 0, total: Number(r.tasks.total) } : null,
    pr: str(r.pr), title: str(r.title), at: Number(r.updated_at) || 0, ...activityOf(r.activity), blocked: why.get(r.card) ?? null,
    base: str(r.base), release: r.release && typeof r.release === "object" ? { branch: str(r.release.branch), state: str(r.release.state), deploy: str(r.release.deploy), carriedBy: Number(r.release.carried_by) || null } : null,
  })).filter((r) => r.state !== "archived"); // its card is gone: a branch that reuses the name is a new track
  const qs = list(status.requests).filter((q) => q && str(q.id) && (str(q.run_card) || q.kind === "cleanup")).map((q) => ({ // a cleanup request may name no run
    backend, id: q.id, kind: q.kind, run_card: q.run_card, // run_card: the run's card. `card` is a permission's {command, why}, not an id
    questions: list(q.questions).map((x) => ({ text: String(x?.text ?? ""), multi: !!x?.multi, hints: list(x.options).map((o) => String(o?.description ?? "")) })),
    choices: list(q.choices), actions: q.actions ?? null, recommended: q.recommended ?? null, card: q.card ?? null, unready: q.unready && typeof q.unready === "object" && str(q.unready.label) ? { label: str(q.unready.label), why: str(q.unready.why) ?? "", stuck: !!q.unready.stuck } : null, tool: q.tool?.name ?? null, note: q.note ?? null,
    checks: str(q.checks?.result), // what GitHub's checks said at the engine's last reading: "passed", "running", or why not. Its time is left out: it changes with each reading
    release: q.release && typeof q.release === "object" ? { ask: str(q.release.ask), branch: str(q.release.branch), changes: list(q.release.changes) } : null,
    worktree: str(q.run?.worktree), workspace: str(q.run?.workspace),
    repo: str(q.run?.repo), // the repository of the request's run ("owner/name"): a cleanup request's row names it
  }));
  const needed = list(status.reviews).filter((v) => (v?.kind === "design-needed" || v?.kind === "start-needed") && str(v.card) && str(v.repo) && Number.isInteger(v.issue)).map((v) => ({ backend, kind: v.kind, card: v.card, run_card: str(v.run_card), repo: v.repo, issue: v.issue, title: str(v.title) ?? "", reason: str(v.reason) ?? "" }));
  const problems = list(status.problems).filter((p) => p && str(p.card) && str(p.text)).map((p) => ({ backend, card: p.card, kind: str(p.kind), text: p.text, at: Number(p.at) || 0 }));
  for (const b of list(status.blocked)) {
    if (b?.block_kind === "needs_input" && rs.some((r) => r.card === b.run_card && r.waitReason)) continue;
    if (!str(b?.card) || !str(b.reason) || rs.some((r) => r.card === b.card) || problems.some((p) => p.card === b.card) || qs.some((q) => q.id === b.card)) continue;
    problems.push({ backend, card: b.card, kind: str(b.block_kind), text: b.reason, title: str(b.title), at: 0, run: b.card.endsWith(":activation") ? str(b.run_card) : null }); // run: the run of an activation row (engine/muster/inbox.py), which Done records; null for every other row
  }
  const clones = list(status.repos).map((r) => str(r?.path)).filter(Boolean);
  return { ok: true, runs: rs, requests: qs, needed, problems, ...(status.complete === false ? { omitted: list(status.omitted).length, omittedCards: list(status.omitted).map((s) => /^([^:]+):/.exec(s)?.[1] ?? "runs") } : {}), ...(clones.length ? { clones } : {}) };
}
// MUSTER_SCRIPT's stdout and the entry stored before, as the next entry { files? }. null: muster is not configured here.
// Exit 0: the last line that opens with "{" is the status, and `has` lists the launch flags that backend named. A failure keeps
// the last runs and adds `error` (stale beats empty); so does a code-0 section whose JSON does not parse.
export function musterEntry(out, prev = null) {
  const next = {}, has = {}, parts = (out ?? "").split(/^@@/m).slice(1).map((p) => p.split("\n").filter(Boolean));
  for (const [head] of parts) { const m = /^(files)-has (\w+)$/.exec(head); if (m) (has[m[1]] ??= []).push(m[2]); }
  for (const [head, ...body] of parts) {
    const [b, code] = head.split(" ");
    if (!BACKENDS.includes(b)) continue;
    const { error: _was, ...last } = prev?.[b] ?? { ok: false };
    if (code === "0") { try { next[b] = { ...runs(JSON.parse(body.reverse().find((l) => l.startsWith("{"))), b), has: has[b] ?? [] }; } catch { next[b] = { ...last, error: "status printed no JSON" }; } continue; }
    next[b] = { ...last, error: (body.pop() ?? `status exited ${code}`).replace(/^muster: /, "") };
  }
  return Object.keys(next).length ? next : null;
}
// What the views read: the runs and requests, and the launch flags. starts: muster answered, so Home can start new work. null: it did not answer.
export function musterView(entry) {
  const ok = BACKENDS.filter((b) => entry?.[b]?.ok);
  return ok.length ? { backends: ok, runs: ok.flatMap((b) => entry[b].runs), requests: ok.flatMap((b) => entry[b].requests), needed: ok.flatMap((b) => entry[b].needed ?? []), problems: ok.flatMap((b) => entry[b].problems ?? []), has: entry.files?.ok ? entry.files.has ?? [] : [], starts: entry.files?.ok === true } : null;
}
// What a stored entry's `error` says when the status command gave no answer at all: it ran past its time, or could not run (#867).
export const NO_ANSWER = "Forge couldn’t refresh runs. Some may be old or missing";
// The last read's failure, for the health indicator. A person reads these, so they name what failed, not the product.
export const musterErrors = (entry) => BACKENDS.flatMap((b) => entry?.[b]?.error ? [`run start: ${entry[b].error}`] : entry?.[b]?.omitted !== undefined ? [`Run list incomplete — ${entry[b].omitted} ${entry[b].omitted === 1 ? "run" : "runs"} could not be read`] : []);
// A Herdr program key (knownAgents) as the kind `launch --agent` takes; null: the engine cannot start it (a custom key such as claude-alt).
const KINDS = { claude: "claude", codex: "codex", pi: "pi", omp: "omp" };
export const kindFor = (key) => (Object.hasOwn(KINDS, key) ? KINDS[key] : null);
// A run Home may archive: one the engine marked blocked (a failed launch, a session that ended before its pull request, a pipeline that stopped),
// or a Full access run whose agent's session ended (the engine's run state ended-session: no agent is left to take a Reply, #662),
// with no open request (it has Answer) and no release still pending. Nothing else:
// a done run is retired by cleanup itself, and a turn/ended/reviewed run may be a pipeline between sessions or a merge already answered.
const stopEnded = (r) => ["stopped", "merged"].includes(r?.stop?.phase);
export function archivable(r, requests = []) {
  if (!r || r.release && !["live", "released", "rolled-back", "held", "unreleased"].includes(r.release.state)) return false;
  if (unavailable(r)) return !requests.length;
  // A stuck Merge can outlive its agent. The engine checks for live sessions again under lock.
  if (requests.length) return r.kind === "full-access" && r.worktreePresence === "available" && r.runState === "waiting"
    && !r.stop && !r.reply && !r.chat && !r.ask && !r.approve && requests.length === 1
    && requests[0].unready?.stuck === true && requests[0].kind === "build" && requests[0].actions?.includes("merge");
  return stopEnded(r) || !r.stop && (!!r.blocked || r.runState === "ended-session");
}
export const archiveArgv = (r) => ["archive", r.card];
export const stoppable = (r) => r?.kind === "sandboxed" && (r.stop ? r.stop.phase === "failed" : r.canStop === true);
export const stopLabel = (r) => stoppable(r) ? (r.stop ? "Retry stop" : "Stop") : null;
export const stopArgv = (r) => ["stop", r.card];
// Done on a Make it live row: the person says the merged change is active, and Home checked nothing. So it is always --unverified, and the
// evidence (read from stdin) says so. A checked activation is the coordinator's: muster activated with the live check's output.
export const activatedArgv = (p) => ["activated", p.run, "--evidence", "/dev/stdin", "--unverified"];
export const ACTIVATED = { label: "Done", evidence: "The human marked this done in Home. It was not checked.", confirm: "Mark this change as done? Home records that you reported it active and that nobody checked it. The row leaves Home.", refused: "That row is gone, or it is not an activation. Nothing ran.", changed: "That row changed. Nothing ran. Read it again, then tap Done.", failed: "Done failed" };
// A run Home may try again: one whose launch failed (the engine's state launch-failed, whose own words are "recover it or archive it"), with no open request.
// No other blocked state: muster recover means other things there (docs/decisions/2026-12-15-home-retry-failed-launch.md).
export const retryable = (r, requests = []) => covered(r) && !r.stop && r.runState === "launch-failed" && requests.length === 0;
export const retryArgv = (r) => ["recover", r.card, "--background"];
// The words of Try again.
export const RETRY = { label: "Try again", tip: "Start this run's launch again", done: "The launch is being tried again. Home will show its outcome.", refused: "That launch cannot be tried again now.", running: "That launch is being tried again now. Wait for it.", failed: "Try again failed" };
// The arguments of a Reply (engine/muster/track.py reply): the human's text, sent to a Full access run's agent by its inbox or its own app-server.
// `=` keeps a text that starts with "-". Returns { argv } or { error }: the words the row shows.
export const replyArgv = (run, text, session = null, expectAsk = null, images = []) => (String(text ?? "").trim() || images.length ? { argv: ["reply", run.card, `--text=${String(text ?? "").trim()}`, ...(session ? [`--session=${session}`] : []), ...(expectAsk !== null ? [`--expect-ask=${expectAsk}`] : []), ...images.map((p) => `--image=${p}`)] } : { error: "Type a message first." });
// The arguments of a Stop (engine/muster/track.py interrupt): a Stop of the chat's agent's turn, by its inbox or its own app-server. session: the chat's id, so a newer session gets nothing.
export const interruptArgv = (run, session = null) => ({ argv: ["interrupt", run.card, ...(session ? [`--session=${session}`] : [])] });
// The Send and Stop of a terminal chat (docs/decisions/2026-12-17-terminal-chat.md): always drawn; null means it can run, a string is why not.
export const TERM_OFF = { dialog: "A dialog is open in the terminal. Answer it first.", gone: "The agent's session has ended.", noStop: "Stop is not available for this agent's terminal.", idle: "The agent is not working.", stopDialog: "Stop is off while a dialog is open." };
export const termControls = (state, caps) => ({
  send: state === "gone" ? TERM_OFF.gone : state === "blocked" ? TERM_OFF.dialog : null,
  stop: state === "gone" ? TERM_OFF.gone : state === "blocked" ? TERM_OFF.stopDialog : !caps.interrupt ? TERM_OFF.noStop : state !== "working" ? TERM_OFF.idle : null,
  hint: state === "working" ? "It reaches the agent when this turn ends." : "",
});
// The arguments of an approval (engine/muster/track.py approve): an answer to a Full access run's Codex agent through its own app-server. The engine's approve key says when; Home never decides that.
// --expect: the id of the approval as the engine has it now; actions.js approve first checks it is the one the surface drew.
export const approveArgv = (run, input) => { const base = ["approve", run.card, `--expect=${run.approve.id}`]; return input?.allow ? { argv: [...base, "--allow"] }
  : input?.deny ? { argv: [...base, "--deny", ...(String(input.message ?? "").trim() ? [`--message=${String(input.message).trim()}`] : [])] } : { error: "Allow or deny." }; };
// The program and arguments of an engine subcommand.
export const musterCmd = (args) => ["muster", args];
// The line Home shows after an answer that worked: what was answered, then what the engine printed about it.
// printed: `<status>: <outcome>`, or the status word alone, which says nothing to a person and is dropped.
export function answeredLine(req, input, printed) {
  const what = req.kind === "permission" ? (input.allow ? "Allowed" : "Denied") : input.text != null ? "a note" : (input.picks ?? []).flat().join(", ");
  const rest = String(printed ?? "").replace(/^(?:answered|executing|done)(?:: | · |$)/, "").split(/\s*\n\s*/).filter(Boolean).join(" ");
  return `Answered: ${what}${rest ? ` · ${rest}` : ""}`;
}

// The arguments of one answer (engine/muster/inbox.py answer): a permission takes --allow or --deny [--message]; any other kind takes --choice once per
// listed question, in order (a multi-select's value is a JSON array of labels), or --text when it lists one question. `=` keeps a value that starts with "-".
// input: { allow } | { deny, message? } | { text } | { picks: [label | [labels]] }. Returns { argv } or { error }: the words the row shows.
export function answerArgv(req, input) {
  const base = ["decisions", "answer", req.id], n = req.questions.length;
  if (req.kind === "permission") {
    if (input.allow) return { argv: [...base, "--allow"] };
    return input.deny ? { argv: [...base, "--deny", ...(input.message?.trim() ? [`--message=${input.message.trim()}`] : [])] } : { error: "Allow or deny." };
  }
  if (input.text != null) {
    if (!input.text.trim()) return { error: "Type a note first." };
    return n === 1 ? { argv: [...base, `--text=${input.text.trim()}`] } : { error: "A typed note answers one question; this request has several. Pick a choice for each." };
  }
  const picks = Array.from({ length: n }, (_, i) => (input.picks ?? [])[i]); // a sparse array has holes: they read as unpicked
  if (picks.some((p) => p == null || (Array.isArray(p) && !p.length))) return { error: n === 1 ? "Pick a choice." : `Pick a choice for each of the ${n} questions.` };
  return { argv: [...base, ...picks.map((p) => `--choice=${Array.isArray(p) ? JSON.stringify(p) : p}`)] };
}
// What Home says when the release code does not let a Release through (the adapter's checkCode gives the key).
export const RELEASE_CODE = {
  wrong: "Wrong release code. Nothing ran.",
  unset: "No release code is set. Set one in the terminal. Nothing ran.",
  unreadable: "The stored release code cannot be read. Set it again in the terminal. Nothing ran.",
  locked: "Release and roll back are stopped for 15 minutes after 5 wrong codes. Nothing ran.",
  failed: "Could not check the release code. Nothing ran.",
}; // the same words for a Release and a roll back: both ask for the code
// The two choices that move the deploy branch, on a request with `release`.
export const RELEASE_PICKS = ["Release now", "Roll back"];
// Release now and Roll back are answered on the release origin only (the loader core is told by `release`).
export const RELEASE_ELSEWHERE = "Release now and Roll back are answered on the release page. Nothing ran.";
export const RELEASE_ONLY = "Only Release now and Roll back are answered on the release page. Nothing ran.";
// Merge is the one answer that cannot be taken back: Home asks before it runs.
export const isMerge = (req, j) => req.kind === "build" && req.actions?.[j] === "merge";

export const notNow = (q) => `Not now: ${q.unready.why}`; // the engine's own refusal words (inbox.answer)
// The one line Home asks before an answer that cannot be taken back, or null. A merge into a branch that deploys says so (phase 4's line said
// "Nothing is deployed" for every merge). run: the request's run, for its base branch.
export function confirmOf(req, j, run) {
  const label = req.choices?.[0]?.[j], r = req.release;
  if (isMerge(req, j)) return `Merge now, as it stands? ${!r?.branch ? "Nothing is deployed." : r.branch === run?.base ? `${r.branch} deploys: the deploy starts.` : `Nothing is deployed until it is released to ${r.branch}.`}`;
  if (r && label === "Release now") return `Release now? This moves ${r.branch} and starts the deploy.${r.changes?.length > 1 ? ` It releases ${r.changes.length} changes.` : ""}`;
  if (r && label === "Roll back") return `Roll back now? What that release carried is reverted, and ${r.branch} moves again.`;
  if (req.kind === "cleanup" && label === "Back up and remove") return `Back up and remove? The run is archived, and its workspace is removed after a backup.${req.worktree ? ` Folder: ${req.worktree}.` : ""}${req.workspace ? ` Workspace: ${req.workspace}.` : ""}`;
  return null;
}

// Kinds that have locked-in roles (engine/muster/roles.py ROLE_KINDS). On the herdr TUI and Orca the engine refuses a pi or omp run start before any card, and Home shows that line.
const ROLE_KINDS = new Set(["claude", "codex", "pi", "omp"]);
// Whether "Sandboxed" is drawn: an engine answers on that machine and the agent's kind has roles. False: Start offers only Full access.
export const canStartRun = ({ muster, kind }) => !!muster && ROLE_KINDS.has(kind);
// Where it works, the Start work dialog's three places. The skills ask the same with two answers: Full access (a terminal or Forge) and Sandboxed (docs/decisions/2026-12-01-full-access-sandboxed.md). off: why that place can open no agent when its program does not answer.
export const PLACES = {
  terminal: { label: "Terminal", text: "Opens in a Herdr pane on your Mac. Has your tools and logins. You can also chat with it here.", off: "No Herdr window is open on this machine." },
  forge: { label: "In Forge", text: "No terminal window. You chat with it here, from any device. Has your tools and logins.", off: "Forge can’t reach agents on this machine." },
  sandboxed: { label: "Sandboxed", text: "Works on a copy of the code with no internet and no logins. Each step is checked. Keeps going when you leave.", off: "Forge can’t reach agents on this machine." },
};
export const NO_KIND = "No agent that can start there is installed on this machine.";
export const NONE_PROVEN = "No agent on this machine is proven to start there. Pick another place in Start work.";
export const noPlace = (name) => `An agent starts it, and no place that is open now can start ${name}.`;
export const notHere = (how, name) => `${how === "forge" ? "Forge" : "A terminal"} cannot start ${name}. Pick another agent or another place.`;
export const NO_OPENER = "An agent starts it, and none can open now: not in a terminal and not in Forge.";
// It may decide: [mode, label, what happens], in the order drawn (docs/decisions/2026-12-01-decide-together.md).
export const MODES = [["ask", "Ask me", "It asks you each question."],
  ["auto", "Auto: small choices", "It takes the usual answer for small questions. The design and the merge stay yours."],
  ["yolo", "Yolo: everything", "It also merges when the tests and the review pass."]];
// The first `<name>: ` line of a dev-loop file decides, as in the skills and the hook; a value not in the list is null.
const setting = (text, name, values) => { const v = new RegExp(`^${name}: (.*)$`, "m").exec(text ?? "")?.[1]; return values.includes(v) ? v : null; };
// The answer a repo preselects: the exact line `build-with: full-access|sandboxed` of its dev-loop file (the setup skill writes it); null when absent.
export const buildWith = (text) => setting(text, "build-with", ["full-access", "sandboxed"]);
// The mode a repo starts runs at: the exact line `mode: ask|auto|yolo` of its dev-loop file; null when absent.
export const startHarness = (text) => setting(text, "start-harness", ["claude", "codex", "pi", "omp"]);
export const startPlace = (text) => setting(text, "start-place", ["terminal", "forge"]);
export const modeOf = (text) => setting(text, "mode", ["ask", "auto", "yolo"]);
// Whether the agent is started never to ask (#880): a Claude at auto or yolo.
export const neverAsks = (key, mode) => key === "claude" && (mode === "auto" || mode === "yolo");
// Every icon of Lucide: name -> [markup, search words].
const LUCIDE = JSON.parse(readFileSync(new URL("./vendor/lucide.json", import.meta.url), "utf8")), LUCIDE_NAMES = Object.keys(LUCIDE);
export { REPO_ICONS };
// A repository's icon: the exact line `icon: <name>` of its dev-loop file when Lucide has the name, else the one the base name of its folder picks (path; not its label, which gets longer when two folders share a name).
export const repoIcon = (path, text = null) => setting(text, "icon", LUCIDE_NAMES) ?? iconByName(path);
// The answer with the drawings of the icons that app/icons.js may not have. Markup comes only from the vendored file, never from a repository or another machine.
export const withArt = (data, names) => {
  const art = Object.fromEntries(names.filter((n) => Object.hasOwn(LUCIDE, n) && !REPO_ICONS.includes(n)).map((n) => [n, LUCIDE[n][0]]));
  return Object.keys(art).length ? { ...data, art } : data;
};
// The answers Start runs with: the person's pick, else the repo's line (build-with: sandboxed picks Sandboxed, anything else Full access; mode:), else Full access and Ask.
export const wayOf = (pick, line) => pick ?? (line === "sandboxed" ? "sandboxed" : "full-access");
export const REFUSED = "That agent cannot start a run yet. Pick another agent, or another place.";
// The Start dialog's whole choice. offer: "Sandboxed" is drawn for `kind`. key: what Start runs (sandboxed only while offered and wanted).
// refused: the question was drawn for the Start button's agent (startKind) with Sandboxed wanted, and `kind`, picked from the menu, has no roles.
export function startWay({ muster, startKind, kind, pick = null, line = null }) {
  const shown = canStartRun({ muster, kind: startKind });
  const want = shown ? wayOf(pick, line) : "full-access"; // no question drawn for the Start button's agent: always full-access
  const offer = canStartRun({ muster, kind });
  return { offer, key: offer && want === "sandboxed" ? "sandboxed" : "full-access", refused: !offer && want === "sandboxed" && shown };
}
export const modeFor = (pick, fileMode) => pick ?? fileMode ?? "ask";
// The line under "Sandboxed": what the agent will do, from what the window can see. The agent reads the text and may route another way.
export function sandboxedLine({ issue = null, draft = null } = {}) {
  if (draft) return draft.plan ? `It starts from the plan ${draft.plan}.` : `It starts from the approved design ${draft.design}.`;
  if (issue && kind(issue) === "bug") return `#${issue.number} is a bug. It finds the cause, then asks you: fix it, record engine check facts, or dismiss it.`;
  return "It writes the design with you in a tab first. After your yes, it builds sandboxed.";
}
// Home follows the session it opened. A second build agent can leave that run idle.
const INLINE = "--build-in current-session";
const FULL_ACCESS = `--build-with full-access ${INLINE}`;

// What Start sends to /forge:start (taskFor's args): the issue or the brief, then the flags as the last line. agent: the kind a launch takes
// (kindFor), given only for Sandboxed, which adds --sandboxed; null for Full access, which sends --build-with full-access (a repo with build-with: sandboxed must not undo the pick). alsoIssue: the brief asks for an issue too.
// pictures: paths of saved pictures, each named in the line that the chat uses (`named` in engine/muster/pictures.py).
export function startArgs({ issue = null, title = "", brief = "", alsoIssue = false, mode = "ask", agent = null, pictures = [] }) {
  const flags = `--mode ${mode} ${agent ? `--sandboxed --agent ${agent}` : FULL_ACCESS}`;
  const extra = [brief.trim(), pictures.map((p) => `Picture: ${p}`).join("\n")].filter(Boolean).join("\n\n");
  if (issue) return extra ? `#${issue.number}\n\n${extra}\n\n${flags}` : `#${issue.number} ${flags}`; // extra: what the person typed beside the issue they picked
  return `${title}${extra ? `\n\n${extra}` : ""}${alsoIssue ? "\n\nAlso open a GitHub issue for this so it shows in the backlog if it stalls." : ""}\n\n${flags}`;
}
// `launch` arguments of a run start (merge design, point 5), one shape per start. file: the design or plan relative to the clone, or the brief
// file's absolute path. `=` keeps a title or a test command that starts with "-". issue: its number, only when that engine's launch takes --issue.
export function runArgv({ root, branch, title, from, file, verify = "", kind, issue = null, mode = null }) {
  const start = { design: ["--design", file], plan: ["--plan", file], job: ["--brief", file, "--role", "coder", `--verify=${verify.trim()}`], bug: ["--bug", file] }[from];
  return ["launch", "--cwd", root, "--branch", branch, `--title=${title}`, ...start, "--agent", kind, ...(issue ? ["--issue", String(issue)] : []), ...(mode && mode !== "ask" && from !== "job" ? ["--mode", mode] : [])];
}

// The branch a draft's run takes: the one its plan's header names (the engine's branch rule, engine/muster/adhoc.py BRANCH), else feat/<slug>.
export function draftBranch(planText, slug) {
  return /^\**Branch:?\**:?\s*`((?:feat|fix|chore|deps)\/[a-z0-9][a-z0-9._-]*)`/m.exec(planText ?? "")?.[1] ?? `feat/${slug.toLowerCase().replace(/[^a-z0-9._-]+/g, "-").replace(/^[^a-z0-9]+/, "") || "work"}`;
}

// The action button's label: the forge verb the branch is at. The PR decides first (docs vanish from `diff base...HEAD` after a rebase onto
// merged docs, and fix/ branches never have any); then which docs exist. /forge:start routes by itself; this is for the human.
export function nextLabel(t) {
  if (t.pr) { const p = progress(t.pr.body); return !t.pr.isDraft || (p.total > 0 && p.done === p.total) ? "Review" : "Resume"; }
  if (!t.design) return "Start";
  if (!t.plan) return "Plan";
  return "Build";
}
// The args /forge:plan gets for a draft on main. mode: the Start dialog's pick, or null.
export const draftArgs = (d, mode = null) => `${d.plan ? `${d.design ?? d.plan} — the plan ${d.plan} is already written: skip authoring and go straight to the build` : d.design}${mode ? ` --mode ${mode} ${FULL_ACCESS}` : ""}`;
// A track's worktree that can go: a merged track's, or an empty one's (isEmpty). Home removes it itself, with git (step in actions.js): no agent.
const REMOVE_STEP = { kind: "remove", label: "Remove worktree" };
// An empty track: a worktree with no commit of its own, no pull request, no agent and no run (an archived run is not listed). Unknown ahead (null) is not empty.
// Its files may still be unsaved: git worktree remove refuses tracked edits and untracked files, and Home says so (#663).
// Files git ignores (.env, build output) go with the worktree, as cleanup treats them (engine/muster/cleanup.py docstring).
export const isEmpty = (t) => !!t?.path && !t.merged && t.ahead === 0 && !t.pr && !t.run && !(t.agents ?? []).length;
export const OPEN_AGENT = "Open agent"; // the one word on a button that goes to an agent, in both Homes
// A track's next step, as data: every surface draws its own button from it. blocked first, then working, then unknown: the same pick as the row's chip and reason.
// unknown: the agent may still work, so its button is Open agent too and no second agent starts in its worktree.
export function nextStep(t) {
  if (unavailable(t.run) || t.worktreeUnavailable) return null;
  if (!t.path) return { kind: "pr", label: "Open PR", url: t.pr.url };
  const a = lead(t);
  // A merged track of the engine: a question its relay agent still holds counts no more (needsWhat, relayWaiting). An agent that works, or that nobody can read, keeps Open agent.
  const asksOld = t.merged && covered(t.run) && t.agents.some((x) => x.status === "blocked") && t.agents.every((x) => x.status === "blocked" ? x.mux === "relay" : !["working", "unknown"].includes(x.status));
  if (asksOld) return { ...REMOVE_STEP, waiting: true };
  if (["blocked", "working", "unknown"].includes(a?.status)) return { kind: "focus", label: OPEN_AGENT, address: a.address, mux: a.mux };
  if (t.merged && !t.archived) return REMOVE_STEP;
  return { kind: "agent", label: t.archived ? "Start" : nextLabel(t), path: t.path, task: { skill: "start", args: INLINE } }; // /forge:start is the only begin verb: it reads the branch and routes
}
export const draftStep = (d, mode = null) => ({ label: d.plan ? "Dispatch" : "Plan", task: { skill: "plan", args: draftArgs(d, mode) } });
export const designStep = (it) => it.needed.kind === "start-needed"
  ? { label: "Start it with Full access", task: { skill: "start", args: `#${it.needed.issue} ${FULL_ACCESS}` } } // no --mode: the repository's dev-loop file names the mode
  : { label: "Write the design", task: { skill: "brainstorm", args: designArgs(it.needed.issue) } };
// --- a row's action (docs/decisions/2026-12-13-home-engine-actions.md) ---
// ponytail: a row's action (rowAction, its step kinds) lives in model.js because it reads only what model.js already makes: the row, its lane and the repository
// that Home shows. It is a candidate for a file of its own. Move it out when a row's action needs more than those three: the state of a surface (a tap that was
// remembered, a field that is open), or anything read from the machine.
// The kinds of step a row can have. Each Home names every one: how it does it, or that it draws nothing (WEB_STEPS in home/server.js, STEP_TAPS in main.js).
// row-action.test.js walks every kind through Web Home.
export const STEP_KINDS = ["issue", "design", "draft", "tab", "focus", "remove", "agent"];
// A row's step: what its button starts or opens, apart from Answer and Reply. it: the row's item.
// A run that owns its worktree, or has none, gets "tab": a second agent must never start in the engine's worktree, so only the run's own tab can be opened.
const rowStep = (lane, it) => {
  if (unavailable(it.run) || it.worktreeUnavailable || !it.path && it.run?.worktreePresence === "removed") return null; // removed: no tab, agent or worktree is left to open
  if (it.needed) return it.root ? { kind: "design", ...designStep(it) } : null;
  if (lane.key === "planned") return it.root ? { kind: "issue", label: it.paused ? "Resume" : "Start", issue: it.issue.number, root: it.root, on: it.on ?? null } : null;
  if (it.draft) return { kind: "draft", label: draftStep(it).label, slug: it.slug, root: it.root };
  if (it.run && (!it.path || ownsTree(it.run, it.merged))) return { kind: "tab", label: "Open tab" };
  return it.path ? nextStep(it) : null; // a row with a worktree: focus, remove or agent (nextStep gives "pr" only with no worktree)
};
// What a row of Home offers, as data: every surface maps it to its own tap and draws nothing for what it cannot do. lane: its lane (only its key is read).
// row: a row of homeLanes. here: the repository Home shows, or null. Gives { ask, step, remove, archive, retry }:
// ask: "answer" (the row has open requests), "approve" (none, and its run's Codex agent shows an approval dialog a key can answer), "reply" (none, and its run takes a Reply) or null. step: see rowStep and STEP_KINDS; a backlog row has an issue
// and no item. remove: a second step, "Remove worktree", for an empty track whose step is an agent step (isEmpty), else null. archive: whether Archive is offered (archivable). retry: whether Try again is offered (retryable). activated: whether Done is offered (a Make it live row). ask and step are two fields because web Home shows a track's step beside a Reply.
export const idleCleanup = (t) => {
  const r = t?.run;
  return !!(t?.path && t.branch && !t.merged && t.ahead === 0 && !t.dirty && !t.pr && !t.omitted && !t.worktreeUnavailable
    && r?.kind === "full-access" && r.runState === "waiting" && r.actor === "human"
    && r.worktreePresence === "available" && r.worktreeOwn === true && r.worktree === t.path && r.branch === t.branch
    && r.reply && r.chat?.id && r.chat.state === "idle" && r.chat.reply && !r.pr && !r.ask && !r.approve
    && !r.blocked && !r.stop && !r.release && !r.deliveries?.length && !t.requests?.length
    && (t.agents ?? []).every((a) => ["idle", "done"].includes(a.status)));
};
export function rowAction(lane, row, here = null) {
  const it = row.item ?? null;
  if (!it) return { ask: null, step: { kind: "issue", label: pausedBranch(row.issue) !== null ? "Resume" : "Start", issue: row.issue.number, root: here?.root ?? null, on: here?.on ?? null }, remove: null, archive: false, retry: false, activated: false };
  const step = it.run?.stop ? null : rowStep(lane, it);
  const stop = stopLabel(it.run);
  return { ...(stop ? { stop } : {}), ask: row.requests?.length ? "answer" : row.approve ? "approve" : row.reply ? "reply" : null, step, remove: idleCleanup(it) || step?.kind === "agent" && (it.archived || isEmpty(it)) ? REMOVE_STEP : null, archive: archivable(it.run, it.requests ?? []), retry: !unavailable(it.run) && retryable(it.run, it.requests ?? []), activated: !!it.problem?.run };
}
// --- what each screen shows, in order ---
// gh's statusCheckRollup as counts, or null for no list or an empty one. An entry is a CheckRun {status, conclusion} or a status context {state}.
const FAILED = new Set(["FAILURE", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE", "ERROR"]);
export function checksOf(rollup) {
  if (!Array.isArray(rollup) || !rollup.length) return null;
  const n = { passed: 0, failed: 0, running: 0 };
  for (const c of rollup) {
    const run = c?.__typename === "CheckRun";
    if (FAILED.has(run ? c.conclusion : c?.state)) n.failed++;
    else if (run ? c.status !== "COMPLETED" : ["PENDING", "EXPECTED"].includes(c?.state)) n.running++;
    else n.passed++;
  }
  return n;
}
// A track's tone. An item with no group (a design-needed issue, a kept workspace, a run with a problem) takes its lane's.
const STATUS_TONE = { needs: "you", stuck: "stop", wrap: "wrap", work: "work", idle: "idle", done: "done" };
// The engine's rows of a run whose agent has stopped and whose helpers, background commands or checks still run: nothing for the person to tap yet, no agent's turn, and it ends without a tap.
// `recommended` is a Sandboxed run's: its Merge cannot be tapped before the checks end. `merged`: its Release now waits for CI (who_acts in engine/muster/progress.py, for both).
const wraps = (r) => covered(r) && r.actor === "nobody" && (r.kind === "full-access" ? ["wrapping", "ready", "merged"] : ["recommended", "merged"]).includes(r.runState);
// A run that nobody acts on and that nothing will move soon: no agent did anything for a day, and no answer is on its way to it.
const rests = (r) => covered(r) && r.actor === "nobody" && r.runState === "idle" && !r.deliveries?.some((d) => d.phase === "waiting" || d.phase === "sending");
// What a row in Needs you waits for. The first that holds: release, answer, merge, review, other; but an unavailable worktree gives "other" before answer.
// A Merge that cannot work until somebody acts (unready.stuck, the engine's word) is no merge.
// A Full access run whose agent stopped (`waiting`) takes the person's message: an answer, also beside a Merge that cannot be tapped now (any unready), but after a merge that can be tapped or a review that waits.
function needsWhat(t) {
  const r = t.run, qs = t.requests ?? [], merges = qs.filter((q) => (q.actions ?? []).some((_, j) => isMerge(q, j)));
  const waits = covered(r) && r.kind === "full-access" && r.runState === "waiting" && r.actor === "human";
  if (idleCleanup(t)) return "agent-idle";
  if (qs.some(releaseAsk)) return "release";
  if (unavailable(r)) return "other";
  if (qs.some((q) => ["question", "permission", "feedback"].includes(q.kind)) || r?.approve || r?.ask || covered(r) && r.runState === "asking" && r.actor === "human"
    || relayWaiting(t) || (t.agents ?? []).some((a) => a.status === "blocked" && !(a.mux === "relay" && covered(r))) || waits && merges.some((q) => q.unready)) return "answer"; // a relay agent of a covered run: relayWaiting alone says when its question counts
  if (merges.some((q) => !q.unready?.stuck)) return "merge";
  if (qs.some((q) => q.kind === "design" || q.kind === "build") || t.pr?.state === "OPEN" && !t.pr.isDraft && (!covered(r) || r.actor === "human")) return "review";
  return waits ? "answer" : "other";
}
// A row's status, { group, sub }: the one rule for its tone, its words and the counts. group: needs, stuck, wrap, work, idle or done. sub, for needs only: what it waits for.
// It is not the lane: t.group (group() above) says where Home draws the row. A stuck row keeps its lane, and so does an idle one (In progress).
export function statusOf(t, lane = null) {
  const r = t.run, at = t.group ?? lane;
  if (r?.stop?.phase === "failed" || !r?.stop && r?.blocked && r.runState !== "stopped") return { group: "stuck", sub: null }; // a run that a person stopped has a reason in `blocked` too, and is over
  if (at === "needs") return { group: "needs", sub: t.group ? needsWhat(t) : "other" };
  if (at === "flight") return { group: t.draft || rests(r) ? "idle" : wraps(r) ? "wrap" : "work", sub: null };
  return { group: at === "done" ? "done" : "idle", sub: null };
}
export const toneOf = (t, lane = null) => STATUS_TONE[statusOf(t, lane).group];
function worktreeMessage(t) {
  if (!t.path || !t.merged || t.worktreeUnavailable || unavailable(t.run) || t.requests?.length || t.run?.stop || t.run?.ask || t.run?.approve || t.run?.deliveries?.length || ownsTree(t.run, true)) return null;
  if (t.dirty) return nextStep(t)?.kind === "focus" ? "Uncommitted changes. Choose Open agent to review them." : "Uncommitted changes. Commit or stash them in Terminal, then retry Remove worktree.";
  return t.run?.kind === "full-access" && t.run.runState === "merged" && nextStep(t)?.kind === "remove" ? "Choose Remove worktree when you’re finished." : null;
}
function headline(t, tone) {
  if (t.run?.runState === "quiet" && tone === "work") return t.run.text || t.run.why || "Quiet";
  const message = worktreeMessage(t);
  if (message) return "Merged · " + message;
  if (t.run?.stop) return ({ requested: "Stop requested", stopping: "Stop requested", failed: "Stopping failed", stopped: "Stopped", merged: "Merged" })[t.run.stop.phase];
  if (tone === "stop") return "The run is blocked";
  if (tone === "you" && idleCleanup(t)) return "Agent idle";
  if (tone === "you") {
    const qs = unavailable(t.run) ? (t.requests ?? []).filter(releaseAsk) : t.requests ?? [];
    if (qs.some(releaseAsk)) return "Release it";
    if (unavailable(t.run)) return "Worktree unavailable";
    if (qs.length) return qs.length > 1 ? `Answer ${qs.length} requests` : "Answer the request";
    if (t.run?.deliveries?.some((d) => d.phase === "uncertain")) return "Answer delivery unconfirmed";
    if (lead(t)?.status === "blocked") return "The agent asked you something";
    if (t.pr?.state === "OPEN" && !t.pr.isDraft) return "Review PR #" + t.pr.number;
    return "Needs you";
  }
  if (tone === "wrap") return "Wrapping up";
  if (tone === "work") { const p = t.progress; return p?.total && p.done < p.total ? `Building task ${p.done + 1} of ${p.total}` : "An agent is working"; }
  if (tone === "done") {
    if (t.pr && (t.merged || t.pr.state === "MERGED" || MERGED_RUN.has(t.run?.runState))) return "Merged as PR #" + t.pr.number;
    return t.pr?.state === "OPEN" ? `Ended. PR #${t.pr.number} is still open` : "Done";
  }
  const step = t.path && !rests(t.run) ? nextStep(t) : null; // the engine's run owns the worktree of an idle row: no step is offered there
  return step ? "Next: " + step.label : "Idle";
}
// When anything last happened on a track, in ms: its run, its last commit or a working agent. null: not known.
const lastOf = (t) => {
  const working = (t.agents ?? []).filter((a) => a.status === "working");
  const activity = working.map((a) => a.status_ms).filter((n) => typeof n === "number" && Number.isFinite(n) && n > 0);
  if (!t.run && working.length && !activity.length) return null;
  const times = [t.run?.at * 1000, t.at * 1000, ...activity].filter((n) => Number.isFinite(n) && n > 0);
  return times.length ? Math.round(Math.max(...times)) : null;
};
const sinceOf = (t, now) => {
  const d = age(lastOf(t) / 1000, now);
  return d == null ? null : d === "now" ? "Last change just now" : `Last change ${d} ago`;
};
const AGENT_TONE = { blocked: "you", working: "work", done: "done" };
const REVIEW = { APPROVED: "Approved", CHANGES_REQUESTED: "Changes asked", REVIEW_REQUIRED: "Review asked" };
// The words of every empty place.
export const EMPTY = { chatTitle: "No message yet", chatText: (kind) => `Tell ${kind} what to do on this track.`, chatTextTerm: "What the agent says in its terminal shows here.", plan: "No plan yet. The agent writes one after the design.", pr: "None yet. The build step opens it.",
  backlog: (q, label) => `No issue matches${q ? ` "${q}"` : ""}${label ? ` with ${label}` : ""}` };
// What a track's pane shows. tasks: planTasks(), for the current task.
// step: undefined gives nextStep (a track with a worktree), null none, anything else is drawn as given (rowAction's step).
const LOOP_PHASE = new Map([
  ["brainstorm", "Designing"], ["plan", "Planning"], ["plan-review", "Planning"], ["planner", "Planning"],
  ["build", "Building"], ["coder", "Building"], ["branch-fix", "Building"],
  ["review-branch", "Reviewing"], ["review", "Reviewing"], ["reviewer", "Reviewing"],
  ["branch-review", "Reviewing"], ["branch-rereview", "Reviewing"],
  ["debug", "Debugging"], ["debugger", "Debugging"],
]);
const phaseOf = (run) => LOOP_PHASE.get(run?.kind === "full-access" ? run.phase : run?.step ?? run?.role);
// Where a row is on the way Design, Plan, Build, Review, Merge, Live: { at: 0 to 5, word }, or null when nothing says it. The first line that holds:
// it merged and a release is known: 5; it merged: 4; its merge is what comes next: 4; the engine's step or the session's phase (LOOP_PHASE; not a Full access session's design or plan beside an open pull request); its open pull request (ready, or a draft with every task done: 3, else 2); its plan file: 1; its design file: 0.
const PHASE_AT = { Designing: 0, Planning: 1, Building: 2, Debugging: 2, Reviewing: 3 };
export function phaseAt(t) {
  const r = t.run, qs = t.requests ?? [], release = t.release ?? r?.release?.state, known = phaseOf(r), p = t.progress;
  if (t.merged || t.pr?.state === "MERGED" || covered(r) && MERGED_RUN.has(r.runState)) {
    if (release === "live" || r?.runState === "live" && release !== "released") return { at: 5, word: "Live" };
    return release || covered(r) && r.runState !== "merged" && MERGED_RUN.has(r.runState) || qs.some(releaseAsk) ? { at: 5, word: "Release" } : { at: 4, word: "Merged" };
  }
  if (qs.some((q) => (q.actions ?? []).some((_, j) => isMerge(q, j))) || ["recommended", "deciding-merge", "merging"].includes(r?.runState)) return { at: 4, word: "Merging" };
  const old = r?.kind === "full-access" && t.pr?.state === "OPEN" && PHASE_AT[known] < 2; // the build opened the pull request: the session that planned is not the one that works
  if (known && !old) return { at: PHASE_AT[known], word: known };
  if (t.pr?.state === "OPEN") return !t.pr.isDraft || p?.total && p.done >= p.total ? { at: 3, word: "Reviewing" } : { at: 2, word: "Building" };
  return t.plan ? { at: 1, word: "Planning" } : t.design ? { at: 0, word: "Designing" } : null;
}
// A row as facts, the `t` of a row on the wire (GET /api/home and /api/track). null: a row that is only an issue. repo: { root, label, icon }, the server's. relay: the relay of the row's worktree, or null.
// The model is known only for a session in Forge that was started with one (`model` in `muster relay list --json`): the engine's status names no model.
// line: what the agent does. A run's reason (runLine) goes without the parts that a column of the row shows, or that are the engine's own words; a real reason of a block stays, without its prefix.
const SHOWN = new Set(["full access", "sandboxed run", "not locked in", "blocked: true", "blocked: blocked"]);
const doingOf = (text) => text.split(" · ").filter((p) => !SHOWN.has(p) && !/^task \d+ of \d+$/.test(p) && !/^working$/i.test(p)).map((p) => p.replace(/^blocked: /, "")).join(" · ");
// A release that carries more than one change: its row is about the release, and shows no branch, pull request, activity or place of the one run whose card asks (#915). own: the run's own facts, for its Track page.
export function trackFacts(lane, row, { repo = null, relay = null, own = false } = {}) {
  const it = row.item, r = it?.run;
  if (!it || it.issue) return null;
  const agents = it.agents ?? [], live = !!relay && relay.state !== "gone", p = it.progress?.total ? it.progress : r?.tasks, c = it.pr?.checks;
  const said = [it.reason ?? row.meta, worktreeMessage(it)].filter(Boolean).join(" · "), rel = own ? null : releaseOf(it);
  const waiting = !own && !it.problem && r?.actor === "nobody" && ["ready", "recommended"].includes(r.runState) && c?.running && !c?.failed;
  if (rel) return { repo, branch: null, status: statusOf(it, lane), title: row.title, line: [rel.changes.map((x) => (x.number != null ? `#${x.number}` : String(x.sha).slice(0, 7))).join(", "), ...doingOf(said).split(" · ").filter((p) => p && !/^PR #\d+ merged$/.test(p))].join(" · "),
    phase: phaseAt(it), plan: null, issue: null, runs: { where: null, model: null }, pr: null, last: lastOf(it), activity: null };
  const where = r?.lockedIn ? "sandbox" : live || agents.some((a) => a.mux === "relay") ? "forge" : agents.length || r?.chat ? "terminal" : null;
  return { repo, branch: it.branch ?? null, status: statusOf(it, lane), title: row.title, line: idleCleanup(it) ? "Agent idle. Reply to continue, or choose Remove worktree if you’re finished." : waiting ? ["Waiting for checks", ...doingOf(said).split(" · ").filter((x) => x && !/^PR #\d+ is ready[.!]?$/.test(x))].join(" · ") : it.problem?.text ?? (r ? doingOf(said) : said), phase: phaseAt(it), plan: p?.total ? { done: p.done, total: p.total } : null,
    issue: it.displayIssues?.[0] ?? it.closes?.[0] ?? it.issues?.[0] ?? null, issues: (it.displayIssues ?? [it.closes?.[0] ?? it.issues?.[0]]).filter(issueNumber), issueRepo: issueRepo(it.nwo ?? it.needed?.repo), runs: { where, model: where === "forge" && live ? relay.model ?? null : null },
    pr: it.pr?.number ? { number: it.pr.number, draft: !!it.pr.isDraft, checks: c?.failed ? "failed" : c?.running ? "running" : c?.passed ? "passed" : null } : null, last: lastOf(it), activity: r?.activity ?? null };
}
// A repository's counts over the facts of all rows (null for a row that is only an issue). A row with no root counts for none.
export const repoCounts = (root, facts) => {
  const n = (...groups) => facts.filter((t) => t?.repo?.root === root && groups.includes(t.status.group)).length;
  return { working: n("work", "wrap"), needs: n("needs", "stuck") };
};

export function trackState(t, { now = Date.now(), step, tasks = null } = {}) {
  const tone = toneOf(t), p = t.progress ?? { done: 0, total: 0 }, phase = phaseOf(t.run);
  return {
    tone, label: TONE_LABEL[tone], ...(phase ? { phase } : null), headline: headline(t, tone), text: t.reason, since: sinceOf(t, now),
    step: step === undefined ? (t.path ? nextStep(t) : null) : step,
    plan: t.plan || p.total ? { done: p.done, total: p.total, current: tasks?.find((x) => !x.done)?.title ?? null } : { empty: EMPTY.plan },
    pr: t.pr ? { number: t.pr.number, state: t.merged ? "Merged" : t.pr.state === "CLOSED" || t.run?.stopPr === "CLOSED" ? "Closed" : t.pr.isDraft || t.run?.stopPr === "OPEN" ? "Draft" : "Open", ahead: t.ahead, checks: t.pr.checks ?? null, review: REVIEW[t.pr.reviewDecision] ?? null } : { empty: EMPTY.pr },
    agents: (t.agents ?? []).map((a) => ({ address: a.address, status: statusWord(a.status), tone: AGENT_TONE[a.status] ?? "idle" })),
    emptyAgents: "No agent is on this track.",
  };
}
// The parts of a problem's text, for drawing only: text before the first handoff label, then one part per label of the coordinator's
// activation handoff (engine/skills/coordinate/SKILL.md). A label starts a part at the start of a line or after the end of a sentence
// (so a label named inside a sentence or a command does not), and only the first time it is found. A "- ", "* " or list number and **
// around the label are taken off. No label: one part.
const LABEL = String.raw`(?:(?:[-*]|\d{1,9}[.)])[ \t]+)?(?:\*\*)?(?:Merge triggers|Steps|Who|Verify live|Rollback)(?:\*\*)?:(?:\*\*)?[ \t]*`;
const HANDOFF = new RegExp(String.raw`(?<=^|\n|[.;)\x60]\s{1,9})${LABEL}`, "g"), FENCE = new RegExp(String.raw`^(?:(?:.*[.;)\x60](?=[ \t]))?[ \t]*${LABEL}|[ \t]*)(?:(?:[-*+]|\d{1,9}[.)])[ \t]+)?(\x60{3,}(?=[^\x60]*$)|~{3,})`);
// The text with its code (fenced blocks, and code spans on one line) as backticks of the same length: no label is found in it, and every position stays.
function hideCode(src) {
  const ticks = (s) => "`".repeat(s.length);
  let fence = null; // the open block's mark
  return src.split("\n").map((line) => {
    if (fence) { const end = line.trim(); if (end.length >= fence.length && end === fence[0].repeat(end.length)) fence = null; return ticks(line); }
    const open = line.match(FENCE);
    if (!open) return line.replace(/`[^`]*`/g, ticks);
    fence = open[1];
    const at = open[0].length - fence.length;
    return line.slice(0, at) + ticks(line.slice(at));
  }).join("\n");
}
export function handoffParts(text) {
  const src = String(text ?? "").replace(/\r\n/g, "\n"), seen = new Set(), cuts = [];
  for (const m of hideCode(src).matchAll(HANDOFF)) { const label = m[0].match(/[A-Z][a-z ]+/)[0]; if (!seen.has(label)) { seen.add(label); cuts.push({ label, from: m.index, to: m.index + m[0].length }); } }
  const parts = [{ label: null, text: src.slice(0, cuts[0]?.from ?? src.length).trim() }, ...cuts.map((c, i) => ({ label: c.label, text: src.slice(c.to, cuts[i + 1]?.from ?? src.length).trim() }))];
  return parts.filter((p) => p.label || p.text);
}
// A core result as a toast: {refused}, {done: {text, bad}} or the server's plain {text, bad}. A confirm, or anything else, is no toast.
export function toastOf(result) {
  if (!result || typeof result !== "object") return null;
  if (typeof result.refused === "string") return { tone: "stop", title: "That did not run", text: result.refused, sticky: true };
  const d = result.done ?? (typeof result.text === "string" ? result : null);
  if (!d) return null;
  if (d.title) return { tone: d.bad || d.part ? "stop" : "done", title: d.title, text: d.text, sticky: !!(d.bad || d.part) };
  return d.bad ? { tone: "stop", title: "That failed", text: d.text, sticky: true } : { tone: "done", title: d.text, text: "", sticky: !!d.agent }; // agent: one still runs, and the toast holds the only copy of its command
}
// The step an empty tab draws as a button, or null: only an agent step (nextStep gives one only when no agent works and the track is not merged),
// on an empty design tab, or an empty plan tab after a design.
export const tabStep = (t, tab, step) => (step?.kind === "agent" && ((tab === "design" && !t.design) || (tab === "plan" && !t.plan && t.design)) ? step : null);
// The Backlog's filters and cells.
export const BACKLOG_FILTERS = [["all", "All"], ["agent", "Created by agents"], ["yours", "Yours"]];
export const backlogPass = (i, filter, me) => filter === "all" || (filter === "agent" && isAgentIssue(i)) || (filter === "yours" && me != null && i.author?.login === me);
export function backlogCells(i, { me = null, now = Date.now() } = {}) {
  const d = Math.max(0, now / 1000 - Date.parse(i.createdAt) / 1000);
  return { ref: `#${i.number}`, url: i.url ?? null, title: i.title, sub: (i.body ?? "").split("\n").find(Boolean) ?? "", labels: labelNames(i), from: issueFrom(i) || null,
    by: isAgentIssue(i) ? "agent" : me != null && i.author?.login === me ? "you" : i.author?.login ?? "",
    age: d < 3600 ? `${Math.floor(d / 60)}m` : d < 86400 ? `${Math.floor(d / 3600)}h` : `${Math.floor(d / 86400)}d` }; // main.js ago(): minutes from the first, unlike age()
}
// A track can be paused: it has a worktree, it is not merged, and no run of the engine owns that worktree (a second agent must never start there).
export const pausable = (it) => !!it?.path && !it.merged && !unavailable(it.run) && !it.worktreeUnavailable && !ownsTree(it.run, it.merged);

const under = (cwd, path) => cwd === path || cwd.startsWith(path.endsWith("/") ? path : path + "/");

// The forge.open mark (docs/decisions/2026-12-16-web-home-agent-link.md): web Home's tap on "Open agent" writes a new value of this label on the agent's terminal, and Home in each
// Herdr window shows the agent of a value it has not seen. seen: terminal address -> the last value (null: no label), from the look before. A terminal's first sight only
// remembers, so an old mark never moves a window that just opened (and a tap in the second before a first sight is lost: the person taps again). go: the addresses with a new value, lowest value first (the value is the tap's time), so the last is the newest tap.
export function openMarks(seen, terminals) {
  const next = new Map(), go = [];
  for (const t of terminals ?? []) {
    const v = t.labels?.["forge.open"] ?? null;
    next.set(t.address, v);
    if (v !== null && seen.has(t.address) && seen.get(t.address) !== v) go.push([Number(v) || 0, t.address]);
  }
  return { seen: next, go: go.sort((a, b) => a[0] - b[0]).map((x) => x[1]) };
}

// The open pull requests of these branches, in one call: `gh api graphql` arguments. A list of the first 100 open pull requests gets a 502 from
// GitHub on a large repository (#873), and Home draws only the ones whose head is a track's branch. Every branch is a raw `-f` variable,
// never query text and never `-F` (which would read `@file` and turn `true` or `12` into another type). The host and the repository are named:
// `gh api` alone asks github.com, whatever host the folder's repository is on.
// ponytail: 5 for each branch, in one call. Measured on NousResearch/hermes-agent (2026-12-23): 10 pull requests answer in 4 s, 20 in 9 s, 40 get the 502 again.
// So about 25 tracks with an open pull request in such a repository is the ceiling; then read the branches in groups.
const PR_NODE = "id number title body url isDraft state headRefName mergedAt updatedAt author{login} reviewDecision isCrossRepository headRepositoryOwner{login} commits(last:1){nodes{commit{statusCheckRollup{contexts(first:100){nodes{__typename ...on CheckRun{status conclusion} ...on StatusContext{state}}}}}}}";
// Ask for the owning PR by number too. A reused branch can have any number of older closed PRs.
export function openPrArgs(branches, { host, nwo, numbers = [] }) {
  const open = branches.map((_, i) => `b${i}:pullRequests(headRefName:$b${i},states:OPEN,first:5,orderBy:{field:UPDATED_AT,direction:DESC}){nodes{${PR_NODE}}}`);
  const owned = numbers.map((_, i) => `p${i}:pullRequest(number:$p${i}){id number title body url state headRefName updatedAt}`);
  const vars = [...branches.map((_, i) => `$b${i}:String!`), ...numbers.map((_, i) => `$p${i}:Int!`)];
  return ["api", "graphql", "--hostname", host, "-f", `owner=${nwo.split("/")[0]}`, "-f", `name=${nwo.split("/")[1]}`,
    ...branches.flatMap((b, i) => ["-f", `b${i}=${b}`]), ...numbers.flatMap((n, i) => ["-F", `p${i}=${Number(n)}`]),
    "-f", `query=query($owner:String!,$name:String!,${vars.join(",")}){repository(owner:$owner,name:$name){${[...open, ...owned].join(" ")}}}`];
}
// That call's answer as `gh pr list --json` gives a pull request (slimPr and tracks read that shape). A head name is not one branch: a fork of a
// stranger can have the same one. So a pull request from this repository's own branch, or from the person's fork, comes first (tracks() takes the first open one).
export const openPrsOf = (answer, me = null) => Object.values(answer?.data?.repository ?? {}).flatMap((c) => c?.state === "CLOSED" ? [c] : c?.nodes ?? [])
  .map(({ commits, isCrossRepository, headRepositoryOwner, ...p }) => ({ far: !!isCrossRepository && headRepositoryOwner?.login !== me, p: { ...p, statusCheckRollup: commits?.nodes?.[0]?.commit?.statusCheckRollup?.contexts?.nodes ?? [] } }))
  .sort((x, y) => x.far - y.far).map((x) => x.p);
// Why a gh call failed, for a person: GitHub's own status when it gave one, so a 502 does not read as a missing gh. Only the number and fixed words: no text of GitHub's.
export const ghWhy = (stderr) => { const s = stderr ?? "", m = /HTTP (\d{3})/.exec(s); return /rate limit/i.test(s) ? "GitHub's rate limit is reached" : m ? (m[1] >= "500" ? `GitHub did not answer (${m[1]})` : `GitHub refused the read (${m[1]})`) : "gh unavailable"; };
export const cardOmitted = (card, files) => !!card && files?.omitted !== undefined && (!files.omittedCards?.length || files.omittedCards.includes("runs") || files.omittedCards.includes(card));
export function tracks(input) {
  const now = input.now ?? Date.now();
  const ts = input.worktrees.filter((w) => !w.main).map((w) => {
    const held = unavailableFor(input.runs, { path: w.path });
    const omitted = cardOmitted(w.card, input.files);
    const worktreeUnavailable = omitted || !!unavailableFor(input.runs, { root: input.root, nwo: input.nwo, path: w.path, branch: w.branch });
    const d = input.docs?.[w.path] ?? {};
    const own = (input.runs ?? []).filter((r) => r.worktreeOwn === true && r.worktree === w.path).sort((a, b) => b.at - a.at)[0]; // the engine says this worktree is the run's
    const wb = own?.branch ?? w.branch; // the branch whose run and pull request this track shows: the owning run's when HEAD left it (an agent ran `git checkout origin/main`), else Home drew the run and the worktree as two rows
    const mine = (input.prs ?? []).filter((p) => p.headRefName === wb);
    const at = input.ages?.[w.path] ?? 0; // HEAD's commit time
    const left = !!own && own.branch !== w.branch; // HEAD left the run's branch: its commit time says nothing about that branch, so the two reused-name rules below do not read it
    const stale = (p) => !(own && runPr(p, own, input.nwo)) && !left && at > 0 && p.mergedAt && at > Date.parse(p.mergedAt) / 1000; // a merged PR older than this worktree's HEAD: an earlier track that reused the branch name. Equal: HEAD is the merge commit itself (pulled after a merge-commit merge) — still this PR. ponytail: commit time, not ancestry; a worktree that pulls main after its own merge reads as fresh
    const disowned = (p) => { const rs = (input.runs ?? []).filter(covered), of = (r) => runPr(p, r, input.nwo) || (!r.pr && !!wb && !!runFor([r], { root: input.root, nwo: input.nwo }, wb)); return rs.some((r) => !claims(r) && of(r)) && !rs.some((r) => claims(r) && of(r)); }; // the merged pull request of a run that does not own this worktree: an earlier track that reused the branch name; a run that prints no pr is matched by its branch
    let pr = wb ? mine.find((p) => p.state === "OPEN") ?? mine.find((p) => p.state === "CLOSED" && own && runPr(p, own, input.nwo)) ?? mine.find((p) => p.state === "MERGED" && !stale(p) && !disowned(p)) ?? null : null; // a paused track's closed draft PR is history, not state
    const run = held ?? (() => { const r = wb ? runFor((input.runs ?? []).filter(claims), { root: input.root, nwo: input.nwo }, wb) : null; return r && !over(r, pr, r === own ? 0 : at) && !(r.pr && pr && !(prNumber(r.pr) ? prNumber(r.pr) === String(pr.number) : r.pr === pr.url)) ? r : null; })(); // a finished run, or one of another PR, is an earlier track that reused the branch name
    if (held && !runPr(pr, held, input.nwo)) pr = null;
    if (pr && run?.stopPr === "OPEN" && runPr(pr, run, input.nwo)) pr = { ...pr, isDraft: true };
    const t = {
      path: w.path, branch: w.branch ?? "(detached)", slug: w.branch ? w.branch.replace(/^[^/]+\//, "") : w.path.split("/").filter(Boolean).pop(),
      design: d.design ?? null, mockups: d.mockups ?? [], plan: d.plan ?? null, pr,
      ...(omitted ? { omitted: true } : {}),
      ...(w.dirty ? { dirty: true } : {}),
      ...(w.fullAccess && input.files?.ok && !input.files.error && input.files.omitted === undefined && !run && !input.files.runs.some((r) => r.card === w.card) ? { archived: true } : {}),
      run, ...(worktreeUnavailable ? { worktreeUnavailable } : {}),
      agents: worktreeUnavailable ? [] : (input.agents ?? []).filter((a) => a.track ? a.track === w.path : a.cwd && under(a.cwd, w.path)),
      closes: closed(`${pr?.body ?? ""}\n${d.designText ?? ""}`),
      issues: linked(`${pr?.body ?? ""}\n${(d.designText ?? "").split("\n").filter((l) => /\b(issue|closes|fixes|resolves|from|deferred)\b/i.test(l)).join("\n")}`), // design prose mentions many #n; only issue-talking lines count
      at,
      ahead: input.ahead?.[w.path] ?? null, // null: unknown (see reason)
      merged: covered(run) ? MERGED_RUN.has(run.runState) : pr?.state === "MERGED", // a covered run: the engine says whether its pull request merged
    };
    t.displayIssues = displayIssues(t.closes, d.designText, t.issues);
    if (t.merged && pr?.mergedAt) t.at = Date.parse(pr.mergedAt) / 1000; // Done sorts by merge time, like the PR-only items below
    t.requests = t.run ? asks(input.requests, t.run) : [];
    t.group = group(t); t.progress = progress(pr?.body); t.reason = reason(t);
    return t;
  });
  // Done keeps a merged PR for DONE_WINDOW_MS after its worktree is gone. path null: no detail pane, no actions but the PR link.
  const have = new Set(ts.map((t) => t.pr?.url).filter(Boolean)); // PRs a worktree attached; a merged PR a reused-name worktree disowned still shows here
  for (const p of input.prs ?? []) {
    if (p.state !== "MERGED" || !p.mergedAt || have.has(p.url) || /^(main|master)$/.test(p.headRefName)) continue; // a fork's main merged here would be a Done item named "main"
    const ms = Date.parse(p.mergedAt);
    if (!(now - ms >= 0 && now - ms < DONE_WINDOW_MS)) continue;
    if (input.me && p.author?.login !== input.me) continue; // teammates' and bots' merged PRs are not this user's Done; unknown me keeps all
    const t = { path: null, branch: p.headRefName, slug: p.headRefName.replace(/^[^/]+\//, ""), design: null, mockups: [], plan: null, pr: p, agents: [], issues: linked(p.body), at: ms / 1000, ahead: 0, merged: true };
    t.group = "done"; t.progress = progress(p.body); t.reason = reason(t);
    ts.push(t);
  }
  return ts;
}

// One machine's agents (on: a space's `machine`, null = this computer). A space missing from spaces() — its machine's layout
// still loading or unavailable — is nobody's: never count it as local, or a same-path remote agent lands on a local track.
export function agentsOn(agents, spaces, on) {
  const m = new Map(spaces.map((s) => [s.id, s.machine ?? null]));
  return agents.filter((a) => m.has(a.space) && m.get(a.space) === (on ?? null));
}

// issue number -> slug of the track that references it (greyed in Start work).
export function takenIssues(ts) {
  const m = new Map();
  for (const t of ts) if (!t.merged) for (const n of t.issues) if (!m.has(n)) m.set(n, t.slug); // a merged PR's body files issues for findings not fixed that must stay startable
  return m;
}

// The branch a track for this issue lives on: a paused issue (label or `Paused:` title) names it (`Branch: \`x\``, written by
// /forge:pause); otherwise fix/<slug> for a labelled bug, else feat/<slug>. The skill mirrors this.
export function pausedBranch(issue) {
  const paused = (issue?.labels ?? []).some((l) => l.name === "paused") || /^Paused:/.test(issue?.title ?? "");
  const m = paused ? /^Branch: `([^`\s]+)`/m.exec(issue?.body ?? "") : null;
  const branch = m?.[1] ?? (paused ? issue?.pausedBranch : null);
  return branch && /^[A-Za-z0-9][A-Za-z0-9._\/-]*$/.test(branch) ? branch : null;
}
export function branchFor(issue, title) {
  const sb = pausedBranch(issue);
  if (sb) return sb;
  const slug = slugify(issue?.title ?? title) || (issue?.number ? `issue-${issue.number}` : "work"); // a non-Latin title slugifies to ""
  return `${kind(issue ?? {}) === "bug" ? "fix" : "feat"}/${slug}`;
}

// Forge's agents file issues as `[p<sev>] …` with "From PR #n" / "From review of …" / "Filed from the plan".
export function isAgentIssue(issue) {
  return /^\[p\d\]/.test(issue.title ?? "") || issueFrom(issue) !== "";
}
// The "from" phrase the backlog shows, or "": one regex for the badge and the cell, so an agent badge always has a source.
// Writers today: review-branch "From review of PR #n", build "From PR #n", brainstorm "Deferred from design <file>"; the bare words are what a person types.
export function issueFrom(issue) {
  return /\b(From (PR #\d+|review of PR #\d+|review|PR)|Filed from( the \w+)?|Deferred from( design \S+)?)\b/.exec(issue.body ?? "")?.[0] ?? "";
}

// The shared gh cache persists to shared.json on every write: keep only the body lines the panel reads —
// checklist boxes (progress, planTasks ticks) and lines with #refs (linked issues). The PR tab fetches the full body on demand.
export function slimPr(p) {
  const body = (p.body ?? "").split("\n").map((l) => /^\s*- \[[ xX]\]/.test(l) ? l : linked(l).map((n) => (closed(l).includes(n) ? `closes #${n}` : `#${n}`)).join(", ")).filter(Boolean).join("\n"); // checklist lines whole; prose shrinks to its #refs and which it closes (all linked() and closed() read)
  const { statusCheckRollup, ...rest } = p;
  return { ...rest, body, checks: checksOf(statusCheckRollup) }; // three numbers, not every check
}

// The deepest linked (non-main) worktree whose folder holds cwd, or null.
export function trackFor(worktrees, cwd) {
  if (!cwd) return null;
  const hits = worktrees.filter((w) => !w.main && under(cwd, w.path)).sort((a, b) => b.path.length - a.path.length);
  return hits[0]?.path ?? null;
}

// New, uncommitted design/plan files in a checkout (`git status --porcelain --untracked-files=all -- docs/decisions docs/plans`):
// the work brainstorm/plan are writing before a worktree exists. Only new files (?? or A); an edit to a committed doc is not a draft.
export function drafts(porcelain) {
  const by = new Map();
  for (const line of (porcelain ?? "").split("\n")) {
    const m = /^(\?\?|A[ MD]) (docs\/(decisions|plans)\/\d{4}-\d{2}-\d{2}-([^/]+)\.md)$/.exec(line.trimEnd());
    if (!m) continue;
    const [, , file, dir, slug] = m, d = by.get(slug) ?? { slug, design: null, plan: null };
    d[dir === "decisions" ? "design" : "plan"] = file; by.set(slug, d);
  }
  return [...by.values()];
}

// Home across repos. repos: [{root, on, nwo, tracks, drafts?}] with tracks from tracks(). assigned/paused: `gh search issues` rows
// ({repository:{name,nameWithOwner}, number, title, url, labels, createdAt}; `paused` rows add body, only their Branch line). merged: `gh search prs --merged-at` rows
// ({repository, number, title, url, closedAt}; search has no mergedAt, and closedAt is the merge time for a merged PR).
export const samePr = (a, b) => (!!a.card && a.card === b.card) || (a.id && b.id ? a.id === b.id : a.url === b.url); // a run's card and GitHub's node id survive a repository rename, a url does not; a card match decides, else the node id, else the url
export const prNumber = (url) => /\/pull\/(\d+)/.exec(url ?? "")?.[1] ?? null;
// Does this pull request belong to this run: by card, else node id, else url, else its number inside the same repository (nwo: the pull request's repository; with none known, the number alone never matches).
export const runPr = (pr, run, nwo) => !!pr && (samePr(pr, { url: run.pr, card: run.card }) || (prNumber(pr.url) != null && prNumber(pr.url) === prNumber(run.pr) && sameRepo(run.repo, nwo)));
export function homeGroups({ repos = [], assigned = [], paused = [], merged = [], muster = {}, now = Date.now() }) {
  const items = { needs: [], flight: [], planned: [], done: [] };
  const built = new Set(); // the issues an unmerged track closes: it is being built
  const taken = new Set(), seenPr = [], byNwo = new Map(repos.filter((r) => r.nwo).reverse().sort((a, b) => (a.on == null) - (b.on == null)).map((r) => [r.nwo, r])); // a repo on this computer wins over a same-nwo remote one, and the first of those on one machine wins: Map keeps the last, so reverse (the sort is stable) and sort this computer's last
  const spot = (m, run) => unavailable(run) ? `${m}\n${run.card}` : `${m}\n${(run.repo ?? run.clone ?? "").toLowerCase()}\n${run.branch}`;
  const shown = new Set();
  const withPath = repos.flatMap((r) => r.tracks.filter((t) => t.path && t.pr?.url).map((t) => t.pr)); // a PR that has a worktree anywhere: that row wins over PR-only copies
  const released = Object.values(muster ?? {}).flatMap((st) => (st?.runs ?? []).filter((r) => r.pr && r.release));
  const rel = (pr, nwo) => released.find((r) => runPr(pr, r, nwo))?.release.state; // by pull request: a track with no worktree, or whose run finished, has no run to read it from
  for (const r of [...repos].sort((a, b) => (a.on == null ? 0 : 1) - (b.on == null ? 0 : 1))) { // this computer's copy first, so it wins a duplicate
    const repo = r.root.split("/").pop();
    for (const t of r.tracks) {
      if (!t.path && t.pr?.url && (seenPr.some((x) => samePr(x, t.pr)) || withPath.some((x) => samePr(x, t.pr)))) continue; // the same PR-only Done item from another machine's copy of the repo
      if (unavailable(t.run) && shown.has(spot(r.on ?? "", t.run))) continue;
      items[t.group === "hold" ? "flight" : t.group].push({ ...t, repo, nwo: r.nwo, root: r.root, on: r.on ?? null, release: t.run?.release?.state ?? rel(t.pr, r.nwo) ?? null });
      if (t.run) shown.add(spot(r.on ?? "", t.run));
      if (t.pr?.url) seenPr.push(t.pr);
      if (!t.merged && r.nwo) for (const n of t.issues) taken.add(`${r.nwo}#${n}`.toLowerCase());
      if (!t.merged && r.nwo) for (const n of t.closes ?? []) built.add(`${r.nwo}#${n}`.toLowerCase());
    }
    for (const d of r.drafts ?? []) {
      if (r.tracks.some((t) => t.run && !over(t.run, null, Infinity) && (t.slug === d.slug || (d.plan && t.plan === d.plan) || (d.design && t.design === d.design)))) continue; // a run started: the engine removes the draft when the launch ends, and the plan's header may name another branch
      if (r.nwo) for (const n of closed(d.designText)) built.add(`${r.nwo}#${n}`.toLowerCase());
      const worktreeUnavailable = !!unavailableFor(muster[r.on ?? ""]?.runs, { root: r.root, nwo: r.nwo, branch: draftBranch(null, d.slug) });
      items.flight.push({ draft: true, path: null, slug: d.slug, design: d.design, plan: d.plan, repo, root: r.root, on: r.on ?? null, agents: [], issues: [], displayIssues: displayIssues(closed(d.designText), d.designText), nwo: r.nwo, at: 0, worktreeUnavailable });
    }
  }
  const mergedPrs = [...merged, ...repos.flatMap((r) => r.tracks.filter((t) => t.merged && t.pr?.url).map((t) => t.pr))]; // PRs known as merged: their run is history, Done shows the PR
  for (const [m, st] of Object.entries(muster ?? {})) for (const run of [...(st?.runs ?? [])].sort((a, b) => b.at - a.at)) { // newest first
    const ended = covered(run) && !run.stop && !runLive(run) && !(MERGED_RUN.has(run.runState) && now - run.at * 1000 < DONE_WINDOW_MS); // a covered run: its actor; Done only when its pull request merged, this week
    const oldDone = !covered(run) && ((RUN_SETTLED.has(run.state) && !asks(st.requests, run).length)
      || (run.pr && mergedPrs.some((x) => samePr(x, { url: run.pr, card: run.card })) && !asks(st.requests, run).some(releaseAsk)));
    if (shown.has(spot(m, run)) || (!unavailable(run) && !run.deliveries?.length && (ended || oldDone))) continue;
    shown.add(spot(m, run));
    if (run.pr) {
      seenPr.push({ url: run.pr, card: run.card }); // its gh search row is not drawn a second time
      items.done = items.done.filter((it) => it.path || !runPr(it.pr, run, it.repository?.nameWithOwner ?? repos.find((r) => r.root === it.root)?.nwo)); // nor the PR-only row of a worktree that is gone
    }
    const here = repos.filter((r) => (r.on ?? "") === m), at = here.find((r) => r.root === run.clone) ?? here.find((r) => sameRepo(r.nwo, run.repo)); // the clone that made the run first
    const shipped = covered(run) && MERGED_RUN.has(run.runState) && run.pr; // the engine says its pull request merged
    const slug = run.branch?.replace(/^[^/]+\//, "") ?? run.worktree?.split("/").pop() ?? run.card;
    const t = { path: unavailable(run) && at ? run.worktree : null, branch: run.branch, slug, design: null, mockups: [], plan: null,
      pr: shipped ? { url: run.pr, number: Number(prNumber(run.pr)) || null, title: run.title ?? humanize(slug), state: "MERGED" } : null,
      agents: [], issues: [], at: run.at, ahead: null, merged: !!shipped, release: run.release?.state ?? null,
      run, requests: asks(st.requests, run), progress: { done: 0, total: 0 }, repo: (run.repo ?? at?.root ?? "").split("/").pop(), root: at?.root ?? null, on: m || null };
    t.group = group(t);
    t.reason = reason(t);
    items[t.group === "hold" ? "flight" : t.group].push(t);
  }
  for (const [m, st] of Object.entries(muster ?? {})) for (const v of st?.needed ?? []) { // a labelled issue that waits for a design: the person starts it
    const at = repos.find((r) => (r.on ?? "") === m && sameRepo(r.nwo, v.repo));
    if (built.has(`${v.repo}#${v.issue}`.toLowerCase())) continue; // already being built: its track is the row
    const worktreeUnavailable = !!unavailableFor(st.runs, { root: at?.root, nwo: v.repo, branch: branchFor({ number: v.issue, title: v.title }) });
    items.needs.push({ needed: v, repo: v.repo.split("/").pop(), root: at?.root ?? null, on: m || null, agents: [], issues: [v.issue], at: 0, worktreeUnavailable });
    taken.add(`${at?.nwo ?? v.repo}#${v.issue}`.toLowerCase()); // its Up-next row would be the same issue twice
  }
  for (const [m, st] of Object.entries(muster ?? {})) for (const p of st?.problems ?? []) { // a failure the engine reports: its own words, no filter; the run may be gone (an orphan)
    const r = st.runs?.find((x) => x.card === p.card), here = repos.find((x) => (x.on ?? "") === m && x.root === r?.clone);
    items.needs.push({ problem: p, run: undefined, title: r?.title ?? p.title ?? null, repo: (r?.repo ?? "").split("/").pop() || null, root: here?.root ?? null, on: m || null, agents: [], issues: [], at: p.at });
  }
  for (const [m, st] of Object.entries(muster ?? {})) for (const q of st?.requests ?? []) { // a workspace that cleanup kept: a row of its own, also when its run has a row (asks leaves it out)
    if (q.kind === "cleanup") items.needs.push({ cleanup: q, run: undefined, repo: (q.repo ?? "").split("/").pop() || null, root: null, on: m || null, agents: [], issues: [], at: 0 });
  }
  const seen = new Set();
  for (const [i, isPaused] of [...paused.filter((i) => pausedBranch(i) !== null).map((i) => [i, true]), ...assigned.map((i) => [i, false])]) { // a paused-list row with no Branch line is not paused: only `assigned` can show it, as an ordinary row
    const nwo = i.repository?.nameWithOwner, key = `${nwo}#${i.number}`;
    if (seen.has(key) || taken.has(key.toLowerCase())) continue;
    seen.add(key);
    const r = byNwo.get(nwo);
    const worktreeUnavailable = !!unavailableFor(muster[r?.on ?? ""]?.runs, { root: r?.root, nwo, branch: branchFor(i) });
    items.planned.push({ issue: i, paused: isPaused, repo: i.repository?.name ?? nwo, root: r?.root ?? null, on: r?.on ?? null, at: Date.parse(i.createdAt) / 1000 || 0, worktreeUnavailable });
  }
  for (const p of merged) {
    const ms = Date.parse(p.closedAt);
    if (seenPr.some((x) => samePr(x, p)) || !(now - ms <= DONE_WINDOW_MS)) continue;
    items.done.push({ path: null, branch: null, pr: { ...p, state: "MERGED", mergedAt: p.closedAt }, repo: p.repository?.name ?? "", root: byNwo.get(p.repository?.nameWithOwner)?.root ?? null, on: null, agents: [], issues: [], at: ms / 1000, merged: true, group: "done", release: rel(p, p.repository?.nameWithOwner) ?? null });
  }
  const rank = (it) => (it.group === "flight" ? 0 : it.draft ? 1 : 2); // agent-backed, then drafts, then no-agent
  items.flight.sort((a, b) => rank(a) - rank(b) || (rank(a) === 0 ? b.at - a.at : rank(a) === 2 ? a.at - b.at : 0));
  items.needs.sort((a, b) => b.at - a.at);
  items.planned.sort((a, b) => (b.paused - a.paused) || b.at - a.at); // paused first, then newest
  items.done.sort((a, b) => b.at - a.at);
  return Object.entries(items).map(([key, list]) => ({ key, items: list }));
}

// --- Home rows: what a row says, as data (main.js draws it and attaches the action) ---
// Unix seconds → "now" / "12m" / "3h" / "2d". Unknown (0, null, NaN) is null: the caller drops the segment, never prints 0.
export function age(sec, now = Date.now()) {
  if (!sec || !Number.isFinite(sec)) return null;
  const d = Math.max(0, now / 1000 - sec);
  return d < 60 ? "now" : d < 3600 ? `${Math.floor(d / 60)}m` : d < 86400 ? `${Math.floor(d / 3600)}h` : `${Math.floor(d / 86400)}d`;
}
// "home-refresh" → "Home refresh": the only title a track without a PR has.
export function humanize(slug) {
  const s = (slug ?? "").replace(/[-_]+/g, " ").trim();
  return s ? s[0].toUpperCase() + s.slice(1) : "";
}
// The key of the row whose Answer block is open. A run's row changes its key when its worktree comes or goes (cleanup removes the worktree of a
// merged run while its release request is still open): the block then follows the run's card to its new row. rows: the rows drawn now.
export const askKey = (open, card, rows) => (!open || open === "rail" || !card || rows.some((r) => r.key === open) ? open : rows.find((r) => r.run?.card === card)?.key ?? open);
// The release that a row asks about when it carries more than one change, else null: that row is the release's, not its run's.
export const releaseOf = (it) => it.requests?.find((q) => q.release && ["waiting", "release"].includes(q.release.ask) && (q.release.changes?.length ?? 0) > 1)?.release ?? null;
// One homeGroups item as a row. meta: one sentence, which trackFacts gives as the row's `line` when the item has no reason. What a row looks like is statusOf's.
// key: a track's is its machine + worktree (or PR url), never its lane, so Home's selection stays on a track that changes lane.
export function homeRow(lane, it, now = Date.now()) {
  const meta = (...parts) => [it.on ? `${it.repo} @ ${it.on}` : it.repo, ...parts].filter(Boolean).join(" · ");
  if (it.needed) return { key: `needed:${it.on ?? ""}:${it.needed.repo}#${it.needed.issue}`, lane, title: it.needed.title || `Issue #${it.needed.issue}`, meta: meta(it.needed.kind === "start-needed" ? (it.needed.reason || "no Sandboxed run can start") : "needs a design before it can be built"), url: `https://github.com/${it.needed.repo}/issues/${it.needed.issue}` };
  if (it.cleanup) return { key: `cleanup:${it.on ?? ""}:${it.cleanup.id}`, lane, title: `Workspace kept${it.repo ? ` in ${it.repo}` : ""}${it.on ? ` @ ${it.on}` : ""}`, meta: it.cleanup.questions[0]?.text ?? "", url: null, requests: [it.cleanup] }; // its buttons are the request's choices (the Answer block)
  if (it.problem) return { key: `problem:${it.on ?? ""}:${it.problem.card}:${it.problem.kind}:${it.problem.at}`, lane, title: it.title || it.problem.card, meta: meta(it.problem.text), url: null };
  if (lane === "planned") {
    const i = it.issue;
    return { key: `planned:${i.repository?.nameWithOwner ?? it.repo}#${i.number}`, lane, title: i.title, meta: meta(it.paused ? "paused" : null, age(it.at, now)), url: i.url ?? null };
  }
  if (it.draft) return { key: `draft:${it.on ?? ""}:${it.root}:${it.slug}`, lane, title: humanize(it.slug), meta: meta("draft on main", it.plan ? "plan written" : it.design ? "design written" : null), url: null };
  const key = `t:${it.on ?? ""}:${it.path ?? it.pr?.url ?? it.run?.card}`, title = it.pr?.title ?? humanize(it.slug), url = it.pr?.url ?? null;
  const deploy = ["deploying", "not-live"].includes(it.run?.release?.state) ? it.run.release.deploy : null;
  if (lane === "done") return { key, lane, title, meta: meta([covered(it.run) ? it.run.why || it.run.text : "merged", age(it.at, now)].filter(Boolean).join(" "), it.run?.release?.carriedBy || releaseWord(it.release) === it.run?.why ? null : releaseWord(it.release)), url: deploy ?? url, ...(deploy ? { urlLabel: "Open deploy" } : {}) }; // a covered run prints the engine's words
  if (it.run) {
    const rel = releaseOf(it);
    const carries = rel ? rel.changes.map((c) => c.number != null ? `PR #${c.number} ${c.title}` : `${String(c.sha).slice(0, 7)} ${c.title}`) : null;
    const held = it.run.release?.state === "held" ? releaseWord("held") : null; // a held change still reads undecided in the run's words
    return { key: `run:${it.on ?? ""}:${it.run.card}${it.root ? ":" + it.root : ""}`, lane, title: rel ? `Release ${rel.changes.length} changes to ${rel.branch}` : (it.pr?.title ?? it.run.title ?? title), meta: rel ? meta(held, ...carries, unavailable(it.run) ? WORKTREE_UNAVAILABLE : null) : meta(...runLine(it), held), url: deploy ?? (rel ? null : url ?? it.run.pr),
      requests: unavailable(it.run) ? (it.requests ?? []).filter(releaseAsk) : it.requests ?? [],
      ...(it.run.ask && !unavailable(it.run) ? { ask: it.run.ask } : {}),
      reply: it.run.reply && !unavailable(it.run) ? it.run.card : null,
      noReply: !it.run.reply && it.run.replyWhy && !unavailable(it.run) ? { card: it.run.card, why: it.run.replyWhy } : null,
      approve: it.run.approve && !unavailable(it.run) ? { card: it.run.card, text: it.run.approve.text, id: it.run.approve.id } : null, ...(deploy ? { urlLabel: "Open deploy" } : {}) };
  }
  const a = lead(it), tasks = it.progress?.total ? `${it.progress.done} of ${it.progress.total} tasks` : null;
  const pr = it.pr ? `${it.pr.isDraft ? "draft " : ""}PR #${it.pr.number}` : null;
  const row = (...parts) => ({ key, lane, title, meta: meta(...parts), url });
  if (a?.status === "blocked") return row("agent is waiting on you", tasks);
  if (lane === "needs" && it.pr) return row(`PR #${it.pr.number} ready for review`, age(it.at, now));
  if (a?.status === "working") return row("agent working", tasks, pr);
  return row(a ? `agent ${statusWord(a.status)}` : "no agent", it.ahead ? `${it.ahead} commit${it.ahead === 1 ? "" : "s"} ahead` : null, pr, age(it.at, now));
}
// An open issue of the shown repo's backlog as a row.
export function backlogRow(i, now = Date.now()) {
  const k = labelNames(i).join(" · ") || (isAgentIssue(i) ? "agent" : null);
  return { key: `backlog:#${i.number}`, lane: "backlog", title: i.title, meta: [k, age(Date.parse(i.createdAt) / 1000, now)].filter(Boolean).join(" · "), url: i.url ?? null };
}

// How long a gh cache entry counts as fresh: its base ttl, stretched to 1/20 of how long its data has gone unchanged, up to QUIET_CAP.
// Quiet 1 h → 3 min; 10 h or more → 30 min. A base ttl above the cap (identity: a day) is never shortened.
export const QUIET_CAP = 30 * 60000;
export function cacheLife(ttl, since, now) { return since != null ? Math.max(ttl, Math.min(QUIET_CAP, (now - since) / 20)) : ttl; }
// The newest timestamp in a gh list (PRs: updatedAt/mergedAt; search hits: closedAt/createdAt), or null: seeds a new entry's quiet time.
export function newest(list) {
  if (!Array.isArray(list)) return null;
  const ts = list.map((x) => Date.parse(x?.updatedAt ?? x?.mergedAt ?? x?.closedAt ?? x?.createdAt)).filter((n) => n > 0);
  return ts.length ? Math.max(...ts) : null;
}

// Everything loadRepo needs from git, in ONE exec per repo (was 6 + 4 per worktree; each exec is a process, and a round trip on a
// connected machine). Sections start with "@@name"; parseRepo reads them. ponytail: sh, so unix only — like the mod's `open` calls.
const GIT_G = `g() { git --no-optional-locks -c core.fsmonitor=false "$@"; }`;
// The documents of worktree $w that are new against base $b: added on the branch or in the index, or untracked. A rename counts as added. Only those the worktree still has.
const NEW_DOCS = `f=$({ g -C "$w" -c core.quotePath=false diff --no-renames --name-only --diff-filter=A "$b...HEAD" -- docs/decisions docs/plans 2>/dev/null; g -C "$w" -c core.quotePath=false diff --cached --no-renames --name-only --diff-filter=A -- docs/decisions docs/plans 2>/dev/null; g -C "$w" -c core.quotePath=false ls-files --others --exclude-standard docs/decisions docs/plans 2>/dev/null; } | while IFS= read -r p; do [ -e "$w/$p" ] && printf '%s\\n' "$p"; done)`;
// Of those, the mockups as ids (the path less docs/decisions/): plain files in a plain folder, at most 12.
const NEW_MOCKS = `printf '%s\\n' "$f" | LC_ALL=C grep -E '^docs/decisions/[A-Za-z0-9][A-Za-z0-9._-]*-mockup/[a-z0-9-]+\\.(html|md)$' | while IFS= read -r p; do [ -f "$w/$p" ] && [ ! -L "$w/$p" ] && [ ! -L "$w/\${p%/*}" ] && printf '%s\\n' "\${p#docs/decisions/}"; done | LC_ALL=C sort -u | head -n 12`;
// A mockup id, <folder>-mockup/<file>.
export const MOCK_ID = /^[A-Za-z0-9][A-Za-z0-9._-]*-mockup\/[a-z0-9-]+\.(html|md)$/;
// The mockups of one worktree, one id a line. $1: the worktree, $2: the base ref.
export const MOCK_LIST = `${GIT_G}
w=$1 b=$2
${NEW_DOCS}
${NEW_MOCKS}`;
const CARD_SCRIPT = `link=$(g -C "$w" rev-parse --path-format=absolute --git-path muster-card.json) || exit 3
if [ -f "$link" ]; then
  printf '@@card %s\\n' "$(head -n 1 "$link")"
fi`;
export const READ_CARD = `${GIT_G}
w=.
${CARD_SCRIPT}`;
export const REPO_SCRIPT = `${GIT_G}
b=main
for c in "$(g symbolic-ref -q --short refs/remotes/origin/HEAD 2>/dev/null)" origin/main main master; do
  [ -n "$c" ] && g rev-parse --verify -q "$c" >/dev/null 2>&1 && { b=$c; break; }
done
wl=$(g worktree list --porcelain) || exit 3
printf '@@base %s\\n@@worktrees\\n%s\\n@@status\\n' "$b" "$wl"
g -c core.quotePath=false status --porcelain --untracked-files=all -- docs/decisions docs/plans || echo '@@nostatus'
printf '%s\\n' "$wl" | sed -n 's/^worktree //p' | sed 1d | while IFS= read -r w; do
  [ -d "$w" ] || continue
  case "$w" in
    */.claude/worktrees/agent-*)
      marker=$(g -C "$w" rev-parse --path-format=absolute --git-path CLAUDE_BASE 2>/dev/null) &&
        [ -f "$marker" ] && printf '@@claudebase %s\\n' "$w" ;;
  esac
  printf '@@wt %s\\n' "$w"
  ${NEW_DOCS}
  m=$(${NEW_MOCKS})
  f=$(printf '%s\\n' "$f" | grep -E '^docs/(decisions|plans)/[^/]*\\.md$') # only the documents: a folder of pictures beside a design sorts before it
  printf '%s\\n' "$f"
  [ -n "$m" ] && printf '%s\\n' "$m" | sed 's/^/@@mock /'
  (${CARD_SCRIPT})
  changes=$(g -C "$w" status --porcelain --untracked-files=normal 2>/dev/null) && [ -n "$changes" ] && echo '@@dirty'
  printf '@@age %s\\n@@ahead %s\\n@@design\\n' "$(g -C "$w" log -1 --format=%ct 2>/dev/null)" "$(g -C "$w" rev-list --count "$b..HEAD" 2>/dev/null)"
  d=$(printf '%s\\n' "$f" | grep -m1 '^docs/decisions/')
  [ -n "$d" ] && awk '/#[0-9]/ { print " " $0 }' "$w/$d" # indent design text so it cannot be read as a section marker
done
exit 0`;
// -> { base, porcelain, status (null: git status could not run), claudeBases: Set<path>, per: { <worktree path>: { files, mockups, age, ahead, designText } } }.
// age/ahead null = could not read (the caller keeps what it had). designText holds only the design's lines with a #ref: all tracks() reads.
export function parseRepo(out) {
  const r = { base: "main", porcelain: "", status: "", claudeBases: new Set(), per: {} }, wl = [], st = [];
  let sec = null, cur = null;
  const num = (v) => (/^\d+$/.test(v) ? Number(v) : null);
  for (const line of (out ?? "").split("\n")) {
    const m = /^@@(base|worktrees|status|nostatus|claudebase|wt|card|dirty|mock|age|ahead|design)(?: (.*))?$/.exec(line);
    if (!m) {
      if (sec === "worktrees") wl.push(line); else if (sec === "status" && line) st.push(line);
      else if (sec === "wt" && line) cur.files.push(line); else if (sec === "design" && line.startsWith(" ")) cur.design.push(line.slice(1));
      continue;
    }
    const [, k, v = ""] = m;
    if (k === "base") r.base = v || "main";
    else if (k === "nostatus") r.status = null;
    else if (k === "claudebase") r.claudeBases.add(v);
    else if (k === "wt") r.per[v] = cur = { files: [], mockups: [], age: null, ahead: null, design: [] };
    else if (k === "mock") { if (MOCK_ID.test(v) && cur.mockups.length < 12) cur.mockups.push(v); }
    else if (k === "dirty") cur.dirty = true;
    else if (k === "card") {
      try {
        const link = JSON.parse(v);
        if (typeof link.card === "string" && link.card) { cur.card = link.card; cur.fullAccess = link.kind === "full-access"; }
      } catch { /* unreadable link */ }
    }
    else if (k === "age") cur.age = num(v);
    else if (k === "ahead") cur.ahead = num(v);
    sec = k === "nostatus" ? null : k;
  }
  r.porcelain = wl.join("\n");
  if (r.status !== null) r.status = st.join("\n");
  for (const p of Object.values(r.per)) { p.designText = p.design.join("\n"); delete p.design; }
  return r;
}

// The issue list's cached copy (shared.json, painted before the fresh fetch lands): only the fields the views read. The body stays
// whole, so the backlog's search matches bodies from the first frame, not only once the fresh list lands.
// ponytail: ~100 KB in shared.json for a repo with 60 long issues. A long list (an upstream repo with 500 open issues was seen live) keeps
// only BODY_LONG chars of each body, so one repo cannot push shared.json past what Herdr reads back; search then misses the rest until the fetch lands.
export const BODY_CAP = 20000, BODY_LONG = 300, LONG_LIST = 100;
export function slimIssue(i, _n, all) {
  const cap = (all?.length ?? 0) > LONG_LIST ? BODY_LONG : BODY_CAP;
  return { pausedBranch: pausedBranch(i), number: i.number, title: i.title, url: i.url, createdAt: i.createdAt, labels: (i.labels ?? []).map((l) => ({ name: l.name })), author: i.author ? { login: i.author.login } : null, body: (i.body ?? "").slice(0, cap) };
}

// The open space for a checkout or worktree `path` on machine `on`, or null. A space's `folder` is only where its new terminals start:
// seen live it is the home folder for most spaces, and another repo's folder for some, while every terminal sits in the repo. A folder
// match alone opened a second space for a track that already had one. So the terminals decide: a space with a terminal whose deepest
// known worktree is `path` (a terminal in a linked worktree nested under the main checkout belongs to the worktree, not to main).
// The folder counts only for a space with no terminal folder yet (just made).
export function spaceFor(spaces, panes, worktreePaths, path, on) {
  const ss = spaces.filter((s) => (s.machine ?? null) === (on ?? null));
  const paths = [...new Set([path, ...worktreePaths])];
  const owner = (cwd) => paths.filter((w) => under(cwd, w)).sort((a, b) => b.length - a.length)[0];
  const cwds = (s) => { const tabs = new Set((s.tabs ?? []).map((t) => t.id)); return panes.filter((p) => tabs.has(p.tab) && p.cwd).map((p) => p.cwd); };
  return ss.find((s) => cwds(s).some((c) => owner(c) === path)) ?? ss.find((s) => s.folder === path && !cwds(s).length) ?? null;
}

// The known repo ({root, on, worktrees}) whose checkout or linked worktree holds cwd on that machine, deepest match first; or null.
// Lets a view opened from a folder paint that repo's last snapshot before git has answered.
export function repoFor(repos, cwd, on) {
  if (!cwd) return null;
  let best = null, len = -1;
  for (const r of repos) {
    if ((r.on ?? null) !== (on ?? null)) continue;
    for (const p of [r.root, ...(r.worktrees ?? []).map((w) => w.path)]) if (p && under(cwd, p) && p.length > len) { best = r; len = p.length; }
  }
  return best;
}

// The short name of a repository: two folders with one name get as many of their last segments as tell them apart.
export const repoLabel = (r, repos) => { const last = (x, n) => x.root.split("/").slice(-n).join("/"); let n = 1; while (n < r.root.split("/").length && repos.some((o) => o !== r && last(o, n) === last(r, n))) n++; return last(r, n); };

// False while a source failed or nothing is loaded yet: a count of what needs the person is then not known.
export const countKnown = (view) => !!view.loaded && !view.errs.length && !view.musterErrs.length; // requests come from the engine's read: a failed one hides Needs-you rows

// The search of GET /api/backlog and /api/start: a part of the title, or the issue's number.
export const matchQ = (issue, q) => {
  const n = String(q ?? "").toLowerCase();
  return !n || String(issue.title ?? "").toLowerCase().includes(n) || `#${issue.number}`.includes(n);
};
