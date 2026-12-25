---
name: terminal
description: Use when a command needs the person at a terminal and you cannot run it yourself, such as sudo that asks for a password, a login that opens a prompt, or a program that takes the whole screen. Starts the command in a terminal of its own, asks the person to finish it there, then reads the result. Use it instead of writing "please run this" in plain text.
---

# A command for the person

You have a command that needs a person at a terminal. Never ask in plain text for the person to run it: a plain-text ask shows only as a stopped agent.

1. **Try without the person, only where nothing is skipped.** For a `sudo` command, run it with `sudo -n` in place of `sudo`: that works when no password is needed. A login may already have its token in the environment. Never add a flag that answers a confirmation for the person (`--yes`, `--force`): a question the command asks is the person's to answer. If this worked, you are done.
2. **Multiplexer.** Read `multiplexers/README.md` in this plugin (`../../multiplexers/README.md` relative to the directory this SKILL.md is in) and do its Detect: it names the multiplexer this session is in, or none, and that multiplexer's file. Its `## A command for the person` has the lines Start, Link, Read and End. With no multiplexer, or a file with no Start line, start nothing: do step 4 with the command and its folder shown for the person to run by hand, and ask them to answer with what it printed. Their answer is then the result: steps 5 and 6 do not apply, and you go on with your work.
3. **Start.** Pick `<name>`: `run-` and a few words, at most 32 of `a-z`, `0-9` and `-`, and not in use. `<folder>` is the absolute folder the command runs in. `<command>` is one shell line. When it holds any character but letters, digits, spaces and `-`, `_`, `.`, `/`, `=`, `:`, write it to the file that `mktemp "${TMPDIR:-/tmp}/forge-run.XXXXXX"` prints, use `sh <that file>` as `<command>`, and remove the file in step 6. Run the Start line: it starts the command in a terminal of its own and returns at once. If it fails, go on as step 2 says for a file with no Start line.
4. **Ask** with your question dialog tool. The question holds the command as you first had it, in backticks, never the `sh <file>` form: the person must see what runs before they type a password. It also holds one line on why you cannot run it, and the sentence "It waits in the terminal `<name>`. Finish it there, then answer." When the Link line gives an address, add `[Open the terminal](<that address>)` on a line of its own: it opens that terminal in a browser. The answers are `Done`, `It failed` and `Stop`.
5. **Read** after the answer, with the Read line: the last lines and the exit code. The answer is not the result. When the command still waits and the answer was not `Stop`, say so and ask again. When the terminal is gone, the result is not known: say so, and ask the person what it printed.
6. **End** the terminal with the End line, also on `Stop`. Then go on with your work, with the result you read.

Never type into that terminal, and never send it a key: only the person answers its prompts. Nothing here types into an agent's terminal either: the terminal is new, and the command is its start line.
