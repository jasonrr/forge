import io
import os
import stat

import pytest

from muster import cli, release_code


def run(monkeypatch, text):
    monkeypatch.setattr("sys.stdin", io.StringIO(text))
    return cli.standalone(["release-code", "check"])


def test_no_file_is_2_and_names_configure(standalone_home, monkeypatch, capsys):
    assert run(monkeypatch, "x\n") == 2
    assert "muster configure" in capsys.readouterr().err


def test_right_code_0_wrong_code_1(standalone_home, monkeypatch, capsys):
    release_code.set_code("orchid-7")
    assert run(monkeypatch, "orchid-7\n") == 0
    assert run(monkeypatch, "orchid-8\n") == 1
    assert capsys.readouterr().err == ""


def test_the_file_is_private_and_holds_no_code(standalone_home):
    release_code.set_code("orchid-7")
    file = release_code.path()
    assert stat.S_IMODE(file.stat().st_mode) == 0o600
    text = file.read_text()
    assert "orchid-7" not in text and text.startswith("scrypt$16384$8$1$")
    assert text.count("\n") == 1


def test_set_code_takes_a_new_salt_and_replaces_the_old_code(standalone_home, monkeypatch):
    release_code.set_code("orchid-7")
    first = release_code.path().read_text()
    release_code.set_code("orchid-7")
    assert release_code.path().read_text() != first
    release_code.set_code("lilac-99")
    assert run(monkeypatch, "orchid-7\n") == 1
    assert run(monkeypatch, "lilac-99\n") == 0


@pytest.mark.parametrize("line", ["garbage",
    "scrypt$1$8$1$" + "00" * 16 + "$" + "00" * 32,
    "scrypt$16384$8$1$zz$" + "00" * 32,
    "scrypt$16384$8$1$00$" + "00" * 32,
    "scrypt$16384$8$1$" + "00" * 16 + "$00"])
def test_a_broken_line_is_4(standalone_home, monkeypatch, capsys, line):
    release_code.path().write_text(line + "\n")
    assert run(monkeypatch, "x\n") == 4
    assert "cannot be read; run muster configure" in capsys.readouterr().err


def test_a_failed_check_is_3(standalone_home, monkeypatch, capsys):
    release_code.set_code("orchid-7")
    class Bad:
        buffer = io.BytesIO(b"\xff\xfe\n")
        def isatty(self):
            return False
    monkeypatch.setattr("sys.stdin", Bad())
    assert cli.standalone(["release-code", "check"]) == 3
    assert "could not check the code" in capsys.readouterr().err
    monkeypatch.setattr(release_code, "matches", lambda code: (_ for _ in ()).throw(RuntimeError("boom")))
    assert run(monkeypatch, "x\n") == 3


def test_set_code_leaves_no_temporary_file(standalone_home):
    release_code.set_code("orchid-7")
    assert not (release_code.path().parent / "release-code.tmp").exists()


def test_check_needs_no_config_toml(standalone_home, monkeypatch):
    release_code.set_code("orchid-7")
    os.remove(standalone_home / "config.toml")
    assert run(monkeypatch, "orchid-7\n") == 0


def test_broken_symlink_is_unreadable(standalone_home, monkeypatch):
    release_code.path().symlink_to("missing-code-target")
    assert run(monkeypatch, "x\n") == 4


def test_unreadable_check_never_counts_as_wrong(standalone_home, monkeypatch):
    release_code.set_code("orchid-7")
    monkeypatch.setattr(release_code, "matches", lambda code: True if code == "" else None)
    assert run(monkeypatch, "x\n") == 4
