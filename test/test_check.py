"""Tests for scripts/check, run on temporary repositories.

The linters are replaced by fakes that record how they were called.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "check")
CHECKS = ["list", "yaml", "ansible", "syntax", "tests", "leaks"]
TOOLS = ("yamllint", "ansible-lint", "ansible-playbook", "gitleaks")
LEAKS = os.path.join(ROOT, "scripts", "check_leaks.py")
PASSING_TEST = """import unittest


class PassTest(unittest.TestCase):
    def test_pass(self):
        pass
"""


class CheckCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = os.path.join(folder.name, "repo")
        self.bin = os.path.join(folder.name, "bin")
        self.log = os.path.join(folder.name, "log")
        os.mkdir(self.bin)
        os.symlink(shutil.which("git"), os.path.join(self.bin, "git"))
        for tool in TOOLS:
            self.fake(tool)
        self.env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("GIT_", "ANSIBLE_"))
        }
        self.env.update(
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CEILING_DIRECTORIES=folder.name,
            PATH=self.bin,
        )
        self.git("init", "--quiet", self.repo, cwd=folder.name)
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.com")
        os.makedirs(os.path.join(self.repo, "scripts"))
        shutil.copy(SCRIPT, os.path.join(self.repo, "scripts", "check"))
        shutil.copy(LEAKS, os.path.join(self.repo, "scripts"))
        self.add("test/__init__.py", "")
        self.add("test/test_pass.py", PASSING_TEST)
        self.legacy()

    def fake(self, tool, code=0):
        path = os.path.join(self.bin, tool)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(
                "#!/bin/sh\n"
                'echo "%s|$ANSIBLE_CONFIG|$*" >> "%s"\n'
                "echo '%s output'\n"
                "exit %d\n" % (tool, self.log, tool, code)
            )
        os.chmod(path, 0o755)

    def git(self, *args, cwd=None):
        subprocess.run(
            ("git",) + args,
            cwd=cwd or self.repo,
            env=self.env,
            check=True,
            stdout=subprocess.PIPE,
        )

    def add(self, name, text="---\n"):
        path = os.path.join(self.repo, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        self.git("add", "--", name)

    def legacy(self, *lines):
        self.add("scripts/legacy.txt", "".join(line + "\n" for line in lines))

    def publish(self):
        """Make the current commit the one on origin/main."""
        self.git("commit", "--quiet", "-m", "State")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def check(self, cwd=None):
        """Run the check. Return (exit code, {name: line}, details)."""
        if os.path.exists(self.log):
            os.remove(self.log)
        result = subprocess.run(
            [sys.executable, os.path.join(self.repo, "scripts", "check")],
            cwd=cwd or self.repo,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
        )
        lines = result.stdout.splitlines()
        names = [line.split()[1].rstrip(":") for line in lines]
        self.assertEqual(names, CHECKS, result.stdout + result.stderr)
        return result.returncode, dict(zip(names, lines)), result.stderr

    def calls(self, tool):
        if not os.path.exists(self.log):
            return []
        with open(self.log, encoding="utf-8") as handle:
            rows = [line.rstrip("\n").split("|", 2) for line in handle]
        return [(row[1], row[2].split()) for row in rows if row[0] == tool]

    def passes(self, name):
        _, lines, details = self.check()
        self.assertTrue(lines[name].startswith("ok"), lines[name] + details)

    def fails(self, name, *words):
        code, lines, details = self.check()
        self.assertEqual(code, 1)
        self.assertTrue(lines[name].startswith("FAIL"), lines[name])
        for word in words:
            self.assertIn(word, lines[name] + "\n" + details)


class RunTest(CheckCase):
    def test_is_executable(self):
        self.assertTrue(os.access(SCRIPT, os.X_OK))

    def test_all_pass(self):
        code, lines, details = self.check()
        self.assertEqual(code, 0, details)
        for line in lines.values():
            self.assertTrue(line.startswith("ok"), line)

    def test_runs_everything_after_a_failure(self):
        self.add("site.yml")
        self.legacy("bad line")
        for tool in TOOLS:
            self.fake(tool, 2)
        code, lines, _ = self.check()
        self.assertEqual(code, 1)
        for name in ("list", "yaml", "ansible", "syntax"):
            self.assertTrue(lines[name].startswith("FAIL"), lines[name])
        self.assertTrue(lines["tests"].startswith("ok"), lines["tests"])

    def test_untracked_bad_role_fails(self):
        path = os.path.join(self.repo, "roles", "bad", "tasks", "main.yml")
        os.makedirs(os.path.dirname(path))
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("---\n")
        self.fake("ansible-lint", 2)
        self.fails("ansible", "ansible-lint")
        self.assertIn("roles/bad", self.calls("ansible-lint")[0][1])
        self.fails("tests", "test/test_role_bad.py")

    def test_ignored_files_are_skipped(self):
        self.add(".gitignore", "scratch/\n")
        self.add("kept.yml")
        path = os.path.join(self.repo, "scratch", "a.yml")
        os.makedirs(os.path.dirname(path))
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("---\n")
        self.passes("yaml")
        self.assertNotIn("scratch/a.yml", self.calls("yamllint")[0][1])

    def test_leaks_ignore_the_list(self):
        address = ".".join(["10", "20", "30", "40"])
        self.add("old.txt", address + "\n")
        self.legacy("keep old.txt")
        self.fails("leaks", "old.txt:1: IPv4 address")

    def test_missing_tool_is_named(self):
        names = ("yaml", "ansible", "syntax", "leaks")
        for tool, name in zip(TOOLS, names):
            with self.subTest(tool=tool):
                os.remove(os.path.join(self.bin, tool))
                self.fails(name, tool + " not found")
                self.fake(tool)

    def test_works_from_another_folder(self):
        code, _, details = self.check(cwd=self.bin)
        self.assertEqual(code, 0, details)


class ListTest(CheckCase):
    def test_valid_list(self):
        self.add("a.yml")
        self.add("roles/x/tasks/main.yml")
        self.add("b c.yml")
        self.legacy(
            "# comment", "", "keep a.yml", "? roles/x/", "prune b c.yml"
        )
        self.passes("list")

    def test_bad_entries(self):
        self.add("a.yml")
        for lines, word in (
            (("drop a.yml",), "verdict"),
            (("a.yml",), "verdict"),
            (("keep a.yml", "? a.yml"), "duplicate"),
            (("? gone.yml",), "does not exist"),
            (("? ../repo/a.yml",), "not a path inside"),
        ):
            with self.subTest(lines=lines):
                self.legacy(*lines)
                self.fails("list", word)

    def test_no_new_paths_once_published(self):
        self.add("a.yml")
        self.add("b.yml")
        self.legacy("? a.yml")
        self.publish()
        self.legacy("keep a.yml")
        self.passes("list")
        self.legacy()
        self.passes("list")
        self.legacy("? a.yml", "? b.yml")
        self.fails("list", "b.yml", "origin/main")

    def test_origin_without_a_list(self):
        os.remove(os.path.join(self.repo, "scripts", "legacy.txt"))
        self.git("rm", "--quiet", "--cached", "scripts/legacy.txt")
        self.publish()
        self.add("a.yml")
        self.legacy("? a.yml")
        self.passes("list")

    def test_missing_list_fails(self):
        os.remove(os.path.join(self.repo, "scripts", "legacy.txt"))
        self.fails("list", "legacy.txt")


class CoverTest(CheckCase):
    def setUp(self):
        super().setUp()
        for name in (
            "new.yml",
            "old.yml",
            "requirements.yml",
            ".hidden.yml",
            "plays/new.yaml",
            "vars/a.yml",
            "host_vars/h.yml",
            "roles/new/tasks/main.yml",
            "roles/old/tasks/main.yml",
            "collections/c/roles/deep/tasks/main.yml",
        ):
            self.add(name)
        self.add("notes.txt", "text\n")
        self.legacy("? old.yml", "? roles/old", "? host_vars", "? collections")

    def targets(self, tool):
        calls = self.calls(tool)
        self.assertEqual(len(calls), 1)
        config, args = calls[0]
        return config, args

    def test_linters_are_strict(self):
        for name, tool in (("yaml", "yamllint"), ("ansible", "ansible-lint")):
            with self.subTest(tool=tool):
                self.passes(name)
                self.assertIn("--strict", self.targets(tool)[1])

    def test_yaml_files(self):
        self.passes("yaml")
        _, args = self.targets("yamllint")
        self.assertEqual(
            sorted(arg for arg in args if not arg.startswith("-")),
            [
                ".hidden.yml",
                "new.yml",
                "plays/new.yaml",
                "requirements.yml",
                "roles/new/tasks/main.yml",
                "vars/a.yml",
            ],
        )

    def test_lint_playbooks_and_roles(self):
        self.passes("ansible")
        config, args = self.targets("ansible-lint")
        self.assertIn("--offline", args)
        self.assertEqual(
            sorted(arg for arg in args if not arg.startswith("-")),
            ["new.yml", "plays/new.yaml", "roles/new"],
        )
        self.assertTrue(config.endswith("test/ansible.cfg"), config)

    def test_syntax_of_playbooks(self):
        self.passes("syntax")
        config, args = self.targets("ansible-playbook")
        self.assertIn("--syntax-check", args)
        self.assertEqual(
            sorted(arg for arg in args if not arg.startswith("-")),
            ["new.yml", "plays/new.yaml"],
        )
        self.assertTrue(config.endswith("test/ansible.cfg"), config)

    def test_nothing_left_runs_no_linter(self):
        self.legacy(
            "? new.yml",
            "? old.yml",
            "? requirements.yml",
            "? .hidden.yml",
            "? plays",
            "? vars",
            "? host_vars",
            "? roles",
            "? collections",
        )
        for name in ("yaml", "ansible", "syntax"):
            self.passes(name)
        for tool in TOOLS:
            if tool != "gitleaks":  # the leak scan has nothing to skip
                self.assertEqual(self.calls(tool), [])


class UnitTestsTest(CheckCase):
    def test_role_needs_a_test(self):
        self.add("roles/web/tasks/main.yml")
        self.add("collections/c/roles/db/tasks/main.yml")
        self.fails("tests", "test/test_role_web.py", "test/test_role_c_db.py")
        self.add("test/test_role_web.py", PASSING_TEST)
        self.add("test/test_role_c_db.py", PASSING_TEST)
        self.passes("tests")

    def test_roles_with_the_same_name_need_their_own_tests(self):
        self.add("roles/git/tasks/main.yml")
        self.add("collections/dev/roles/git/tasks/main.yml")
        self.add("test/test_role_git.py", PASSING_TEST)
        self.fails("tests", "test/test_role_dev_git.py")
        os.remove(os.path.join(self.repo, "test", "test_role_git.py"))
        self.git("rm", "--quiet", "--cached", "test/test_role_git.py")
        self.add("test/test_role_dev_git.py", PASSING_TEST)
        self.fails("tests", "test/test_role_git.py")
        self.add("test/test_role_git.py", PASSING_TEST)
        self.passes("tests")

    def test_covered_role_needs_no_test(self):
        self.add("roles/web/tasks/main.yml")
        self.legacy("adapt roles/web")
        self.passes("tests")

    def test_failing_unit_test(self):
        self.add(
            "test/test_bad.py",
            PASSING_TEST.replace("pass\n", "self.fail('broken')\n", 2),
        )
        self.fails("tests", "broken")


if __name__ == "__main__":
    unittest.main()
