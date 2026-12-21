"""cards: every decision a human reads, as its request holds it (the text, the hints, the options and the recommended one),
and what a settled one says, kept as golden text in tests/golden/cards/, so a wording change shows up as a readable diff."""

import os
import re
import textwrap
from pathlib import Path

import pytest

from muster import config, decisions, release
from tests.test_decisions import box, rec_args, world  # noqa: F401

GOLDEN = Path(__file__).parent / "golden" / "cards"
FEEDBACK = ("In README.md, remove “Decide from your phone” from the benefits list. Describe chat (Slack or Telegram) "
            "as where you make decisions, not as a distinguishing benefit. Change nothing else.")
SEND_BACK = ("README still lists “Decide from your phone” as a benefit; you asked for chat to be described as the "
             "interface. Everything else meets the brief.\nMerge triggers: nothing (documentation only).\n"
             "After merge: nothing to activate.")
MERGE = ("Docs-only change; README is now a 140-line manual and every link resolves.\n"
         "Merge triggers: nothing (documentation only).\nAfter merge: nothing to activate.")


def flat(req):
    """The request's question: its text, what each choice does, and the choices (* is the recommended one)."""
    q, actions = req["questions"][0], req.get("actions") or []
    picked = [i for i, a in enumerate(actions) if a == req.get("recommended")]
    does = req.get("hints") or [f"• {o['label']}: {o['description']}" for o in q["options"] if o["description"]]
    return boxed([q["text"], "\n".join(does), "  ".join(
        f"[ {label} ]{'*' if i in picked else ''}" for i, label in enumerate(req["choices"][0]))])


def boxed(out):
    lines = [w for line in "\n\n".join(out).split("\n") for w in textwrap.wrap(line, 100) or [""]]
    return "\n".join(f"│ {line}".rstrip() for line in lines) + "\n"


@pytest.fixture
def cards(world, tmp_path, capsys, monkeypatch):  # noqa: F811
    monkeypatch.setitem(config.settings, "coordinator_name", "Ella")
    monkeypatch.setattr(decisions, "short", lambda run: "Make Muster docs a manual")
    shown = {}

    def card(name, req):
        req = decisions.load(req["id"])
        shown[name] = flat(decisions.advised(req))
        decisions.transition(req["id"], ("open",), "stale")  # so the next card for this head is a new request
        return req

    def settled(name, req):
        shown[name] = boxed([decisions.load(req["id"])["outcome"]])

    def build(choice, feedback=None, summary=SEND_BACK):
        assert decisions.recommend(rec_args(tmp_path, choice, review="Full review.", feedback=feedback,
                                            summary=summary)) == 0
        return decisions.load(capsys.readouterr().out.strip())

    return type("Cards", (), {"shown": shown, "card": staticmethod(card), "settled": staticmethod(settled),
                              "build": staticmethod(build), "world": world})


def compare(shown):
    """Changed a message on purpose? Regenerate with MUSTER_REGOLD=1, then read the golden diff."""
    if os.environ.get("MUSTER_REGOLD"):
        GOLDEN.mkdir(exist_ok=True)
        for name, text in shown.items():
            (GOLDEN / f"{name}.txt").write_text(text)
    for name, text in shown.items():
        assert text == (GOLDEN / f"{name}.txt").read_text(), name


def tap(req, action, text=None):
    decisions.transition(req["id"], ("open",), "answered",
                         answer={"action": action} if text is None else {"action": action, "text": text})
    decisions.execute(req["id"])
    return decisions.load(req["id"])


def test_decision_cards(cards):
    req = cards.card("pr-send-back", cards.build("send-back", FEEDBACK))
    # the feedback the tap sends is on the card, whole, before any tap; the recommended button is the primary one
    assert decisions.quote(FEEDBACK) in req["questions"][0]["text"]
    cards.card("pr-merge", cards.build("merge", summary=MERGE))
    compare(cards.shown)
    for kept in ("recommends sending it back", "> In README.md", "Merge triggers", "[ Send back with this feedback ]*",
                 "[ Merge PR #9 ]", "[ Leave PR open ]"):
        assert kept in cards.shown["pr-send-back"], kept
    for text in cards.shown.values():  # no hash, run id or "(recommended)" in what the human decides from
        assert not re.search(r"\b[0-9a-f]{12,40}\b|\bt_\w+|\(recommended\)", text), text
        assert text.count("]*") <= 1  # only the recommended button is primary


def test_settled_cards(cards, box):
    pane = cards.world
    pane.run_dict.update(agent_kind="pi", **box.keys)  # nothing is typed: the run's agent takes its text by an inbox
    pane.launch.update(kind="pi", **box.keys)
    cards.settled("pr-sent-back", tap(cards.build("send-back", FEEDBACK), "send-back"))
    box.answer = None  # the agent never answers the command
    unclear = tap(cards.build("send-back", FEEDBACK), "send-back")
    [uncertain] = [req for req in decisions.for_run_card(unclear["run_card"], "feedback") if req["source"] == unclear["id"]]
    assert uncertain["status"] == "failed" and uncertain["delivery"]["phase"] == "uncertain"
    assert "could not be confirmed" in unclear["outcome"] and "retry" not in unclear["outcome"]
    assert uncertain["delivery"]["action"] == decisions.INSPECT_DELIVERY
    box.answer = {"ok": True}
    pane.launch.update(inbox=None)  # the agent has no inbox now, so the answer waits
    pane.run_dict.update(inbox=None)
    busy = tap(cards.build("send-back", FEEDBACK), "send-back")
    assert busy["status"] == "executing" and "outcome" not in busy
    [waiting] = [req for req in decisions.for_run_card(busy["run_card"], "feedback") if req["source"] == busy["id"]]
    assert waiting["status"] == "answered"
    assert waiting["delivery"]["reason"] == "Not sent yet: This agent has no inbox. Restart this agent"
    cards.settled("pr-left-open", tap(cards.build("nothing", summary=MERGE), "nothing"))
    cards.settled("pr-merged", tap(cards.build("merge", summary=MERGE), "merge"))  # last: the PR is merged after it
    compare(cards.shown)
    for name, text in cards.shown.items():  # delivery is not work done
        assert "is coding" not in text and "is revising" not in text, name


def test_release_requests(cards, monkeypatch):
    """The release requests as a human reads them: the one for a change just merged, the standing one for what waits,
    the fallback for a release that is not live, a merge the rule made, and the status line of each state."""
    def commit(n, title):
        return {"sha": f"{n:x}" * 40, "title": title}

    def change(n, title, state="held"):
        return {"card": f"t_{n}", "number": n, "title": title, "sha": f"{n:x}" * 40, "run_branch": f"feat/t-{n}",
                "merged_at": f"2026-11-30T12:{n % 60:02d}:00Z", "state": state, "request": None, "decision": None}

    earlier = [change(229, "Fix the date filter"), change(230, "Rename the report tab")]
    export = change(231, "Export CSV", "merged")
    rec = {"repo": "acme/app", "changes": [*earlier, export], "branch": "production", "base": "main", "standing": None, "refused": None,
           "deploy": None}
    commits = [{"sha": c["sha"], "title": c["title"]} for c in rec["changes"]]
    monkeypatch.setattr(release, "waiting", lambda repo, branch, sha: ("ahead", commits, "c" * 40))
    monkeypatch.setattr(release, "save", lambda rec: None)
    release.ask("acme/app", rec, export)
    cards.card("release-now", {"id": export["request"]})
    export["state"], export["request"] = "held", None
    release.standing("acme/app", rec)
    cards.card("release-waiting", {"id": rec["standing"]})
    deploy = {"sha": export["sha"], "commits": [c["sha"] for c in rec["changes"]], "cards": [c["card"] for c in rec["changes"]],
              "why": "the live check failed after the deploy passed", "output": "sh -c: exit 1\nhealth: 503", "revert": None}
    failing = {**rec, "deploy": deploy, "changes": [{**c, "state": "not-live"} for c in rec["changes"]]}
    monkeypatch.setattr(release, "can_roll_back", lambda aimed: True)
    asked = release.ask_failed("acme/app", failing, "srt is not on PATH", "step 1\nstep 2\nError: boom")
    cards.card("not-live", asked)
    monkeypatch.setattr(release, "merge_rule", lambda run, pr, head, by="rule": ("merge", None))
    merged = cards.build("merge", summary=MERGE)
    decisions.execute(merged["id"])
    cards.settled("pr-merged-by-itself", merged)
    states = [("held", {}), ("deploying", {"state": "following", "moved_at": 1700000000}),
              ("deploying", {"state": "checking", "moved_at": 1700000000}), ("live", {}), ("released", {}),
              ("not-live", {"why": "the live check failed"}), ("rolled-back", {})]
    lines = [release.words({**change(231, "Export CSV", state), "branch": "production", "base": "main", "live_at": 1700000000,
                            "deploy": deploy_state})[1] for state, deploy_state in states]
    lines.append(release.words({**change(231, "Export CSV", "deploying"), "branch": "main", "base": "main", "deploy": {"state": "following"}})[1])
    cards.shown["release-status-lines"] = "\n".join(re.sub(r"\d\d:\d\d", "HH:MM", line) for line in lines) + "\n"
    compare(cards.shown)
    for name in ("release-now", "release-waiting", "not-live", "pr-merged-by-itself", "release-status-lines"):
        assert not re.search(r"muster|the builder", cards.shown[name].replace("Make Muster docs a manual", ""), re.I), name
    for label in ("Release now", "Don't release", "Roll back", "Record it", "Dismiss it"):
        assert any(f"[ {label} ]" in text for text in cards.shown.values()), label
