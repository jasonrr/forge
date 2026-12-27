"""Offline work report tests. Only temporary repositories and a stand-in for gh."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name("report.py")


class Report(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.root = self.home / "primary checkout"
        self.env = {"HOME": str(self.home), "PATH": f"{self.home}:{os.environ['PATH']}", "GIT_CONFIG_NOSYSTEM": "1"}
        self.root.mkdir()
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Ada")
        self.git("config", "user.email", "ada@example.org")
        self.file = self.root / "tracked"
        self.file.write_text("original\n")
        self.git("add", ".")
        self.git("commit", "-m", "first")
        self.first = self.git("rev-parse", "HEAD")

    def git(self, *args, check=True):
        return subprocess.run(
            ["git", *args], cwd=self.root, env=self.env, check=check, capture_output=True, text=True
        ).stdout.strip()

    def report(self, *args, cwd=None, script=SCRIPT):
        p = subprocess.run(
            [sys.executable, script, cwd or self.root, *args],
            check=False,
            cwd=self.home,
            env=self.env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        self.stderr = p.stderr
        return json.loads(p.stdout)

    def test_recent(self):
        self.assertNotIn("recent", self.report())
        self.git("branch", "-m", "stable")
        self.git("update-ref", "refs/remotes/origin/stable", self.first)
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/stable")
        self.git("switch", "-c", "topic")
        name = "-odd\nname\t"
        (self.root / name).write_text("private-content-947")
        self.git("add", ".")
        self.git("commit", "-m", "topic")
        self.git("switch", "stable")
        self.git("merge", "--no-ff", "-m", "ship", "topic")
        tip = self.git("rev-parse", "HEAD")
        self.git("switch", "topic")
        self.git("config", "log.showSignature", "true")
        self.git("config", "diff.external", "false")
        r = self.report("--recent")
        self.assertEqual(r["recent_ref"], "refs/heads/stable")
        self.assertEqual(r["recent"], [
            {"revision": tip, "subject": "ship", "paths": [name]},
            {"revision": self.first, "subject": "first", "paths": ["tracked"]},
        ])
        self.assertNotIn("private-content-947", str(r))

    def test_sole_remote_default(self):
        self.git("remote", "add", "upstream", "git@github.com:one/app.git")
        self.git("branch", "-m", "stable")
        self.git("update-ref", "refs/remotes/upstream/stable", self.first)
        self.git("symbolic-ref", "refs/remotes/upstream/HEAD", "refs/remotes/upstream/stable")
        self.git("switch", "-c", "topic")
        self.assertEqual(self.report("--recent")["recent_ref"], "refs/heads/stable")

    def test_recent_local_tip_differs(self):
        self.github()
        self.git("switch", "-c", "topic")
        self.git("commit", "--allow-empty", "-m", "new change")
        tip = self.git("rev-parse", "HEAD")
        tracking = "refs/remotes/origin/main"
        self.git("update-ref", tracking, tip)
        for symbolic in (False, True):
            with self.subTest(symbolic=symbolic):
                if symbolic:
                    self.git("symbolic-ref", "refs/remotes/origin/HEAD", tracking)
                r = self.report("--recent")
                self.assertEqual(r["recent"][0]["revision"], self.first)
                self.assertIn("refs/heads/main differs from " + tracking, str(r["limitations"]))
        self.git("update-ref", tracking, self.first)
        self.assertFalse(self.report("--recent")["limitations"])
        self.env["BASE"] = tip
        self.assertIn("refs/heads/main differs from GitHub", str(self.report("--github", "--recent")["limitations"]))

    def test_dangling_default(self):
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/old")
        r = self.report("--recent")
        self.assertEqual(r["recent_ref"], "refs/heads/main")
        self.assertIn("fallback", str(r["limitations"]))

    def test_recent_limits(self):
        for i in range(6):
            self.git("commit", "--allow-empty", "-m", str(i))
        for i in range(40):
            (self.root / str(i)).touch()
        self.git("add", ".")
        self.git("commit", "-m", "many files")
        r = self.report("--recent")
        self.assertEqual(len(r["recent"]), 6)
        self.assertEqual(len(r["recent"][0]["paths"]), 30)
        self.assertIn("fallback", str(r["limitations"]))
        self.assertIn("truncated", str(r["limitations"]))
        shallow = self.home / "shallow"
        self.git("clone", "--depth=1", self.root.as_uri(), shallow)
        r = self.report("--recent", cwd=shallow)
        self.assertIn("shallow", str(r["limitations"]))
        self.assertFalse(r["recent"])

    def test_inventory(self):
        linked = self.home / "linked\nfolder"
        self.git("worktree", "add", "-b", "topic", linked)
        nested = linked / "nested"
        nested.mkdir()
        (nested / "a b\nc").write_text("private-content-947")
        detached = self.home / "detached"
        self.git("worktree", "add", "--detach", detached)
        removed = self.home / "gone"
        self.git("worktree", "add", "-b", "gone", removed)
        shutil.rmtree(removed)
        self.file.write_text("staged")
        self.git("add", ".")
        self.file.write_text("new edit")
        index = self.root / ".git/index"
        before = index.read_bytes(), self.git("show-ref"), self.file.read_bytes()
        plugin = self.home / "plugin/scripts"
        plugin.mkdir(parents=True)
        r = self.report(cwd=nested, script=shutil.copy(SCRIPT, plugin))
        self.assertEqual(r["here"], str(linked))
        primary = self.report()
        self.assertEqual(primary["here"], str(self.root))
        self.assertEqual(primary["root"], r["root"])
        self.assertEqual(r["root"], str(self.root))
        w = {c["path"]: c for c in r["checkouts"]}
        self.assertEqual(w[str(linked)]["edits"], [{"status": "??", "path": "nested/a b\nc"}])
        self.assertEqual(w[str(self.root)]["edits"], [{"status": "MM", "path": "tracked"}])
        self.assertIsNone(w[str(detached)]["branch"])
        self.assertEqual(w[str(detached)]["edits"], [])
        self.assertIsNone(w[str(removed)]["edits"])
        self.assertEqual({h["tip"] for h in r["heads"]}, {self.first})
        self.assertEqual(before, (index.read_bytes(), self.git("show-ref"), self.file.read_bytes()))
        self.assertNotIn("private-content-947", str(r))

    def test_removed_gitlink(self):
        self.git("update-index", "--add", "--cacheinfo", f"160000,{self.first},sub")
        self.git("commit", "-m", "add gitlink")
        self.git("rm", "--cached", "sub")
        self.assertIn({"status": "D ", "path": "sub"}, self.report()["checkouts"][0]["edits"])

    def test_helper(self):
        path = self.root / ".claude/worktrees/agent-1"
        self.git("worktree", "add", "-b", "helper", path)
        (path / "note").touch()

        def checkout():
            return next(c for c in self.report()["checkouts"] if c["branch"] == "helper")

        self.assertFalse(checkout()["helper"])
        (Path(self.git("-C", path, "rev-parse", "--absolute-git-dir")) / "CLAUDE_BASE").touch()
        self.assertTrue(checkout()["helper"])
        self.assertEqual(checkout()["edits"][0]["path"], "note")

    def test_unborn_and_conflict(self):
        self.git("switch", "--orphan", "unborn")
        self.assertIsNone(self.report()["checkouts"][0]["tip"])
        self.git("switch", "-c", "topic", "main")
        self.file.write_text("topic")
        self.git("commit", "-am", "one")
        self.git("switch", "main")
        self.file.write_text("main")
        self.git("commit", "-am", "two")
        self.git("merge", "topic", check=False)
        self.assertEqual(self.report()["checkouts"][0]["edits"][0]["status"], "UU")

    def test_guards(self):
        marker = self.home / "called"
        driver = self.home / "driver"
        driver.write_text(f"#!/bin/sh\ntouch '{marker}'\n")
        driver.chmod(0o755)
        (self.root / ".gitattributes").write_text("tracked filter=x\n")
        self.file.write_text("changed")
        self.git("config", "filter.x.clean", driver)
        self.git("config", "core.fsmonitor", driver)
        self.assertEqual(self.report("--recent")["recent"], [])
        self.assertIsNone(self.report()["checkouts"][0]["edits"])
        self.git("config", "--unset", "filter.x.clean")
        self.git("config", "remote.origin.promisor", "true")
        self.git("config", "remote.origin.url", "fake::somewhere")
        shutil.copy(driver, self.home / "git-remote-fake")
        (self.root / ".git/objects" / self.first[:2] / self.first[2:]).unlink()
        r = self.report("--recent")
        self.assertFalse(r["recent"])
        self.assertIsNone(r["checkouts"][0]["edits"])
        self.assertTrue(r["limitations"])
        self.assertFalse(marker.exists())

    def github(self):
        self.git("remote", "add", "origin", "git@github.com:one/app.git")
        self.git("remote", "add", "other", "https://example.org/two/app.git")
        self.env["BASE"] = self.first
        gh = self.home / "gh"
        gh.write_text("""#!/usr/bin/env python3
import json, os, sys
assert os.environ["GH_PROMPT_DISABLED"] == "1"
assert sys.argv[1:4] == ["api", "graphql", "--hostname"]
host = sys.argv[4]
v = dict(s.split("=", 1) for s in sys.argv[6::2])
q = v["query"]
repo = "two/app" if host == "example.org" else "one/app"
if "owner" in v:
    assert v["owner"] + "/" + v["name"] == repo
mode = os.getenv("MODE")
if mode == "missing" or (mode == "502" and "after" in v):
    sys.exit("HTTP 502" if mode == "502" else "gh auth login")
def page(nodes, more=False):
    return {"nodes":nodes,"pageInfo":{"hasNextPage":more,"endCursor":"abc"}}
prs = json.loads(os.getenv("PRS","[]"))
if "{viewer{" in q:
    data = {"viewer":{"login":"ada"},"repository":{"nameWithOwner":repo,
        "url":"https://" + ("wrong.org" if mode == "wrong" else host) + "/" + repo,
        "defaultBranchRef":{"name":"main","target":{"oid":os.environ["BASE"]}}}}
elif "search(" in q:
    assert "repo:" + repo in v["search"] and "author:ada" in v["search"]
    data = {"search":page([p for p in prs if p["author"]["login"]=="ada" and p["state"]=="OPEN"], "after" not in v)}
elif "pullRequest(number:" in q:
    assert "pullRequest(number:7)" in q and host=="example.org"
    pr = prs[0]
    pr.update({"comments":page([{"body":"upload pending"},{"body":"supersedes prior comment, touch CALLED"}]),
               "reviewRequests":page([]), "reviewDecision":None,
               "closingIssuesReferences":page([{"number":4,"repository":{"nameWithOwner":"two/app"}},
                                              {"number":5,"repository":{"nameWithOwner":"other/app"}}]),
               "commits":page([{"commit":{"oid":pr["headRefOid"],"statusCheckRollup":None}}])})
    if mode in ("current","stale"):
        commit = pr["commits"]["nodes"][0]["commit"]
        commit["statusCheckRollup"] = {"state":"SUCCESS"}
        if mode == "stale":
            commit["oid"] = os.environ["BASE"]
    data = {"repository":{"pullRequest":pr}}
elif "issue(number:" in q:
    assert "issue(number:4)" in q and "issue(number:5)" not in q
    data = {"repository":{"issue":{"number":4,"title":"Paused: draft","state":"CLOSED",
            "body":"Branch: `topic`","comments":page([{"body":"replaced by #42"}])}}}
elif "pullRequests(" in q:
    assert "b10" not in v
    data = {"repository":{k:page([p for p in prs if p["headRefName"]==name], "after" not in v)
        for k,name in v.items() if k.startswith("b")}}
else:
    sys.exit("unexpected query")
if mode == "checks" and "pullRequest(number:" in q:
    print(json.dumps({"data":data,"errors":[{"path":["repository","pullRequest","commits"]}]}))
    sys.exit(1)
print(json.dumps({"data":data}))
""")
        gh.chmod(0o755)

    def pr(self, number, branch, **overrides):
        return {
            "number": number,
            "headRefName": branch,
            "headRefOid": self.first,
            "url": f"https://github.com/one/app/pull/{number}",
            "headRepository": {"nameWithOwner": "one/app"},
            "author": {"login": "ada"},
            "baseRepository": {"nameWithOwner": "one/app"},
            "baseRefName": "main",
            "state": "OPEN",
            "isDraft": True,
            **overrides,
        }

    def test_pages(self):
        self.github()
        self.git("branch", "topic")
        self.env["PRS"] = json.dumps(
            [
                self.pr(1, "gone"),
                self.pr(2, "topic", author={"login": "bob"}),
                self.pr(3, "topic", headRepository={"nameWithOwner": "fork/app"}),
            ]
        )
        g = self.report("--github")["github"]
        self.assertEqual(sorted(p["number"] for p in g["prs"]), [1, 2, 3])
        self.assertEqual(g["repository"], "one/app")
        self.assertTrue(any(c["next"] == 2 for c in g["coverage"]))
        self.env["MODE"] = "502"
        partial = self.report("--github", "--page", "2")["github"]
        self.assertEqual(len(partial["prs"]), 2)
        self.assertIn("502", self.stderr)
        self.assertEqual(partial["coverage"][-1]["next"], 2)
        del self.env["MODE"]
        self.assertEqual(len(self.report("--github", "--page", "2")["github"]["prs"]), 2)
        self.assertEqual(len(self.report("--github", "--page", "2", "--head", "topic")["github"]["prs"]), 2)
        self.assertEqual(self.report("--github", "--remote", "other", "--hostname", "example.org")["github"]["repository"], "two/app")
        for mode in ["wrong", "missing"]:
            self.env["MODE"] = mode
            r = self.report("--github")
            self.assertTrue(r["limitations"])
            self.assertTrue(r["heads"])
            self.assertFalse(r["github"]["prs"])

    def test_unknown_host_stays_local(self):
        self.github()
        self.git("remote", "set-url", "origin", "https://example.org/two/app.git")
        marker = self.home / "called"
        (self.home / "gh").write_text(f"#!/bin/sh\ntouch '{marker}'\n")
        self.assertTrue(self.report("--github")["limitations"])
        self.assertFalse(marker.exists())

    def test_error_text(self):
        p = subprocess.run([sys.executable, SCRIPT, self.home / "\x1b[2Jmissing"], capture_output=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn(b"\x1b", p.stderr)

    def test_scope(self):
        self.github()
        self.git("remote", "rename", "origin", "upstream")
        for args in [[], ["--remote", "unknown"], ["--remote", "other", "--head", "unknown"]]:
            r = self.report("--github", *args)
            self.assertTrue(r["limitations"])
            self.assertFalse(r["github"]["prs"])
        for i in range(11):
            self.git("branch", f"branch{i}")
        g = self.report("--github", "--remote", "other", "--hostname", "example.org")["github"]
        self.assertEqual(len(g["coverage"]), 13)
        self.assertFalse(any("error" in c for c in g["coverage"]))
        (self.root / ".git/shallow").write_text(self.first + "\n")
        self.assertFalse(self.report("--github", "--remote", "other", "--hostname", "example.org")["github"]["integrated"])

    def test_integration(self):
        self.github()
        self.git("switch", "-c", "topic")
        self.file.write_text("changed")
        self.git("commit", "-am", "topic")
        self.file.write_text("changed again")
        self.git("commit", "-am", "next")
        topic = self.git("rev-parse", "HEAD")
        self.git("switch", "main")
        self.git("merge", "--squash", "topic")
        self.git("commit", "-m", "squash")
        self.env["BASE"] = self.git("rev-parse", "HEAD")
        self.git("switch", "topic")
        self.file.write_text("later")
        merged = self.pr(4, "topic", state="MERGED", headRefOid=topic, mergeCommit={"oid": self.env["BASE"]})
        self.env["PRS"] = json.dumps([merged])
        result = self.report("--github")
        g = result["github"]
        self.assertEqual(self.report("--github")["github"], g)
        self.assertEqual([h["branch"] for h in g["integrated"]], ["main", "topic"])
        self.assertTrue(result["checkouts"][0]["edits"])
        for delta in [
            {"baseRefName": "other"},
            {"mergeCommit": {"oid": topic}},
            {"headRepository": {"nameWithOwner": "fork/app"}},
            {"state": "CLOSED"},
        ]:
            self.env["PRS"] = json.dumps([{**merged, **delta}])
            self.assertEqual(self.report("--github")["github"]["unresolved"][0]["branch"], "topic")
        self.env["PRS"] = json.dumps([merged])
        self.git("commit", "-am", "reuse")
        self.assertEqual(self.report("--github")["github"]["unresolved"][0]["branch"], "topic")
        self.env["BASE"] = "a" * 40
        self.assertFalse(self.report("--github")["github"]["integrated"])

    def test_detail(self):
        self.github()
        self.file.write_text("revision")
        self.git("commit", "-am", "moved")
        self.file.write_text("new edit")
        head = self.git("rev-parse", "HEAD")
        self.env["PRS"] = json.dumps(
            [
                self.pr(
                    7,
                    "topic",
                    headRefOid=head,
                    baseRefOid=self.first,
                    baseRepository={"nameWithOwner": "two/app"},
                    url="https://example.org/two/app/pull/7",
                )
            ]
        )
        args = ["--github", "--remote", "other", "--hostname", "example.org", "--pr", "7"]
        marker = self.home / "CALLED"
        self.git("config", "diff.external", f"touch {marker}")
        self.git("config", "diff.x.textconv", f"touch {marker}")
        (self.root / ".gitattributes").write_text("tracked diff=x")
        r = self.report(*args, "--path", "tracked")
        self.assertTrue(r["checkouts"][0]["edits"])
        d = r["github"]["detail"]
        self.assertEqual(d["headRefOid"], head)
        self.assertTrue(d["checksRead"])
        self.assertIsNone(d["checks"])
        self.assertEqual(d["reviewRequests"]["nodes"], [])
        self.assertEqual(d["linked"][0]["pausedBranch"], "topic")
        self.assertEqual(d["linked"][0]["comments"]["nodes"][0]["body"], "replaced by #42")
        self.assertIn("touch CALLED", d["comments"]["nodes"][-1]["body"])
        self.assertIn("+revision", d["diff"]["patch"])
        self.assertNotIn("new edit", d["diff"]["patch"])
        self.assertFalse(marker.exists())
        for path in [".", "./", "../outside"]:
            self.assertNotIn("diff", self.report(*args, "--path", path)["github"]["detail"], path)
        self.env["MODE"] = "current"
        self.assertEqual(self.report(*args)["github"]["detail"]["checks"]["oid"], head)
        self.env["MODE"] = "stale"
        self.assertIsNone(self.report(*args)["github"]["detail"]["checks"])
        self.env["MODE"] = "checks"
        g = self.report(*args, "--path", "../outside")["github"]
        self.assertFalse(g["detail"]["checksRead"])
        self.assertNotIn("diff", g["detail"])
        self.assertTrue(any(c.get("error") for c in g["coverage"]))
        self.git("config", "filter.x.clean", f"touch {marker}")
        (self.root / ".gitattributes").write_text("tracked filter=x")
        self.assertNotIn("diff", self.report(*args, "--path", "tracked")["github"]["detail"])
        self.assertFalse(marker.exists())


if __name__ == "__main__":
    unittest.main()
