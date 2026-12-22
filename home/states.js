// Home's UI state map: the tables of what Home shows. states.test.js walks each row and each step with Home's own code, and fails when one is missing.
// The page never loads this file. A change to a status rule or a step of a tap changes its table here and the walk in the same pull request.

// --- Table 1: a row's status ---
// A status is the group and the tone Home's code gives a track, as "group/tone" (group and toneOf in model.js, TONES in design.js).
export const STATUSES = ["needs/you", "needs/stop", "flight/work", "flight/wrap", "flight/stop", "done/done", "done/stop", "hold/idle"];
// [state, actor, status] for each row of the engine: run_state and actor of `muster status --json` (null: nobody acts).
// engine/tests/test_home_rows.py holds the pairs of engine/tests/contract/states/rows.json equal to the engine's code, and states.test.js holds these equal to that file.
export const ROW_STATUS = {
  "full-access": [
    ["merged", "human", "needs/you"],
    ["merged", "nobody", "flight/work"],
    ["merged", "cleanup", "done/done"],
    ["not-released", null, "done/done"],
    ["releasing", "engine", "flight/work"],
    ["live", "cleanup", "done/done"],
    ["not-live", "human", "needs/you"],
    ["not-live", "engine", "flight/work"],
    ["not-live", null, "done/done"],
    ["ended", null, "done/done"],
    ["asking", "human", "needs/you"],
    ["working", "session", "flight/work"],
    ["wrapping", "nobody", "flight/wrap"],
    ["ready", "nobody", "flight/wrap"],
    ["ready", "human", "needs/you"],
    ["unavailable", "human", "needs/you"],
    ["ended-session", "human", "needs/you"],
    ["idle", "nobody", "flight/work"],
    ["quiet", "nobody", "flight/work"],
    ["waiting", "human", "needs/you"],
  ],
  sandboxed: [
    ["gone", null, "done/done"],
    ["launching", "engine", "flight/work"],
    ["launch-failed", "human", "needs/you"],
    ["working", "human", "needs/you"],
    ["working", "session", "flight/work"],
    ["asking", "agent", "flight/work"],
    ["asking", "coordinator", "flight/work"],
    ["asking", "engine", "flight/work"],
    ["asking", "human", "needs/you"],
    ["stopped", null, "done/done"],
    ["recorded", null, "done/done"],
    ["dismissed", null, "done/done"],
    ["deciding-merge", "agent", "flight/work"],
    ["finished", null, "done/done"],
    ["finished", "coordinator", "flight/work"],
    ["finished", "human", "needs/you"],
    ["finished-skipped", "human", "needs/you"],
    ["recommended", "engine", "flight/work"],
    ["recommended", "human", "needs/you"],
    ["recommended", "nobody", "flight/work"],
    ["revising", "human", "needs/you"],
    ["revising", "session", "flight/work"],
    ["merging", "engine", "flight/work"],
    ["merged", "cleanup", "done/done"],
    ["merged", "human", "needs/you"],
    ["merged", "nobody", "flight/work"],
    ["not-released", null, "done/done"],
    ["releasing", "engine", "flight/work"],
    ["live", "cleanup", "done/done"],
    ["not-live", "engine", "flight/work"],
    ["not-live", "human", "needs/you"],
  ],
};

// What else decides a status, beside the state and the actor. run: more keys of the run in `muster status --json`; blocked: the reason in its list "blocked";
// requests: its open requests; agents: the agents of the worktree. pr: keys over the run's open pull request. kinds: the run kinds that can have it; states: only these states (none: each).
// to: the status it makes of the row's own, was; row: [state, actor].
const over = (state, actor) => ["merged", "not-released", "releasing", "live", "not-live"].includes(state) || actor === null || actor === "cleanup";
const BOTH = ["full-access", "sandboxed"], FULL = ["full-access"], BOXED = ["sandboxed"];
const ASK = { id: "q1", run_card: "t_1", kind: "question", questions: [{ text: "Retry?" }], choices: [["Retry", "Skip"]] };
const sent = (phase) => ({ deliveries: [{ id: "q0", phase }] });
const flying = (was) => (was === "flight/wrap" ? was : "flight/work"), stuck = (was) => was.split("/")[0] + "/stop";
// Kept by hand: no contract file holds these. The comment above each group names the code its keys and values come from, so look there when the engine changes.
export const MODIFIERS = [
  // engine/muster/status.py: "requests" of the status, and "blocked", its list of runs with a reason (runs.blocked). In model.js: asks() and group().
  { name: "a request is open", kinds: BOTH, requests: [ASK], to: (was) => was }, // the engine's actor has said it already
  { name: "the run is blocked", kinds: BOXED, blocked: "launch failed", to: stuck },
  // engine/muster/track.py worktree_presence(), printed by status.ours as "worktree_presence": presence.
  { name: "its worktree is unavailable", kinds: FULL, run: { worktree_presence: "unavailable" }, to: () => "needs/you" },
  // home/model.js relayWaiting(): a.mux === "relay" && a.status === "blocked". The engine's row does not say it.
  { name: "its relay agent asks", kinds: FULL, agents: [{ address: "r1", mux: "relay", status: "blocked" }], to: (was, [state, actor]) => (over(state, actor) ? was : "needs/you") },
  { name: "its relay agent asks and GitHub says the pull request is merged", kinds: FULL, agents: [{ address: "r1", mux: "relay", status: "blocked" }], pr: { state: "MERGED", mergedAt: "2026-11-01T12:00:00Z" }, to: (was) => was },
  // engine/muster/inbox.py deliveries(): if phase in ("waiting", "sending", "uncertain"), and the latest "failed". In model.js: group().
  { name: "an answer waits to be sent", kinds: BOTH, run: sent("waiting"), to: flying },
  { name: "an answer is being sent", kinds: BOTH, run: sent("sending"), to: flying },
  { name: "an answer was not delivered", kinds: BOTH, run: sent("failed"), to: (was) => was },
  { name: "an answer may not have arrived", kinds: BOTH, run: sent("uncertain"), to: () => "needs/you" },
  { name: "an answer is being sent and a request is open", kinds: BOTH, run: sent("sending"), requests: [ASK], to: () => "needs/you" },
  { name: "an answer is being sent and an approval is open", kinds: FULL, run: { ...sent("sending"), approve: { text: "make", id: "a1" } }, to: () => "needs/you" }, // the approval: track.approve_of, called by status.ours
  { name: "an answer is being sent and the run is blocked", kinds: BOXED, run: sent("sending"), blocked: "launch failed", to: () => "needs/stop" },
  // engine/muster/status.py ours(): actor = "engine" if outcome["phase"] in ("waiting", "sending") else "nobody", in place of the actor of the asking row.
  { name: "a held question has its answer on the way", kinds: FULL, states: ["asking"], run: { ...sent("sending"), actor: "engine" }, to: () => "flight/work" },
  { name: "a held question has its answer", kinds: FULL, states: ["asking"], run: { actor: "nobody" }, to: () => "flight/work" },
  // engine/muster/status.py entry(): actor = "human" if phase == "failed" else "engine" if phase in ("requested", "stopping") else None. The phases are the ones engine/muster/stopping.py saves.
  { name: "Stop was asked", kinds: BOXED, run: { stop: { phase: "requested" }, actor: "engine" }, to: () => "flight/work" },
  { name: "Stop runs", kinds: BOXED, run: { stop: { phase: "stopping" }, actor: "engine" }, to: () => "flight/work" },
  { name: "Stop failed", kinds: BOXED, run: { stop: { phase: "failed" }, actor: "human" }, to: () => "needs/stop" },
  { name: "Stop failed and an answer is being sent", kinds: BOXED, run: { ...sent("sending"), stop: { phase: "failed" }, actor: "human" }, to: () => "needs/stop" },
  { name: "Stop ended", kinds: BOXED, run: { stop: { phase: "stopped" }, actor: null }, to: () => "done/done" },
  // engine/muster/states.py: the moves to stopped set run.json blocked (stopping.py), so a stopped run is in "blocked" too.
  { name: "Stop ended and the run is blocked", kinds: BOXED, run: { stop: { phase: "stopped" }, actor: null }, blocked: "launch failed", to: () => "done/done" },
  { name: "Stop came after the merge", kinds: BOXED, run: { stop: { phase: "merged" }, actor: null }, to: () => "done/done" },
];

// Rows whose status today says something false. The tables above hold what the code gives, so the day it is fixed the row's own test fails:
// then change the row and take its line out here. today: the status it has now, written out, so a line that stays after the row changed fails. modifier: the row is wrong only with it.
export const DIFFERS = [
  { kind: "full-access", state: "idle", actor: "nobody", today: "flight/work", why: "no agent did anything for a day, and Home says that an agent is working" },
  { kind: "full-access", state: "merged", actor: "nobody", today: "flight/work", why: "the release waits for CI, and Home says that an agent is working" },
  { kind: "sandboxed", state: "merged", actor: "nobody", today: "flight/work", why: "the release waits for CI, and Home says that an agent is working" },
  { kind: "sandboxed", state: "recommended", actor: "nobody", today: "flight/work", why: "the merge waits for CI, and Home says that an agent is working" },
  { kind: "sandboxed", state: "stopped", actor: null, modifier: "the run is blocked", today: "done/stop", why: "a run that a person stopped is over, and Home says that it is stuck" },
];

// --- Table 2: a tap's life ---
// Where the tap of one form is. ran, refused and unknown are the three answers of a POST (answered and unanswered in app/logic.js); asks is the answer that asks first (a confirm).
export const TAP_STATES = ["idle", "pressed", "step", "asks", "ran", "refused", "unknown"];
// [step, from, to, the rule], one line for each thing that can happen to a tap. to null: the tap stays where it is, and nothing the person sees of it changes but what the rule says. "a step of this tap" is the server's progress text (step in app/taps.js).
const PENDING = ["pressed", "step"], ENDED = ["ran", "refused", "unknown"], REST = ["idle", "asks", ...ENDED];
export const TAP_STEPS = [
  ["press", ["idle", ...ENDED], "pressed", "The pressed button says its doing-word, and every button of the form is off."],
  ["press again", PENDING, null, "Refused: a button that is off sends nothing."],
  ["a step of this tap", PENDING, "step", "The button says the step."],
  ["a step of another tap", TAP_STATES, null, "Nothing changes."],
  ["a step after the answer", REST, null, "Nothing changes."],
  ["the label is drawn", TAP_STATES, null, "Home drew the button's label again: the look stays, and the new label comes back at the end."],
  ["the form is drawn anew", TAP_STATES, null, "Its buttons are other nodes: the look goes to the new one."],
  ["the person leaves", TAP_STATES.filter((s) => s !== "asks"), null, "The form is not on the screen. Its tap goes on."],
  ["the person comes back", TAP_STATES.filter((s) => s !== "asks"), null, "The form is drawn again, with the look of a tap that still runs."],
  ["the answer: ran", PENDING, "ran", "The buttons are as they were, and the toast is the server's."],
  ["the answer: refused", PENDING, "refused", "The buttons are as they were, and the toast says that nothing ran."],
  ["the answer: unknown", PENDING, "unknown", "The buttons are as they were, and the toast says that it may have run."],
  ["the answer: asks first", PENDING, "asks", "The buttons are as they were, and the confirm is open."],
  ["the answer: asks first, too late", PENDING, "refused", "The person left, or another confirm is open: only a toast, and nothing ran."],
  ["close", [...ENDED, "asks"], "idle", "The toast or the confirm is closed."],
];
