"""Tests for plays/repo.yml, run on a temporary repository.

Only the "hooks" tag is ever run. The "tools" task needs sudo.
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "test", "ansible.cfg")


class RepoPlayTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = os.path.join(folder.name, "repo")
        self.other = os.path.join(folder.name, "other")
        home = os.path.join(folder.name, "ansible")
        os.makedirs(os.path.join(self.repo, "plays"))
        os.mkdir(self.other)
        self.play = os.path.join(self.repo, "plays", "repo.yml")
        shutil.copy(os.path.join(ROOT, "plays", "repo.yml"), self.play)
        # Drop inherited values so nothing can reach the real repository.
        self.env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("GIT_", "ANSIBLE_"))
        }
        self.env.update(
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CEILING_DIRECTORIES=folder.name,
            ANSIBLE_CONFIG=CONFIG,
            ANSIBLE_HOME=home,
            ANSIBLE_LOCAL_TEMP=os.path.join(home, "local"),
            ANSIBLE_REMOTE_TEMP=os.path.join(home, "remote"),
            ANSIBLE_NOCOLOR="1",
        )
        self.run_command("git", "init", "--quiet", self.repo)

    def run_command(self, *args, cwd=None):
        result = subprocess.run(
            args,
            cwd=cwd or self.repo,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        return result.stdout

    def run_hooks(self, *options, play=None, cwd=None):
        """Run the hooks task and return the number of changes."""
        output = self.run_command(
            "ansible-playbook",
            play or self.play,
            "--tags",
            "hooks",
            *options,
            cwd=cwd,
        )
        return int(re.search(r"changed=(\d+)", output).group(1))

    def config(self):
        path = os.path.join(self.repo, ".git", "config")
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def hooks_path(self):
        return self.run_command(
            "git", "config", "--local", "--default", "", "core.hooksPath"
        ).strip()

    def test_sets_hooks_path(self):
        self.assertEqual(self.run_hooks(), 1)
        self.assertEqual(self.hooks_path(), "scripts/hook")

    def test_replaces_another_hooks_path(self):
        self.run_command("git", "config", "core.hooksPath", "elsewhere")
        self.assertEqual(self.run_hooks(), 1)
        self.assertEqual(self.hooks_path(), "scripts/hook")

    def test_second_run_reports_no_changes(self):
        self.run_hooks()
        before = self.config()
        self.assertEqual(self.run_hooks(), 0)
        self.assertEqual(self.config(), before)

    def test_check_mode_changes_nothing(self):
        before = self.config()
        self.run_hooks("--check")
        self.assertEqual(self.config(), before)

    def test_works_from_another_folder(self):
        for play in (self.play, os.path.relpath(self.play, self.other)):
            with self.subTest(play=play):
                self.run_command("git", "config", "core.hooksPath", "old")
                self.assertEqual(self.run_hooks(play=play, cwd=self.other), 1)
                self.assertEqual(self.hooks_path(), "scripts/hook")

    def test_installs_every_tool(self):
        with open(self.play, encoding="utf-8") as handle:
            text = handle.read()
        for package in ("gitleaks", "yamllint", "ansible-lint"):
            self.assertIn("\n          - %s\n" % package, text)

    def test_hooks_tag_leaves_out_tools(self):
        for tag, wanted, unwanted in (
            ("hooks", "Set the hooks path", "Install the check tools"),
            ("tools", "Install the check tools", "Set the hooks path"),
        ):
            with self.subTest(tag=tag):
                listing = self.run_command(
                    "ansible-playbook",
                    self.play,
                    "--list-tasks",
                    "--tags",
                    tag,
                )
                self.assertIn(wanted, listing)
                self.assertNotIn(unwanted, listing)


if __name__ == "__main__":
    unittest.main()
