"""Phase 01, base, against a fake Ubuntu (no subprocess, no network; D62: an injected clock)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from symbiont_install import apt, defaults
from symbiont_install.phases.base import run_phase
from symbiont_install.phases.p01_base import BasePhase, parse_dumpe2fs, sysctl_settings
from symbiont_install.state import StateStore
from tests.helpers import CallRecorder, FakeClock, events, phase_context

LV = "/dev/mapper/ubuntu--vg-ubuntu--lv"
SYSCTL_KEYS = (
    "net/ipv4/ip_forward",
    "net/ipv4/conf/all/accept_redirects",
    "net/ipv4/conf/default/accept_redirects",
    "net/ipv4/conf/all/send_redirects",
    "net/ipv4/conf/default/send_redirects",
    "net/ipv4/conf/all/rp_filter",
    "net/ipv4/conf/default/rp_filter",
)
UBUNTU_SYSCTL = ("0", "1", "1", "1", "1", "2", "2")


class FakeUbuntu(CallRecorder):
    """Packages, sysctl, cpufreq, accounts and LVM of a fresh box; the commands change them."""

    def __init__(self, root: Path) -> None:
        super().__init__()
        self.root = root
        self.packages = {
            "linux-generic-hwe-24.04": "7.0.0-43.43~24.04.1",
            "mesa-vulkan-drivers": "25.2.8-0ubuntu0.24.04.5",
            "libvulkan1": "1.3.275.0-1build1",
            "vulkan-tools": "1.3.275.0+dfsg1-1",
            "snapd": "2.68.5+ubuntu24.04.1",
            "ubuntu-server-minimal": "1.539.2",
            "base-files": "13ubuntu10.2",
        }
        self.upgradable = [("base-files", "13ubuntu10.2", "13ubuntu10.3")]
        self.held = ["software-properties-common"]
        self.purge_also = ["ubuntu-server-minimal"]
        self.upgrade_removes: list[str] = []
        self.users: dict[str, list[str]] = {}
        self.groups = {"render", "video"}
        self.vg = {"size": 996906369024, "free": 889532186624, "extent": 4194304}
        self.lv_size = 107374182400
        self.fs_size = 107374182400
        self.grow_fs = True
        self.apply_sysctl = True
        self.lock_answers = 0  # how many dpkg --configure -a calls report a held lock
        # D119: each package's source; mesa's other binary packages stand only in this reading
        self.sources = {"mesa-vulkan-drivers": "mesa", "libvulkan1": "vulkan-loader"}
        self.mesa_extra = {"libgbm1": "25.2.8-0ubuntu0.24.04.5", "mesa-libgallium": "25.2.8"}
        self.needrestart_out = (
            "NEEDRESTART-VER: 3.6\nNEEDRESTART-KCUR: 7.0.0-44-generic\n"
            "NEEDRESTART-KEXP: 7.0.0-44-generic\nNEEDRESTART-KSTA: 1\n"
            "NEEDRESTART-SVC: polkit.service\nNEEDRESTART-SVC: symbiont-llm.service\n"
        )
        for key, value in zip(SYSCTL_KEYS, UBUNTU_SYSCTL, strict=True):
            path = root / "proc" / "sys" / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value + "\n")
        for cpu in ("cpu0", "cpu1"):
            d = root / "sys" / "devices" / "system" / "cpu" / cpu / "cpufreq"
            d.mkdir(parents=True, exist_ok=True)
            (d / "scaling_governor").write_text("powersave\n")
            (d / "scaling_available_governors").write_text("performance powersave\n")

    # -- apt and dpkg --

    def _sim(self, action: str, names: list[str]) -> str:
        lines, inst, rem = [], 0, 0
        if action == "upgrade":
            for name, old, new in self.upgradable:
                lines.append(f"Inst {name} [{old}] ({new} Ubuntu:24.04/noble-updates [amd64])")
                inst += 1
            for name in self.upgrade_removes:
                lines.append(f"Remv {name} [{self.packages.get(name, '1')}]")
                rem += 1
            if self.held:
                lines.insert(0, "The following packages have been kept back:")
                lines.insert(1, "  " + " ".join(self.held))
        elif action == "install":
            for name in names:
                if name not in self.packages:
                    lines.append(f"Inst {name} (2:2.10-21ubuntu0.3 Ubuntu:24.04/noble [amd64])")
                    inst += 1
        elif action == "purge":
            for name in [*names, *self.purge_also]:
                if name in self.packages:
                    lines.append(f"Purg {name} [{self.packages[name]}]")
                    rem += 1
        lines.append(f"0 upgraded, {inst} newly installed, {rem} to remove and 0 not upgraded.")
        return "\n".join(lines) + "\n"

    def _apply(self, action: str, names: list[str]) -> None:
        if action == "upgrade":
            for name, _old, new in self.upgradable:
                self.packages[name] = new
            self.upgradable = []
        elif action == "install":
            for name in names:
                self.packages.setdefault(name, "2:2.10-21ubuntu0.3")
        elif action == "purge":
            for name in [*names, *self.purge_also]:
                self.packages.pop(name, None)

    def handle(self, argv, kwargs):
        cmd = argv[0]
        if cmd == "dpkg-query" and len(argv) == 3 and "${source:Package}" in argv[2]:
            rows = {**self.packages, **self.mesa_extra}
            lines = [
                f"ii \t{n}\t{self.sources.get(n, 'mesa' if n in self.mesa_extra else n)}"
                for n in sorted(rows)
            ]
            return "\n".join(lines) + "\n"
        if cmd == "dpkg-query":
            names = argv[4:]
            lines = [f"{n}\t{self.packages[n]}\tii " for n in names if n in self.packages]
            code = 0 if all(n in self.packages for n in names) else 1
            return self.result(argv, code, "\n".join(lines) + "\n", "")
        if argv[:2] == ("dpkg", "--audit"):
            return ""
        if argv[:2] == ("dpkg", "--configure"):
            if self.lock_answers:
                self.lock_answers -= 1
                return self.result(
                    argv, 2, "", "dpkg: error: dpkg frontend lock is locked by another process"
                )
            return ""
        if argv[:2] == ("apt-get", "update"):
            return "Reading package lists...\n"
        if argv[:2] == ("apt-get", "-s"):
            return self._sim(argv[2], [a for a in argv[3:] if not a.startswith("-")])
        if argv[:2] == ("apt-get", "-y"):
            rest = [a for a in argv[2:] if not a.startswith("-") and "::" not in a]
            self._apply(rest[0], rest[1:])
            return ""
        if cmd == "sysctl" and argv[1] == "-p":
            if self.apply_sysctl:
                for key, value in sysctl_settings(Path(argv[2]).read_text()):
                    (self.root / "proc" / "sys" / key.replace(".", "/")).write_text(value + "\n")
            return ""
        if cmd == "systemd-tmpfiles":
            line = [x for x in Path(argv[2]).read_text().splitlines() if x.startswith("w ")][0]
            governor = line.split()[-1]
            for f in self.root.glob("sys/devices/system/cpu/cpu*/cpufreq/scaling_governor"):
                f.write_text(governor + "\n")
            return ""
        if argv[:2] == ("getent", "group"):
            ok = argv[2] in self.groups
            return self.result(argv, 0 if ok else 2, f"{argv[2]}:x:110:\n" if ok else "")
        if argv[:2] == ("id", "-nG"):
            if argv[2] not in self.users:
                return self.result(argv, 1, "", f"id: '{argv[2]}': no such user")
            return " ".join([argv[2], *self.users[argv[2]]]) + "\n"
        if cmd == "useradd":
            groups = argv[argv.index("--groups") + 1].split(",")
            self.users[argv[-1]] = groups
            return ""
        if cmd == "usermod":
            self.users[argv[-1]].extend(argv[argv.index("--groups") + 1].split(","))
            return ""
        if argv[:2] == ("systemctl", "daemon-reload"):
            return ""
        if argv[:2] == ("needrestart", "-b"):
            return self.needrestart_out
        if cmd == "findmnt":
            return f"{LV} ext4\n"
        if cmd == "lvs":
            lv = {"vg_name": "ubuntu-vg", "lv_name": "ubuntu-lv", "lv_path": LV}
            lv["lv_size"] = str(self.lv_size)
            return json.dumps({"report": [{"lv": [lv]}]})
        if cmd == "vgs":
            vg = {
                "vg_name": "ubuntu-vg",
                "vg_size": str(self.vg["size"]),
                "vg_free": str(self.vg["free"]),
                "vg_extent_size": str(self.vg["extent"]),
            }
            return json.dumps({"report": [{"vg": [vg]}]})
        if cmd == "lvextend":
            self.lv_size += self.vg["free"]
            self.vg["free"] = 0
            return ""
        if cmd == "resize2fs":
            if self.grow_fs:
                self.fs_size = self.lv_size
            return ""
        if cmd == "dumpe2fs":
            return (
                "Filesystem UUID:          00000000-0000-0000-0000-000000000000\n"
                f"Block count:              {self.fs_size // 4096}\n"
                "Block size:               4096\n"
            )
        raise AssertionError(f"unexpected command {argv}")

    def changing(self) -> list[tuple[str, ...]]:
        """Every call that changes the box."""
        changing = ("apt-get -y", "sysctl -p", "systemd-tmpfiles", "useradd", "usermod")
        changing += ("lvextend", "resize2fs", "dpkg --configure", "apt-get update")
        changing += ("systemctl daemon-reload",)
        return [c for c in self.calls if " ".join(c).startswith(changing)]


class Phase01Test(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.box = FakeUbuntu(self.root)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_phase01(self, *, dry_run: bool = False, clock=None):
        ctx, out = phase_context(self.root, self.box, dry_run=dry_run, clock=clock)
        phase = BasePhase(ctx)
        return run_phase(phase, ctx), events(out), ctx

    def test_fresh_box_runs_the_steps_in_order_and_check_holds_after(self) -> None:
        ctx, _ = phase_context(self.root, self.box)
        self.assertFalse(BasePhase(ctx).check())
        ok, evs, ctx = self.run_phase01()
        self.assertTrue(ok, evs[-1])
        steps = [e["step"] for e in evs if e["status"] == "running" and e["step"]]
        self.assertEqual(
            steps,
            [
                "needrestart",  # D118 (A26 R48): before the first apt call
                "dpkg-repair",
                "apt-update",
                "upgrade",
                "install",
                "purge-snapd",
                "automatic-upgrades",  # D119 (A26 R50): after the packages changed
                "sysctl",
                "governor",
                "accounts",
                "root-volume",
                "restart-due",  # A26 R49
            ],
        )
        self.assertTrue(BasePhase(ctx).check())
        self.assertTrue(StateStore(ctx.state_dir).is_done("01_base"))
        self.assertEqual(self.box.users["symbiont-llm"], ["render", "video"])
        self.assertEqual(self.box.lv_size, 996906369024)
        governors = self.root.glob("sys/devices/system/cpu/cpu*/cpufreq/scaling_governor")
        self.assertEqual({g.read_text().strip() for g in governors}, {"performance"})
        self.assertEqual((self.root / "proc/sys/net/ipv4/ip_forward").read_text().strip(), "1")

    def test_the_named_packages_and_the_two_removals(self) -> None:
        ok, evs, _ = self.run_phase01()
        self.assertTrue(ok)
        installs = self.box.ran("apt-get", "-s", "install")
        self.assertEqual(
            installs[0][3:],
            ("linux-generic-hwe-24.04", "mesa-vulkan-drivers", "libvulkan1", "vulkan-tools")
            + ("wpasupplicant",),
        )
        self.assertNotIn("snapd", self.box.packages)
        self.assertNotIn("ubuntu-server-minimal", self.box.packages)
        data = evs[-1]["data"]
        self.assertEqual(
            data["packages"]["upgraded"], [["base-files", "13ubuntu10.2", "13ubuntu10.3"]]
        )
        self.assertEqual(data["packages"]["installed"], [["wpasupplicant", "2:2.10-21ubuntu0.3"]])
        self.assertEqual(
            [r[0] for r in data["packages"]["removed"]], ["snapd", "ubuntu-server-minimal"]
        )
        self.assertEqual(data["packages"]["held"], ["software-properties-common"])
        self.assertFalse(data["reboot_required"])
        self.assertEqual(data["root_volume"]["vg_free"], 0)

    def test_upgrade_never_runs_a_plain_upgrade_or_autoremove(self) -> None:
        self.run_phase01()
        applied = [c for c in self.box.calls if c[:2] == ("apt-get", "-y")]
        self.assertIn(("upgrade", "--with-new-pkgs"), [c[-2:] for c in applied])
        self.assertFalse([c for c in self.box.calls if "autoremove" in c])
        for call in applied:
            self.assertIn(f"DPkg::Lock::Timeout={defaults.APT_LOCK_TIMEOUT_S}", call)

    def test_second_run_is_already_in_place_and_changes_nothing(self) -> None:
        self.run_phase01()
        before = len(self.box.changing())
        (self.root / "run" / "reboot-required").write_text("")
        ok, evs, _ = self.run_phase01()
        self.assertTrue(ok)
        self.assertEqual(evs[-1]["msg"], "already in place, nothing to do")
        self.assertTrue(evs[-1]["data"]["reboot_required"])
        self.assertEqual(len(self.box.changing()), before)

    def test_unnamed_removal_stops_before_any_change(self) -> None:
        self.box.purge_also = ["ubuntu-server-minimal", "cryptsetup"]
        self.box.packages["cryptsetup"] = "2:2.7.0-1ubuntu4.2"
        ok, evs, ctx = self.run_phase01()
        self.assertFalse(ok)
        self.assertEqual(evs[-1]["step"], "purge-snapd")
        self.assertIn("cryptsetup", evs[-1]["msg"])
        self.assertNotIn("ubuntu-server-minimal", evs[-1]["msg"])
        self.assertFalse([c for c in self.box.calls if c[:2] == ("apt-get", "-y") and "purge" in c])
        self.assertIn("snapd", self.box.packages)
        self.assertEqual(StateStore(ctx.state_dir).phase("01_base")["failed_step"], "purge-snapd")

    def test_a_removal_in_the_upgrade_stops_it(self) -> None:
        self.box.upgrade_removes = ["lvm2"]
        ok, evs, _ = self.run_phase01()
        self.assertFalse(ok)
        self.assertEqual(evs[-1]["step"], "upgrade")
        self.assertFalse([c for c in self.box.calls if c[:2] == ("apt-get", "-y")])

    def test_a_filesystem_that_does_not_grow_fails_in_the_same_step(self) -> None:
        self.box.grow_fs = False
        ok, evs, _ = self.run_phase01()
        self.assertFalse(ok)
        self.assertEqual(evs[-1]["step"], "root-volume")

    def test_a_failing_verify(self) -> None:
        self.box.apply_sysctl = False
        ok, evs, _ = self.run_phase01()
        self.assertFalse(ok)
        self.assertEqual((evs[-1]["step"], evs[-1]["status"]), ("verify", "failed"))
        self.assertIn("sysctl", evs[-1]["msg"])

    def test_waits_for_the_package_lock_on_the_injected_clock(self) -> None:
        self.box.lock_answers = 2
        clock = FakeClock()
        ok, evs, _ = self.run_phase01(clock=clock)
        self.assertTrue(ok)
        self.assertEqual(clock.slept, [apt.LOCK_RETRY_S, apt.LOCK_RETRY_S])
        warnings = [e for e in evs if e["status"] == "warning" and e["step"] == "dpkg-repair"]
        self.assertEqual(len(warnings), 1)

    def test_gives_up_on_the_lock_after_the_timeout(self) -> None:
        self.box.lock_answers = 10_000
        clock = FakeClock()
        ok, evs, _ = self.run_phase01(clock=clock)
        self.assertFalse(ok)
        self.assertEqual(evs[-1]["step"], "dpkg-repair")
        self.assertEqual(sum(clock.slept), defaults.APT_LOCK_TIMEOUT_S)

    def test_dry_run_writes_nothing_and_changes_nothing(self) -> None:
        ok, evs, ctx = self.run_phase01(dry_run=True)
        self.assertTrue(ok, evs[-1])
        self.assertEqual(self.box.changing(), [])
        self.assertFalse((self.root / "etc" / "sysctl.d").exists())
        self.assertFalse(ctx.state_dir.exists())

    def test_existing_account_gains_missing_groups(self) -> None:
        self.box.users["symbiont-llm"] = ["video"]
        self.run_phase01()
        self.assertTrue(self.box.ran("usermod"))
        self.assertFalse(self.box.ran("useradd"))
        self.assertIn("render", self.box.users["symbiont-llm"])

    def test_missing_render_group_fails(self) -> None:
        self.box.groups = {"video"}
        ok, evs, _ = self.run_phase01()
        self.assertFalse(ok)
        self.assertEqual(evs[-1]["step"], "accounts")
        self.assertIn("render", evs[-1]["msg"])

    def test_box_without_the_governor_warns_and_passes(self) -> None:
        for f in self.root.glob("sys/devices/system/cpu/cpu*/cpufreq/scaling_available_governors"):
            f.write_text("schedutil\n")
        ok, evs, _ = self.run_phase01()
        self.assertTrue(ok)
        self.assertTrue([e for e in evs if e["step"] == "governor" and e["status"] == "warning"])
        self.assertFalse(self.box.ran("systemd-tmpfiles"))


class ParserTest(unittest.TestCase):
    def test_dumpe2fs(self) -> None:
        self.assertEqual(
            parse_dumpe2fs("Filesystem UUID: x\nBlock count:   26214400\nBlock size:  4096\n"),
            (26214400, 4096),
        )
        self.assertIsNone(parse_dumpe2fs("dumpe2fs: Bad magic number\n"))

    def test_sysctl_settings(self) -> None:
        self.assertEqual(
            sysctl_settings("# c\n\na.b = 1\n; x\nc.d=0\n"), [("a.b", "1"), ("c.d", "0")]
        )


if __name__ == "__main__":
    unittest.main()
