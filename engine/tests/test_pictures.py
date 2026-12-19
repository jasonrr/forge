"""pictures: the one check of a picture file that `muster reply --image` and a chat's send share."""
import base64
import os

import pytest

from muster import pictures

PNG = b"\x89PNG\r\n\x1a\n" + b"rest"
KINDS = {
    "image/png": PNG,
    "image/jpeg": b"\xff\xd8\xff\xe0rest",
    "image/gif": b"GIF89arest",
    "image/webp": b"RIFF\x00\x00\x00\x00WEBPrest",
}


def make(tmp_path, data=PNG, name="p.png"):
    path = tmp_path / name
    path.write_bytes(data)
    return str(path)


def refused(paths):
    with pytest.raises(pictures.Refused) as error:
        pictures.checked(paths)
    return str(error.value)


@pytest.mark.parametrize("mime", KINDS)
def test_each_kind(tmp_path, mime):
    path = make(tmp_path, KINDS[mime], "p." + mime[6:])
    assert pictures.checked([path]) == [(path, mime)]


def test_the_bytes_decide_not_the_name(tmp_path):
    path = make(tmp_path, KINDS["image/jpeg"], "p.png")
    assert pictures.checked([path]) == [(path, "image/jpeg")]


def test_gif87a(tmp_path):
    assert pictures.checked([make(tmp_path, b"GIF87arest")])[0][1] == "image/gif"


def test_more_than_four(tmp_path):
    path = make(tmp_path)
    assert pictures.checked([path] * 4)
    assert refused([path] * 5) == "at most 4 pictures in one message"


def test_a_relative_path(tmp_path):
    assert refused(["p.png"]) == "a picture path must be absolute: p.png"


def test_a_relative_path_is_not_echoed_with_a_control_character():
    assert refused(["p\x1b[2J.png"]) == "a picture path must have no white space or control character"


@pytest.mark.parametrize("bad", ["a\N{RIGHT-TO-LEFT OVERRIDE}b", "a\N{ZERO WIDTH SPACE}b", "a\N{NO-BREAK SPACE}b"])
def test_direction_marks_and_invisible_characters(bad):
    assert refused(["/tmp/" + bad]) == "a picture path must have no white space or control character"


@pytest.mark.parametrize("bad", ["a b", "a\tb", "a\nb", "a\x1bb", "a\x03b", "a\x85b", "a\x7fb", "a\N{LINE SEPARATOR}b"])
def test_white_space_and_control_characters(bad):
    assert refused(["/tmp/" + bad]) == "a picture path must have no white space or control character"


def test_control_character_in_a_folder_name(tmp_path):
    for bad in ("\x1b", "\x03"):
        folder = tmp_path / ("d" + bad)
        folder.mkdir()
        assert "control" in refused([make(folder)])


def test_a_missing_file_a_folder_and_a_symlink(tmp_path):
    real = make(tmp_path)
    link = str(tmp_path / "link.png")
    os.symlink(real, link)
    assert refused([str(tmp_path / "none.png")]) == f"no such picture file: {tmp_path / 'none.png'}"
    assert refused([str(tmp_path)]) == f"no such picture file: {tmp_path}"
    assert refused([link]) == f"no such picture file: {link}"


def test_a_named_pipe_is_refused_at_once(tmp_path):
    fifo = str(tmp_path / "pipe.png")
    os.mkfifo(fifo)
    assert refused([fifo]) == f"no such picture file: {fifo}"


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any file")
def test_a_file_that_cannot_be_opened(tmp_path):
    path = make(tmp_path)
    os.chmod(path, 0)
    assert refused([path]) == f"cannot read the picture: {path}"


def test_a_path_the_file_system_cannot_encode():
    assert refused(["/tmp/a" + chr(0xD800)]) == "a picture path must have no white space or control character"


def test_too_large(tmp_path, monkeypatch):
    path = make(tmp_path, PNG + b"x" * 20)
    monkeypatch.setattr(pictures, "MAX_SENT", 10)
    assert refused([path]) == f"a picture is at most 7 MiB: {path}"


def test_a_sent_picture_fits_a_model_as_base64(tmp_path):
    # 10 MB of base64 is what a model takes for one picture (#798); an agent's own picture is only shown, so it keeps 10 MiB
    assert pictures.MAX_SENT == 7 * 1024 * 1024 and pictures.MAX_SENT * 4 / 3 < 10_000_000
    path = make(tmp_path, PNG)
    with open(path, "r+b") as f:
        f.truncate(pictures.MAX_SENT + 1)
    assert refused([path]) == f"a picture is at most 7 MiB: {path}"
    assert pictures.MAX_BYTES == 10 * 1024 * 1024


def test_not_a_picture(tmp_path):
    path = make(tmp_path, b"RIFF\x00\x00\x00\x00WAVEdata")
    assert refused([path]) == f"not a PNG, JPEG, GIF or WebP picture: {path}"


def test_read_whole(tmp_path):
    path = make(tmp_path, PNG + b"more")
    assert pictures.read(path, whole=True) == ("image/png", PNG + b"more")
    assert pictures.read(path)[0] == "image/png"


def test_named():
    assert pictures.named("look", ["/a", "/b"], lines=True) == "look\n\nPicture: /a\nPicture: /b"
    assert pictures.named("", ["/a"], lines=True) == "Picture: /a"
    assert pictures.named("look", ["/a", "/b"], lines=False) == "look Picture: /a Picture: /b"
    assert pictures.named("", ["/a", "/b"], lines=False) == "Picture: /a Picture: /b"


def b64(data):
    return base64.b64encode(data).decode()


def test_kept_writes_a_picture_once_under_its_hash(tmp_path):
    first = pictures.kept(b64(PNG), tmp_path / "k")
    assert first.endswith(".png") and open(first, "rb").read() == PNG
    assert os.stat(first).st_mode & 0o777 == 0o600 and os.stat(tmp_path / "k").st_mode & 0o777 == 0o700
    assert pictures.kept(b64(PNG), tmp_path / "k") == first
    assert len(list((tmp_path / "k").iterdir())) == 1


def test_kept_refuses_what_is_not_a_picture_or_not_base64(tmp_path):
    assert pictures.kept(b64(b"just text"), tmp_path / "k") is None
    assert pictures.kept("not base64!", tmp_path / "k") is None
    assert pictures.kept(None, tmp_path / "k") is None


def test_kept_refuses_a_long_string_without_decoding(tmp_path, monkeypatch):
    def never(*a, **k):
        raise AssertionError("decoded")
    monkeypatch.setattr(pictures.base64, "b64decode", never)
    assert pictures.kept("!" * (pictures.MAX_BYTES * 4 // 3 + 5), tmp_path / "k") is None


def test_kept_stops_at_the_cap_but_still_finds_a_kept_picture(tmp_path):
    other = PNG + b"2"
    first = pictures.kept(b64(PNG), tmp_path / "k", cap=1)
    assert pictures.kept(b64(other), tmp_path / "k", cap=1) is None
    assert pictures.kept(b64(PNG), tmp_path / "k", cap=1) == first


def test_kept_is_none_when_the_file_cannot_be_written(tmp_path, monkeypatch):
    def full(*a):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(pictures.os, "replace", full)
    assert pictures.kept(b64(PNG), tmp_path / "k") is None
    assert list((tmp_path / "k").iterdir()) == []


def test_kept_is_none_when_its_folder_is_a_file(tmp_path):
    (tmp_path / "k").write_text("x")
    assert pictures.kept(b64(PNG), tmp_path / "k") is None
