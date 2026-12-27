"""Offline release fixtures. No real installation or release commands."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.dont_write_bytecode = True
import forge_package as package
import forge_update as update

FIRST, NEXT = "a" * 40, "b" * 40


def archive(path, revision, extra=None):
    with zipfile.ZipFile(path, "w") as z:
        z.comment = revision.encode()
        for name in ("scripts/forge", "scripts/install.sh", "scripts/install.py", "scripts/forge_update.py",
                     "scripts/forge_package.py", "home/server.js", "engine/pyproject.toml",
                     "scripts/forge-requirements.json", "herdr/mods/forge-open/main.js", "engine/prompts/role-coder.md"):
            info = zipfile.ZipInfo(f"forge-{revision}/{name}")
            info.external_attr = 0o100755 << 16
            z.writestr(info, revision)
        if extra:
            z.writestr(f"forge-{revision}/{extra}", "unexpected")


class Release(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with patch.dict(os.environ, HOME=tmp.name):
            self.m = update.Machine()
        self.app = self.m.root = self.m.share.resolve() / "app"
        self.m.share.mkdir(parents=True)
        with patch.object(package, "download", side_effect=archive):
            package.install(self.app, FIRST)

    def test_update(self):
        m = self.m
        refs = {"main": "c" * 40, "production": NEXT}
        with patch.object(package, "download", side_effect=archive) as get:
            with patch.object(m, "run", side_effect=AssertionError("Git on released files")):
                self.assertEqual(update.checkout(m, refs, True, print)[0], "pending")
                get.assert_not_called()
                self.assertEqual(update.package_revision(m.root), FIRST)
                result = update.checkout(m, refs, False, print)
                self.assertEqual(result, ("updated", FIRST, NEXT))
                self.assertEqual(update.checkout(m, refs, False, print)[0], "current")
                get.assert_called_once()
                with patch.object(m, "which", return_value=None):
                    self.assertTrue(update.checkout_integrations(m, False, result, print))
        self.assertEqual(update.package_revision(m.root), NEXT)
        self.assertTrue(os.access(m.root / "scripts/forge", os.X_OK))
        self.assertFalse((m.root / ".git").exists())

    def test_interrupted_or_invalid(self):
        for broken in (lambda p, r: archive(p, FIRST), lambda p, r: archive(p, r, "../outside"),
                       lambda p, r: p.write_bytes(b"partial"), subprocess.CalledProcessError(1, "curl")):
            with patch.object(package, "download", side_effect=broken):
                self.assertEqual(update.checkout(self.m, {"production": NEXT}, False, print)[0], "failed")
            self.assertEqual(update.package_revision(self.app), FIRST)
            self.assertEqual((self.app / "scripts/forge").read_text(), FIRST)
            self.assertFalse((self.m.share / "outside").exists())

    def test_recover_previous_on_rename_failure(self):
        move = Path.rename
        def fail_staged(source, destination):
            if destination == self.app and source.parent.name.startswith("tmp"):
                raise OSError("simulated move failure")
            return move(source, destination)
        with patch.object(package, "download", side_effect=archive), patch.object(Path, "rename", fail_staged):
            with self.assertRaisesRegex(OSError, "simulated move failure"):
                package.install(self.app, NEXT, FIRST)
        self.assertEqual(update.package_revision(self.app), FIRST)
        self.assertEqual((self.app / "scripts/forge").read_text(), FIRST)

    def test_occupied(self):
        (self.app / ".forge-revision").unlink()
        with patch.object(package, "download") as get:
            with self.assertRaises(ValueError):
                package.install(self.app, NEXT)
            get.assert_not_called()
        self.assertEqual((self.app / "scripts/forge").read_text(), FIRST)


if __name__ == "__main__":
    unittest.main()
