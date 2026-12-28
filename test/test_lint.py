"""Tests for the lint configs, using the real linters on a temporary role."""
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIGS = (".yamllint.yml", os.path.join(".config", "ansible-lint.yml"))

CLEAN_ROLE = {
    "defaults/main.yml": """---
demo_users: []
demo_password: ""
""",
    "meta/argument_specs.yml": """---
argument_specs:
  main:
    short_description: Demo role
    options:
      demo_users:
        type: list
        elements: str
        default: []
        description: Users to update
      demo_password:
        type: str
        default: ""
        description: Password hash for the users
        no_log: true
""",
    "tasks/main.yml": """---
- name: Include the extra tasks
  ansible.builtin.include_tasks: extra.yml
""",
    "tasks/extra.yml": """---
- name: extra | Set passwords
  ansible.builtin.user:
    name: "{{ demo_user }}"
    password: "{{ demo_password }}"
  loop: "{{ demo_users }}"
  loop_control:
    loop_var: demo_user
  no_log: true

- name: extra | Create a file
  ansible.builtin.file:
    path: /tmp/demo
    state: touch
    mode: "0644"
  become: false
""",
}


class LintTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = os.path.join(folder.name, "repo")
        os.makedirs(os.path.join(self.repo, ".config"))
        for name in CONFIGS:
            shutil.copy(
                os.path.join(ROOT, name), os.path.join(self.repo, name)
            )
        for name, text in CLEAN_ROLE.items():
            self.write(name, text)
        self.env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("GIT_", "ANSIBLE_"))
        }
        self.env.update(
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CEILING_DIRECTORIES=folder.name,
            ANSIBLE_CONFIG=os.path.join(ROOT, "test", "ansible.cfg"),
            ANSIBLE_HOME=os.path.join(folder.name, "ansible"),
        )
        subprocess.run(
            ["git", "init", "--quiet", self.repo], env=self.env, check=True
        )

    def write(self, name, text):
        path = os.path.join(self.repo, "roles", "demo", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def change(self, name, old, new):
        self.assertIn(old, CLEAN_ROLE[name])
        self.write(name, CLEAN_ROLE[name].replace(old, new))

    def run_linter(self, *command):
        return subprocess.run(
            command,
            cwd=self.repo,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
        )

    def ansible_lint(self):
        return self.run_linter(
            "ansible-lint", "--offline", "--strict", "roles/demo"
        )

    def yamllint(self):
        return self.run_linter("yamllint", "--strict", "roles", *CONFIGS)

    def fails(self, result, rule):
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(rule, result.stdout)

    def test_clean_role_and_configs_pass(self):
        for result in (self.ansible_lint(), self.yamllint()):
            self.assertEqual(result.returncode, 0, result.stdout)
        # Printed when .yamllint.yml lacks what ansible-lint requires.
        self.assertNotIn("Fix mode", self.ansible_lint().stdout)

    def test_variable_without_role_name(self):
        self.change("defaults/main.yml", "---\n", "---\nport_number: 1\n")
        self.fails(self.ansible_lint(), "var-naming[no-role-prefix]")

    def test_password_loop_without_no_log(self):
        self.change("tasks/extra.yml", "  no_log: true\n", "")
        self.fails(self.ansible_lint(), "no-log-password")

    def test_unquoted_file_mode(self):
        self.change("tasks/extra.yml", '"0644"', "0644")
        self.fails(self.ansible_lint(), "octal-values")
        self.fails(self.yamllint(), "octal-values")

    def test_yes_as_boolean(self):
        self.change("tasks/extra.yml", "become: false", "become: yes")
        self.fails(self.ansible_lint(), "yaml[truthy]")
        self.fails(self.yamllint(), "truthy")

    def test_role_without_argument_specs(self):
        os.remove(
            os.path.join(self.repo, "roles/demo/meta/argument_specs.yml")
        )
        self.fails(self.ansible_lint(), "role-argument-spec")

    def test_included_task_without_prefix(self):
        self.change("tasks/extra.yml", "extra | Create", "Create")
        self.fails(self.ansible_lint(), "name[prefix]")


if __name__ == "__main__":
    unittest.main()
