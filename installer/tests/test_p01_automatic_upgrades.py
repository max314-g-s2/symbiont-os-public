"""Phase 01's needrestart file (D118, A26 R48), Ubuntu's automatic upgrades as the reference build
had them (D119, R50) and needrestart's list in the final event (R49), on the fake Ubuntu of
test_p01_base (no subprocess, no apt, no systemd)."""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from symbiont_install import defaults
from symbiont_install.phases.base import run_phase
from symbiont_install.phases.p01_base import (
    PACKAGES,
    BasePhase,
    parse_needrestart_batch,
    timer_dropin,
)
from symbiont_install.templates import render_template
from tests.helpers import events, phase_context
from tests.test_p01_base import FakeUbuntu

DROPINS = [timer_dropin(t) for t in defaults.APT_TIMERS]


class OrderedUbuntu(FakeUbuntu):
    """Notes whether the needrestart file stood when the first apt or dpkg call came."""

    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.file_at_first_apt: bool | None = None

    def handle(self, argv, kwargs):
        if self.file_at_first_apt is None and argv[0] in ("apt-get", "dpkg"):
            self.file_at_first_apt = (self.root / defaults.NEEDRESTART_CONF.lstrip("/")).exists()
        return super().handle(argv, kwargs)


class AutomaticUpgradesTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.box = OrderedUbuntu(self.root)
        binary = self.root / "usr" / "sbin" / "needrestart"
        binary.parent.mkdir(parents=True)
        binary.write_text("")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def path(self, p: str) -> Path:
        return self.root / p.lstrip("/")

    def run01(self, *, dry_run: bool = False):
        ctx, out = phase_context(self.root, self.box, dry_run=dry_run)
        ok = run_phase(BasePhase(ctx), ctx)
        return ok, events(out), ctx

    def entries(self) -> list[str]:
        text = self.path(defaults.UNATTENDED_CONF).read_text()
        return re.findall(r'^    "([^"]*)";$', text, re.M)

    def test_the_needrestart_file_comes_before_the_first_apt_call(self) -> None:
        ok, evs, _ = self.run01()
        self.assertTrue(ok, evs[-1])
        self.assertTrue(self.box.file_at_first_apt)
        text = self.path(defaults.NEEDRESTART_CONF).read_text()
        self.assertEqual(text, render_template("needrestart/symbiont.conf.tmpl", {}))
        body = [x for x in text.splitlines() if x and not x.startswith("#")]
        self.assertEqual(body, ["$nrconf{restart} = 'l';"])
        self.assertEqual(defaults.NEEDRESTART_CONF, "/etc/needrestart/conf.d/symbiont.conf")

    def test_the_entries_of_d119_and_no_others(self) -> None:
        self.assertTrue(self.run01()[0])
        self.assertEqual(
            self.entries(),
            ["linux-", "libvirt", "nftables$", "libgbm1$", "libvulkan1$",
             re.escape("mesa-libgallium") + "$", re.escape("mesa-vulkan-drivers") + "$"],
        )  # fmt: skip
        self.assertEqual(
            defaults.UNATTENDED_CONF, "/etc/apt/apt.conf.d/52symbiont-unattended-upgrades"
        )
        self.assertNotIn(
            ".", defaults.UNATTENDED_CONF.rsplit("/", 1)[1]
        )  # apt reads no dotted name

    def test_what_the_entries_take_and_leave(self) -> None:
        self.assertTrue(self.run01()[0])
        patterns = [re.compile(e) for e in self.entries()]

        def taken(name: str) -> bool:  # unattended-upgrade's own match: from the start
            return any(p.match(name) for p in patterns)

        for name in ("linux-generic-hwe-24.04", "linux-image-7.0.0-44-generic", "linux-firmware",
                     "libvirt-daemon-system", "libvirt0", "nftables", "mesa-vulkan-drivers",
                     "libgbm1", "libvulkan1"):  # fmt: skip
            self.assertTrue(taken(name), name)
        for name in ("systemd", "openssl", "intel-microcode", "libnftables1", "vulkan-tools",
                     "wpasupplicant", "mesa-vulkan-drivers-extra", "libgbm1-dev"):  # fmt: skip
            self.assertFalse(taken(name), name)
        for name in PACKAGES[:3]:  # the HWE stack and the Vulkan driver and loader of phase 01
            self.assertTrue(taken(name), name)

    def test_the_timers_do_not_catch_up_and_systemd_reloads_once(self) -> None:
        ok, evs, ctx = self.run01()
        self.assertTrue(ok)
        for dropin in DROPINS:
            body = [x for x in self.path(dropin).read_text().splitlines() if not x.startswith("#")]
            self.assertEqual(body, ["[Timer]", "Persistent=false"], dropin)
        self.assertEqual(
            DROPINS,
            ["/etc/systemd/system/apt-daily.timer.d/symbiont.conf",
             "/etc/systemd/system/apt-daily-upgrade.timer.d/symbiont.conf"],
        )  # fmt: skip
        calls = [" ".join(c) for c in self.box.calls]
        reload_ = [i for i, c in enumerate(calls) if c == "systemctl daemon-reload"]
        purge = max(i for i, c in enumerate(calls) if c.startswith("apt-get -y") and "purge" in c)
        sysctl = next(i for i, c in enumerate(calls) if c.startswith("sysctl -p"))
        self.assertEqual(len(reload_), 1)
        self.assertLess(purge, reload_[0])
        self.assertLess(reload_[0], sysctl)
        data = evs[-1]["data"]
        self.assertEqual(data["written"], [defaults.NEEDRESTART_CONF, defaults.UNATTENDED_CONF,
                                           *DROPINS])  # fmt: skip
        self.assertTrue(data["automatic_upgrades"]["daemon_reload"])

    def test_check_needs_each_file_and_the_reading_of_dpkg(self) -> None:
        self.assertTrue(self.run01()[0])
        ctx, _ = phase_context(self.root, self.box)
        self.assertTrue(BasePhase(ctx).check())
        for path in (defaults.NEEDRESTART_CONF, defaults.UNATTENDED_CONF, *DROPINS):
            saved = self.path(path).read_text()
            self.path(path).write_text(saved + "# changed\n")
            self.assertFalse(BasePhase(phase_context(self.root, self.box)[0]).check(), path)
            self.path(path).write_text(saved)
        self.box.mesa_extra["libegl-mesa0"] = "25.2.8"  # a mesa package installed later
        self.assertFalse(BasePhase(phase_context(self.root, self.box)[0]).check())

    def test_a_further_run_writes_nothing_and_reloads_nothing(self) -> None:
        self.assertTrue(self.run01()[0])
        before = len(self.box.changing())
        ok, evs, _ = self.run01()
        self.assertTrue(ok)
        self.assertEqual(evs[-1]["msg"], "already in place, nothing to do")
        self.assertEqual(len(self.box.changing()), before)

    def test_restart_due_is_needrestarts_list_through_the_wait_reports(self) -> None:
        ok, evs, _ = self.run01()
        self.assertTrue(ok)
        data = evs[-1]["data"]
        self.assertEqual(
            data["restart_due"],
            {"services": ["polkit.service", "symbiont-llm.service"],
             "kernel": {"current": "7.0.0-44-generic", "expected": "7.0.0-44-generic",
                        "state": 1}},
        )  # fmt: skip
        self.assertIsInstance(data["restart_due_s"], float)  # its first measurement
        reports = [e["msg"] for e in evs if e["step"] == "restart-due" and e["status"] == "running"]
        self.assertTrue(any("not measured" in m for m in reports), reports)
        self.assertEqual(self.box.ran("needrestart", "-b"), [("needrestart", "-b")])

    def test_without_needrestart_the_field_reads_not_read(self) -> None:
        (self.root / "usr" / "sbin" / "needrestart").unlink()
        ok, evs, _ = self.run01()
        self.assertTrue(ok)
        self.assertEqual(evs[-1]["data"]["restart_due"], "not read: needrestart is not installed")
        self.assertFalse(self.box.ran("needrestart"))

    def test_a_dry_run_names_what_it_would_write_and_writes_nothing(self) -> None:
        ok, evs, _ = self.run01(dry_run=True)
        self.assertTrue(ok, evs[-1])
        for path in (defaults.NEEDRESTART_CONF, defaults.UNATTENDED_CONF, *DROPINS):
            self.assertFalse(self.path(path).exists(), path)
        data = evs[-1]["data"]
        self.assertEqual(
            data["automatic_upgrades"]["to_write"], [defaults.UNATTENDED_CONF, *DROPINS]
        )
        self.assertEqual(
            data["to_write"], [defaults.NEEDRESTART_CONF, defaults.UNATTENDED_CONF, *DROPINS]
        )
        self.assertEqual(data["restart_due"], "not read: dry run")
        self.assertEqual(self.box.changing(), [])


class BatchTest(unittest.TestCase):
    def test_needrestarts_batch_lines(self) -> None:
        text = (
            "NEEDRESTART-VER: 3.6\nNEEDRESTART-KCUR: 7.0.0-44-generic\n"
            "NEEDRESTART-KEXP: 7.0.0-45-generic\nNEEDRESTART-KSTA: 3\n"
            "NEEDRESTART-SVC: unbound.service\nNEEDRESTART-SVC: polkit.service\n"
            "NEEDRESTART-SVC: unbound.service\nNEEDRESTART-UCSTA: 1\n"
        )
        self.assertEqual(
            parse_needrestart_batch(text),
            {"services": ["polkit.service", "unbound.service"],
             "kernel": {"current": "7.0.0-44-generic", "expected": "7.0.0-45-generic",
                        "state": 3}},
        )  # fmt: skip
        self.assertEqual(parse_needrestart_batch(""), {"services": [], "kernel": {}})


if __name__ == "__main__":
    unittest.main()
