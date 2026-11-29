"""Phase 04's step ``i915-timeout`` (T06a, D108; addendum 1 with R18 to R20), and the
invocation's summary line, against phase 04's fake box (no subprocess, no network).

The GPU's driver is a link in the fake /sys as the kernel makes it; the running value of the
parameter is a file of the fake /sys; the initramfs images are files in the fake /boot whose
listings the fake lsinitramfs gives.
"""

from __future__ import annotations

import io
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from symbiont_install import cli, defaults, hw
from symbiont_install.phases import p04_engine
from symbiont_install.phases.base import run_phase, summary_event
from symbiont_install.phases.p04_engine import EnginePhase
from tests.helpers import events, fixture
from tests.test_p04_engine import PhaseCase

CONF = defaults.I915_MODPROBE_CONF
LISTING = [
    "usr/lib/modules/7.0.0-43-generic/kernel/drivers/gpu/drm/i915/i915.ko.zst",
    "usr/sbin/dropbear",
    "root-a1b2c3/.ssh/authorized_keys",
    "conf/conf.d/symbiont-unlock",
    "scripts/init-bottom/symbiont-netplan",
    "usr/bin/cryptroot-unlock",
    "usr/lib/udev/rules.d/80-net-setup-link.rules",
    "usr/lib/systemd/network/99-default.link",
]


class I915Case(PhaseCase):
    def setUp(self) -> None:
        super().setUp()
        self.images: dict[str, list[str]] = {}
        self.rebuilt = 0
        self.rebuild_adds: list[str] = [f"etc/modprobe.d/{Path(CONF).name}"]
        handle = self.box.handle

        def more(argv, kwargs):
            if argv[0] == "lsinitramfs":
                return "\n".join(self.images[Path(argv[1]).name]) + "\n"
            if argv[:2] == ("update-initramfs", "-u"):
                self.rebuilt += 1
                for name in self.images:
                    self.images[name] = self.images[name] + self.rebuild_adds
                    (self.root / "boot" / name).write_bytes(b"cpio, rebuilt")  # as it rewrites
                return ""
            return handle(argv, kwargs)

        self.box.handle = more

    def gpu(self, driver: str | None) -> None:
        slot = hw.gpus_from_pci(hw.parse_lspci(fixture("lspci_nn_k9.txt")))[0]["slot"]
        sysfs = self.root / "sys"
        if driver is not None:
            target = sysfs / "bus" / "pci" / "drivers" / driver
            target.mkdir(parents=True, exist_ok=True)
            device = sysfs / "bus" / "pci" / "devices" / slot
            device.mkdir(parents=True, exist_ok=True)
            os.symlink(target, device / "driver")

    def running(self, value: int | None) -> None:
        param = self.root / "sys" / p04_engine.I915_PARAM
        param.parent.mkdir(parents=True, exist_ok=True)
        if value is not None:
            param.write_text(f"{value}\n")

    def image(self, name: str, listing: list[str]) -> None:
        boot = self.root / "boot"
        boot.mkdir(exist_ok=True)
        (boot / name).write_bytes(b"cpio")
        self.images[name] = list(listing)

    def step_event(self, evs) -> dict:
        found = [e for e in evs if e["step"] == "i915-timeout" and e["status"] == "done"]
        self.assertEqual(len(found), 1, found)
        return found[0]


class I915StepTest(I915Case):
    def test_i915_with_the_parameter_writes_the_file_and_a_reboot_is_due(self) -> None:
        self.gpu("i915")
        self.running(20000)
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        event = self.step_event(evs)
        self.assertEqual(
            event["msg"],
            "the GPU's request timeout is set off for the next start of the box. Until the box "
            "restarts, long requests on the GPU can come back wrong, with no error: restart the "
            "box before long work",
        )
        self.assertEqual(
            event["data"],
            {
                "driver": "i915",
                "file": CONF,
                "request_timeout_ms": 0,
                "running_ms": 20000,
                "reboot_due": True,
            },
        )
        self.assertEqual(event["pct"], 85)
        text = self.path(CONF).read_text()
        self.assertTrue(text.endswith("options i915 request_timeout_ms=0\n"), text)
        self.assertEqual(oct(self.path(CONF).stat().st_mode & 0o777), "0o644")
        self.assertTrue(evs[-1]["data"]["reboot_due"])
        self.assertEqual(self.rebuilt, 0)  # no image lists i915.ko here

    def test_in_place_with_a_reboot_still_due_reports_the_reason(self) -> None:
        self.gpu("i915")
        self.running(20000)
        self.run_once()
        ok, evs, _ = self.run_once()
        self.assertTrue(ok)
        final = evs[-1]
        self.assertEqual(final["msg"], "already in place, nothing to do")
        self.assertTrue(final["data"]["reboot_due"])
        self.assertEqual(
            final["data"]["reboot_reason"],
            "the GPU's request timeout is off from the next start of the box and still 20000 ms "
            "now. Until the box restarts, long requests on the GPU can come back wrong, with no "
            "error: restart the box before long work",
        )

    def test_in_place_after_the_restart_no_reboot_is_due(self) -> None:
        self.gpu("i915")
        self.running(20000)
        self.run_once()
        self.running(0)
        ok, evs, _ = self.run_once()
        self.assertTrue(ok)
        self.assertEqual(evs[-1]["msg"], "already in place, nothing to do")
        self.assertFalse(evs[-1]["data"]["reboot_due"])
        self.assertNotIn("reboot_reason", evs[-1]["data"])

    def test_r19_no_parameter_file_writes_nothing(self) -> None:
        self.gpu("i915")
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        event = self.step_event(evs)
        self.assertEqual(
            event["msg"],
            "this kernel's i915 driver has no request timeout (built without it): nothing to set",
        )
        self.assertEqual(
            event["data"], {"driver": "i915", "request_timeout_ms": None, "reboot_due": False}
        )
        self.assertFalse(self.path(CONF).exists())
        self.assertFalse(evs[-1]["data"]["reboot_due"])

    def test_another_driver_and_no_gpu_write_nothing(self) -> None:
        self.gpu("amdgpu")
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        event = self.step_event(evs)
        self.assertEqual(
            event["msg"], "the GPU's driver is amdgpu: no request timeout of i915 to set"
        )
        self.assertEqual(event["data"], {"driver": "amdgpu", "reboot_due": False})
        self.assertFalse(self.path(CONF).exists())

    def test_no_gpu_writes_nothing(self) -> None:
        self.box.lspci = (
            "00:1f.0 ISA bridge [0601]: Intel Corporation Device [8086:7e02] (rev 20)\n"
        )
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        event = self.step_event(evs)
        self.assertEqual(event["msg"], "no GPU: no request timeout of i915 to set")
        self.assertEqual(event["data"], {"driver": None, "reboot_due": False})
        self.assertFalse(self.path(CONF).exists())


class I915ImageTest(I915Case):
    """R18: an image that lists i915.ko takes the rebuild by phase 03's own functions."""

    def test_an_image_with_the_module_is_rebuilt_and_verified(self) -> None:
        self.gpu("i915")
        self.running(20000)
        (self.root / "var" / "lib" / "symbiont").mkdir(parents=True, exist_ok=True)
        (self.root / "var" / "lib" / "symbiont" / defaults.UNLOCK_FILE).write_text("{}")
        self.image("initrd.img-7.0.0-43-generic", LISTING)
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        self.assertEqual(self.rebuilt, 1)
        self.assertIn(("update-initramfs", "-u", "-k", "all"), self.box.calls)
        ok, evs, _ = self.run_once()  # the image lists the file now: in place, no rebuild
        self.assertEqual(evs[-1]["msg"], "already in place, nothing to do")
        self.assertEqual(self.rebuilt, 1)

    def test_a_missing_entry_after_the_rebuild_stops_with_its_text(self) -> None:
        self.gpu("i915")
        self.running(20000)
        (self.root / "var" / "lib" / "symbiont").mkdir(parents=True, exist_ok=True)
        (self.root / "var" / "lib" / "symbiont" / defaults.UNLOCK_FILE).write_text("{}")
        image = "initrd.img-7.0.0-43-generic"
        self.image(image, [p for p in LISTING if "dropbear" not in p and "authorized" not in p])
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertEqual((evs[-1]["status"], evs[-1]["step"]), ("failed", "i915-timeout"))
        self.assertEqual(
            evs[-1]["msg"],
            f"/boot/{image} lacks after the rebuild: dropbear, authorized_keys; do not restart "
            "the box before phase 03 has run again (symbiont-install --phase 03_encryption): "
            "without them the disk cannot be unlocked over the network",
        )

    def test_where_phase_03_skipped_only_the_file_is_verified(self) -> None:
        self.gpu("i915")
        self.running(20000)
        self.image("initrd.img-7.0.0-43-generic", [LISTING[0]])  # no unlock entries at all
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        self.assertEqual(self.rebuilt, 1)

    def test_a_rebuild_that_leaves_the_file_out_stops(self) -> None:
        self.gpu("i915")
        self.running(20000)
        self.rebuild_adds = []
        self.image("initrd.img-7.0.0-43-generic", [LISTING[0]])
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertIn(f"lacks after the rebuild: {CONF}", evs[-1]["msg"])


class SummaryLineTest(I915Case):
    def test_a_phase_with_a_reboot_due_gives_the_summary_line(self) -> None:
        self.gpu("i915")
        self.running(20000)
        ctx, out = self.context()
        self.assertTrue(run_phase(EnginePhase(ctx), ctx))
        summary_event(ctx)
        last = events(out)[-1]
        self.assertEqual(
            (last["phase"], last["step"], last["status"], last["pct"]), ("all", None, "done", 100)
        )
        self.assertEqual(
            last["msg"],
            "done; a restart of the box is due (04_engine). Until the box restarts, long "
            "requests on the GPU can come back wrong, with no error",
        )
        self.assertEqual(last["data"], {"reboot_due": ["04_engine"]})

    def test_without_a_reboot_due_the_output_is_unchanged(self) -> None:
        self.gpu("amdgpu")
        ctx, out = self.context()
        self.assertTrue(run_phase(EnginePhase(ctx), ctx))
        before = out.getvalue()
        summary_event(ctx)
        self.assertEqual(out.getvalue(), before)
        self.assertEqual(ctx.reboot_due, [])

    def test_the_cli_emits_it_after_the_last_phase(self) -> None:
        calls = []

        class Due:
            id, title, reboot_effect = "04_engine", "x", "the effect"

            def __init__(self, ctx):
                self.ctx = ctx

        def fake_run_phase(phase, ctx):
            calls.append(phase.id)
            ctx.reboot_due.append((phase.id, phase.reboot_effect))
            return True

        out = io.StringIO()
        with (
            mock.patch.object(cli.phases, "resolve", lambda name: [Due]),
            mock.patch.object(cli, "run_phase", fake_run_phase),
            mock.patch.object(cli, "load_config", lambda path: None),
        ):
            code = cli.main(
                ["--phase", "04", "--dry-run", "--config", "/nonexistent"],
                host=mock.Mock(),
                stdout=out,
                handle_signals=False,
            )
        self.assertEqual(code, 0)
        last = json.loads(out.getvalue().strip().splitlines()[-1])
        self.assertEqual(last["msg"], "done; a restart of the box is due (04_engine). the effect")
        self.assertEqual(calls, ["04_engine"])


class RouterOnlyRestartTest(I915Case):
    """R4: after a change of the units phase 04 restarts the router only."""

    def test_changed_server_units_are_not_restarted_by_phase_04(self) -> None:
        self.run_once()
        for name in ("symbiont-llm.service", "symbiont-llm-embed.service"):
            self.path(f"{defaults.SYSTEMD_UNIT_DIR}/{name}").write_text("changed\n")
        self.box.calls.clear()
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        restarts = [c for c in self.box.calls if c[:2] == ("systemctl", "try-restart")]
        self.assertEqual(restarts, [("systemctl", "try-restart", "symbiont-llm.service")])
        self.assertFalse(
            any(
                "embed" in " ".join(c)
                for c in self.box.calls
                if c[1:2] in (("restart",), ("start",))
            )
        )


if __name__ == "__main__":
    unittest.main()


class I915ListingKeptTest(I915Case):
    def test_an_unchanged_image_is_not_listed_again(self) -> None:
        self.gpu("i915")
        self.running(20000)
        self.image("initrd.img-7.0.0-43-generic", [LISTING[0]])
        self.run_once()
        self.box.calls.clear()
        ok, evs, _ = self.run_once()
        self.assertEqual(evs[-1]["msg"], "already in place, nothing to do")
        self.assertFalse(any(c[0] == "lsinitramfs" for c in self.box.calls))
        # an image written anew (an upgraded kernel) is listed
        (self.root / "boot" / "initrd.img-7.0.0-43-generic").write_bytes(b"cpio, once more")
        self.box.calls.clear()
        ctx, _ = self.context()
        EnginePhase(ctx).check()
        self.assertTrue(any(c[0] == "lsinitramfs" for c in self.box.calls))
