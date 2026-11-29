"""Phase 04's step render-node and the router's order after its render nodes (T06a, addendum 3
with R36 to R38; D115, D117), and the escaping and renders it rests on.

On the fake box of test_p04_engine (no subprocess, no udev, no systemd): a ``udevadm trigger``
after the rule exists tags the render node, and the device unit then reads active; its wait reads
infinity where the drop-in exists. A node that never comes is a case of the fake runner alone.
"""

from __future__ import annotations

import unittest
from unittest import mock

from symbiont_install import defaults, engine, manifest, waits
from symbiont_install.phases.p04_engine import EnginePhase
from tests.test_p04_engine import PhaseCase

UNIT = "dev-dri-renderD128.device"


class EscapingTest(unittest.TestCase):
    def test_systemds_path_escaping(self) -> None:
        self.assertEqual(
            engine.path_unit_name("/dev/dri/renderD129", "device"), "dev-dri-renderD129.device"
        )
        self.assertEqual(engine.path_unit_name("/dev/x-y", "device"), "dev-x\\x2dy.device")
        self.assertEqual(
            engine.path_unit_name("/dev//dri/./a b", "device"), "dev-dri-a\\x20b.device"
        )
        self.assertEqual(engine.path_unit_name("/.hidden", "device"), "\\x2ehidden.device")
        self.assertEqual(engine.path_unit_name("/", "device"), "-.device")
        self.assertEqual(engine.device_units(["/dev/dri/renderD128", "/dev/dri/renderD129"]),
                         [UNIT, "dev-dri-renderD129.device"])  # fmt: skip
        self.assertEqual(
            engine.device_wait_path(UNIT),
            f"/etc/systemd/system/{UNIT}.d/{defaults.DEVICE_WAIT_DROPIN}",
        )


class RendersTest(unittest.TestCase):
    def body(self, text: str) -> list[str]:
        return [line for line in text.splitlines() if line and not line.startswith("#")]

    def test_the_rule_names_no_node(self) -> None:
        # "engine/symbiont-render.rules.tmpl"
        self.assertEqual(
            self.body(engine.render_render_rule()),
            ['SUBSYSTEM=="drm", KERNEL=="renderD[0-9]*", TAG+="systemd"'],
        )
        self.assertEqual(defaults.RENDER_RULE_FILE, "/etc/udev/rules.d/72-symbiont-render.rules")

    def test_the_drop_in_has_no_limit(self) -> None:
        # "engine/device-wait.conf.tmpl"
        self.assertEqual(
            self.body(engine.render_device_wait()), ["[Unit]", "JobRunningTimeoutSec=infinity"]
        )

    def unit_text(self, nodes, settings=None, backend="vulkan") -> dict[str, str]:
        servers = {k: e for k in ("embed", "rerank") for e in manifest.load() if e.role == k}
        rendered = engine.render_units(backend, nodes, servers, settings)
        return {path.rsplit("/", 1)[-1]: text for path, (text, _m) in rendered.items()}

    def test_the_router_alone_orders_itself_after_each_node(self) -> None:
        units = self.unit_text(["/dev/dri/renderD128", "/dev/dri/renderD129"])
        router = units[defaults.ENGINE_UNIT].splitlines()
        at = router.index("After=local-fs.target")
        self.assertEqual(
            router[at + 1 : at + 5],
            [f"Requires={UNIT}", f"After={UNIT}", "Requires=dev-dri-renderD129.device",
             "After=dev-dri-renderD129.device"],
        )  # fmt: skip
        for name in (defaults.ENGINE_EMBED_UNIT, defaults.ENGINE_RERANK_UNIT):
            self.assertNotIn(".device", units[name], name)

    def test_no_node_and_t06s_units_name_no_device_unit(self) -> None:
        self.assertNotIn("Requires=", self.unit_text([])[defaults.ENGINE_UNIT])
        self.assertNotIn(
            "Requires=",
            self.unit_text(["/dev/dri/renderD128"], backend="cpu")[defaults.ENGINE_UNIT],
        )
        t06 = self.unit_text(["/dev/dri/renderD128"], engine.T06_UNITS)[defaults.ENGINE_UNIT]
        self.assertNotIn("Requires=", t06)
        self.assertEqual(engine.T06_UNITS.device_order(["/dev/dri/renderD128"]), "")


class RenderNodeStepTest(PhaseCase):
    def unit(self) -> str:
        """The device unit of the fake box's render node (its path under the test's root)."""
        return engine.device_units([str(self.root / "dev" / "dri" / "renderD128")])[0]

    def calls(self, word: str) -> list[int]:
        return [i for i, c in enumerate(self.box.calls) if word in " ".join(c)]

    def test_the_rule_and_the_drop_in_then_udev_then_the_router(self) -> None:
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        self.assertEqual(
            self.path(defaults.RENDER_RULE_FILE).read_text(), engine.render_render_rule()
        )
        unit = self.unit()
        self.assertEqual(
            self.path(engine.device_wait_path(unit)).read_text(), engine.render_device_wait()
        )
        reload_, trigger = self.calls("udevadm control --reload"), self.calls("udevadm trigger")
        self.assertEqual(len(reload_), 1)
        self.assertEqual(
            self.box.calls[trigger[0]],
            ("udevadm", "trigger", "--action=change", "--subsystem-match=drm",
             "--sysname-match=renderD*", "--settle"),
        )  # fmt: skip
        first_reload = self.calls("systemctl daemon-reload")[0]
        start = self.calls("systemctl enable --now")[0]
        self.assertLess(first_reload, reload_[0])
        self.assertLess(reload_[0], trigger[0])
        self.assertLess(trigger[0], start)
        step = [e for e in evs if e["step"] == "render-node" and e["status"] == "done"][-1]
        self.assertEqual(step["data"]["device_units"], [unit])
        self.assertEqual(step["data"]["states"][unit]["JobRunningTimeoutUSec"], "infinity")
        self.assertIn("udev_trigger_s", step["data"])  # its first measurement (R36)
        reports = [e["msg"] for e in evs if e["step"] == "render-node" and e["status"] == "running"]
        self.assertTrue(any("not measured" in m for m in reports), reports)
        self.assertEqual(evs[-1]["data"]["render_node"]["device_units"], [unit])

    def test_a_further_run_is_in_place_and_triggers_nothing(self) -> None:
        self.assertTrue(self.run_once()[0])
        ctx, _ = self.context()
        self.assertTrue(EnginePhase(ctx).check())
        self.path(defaults.RENDER_RULE_FILE).write_text("# changed\n")
        ctx, _ = self.context()
        self.assertFalse(EnginePhase(ctx).check())

    def test_check_needs_the_drop_in(self) -> None:
        self.assertTrue(self.run_once()[0])
        self.path(engine.device_wait_path(self.unit())).unlink()
        ctx, _ = self.context()
        self.assertFalse(EnginePhase(ctx).check())

    def test_a_node_that_never_comes_fails_nothing_and_the_start_names_its_unit(self) -> None:
        # R38 on the fake runner alone: the device unit stays inactive; the router's start waits
        # for it (no limit) and its report names the unit
        whats: list[str] = []
        real = waits.watch

        def watch(call, **kw):
            whats.append(kw["what"])
            return real(call, **kw)

        original = self.box.handle

        def handle(argv, kwargs):
            if argv[0] == "udevadm":
                return ""  # the trigger tags nothing: the node never came
            return original(argv, kwargs)

        with (
            mock.patch.object(self.box, "handle", handle),
            mock.patch.object(waits, "watch", watch),
        ):
            ok, evs, _ = self.run_once()
        step = [e for e in evs if e["step"] == "render-node" and e["status"] == "done"]
        self.assertTrue(step, evs[-1])
        self.assertIn("not active yet", step[-1]["msg"])
        want = f"{defaults.ENGINE_UNIT} starts after {self.unit()}"
        self.assertTrue(any(w == want for w in whats), whats)
        self.assertFalse(ok)  # the fake start returns at once; verify then finds the unit inactive
        self.assertEqual(evs[-1]["step"], "verify")


class UnmeasuredReportTest(unittest.TestCase):
    def test_the_text_of_a_step_with_no_measured_duration(self) -> None:
        seen: list[str] = []
        waits.watch(
            lambda: 1,
            what="x",
            measured_s=None,
            report=lambda m, d: seen.append(m),
            monotonic=lambda: 0.0,
            wait=lambda e, s: e.wait(1),
            unmeasured="x: not measured",
        )
        self.assertEqual(seen, ["x: not measured"])
        seen.clear()
        waits.watch(lambda: 1, what="y", measured_s=None, report=lambda m, d: seen.append(m),
                    monotonic=lambda: 0.0, wait=lambda e, s: e.wait(1))  # fmt: skip
        self.assertIn("no record holds a measured duration", seen[0])


if __name__ == "__main__":
    unittest.main()
