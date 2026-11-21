"""The namespace probe once phase 06 puts proxy sockets on the bridge gateway addresses (D68).

An engine port accepted at loopback or at a bridge's gateway goes through a proxy socket; at the
LAN or another address of the box it is a finding; every proxy of a role, the bridges' included,
runs in its engine's namespace or not at all.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from symbiont_install import defaults, engine
from tests.helpers import CallRecorder, phase_host
from tests.test_engine import TCP6_HEADER, TCP_HEADER, tcp_line

LAN = "198.51.100.0/24"
VAULT_GW, STUDIO_GW = engine.bridge_gateways()["vault"], engine.bridge_gateways()["studio"]
BRIDGE_PROXY = f"{defaults.ENGINE_BRIDGE_PROXIES['vault']['chat']}.service"


class BridgeBox(CallRecorder):
    def __init__(self, units) -> None:
        super().__init__()
        self.units = units

    def handle(self, argv, kwargs):
        if argv[:2] == ("systemctl", "show"):
            pid, group = self.units.get(argv[5], (0, ""))
            return str(pid) if argv[3] == "MainPID" else group
        if argv == ("ip", "-j", "addr"):
            return json.dumps(
                [
                    {"ifname": "lo", "addr_info": [{"local": "127.0.0.1"}, {"local": "::1"}]},
                    {"ifname": "lan0", "addr_info": [{"local": "198.51.100.1"}]},
                    {"ifname": "wan0", "addr_info": [{"local": "192.0.2.10"}]},
                    {"ifname": defaults.VM_BRIDGES["vault"], "addr_info": [{"local": VAULT_GW}]},
                    {"ifname": defaults.VM_BRIDGES["studio"], "addr_info": [{"local": STUDIO_GW}]},
                ]
            )
        raise AssertionError(argv)


class BridgeProbeTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.box = BridgeBox(
            {
                "symbiont-llm.service": (100, "/system.slice/symbiont-llm.service"),
                "symbiont-llm-proxy-chat.service": (200, "/system.slice/proxy.service"),
                BRIDGE_PROXY: (300, "/system.slice/bridge-proxy.service"),
            }
        )
        # the proxy sockets: loopback (phase 04) and both gateways (phase 06)
        self.accept = {("127.0.0.1", 8081), (VAULT_GW, 8081), (STUDIO_GW, 8081)}
        self.host = phase_host(
            self.root, self.box, connect=lambda host, port, timeout: (host, port) in self.accept
        )
        for pid, link in (
            ("self", "net:[1]"),
            (100, "net:[2]"),
            (200, "net:[2]"),
            (300, "net:[2]"),
        ):
            self.netns(pid, link)
        group = self.root / "sys" / "fs" / "cgroup" / "system.slice" / "symbiont-llm.service"
        group.mkdir(parents=True)
        (group / "cgroup.procs").write_text("100\n")
        proc = self.root / "proc" / "100"
        (proc / "fd").mkdir(parents=True)
        os.symlink("socket:[7001]", proc / "fd" / "3")
        (proc / "comm").write_text("llama-server\n")
        (proc / "net").mkdir()
        (proc / "net" / "tcp").write_text(
            TCP_HEADER + "\n" + tcp_line(0, "0100007F:1F91", 7001) + "\n"
        )
        (proc / "net" / "tcp6").write_text(TCP6_HEADER + "\n")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def netns(self, pid, link: str) -> None:
        ns = self.root / "proc" / str(pid) / "ns"
        ns.mkdir(parents=True, exist_ok=True)
        if (ns / "net").is_symlink():
            (ns / "net").unlink()
        os.symlink(link, ns / "net")

    def test_the_gateways_are_through_the_proxy_in_the_bridge_scope(self) -> None:
        report = engine.probe(self.host, self.box, ["chat"], LAN)
        self.assertTrue(report["ok"], report)
        port = report["units"][0]["listeners"][0]
        self.assertEqual(port["from_host"]["bridge"], {"through the proxy": 2})
        self.assertEqual(port["from_host"]["loopback"], {"through the proxy": 1, "refused": 1})
        self.assertEqual(port["from_host"]["lan"], {"refused": 1})
        self.assertEqual(report["units"][0]["bridge_proxy_netns"][BRIDGE_PROXY], "net:[2]")
        text = json.dumps(report)
        for address in (VAULT_GW, STUDIO_GW, "198.51.100.1", "192.0.2.10"):
            self.assertNotIn(address, text)

    def test_an_engine_port_accepted_on_the_lan_address_fails(self) -> None:
        self.accept.add(("198.51.100.1", 8081))
        report = engine.probe(self.host, self.box, ["chat"], LAN)
        self.assertFalse(report["ok"])
        self.assertEqual(
            report["accepted"], [{"unit": "symbiont-llm.service", "port": 8081, "scope": "lan"}]
        )

    def test_a_bridge_proxy_outside_its_engines_namespace_fails(self) -> None:
        self.netns(300, "net:[1]")
        report = engine.probe(self.host, self.box, ["chat"], LAN)
        self.assertFalse(report["namespaces_ok"])
        self.assertFalse(report["ok"])

    def test_gateways_and_scopes(self) -> None:
        self.assertEqual(engine.scope(VAULT_GW, LAN), "bridge")
        self.assertEqual(engine.scope(STUDIO_GW, LAN), "bridge")
        self.assertEqual(engine.scope("192.0.2.10", LAN), "other")
        self.assertEqual(
            engine.bridge_proxies("embed"),
            [f"{defaults.ENGINE_BRIDGE_PROXIES[k]['embed']}.service" for k in ("vault", "studio")],
        )


if __name__ == "__main__":
    unittest.main()
