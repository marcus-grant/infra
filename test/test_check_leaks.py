"""Tests for scripts/check_leaks.py, run in temporary repositories.

Fake secrets and refused addresses are built at run time, so that this
file passes the check itself.
"""
import os
import shutil
import string
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "check_leaks.py")


def ip4(*parts):
    return ".".join(str(part) for part in parts)


def ip6(*groups):
    return ":".join(groups)


def mac(*octets, sep=":"):
    return sep.join(octets)


def fake_token():
    letters = string.ascii_letters + string.digits
    return "ghp_" + "".join(letters[(i * 7 + 3) % 62] for i in range(36))


ADDRESS = ip4(10, 20, 30, 40)


class LeakCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.repo = os.path.join(folder.name, "repo")
        # Drop inherited values so nothing can reach the real repository.
        self.env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("GIT_", "GITLEAKS_"))
        }
        self.env.update(
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CEILING_DIRECTORIES=folder.name,
        )
        self.git("init", "--quiet", self.repo, cwd=folder.name)
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.com")
        self.git("commit", "--quiet", "--allow-empty", "-m", "Start")

    def git(self, *args, cwd=None):
        result = subprocess.run(
            ("git",) + args,
            cwd=cwd or self.repo,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        return result.stdout

    def write(self, name, text):
        path = os.path.join(self.repo, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)

    def stage(self, name, text):
        self.write(name, text)
        self.git("add", "--", name)

    def commit_unchecked(self, name, text):
        self.stage(name, text)
        self.git("commit", "--quiet", "-m", "Add")

    def check(self, cwd=None, env=None, args=()):
        return subprocess.run(
            [sys.executable, SCRIPT, *args],
            cwd=cwd or self.repo,
            env=env or self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
        )

    def accept(self):
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)

    def reject(self, where, rule, value):
        result = self.check()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn(where, result.stdout)
        self.assertIn(rule, result.stdout)
        self.assertNotIn(value, result.stdout)


class AddressTest(LeakCase):
    def refused(self, value, rule):
        self.stage("a.txt", "first\nhost: " + value + " end\n")
        self.reject("a.txt:2:", rule, value)

    def test_ipv4(self):
        for value in (
            ADDRESS,
            ip4(192, 168, 1, 1),
            ip4(8, 8, 8, 8),
            ip4(192, 0, 3, 1),
            ADDRESS + "/24",
            ADDRESS + ":8080",
            ADDRESS + ".",
        ):
            with self.subTest(value=value):
                self.refused(value, "IPv4 address")

    def test_ipv6(self):
        for value in (
            ip6("fe80", "", "1"),
            ip6("fd00", "1", "2", "3", "4", "5", "6", "7"),
            ip6("2001", "db9", "", "1"),
            ip6("", "", "ffff", ADDRESS),
            ip6("fe80", "", "1") + "%eth0",
            "[" + ip6("fd00", "", "2") + "]:443",
        ):
            with self.subTest(value=value):
                self.refused(value, "IPv6 address")

    def test_mac(self):
        octets = ("de", "ad", "be", "ef", "12", "34")
        for value in (
            mac(*octets),
            mac(*octets, sep="-"),
            mac(*octets).upper(),
            mac("dead", "beef", "1234", sep="."),
            mac("00", "00", "5e", "00", "54", "01"),
            "mac:" + mac(*octets),
        ):
            with self.subTest(value=value):
                self.refused(value, "MAC address")

    def test_allowed_values(self):
        lines = [
            "127.0.0.1",
            "127.1.2.3",
            "0.0.0.0",
            "::",
            "::1",
            "255.255.255.0",
            "255.255.255.255",
            "255.255.240.0",
            ip6("ffff", "ffff", "", ""),
            "192.0.2.7",
            "198.51.100.200",
            "203.0.113.1/24",
            "2001:db8::42",
            "2001:DB8:1:2:3:4:5:6",
            "::ffff:192.0.2.1",
            "00:00:5e:00:53:00",
            "00-00-5E-00-53-FF",
        ]
        self.stage("a.txt", "\n".join(lines) + "\n")
        self.accept()

    def test_text_that_is_not_an_address(self):
        lines = [
            "time 12:34:56",
            "std::cout and Foo::Bar",
            "version 1.2.3",
            "oid 1.3.6.1.4.1",
            "too big 300.1.1.1",
            "fingerprint " + mac(*["ab"] * 16),
            "image: name:latest",
        ]
        self.stage("a.txt", "\n".join(lines) + "\n")
        self.accept()

    def test_python_slices_are_not_addresses(self):
        lines = [
            "parts[1::2]",
            "parts[::2] + parts[1::]",
            "items()[1::-1]",
            "rows[0][-2::2]",
        ]
        self.stage("a.py", "\n".join(lines) + "\n")
        self.accept()

    def test_bracketed_addresses_are_refused(self):
        for line, value in (
            ("http://[" + ip6("fd00", "", "1") + "]:8080/x", "fd00"),
            ("url = [" + ip6("1", "", "2") + "]", ip6("1", "", "2")),
            ("http://[" + ip6("1", "", "2") + "]/", ip6("1", "", "2")),
            ("host[" + ip6("fe80", "", "1") + "]", "fe80"),
        ):
            with self.subTest(line=line):
                self.stage("a.txt", line + "\n")
                self.reject("a.txt:1:", "IPv6 address", value)

    def test_marker_needs_a_reason(self):
        self.stage("a.txt", ADDRESS + "  # leak-ok: public resolver\n")
        self.accept()
        for marker in ("leak-ok:", "leak-ok:   ", "leak-ok", "leak-ok: -->"):
            with self.subTest(marker=marker):
                self.stage("a.txt", ADDRESS + "  # " + marker + "\n")
                self.reject("a.txt:1:", "IPv4 address", ADDRESS)

    def test_old_lines_do_not_block(self):
        self.commit_unchecked("a.txt", ADDRESS + "\nkeep\n")
        self.stage("a.txt", ADDRESS + "\nkeep\nnew\n")
        self.accept()
        self.stage("a.txt", "keep\n")
        self.accept()

    def test_old_last_line_without_newline_does_not_block(self):
        old = "token = " + fake_token() + " " + ADDRESS
        self.commit_unchecked("a.txt", old)
        self.stage("a.txt", old + "\nnew\n")
        self.accept()

    def test_changed_last_line_is_still_checked(self):
        self.commit_unchecked("a.txt", "host")
        self.stage("a.txt", "host " + ADDRESS + "\n")
        self.reject("a.txt:1:", "IPv4 address", ADDRESS)

    def test_renamed_file_does_not_block(self):
        self.commit_unchecked("a.txt", ADDRESS + "\none\ntwo\nthree\n")
        self.git("mv", "a.txt", "b.txt")
        self.accept()

    def test_unstaged_text_is_not_checked(self):
        self.stage("a.txt", "clean\n")
        self.write("a.txt", "clean\n" + ADDRESS + "\n")
        self.accept()

    def test_line_numbers_across_hunks_and_files(self):
        old = "".join("line %d\n" % n for n in range(1, 10))
        self.commit_unchecked("dir/a b.txt", old)
        new = old.replace("line 2\n", "line 2\n" + ADDRESS + "\n")
        new = new.replace("line 8\n", "line 8\n" + ADDRESS + "\n")
        self.stage("dir/a b.txt", new)
        self.stage("z.txt", "++ header lookalike\n" + ADDRESS + "\n")
        result = self.check()
        for where in ("dir/a b.txt:3:", "dir/a b.txt:10:", "z.txt:2:"):
            self.assertIn(where, result.stdout)

    def test_file_marked_as_not_text(self):
        self.stage(".gitattributes", "*.dat -diff\n")
        self.stage("a.dat", ADDRESS + "\n")
        self.reject("a.dat:1:", "IPv4 address", ADDRESS)

    def test_address_in_file_name_is_not_printed(self):
        self.stage(ADDRESS + ".txt", ADDRESS + "\n")
        self.reject(".txt:1:", "IPv4 address", ADDRESS)

    def test_run_from_a_subfolder(self):
        self.stage("sub/a.txt", ADDRESS + "\n")
        result = self.check(cwd=os.path.join(self.repo, "sub"))
        self.assertIn("sub/a.txt:1:", result.stdout)


class GitleaksTest(LeakCase):
    def test_secret_refused_and_not_printed(self):
        token = fake_token()
        self.stage("a.txt", "first\ntoken = " + token + "\n")
        self.reject("a.txt:2:", "gitleaks github-pat", token)
        self.assertNotIn(token[4:], self.check().stdout)

    def test_marker_does_not_switch_off_gitleaks(self):
        token = fake_token()
        self.stage("a.txt", "token = " + token + " # leak-ok: test\n")
        self.reject("a.txt:1:", "gitleaks github-pat", token)

    def test_old_secret_does_not_block(self):
        text = "token = " + fake_token() + "\nkeep\n"
        self.commit_unchecked("a.txt", text)
        self.stage("a.txt", text + "new\n")
        self.accept()
        self.git("mv", "a.txt", "b.txt")
        self.accept()
        self.stage("b.txt", "keep\n")
        self.accept()

    def tool_folder(self, gitleaks=None):
        """Make a PATH folder with git and, if given, a fake gitleaks."""
        folder = os.path.join(self.folder, "bin")
        shutil.rmtree(folder, ignore_errors=True)
        os.mkdir(folder)
        os.symlink(shutil.which("git"), os.path.join(folder, "git"))
        if gitleaks is not None:
            path = os.path.join(folder, "gitleaks")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("#!/bin/sh\n" + gitleaks + "\n")
            os.chmod(path, 0o755)
        return dict(self.env, PATH=folder)

    def test_missing_or_failing_gitleaks_refuses(self):
        self.stage("a.txt", "clean\n")
        for body in (
            None,
            "exit 1",
            "exit 126",
            "exit 10",
            "echo 'ERR failed to scan' >&2; exit 0",
        ):
            with self.subTest(body=body):
                result = self.check(env=self.tool_folder(body))
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("gitleaks", result.stdout)
                self.assertIn("plays/repo.yml", result.stdout)

    def test_addresses_still_checked_without_gitleaks(self):
        self.stage("a.txt", ADDRESS + "\n")
        result = self.check(env=self.tool_folder())
        self.assertIn("a.txt:1: IPv4 address", result.stdout)


class FullScanTest(LeakCase):
    def scan(self, env=None, cwd=None):
        return self.check(args=["--all"], env=env, cwd=cwd)

    def found(self, *expected):
        result = self.scan()
        self.assertEqual(result.returncode, 1, result.stdout)
        for text in expected:
            self.assertIn(text, result.stdout)
        return result.stdout

    def clean(self):
        result = self.scan()
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_whole_committed_file(self):
        self.commit_unchecked("dir/a.txt", "first\n" + ADDRESS + "\n")
        self.accept()  # without --all only staged changes count
        output = self.found("leak check: dir/a.txt:2: IPv4 address")
        self.assertNotIn(ADDRESS, output)

    def test_committed_secret(self):
        token = fake_token()
        self.commit_unchecked("dir/a.txt", "first\nt = " + token + "\n")
        output = self.found("leak check: dir/a.txt:2: gitleaks github-pat")
        self.assertNotIn(token[4:], output)
        self.assertNotIn(tempfile.gettempdir(), output)

    def test_new_files_but_not_ignored_ones(self):
        token = fake_token()
        self.write(".gitignore", "skip.txt\n")
        self.write("skip.txt", ADDRESS + "\nt = " + token + "\n")
        self.clean()
        self.write("new/b.txt", ADDRESS + "\nt = " + token + "\n")
        output = self.found("new/b.txt:1: IPv4", "new/b.txt:2: gitleaks")
        self.assertNotIn("skip.txt", output)

    def test_marker(self):
        self.commit_unchecked("a.txt", ADDRESS + " # leak-ok: example\n")
        self.clean()
        self.write("a.txt", "t = " + fake_token() + " # leak-ok: example\n")
        self.found("a.txt:1: gitleaks")

    def test_symlinks_are_not_followed(self):
        outside = os.path.join(self.folder, "outside.txt")
        with open(outside, "w", encoding="utf-8") as handle:
            handle.write(ADDRESS + "\n")
        os.symlink(outside, os.path.join(self.repo, "link"))
        self.clean()

    def test_run_from_a_subfolder(self):
        self.write("sub/a.txt", ADDRESS + "\n")
        result = self.scan(cwd=os.path.join(self.repo, "sub"))
        self.assertIn("sub/a.txt:1:", result.stdout)

    def test_unknown_argument(self):
        result = self.check(args=["--al"])
        self.assertEqual(result.returncode, 2, result.stdout)

    def test_scans_a_private_copy_and_deletes_it(self):
        self.write("sub/a.txt", "clean\n")
        temporary = os.path.join(self.folder, "temporary")
        log = os.path.join(self.folder, "log")
        record = (
            '{ echo "$*"; pwd; /bin/ls -ld .; /bin/ls sub; } > "%s"\n' % log
        )
        for ending, code in (
            ("exit 0", 0),
            ("exit 1", 1),
            ("kill -TERM $PPID; exit 0", 143),
        ):
            with self.subTest(ending=ending):
                os.makedirs(temporary, exist_ok=True)
                env = self.tool_folder(record + ending)
                env["TMPDIR"] = temporary
                result = self.scan(env=env)
                self.assertEqual(result.returncode, code, result.stdout)
                with open(log, encoding="utf-8") as handle:
                    command, place, mode, name = handle.read().splitlines()
                self.assertTrue(command.startswith("detect --no-git "))
                self.assertIn(os.path.realpath(temporary), place)
                self.assertTrue(mode.startswith("drwx------"), mode)
                self.assertEqual(name, "a.txt")
                self.assertEqual(os.listdir(temporary), [])

    def test_missing_gitleaks(self):
        self.write("a.txt", ADDRESS + "\n")
        result = self.scan(env=self.tool_folder())
        self.assertEqual(result.returncode, 1)
        self.assertIn("gitleaks not found", result.stdout)
        self.assertIn("a.txt:1: IPv4 address", result.stdout)

    def tool_folder(self, gitleaks=None):
        return GitleaksTest.tool_folder(self, gitleaks)


class OwnFilesTest(LeakCase):
    def test_hook_scripts_and_tests_pass_the_check(self):
        for folder in ("scripts", "test", "plays"):
            shutil.copytree(
                os.path.join(ROOT, folder),
                os.path.join(self.repo, folder),
                ignore=shutil.ignore_patterns("__pycache__"),
            )
        self.git("add", ".")
        self.accept()
        result = self.check(args=["--all"])
        self.assertEqual(result.returncode, 0, result.stdout)


if __name__ == "__main__":
    unittest.main()
