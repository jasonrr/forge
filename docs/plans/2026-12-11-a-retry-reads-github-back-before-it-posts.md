# A retry reads GitHub back before it opens an issue

**Design:** `docs/decisions/2026-12-11-a-retry-reads-github-back-before-it-posts.md`

**Goal:** `publish.open_issue` opens one issue per marker. It puts a muster marker as the last line of the issue body. Before `gh issue create`, it reads the publishing login's issues back (all states) and returns the issue that already has the marker. When that issue holds an earlier try's findings, muster adds the new findings to it as a comment. So a Retry after `gh issue create` lost its answer opens no second issue, and the issue always holds what the pull request comment says it holds (#258).

**Branch:** `fix/a-retry-reads-github-back-before-it-posts`

**Verify the whole feature:** `bash scripts/test-engine.sh tests/test_pipeline_unfixed.py tests/test_publish.py tests/test_fail_forever_walk.py && (cd engine && .venv/bin/ruff check muster tests)`

## Why this code, and not a package or a search

- Inspected: `engine/muster/publish.py` (`comment`, `issue_comment`, `open_issue`, `bot_env`), `engine/muster/pulls.py` (`of_branch` and its `LIMIT` rule), `engine/muster/intake.py:513-516` (REST, not `gh issue list`), `engine/muster/pipeline.py:1722-1777` (`unfixed_issue`, `file_unfixed`), `engine/tests/test_pipeline_unfixed.py`, `engine/tests/test_pipeline_loop.py` (`fakes`, `pipe`), `engine/tests/test_fail_forever_walk.py` (it uses the `issues` fixture).
- GitHub's issue API has no idempotency key (a key that makes a repeated request do nothing). So muster must read back. The repo already does this for comments: `publish.comment` and `publish.issue_comment` put `<!-- muster:<marker> -->` as the last line and read back first. This plan uses the same pattern for issues. No new dependency: `gh` is already the host tool (`engine/AGENTS.md`: prefer `gh` and the standard library). No package wraps "create an issue once" for `gh`.
- How to read back. Three options:
  - `gh issue list --author --state all --limit N`: GraphQL. `intake.py:513` says its quota is far smaller than REST's. It also needs a cap, and a full page then means "cannot tell" for a login with many issues, even when nothing was posted. Rejected.
  - `gh search issues` / `--search`: GitHub's search index lags a new issue, so a read-back right after a lost create misses it. The design's note forbids it. Rejected.
  - Chosen: REST `gh api --paginate --jq '.[]' 'repos/<repo>/issues?creator=<login>&state=all&since=<time>&per_page=100'`, as `intake.intake` reads issues. `--paginate` reads every page, so the answer is never cut, and no cap can stop a first filing. `since` filters on the last change time. An issue that muster made after `since` was changed after `since` too, so it is always in the list. `since` keeps the pages few: the pipeline saves it once, one day before its first try (a margin for clock skew between muster and GitHub). The endpoint lists pull requests too; those carry `pull_request` and are skipped. Parameters `creator`, `state`, `since` and `per_page` are in GitHub's REST docs for "List repository issues".
- The `creator` filter is the login that `gh api user` gives under `bot_env()`. This is the login that posts. The design's note asks for the list by the publishing login, run under `bot_env()`.
- A found issue can hold an earlier try's findings (a create that timed out, then a Retry with other findings). `open_issue` returns `holds=False` then, and `file_unfixed` adds the new findings as an issue comment. Without this, the pull request comment says "now in #1" for findings that #1 does not have.
- That issue comment needs a marker that other findings never share. Today the marker is `task-<n>-unfixed-<len(filed)+1>`. If gh posted such a comment but lost the answer, and the Retry's review reports other findings, the next comment gets the same marker, the read-back sees the old comment, and the new findings are lost. The same fault as #258, in the same function. So the marker is made from the findings (a short sha256 digest). A run in flight that already posted a comment under the old marker may post it once more after the upgrade. That is a duplicate, never a loss.
- Followed: `docs/learnings.md` "muster: issue-run outbox" (every move reads state first, so a replay never repeats one, and save first). The `since` time is saved before the first `gh issue create`. Also the learnings line on reading the real `gh` JSON before a fake: the REST issue fields `html_url`, `body`, `pull_request`. Decision `docs/decisions/2026-11-30-fewer-stops.md` change 2 (the unfixed issue and its stop when the issue cannot be opened).

## Task 1

**An issue comment of findings has a marker made from the findings**

**Exists because:** `file_unfixed` marks an issue comment `task-<n>-unfixed-<len(filed)+1>`. When gh posts that comment but loses the answer, and the Retry's review reports other findings, the new comment gets the same marker, `publish.issue_comment` reads the old one back, and posts nothing. The new findings are lost from the issue.

**Model:** `sonnet`

**Files:**
- `engine/muster/pipeline.py`: add `import hashlib` and `filing_marker`; `file_unfixed` uses it.
- `engine/tests/test_pipeline_unfixed.py`: the `issues` fixture records the markers; add one test; add one assert.

**Interfaces:**
- Gives `pipeline.filing_marker(n, found) -> str`: `task-<n>-unfixed-<12 hex chars>`. The same findings in any key order give the same marker. Other findings, or another task number, give another marker.
- `publish.issue_comment(run, url, text, marker)` does not change.
- The pull request comment markers (`task-<n>-unfixed`, `task-<n>-unfixed-<k>`) do not change.

### Steps, test first

1. In `engine/tests/test_pipeline_unfixed.py`, replace the `issues` fixture with this one:

```python
@pytest.fixture
def issues(pipe, monkeypatch):
    """publish.open_issue recorded instead of run, and publish.issue_comment in pipe["added"] as (url, text) and its
    marker in pipe["added_markers"]; pipe["issue_error"] makes open_issue fail."""
    made = []
    pipe["added"], pipe["added_markers"] = [], []

    def issue_comment(run, url, text, marker):
        pipe["added"].append((url, text))
        pipe["added_markers"].append(marker)
    monkeypatch.setattr(publish, "issue_comment", issue_comment)

    def open_issue(run, title, text):
        if pipe.get("issue_error"):
            raise pipe["issue_error"]
        made.append((title, text))
        return f"https://github.com/o/r/issues/{len(made)}"
    monkeypatch.setattr(publish, "open_issue", open_issue)
    return made
```

2. Add this test after `test_issue_comment_asks_gh_as_the_publishing_login_once_per_marker`:

```python
def test_a_filing_marker_is_the_same_for_the_same_findings_and_differs_for_others():
    assert pipeline.filing_marker(1, [P2]) == pipeline.filing_marker(1, [dict(reversed(P2.items()))])
    assert pipeline.filing_marker(1, [P2]).startswith("task-1-unfixed-")
    assert pipeline.filing_marker(1, [P2]) != pipeline.filing_marker(1, [{**P2, "where": "a.py:2"}])
    assert pipeline.filing_marker(1, [P2]) != pipeline.filing_marker(2, [P2])
```

3. In `test_findings_of_a_later_round_join_the_same_issue_and_get_their_own_comment`, after the line `assert where == url and "a.py:1: finding p2" in text and text.startswith("After one more fix round")`, add:

```python
    assert pipe["added_markers"] == [pipeline.filing_marker(1, state(pipe)["tasks"][0]["issue_findings"][1])]
```

4. Run `bash scripts/test-engine.sh tests/test_pipeline_unfixed.py`. The two changed tests fail: `pipeline` has no `filing_marker`.

5. In `engine/muster/pipeline.py`, add `import hashlib` after `import contextlib`. Add this code directly above `def file_unfixed(run, state, task, found):`:

```python
def filing_marker(n, found):
    """The marker of the issue comment that holds one list of findings: made from the findings themselves, so a
    repeat of a comment whose answer was lost posts nothing, and other findings never share its marker (#258)."""
    digest = hashlib.sha256(json.dumps(found, sort_keys=True).encode()).hexdigest()[:12]
    return f"task-{n}-unfixed-{digest}"


```

6. In `file_unfixed`, in the `publish.issue_comment(...)` call, replace the marker argument `f"task-{n}-unfixed-{len(filed) + 1}")` with `filing_marker(n, found))`.

7. Run `bash scripts/test-engine.sh tests/test_pipeline_unfixed.py tests/test_fail_forever_walk.py` (all pass) and `cd engine && .venv/bin/ruff check muster tests`.

**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_unfixed.py`

## Task 2

**`open_issue` reads back by a marker over REST before it opens an issue, and new findings join an issue found again**

**Exists because:** today `publish.open_issue` posts with no read-back; when `gh issue create` fails after GitHub made the issue, the human's Retry comes back to `pipeline.file_unfixed` with `task["issue"]` empty and opens a second issue.

**Model:** `sonnet`

**Files:**
- `engine/muster/publish.py`: add `import urllib.parse`; add `issue_line` and `find_issue`; change `open_issue`.
- `engine/muster/pipeline.py`: add `ISSUE_SKEW`; `file_unfixed` saves `task["issue_since"]`, passes a marker and the time, and comments on an issue found again; update its docstring.
- `engine/tests/test_pipeline_unfixed.py`: add a `github` helper; replace two tests; add four `open_issue` tests; change the `issues` fixture; add asserts to one test; add the walk test.

**Interfaces:**
- Takes from Task 1: `pipeline.filing_marker(n, found)`, already used in `file_unfixed`'s `publish.issue_comment` call. The `issues` fixture already records `pipe["added_markers"]`.
- New signature: `publish.open_issue(run, title, text, marker, since) -> (url, holds)`. `marker` must match `[A-Za-z0-9_-]+`, else `core.LaunchError` before any `gh` call. `since` is ISO 8601 UTC, `YYYY-MM-DDTHH:MM:SSZ`. `holds` is `True` when this call made the issue, or found it with exactly this body. It is `False` when the issue found holds another body (an earlier try's findings).
- `publish.find_issue(run, line, since) -> (url, body) | None`. Raises `core.CommandError` when gh fails. `url` is the REST field `html_url` (`https://github.com/o/r/issues/<n>`), the same form `gh issue create` prints.
- The only caller is `pipeline.file_unfixed`. It passes the marker `f"{run['card']}-task-{n}-unfixed"` (the card makes it unique in the repository: the read-back sees every issue the login opened there, from every run) and `task["issue_since"]`.
- New task field `task["issue_since"]`: saved once, before the first `gh issue create`, one day (`ISSUE_SKEW`) before that time.
- `pipeline.unfixed_issue` does not change. Its body still ends `From PR #<n> <url>`; `open_issue` adds the marker line after it.

### Steps, test first

1. In `engine/tests/test_pipeline_unfixed.py`, change the imports at the top to `import calendar`, `import json`, `import time` (in that order, before `import pytest`). Then replace the two tests `test_open_issue_asks_gh_as_the_publishing_login_and_returns_the_url` and `test_open_issue_without_a_url_is_a_failure` with the code below. Keep the other tests as they are.

```python
def github(monkeypatch, issues, fail_creates=0):
    """A fake gh for publish's issue calls, as the login "bot". `issues` is the repository's issues by that login,
    newest first, as the REST issues endpoint gives them. The first `fail_creates` creates make the issue, then fail
    as a timeout does after GitHub took the write."""
    calls = []
    monkeypatch.setattr(publish, "bot_env", lambda: {"GH": "bot"})

    def of(url):
        [issue] = [i for i in issues if i["html_url"] == url]
        return issue.setdefault("comments", [])

    def run(argv, env=None, timeout=300, cwd=None):
        calls.append((argv, env))
        if argv[1:3] == ["api", "user"]:
            return "bot\n"
        if argv[1:3] == ["api", "--paginate"]:
            return "".join(json.dumps({k: v for k, v in i.items() if k != "comments"}) + "\n" for i in issues)
        if argv[1:3] == ["issue", "view"]:
            return json.dumps({"comments": [{"body": text} for text in of(argv[3])]})
        if argv[1:3] == ["issue", "comment"]:
            of(argv[3]).append(argv[-1])
            return ""
        assert argv[1:3] == ["issue", "create"], argv
        url = f"https://github.com/o/r/issues/{len(issues) + 1}"
        issues.insert(0, {"html_url": url, "body": argv[argv.index("--body") + 1]})
        if len(issues) <= fail_creates:
            raise core.CommandError("gh issue create: exit 1\ncontext deadline exceeded")
        return f"Creating issue in o/r\n\n{url}\n"
    monkeypatch.setattr(core, "run", run)
    return calls


SINCE = "2026-12-10T09:00:00Z"
USER = (["gh", "api", "user", "-q", ".login"], {"GH": "bot"})
LIST = (["gh", "api", "--paginate", "--jq", ".[]",
         "repos/o/r/issues?creator=bot&state=all&since=2026-12-10T09%3A00%3A00Z&per_page=100"], {"GH": "bot"})
MARK = "<!-- muster:t_1-task-2-unfixed -->"


def test_open_issue_asks_gh_as_the_publishing_login_and_returns_the_url(monkeypatch):
    calls = github(monkeypatch, [])
    assert publish.open_issue(RUN, "[p2] t", "body", "t_1-task-2-unfixed", SINCE) == ("https://github.com/o/r/issues/1",
                                                                                        True)
    assert calls == [USER, LIST, (["gh", "issue", "create", "-R", "o/r", "--title", "[p2] t", "--body",
                                   f"body\n\n{MARK}"], {"GH": "bot"})]


def test_open_issue_without_a_url_is_a_failure(monkeypatch):
    github(monkeypatch, [])
    monkeypatch.setattr(core, "run", lambda argv, env=None, timeout=300, cwd=None:
                        "bot\n" if argv[2] == "user" else "" if argv[2] == "--paginate" else "\n")
    with pytest.raises(core.CommandError, match="printed no issue URL"):
        publish.open_issue(RUN, "t", "b", "t_1-task-2-unfixed", SINCE)


def test_a_repeat_after_gh_lost_the_answer_returns_the_issue_github_made(monkeypatch):
    issues = []
    calls = github(monkeypatch, issues, fail_creates=1)
    with pytest.raises(core.CommandError, match="context deadline exceeded"):
        publish.open_issue(RUN, "[p2] t", "body", "t_1-task-2-unfixed", SINCE)  # GitHub made it; gh timed out
    url = "https://github.com/o/r/issues/1"
    assert publish.open_issue(RUN, "[p2] t", "body", "t_1-task-2-unfixed", SINCE) == (url, True)
    assert len(issues) == 1 and calls[-2:] == [USER, LIST]  # the repeat read back and created nothing
    assert publish.open_issue(RUN, "[p2] t", "other", "t_1-task-2-unfixed", SINCE) == (url, False)  # other findings
    assert len(issues) == 1


def test_the_read_back_matches_only_the_marker_as_the_last_line_of_an_issue(monkeypatch):
    issues = [{"html_url": "https://github.com/o/r/pull/13", "body": f"body\n\n{MARK}", "pull_request": {}},
              {"html_url": "https://github.com/o/r/issues/12", "body": f"{MARK}\n\nquoted, not ours"},
              {"html_url": "https://github.com/o/r/issues/11", "body": "body\n\n<!-- muster:t_1-task-2-unfixed-2 -->"},
              {"html_url": "https://github.com/o/r/issues/10", "body": None}]
    github(monkeypatch, issues)
    assert publish.open_issue(RUN, "[p2] t", "body", "t_1-task-2-unfixed", SINCE) == ("https://github.com/o/r/issues/5",
                                                                                        True)  # none is its issue
    issues.insert(0, {"html_url": "https://github.com/o/r/issues/9", "body": f"body\n\n{MARK}\r\n"})  # closed by hand
    assert publish.open_issue(RUN, "[p2] t", "body", "t_1-task-2-unfixed", SINCE) == ("https://github.com/o/r/issues/9",
                                                                                        True)
    assert len(issues) == 6


def test_a_read_back_gh_cannot_answer_opens_nothing(monkeypatch):
    calls = github(monkeypatch, [])
    real = core.run

    def run(argv, env=None, timeout=300, cwd=None):
        if argv[2] == "--paginate":
            calls.append((argv, env))
            raise core.CommandError("gh api: HTTP 502")
        return real(argv, env, timeout, cwd)
    monkeypatch.setattr(core, "run", run)
    with pytest.raises(core.CommandError, match="HTTP 502"):
        publish.open_issue(RUN, "[p2] t", "body", "t_1-task-2-unfixed", SINCE)
    assert calls == [USER, LIST]


def test_a_bad_issue_marker_runs_no_gh(monkeypatch):
    calls = github(monkeypatch, [])
    with pytest.raises(core.LaunchError, match="bad issue marker"):
        publish.open_issue(RUN, "t", "b", "x -->", SINCE)
    assert calls == []
```

2. In the same file, replace the `issues` fixture with this one. It keeps Task 1's `added_markers`, and its fake `open_issue` takes the marker and the time and returns `(url, True)`:

```python
@pytest.fixture
def issues(pipe, monkeypatch):
    """publish.open_issue recorded instead of run (its (marker, since) in pipe["opened"]), and publish.issue_comment
    in pipe["added"] as (url, text) and its marker in pipe["added_markers"]; pipe["issue_error"] makes open_issue
    fail."""
    made = []
    pipe["added"], pipe["added_markers"], pipe["opened"] = [], [], []

    def issue_comment(run, url, text, marker):
        pipe["added"].append((url, text))
        pipe["added_markers"].append(marker)
    monkeypatch.setattr(publish, "issue_comment", issue_comment)

    def open_issue(run, title, text, marker, since):
        pipe["opened"].append((marker, since))
        if pipe.get("issue_error"):
            raise pipe["issue_error"]
        made.append((title, text))
        return f"https://github.com/o/r/issues/{len(made)}", True
    monkeypatch.setattr(publish, "open_issue", open_issue)
    return made
```

3. In `test_open_p2_findings_at_the_limit_are_put_in_an_issue_and_the_task_is_ticked`, after the line `assert "- [x] T1" in pipe["bodies"][-1] and pipe["added"] == []`, add:

```python
    [(marker, since)] = pipe["opened"]
    assert marker == f"{pipe['card']}-task-1-unfixed" and since == task["issue_since"]
    assert time.time() - 86400 - 60 < calendar.timegm(time.strptime(since, "%Y-%m-%dT%H:%M:%SZ")) <= time.time() - 86400
```

4. Add the walk test (the design's repro, moved here) directly after `test_a_retry_after_a_failed_filing_gives_a_coder_the_findings`. It drives the real `publish.open_issue` and `publish.issue_comment` through the pipeline: the create times out after GitHub made the issue, the human taps Retry, one more fix round runs, the review at the limit reports other p2 findings, and muster must find the first issue and add the new findings to it. It uses `pipe` and the `github` helper, not the `issues` fixture.

```python
def test_a_retry_after_gh_lost_the_new_issues_url_puts_the_new_findings_in_the_first_issue(pipe, monkeypatch):
    """#258: gh issue create fails after GitHub made the issue (a timeout). The human taps Retry, one more fix round
    runs, its review reports other p2 findings, and muster finds the first issue by its marker instead of opening
    another, then adds the new findings to it as a comment."""
    made, real = [], core.run
    github(monkeypatch, made, fail_creates=1)
    fake = core.run
    monkeypatch.setattr(core, "run", lambda argv, *a, **kw: (  # `real` is the pipe fixture's fake: pass args as given
        fake(argv, *a, **kw) if argv[:2] == ["gh", "issue"] or argv[:3] in (["gh", "api", "user"],
                                                                           ["gh", "api", "--paginate"])
        else real(argv, *a, **kw)))
    at_the_limit(pipe, "p2")
    assert "could not be put in an issue" in requests(pipe)[0]["questions"][0]["text"]
    since = state(pipe)["tasks"][0]["issue_since"]
    assert len(made) == 1 and "issue" not in state(pipe)["tasks"][0]
    answer(pipe, "Retry")  # one more fix round
    advance(pipe)
    settle(pipe)
    assert state(pipe)["step"] == "review"
    findings(pipe, "p2", "p2")  # the review after Retry reports other findings
    settle(pipe)
    url = "https://github.com/o/r/issues/1"
    task = state(pipe)["tasks"][0]
    assert len(made) == 1 and task["issue"] == url and task["state"] == "done" and task["issue_since"] == since
    assert made[0]["body"].endswith(f"<!-- muster:{pipe['card']}-task-1-unfixed -->")
    assert "a.py:1" not in made[0]["body"]  # the body holds the first try's findings only
    [added] = made[0]["comments"]  # so the new findings are added to the issue
    assert added.startswith("After one more fix round") and "a.py:1: finding p2" in added
    [said] = [text for marker, text in pipe["comments"] if marker == "task-1-unfixed"]
    assert said.startswith(f"Task 1: findings left at the round limit, now in {url}") and "a.py:1: finding p2" in said
    advance(pipe)
    assert len(made) == 1 and len(made[0]["comments"]) == 1  # nothing is filed twice
```

5. Run `bash scripts/test-engine.sh tests/test_pipeline_unfixed.py`. The new and changed tests fail: `open_issue` takes no marker and no time.

6. In `engine/muster/publish.py`, add `import urllib.parse` after `import time`. Replace the whole `open_issue` function (today `engine/muster/publish.py:242-249`) with this code:

```python
def issue_line(marker):
    """The last line of an issue body muster opens: the marker it is found by again."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", marker):
        raise core.LaunchError(f"bad issue marker: {marker[:50]}")
    return f"<!-- muster:{marker} -->"


def find_issue(run, line, since):
    """(url, body) of the issue, in any state, that the publishing login opened in the run's repository, that was
    last changed at or after `since` (ISO 8601, UTC), and whose body ends with `line`; else None. REST, not
    `gh issue list` (GraphQL, whose quota is far smaller: intake.intake) and not search (its index lags a new issue).
    --paginate reads every page, so the answer is never cut; `since` keeps the pages few. Raises CommandError when
    gh cannot answer: unknown is never "none"."""
    login = core.run(["gh", "api", "user", "-q", ".login"], env=bot_env()).strip()
    if not login:
        raise core.CommandError("gh api user: printed no login")
    query = urllib.parse.urlencode({"creator": login, "state": "all", "since": since, "per_page": 100})
    out = core.run(["gh", "api", "--paginate", "--jq", ".[]", f"repos/{run['repo']}/issues?{query}"], env=bot_env())
    for issue in (json.loads(each) for each in out.splitlines() if each.strip()):
        text = issue.get("body") or ""
        if "pull_request" not in issue and text.rstrip().endswith(line):  # the endpoint lists pull requests too
            return issue["html_url"], text
    return None


def open_issue(run, title, text, marker, since):
    """The issue of this marker in the run's repository, opened by the login that publishes, once per marker: the
    marker is the body's last line, and every try reads back first the login's issues changed since `since` (a time
    the caller saved before its first try). So a try whose gh issue create lost its answer after GitHub made the
    issue opens no second one (#258). Returns (url, holds): holds is False when the issue was found again with
    another body (an earlier try's findings), so the caller must still add `text` to it."""
    line = issue_line(marker)
    full = f"{text}\n\n{line}"
    if found := find_issue(run, line, since):
        url, now = found
        return url, now.replace("\r\n", "\n").rstrip() == full
    out = core.run(["gh", "issue", "create", "-R", run["repo"], "--title", title, "--body", full], env=bot_env())
    lines = out.strip().splitlines()
    if not lines or not lines[-1].startswith("https://"):
        raise core.CommandError("gh issue create: printed no issue URL")
    return lines[-1].strip(), True
```

7. In `engine/muster/pipeline.py`, add this code directly above `def filing_marker(n, found):` (Task 1 added that function above `file_unfixed`):

```python
ISSUE_SKEW = 86400  # seconds before the first try that the read-back starts: muster's clock may be off from GitHub's


```

8. In `file_unfixed`, replace the whole block that begins `        if found not in filed:` and ends with the line `            filed.append(found)` with this code. `time` is already imported in `pipeline.py`.

```python
        if found not in filed:
            holds = False
            if not task.get("issue"):
                pr = publish.pr_url(run)
                if pr is None:
                    raise core.LaunchError("the run has no open pull request")
                if not task.get("issue_since"):  # saved before the first gh issue create: every try reads back from it
                    task["issue_since"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - ISSUE_SKEW))
                    save(run["card"], state)
                task["issue"], holds = publish.open_issue(run, *unfixed_issue(run, task, found, pr),
                                                          f"{run['card']}-task-{n}-unfixed", task["issue_since"])
                save(run["card"], state)
            if not holds:  # a later round's findings, or an issue an earlier try opened with other findings (#258)
                publish.issue_comment(run, task["issue"], comment(
                    f"After one more fix round the review of task {n} reported these. None is a p1, so the build went "
                    "on without fixing them.", found), filing_marker(n, found))
            filed.append(found)
```

The save after `open_issue` keeps the URL when the issue comment then fails. The next try then goes straight to the comment, and its marker (Task 1) is read back first.

9. In the `file_unfixed` docstring, replace these two lines:

```
    whose marker is read back first, and each filing has its own pull request comment. A crash between gh's issue
    create and that save opens a second issue on the next flush: an issue cannot be searched reliably."""
```

with these:

```
    whose marker is read back first, and each filing has its own pull request comment. The issue is opened once per
    task: its body ends with a marker, and publish.open_issue reads the login's issues back first, so a failed gh
    issue create (a timeout after GitHub made the issue) or a crash before the save opens no second one (#258). An
    issue found again that holds an earlier try's findings gets this try's findings as a comment."""
```

10. Run `bash scripts/test-engine.sh tests/test_pipeline_unfixed.py tests/test_publish.py tests/test_fail_forever_walk.py` (all pass; `test_fail_forever_walk.py` uses the `issues` fixture) and `cd engine && .venv/bin/ruff check muster tests`.

**Verify:** `bash scripts/test-engine.sh tests/test_pipeline_unfixed.py`

## Not in this plan

- The pull request comment path (`publish.comment`). It already reads back first; the design fixes only the issue path.
