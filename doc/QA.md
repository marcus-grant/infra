# Review

The rules are in [CONTRIBUTE.md](CONTRIBUTE.md).
This file describes how changes are reviewed against them.

## Purpose

The checks prove the mechanical part.
Review looks for what they cannot: a misread plan, something missing,
a false claim or a hidden trap.

## Before review

A branch is reviewed as a whole, after all its commits.
scripts/check passes.
The developer reports:

- what changed, in one sentence per commit
- the output of git log --oneline main..HEAD
- the output of git status --short
- the output of git diff --stat main
- the output of scripts/check
- anything uncertain

## When review happens

- Diffs with variables, templates or real settings are read before the
  push, because the repository is public.
  So is any file that names a host, domain, user or storage path, since
  the leak check does not catch those.
- Scripts, tests and documents may be read after the push.

## Leaks

Check these on every change:

- New variables: is each default safe to publish?
- New leak-ok markers: is the reason true?

Stop and explain anything that weakens the leak check:

- a gitleaks:allow comment
- a .gitleaksignore file or a gitleaks config
- a commit made with --no-verify
- a change to the hooks or to scripts/check_leaks.py

Findings are reported as the
[security rules](CONTRIBUTE.md#security) say.

## The review

Go from the cheapest step to the most costly, and skip what cannot apply.

1. Does the change match the plan, and nothing more?
2. Are the files and the size what the plan suggests?
   Ask before reading a change that is much larger.
3. Does each commit message follow the
   [commit rules](CONTRIBUTE.md#commits-and-branches)?
4. Are the report's claims true in the repository?
5. Would each test fail if the code were wrong?
6. Look for traps:
   - an undefined or empty variable
   - a when condition that is always true or always false
   - changed_when or failed_when hiding a problem
   - check mode skipping a task that others depend on
   - a missing handler
   - a template that breaks on a missing value
7. Legacy list: no new lines, and code whose line was removed passes.

## Before a play runs on a real host

[Roles of people](CONTRIBUTE.md#roles-of-people) says who runs it.

1. Say what will be created, changed, restarted or deleted.
2. Run check mode with --diff for that host only.
   Read the output before pasting it anywhere.
   A diff can show private values.
3. Before deleting or replacing anything, get the maintainer's yes to
   that exact list, and have a known way back.
4. Run the play, then run it again.
   The second run must change nothing.
5. Confirm the result by using the service, not by reading the play.

## For the reviewer

- Check a suspicion against the code before raising it.
- State a correction once.
- Ask for exact fixes, not a restart.
- If the same mistake returns, add a check for it.

## Approval

The branch is approved once, as a whole, before it is merged.
The reviewer reads all of it and reruns the checks.
