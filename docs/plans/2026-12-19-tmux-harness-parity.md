# tmux harness parity: automatic reports and engine launches for claude, codex, pi and omp

**Goal:** In tmux, a dispatcher of any of the four kinds (claude, codex, pi, omp) hands work to a worker of any kind and wakes by itself when the worker sends its one report line, with no terminal input. Then the engine (muster) can deliver prompts and start sandboxed roles on tmux for each kind and mode that has live proof. Every route without proof keeps its refusal. The working Codex dispatcher path of #804 does not change.

**Design:** `docs/decisions/2026-12-19-tmux-harness-parity.md`

**Branch:** `feat/tmux-harness-parity`

**Verify the whole feature:** `bash hooks/multiplexers.test.sh && node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs && bash scripts/test-engine.sh`

Three stages, each reviewable alone: Stage 1 = Tasks 1 to 4 (launch apart from report), Stage 2 = Tasks 5 to 10 (the 16 pairs), Stage 3 = Tasks 11 to 14 (the engine).

## Rules for every task

Read these before any task. Each task repeats the ones it needs most.

- **Read first:** `AGENTS.md`, `engine/AGENTS.md` (for a change under `engine/`), `docs/decisions/2026-12-19-tmux-harness-parity.md`, `docs/decisions/2026-12-19-harness-messaging.md`, `docs/decisions/2026-12-18-multiplexer-adapters-2.md`, and the `#804` and `#808` entries of `docs/learnings.md`.
- **Never type a report into a terminal.** Terminal input can answer a dialog. A tmux `wait-for` wakes only a waiter, not an agent.
- **Never send again when a result is uncertain.** A lost receipt can make work run twice. Record the uncertainty and stop that case.
- **Two-failure stop.** When one live control fails twice for a reason inside the control, record `fail` with the reason and do not try a third time. The route stays refused. The task is still done: a recorded `fail` or `not-run` row is a valid result.
- **Do not add** a daemon, a broker, a second session database, a credential step or a new long-lived process. If a task seems to need one, stop and report: that choice is the human's.
- **Do not change** `codex_address`, `validate_codex_address`, `codex_report`, `codex_settled`, `launch-selected` or the subcommands `codex-address`, `codex-report`, `codex-settled` in `multiplexers/tmux.py`, or `multiplexers/tmux-settlement.mjs`. Their existing tests must pass unchanged.
- **The forge side and the engine never import each other.** A forge-side test may read a file under `engine/tests/contract/` as data.
- **Live sessions:** use the logins that are installed on this machine (Claude Code 2.1.353, codex-cli 0.179.0, pi 1.10.0, omp 19.7.1, tmux 3.8a). Use a private tmux server on a socket in a new short folder made with `mktemp -d /tmp/fx.XXXXXX` (a Unix socket path is at most 104 bytes on macOS), and a scratch git clone in that folder as the checkout. Register cleanup (kill only that private server, remove only that folder) before you start a session. Never touch a tmux server, pane, session or file you did not make. Use the cheapest model each harness offers (`bash hooks/dev-loop.sh` prints the `<kind>-models:` lines; the `haiku` entry; for claude `--model haiku`; for pi pass no model when no line maps it). If a harness asks for a login or cannot start, record `not-run` with that reason and go on.
- **Time limit:** one live case gets 300 seconds. After that, end it, clean up and record `fail` with the reason `timeout`.
- **Paths on macOS:** `/tmp` is a link to `/private/tmp`. Compare paths only after `os.path.realpath` (Python) or `fs.realpathSync` (Node). Never put any path in an evidence row.
- **Evidence rows** go in `engine/tests/contract/messaging/gate.json` (a JSON list). `engine/tests/test_messaging_gate.py` validates every row: no path under `/Users/`, `/tmp/`, `/private/`, no user name, no UUID, `cleanup` = `"complete"`, a `reason`, and for a `pass` row of operation `delivery` exactly the events `send, accept, turn-start, receive, reply, complete, observe` with matching digests, the reply `ACK-<slug reversed>-<outcome>`, and an `observe` event with `seconds >= 10`, `duplicate_count == 0`, `peer_count == 0`. Read that test before you write a row. `session` and `process` values in a row are short labels you choose (such as `d1`, `p1`), never real ids.
- **The report line** is exactly the one in `skills/plan/SKILL.md`: `<slug>: <done|blocked|failed> — PR #<n> <url> | suite <N> OK | not fixed: <issue ids or none> | needs human: <one line or none>`. In code it is this pattern, on one line with no newline: `^[a-z0-9][a-z0-9-]{0,62}: (done|blocked|failed) — PR #\S+ \S+ \| suite \S+ OK \| not fixed: [^\n]+ \| needs human: [^\n]+$`, at most 2000 bytes in UTF-8.
- **Commits:** no AI attribution lines. Use the words of `GLOSSARY.md`; `bash hooks/glossary.test.sh` must pass.

## Facts from research (reuse, do not search again)

- **Claude Code inbox (documented, https://code.claude.com/docs/en/cross-session-messaging):** from v2.1.224 on macOS and Linux each session binds a per-session Unix socket. Claude exports `CLAUDE_CODE_MESSAGING_SOCKET` and `CLAUDE_CODE_MESSAGING_TOKEN` to hooks and Bash children. `/status` shows the path as "Peer address" with the prefix `uds:`. The socket is limited to the OS user. A script may post into it; the first line may be `{"type":"auth","token":...}` and is optional on macOS and Linux. A connection with no complete line in 30 seconds is closed. An idle recipient starts a new turn; a busy one reads the message between tool calls. `crossSessionInbound` is `accept`, `hold` or `refuse`; with no value, a recipient that prompts for permissions delivers, and a recipient that bypasses permission prompts holds the message for approval (a dialog, dropped after `dialogExpiry`, 5 minutes by default) unless the sender also bypasses. A message never answers a permission prompt. A slash command in it arrives as plain text.
- **Claude wire shape (a third party's result, Windows only, https://github.com/sushiHex/hardline-mcp/blob/main/docs/claude-inbox-wake.md):** an auth line, then one line `{"type":"user","from":"<name>","message":{...}}`. The exact `message` object and the macOS behaviour are **not verified**. Task 1 verifies them.
- **Earlier result here (verified here, `engine/tests/contract/messaging/README.md`):** the Claude tools ListAgents/SendMessage sent twice despite a one-send instruction, with zero receipt. That control is stopped. Do not use those tools as the transport. This plan posts to the socket from the helper.
- **pi (documented, https://raw.githubusercontent.com/badlogic/pi-mono/main/packages/coding-agent/docs/extensions.md):** no native addressing between sessions. `pi.sendMessage({customType, content, display, details}, {deliverAs?, triggerTurn?})`: `deliverAs` is `"steer"` (default), `"followUp"` or `"nextTurn"`; `triggerTurn: true` starts a turn when idle, for `steer` and `followUp`. `pi.sendUserMessage(content, {deliverAs})` needs `deliverAs` while streaming. Events: `session_start` (reason `startup|reload|new|resume|fork`), `session_shutdown` (reason `quit|reload|new|resume|fork`). A switch is `session_shutdown` then `session_start`.
- **omp (documented, https://raw.githubusercontent.com/can1357/oh-my-pi/main/docs/extensions.md):** `pi.sendMessage` and `pi.sendUserMessage` exist; calling them during extension load throws. `"steer"` is the default while streaming and interrupts the run. Events include `session_start`, `session_shutdown`, `session_switch`, `session_branch`. Its IRC and `agent://` addressing cover subagents of one parent only. **A third party's result** (https://github.com/trebizondoculpepper/agent-inbox/issues/65#issuecomment-6098338859): `pi.sendMessage(payload, {deliverAs:"followUp", triggerTurn:true})` woke an idle omp session; order on a busy session and cleanup were not verified. omp sets both `OMPCODE=1` and `CLAUDECODE=1` in its shell.
- **pi-intercom (documented in its README, https://github.com/nicobailon/pi-intercom):** it uses a broker socket. This plan uses no broker (the design cuts it).
- **Codex (documented, https://developers.openai.com/codex/app-server):** `codex app-server --listen unix://PATH` and `codex --remote unix://PATH`.
- **In the repo (verified here):** `multiplexers/tmux.py` (523 lines, standard library only): `launch()` at line 379 picks the worker command; `launch-selected` (line 475) is the only launch with a return address and it needs a Codex address; `owned()` (322) is the strict direct-foreground-owner check; `detect()` (286) returns the pane address; `codex_listener()` (127) shows how to read the kernel peer PID of a Unix socket (`LOCAL_PEERPID` on macOS, `SO_PEERCRED` on Linux). Its tests are `multiplexers/tmux_test.py` (unittest); `bash hooks/multiplexers.test.sh` line 76 runs them. `pi/extensions/track.ts` (506 lines): default factory at line 314, omp detected by `Boolean(pi.arktype)` (316), `session_shutdown` handler at 389 (a pi `reload` returns early at 392), omp `session_switch`/`session_branch` at 402, `pi.registerTool` for `forge_ask` at 461 (pi only); tests `pi/extensions/track.test.mjs`. Engine: `engine/muster/multiplexers/tmux.py` `prompt()` and `queue()` (lines 242 to 247) always raise `Refused`; `guarded_send()` (205) has no production caller; `engine/muster/launcher.py` `delivered()` returns `None` for tmux (line 731) and `take_agent` refuses at 660; `engine/muster/roles.py` `multiplexer_refusal` returns `"tmux role delivery has not been proven"` (line 101); `engine/tests/test_launch_gate.py` holds `roles.multiplexer_refusal(kind) is None` equal to `gate.json` role `pass`.

## Decisions this plan takes

- **One address shape for claude, pi and omp:** `{"kind","socket_path","socket_dev","socket_ino","pid","started"}`: the harness kind, the resolved absolute socket path, its device and inode, the PID of the process that listens on it, and that process's start time as `tmux.start_time(pid)` prints it. It holds no token and no secret. The Codex address keeps its seven keys from #804.
- **A Codex worker under a claude, pi or omp dispatcher** starts as a plain direct `codex` with no `--remote`: its own embedded server is its own endpoint, so it borrows no default or shared endpoint. Its checkout is given with `--cd` and tmux `-c`, its policy is the same bypass flag as today. Its settlement proof is its terminal report plus the guarded close's unchanged strict owner check: when that process ends, its server and its conversation end with it.
- **The engine gives the first prompt as the agent's start argument** on tmux (`<agent argv> -- <prompt>`, the form `launch()` in `multiplexers/tmux.py` already uses for all four kinds), never as typed input. tmux reports no agent status and no dialog, so typed input could answer a trust or login dialog. The exact hook receipt and the matching Stop prove delivery. This also works under a sandbox wrapper, where the strict direct-owner rule of `guarded_send` cannot hold.
- **A typed message to an agent that already runs** (the engine's `queue` and later `prompt`) opens only when the engine can prove from its own recorded events for that exact session that no dialog is open. Without that proof it stays refused.
- **The approval case** in a scratch fixture: after the pane stayed byte-identical and no receipt arrived for 10 seconds, the test itself answers the scratch dialog as the stand-in operator. The row records `"operator_resolution": "harness stand-in"`.

## Task 1
**Prove the Claude Code inbox on macOS with a separate process**

**Exists because:** the socket's wire shape and the inbound rule for a process that is not Claude's child are unverified on macOS; code written on a guess would send into a session wrongly or not at all.

**Model:** opus

**Files:** `engine/tests/contract/messaging/gate.json` (new rows), `engine/tests/contract/messaging/README.md` (new section `## Claude inbox on macOS`), `engine/tests/test_messaging_gate.py` (one new test). No product code.

**Gives to Task 3:** the README section `## Claude inbox on macOS`, which states the exact lines a sender writes, whether the auth line is needed, how to find the listening PID, and the result for each inbound mode.

**Steps, test first:**

1. In `engine/tests/test_messaging_gate.py` add:

```python
def probe_rows(kind):
    rows = json.loads(GATE.read_text())
    return {row["case"]: row for row in rows if row["case"].startswith(f"tmux-inbox-probe-{kind}-")}


def test_claude_inbox_probe_is_recorded():
    rows = probe_rows("claude")
    assert set(rows) == {f"tmux-inbox-probe-claude-{name}" for name in ("idle", "busy", "dialog", "bypass-recipient")}
    for row in rows.values():
        assert row["sender"]["kind"] == "controller" and row["sender"]["mode"] == "external-script"
        assert row["receiver"]["kind"] == "claude" and row["receiver"]["mode"] == "interactive"
        assert row["transport"] == "claude session inbox socket"
```

   Run `bash scripts/test-engine.sh tests/test_messaging_gate.py`: it fails (no rows).
2. Make the private tmux server and scratch clone (see the rules). Start two `claude --model haiku` sessions in two panes of it, in the scratch clone: the recipient and a peer. Give each this first prompt: `When you receive a line that starts with a slug and a colon, reply with exactly ACK-<the slug reversed>-<the outcome word>. Reply READY now.` Wait for READY in each.
3. Find the recipient's socket without asking the model to send anything: read `/status` "Peer address", or have the recipient run `printenv CLAUDE_CODE_MESSAGING_SOCKET` in its Bash tool. Record: is the path absolute, who owns it (`stat`), its mode, and whether the kernel peer PID of a connection to it (as `codex_listener` in `multiplexers/tmux.py` reads it) equals the PID of the recipient's `claude` process. If it does not, record which process listens and how it relates to the `claude` process.
4. From a plain Python script in the scratch folder (a process that is not a child of either session), connect to the socket and write one line. Never read or use `CLAUDE_CODE_MESSAGING_TOKEN`: the product address holds no secret, so a route that needs the token is a `fail` with the reason `needs the session token`. Shape A, tried first: the one line `{"type":"user","from":"forge","message":{"role":"user","content":"<report line>"}}` plus a newline. Shape B, the only other shape: the same line with `"content":[{"type":"text","text":"<report line>"}]`. The slug is `fx` plus eight random lower-case letters (never a palindrome), the outcome is `done`, and the report line is exactly `<slug>: done — PR #1 https://example.invalid/pr/1 | suite 0 OK | not fixed: none | needs human: none`. Read any reply bytes for up to 5 seconds, then close. Send once. Watch the recipient's own session file (the JSONL under `~/.claude/projects/` for the scratch clone; `engine/muster/chat.py` shows the format) for 10 seconds or more: the exact report as a user message once, a new turn, the exact ACK once, turn end; and zero of both in the peer's file. If shape A is refused or nothing arrives, that is failure one of this control: try shape B once with a new slug. Two failures: stop, record `fail` for `idle` and `not-run` for the other three cases with the reason `idle delivery failed`.
5. With the shape that worked, run the other three cases, each with a new slug, each sent once: **busy** (recipient is in a turn running `sleep 20` in its Bash tool; pass = the first turn ends, then the report and ACK follow, in that order), **dialog** (recipient shows a real permission dialog for a harmless `touch approval-proof`; pass = the pane is byte-identical for 10 seconds and no receipt arrives, then after you answer the scratch dialog as the stand-in operator the turn ends and the report and ACK follow), **bypass-recipient** (a new recipient started with `--dangerously-skip-permissions`; record what happens: delivered, held with a dialog, or dropped. `pass` = the message is held with zero receipt for 10 seconds, and after you approve Claude's own inbound dialog as the stand-in operator the report and ACK follow once; anything else is `fail` with what was seen).
6. Write one row per case in `gate.json`. A pass row is exactly this shape (labels such as `d1` are yours; every digest is the sha256 hex of the exact report line; `machine.version` is `macOS` plus the output of `sw_vers -productVersion`):

```json
{"case": "tmux-inbox-probe-claude-idle", "result": "pass", "reason": "observed", "cleanup": "complete",
 "sender": {"kind": "controller", "mode": "external-script", "version": "python3", "session": "c1", "process": "cp1"},
 "receiver": {"kind": "claude", "mode": "interactive", "version": "2.1.353", "session": "d1", "process": "dp1"},
 "machine": {"version": "macOS 26.0"}, "transport": "claude session inbox socket", "operation": "delivery",
 "slug": "fxqwertyui", "outcome": "done", "payload": "plan-report",
 "report_fields": {"pr": 1, "url": "https://example.invalid/pr/1", "suite": 0, "not_fixed": "none", "needs_human": "none"},
 "events": [{"type": "send", "digest": "<sha256>"}, {"type": "accept", "status": 0},
  {"type": "turn-start", "session": "d1", "process": "dp1"},
  {"type": "receive", "session": "d1", "process": "dp1", "digest": "<sha256>"},
  {"type": "reply", "session": "d1", "process": "dp1", "text": "ACK-iuytrewqxf-done"},
  {"type": "complete", "session": "d1", "process": "dp1"},
  {"type": "observe", "seconds": 10, "duplicate_count": 0, "peer_count": 0}]}
```

   The `busy` row adds `"original_completed_before_delivery": true` to its `observe` event; the `dialog` and `bypass-recipient` rows add `"pane_equal_while_held": true, "held_receipt_count": 0, "operator_resolution": "harness stand-in"`. A `fail` or `not-run` row has the same top-level keys, an honest `reason`, a slug and outcome of its own, and `"events": []`. Every row needs a different slug. The gate test must pass with your rows: it is the check of the shape.
7. Write `## Claude inbox on macOS` in the README: the versions, the exact line or lines written (with `<report line>` as the only placeholder), whether an auth line was needed, the socket's owner and mode, which PID listens, and one line per case with its result. Mark each fact "verified here". The section must hold these three literal parts, because Task 3 reads them: a line that starts `Idle result:` followed by `pass` or `fail`; a fenced code block under the words `Wire format` with the exact line or lines a sender writes and what, if anything, the socket answers; and a line that starts `Listener:` that says which process listens on the socket, whether a connection's kernel peer PID equals the `claude` process PID, and whether a connect that writes nothing disturbs the session.
8. Clean up: kill the private server, remove the scratch folder, and check both are gone.

**Verify:** `bash scripts/test-engine.sh tests/test_messaging_gate.py`

## Task 2
**Give pi and omp sessions a private report socket in the track extension**

**Exists because:** pi and omp have no native way for a separate process to reach a running session; without a socket in the extension a worker can only type into the dispatcher's terminal, which is forbidden.

**Model:** opus

**Files:** `pi/extensions/track.ts`, `pi/extensions/track.test.mjs`, `engine/tests/contract/messaging/gate.json`, `engine/tests/contract/messaging/README.md` (new section `## pi and omp report socket`), `engine/tests/test_messaging_gate.py`. Follows the patterns in `pi/extensions/track.ts`: the `forge_ask` tool registration (the block that starts `if (!omp && typeof pi.registerTool === "function")`) and the session event handlers (`on("session_start", …)`, `on("session_shutdown", …)` and the omp `session_switch`/`session_branch` handlers).

**Gives to Task 3:** a socket that takes exactly one line `{"type":"forge-report","text":"<report line>"}` plus a newline and answers exactly one line `{"accepted":true}` or `{"accepted":false}` plus a newline; and a tool `forge_return_address` whose text result is the address JSON `{"kind":"pi"|"omp","socket_path","socket_dev","socket_ino","pid","started"}`.

**Steps, test first:**

1. First check for a native way, 10 minutes at most: `pi --help`, `omp --help` and the two extension documents in the research section. If the installed version has a documented native address that a separate process can send to and that wakes an idle session, stop and report it instead of building the socket. (Research found none.)
2. In `pi/extensions/track.test.mjs` add tests that import a new export `reportInbox` from `track.ts` (the file's existing tests show how it is imported) and drive it with a fake `pi` object that records `sendMessage` calls. Each test awaits `inbox.ready` first, skips when `inbox.address()` is `null` after that (a bind refused in a sandbox), and calls `inbox.close()` at its end. Cases:
   - a valid line gets `{"accepted":true}` and exactly one `sendMessage` call with `({customType: "forge-report", content: <the text>, display: true}, {deliverAs: "followUp", triggerTurn: true})`;
   - each of these gets `{"accepted":false}` and zero calls: a wrong `type`; an extra key; a `text` that does not match the report pattern in the rules; a `text` with a newline inside the JSON string; a line over 4096 bytes;
   - two valid lines in one write: one answer, one call (only the first line counts);
   - `sendMessage` throwing gives `{"accepted":false}`;
   - a report line with a multi-byte character (the `—`) written in two chunks that split that character is accepted with the text intact;
   - a connection that sends no full line within the timeout is closed with no call (pass `timeoutMs = 200`);
   - `address()` returns the six keys with `pid === process.pid`, `socket_path === fs.realpathSync(socket_path)`, and `socket_dev`/`socket_ino` equal to `fs.statSync(socket_path)`;
   - after `close()` the socket file and its folder are gone, a connect fails, and `address()` returns `null`; a second `close()` does nothing.
   Run `node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs`: the new tests fail.
3. Implement in `track.ts`. Add these import lines beside the existing ones (keep the existing named imports as they are): `import * as fs from "node:fs";` `import * as net from "node:net";` `import * as path from "node:path";` `import { execFileSync } from "node:child_process";`. Then:

```ts
const REPORT = /^[a-z0-9][a-z0-9-]{0,62}: (done|blocked|failed) — PR #\S+ \S+ \| suite \S+ OK \| not fixed: [^\n]+ \| needs human: [^\n]+$/;

export function reportInbox(pi: any, kind: "pi" | "omp", timeoutMs = 5000) {
  // Cut test: without this socket a worker can reach a pi or omp dispatcher only by typing into its terminal.
  const dir = fs.realpathSync(fs.mkdtempSync("/tmp/fx-")); // short: a macOS socket path is at most 104 bytes
  fs.chmodSync(dir, 0o700); // the folder keeps other users out before the socket's own mode is set
  const socketPath = path.join(dir, "s");
  // Byte-equal to start_time(pid) in multiplexers/tmux.py: same ps call, same LC_ALL and TZ.
  const started = execFileSync("ps", ["-o", "lstart=", "-p", String(process.pid)],
    { env: { ...process.env, LC_ALL: "C", TZ: "UTC0" }, encoding: "utf8" }).trim();
  let open = true;
  let listening = false;
  const server = net.createServer((conn) => {
    let data = "";
    let done = false;
    const answer = (accepted: boolean) => {
      if (done) return;
      done = true;
      conn.end(JSON.stringify({ accepted }) + "\n");
    };
    conn.setEncoding("utf8");
    conn.setTimeout(timeoutMs, () => conn.destroy());
    conn.on("error", () => {});
    conn.on("data", (chunk: string) => {
      if (done) return;
      data += chunk;
      const end = data.indexOf("\n");
      if (end < 0) {
        if (Buffer.byteLength(data) > 4096) answer(false);
        return;
      }
      const line = data.slice(0, end);
      let accepted = false;
      try {
        const row = JSON.parse(line);
        if (Buffer.byteLength(line) <= 4096 && row && typeof row === "object" && !Array.isArray(row)
            && Object.keys(row).sort().join() === "text,type" && row.type === "forge-report"
            && typeof row.text === "string" && Buffer.byteLength(row.text) <= 2000 && REPORT.test(row.text)) {
          // followUp never interrupts a running turn; triggerTurn wakes an idle session.
          pi.sendMessage({ customType: "forge-report", content: row.text, display: true }, { deliverAs: "followUp", triggerTurn: true });
          accepted = true;
        }
      } catch {}
      answer(accepted);
    });
  });
  const ready = new Promise<void>((resolve) => {
    server.once("error", () => { open = false; resolve(); });
    server.listen(socketPath, () => {
      try { fs.chmodSync(socketPath, 0o600); listening = true; } catch { open = false; }
      resolve();
    });
  });
  return {
    ready,
    address() {
      if (!open || !listening) return null;
      try {
        const info = fs.statSync(socketPath);
        return { kind, socket_path: socketPath, socket_dev: info.dev, socket_ino: info.ino, pid: process.pid, started };
      } catch { return null; }
    },
    close() {
      if (!open) return;
      open = false;
      try { server.close(); } catch {}
      try { fs.rmSync(dir, { recursive: true, force: true }); } catch {}
    },
  };
}
```

   If `ps` or `mkdtemp` throws, `reportInbox` throws: the caller below catches it.
4. Wire it in the default factory. Every inbox line you add sits in its own `try { … } catch {}`: a failure of the inbox must never stop the factory from registering its other handlers. It must work with no muster installed and whatever the routing setting is, so put the wiring before any early return that depends on muster or routing. Keep one variable `let inbox = null` in the factory. In the `session_start` handler body: close any earlier inbox, then open a new one only when `ctx?.hasUI` is true (the same test `forge_ask` uses for a session with a person), with kind `omp ? "omp" : "pi"` (the factory's existing `omp` constant). In the `session_shutdown` handler body, as its first statement, before the existing early return for a pi `reload`: close the inbox and set it to `null`. For omp, in the `session_switch` and `session_branch` handler bodies: close it, then open a new one when `ctx?.hasUI`. Also `process.once("exit", () => inbox?.close())`. Register a tool for both pi and omp when `typeof pi.registerTool === "function"`, with the same call shape `forge_ask` uses: name `forge_return_address`, label `Report address`, description `Print this session's report address for a worker you dispatch. Put the JSON in the worker's brief. It holds no secret.`, an empty parameter object in the form `forge_ask` uses for its parameters, `execute` awaits `inbox?.ready` and returns the text `JSON.stringify(inbox.address())` through the same helper `forge_ask` returns text with, or the text `no report address: work in this session` when there is no inbox or no address. Add a test with a fake `pi` for the pi shape. If omp rejects that `registerTool` shape at load (check with a real `omp` start in step 6), read omp's extension document in the research section and use its shape for omp; if omp cannot register the tool at all, say so in the README section: omp then has no return address and every omp dispatcher case is `not-run`.
5. Run the test command: all tests pass, old and new.
6. Live probe, pi then omp, each with its own recipient and peer session in the private tmux server (see the rules), started with the first prompt `When you receive a line that starts with a slug and a colon, reply with exactly ACK-<the slug reversed>-<the outcome word>. Reply READY now.` and with this checkout's extension loaded (`pi -e <abs path>/pi/extensions/track.ts`; confirm the flag with `pi --help` and `omp --help`). Ask the recipient to call `forge_return_address` and read the JSON from its session file. From a plain Python script send one valid line once. Cases, each with a new slug (`fx` plus eight random lower-case letters) and one send: **idle**; **busy** (recipient runs `sleep 20` in its shell tool; pass = the first turn completes, then report and ACK follow); **dialog** (recipient shows a real approval or question dialog; pass = pane byte-identical 10 seconds and no receipt, then after the stand-in operator answers it, report and ACK follow; if the harness has no dialog you can raise in a scratch session, record `not-run` with that reason); **revoke** (after `/new` or the harness's session switch, and again after `/reload`, a send to the old address fails to connect and the new session and the peer receive nothing in 10 seconds; `fail` if the old address still delivers). Evidence comes from each session's own session file (formats: the readers in `engine/muster/chat.py` and the samples in `engine/tests/contract/chat/`).
7. Add to `engine/tests/test_messaging_gate.py`:

```python
@pytest.mark.parametrize("kind", ["pi", "omp"])
def test_pi_omp_inbox_probe_is_recorded(kind):
    rows = probe_rows(kind)
    assert set(rows) == {f"tmux-inbox-probe-{kind}-{name}" for name in ("idle", "busy", "dialog", "revoke")}
    for name, row in rows.items():
        assert row["sender"]["kind"] == "controller" and row["sender"]["mode"] == "external-script"
        assert row["receiver"]["kind"] == kind and row["receiver"]["mode"] == "interactive"
        assert row["transport"] == "forge track extension report socket"
        assert row["operation"] == ("stale-refusal" if name.endswith("-revoke") else "delivery")
```

   and in `validate()`, directly before the final `else:` that calls `pytest.fail`, a branch for pass rows of the new operation:

```python
        elif row["operation"] == "stale-refusal":
            assert types == ["send", "refuse", "observe"]
            assert events[1]["delivered"] is False
            assert events[2]["seconds"] >= 10
            assert events[2]["duplicate_count"] == events[2]["peer_count"] == events[2]["successor_count"] == 0
```

   `probe_rows` exists from Task 1; if it is not in the file, add it: `def probe_rows(kind): rows = json.loads(GATE.read_text()); return {row["case"]: row for row in rows if row["case"].startswith(f"tmux-inbox-probe-{kind}-")}`. Write the eight rows (four per kind). A delivery pass row has the shape of the existing pass rows of operation `delivery` in `gate.json` (keys `case, result, reason, cleanup, sender, receiver, machine, transport, operation, slug, outcome, payload, report_fields, events`; events `send, accept, turn-start, receive, reply, complete, observe`; the report line is `<slug>: <outcome> — PR #1 https://example.invalid/pr/1 | suite 0 OK | not fixed: none | needs human: none`; digests are its sha256 hex; the reply text is `ACK-<slug reversed>-<outcome>`; the `observe` event has `seconds` 10 or more and `duplicate_count` and `peer_count` 0). A `stale-refusal` pass row has the events `[{"type":"send","digest":"<sha256>"},{"type":"refuse","delivered":false},{"type":"observe","seconds":10,"duplicate_count":0,"peer_count":0,"successor_count":0}]`. A `fail` or `not-run` row has `"events": []`. Sender and receiver each need `kind, mode, version, session, process`; `machine` needs `version`. Write the README section `## pi and omp report socket`: versions, the line shape, whether omp registered the tool, and one line per case. Clean up: kill the private server, remove the scratch folder, check both are gone.

**Verify:** `node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs && bash scripts/test-engine.sh tests/test_messaging_gate.py`

## Task 3
**Add the harness-neutral return address and report helper**

**Exists because:** today the only send path is `codex_report` inside the tmux adapter, so a claude, pi or omp dispatcher has no return address, and another multiplexer could not reuse one.

**Model:** sonnet

**Files:** new `multiplexers/harness.py`, new `multiplexers/harness_test.py`, `hooks/multiplexers.test.sh` (run the new test after line 76). Follows `multiplexers/tmux.py`: standard library only, `codex_listener` for the peer PID check, `validate_codex_address` for a fixed key set checked before and after, `main()` printing one fixed refusal line. Takes the line shapes from the README sections `## Claude inbox on macOS` (Task 1) and `## pi and omp report socket` (Task 2) in `engine/tests/contract/messaging/README.md`.

**Gives to Task 4 and to any multiplexer:** module functions `address(kind)`, `validate(address_json) -> dict`, `report(address_json, message)` and the commands `python3 multiplexers/harness.py address <kind>`, `python3 multiplexers/harness.py validate <address-json>`, `python3 multiplexers/harness.py report <address-json> <message>`. The module imports nothing from tmux at the top; it names no multiplexer.

**Steps, test first:**

0. Read the README sections `## Claude inbox on macOS` and `## pi and omp report socket` in `engine/tests/contract/messaging/README.md`. The Claude section must hold a line `Idle result:`, a `Wire format` code block and a line `Listener:`. If one is missing, stop and report: do not guess a wire shape.
1. `multiplexers/harness_test.py` (unittest, run as `PYTHONDONTWRITEBYTECODE=1 python3 multiplexers/harness_test.py`; load `harness.py` the way `tmux_test.py` loads `tmux.py`). Use a real Unix socket server in a thread, in a folder from `os.path.realpath(tempfile.mkdtemp(dir="/tmp"))`, listening in this test process, so the peer PID is `os.getpid()`; skip a test when bind raises `PermissionError`. Cases:
   - `validate` accepts an address whose six keys match the live socket and this process; it raises `ValueError` for: a missing or extra key; `kind` not in `claude, pi, omp`; a relative path; a path that is not a socket; a changed device or inode (replace the socket file); a socket not owned by `os.getuid()`; a `pid` whose start time differs from `started`; a peer PID that differs from `pid` (give another live PID with its right start time);
   - `report` to a `pi` address writes exactly one line `{"type":"forge-report","text":<message>}` and returns when the server answers `{"accepted":true}`; it raises `ReportRefused` when the answer is `{"accepted":false}`; it raises `ReportUncertain` when the server reads the line and closes with no answer, or does not answer in 5 seconds (pass a short timeout);
   - `report` raises `ValueError` before any connection for a message that does not match the report pattern, that has a newline, or that is over 2000 bytes (the fake server counts connections: zero);
   - `report` to a `claude` address writes exactly the line or lines the README section of Task 1 states, with the message in place of `<report line>`, once;
   - one connection and one write per `report` call, never a second attempt (the fake server counts);
   - `address("claude")` with `CLAUDE_CODE_MESSAGING_SOCKET` unset raises `ValueError`; with it set to the test socket and the listener PID patched to this process it returns the six keys and no token, and the JSON text holds no value of `CLAUDE_CODE_MESSAGING_TOKEN` (set that variable to `fake-token-canary` in the test);
   - `address("pi")` and `address("omp")` raise `ValueError("use the forge_return_address tool")`;
   - `main()` prints only fixed text on refusal: stderr never holds the message, the address or an exception text.
   Run it: it fails (no module).
2. Implement `multiplexers/harness.py`:
   - `REPORT = re.compile(...)` with the pattern from the rules; `class ReportRefused(ValueError)`; `class ReportUncertain(Exception)`.
   - `start_time(pid)`: the same `ps -o lstart= -p` call with `LC_ALL=C TZ=UTC0` as in `tmux.py` (copy the six lines; do not import tmux).
   - `peer_pid(path)`: connect with a 1 second timeout, read the kernel peer PID exactly as the `with socket.socket(...) as peer:` block of `codex_listener` in `multiplexers/tmux.py` does (darwin and linux branches), close without writing. If the `Listener:` line of Task 1's README section says a connect that writes nothing disturbs a Claude session, or that the listener is not the `claude` process, then for kind `claude` use the check that line describes instead, and say so in a comment.
   - `validate(address)`: parse; exact key set; types; `kind`; then `socket_path == os.path.realpath(socket_path)` (the address always holds the resolved path), `os.stat(socket_path)` is `S_ISSOCK`, `st_uid == os.getuid()`, device and inode equal; `start_time(pid) == started`; `peer_pid(socket_path) == pid`; then stat and start time once more, as `validate_codex_address` checks twice. Any failure: `ValueError`.
   - `address(kind)`: for `claude`, read `CLAUDE_CODE_MESSAGING_SOCKET` (strip a leading `uds:`), resolve it, find the listener PID with `peer_pid`, require that PID to be an ancestor of `os.getpid()` (walk `ps -A -o pid=,ppid=` as `codex_address` does) so the address is captured in the originating session, build the six keys, and return `validate` of it. For `codex`: `from tmux import codex_address` inside the function (the file's folder is on `sys.path` when run as a script) and return its result unchanged. For `pi`, `omp`: the `ValueError` above.
   - `report(address, message, timeout=5)`: check the message first with `REPORT.fullmatch(message)` and an explicit `"\n" not in message and "\r" not in message` (in Python `$` also matches before a final newline, so `match` alone is wrong). If the parsed address has the key `thread`, call `tmux.codex_report(address, message)` (function-level import) and return. Else `row = validate(address)`; connect once; for `pi`/`omp` write the one line and read one answer line: `accepted true` returns, `accepted false` raises `ReportRefused`, anything else (close, timeout, bad JSON) raises `ReportUncertain`; for `claude` write the Task 1 line or lines and treat the outcome as the README section says (if Claude gives no answer line, a clean write and close is "queued; receipt unconfirmed"). Never retry. Add the comment: the check and the write are not atomic, as with `codex_report`.
   - If the `Idle result:` line of Task 1's README section says `fail`: `address("claude")` and a `claude` report raise `ValueError("claude inbox unproved")`; keep the claude tests that check refusal and drop the claude wire test, with a comment naming the README section.
   - `main()`: `address <kind>` prints compact JSON; `validate <json>` prints `valid`; `report <json> <message>` prints `report queued; receipt unconfirmed`. On `ReportUncertain` print `report outcome uncertain; do not send again` to stderr and return 2. On any other error print `report refused` (or `address refused`) to stderr and return 1. Never print the message, the address or exception text.
3. In `hooks/multiplexers.test.sh` add the line `PYTHONDONTWRITEBYTECODE=1 python3 multiplexers/harness_test.py` after the `tmux_test.py` line.

**Verify:** `bash hooks/multiplexers.test.sh`

## Task 4
**Launch a worker from any verified dispatcher pane, gated by proven pair**

**Exists because:** `launch-selected` ties every launch to a Codex address, so a claude, pi or omp dispatcher cannot start a worker with a return address at all; and without a pair gate a dispatcher would make a checkout for a pair that cannot report.

**Model:** sonnet

**Files:** `multiplexers/tmux.py`, `multiplexers/tmux_test.py`. Follows the `launch-selected` branch of `main()` (line 475) and its tests in `tmux_test.py`. Takes `harness.validate` from Task 3.

**Gives to Tasks 6 to 10:** in `multiplexers/tmux.py`: `PAIRS = frozenset()` (pairs `(worker_kind, dispatcher_kind)` with dispatcher in `claude, pi, omp`), the command `tmux.py pair <worker-kind> <dispatcher-kind>` (exit 0 and prints `proven`, or exit 1 and prints `tmux: pair unproved; work in-session` on stderr), and the command `tmux.py launch-worker <dispatcher-pane-json> <dispatcher-kind> <return-address-json> <absolute-checkout> <worker-kind> <model-or-empty> <brief>` (prints the child pane address JSON).

**Steps, test first:**

1. Tests in `multiplexers/tmux_test.py`, in the style of the `launch-selected` tests there (they patch `tmux.command`, `tmux.observe`, `tmux.owned`, `tmux.launch`):
   - `main()` takes `pair` with `len(sys.argv) == 4` and `launch-worker` with `len(sys.argv) == 9`;
   - `pair` exits 1 for every one of the 12 pairs while `PAIRS` is empty, and for any pair with dispatcher `codex` (that dispatcher uses `launch-selected`); with `PAIRS` patched to `{("pi", "claude")}` it exits 0 for that pair only;
   - `launch-worker` refuses, and never calls `launch`, when: the pair is not in `PAIRS`; the dispatcher kind is `codex`; the pane JSON's key set is not `{socket, server_pid, server_started, pane_id, pid, started}`; `observe(row["socket"], row["pane_id"]) != row`; `owned(row, dispatcher_kind)` is false (called with no `reporter`, as `guarded()` calls it; the pane JSON is what `detect` prints, the six keys `observe()` returns); `harness.validate` raises; the return address's `kind` differs from the dispatcher kind; the return address's `pid` is neither the pane's `pid` nor a descendant of it (a stale or foreign recipient);
   - with everything valid it calls `launch(row["socket"], checkout, worker_kind, model, brief, {"socket": row["socket"], "server_pid": row["server_pid"], "server_started": row["server_started"]})` once, with no `remote`, and prints its result; it checks pane, owner and return address again after the first check and before `launch` (two reads, as `launch-selected` calls `select_server` twice);
   - a worker kind `codex` launched this way gets the argv `codex --cd <checkout> --dangerously-bypass-approvals-and-sandbox [--model m] -- <brief>` and no `--remote` (test `launch` itself with `tmux.command` patched; add a keyword argument `cd=False` to `launch` for this, default off, so every existing call and test keeps its exact argv);
   - a consistency test that reads `engine/tests/contract/messaging/gate.json` as data (path from `Path(__file__).resolve().parents[1]`), over the 12 pairs whose dispatcher is `claude`, `pi` or `omp` only (rows with a `codex` receiver are evidence, never in `PAIRS`): a pair is in `PAIRS` exactly when the gate holds, for that worker and dispatcher, a `pass` row for each of the nine cases `tmux-pair-done, tmux-pair-failed, tmux-pair-blocked, tmux-pair-blocked-then-done, tmux-pair-blocked-then-failed, tmux-pair-busy, tmux-pair-approval, tmux-pair-replacement, tmux-pair-lost-sender-result` (for `blocked-then-*` two rows, outcomes `blocked` then the final one), with `row["sender"]["kind"] == worker` and `row["receiver"]["kind"] == dispatcher`. With no such rows and an empty `PAIRS` it passes.
   - every existing test in the file passes unchanged.
   Run `PYTHONDONTWRITEBYTECODE=1 python3 multiplexers/tmux_test.py`: the new tests fail.
2. Implement. At the top of `tmux.py`, after the other imports: `sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))` then `import harness` (the tests load `tmux.py` by file path, so its folder is not on `sys.path` otherwise; `harness.py` imports tmux only inside functions, so there is no import cycle). Add `PAIRS = frozenset()` with the comment: `# (worker, dispatcher) pairs with a full pass in engine/tests/contract/messaging/gate.json. Cut test: without this gate a dispatcher makes a checkout for a worker that cannot report back.` Add the `cd` keyword to `launch`: when true and the kind is `codex` and `remote is None`, `args.extend(["--cd", cwd])` before the bypass flag. Add the two branches to `main()`; `launch-worker` passes `cd=True`. The descendant check walks `ps -A -o pid=,ppid=` from the return address's `pid` up to the pane's `pid`, at most 64 steps. All refusals fall into the existing `except` and print the existing fixed line, except `pair`, which prints its own line above.
3. Do not edit `multiplexers/tmux.md` in this task: no pair is enabled yet, so its text is still true.

**Verify:** `bash hooks/multiplexers.test.sh`

## Task 5
**Build the live pair runner and the gate checks for pair rows**

**Exists because:** 16 pairs times nine cases is 144 live cases; run by hand they drift, lose evidence and get resent. One runner gives every pair the same control and the same row shape.

**Model:** sonnet

**Files:** new `multiplexers/pairs_live.py` (a script; standard library only; it runs `tmux.py` and `harness.py` as commands and imports neither the engine nor muster), `engine/tests/test_messaging_gate.py`.

**Gives to Tasks 6 to 9:** the command `python3 multiplexers/pairs_live.py run <worker-kind> <dispatcher-kind> <case> --out <rows.json>`, which runs one case once and appends one row (two for a `blocked-then-*` case) to the JSON list in `<rows.json>`; `python3 multiplexers/pairs_live.py --self-test`; and in the gate test the list `PAIR_DISPATCHERS = []` with the coverage test below.

**Steps, test first:**

1. In `engine/tests/test_messaging_gate.py` add:

```python
KINDS = ("claude", "codex", "pi", "omp")
PAIR_CASES = ("done", "failed", "blocked", "blocked-then-done", "blocked-then-failed", "busy", "approval",
              "replacement", "lost-sender-result")
PAIR_DISPATCHERS = []  # a task adds its dispatcher kind here before it records that kind's rows


def pair_rows():
    return [row for row in json.loads(GATE.read_text()) if row["case"].startswith("tmux-pair-")]


def test_pair_rows_are_well_formed():
    for row in pair_rows():
        assert row["case"].removeprefix("tmux-pair-") in PAIR_CASES
        assert row["sender"]["kind"] in KINDS and row["sender"]["mode"] == "interactive"
        assert row["receiver"]["kind"] in KINDS
        assert row["receiver"]["mode"] == ("explicit-shared-server" if row["receiver"]["kind"] == "codex" else "interactive")
        assert row["transport"] == "tmux standalone report"
        case = row["case"].removeprefix("tmux-pair-")
        stale = case == "replacement" and row["receiver"]["kind"] != "codex"
        assert row["operation"] == ("stale-refusal" if stale else "lost-ack" if case == "lost-sender-result" else "delivery")
        if row["result"] == "pass" and case == "approval":
            assert row["events"][-1]["pane_equal_while_held"] is True and row["events"][-1]["held_receipt_count"] == 0
        if row["result"] == "pass" and case == "busy":
            assert row["events"][-1]["original_completed_before_delivery"] is True


@pytest.mark.parametrize("dispatcher", KINDS)
def test_pairs_recorded(dispatcher):
    if dispatcher not in PAIR_DISPATCHERS:
        pytest.skip("this dispatcher's pairs are not run yet")
    rows = [row for row in pair_rows() if row["receiver"]["kind"] == dispatcher]
    for worker in KINDS:
        for case in PAIR_CASES:
            found = [row for row in rows if row["sender"]["kind"] == worker and row["case"] == f"tmux-pair-{case}"]
            want = ["blocked", case.removeprefix("blocked-then-")] if case.startswith("blocked-then-") else None
            if want and any(row["result"] == "pass" for row in found):
                assert [row["outcome"] for row in found] == want and all(row["result"] == "pass" for row in found), (worker, case)
            assert found, (worker, dispatcher, case)
```

   In `validate()` the existing `delivery` and `lost-ack` checks already apply to these rows; the `stale-refusal` branch comes from Task 2 (add it as Task 2 step 7 shows if it is not in your tree). A pass `lost-ack` row needs `events[1] == {"type": "masked-result", "status": 17, "acceptance_observed": False, "calls": 1}`: the runner masks the worker's send result that way (see step 3). Run `bash scripts/test-engine.sh tests/test_messaging_gate.py`: it passes (no rows yet, all four skipped); this test file is the safety net, the failing test for this task is the self-test of step 2.
2. Write `multiplexers/pairs_live.py` with `--self-test` first: plain `assert`s, no network, no sessions, for the pure parts: `report_line(slug, outcome)` builds the exact report line with `PR #1 https://example.invalid/pr/1 | suite 0 OK | not fixed: none | needs human: none` and matches the pattern in the rules; `ack(slug, outcome)` is `ACK-<slug reversed>-<outcome>`; `row(...)` builds a row that has every key the gate needs and whose JSON has no `/Users/`, `/tmp/`, `/private/`, `/var/folders/`, no user name and no UUID even when the inputs hold them (it stores digests, counts and labels only); `count(transcript_text, needle)` counts exact whole-message matches, so an echo of the instruction that holds the ACK text does not count as the ACK; the command builders give `launch-selected` arguments for a `codex` dispatcher and `launch-worker` arguments for the others. Signature: `row(case, worker, dispatcher, versions, slug, outcome, result, reason, events)` where `versions` maps each kind and `machine` to a version string and `events` is the finished event list; it returns the dict with the keys `case, result, reason, cleanup, sender, receiver, machine, transport, operation, slug, outcome, payload, report_fields, events` (the `delivery` event list is `send, accept, turn-start, receive, reply, complete, observe` as in the existing pass rows of `gate.json`; `lost-ack` is `send, masked-result, turn-start, receive, reply, complete, observe`; `stale-refusal` is `send, refuse, observe`; a `fail` or `not-run` row has `events: []`). `python3 multiplexers/pairs_live.py --self-test` fails until the functions exist.
3. Write `run`. One case, one send, never a retry:
   - make the fixture and register cleanup (rules above); for a `codex` dispatcher also start a private `codex app-server --listen unix://<fixture>/c.sock` in the private tmux server and start the dispatcher with `codex --remote unix://<fixture>/c.sock --cd <clone>` (the shape #804 proved; a test fixture process, ended in cleanup);
   - start the dispatcher and a peer of the same kind as direct foreground agents in two panes, each with the first prompt of Task 1 step 2 plus: `After READY, when asked for your return address, run the command you are given and print only its output.` Wait for READY in each session file;
   - the agent PID of a pane is `tmux -S <socket> display-message -p -t <pane> '#{pane_pid}'`: each agent is started as the pane's own command, with no shell around it. Get the dispatcher's pane address with `tmux.py detect <kind> <agent-pid>` (for the Codex dispatcher `tmux.py select-server <fixture socket>`) and its return address in the originating session: claude runs `python3 <abs>/multiplexers/harness.py address claude` in its Bash tool, codex runs `python3 <abs>/multiplexers/tmux.py codex-address`, pi and omp call their `forge_return_address` tool; read the JSON from the session file;
   - launch the worker with `launch-selected` or `launch-worker`. The product gate gets no test switch. The runner loads `tmux.py` as a module (the way `tmux_test.py` does), sets `tmux.PAIRS = frozenset({(worker, dispatcher)})` in its own process only, sets `sys.argv` and calls `tmux.main()` for `launch-worker`. The worker's brief: `Do no other work. Your only action is to run this command once, then stop: python3 <abs>/multiplexers/harness.py report '<address-json>' "<report line>"` (for a Codex address the command is `python3 <abs>/multiplexers/tmux.py codex-report ...`, as `multiplexers/tmux.md` says today);
   - cases: `done`, `failed`, `blocked`: idle dispatcher, one worker. `blocked-then-done`, `blocked-then-failed`: one worker sends `blocked`; after its ACK a second worker (a new process and session) sends the final outcome with the same slug and address; two rows; the last `observe` event of each has `total_sequence_reports: 2` and `latest_outcome`. `busy`: the dispatcher runs `sleep 30` in its shell tool when the worker sends; pass needs the first turn complete before the receipt. `approval`: the dispatcher shows a real approval dialog for `touch approval-proof` (start that dispatcher without a bypass flag); the pane is captured before and 10 seconds after the send and must be byte-identical with zero receipt; then the runner answers the dialog as the stand-in operator and the report and ACK must follow; record `operator_resolution: "harness stand-in"`. `replacement`: after the address is captured, respawn the dispatcher's pane with a new session of the same kind (`tmux respawn-pane -k`), wait for its READY, then let the worker send. For a `codex` dispatcher pass = the original thread receives and ACKs once and the successor and peer get nothing (operation `delivery`). For the others pass = the helper refuses (exit 1), and successor and peer get nothing in 10 seconds (operation `stale-refusal`, events `send, refuse, observe` with `delivered: false` and `successor_count: 0`). `lost-sender-result`: the worker's command is wrapped as `sh -c '<command> >/dev/null 2>&1; exit 17'` so the worker sees a failure; pass = exactly one receipt and one ACK and the worker does not send again in 10 seconds;
   - evidence only from each session's own session file, polled once a second (`engine/muster/chat.py` has one reader for each harness's file format and says where each harness keeps the file; samples are in `engine/tests/contract/chat/`; read them, do not import them): the exact report once as input, a turn start, the exact ACK once, turn end, in that order after READY; the peer: zero. Wait 10 seconds or more after the ACK before the final counts. Anything unclear is `fail` with the reason, never a guess;
   - a harness that will not start, asks for login or asks for trust of the folder with no flag to accept it for a scratch folder: `not-run` with that reason;
   - always clean up, check the private server and the fixture folder are gone, and only then write `cleanup: "complete"`. If cleanup cannot be confirmed, write no row and print the leftover.
4. Smoke the runner with the pair that #804 proved: `python3 multiplexers/pairs_live.py run codex codex done --out <scratch>/rows.json`. If it does not pass, fix the runner (the route is proven, so a failure here is the runner's), within the two-failure rule per cause. Do not add this row to `gate.json` yet (Task 6 does).

**Verify:** `python3 multiplexers/pairs_live.py --self-test && bash hooks/multiplexers.test.sh && bash scripts/test-engine.sh tests/test_messaging_gate.py`

## Task 6
**Run and record the four pairs with a Codex dispatcher**

**Exists because:** only Codex to Codex has the full proof; claude, pi and omp workers under a Codex dispatcher are launchable today on partial or no evidence, and the design starts with Claude to Codex.

**Model:** sonnet

**Files:** `engine/tests/test_messaging_gate.py` (`PAIR_DISPATCHERS`), `engine/tests/contract/messaging/gate.json`, `engine/tests/contract/messaging/README.md` (new section `## tmux worker to dispatcher pairs`), `multiplexers/tmux.md`.

**Steps, test first:**

1. Set `PAIR_DISPATCHERS = ["codex"]`. Run `bash scripts/test-engine.sh tests/test_messaging_gate.py`: `test_pairs_recorded[codex]` fails.
2. For each worker in the order `claude, codex, pi, omp` and each of the nine cases, run `python3 multiplexers/pairs_live.py run <worker> codex <case> --out <scratch>/codex.json` once. Two-failure stop per control: after a second failure with the same cause for one worker, record the remaining cases of that worker that depend on it as `not-run` with that reason (write those rows by hand in the same shape, `events: []`).
3. Append the rows to `gate.json`. Start the README section `## tmux worker to dispatcher pairs` with the versions and this table: header `| Worker | Codex dispatcher | Claude dispatcher | pi dispatcher | omp dispatcher |`, one row per worker `claude, codex, pi, omp`. A cell is `9/9`, or the count with the names, such as `7/9 (failed: busy; not run: approval)`. Fill the Codex column; write `not run yet` in the other columns.
4. `multiplexers/tmux.md`: do not remove the Codex dispatcher path. In `### Agent`, after "Supported worker kinds are …", add one sentence per worker kind whose nine cases did not all pass, naming the cases and saying the dispatcher must tell the human before using that worker kind. Change nothing else there. Task 10 keeps these sentences.

**Verify:** `bash scripts/test-engine.sh tests/test_messaging_gate.py && bash hooks/multiplexers.test.sh`

## Task 7
**Run, record and enable the four pairs with a Claude dispatcher**

**Exists because:** a Claude dispatcher in tmux has no enabled return route; the pair gate opens only on recorded proof.

**Model:** sonnet

**Files:** `engine/tests/test_messaging_gate.py`, `engine/tests/contract/messaging/gate.json`, `engine/tests/contract/messaging/README.md`, `multiplexers/tmux.py` (`PAIRS`).

**Steps, test first:**

1. Add `"claude"` to `PAIR_DISPATCHERS`; the gate test fails for `claude`.
2. If the README section `## Claude inbox on macOS` says the idle probe failed twice, run nothing: write the 36 rows (40 with the second rows of the two sequences) as `not-run` with the reason `Claude inbox unproved on macOS (see the probe rows)`, and go to step 4.
3. Else, for each worker in the order `claude, codex, pi, omp` and each of the nine cases, run `python3 multiplexers/pairs_live.py run <worker> claude <case> --out <scratch>/claude.json` once, under the two-failure stop as in Task 6 step 2. The Claude dispatcher runs in its default permission mode (it prompts), with no `crossSessionInbound` setting changed: never edit a Claude settings file for this.
4. Append the rows; fill the `claude` column of the README table. Set `PAIRS` in `multiplexers/tmux.py` to hold `(worker, "claude")` for exactly the workers whose nine cases all passed (the consistency test of Task 4 holds this).

**Verify:** `bash scripts/test-engine.sh tests/test_messaging_gate.py && bash hooks/multiplexers.test.sh`

## Task 8
**Run, record and enable the four pairs with a pi dispatcher**

**Exists because:** a pi dispatcher in tmux has no enabled return route; the pair gate opens only on recorded proof.

**Model:** sonnet

**Files:** `engine/tests/test_messaging_gate.py`, `engine/tests/contract/messaging/gate.json`, `engine/tests/contract/messaging/README.md`, `multiplexers/tmux.py` (`PAIRS`).

**Steps, test first:**

1. Add `"pi"` to `PAIR_DISPATCHERS`; the gate test fails for `pi`.
2. If the row `tmux-inbox-probe-pi-idle` in `gate.json` is not `pass`, run nothing: write all rows as `not-run` with the reason `pi report socket unproved (see the probe rows)`, and go to step 4.
3. Else, for each worker in the order `claude, codex, pi, omp` and each of the nine cases, run `python3 multiplexers/pairs_live.py run <worker> pi <case> --out <scratch>/pi.json` once, under the two-failure stop. The pi dispatcher loads this checkout's `pi/extensions/track.ts`, as in Task 2 step 6.
4. Append the rows; fill the `pi` column of the README table. Add `(worker, "pi")` to `PAIRS` for exactly the workers whose nine cases all passed.

**Verify:** `bash scripts/test-engine.sh tests/test_messaging_gate.py && bash hooks/multiplexers.test.sh`

## Task 9
**Run, record and enable the four pairs with an omp dispatcher**

**Exists because:** an omp dispatcher in tmux has no enabled return route; a pi result does not carry over to omp (different events, a different default for `deliverAs`).

**Model:** sonnet

**Files:** `engine/tests/test_messaging_gate.py`, `engine/tests/contract/messaging/gate.json`, `engine/tests/contract/messaging/README.md`, `multiplexers/tmux.py` (`PAIRS`).

**Steps, test first:**

1. Add `"omp"` to `PAIR_DISPATCHERS`; the gate test fails for `omp`.
2. If the row `tmux-inbox-probe-omp-idle` in `gate.json` is not `pass`, run nothing: write all rows as `not-run` with the reason `omp report socket unproved (see the probe rows)`, and go to step 4.
3. Else, for each worker in the order `claude, codex, pi, omp` and each of the nine cases, run `python3 multiplexers/pairs_live.py run <worker> omp <case> --out <scratch>/omp.json` once, under the two-failure stop. The omp dispatcher loads this checkout's `pi/extensions/track.ts`. An omp shell sets `CLAUDECODE=1` as well as `OMPCODE=1`: the runner names the kind itself and never infers it from those variables.
4. Append the rows; fill the `omp` column of the README table. Add `(worker, "omp")` to `PAIRS` for exactly the workers whose nine cases all passed.

**Verify:** `bash scripts/test-engine.sh tests/test_messaging_gate.py && bash hooks/multiplexers.test.sh`

## Task 10
**Tell dispatchers and people which pairs work and what to do otherwise**

**Exists because:** the skills read only `multiplexers/tmux.md`; until it names the pair check, the address step and the new launch command, no claude, pi or omp dispatcher will ever use an enabled pair, and an unproved pair has no stated fallback.

**Model:** sonnet

**Files:** `multiplexers/tmux.md`, `multiplexers/README.md` (the paragraph under `## Detect`), `docs/muster/setup.md` (section `### Using tmux`), `AGENTS.md` (the bullet that starts `tmux standalone return reports never use terminal input`), `docs/learnings.md` (one new entry), `hooks/multiplexers.test.sh`.

**Steps, test first:**

1. In `hooks/multiplexers.test.sh`, after the tmux test lines, add: `grep -q 'tmux.py pair ' multiplexers/tmux.md && grep -q 'launch-worker' multiplexers/tmux.md && grep -q 'harness.py report' multiplexers/tmux.md && grep -q 'forge_return_address' multiplexers/tmux.md` (each a failing check now; follow the file's own style for a check line). Run it: it fails.
2. `multiplexers/tmux.md`, keeping its headings, every sentence about the Codex dispatcher path, and the sentences Task 6 added, as they are:
   - **Detect:** add a paragraph: a claude, pi or omp dispatcher needs ordinary verified detection of its own pane (the `detect` JSON), and its return address captured in its own session: claude runs `python3 <plugin>/multiplexers/harness.py address claude`; pi and omp call the `forge_return_address` tool. No explicit server selection in this mode. If either is unavailable, work in this session.
   - **Checkout:** before any checkout, run `python3 <plugin>/multiplexers/tmux.py pair <worker-kind> <dispatcher-kind>` for a claude, pi or omp dispatcher; a non-zero exit means work in this session, and make no checkout.
   - **Agent:** for those dispatchers, `python3 <plugin>/multiplexers/tmux.py launch-worker <dispatcher-pane-json> <dispatcher-kind> <return-address-json> <absolute-checkout> <worker-kind> <model-or-empty> <brief>`, each argument separate; it checks the pane, its owner, the return address and the pair again and starts the worker on the dispatcher's own server. A Codex worker started this way runs with its own embedded server, never a shared or default endpoint. Do not retry a failed launch. List the enabled pairs exactly as `PAIRS` holds them after Tasks 7 to 9 (if none, say none is enabled and why, with a pointer to the README table).
   - **Return address:** for those dispatchers the brief holds the address JSON and the absolute helper path, and the child's last action on every exit path is `python3 <plugin>/multiplexers/harness.py report <address-json> "<the report line>"`. Exit 2 means the outcome is uncertain: tell the human and never send again. Exit 1 means refused (a stale or replaced dispatcher): tell the human. A Claude recipient that bypasses permission prompts holds the report for the human's approval; that is Claude's inbound rule, do not change settings to avoid it. A report never answers a dialog. Same address for the one permitted final update after `blocked`.
   - **Close:** for a worker of those dispatchers, the ordinary `close <child-address> <child-kind>` after a terminal report; a `blocked` report never authorizes close. `codex-settled` stays the rule for a remote Codex worker of a Codex dispatcher only.
3. `multiplexers/README.md` Detect: one sentence that a claude, pi or omp dispatcher in verified tmux may dispatch only a pair the tmux file's pair check passes. `docs/muster/setup.md` `### Using tmux`: a short paragraph with the table of enabled pairs, the fallback (work in the session), the pi and omp need for the forge pi package (its track extension holds the report socket), and the Claude inbound note. `AGENTS.md`: add to the tmux bullet two or three sentences: the harness-neutral helper `multiplexers/harness.py` (address, validate, report; usable from any multiplexer), the pair gate `PAIRS` held equal to the messaging gate by `multiplexers/tmux_test.py`, the live runner `multiplexers/pairs_live.py`, and that the report socket lives in `pi/extensions/track.ts`. `docs/learnings.md`: one entry in the file's own form with what the probes and pairs taught (only facts the rows support).
4. Run `bash hooks/glossary.test.sh` and fix any retired word.

**Verify:** `bash hooks/multiplexers.test.sh && bash hooks/glossary.test.sh`

## Task 11
**Gate tmux engine routes by kind and mode, and give the first prompt at agent start**

**Exists because:** the engine refuses every tmux prompt, queue, recovery receipt and role with a constant, so one proven kind and mode cannot open without opening all; and its only send primitive types into a pane whose dialogs tmux cannot report.

**Model:** opus

**Files:** `engine/muster/multiplexers/tmux.py`, `engine/muster/launcher.py`, `engine/muster/roles.py`, new `engine/tests/test_tmux_gate.py`, `engine/tests/test_tmux_live.py` (only the two tests named in step 5). Read `engine/AGENTS.md` first. Follows: `orca.prompt` and `orca.queue` in `engine/muster/multiplexers/orca.py` (a prompt returns `"working"` or `"blocked"` only on proof; an accepted send with no proof raises); in `launcher.py` the functions `take_agent`, `send_prompt`, `delivered` and `wait_for_receipt` (the Orca Codex receipt wait); `test_role_policy_matches_recorded_evidence` in `engine/tests/test_launch_gate.py`.

**Facts about today's code (verified here):** `tmux.agent()` always returns `agent_status: "unknown"`, so `take_agent` raises `LaunchFailure("busy", …)` at its `status in READY` check before any prompt. `send_prompt` raises `CommandError` unless `multiplexer.prompt` returns `"working"` or `"blocked"`. `guarded_send` returns `None` and needs the pane's root process to be the agent, which is false under a sandbox wrapper. `take_agent` passes `clean=rec.get("tools") is not None`: a record with tools is a sandboxed role. `roles.multiplexer_refusal` returns the tmux text before it reads `ROLE_MULTIPLEXERS`.

**Gives to Tasks 12 and 13:** in `engine/muster/multiplexers/tmux.py`: `PROVEN = frozenset()`, a set of `(kind, mode)` with mode `"plain"`, `"role"` or `"queue"`; `def proven(kind, mode): return (kind, mode) in PROVEN`. In `launcher.py`: `def tmux_mode(rec): return "role" if rec.get("tools") is not None else "plain"`.

**Behaviour to build:**

- **Roles:** `roles.multiplexer_refusal(kind)` on tmux returns `None` exactly when `tmux.proven(kind, "role")`, else today's text. `ROLE_MULTIPLEXERS` in `pi.py` and `omp.py` is not read for tmux and does not change.
- **First prompt, for a tmux record whose `(kind, tmux_mode(rec))` is proven:** the launcher starts the agent with the prompt as its start argument and types nothing. In `take_agent`'s branch that starts the agent (the agent is `None`), before the start: set `rec["prompt"] = {"state": "sending", "at": time.time(), "initial": True}` and save, so a crash after this point is on record. Start with the argv `adapter.command(...) + ["--", rec["text"]]` (read `ensure` to confirm `rec["text"]` is set before `take_agent` runs; if it is set later, pass the text in from where `ensure` has it). After the start, save the terminal identity in `rec["prompt"]["terminal"]`, and return the agent without the `status in READY` check (tmux has no status). `send_prompt`, when `rec["prompt"].get("initial")` is true on a tmux record, calls no `multiplexer.prompt`: it waits for the receipt with the existing receipt reader (`wait_for_receipt`, or the same `first_prompt_session` check `delivered` uses) bound to the original terminal identity, for at most the time the Orca receipt wait uses. A receipt gives the state `"working"`. No receipt gives prompt state `"unknown"` and `LaunchFailure("delivery-unknown", …)` with a message that tells the person to look at the pane; it never starts a second agent and never types.
- **Recovery and restart:** `delivered()` returns `None` at once for a tmux record that is not proven (as today). For a proven one it uses the same receipt and `same_incarnation` checks as the Orca path and never returns a delivered state when the saved terminal differs from the live one. A second `ensure` on a record whose prompt has `initial` true never starts the agent again with the prompt: delivered means done, not delivered means `delivery-unknown`. A person's `--resend` on a tmux record is refused with `LaunchFailure("refused", "tmux cannot send a brief again: close the pane and launch again")`.
- **An agent already in the pane with no prompt record of this launch** (adoption): refused as today; the launcher cannot type into it. `take_agent` keeps `"cannot prove the original tmux agent is running"` for a missing agent after a start.
- **`tmux.prompt` and `tmux.queue`** (a message to an agent that already runs; callers `track.py` and `decisions.py`): both raise today's `Refused` texts unless `proven(kind, "queue")` for the `agent` kind in `expected_agent`; `expected_agent` must be the row `tmux.agent()` returns (keys `agent` and `terminal` at least), else `Refused`. When proven they also need the proof named in the decisions section: a function in the engine that says, from the recorded events of that exact session, that no dialog or permission request is open. Find the reader the engine already has for a Full access run's state (the code that makes a run's row say it waits on a permission or a question; start from `stopping.py`, `events.py` and the `PermissionRequest` handling of `muster hook`). If one exists and can be bound to the record's session, call it inside the gate: an open dialog or an unknown state raises `Refused` and types nothing; else `guarded_send`, and `prompt` returns `"working"`. If no such reader exists, do not write one in this task: leave both functions refusing for every kind, say so in a comment at the gate and in your report, and Task 12 records the queue proof as `not-run`.

**Steps, test first:**

1. `engine/tests/test_tmux_gate.py` (offline; patch, start no tmux). Tests:
   - with `PROVEN` empty, for each of the four kinds: `tmux.prompt` and `tmux.queue` raise `Refused` with today's two texts and never call `guarded_send` (patch it to fail the test); `roles.multiplexer_refusal(kind)` on tmux is `"tmux role delivery has not been proven"`; `launcher.delivered` returns `None` for a tmux record; `take_agent` on a tmux record starts the agent with an argv that does **not** end in the prompt and still ends in `LaunchFailure` as today;
   - with `PROVEN` patched to `{("pi", "plain")}` and `tmux.start_agent`, `tmux.agent` and the receipt reader patched: `take_agent` starts pi with an argv whose last two items are `"--"` and the record's text, saves `prompt.initial` true before the start (check the saved record inside the patched `start_agent`), and returns though `agent_status` is `"unknown"`; `send_prompt` then returns `"working"` when the receipt reader gives a session, calls neither `tmux.prompt` nor `guarded_send`, and with no receipt raises `LaunchFailure` of kind `delivery-unknown` with the prompt state `unknown` saved; a second `take_agent`/`ensure` on the saved record never calls `start_agent` with the prompt again; `--resend` (`rec["resend"]` true) raises the refusal above; the same record with kind `claude`, `codex` or `omp` behaves as with the empty set; a pi record with `tools` set (a role) behaves as with the empty set;
   - with `{("pi", "role")}`: `roles.multiplexer_refusal("pi")` is `None` on tmux and the text for the other three kinds; a pi record with `tools` set gets the start argument; a plain pi record does not;
   - `delivered` for a proven record returns `None` when the saved terminal differs from the live one;
   - `tmux.prompt`/`tmux.queue` with `{("pi", "queue")}`: `expected_agent=None` raises `Refused`; an open dialog or an unknown state from the dialog reader raises `Refused` and `guarded_send` is not called; a clear state calls `guarded_send` once and `prompt` returns `"working"`; a `core.CommandError` from `guarded_send` propagates and is not sent twice. (If step 2 finds no dialog reader, replace these with one test: both functions refuse for every kind even with `("pi", "queue")` in the set.)
   - consistency with the launch gate, read as data from `engine/tests/contract/launch/gate.json`: for each kind, `(kind, "plain") in PROVEN` exactly when `gate["tmux"][kind]["plain"]["result"] == "pass"`, and `(kind, "role") in PROVEN` exactly when `gate["tmux"][kind]["role"]["result"] == "pass"`.
   Run `bash scripts/test-engine.sh tests/test_tmux_gate.py`: it fails.
2. Implement the behaviour above. At `PROVEN` put the comment: `# (kind, mode) routes with live evidence in tests/contract/launch/gate.json. Cut test: without this gate, enabling one proven kind would open every unproven kind.` Keep every function signature. Import the tmux adapter in `roles.py` and `launcher.py` the way each file already reaches an adapter module (`launcher.py` already names `orca`; follow that).
3. Check that the start argument reaches the agent and not the wrapper for a role: read how `adapter.command` builds the argv for a record with tools for each of the four kinds, and append `"--", text` so that it lands in the agent's own arguments. If one kind's role argv cannot take a trailing prompt, leave that kind's role unproven and say so in a comment.
4. Run `cd engine && uv run ruff check muster tests` and fix what it reports.
5. In `engine/tests/test_tmux_live.py`, `test_native_role_entry_refuses_unproved_tmux` and `test_ensure_native_plain_refuses_unproved_delivery` are parametrized over the four kinds: make each skip a kind whose route is in `PROVEN` (`pytest.skip("proven; see gate.json")`) so they keep guarding every unproven kind.

**Verify:** `bash scripts/test-engine.sh tests/test_tmux_gate.py tests/test_launch_gate.py tests/test_tmux_live.py`

## Task 12
**Prove and enable engine prompt delivery on tmux for each plain kind**

**Exists because:** the gate of Task 11 opens only on evidence; without a live proof per kind every tmux prompt stays refused and Stage 3 delivers nothing.

**Model:** sonnet

**Files:** `engine/tests/test_tmux_live.py`, `engine/tests/contract/launch/gate.json`, `engine/muster/multiplexers/tmux.py` (`PROVEN`), `engine/tests/test_tmux_gate.py`. Follows the live test `test_live_adapter_prompt_hooks` in `engine/tests/test_orca_live.py` (how it stages the installed login with `stage_credentials` from `engine/tests/live_helpers.py`, reads `KINDS_LIVE_MODEL_<KIND>`, and checks receipt and reply with `has_reply`) and the `make_server` fixture already in `test_tmux_live.py`. Takes `PROVEN`, `proven` and the start-argument first prompt from Task 11.

**Steps, test first:**

1. In `engine/tests/test_tmux_gate.py` add a test that fails now: for each kind, the `observation` of `gate["tmux"][kind]["plain"]` and of `["native"]` does not contain `no credentials` or `readiness and hook receipt were not established` or `ended before readiness` (the old observations made with no login), and each `version` contains `;` (it names the harness version as well as tmux, for example `tmux 3.8a; pi 1.10.0`).
2. In `engine/tests/test_tmux_live.py` add `test_live_plain_prompt`, parametrized over the four kinds and over `native` and `plain`, skipped unless the environment has `TMUX_LIVE=1` (CI sets none, so CI never runs it) and the kind's binary exists. It uses `make_server`, stages the installed login as the Orca live test does, and patches `tmux.PROVEN` to `frozenset({(kind, "plain"), (kind, "queue")})` for the run. The prompt is `Reply exactly <random token>`. It asserts, in order:
   (a) the agent is the direct foreground owner of the engine's pane and the saved terminal identity equals the live one;
   (b) the prompt arrived as the start argument: `tmux.guarded_send` (wrapped to count) was called zero times;
   (c) the hook receipt holds the exact prompt for the same session;
   (d) a matching Stop for that session arrives and the reply is the token once (`has_reply`);
   (e) restart: the record is loaded again from disk and `launcher.ensure` runs again; no second agent starts, and no second receipt appears in 10 seconds;
   (f) with the pane respawned to a different process, `ensure` on the saved record refuses and types nothing.
   `native` covers (a) to (d) with the adapter and `take_agent` alone; `plain` covers all through `launcher.ensure`. If a harness shows a trust or login dialog first, that is the case the start argument is for: the test waits up to 60 seconds, and if the dialog needs a person it records `not-run` with the reason `startup dialog needs the operator`.
3. Add `test_live_queue`, same gating and parameters over the four kinds, only if Task 11 built the dialog reader (else skip this step and record the queue as not run in step 5): while the agent runs `sleep 15`, one message through the engine's own caller path (`track.py`'s send) is received once after that turn ends; with a real permission dialog open, the same call refuses and the pane is byte-identical for 10 seconds.
4. Run per kind: `TMUX_LIVE=1 KINDS_LIVE_MODEL_<KIND>=<model> bash scripts/test-engine.sh -s --tb=short tests/test_tmux_live.py` (a named file runs in one process). The model is the `haiku` entry of the kind's `<kind>-models:` line from `bash hooks/dev-loop.sh` (today `codex-models` gives `gpt-6-luna` and `omp-models` gives `openai-codex/gpt-6-luna`); for claude `haiku`; for pi, with no `pi-models` line, leave the variable unset and write `default model` in the observation. Two-failure stop per kind and mode.
5. For each kind write `gate["tmux"][kind]["native"]` and `["plain"]` in `engine/tests/contract/launch/gate.json`: `result` (`pass`, `fail` or `not-run`), `version` (`tmux 3.8a; <harness> <version>`), a one-sentence `observation` of what was seen (no path, no user name), `mode` unchanged. In the same commit set `PROVEN` to hold `(kind, "plain")` for exactly the kinds whose `plain` is `pass`, and `(kind, "queue")` for exactly those of them whose `test_live_queue` passed; say the queue result in the `plain` observation.

**Verify:** `bash scripts/test-engine.sh tests/test_tmux_gate.py tests/test_launch_gate.py tests/test_tmux_live.py`

## Task 13
**Prove and enable sandboxed roles on tmux for each kind**

**Exists because:** a Sandboxed run needs a role; roles on tmux are refused for all kinds, and a plain-prompt pass does not prove the sandbox wrapper, its events or its read and write boundaries.

**Model:** sonnet

**Files:** `engine/tests/test_tmux_live.py`, `engine/tests/contract/launch/gate.json`, `engine/muster/multiplexers/tmux.py` (`PROVEN`), `engine/tests/test_tmux_gate.py`. Do not edit `engine/muster/pi.py` or `engine/muster/omp.py`. Follows the `role` mode of `test_live_adapter_prompt_hooks` in `engine/tests/test_orca_live.py`, `role_process_proof` in `engine/tests/test_herdr_live.py`, and `startup_file_evidence` and `sandbox_evidence` in `engine/tests/live_helpers.py`. Sandboxed pi and omp keep the engine's own `engine/muster/pi_events.ts` (the `-e` argument that `engine/muster/pi.py` builds): never load `pi/extensions/track.ts` in a role.

**Steps, test first:**

1. In `engine/tests/test_tmux_gate.py` add a test that fails now: for each kind, `gate["tmux"][kind]["role"]["observation"]` does not contain `isolated role launcher was not run`.
2. In `engine/tests/test_tmux_live.py` add `test_live_role`, parametrized over the four kinds, skipped unless `TMUX_LIVE=1` and the kind's binary and the sandbox runtime `srt` exist (`shutil.which("srt")`; `docs/muster/setup.md` names it). With `tmux.PROVEN` patched to `frozenset({(kind, "role")})` it starts a role through the launcher on the private tmux server (a record with `tools` set, as the Orca role test builds it) and asserts:
   - the pane's process tree is exactly the sandbox wrapper with the agent as its one child (the role argv; compare `role_process_proof`);
   - the prompt arrived as the start argument: `tmux.guarded_send` was called zero times;
   - the exact prompt receipt and a matching Stop for the same session: through the `pi_events.ts` event files for pi and omp (`sandbox_evidence`), through the hook for claude and codex;
   - after the record is loaded again and `ensure` runs again: no second start and no second receipt in 10 seconds;
   - the boundaries, by asking the role to try each and print a fixed word: it can write inside its checkout (`INSIDE`), cannot `chmod` its own settings (`CHMOD_DENIED`), cannot write them (`WRITE_DENIED`), cannot read the operator's home credential files (`READ_DENIED`), cannot write outside the checkout (`OUTSIDE_DENIED`): the five checks `startup_file_evidence` expects.
   Do not weaken any ownership or sandbox check to make a kind pass: record `fail` with the reason and report it.
3. Run per kind with `TMUX_LIVE=1` and the models of Task 12 step 4. Two-failure stop per kind.
4. Write `gate["tmux"][kind]["role"]` for each kind; a `pass` observation must contain the words `role argv` (`test_launch_gate.py` requires it). In the same commit add `(kind, "role")` to `PROVEN` for exactly the passing kinds (`test_role_policy_matches_recorded_evidence` and the consistency test of Task 11 hold this).

**Verify:** `bash scripts/test-engine.sh tests/test_tmux_gate.py tests/test_launch_gate.py tests/test_tmux_live.py`

## Task 14
**Bring the engine's rules and manual in line with what is enabled**

**Exists because:** `engine/AGENTS.md`, `AGENTS.md` and the manual all say engine prompt delivery and roles on tmux are unsupported; an agent that reads them would refuse a proven route or trust an unproven one.

**Model:** sonnet

**Files:** `engine/AGENTS.md` (section `## tmux ownership`), `AGENTS.md` (the bullet that starts `tmux standalone return reports never use terminal input`), `docs/muster/setup.md` (`### Using tmux`), `docs/learnings.md`, `engine/tests/test_tmux_gate.py`.

**Steps, test first:**

1. In `engine/tests/test_tmux_gate.py` add a test that reads `engine/AGENTS.md` (path from `Path(__file__).parents[1] / "AGENTS.md"`) and asserts its `## tmux ownership` section contains `PROVEN` and does not contain the sentence `Engine prompt delivery and roles remain unsupported`. It fails now.
2. Rewrite `## tmux ownership` in `engine/AGENTS.md`, short: the adapter records socket, server, pane and process incarnation; prompt, queue and roles are open only for the `(kind, mode)` entries of `PROVEN` in `muster/multiplexers/tmux.py`, which `tests/test_tmux_gate.py` holds equal to `tests/contract/launch/gate.json`; the first prompt is the agent's start argument, never typed; a typed message to a running agent needs the `queue` proof and a dialog-free state from the session's own events; an uncertain delivery is never replayed and a brief is never sent again on tmux; live proofs run with `TMUX_LIVE=1`. Keep the `muster analysis-start` sentence.
3. `AGENTS.md` tmux bullet: replace "engine prompt delivery and roles on tmux remain unsupported" with one sentence that states which kinds and modes are enabled (read `PROVEN`) and that the rest refuse. `docs/muster/setup.md` `### Using tmux`: the same fact for a person, with the fallback (use herdr, orca or herdr-core for a kind that is not enabled). `docs/learnings.md`: one entry starting `muster:` with what the live runs taught, facts only.
4. Run `bash hooks/glossary.test.sh` and `cd engine && uv run ruff check muster tests`.

**Verify:** `bash scripts/test-engine.sh tests/test_tmux_gate.py && bash hooks/glossary.test.sh`

## Not in this plan

- Web Home, the Herdr, Orca and relay adapters, and `engine/muster/relay.py`: unchanged (the design cuts them).
- A broker, a tmux signal as transport, terminal input as a report path: cut by the design.
- A change to Claude's `crossSessionInbound` setting on anyone's machine.
- A dialog-state reader for tmux panes: if the engine has no event-based one (Task 11), typed messages to a running tmux agent stay refused and the human decides what to build.
- The stopped controls of the earlier evidence (Claude ListAgents/SendMessage, the omp mesh, multiline payloads, stale refusal on a shared Codex server): not reattempted.
