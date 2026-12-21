# Stage 3c-forge, second part: nothing is typed into an agent's terminal from the forge side (the multiplexer files, Home and the records)

Goal: after this plan, with plan Stage 3c-engine already merged, no code path on the forge side types text or presses a key in an agent's terminal, apart from the starts and first prompts that "What still types" lists. On herdr TUI, forge starts every agent with `multiplexers/harness.py herdr-start` (plan C, `docs/plans/2026-12-21-herdr-start-helper.md`). It sends herdr's `layout.apply` on herdr's socket, so the agent is the pane's own program. Plan C's live probes (its record line `- Stage 3c-forge T3 …` in the design, which ends "start argument: claude=pass, pi=pass, omp=pass") showed that claude, pi and omp each take a first prompt given as the start argument (a plain line and a slash line). So every kind gets its first prompt as its start argument in the Herdr app, on herdr TUI and in Home, and no first prompt is typed. On Orca, claude, pi and omp keep Orca's own start, `orca agent launch --prompt` (the multiplexer's native feature; how Orca delivers that prompt is not documented and was not shown), and only a Codex has a typed start line, because Orca has no start by argument list (that line was not shown live on Orca: stage 3b-forge T10 ends partial for it); the engine's `orca.start_agent` keeps its typed `exec env …` start line for the same reason. The design records this in a short section, "What still types", and `hooks/multiplexers.test.sh` holds the forge side to exactly the allowed lines.

**Design:** `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`

Branch: `chore/remove-typed-input-forge`

Whole-feature verify: `bash scripts/test-engine.sh && node --test home/*.test.js && bash hooks/multiplexers.test.sh && bash hooks/track.test.sh && bash hooks/standards.test.sh && bash hooks/glossary.test.sh && python3 multiplexers/harness_test.py`

## What every task must know

- **Repository and order.** The repository is `/Users/jasonrosoff/Code/forge`. This branch starts from `main` after four plans have merged:
  - `docs/plans/2026-12-21-codex-by-server.md` (stage 3b engine, `feat/codex-by-server`);
  - `docs/plans/2026-12-21-codex-server-start-forge.md` (stage 3b forge side, `feat/codex-server-start-forge`, PR #831);
  - `docs/plans/2026-12-21-remove-typed-input.md` (Stage 3c-engine, `chore/remove-typed-input`);
  - `docs/plans/2026-12-21-herdr-start-helper.md` (plan C, Stage 3c-forge first part: `harness.py herdr-start` and the start-argument probes, `chore/herdr-start-helper`).

  First check that all four landed. If any of these checks fails, stop and report which plan has not landed:
  - `test -f multiplexers/codex-start.sh` (PR #831)
  - `grep -q '^- Stage 3b-forge T10 ' docs/decisions/2026-12-20-agent-inbox-no-typed-input.md` (PR #831's live line)
  - `grep -q '^- Stage 3c-engine T1 ' docs/decisions/2026-12-20-agent-inbox-no-typed-input.md` (Stage 3c-engine)
  - `! grep -q '^def prompt' engine/muster/multiplexers/tmux.py` (Stage 3c-engine's tmux task)
  - `grep -q '^## remove-typed-input-engine (PR #' docs/learnings.md` (Stage 3c-engine's last task)
  - `grep -q "def herdr_start" multiplexers/harness.py` (plan C's `herdr-start`)
  - `grep -q '^- Stage 3c-forge T3 ' docs/decisions/2026-12-20-agent-inbox-no-typed-input.md` (plan C's probes line)

  All seven held on `main` at 2cc63f98 (2026-12-21), which has PR #831, #834 and #835. Read `AGENTS.md`. This plan changes nothing under `engine/`: it reads engine files only. This plan names code by function, test and phrase, never by line number. Every anchor, old phrase and test it cites was read on `main` at 2cc63f98. The review of 3b-forge (commit 5d107320) already corrected the Approve sentences of `AGENTS.md` and `home/AGENTS.md` and the Codex part of the Agent inbox bullet, so this plan no longer changes them.
- **Never trust a candidate list.** Every deletion step starts with the grep it names, which proves that no caller is left. If the grep shows a line the step did not expect, do not delete that name. Keep it, and add one line to the task's deviation record: "kept `<name>`: called by `<file>:<function>`".
- **Rules from `AGENTS.md`:**
  - The forge side and the engine never import each other.
  - Write the test first, run it, and see it fail.
  - Use `GLOSSARY.md` words. Say "run", never "card", in new prose. Say "multiplexer", never "host". Never say "mailbox". `bash hooks/glossary.test.sh <path>` checks one file.
- **Each task ends with the whole suite green:**
  - `bash scripts/test-engine.sh`
  - `node --test home/*.test.js`
  - `bash hooks/multiplexers.test.sh`, `bash hooks/track.test.sh`, `bash hooks/standards.test.sh`, `bash hooks/glossary.test.sh`, `bash hooks/session-start.test.sh`, `bash hooks/back-out.test.sh`
  - `node --test hooks/inbox.test.mjs`
- **What stays, because it is not typed input to an agent:**
  - The relay's `prompt` and `queue` (`engine/muster/multiplexers/relay.py`). These are ACP calls with no terminal (design `docs/decisions/2026-12-14-acp-relay.md`). Their dispatch stays in `track.reply` and `decisions._send`, behind a relay check.
  - Orca's start line (`orca.start_agent`'s `terminal send … --enter`), reached from `launcher.take_agent` and, for `muster analysis-start`, from `track.analysis_start`. Forge's own Orca starts: `orca agent launch` for claude, pi and omp, and the one Codex `orca terminal create --command` line.
  - Orca's startup-file helpers in `launcher` (`startup_path`, `startup_reference`, `verify_startup`, `publish_startup`, `startup_contract`, `check_startup`). After 3b, the startup reference is the Orca Codex start argument.
  - A person's own typing, including the live tests that stand in for that person.
- **Record line.** After each task's own commit, append one line at the end of `## Deviations` in the design and commit it alone as `Record stage 3c-forge task <N>`. `<N>` is the stage's record number, not this plan's task number, because plan C already wrote `T2` (`herdr-start`) and `T3` (the probes): Task 1 writes `T1`, Task 2 `T4`, Task 3 `T5`, Task 4 `T6`, Task 5 `T7`.

  `- Stage 3c-forge T<N> commit <short sha> — deviation: <what differed from this task's text, or none> — not fixed: <what is left, or none>`
- **Start-argument set.** Plan C's probes line, read with `grep '^- Stage 3c-forge T3 ' docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`, ends "start argument: claude=pass, pi=pass, omp=pass". So claude, pi and omp, like codex since 3b, all take their first prompt as their start argument, and no task keeps a typed first prompt for any kind. If that line no longer ends so when a task starts, stop and report it.
- **Live rules (Task 5 only):**
  - A Codex that `codex-start.sh` starts gets `--dangerously-bypass-hook-trust` (the human's decision of 2026-12-21; design line `- Stage 3b-forge hook trust`), so it shows no "Hooks need review". If that, a folder-trust dialog or any other dialog opens anyway, decline it with Esc (as in Task 5), record it, and go on; do not ask the human.
  - Run no herdr server except in a named session.
  - Never print an environment value.
  - Never change `~/.codex`.
  - Never run `herdr-app do <command>`.
- **Learnings followed** (`docs/learnings.md`):
  - "muster: agent-inbox": search skills and docs for typed routes, not only code.
  - "agent-inbox-claude": a fake world changes only after its callers.
  - "direct-start-herdr": walk every identity check when a tree changes; ask what a lookup answers when the thing is gone; repeat a live start case.
  - "direct-start-herdr-app": compare environments by key names only.
  - "codex-server-client": a socket path that exists is no proof of a live server.
- **Decisions followed:**
  - the human's decisions on the stage 3c reviews (2026-12-21): a stated feature is never cut (the herdr analysis start stays), one early live task decides each kind's start argument, and a send-back to a session that cannot take it waits instead of ending;
  - the design (six operations, origin, the three Codex conditions, Migration);
  - `docs/decisions/2026-12-16-codex-approve-from-home.md`;
  - `docs/decisions/2026-12-17-terminal-chat.md` (the chat gate);
  - `docs/decisions/2026-12-14-acp-relay.md`;
  - `docs/decisions/2026-11-29-symlink-proof.md` (skill copies).

## Task 1

**The gate: the three Codex conditions hold, and the design gets "What still types"**

- **Exists because:** the design deletes the typed Codex route only when conditions (a), (b) and (c) of **Each kind** hold. They are about the engine's Codex route, and the operations record proves them. The forge record, stage 3b-forge T10, ends "Result: partial — Orca is not shown (Orca does not know this worktree: selector_not_found)": Orca's own Codex start line was not shown live, which is a gap of that one start line, not of (a)-(c). So it does not gate the deletion, and "What still types" says it plainly.
- **Model:** haiku
- **Files:** `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`
- **Interfaces taken/given:**
  - Takes the two 3b records:
    - the operations record, which gates: `engine/tests/contract/inbox/README.md`, section `## Live proof, codex by its server` (3b engine T13; its one `Result:` line is `Result: pass`);
    - the forge record, which must exist: the design's one `- Stage 3b-forge T10 ` deviation line (it ends with the partial above).
  - Not gates: `engine/tests/contract/launch/codex-server-start.md` ends "Result: partial — a left server on tmux and Orca, where the pane goes with the screen": on tmux and Orca the server goes with its pane, so that case cannot occur there. The stage 3a record `## Live proof, codex client` ends `Result: partial` (allow not shown); 3b T13's approve case re-proved allow. The `- Stage 3b T13 ` line has no `Result:`; its "not fixed" items are listed under "Not shown" in the operations record. The `- Stage 3b-forge T10 ` line's partial (Orca not shown) is a gap of Orca's start line, recorded in "What still types".
  - Gives Tasks 2-5 leave to delete.
- **Steps:**
  1. Run the gate, from the repository root:

     ```bash
     ops=$(sed -n '/^## Live proof, codex by its server$/,/^## /p' engine/tests/contract/inbox/README.md | grep -E '^Result: ') &&
       test "$ops" = 'Result: pass' &&
       test "$(grep -c '^- Stage 3b-forge T10 ' docs/decisions/2026-12-20-agent-inbox-no-typed-input.md)" -eq 1
     ```

     It exits 0 when the operations section has exactly one `Result:` line and it is `Result: pass`, and the design has exactly one `- Stage 3b-forge T10 ` line (whatever its `Result:`). It held on `main` at 2cc63f98. If it exits 1 (the operations record is not `Result: pass`, or the T10 line is missing), stop the whole build, commit nothing, and report to the coordinator which record it is and what it says.
  2. Append this section after `## Open questions` and before `## Deviations`:

     ```markdown
     ## What still types

     After stage 3c no code of the engine or of the forge side types a message, a Stop or an answer into an agent's terminal, or presses a key there. What still types is a start, and a person:

     - **Orca's start line of an engine run.** The engine's `orca.start_agent` (also for `muster analysis-start`) types one `exec env …` line, the agent's start command, into a verified empty shell, and nothing after it. Orca has no start by argument list: `orca terminal create --command` "is typed into whatever shell the host started" (`orca terminal create --help`, Orca 1.4.316, 2026-12-21).
     - **Orca's start line of a Codex that forge starts.** `multiplexers/orca.md` starts a Codex with one `orca terminal create --command` line (`codex-start.sh`, so it has its own app-server), and nothing is typed after it. `hooks/multiplexers.test.sh` holds the forge side to that line (`ALLOWED_TYPED`). This line was not shown live on Orca: stage 3b-forge T10 ends "Result: partial — Orca is not shown (Orca does not know this worktree: selector_not_found)". claude, pi and omp start with Orca's own `orca agent launch --prompt`. How Orca delivers that prompt is not documented by Orca: its help says only "Prompt text for agent-backed commands" (`orca agent launch --help`, Orca 1.4.316), and it was not shown here. It is Orca's own start, kept because the repository prefers the multiplexer's native start. The ask upstream: a start by argument list (`orca terminal create -- <argv>`, as `hc run -- <argv>` and herdr's `layout.apply` give), after which both start lines go, and how `orca agent launch --prompt` delivers its prompt.
     - **A person's own typing.** A person may type in any pane at any time. The live tests stand in for that person where a case needs it (`multiplexers/pairs_live.py` `type` and `answer`, the `/new` step of `engine/tests/test_codex_by_server_live.py`).

     Every other start makes the agent the terminal's own program (tmux `new-session`, `hc run -- <argv>` and `herdr-app do space.new --argv`, herdr `layout.apply` through the engine, `muster analysis-start` or `multiplexers/harness.py herdr-start`), and every message, Stop and Approve goes by the agent's inbox (claude, pi, omp) or its own app-server (codex). Every first prompt in the Herdr app and on herdr TUI is the start argument: stage 3c-forge T3 showed it for claude, pi and omp ("start argument: claude=pass, pi=pass, omp=pass").

     The typed Codex route went under the three conditions of **Each kind**: (a) the client's allow-list, `engine/tests/test_codex_server.py` (`test_every_request_the_client_can_send_keeps_to_the_allow_list`, `test_no_key_outside_the_table_can_be_built`, `test_the_client_has_six_operations_with_explicit_arguments`); (b) the role wall after each operation through the engine's own launch, `engine/tests/contract/inbox/README.md` "## Live proof, codex by its server" (stage 3b T13, over the stage 3a rig's "## Live proof, codex client"); (c) pane close, server death and a replacement session, each alone, in the same section (`engine/tests/test_codex_by_server_live.py` `test_each_part_dies_alone`). That record ends `Result: pass`. For a Codex that forge starts, see stage 3b-forge T10 (its deviation line); it ends `Result: partial` because Orca was not shown.
     ```

  3. Run `bash hooks/glossary.test.sh docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`. Commit as "The design says what still types", then write the record line.

**Verify:** `grep -qx '## What still types' docs/decisions/2026-12-20-agent-inbox-no-typed-input.md && test "$(sed -n '/^## Live proof, codex by its server$/,/^## /p' engine/tests/contract/inbox/README.md | grep -E '^Result: ')" = 'Result: pass'`

## Task 2

**Every multiplexer file starts agents with nothing typed, and a test keeps it so**

- **Exists because:**
  - `multiplexers/herdr.md` starts claude, pi and omp with `herdr agent start`, types their brief with `herdr agent prompt`, exits an agent with `herdr agent send-keys ctrl+d`, and starts reviewers with `herdr pane run` plus `herdr agent prompt`. 3b-forge's Codex line there is a typed `herdr pane run`.
  - `multiplexers/herdr-app.md` gives claude, pi and omp their task with `--task`, which hc types after start, and its One check types `hc send <terminal> "claude --continue"`.
  - `engine/skills/coordinate/SKILL.md` no longer types after plan Stage 3c-engine (its Task 7 took the typed lines out and checked them against the `TYPED` pattern below), but nothing keeps it so.
  - Nothing fails when a typed command comes back.
- **Not changed:** `multiplexers/orca.md`. claude, pi and omp keep `orca agent launch --prompt`, Orca's own start (the repository's rule: the multiplexer's native feature first; how Orca delivers that prompt is not documented, design "What still types"); only Codex has the typed `orca terminal create --command` line, as 3b-forge wrote it, and that line is `ALLOWED_TYPED`'s first entry.
- **Model:** sonnet
- **Files:**
  - `multiplexers/herdr.md`, `multiplexers/herdr-app.md`
  - `hooks/multiplexers.test.sh`, `home/contract.test.js`
- **Interfaces taken/given:**
  - Takes `harness.py herdr-start` (plan C; the `- Stage 3c-forge T2 ` line), `muster analysis-start` on herdr (plan Stage 3c-engine's Task 6), `track.message` for every kind (3b T10), and the start-argument set (plan C's `- Stage 3c-forge T3 ` line: all three kinds passed; "What every task must know").
  - Gives:
    - every herdr TUI start through `herdr-start`, with nothing typed into a shell; the first prompt is the start argument for every kind;
    - every Herdr app start from /forge:plan and /forge:start with the first prompt as the argv's last element after `"--"` for every kind, with no `--task`;
  - Keeps the phrases that `home/contract.test.js` and 3b's checks read: `codex-start.sh" codex --dangerously-bypass-approvals-and-sandbox` (in orca.md and herdr.md), "pi line maps the build-model answer", "codex line maps the build-model answer", "`<kind>-models:` line, as the skill says", in herdr-app.md the argv JSON of claude, pi and codex exactly as `engine/tests/contract/agents.json` gives it (`home/contract.test.js`, the agents test: e.g. `["claude","--model","<chosen-build-model>"]`, so the brief's `"--"` and prompt are added after that JSON in the text, not inside it), and in orca.md: `` add `--model <resolved-model>` for claude, pi or omp ``, `` with no resolved model, omit `--model` ``, "same model" and each kind in backticks in `### Agent`.
  - The answer to the brief's question: after this task no herdr file uses `herdr agent start` for any kind. Its help needs "an existing pane at an interactive shell prompt", so it writes into a shell, and it runs only the canonical executable. No herdr file uses `herdr agent prompt` either.
- **Steps, test first:**
  1. Check the start-argument set: `grep '^- Stage 3c-forge T3 ' docs/decisions/2026-12-20-agent-inbox-no-typed-input.md` must end "start argument: claude=pass, pi=pass, omp=pass" (it did on `main` at 2cc63f98). Else stop and report it.
  2. In `hooks/multiplexers.test.sh`, before the `PYTHONDONTWRITEBYTECODE=1 python3 multiplexers/tmux_test.py` line, add the block below. Its one `ALLOWED_TYPED` entry is orca.md's Codex line byte for byte (3b-forge's text, line 39 of `multiplexers/orca.md` on `main` at 2cc63f98; the /forge:start variant there is prose, not a second line). No first-prompt line is allowed: every kind passed plan C's probes.

     The block (`{ grep … || true; }`: under `set -euo pipefail` a grep that finds nothing must not end the script; `${ALLOWED_TYPED[@]+…}` keeps `set -u` quiet on an empty list):

     ```bash
     # Nothing types into an agent's terminal (design docs/decisions/2026-12-20-agent-inbox-no-typed-input.md, "What still
     # types"). ALLOWED_TYPED holds exactly the one line that may: Orca's Codex start line. "One check" lines are read-only and match nothing here. Orca's own
     # `orca agent launch --prompt` is Orca's start, not ours, and is not in TYPED. A person may still type in their own pane;
     # this checks only what an agent is told to run.
     TYPED='herdr agent (prompt|send-keys|start)|herdr pane (run|send-text|send-keys)|hc (send|keys|interrupt)( |`|$)|orca (terminal send|orchestration send)|orca terminal create [^`]*--command|tmux send-keys|herdr-app do [^`]*--task|herdr-app do terminal\.(send_key|paste|paste_image)'
     ALLOWED_TYPED=(
     '    orca terminal create --worktree "path:<checkout>" --command '"'"'sh "<plugin>/multiplexers/codex-start.sh" codex --dangerously-bypass-approvals-and-sandbox -- "Read .forge-brief.md in this folder, delete it, then follow it."'"'"' --json'
     )
     typed=$({ grep -nE -- "$TYPED" multiplexers/*.md engine/skills/coordinate/SKILL.md || true; } | while IFS= read -r hit; do
       for ok in "${ALLOWED_TYPED[@]+"${ALLOWED_TYPED[@]}"}"; do [ "${hit#*:*:}" = "$ok" ] && continue 2; done
       printf '%s\n' "$hit"
     done)
     [ -z "$typed" ] || fail "a command that types into an agent's terminal, outside ALLOWED_TYPED:
     $typed"
     for ok in "${ALLOWED_TYPED[@]+"${ALLOWED_TYPED[@]}"}"; do
       [ "$(cat multiplexers/*.md | grep -cxF -- "$ok" || true)" = 1 ] || fail "an allowed start line is not in multiplexers/*.md exactly once: $ok"
     done
     # hc types notes about a child into its parent agent unless told not to (hc run --help: --no-notify).
     if grep -nE 'hc run ' multiplexers/*.md engine/skills/coordinate/SKILL.md | grep -vE -- '--no-notify|--no-parent'; then
       fail "an hc run above lets hc type notes into its parent agent: add --no-notify"
     fi
     grep -qF -- 'harness.py herdr-start' multiplexers/herdr.md || fail "multiplexers/herdr.md: agents start with harness.py herdr-start"
     ```

     Run the test: it fails on herdr.md (lines 23, 25 and 57 on `main` at 2cc63f98) and herdr-app.md (25, 27 and 51), and not on orca.md (its line 39 is the allowed line) or the coordinate skill (plan Stage 3c-engine took the skill's typed lines out). Its `hc run` check passes as it is: herdr-app.md's one `hc run` has `--no-notify` and the skill's has `--no-parent`. (On `main` at 2cc63f98 the `TYPED` pattern hits exactly those six lines and orca.md:39.)
  3. In `herdr.md` `### Agent`, keep the first paragraph ("Read the current kind…"). Replace everything up to "For the dispatch log" with the text below. The text to write is shown after `> `; write it without the `> `.

     > Every agent starts in a new tab of the workspace with `python3 <plugin>/multiplexers/harness.py herdr-start <workspace-id> <checkout> build-<slug> -- <agent> -- "<first prompt>"`. The agent is the pane's own program (herdr's `layout.apply`), and its first prompt is its start argument: nothing is typed into a shell or to the agent. It prints the pane id. Exit 1 prints `start refused: <reason>`: nothing was made, so tell the human. Exit 2 prints `start uncertain: …`: the tab may exist, so look with `herdr pane list --workspace <workspace-id>` and never start again on a guess. The new tab stays unfocused: the agent is in the tab labelled `build-<slug>`, and the shell pane that `herdr worktree create` made stays as it is and closes with the workspace.
     >
     > `<agent>` by kind:
     > - **claude** → `claude --model <chosen-build-model>`.
     > - **pi** → `pi --model <build model>` when the pi line maps the build-model answer, else `pi --provider "$PI_PROVIDER" --model "$PI_MODEL"`, requiring both non-empty.
     > - **codex** → `sh "<plugin>/multiplexers/codex-start.sh" codex --dangerously-bypass-approvals-and-sandbox`: Codex's own sandbox off, as in the desktop app, and an app-server of its own, so a message reaches it with nothing typed. Add `-m <build model>` when the codex line maps the build-model answer.
     > - **omp** → `omp --model <build model>` when the omp line maps it, else `omp`.
     > - **Any other kind** → do not dispatch; say why and offer to work in this session.
     >
     > The pi, codex or omp line is the dev-loop file's `<kind>-models:` line, as the skill says. `<build model>` is the model the line gives the build-model answer.
     >
     > From /forge:plan: write the brief to `<checkout>/.forge-brief.md`. The first prompt is `Read .forge-brief.md in this folder, delete it, then follow it.`
     >
     > From /forge:start (no model): write the `<start>` line to `$P/.forge-start.txt` with your file tool. `<agent>` gets no model flag, and the first prompt is `"$(cat "$P/.forge-start.txt")"`. Once `herdr agent get <pane-id>` names the agent, remove `$P/.forge-start.txt`.

     For the dispatch log: the workspace id and the pane id that `herdr-start` printed.

  4. `herdr.md` `## Reviewers`: replace the paragraph with the text below. `herdr tab close <tab_id>` is herdr's own close (`herdr tab close --help`, herdr 0.9.5); check the field names of `herdr tab list --workspace <ws-id>` once before you write them, and say what you found in the deviation line.

     > In herdr (`HERDR_ENV=1`), run reviewers as tabs so the human can watch the probing live. `TREE=$(git rev-parse --show-toplevel)`. For each reviewer `<n>`, write its brief to `$TREE/.review-<n>.md` with your file-writing tool (never as a shell argument: it carries `standard.md`, whose backticks a shell would run), then start it with `python3 <plugin>/multiplexers/harness.py herdr-start <ws-id> "$TREE" review-<n> -- <agent>`: one unfocused tab each, labelled `review-<n>`, and nothing is typed into a shell. Exit 1 or 2: as for the build agent above. `<agent>` follows your kind from `herdr agent get "$HERDR_PANE_ID"` at `.result.agent.agent`: **claude** `claude --model sonnet`, **codex** `sh "<plugin>/multiplexers/codex-start.sh" codex --dangerously-bypass-approvals-and-sandbox` (plus `-m <sonnet's model>` when mapped), **pi** `pi --model <sonnet's model>` when mapped, else `pi --provider "$PI_PROVIDER" --model "$PI_MODEL"` (both non-empty), **omp** `omp` (plus `--model <sonnet's model>` when mapped; mapped means the dev-loop file's `<kind>-models:` line gives `sonnet` a model, as the skill says); any other kind, or pi with neither, uses your harness's own subagent tool (the Agent tool in Claude Code, `spawn_agent` in Codex) with the same briefs.
     >
     > Every reviewer gets `-- "Read .review-<n>.md in this folder, delete it, then follow it."` after `<agent>`: its first prompt is its start argument, and nothing is typed to it.
     >
     > Then `herdr agent wait <pane-id> --until done --timeout 600000`, and read the final report with `herdr pane read <pane-id> --source recent --lines 100`. Once a reviewer's report is read, close its tab: `herdr tab list --workspace <ws-id>` names the tab labelled `review-<n>`, and `herdr tab close <tab-id>` closes it (only a tab you started). Outside herdr: Agent-tool fan-out (or the harness's own subagent tool, e.g. Codex `spawn_agent`) with the same briefs.

     No prose in herdr.md may name a command that matches `TYPED` outside the allowed lines. Say "herdr's own agent start" when you need to refer to it.

     `home/contract.test.js`, test "herdr review: the brief reaches the pane as a file, never as a shell argument": the assertion on `herdr agent prompt <pane-id> "Read <TREE>/.review-<n>.md, delete it, then follow it."` no longer holds (that line is gone): replace it with

     ```js
       assert.ok(adapter("herdr").includes('harness.py herdr-start <ws-id> "$TREE" review-<n> -- <agent>'));
       assert.ok(adapter("herdr").includes('-- "Read .review-<n>.md in this folder, delete it, then follow it."'));
     ```

  5. In `herdr-app.md` `### Agent`:
     - From /forge:plan, the paragraph that begins "Write the brief to `<path>/.forge-brief.md`" becomes: "Write the brief to `<path>/.forge-brief.md`, with the return address and the report rules from **Return address** below." Then:
       - "For every kind, the argv JSON ends with `"--","Read .forge-brief.md in this folder, delete it, then follow it."`, the first prompt, which the agent takes as its start argument, and the command is `herdr-app do space.new --name "<title>" --folder "<path>" --argv '<argv-json>'`, with no `--task`. Nothing is typed to it." (The argv JSON of each kind stays exactly as the list above gives it; the `"--"` and the prompt are added after it. Codex's list entry already ends so.) Codex's existing sentence ("For codex, run the same command without `--task`: …") folds into this one.
       - Then: "It prints `{"space":…,"tab":…,"terminal":…}`; keep `space` and `terminal`.".
     - From /forge:start, keep the heredoc for `TASK` and the kind list's argv, then:
       - for claude, pi and omp, the argv with `"--"` and the task last, made with jq, replacing the line `herdr-app do space.new --folder "$P" --argv '<argv>' --task "$TASK"`: claude `ARGV=$(jq -cn --arg t "$TASK" '["claude","--",$t]')`; pi `ARGV=$(jq -cn --arg p "<PI_PROVIDER>" --arg m "<PI_MODEL>" --arg t "$TASK" '["pi","--provider",$p,"--model",$m,"--",$t]')`; omp `ARGV=$(jq -cn --arg t "$TASK" '["omp","--",$t]')`; then `herdr-app do space.new --folder "$P" --argv "$ARGV"`, with no `--task`. codex as 3b wrote it.
     - In `## One check`, replace "offer to resume it in that shell — with the build session's own agent: `hc send <terminal> "claude --continue"` for Claude, …" up to the end of that sentence with:

       > give the human the line that resumes it, for them to type in that shell themselves: `claude --continue` for Claude, `codex --no-daemon --dangerously-bypass-approvals-and-sandbox resume --last` for Codex (a Codex resumed so has no app-server of its own), `pi --continue` for pi, `omp --continue` for omp (the shell's folder is the worktree, so it picks up that session; the original report-back instruction is in it). Never type it into the terminal yourself.
  6. Check every herdr and hc command you wrote against `--help`. Run the Verify and the whole suite. Commit as "Multiplexer files type nothing into an agent", then write the record line.

**Verify:** `bash hooks/multiplexers.test.sh && node --test home/contract.test.js && bash hooks/standards.test.sh`

## Task 3

**Home's Start work gives claude, pi and omp their task as the start argument**

- **Exists because:** after 3b-forge, `home/herdr-app.js` `open` passes `--task` for every kind but Codex, and hc types that task into the agent after start. Plan C's probes (the `- Stage 3c-forge T3 ` line, "start argument: claude=pass, pi=pass, omp=pass") showed that claude, pi and omp each take a start argument (a plain line and a slash line such as `/forge:start #1`). `home/AGENTS.md` still says Orca's interrupt is `orca terminal send --interrupt`, that a tap for a "dialog" that changed answers nothing, and that only a Codex takes its task as its last argument (its Approve sentence was corrected by the 3b-forge review).
- **Model:** haiku
- **Files:** `home/herdr-app.js`, `home/herdr-app.test.js`, `home/AGENTS.md`
- **Interfaces taken/given:**
  - Takes the start-argument set (plan C's `- Stage 3c-forge T3 ` line: claude, pi and omp passed).
  - `open({ folder, argv, task })`: for codex `--argv` of `["sh", START, ...argv, ...first]` (3b); for claude, pi and omp (by `argv[0]`'s last path part) `--argv` of `[...argv, ...first]` and no `--task`; for any other kind `--argv` of `argv` and `--task`, as before. `first` is 3b's `["--", task]` (or `[]` with no task).
  - `kinds()`, `fake.js` and `start.test.js` do not change: the fake records `openAgent` before `open`.
  - Before a change to a command line in `herdr-app.js`, check it against `herdr-app commands` and `hc --help` (`home/AGENTS.md`): `space.new` and `tab.new` take `argv` and `task`, each optional, so `--argv` with no `--task` is a valid call.
- **Steps, test first:**
  1. In `home/herdr-app.test.js` `test("open", …)`:
     - The first expectation (`open({ folder: "/w", argv: ["claude"], task: "/forge:start #1" })`) becomes `["herdr-app", "do", "space.new", "--folder", "/w", "--argv", '["claude","--","/forge:start #1"]', "--focus", "false"]`.
     - Add, for pi and for omp: `open({ folder: "/w", argv: ["pi"], task: "/skill:start #1" })` sends `["herdr-app", "do", "space.new", "--folder", "/w", "--argv", '["pi","--","/skill:start #1"]', "--focus", "false"]`, and the same with `omp`.
     - The last case (`const task = 'a "q" $(x)\nb'`, `argv: []`) keeps `--task`: an empty argv is no known kind. Add the same task with `argv: ["claude"]` and `assert.deepEqual(JSON.parse(f.calls.at(-1)[f.calls.at(-1).indexOf("--argv") + 1]), ["claude", "--", task]);` and `assert.ok(!f.calls.at(-1).includes("--task"));`.

     Run `node --test home/herdr-app.test.js` and see it fail.
  2. In `home/herdr-app.js`:
     - Below the `START` constant, add `const START_ARG = new Set(["claude", "pi", "omp"]);` and the comment `// The kinds whose start argument stage 3c-forge T3 showed (design docs/decisions/2026-12-20-agent-inbox-no-typed-input.md); any other kind still gets --task.`
     - In `open`, replace 3b's `tail` ternary with:

       ```js
             // A Codex (through codex-start.sh, its own app-server) and a kind in START_ARG take their task as their start
             // argument after "--": nothing is typed to them, and a task that starts with "-" is not read as an option.
             const own = START_ARG.has(argv[0]?.split("/").pop());
             const tail = codex || own
               ? ["--argv", JSON.stringify([...(codex ? ["sh", START] : []), ...argv, ...first]), "--focus", "false"]
               : ["--argv", JSON.stringify(argv), "--task", task, "--focus", "false"];
       ```

  3. In `home/AGENTS.md` (each old text appears once there on `main` at 2cc63f98):
     - Replace "Orca has `muster interrupt` for Claude (`orca terminal send --interrupt`); `herdr-core` is the only multiplexer whose interrupt waits until it saw the turn stop." with "Every kind stops by its inbox or, for Codex, its own app-server; nothing is pressed in a terminal."
     - Replace "a tap for a dialog that changed answers nothing" with "a tap for a request that changed answers nothing". (The Approve sentence before it already says "answers through the agent's own app-server, with no key pressed": the 3b-forge review wrote it; leave it.)
     - Replace 3b's sentence, exactly "A Codex opens through `multiplexers/codex-start.sh` (its own Codex app-server, so Send reaches it with no typed input), and its task is its last argument, after `--`, not `--task` (`open` in `herdr-app.js`)." (find it with `grep -nF 'and its task is its last argument' home/AGENTS.md`), with: "A Codex opens through `multiplexers/codex-start.sh` (its own Codex app-server, so Send reaches it with no typed input). A Codex, claude, pi or omp agent takes its task as its last argument, after `--`, not `--task` (`open` in `herdr-app.js`; design, What still types)."
  4. Run `node --test home/*.test.js`. Commit as "Home gives claude, pi and omp their task as the start argument", then write the record line.

**Verify:** `node --test home/herdr-app.test.js && node --test home/*.test.js`

## Task 4

**`AGENTS.md` and Home's hint stop saying an agent is typed to**

- **Exists because:** `AGENTS.md` and Home still describe typing:
  - `AGENTS.md`: the engine paragraph (the chat gate for lines and Stop), the `hooks/track.sh` bullet ("never types into a later agent"), the Orca adapter bullet ("bounded receipt wait", "one guarded send each"), and the tmux bullet ("a message to a running tmux Codex agent (queue) refuses"); the Agent inbox bullet says nothing yet about what still types. (Approve's "presses one key" and the Agent inbox bullet's "Codex keeps its typed routes until stage 3" were corrected by the 3b-forge review, commit 5d107320.)
  - code: Home's visible hint "It is typed into the terminal when this turn ends." and its comments (`home/model.js`).
- **Model:** sonnet
- **Files:** `AGENTS.md`, `home/model.js`, `home/chat-page.test.js`
- **Interfaces taken/given:** describes Tasks 1-3, plan C (`herdr-start` and the probes; the `- Stage 3c-forge T2 ` and `T3 ` lines) and plan Stage 3c-engine. Every old phrase below was found once on `main` at 2cc63f98. Find each sentence by its old words (`grep -nF`). If the old words are gone, write what this stage made true and leave a person's typing, Orca's start line and history. Read `home/AGENTS.md` before the change to `home/model.js`.
- **Steps:**
  1. Run the grep below and list every hit:

     `grep -nE 'typed|types into|type into|press(es)? (one|a|the) key|stop key|guarded send|send-keys|agent prompt|hc send|terminal send|wait-submit|queue\)|accepted queue|gate.json. there has a pass' AGENTS.md`
  2. `AGENTS.md`:
     - In the engine paragraph, "`muster reply` keeps a message's lines and `muster interrupt` stops a turn only where `gate.json` there has a pass (a claude, pi or omp agent takes both by its inbox, not by typed text or a key)" becomes "`muster reply` and `muster interrupt` reach the agent by its inbox (claude, pi, omp) or its own app-server (codex), never by its terminal".
     - In the `hooks/track.sh` bullet, "so `muster reply` never types into a later agent in the same pane" becomes "so `muster reply` never reaches a later agent in the same pane". (Its Approve sentence already says "answers through the agent's own app-server … no key is pressed": leave it.)
     - In the Orca adapter bullet, the sentence exactly "The private startup file and bounded receipt wait passed all four live Codex normal and interrupted-recovery cases (plain and role), with one guarded send each, matching receipt, challenge, Stop and cleanup." (it ends at that full stop; the sentence after it, "Earlier normal role delivery-unknown …", stays) becomes "The private startup file passed all four live Codex normal and interrupted-recovery cases (plain and role) when the brief was still typed; since stage 3b the startup reference is the Codex screen's start argument, and nothing is typed after Orca's start line."
     - The Agent inbox bullet (it begins "Agent inbox: no running agent takes typed terminal input from forge or muster (Codex takes messages through its own app-server, below)") keeps its text; add at the end of that bullet: "Nothing types into an agent's terminal except Orca's start lines, which the design's "What still types" lists; `bash hooks/multiplexers.test.sh` fails on a typed command in a multiplexer file or the coordinate skill, and on herdr every forge start is `multiplexers/harness.py herdr-start`."
     - In the tmux bullet, "and a message to a running tmux Codex agent (queue) refuses; one to claude, pi or omp goes by the inbox" becomes "and a message to a running agent goes by its inbox (claude, pi, omp) or its own app-server (codex); nothing is typed".
  3. Run the step 1 grep again. What is left must be a person's typing, Orca's start line or history. List the keepers in the deviation line.
  4. Home's hint and comments. Find them with `grep -nE 'typed into|typed\b|type into|types into|Esc in the terminal|agent prompt --wait|hc send. types' home/model.js`, and change:
     - `home/model.js`, `termControls`'s hint "It is typed into the terminal when this turn ends." → "It reaches the agent when this turn ends."; `grep -rn 'typed into the terminal when this turn ends' home` shows the two expectations in `home/chat-page.test.js` (the `placeholder=` and `data-ph=` lines), which change to the new words. The comment above `replyArgv` "the human's text, typed into the terminal of a Full access run's agent" → "the human's text, sent to a Full access run's agent by its inbox or its own app-server", and the comment above `interruptArgv` "one Esc in the terminal of a chat's agent" → "a Stop of the chat's agent's turn, by its inbox or its own app-server". "A typed note" (`model.js`, a person's note) stays.
  5. Run `bash hooks/glossary.test.sh AGENTS.md`, `node --test home/*.test.js` and the whole suite. Commit as "AGENTS.md and Home: nothing is typed to an agent", then write the record line; its deviation part lists the keepers of step 3.

**Verify:** `bash hooks/glossary.test.sh && node --test home/chat-page.test.js && ! grep -nE 'Types the human|stop key|press the key|one key in its terminal|only Codex is typed|herdr .agent prompt|keeps its typed routes|Only Codex keeps typed|guarded send|presses one key|typed into the terminal when this turn ends' AGENTS.md home/model.js`

## Task 5

**Live proof: a Codex started through `herdr-start` on herdr TUI sees herdr's own variables and reports with nothing typed; one Orca attempt; then the records**

- **Exists because:** `layout.apply` with forge's wrapper argv and `codex-start.sh` has not been shown live from the forge side. Unit tests cannot show:
  - that herdr names a Codex in such a pane `codex`;
  - that its server is the screen's child;
  - that `harness.py report` reaches it;
  - that a pane `layout.apply` made has herdr's own per-pane variables (`HERDR_ENV`, `HERDR_PANE_ID`, …), which `hooks/track.sh`, `herdr.md`'s Detect and `## Track` read. `herdr-start` (plan C) sets no `env`; `engine/tests/test_herdr_direct_live.py` suggests herdr gives them, but no case showed it from the forge side. Without them an agent started this way sees no multiplexer: it cannot bind its track or dispatch reviewers, and no test notices.
  - Orca's one typed Codex start line (multiplexers/orca.md) was not shown live: stage 3b-forge T10 ends "Orca is not shown (Orca does not know this worktree: selector_not_found)". Step 5 tries it once where Orca already knows a scratch folder.
- **Model:** sonnet
- **Files:** `docs/learnings.md`, `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md` (deviation lines), and the pull request body
- **Interfaces taken/given:** takes plan C's `herdr-start` (the `- Stage 3c-forge T2 ` line), Task 2 (`TYPED`), plan C's `- Stage 3c-forge T3 ` line, and 3b-forge's `codex-start.sh` and `harness.py address|report`. Gives the PR's live proof and `Result:` line.
- **Names:**
  - `S=$(mktemp -d /tmp/fx3c.XXXXXX) && chmod 700 "$S"`, written out literally wherever `<S>` stands below.
  - `<random>` = `$(printf %s "$S" | shasum | cut -c1-6)`.
  - `<worktree>` = `git rev-parse --show-toplevel`.
  - `<model>` = the `sonnet=` entry of `codex-models:` in `bash hooks/dev-loop.sh`'s output. With none, pass no `-m`.
- **Rules:**
  - Only `$S`, these names and, for step 5 only, the scratch folder `<O>` Orca already lists. Never print an environment value.
  - Never answer a dialog except to decline it. `codex-start.sh` gives each Codex here `--dangerously-bypass-hook-trust`, so "Hooks need review" is not expected. If it, a trust dialog or any other dialog opens anyway, decline any dialog with Esc — on herdr the person stand-in's one press, `herdr --session fx3c-<random> agent send-keys <pane> esc` — record the press and the dialog, and go on; do not ask the human. A check that the dialog kept from running is "not shown: <dialog>".
  - Never change `~/.codex`; record what the run left there (thread count).
  - At most two attempts per case.
  - On any ownership surprise, print the whole process tree (`ps -ww -o pid,ppid,pgid,args`).
- **Steps:**
  1. **Session.**
     - Save `herdr session list` as before.txt in `$S`.
     - Run `tmux -L fx3c<random> -f /dev/null new-session -d 'env -u HERDR_ENV herdr --session fx3c-<random>'`.
     - `herdr --session fx3c-<random> status server --json` must name a socket under `~/.config/herdr/sessions/fx3c-<random>/`. If it does not, stop and record "herdr: not shown".
     - Take the workspace id from `herdr --session fx3c-<random> workspace list`.
  2. **Scripts.**
     - For `d` and `w`, write `$S/<x>.sh`:

       ```sh
       export PATH="<S>/bin:$PATH"
       unset MUSTER_PANE
       cd "<S>/<x>"
       exec sh "<worktree>/multiplexers/codex-start.sh" codex --no-daemon --dangerously-bypass-approvals-and-sandbox <-m <model> for d> -- "$(cat "<S>/<x>.prompt")"
       ```

     - Dispatcher prompt (`$S/d.prompt`), written with your file tool, with `<S>`, `<random>` and `<worktree>` written out:

       ```text
       Run these three lines in your shell tool, one at a time, and print nothing else:
       for n in HERDR_ENV HERDR_PANE_ID HERDR_TAB_ID HERDR_WORKSPACE_ID; do eval "[ -n \"\${$n:-}\" ]" && echo "$n"; done > <S>/env-names.txt || true
       herdr --session fx3c-<random> agent get "$HERDR_PANE_ID" > <S>/self.json
       python3 <worktree>/multiplexers/harness.py address codex > <S>/address.json
       Then wait. When a line that starts with a slug and a colon arrives, reply with exactly ACK-<the slug reversed>-<the outcome word>.
       ```

       The first line prints only the names of those four variables that are set, never a value (`[ -n "${HERDR_PANE_ID:-}" ]` for each name in turn).
     - Make `$S/d`, `$S/w` and `$S/bin` (empty).
  3. **Dispatcher.**
     - Run `python3 <worktree>/multiplexers/harness.py herdr-start --session fx3c-<random> <ws> <S>/d fx3c-d -- sh <S>/d.sh`, and keep the pane id it prints.
     - `herdr --session fx3c-<random> agent get <pane>` must name `codex` at `.result.agent.agent`. Wait up to 60 s, reading again every 2 s.
     - `ps -ww -o pid,ppid,pgid,args` must show the wrapper `/bin/zsh -lic …` as the parent of the Codex screen, and `codex app-server … --listen unix:///tmp/fcx.…/s` as the screen's child. There must be no `--no-daemon` on the screen's line, and `--dangerously-bypass-hook-trust` must be on it exactly once (`codex-start.sh` adds it).
     - Wait up to 120 s, every 2 s, until `$S/address.json` holds one JSON object (`python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$S/address.json"` exits 0) and `$S/self.json` is not empty. The address reaches the test by this file, never by reading the screen (`herdr pane read` wraps it at the screen's width).
     - **herdr's variables.** `$S/env-names.txt` holds names only; copy it into the record as it is. `grep -qx HERDR_ENV "$S/env-names.txt" && grep -qx HERDR_PANE_ID "$S/env-names.txt"` must pass, and `jq -e --arg p <pane> '.result.agent.pane_id == $p and .result.agent.agent == "codex"' "$S/self.json" >/dev/null` must exit 0 (the agent's own `herdr agent get "$HERDR_PANE_ID"` names itself). If `HERDR_ENV` or `HERDR_PANE_ID` is missing, or the agent names another pane: do steps 6 and 7 (end and clean up), then STOP the build and report it blocked to the coordinator: "herdr-start starts agents that see no multiplexer: <the names that were set>". Commit nothing more.
  4. **Worker.**
     - `$S/w.prompt` asks it to run once, in its shell tool, `python3 <worktree>/multiplexers/harness.py report "$(cat <S>/address.json)" 'fx3c: done — PR #1 https://example.invalid/pr/1 | suite 0 OK | not fixed: none | needs human: none'` and then stop.
     - Start it with `herdr-start … fx3c-w -- sh <S>/w.sh`.
     - It passes when the worker printed `report queued`, and the dispatcher's screen shows that line once and `ACK-c3xf-done`.
  5. **Orca, one attempt.** Only when `orca status --json` exits 0 and `orca worktree list --json` lists a checkout that is a scratch folder (not a repository checkout with work in it) Orca already knows; Orca's help (Orca 1.4.316) has both commands. Never register a worktree or folder in Orca, and never change Orca's settings. Else record "Orca: not shown — <Orca's message, or "no scratch folder in Orca's list">" and go on.
     - In that folder `<O>`, write `<O>/.forge-brief.md` with your file tool: "Run once, in your shell tool: `python3 <worktree>/multiplexers/harness.py address codex > <S>/orca-address.json`. Then stop."
     - Run multiplexers/orca.md's Codex line exactly, with `<checkout>` = `<O>` and `<plugin>` = `<worktree>`: `orca terminal create --worktree "path:<O>" --command 'sh "<worktree>/multiplexers/codex-start.sh" codex --dangerously-bypass-approvals-and-sandbox -- "Read .forge-brief.md in this folder, delete it, then follow it."' --json`, and keep the terminal handle it prints.
     - It passes when `orca terminal list --json` shows that terminal, `ps -ww -o pid,ppid,pgid,args` shows a `codex app-server … --listen unix:///tmp/fcx.…/s` as the child of that Codex screen, and within 120 s `<S>/orca-address.json` holds one JSON object (the address of kind `codex`).
     - Close only that terminal: `orca terminal close --terminal <handle>`. Remove `<O>/.forge-brief.md` if it is still there.
     - Record "Orca: shown" or "Orca: not shown — <why>". When shown, change the design's "What still types" sentence "This line was not shown live on Orca: …" to "This line was shown live on Orca in stage 3c-forge T7." in this task's commit.
  6. **Nothing typed.** List every command this task ran, in the record. None matches Task 2's `TYPED` pattern, apart from a recorded Esc decline and step 5's Orca start line (`ALLOWED_TYPED`'s one line).
  7. **End.**
     - Before the stop, keep the `fcx` folders from `ps` (the Orca one too).
     - Run `herdr session stop fx3c-<random>`, `herdr session delete fx3c-<random>` and `tmux -L fx3c<random> kill-server`.
     - `herdr session list` must equal before.txt.
     - No `codex app-server` with a kept `fcx` socket may run. Remove those folders.
     - Remove `$S`. `pgrep -f fx3c` must show nothing of ours.
  8. **Census.**
     - `grep -rnE '"send-keys"|send-keys|"send-text"|"agent", "prompt"|"agent", "send-keys"|"terminal", "send"|"hc", "send"|"keys"' engine/muster` must show only `orca.start_agent`'s start line (`result("terminal", "send", …, "--enter")`) and launcher's two step-name tuples `("agent", "prompt", "done")` (a launch's steps, not a command).
     - `bash hooks/multiplexers.test.sh` must pass.
  9. **Records.**
     - Append `## remove-typed-input (PR #<n>, <date>)` to `docs/learnings.md`, in the file's "finding → rule" form: what herdr showed for a `layout.apply` Codex, the process tree, any dialog, herdr's variables in such a pane (names only), what plan C's probes showed for each kind (the `- Stage 3c-forge T3 ` line), and any kept candidate (from the deviation lines).
     - In the pull request body, write "Live proof, stage 3c: herdr TUI", with each check's result, the Orca line ("Orca: shown" or "Orca: not shown — <why>"), the `- Stage 3c-forge T3 ` start-argument line, and the last line exactly `Result: pass` or `Result: partial — <what is not shown>`. The herdr cases decide `Result:`; Orca not shown is recorded in "What still types" and on the Orca line, not as a partial.
     - Check that `## Deviations` holds one `- Stage 3c-forge T<N> ` line for each N = 1..6 (T2 and T3 are plan C's; T1, T4, T5 and T6 are Tasks 1-4). This task's line, T7, comes last.
     - Commit, then write this task's line: its deviation part holds the names of herdr's variables that were set and the Orca line, and it ends with the same `Result:` text.

**Verify:** `python3 multiplexers/harness_test.py && grep -q '^## remove-typed-input (PR #' docs/learnings.md && test "$(grep -c '^- Stage 3c-forge T' docs/decisions/2026-12-20-agent-inbox-no-typed-input.md)" -ge 6`

## Not in this plan

These candidates still have a caller, so they stay:
- **Relay `prompt` and `queue`** (`engine/muster/multiplexers/relay.py`, ACP with no terminal). The relay-gated `mux.prompt`/`mux.queue` in `track.reply` and `mux.prompt` in `decisions._send` call them.
- **`decisions.wait_for_prompt`.** Called by `decisions._send`'s relay branch and by `type_prompt`'s already-seen path.
- **The `--resend` path.** `muster recover --resend` (`intake.recover` → `adhoc.recover` → `launcher.ensure`/`send_prompt`) resends a brief by the inbox after a person's choice. It never types.
- **Launcher's Orca startup helpers** (`startup_path`, `startup_reference`, `verify_startup`, `publish_startup`, `startup_contract`, `check_startup`). `ensure` and `send_prompt` use them, and the reference is Orca Codex's start argument.
- **Orca's start line.** `orca.start_agent`'s `terminal send … --enter`, called through `launcher.take_agent` (`multiplexer.start_agent`) and by `track.analysis_start` for Orca. `orca.SUBMIT_WAIT` is read by `launcher.prompt_by_inbox` and `launcher.send_prompt` (the deadline they give `wait_for_receipt`).
- **Forge's Orca starts.** `orca agent launch --prompt` for claude, pi and omp in `multiplexers/orca.md` (Orca's own start; how it delivers the prompt is not documented), and the one Codex `orca terminal create --command` line (`ALLOWED_TYPED`).
- **`herdr.screen` and `herdr_core.screen`.** They read a screen; `herdr.ready`, `herdr.quiet` and `herdr_core.start_agent` call them.
- **Not typing at all:** `tmux.analysis_start` (`respawn-pane`), `track.one_line` (`reply`, `approve --message`), and `send_prompt`'s `wrapped_herdr` ownership checks.
- **Fake knobs.** `fake_orca.typed` (records Orca's start line; read by `test_launch_orca.py`), `fake_orca.send_mode`, `fake_herdr.prompt` and `fake_herdr_core.hc_send` (read by each fake's `take`, which `tests/fake_inbox.py` calls).
- **The adapters' `DIALOG` flag** (`claude.py`, `codex.py`, `pi.py`, `omp.py`; read by `adhoc.py` and `test_kinds.py`): another name than `track.DIALOG`.
- **History rows.**
  - `contract/launch/gate.json`, all rows including the orca/herdr `native` ones and the observations that mention queue. Read by `tests/test_launch_gate.py` and `test_tmux_gate.py::test_the_gate_is_exactly_the_recorded_evidence`.
  - `contract/messaging/gate.json` and its README. Every row is read by `tests/test_messaging_gate.py`.
  - The chat gate's `session-id` and `children` (read by `test_chat_gate.py` and `test_chat.py::test_children_gate_matches`), and its `proved` and `notes` text as the record.
- **The person stand-ins' typing.** `multiplexers/pairs_live.py` (`type`, `answer`) and `/new` in `engine/tests/test_codex_by_server_live.py`.
- **`except multiplexers.Refused` in `track.reply` and `track.message`.** `multiplexers.Refused` is still raised (`launcher.wait_for_inbox`, `tmux.analysis_start`), so the handlers keep a raiser; they stay.
- **Orca's start by argument list.** Upstream, as the design asks. Orca's Codex start line was not shown live in 3b-forge T10; Task 5 tries it once and never registers a folder in Orca.
- **Plan C** (`docs/plans/2026-12-21-herdr-start-helper.md`, branch `chore/herdr-start-helper`, merged before this plan starts): `multiplexers/harness.py herdr-start` with its tests, and the live start-argument probes (records `- Stage 3c-forge T2 ` and `- Stage 3c-forge T3 `). This plan only uses them.
- **Plan Stage 3c-engine** (`docs/plans/2026-12-21-remove-typed-input.md`, branch `chore/remove-typed-input`, merged before this plan starts): every change under `engine/` (track, status and chat; decisions and launcher; the tmux, Orca, herdr and herdr-core adapters and their fakes; `muster analysis-start` on herdr), `GLOSSARY.md`, `docs/muster/`, `engine/AGENTS.md`, and the coordinate skill with its copy `skills/coordinate/SKILL.md`. This plan only reads them.
