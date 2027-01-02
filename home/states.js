// Home's UI state map: the tables of what Home shows. states.test.js walks each row and each step with Home's own code, and fails when one is missing.
// The page never loads this file. A change to a status rule or a step of a tap changes its table here and the walk in the same pull request.

// --- Table 1: a row's status ---
// A status is Home's lane and what the row says there, as "lane/what": group() in model.js gives the lane, statusOf() the rest, which is its sub when the group is needs and its group for any other.
export const STATUSES = ["needs/agent-idle", "needs/answer", "needs/review", "needs/merge", "needs/release", "needs/other", "needs/stuck", "flight/work", "flight/wrap", "flight/idle", "flight/stuck", "done/done", "done/stuck", "hold/idle"];
// Open non-draft PR without a run, by agent status.
export const OPEN_PR = [
  [["working"], "flight/work"],
  [["working", "blocked"], "needs/answer"],
  [["idle"], "needs/review"],
  [[], "needs/review"],
];
// The requests the engine has open, as `muster status --json` prints them.
const ASK = { id: "q1", run_card: "t_1", kind: "question", questions: [{ text: "Retry?" }], choices: [["Retry", "Skip"]] };
const MERGE = { id: "m1", run_card: "t_1", kind: "build", questions: [{ text: "Merge?" }], choices: [["Merge", "Send back"]], actions: ["merge", "send-back"] };
const RELEASE = { id: "rel1", run_card: "t_1", kind: "question", questions: [{ text: "Release?" }], choices: [["Release now", "Don't release"]], release: { ask: "waiting", branch: "production", changes: [] } };
// decisions.unready in engine/muster/decisions.py: a tap on Merge cannot work, and only a person or an agent can change that.
const STUCK = { ...MERGE, unready: { label: "Merge", why: "it conflicts with main", stuck: true } };
// What the engine always prints with a row, beside its state and actor. sub: what its request asks for.
const ASKED = { sub: "answer", requests: [ASK] }, TO_MERGE = { sub: "merge", requests: [MERGE] }, TO_RELEASE = { sub: "release", requests: [RELEASE] };
// [state, actor, status, with] for each row of the engine: run_state and actor of `muster status --json` (null: nobody acts).
// engine/tests/test_home_rows.py holds the pairs of engine/tests/contract/states/rows.json equal to the engine's code, and states.test.js holds these equal to that file.
export const ROW_STATUS = {
  "full-access": [
    ["merged", "human", "needs/release", TO_RELEASE],
    ["merged", "cleanup", "done/done"],
    ["merged", "nobody", "flight/wrap", TO_RELEASE], // its Release now waits for CI: nothing to tap yet, and that ends without a tap
    ["not-released", null, "done/done"],
    ["releasing", "engine", "done/done"],
    ["live", "cleanup", "done/done"],
    ["not-live", "human", "needs/release", TO_RELEASE],
    ["not-live", "engine", "flight/work"],
    ["not-live", null, "done/done"],
    ["ended", null, "done/done"],
    ["asking", "human", "needs/answer"],
    ["working", "session", "flight/work"],
    ["wrapping", "nobody", "flight/wrap"],
    ["ready", "nobody", "flight/wrap"],
    ["ready", "human", "needs/merge", { ...TO_MERGE, pr: { isDraft: false } }],
    ["unavailable", "human", "needs/other", { run: { worktree_presence: "unavailable" } }],
    ["unknown", "nobody", "flight/work", { run: { worktree_presence: "unknown" } }],
    ["ended-session", "human", "needs/other"],
    ["idle", "nobody", "flight/idle"],
    ["quiet", "nobody", "flight/work"],
    ["waiting", "human", "needs/answer"], // the agent stopped and waits for a message
  ],
  sandboxed: [
    ["gone", null, "done/done"],
    ["launching", "engine", "flight/work"],
    ["launch-failed", "human", "needs/other"],
    ["working", "human", "needs/answer", ASKED],
    ["working", "session", "flight/work"],
    ["asking", "agent", "flight/work"],
    ["asking", "coordinator", "flight/work"],
    ["asking", "engine", "flight/work"],
    ["asking", "human", "needs/answer", ASKED],
    ["stopped", null, "done/done"],
    ["recorded", null, "done/done"],
    ["dismissed", null, "done/done"],
    ["deciding-merge", "agent", "flight/work"],
    ["finished", null, "done/done"],
    ["finished", "coordinator", "flight/work"],
    ["finished", "human", "needs/answer", ASKED],
    ["finished-skipped", "human", "needs/other"],
    ["recommended", "engine", "flight/work", TO_MERGE],
    ["recommended", "human", "needs/merge", TO_MERGE],
    ["recommended", "nobody", "flight/wrap", TO_MERGE], // who_acts in engine/muster/progress.py: the Merge cannot be tapped yet, its checks still run, and that ends without a tap
    ["revising", "human", "needs/answer", ASKED],
    ["revising", "session", "flight/work"],
    ["merging", "engine", "flight/work"],
    ["merged", "cleanup", "done/done"],
    ["merged", "human", "needs/release", TO_RELEASE],
    ["merged", "nobody", "flight/wrap", TO_RELEASE],
    ["not-released", null, "done/done"],
    ["releasing", "engine", "done/done"],
    ["live", "cleanup", "done/done"],
    ["not-live", "engine", "flight/work"],
    ["not-live", "human", "needs/release", TO_RELEASE],
  ],
};

// What else decides a status, beside the state and the actor. run: more keys of the run in `muster status --json`; blocked: the reason in its list "blocked";
// requests: its open requests, beside the row's own; agents: the agents of the worktree. pr: keys over the run's draft pull request. kinds: the run kinds that can have it; states: only these states (none: each).
// to: the status it makes of the row's own, was; row: [state, actor]; own: what the engine prints with the row.
const over = (state, actor) => ["merged", "not-released", "releasing", "live", "not-live"].includes(state) || actor === null || actor === "cleanup";
const BOTH = ["full-access", "sandboxed"], FULL = ["full-access"], BOXED = ["sandboxed"];
const sent = (phase) => ({ deliveries: [{ id: "q0", phase }] });
const stuck = (was) => was.split("/")[0] + "/stuck";
const SUBS = ["release", "answer", "merge", "review", "other"]; // the first that holds is the row's
// It is in Needs you: for its own request, or for sub when that comes first. A run whose worktree is unavailable asks for nothing but that.
const needs = (sub) => (was, [state], own) => (state === "unavailable" ? was : "needs/" + SUBS.find((s) => s === sub || s === (was.startsWith("needs/") ? was.slice(6) : own.sub ?? "other")));
const flying = (was, [state], own) => (own.sub ? "needs/" + own.sub : state === "unavailable" || was === "flight/wrap" ? was : "flight/work"); // group(): a request that is open while an answer flies is the person's
// Kept by hand: no contract file holds these. The comment above each group names the code its keys and values come from, so look there when the engine changes.
export const MODIFIERS = [
  // engine/muster/status.py: "requests" of the status, and "blocked", its list of runs with a reason (runs.blocked). In model.js: asks() and group().
  { name: "a request is open", kinds: BOTH, requests: [ASK], to: (was, row, own) => (was.startsWith("needs/") ? needs("answer")(was, row, own) : was) }, // the engine's actor has said whether the person acts
  { name: "the run is blocked", kinds: BOXED, blocked: "launch failed", to: (was, [state]) => (state === "stopped" ? was : stuck(was)) }, // a run that a person stopped is in "blocked" too, and is over
  { name: "its pull request waits for a review", kinds: FULL, states: ["waiting", "ended-session"], pr: { isDraft: false }, to: () => "needs/review" },
  // engine/muster/track.py answer(): an agent that asks comes before a pull request that is ready, and `waiting` with "PR #n cannot merge" when unready() says stuck.
  { name: "asking with an open Merge request", kinds: BOTH, states: ["asking"], requests: [MERGE], pr: { isDraft: false }, to: (was) => was }, // needs/answer: the question comes first
  { name: "waiting with a stuck Merge request", kinds: FULL, states: ["waiting"], requests: [STUCK], pr: { isDraft: false }, to: () => "needs/answer" }, // a Reply sends the agent back
  // engine/muster/track.py worktree_presence(), printed by status.ours as "worktree_presence": presence.
  { name: "its worktree is unavailable", kinds: FULL, run: { worktree_presence: "unavailable" }, to: (was, row, own) => (own.sub === "release" ? "needs/release" : "needs/other") },
  // home/model.js relayWaiting(): a.mux === "relay" && a.status === "blocked". The engine's row does not say it.
  { name: "its relay agent asks", kinds: FULL, agents: [{ address: "r1", mux: "relay", status: "blocked" }], to: (was, row, own) => (over(...row) ? was : needs("answer")(was, row, own)) },
  { name: "its relay agent asks and GitHub says the pull request is merged", kinds: FULL, agents: [{ address: "r1", mux: "relay", status: "blocked" }], pr: { state: "MERGED", mergedAt: "2026-11-01T12:00:00Z" }, to: (was) => was },
  // engine/muster/inbox.py deliveries(): if phase in ("waiting", "sending", "uncertain"), and the latest "failed". In model.js: group().
  { name: "an answer waits to be sent", kinds: BOTH, run: sent("waiting"), to: flying },
  { name: "an answer is being sent", kinds: BOTH, run: sent("sending"), to: flying },
  { name: "an answer was not delivered", kinds: BOTH, run: sent("failed"), to: (was, row, own) => (own.sub ? "needs/" + own.sub : was) },
  { name: "an answer may not have arrived", kinds: BOTH, run: sent("uncertain"), to: needs("other") },
  { name: "an answer is being sent and a request is open", kinds: BOTH, run: sent("sending"), requests: [ASK], to: needs("answer") },
  { name: "an answer is being sent and an approval is open", kinds: FULL, run: { ...sent("sending"), approve: { text: "make", id: "a1" } }, to: needs("answer") }, // the approval: track.approve_of, called by status.ours
  { name: "an answer is being sent and the run is blocked", kinds: BOXED, run: sent("sending"), blocked: "launch failed", to: (was, [state]) => (state === "stopped" ? "needs/other" : "needs/stuck") },
  // engine/muster/status.py ours(): actor = "engine" if outcome["phase"] in ("waiting", "sending") else "nobody", in place of the actor of the asking row.
  { name: "a held question has its answer on the way", kinds: FULL, states: ["asking"], run: { ...sent("sending"), actor: "engine" }, to: () => "flight/work" },
  { name: "a held question has its answer", kinds: FULL, states: ["asking"], run: { actor: "nobody" }, to: () => "flight/work" },
  // engine/muster/status.py entry(): actor = "human" if phase == "failed" else "engine" if phase in ("requested", "stopping") else None. The phases are the ones engine/muster/stopping.py saves.
  { name: "Stop was asked", kinds: BOXED, run: { stop: { phase: "requested" }, actor: "engine" }, to: () => "flight/work" },
  { name: "Stop runs", kinds: BOXED, run: { stop: { phase: "stopping" }, actor: "engine" }, to: () => "flight/work" },
  { name: "Stop failed", kinds: BOXED, run: { stop: { phase: "failed" }, actor: "human" }, to: () => "needs/stuck" },
  { name: "Stop failed and an answer is being sent", kinds: BOXED, run: { ...sent("sending"), stop: { phase: "failed" }, actor: "human" }, to: () => "needs/stuck" },
  { name: "Stop ended", kinds: BOXED, run: { stop: { phase: "stopped" }, actor: null }, to: () => "done/done" },
  // engine/muster/states.py: the moves to stopped set run.json blocked (stopping.py), so a stopped run is in "blocked" too.
  { name: "Stop ended and the run is blocked", kinds: BOXED, run: { stop: { phase: "stopped" }, actor: null }, blocked: "launch failed", to: () => "done/done" },
  { name: "Stop came after the merge", kinds: BOXED, run: { stop: { phase: "merged" }, actor: null }, to: () => "done/done" },
];

// Rows whose status today says something false: none now. The tables above hold what the code gives, so the day such a row is fixed its own test fails:
// then change the row and take its line out here. A line is { kind, state, actor, today, why, modifier? }. today: the status it has now, written out, so a line that stays after the row changed fails. modifier: the row is wrong only with it.
export const DIFFERS = [];

// --- Table 2: a tap's life ---
// Where the tap of one form is. ran, refused and unknown are the three answers of a POST (answered and unanswered in app/logic.js); asks is the answer that asks first (a confirm).
export const TAP_STATES = ["idle", "pressed", "step", "asks", "ran", "refused", "unknown"];
// [step, from, to, the rule], one line for each thing that can happen to a tap. to null: the tap stays where it is, and nothing the person sees of it changes but what the rule says. "a step of this tap" is the server's progress text (step in app/taps.js).
const PENDING = ["pressed", "step"], ENDED = ["ran", "refused", "unknown"], REST = ["idle", "asks", ...ENDED];
export const TAP_STEPS = [
  ["press", ["idle", ...ENDED], "pressed", "The pressed button says its doing-word, and every button of the form is off."],
  ["press again", PENDING, null, "Refused: a button that is off sends nothing."],
  ["press the same answer elsewhere", PENDING, null, "Refused: a form that sends the same action for the same id, card or key is off too, and its same button says the same."],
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

// --- Table 2b: the life of a question that Home draws with its Reply forms ---
// open: it can be answered. sending: its answer is on its way. waits: it took the place of a question whose answer is on its way. delivered: its answer ran, and the page still draws it, because a refresh failed or another field holds the new data back.
export const QUESTION_STATES = ["open", "sending", "waits", "delivered"];
// [step, from, to, the rule], as TAP_STEPS. Its forms are off (inert) in each state but open.
export const QUESTION_STEPS = [
  ["send", ["open"], "sending", "Its choices and its free text are off, in each place."],
  ["send again", ["sending", "waits", "delivered"], null, "Refused: a form that is off sends nothing."],
  ["the answer: ran", ["sending"], "delivered", "It stays off, with no look of a tap."],
  ["the answer: ran", ["waits"], "open", "The answer was to the question before."],
  ["the answer: did not run", ["sending", "waits"], "open", "Refused, or no answer came: it can be sent again at once."],
  ["it is drawn anew", QUESTION_STATES, null, "Its row was closed and opened, or a draw made new nodes, on the same data."],
  ["the next question is drawn", ["open", "delivered"], "open", "New data came: another question of the same run can be answered."],
  ["the next question is drawn", ["sending"], "waits", "The server runs one answer to a run at a time."],
];

// --- Table 3: where the person is ---
// page: a list, or what covers it (Start work is a dialog over it, a track is a page of its own). view, repo (null: all repositories), group and needs are the address's. width and theme are the window's: they change no list. rail: the rail as it is drawn, icons only (slim) or full: the person's choice of the browser, or slim where the width forces it.
// shape: List or Floor as the address says it (null: it names none). offered: the Floor has room, so its switch is there. drawn: what Home draws. peek: a track is open beside it. width: the window in px: the full rail beside the Floor, the Floor with the narrow rail, the list alone, a phone.
export const WHERE = { page: ["list", "start", "track"], view: ["home", "backlog", "done"], repo: [null, "/r/a", "/r/b"], group: ["repo", "status"], needs: [false, true], shape: [null, "list", "floor"], drawn: ["list", "floor"], offered: [true, false], peek: [false, true], width: [2200, 1650, 1280, 820, 390], theme: ["light", "dark"], rail: ["full", "slim"] };
// [step, what it can change, the rule]. Whatever else changes is a fault. sel stands beside the table: the selected row, the first one drawn while the person selected none. An address that names no view can take the chosen one (shape) at any step that goes somewhere.
export const WHERE_STEPS = [
  ["pick a view", ["view", "needs", "q", "phase", "status", "runsIn", "pr", "offered", "drawn", "peek", "sel", "rail"], "The repository, grouping and List or Floor stay. View filters go away."],
  ["pick a repository", ["repo", "sel", "rail"], "On each view, and it stays when the view changes."],
  ["filter tracks", ["q", "phase", "status", "runsIn", "pr", "sel", "rail"], "Search on Home and Done. Other track filters belong to Home. The open tab stays."],
  ["clear filters", ["repo", "needs", "q", "phase", "status", "runsIn", "pr", "sel", "rail"], "Keep the grouping, List or Floor and the open tab."],
  ["switch the grouping", ["group"], "Repo or Status."],
  ["switch what needs me", ["view", "needs", "q", "offered", "drawn", "peek", "sel", "rail"], "From Backlog or Done it closes the peek and goes to Home with it on."],
  ["switch List or Floor", ["shape", "drawn", "rail"], "Only where the switch is drawn. The same tracks, the same selected row, the same typed text. This browser remembers it."],
  ["switch List or Floor and go Back", ["shape"], "One Back leads to the view that was drawn before, also from an address that named none."],
  ["another tab switches", [], "This page's address names its own view."],
  ["select a row", ["sel"], "The keys or a click."],
  ["open or close the peek", ["peek", "rail"], "The Floor stays under the peek; the list keeps it beside."],
  ["type in an open row", ["typed"], "The text is the row's, in the list and on the Floor."],
  ["resize", ["width", "offered", "drawn", "rail"], "The same list in another layout. A Floor that has no room is the list; its choice stays in the address."],
  ["flip the theme", ["theme"], "Kept for the browser, not in the address."],
  ["switch the rail", ["rail"], "Only where the button is drawn and the width does not force icons. Kept for the browser, not in the address."],
  ["open Start work", ["page"], "A dialog over the list."],
  ["open a track", ["page", "rail"], "A page of its own."],
  ["come back", ["page", "rail"], "From a dialog or a track, to the list as it was."],
  ["reload", [], "The address is the source, and the last list is kept for the tab."],
];
// What Home's data can be, and the empty state that each view then shows (null: rows). With a filter, and with "only what needs me", the words differ: states.test.js holds them.
export const WHERE_DATA = {
  "nothing read yet": { home: "loading", backlog: "loading", done: "loading" },
  "the first read failed": { home: "unreached", backlog: "unreached", done: "unreached" },
  "no repositories": { home: "norepos", backlog: "norepos", done: "norepos" },
  "the engine is down": { home: "engine", backlog: "noissues", done: "engine" },
  "the issues are loading": { home: null, backlog: "loading", done: "nodone" },
  "GitHub did not answer": { home: null, backlog: "unread", done: "nodone" },
  "one repository's issues failed": { home: null, backlog: null, done: "nodone" }, // that repository's heading says it
  "not known": { home: "unknown", backlog: "noissues", done: "unknown" }, // a source failed (countKnown is false)
  "nothing to show": { home: null, backlog: "noissues", done: "nodone" },
  rows: { home: null, backlog: null, done: null },
  "another machine cannot be read": { home: null, backlog: "noissues", done: "nodone" }, // this machine is read: the texts name it (partial)
  "only another machine has work": { home: null, backlog: "norepos", done: null }, // no repository here, rows of a machine
};

// --- Table 4: the Start work dialog ---
// What the dialog is, in this order: closed, a start on its way, what the last start said, else what is missing before it can start (need, from startSays in app/logic.js).
export const START_STATES = {
  closed: "The dialog is not on the screen.",
  loading: "What can be chosen in the picked repo is still on its way (need: load). The text can be typed, and the picked issue is drawn.",
  "open-empty": "Nothing says what to do (need: what). The button says so.",
  "open-ready": "Nothing is missing. The button says Start.",
  "issue-closed": "The picked issue is not in the list that was read (need: issue). Its plate says that it is not open now, and a tap on it lets it go.",
  "place-off": "The place that was picked is off now, or the wanted one was off and none was picked (need: place). It is drawn with its reason.",
  "kind-off": "The picked agent cannot start in the picked place (need: kind). It is drawn with its reason.",
  "picture-up": "A picture is still on its way to the server (need: up). Nothing else is missing.",
  "picture-bad": "A picture was not saved (need: bad). It shows why, and the person removes it.",
  starting: "The start is on its way.",
  refused: "Nothing ran. The reason stands beside the question it is about.",
  lost: "No answer came. It may have run.",
};
const OPEN = ["open-empty", "open-ready", "issue-closed", "place-off", "kind-off"], PICTURE = ["picture-up", "picture-bad"], SAID = ["refused", "lost"]; // PICTURE is not in OPEN: the walks with pictures pick no issue, place or agent, and no place and no issue changes in them, so those steps do not list these two
// [step, from, to, the rule]. Each line lists every state the step can start in and every state it can end in. A step that is refused changes nothing.
const ENDS = ["closed", "loading", "open-empty", "open-ready", ...PICTURE, "starting", ...SAID]; // where an upload can end: it can be a picture of another repo than the one on the screen
export const START_STEPS = [
  ["open", ["closed"], ["loading", "open-empty", "open-ready", "place-off", "kind-off", ...PICTURE], "From the top button, a repo's + or a Backlog row. That repo's (or issue's) typed text and its pictures are there again, and never another's. The place is the person's last one, else the repo's; when it is off none is picked. A remembered unavailable agent stays and blocks Start until another is picked."],
  ["the choices come", ["loading"], ["open-empty", "open-ready", "issue-closed", ...PICTURE], "The repo, the text, the pictures and the issue stay."],
  ["type", ["loading", ...OPEN, ...PICTURE, ...SAID], ["loading", ...OPEN, ...PICTURE, "lost"], "Only the text changes. A refusal goes, a lost answer stays."],
  ["pick an issue", ["loading", ...OPEN, ...SAID], ["loading", "open-empty", "open-ready", "place-off", "kind-off", "lost"], "The picked one again lets it go, also one that is closed. The text stays."],
  ["the picked issue closes", ["closed", "loading", "open-ready", "starting", ...SAID], ["closed", "loading", "open-ready", "starting", ...SAID], "GitHub changes. The next read marks the plate, and the issue is still the picked one: it never turns into other work without a tap of the person."],
  ["pick a repo", ["open-empty", "open-ready", ...PICTURE, ...SAID], ["open-empty", "open-ready", ...PICTURE, "lost"], "The text and the pictures go along, unless that repo has a kept text or picture of its own: then its own come, and these stay with their repo. The issue goes, and the other choices are the ones the person made last in that repo."],
  ["pick a place", ["open-empty", "open-ready", "place-off", "kind-off", ...SAID], ["open-empty", "open-ready", "kind-off", "lost"], "Refused for a place that is off. An explicitly picked agent stays, also when it is off there. Crossing into or out of Sandboxed updates an implicit agent to that access mode’s default."],
  ["pick an agent", ["open-empty", "open-ready", "place-off", "kind-off", ...SAID], ["open-empty", "open-ready", "place-off", "lost"], "Refused for an agent that is off there. Its model is its own default."],
  ["add a picture", ["loading", "open-empty", "open-ready", ...SAID], ["loading", "open-empty", "picture-up", "lost"], "It is there at once, on its way to the server, and nothing else changes; a picture alone does not say what to do. A refusal goes, a lost answer stays."],
  ["a picture is saved", ENDS, ENDS, "The upload ended. Only that picture changes, in the dialog that has it: when that one is closed, or another repo's is open or starting, the picture is saved when it opens again, and what is on the screen stays."],
  ["a picture is not saved", ENDS, ENDS, "The upload failed. As above, only that picture changes, in the dialog that has it. It stays there with its reason, and holds the start of that dialog until the person removes it."],
  ["remove a picture", ["loading", "open-empty", "open-ready", ...PICTURE, ...SAID], ["loading", "open-empty", "open-ready", "lost"], "Only that picture goes, also one that is still on its way. A refusal goes, a lost answer stays."],
  ["a place opens or closes", ["closed", "open-empty", "open-ready", "place-off", "kind-off", "starting", ...SAID], ["closed", "open-empty", "open-ready", "place-off", "kind-off", "starting", ...SAID], "The machine changes. The dialog knows it from its next read."],
  ["press Start", ["open-ready", ...SAID], ["starting"], "Refused while something is missing: then nothing is sent. Else it sends what is drawn as chosen."],
  ["the answer: ran", ["starting", "closed"], ["closed"], "The dialog closes, and the kept text and pictures of its repo (or issue) are done with."],
  ["the answer: refused", ["starting", "closed"], ["refused", "closed"], "Every typed and picked value is as before. What is offered is read again."],
  ["close, then open again", ["refused"], ["loading", "open-ready", "place-off", "kind-off"], "Directly after a refusal: the typed text and its pictures are there."],
  ["the answer: lost", ["starting", "closed"], ["lost", "closed"], "Every typed and picked value is as before."],
  ["close", ["loading", ...OPEN, ...PICTURE, ...SAID], ["closed"], "Refused while a start is on its way: it would look like a cancel."],
  ["go back", ["starting"], ["closed"], "The browser's Back. The start goes on, and its answer is only a toast."],
];

// --- Table 5: an open track ---
// where: only the list; the list with the track beside it (peek); the track alone (page). track: "a" and "b" are two rows with a track, "none" is a row that has none. tab: three of the six (each other one is as "plan"). wide: the window has room for a peek (PEEK_MIN).
// focus: in the list or in the text field of the open track. typed: the tracks whose text is kept. sel, acted and repo stand beside the table: the selected row, the row that the last key acted on, and the filter. stream: what holds a connection open. screen: what stands where the track is drawn (trackScreen).
export const TRACK = { where: ["list", "peek", "page"], track: [null, "none", "a", "b"], tab: [null, "overview", "chat", "plan"], wide: [true, false], focus: ["list", "field", "pane"], typed: ["", "a", "b", "ab"], stream: ["page", "page+chat"], screen: [null, "track", "none", "gone"] };
// [step, what it can change, the rule]. Whatever else changes is a fault.
const OPENS = ["where", "track", "tab", "stream", "screen"];
export const TRACK_STEPS = [
  ["Space", OPENS, "Opens the selected row's track, and closes it again. In a narrow window the same address is drawn as the page. A row with no track opens nothing."],
  ["click a title", [...OPENS, "sel", "focus"], "That row is the selected one, and its track opens; another one that was open goes."],
  ["j or k", ["sel", "track", "stream", "screen", "focus"], "From anywhere but a text field. The selection moves and the open peek goes with it, on the same tab."],
  ["Enter", ["acted"], "Acts on the selected row. In a text field it is the field's own key and acts on no row."],
  ["an arrow key", ["sel", "track", "stream", "screen"], "The arrows, Home, End and Page keys. In the list as j and k. After a click in the track they scroll it, and the selection stays."],
  ["click in the track", ["focus"], "The part that was clicked takes the focus: the keys that scroll are its own."],
  ["Escape", [...OPENS, "focus"], "Leaves the text field first. Then it closes the track."],
  ["open the full page", ["where"], "The same track on the same tab."],
  ["the way back", [...OPENS, "focus"], "From the page to the list it came from, with its filter and its grouping."],
  ["pick a tab", ["tab", "stream", "focus"], "The chat's stream opens with its tab, and stays while the track is open."],
  ["pick a repository", ["repo"], "The filter of the list. An open peek stays."],
  ["resize", ["wide", "where"], "The peek and the page are two drawings of one address."],
  ["reload", ["focus", "stream", "where", "acted"], "The address is the source. A chat whose tab is not the open one is not mounted again."],
  ["the track goes", ["screen", "stream", "focus", "sel"], "It was paused, merged or removed. The page says so, with a way back; it draws nothing old."],
  ["the track comes back", ["screen", "stream", "sel"], "The next data draws it again."],
  ["new data arrives", [], "Nothing that a person sees of the place or of what was typed changes."],
  ["type", ["typed", "focus"], "In the open track. The text is that track's."],
  ["send", ["typed", "focus"], "The POST ran: its text is done with."],
];
