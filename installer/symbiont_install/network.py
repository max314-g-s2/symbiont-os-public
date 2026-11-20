"""Cable roles found by function (D55, D40) and the LAN's addressing (phase 02).

The WAN is the interface that carries the box's default route: a wired port, or the USB Wi-Fi
adapter where no wired port carries it (D40). A default route on the LAN never counts, whichever
file installed it (T03 plan review, R1 c); among the others the lowest metric wins. With no such
route, the WAN is the USB Wi-Fi adapter when config.json has a ``wifi`` key and exactly one
adapter is present (the switch to Wi-Fi), otherwise the wired port that is not the LAN (the return
to the cable), and with several the one with a carrier.

The LAN is the port kept from an earlier run as long as it exists, otherwise the wired port that
is not the WAN, and with more than two wired ports the one with a cable in it. Where these rules
do not single out one port, phase 02 stops and names the ports; ``lan_iface`` and ``wan_iface``
then give the roles by name. Names given in the config are taken as they are (phase 00 has
checked them).

The resolved roles are kept in ``<state dir>/network.json`` for the later phases.
"""

from __future__ import annotations

import ipaddress
import json
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from symbiont_install import defaults, hw
from symbiont_install.state import atomic_write_text

SCHEMA_VERSION = 1
D40_NOTICE = (
    "A USB Wi-Fi adapter ({adapter}) is plugged in while the Ethernet port {wan} carries the "
    "internet. SymbiontOS uses Ethernet and leaves the adapter unconfigured; unplug the adapter "
    "(D40)."
)


class RoleError(Exception):
    """The roles cannot be found by function; the message names the ports."""


class LanError(Exception):
    """lan_subnet cannot hold the box's address and the DHCP pool."""


@dataclass(frozen=True)
class Roles:
    lan: str
    wan: str  # for a Wi-Fi WAN the stable name of the adapter (defaults.WIFI_IFACE_NAME)
    wan_kind: str  # "ethernet" or "wifi"
    adapter: str | None = None  # the USB Wi-Fi adapter's name as detected, if one is present
    adapter_mac: str | None = None
    decided_by: str = ""
    notice: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    def same_roles(self, other: Mapping[str, Any] | None) -> bool:
        return (
            other is not None
            and other.get("lan") == self.lan
            and other.get("wan") == self.wan
            and other.get("wan_kind") == self.wan_kind
        )


def usb_wireless(nics: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return [n for n in nics if n.get("physical") and n.get("wireless") and n.get("bus") == "usb"]


def _carrier(nics: Mapping[str, Mapping[str, Any]], name: str) -> bool:
    return bool(nics.get(name, {}).get("carrier"))


def resolve(
    nics: list[Mapping[str, Any]],
    default_routes: list[tuple[int, str]],
    *,
    lan_iface: str = "auto",
    wan_iface: str = "auto",
    wifi_configured: bool = False,
    kept: Mapping[str, Any] | None = None,
) -> Roles:
    by_name = {n["name"]: n for n in nics}
    wired = [n["name"] for n in hw.wired_nics(nics)]
    adapters = usb_wireless(nics)
    adapter_names = [a["name"] for a in adapters]
    lan_fixed = lan_iface if lan_iface != "auto" else None
    kept_lan = kept.get("lan") if kept else None
    lan_hint = lan_fixed or (kept_lan if kept_lan in wired else None)

    # --- the WAN ---
    wan_kind, decided_by = "ethernet", ""
    if wan_iface != "auto":
        wan, decided_by = wan_iface, "config"
    else:
        wan = None
        for _metric, iface in default_routes:  # lowest metric first
            if iface == lan_hint:
                continue  # R1 c: a default route on the LAN never makes it the WAN
            if iface in wired or iface in adapter_names:
                wan, decided_by = iface, "default route"
                break
        if wan is not None and wan in adapter_names:
            if not wifi_configured:
                raise RoleError(
                    f"the internet arrives over the Wi-Fi adapter {wan}, but config.json has no "
                    "wifi key; phase 02 would cut its own uplink"
                )
            wan_kind = "wifi"
        if wan is None and wifi_configured:
            if len(adapters) == 1:
                wan, wan_kind, decided_by = adapter_names[0], "wifi", "wifi key"
            elif len(adapters) > 1:
                raise RoleError(
                    "config.json has a wifi key and several USB Wi-Fi adapters are plugged in: "
                    + ", ".join(adapter_names)
                    + "; leave exactly one"
                )
            else:
                raise RoleError(
                    "config.json has a wifi key, but no wired port carries the internet and no "
                    f"USB Wi-Fi adapter is plugged in (wired: {', '.join(wired) or 'none'})"
                )
        if wan is None:
            others = [w for w in wired if w != lan_hint]
            if lan_hint is None or not others:
                raise RoleError(
                    "no interface carries a default route, so the WAN cannot be found by "
                    f"function; wired ports: {', '.join(wired) or 'none'}; give lan_iface and "
                    "wan_iface by name"
                )
            if len(others) > 1:
                cabled = [w for w in others if _carrier(by_name, w)]
                if len(cabled) != 1:
                    raise RoleError(
                        "no interface carries a default route and the WAN is not the only "
                        f"port with a cable among {', '.join(others)}; give wan_iface by name"
                    )
                others = cabled
            wan, decided_by = others[0], "the wired port that is not the LAN"

    if wan_kind == "wifi":
        adapter = by_name.get(wan)
        adapter_name, adapter_mac = wan, (adapter or {}).get("mac")
        wan = defaults.WIFI_IFACE_NAME
    else:
        adapter_name = adapter_names[0] if len(adapters) == 1 else None
        adapter_mac = adapters[0].get("mac") if len(adapters) == 1 else None

    # --- the LAN ---
    if lan_fixed:
        lan = lan_fixed
    elif lan_hint and lan_hint != wan:
        lan = lan_hint
    else:
        candidates = [w for w in wired if w != wan]
        if not candidates:
            raise RoleError(f"no wired port is left for the LAN (wired: {', '.join(wired)})")
        if len(candidates) > 1:
            cabled = [w for w in candidates if _carrier(by_name, w)]
            if len(cabled) != 1:
                raise RoleError(
                    "the LAN is not the only wired port with a cable among "
                    f"{', '.join(candidates)}; give lan_iface by name"
                )
            candidates = cabled
        lan = candidates[0]
    if lan == wan:
        raise RoleError(f"{lan} cannot be both the LAN and the WAN")

    notice = None
    if wan_kind == "ethernet" and adapters:
        notice = D40_NOTICE.format(adapter=", ".join(adapter_names), wan=wan)
    return Roles(
        lan=lan,
        wan=wan,
        wan_kind=wan_kind,
        adapter=adapter_name,
        adapter_mac=adapter_mac,
        decided_by=decided_by,
        notice=notice,
    )


# --- the LAN's addressing ------------------------------------------------------------------


@dataclass(frozen=True)
class LanPlan:
    subnet: str
    address: str  # the box: the first host of lan_subnet
    prefix: int
    netmask: str
    pool_first: str
    pool_last: str

    @property
    def cidr(self) -> str:
        return f"{self.address}/{self.prefix}"


def lan_plan(subnet: str, offsets: tuple[int, int] = defaults.DHCP_POOL_OFFSETS) -> LanPlan:
    net = ipaddress.IPv4Network(subnet, strict=True)
    base = int(net.network_address)
    first_host, last_host = base + 1, int(net.broadcast_address) - 1
    pool_first, pool_last = base + offsets[0], min(base + offsets[1], last_host)
    if pool_first > last_host or pool_first <= first_host:
        raise LanError(
            f"lan_subnet {subnet} is too small for the DHCP pool at host offsets {offsets[0]} "
            f"to {offsets[1]}; a /26 or larger holds it"
        )
    ip = ipaddress.IPv4Address
    return LanPlan(
        subnet=str(net),
        address=str(ip(first_host)),
        prefix=net.prefixlen,
        netmask=str(net.netmask),
        pool_first=str(ip(pool_first)),
        pool_last=str(ip(pool_last)),
    )


# --- network.json --------------------------------------------------------------------------


def roles_path(state_dir: Path) -> Path:
    return Path(state_dir) / defaults.NETWORK_FILE


def read_roles(state_dir: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(roles_path(state_dir).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
        return None
    return data


def write_roles(state_dir: Path, roles: Roles) -> None:
    data = {"schema_version": SCHEMA_VERSION, **roles.as_dict()}
    atomic_write_text(roles_path(state_dir), json.dumps(data, indent=2, sort_keys=True) + "\n")
