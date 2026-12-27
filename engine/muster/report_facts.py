"""Read saved evidence only. Status may refresh checks and pipeline.load can migrate records."""

import json

from . import config, core, decisions, inbox, pipeline, release, runs, status, stopping, track


def fields(row, names):
    return {key: row[key] for key in names.split() if isinstance(row.get(key), (str, int, float))}


def run_row(card, run, file):
    row = fields(run, "title kind role issue branch base plan design pr closed")
    row.update(card=card, updated=file.stat().st_mtime)
    if run.get("blocked"):
        row["blocked"] = fields(run["blocked"], "kind text")
    steps = run.get("pipeline_state") or {}
    row.update(fields(steps, "plan_link design pr step"))
    if "tasks" in steps:
        row["deviations"] = pipeline.deviations(steps)
    if run.get("review_due"):
        row["review_due"] = fields(run["review_due"], "head cycle pr")
    if track.is_ours(run):
        row["pr"] = fields(track.pr_of(card), "state number url head done total")
        if not run.get("retired"):
            row["last_session_state"] = track.newest(run, track.sessions(card)).get("state")
    else:
        row["state"] = (run.get("state") or {}).get("name") if isinstance(run.get("state"), dict) else None
    row["ended"] = bool((run.get("retired") or {}).get("archived") or run.get("closed") or row.get("state") == "gone")
    return row


def pending(req, rec, scope, gaps):
    row = fields(req, "id run_card kind created_at pr head recommended summary review cycle ask")
    if req["kind"] == "build":
        # One checks_file snapshot keeps the verdict and merge state together without probing a live worktree.
        checks = decisions.checks_file(req)
        if not req.get("head") or checks.get("head") != req["head"]:
            checks = {}
        row["checks"] = fields(checks, "head state result verdict failed waiting at") or "unknown"
        if checks.get("state") in decisions.STUCK_STATE:
            base = (req.get("run") or {}).get("base") or req.get("base") or "its base branch"
            row["blocked"] = decisions.STUCK_STATE[checks["state"]].format(base=base)
        if row.get("recommended") == "merge" and (checks.get("verdict") != "green"
                                                   or checks.get("state") not in decisions.MERGEABLE or checks.get("failed")):
            del row["recommended"]
    for key in ("summary", "review", "ask"):
        if not isinstance(row.get(key), str):
            continue
        row[key] = core.display(row[key])
        if len(row[key]) > 600:
            row[key] = row[key][:600] + "…"
            gaps.append("Long decision details shortened")
    rel = req.get("release") or {}
    if rel:
        row["release"] = fields(rel, "ask branch sha")
    if rel.get("ask") in ("release", "waiting"):
        # A superseded request file can still be open after the branch moved.
        change = next((c for c in rec["changes"] if c.get("sha") == rel["sha"] and c["card"] == req["run_card"]), None)
        if rel["ask"] == "release":
            current = change and change["state"] == "asked" and change.get("request") == req["id"]
        else:
            current = change and change["state"] == "held" and rec.get("standing") == req["id"]
        if not current or release.moved(rec, req):
            gaps.append("Unconfirmed release request omitted")
            return None
        row["ci"] = fields((rec.get("ci") or {}).get(rel["sha"]) or {}, "kind why url at") or "unknown"
        if scope == "general":
            row["change_count"] = len(rel["changes"])
            row["changes"] = [fields(c, "number sha title") for c in rel["changes"]]
    return row


def project(repo, scope="general"):
    gaps, rows, requests, changes = [], [], [], []
    omitted = []
    for card, run, file in status.records(omitted, all_runs=True):
        if run["repo"] == repo and scope in ("general", card):
            try:
                rows.append(run_row(card, run, file))
            except runs.ERRORS:
                omitted.append(card)
    if omitted:
        gaps.append("Some run records unreadable")
    rows.sort(key=lambda r: r["updated"], reverse=True)
    cards = {r["card"] for r in rows}
    active = [r for r in rows if not r["ended"]]
    ended = [r for r in rows if r["ended"]]
    rec = {}
    try:
        record = json.loads(release.path(repo).read_text())
        if record["repo"] != repo:
            raise ValueError
        rec = record
        for change in reversed(rec["changes"]):
            if scope not in ("general", change["card"]):
                continue
            if facts := release.public_change(release.recorded(rec, change)):
                changes.append({**fields(change, "number card title"), **fields(facts, "branch sha state deploy live_at"),
                                "live_check": "passed" if facts["state"] == "live" else "unknown"})
    except FileNotFoundError:
        gaps.append("No release record")
    except runs.ERRORS:
        gaps.append("Incomplete release record")
    for path in decisions.root().glob("*.json"):
        try:
            req = json.loads(path.read_text())
            if req["status"] != "open" or req["kind"] in (decisions.WAIT, "stop"):
                continue
            owner = (req.get("release") or {}).get("repo") or (req.get("run") or {}).get("repo")
            if (owner and owner != repo) or (req["run_card"] not in cards and (scope != "general" or owner != repo)):
                continue
            if req.get("questions") and not inbox.slots(req):
                continue
            if req["kind"] != "cleanup" and stopping.cancelled(req["run_card"]):
                continue
            if row := pending(req, rec, scope, gaps):
                requests.append(row)
        except runs.ERRORS:
            gaps.append("Incomplete decision record")
    requests.sort(key=lambda row: "ci" not in row)
    return {"repository": repo, "gaps": sorted(set(gaps)), "requests": requests,
            "runs": active + ended[:5], "releases": changes[:10], "older_runs_omitted": max(0, len(ended) - 5),
            "older_releases_omitted": max(0, len(changes) - 10)}


def displayed(value):
    # Hidden characters can become non-JSON escapes if redacted after serialization.
    if isinstance(value, dict):
        return {key: displayed(item) for key, item in value.items()}
    if isinstance(value, list):
        return [displayed(item) for item in value]
    return core.display(value) if isinstance(value, str) else value


def main(args):
    repos = config.repos()
    if args.repo not in repos:
        raise config.ConfigError("Choose a connected repository.")
    packet = project(args.repo)
    packet["root"] = str(repos[args.repo][0].resolve())
    print(json.dumps(displayed(packet)))
