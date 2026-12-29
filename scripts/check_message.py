#!/usr/bin/env python3
"""Check a commit message file. Usage: check_message.py FILE

Title: "Prefix: Text" or "Prefix(scope): Text", 50 characters at most.
Body: optional, after a blank line, "-" bullets indented by an even
number of spaces, 72 characters at most.
"""
import re
import sys

PREFIXES = ("Pln", "Ft", "Fix", "Ref", "Doc", "Chr", "Tst")
TITLE_MAX = 50
BODY_MAX = 72

TITLE = re.compile(
    r"(?:%s)(?:\([a-z0-9][a-z0-9_-]*\))?: [A-Z0-9].*" % "|".join(PREFIXES)
)
BULLET = re.compile(r"(?:  )*- \S.*")
# Titles that git itself writes for merges.
MERGE = re.compile(
    r"Merge (?:(?:remote-tracking )?branch(?:es)?|tags?|commits?) '"
    r"|Merge \S*:\S+$"
)
EMOJI = re.compile(
    "[\u200d\u20e3\ufe0f\u231a\u231b\u23cf\u23e9-\u23fa"
    "\u2600-\u27bf\u2b00-\u2bff\U0001f000-\U0001faff]"
)
LINK = re.compile(
    r"[a-z][a-z0-9+.-]*://|\bwww\.|\bmailto:|\[[^\]]*\]\([^)]*\)",
    re.IGNORECASE,
)
CO_AUTHOR = re.compile(r"[\s*-]*co-authored-by\s*:", re.IGNORECASE)


def message_lines(text):
    """Return (number, line) pairs without git comments or outer blanks."""
    lines = []
    for number, line in enumerate(text.split("\n"), start=1):
        # The scissors line also starts with "#", so test it first.
        if line.startswith("# ------------------------ >8"):
            break
        if not line.startswith("#"):
            lines.append((number, line.rstrip()))
    while lines and not lines[0][1]:
        del lines[0]
    while lines and not lines[-1][1]:
        del lines[-1]
    return lines


def check(text):
    """Return a list of (number, line, rule) for every broken rule."""
    lines = message_lines(text)
    if not lines:
        return [(1, "", "message must not be empty")]
    if MERGE.match(lines[0][1]):
        return []

    errors = []
    for index, (number, line) in enumerate(lines):
        rules = []
        if index == 0:
            if not TITLE.fullmatch(line):
                rules.append(
                    'title must be "Prefix: Text" or "Prefix(scope): Text", '
                    "Text starting with a capital or digit, Prefix one of "
                    + " ".join(PREFIXES)
                )
            if len(line) > TITLE_MAX:
                rules.append("title must be at most %d characters" % TITLE_MAX)
        elif line:
            if index == 1:
                rules.append("a blank line must separate title and body")
            if not BULLET.fullmatch(line):
                rules.append(
                    'body line must be a "-" bullet after an even number '
                    "of spaces"
                )
            if len(line) > BODY_MAX:
                rules.append(
                    "body line must be at most %d characters" % BODY_MAX
                )
        if EMOJI.search(line):
            rules.append("no emoji")
        if LINK.search(line):
            rules.append("no links")
        if CO_AUTHOR.match(line):
            rules.append("no co-authored-by lines")
        errors.extend((number, line, rule) for rule in rules)
    return errors


def main(argv):
    if len(argv) != 2:
        print("usage: check_message.py FILE", file=sys.stderr)
        return 2
    with open(argv[1], encoding="utf-8", errors="replace") as handle:
        errors = check(handle.read())
    # Escape what the terminal cannot show, such as under LANG=C.
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(errors="backslashreplace")
    for number, line, rule in errors:
        print("commit message line %d: %s" % (number, line), file=sys.stderr)
        print("  rule: %s" % rule, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
