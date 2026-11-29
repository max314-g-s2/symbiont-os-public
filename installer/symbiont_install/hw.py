"""Hardware and host detection (Plan Section 6, "Hardware detection"; phase 00).

Two layers:

- ``parse_*`` functions are pure: text or JSON in, plain data out. Unit tests feed them the
  captured command outputs in ``tests/fixtures``.
- ``detect_*`` functions read sysfs, procfs and /etc, and run commands, all through a
  :class:`Host`. Its path roots, runner, disk-usage function, URL probe, uid and environment are
  injectable, so tests run against a fake filesystem.

Nothing here hardcodes a machine: interface names, PCI addresses and devices are whatever the box
reports (G14). Detection never raises for a missing tool or an unreadable file. The section
becomes ``None`` and the problem is recorded in ``report["errors"]``; phase 00 decides what that
means.

``backend: auto`` is deliberately not resolved here. A fresh Ubuntu Server has neither
``vulkaninfo`` nor the NVIDIA driver, so phase 04 detects again after phase 01 has installed the
GPU stack.
"""

from __future__ import annotations

import contextlib
import json
import os
import platform
import re
import shlex
import shutil
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from symbiont_install import defaults, waits
from symbiont_install.proc import CommandError, Runner

REPORT_SCHEMA_VERSION = 1

# Exact command lines. tests/fixtures/README.md lists the same commands for capturing real output.
FREE_ARGV = ("free", "-b")
LSBLK_COLUMNS = "NAME,PATH,TYPE,SIZE,FSTYPE,MOUNTPOINTS,MODEL,TRAN,RM,RO"
LSBLK_ARGV = ("lsblk", "-J", "-b", "-o", LSBLK_COLUMNS)
VGS_ARGV = (
    "vgs",
    "--reportformat",
    "json",
    "--units",
    "b",
    "--nosuffix",
    "-o",
    "vg_name,vg_size,vg_free",
)
LSPCI_ARGV = ("lspci", "-nn")
VULKANINFO_ARGV = ("vulkaninfo", "--summary")

GPU_VENDORS = {"8086": "intel", "10de": "nvidia", "1002": "amd"}
# VGA compatible controller, 3D controller, Display controller.
GPU_CLASSES = ("0300", "0302", "0380")
ARPHRD_ETHER = 1  # /sys/class/net/<if>/type for Ethernet and Wi-Fi
IFF_UP = 0x1  # /sys/class/net/<if>/flags: the administrative state


class ParseError(ValueError):
    """Command output did not have the expected format."""


# --- probing URLs ----------------------------------------------------------------------------


@dataclass(frozen=True)
class ProbeResult:
    url: str
    reachable: bool
    status: int | None = None
    error: str | None = None


def probe_url(url: str, timeout: float) -> ProbeResult:
    """HTTP(S) HEAD request. Any HTTP status, 4xx and 5xx included, proves the host is reachable."""
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        return ProbeResult(url, False, error="only http and https URLs are probed")
    request = urllib.request.Request(url, method="HEAD")  # noqa: S310 - scheme checked above
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            return ProbeResult(url, True, status=response.status)
    except urllib.error.HTTPError as exc:
        return ProbeResult(url, True, status=exc.code)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        return ProbeResult(url, False, error=str(reason))


def tcp_accepts(host: str, port: int, timeout: float) -> bool:
    """True if a TCP connection to ``host``:``port`` is accepted (it is closed at once)."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


# --- the host --------------------------------------------------------------------------------


@dataclass
class Host:
    """Everything detection touches, injectable for tests."""

    runner: Runner
    sys_root: Path = Path("/sys")
    proc_root: Path = Path("/proc")
    dev_root: Path = Path("/dev")
    etc_root: Path = Path("/etc")
    disk_usage: Callable[[str], Any] = shutil.disk_usage
    url_probe: Callable[[str, float], ProbeResult] = probe_url
    euid: int = field(default_factory=os.geteuid)
    environ: Mapping[str, str] = field(default_factory=lambda: dict(os.environ))
    machine: str = field(default_factory=platform.machine)
    kernel: str = field(default_factory=platform.release)
    # Phases 01 to 03 read and write configuration files under fs_root, and wait with these two.
    fs_root: Path = Path("/")
    sleep: Callable[[float], None] = time.sleep
    monotonic: Callable[[], float] = time.monotonic
    # Phases 04 and 05: HTTP(S) requests (the release archive, the models, the engine on
    # loopback) and a TCP connect test from the host's namespace (the namespace probe, D68).
    urlopen: Callable[..., Any] = urllib.request.urlopen
    connect: Callable[[str, int, float], bool] = tcp_accepts
    # T06a: a wait of ours as a report (waits.py): how a phase waits for a call it watches.
    wait: Callable[[threading.Event, float | None], bool] = waits.event_wait

    def sys(self, rel: str) -> Path:
        return self.sys_root / rel

    def path(self, absolute: str) -> Path:
        """An absolute path of the box, under ``fs_root`` (which tests point at a scratch tree)."""
        if not absolute.startswith("/"):
            raise ValueError(f"not an absolute path: {absolute!r}")
        return self.fs_root / absolute.lstrip("/")

    def read(self, path: Path) -> str | None:
        """Text of a sysfs/procfs/etc file, stripped; None if it cannot be read.

        Reading ``carrier`` of an interface that is down fails with EINVAL; that is normal.
        """
        try:
            return path.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            return None


# --- parsers ---------------------------------------------------------------------------------


def parse_os_release(text: str) -> dict[str, str]:
    """/etc/os-release: KEY=value lines, values optionally quoted."""
    result: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        try:
            parts = shlex.split(value)
        except ValueError:
            parts = [value.strip("\"'")]
        result[key.strip()] = parts[0] if parts else ""
    return result


def parse_cpuinfo(text: str) -> dict[str, Any]:
    """/proc/cpuinfo: model name, logical CPU count, physical cores, virtualization flag.

    The physical cores are the distinct (``physical id``, ``core id``) pairs; the engine runs a
    model on the CPU with one thread per physical core (D50). Where a processor block carries no
    ``core id``, the logical count stands in, and ``physical_cores_counted`` says so.
    """
    model = None
    count = 0
    flags: set[str] = set()
    cores: set[tuple[str, str]] = set()
    block: dict[str, str] = {}
    blocks: list[dict[str, str]] = []
    for line in text.splitlines():
        key, sep, value = line.partition(":")
        if not sep:
            continue
        key = key.strip()
        if key == "processor":
            count += 1
            block = {}
            blocks.append(block)
        elif key in ("physical id", "core id"):
            block[key] = value.strip()
        if key == "model name" and model is None:
            model = value.strip()
        elif key == "flags" and not flags:  # not "vmx flags", which newer kernels also print
            flags = set(value.split())
    virt = "vmx" if "vmx" in flags else "svm" if "svm" in flags else None
    if blocks and all("core id" in b for b in blocks):
        cores = {(b.get("physical id", "0"), b["core id"]) for b in blocks}
        physical, counted = len(cores), "core ids"
    else:
        physical, counted = count, "logical count"
    return {
        "model": model,
        "logical_cpus": count,
        "physical_cores": physical,
        "physical_cores_counted": counted,
        "virt_flag": virt,
    }


def parse_free_bytes(text: str) -> dict[str, int]:
    """``free -b``: the header row names the columns of the ``Mem:`` row."""
    header: list[str] | None = None
    mem: list[str] | None = None
    swap: list[str] | None = None
    for line in text.splitlines():
        fields = line.split()
        if not fields:
            continue
        if fields[0] == "total":
            header = fields
        elif fields[0] == "Mem:":
            mem = fields[1:]
        elif fields[0] == "Swap:":
            swap = fields[1:]
    if header is None or mem is None:
        raise ParseError("free -b: no header or Mem: row")
    try:
        values = dict(zip(header, (int(v) for v in mem), strict=False))
        swap_total = int(swap[0]) if swap else 0
    except ValueError as exc:
        raise ParseError(f"free -b: non-numeric value ({exc})") from exc
    if "total" not in values:
        raise ParseError("free -b: no total column")
    return {
        "total_bytes": values["total"],
        "available_bytes": values.get("available", values.get("free", 0)),
        "swap_total_bytes": swap_total,
    }


def _flag(value: Any) -> bool:
    # util-linux prints JSON booleans; older releases printed "0"/"1" strings.
    if isinstance(value, str):
        return value.strip() in ("1", "true")
    return bool(value)


def _normalize_block(node: dict[str, Any]) -> dict[str, Any]:
    mounts = node.get("mountpoints")
    if mounts is None and "mountpoint" in node:  # util-linux < 2.37 had a single column
        mounts = [node["mountpoint"]]
    size = node.get("size")
    return {
        "name": node.get("name"),
        "path": node.get("path") or (f"/dev/{node['name']}" if node.get("name") else None),
        "type": node.get("type"),
        "size": int(size) if isinstance(size, int | str) and str(size).isdigit() else None,
        "fstype": node.get("fstype"),
        # util-linux 2.39 prints [null] for an unmounted device, 2.41 prints [].
        "mountpoints": [m for m in (mounts or []) if m],
        "model": (node.get("model") or "").strip() or None,
        "tran": node.get("tran"),
        "rm": _flag(node.get("rm")),
        "ro": _flag(node.get("ro")),
        "children": [_normalize_block(c) for c in node.get("children") or []],
    }


def parse_lsblk(text: str) -> list[dict[str, Any]]:
    """``lsblk -J -b -o NAME,PATH,...``: the device tree with normalized fields."""
    try:
        data = json.loads(text)
        devices = data["blockdevices"]
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise ParseError(f"lsblk: unexpected JSON ({exc})") from exc
    return [_normalize_block(d) for d in devices]


def find_mount_chain(devices: list[dict[str, Any]], mountpoint: str) -> list[dict[str, Any]] | None:
    """Path from a top-level device down to the node mounted at ``mountpoint``."""

    def walk(node: dict[str, Any], chain: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
        chain = [*chain, node]
        if mountpoint in node["mountpoints"]:
            return chain
        for child in node["children"]:
            found = walk(child, chain)
            if found:
                return found
        return None

    for device in devices:
        found = walk(device, [])
        if found:
            return found
    return None


def root_storage(devices: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Where / lives: its device, the disk under it, and whether LUKS or LVM is in between."""
    chain = find_mount_chain(devices, "/")
    if chain is None:
        return None
    disk = chain[0]
    return {
        "device": chain[-1]["path"],
        "fstype": chain[-1]["fstype"],
        "disk": disk["path"],
        "disk_model": disk["model"],
        "luks": any(n["type"] == "crypt" or n["fstype"] == "crypto_LUKS" for n in chain),
        "lvm": any(n["type"] == "lvm" for n in chain),
        "chain": [n["type"] for n in chain],
    }


def parse_vgs(text: str) -> list[dict[str, Any]]:
    """``vgs --reportformat json --units b --nosuffix``: sizes are strings of bytes."""
    if not text.strip():
        return []
    try:
        data = json.loads(text)
        rows = [vg for report in data["report"] for vg in report.get("vg", [])]
        return [
            {
                "name": row["vg_name"],
                "size_bytes": int(str(row["vg_size"]).rstrip("B")),
                "free_bytes": int(str(row["vg_free"]).rstrip("B")),
            }
            for row in rows
        ]
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise ParseError(f"vgs: unexpected JSON ({exc})") from exc


_LSPCI_LINE = re.compile(
    r"^(?P<slot>(?:[0-9a-f]{4,5}:)?[0-9a-f]{2}:[0-9a-f]{2}\.[0-7])\s+"
    r"(?P<class_name>.*?)\s+\[(?P<class>[0-9a-f]{4})\]:\s+"
    r"(?P<desc>.*)\s+\[(?P<vendor>[0-9a-f]{4}):(?P<device>[0-9a-f]{4})\]"
    r"(?:\s+\(rev\s+(?P<rev>[0-9a-f]{2})\))?"
    r"(?:\s+\(prog-if\s+[^)]*\))?\s*$"
)


def parse_lspci(text: str) -> list[dict[str, Any]]:
    """``lspci -nn``. Device names may contain brackets, e.g. ``[AMD/ATI]``; the class code is the
    first ``[cccc]:`` and the IDs are the last ``[vvvv:dddd]`` on the line."""
    devices = []
    for line in text.splitlines():
        match = _LSPCI_LINE.match(line.strip())
        if not match:
            continue
        slot = match["slot"]
        devices.append(
            {
                "slot": slot if slot.count(":") == 2 else f"0000:{slot}",
                "class_code": match["class"],
                "class_name": match["class_name"],
                "vendor_id": match["vendor"],
                "device_id": match["device"],
                "description": match["desc"],
                "rev": match["rev"],
            }
        )
    return devices


def gpus_from_pci(devices: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    gpus = []
    for dev in devices:
        if dev["class_code"] in GPU_CLASSES:
            gpus.append({**dev, "vendor": GPU_VENDORS.get(dev["vendor_id"], "other")})
    return gpus


def parse_vulkaninfo_summary(text: str) -> dict[str, Any]:
    """``vulkaninfo --summary``: the instance version and one entry per ``GPUn:`` block."""
    instance = None
    devices: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    in_devices = False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("Vulkan Instance Version:"):
            instance = line.partition(":")[2].strip()
        elif line == "Devices:":
            in_devices = True
        elif in_devices and re.fullmatch(r"GPU\d+:", line):
            current = {"index": line[3:-1]}
            devices.append(current)
        elif in_devices and current is not None and " = " in line:
            key, _, value = line.partition(" = ")
            current[key.strip()] = value.strip()
    if instance is None and not devices:
        raise ParseError("vulkaninfo --summary: no instance version and no devices")
    return {"instance_version": instance, "devices": devices}


def parse_default_routes(text: str) -> list[tuple[int, str]]:
    """/proc/net/route: every default route that is up, as (metric, interface), lowest first."""
    routes: list[tuple[int, str]] = []
    for line in text.splitlines()[1:]:
        fields = line.split()
        if len(fields) < 8:
            continue
        iface, dest, _gw, flags, _ref, _use, metric, mask = fields[:8]
        try:
            up = int(flags, 16) & 0x1
            metric_value = int(metric)
        except ValueError:
            continue
        if dest == "00000000" and mask == "00000000" and up:
            routes.append((metric_value, iface))
    return sorted(routes)


def parse_proc_net_route(text: str) -> str | None:
    """/proc/net/route: the interface of the default route with the lowest metric."""
    best: tuple[int, str] | None = None
    lines = text.splitlines()
    for line in lines[1:]:
        fields = line.split()
        if len(fields) < 8:
            continue
        iface, dest, _gw, flags, _ref, _use, metric, mask = fields[:8]
        try:
            up = int(flags, 16) & 0x1
            metric_value = int(metric)
        except ValueError:
            continue
        if dest == "00000000" and mask == "00000000" and up:
            candidate = (metric_value, iface)
            if best is None or candidate < best:
                best = candidate
    return best[1] if best else None


def parse_apt_sources(deb822: str = "", legacy: str = "") -> list[str]:
    """Archive URLs from ``ubuntu.sources`` (deb822) and ``sources.list`` (one-line format)."""
    urls: list[str] = []
    for line in deb822.splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip() == "URIs":
            urls.extend(value.split())
    for line in legacy.splitlines():
        fields = line.split("#", 1)[0].split()
        if fields and fields[0] in ("deb", "deb-src"):
            rest = [f for f in fields[1:] if not f.startswith("[")]
            if rest:
                urls.append(rest[0])
    seen: list[str] = []
    for url in urls:
        if url.startswith(("http://", "https://")) and url not in seen:
            seen.append(url)
    return seen


# --- gatherers -------------------------------------------------------------------------------


def detect_os(host: Host) -> dict[str, Any]:
    text = host.read(host.etc_root / "os-release") or ""
    info = parse_os_release(text)
    return {
        "id": info.get("ID"),
        "version_id": info.get("VERSION_ID"),
        "version": info.get("VERSION"),
        "pretty_name": info.get("PRETTY_NAME"),
        "kernel": host.kernel,
        "machine": host.machine,
        "uefi": host.sys("firmware/efi").is_dir(),
    }


def detect_privileges(host: Host) -> dict[str, Any]:
    return {"euid": host.euid, "sudo_user": host.environ.get("SUDO_USER")}


def detect_cpu(host: Host) -> dict[str, Any]:
    text = host.read(host.proc_root / "cpuinfo")
    if text is None:
        raise ParseError("cannot read /proc/cpuinfo")
    cpu = parse_cpuinfo(text)
    iommu_dir = host.sys("class/iommu")
    tables = host.sys("firmware/acpi/tables")
    acpi_table = next((t for t in ("DMAR", "IVRS") if (tables / t).exists()), None)
    cpu["kvm_device"] = (host.dev_root / "kvm").exists()
    cpu["iommu"] = {
        "acpi_table": acpi_table,
        "active_units": len(list(iommu_dir.iterdir())) if iommu_dir.is_dir() else 0,
    }
    return cpu


def detect_memory(host: Host) -> dict[str, Any]:
    return parse_free_bytes(host.runner.run(FREE_ARGV, timeout=10).check_ok().stdout)


def detect_storage(host: Host) -> dict[str, Any]:
    devices = parse_lsblk(host.runner.run(LSBLK_ARGV, timeout=30).check_ok().stdout)
    disks = [
        {
            "path": d["path"],
            "model": d["model"],
            "size_bytes": d["size"],
            "tran": d["tran"],
            "removable": d["rm"],
        }
        for d in devices
        if d["type"] == "disk"
    ]
    storage: dict[str, Any] = {
        "root": root_storage(devices),
        "root_free_bytes": host.disk_usage("/").free,
        "disks": disks,
        "volume_groups": [],
    }
    with contextlib.suppress(CommandError, ParseError):
        result = host.runner.run(VGS_ARGV, timeout=30)
        if result.ok:
            storage["volume_groups"] = parse_vgs(result.stdout)
    return storage


def _link_name(path: Path) -> str | None:
    try:
        return path.resolve(strict=True).name
    except OSError:
        return None


def _admin_up(flags: str | None) -> bool | None:
    """IFF_UP of the ``flags`` attribute (a hex number such as ``0x1003``); None if unreadable."""
    if not flags:
        return None
    try:
        return bool(int(flags, 16) & IFF_UP)
    except ValueError:
        return None


def detect_nics(host: Host) -> list[dict[str, Any]]:
    """Network interfaces from /sys/class/net. Virtual ones live under /sys/devices/virtual."""
    net = host.sys("class/net")
    sys_real = host.sys_root.resolve()
    nics = []
    for entry in sorted(net.iterdir(), key=lambda p: p.name):
        if not entry.is_dir():  # e.g. bonding_masters is a plain file
            continue
        real = entry.resolve()
        try:
            rel = real.relative_to(sys_real).as_posix()
        except ValueError:
            rel = real.as_posix()
        device = entry / "device"
        has_device = device.exists()
        virtual = rel.startswith("devices/virtual/") or not has_device
        bus = _link_name(device / "subsystem") if has_device else None
        type_text = host.read(entry / "type")
        carrier = host.read(entry / "carrier")
        speed = host.read(entry / "speed")
        flags = host.read(entry / "flags")
        nics.append(
            {
                "name": entry.name,
                "mac": host.read(entry / "address"),
                "type": int(type_text) if type_text and type_text.isdigit() else None,
                "physical": not virtual,
                "bus": bus,
                "driver": _link_name(device / "driver") if has_device else None,
                "pci_slot": _link_name(device) if bus == "pci" else None,
                "wireless": (entry / "wireless").exists() or (entry / "phy80211").exists(),
                "operstate": host.read(entry / "operstate"),
                "admin_up": _admin_up(flags),
                "carrier": None if carrier is None else carrier == "1",
                "speed_mbps": int(speed) if speed and speed.isdigit() else None,
            }
        )
    return nics


def wired_nics(nics: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Physical Ethernet interfaces: the candidates for the LAN and WAN roles."""
    return [n for n in nics if n["physical"] and n["type"] == ARPHRD_ETHER and not n["wireless"]]


def detect_default_route(host: Host) -> str | None:
    text = host.read(host.proc_root / "net/route")
    return parse_proc_net_route(text) if text else None


def detect_default_routes(host: Host) -> list[tuple[int, str]]:
    text = host.read(host.proc_root / "net/route")
    return parse_default_routes(text) if text else []


def detect_gpus(host: Host) -> dict[str, Any]:
    pci = parse_lspci(host.runner.run(LSPCI_ARGV, timeout=30).check_ok().stdout)
    gpus = gpus_from_pci(pci)
    for gpu in gpus:
        gpu["driver"] = _link_name(host.sys(f"bus/pci/devices/{gpu['slot']}/driver"))
    dri = host.dev_root / "dri"
    render_nodes = sorted(str(p) for p in dri.glob("renderD*")) if dri.is_dir() else []
    vulkan = None
    if host.runner.which(VULKANINFO_ARGV[0]):
        with contextlib.suppress(CommandError, ParseError):
            vulkan = parse_vulkaninfo_summary(host.runner.run(VULKANINFO_ARGV, timeout=60).stdout)
    return {
        "gpus": gpus,
        "render_nodes": render_nodes,
        "vulkan": vulkan,
        "nvidia": {
            "module_loaded": host.sys("module/nvidia").is_dir(),
            "version": host.read(host.sys("module/nvidia/version")),
            "nouveau_loaded": host.sys("module/nouveau").is_dir(),
        },
    }


def detect_tpm(host: Host) -> dict[str, Any]:
    tpm0 = host.sys("class/tpm/tpm0")
    major = host.read(tpm0 / "tpm_version_major")
    return {
        "present": tpm0.exists(),
        "version_major": int(major) if major and major.isdigit() else None,
        "resource_manager": (host.dev_root / "tpmrm0").exists(),
    }


def internet_probe_urls(host: Host) -> list[str]:
    deb822 = host.read(host.etc_root / "apt/sources.list.d/ubuntu.sources") or ""
    legacy = host.read(host.etc_root / "apt/sources.list") or ""
    urls = parse_apt_sources(deb822, legacy)
    return urls + [u for u in defaults.INTERNET_PROBE_URLS if u not in urls]


def detect_internet(host: Host) -> list[dict[str, Any]]:
    results = []
    for url in internet_probe_urls(host):
        r = host.url_probe(url, defaults.INTERNET_PROBE_TIMEOUT_S)
        results.append(
            {"url": r.url, "reachable": r.reachable, "status": r.status, "error": r.error}
        )
    return results


def detect_all(host: Host) -> dict[str, Any]:
    """The full report written to hardware.json. A section that fails is None, see ``errors``."""
    report: dict[str, Any] = {"schema_version": REPORT_SCHEMA_VERSION, "errors": []}
    sections: list[tuple[str, Callable[[Host], Any]]] = [
        ("os", detect_os),
        ("privileges", detect_privileges),
        ("cpu", detect_cpu),
        ("memory", detect_memory),
        ("storage", detect_storage),
        ("nics", detect_nics),
        ("default_route_iface", detect_default_route),
        ("graphics", detect_gpus),
        ("tpm", detect_tpm),
        ("internet", detect_internet),
    ]
    for key, detect in sections:
        try:
            report[key] = detect(host)
        except (CommandError, ParseError, OSError) as exc:
            report[key] = None
            report["errors"].append(f"{key}: {exc}")
    return report
