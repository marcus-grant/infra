#!/usr/bin/env python3
"""Refuse staged secrets and network addresses. Usage: check_leaks.py

1. gitleaks scans the staged changes.
2. Added lines are searched for IPv4, IPv6 and MAC addresses. A line
   with "leak-ok: <reason>" is allowed. This does not affect gitleaks.

Values found are never printed.
"""
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HELP = "install gitleaks with plays/repo.yml (tag: tools)"
FOUND = 10  # gitleaks exit code for findings; errors use other codes

MARKER = re.compile(r"leak-ok:[ \t]*\w")
IPV4 = re.compile(
    r"(?<![0-9])(?<![0-9]\.)[0-9]{1,3}(?:\.[0-9]{1,3}){3}(?!\.?[0-9])"
)
# A run that may be IPv6, not joined to a word, as in "std::cout".
IPV6 = re.compile(r"(?<![0-9A-Za-z_])[0-9A-Fa-f:.]*:[0-9A-Fa-f:.]*(?!\w)")
MAC = re.compile(
    r"(?<![0-9a-z])(?<!\b[0-9a-f]{2}[:-])"
    r"(?:[0-9a-f]{2}([:-])(?:[0-9a-f]{2}\1){4}[0-9a-f]{2}"
    r"|[0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4})"
    r"(?![0-9a-z])(?![:.-][0-9a-f]{2})",
    re.IGNORECASE,
)

ALLOWED = tuple(
    ipaddress.ip_network(network)
    for network in (
        "127.0.0.0/8",
        "0.0.0.0/32",
        "192.0.2.0/24",
        "198.51.100.0/24",
        "203.0.113.0/24",
        "::/128",
        "::1/128",
        "2001:db8::/32",
    )
)
DOC_MAC = "00005e0053"


def is_netmask(address):
    """True for a run of one bits followed by a run of zero bits."""
    rest = int(address) ^ (2**address.max_prefixlen - 1)
    return int(address) != 0 and rest & (rest + 1) == 0


def is_refused(address):
    address = getattr(address, "ipv4_mapped", None) or address
    if is_netmask(address):
        return False
    return not any(address in network for network in ALLOWED)


def ipv4_spans(line):
    for match in IPV4.finditer(line):
        parts = [int(part) for part in match.group().split(".")]
        if max(parts) <= 255 and is_refused(ipaddress.IPv4Address(bytes(parts))):
            yield match.span()


def ipv6_spans(line):
    for match in IPV6.finditer(line):
        text = match.group().rstrip(".")
        # Drop a lone colon left over from "key:value" text.
        if text.startswith(":") and not text.startswith("::"):
            text = text[1:]
        if text.endswith(":") and not text.endswith("::"):
            text = text[:-1]
        try:
            address = ipaddress.IPv6Address(text)
        except ValueError:
            continue
        if is_refused(address):
            yield match.span()


def mac_spans(line):
    for match in MAC.finditer(line):
        digits = re.sub(r"[^0-9a-f]", "", match.group().lower())
        if not digits.startswith(DOC_MAC):
            yield match.span()


KINDS = (
    ("IPv4 address", ipv4_spans),
    ("IPv6 address", ipv6_spans),
    ("MAC address", mac_spans),
)


def mask(path):
    """Hide any address that is part of a file name."""
    for _, spans in KINDS:
        for start, end in reversed(list(spans(path))):
            path = path[:start] + "<hidden>" + path[end:]
    return path


def added_lines(diff):
    """Yield (path, number, line, is_new) for each "+" line of a -U0 diff.

    A last line without a newline shows as removed and added again when
    text is appended after it. Such a line is not new.
    """
    path, number, in_header = "", 0, True
    previous, unterminated = "", None
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            in_header = True
        elif line.startswith("@@ "):
            number = int(re.search(r"\+([0-9]+)", line).group(1))
            in_header, unterminated = False, None
        elif in_header:
            if line.startswith("+++ "):
                path = line[4:].rstrip("\t").strip('"')[2:]
        elif line.startswith("\\") and previous.startswith("-"):
            unterminated = previous[1:]
        elif line.startswith("+"):
            yield path, number, line[1:], line[1:] != unterminated
            number, unterminated = number + 1, None
        previous = line


def staged_diff():
    return subprocess.run(
        [
            "git",
            "-c",
            "core.quotePath=false",
            "diff",
            "--cached",
            "--unified=0",
            "--inter-hunk-context=0",
            "--find-renames",
            "--text",
            "--no-color",
            "--no-ext-diff",
            "--no-textconv",
            "--src-prefix=a/",
            "--dst-prefix=b/",
        ],
        stdout=subprocess.PIPE,
        check=True,
    ).stdout.decode("utf-8", errors="replace")


def check_addresses(lines):
    """Return a list of (path, number, rule) for refused addresses."""
    findings = []
    for path, number, line, is_new in lines:
        if not is_new or MARKER.search(line):
            continue
        for rule, spans in KINDS:
            if any(spans(line)):
                findings.append((path, number, rule))
    return findings


def gitleaks_environment():
    """Make the diff that gitleaks reads ignore personal git settings."""
    env = dict(os.environ)
    count = int(env.get("GIT_CONFIG_COUNT", "0"))
    for key, value in (
        ("diff.renames", "true"),
        ("diff.noprefix", "false"),
        ("diff.mnemonicprefix", "false"),
    ):
        env["GIT_CONFIG_KEY_%d" % count] = key
        env["GIT_CONFIG_VALUE_%d" % count] = value
        count += 1
    env["GIT_CONFIG_COUNT"] = str(count)
    return env


def check_secrets():
    """Return a list of (path, number, rule) from gitleaks.

    Raises RuntimeError if gitleaks is missing or did not scan.
    """
    program = shutil.which("gitleaks")
    if not program:
        raise RuntimeError("gitleaks not found")
    with tempfile.TemporaryDirectory() as folder:
        report = os.path.join(folder, "report.json")
        # "protect --staged" exists in 8.16 and in current versions.
        result = subprocess.run(
            [
                program,
                "protect",
                "--staged",
                "--redact",
                "--no-banner",
                "--exit-code",
                str(FOUND),
                "--report-format",
                "json",
                "--report-path",
                report,
            ],
            env=gitleaks_environment(),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        # Its output is not shown, in case it holds a value.
        output = result.stdout.decode("utf-8", errors="replace")
        output = re.sub(r"\x1b\[[0-9;]*m", "", output)
        failed = RuntimeError(
            "gitleaks failed to run (exit code %d)" % result.returncode
        )
        # Some errors are only logged, with a successful exit code.
        if result.returncode not in (0, FOUND) or re.search(
            r"\b(?:ERR|FTL)\b", output
        ):
            raise failed
        if result.returncode == 0:
            return []
        try:
            with open(report, encoding="utf-8") as handle:
                findings = [
                    (
                        item["File"],
                        item["StartLine"],
                        "gitleaks " + item["RuleID"],
                    )
                    for item in json.load(handle)
                ]
        except (OSError, ValueError, KeyError, TypeError):
            raise failed
    if not findings:
        raise failed
    return findings


def main():
    top = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        stdout=subprocess.PIPE,
        check=True,
        encoding="utf-8",
    ).stdout.rstrip("\n")
    os.chdir(top)

    lines = list(added_lines(staged_diff()))
    old = {(path, number) for path, number, _, is_new in lines if not is_new}
    findings = check_addresses(lines)
    problem = None
    try:
        findings += [
            item for item in check_secrets() if (item[0], item[1]) not in old
        ]
    except RuntimeError as error:
        problem = str(error)

    # Escape what the terminal cannot show, such as under LANG=C.
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(errors="backslashreplace")
    for path, number, rule in findings:
        print("leak check: %s:%s: %s" % (mask(path), number, rule),
              file=sys.stderr)
    if problem:
        print("leak check: %s; %s" % (problem, HELP), file=sys.stderr)
    return 1 if findings or problem else 0


if __name__ == "__main__":
    sys.exit(main())
