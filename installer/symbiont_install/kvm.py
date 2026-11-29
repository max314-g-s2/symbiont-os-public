"""Phase 06's libvirt side: the two VMs, their networks, the bridges' part of the ruleset (T05).

- The instances are ``vault`` and ``studio`` (spec §11); each has a libvirt network, a bridge, a
  domain, a subnet and a fixed hardware address, all from ``defaults.py`` (D75). The gateway is
  the first host of the subnet, the VM the host at ``VM_HOST_OFFSET``; addresses are derived from
  the subnets, never written out.
- The bridges' part of the ruleset joins the table of phase 02 (D75 item 1, D78): from the Vault's
  bridge DHCP and the engine's ports on its gateway, from the Studio's bridge DHCP, DNS and the
  engine's ports, the Studio's way out to the WAN, and the guard that keeps the engine's ports
  off every other interface (G28).
"""

from __future__ import annotations

import ipaddress
import re
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from dataclasses import dataclass

from symbiont_install import defaults, engine
from symbiont_install.templates import render_template

XML_COMMENT = ("<!--", "-->")
# virsh always on the system instance, whatever the environment says.
VIRSH = ("virsh", "--connect", "qemu:///system")


class GuardError(Exception):
    """A rendered or a dumped definition would break a rule of the Vault (CLAUDE.md, G25)."""


INSTANCES = ("vault", "studio")
SUBNETS = {"vault": defaults.VAULT_SUBNET, "studio": defaults.STUDIO_SUBNET}
# The engine's three key-checking ports (D68); every rule of the part names all three.
ENGINE_PORTS = tuple(role.port for role in engine.ROLES.values())


def host_address(subnet: str, offset: int) -> str:
    """The host at ``offset`` inside ``subnet`` (1 is the first host)."""
    net = ipaddress.IPv4Network(subnet)
    if not 0 < offset < net.num_addresses - 1:
        raise ValueError(f"{subnet} has no host at offset {offset}")
    return str(net.network_address + offset)


@dataclass(frozen=True)
class Vm:
    key: str  # the instance, and the VM's host name
    network: str
    bridge: str
    domain: str
    subnet: str
    mac: str

    @property
    def gateway(self) -> str:
        return host_address(self.subnet, 1)

    @property
    def address(self) -> str:
        return host_address(self.subnet, defaults.VM_HOST_OFFSET)

    @property
    def netmask(self) -> str:
        return str(ipaddress.IPv4Network(self.subnet).netmask)

    @property
    def isolated(self) -> bool:
        """The Vault: its network has no forward element, ever (CLAUDE.md, G25)."""
        return self.key == "vault"


def vm(key: str, subnet: str | None = None) -> Vm:
    if key not in INSTANCES:
        raise KeyError(f"unknown instance {key!r}")
    return Vm(
        key=key,
        network=defaults.LIBVIRT_NETWORKS[key],
        bridge=defaults.VM_BRIDGES[key],
        domain=defaults.VM_DOMAINS[key],
        subnet=subnet or SUBNETS[key],
        mac=defaults.VM_MACS[key],
    )


def vms(subnets: Mapping[str, str] | None = None) -> dict[str, Vm]:
    """Both instances; ``subnets`` replaces a default subnet (tests)."""
    return {key: vm(key, (subnets or {}).get(key)) for key in INSTANCES}


# --- the bridges' part of the ruleset ----------------------------------------------------------


def part_path() -> str:
    return f"{defaults.NFT_PARTS_DIR}/{defaults.NFT_BRIDGES_PART}"


def include_line() -> str:
    """The last line of phase 02's base file (D75 item 1)."""
    return f'include "{defaults.NFT_PARTS_DIR}/*.nft"'


def render_bridges_part(machines: Mapping[str, Vm], wan: str) -> str:
    vault, studio = machines["vault"], machines["studio"]

    def view(v: Vm) -> dict[str, str]:
        return {"bridge": v.bridge, "gateway": v.gateway, "subnet": v.subnet}

    values = {
        "table": defaults.NFT_TABLE,
        "ports": ", ".join(str(p) for p in ENGINE_PORTS),
        "vault": view(vault),
        "studio": view(studio),
        "wan": {"iface": wan},
    }
    return render_template("kvm/bridges.nft.tmpl", values)


_GUARD = re.compile(
    r"iifname != \{ ([^}]*) \} tcp dport \{ ([^}]*) \} counter(?: packets (\d+) bytes \d+)? drop"
)


def guard_rule(listing: str, machines: Mapping[str, Vm]) -> int | None:
    """The guard as ``nft list chain inet <table> input`` prints it: its packet count when it is
    the chain's first rule with exactly loopback and the two bridges as exceptions and the
    engine's three ports (0 for a stateless listing), else None."""
    lines = [line.strip() for line in listing.splitlines() if line.strip()]
    for i, line in enumerate(lines):
        if not line.startswith("type filter hook input"):
            continue
        m = _GUARD.fullmatch(lines[i + 1]) if i + 1 < len(lines) else None
        if m is None:
            return None
        names = {n.strip().strip('"') for n in m.group(1).split(",")}
        ports = {int(p) for p in m.group(2).split(",") if p.strip().isdigit()}
        wanted = {"lo", machines["vault"].bridge, machines["studio"].bridge}
        if names != wanted or ports != set(ENGINE_PORTS):
            return None
        return int(m.group(3) or 0)
    return None


def guard_first(listing: str, machines: Mapping[str, Vm]) -> bool:
    return guard_rule(listing, machines) is not None


# --- the two networks --------------------------------------------------------------------------


def parse_xml(text: str) -> ET.Element:
    """XML the phase rendered or the root-only libvirt instance dumped (the standard library only,
    D7; the expat of Python 3.12 limits entity amplification)."""
    try:
        return ET.fromstring(text)  # noqa: S314 - our own rendering or libvirt's dump
    except ET.ParseError as exc:
        raise GuardError(f"not well-formed XML: {exc}") from exc


def render_network(machine: Vm) -> str:
    """The network's XML. The Vault's template has no forward element, and the renderer refuses
    a text that carries one all the same (step 2 of the plan's 4.5)."""
    values = {
        "name": machine.network,
        "bridge": machine.bridge,
        "gateway": machine.gateway,
        "netmask": machine.netmask,
        "mac": machine.mac,
        "hostname": machine.key,
        "address": machine.address,
    }
    template = (
        "libvirt/network-vault.xml.tmpl" if machine.isolated else "libvirt/network-studio.xml.tmpl"
    )
    text = render_template(template, values, comment=XML_COMMENT)
    if machine.isolated:
        refuse_forward(text)
    return text


def refuse_forward(text: str) -> None:
    """The Vault's network never carries a forward element (CLAUDE.md): not in what the phase
    hands to libvirt, not in what libvirt gives back."""
    root = parse_xml(text)
    if root.tag != "network":
        raise GuardError(f"not a network definition (root element {root.tag!r})")
    if next(root.iter("forward"), None) is not None:
        raise GuardError("the Vault's network carries a forward element")


def network_verdicts(text: str, machine: Vm) -> dict[str, bool]:
    """Each structural element of a network as the phase renders it, read from a definition
    (rendered, or dumped by libvirt with its own additions: uuid, mac, nat ports)."""
    root = parse_xml(text)
    bridge = root.find("bridge")
    forwards = list(root.iter("forward"))
    ips = root.findall("ip")
    ip = ips[0] if len(ips) == 1 else None
    hosts = ip.findall("dhcp/host") if ip is not None else []
    host = hosts[0] if len(hosts) == 1 else None
    dns = root.find("dns")
    dns_off = dns is not None and dns.get("enable") == "no"
    out = {
        "name": (root.findtext("name") or "") == machine.network,
        "bridge": bridge is not None and bridge.get("name") == machine.bridge,
        "gateway": ip is not None
        and ip.get("address") == machine.gateway
        and (ip.get("netmask") == machine.netmask or ip.get("prefix") == _prefix(machine)),
        "one_reservation": len(hosts) == 1,
        "reservation_matches": host is not None
        and (host.get("mac") or "").lower() == machine.mac.lower()
        and host.get("name") == machine.key
        and host.get("ip") == machine.address,
        "no_range": ip is not None and not ip.findall("dhcp/range"),
    }
    if machine.isolated:
        out["no_forward_element"] = not forwards
        out["dns_off"] = dns_off
    else:
        out["forward_nat"] = len(forwards) == 1 and forwards[0].get("mode") == "nat"
        out["dns_on"] = not dns_off
    return out


def _prefix(machine: Vm) -> str:
    return str(ipaddress.IPv4Network(machine.subnet).prefixlen)


def parse_net_info(text: str) -> dict[str, str]:
    """``virsh net-info``: 'Name:', 'Active:', 'Persistent:', 'Autostart:', 'Bridge:'."""
    out = {}
    for line in text.splitlines():
        key, sep, value = line.partition(":")
        if sep:
            out[key.strip().lower()] = value.strip()
    return out


# --- the two domains ---------------------------------------------------------------------------


def render_domain(machine: Vm, memory_gib: int, disk: str, serial_log: str) -> str:
    values = {
        "name": machine.domain,
        "memory_gib": memory_gib,
        "vcpus": defaults.VM_VCPUS,
        "disk": disk,
        "mac": machine.mac,
        "network": machine.network,
        "serial_log": serial_log,
    }
    text = render_template("libvirt/domain.xml.tmpl", values, comment=XML_COMMENT)
    refuse_other_networks(text, machine)
    return text


def refuse_other_networks(text: str, machine: Vm) -> None:
    """A VM is on its own network and on no other, at any moment (G25): exactly one interface,
    of type network, on that network, and no device passed through."""
    root = parse_xml(text)
    if root.tag != "domain":
        raise GuardError(f"not a domain definition (root element {root.tag!r})")
    devices = root.find("devices")
    interfaces = devices.findall("interface") if devices is not None else []
    if len(interfaces) != 1:
        raise GuardError(f"{machine.domain} has {len(interfaces)} network interfaces, not one")
    iface = interfaces[0]
    source = iface.find("source")
    if iface.get("type") != "network" or source is None or source.get("network") != machine.network:
        raise GuardError(f"{machine.domain}'s interface is not on {machine.network}")
    if devices is not None and devices.findall("hostdev"):
        raise GuardError(f"{machine.domain} passes a host device through")


def _kib(element: ET.Element | None) -> int | None:
    if element is None or not (element.text or "").strip().isdigit():
        return None
    factor = {"b": 1 / 1024, "bytes": 1 / 1024, "k": 1, "kib": 1, "m": 1024, "mib": 1024}
    factor |= {"g": 1024**2, "gib": 1024**2, "t": 1024**3, "tib": 1024**3}
    unit = (element.get("unit") or "KiB").lower()
    if unit not in factor:
        return None
    return int(int(element.text.strip()) * factor[unit])


def domain_verdicts(text: str, machine: Vm, memory_gib: int, disk: str) -> dict[str, bool]:
    """The row's hardening elements and the plan's 4.9, read from a definition (rendered, or
    dumped by libvirt with its own additions: addresses, PCI root ports, the chipset's SATA
    controller and PS/2 inputs, aliases)."""
    root = parse_xml(text)
    devices = root.find("devices")
    if devices is None:
        devices = ET.Element("devices")
    backing = root.find("memoryBacking")
    os_type = root.find("os/type")
    disks = devices.findall("disk")
    interfaces = devices.findall("interface")
    iface = interfaces[0] if len(interfaces) == 1 else None
    want_kib = memory_gib * 1024**2
    cpu = root.find("cpu")
    balloons = devices.findall("memballoon")
    return {
        "name": root.findtext("name") == machine.domain and root.get("type") == "kvm",
        "machine_q35": os_type is not None
        and (os_type.get("machine") or "").replace("pc-q35-", "q35-").startswith("q35"),
        "memory_from_config": _kib(root.find("memory")) == want_kib
        and _kib(root.find("currentMemory")) == want_kib,
        "memory_locked": backing is not None and backing.find("locked") is not None,
        "nosharepages": backing is not None and backing.find("nosharepages") is not None,
        "vcpus": (root.findtext("vcpu") or "").strip() == str(defaults.VM_VCPUS),
        "cpu_host_passthrough": cpu is not None and cpu.get("mode") == "host-passthrough",
        "no_usb_controller": all(
            c.get("model") == "none"
            for c in devices.findall("controller")
            if c.get("type") == "usb"
        ),
        "no_memballoon": len(balloons) == 1 and balloons[0].get("model") == "none",
        "virtio_disk": len(disks) == 1
        and disks[0].get("device") == "disk"
        and disks[0].find("target") is not None
        and disks[0].find("target").get("bus") == "virtio"
        and disks[0].find("source") is not None
        and disks[0].find("source").get("file") == disk,
        "virtio_network": iface is not None
        and iface.find("model") is not None
        and iface.find("model").get("type") == "virtio",
        "one_interface_on_its_network": iface is not None
        and iface.get("type") == "network"
        and iface.find("source") is not None
        and iface.find("source").get("network") == machine.network,
        "mac_equals_reservation": iface is not None
        and iface.find("mac") is not None
        and (iface.find("mac").get("address") or "").lower() == machine.mac.lower(),
        "no_graphics": not devices.findall("graphics"),
        "no_hostdev": not devices.findall("hostdev"),
    }


def memory_gib(text: str) -> float | None:
    """The memory a definition holds, in GiB (``<memory>`` as libvirt writes it)."""
    kib = _kib(parse_xml(text).find("memory"))
    return None if kib is None else kib / 1024**2


def with_memory(text: str, memory_gib: int) -> str:
    """libvirt's own definition with ``<memory>`` and ``<currentMemory>`` changed to
    ``memory_gib`` and every other element as libvirt holds it (the T06a plan's 4.7)."""
    root = parse_xml(text)
    for tag in ("memory", "currentMemory"):
        element = root.find(tag)
        if element is None:
            element = ET.SubElement(root, tag)
        element.set("unit", "KiB")
        element.text = str(memory_gib * 1024**2)
    return ET.tostring(root, encoding="unicode") + "\n"


def only_memory_differs(verdicts: dict[str, bool]) -> bool:
    return [k for k, ok in verdicts.items() if not ok] == ["memory_from_config"]


def parse_dominfo(text: str) -> dict[str, str]:
    """``virsh dominfo``: 'State:', 'Autostart:' and the rest, keys lower-case."""
    return parse_net_info(text)


def dominfo_memory_gib(text: str) -> float | None:
    """The memory a defined domain holds, in GiB, from ``virsh dominfo``'s "Max memory" line
    ("12582912 KiB"); None where the line is missing or not in KiB (T06a, A2)."""
    value = parse_dominfo(text).get("max memory", "")
    number, _, unit = value.partition(" ")
    if not number.isdigit() or unit.strip() != "KiB":
        return None
    return int(number) / 1024**2


# --- SSH to the VMs ----------------------------------------------------------------------------

# What the verify reads inside each VM (D77's tools, Docker's state, the machine id); the dev
# driver's box side reads the same.
VM_FACTS = {
    "docker": "sudo -n docker version --format '{{.Client.Version}} {{.Server.Version}}'",
    "compose": "sudo -n docker compose version --short",
    "pandoc": "pandoc --version",
    "python3": "python3 --version",
    "docker_service": "systemctl is-active docker",
    "machine_id": "cat /etc/machine-id",
}


def ssh_argv(machine: Vm, command: str, *, key: str, known_hosts: str) -> list[str]:
    """The host logs into a VM by its key, and only if the VM shows the host key the host made
    for it (the plan's 4.7): no configuration file, no unknown key accepted, none added."""
    return [
        "ssh",
        "-F",
        "/dev/null",
        "-o",
        "BatchMode=yes",
        "-o",
        "IdentitiesOnly=yes",
        "-i",
        key,
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        f"UserKnownHostsFile={known_hosts}",
        "-o",
        "GlobalKnownHostsFile=/dev/null",
        "-o",
        f"HostKeyAlias={machine.domain}",
        "-o",
        "UpdateHostKeys=no",
        "-o",
        "ConnectTimeout=5",
        "-o",
        "LogLevel=ERROR",
        f"{defaults.VM_USER}@{machine.address}",
        command,
    ]


# --- the engine's ports on the bridges (D68, D75 item 3) --------------------------------------


def selected_roles(models) -> list[str]:
    """chat always; embed and rerank when the selection of D71 holds their entries (as phase 05
    selects its servers)."""
    from symbiont_install import manifest

    entries = manifest.load()
    chosen = {e.role for e in manifest.select(entries, models)}
    present = {e.role for e in entries}
    return ["chat"] + [r for r in ("embed", "rerank") if r in present and r in chosen]


def bridge_unit_names(key: str, role: str) -> tuple[str, str]:
    stem = defaults.ENGINE_BRIDGE_PROXIES[key][role]
    return f"{stem}.socket", f"{stem}.service"


def all_bridge_units() -> list[str]:
    """Every unit path phase 06 can install for the bridges, selected or not."""
    return [
        engine.unit_path(name)
        for key in INSTANCES
        for role in engine.ROLES
        for name in bridge_unit_names(key, role)
    ]


def render_bridge_units(machines: Mapping[str, Vm], roles: list[str]) -> dict[str, tuple[str, int]]:
    """Path -> (text, mode): per instance and selected role a socket on the bridge's gateway
    address and a proxy of its own, rendered from phase 04's unchanged proxy template."""
    out: dict[str, tuple[str, int]] = {}
    for key, machine in machines.items():
        instance = defaults.INSTANCE_NAMES[key]
        for role_name in roles:
            role = engine.ROLES[role_name]
            socket, service = bridge_unit_names(key, role_name)
            values = {
                "what": role.what,
                "instance": instance,
                "address": machine.gateway,
                "port": role.port,
            }
            out[engine.unit_path(socket)] = (
                render_template("kvm/bridge-proxy.socket.tmpl", values),
                0o644,
            )
            proxy = {
                "what": f"{role.what} ({instance} bridge)",
                "port": role.port,
                "user": defaults.ENGINE_USER,
                "engine_unit": role.unit,
                "proxyd": defaults.SOCKET_PROXYD,
                "sandbox": engine.sandbox_text(None),
            }
            out[engine.unit_path(service)] = (
                render_template("engine/proxy.service.tmpl", proxy),
                0o644,
            )
    return out


# The engine's ports from inside a VM, without the key (the plan's 4.10): one GET of /health and
# one of /v1/models per port at the gateway, the status codes as JSON.
VM_ENGINE_PROBE = """
import json, sys, urllib.error, urllib.request

def status(opener, url):
    try:
        with opener.open(url, timeout=10) as response:
            return response.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except Exception:
        return None

def main(argv, opener=None, out=sys.stdout):
    opener = opener or urllib.request.build_opener(urllib.request.ProxyHandler({}))
    gateway, ports = argv[1], argv[2:]
    codes = {
        port: {
            "health": status(opener, f"http://{gateway}:{port}/health"),
            "models": status(opener, f"http://{gateway}:{port}/v1/models"),
        }
        for port in ports
    }
    out.write(json.dumps(codes, sort_keys=True) + "\\n")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv))
"""


def vm_engine_probe_command(machine: Vm, roles: list[str]) -> str:
    import shlex

    ports = [str(engine.ROLES[r].port) for r in roles]
    return shlex.join(["python3", "-I", "-c", VM_ENGINE_PROBE, machine.gateway, *ports])
