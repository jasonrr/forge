"""redact: secrets and hidden characters in text a person will read. Standard library only, and nothing from muster,
so any module may import it. The secret shapes are gitleaks's rule file, unchanged (gitleaks.toml beside this file;
THIRD_PARTY_NOTICES.md says how to replace it), and the shapes it lacks."""

import functools
import math
import re
import tomllib
import unicodedata
from collections import Counter
from pathlib import Path

# Any length: gitleaks wants the exact one. After a word break, or right after an escape a repr writes (`\n`, `\x0b`),
# whose last letter touches the token, so \b alone does not see it start.
GITHUB = re.compile(r"(?:\b|(?<=\\[nrt])|(?<=\\x[0-9a-fA-F]{2})|(?<=\\u[0-9a-fA-F]{4})|(?<=\\U[0-9a-fA-F]{8}))"
                    r"(?:gh[pousr]_\w+|github_pat_\w+)")
# An escape repr or json.dumps writes. `secrets` reads the text once more with each one blanked (same length, so a span
# found there is a span of the text): every gitleaks rule that starts at a word break then sees its secret start.
ESCAPE = re.compile(r"\\(?:[nrt]|x[0-9a-fA-F]{2}|u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8})")
# The login tokens gitleaks lacks. An Anthropic login's access and refresh token (sk-ant-oat01-…, sk-ant-ort01-…), at
# any length and wherever it starts: a pi or omp role runs on the access token and can print it
# (docs/muster/reference.md). An OpenAI (ChatGPT, Codex) login's refresh token: `rt.` and 40 or more token characters
# (measured 2026-12-18, pi 1.10: 196); its access token is a JWT, which gitleaks hides.
LOGINS = re.compile(r"sk-ant-o[ar]t\d\d-[\w-]+|\brt\.[\w.-]{40,}")
OWN = (
    GITHUB,
    LOGINS,
    # scheme://user:password@host. Digits and then `?` or `#` are a port, so the host ends there
    re.compile(r"""://[^\s/?#:@"'`]*:(?!\d+[?#])([^\s/"'`]+)@"""),
)
# What most gitleaks rules want after a secret. A code scan meets a quote or a space there. A sentence or a command on
# a card puts anything there, so each such rule is read twice, and `found` joins what the two readings hide. In one, any
# character that cannot be part of a word ends a secret. In the other, `+` and `/` do not end it: a base64 key has them.
END = r"""(?:[\x60'"\s;]|\\[nr]|$)"""
CARD_ENDS = (r"(?!\w)", r"(?![\w+/])")
# An approval card must show each command it asks about. So each `[redacted]` hides one word, and a hidden part stops
# where a shell could start a command: at an operator or an expansion. A `|` before 32 letters and digits is in a key.
# A private key block is the exception: `found` hides all of it when only key text stands between its markers.
RUNS = re.compile(r"[;&()<`]|>(?![-+]?[ \t]*\n)|\|(?![-+]?[ \t]*\n|\w{32})|\$[({]|\$IFS")
WORDS = re.compile(r"\S+")
BLOCK = re.compile(r"-----BEGIN[ A-Z0-9_-]*?-----(.*)-----END[ A-Z0-9_-]*-----", re.I | re.S)
# One line of key text: base64, its checksum, nothing, or a header. A header holds no shell operator.
KEY_LINE = re.compile(r"=?[A-Za-z0-9+/]*={0,2}|[A-Za-z][\w-]*:(?: [^;&|`$<>]*)?")
TOKEN = re.compile(r"\\.|\[\^?\]?(?:\\.|\[:\w+:\]|[^\]\\])*\]|\(\?i\)|[()|]", re.S)
# Characters that show nothing and are in no class `hidden` reads: fillers, joiners and variation selectors.
BLANK = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2800\u3164\ufe00-\ufe0f\uffa0\U000e0000-\U000e0fff]")


def python(pattern):
    """A Go pattern as Python reads it. Go's `(?i)` holds to the end of its group, across each `|`; Python takes it only
    at the start, so it becomes `(?i:...)`. `[:alnum:]` and `\\z` have other spellings in Python."""
    depth = [0]  # per open group: how many `(?i:` are open in it

    def turn(match):
        part = match[0]
        if part == "(?i)":
            depth[-1] += 1
            return "(?i:"
        if part == "(":
            depth.append(0)
        elif part == ")":
            return ")" * (depth.pop() + 1)
        elif part == "|":
            return ")" * depth[-1] + "|" + "(?i:" * depth[-1]
        elif part == r"\z":
            return r"\Z"
        return part.replace("[:alnum:]", "a-zA-Z0-9")

    return TOKEN.sub(turn, pattern) + ")" * depth[0]


@functools.cache
def rules():
    """(pattern, keywords, secretGroup, entropy) of each reading of each gitleaks rule that has a regex: one rule names
    files only."""
    found = tomllib.loads(Path(__file__).with_name("gitleaks.toml").read_text(encoding="utf-8"))["rules"]
    return [(re.compile(python(regex), re.ASCII),  # ASCII: \w, \d and \b as in Go
             rule.get("keywords", ()), rule.get("secretGroup"), rule.get("entropy", 0))
            for rule in found if "regex" in rule
            for regex in dict.fromkeys(rule["regex"].replace(END, end) for end in CARD_ENDS)]


def entropy(text):
    """Shannon entropy, in bits for each character."""
    return -sum(n / len(text) * math.log2(n / len(text)) for n in Counter(text).values())


def hidden(character):
    """True for a character that shows nothing: control, zero-width, bidi, filler, or a line break other than `\\n`."""
    return character not in "\n\t" and (unicodedata.category(character) in ("Cc", "Cf", "Zl", "Zp")
                                        or bool(BLANK.match(character)))


def key_block(text):
    """True for a private key block with nothing but key text between its markers."""
    block = BLOCK.fullmatch(text)
    # a line ends with a line break, or with a written `\\n` or `\\r`
    return bool(block) and all(KEY_LINE.fullmatch(line.strip()) for line in re.split(r"\n|\\[nr]", block[1]))


def found(text):
    """The (start, end) of each secret in the text."""
    text = text.replace("\r", " ")  # many `\r` keep the curl rules busy for minutes
    lower = text.lower()
    matches = [match.span(pattern.groups) for pattern in OWN for match in pattern.finditer(text)]
    for pattern, keywords, group, least in rules():
        if keywords and not any(word in lower for word in keywords):
            continue
        for match in pattern.finditer(text):
            at = group or next((n for n, part in enumerate(match.groups(), 1) if part), 0)
            if match[at] and entropy(match[at]) >= least:
                matches.append(match.span(at))
    for start, end in matches:
        if text[start:start + 10].upper() == "-----BEGIN":  # a private key block, hidden whole or not at all: a
            if key_block(text[start:end]):  # header such as `(GNU/Linux)` would stop `RUNS` before the key data
                yield start, end
            continue
        stop = RUNS.search(text, start, end)
        yield from (word.span() for word in WORDS.finditer(text, start, stop.start() if stop else end))


def secrets(text):
    """The text with each secret replaced by `[redacted]`."""
    text = str(text or "")
    seen = [n for n, character in enumerate(text) if not hidden(character)]
    spans = list(found(text))
    if len(seen) < len(text):  # a hidden character inside a key must not save it: read the text without them too
        spans += [(seen[start], seen[end - 1] + 1) for start, end in found("".join(text[n] for n in seen))]
    if ESCAPE.search(text):  # an escape's last letter touches the secret after it (#250)
        spans += list(found(ESCAPE.sub(lambda m: " " * len(m[0]), text)))
    out, end = [], 0
    for start, stop in sorted(spans):  # every rule reads the whole text, so two can find one secret
        if start >= end:
            out += [text[end:start], "[redacted]"]
        end = max(end, stop)
    return "".join(out) + text[end:]


def display(text, prose=False):
    """`secrets`, then each hidden character as a visible escape. `prose` (text, not a command) changes
    nothing: both kinds are treated alike."""
    text = secrets(text)
    return "".join(c.encode("unicode_escape").decode() if hidden(c) and not emoji(text, n) else c
                   for n, c in enumerate(text))


def emoji(text, n):
    """True when character n only gives the symbol before it its emoji look, as in a warning sign."""
    return text[n] == "\ufe0f" and (text[n - 1:n] >= "\u2000" or text[n + 1:n + 2] == "\u20e3")
