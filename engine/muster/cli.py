import argparse
import importlib
import signal
import sys
import threading

from . import config

SUBCOMMANDS = {  # name → (sibling module, function); resolved relative to this package
    "tick": ("intake", "tick"),
    "recover": ("intake", "recover"),
    "launch": ("adhoc", "launch"),
    "flush": ("runs", "flush_command"),
    "hook": ("events", "hook"),
    "cleanup": ("cleanup", "cleanup"),
    "open": ("cleanup", "open_workspace"),
    "recommend": ("decisions", "recommend"),
    "decisions": ("inbox", "main"),
    "card": ("inbox", "card_cmd"),
    "archive": ("inbox", "archive"),
    "activated": ("decisions", "activated"),
    "plan": ("pipeline", "check"),
    "release-code": ("release_code", "check"),
    "release": ("release", "reopen"),
    "report": ("report_facts", "main"),
    "status": ("status", "main"),
    "track": ("track", "track"),
    "reply": ("track", "reply"),
    "message": ("track", "message"),
    "analysis-start": ("track", "analysis_start"),
    "interrupt": ("track", "interrupt"),
    "stop": ("stopping", "stop"),
    "approve": ("track", "approve"),
    "relay": ("relay", "main"),
    "chat": ("chat", "command"),
    "assistant": ("assistant", "main"),
    "serve": ("serve", "serve"),
}


def setup(parser):
    sub = parser.add_subparsers(dest="muster_command", required=True)
    sub.add_parser("tick", help="poll the label and launch new work").add_argument("--dry-run", action="store_true")
    sub.add_parser("stop", help="stop a Sandboxed run and keep its worktree").add_argument("card")
    p = sub.add_parser("recover", help="resume or resend a launch")
    p.add_argument("card")
    p.add_argument("--background", action="store_true", help="retry a failed launch in a detached process; Home shows its outcome")
    p.add_argument("--resend", action="store_true")
    p.add_argument("--adopt", action="store_true")
    p.add_argument("--state", help="name the stored state of a run that has none, or whose records do not fit it")
    p = sub.add_parser("launch", help="start a Sandboxed run")
    for flag in ("--cwd", "--title"):
        p.add_argument(flag, required=True)
    p.add_argument("--branch", default=None, help="<feat|fix|chore|deps>/<name>; with --issue it may be left out")
    p.add_argument("--brief", default=None)
    p.add_argument("--plan", default=None,
                   help="run a forge-format plan file inside the clone (relative to --cwd) as a pipeline with a walled "
                        "coder and reviewer per task")
    p.add_argument("--design", default=None,
                   help="use an approved design inside the clone (relative to --cwd) to write the plan with a walled planner, "
                        "then run it")
    p.add_argument("--bug", default=None,
                   help="start a run for a bug report (relative to the shell's folder). A walled debugger finds the root "
                        "cause, you choose fix it or "
                        "leave it, and a fix is planned and built from it")
    p.add_argument("--issue", type=int, default=None, help="tie the run to this issue: its pull request body ends Closes #<n>")
    p.add_argument("--mode", default=None, choices=["ask", "auto", "yolo"],
                   help="with --plan, --design or --bug: what the run's orchestrator may answer for you; ask (the "
                        "default) starts none, and every question is yours")
    p.add_argument("--base", default=None, help="default: the repos entry's @base, else origin's default branch")
    p.add_argument("--model", default=None)
    p.add_argument("--agent", default=None, choices=config.KINDS, help="the agent kind for this run (default: the agent_kind setting)")

    p.add_argument("--role", default=None, choices=["coder", "debugger"],
                   help="wall the agent into this role's contract (muster/roles.py); required with --brief")
    p.add_argument("--verify", default=None,
                   help="with --role coder: the command that must pass, inside the wall, before muster publishes")
    sub.add_parser("flush", help="deliver hook events a pane could not").add_argument(
        "--once", action="store_true", help="do not flush again half a minute later")
    p = sub.add_parser("hook", help="agent hook entry point; reads the hook payload on stdin")
    p.add_argument("event", choices=["notification", "prompt", "session-end", "stop", "permission", "ask"])
    p.add_argument("--card", default=None)
    p.add_argument("--orchestrator", action="store_true", help="set by the run's orchestrator session's own hooks")
    sub.add_parser("cleanup", help="close finished workspaces").add_argument("--dry-run", action="store_true")
    p = sub.add_parser("recommend", help="record the coordinator's recommendation on a finished build")
    p.add_argument("run_card", metavar="run-card")
    p.add_argument("--pr", required=True)
    p.add_argument("--head", required=True)
    p.add_argument("--choice", required=True, choices=["merge", "send-back", "nothing"])
    p.add_argument("--review", required=True, help="file with the review text")
    p.add_argument("--feedback", default=None, help="file with the feedback to send the agent (needed for send-back)")
    p.add_argument("--summary", default=None, help="file with the card's short summary; the review stays whole above it. "
                   "For a build it (or the review, when there is no summary) must hold the lines "
                   "'Merge triggers: …' and 'After merge: …'")
    p.add_argument("--activation", required=True, help="file with the checked activation handoff; its text is "
                                                         "'none: <why>' when there is nothing to activate")
    p = sub.add_parser("track", help="make or bind a Full access track")
    p.add_argument("--cwd")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--bind", action="store_true")
    mode.add_argument("--release", action="store_true")
    mode.add_argument("--resolve", action="store_true")
    mode.add_argument("--detect", action="store_true")
    p.add_argument("--multiplexer", choices=("orca", "herdr", "tmux", "rex"))
    p.add_argument("--pane")
    p.add_argument("--agent", choices=("claude", "codex", "pi", "omp"))
    p.add_argument("--reporter", type=int)
    p = sub.add_parser("reply", help="send the human's text to the agent of a Full access run")
    p.add_argument("card")
    p.add_argument("--text", required=True)
    p.add_argument("--image", action="append", default=[], metavar="PATH",
                   help="a picture file to name in the message (PNG, JPEG, GIF or WebP, at most 4)")
    binding = p.add_mutually_exclusive_group()
    binding.add_argument("--expect-ask", help="send only when the question matches this id (empty means no displayed question)")
    binding.add_argument("--session", help="send only when the session that takes the Reply has this id")
    p = sub.add_parser("message", help="deliver a coordinator's message to a recorded run's agent, by its inbox or its Codex server")
    p.add_argument("card")
    p.add_argument("--file", required=True)
    sub.add_parser("analysis-start", help="start Claude in a recorded analysis workspace (Orca, tmux, Rex or herdr)").add_argument("terminal")
    p = sub.add_parser("interrupt", help="stop a Full access run's working agent, by its inbox or its Codex server")
    p.add_argument("card")
    p.add_argument("--session", help="stop only when the session that takes the Stop has this id")
    p = sub.add_parser("approve", help="answer the pending approval of a Full access run's Codex agent through its own server")
    p.add_argument("card")
    p.add_argument("--expect", required=True, help="the id of the command Home drew: the status's approve.id")
    how = p.add_mutually_exclusive_group(required=True)
    how.add_argument("--allow", action="store_true")
    how.add_argument("--deny", action="store_true")
    p.add_argument("--message", help="with --deny: the reason, sent to the agent as its next message")
    p = sub.add_parser("assistant", help="an isolated Auto conversation for general chat or a Sandboxed run")
    assistant = p.add_subparsers(dest="assistant_command", required=True)
    assistant.add_parser("info", help="report chat availability without starting it").add_argument("scope")
    assistant.add_parser("open", help="open or resume the chat").add_argument("scope")
    assistant.add_parser("record-review").add_argument("file")
    p = sub.add_parser("relay", help="an ACP agent held by a process, its events on a socket")
    relay = p.add_subparsers(dest="relay_command", required=True)
    p = relay.add_parser("run", help="hold one agent and serve its events until it ends")
    p.add_argument("--id", required=True)
    p.add_argument("--kind", required=True, choices=["claude", "codex", "pi", "omp"])
    p.add_argument("--cwd", required=True)
    p.add_argument("--track", help=argparse.SUPPRESS)
    p.add_argument("--assistant-scope", help=argparse.SUPPRESS)
    p.add_argument("--load", default=None, help="an ACP session id to load instead of a new session")
    p.add_argument("--model", default=None, help="the model the agent starts with; the agent's own when not given")
    p.add_argument("--mode", default=None, choices=["ask", "auto", "yolo"],
                   help="at auto or yolo a Claude is not asked about a permission; it is denied at once")
    p = relay.add_parser("start", help="start a relay in a folder and print its id")
    p.add_argument("--kind", required=True, choices=["claude", "codex", "pi", "omp"])
    p.add_argument("--cwd", required=True)
    p.add_argument("--model", default=None, help="the model the agent starts with; the agent's own when not given")
    p.add_argument("--mode", default=None, choices=["ask", "auto", "yolo"],
                   help="at auto or yolo a Claude is not asked about a permission; it is denied at once")
    p = relay.add_parser("track", help="move a relay's binding to a Git checkout")
    p.add_argument("id")
    p.add_argument("--cwd", required=True)
    relay.add_parser("route", help="resolve the relay track of the owning hook on stdin")
    relay.add_parser("end-assistants", help="end each idle Forge Assistant; its next message opens the same chat with the installed code")
    relay.add_parser("list", help="every relay, from the registry files").add_argument("--json", action="store_true")
    for name, text in (("watch", "print the relay's events, one JSON object a line"), ("send", "send the agent a message"),
                       ("answer", "answer one of the agent's requests"), ("retry-review", "retry this run’s failed Assistant review"), ("cancel", "cancel the running turn"),
                       ("unqueue", "remove a waiting message"), ("offer", "answer a start that Forge Assistant proposed"), ("force", "interrupt for a waiting message"), ("end", "end the relay"), ("restart", "start an ended relay again")):
        p = relay.add_parser(name, help=text)
        p.add_argument("id")
        p.add_argument("--track", help="refuse if the relay no longer owns this checkout")
        if name == "restart":
            p.add_argument("--idle", action="store_true", help="restart a running relay too, when it is idle; refused with: not idle")
        if name == "send":
            p.add_argument("--text", required=True, help="write --text=<words> when they start with -")
            p.add_argument("--image", action="append", default=[], metavar="PATH",
                           help="a picture file to send with the message (PNG, JPEG, GIF or WebP, at most 4)")
        if name == "retry-review":
            p.add_argument("--failure", required=True, help="the review failure displayed in Home")
        if name == "answer":
            p.add_argument("--request", required=True)
            p.add_argument("--changes", help="selected Assistant issue change indexes and images as JSON")
            how = p.add_mutually_exclusive_group(required=True)
            how.add_argument("--allow", action="store_true")
            how.add_argument("--deny", action="store_true")
            how.add_argument("--choice", type=int, help="the number of one answer in the request event's options")
        if name in ("unqueue", "force"):
            p.add_argument("--q", metavar="TOKEN", required=True)
        if name == "offer":
            p.add_argument("--offer", metavar="TOKEN", required=True)
            p.add_argument("--how", choices=["taken", "started", "refused", "lost", "declined"], required=True)
            p.add_argument("--link", metavar="ADDRESS", help="with --how started: the address in Home of what started")
    p = sub.add_parser("chat", help="the chat of a Full access run's terminal agent")
    chat = p.add_subparsers(dest="chat_command", required=True)
    p = chat.add_parser("watch", help="print the chat of a Full access run's terminal agent as JSON lines, then follow it")
    p.add_argument("card")
    p.add_argument("--session", help="print it only when the run's chat is of the session with this id")
    sub.add_parser("serve", help="the process that starts relays and carries requests to them").add_argument(
        "--restart", action="store_true", help="end the running server and start a new one; relays keep running")
    p = sub.add_parser("open", help="open an analysis workspace muster owns")
    p.add_argument("--cwd", required=True)
    p.add_argument("--label", required=True)
    p = sub.add_parser("decisions", help="the open requests and what awaits review; answer them")
    inbox = p.add_subparsers(dest="decisions_command", required=True)
    inbox.add_parser("list", help="open requests, reviews due and blocked cards").add_argument("--json", action="store_true")
    inbox.add_parser("show", help="one request, as JSON").add_argument("id")
    p = inbox.add_parser("answer", help="answer a request (write --text=<words> when they start with -)")
    p.add_argument("id")
    how = p.add_mutually_exclusive_group(required=True)
    how.add_argument("--choice", action="append", help="a label, once per question; a multi-select takes a JSON array")
    how.add_argument("--text")
    how.add_argument("--allow", action="store_true")
    how.add_argument("--deny", action="store_true")
    p.add_argument("--message", help="with --deny: the reason the builder sees")
    p = sub.add_parser("plan", help="read a plan file as the pipeline would")
    plan = p.add_subparsers(dest="plan_command", required=True)
    p = plan.add_parser("check", help="exit 0 when `launch --plan` would accept the file, 1 with the reason when not")
    p.add_argument("file")
    p.add_argument("--json", action="store_true")
    sub.add_parser("report", help="read saved evidence for a connected repository as JSON").add_argument("repo")
    sub.add_parser("release", help="reopen the Release request for waiting changes; deploys nothing").add_argument("repo")
    p = sub.add_parser("release-code", help="the release code web Home asks for")
    code = p.add_subparsers(dest="release_code_command", required=True)
    code.add_parser("check", help="read a code on stdin: exit 0 when it matches, 1 when not, 2 when none is set, 3 on a failure, 4 when the stored code cannot be read")
    sub.add_parser("status", help="every live run and what waits on a person, as one JSON object").add_argument(
        "--json", action="store_true")
    sub.add_parser("archive", help="end a run for good: a Sandboxed run moves to gone and its sessions close").add_argument("card")
    p = sub.add_parser("activated", help="record that a run's merged change is active, with the evidence")
    p.add_argument("card")
    p.add_argument("--evidence", required=True, help="file with the command of the live check and its output")
    p.add_argument("--unverified", action="store_true",
                   help="the human reported it done and it could not be checked: the file says why")
    sub.add_parser("card", help="another name of muster archive: muster card archive <id>").add_argument(
        "args", nargs=argparse.REMAINDER)
    return sub


def standalone(argv=None):
    """The `muster` console command."""
    parser = argparse.ArgumentParser(prog="muster", description="Human-directed coding agents in terminal panes")
    sub = setup(parser)
    sub.add_parser("settings", help="read or update settings as JSON")
    sub.add_parser("configure", help="ask for the main settings and write config.toml")
    args = parser.parse_args(argv)
    if args.muster_command == "settings":
        from . import settings

        return settings.main()
    if args.muster_command == "configure":  # before load_file: it works with no config.toml yet
        from . import configure

        return configure.main(args)
    if args.muster_command == "release-code":  # also before load_file: no config.toml needed
        from . import release_code

        return release_code.check(args)
    return main(args)


def main(args):
    if threading.current_thread() is not threading.main_thread():
        return dispatch(args)

    def terminate(signum, frame):
        raise SystemExit(128 + signum)

    previous = {sig: signal.signal(sig, terminate) for sig in (signal.SIGHUP, signal.SIGTERM)}
    try:
        return dispatch(args)
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


def dispatch(args):
    is_hook = args.muster_command == "hook"
    try:
        config.load_file()
        module, fn = SUBCOMMANDS[args.muster_command]
        return getattr(importlib.import_module(f"{__package__}.{module}"), fn)(args) or 0
    except config.ConfigError as e:
        print(e, file=sys.stderr)
        return 0 if is_hook else 2  # a hook never fails the agent
    except Exception as e:  # noqa: BLE001 — same rule; anything else is a bug, logged not raised
        if not is_hook:
            raise
        print(f"muster hook: {e}", file=sys.stderr)
        return 0
