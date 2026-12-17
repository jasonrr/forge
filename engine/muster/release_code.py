"""The release code web Home asks for before a Release: a scrypt line in <muster home>/release-code."""

import hashlib
import hmac
import os
import sys

from . import config

PARAMS = {"n": 16384, "r": 8, "p": 1, "dklen": 32}


def path():
    return config.home() / "release-code"


def _hash(code, salt):
    return hashlib.scrypt(code.encode(), salt=salt, **PARAMS)


def set_code(code):
    """Write the code's line through a temporary file, so a reader never sees half a line."""
    salt = os.urandom(16)
    line = f"scrypt${PARAMS['n']}${PARAMS['r']}${PARAMS['p']}${salt.hex()}${_hash(code, salt).hex()}\n"
    final = path()
    final.parent.mkdir(parents=True, exist_ok=True)
    tmp = final.with_name("release-code.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as out:
        out.write(line)
    os.chmod(tmp, 0o600)
    os.replace(tmp, final)


def matches(code):
    """True or False; None when there is no file or its line is broken."""
    try:
        scheme, n, r, p, salt, want = path().read_text().strip().split("$")
        if (scheme, int(n), int(r), int(p)) != ("scrypt", PARAMS["n"], PARAMS["r"], PARAMS["p"]):
            return None
        salt, want = bytes.fromhex(salt), bytes.fromhex(want)
        if len(salt) != 16 or len(want) != PARAMS["dklen"]:
            return None
    except (OSError, ValueError):
        return None
    return hmac.compare_digest(_hash(code, salt), want)


def check(args):
    """0 the code on stdin matches, 1 it does not, 2 no code is set or stdin is a terminal, 3 the check failed, 4 the stored code cannot be read."""
    try:
        if not os.path.lexists(path()):
            print("muster release-code check: no release code is set; run muster configure", file=sys.stderr)
            return 2
        if sys.stdin.isatty():
            print("muster release-code check: give the code on stdin", file=sys.stderr)
            return 2
        raw = sys.stdin.buffer.readline() if hasattr(sys.stdin, "buffer") else sys.stdin.readline().encode()  # a test's StringIO has no buffer
        code = raw.decode("utf-8").rstrip("\r\n")
        matched = matches(code)
        if matched is None:
            print("muster release-code check: stored code cannot be read; run muster configure", file=sys.stderr)
            return 4
        return 0 if matched else 1
    except Exception:  # noqa: BLE001 — a crash must never read as a wrong code
        print("muster release-code check: could not check the code", file=sys.stderr)
        return 3
