"""Phase 08 against a fake runner and a fake web (D83): two socket proxies, no rule."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from symbiont_install import defaults, engine, files, network, stacks
from symbiont_install.config import parse_config
from symbiont_install.phases.base import run_phase
from symbiont_install.phases.p08_portforward import PortforwardPhase, all_units, render_units
from tests.helpers import CallRecorder, FakeResponse, FakeWeb, events, phase_context
from tests.test_config import MINIMAL


class UnitBox(CallRecorder):
    def __init__(self) -> None:
        super().__init__()
        self.enabled: set[str] = set()
        self.active: set[str] = set()
        self.verify_out = ""

    def handle(self, argv, kwargs):
        if argv[0] == "systemd-analyze":
            return self.result(argv, 0, "", self.verify_out)
        if argv[:2] == ("systemctl", "is-enabled"):
            return self.result(
                argv,
                0 if argv[2] in self.enabled else 1,
                "enabled" if argv[2] in self.enabled else "disabled",
            )
        if argv[:2] == ("systemctl", "is-active"):
            return self.result(
                argv,
                0 if argv[2] in self.active else 3,
                "active" if argv[2] in self.active else "inactive",
            )
        if argv[:3] == ("systemctl", "enable", "--now"):
            self.enabled.update(argv[3:])
            self.active.update(argv[3:])
            return ""
        if argv[:2] == ("systemctl", "stop"):
            self.active.difference_update(argv[2:])
            return ""
        if argv[:3] == ("systemctl", "disable", "--now"):
            self.enabled.difference_update(argv[3:])
            self.active.difference_update(argv[3:])
            return ""
        if argv[:2] == ("systemctl", "daemon-reload"):
            return ""
        raise NotImplementedError(argv)


def nginx_challenge(entry):
    return FakeResponse(401, b"", {"WWW-Authenticate": 'Basic realm="SymbiontOS"'})


class PhaseTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.box = UnitBox()
        self.web = FakeWeb({"*": nginx_challenge})
        self.config = parse_config(MINIMAL)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_once(self, config=None, dry_run=False):
        ctx, out = phase_context(
            self.root, self.box, config=config or self.config, urlopen=self.web, dry_run=dry_run
        )
        phase = PortforwardPhase(ctx)
        return run_phase(phase, ctx), events(out), phase, ctx

    def test_two_sockets_on_the_lan_address_then_in_place(self) -> None:
        ok, evs, phase, ctx = self.run_once()
        self.assertTrue(ok, evs[-1])
        lan = network.lan_plan(self.config.lan_subnet).address
        socket = files.read(ctx.host, engine.unit_path("symbiont-port-vault.socket"))
        self.assertIn(f"ListenStream={lan}:{defaults.PORT_VAULT}", socket)
        service = files.read(ctx.host, engine.unit_path("symbiont-port-studio.service"))
        studio = stacks.instances()["studio"]
        self.assertIn(
            f"{defaults.SOCKET_PROXYD} {studio.vm.address}:{defaults.PORT_STUDIO}", service
        )
        urls = [r["url"] for r in self.web.requests]
        self.assertEqual(
            urls, [f"http://{lan}:{defaults.PORT_VAULT}/", f"http://{lan}:{defaults.PORT_STUDIO}/"]
        )
        self.assertEqual(json.loads(json.dumps(evs[-1]["data"]))["rules"], "none (D83)")
        ok, evs, *_ = self.run_once()
        self.assertTrue(ok)
        self.assertEqual(evs[-1]["msg"], "already in place, nothing to do")

    def test_another_lan_subnet_moves_the_sockets(self) -> None:
        config = parse_config(dict(MINIMAL, lan_subnet="198.51.100.0/24"))
        ok, evs, phase, ctx = self.run_once(config)
        self.assertTrue(ok, evs[-1])
        socket = files.read(ctx.host, engine.unit_path("symbiont-port-vault.socket"))
        self.assertIn("ListenStream=198.51.100.1:3000", socket)

    def test_a_running_socket_is_stopped_with_its_service_before_a_change(self) -> None:
        self.run_once()
        config = parse_config(dict(MINIMAL, lan_subnet="198.51.100.0/24"))
        n = len(self.box.calls)
        ok, *_ = self.run_once(config)
        self.assertTrue(ok)
        stops = [c for c in self.box.calls[n:] if c[:2] == ("systemctl", "stop")]
        self.assertEqual(len(stops), 2)
        self.assertEqual(
            stops[0][2:], ("symbiont-port-vault.service", "symbiont-port-vault.socket")
        )

    def test_every_unit_the_phase_can_install_is_wanted(self) -> None:
        # with LDR left out, the two pairs are all there is; none is ever stale in T06
        wanted = render_units("192.0.2.1", stacks.instances())
        self.assertIn(engine.unit_path("symbiont-port-vault.socket"), wanted)
        self.assertEqual(sorted(all_units()), sorted(wanted))

    def test_a_rejected_unit_installs_nothing(self) -> None:
        self.box.verify_out = "symbiont-port-vault.service:5: Unknown key name 'Foo'"
        ok, evs, phase, ctx = self.run_once()
        self.assertFalse(ok)
        self.assertIn("rejects the port units", evs[-1]["msg"])
        self.assertIsNone(files.read(ctx.host, engine.unit_path("symbiont-port-vault.socket")))

    def test_a_port_without_nginxs_challenge_fails_the_verify(self) -> None:
        self.web = FakeWeb({"*": lambda e: FakeResponse(200, b"open")})
        ok, evs, *_ = self.run_once()
        self.assertFalse(ok)
        self.assertEqual(evs[-1]["step"], "verify")

    def test_phase_08_renders_no_rule(self) -> None:
        ok, evs, phase, ctx = self.run_once()
        self.assertTrue(ok)
        for path in all_units():
            text = files.read(ctx.host, path) or ""
            for word in ("dnat", "masquerade", "nft ", "iptables"):
                self.assertNotIn(word, text.lower())
        parts = ctx.host.path(defaults.NFT_PARTS_DIR)
        self.assertFalse(parts.exists() and any(parts.iterdir()))
        self.assertFalse([c for c in self.box.calls if c[0] in ("nft", "iptables")])

    def test_a_dry_run_installs_nothing(self) -> None:
        ok, evs, phase, ctx = self.run_once(dry_run=True)
        self.assertTrue(ok, evs[-1])
        self.assertFalse(
            [
                c
                for c in self.box.calls
                if c[0] == "systemctl" and c[1] != "is-enabled" and c[1] != "is-active"
            ]
        )


if __name__ == "__main__":
    unittest.main()
