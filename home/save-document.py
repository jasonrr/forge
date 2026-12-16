"""Publish Web Home's edit and leave the displaced inode where it can be recovered."""
import ctypes
import errno
import json
import os
import stat
import sys


def exchange(previous, path):
    libc = ctypes.CDLL(None, use_errno=True)
    source, target = os.fsencode(previous), os.fsencode(path)
    if sys.platform == "darwin":
        swap = getattr(libc, "renamex_np", None)
        argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
        args = (source, target, 2)  # RENAME_SWAP
    elif sys.platform == "linux":
        swap = getattr(libc, "renameat2", None)
        argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        args = (-100, source, -100, target, 2)  # AT_FDCWD and RENAME_EXCHANGE
    else:
        swap = None
    if swap is None:
        raise OSError(errno.ENOSYS, "Atomic file exchange is unavailable")
    swap.argtypes = argtypes
    swap.restype = ctypes.c_int
    if swap(*args) != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), path)


def regular_mode(mode, path):
    if not stat.S_ISREG(mode):
        raise OSError(errno.EINVAL, "The target changed type or is a special file", path)
    return stat.S_IMODE(mode)


def read_document(path):
    regular_mode(os.lstat(path).st_mode, path)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as file:
        mode = regular_mode(os.fstat(file.fileno()).st_mode, path)
        return file.read(), mode


def clean(directory, previous, created):
    try:
        if created:
            os.unlink(previous)
        os.rmdir(directory)
    except OSError as error:
        return str(error)
    return None


def save(path, text, expected, directory):
    previous = os.path.join(directory, "previous.md")
    created = False
    publication_attempted = False
    try:
        base = None if expected is None else expected.encode("utf-8")
        proposed = text.encode("utf-8")
        with open(previous, "xb") as draft:
            created = True
            draft.write(proposed)
            draft.flush()
            try:
                current, mode = read_document(path)
            except FileNotFoundError:
                current = None
            if current == base and current is not None:
                os.fchmod(draft.fileno(), mode)
        if current != base:
            clean(directory, previous, created)
            return {"ok": False, "code": "STALE", "message": "The file changed since it was read"}
        publication_attempted = True
        if current is None:
            os.link(previous, path)
        else:
            exchange(previous, path)
    except (OSError, UnicodeError) as error:
        message = str(error)
        if publication_attempted:
            # An operation can take effect before reporting an error. This path may hold the displaced inode.
            message = f"The document may have been saved. Check {path} and {previous} ({error})"
        else:
            clean(directory, previous, created)
        code = errno.errorcode.get(error.errno, "EIO") if isinstance(error, OSError) else "EINVAL"
        return {"ok": False, "code": code, "message": message}

    # Publication already committed. Keep every displaced inode and report changes observed on either side.
    recovery = previous if current is not None else None
    concurrent, warnings = False, []
    if recovery is not None:
        try:
            displaced, _ = read_document(recovery)
            concurrent = displaced != base
        except OSError as error:
            concurrent = True
            warnings.append(f"The retained version needs inspection: {error}")
    try:
        published, _ = read_document(path)
        if published != proposed:
            concurrent = True
            warnings.append("The save completed, but the published text differs from the submitted text.")
    except OSError as error:
        concurrent = True
        warnings.append(f"The save completed, but the published text could not be checked: {error}")
    if recovery is None:
        error = clean(directory, previous, created)
        if error:
            warnings.append(f"The temporary copy could not be removed: {error}")
    return {"ok": True, "recovery": recovery, "concurrent": concurrent, "warning": " ".join(warnings) or None}


if __name__ == "__main__":
    print(json.dumps(save(**json.load(sys.stdin))))
