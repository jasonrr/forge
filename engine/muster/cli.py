import argparse
import importlib
import sys

from . import config

AGENT_RUN = ("done", "propose", "duplicate")  # hook events the pane agent runs from its shell
SUBCOMMANDS = {  # name → (sibling module, function); resolved relative to this package
    "tick": ("intake", "tick"),
    "recover": ("intake", "recover"),
    "launch": ("adhoc", "launch"),
    "flush": ("runs", "flush_command"),
    "hook": ("events", "hook"),
    "cleanup": ("cleanup", "cleanup"),
    "open": ("cleanup", "open_workspace"),
    "recommend": ("decisions", "recommend"),
    "recommend-design": ("decisions", "recommend_design"),
    "decisions": ("inbox", "main"),
    "card": ("inbox", "card_cmd"),
    "plan": ("pipeline", "check"),
    "status": ("status", "main"),
    "track": ("track", "track"),
    "reply": ("track", "reply"),
}


def setup(parser):
    sub = parser.add_subparsers(dest="muster_command", required=True)
    sub.add_parser("tick", help="poll the label and launch new work").add_argument("--dry-run", action="store_true")
    p = sub.add_parser("recover", help="resume or resend a launch")
    p.add_argument("card")
    p.add_argument("--resend", action="store_true")
    p.add_argument("--adopt", action="store_true")
    p.add_argument("--state", help="set the run's stored state: any name for an unread run, the read one otherwise")
    p = sub.add_parser("launch", help="ad-hoc coding run (no issue)")
    for flag in ("--cwd", "--title"):
        p.add_argument(flag, required=True)
    p.add_argument("--branch", default=None, help="<feat|fix|chore|deps>/<name>; with --issue it may be left out")
    p.add_argument("--brief", default=None)
    p.add_argument("--plan", default=None,
                   help="run a forge-format plan file as a pipeline: a walled coder and reviewer per task (muster/pipeline.py)")
    p.add_argument("--design", default=None,
                   help="write the plan from this approved design with a walled planner, then run it (muster/pipeline.py)")
    p.add_argument("--bug", default=None,
                   help="start a run for a bug report: a debugger that is shut in finds the root cause, you choose fix it or "
                        "leave it, and a fix is planned and built from it")
    p.add_argument("--issue", type=int, default=None, help="tie the run to this issue: its pull request body ends Closes #<n>")
    p.add_argument("--mode", default=None, choices=["ask", "auto", "yolo"],
                   help="with --plan, --design or --bug: what the run's orchestrator may answer for you; ask (the "
                        "default) starts none, and every question is yours")
    p.add_argument("--base", default=None, help="default: the repos entry's @base, else origin's default branch")
    p.add_argument("--model", default=None)
    p.add_argument("--agent", default=None, choices=config.KINDS, help="the agent kind for this run (default: the agent_kind setting)")

    p.add_argument("--role", default=None, choices=["coder", "debugger"],
                   help="wall the agent into this role's contract (muster/roles.py); default: the unwalled builder")
    p.add_argument("--verify", default=None,
                   help="with --role coder: the command that must pass, inside the wall, before muster publishes")
    sub.add_parser("flush", help="deliver hook events a pane could not").add_argument(
        "--once", action="store_true", help="standalone: do not flush again half a minute later")
    p = sub.add_parser("hook", help="agent hook entry point; reads the hook payload on stdin")
    p.add_argument("event", choices=["notification", "prompt", "session-end", "stop", "done", "propose", "permission",
                                       "duplicate", "ask"])
    p.add_argument("url", nargs="?", help="done: the pull request URL; propose: the design file; "
                                          "duplicate: the held report's issue number")
    p.add_argument("verdict", nargs="?", choices=["same", "different"], help="duplicate: your evaluation")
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
    p = sub.add_parser("recommend-design", help="record the coordinator's review of one proposal version")
    p.add_argument("run_card", metavar="run-card")
    p.add_argument("--proposal", required=True, help="v<n>:<sha>, as in the design review card's heading")
    p.add_argument("--choice", required=True, choices=["approve", "revise", "judgment"])
    p.add_argument("--review", required=True, help="file with the review text")
    p.add_argument("--feedback", default=None, help="file with the revisions Send back gives the agent (needed for revise)")
    p.add_argument("--summary", default=None, help="file with the card's short summary; the review stays whole above it")
    sub.add_parser("track", help="make the record of a Full access run for a linked worktree").add_argument(
        "--cwd", required=True)
    p = sub.add_parser("reply", help="send the human's text to the agent of a Full access run")
    p.add_argument("card")
    p.add_argument("--text", required=True)
    p = sub.add_parser("open", help="open an analysis workspace muster owns")
    p.add_argument("--cwd", required=True)
    p.add_argument("--label", required=True)
    p = sub.add_parser("decisions", help="the open requests and what awaits review; answer them (standalone)")
    inbox = p.add_subparsers(dest="decisions_command", required=True)
    inbox.add_parser("list", help="open requests, reviews due and blocked cards").add_argument("--json", action="store_true")
    inbox.add_parser("show", help="one request, as JSON").add_argument("id")
    p = inbox.add_parser("answer", help="answer a request (standalone only; write --text=<words> when they start with -)")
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
    sub.add_parser("status", help="every live run and what waits on a person, as one JSON object").add_argument(
        "--json", action="store_true")
    sub.add_parser("card", help="the cards of the files backend: the `hermes kanban` verbs (standalone only)").add_argument(
        "args", nargs=argparse.REMAINDER)
    return sub


def standalone(argv=None):
    """The `muster` console command: the same subcommands as `hermes muster`, on the files backend."""
    parser = argparse.ArgumentParser(prog="muster", description="Human-directed coding agents in terminal panes")
    sub = setup(parser)
    sub.add_parser("configure", help="ask for the main settings and write config.toml (standalone only)")
    args = parser.parse_args(argv)
    if args.muster_command == "configure":  # before load_file: it works with no config.toml yet
        from . import configure

        return configure.main(args)
    return main(args, None)


def main(args, ctx):
    is_hook = args.muster_command == "hook"
    # `done`, `propose` and `duplicate` are run by the pane agent, which must see a failure.
    failed = 1 if is_hook and args.event in AGENT_RUN else 0
    try:
        config.load_file() if ctx is None else config.load(ctx)
        from . import core

        core.operating_profile()  # a mismatch stops every command and hook here, before any side effect
        module, fn = SUBCOMMANDS[args.muster_command]
        return getattr(importlib.import_module(f"{__package__}.{module}"), fn)(args) or 0
    except config.ConfigError as e:
        print(e, file=sys.stderr)
        return failed if is_hook else 2  # a hook never fails the agent
    except Exception as e:  # noqa: BLE001 — same rule; anything else is a bug, logged not raised
        if not is_hook:
            raise
        print(f"muster hook: {e}", file=sys.stderr)
        return failed
