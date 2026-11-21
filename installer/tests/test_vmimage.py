"""vmimage.py: the pin of D77, the passes of the base and of each disk, the record (T05)."""

from __future__ import annotations

import shlex
import tempfile
import unittest
from pathlib import Path

from symbiont_install import defaults, vmimage


def commands(argv: list[str]) -> list[str]:
    return [argv[i + 1] for i, a in enumerate(argv) if a == "--run-command"]


class PinTest(unittest.TestCase):
    def test_the_pin_of_d77(self) -> None:
        pin = vmimage.CLOUD_IMAGE
        self.assertEqual(
            pin.url,
            "https://cloud-images.ubuntu.com/releases/noble/release-20261017/"
            "ubuntu-24.04-server-cloudimg-amd64.img",
        )
        self.assertEqual(pin.size, 621284352)
        self.assertEqual(
            pin.sha256, "04e8f2461a16a44e78a370284471f29616cdd9baf1893df25807b71f985b6c94"
        )
        self.assertEqual(
            vmimage.IMAGE_PACKAGES, ("docker.io", "docker-compose-v2", "pandoc", "python3-venv")
        )

    def test_paths(self) -> None:
        self.assertEqual(Path(vmimage.cloud_path()).parent, Path(defaults.VM_IMAGE_DIR))
        self.assertEqual(Path(vmimage.base_path()).name, defaults.VM_BASE_IMAGE)
        self.assertEqual(vmimage.part("/x/y.qcow2"), "/x/y.qcow2.part")
        self.assertEqual(Path(vmimage.login_key()).parent, Path(defaults.SECRETS_DIR))
        self.assertEqual(vmimage.DIR_MODE, 0o711)  # R6a


class PassesTest(unittest.TestCase):
    def test_the_copy_is_grown_in_place_before_any_package_step(self) -> None:
        # R1: no virt-resize; qemu-img convert and resize, then growpart and resize2fs.
        self.assertEqual(vmimage.copy_argv("c", "b")[:4], ["qemu-img", "convert", "-O", "qcow2"])
        self.assertEqual(
            vmimage.resize_argv("b"), ["qemu-img", "resize", "b", f"{defaults.VM_BASE_GB}G"]
        )
        p0 = vmimage.pass0("b")
        self.assertIn("--no-network", p0)
        self.assertNotIn("--network", p0)
        self.assertEqual(commands(p0), ["growpart /dev/sda 1", "resize2fs /dev/sda1"])
        self.assertFalse(any("apt" in c for c in commands(p0)))
        for argv in (vmimage.pass1("b"), vmimage.pass2("b"), vmimage.pass3("b", "s", "d")):
            self.assertTrue(any("apt-get" in c for c in commands(argv)))

    def test_network_only_in_passes_1_to_3(self) -> None:
        for argv in (vmimage.pass1("b"), vmimage.pass2("b"), vmimage.pass3("b", "s", "d")):
            self.assertIn("--network", argv)
            self.assertNotIn("--no-network", argv)
        disk = vmimage.disk_pass("d", "vault", "/run/x", "/k.pub")
        self.assertIn("--no-network", disk)
        self.assertNotIn("--network", disk)

    def test_every_package_step_follows_its_simulation(self) -> None:
        c1, c2, c3 = (
            commands(vmimage.pass1("b")),
            commands(vmimage.pass2("b")),
            commands(vmimage.pass3("b", "s", "d")),
        )
        self.assertEqual(c1[0], "apt-get update")
        self.assertTrue(c1[1].startswith("apt-get -s upgrade --with-new-pkgs > "))
        self.assertIn("apt-get -y", c2[0])
        self.assertIn("upgrade --with-new-pkgs", c2[0])
        self.assertTrue(
            c2[1].startswith("apt-get -s install docker.io docker-compose-v2 pandoc python3-venv")
        )
        self.assertIn("install docker.io docker-compose-v2 pandoc python3-venv", c3[0])
        for applied in (c2[0], c3[0]):
            self.assertIn("DEBIAN_FRONTEND=noninteractive", applied)
            self.assertIn("--force-confold", applied)
        for argv in (vmimage.pass1("b"), vmimage.pass2("b"), vmimage.pass3("b", "s", "d")):
            self.assertNotIn("--update", argv)  # virt-customize's own would dist-upgrade
            self.assertNotIn("--install", argv)

    def test_what_pass_3_leaves_in_the_base(self) -> None:
        argv = vmimage.pass3("b", "/run/s/90-symbiont", "/run/s/10-symbiont.conf")
        self.assertIn(f"useradd --create-home --shell /bin/bash {defaults.VM_USER}", commands(argv))
        self.assertIn("apt-get clean", commands(argv))
        self.assertIn(f"/run/s/90-symbiont:{vmimage.SUDOERS}", argv)
        self.assertIn(f"0440:{vmimage.SUDOERS}", argv)
        self.assertIn(f"visudo -c -f {vmimage.SUDOERS}", commands(argv))
        self.assertIn(f"/run/s/10-symbiont.conf:{vmimage.SSHD_DROPIN}", argv)
        deleted = [argv[i + 1] for i, a in enumerate(argv) if a == "--delete"]
        self.assertEqual(deleted, ["/etc/ssh/ssh_host_*", "/var/lib/systemd/random-seed"])
        self.assertTrue(
            any("dpkg-query" in c and vmimage.PACKAGE_RECORD in c for c in commands(argv))
        )
        # R5: the empty machine id is the last operation
        self.assertEqual(argv[-2:], ["--truncate", "/etc/machine-id"])

    def test_the_disk_pass(self) -> None:
        argv = vmimage.disk_pass("/i/d.qcow2.part", "vault", "/run/s", "/etc/k.pub")
        self.assertEqual(
            argv[:5], ["virt-customize", "-a", "/i/d.qcow2.part", "--no-network", "--hostname"]
        )
        self.assertEqual(argv[5], "vault")
        uploads = [argv[i + 1] for i, a in enumerate(argv) if a == "--upload"]
        self.assertEqual(
            uploads,
            [f"/run/s/{n}:{vmimage.SEED_DIR}/{n}" for n in vmimage.SEED_FILES]
            + [
                f"/run/s/ssh_host_ed25519_key:{vmimage.HOST_KEY}",
                f"/run/s/ssh_host_ed25519_key.pub:{vmimage.HOST_KEY}.pub",
            ],
        )
        self.assertIn(f"0600:{vmimage.HOST_KEY}", argv)
        self.assertIn(f"{defaults.VM_USER}:file:/etc/k.pub", argv)  # the public half only
        self.assertEqual(argv[-2:], ["--truncate", "/etc/machine-id"])  # R5

    def test_the_overlay_and_the_keys(self) -> None:
        argv = vmimage.overlay_argv("/i/base.qcow2", "/i/d.part")
        self.assertEqual(argv[:7], ["qemu-img", "create", "-f", "qcow2", "-F", "qcow2", "-b"])
        self.assertEqual(argv[-1], f"{defaults.VM_DISK_GB}G")
        self.assertEqual(
            vmimage.keygen_argv("/s/k"),
            ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", "/s/k"],
        )
        self.assertIn("-U", vmimage.info_argv("/i/d"))


class RecordTest(unittest.TestCase):
    def test_inputs_change_with_what_the_base_is_built_from(self) -> None:
        a = vmimage.base_inputs("sudoers", "sshd")
        self.assertEqual(a, vmimage.base_inputs("sudoers", "sshd"))
        self.assertNotEqual(a, vmimage.base_inputs("sudoers2", "sshd"))
        self.assertNotEqual(a, vmimage.base_inputs("sudoers", "sshd2"))

    def test_record_and_stamps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(vmimage.read_record(root), {"schema_version": 1, "disks": {}})
            f = root / "x"
            f.write_text("data")
            stamp = vmimage.stamp(f)
            vmimage.write_record(root, {"schema_version": 1, "base": stamp, "disks": {}})
            self.assertTrue(vmimage.same_stamp(f, vmimage.read_record(root)["base"]))
            f.write_text("other")
            self.assertFalse(vmimage.same_stamp(f, stamp))
            self.assertFalse(vmimage.same_stamp(root / "missing", stamp))

    def test_known_hosts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "kh"
            line = vmimage.known_hosts_line("symbiont-vault", "ssh-ed25519 AAAA comment here")
            self.assertEqual(line, "symbiont-vault ssh-ed25519 AAAA")
            vmimage.replace_known_host(path, "symbiont-vault", line)
            vmimage.replace_known_host(path, "symbiont-studio", "symbiont-studio ssh-ed25519 BBBB")
            vmimage.replace_known_host(path, "symbiont-vault", "symbiont-vault ssh-ed25519 CCCC")
            self.assertEqual(
                path.read_text().splitlines(),
                ["symbiont-studio ssh-ed25519 BBBB", "symbiont-vault ssh-ed25519 CCCC"],
            )
            with self.assertRaises(ValueError):
                vmimage.known_hosts_line("x", "")

    def test_no_pass_carries_a_secret_or_a_literal_address(self) -> None:
        texts = [
            shlex.join(vmimage.pass3("b", "s", "d")),
            shlex.join(vmimage.disk_pass("d", "vault", "/run/s", "/k.pub")),
        ]
        for text in texts:
            self.assertNotRegex(text, r"\d+\.\d+\.\d+\.\d+")
            self.assertNotIn("PRIVATE KEY", text)


if __name__ == "__main__":
    unittest.main()
