"""The one check of a picture file, shared by `muster reply --image` and a chat's send: both refuse the same files
with the same words."""
import base64
import contextlib
import errno
import hashlib
import os
import stat

MAX_COUNT = 4
MAX_BYTES = 10 * 1024 * 1024  # a picture the agent made: it is kept and shown, never sent to a model
MAX_SENT = 7 * 1024 * 1024  # a person's picture: as base64 9.8 MB, under the 10 MB a model takes (#798)
KEPT_MAX = 50  # files in one relay's folder of the agent's pictures
EXTENSION = {"image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/webp": ".webp"}
MIME = {extension: mime for mime, extension in EXTENSION.items()}


class Refused(Exception):
    """The message says why a picture is refused."""


def kind(head):
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return None


def read(path, whole=False):
    """(mime, data) of a picture file, opened once: its size, type and bytes all come from that descriptor, so a file
    swapped after the check cannot pass. data is the first 16 bytes, or the whole file with whole=True."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)  # NONBLOCK: a named pipe must not hang the open
    except (FileNotFoundError, NotADirectoryError):
        raise Refused(f"no such picture file: {path}") from None
    except OSError as error:
        if error.errno == errno.ELOOP:  # a symlink (O_NOFOLLOW)
            raise Refused(f"no such picture file: {path}") from None
        raise Refused(f"cannot read the picture: {path}") from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise Refused(f"no such picture file: {path}")
        if info.st_size > MAX_SENT:
            raise Refused(f"a picture is at most 7 MiB: {path}")
        with os.fdopen(fd, "rb", closefd=False) as f:
            head = f.read(16)
            mime = kind(head)
            if mime is None:
                raise Refused(f"not a PNG, JPEG, GIF or WebP picture: {path}")
            if not whole:
                return mime, head
            data = head + f.read(MAX_SENT + 1 - len(head))
        if len(data) > MAX_SENT:  # grew while it was read
            raise Refused(f"a picture is at most 7 MiB: {path}")
        return mime, data
    except OSError:
        raise Refused(f"cannot read the picture: {path}") from None
    finally:
        os.close(fd)


def kept(data_b64, folder, cap=None):
    """The path (a string) of a picture the agent sent as base64, written under `folder`, or None when it is not a picture, is too
    large, cannot be written, or would be a new file in a folder that already holds `cap`. The name is the hash of the bytes: the
    same picture is the same file."""
    cap = KEPT_MAX if cap is None else cap
    if not isinstance(data_b64, str) or len(data_b64) > MAX_BYTES * 4 // 3 + 4:  # never decode a block that is too large
        return None
    try:
        data = base64.b64decode(data_b64, validate=True)
    except ValueError:
        return None
    mime = kind(data[:16])
    if mime is None or len(data) > MAX_BYTES:
        return None
    path = folder / (hashlib.sha256(data).hexdigest()[:32] + EXTENSION[mime])
    part = path.with_suffix(".part")
    try:
        folder.mkdir(mode=0o700, exist_ok=True)
        if path.exists():
            return str(path)
        if sum(1 for _ in folder.iterdir()) >= cap:
            return None
        with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
            f.write(data)
        os.replace(part, path)  # a reader never sees half a file
    except OSError:  # a full disk must not end the relay's reader, and with it the chat
        with contextlib.suppress(OSError):
            part.unlink()
        return None
    return str(path)


def checked(paths):
    """[(path, mime)] for pictures that pass every rule, else raises Refused."""
    if len(paths) > MAX_COUNT:
        raise Refused(f"at most {MAX_COUNT} pictures in one message")
    for path in paths:
        # an ESC ends a bracketed paste early and Ctrl-C stops the agent: neither may be typed into a terminal, nor
        # shown in a message. isprintable is False for control, format (a direction mark, a zero-width character),
        # surrogate and every separator character but the plain space; this is checked first, before the path is echoed
        if not path.isprintable() or " " in path:
            raise Refused("a picture path must have no white space or control character")
        if not os.path.isabs(path):
            raise Refused(f"a picture path must be absolute: {path}")
    return [(path, read(path)[0]) for path in paths]


def named(text, paths, lines):
    """The text with each picture path named: on a line of its own where the message keeps its lines, else after the words."""
    named = [f"Picture: {p}" for p in paths]
    if lines:
        return "\n".join(([text, ""] if text and named else [text] if text else []) + named)
    return " ".join(([text] if text else []) + named)
