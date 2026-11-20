"""Phase 02, network, against a fake box (no subprocess, no network; an injected clock, D62)."""

from __future__ import annotations

import copy
import json
import os
import re
import tempfile
import unittest
from pathlib import Path

from symbiont_install import defaults, network
from symbiont_install.config import parse_config, yaml_quoted
from symbiont_install.phases.base import run_phase
from symbiont_install.phases.p02_network import NetworkPhase, lan_dropin
from symbiont_install.progress import Redactor
from symbiont_install.state import StateStore
from tests.helpers import CallRecorder, FakeClock, events, phase_context
from tests.test_config import MINIMAL

LAN, WAN, ADAPTER = "enp170s0", "enp171s0", "wlx00005e005303"
ADAPTER_MAC = "00:00:5e:00:53:03"
# G38 characters in both Wi-Fi values; the psk holds a quote, which the YAML escapes.
SSID = 'Lab "Net" ü'
PSK = 'dummy "psk" phrase'
BASE = defaults.LAN_SUBNET.rsplit(".", 1)[0]
LAN_ADDR = f"{BASE}.1"


def route_line(iface: str, metric: int) -> str:
    return f"{iface}\t00000000\t010200C0\t0003\t0\t0\t{metric}\t00000000\t0\t0\t0"


class FakeNetBox(CallRecorder):
    """Interfaces in a fake sysfs, routes in a fake /proc/net/route, units, files, the tools."""

    def __init__(self, root: Path, log_tail=None) -> None:
        super().__init__()
        self.root = root
        self.log_tail = log_tail
        self.packages: set[str] = set()
        self.units = {
            "systemd-resolved.service": {"active": "active", "enabled": "enabled"},
        }
        self.addresses: dict[str, list[str]] = {}
        self.immutable: set[str] = set()
        self.nft_loaded = False
        self.reject: dict[str, str] = {}  # tool -> stderr of its refusal
        self.lan_default_route = False  # R1: a route on the LAN at metric 0 after an apply
        self.wifi_joins = True
        # udevd's link files as of its last reload: an add event applies these, not the ones on
        # disk (the K9, run/02-wifi of T03); udevadm test-builtin reads the disk
        self.udevd_has_link = False
        self.scratch_seen: list[Path] = []
        self.net = root / "sys" / "class" / "net"
        self.net.mkdir(parents=True, exist_ok=True)
        for i, name in enumerate((LAN, WAN)):
            self.add_nic(name, "pci", "r8169", f"00:00:5e:00:53:0{i + 1}", carrier=True)
        self.add_nic("lo", None, None, "00:00:00:00:00:00", carrier=True, kind=772)
        self.routes = [(100, WAN)]
        self.write_routes()
        # The Ubuntu installer's netplan file and the resolv.conf symlink of a fresh box.
        netplan = root / "etc" / "netplan"
        netplan.mkdir(parents=True, exist_ok=True)
        (netplan / "50-cloud-init.yaml").write_text("network: {version: 2}\n")
        (root / "etc" / "cloud" / "cloud.cfg.d").mkdir(parents=True, exist_ok=True)
        os.symlink("../run/systemd/resolve/stub-resolv.conf", root / "etc" / "resolv.conf")

    # -- the fake system --

    def add_nic(self, name, bus, driver, mac, *, carrier, kind=1, wireless=False) -> None:
        dev = self.root / "sys" / "devices" / name
        iface = dev / "net" / name
        iface.mkdir(parents=True, exist_ok=True)
        for key, value in (("type", kind), ("address", mac), ("carrier", int(carrier))):
            (iface / key).write_text(f"{value}\n")
        if wireless:
            (iface / "wireless").mkdir(exist_ok=True)
        if bus:
            os.symlink(os.path.relpath(dev, iface), iface / "device")
            busdir = self.root / "sys" / "bus" / bus / "drivers" / driver
            busdir.mkdir(parents=True, exist_ok=True)
            os.symlink(os.path.relpath(self.root / "sys" / "bus" / bus, dev), dev / "subsystem")
            os.symlink(os.path.relpath(busdir, dev), dev / "driver")
        os.symlink(os.path.relpath(iface, self.net), self.net / name)

    def plug_adapter(self, name: str = ADAPTER) -> None:
        self.add_nic(name, "usb", "mt7921u", ADAPTER_MAC, carrier=False, wireless=True)

    def unplug(self, name: str) -> None:
        (self.net / name).unlink()

    def set_carrier(self, name: str, on: bool) -> None:
        (self.net / name / "carrier").write_text(f"{int(on)}\n")

    def carrier(self, name: str) -> bool:
        return (self.net / name / "carrier").read_text().strip() == "1"

    def write_routes(self) -> None:
        header = "Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\tMask\tMTU\tWindow\tIRTT"
        lines = [header] + [route_line(i, m) for m, i in self.routes]
        (self.root / "proc" / "net").mkdir(parents=True, exist_ok=True)
        (self.root / "proc" / "net" / "route").write_text("\n".join(lines) + "\n")

    def netplan_files(self) -> dict:
        out = {}
        for f in (self.root / "etc" / "netplan").glob("*.yaml"):
            out[f.name] = f.read_text()
        return out

    def apply_netplan(self) -> None:
        texts = self.netplan_files().values()
        joined = "\n".join(texts)
        self.addresses = {}
        self.routes = []
        if f"    {LAN}:" in joined and f"{LAN_ADDR}/24" in joined:
            self.addresses[LAN] = [LAN_ADDR]
            if self.lan_default_route:
                self.routes.append((0, LAN))
        for name in (WAN, LAN):
            block = re.search(rf"    {name}:\n((?:      .*\n)+)", joined)
            cabled = (self.net / name).exists() and self.carrier(name)
            if block and "dhcp4: true" in block.group(1) and cabled:
                self.routes.append((100, name))
        if (
            "  wifis:" in joined
            and (self.net / defaults.WIFI_IFACE_NAME).exists()
            and self.wifi_joins
        ):
            self.routes.append((600, defaults.WIFI_IFACE_NAME))
        self.routes.sort()
        self.write_routes()

    # -- commands --

    def handle(self, argv, kwargs):
        result = self._handle(argv)
        if self.log_tail is not None:  # as the real Runner does
            text = result.stdout + result.stderr if not isinstance(result, str) else result
            self.log_tail.add(text)
        return result

    def _unit(self, name: str) -> dict:
        name = name if name.endswith(".service") else f"{name}.service"
        return self.units.setdefault(name, {"active": "inactive", "enabled": "disabled"})

    def _handle(self, argv):
        cmd = argv[0]
        if cmd == "dpkg-query":
            names = argv[4:]
            lines = [f"{n}\t1.0\tii " for n in names if n in self.packages]
            return self.result(argv, 0 if len(lines) == len(names) else 1, "\n".join(lines))
        if argv[:2] == ("apt-get", "-s"):
            names = [a for a in argv[3:] if a not in self.packages]
            lines = [f"Inst {n} (1.0 Ubuntu:24.04/noble [amd64])" for n in names]
            lines.append(
                f"0 upgraded, {len(names)} newly installed, 0 to remove and 0 not upgraded."
            )
            return "\n".join(lines) + "\n"
        if argv[:2] == ("apt-get", "-y"):
            self.packages.update(a for a in argv if a in ("dnsmasq", "unbound", "nftables"))
            for unit in ("dnsmasq", "unbound"):
                self._unit(unit)["active"] = "active"
            return ""
        if argv[:2] == ("netplan", "generate"):
            scratch = Path(argv[3])
            self.scratch_seen.append(scratch)
            texts = "".join(p.read_text() for p in (scratch / "etc" / "netplan").glob("*.yaml"))
            if "wifis:" in texts:  # netplan writes the wpa file into the root it generates
                wpa = scratch / "run" / "netplan" / "wpa-symwifi0.conf"
                wpa.parent.mkdir(parents=True, exist_ok=True)
                wpa.write_text(f'network={{\n  ssid="{SSID}"\n  psk="{PSK}"\n}}\n')
            if "netplan" in self.reject:
                return self.result(argv, 1, "", self.reject["netplan"])
            return ""
        if argv[:2] == ("netplan", "apply"):
            self.apply_netplan()
            return ""
        for tool in ("dnsmasq", "unbound-checkconf"):
            if cmd == tool:
                if tool in self.reject:
                    return self.result(argv, 1, "", self.reject[tool])
                return "syntax check OK.\n"
        if cmd == "nft":
            if argv[1] == "-c":
                return self.result(argv, 1, "", self.reject["nft"]) if "nft" in self.reject else ""
            if argv[1] == "-f":
                self.nft_loaded = True
                return ""
            if argv[1] == "list":
                return self.result(argv, 0 if self.nft_loaded else 1, "table inet symbiont {}\n")
        if cmd == "systemctl":
            verb, unit = argv[1], argv[-1]
            if verb == "daemon-reload":
                return ""
            u = self._unit(unit)
            if verb == "is-active":
                return self.result(argv, 0 if u["active"] == "active" else 3, u["active"] + "\n")
            if verb == "is-enabled":
                return self.result(argv, 0 if u["enabled"] == "enabled" else 1, u["enabled"] + "\n")
            if verb == "enable":
                u["enabled"] = "enabled"
                if "--now" in argv:
                    u["active"] = "active"
            elif verb == "restart":
                u["active"] = "active"
            elif verb == "disable":
                u.update(enabled="disabled", active="inactive")
            elif verb == "mask":
                u["enabled"] = "masked"
            return ""
        if cmd == "udevadm":
            if argv[1] == "test-builtin":
                link = self.root / "etc" / "systemd" / "network" / defaults.WIFI_LINK
                return (
                    f"ID_NET_LINK_FILE=/etc/systemd/network/{defaults.WIFI_LINK}\n"
                    if link.exists()
                    else ""
                )
            if argv[1:3] == ("control", "--reload"):
                link = self.root / "etc" / "systemd" / "network" / defaults.WIFI_LINK
                self.udevd_has_link = link.exists()
                return ""
            if argv[1] == "trigger":
                old = Path(argv[-1]).name
                if not self.udevd_has_link:
                    return ""  # handled with the old link files: the name stays
                target = os.readlink(self.net / old)
                (self.net / old).unlink()
                os.symlink(target, self.net / defaults.WIFI_IFACE_NAME)
                return ""
        if argv[:3] == ("ip", "link", "set"):
            return ""
        if argv[:3] == ("ip", "-j", "addr"):
            name = argv[-1]
            if not (self.net / name).exists():
                return self.result(argv, 1, "", f'Device "{name}" does not exist.')
            info = [
                {"family": "inet", "local": a, "prefixlen": 24}
                for a in self.addresses.get(name, [])
            ]
            return json.dumps([{"ifname": name, "addr_info": info}])
        if cmd == "lsattr":
            flag = (
                "----i---------e-------" if argv[-1] in self.immutable else "--------------e-------"
            )
            return f"{flag} {argv[-1]}\n"
        if cmd == "chattr":
            (self.immutable.add if argv[1] == "+i" else self.immutable.discard)(argv[2])
            return ""
        if argv[:3] == ("networkctl", "--no-pager", "cat"):
            dropin = self.root / lan_dropin(argv[3][1:]).lstrip("/")
            return dropin.read_text() if dropin.exists() else ""
        if argv[:2] == ("getent", "ahostsv4"):
            return "140.82.121.4    STREAM github.com\n"
        raise AssertionError(f"unexpected command {argv}")


class Phase02Test(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.clock = FakeClock()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def config(self, wifi: bool = False):
        data = copy.deepcopy(MINIMAL)
        if wifi:
            data["wifi"] = {"ssid": SSID, "psk": PSK}
        return parse_config(data)

    def new_box(self) -> FakeNetBox:
        return FakeNetBox(self.root)

    def run02(self, box, *, wifi=False, dry_run=False, redactor=None):
        cfg = self.config(wifi)
        ctx, out = phase_context(self.root, box, config=cfg, dry_run=dry_run, clock=self.clock)
        if redactor is not None:
            ctx.emitter._redact = redactor
            ctx.log_tail._redact = redactor
            box.log_tail = ctx.log_tail
        ok = run_phase(NetworkPhase(ctx), ctx)
        return ok, events(out), ctx

    def etc(self, rel: str) -> Path:
        return self.root / rel.lstrip("/")

    def test_cabled_run_order_files_and_check_after(self) -> None:
        box = self.new_box()
        ok, evs, ctx = self.run02(box)
        self.assertTrue(ok, evs[-1])
        steps = [e["step"] for e in evs if e["status"] == "running" and e["step"]]
        self.assertEqual(
            steps,
            ["roles", "packages", "checks", "firewall", "wifi-link", "netplan", "resolver"]
            + ["dnsmasq", "roles-file"],
        )
        roles = network.read_roles(ctx.state_dir)
        self.assertEqual((roles["lan"], roles["wan"], roles["wan_kind"]), (LAN, WAN, "ethernet"))
        self.assertEqual(box.packages, {"dnsmasq", "unbound", "nftables"})
        backup = self.etc(defaults.NETWORK_BACKUP_DIR) / "50-cloud-init.yaml"
        self.assertTrue(backup.exists())
        self.assertEqual(
            sorted(box.netplan_files()), ["60-symbiont-lan.yaml", "60-symbiont-wan.yaml"]
        )
        self.assertTrue(self.etc(lan_dropin(LAN)).exists())
        self.assertTrue(self.etc(defaults.CLOUD_INIT_NET_CFG).exists())
        self.assertFalse(self.etc(f"{defaults.NETWORKD_DIR}/{defaults.WIFI_LINK}").exists())
        self.assertEqual(box.units["systemd-resolved.service"]["enabled"], "masked")
        self.assertIn(str(self.etc(defaults.RESOLV_CONF)), box.immutable)
        self.assertEqual(
            oct(self.etc("/etc/netplan/60-symbiont-wan.yaml").stat().st_mode & 0o777), "0o600"
        )
        self.assertEqual(evs[-1]["data"]["roles"]["wan"], WAN)
        ctx2, _ = phase_context(self.root, box, config=self.config(), clock=self.clock)
        self.assertTrue(NetworkPhase(ctx2).check())

    def test_the_firewall_loads_before_the_network_changes(self) -> None:
        box = self.new_box()
        self.run02(box)
        order = [c[:2] for c in box.calls if c[:2] in (("nft", "-f"), ("netplan", "apply"))]
        self.assertEqual(order, [("nft", "-f"), ("netplan", "apply")])

    def test_second_run_changes_nothing(self) -> None:
        box = self.new_box()
        self.run02(box)
        before = len(box.calls)
        ok, evs, _ = self.run02(box)
        self.assertTrue(ok)
        self.assertEqual(evs[-1]["msg"], "already in place, nothing to do")
        new = box.calls[before:]
        changing = [
            c for c in new if c[:2] in (("netplan", "apply"), ("nft", "-f"), ("apt-get", "-y"))
        ]
        self.assertEqual(changing, [])

    def test_g12_flag_cleared_before_a_rewrite(self) -> None:
        box = self.new_box()
        self.run02(box)
        resolv = self.etc(defaults.RESOLV_CONF)
        resolv.write_text("nameserver 192.0.2.1\n")  # rewritten by someone, still immutable
        before = len(box.calls)
        self.run02(box)
        chattr = [c[1] for c in box.calls[before:] if c[0] == "chattr"]
        self.assertEqual(chattr, ["-i", "+i"])
        self.assertIn("nameserver 127.0.0.1", resolv.read_text())
        # On the fresh box resolv.conf was a symlink: no -i, only +i.
        self.assertTrue(resolv.exists() and not resolv.is_symlink())

    def test_switch_to_wifi_and_back_to_the_cable(self) -> None:
        box = self.new_box()
        self.run02(box)
        # Max pulls the WAN cable and plugs the adapter in.
        box.set_carrier(WAN, False)
        box.routes = []
        box.write_routes()
        box.plug_adapter()
        ok, evs, ctx = self.run02(box, wifi=True)
        self.assertTrue(ok, evs[-1])
        roles = network.read_roles(ctx.state_dir)
        self.assertEqual((roles["lan"], roles["wan"], roles["wan_kind"]), (LAN, "symwifi0", "wifi"))
        # udevd reloads after the .link file is in place and before the add event
        udev = box.ran("udevadm")
        self.assertEqual([c[1] for c in udev], ["test-builtin", "control", "trigger"])
        self.assertEqual(udev[1], ("udevadm", "control", "--reload"))
        self.assertTrue(box.udevd_has_link)
        trigger = box.ran("udevadm", "trigger")
        self.assertEqual(
            trigger,
            [
                (
                    "udevadm",
                    "trigger",
                    "--action=add",
                    "--settle",
                    str(self.root / "sys/class/net" / ADAPTER),
                )
            ],
        )
        wan_file = box.netplan_files()["60-symbiont-wan.yaml"]
        self.assertIn("wifis:", wan_file)
        self.assertNotIn("ethernets:", wan_file)
        nft = self.etc(defaults.NFTABLES_CONF).read_text()
        self.assertIn('oifname "symwifi0"', nft)
        self.assertNotIn(WAN, nft)
        self.assertIn("except-interface=symwifi0", self.etc(defaults.DNSMASQ_CONF).read_text())
        self.assertTrue(self.etc(f"{defaults.NETWORKD_DIR}/{defaults.WIFI_LINK}").exists())
        text = json.dumps(evs)
        self.assertNotIn("Lab", text)
        self.assertNotIn("psk", text.replace('"packages"', ""))
        # Back: cable in, adapter out, wifi dropped.
        box.unplug("symwifi0")
        box.set_carrier(WAN, True)
        box.routes = []
        box.write_routes()
        ok, evs, ctx = self.run02(box)
        self.assertTrue(ok, evs[-1])
        roles = network.read_roles(ctx.state_dir)
        self.assertEqual((roles["wan"], roles["wan_kind"]), (WAN, "ethernet"))
        self.assertFalse(self.etc(f"{defaults.NETWORKD_DIR}/{defaults.WIFI_LINK}").exists())
        self.assertIn("ethernets:", box.netplan_files()["60-symbiont-wan.yaml"])

    def test_a_rejected_file_stops_the_phase_and_changes_nothing(self) -> None:
        box = self.new_box()
        box.reject["dnsmasq"] = "dnsmasq: bad option at line 7 of symbiont.conf"
        ok, evs, _ = self.run02(box)
        self.assertFalse(ok)
        self.assertEqual(evs[-1]["step"], "checks")
        self.assertIn("bad option at line 7", evs[-1]["msg"])
        self.assertIn("nothing was changed", evs[-1]["msg"])
        self.assertEqual(sorted(box.netplan_files()), ["50-cloud-init.yaml"])
        self.assertTrue(self.etc(defaults.RESOLV_CONF).is_symlink())
        self.assertFalse(box.nft_loaded)
        self.assertFalse(self.etc(defaults.DNSMASQ_CONF).exists())
        self.assertTrue(box.scratch_seen)
        self.assertFalse(any(p.exists() for p in box.scratch_seen))

    def test_the_lan_file_is_checked_alone_first(self) -> None:
        box = self.new_box()
        self.run02(box)
        generated = box.ran("netplan", "generate")
        self.assertEqual(len(generated), 2)

    def test_wifi_values_never_reach_events_log_or_state(self) -> None:
        box = self.new_box()
        box.set_carrier(WAN, False)
        box.routes = []
        box.write_routes()
        box.plug_adapter()
        (self.root / "var/lib/symbiont").mkdir(parents=True, exist_ok=True)
        network.write_roles(self.root / "var/lib/symbiont", network.Roles(LAN, WAN, "ethernet"))
        escaped = yaml_quoted(PSK)[1:-1]
        box.reject["netplan"] = (
            f'Error in network definition: "{SSID}" password {escaped} and {PSK}'
        )
        cfg = self.config(wifi=True)
        redactor = Redactor(cfg.secrets(), words=cfg.redacted_words())
        ok, evs, ctx = self.run02(box, wifi=True, redactor=redactor)
        self.assertFalse(ok)
        self.assertEqual(evs[-1]["step"], "checks")
        state = (ctx.state_dir / defaults.STATE_FILE).read_text()
        tail = "\n".join(ctx.log_tail.lines())
        for text in (json.dumps(evs, ensure_ascii=False), state, tail):
            for value in (SSID, PSK, escaped, yaml_quoted(SSID)[1:-1]):
                self.assertNotIn(value, text)
        self.assertIn("[redacted]", evs[-1]["msg"])
        # R8: the scratch directory with netplan's wpa file is gone after a failed check.
        self.assertFalse(any(p.exists() for p in box.scratch_seen))

    def test_a_default_route_on_the_lan_fails_the_phase(self) -> None:
        box = self.new_box()
        box.lan_default_route = True
        ok, evs, _ = self.run02(box)
        self.assertFalse(ok)
        self.assertEqual(evs[-1]["step"], "netplan")
        self.assertIn(f"no default route on {WAN}", evs[-1]["msg"])
        self.assertEqual(sum(self.clock.slept), defaults.NETWORK_SETTLE_TIMEOUT_S)

    def test_d40_notice_with_a_wired_wan_and_an_adapter(self) -> None:
        box = self.new_box()
        box.plug_adapter()
        ok, evs, _ = self.run02(box, wifi=True)
        self.assertTrue(ok, evs[-1])
        notices = [e for e in evs if e["status"] == "warning" and "D40" in e["msg"]]
        self.assertEqual(len(notices), 1)
        self.assertTrue(self.etc(f"{defaults.NETWORKD_DIR}/{defaults.WIFI_LINK}").exists())
        self.assertFalse(box.ran("udevadm", "trigger"))
        self.assertNotIn("wifis:", box.netplan_files()["60-symbiont-wan.yaml"])

    def test_ambiguous_roles_stop_before_any_change(self) -> None:
        box = self.new_box()
        box.routes = []
        box.write_routes()
        ok, evs, _ = self.run02(box)
        self.assertFalse(ok)
        self.assertEqual(evs[-1]["step"], "roles")
        self.assertIn(f"{LAN}, {WAN}", evs[-1]["msg"])
        self.assertFalse(box.ran("apt-get", "-y"))

    def test_dry_run_writes_nothing(self) -> None:
        box = self.new_box()
        ok, evs, ctx = self.run02(box, dry_run=True)
        self.assertTrue(ok, evs[-1])
        self.assertEqual(sorted(box.netplan_files()), ["50-cloud-init.yaml"])
        self.assertFalse(box.ran("apt-get", "-y"))
        self.assertFalse(box.ran("netplan"))
        self.assertFalse(ctx.state_dir.exists())

    def test_failed_state_names_the_step(self) -> None:
        box = self.new_box()
        box.reject["nft"] = "Error: syntax error"
        ok, _, ctx = self.run02(box)
        self.assertFalse(ok)
        self.assertEqual(StateStore(ctx.state_dir).phase("02_network")["failed_step"], "checks")


if __name__ == "__main__":
    unittest.main()
