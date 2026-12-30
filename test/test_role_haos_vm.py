"""Tests for roles/haos_vm, run on this machine with a stand-in qm.

The image is a small local file, so nothing uses the network.
"""
import glob
import hashlib
import json
import lzma
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "test", "ansible.cfg")
IMAGE = b"not really a disk image\n"
VM_ID = 4321
STORAGE = "example-store"
HEADER = "      VMID NAME                 STATUS     MEM(MB)\n"
# Other guests, whose IDs contain VM_ID or are part of it.
OTHERS = "".join(
    "%10s %-20s running 2048\n" % (number, "other-%s" % number)
    for number in (432, 14321, 43210)
)
PLAY = """---
- name: Test the role
  hosts: localhost
  gather_facts: false
  roles:
    - role: haos_vm
"""
URL_PLAY = """---
- name: Show the default image URL
  hosts: localhost
  gather_facts: false
  vars_files:
    - "{{ defaults }}"
  tasks:
    - name: Show the URL
      ansible.builtin.debug:
        var: haos_vm_image_url
"""
# Logs each call. "create" also keeps a copy of the imported disk.
QM = """#!{python}
import json, os, sys
folder = {folder!r}
command = sys.argv[1]
with open(os.path.join(folder, "calls"), "a") as handle:
    handle.write(json.dumps(sys.argv[1:]) + "\\n")
if os.path.exists(os.path.join(folder, "fail-" + command)):
    sys.exit("stand-in failure")
if command == "list":
    with open(os.path.join(folder, "vms")) as handle:
        sys.stdout.write(handle.read())
if command == "create":
    disk = sys.argv[sys.argv.index("--scsi0") + 1]
    source = disk.split("import-from=")[1].split(",")[0]
    with open(source, "rb") as handle:
        data = handle.read()
    with open(os.path.join(folder, "imported"), "wb") as handle:
        handle.write(data)
    name = sys.argv[sys.argv.index("--name") + 1]
    with open(os.path.join(folder, "vms"), "a") as handle:
        handle.write("%10s %-20s stopped 2048\\n" % (sys.argv[2], name))
"""


def work_folders():
    return set(glob.glob("/var/tmp/haos_vm.*"))


class HaosVmTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.play = self.write("play.yml", PLAY)
        os.mkdir(os.path.join(self.folder, "bin"))
        qm = self.write(
            "bin/qm", QM.format(python=sys.executable, folder=self.folder)
        )
        os.chmod(qm, 0o755)
        self.write("vms", HEADER + OTHERS)
        packed = lzma.compress(IMAGE)
        self.image = os.path.join(self.folder, "image.qcow2.xz")
        with open(self.image, "wb") as handle:
            handle.write(packed)
        self.variables = {
            "haos_vm_id": VM_ID,
            "haos_vm_storage": STORAGE,
            "haos_vm_image_url": "file://" + self.image,
            "haos_vm_image_sha256": hashlib.sha256(packed).hexdigest(),
        }
        self.env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("ANSIBLE_")
        }
        home = os.path.join(self.folder, "ansible")
        self.env.update(
            PATH=os.path.join(self.folder, "bin") + os.pathsep
            + os.environ["PATH"],
            ANSIBLE_CONFIG=CONFIG,
            ANSIBLE_ROLES_PATH=os.path.join(ROOT, "roles"),
            ANSIBLE_HOME=home,
            ANSIBLE_LOCAL_TEMP=os.path.join(home, "local"),
            ANSIBLE_REMOTE_TEMP=os.path.join(home, "remote"),
            ANSIBLE_NOCOLOR="1",
        )
        self.before = work_folders()

    def write(self, name, text):
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def run_role(self, *options):
        """Run the role. Return (exit code, changes, output)."""
        result = subprocess.run(
            ["ansible-playbook", self.play, "--extra-vars",
             json.dumps(self.variables)] + list(options),
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
        )
        changed = re.search(r"changed=(\d+)", result.stdout)
        self.assertIsNotNone(changed, result.stdout)
        return result.returncode, int(changed.group(1)), result.stdout

    def calls(self):
        path = os.path.join(self.folder, "calls")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle]

    def commands(self):
        return [call[0] for call in self.calls()]

    def fails(self, commands):
        """Run, expect a failure after exactly these qm commands."""
        code, _, output = self.run_role()
        self.assertNotEqual(code, 0, output)
        self.assertEqual(self.commands(), commands, output)
        self.assertEqual(work_folders(), self.before)
        return output

    def existing(self, name):
        line = "%10s %-20s stopped 2048\n" % (VM_ID, name)
        self.write("vms", HEADER + OTHERS + line)
        # Any download would now fail.
        os.remove(self.image)

    def test_fresh_host_creates_and_starts(self):
        code, _, output = self.run_role()
        self.assertEqual(code, 0, output)
        self.assertEqual(self.commands(), ["list", "create", "start"])
        create, start = self.calls()[1:]
        source = re.search("import-from=([^,]+)", " ".join(create)).group(1)
        self.assertEqual(
            create,
            [
                "create", str(VM_ID),
                "--name", "homeassistant",
                "--ostype", "l26",
                "--machine", "q35",
                "--bios", "ovmf",
                "--efidisk0",
                STORAGE + ":1,efitype=4m,pre-enrolled-keys=0",
                "--cpu", "host",
                "--cores", "2",
                "--memory", "2048",
                "--balloon", "0",
                "--scsihw", "virtio-scsi-pci",
                "--scsi0",
                STORAGE + ":0,import-from=" + source + ",discard=on,ssd=1",
                "--boot", "order=scsi0",
                "--net0", "virtio,bridge=vmbr0",
                "--agent", "enabled=1",
                "--onboot", "1",
            ],
        )
        self.assertEqual(start, ["start", str(VM_ID)])
        with open(os.path.join(self.folder, "imported"), "rb") as handle:
            self.assertEqual(handle.read(), IMAGE)
        self.assertTrue(source.startswith("/var/tmp/haos_vm."), source)
        self.assertFalse(os.path.exists(os.path.dirname(source)))

    def test_second_run_changes_nothing(self):
        self.run_role()
        os.remove(self.image)
        os.remove(os.path.join(self.folder, "calls"))
        code, changed, output = self.run_role()
        self.assertEqual((code, changed), (0, 0), output)
        self.assertEqual(self.commands(), ["list"])

    def test_stopped_vm_is_not_started(self):
        self.existing("homeassistant")
        code, changed, output = self.run_role()
        self.assertEqual((code, changed), (0, 0), output)
        self.assertEqual(self.commands(), ["list"])

    def test_id_with_another_name_fails(self):
        self.existing("something-else")
        self.assertIn("another name", self.fails(["list"]))

    def test_failed_list_fails(self):
        self.write("fail-list", "")
        self.fails(["list"])

    def test_wrong_checksum_fails_before_create(self):
        self.variables["haos_vm_image_sha256"] = "0" * 64
        self.assertIn("checksum", self.fails(["list"]))

    def test_failed_create_does_not_start(self):
        self.write("fail-create", "")
        self.fails(["list", "create"])

    def test_failed_start_says_vm_is_stopped(self):
        self.write("fail-start", "")
        output = self.fails(["list", "create", "start"])
        self.assertIn("exists but is stopped", output)

    def test_check_mode_on_fresh_host(self):
        code, changed, output = self.run_role("--check")
        self.assertEqual((code, changed), (0, 1), output)
        self.assertIn("would be created", output)
        self.assertEqual(self.commands(), ["list"])
        self.assertEqual(work_folders(), self.before)

    def test_default_url_follows_the_version(self):
        self.write("play.yml", URL_PLAY)
        self.variables = {
            "defaults": os.path.join(ROOT, "roles/haos_vm/defaults/main.yml")
        }
        code, _, output = self.run_role()
        self.assertEqual(code, 0, output)
        self.assertIn(
            '"https://github.com/home-assistant/operating-system/releases/'
            'download/18.4/haos_ova-18.4.qcow2.xz"',
            output,
        )

    def test_required_variables(self):
        for name in ("haos_vm_id", "haos_vm_storage"):
            with self.subTest(name=name):
                value = self.variables.pop(name)
                output = self.fails([])
                self.assertIn("missing required arguments: " + name, output)
                self.variables[name] = value


if __name__ == "__main__":
    unittest.main()
