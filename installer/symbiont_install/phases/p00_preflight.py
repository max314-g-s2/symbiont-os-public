"""Phase 00_preflight: detect the hardware and check the prerequisites.

What it does (Plan 4.1):
OS = Ubuntu 24.04.x, root via sudo, RAM, disk, VT-x/VT-d, GPU and NIC detection, LUKS on root,
TPM present, internet reachable; writes ``hardware.json``.

Verify: all checks pass or are explicitly waived (``preflight_waivers`` in config.json).

The phase changes nothing on the box. ``check()`` is always False: detection is cheap and the
machine may have changed since the last run. It also runs without a config, which is the
Companion's connection test before the wizard (Plan 4.3, item 2). The full report is in the final
progress event's ``data``, so the Companion never has to read the root-only ``hardware.json``.

Severity:

- **Required** checks fail the phase unless waived. ``root`` cannot be waived.
- **Advisory** checks only warn: ``iommu``; ``tpm`` unless ``features.luks_unlock`` is ``tpm``
  (D16: SSH unlock is the default and needs no TPM); ``gpu`` unless ``backend`` names one.

Gotchas: G14 (names are detected, never assumed), G36 (rerunnable), G37 (runs as root).
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any

from symbiont_install import __version__, defaults, hw
from symbiont_install.config import Config
from symbiont_install.phases.base import Phase, PhaseError
from symbiont_install.progress import utc_timestamp
from symbiont_install.state import atomic_write_text

PASS, FAIL, WARN, WAIVED = "pass", "fail", "warn", "waived"
EVENT_STATUS = {PASS: "done", FAIL: "failed", WARN: "warning", WAIVED: "waived"}

# id -> (title, waivable), in report order.
CHECKS: dict[str, tuple[str, bool]] = {
    "os": ("Operating system", True),
    "arch_uefi": ("x86_64 with UEFI", True),
    "root": ("Running as root", False),
    "cpu_virt": ("CPU virtualization (VT-x/AMD-V)", True),
    "iommu": ("IOMMU (VT-d/AMD-Vi)", True),
    "ram": ("Memory", True),
    "disk": ("Free disk space", True),
    "luks_root": ("Root filesystem on LUKS", True),
    "tpm": ("TPM 2.0", True),
    "nics": ("Wired network ports", True),
    "gpu": ("GPU", True),
    "internet": ("Internet access", True),
}


@dataclass
class CheckResult:
    id: str
    title: str
    required: bool
    waivable: bool
    status: str
    detail: str


def _gib(n: int) -> str:
    return f"{n / 1024**3:.1f} GiB"


def _gb(n: int) -> str:
    return f"{n / 1000**3:.0f} GB"


# --- individual checks: each returns (status, required, detail) -------------------------------


def _os(report: dict[str, Any], _: Config | None) -> tuple[str, bool, str]:
    info = report.get("os") or {}
    if not info.get("id"):
        return FAIL, True, "cannot read /etc/os-release"
    name = info.get("pretty_name") or f"{info['id']} {info.get('version_id')}"
    if info.get("version_id") in defaults.SUPPORTED_OS.get(info["id"], ()):
        return PASS, True, name
    return FAIL, True, f"{name}: SymbiontOS v0.1 needs Ubuntu Server 24.04.x"


def _arch_uefi(report: dict[str, Any], _: Config | None) -> tuple[str, bool, str]:
    info = report.get("os") or {}
    problems = []
    if info.get("machine") != "x86_64":
        problems.append(f"architecture is {info.get('machine')}, not x86_64")
    if not info.get("uefi"):
        problems.append("booted without UEFI (no /sys/firmware/efi)")
    return (FAIL, True, "; ".join(problems)) if problems else (PASS, True, "x86_64, UEFI boot")


def _root(report: dict[str, Any], _: Config | None) -> tuple[str, bool, str]:
    priv = report.get("privileges") or {}
    if priv.get("euid") == 0:
        via = f" via sudo from {priv['sudo_user']}" if priv.get("sudo_user") else ""
        return PASS, True, f"running as root{via}"
    return FAIL, True, "not running as root; start the installer with sudo"


def _cpu_virt(report: dict[str, Any], _: Config | None) -> tuple[str, bool, str]:
    cpu = report.get("cpu")
    if not cpu:
        return FAIL, True, "cannot read /proc/cpuinfo"
    if not cpu.get("virt_flag"):
        return FAIL, True, "the CPU reports no vmx/svm flag; enable virtualization in the firmware"
    if not cpu.get("kvm_device"):
        return (
            FAIL,
            True,
            (
                f"{cpu['virt_flag']} present but /dev/kvm is missing; "
                "enable virtualization in the firmware or load the kvm module"
            ),
        )
    return PASS, True, f"{cpu.get('model') or 'CPU'}: {cpu['virt_flag']}, /dev/kvm present"


def _iommu(report: dict[str, Any], _: Config | None) -> tuple[str, bool, str]:
    iommu = (report.get("cpu") or {}).get("iommu") or {}
    table, units = iommu.get("acpi_table"), iommu.get("active_units", 0)
    if table and units:
        return PASS, False, f"{table} table, {units} IOMMU unit(s) active"
    if table:
        return (
            WARN,
            False,
            f"{table} table present but no IOMMU active (needed only for passthrough)",
        )
    return WARN, False, "no DMAR/IVRS table: VT-d may be off in the firmware (not needed in v0.1)"


def _ram(report: dict[str, Any], _: Config | None) -> tuple[str, bool, str]:
    mem = report.get("memory")
    if not mem:
        return FAIL, True, "cannot read memory size (free -b)"
    total = mem["total_bytes"]
    if total >= defaults.MIN_RAM_BYTES:
        return PASS, True, f"{_gib(total)} usable"
    return FAIL, True, f"{_gib(total)} usable, at least {_gib(defaults.MIN_RAM_BYTES)} needed"


def _disk(report: dict[str, Any], _: Config | None) -> tuple[str, bool, str]:
    storage = report.get("storage")
    if not storage:
        return FAIL, True, "cannot read the disk layout (lsblk)"
    root_free = storage["root_free_bytes"]
    vg_free = sum(vg["free_bytes"] for vg in storage.get("volume_groups") or [])
    need = defaults.MIN_FREE_DISK_BYTES
    if root_free >= need:
        return PASS, True, f"{_gb(root_free)} free on /"
    if root_free + vg_free >= need:
        # Ubuntu's guided LVM layout leaves most of a large disk unallocated.
        return (
            PASS,
            True,
            (
                f"{_gb(root_free)} free on / plus {_gb(vg_free)} unallocated in the volume group; "
                "the root volume must be extended before models are downloaded"
            ),
        )
    return FAIL, True, f"{_gb(root_free + vg_free)} available, at least {_gb(need)} needed"


def _luks_root(report: dict[str, Any], _: Config | None) -> tuple[str, bool, str]:
    root = (report.get("storage") or {}).get("root")
    if not root:
        return FAIL, True, "cannot find the device mounted at /"
    if root["luks"]:
        return PASS, True, f"/ is on {root['device']} ({' > '.join(root['chain'])})"
    return (
        FAIL,
        True,
        (
            "/ is not on an encrypted device; reinstall Ubuntu Server with LUKS encryption "
            "(docs/install.md) or waive 'luks_root'"
        ),
    )


def _tpm(report: dict[str, Any], config: Config | None) -> tuple[str, bool, str]:
    required = config is not None and config.features.luks_unlock == "tpm"
    tpm = report.get("tpm") or {}
    if tpm.get("present") and tpm.get("version_major") == 2:
        return PASS, required, "TPM 2.0 present"
    if required:
        return FAIL, True, "luks_unlock is 'tpm' but no TPM 2.0 was found"
    return WARN, False, "no TPM 2.0: TPM auto-unlock unavailable; SSH unlock (the default) works"


def _nics(report: dict[str, Any], config: Config | None) -> tuple[str, bool, str]:
    nics = report.get("nics")
    if nics is None:
        return FAIL, True, "cannot read /sys/class/net"
    wired = [n["name"] for n in hw.wired_nics(nics)]
    if len(wired) < 2:
        return (
            FAIL,
            True,
            (
                f"appliance mode needs two wired Ethernet ports (D17), found {len(wired)}: "
                f"{', '.join(wired) or 'none'}"
            ),
        )
    if config is not None:
        for key in ("lan_iface", "wan_iface"):
            value = getattr(config, key)
            if value != "auto" and value not in wired:
                return FAIL, True, f"{key} is {value!r}, which is not a wired port here: {wired}"
    detail = f"wired: {', '.join(wired)}"
    if report.get("default_route_iface"):
        detail += f"; default route via {report['default_route_iface']}"
    wireless = [n["name"] for n in nics if n["physical"] and n["wireless"]]
    if wireless:
        detail += f"; wireless: {', '.join(wireless)}"
    # D31, C7: a port the Ubuntu installer left unconfigured stays administratively down, so a
    # cable in it carries no link-local address and the Companion cannot find the box there.
    # Phase 02 configures both wired ports itself, so this is a warning, not a failure.
    down = [n["name"] for n in hw.wired_nics(nics) if n.get("admin_up") is False]
    if down:
        detail += (
            f"; warning: administratively down: {', '.join(down)}; phase 02 configures both "
            "wired ports; until then the box cannot be found over a cable in such a port (D31)"
        )
    return PASS, True, detail


def _gpu(report: dict[str, Any], config: Config | None) -> tuple[str, bool, str]:
    backend = config.backend if config is not None else "auto"
    required = backend in ("vulkan", "sycl", "cuda")
    graphics = report.get("graphics")
    if not graphics:
        return (FAIL if required else WARN), required, "cannot list PCI devices (lspci)"
    gpus = graphics["gpus"]
    vendors = {g["vendor"] for g in gpus}
    if not gpus:
        return (FAIL if required else WARN), required, "no GPU found; the engine would use the CPU"
    described = "; ".join(
        f"{g['vendor_id']}:{g['device_id']} {g['description']} (driver {g.get('driver') or 'none'})"
        for g in gpus
    )
    needs = {"cuda": "nvidia", "sycl": "intel"}.get(backend)
    if needs and needs not in vendors:
        return FAIL, True, f"backend {backend!r} needs an {needs} GPU; found {described}"
    if backend == "vulkan" and not graphics["render_nodes"]:
        return FAIL, True, f"backend 'vulkan' needs a /dev/dri render node; found {described}"
    return PASS, required, described


def _internet(report: dict[str, Any], _: Config | None) -> tuple[str, bool, str]:
    probes = report.get("internet")
    if not probes:
        return FAIL, True, "no endpoints probed"
    down = [p for p in probes if not p["reachable"]]
    if down:
        listed = ", ".join(f"{p['url']} ({p['error']})" for p in down)
        return FAIL, True, f"unreachable: {listed}"
    return PASS, True, f"{len(probes)} download endpoints reachable"


_EVALUATORS = {
    "os": _os,
    "arch_uefi": _arch_uefi,
    "root": _root,
    "cpu_virt": _cpu_virt,
    "iommu": _iommu,
    "ram": _ram,
    "disk": _disk,
    "luks_root": _luks_root,
    "tpm": _tpm,
    "nics": _nics,
    "gpu": _gpu,
    "internet": _internet,
}


def evaluate_checks(report: dict[str, Any], config: Config | None) -> list[CheckResult]:
    """Turn a detection report into check results, applying the config's waivers."""
    waivers = set(config.preflight_waivers) if config is not None else set()
    unknown = sorted(waivers - set(CHECKS))
    if unknown:
        raise PhaseError("checks", f"preflight_waivers names unknown checks: {', '.join(unknown)}")
    locked = sorted(w for w in waivers if not CHECKS[w][1])
    if locked:
        raise PhaseError("checks", f"these checks cannot be waived: {', '.join(locked)}")
    results = []
    for check_id, (title, waivable) in CHECKS.items():
        status, required, detail = _EVALUATORS[check_id](report, config)
        if status == FAIL and check_id in waivers:
            status, detail = WAIVED, f"{detail} (waived in config.json)"
        results.append(CheckResult(check_id, title, required, waivable, status, detail))
    return results


class PreflightPhase(Phase):
    id = "00_preflight"
    name = "preflight"
    title = "Preflight checks"

    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self.report: dict[str, Any] | None = None
        self.hardware_path = ctx.state_dir / defaults.HARDWARE_FILE

    def check(self) -> bool:
        return False

    def run(self) -> None:
        emit = self.ctx.emitter.emit
        with self.step("detect", pct=0, msg="detecting hardware"):
            report = hw.detect_all(self.ctx.host)
        for error in report["errors"]:
            emit(self.id, "detect", "warning", msg=error)

        self.current_step = "checks"
        results = evaluate_checks(report, self.ctx.config)
        for i, result in enumerate(results, start=1):
            pct = round(90 * i / len(results))
            emit(
                self.id,
                result.id,
                EVENT_STATUS[result.status],
                pct=pct,
                msg=f"{result.title}: {result.detail}",
            )
        failed = [r.id for r in results if r.required and r.status == FAIL]
        report["preflight"] = {
            "passed": not failed,
            "failed": failed,
            "checks": [asdict(r) for r in results],
        }
        report["_generated_by"] = f"symbiont-install {__version__} phase {self.id}"
        report["_generated_at"] = utc_timestamp()
        self.report = report

        # Written even when checks fail: the Companion shows the report either way.
        self.current_step = "report"
        if not self.ctx.dry_run:
            atomic_write_text(
                self.hardware_path, json.dumps(report, indent=2, sort_keys=True) + "\n"
            )
        emit(self.id, "report", "done", pct=95, msg="hardware report", data=report)
        if failed:
            raise PhaseError("checks", f"required checks failed: {', '.join(failed)}")

    def verify(self) -> None:
        if self.ctx.dry_run:
            report = self.report or {}
        else:
            try:
                report = json.loads(self.hardware_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise PhaseError("verify", f"cannot read {self.hardware_path}: {exc}") from exc
        if not (report.get("preflight") or {}).get("passed"):
            raise PhaseError("verify", "hardware.json does not record a passing preflight")


PHASE = PreflightPhase
