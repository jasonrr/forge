# The person runs a command for an agent without a stop in the work

**Goal:** when a command needs the person at a terminal (a sudo password, a login), the agent starts it in a new terminal of its multiplexer, asks with a request that links to that terminal, and reads the result itself. A new skill, text in the multiplexer files and two test edits: no code of Home or the engine changes.

**Design:** `docs/decisions/2026-12-25-person-runs-a-command.md`

**Branch:** `feat/there-are-times-when-forge-asks-me-to-ru`

**Verify the whole feature:** `bash hooks/standards.test.sh && bash hooks/glossary.test.sh && bash hooks/multiplexers.test.sh && bash hooks/session-start.test.sh && node --test home/contract.test.js`

Followed: `multiplexers/AGENTS.md` (one file per multiplexer with the same headings; verify each flag against `--help`; no typed command outside the allowed list), `skills/AGENTS.md` (a skill holds no multiplexer command and reads `multiplexers/README.md`), `hooks/AGENTS.md` (`hooks/routing.md` is the single copy of the routing block), root `AGENTS.md` (prefer the platform's own feature; GLOSSARY words), design `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md` (what still types). No learning subject applies. The skill follows the form of `skills/update/SKILL.md`, the last skill added (#672). Facts checked on this machine on 2026-12-25 are in the design's Evidence paragraph.

## Task 1
**Each multiplexer file says how to start, link, read and end a command for the person**

**Exists because:** without these lines an agent has no command to start a terminal the person can reach, so it goes on writing "please run X" and stops.

**Model:** sonnet

**Files:** `hooks/multiplexers.test.sh`, `multiplexers/README.md`, `multiplexers/herdr-app.md`, `multiplexers/herdr.md`, `multiplexers/orca.md`, `multiplexers/tmux.md`, `multiplexers/relay.md`, `multiplexers/AGENTS.md`. **Gives to Task 2:** the heading `## A command for the person`, exact, in each of the five multiplexer files, with lines named Start, Link, Read and End.

**Steps, test first:**

1. In `hooks/multiplexers.test.sh`, follow the pattern of the loop over `"${ADAPTERS[@]}"` that counts "From a skill that is already in the track's worktree:". Directly after the line `grep -qF -- '**Track**, optional,' multiplexers/README.md || fail "multiplexers/README.md does not describe Track"` add:

   ```bash
   # A command that needs the person at a terminal (design docs/decisions/2026-12-25-person-runs-a-command.md): every
   # multiplexer file has its own lines under the same heading, and skills/terminal/SKILL.md holds the steps.
   grep -qF -- '**A command for the person**' multiplexers/README.md || fail "multiplexers/README.md does not describe A command for the person"
   for name in "${ADAPTERS[@]}"; do
     [ "$(grep -cxF -- '## A command for the person' "multiplexers/$name.md" || true)" = 1 ] || fail "multiplexers/$name.md: heading '## A command for the person' is not there once"
   done
   ```

   In the same file, add a third entry to `ALLOWED_TYPED`, after the two that are there, and change the comment above the array from "Orca's start lines for Codex and for a never-ask Claude." to "Orca's start lines for Codex and for a never-ask Claude, and Orca's start of a command for the person in a terminal of its own, which is no agent's.":

   ```bash
       '    orca terminal create --worktree "path:<folder>" --title <name> --command '"'"'<command>; echo "exit=$?"'"'"' --json'
   ```

   Run `bash hooks/multiplexers.test.sh`: it must fail on the README sentence.

2. `multiplexers/README.md`: at the end of the first paragraph (the one that ends "a file without it means there is nothing to do."), add this sentence: `**A command for the person** holds the lines that start a command which needs a person at a terminal (a password, a login) in a terminal of its own, link to it, read its result and end it; the steps are in \`skills/terminal/SKILL.md\`.` (In the file the inner backticks are plain backticks.)

3. At the end of each multiplexer file, add its section, exactly. In every section `<name>`, `<folder>` and `<command>` are the skill's.

   `multiplexers/herdr-app.md`:

   ```markdown
   ## A command for the person

   - **Start:** `hc run --bg --no-notify --name <name> --cwd <folder> -- sh -c '<command>'`
   - **Link:** when `~/.forge/person-terminal` has a line `herdr-app <address>`: that address, then `?arg=<name>`. Else none.
   - **Read:** `hc get <name> --json`: `.state` is `finished` and `.exit_code` is the code once it ended; `live` means it still waits. Then `hc read --lines 40 <name>`.
   - **End:** `hc rm <name>` once it is finished. On Stop, `hc kill <name>` first.
   ```

   `multiplexers/tmux.md`:

   ```markdown
   ## A command for the person

   These lines need your own pane (`$TMUX` is set); without it there is no Start line. `<session>` is what `tmux display-message -p '#S'` prints.

   - **Start:** `tmux new-window -d -n <name> -c <folder> 'trap : INT; <command>; echo "exit=$?"; trap "" INT; exec tail -f /dev/null'`. The window stays until End, also after ctrl+c, so its output can be read.
   - **Link:** when `~/.forge/person-terminal` has a line `tmux <address>`: that address, then `?arg=<session>:<name>`. Else none.
   - **Read:** `tmux capture-pane -p -t <session>:<name>`: the output, then a line `exit=<code>`. Without that line it still waits.
   - **End:** `tmux kill-window -t <session>:<name>`.
   ```

   `multiplexers/herdr.md`:

   ```markdown
   ## A command for the person

   Not proven live.

   - **Start:** `python3 <plugin>/multiplexers/harness.py herdr-start "$HERDR_WORKSPACE_ID" <folder> <name> -- sh -c '<command>; echo "exit=$?"'`. The command is the pane's own program in a new tab labelled `<name>`, and nothing is typed. It prints the pane id. Exit 1: nothing was made, a failed Start. Exit 2: the tab may exist, so look with `herdr pane list --workspace "$HERDR_WORKSPACE_ID"` and never start again on a guess; with no such tab it is a failed Start.
   - **Link:** when `~/.forge/person-terminal` has a line `herdr <address>`: that address, with nothing added. It opens herdr, and the person picks the tab `<name>`. Else none.
   - **Read:** `herdr pane read <pane-id> --source recent --lines 40`: the output, then a line `exit=<code>`. Without that line it still waits.
   - **End:** `herdr pane close <pane-id>`. Only this pane.
   ```

   `multiplexers/orca.md`:

   ```markdown
   ## A command for the person

   Not proven live. There is no Link line: the person finishes the command in the Orca app, in the terminal titled `<name>`.

   **Start:**

       orca terminal create --worktree "path:<folder>" --title <name> --command '<command>; echo "exit=$?"' --json

   `<folder>` is a checkout that Orca knows. The handle is `.result.terminal.handle`. Orca types this one line into the new terminal's own shell, which is no agent's, and nothing else is typed.

   - **Read:** `orca terminal read --terminal <handle> --screen --json`: `.result.terminal.tail` is the screen's lines, with a line `exit=<code>` once it ended. Without that line it still waits.
   - **End:** `orca terminal close --terminal <handle> --json`.
   ```

   `multiplexers/relay.md`:

   ```markdown
   ## A command for the person

   The relay has no terminal, so there is no Start line: the person runs the command by hand.
   ```

4. `multiplexers/AGENTS.md`, under `## The multiplexer files`, add one bullet at the end of that list (in the file the inner backticks are plain backticks): `- \`## A command for the person\` is in every multiplexer file, and \`skills/terminal/SKILL.md\` holds its steps (design \`docs/decisions/2026-12-25-person-runs-a-command.md\`). Its Orca start line is the third entry of \`ALLOWED_TYPED\` in \`hooks/multiplexers.test.sh\`: Orca types it into a new terminal of its own, never into an agent's. The Herdr app and tmux lines were run on 2026-12-25; the herdr and Orca sections say "Not proven live".`

5. Run `bash hooks/multiplexers.test.sh`. If a check that this plan does not name fails on one of the new lines, do not change the check: report the failing line and stop.

**Verify:** `bash hooks/multiplexers.test.sh`

## Task 2
**The skill /forge:terminal holds the steps, and the routing block names it**

**Exists because:** the multiplexer lines are used only when something sends an agent to them. A skill is found by its name in every harness and knows the plugin's folder; a line in the routing block alone cannot give that folder.

**Model:** sonnet

**Files:** `skills/terminal/SKILL.md` (new), `hooks/multiplexers.test.sh`, `hooks/session-start.test.sh`, `hooks/routing.md`, `skills/README.md`, `skills/AGENTS.md`, `README.md`. **Takes from Task 1:** the heading `## A command for the person` in each multiplexer file and its lines Start, Link, Read, End.

**Steps, test first:**

1. In `hooks/multiplexers.test.sh` change `SKILLS=(plan start pause review-branch brainstorm debug)` to `SKILLS=(plan start pause review-branch brainstorm debug terminal)`. In `hooks/session-start.test.sh`, directly after the line that ends `test("question dialog tool")' >/dev/null`, add:

   ```bash
   run "$t/new" | jq -e '.hookSpecificOutput.additionalContext | test("/forge:terminal") and test("sudo -n")' >/dev/null
   ```

   Run both tests: both must fail.

2. Create `skills/terminal/SKILL.md` with exactly this content:

   ```markdown
   ---
   name: terminal
   description: Use when a command needs the person at a terminal and you cannot run it yourself, such as sudo that asks for a password, a login that opens a prompt, or a program that takes the whole screen. Starts the command in a terminal of its own, asks the person to finish it there, then reads the result. Use it instead of writing "please run this" in plain text.
   ---

   # A command for the person

   You have a command that needs a person at a terminal. Never ask in plain text for the person to run it: a plain-text ask shows only as a stopped agent.

   1. **Try without the person, only where nothing is skipped.** `sudo -n <the command>` works when no password is needed. A login may already have its token in the environment. Never add a flag that answers a confirmation for the person (`--yes`, `--force`): a question the command asks is the person's to answer. If this worked, you are done.
   2. **Multiplexer.** Read `multiplexers/README.md` in this plugin (`../../multiplexers/README.md` relative to the directory this SKILL.md is in) and do its Detect: it names the multiplexer this session is in, or none, and that multiplexer's file. Its `## A command for the person` has the lines Start, Link, Read and End. With no multiplexer, or a file with no Start line, start nothing: do step 4 with the command and its folder shown for the person to run by hand, ask them to answer with what it printed, and stop after their answer.
   3. **Start.** Pick `<name>`: `run-` and a few words, at most 32 of `a-z`, `0-9` and `-`, and not in use. `<folder>` is the absolute folder the command runs in. `<command>` is one shell line. When it holds a `'`, write it to the file that `mktemp "${TMPDIR:-/tmp}/forge-run.XXXXXX"` prints, use `sh <that file>` as `<command>`, and remove the file in step 6. Run the Start line: it starts the command in a terminal of its own and returns at once. If it fails, go on as step 2 says for a file with no Start line.
   4. **Ask** with your question dialog tool. The question holds the command in backticks, one line on why you cannot run it, and the sentence "It waits in the terminal `<name>`. Finish it there, then answer." When the Link line gives an address, add it on a line of its own, as a bare address: it opens that terminal in a browser. The answers are `Done`, `It failed` and `Stop`.
   5. **Read** after the answer, with the Read line: the last lines and the exit code. The answer is not the result. When the command still waits and the answer was not `Stop`, say so and ask again.
   6. **End** the terminal with the End line, also on `Stop`. Then go on with your work, with the result you read.

   Nothing here types into an agent's terminal: the terminal is new, and the command is its start line.
   ```

3. In `hooks/routing.md`, add one new line directly after the line that starts `When you need an answer from the human, ask with your question dialog tool` (and before the line that starts `How much you decide without the human is the mode`). The line, exactly:

   ```
   When a command needs the human at a terminal (sudo asks for a password, a login opens a prompt, a program takes the whole screen), first try `sudo -n` or a token that is already set, and never add a flag that answers a confirmation for the human. If that fails, never ask in plain text for the human to run it: run /forge:terminal, which starts the command in a terminal of its own, asks the human to finish it there, and reads the result.
   ```

   Change no other line: `home/contract.test.js` pins the words of the mode line, and `hooks/session-start.test.sh` needs `</dev-loop>` as the last line.

4. Name the new skill where the others are named, following the entry for `update` in each place: a row for `terminal` in the table of `skills/README.md` (when: "A command needs the person at a terminal: a sudo password, a login."; what it leaves: "The command run in a terminal of its own, a request on Home that links to it, and its result read by the agent."), one bullet in `README.md` after the `/forge:update` bullet (`- \`/forge:terminal\` starts a command that needs you at a terminal (a sudo password, a login) in a terminal of its own and asks you on Home to finish it there. [docs/install.md](docs/install.md) says how to open that terminal in a browser.`, with plain backticks), and change the count of skills in three places: `skills/AGENTS.md` ("the ten skills" to "the eleven skills"), `skills/README.md` line 3 ("Forge has ten" to "Forge has eleven") and `README.md` near line 46 ("Ten skills: the four steps of the loop and six others" to "Eleven skills: the four steps of the loop and seven others"). Before you change the count, run `ls -d skills/*/ | wc -l` and write the number it prints after the new folder exists, as a word.

5. Run `bash hooks/multiplexers.test.sh`, `bash hooks/session-start.test.sh`, `node --test home/contract.test.js`, `bash hooks/glossary.test.sh`, `bash hooks/standards.test.sh` and `node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs`. All pass. If a check that this plan does not name fails on the new skill, do not change the check: report it and stop.

**Verify:** `bash hooks/session-start.test.sh && bash hooks/multiplexers.test.sh`

## Task 3
**The install page says how to set up the browser terminal**

**Exists because:** the link in the request works only after the person starts `ttyd` and writes its address to `~/.forge/person-terminal`; nothing else tells them how, and a wrong `ttyd` line lets any web page type into their terminals.

**Model:** sonnet

**Files:** `docs/install.md`.

**Steps:**

1. In `docs/install.md`, add this section directly before the line `## Herdr mod`, following the form of `## Web Home` above it:

   ```markdown
   ## A terminal in the browser (optional)

   An agent sometimes needs you at a terminal: `sudo` asks for your password, or a login opens a prompt. The agent then starts the command in a terminal of its own and asks you on Home to finish it there (`/forge:terminal`). With this setup the request has a link that opens that terminal in a browser, also on your phone. Without it you open the terminal in your multiplexer.

   Forge does not serve the terminal. [ttyd](https://github.com/tsl0922/ttyd) does, with your multiplexer's own attach command:

       brew install ttyd

   | Multiplexer | Keep this running | Line in `~/.forge/person-terminal` |
   |---|---|---|
   | Herdr desktop app | `ttyd -W -O -a -i 127.0.0.1 -p 7681 hc attach` | `herdr-app <address>` |
   | tmux | `ttyd -W -O -a -i 127.0.0.1 -p 7682 tmux attach -t` | `tmux <address>` |
   | herdr | `ttyd -W -O -i 127.0.0.1 -p 7683 herdr` (the link opens herdr, not the one tab) | `herdr <address>` |
   | Orca | None. Finish the command in the Orca app. | None |

   `-W` lets you type. `-O` refuses a connection that another web page in your browser starts: never leave it out. `-a` lets the link name the terminal.

   `<address>` has no `/` at the end. On this machine only, it is `http://127.0.0.1:<port>`. For your other devices, run this once for each port you use, as for web Home, and write `https://<this machine's tailnet name>:<port>` instead:

       tailscale serve --bg --https=<port> http://127.0.0.1:<port>

   The page has no password of its own. Whoever can open the address can type in every terminal of that multiplexer, your agents' too. On the tailnet that is every device that your tailnet's access rules let reach the port: with more than one user, limit the port there or add `-c <user>:<password>` to the `ttyd` line.

   Checked on 25 December 2026 with ttyd 1.7.7 on `127.0.0.1`: the link and typing for the Herdr desktop app and tmux, and that `-O` refuses another origin. The `tailscale serve` line follows web Home's and was not run with `ttyd`.
   ```

2. Run `bash hooks/glossary.test.sh` and `bash hooks/standards.test.sh`. Both pass.

**Verify:** `grep -q 'person-terminal' docs/install.md && bash hooks/glossary.test.sh`

## Not in this plan

- No code of Home or the engine. The request is an ordinary question request.
- A Codex question in a Full access run reaches Home as plain text, so the link shows as text to copy, not as a link.
- The routing line reaches only a repository with `routing: on`. Elsewhere the skill is found by its description.
- Not proven: the herdr and Orca lines live, and the browser terminal over `tailscale serve`.
- Sandboxed roles: unchanged.
