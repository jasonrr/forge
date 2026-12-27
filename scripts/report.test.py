"""Offline work report tests. Only temporary repositories and a stand-in for gh."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().with_name("report.py")


class Report(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.root = self.home / "primary checkout"
        self.env = dict(HOME=str(self.home), PATH=f"{self.home}:{os.environ['PATH']}",
                        GIT_CONFIG_NOSYSTEM="1")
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
        return subprocess.run(["git", *args], cwd=self.root, env=self.env, check=check,
                              capture_output=True, text=True).stdout.strip()

    def report(self, *args, cwd=None, script=SCRIPT):
        p = subprocess.run([sys.executable, script, cwd or self.root, *args],
                           cwd=self.home, env=self.env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.stderr = p.stderr
        return json.loads(p.stdout)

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
        self.assertIsNone(self.report()["checkouts"][0]["edits"])
        self.git("config", "--unset", "filter.x.clean")
        self.git("config", "remote.origin.promisor", "true")
        self.git("config", "remote.origin.url", "fake::somewhere")
        shutil.copy(driver, self.home / "git-remote-fake")
        (self.root / ".git/objects" / self.first[:2] / self.first[2:]).unlink()
        r = self.report()
        self.assertIsNone(r["checkouts"][0]["edits"])
        self.assertTrue(r["limitations"])
        self.assertFalse(marker.exists())


if __name__ == "__main__":
    unittest.main()
