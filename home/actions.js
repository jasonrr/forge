// The engine actions of Home (docs/decisions/2026-12-13-home-engine-actions.md). They were in load.js until a sixth action came (docs/decisions/2026-12-15-home-retry-failed-launch.md).
// Each action does the whole thing: its checks, the command, the printed line, the read of the engine after. Each gives exactly one of
// { done: { text, bad } } (it ran: the line to show), { confirm: { text, token, label, again } } (ask first, then send token back as confirmed) and
// { refused: text } (nothing ran). A Home gives the input and draws the result. It runs none of these commands by itself.
import { musterCmd, answerArgv, answeredLine, replyArgv, interruptArgv, approveArgv, archiveArgv, activatedArgv, ACTIVATED, archivable, retryable, retryArgv, RETRY, stopLabel, stopArgv, asks, confirmOf, notNow, isMerge, RELEASE_CODE, RELEASE_PICKS, RELEASE_ELSEWHERE, RELEASE_ONLY, rowAction, pausable, unavailable, WORKTREE_UNAVAILABLE, branchFor, idleCleanup } from "./model.js";

// The line an engine command printed, as Home shows it. what: "answer", "reply" or "approval".
const printed = (r, what) => ({ text: [r.stdout, r.stderr].map((s) => (s ?? "").trim()).filter(Boolean).join(" · ") || (r.code === 0 && what === "answer" ? "" : `the ${what} command exited ${r.code}`), bad: r.code !== 0 });
// Runs one engine command of an answer or a Reply, then reads the engine again: the request or the run it was for may be gone from the next status.
async function engine(core, A, argv, what, timeout, on, call) {
  const [cmd, args] = musterCmd(argv);
  try { return printed(await A.exec(cmd, args, { on, timeout }), what); }
  catch (e) { return { text: `The ${what} could not be sent: ${e?.message ?? e}`, bad: true }; }
  finally { await core.loadMuster(on, call, true); }
}

// The step kinds of a row that Home does here (model.js rowAction): the design-needed start, the removal of a worktree, the track's next skill.
const STEPS = ["design", "remove", "agent"];
// The two checks that stand in front of every agent start in a track's worktree, and of its removal: why nothing may run, or null. read: what the read of the engine gave. it: the track or the row's item.
const refusal = async (core, read, on, it, branch) => core.unread(on, read) ?? await core.omittedRefusal(it.path, on) ?? core.worktreeRefusal({
  root: it.root, on, nwo: it.needed?.repo, path: it.path, branch: it.needed ? branchFor({ number: it.needed.issue, title: it.needed.title }) : branch,
}) ?? (it.path ? await core.moved(it.path, branch, on) : null);
// The end of Pause and of a row's step: the checks, then the start.
// call.say(text), when the surface gives one: the step the work is at now. start(): starts the agent.
async function startAgent(core, read, on, it, branch, folder, call, start) {
  const no = await refusal(core, read, on, it, branch);
  if (no) return { refused: no };
  call?.say?.("Opening the agent…");
  try { return { done: { text: null, bad: false, folder, opened: await start() } }; }
  catch (e) { return { done: e?.uncertain ? { text: e.message, bad: true, uncertain: true } : { text: `The agent did not start: ${e?.message ?? e}`, bad: true } }; } // uncertain: the agent may run
}
// Stops the relay agents of a worktree that is gone: nothing on Home leads to them any more. --track: one that moved to another worktree is refused. An agent in a terminal stays: the terminal is the person's.
async function endAgents(A, it, on) {
  const left = [];
  // The command stands in the line: the row is gone, so no button on Home can try again.
  const no = (a, why) => left.push(`${why} (muster relay end ${a.address})`);
  for (const a of (it.agents ?? []).filter((x) => x.mux === "relay" && (x.track ?? it.path) === it.path)) {
    try {
      const r = await A.exec("muster", ["relay", "end", a.address, "--track", it.path], { on, timeout: 30000 }), said = (r.stdout || r.stderr || "").trim().split("\n")[0];
      if (r.code !== 0 && !/no such relay|changed track/.test(said)) no(a, said || `muster exited ${r.code}`); // ended already, or at work in another worktree now: nothing to stop here
    } catch (e) { no(a, e?.killed ? "muster did not answer in 30 s" : String(e?.message ?? e).split("\n")[0]); }
  }
  return left.length ? `Its agent did not stop: ${left.join(" · ")}` : null;
}
// Removes a track's worktree and its branch with git, and no agent: one that did this stayed open in the main checkout, where the relay lets only one agent run, so every later removal was refused (#915).
// Never --force and never -D: git keeps a worktree with unsaved files and a branch that is not merged, and Home says why. A track whose HEAD left its run's branch (tracks): the run's branch goes.
async function removeWorktree(core, A, it, folder, on, call) {
  // An agent whose state is an old one may work in that folder now. The relay is asked for any run of the engine: one that began since the last good read is in no list.
  const missed = A.missed();
  if ((it.agents ?? []).some((a) => missed.includes(a.mux)) || (it.run && missed.includes("relay"))) return { refused: "Home could not read its agent now. Nothing ran." };
  const held = await core.git(["rev-list", "-n", "1", "HEAD", "--not", "--remotes", "--branches"], it.path, on);
  if (!held.ok || held.out) return { refused: held.ok ? "That worktree holds commits that are on no branch. Nothing ran." : "The commits of that worktree could not be read. Nothing ran." };
  const all = await core.git(["worktree", "list", "--porcelain"], folder, on); // git deletes a worktree inside an ignored folder of this one, and its unsaved files, and says nothing
  if (!all.ok || all.out.split("\n").some((l) => l.startsWith(`worktree ${it.path}/`))) return { refused: all.ok ? "Another worktree is inside that one. Nothing ran." : "The worktrees could not be read. Nothing ran." };
  call?.say?.("Removing the worktree…");
  const git = async (...args) => { try { const r = await A.exec("git", args, { cwd: folder, on, timeout: 120000 }); const said = (r.stderr ?? "").trim(); return r.code === 0 ? null : /^(?:fatal|error): (.*?);?$/m.exec(said)?.[1] || said.split("\n")[0] || `git exited ${r.code}`; } catch (e) { return String(e?.message ?? e); } }; // null: it worked
  const kept = await git("-c", "status.showUntrackedFiles=normal", "worktree", "remove", it.path); // with that setting on "no", git would take new files along and say nothing
  if (kept) return { done: { text: `The worktree was not removed: ${/modified or untracked files/.test(kept) ? "it has changes that are not committed." : kept}`, bad: true } };
  const agent = await endAgents(A, it, on);
  const gone = (text, branch = null) => ({ done: { text: agent ? `${text} ${agent}` : text, bad: false, ...(agent ? { agent } : {}), ...(branch ? { branch } : {}) } });
  const b = it.run?.branch ?? it.branch;
  if (!b || b === "(detached)") return gone("Worktree removed.");
  const stays = await git("branch", "-d", b);
  if (/ not found\.?$/.test(stays ?? "")) return gone("Worktree removed."); // the branch was gone already
  if (!stays) return gone(`Worktree removed. Branch ${b} deleted.`);
  const why = `Branch ${b} stays: ${stays}`;
  return gone(`Worktree removed. ${why}${agent && !why.endsWith(".") ? "." : ""}`, why);
}
export const engineActions = (A) => ({
    // One answer to a request. input: { allow } | { deny, message? } | { text } | { picks: [label | [labels]] }, or a function that gives it for the request as
    // the engine has it now (web Home reads its form by that request's questions). confirmed: the token of the confirm the person said yes to, or null.
    // A pick must be one of its question's choices. A pick that confirmOf asks about gives confirm first; a yes counts only when the token is that of the
    // request as it is now (the engine is read first: a confirm can be open for long). The token covers the words shown, the pick, the questions, the choices and the release.
    // release: the answer came from the release origin. A release choice is answered only there, and nothing else is. Its page can be opened from a link older than this
    // server, so it always reads the engine first.
    async answer(id, input, { on = null, call, confirmed = null, code = null, release = false } = {}) {
      let m = this.musterOf(on), q = (m?.requests ?? []).find((x) => x.id === id);
      if (confirmed !== null || release || m?.runs.some((r) => r.card === q?.run_card && r.worktreePresence)) {
        const no = this.unread(on, await this.loadMuster(on, call, true));
        if (no) return { refused: no };
        m = this.musterOf(on);
        q = (m?.requests ?? []).find((x) => x.id === id);
      }
      if (!q) return { refused: "That request is gone: it was answered or it ended." };
      const run = m.runs.find((r) => r.card === q.run_card);
      if (unavailable(run) && (!q.release || q.release.ask === "merge")) return { refused: WORKTREE_UNAVAILABLE };
      if (typeof input === "function") input = input(q);
      if (release && !input.picks) return { refused: RELEASE_ONLY };
      if (q.unready && [...(input.picks ?? []).flat(), input.text?.trim()].includes(q.unready.label)) return { refused: notNow(q) };
      if (q.release && input.text != null) return { refused: "A release request takes a choice, not a note." }; // a note equal to a choice's label counts as that choice and skips the confirm and the code
      if (input.picks) {
        if (input.picks.some((p, i) => [p ?? []].flat().some((v) => !(q.choices[i] ?? []).includes(v)))) return { refused: "That choice is not one of this request's." };
        const of = (m.runs ?? []).find((r) => r.card === q.run_card) ?? null; // the request's run, for its base branch
        const look = (q, mm) => {
          const of = (mm.runs ?? []).find((r) => r.card === q.run_card) ?? null; // the request's run, for its base branch
          const label = [input.picks[0] ?? []].flat().find((v) => confirmOf(q, q.choices[0].indexOf(v), of)); // confirmOf reads question 0's choices and actions, so only its picks can ask
          const j = label == null ? -1 : q.choices[0].indexOf(label), checks = isMerge(q, j) && q.checks ? ` Checks: ${q.checks}.` : "";
          const moves = !!q.release && input.picks.flat().some((p) => RELEASE_PICKS.includes(p)), ask = moves && !!A.checkCode; // a Release and a roll back both move the deploy branch: each asks for the release code when this surface can check one
          const name = moves ? "" : `${of?.title ?? q.run_card ?? q.repo ?? q.id}: `; // a confirm can open late, after a tap on another row: it says whose it is. A release text names its branch
          const text = label == null ? null : name + confirmOf(q, j, of) + checks;
          const token = (A.digest ?? ((s) => s))(JSON.stringify([text, label ?? null, q.questions, q.choices, q.release ?? null, ...(q.kind === "cleanup" ? [q.worktree, q.workspace] : [])])); // the pick too: a yes for one choice is never a yes for another
          const stop = confirmed !== null && confirmed !== token && text === null ? { refused: "That request changed. Nothing ran. Read it again, then answer." }
            : text !== null && confirmed !== token ? { confirm: { text, token, label, again: confirmed !== null, ...(ask ? { code: true } : {}) } } : null;
          return { token, ask, moves, stop };
        };
        const first = look(q, m);
        if (first.moves !== !!release) return { refused: first.moves ? RELEASE_ELSEWHERE : RELEASE_ONLY };
        if (first.stop) return first.stop;
        if (first.ask) {
          const c = await A.checkCode(code);
          if (c !== "ok") return { refused: RELEASE_CODE[c] ?? RELEASE_CODE.failed };
          const no = this.unread(on, await this.loadMuster(on, call, true)); if (no) return { refused: no }; // the check took time: read the engine again
          const m2 = this.musterOf(on), q2 = (m2?.requests ?? []).find((x) => x.id === id);
          if (!q2) return { refused: "That request is gone: it was answered or it ended." };
          const again = look(q2, m2);
          if (again.token !== first.token) return again.stop;
        }
      }
      const a = answerArgv(q, input);
      if (a.error) return { refused: a.error };
      if ([input.picks?.[0] ?? []].flat().some((v) => isMerge(q, q.choices[0].indexOf(v)))) call?.say?.("Merging on GitHub…");
      const done = await engine(this, A, a.argv, "answer", 120000, on, call); // a Merge runs gh pr merge inside this call
      return { done: done.bad ? done : { ...done, text: answeredLine(q, input, done.text) } };
    },
    // One Reply to the agent of a Full access run. The engine's reply key says when a Reply is safe; Home never decides that by itself.
    async reply(card, text, { on = null, call, session = null, expectAsk = null, choices = [], images = [] } = {}) {
      const find = () => this.musterOf(on)?.runs.find((r) => r.card === card);
      if (expectAsk !== null || find()?.worktreePresence) {
        const no = this.unread(on, await this.loadMuster(on, call, true)); if (no) return { refused: no };
      }
      const of = find();
      if (unavailable(of)) return { refused: WORKTREE_UNAVAILABLE };
      const can = session && typeof of?.chat?.reply === "boolean" ? of.chat.reply : of?.reply; // a chat's Send: its own session's word, not the run's
      if (!of || !can) return { refused: (session ? of?.chat?.replyWhy ?? of?.replyWhy : of?.replyWhy) || "A reply cannot be sent to that run now." };
      if (!session && (expectAsk !== null || of.ask) && expectAsk !== (of.ask?.id ?? "")) {
        return { refused: "The question changed. Load the page again." };
      }
      if (choices.length) {
        const questions = of.ask?.questions ?? [], posted = new Map(choices);
        if (text || !expectAsk || questions.length < 2 || choices.length !== questions.length || posted.size !== questions.length) {
          return { refused: "Answer every question before sending." };
        }
        const replies = questions.map(({ text, options }, i) => {
          const value = posted.get(`q${i}`) ?? "";
          const answer = options.length ? options.find((_, j) => String(j) === value) : value.trim();
          return answer ? `${text} ${answer}` : null;
        });
        if (replies.includes(null)) return { refused: "Answer every question before sending." };
        text = replies.join("\n");
      }
      const a = replyArgv(of, text, session, expectAsk, images);
      if (a.error) return { refused: a.error };
      return { done: await engine(this, A, a.argv, "reply", 60000, on, call) };
    },
    // Stop for the agent of a chat that runs in a terminal, sent by its inbox or its own app-server (muster interrupt). The engine's interrupt flag says when it is safe; Home never decides that by itself.
    async interrupt(card, { on = null, call, session = null } = {}) {
      const find = () => this.musterOf(on)?.runs.find((r) => r.card === card);
      if (find()?.worktreePresence) {
        const no = this.unread(on, await this.loadMuster(on, call, true)); if (no) return { refused: no };
      }
      const of = find();
      if (unavailable(of)) return { refused: WORKTREE_UNAVAILABLE };
      if (!of || !of.chat?.interrupt) return { refused: "That agent cannot be stopped from here now." };
      return { done: await engine(this, A, interruptArgv(of, session).argv, "interrupt", 60000, on, call) };
    },
    // An answer to the approval a Full access run's Codex agent asks for, sent through its own app-server by the exact command (muster approve --expect). No key is pressed and no screen is read. The engine's approve id says when it can be answered.
    async approve(card, input, { on = null, call } = {}) {
      const find = () => this.musterOf(on)?.runs.find((r) => r.card === card);
      if (find()?.worktreePresence) {
        const no = this.unread(on, await this.loadMuster(on, call, true)); if (no) return { refused: no };
      }
      const of = find();
      if (unavailable(of)) return { refused: WORKTREE_UNAVAILABLE };
      if (!of || !of.approve) return { refused: "That approval is gone. Nothing was sent." };
      const a = approveArgv(of, input);
      if (a.error) return { refused: a.error };
      if (of.approve.id !== input?.expect) return { refused: "The agent asks for another command now. Look again before you answer." }; // the surface drew another command
      return { done: await engine(this, A, a.argv, "approval", 60000, on, call) };
    },
    // Archives one run, after a read of the engine: the run can work again since the surface drew it. Home asks first on a
    // confirm page. done.text is null when it worked.
    async archive(card, { on = null, call, confirmed = null } = {}) {
      const no = this.unread(on, await this.loadMuster(on, call, true)); // #572: the run can work again since the last read
      if (no) return { refused: no };
      const m = this.musterOf(on), of = (m?.runs ?? []).find((r) => r.card === card);
      if (!of || !archivable(of, asks(m.requests, of))) return { refused: "That run cannot be archived now." };
      const full = of.kind === "full-access", requests = asks(m.requests, of);
      const token = full ? (A.digest ?? ((s) => s))(JSON.stringify([of.card, of.worktree, of.worktreePresence, requests])) : "1";
      if (confirmed !== token) return confirmed !== null ? { refused: "That run changed. Read it again before archiving it." } : {
        confirm: { token, text: `${of.title ?? of.card}: ` + (full
          ? `Archive this${unavailable(of) ? " unavailable" : ""} run? The run leaves Home and its folder stays.${requests.length ? " This ends the pending merge request." : ""}`
          : "Archive this run? It leaves Home. Cleanup removes its worktree once no pull request from it is open (unmerged work is kept as a bundle first).") },
      };
      const [cmd, args] = musterCmd(archiveArgv(of));
      let done = { text: full ? "Run archived. Home kept the worktree folder." : null, bad: false };
      try { const r = await A.exec(cmd, args, { on, timeout: 30000 }); if (r.code !== 0) done = { text: `Archive failed: ${(r.stderr || r.stdout || `exit ${r.code}`).trim()}`, bad: true }; }
      catch (e) { done = { text: `Archive failed: ${e?.message ?? e}`, bad: true }; }
      await this.loadMuster(on, call, true);
      return { done };
    },
    // Done on a Make it live row: records that the person reported the merged change active (never as checked). card: the row's id.
    // confirmed: the token of the confirm the person said yes to, or null: then it gives confirm first. The token covers the row's id, run and text,
    // so a yes for one merge is never a yes for a later merge of the same run. done.text is null when it worked.
    async activated(card, { on = null, call, confirmed = null } = {}) {
      const no = this.unread(on, await this.loadMuster(on, call, true));
      if (no) return { refused: no };
      const p = (this.musterOf(on)?.problems ?? []).find((x) => x.card === card && x.run);
      if (!p) return { refused: ACTIVATED.refused };
      const token = (A.digest ?? ((s) => s))(JSON.stringify([p.card, p.run, p.text]));
      if (confirmed !== token) return confirmed === null ? { confirm: { text: `${p.title ?? p.card}: ${ACTIVATED.confirm}`, token, label: ACTIVATED.label } } : { refused: ACTIVATED.changed };
      const [cmd, args] = musterCmd(activatedArgv(p));
      let done = { text: null, bad: false };
      try { const r = await A.exec(cmd, args, { on, timeout: 30000, input: ACTIVATED.evidence }); if (r.code !== 0) done = { text: `${ACTIVATED.failed}: ${(r.stderr || r.stdout || `exit ${r.code}`).trim()}`, bad: true }; }
      catch (e) { done = { text: `${ACTIVATED.failed}: ${e?.message ?? e}`, bad: true }; }
      await this.loadMuster(on, call, true);
      return { done };
    },
    // Stop confirms the same run and action after a fresh engine read.
    async stop(card, { on = null, call, confirmed = null, label = null } = {}) {
      const no = this.unread(on, await this.loadMuster(on, call, true));
      if (no) return { refused: no };
      const run = (this.musterOf(on)?.runs ?? []).find((r) => r.card === card);
      const current = stopLabel(run);
      if (!current) return { refused: "That run cannot be stopped now." };
      const token = (A.digest ?? ((s) => s))(JSON.stringify([run.card, run.repo, run.clone, run.branch, run.worktree, run.runState, current, run.stop]));
      if ((label !== null && label !== current) || (confirmed !== null && confirmed !== token)) {
        return { refused: "That run changed. Read it again before stopping it." };
      }
      if (confirmed === null) return { confirm: {
        text: `${current} for ${run.title ?? run.card}? The run's sessions and questions will end, and its worktree will be retained.`,
        label: current, token,
      } };
      const [cmd, args] = musterCmd(stopArgv(run));
      try {
        const r = await A.exec(cmd, args, { on, timeout: 120000 });
        const line = (r.stdout ?? "").trim().split("\n").at(-1);
        const result = line?.startsWith("{") ? JSON.parse(line) : null;
        if (result?.card === run.card && ["requested", "failed", "stopped", "merged"].includes(result.stop)
            && typeof result.text === "string" && (r.code === 0 || result.stop === "failed")) {
          return { done: { text: result.text, bad: result.stop === "failed" } };
        }
        return { done: { text: (r.stderr || "Stop outcome could not be read.").trim(), bad: true } };
      } catch (e) {
        return { done: { text: `Stop outcome could not be read. ${e?.message ?? e}`, bad: true } };
      } finally {
        await this.loadMuster(on, call, true);
      }
    },
    // Retry detaches in the engine under its existing locks; Home waits only for the acknowledgement.
    // A later launch failure is recorded by the worker and appears in the next engine read.
    async retry(card, { on = null, call } = {}) {
      const no = this.unread(on, await this.loadMuster(on, call, true));
      if (no) return { refused: no };
      const m = this.musterOf(on), of = (m?.runs ?? []).find((r) => r.card === card);
      if (!of || !retryable(of, asks(m.requests, of))) return { refused: RETRY.refused };
      const [cmd, args] = musterCmd(retryArgv(of));
      let done = { text: RETRY.done, bad: false };
      try { const r = await A.exec(cmd, args, { on, timeout: 30000 }); if (r.code !== 0) done = { text: `${RETRY.failed}: ${(r.stderr || r.stdout || `exit ${r.code}`).trim()}`, bad: true }; }
      catch (e) { done = { text: `${RETRY.failed}: ${e?.message ?? e}`, bad: true }; }
      await this.loadMuster(on, call, true);
      return { done };
    },
    // Pause: the pause skill in a track's worktree. find(): the track as the surface's data has it now, or null; it is called after the read of the engine,
    // because a run can own the worktree since the last read. branch: the branch the surface showed. agent: the agent kind the person picked, or null.
    // done: { text: null, bad: false, folder, opened } (opened: what the adapter's openAgent gave), or { text, bad: true } when the agent did not start.
    // Nothing is read after the start: an agent that started a moment ago has changed nothing in the engine.
    async pause(find, { branch = "", agent = null, model = null, script = null, loop = null, on = null, call } = {}) {
      const read = await this.loadMuster(on, call, true), it = find();
      if (!pausable(it)) return { refused: "That track cannot be paused now." };
      return startAgent(this, read, on, it, branch, it.path, call, () => this.openAgent(it.path, { skill: "pause" }, { agent, on, track: it, model, script, loop }));
    },
    // A row's step that starts an agent or removes the worktree (STEPS). find(): { lane, row } as the surface's data has them now, or null; called after the read of the engine.
    // label: the step's label the surface showed (a row that now offers another step runs nothing). branch: the branch it showed, for a row with a worktree.
    // root: the main checkout that a design start and a removal work from (default: the item's). done: as for pause; a removal gives its line as text, and no opened.
    // script: the path of hooks/dev-loop.sh (openAgent). agent, model: the pick in the ▾ menu, or null for the track's agent and that kind's own model.
    async step(find, { label, confirmed = null, branch = "", waiting = false, agent = null, model = null, on = null, call, root = null, script = null, loop = null } = {}) {
      const read = await this.loadMuster(on, call, true), at = find(), a = at ? rowAction(at.lane, at.row) : null, s = a ? (a.remove && a.remove.label === label ? a.remove : a.step) : null;
      if (!s || !STEPS.includes(s.kind)) return { refused: "That row has no step to start now." };
      if (s.label !== label) return { refused: `This row changed. It now shows “${s.label}”. Nothing ran.` };
      const it = at.row.item, folder = s.kind === "agent" ? s.path : root ?? it.root; // an agent step works in the track's worktree; the design start and the removal work from the main checkout
      if (s.kind === "remove") {
        if (s.waiting && !waiting) return { refused: "Its agent has a new question. Nothing ran." }; // the button was drawn before it
        const no = await refusal(this, read, on, it, branch);
        if (no) return { refused: no };
        if (A.missed().includes("relay") || (it.agents ?? []).some((a) => A.missed().includes(a.mux))) return { refused: "Home could not read its agent now. Nothing ran." };
        let directory;
        try { directory = await A.directoryId(it.path); } catch { return { refused: "The worktree identity could not be read. Nothing ran." }; }
        if (!directory) return { refused: "The worktree identity could not be read. Nothing ran." };
        const agents = (it.agents ?? []).map((a) => [a.mux, a.address, a.track]).sort((a, b) => JSON.stringify(a).localeCompare(JSON.stringify(b)));
        const token = (A.digest ?? ((s) => s))(JSON.stringify([folder, it.path, branch, it.run?.card, it.run?.branch, it.pr?.url, !!s.waiting, directory, agents, ...(idleCleanup(it) ? [it.run.chat.id] : [])]));
        if (confirmed !== token) return confirmed === null ? { confirm: { token, waiting: s.waiting } } : { refused: "This worktree changed. Nothing ran." };
        if (idleCleanup(it)) {
          const base = this.repos.find((r) => r.root === it.root && (r.on ?? null) === on)?.data.base ?? this.snap(it.root, on)?.base;
          if (!base) return { refused: "The repository base could not be read. Nothing ran." };
          const ahead = await this.git(["rev-list", "--count", `${base}..HEAD`], it.path, on);
          const prs = await this.gh(["pr", "list", "--state", "open", "--head", branch, "--json", "number"], folder, on);
          if (!ahead.ok || ahead.out.trim() !== "0" || !Array.isArray(prs) || prs.length) return { refused: "The worktree or pull requests changed or could not be read. Nothing ran." };
        }
        return removeWorktree(this, A, it, folder, on, call);
      }
      return startAgent(this, read, on, it, branch, folder, call, () => this.openAgent(folder, s.task, { agent, on, model, script, loop, ...(s.kind === "design" ? {} : { track: it }) }));
    },
    // Many worktrees, one after another: the check and the removal of `step` for each. picked: [{ key, branch, waiting }] as the page showed them. find(key): { lane, row } as the data has it now, or null.
    // look(): reads the agents again, before each one. The engine is read once: a read takes seconds, and an agent that began since then shows in look().
    // Gives { refused } (nothing ran) or { removed, kept, left }: kept, a line for each worktree that is still there; left, one for each agent that did not stop and each branch that stays.
    async removeMany(find, picked, { on = null, call, root = null, look = async () => {} } = {}) {
      const read = await this.loadMuster(on, call, true), no = this.unread(on, read);
      if (no) return { refused: no };
      const kept = [], left = []; let removed = 0;
      for (const [i, { key, branch, waiting }] of picked.entries()) {
        call?.say?.(`Removing worktree ${i + 1} of ${picked.length}…`);
        let name = branch || "A track";
        try {
          await look();
          const at = find(key), it = at?.row.item, action = at && rowAction(at.lane, at.row), s = action?.remove ?? action?.step;
          name = at?.row.title ?? name;
          if (s?.kind !== "remove") { kept.push(`${name}: its row changed, so nothing ran for it.`); continue; }
          if (s.waiting && !waiting) { kept.push(`${name}: its agent has a new question.`); continue; } // the list did not show it
          const why = await refusal(this, read, on, it, branch);
          const r = why ? { refused: why } : await removeWorktree(this, A, it, root ?? it.root, on, null);
          if (r.refused || r.done.bad) { kept.push(`${name}: ${(r.refused ?? r.done.text).replace("The worktree was not removed: ", "")}`); continue; }
          removed++;
          for (const why of [r.done.branch, r.done.agent]) if (why) left.push(`${name}: ${why}`);
        } catch (e) { kept.push(`${name}: ${e?.message ?? e}`); }
      }
      return { removed, kept, left };
    },
});
