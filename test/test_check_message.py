"""Tests for scripts/check_message.py."""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "check_message.py")


def check(message):
    """Run the checker on a message and return the finished process."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "COMMIT_EDITMSG")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(message)
        return subprocess.run(
            [sys.executable, SCRIPT, path],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
        )


class CheckerCase(unittest.TestCase):
    def accept(self, message):
        result = check(message)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(result.stdout, "")

    def reject(self, message, line, rule):
        """Expect a failure that prints the bad line and the broken rule."""
        result = check(message)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn(line, result.stdout)
        self.assertIn(rule, result.stdout)


class TitleTest(CheckerCase):
    def test_every_prefix(self):
        for prefix in "Pln Ft Fix Ref Doc Chr Tst".split():
            with self.subTest(prefix=prefix):
                self.accept(prefix + ": Add thing\n")
                self.accept(prefix + "(thor): Add thing\n")

    def test_scopes(self):
        for scope in ("thor", "nerd_fonts", "ssh-config", "v2", "9p"):
            with self.subTest(scope=scope):
                self.accept("Ft(" + scope + "): Add thing\n")

    def test_digit_after_prefix(self):
        self.accept("Fix: 2 broken paths\n")

    def test_bad_format(self):
        for title in (
            "Add thing",
            "Foo: Add thing",
            "ft: Add thing",
            "FT: Add thing",
            "Ft:Add thing",
            "Ft:  Add thing",
            "Ft : Add thing",
            "Ft: add thing",
            "Ft: ",
            " Ft: Add thing",
            "Ft(): Add thing",
            "Ft(Thor): Add thing",
            "Ft (thor): Add thing",
            "Ft( thor): Add thing",
            "Ft(thor ): Add thing",
            "Ft(_thor): Add thing",
            "Ft(-thor): Add thing",
            "Ft(a b): Add thing",
            "Ft(a,b): Add thing",
            "Ft(a.b): Add thing",
            "Ft(thor) Add thing",
            "Ft(thor):Add thing",
            "Ft(thor)(uv): Add thing",
            "(thor): Add thing",
        ):
            with self.subTest(title=title):
                self.reject(title + "\n", title.rstrip(), "title must be")

    def test_length_limit_includes_scope(self):
        for start in ("Ft: A", "Ft(nerd_fonts): A"):
            with self.subTest(start=start):
                title = start + "a" * (50 - len(start))
                self.accept(title + "\n")
                self.reject(title + "a\n", title + "a", "at most 50")

    def test_empty(self):
        for message in ("", "\n\n", "# only a comment\n"):
            with self.subTest(message=message):
                self.reject(message, "line 1", "empty")


class BodyTest(CheckerCase):
    def test_bullets(self):
        self.accept("Ft: Add thing\n\n- One\n  - Two\n    - Three\n\n- Four\n")

    def test_missing_blank_line(self):
        self.reject("Ft: Add thing\n- One\n", "- One", "blank line")

    def test_bad_bullets(self):
        for line in (
            "Plain text",
            "* Star",
            "-No space",
            "-",
            " - One space",
            "   - Three spaces",
            "\t- Tab",
            "  wrapped text",
        ):
            with self.subTest(line=line):
                self.reject("Ft: Add thing\n\n" + line + "\n", line, "bullet")

    def test_length_limit(self):
        line = "- " + "a" * 70
        self.accept("Ft: Add thing\n\n" + line + "\n")
        self.reject("Ft: Add thing\n\n" + line + "a\n", line + "a", "at most 72")

    def test_reports_every_problem_with_line_numbers(self):
        result = check("# note\nBad title\n\n- Fine\nBad body\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("line 2", result.stdout)
        self.assertIn("line 5", result.stdout)


class BannedContentTest(CheckerCase):
    def test_emoji(self):
        for char in (
            "\U0001F600",
            "\U0001F680",
            "\U0001F916",
            "\U0001F1F8\U0001F1EA",
            "\u2705",
            "\u2728",
            "\u2B50",
            "\u231A",
            "\u2764\uFE0F",
        ):
            with self.subTest(char=ascii(char)):
                self.reject("Ft: Add " + char + "\n", "Ft: Add", "emoji")
                self.reject("Ft: Add\n\n- A " + char + "\n", "- A", "emoji")

    def test_other_non_ascii_text(self):
        self.accept("Ft: Add \u00e5\u00e4\u00f6 and \u65e5\u672c\n")

    def test_links(self):
        for link in (
            "http://example.com",
            "HTTPS://example.com",
            "ssh://example.com/x",
            "www.example.com",
            "[text](page.md)",
        ):
            with self.subTest(link=link):
                self.reject("Ft: See " + link + "\n", link, "link")
                self.reject("Ft: Add\n\n- See " + link + "\n", link, "link")

    def test_co_author(self):
        for line in (
            "Co-authored-by: A Person <a@example.com>",
            "co-authored-by: A Person",
            "- Co-Authored-By: A Person",
        ):
            with self.subTest(line=line):
                self.reject("Ft: Add\n\n" + line + "\n", line, "co-authored-by")


class GitTextTest(CheckerCase):
    def test_comments_ignored(self):
        self.accept(
            "# top\nFt: Add thing\n# https://example.com\n\n- One\n"
            "# " + "long " * 30 + "\n"
        )

    def test_text_after_scissors_ignored(self):
        self.accept(
            "Ft: Add thing\n\n"
            "# ------------------------ >8 ------------------------\n"
            "diff --git a/x b/x\n+https://example.com\n"
        )

    def test_git_merge_messages(self):
        for title in (
            "Merge branch 'topic'",
            "Merge branch 'topic' into a-very-long-branch-name-that-goes-on",
            "Merge branches 'one' and 'two'",
            "Merge branch 'main' of https://example.com/repo",
            "Merge remote-tracking branch 'origin/main'",
            "Merge tag 'v1.0'",
            "Merge commit 'abc1234'",
            "Merge https://example.com/repo",
        ):
            with self.subTest(title=title):
                self.accept(title + "\n\n# Conflicts:\n#\tfile\n")

    def test_other_merge_titles(self):
        for title in ("Merge stuff", "Merge branch topic", "Merged branch 'x'"):
            with self.subTest(title=title):
                self.reject(title + "\n", title, "title must be")


if __name__ == "__main__":
    unittest.main()
