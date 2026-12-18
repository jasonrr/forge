"""pictures: the one check of a picture file that `muster reply --image` and a chat's send share."""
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
    monkeypatch.setattr(pictures, "MAX_BYTES", 10)
    assert refused([path]) == f"a picture is at most 10 MiB: {path}"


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
