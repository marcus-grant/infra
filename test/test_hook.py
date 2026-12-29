"""Tests for scripts/hook, run in a temporary repository."""
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class HookTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = os.path.join(folder.name, "repo")
        os.mkdir(self.repo)
        # Drop inherited GIT_* values so git cannot reach the real repository.
        self.env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("GIT_")
        }
        self.env.update(
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CEILING_DIRECTORIES=folder.name,
            GIT_EDITOR="true",
        )
        self.git("init", "--quiet")
        self.git("symbolic-ref", "HEAD", "refs/heads/main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.com")
        self.git("commit", "--quiet", "--allow-empty", "-m", "Start")
        scripts = os.path.join(self.repo, "scripts")
        os.mkdir(scripts)
        for name in ("check_message.py", "check_leaks.py"):
            shutil.copy(os.path.join(ROOT, "scripts", name), scripts)
        shutil.copytree(
            os.path.join(ROOT, "scripts", "hook"), os.path.join(scripts, "hook")
        )
        self.git("config", "--local", "core.hooksPath", "scripts/hook")

    def run_git(self, *args, cwd=None):
        return subprocess.run(
            ("git",) + args,
            cwd=cwd or self.repo,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
        )

    def git(self, *args):
        result = self.run_git(*args)
        self.assertEqual(result.returncode, 0, result.stdout)
        return result.stdout.strip()

    def commit(self, message, cwd=None):
        return self.run_git("commit", "--allow-empty", "-m", message, cwd=cwd)

    def test_main_refused(self):
        before = self.git("rev-parse", "HEAD")
        result = self.commit("Ft: Add thing")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("main", result.stdout)
        self.assertEqual(self.git("rev-parse", "HEAD"), before)

    def test_main_refused_when_a_tag_is_also_named_main(self):
        self.git("tag", "main")
        self.assertNotEqual(self.commit("Ft: Add thing").returncode, 0)

    def test_other_branches_allowed(self):
        for branch in ("topic", "ft/main", "main-2"):
            with self.subTest(branch=branch):
                self.git("checkout", "--quiet", "-b", branch)
                result = self.commit("Ft(thor): Add thing")
                self.assertEqual(result.returncode, 0, result.stdout)

    def test_detached_head_allowed(self):
        self.git("checkout", "--quiet", "--detach")
        result = self.commit("Ft: Add thing")
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_staged_address_refused(self):
        self.git("checkout", "--quiet", "-b", "topic")
        address = ".".join(["10", "20", "30", "40"])
        path = os.path.join(self.repo, "a.txt")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(address + "\n")
        self.git("add", "a.txt")
        before = self.git("rev-parse", "HEAD")
        result = self.commit("Ft: Add thing")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("a.txt:1: IPv4 address", result.stdout)
        self.assertNotIn(address, result.stdout)
        self.assertEqual(self.git("rev-parse", "HEAD"), before)

    def test_bad_message_refused(self):
        self.git("checkout", "--quiet", "-b", "topic")
        before = self.git("rev-parse", "HEAD")
        result = self.commit("bad title")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("bad title", result.stdout)
        self.assertIn("title must be", result.stdout)
        self.assertEqual(self.git("rev-parse", "HEAD"), before)

    def test_message_checked_from_a_subfolder(self):
        self.git("checkout", "--quiet", "-b", "topic")
        folder = os.path.join(self.repo, "sub")
        os.mkdir(folder)
        self.assertIn("title must be", self.commit("bad", folder).stdout)
        result = self.commit("Ft: Add thing", folder)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_merge_message_allowed(self):
        self.git("checkout", "--quiet", "-b", "topic")
        self.git("commit", "--allow-empty", "-m", "Ft: Add thing")
        self.git("checkout", "--quiet", "-b", "other", "main")
        self.git("merge", "--no-ff", "--no-edit", "topic")
        self.assertEqual(
            self.git("log", "-1", "--format=%s"),
            "Merge branch 'topic' into other",
        )


if __name__ == "__main__":
    unittest.main()
