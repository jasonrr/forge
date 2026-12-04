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

GITHUB = re.compile(r"\b(?:gh[pousr]_\w+|github_pat_\w+)")  # any length: gitleaks wants the exact one
# A private key block cut before its end (gitleaks wants the end marker): the marker, then only lines of a key. Those
# are headers, empty lines, long lines of key data and one short last line. A line may start as in a diff, a listing,
# `grep` or `git blame`. Strings joined in code end a line with a quote and `+` or `,`.
MARK = r"""(?:(?:[>+#"'|*-]|//)[ \t]*+)"""
PLACE = (r"""(?:\d{1,9}[:\t→-]|[\w./~-]{0,200}(?<=\.\w{3}):|[\w./~-]{0,200}?[:-]\d{1,9}[:-]"""
         r"""|\^?[0-9a-f]{7,40}(?:[ \t]++[^\s(]{1,200})?[ \t]++\([^()\n]{0,200}\))""")
NEW_LINE = (r"""[ \t]*+(?:\\r)?(?:(?:\\n)?["'][ \t]*+[+,][ \t]*+(?:\\r)?\n|\n|\\n)"""
            rf"""[ \t]*+{MARK}{{0,3}}(?:{PLACE}[ \t]*+{MARK}{{0,2}})?""")
HEADER = r"(?:[A-Za-z][\w-]*+:(?![^ \t\n\\])[^\n\\]*)?"
DATA = r"[A-Za-z0-9+/=]{40,}(?![\w+/=.-])"
# Key data may also follow spaces, on one line. A word there that starts as a path does is a command's argument.
CUT_KEY = (r"(?i:-----BEGIN[ A-Z0-9_-]{0,100}PRIVATE KEY(?: BLOCK)?-----)"
           rf"(?>{NEW_LINE}{HEADER})*?(?:(?:{NEW_LINE}|[ \t]++(?!(?:/[A-Za-z]+){{2}})){DATA})+"
           rf"""(?:{NEW_LINE}[A-Za-z0-9+/=]{{4,39}}(?=[ \t]*(?:["'\n]|\\[nr]|$)))?""")
OWN = (
    GITHUB,
    # scheme://user:password@host. Digits and then `?` or `#` are a port, so the host ends there
    re.compile(r"""://[^\s/?#:@"'`]*:(?!\d+[?#])([^\s/"'`]+)@"""),
    re.compile(CUT_KEY),
)
# What most gitleaks rules want after a secret. A code scan meets a quote or a space there. A sentence or a command on
# a card puts anything there, so each such rule is read twice, and `found` joins what the two readings hide. In one, any
# character that cannot be part of a word ends a secret. In the other, `+` and `/` do not end it: a base64 key has them.
END = r"""(?:[\x60'"\s;]|\\[nr]|$)"""
CARD_ENDS = (r"(?!\w)", r"(?![\w+/])")
# An approval card must show each command it asks about. So each `[redacted]` hides one word, and a hidden part stops
# where a shell could start a command: at an operator or an expansion. A `|` before 32 letters and digits is in a key.
RUNS = re.compile(r"[;&()<`]|>(?![-+]?[ \t]*\n)|\|(?![-+]?[ \t]*\n|\w{32})|\$[({]|\$IFS")
# In a private key block only the key data is hidden (`key_data`). All else in the block is shown, so a command between
# two marker lines is too. A word of small letters, or of digits, is not key data: `reboot`, a line number.
KEY_WORD = re.compile(r"(?<![\w+/=])(?=[a-z/]*[A-Z0-9+=])(?!\+?\d+(?![\w+/=]))([A-Za-z0-9+/=]{4,})")
MIXED = re.compile(r"[a-z][A-Z]|[A-Za-z]\d|\d[A-Za-z]")  # key data has many of these, a file path few
WORDS = re.compile(r"\S+")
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


def key_data(text, start, end):
    """The (start, end) of each word of key data in a private key block: each long one, and the one or two short ones
    that end the key. A short one ends its line, and has the same text around it as a long one: a quote, a comment sign,
    a file name."""
    block = re.sub(r"\\[nr]", " \n", text[start:end])  # a new line inside a string, at the same length
    around, left = None, 0
    last = block.rfind("-----END")  # none in a cut block
    for line in block[:last if last >= 0 else None].split("\n"):
        parts, before = KEY_WORD.split(line), ""  # other text, word, other text, word, ..., other text
        for n in range(1, len(parts), 2):
            start += len(parts[n - 1])
            before += re.sub(r"[^A-Za-z;&|$`(]", "", parts[n - 1])  # no digits: a line number changes
            here, word = (before, re.sub("[^A-Za-z&|]", "", parts[n + 1])), parts[n]
            if len(word) >= 40 and len(MIXED.findall(word)) > 3:
                around, left = here, 3
            ends = n + 2 == len(parts) or parts[n + 2][0] == "="  # or a PGP checksum follows
            if left == 3 or left and ends and here == around:
                left -= 1
                yield start, start + len(word)
            else:
                before += "0"  # a word that stays, such as a commit id
            start += len(word)
        start += len(parts[-1]) + 1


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
        if text[start:start + 10].upper() == "-----BEGIN":
            yield from key_data(text, start, end)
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
    out, end = [], 0
    for start, stop in sorted(spans):  # every rule reads the whole text, so two can find one secret
        if start >= end:
            out += [text[end:start], "[redacted]"]
        end = max(end, stop)
    return "".join(out) + text[end:]


def display(text, prose=False):
    """`secrets`, then each hidden character as a visible escape. `prose` is Hermes's argument (core.display): this
    function treats both kinds of text alike."""
    text = secrets(text)
    return "".join(c.encode("unicode_escape").decode() if hidden(c) and not emoji(text, n) else c
                   for n, c in enumerate(text))


def emoji(text, n):
    """True when character n only gives the symbol before it its emoji look, as in a warning sign."""
    return text[n] == "\ufe0f" and (text[n - 1:n] >= "\u2000" or text[n + 1:n + 2] == "\u20e3")
