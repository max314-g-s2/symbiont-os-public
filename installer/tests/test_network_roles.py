"""Cable roles by function (D55, D40) and the LAN's addressing, as a table of cases."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from symbiont_install import defaults, network


def wired(name: str, carrier: bool = True) -> dict:
    return {
        "name": name,
        "type": 1,
        "physical": True,
        "wireless": False,
        "bus": "pci",
        "carrier": carrier,
        "mac": "00:00:5e:00:53:01",
    }


def usb_wifi(name: str = "wlx00005e005303") -> dict:
    return {
        "name": name,
        "type": 1,
        "physical": True,
        "wireless": True,
        "bus": "usb",
        "carrier": None,
        "mac": "00:00:5e:00:53:03",
    }


class RolesTest(unittest.TestCase):
    def test_cabled_two_ports(self) -> None:
        roles = network.resolve([wired("eth0"), wired("eth1")], [(100, "eth1")])
        self.assertEqual((roles.lan, roles.wan, roles.wan_kind), ("eth0", "eth1", "ethernet"))
        self.assertEqual(roles.decided_by, "default route")
        self.assertIsNone(roles.notice)

    def test_wifi_only_with_one_cable(self) -> None:
        # The WAN cable is out; the adapter carries the route the Ubuntu installer configured.
        nics = [wired("eth0", carrier=True), wired("eth1", carrier=False), usb_wifi()]
        roles = network.resolve(nics, [(600, "wlx00005e005303")], wifi_configured=True)
        self.assertEqual(roles.wan, defaults.WIFI_IFACE_NAME)
        self.assertEqual(roles.wan_kind, "wifi")
        self.assertEqual(roles.adapter, "wlx00005e005303")
        self.assertEqual(roles.lan, "eth0")

    def test_three_wired_ports_one_cable_besides_the_wan(self) -> None:
        nics = [wired("eth0", False), wired("eth1", True), wired("eth2", True)]
        roles = network.resolve(nics, [(100, "eth2")])
        self.assertEqual((roles.lan, roles.wan), ("eth1", "eth2"))

    def test_three_wired_ports_wifi_wan_and_one_cable(self) -> None:
        nics = [wired("eth0", False), wired("eth1", True), wired("eth2", False), usb_wifi()]
        roles = network.resolve(nics, [], wifi_configured=True)
        self.assertEqual((roles.lan, roles.wan_kind), ("eth1", "wifi"))

    def test_ambiguous_case_stops_and_names_the_ports(self) -> None:
        nics = [wired("eth0", True), wired("eth1", True), wired("eth2", False)]
        with self.assertRaises(network.RoleError) as ctx:
            network.resolve(nics, [(100, "eth2")])
        for name in ("eth0", "eth1"):
            self.assertIn(name, str(ctx.exception))
        with self.assertRaises(network.RoleError) as ctx:
            network.resolve([wired("eth0"), wired("eth1")], [])
        self.assertIn("eth0, eth1", str(ctx.exception))

    def test_names_given_in_the_config(self) -> None:
        roles = network.resolve(
            [wired("eth0"), wired("eth1")], [(100, "eth0")], lan_iface="eth0", wan_iface="eth1"
        )
        self.assertEqual((roles.lan, roles.wan, roles.decided_by), ("eth0", "eth1", "config"))
        # One name given, the other found around it.
        roles = network.resolve([wired("eth0"), wired("eth1")], [], lan_iface="eth1")
        self.assertEqual((roles.lan, roles.wan), ("eth1", "eth0"))

    def test_wired_wan_with_an_adapter_present_gives_the_d40_notice(self) -> None:
        roles = network.resolve(
            [wired("eth0"), wired("eth1"), usb_wifi()], [(100, "eth1")], wifi_configured=True
        )
        self.assertEqual((roles.wan, roles.wan_kind), ("eth1", "ethernet"))
        self.assertIn("D40", roles.notice)
        self.assertIn("unplug the adapter", roles.notice)
        self.assertEqual(roles.adapter_mac, "00:00:5e:00:53:03")

    def test_route_on_the_adapter_without_a_wifi_key_stops(self) -> None:
        with self.assertRaises(network.RoleError) as ctx:
            network.resolve(
                [wired("eth0"), wired("eth1", False), usb_wifi()], [(600, "wlx00005e005303")]
            )
        self.assertIn("no wifi key", str(ctx.exception))

    def test_two_adapters_when_wifi_is_needed_stop(self) -> None:
        nics = [wired("eth0"), wired("eth1", False), usb_wifi("wlxa"), usb_wifi("wlxb")]
        with self.assertRaises(network.RoleError) as ctx:
            network.resolve(nics, [], wifi_configured=True, kept={"lan": "eth0"})
        self.assertIn("wlxa, wlxb", str(ctx.exception))

    def test_cable_to_wifi_and_back_with_kept_roles(self) -> None:
        kept = {"lan": "eth0", "wan": "eth1", "wan_kind": "ethernet"}
        # Cable out, adapter in, wifi merged: no default route at all.
        nics = [wired("eth0"), wired("eth1", False), usb_wifi()]
        to_wifi = network.resolve(nics, [], wifi_configured=True, kept=kept)
        self.assertEqual((to_wifi.lan, to_wifi.wan, to_wifi.wan_kind), ("eth0", "symwifi0", "wifi"))
        # Cable back, adapter out, wifi dropped: the wired WAN port is not in netplan, no route.
        back = network.resolve([wired("eth0"), wired("eth1")], [], kept=to_wifi.as_dict())
        self.assertEqual((back.lan, back.wan, back.wan_kind), ("eth0", "eth1", "ethernet"))
        self.assertEqual(back.decided_by, "the wired port that is not the LAN")
        # After the rename the adapter carries the route under its stable name.
        renamed = [wired("eth0"), wired("eth1", False), usb_wifi(defaults.WIFI_IFACE_NAME)]
        again = network.resolve(
            renamed, [(600, "symwifi0")], wifi_configured=True, kept=to_wifi.as_dict()
        )
        self.assertTrue(again.same_roles(to_wifi.as_dict()))

    def test_a_default_route_on_the_lan_is_ignored(self) -> None:
        # R1 c: the initramfs's netplan file would put a route on the LAN at metric 0.
        kept = {"lan": "eth0", "wan": "eth1", "wan_kind": "ethernet"}
        roles = network.resolve(
            [wired("eth0"), wired("eth1")], [(0, "eth0"), (100, "eth1")], kept=kept
        )
        self.assertEqual((roles.lan, roles.wan), ("eth0", "eth1"))

    def test_the_lowest_metric_wins_among_the_others(self) -> None:
        nics = [wired("eth0"), wired("eth1"), wired("eth2", False)]
        roles = network.resolve(nics, [(50, "eth1"), (100, "eth0")], kept={"lan": "eth2"})
        self.assertEqual((roles.wan, roles.lan), ("eth1", "eth2"))


class LanPlanTest(unittest.TestCase):
    def test_default_subnet(self) -> None:
        plan = network.lan_plan(defaults.LAN_SUBNET)
        base = defaults.LAN_SUBNET.rsplit(".", 1)[0]
        self.assertEqual(plan.address, f"{base}.1")
        self.assertEqual(plan.cidr, f"{base}.1/24")
        self.assertEqual(plan.netmask, "255.255.255.0")
        self.assertEqual((plan.pool_first, plan.pool_last), (f"{base}.50", f"{base}.150"))

    def test_small_subnets(self) -> None:
        plan = network.lan_plan("172.20.0.0/26")
        self.assertEqual((plan.pool_first, plan.pool_last), ("172.20.0.50", "172.20.0.62"))
        for subnet in ("172.20.0.0/27", "172.20.0.0/29"):
            with self.subTest(subnet), self.assertRaises(network.LanError) as ctx:
                network.lan_plan(subnet)
            self.assertIn("/26 or larger", str(ctx.exception))


class RolesFileTest(unittest.TestCase):
    def test_write_and_read(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            roles = network.Roles(lan="eth0", wan="eth1", wan_kind="ethernet", decided_by="x")
            network.write_roles(Path(tmp), roles)
            data = network.read_roles(Path(tmp))
            self.assertTrue(roles.same_roles(data))
            self.assertEqual(data["schema_version"], 1)
            self.assertEqual(
                oct((Path(tmp) / defaults.NETWORK_FILE).stat().st_mode & 0o777), "0o600"
            )
            (Path(tmp) / defaults.NETWORK_FILE).write_text("{")
            self.assertIsNone(network.read_roles(Path(tmp)))


if __name__ == "__main__":
    unittest.main()
