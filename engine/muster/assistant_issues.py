"""GitHub issue proposals. Only an approved relay request supplies the write instruction."""

import hashlib
import json
import re

from . import config, core, pictures, runs, states

FIELDS = {"title", "body", "add_labels", "add_assignees"}
ALLOWED = {"create": FIELDS | {"query"}, "edit": FIELDS | {"remove_labels", "remove_assignees"},
           "comment": {"body"}, "close": {"duplicate"}, "reopen": set()}


def number_of(value):
    if type(value) is not int or value < 1:
        raise ValueError("Choose a positive issue number.")
    return value


def read_issue(repo, number):
    # GitHub's REST issues endpoint also returns pull requests and follows transferred issues.
    issue = json.loads(core.run(["gh", "api", "--hostname", "github.com", f"repos/{repo}/issues/{number_of(number)}"], timeout=15))
    if ("pull_request" in issue or issue["html_url"].lower() != f"https://github.com/{repo}/issues/{number}".lower()
            or not issue["updated_at"] or not issue["id"]):
        raise ValueError(f"#{number} is not an issue in {repo}.")
    fields = [issue.get(key) for key in ("title", "body", "state", "state_reason")]
    fields += [sorted(item[key] for item in issue.get(name, []))
               for name, key in (("labels", "name"), ("assignees", "login"))]
    digest = hashlib.sha256(json.dumps(fields, ensure_ascii=True, separators=(",", ":")).encode()).hexdigest()
    return {"titleBefore": core.display(issue["title"]), "version": [issue["id"], issue["updated_at"], digest]}


def related(scope, repo, query, values):
    from . import report_facts
    from .assistant_tools import search

    matches, gaps = [], []
    for kind in ("issue", "pr"):
        try:
            rows = search(repo, kind, query)
            matches.extend({"kind": kind, "number": row["number"], "title": core.display(row["title"]),
                            "state": row["state"]} for row in rows[:5])
            if len(rows) > 5:
                gaps.append(f"Showing the first five {kind} matches.")
        except runs.ERRORS:
            gaps.append(f"Could not search GitHub for {kind} matches.")
    if "runs" not in values.get("assistant_access", []):
        gaps.append("Run access is off.")
    else:
        paths = [runs.run_dir(scope) / "run.json"] if scope != "general" else runs.runs_dir().glob("*/run.json")
        numbers = {m["number"] for m in matches if m["kind"] == "issue"}
        words = {w for w in re.findall(r"\w+", query.lower()) if len(w) > 2}
        for path in paths:
            try:
                card = path.parent.name
                run = runs.load(card)
                if run.get("repo") != repo or run.get("retired"):
                    continue
                title = run.get("title") or run.get("branch") or card
                if run.get("issue") not in numbers and not words.intersection(re.findall(r"\w+", title.lower())):
                    continue
                facts = report_facts.run_row(card, run, path)
                state = facts.get("state") or facts.get("last_session_state")
                if facts["ended"]:
                    continue
                if state in (*states.ACTIVE, "asking", "finished", "recommended", "revising", "merging"):
                    matches.append({"kind": "run", "card": card, "title": core.display(title), "state": state})
            except runs.ERRORS:
                if "Some runs could not be read." not in gaps:
                    gaps.append("Some runs could not be read.")
    return {"related": matches, "gaps": gaps}


def canonical(text):
    if not isinstance(text, str) or not text.strip() or len(text) > 16000 or core.display(text, prose=True) != text:
        raise ValueError("Use nonempty issue text without secrets or hidden characters, up to 16000 characters.")
    return text


def warning(row, values):
    label = values.get("label", config.DEFAULTS["label"])
    if label.casefold() in {name.casefold() for name in row.get("add_labels", [])}:
        return f"Adding {label} as an approver can start work in Forge."
    return ""


def stage(scope, repo, change, values):
    action = change.get("action")
    if action not in ALLOWED or change.keys() - ALLOWED[action] - {"action", "number"}:
        raise ValueError("Choose create, edit, comment, close or reopen and only the fields it changes.")
    row = {**change, "repo": repo}
    for key in change.keys() & ALLOWED[action]:
        value = change[key]
        if key in ("title", "query", "body"):
            if key != "body" and ("\n" in canonical(value) or len(value) > 256):
                raise ValueError("Keep titles and search terms on one line under 256 characters.")
            canonical(value)
        elif key == "duplicate":
            if number_of(value) == change["number"]:
                raise ValueError("Choose a different duplicate target.")
            row["duplicateVersion"] = read_issue(repo, value)["version"]
        elif (not isinstance(value, list) or not value or any("," in canonical(v) or '"' in v or "\n" in v or v != v.strip()
                                                               for v in value)):
            raise ValueError("Supply individual label names and logins as a list.")
    if action == "create":
        if "number" in row or not row.get("title"):
            raise ValueError("Provide a title for the new issue and omit its number.")
        row.setdefault("body", "")
        row.update(related(scope, repo, row.get("query", row["title"]), values))
    else:
        row.update(read_issue(repo, change["number"]))
        if action in ("comment", "edit") and not change.keys() & ALLOWED[action]:
            raise ValueError("Specify the change or the comment text.")
    row["warning"] = warning(row, values)
    return row


def apply(row, images, values):
    repo, action, number = row["repo"], row["action"], row.get("number")
    argv = ["gh", "issue", action, *([str(number)] if number else []), "--repo", f"github.com/{repo}"]
    for key in sorted(ALLOWED[action] & row.keys() - {"query"}):
        flag = key.replace("_", "-").removesuffix("s")
        if action == "create":
            flag = flag.removeprefix("add-")
        if key == "duplicate":
            flag = "duplicate-of"
        for value in row[key] if isinstance(row[key], list) else [row[key]]:
            argv.extend(["--" + flag, str(value)])
    try:
        for path, _ in pictures.checked(images):
            argv.extend(["--attach", path])
    except pictures.Refused as error:
        raise ValueError("Selected image is unavailable. Nothing posted.") from error
    if (warning(row, values) != row["warning"] or
            (number and read_issue(repo, number)["version"] != row["version"]) or
            ("duplicate" in row and read_issue(repo, row["duplicate"])["version"] != row["duplicateVersion"])):
        raise ValueError("Issue or approval label changed since preview. Review again.")
    try:
        output = core.run(argv, timeout=30)
        ok, text = True, "Applied"
    except core.CommandError as error:
        ok, text, output = False, "Not confirmed. Check GitHub before trying again.", error.stdout
        if error.stderr:
            text += " " + core.display(error.stderr)[:300]
    match = re.search(rf"https://github.com/{re.escape(repo)}/issues/(\d+)", output, re.I)
    if match and not number:
        number = int(match[1])
    if not ok and match and images:
        text = "GitHub returned a link. Some images may be missing. Check before retrying."
    return {"ok": ok, "text": text, "number": number}


def issues(scope, args, values, *, instruction, review=None):
    from .assistant_tools import selected_repo

    if review:
        raise ValueError("Issue changes are unavailable during a review.")
    if instruction:
        row, images = instruction
        selected_repo(scope, row, values)
        return apply(row, images, values)
    repo, _ = selected_repo(scope, args, values)
    changes = args.get("changes")
    if not isinstance(changes, list) or not 1 <= len(changes) <= 20 or len(json.dumps(changes)) > 48000:
        raise ValueError("Propose 1 to 20 issue changes in one repository, up to 48 KB.")
    rows = [stage(scope, repo, change, values) for change in changes]
    targets = [row["number"] for row in rows if "number" in row]
    if len(targets) != len(set(targets)) or any(row.get("duplicate") in targets for row in rows if "duplicate" in row):
        raise ValueError("Use one row per issue and keep duplicate targets unchanged in the batch. Combine edits or request a separate approval.")
    return {"ok": True, "issues": rows,
            "note": "Home shows related work and the changes for approval. Nothing has been applied."}
