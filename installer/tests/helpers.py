"""Test helpers: fixture loading, a fake command runner and a fake host filesystem."""

from __future__ import annotations

import json
import os
from collections import namedtuple
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from symbiont_install.hw import (
    FREE_ARGV,
    LSBLK_ARGV,
    LSPCI_ARGV,
    VGS_ARGV,
    Host,
    ProbeResult,
)
from symbiont_install.proc import CommandNotFound, CommandResult

FIXTURES = Path(__file__).resolve().parent / "fixtures"
DiskUsage = namedtuple("DiskUsage", "total used free")


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class FakeRunner:
    """Maps argv tuples to canned results. Unknown commands behave as if not installed."""

    def __init__(self, outputs: Mapping[tuple[str, ...], str | CommandResult | Exception]):
        self.outputs = dict(outputs)
        self.calls: list[tuple[str, ...]] = []

    def which(self, program: str) -> str | None:
        return f"/usr/bin/{program}" if any(a[0] == program for a in self.outputs) else None

    def run(self, argv, **kwargs) -> CommandResult:
        argv = tuple(argv)
        self.calls.append(argv)
        if argv not in self.outputs:
            raise CommandNotFound(argv[0])
        out = self.outputs[argv]
        if isinstance(out, Exception):
            raise out
        if isinstance(out, CommandResult):
            return out
        ok = tuple(kwargs.get("ok_codes", (0,)))
        return CommandResult(argv=argv, returncode=0, stdout=out, stderr="", ok_codes=ok)


def k9_outputs(**overrides: Any) -> dict[tuple[str, ...], Any]:
    outputs: dict[tuple[str, ...], Any] = {
        FREE_ARGV: fixture("free_b_k9.txt"),
        LSBLK_ARGV: fixture("lsblk_k9_luks.json"),
        VGS_ARGV: fixture("vgs_k9.json"),
        LSPCI_ARGV: fixture("lspci_nn_k9.txt"),
    }
    outputs.update(overrides)
    return {k: v for k, v in outputs.items() if v is not None}


def build_sysfs_net(sys_root: Path, listing: str, attrs: Mapping[str, Mapping[str, Any]]) -> None:
    """Materialise an ``ls -l /sys/class/net`` listing as a fake sysfs tree.

    Symlink targets are created as directories relative to ``sys_root/class/net``; each
    interface gets its attribute files, and physical ones get ``device`` with ``subsystem`` and
    ``driver`` links, as in real sysfs.
    """
    net = sys_root / "class" / "net"
    net.mkdir(parents=True, exist_ok=True)
    for line in listing.splitlines():
        fields = line.split()
        if line.startswith("-") and fields:  # plain file such as bonding_masters
            (net / fields[-1]).write_text("\n")
            continue
        if " -> " not in line:
            continue
        name = fields[-3]
        target = fields[-1]
        iface_dir = (net / target).resolve()
        iface_dir.mkdir(parents=True, exist_ok=True)
        os.symlink(target, net / name)
        info = attrs.get(name, {})
        for key in ("type", "address", "operstate", "carrier", "speed"):
            if info.get(key) is not None:
                (iface_dir / key).write_text(f"{info[key]}\n")
        if info.get("wireless"):
            (iface_dir / "wireless").mkdir()
        if info.get("subsystem"):
            device_dir = iface_dir.parent.parent
            os.symlink(os.path.relpath(device_dir, iface_dir), iface_dir / "device")
            bus = sys_root / "bus" / info["subsystem"]
            driver = bus / "drivers" / info["driver"]
            driver.mkdir(parents=True, exist_ok=True)
            os.symlink(os.path.relpath(bus, device_dir), device_dir / "subsystem")
            os.symlink(os.path.relpath(driver, device_dir), device_dir / "driver")


def build_k9_host(
    root: Path,
    *,
    outputs: Mapping[tuple[str, ...], Any] | None = None,
    os_release: str = "os_release_ubuntu_24_04_5.txt",
    euid: int = 0,
    tpm: bool = True,
    kvm: bool = True,
    root_free: int = 85 * 1000**3,
    probe: Callable[[str, float], ProbeResult] | None = None,
) -> Host:
    """A fake K9 right after a fresh Ubuntu Server install, in a temporary directory."""
    sys_root, proc, dev, etc = root / "sys", root / "proc", root / "dev", root / "etc"
    attrs = json.loads(fixture("sys_class_net_k9_attrs.json"))
    attrs.pop("_comment")
    build_sysfs_net(sys_root, fixture("sys_class_net_k9.txt"), attrs)
    (sys_root / "firmware" / "efi").mkdir(parents=True)
    (sys_root / "firmware" / "acpi" / "tables").mkdir(parents=True)
    (sys_root / "firmware" / "acpi" / "tables" / "DMAR").write_text("")
    for unit in ("dmar0", "dmar1"):
        (sys_root / "class" / "iommu" / unit).mkdir(parents=True)
    gpu_driver = sys_root / "bus" / "pci" / "drivers" / "i915"
    gpu_driver.mkdir(parents=True)
    gpu_dev = sys_root / "bus" / "pci" / "devices" / "0000:00:02.0"
    gpu_dev.mkdir(parents=True)
    os.symlink(os.path.relpath(gpu_driver, gpu_dev), gpu_dev / "driver")
    if tpm:
        (sys_root / "class" / "tpm" / "tpm0").mkdir(parents=True)
        (sys_root / "class" / "tpm" / "tpm0" / "tpm_version_major").write_text("2\n")
    (proc / "net").mkdir(parents=True)
    (proc / "cpuinfo").write_text(fixture("cpuinfo_k9.txt"))
    (proc / "net" / "route").write_text(fixture("proc_net_route_k9.txt"))
    (dev / "dri").mkdir(parents=True)
    (dev / "dri" / "renderD128").write_text("")
    if kvm:
        (dev / "kvm").write_text("")
    if tpm:
        (dev / "tpmrm0").write_text("")
    (etc / "apt" / "sources.list.d").mkdir(parents=True)
    (etc / "os-release").write_text(fixture(os_release))
    (etc / "apt" / "sources.list.d" / "ubuntu.sources").write_text(fixture("ubuntu_sources.txt"))

    def all_reachable(url: str, timeout: float) -> ProbeResult:
        return ProbeResult(url, True, status=200)

    return Host(
        runner=FakeRunner(outputs if outputs is not None else k9_outputs()),  # type: ignore[arg-type]
        sys_root=sys_root,
        proc_root=proc,
        dev_root=dev,
        etc_root=etc,
        disk_usage=lambda path: DiskUsage(107 * 1000**3, 107 * 1000**3 - root_free, root_free),
        url_probe=probe or all_reachable,
        euid=euid,
        environ={"SUDO_USER": "installer"},
        machine="x86_64",
        kernel="7.0.0-15-generic",
    )
