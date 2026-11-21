"""Phase 02_network: the box becomes the gateway between the LAN and the WAN (Plan 4.1; T03).

Roles are found by function (``network.resolve``, D55, D40). Then, in this order:

1. ``packages``: dnsmasq (DHCP and DNS on the LAN), unbound (the recursive resolver with query
   logging), nftables (the ruleset). Installed on the first run, so a later switch to Wi-Fi needs
   no internet.
2. ``checks``: every file is checked by its tool in a scratch directory private to root and
   removed afterwards, pass or fail (``netplan generate --root-dir`` on the LAN file alone, then
   with the WAN file; ``dnsmasq --test``; ``unbound-checkconf``; ``nft -c -f``). A rejection stops
   the phase with the tool's message before any configuration changes; a broken Wi-Fi file can
   never be what leaves the LAN unconfigured (G10).
3. ``firewall``: the base ruleset, loaded before the network changes.
4. ``wifi-link``: the adapter's stable name (G8); renamed now when it is the WAN.
5. ``netplan``: the Ubuntu installer's netplan files move to the backup directory; ours (LAN,
   exactly one WAN, D40), the LAN's carrier drop-in (G13) and cloud-init's network off; apply;
   wait for the LAN address and for the default route on the WAN.
6. ``resolver``: Unbound; systemd-resolved off; ``/etc/resolv.conf`` on loopback, immutable, the
   flag cleared before any rewrite (G12).
7. ``dnsmasq``: its configuration and the drop-in that holds it back at boot until the LAN has
   its address (G10, R3).
8. ``roles``: ``network.json`` for the later phases.

The SSID and the Wi-Fi password never enter a message of this phase; the redactor masks both
in command output as well (R7 c).

Verify: the LAN address and the carrier drop-in, dnsmasq and Unbound active, a name resolves
through the local resolver, the ruleset loaded, the default route with the lowest metric on the
WAN (R1 b).

Gotchas: G8, G9, G10, G11, G12, G13, G14.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import urllib.parse
from pathlib import Path
from typing import Any

from symbiont_install import defaults, files, hw, network
from symbiont_install.apt import Apt, installed
from symbiont_install.config import yaml_quoted
from symbiont_install.phases.base import Phase, PhaseError
from symbiont_install.templates import render_template

PACKAGES = ("dnsmasq", "unbound", "nftables")
SERVICES = ("unbound", "dnsmasq", "nftables")
RESOLVED = "systemd-resolved.service"
POLL_S = 2.0


def lan_dropin(lan: str) -> str:
    """G13: the drop-in path of netplan's .network file for the LAN, named after the LAN."""
    return f"{defaults.NETWORKD_DIR}/10-netplan-{lan}.network.d/{defaults.LAN_CARRIER_DROPIN}"


def netplan_path(name: str) -> str:
    return f"{defaults.NETPLAN_DIR}/{name}"


class NetworkPhase(Phase):
    id = "02_network"
    name = "network"
    title = "Network"

    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self.apt = Apt(self)
        self.roles: network.Roles | None = None
        self.lan: network.LanPlan | None = None
        self.changed: list[str] = []
        self.backed_up: list[str] = []
        self.packages: dict[str, Any] = {"installed": []}

    # --- inputs and rendering -------------------------------------------------------------

    @property
    def config(self):
        if self.ctx.config is None:
            raise PhaseError("roles", "phase 02 needs config.json")
        return self.ctx.config

    def resolve(self) -> tuple[network.Roles, network.LanPlan]:
        host, cfg = self.ctx.host, self.config
        try:
            roles = network.resolve(
                hw.detect_nics(host),
                hw.detect_default_routes(host),
                lan_iface=cfg.lan_iface,
                wan_iface=cfg.wan_iface,
                wifi_configured=cfg.wifi is not None,
                kept=network.read_roles(self.ctx.state_dir),
            )
            lan = network.lan_plan(cfg.lan_subnet)
        except (network.RoleError, network.LanError) as exc:
            raise PhaseError("roles", str(exc)) from exc
        return roles, lan

    def values(self, roles: network.Roles, lan: network.LanPlan) -> dict[str, Any]:
        wifi = self.config.wifi
        return {
            "lan": {
                "iface": roles.lan,
                "address": lan.address,
                "cidr": lan.cidr,
                "netmask": lan.netmask,
                "subnet": lan.subnet,
            },
            "wan": {"iface": roles.wan},
            "pool": {"first": lan.pool_first, "last": lan.pool_last},
            "lease": defaults.DHCP_LEASE_TIME,
            "domain": defaults.LOCAL_DOMAIN,
            "resolver": {"port": defaults.RESOLVER_PORT},
            "ssh_port": defaults.SSH_PORT,
            "table": defaults.NFT_TABLE,
            "parts": f"{defaults.NFT_PARTS_DIR}/*.nft",  # D75 item 1
            "wifi": {
                "iface": defaults.WIFI_IFACE_NAME,
                "ssid_yaml": yaml_quoted(wifi.ssid) if wifi else "",
                "psk_yaml": yaml_quoted(wifi.psk.reveal()) if wifi else "",
            },
            "adapter": {"mac": roles.adapter_mac or ""},
        }

    def rendered(self, roles: network.Roles, lan: network.LanPlan) -> dict[str, tuple[str, int]]:
        """Path on the box -> (text, mode) of every file this phase owns, as it should be."""
        v = self.values(roles, lan)
        wan_template = (
            "netplan/wan-wifi.yaml.tmpl"
            if roles.wan_kind == "wifi"
            else ("netplan/wan-ethernet.yaml.tmpl")
        )
        out = {
            netplan_path(defaults.NETPLAN_LAN): (
                render_template("netplan/lan.yaml.tmpl", v),
                0o600,
            ),
            netplan_path(defaults.NETPLAN_WAN): (render_template(wan_template, v), 0o600),
            lan_dropin(roles.lan): (
                render_template("systemd-networkd/lan-carrier.conf.tmpl", v),
                0o644,
            ),
            defaults.DNSMASQ_CONF: (render_template("dnsmasq/symbiont.conf.tmpl", v), 0o644),
            defaults.DNSMASQ_DROPIN: (render_template("systemd/dnsmasq-lan.conf.tmpl", v), 0o644),
            defaults.UNBOUND_CONF: (render_template("unbound/symbiont.conf.tmpl", v), 0o644),
            defaults.RESOLV_CONF: (render_template("resolv/resolv.conf.tmpl", v), 0o644),
            defaults.NFTABLES_CONF: (render_template("nftables/nftables.conf.tmpl", v), 0o755),
        }
        if roles.adapter_mac:
            link = render_template("systemd-networkd/wifi.link.tmpl", v)
            out[f"{defaults.NETWORKD_DIR}/{defaults.WIFI_LINK}"] = (link, 0o644)
        if self.ctx.host.path("/etc/cloud").is_dir():
            cfg = render_template("cloud-init/99-symbiont-network.cfg.tmpl", v)
            out[defaults.CLOUD_INIT_NET_CFG] = (cfg, 0o644)
        return out

    # --- readings -------------------------------------------------------------------------

    def _run(self, argv, step, *, ok_codes=(0,), timeout=120.0, quiet=False):
        result = self.ctx.runner.run(argv, timeout=timeout, ok_codes=ok_codes)
        if not result.ok and not quiet:
            last = (result.stderr.strip() or result.stdout.strip()).splitlines()[-3:]
            raise PhaseError(step, f"{argv[0]} exited {result.returncode}: {' / '.join(last)}")
        return result

    def foreign_netplan(self) -> list[str]:
        ours = {defaults.NETPLAN_LAN, defaults.NETPLAN_WAN}
        folder = self.ctx.host.path(defaults.NETPLAN_DIR)
        if not folder.is_dir():
            return []
        return sorted(
            f"{defaults.NETPLAN_DIR}/{p.name}"
            for p in folder.iterdir()
            if p.suffix == ".yaml" and p.name not in ours
        )

    def lan_has_address(self, roles: network.Roles, lan: network.LanPlan) -> bool:
        result = self.ctx.runner.run(
            ["ip", "-j", "addr", "show", "dev", roles.lan], timeout=30, ok_codes=(0, 1)
        )
        if result.returncode != 0:
            return False
        try:
            links = json.loads(result.stdout or "[]")
        except json.JSONDecodeError:
            return False
        return any(
            a.get("family") == "inet" and a.get("local") == lan.address
            for link in links
            for a in link.get("addr_info", [])
        )

    def default_route_on_wan(self, roles: network.Roles) -> bool:
        routes = hw.detect_default_routes(self.ctx.host)
        return bool(routes) and routes[0][1] == roles.wan

    def immutable(self) -> bool:
        path = self.ctx.host.path(defaults.RESOLV_CONF)
        if path.is_symlink() or not path.exists():
            return False
        result = self.ctx.runner.run(["lsattr", "-d", str(path)], timeout=30, ok_codes=(0, 1))
        flags = result.stdout.split()[0] if result.ok and result.stdout.split() else ""
        return "i" in flags

    def unit_state(self, verb: str, unit: str) -> str:
        result = self.ctx.runner.run(["systemctl", verb, unit], timeout=30, ok_codes=(0, 1, 3, 4))
        return result.stdout.strip()

    def packages_installed(self) -> bool:
        versions = self.apt.versions(PACKAGES)
        return all(installed(versions.get(p)) for p in PACKAGES)

    # --- the phase ------------------------------------------------------------------------

    def check(self) -> bool:
        try:
            roles, lan = self.resolve()
        except PhaseError:
            return False
        self.roles, self.lan = roles, lan
        host = self.ctx.host
        if not roles.same_roles(network.read_roles(self.ctx.state_dir)):
            return False
        if not self.packages_installed():
            return False
        wanted = self.rendered(roles, lan)
        if not all(files.same(host, p, text, mode) for p, (text, mode) in wanted.items()):
            return False
        link = f"{defaults.NETWORKD_DIR}/{defaults.WIFI_LINK}"
        if link not in wanted and host.path(link).exists():
            return False
        if self.foreign_netplan() or not self.immutable():
            return False
        if any(self.unit_state("is-active", s) != "active" for s in SERVICES):
            return False
        if self.unit_state("is-enabled", RESOLVED) != "masked":
            return False
        return self.lan_has_address(roles, lan) and self.default_route_on_wan(roles)

    def run(self) -> None:
        dry = self.ctx.dry_run
        with self.step("roles", pct=5, msg="finding the cable roles by function (D55)"):
            roles, lan = self.resolve()
            self.roles, self.lan = roles, lan
            if roles.notice:
                self.ctx.emitter.emit(self.id, "roles", "warning", msg=roles.notice)
            wanted = self.rendered(roles, lan)
        with self.step(
            "packages",
            pct=15,
            msg="dnsmasq, unbound, nftables",
        ):
            sim = self.apt.simulate_and_apply(("install", *PACKAGES), "packages")
            self.packages["installed"] = [[n, new] for n, _old, new in sim.new]
        if dry:
            self.ctx.emitter.emit(
                self.id,
                "checks",
                "done",
                msg=f"dry run: LAN {roles.lan}, WAN {roles.wan} ({roles.wan_kind}); "
                f"{len(wanted)} files would be written",
            )
            return
        with self.step("checks", pct=25, msg="each file checked by its own tool"):
            self._checks(wanted)
        with self.step("firewall", pct=35, msg="the base ruleset"):
            self._install(wanted, defaults.NFTABLES_CONF)
            self._run(["nft", "-f", str(self.ctx.host.path(defaults.NFTABLES_CONF))], "firewall")
            # The unit loads the same file at boot; --now marks it active (idempotent ruleset).
            self._run(["systemctl", "enable", "--now", "nftables.service"], "firewall")
        with self.step("wifi-link", pct=45, msg="the Wi-Fi adapter's stable name (G8)"):
            self._wifi_link(roles, wanted)
        with self.step("netplan", pct=55, msg="netplan for the LAN and the WAN"):
            self._netplan(roles, lan, wanted)
        with self.step("resolver", pct=70, msg="Unbound on loopback; resolv.conf locked (G12)"):
            self._resolver(wanted)
        with self.step("dnsmasq", pct=85, msg="DHCP and DNS on the LAN"):
            self._install(wanted, defaults.DNSMASQ_CONF)
            self._install(wanted, defaults.DNSMASQ_DROPIN)
            self._run(["systemctl", "daemon-reload"], "dnsmasq")
            self._run(["systemctl", "enable", "dnsmasq.service"], "dnsmasq")
            self._run(["systemctl", "restart", "dnsmasq.service"], "dnsmasq")
        with self.step("roles-file", pct=95, msg="the roles kept for the later phases"):
            network.write_roles(self.ctx.state_dir, roles)

    def _install(self, wanted: dict[str, tuple[str, int]], path: str) -> None:
        text, mode = wanted[path]
        if files.install(self.ctx.host, path, text, mode):
            self.changed.append(path)

    def _checks(self, wanted: dict[str, tuple[str, int]]) -> None:
        run_dir = self.ctx.host.path("/run")
        run_dir.mkdir(parents=True, exist_ok=True)
        scratch = Path(tempfile.mkdtemp(prefix="symbiont-check-", dir=run_dir))  # mode 0700
        try:
            plan = scratch / "etc" / "netplan"
            plan.mkdir(parents=True, mode=0o700)
            lan_name, wan_name = defaults.NETPLAN_LAN, defaults.NETPLAN_WAN
            for name in (lan_name, wan_name):
                text, _ = wanted[netplan_path(name)]
                (plan / name).write_text(text, encoding="utf-8")
                (plan / name).chmod(0o600)
                if name == lan_name:
                    # the LAN file alone first: a broken WAN file cannot hide a broken LAN one
                    (plan / wan_name).unlink(missing_ok=True)
                self._tool(["netplan", "generate", "--root-dir", str(scratch)], f"netplan ({name})")
            checks = {
                defaults.DNSMASQ_CONF: lambda f: ["dnsmasq", "--test", f"--conf-file={f}"],
                defaults.UNBOUND_CONF: lambda f: ["unbound-checkconf", f],
                defaults.NFTABLES_CONF: lambda f: ["nft", "-c", "-f", f],
            }
            for path, argv in checks.items():
                target = scratch / Path(path).name
                target.write_text(wanted[path][0], encoding="utf-8")
                self._tool(argv(str(target)), Path(path).name)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)  # R8: the wpa file holds the password

    def _tool(self, argv: list[str], what: str) -> None:
        result = self.ctx.runner.run(argv, timeout=120)
        if not result.ok:
            message = (result.stderr.strip() or result.stdout.strip()).splitlines()[-5:]
            raise PhaseError(
                "checks",
                f"{what} rejected by {argv[0]} (exit {result.returncode}); nothing was changed: "
                + " / ".join(message),
            )

    def _wifi_link(self, roles: network.Roles, wanted: dict[str, tuple[str, int]]) -> None:
        host = self.ctx.host
        link = f"{defaults.NETWORKD_DIR}/{defaults.WIFI_LINK}"
        if link not in wanted:
            if files.remove(host, link):
                self.changed.append(link)
            return
        self._install(wanted, link)
        current = roles.adapter
        if roles.wan_kind != "wifi" or current in (None, defaults.WIFI_IFACE_NAME):
            return
        device = str(host.sys_root / "class" / "net" / current)
        test = self._run(["udevadm", "test-builtin", "net_setup_link", device], "wifi-link")
        if defaults.WIFI_LINK not in test.stdout + test.stderr:
            raise PhaseError(
                "wifi-link", f"udev does not apply {defaults.WIFI_LINK} to the adapter {current}"
            )
        self._run(["ip", "link", "set", current, "down"], "wifi-link")
        # udevd handles an add event with the link files it has loaded, and looks for new ones at
        # most every 3 s; test-builtin reads them from disk. Without the reload the K9 kept the
        # MAC-based name (T03, run/02-wifi; probe/wifi-rename).
        self._run(["udevadm", "control", "--reload"], "wifi-link")
        # R9: the adapter's own device, so no other device gets an add event.
        self._run(["udevadm", "trigger", "--action=add", "--settle", device], "wifi-link")
        if not self._wait(lambda: host.sys(f"class/net/{defaults.WIFI_IFACE_NAME}").exists()):
            raise PhaseError("wifi-link", f"the adapter did not become {defaults.WIFI_IFACE_NAME}")

    def _netplan(
        self, roles: network.Roles, lan: network.LanPlan, wanted: dict[str, tuple[str, int]]
    ) -> None:
        host = self.ctx.host
        for path in self.foreign_netplan():
            files.move_to_backup(host, path, defaults.NETWORK_BACKUP_DIR)
            self.backed_up.append(path)
        for path in (
            netplan_path(defaults.NETPLAN_LAN),
            netplan_path(defaults.NETPLAN_WAN),
            lan_dropin(roles.lan),
            defaults.CLOUD_INIT_NET_CFG,
        ):
            if path in wanted:
                self._install(wanted, path)
        self._run(["netplan", "apply"], "netplan", timeout=300)
        if not self._wait(lambda: self.lan_has_address(roles, lan)):
            raise PhaseError("netplan", f"{roles.lan} did not get {lan.cidr}")
        if not self._wait(lambda: self.default_route_on_wan(roles)):
            raise PhaseError("netplan", f"no default route on {roles.wan} after the apply")

    def _resolver(self, wanted: dict[str, tuple[str, int]]) -> None:
        host = self.ctx.host
        self._install(wanted, defaults.UNBOUND_CONF)
        self._run(["systemctl", "enable", "unbound.service"], "resolver")
        self._run(["systemctl", "restart", "unbound.service"], "resolver")
        if self.unit_state("is-enabled", RESOLVED) != "masked":
            self._run(["systemctl", "disable", "--now", RESOLVED], "resolver", ok_codes=(0, 1))
            self._run(["systemctl", "mask", RESOLVED], "resolver")
        text, mode = wanted[defaults.RESOLV_CONF]
        path = host.path(defaults.RESOLV_CONF)
        if files.same(host, defaults.RESOLV_CONF, text, mode) and self.immutable():
            return
        if self.immutable():
            self._run(["chattr", "-i", str(path)], "resolver")  # G12: before any rewrite
        if files.install(host, defaults.RESOLV_CONF, text, mode):
            self.changed.append(defaults.RESOLV_CONF)
        self._run(["chattr", "+i", str(path)], "resolver")

    def _wait(self, condition) -> bool:
        host = self.ctx.host
        deadline = host.monotonic() + defaults.NETWORK_SETTLE_TIMEOUT_S
        while True:
            if condition():
                return True
            if host.monotonic() >= deadline:
                return False
            host.sleep(POLL_S)

    def verify(self) -> None:
        if self.ctx.dry_run:
            return
        roles, lan = self.roles, self.lan
        if not self.lan_has_address(roles, lan):
            raise PhaseError("verify", f"{roles.lan} lacks {lan.cidr}")
        shown = self._run(["networkctl", "--no-pager", "cat", f"@{roles.lan}"], "verify").stdout
        if "ConfigureWithoutCarrier=yes" not in shown:
            raise PhaseError("verify", "the LAN's carrier drop-in is not in effect (G13)")
        for unit in ("dnsmasq", "unbound"):
            if self.unit_state("is-active", unit) != "active":
                raise PhaseError("verify", f"{unit} is not active")
        probe = urllib.parse.urlsplit(defaults.INTERNET_PROBE_URLS[0]).hostname
        names = self._run(["getent", "ahostsv4", probe], "verify", ok_codes=(0, 2), quiet=True)
        if names.returncode != 0 or not names.stdout.strip():
            raise PhaseError("verify", f"{probe} does not resolve through the local resolver")
        self._run(["nft", "list", "table", "inet", defaults.NFT_TABLE], "verify")
        if not self.default_route_on_wan(roles):
            raise PhaseError("verify", f"the default route is not on the WAN {roles.wan} (R1 b)")

    def final_data(self) -> dict[str, Any]:
        return {
            "roles": self.roles.as_dict() if self.roles else None,
            "lan": {"address": self.lan.cidr, "pool": [self.lan.pool_first, self.lan.pool_last]}
            if self.lan
            else None,
            "changed": self.changed,
            "backed_up": self.backed_up,
            "packages": self.packages,
        }


PHASE = NetworkPhase
