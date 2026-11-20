"""Phase 03, the disk unlock at boot, against a fake box (no subprocess; D62)."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from symbiont_install import defaults, hw, network, sshkey
from symbiont_install.config import parse_config
from symbiont_install.phases.base import run_phase
from symbiont_install.phases.p03_encryption import (
    KEY_OPTIONS,
    O10_MESSAGE,
    EncryptionPhase,
    ip_spec,
    parse_dropbearkey,
    root_crypt,
)
from tests.helpers import CallRecorder, events, fixture, phase_context, ssh_key_body
from tests.test_config import MINIMAL

KERNELS = ("6.8.0-149-generic", "7.0.0-43-generic")
LAN = "enp170s0"


class FakeInitramfsBox(CallRecorder):
    def __init__(self, root: Path) -> None:
        super().__init__()
        self.root = root
        self.packages: set[str] = set()
        self.lsblk = fixture("lsblk_k9_luks.json")
        self.omit: set[str] = set()  # entries update-initramfs leaves out
        self.bad_fingerprint = False
        self.images: dict[str, list[str]] = {}
        boot = root / "boot"
        boot.mkdir(parents=True, exist_ok=True)
        for k in KERNELS:
            (boot / f"initrd.img-{k}").write_text("old")
            self.images[k] = ["usr/sbin/cryptsetup"]

    def key_file(self, kind: str) -> Path:
        return self.root / "etc" / "dropbear" / "initramfs" / f"dropbear_{kind}_host_key"

    def handle(self, argv, kwargs):
        cmd = argv[0]
        if argv == hw.LSBLK_ARGV:
            return self.lsblk
        if argv == hw.VGS_ARGV:
            return fixture("vgs_k9.json")
        if cmd == "dpkg-query":
            names = argv[4:]
            lines = [f"{n}\t2022.83-4\tii " for n in names if n in self.packages]
            return self.result(argv, 0 if len(lines) == len(names) else 1, "\n".join(lines))
        if argv[:2] == ("apt-get", "-s"):
            todo = [n for n in argv[3:] if n not in self.packages]
            lines = [f"Inst {n} (2022.83-4 Ubuntu:24.04/noble [amd64])" for n in todo]
            return "\n".join(
                [
                    *lines,
                    f"0 upgraded, {len(todo)} newly installed, 0 to remove and 0 not upgraded.",
                ]
            )
        if argv[:2] == ("apt-get", "-y"):
            self.packages.add("dropbear-initramfs")
            for kind in ("rsa", "ecdsa", "ed25519"):
                self.key_file(kind).parent.mkdir(parents=True, exist_ok=True)
                self.key_file(kind).write_bytes(b"dropbear key")
            return ""
        if cmd == "dropbearkey":
            kind = Path(argv[-1]).name.split("_")[1]
            key_type = {"rsa": "ssh-rsa", "ecdsa": "ecdsa-sha2-nistp256", "ed25519": "ssh-ed25519"}[
                kind
            ]
            body = ssh_key_body(key_type, payload=kind.encode() * 8)
            fp = sshkey.parse_public_key(f"{key_type} {body}").fingerprint()
            if self.bad_fingerprint:
                fp = "SHA256:not-this-one"
            return f"Public key portion is:\n{key_type} {body} root@symbiont\nFingerprint: {fp}\n"
        if cmd == "update-initramfs":
            etc = self.root / "etc"
            entries = ["usr/sbin/cryptsetup", "usr/bin/cryptroot-unlock"]
            entries += [
                "usr/lib/udev/rules.d/80-net-setup-link.rules",
                "usr/lib/systemd/network/99-default.link",
            ]
            if (etc / "dropbear" / "initramfs" / "authorized_keys").exists():
                entries += ["usr/sbin/dropbear", "root-Ab12Cd/.ssh/authorized_keys"]
            if (etc / "initramfs-tools" / "conf.d" / "symbiont-unlock").exists():
                entries.append("conf/conf.d/symbiont-unlock")
            if (etc / "initramfs-tools" / "scripts" / "init-bottom" / "symbiont-netplan").exists():
                entries.append("scripts/init-bottom/symbiont-netplan")
            for k in KERNELS:
                self.images[k] = [e for e in entries if not any(o in e for o in self.omit)]
                (self.root / "boot" / f"initrd.img-{k}").write_text("new")
            return ""
        if cmd == "lsinitramfs":
            kernel = Path(argv[-1]).name.removeprefix("initrd.img-")
            return "\n".join(self.images[kernel]) + "\n"
        if argv[:2] == ("lsblk", "-J"):
            return json.dumps(
                {
                    "blockdevices": [
                        {
                            "name": "nvme0n1p3",
                            "type": "part",
                            "fstype": "crypto_LUKS",
                            "uuid": "00000000-0000-0000-0000-000000000001",
                            "mountpoints": [None],
                            "children": [
                                {
                                    "name": "dm_crypt-0",
                                    "type": "crypt",
                                    "fstype": "LVM2_member",
                                    "mountpoints": [None],
                                    "children": [
                                        {"name": "lv", "type": "lvm", "mountpoints": ["/"]}
                                    ],
                                }
                            ],
                        }
                    ]
                }
            )
        raise AssertionError(f"unexpected command {argv}")


class Phase03Test(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.box = FakeInitramfsBox(self.root)
        self.state_dir = self.root / "var" / "lib" / "symbiont"
        self.state_dir.mkdir(parents=True)
        network.write_roles(self.state_dir, network.Roles(LAN, "enp171s0", "ethernet"))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run03(self, *, features=None, dry_run=False):
        data = copy.deepcopy(MINIMAL)
        if features is not None:
            data["features"] = features
        ctx, out = phase_context(self.root, self.box, config=parse_config(data), dry_run=dry_run)
        return run_phase(EncryptionPhase(ctx), ctx), events(out), ctx

    def etc(self, path: str) -> Path:
        return self.root / path.lstrip("/")

    def test_ssh_unlock_steps_files_and_check_after(self) -> None:
        ok, evs, ctx = self.run03()
        self.assertTrue(ok, evs[-1])
        steps = [e["step"] for e in evs if e["status"] == "running" and e["step"]]
        self.assertEqual(steps, ["packages", "config", "initramfs-ip", "host-key", "initramfs"])
        keys = self.etc(f"{defaults.DROPBEAR_DIR}/authorized_keys")
        self.assertEqual(oct(keys.stat().st_mode & 0o777), "0o600")
        lines = [line for line in keys.read_text().splitlines() if not line.startswith("#")]
        body = MINIMAL["features"]["unlock_pubkey"].split()[1]
        self.assertEqual(lines, [f"{KEY_OPTIONS} ssh-ed25519 {body}"])  # the only entry, no comment
        ip_line = [
            x
            for x in self.etc(defaults.INITRAMFS_UNLOCK_CONF).read_text().splitlines()
            if x.startswith("IP=")
        ]
        base = defaults.LAN_SUBNET.rsplit(".", 1)[0]
        self.assertEqual(ip_line, [f"IP={base}.1:::255.255.255.0::{LAN}:off"])
        script = self.etc(defaults.INITRAMFS_NETPLAN_SCRIPT)
        self.assertEqual(oct(script.stat().st_mode & 0o777), "0o755")
        self.assertIn(("update-initramfs", "-u", "-k", "all"), self.box.calls)
        unlock = json.loads((ctx.state_dir / defaults.UNLOCK_FILE).read_text())
        self.assertEqual(
            [k["type"] for k in unlock["host_keys"]],
            ["ssh-rsa", "ecdsa-sha2-nistp256", "ssh-ed25519"],
        )
        data = evs[-1]["data"]
        self.assertEqual(len(data["host_keys"]), 3)
        self.assertTrue(all(set(k) == {"type", "fingerprint"} for k in data["host_keys"]))
        self.assertTrue(all(k["fingerprint"].startswith("SHA256:") for k in data["host_keys"]))
        self.assertEqual((data["interface"], data["port"]), (LAN, 22))
        self.assertNotIn("root@symbiont", json.dumps(evs))
        ctx2, _ = phase_context(self.root, self.box, config=parse_config(MINIMAL))
        self.assertTrue(EncryptionPhase(ctx2).check())

    def test_second_run_is_already_in_place_and_carries_the_fingerprints(self) -> None:
        _, first, _ = self.run03()
        before = len(self.box.ran("update-initramfs"))
        ok, evs, _ = self.run03()
        self.assertTrue(ok)
        self.assertEqual(evs[-1]["msg"], "already in place, nothing to do")
        self.assertEqual(evs[-1]["data"]["host_keys"], first[-1]["data"]["host_keys"])
        self.assertEqual(len(self.box.ran("update-initramfs")), before)

    def test_a_changed_key_makes_the_images_stale(self) -> None:
        self.run03()
        other = f"ssh-rsa {ssh_key_body('ssh-rsa', b'x' * 40)} other"
        ok, evs, _ = self.run03(features={"unlock_pubkey": other})
        self.assertTrue(ok)
        self.assertNotEqual(evs[-1]["msg"], "already in place, nothing to do")
        self.assertEqual(len(self.box.ran("update-initramfs")), 2)

    def test_root_without_luks_is_done_and_installs_nothing(self) -> None:
        self.box.lsblk = fixture("lsblk_plain.json")
        ok, evs, _ = self.run03()
        self.assertTrue(ok)
        self.assertIn("not on LUKS", evs[-1]["data"]["skipped"])
        self.assertFalse(self.box.ran("apt-get"))

    def test_tpm_stops_at_the_named_step_and_writes_nothing(self) -> None:
        ok, evs, ctx = self.run03(features={"luks_unlock": "tpm"})
        self.assertFalse(ok)
        self.assertEqual((evs[-1]["step"], evs[-1]["msg"]), ("tpm-enrol", O10_MESSAGE))
        self.assertIn("disk passphrase", O10_MESSAGE)
        self.assertFalse(self.box.ran("apt-get"))
        self.assertFalse(self.box.ran("update-initramfs"))
        self.assertFalse((self.root / "etc").exists() and any((self.root / "etc").rglob("*")))

    def test_without_the_roles_of_phase_02_it_stops(self) -> None:
        (self.state_dir / defaults.NETWORK_FILE).unlink()
        ok, evs, _ = self.run03()
        self.assertFalse(ok)
        self.assertIn("run phase 02", evs[-1]["msg"])

    def test_an_image_without_the_boot_script_fails_verify(self) -> None:
        self.box.omit = {"symbiont-netplan"}
        ok, evs, _ = self.run03()
        self.assertFalse(ok)
        self.assertEqual(evs[-1]["step"], "verify")
        self.assertIn("boot script", evs[-1]["msg"])

    def test_disagreeing_fingerprints_stop_at_host_key(self) -> None:
        self.box.bad_fingerprint = True
        ok, evs, _ = self.run03()
        self.assertFalse(ok)
        self.assertEqual(evs[-1]["step"], "host-key")

    def test_dry_run_writes_nothing(self) -> None:
        ok, evs, _ = self.run03(dry_run=True)
        self.assertTrue(ok, evs[-1])
        self.assertFalse(self.box.ran("apt-get", "-y"))
        self.assertFalse((self.root / "etc" / "dropbear").exists())


class HelpersTest(unittest.TestCase):
    def test_ip_spec_has_seven_fields(self) -> None:
        spec = ip_spec(network.lan_plan("192.0.2.0/24"), "lan0")
        self.assertEqual(spec, "192.0.2.1:::255.255.255.0::lan0:off")
        self.assertEqual(len(spec.split(":")), 7)

    def test_parse_dropbearkey(self) -> None:
        body = ssh_key_body("ssh-ed25519")
        fp = sshkey.parse_public_key(f"ssh-ed25519 {body}").fingerprint()
        key, printed = parse_dropbearkey(
            f"Public key portion is:\nssh-ed25519 {body} root@x\nFingerprint: {fp}\n"
        )
        self.assertEqual((key.fingerprint(), printed, key.comment), (fp, fp, "root@x"))
        with self.assertRaises(ValueError):
            parse_dropbearkey("Fingerprint: SHA256:x\n")

    def test_root_crypt(self) -> None:
        box = FakeInitramfsBox.__new__(FakeInitramfsBox)
        text = FakeInitramfsBox.handle(box, ("lsblk", "-J", "-o", "x"), {})
        self.assertEqual(root_crypt(text), ("dm_crypt-0", "00000000-0000-0000-0000-000000000001"))
        self.assertIsNone(root_crypt("{"))


if __name__ == "__main__":
    unittest.main()
