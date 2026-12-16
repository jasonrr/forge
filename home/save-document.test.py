"""Document publication and recovery on a real filesystem."""
import ctypes
import errno
import importlib.util
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch


sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("save_document", Path(__file__).with_name("save-document.py"))
save_document = importlib.util.module_from_spec(spec)
spec.loader.exec_module(save_document)


class SaveDocumentTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "doc.md"
        self.directory = Path(tempfile.mkdtemp(prefix=".forge-save-", dir=self.root))
        self.previous = self.directory / "previous.md"

    def save(self, expected="base\r\n"):
        return save_document.save(str(self.path), "new\r\n☃", expected, str(self.directory))

    def assertSaved(self, result, *, concurrent=False):
        self.assertEqual(result["ok"], True)
        self.assertEqual(result["recovery"], str(self.previous))
        self.assertEqual(result["concurrent"], concurrent)
        self.assertEqual(self.path.read_bytes(), "new\r\n☃".encode())

    def test_stale_compares_raw_bytes_before_exchange(self):
        self.path.write_bytes(b"base\r\n")
        with patch.object(save_document, "exchange") as exchange:
            result = self.save("base\n")
        self.assertEqual(result["ok"], False)
        self.assertEqual(result["code"], "STALE")
        exchange.assert_not_called()
        self.assertEqual(self.path.read_bytes(), b"base\r\n")
        self.assertFalse(self.directory.exists())

    def test_intervening_write_is_retained_by_one_exchange(self):
        self.path.write_bytes(b"base\r\n")
        real_exchange = save_document.exchange

        def edit_then_exchange(previous, path):
            self.path.write_text("intervening")
            real_exchange(previous, path)

        with patch.object(save_document, "exchange", side_effect=edit_then_exchange) as exchange:
            self.assertSaved(self.save(), concurrent=True)
            exchange.assert_called_once()
        self.assertEqual(self.previous.read_text(), "intervening")

    def test_old_open_fd_can_write_retained_inode_after_success(self):
        self.path.write_bytes(b"base\r\n")
        self.path.chmod(0o640)
        with self.path.open("r+b", buffering=0) as old:
            result = self.save()
            self.assertSaved(result)
            self.assertIsNone(result["warning"])
            self.assertEqual(self.previous.read_bytes(), b"base\r\n")
            self.assertEqual(os.fstat(old.fileno()).st_ino, self.previous.stat().st_ino)
            old.write(b"later\r\n")
        self.assertEqual(self.previous.read_bytes(), b"later\r\n")
        self.assertEqual(self.path.read_bytes(), "new\r\n☃".encode())
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o640)
        self.assertEqual(stat.S_IMODE(self.directory.stat().st_mode), 0o700)

    def test_unsupported_exchange_leaves_target_and_recovery_directory(self):
        self.path.write_bytes(b"base\r\n")
        other = Path(tempfile.mkdtemp(prefix=".forge-save-", dir=self.root)) / "previous.md"
        other.write_text("other save")
        with patch.object(save_document, "exchange", side_effect=OSError(errno.ENOTSUP, "unsupported")):
            result = self.save()
        self.assertEqual(result["ok"], False)
        self.assertEqual(result["code"], errno.errorcode[errno.ENOTSUP])
        self.assertIn("unsupported", result["message"])
        self.assertEqual(self.path.read_bytes(), b"base\r\n")
        self.assertEqual(self.previous.read_bytes(), "new\r\n☃".encode())
        self.assertEqual(other.read_text(), "other save")

    def test_preexisting_candidate_is_neither_written_nor_removed(self):
        self.path.write_bytes(b"base\r\n")
        self.previous.write_text("not ours")
        result = self.save()
        self.assertEqual(result["ok"], False)
        self.assertEqual(result["code"], "EEXIST")
        self.assertEqual(self.previous.read_text(), "not ours")
        self.assertEqual(self.path.read_bytes(), b"base\r\n")

    def test_creation_has_no_recovery(self):
        result = self.save(None)
        self.assertEqual(result, {"ok": True, "recovery": None, "concurrent": False, "warning": None})
        self.assertEqual(self.path.read_bytes(), "new\r\n☃".encode())
        self.assertFalse(self.directory.exists())

    def test_destination_appearing_during_creation_refuses(self):
        real_link = os.link

        def create_then_link(previous, path):
            self.path.write_text("other file")
            real_link(previous, path)

        with patch.object(save_document.os, "link", side_effect=create_then_link):
            result = self.save(None)
        self.assertEqual(result["ok"], False)
        self.assertEqual(result["code"], "EEXIST")
        self.assertEqual(self.path.read_text(), "other file")
        self.assertEqual(self.previous.read_bytes(), "new\r\n☃".encode())

    def test_initial_nonregular_file_refuses(self):
        os.mkfifo(self.path)
        result = self.save()
        self.assertEqual(result["ok"], False)
        self.assertTrue(stat.S_ISFIFO(self.path.lstat().st_mode))
        self.assertFalse(self.directory.exists())

    def test_link_or_fifo_appearing_at_exchange_is_retained_without_following(self):
        other = self.root / "other.md"
        other.write_bytes(b"base\r\n")
        real_exchange = save_document.exchange
        for kind in ("link", "fifo"):
            with self.subTest(kind=kind):
                self.path.write_bytes(b"base\r\n")

                def change_target(previous, path):
                    self.path.unlink()
                    if kind == "link":
                        self.path.symlink_to(other)
                    else:
                        os.mkfifo(self.path)
                    real_exchange(previous, path)

                with patch.object(save_document, "exchange", side_effect=change_target) as exchange:
                    result = self.save()
                self.assertSaved(result, concurrent=True)
                self.assertRegex(result["warning"], r"target changed")
                exchange.assert_called_once()
                if kind == "link":
                    self.assertEqual(self.previous.readlink(), other)
                else:
                    self.assertTrue(stat.S_ISFIFO(self.previous.lstat().st_mode))
                self.assertEqual(other.read_bytes(), b"base\r\n")
                self.previous.unlink()

    def test_error_returned_after_exchange_keeps_displaced_inode(self):
        self.path.write_bytes(b"base\r\n")
        old_inode = self.path.stat().st_ino
        real_exchange = save_document.exchange

        def exchange_then_error(previous, path):
            real_exchange(previous, path)
            raise OSError(errno.EIO, "exchange result unknown")

        with patch.object(save_document, "exchange", side_effect=exchange_then_error):
            result = self.save()
        self.assertEqual(self.path.read_bytes(), "new\r\n☃".encode())
        self.assertEqual(self.previous.read_bytes(), b"base\r\n")
        self.assertEqual(self.previous.stat().st_ino, old_inode)
        self.assertEqual(result["ok"], False)
        self.assertEqual(result["code"], "EIO")
        self.assertIn("may have been saved", result["message"])
        self.assertIn(str(self.previous), result["message"])
        self.assertIn("exchange result unknown", result["message"])

    def test_error_returned_after_link_keeps_staged_link(self):
        real_link = os.link

        def link_then_error(previous, path):
            real_link(previous, path)
            raise OSError(errno.EIO, "link result unknown")

        with patch.object(save_document.os, "link", side_effect=link_then_error):
            result = self.save(None)
        self.assertEqual(self.path.read_bytes(), "new\r\n☃".encode())
        self.assertEqual(self.previous.stat().st_ino, self.path.stat().st_ino)
        self.assertEqual(result["ok"], False)
        self.assertEqual(result["code"], "EIO")
        self.assertIn("may have been saved", result["message"])
        self.assertIn(str(self.previous), result["message"])
        self.assertIn("link result unknown", result["message"])

    def test_error_after_exchange_reports_save_with_retained_inode(self):
        self.path.write_bytes(b"base\r\n")
        real_lstat = os.lstat

        def fail_inspection(path, *args, **kwargs):
            if path == str(self.previous):
                raise PermissionError(errno.EACCES, "cannot inspect retained version")
            return real_lstat(path, *args, **kwargs)

        with patch.object(save_document.os, "lstat", side_effect=fail_inspection):
            result = self.save()
        self.assertSaved(result, concurrent=True)
        self.assertRegex(result["warning"], r"cannot inspect retained version")
        self.assertEqual(self.previous.read_bytes(), b"base\r\n")

    def test_edited_proposed_bytes_are_reported_after_publication(self):
        for existing in (True, False):
            with self.subTest(existing=existing):
                self.path = self.root / f"doc-{existing}.md"
                self.directory = Path(tempfile.mkdtemp(prefix=".forge-save-", dir=self.root))
                self.previous = self.directory / "previous.md"
                if existing:
                    self.path.write_bytes(b"base\r\n")
                real_publish = save_document.exchange if existing else os.link

                def edit_then_publish(previous, path):
                    self.previous.write_text("changed in the staging directory")
                    real_publish(previous, path)

                with patch.object(save_document if existing else os, "exchange" if existing else "link",
                                  side_effect=edit_then_publish) as publish:
                    result = self.save("base\r\n" if existing else None)
                publish.assert_called_once()
                self.assertTrue(result["ok"])
                self.assertTrue(result["concurrent"])
                self.assertRegex(result["warning"], "published text differs from the submitted text")
                self.assertEqual(self.path.read_text(), "changed in the staging directory")
                if existing:
                    self.assertEqual(result["recovery"], str(self.previous))
                    self.assertEqual(self.previous.read_bytes(), b"base\r\n")
                else:
                    self.assertIsNone(result["recovery"])

    def test_linux_exchange_calls_libc_with_exchange_flag_and_preserves_errno(self):
        libc = Mock()
        libc.renameat2.return_value = -1
        with patch.object(save_document.sys, "platform", "linux"), \
                patch.object(save_document.ctypes, "CDLL", return_value=libc) as load, \
                patch.object(save_document.ctypes, "get_errno", return_value=errno.ENOSYS):
            with self.assertRaises(OSError) as err:
                save_document.exchange(os.fspath(self.previous), os.fspath(self.path))
        self.assertEqual(err.exception.errno, errno.ENOSYS)
        load.assert_called_once_with(None, use_errno=True)
        libc.renameat2.assert_called_once_with(-100, os.fsencode(self.previous), -100, os.fsencode(self.path), 2)
        self.assertEqual(libc.renameat2.argtypes, [
            ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint,
        ])
        self.assertIs(libc.renameat2.restype, ctypes.c_int)


if __name__ == "__main__":
    unittest.main()
