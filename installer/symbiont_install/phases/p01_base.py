"""Phase 01_base: the base system (Plan 4.1; T03).

In this order:

1. ``dpkg-repair``: finish a half-configured dpkg (G36).
2. ``apt-update``: refresh the package lists.
3. ``upgrade``: bring the installed packages up to date with ``apt-get upgrade --with-new-pkgs``:
   new dependencies may come (a newer HWE kernel), nothing is removed, Ubuntu's phasing is
   respected and what it holds back is reported.
4. ``install``: the HWE stack (D4, D42), the Vulkan driver, loader and tools (D42) and
   ``wpasupplicant`` (D40: a later switch to a Wi-Fi uplink must not need the internet it is
   about to provide; a cabled install has none).
5. ``purge-snapd``: purge snapd; the only other removal allowed is ``ubuntu-server-minimal``, a
   metapackage that depends on snapd on noble (approved in the T03 plan review, A4); then a pin
   keeps snapd from coming back.
6. ``sysctl``, 7. ``governor``, 8. ``accounts`` (the engine's account ``symbiont-llm`` with the
   groups of the render node), 9. ``root-volume`` (D29: the logical volume of ``/`` into all free
   space of its volume group, then the filesystem; checked exactly in the same step).

Every package operation is preceded by a simulation, and a simulation that would remove a package
this phase does not name stops it. ``check()`` needs no network. The phase does not reboot; its
final progress event says whether a reboot is pending and which packages changed.

Gotchas: G15 (return codes), G17 (files from Python), G36 (dpkg repair, resumable).
"""

from __future__ import annotations

import json
from typing import Any

from symbiont_install import defaults, files
from symbiont_install.apt import Apt, Simulation, absent, installed
from symbiont_install.phases.base import Phase, PhaseError
from symbiont_install.templates import render_template

PACKAGES = (
    "linux-generic-hwe-24.04",
    "mesa-vulkan-drivers",
    "libvulkan1",
    "vulkan-tools",
    "wpasupplicant",
)
PURGE = ("snapd",)
PURGE_ALLOWED = ("snapd", "ubuntu-server-minimal")
UPGRADE_ARGS = ("upgrade", "--with-new-pkgs")
CPU_GLOB = "devices/system/cpu/cpu[0-9]*/cpufreq"
FILE_MODE = 0o644


def sysctl_settings(text: str) -> list[tuple[str, str]]:
    """``key = value`` lines of a sysctl.d file, comments skipped."""
    settings = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(("#", ";")):
            continue
        key, sep, value = line.partition("=")
        if sep:
            settings.append((key.strip(), value.strip()))
    return settings


def parse_dumpe2fs(text: str) -> tuple[int, int] | None:
    """Block count and block size from ``dumpe2fs -h``."""
    fields = {}
    for line in text.splitlines():
        key, sep, value = line.partition(":")
        if sep:
            fields[key.strip()] = value.strip()
    try:
        return int(fields["Block count"]), int(fields["Block size"])
    except (KeyError, ValueError):
        return None


class BasePhase(Phase):
    id = "01_base"
    name = "base"
    title = "Base system"

    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self.apt = Apt(self)
        self.record: dict[str, Any] = {"installed": [], "upgraded": [], "removed": [], "held": []}
        self.volume: dict[str, Any] | None = None

    # --- rendered files -------------------------------------------------------------------

    def rendered(self) -> dict[str, str]:
        return {
            defaults.SYSCTL_CONF: render_template("sysctl/60-symbiont.conf.tmpl", {}),
            defaults.GOVERNOR_TMPFILES: render_template(
                "tmpfiles/symbiont-governor.conf.tmpl", {"governor": defaults.CPU_GOVERNOR}
            ),
            defaults.APT_PIN: render_template(
                "apt/symbiont-no-snapd.tmpl", {}, comment="Explanation:"
            ),
        }

    # --- readings -------------------------------------------------------------------------

    def _run(self, argv, step, *, ok_codes=(0,), timeout=120.0):
        result = self.ctx.runner.run(argv, timeout=timeout, ok_codes=ok_codes)
        if not result.ok:
            last = (result.stderr.strip() or result.stdout.strip()).splitlines()[-1:]
            raise PhaseError(step, f"{argv[0]} exited {result.returncode}: {''.join(last)}")
        return result

    def sysctl_ok(self) -> bool:
        for key, value in sysctl_settings(self.rendered()[defaults.SYSCTL_CONF]):
            live = self.ctx.host.read(self.ctx.host.proc_root / "sys" / key.replace(".", "/"))
            if live is None or live.split() != value.split():
                return False
        return True

    def cpufreq_dirs(self):
        return sorted(self.ctx.host.sys_root.glob(CPU_GLOB))

    def governor_available(self) -> bool:
        dirs = self.cpufreq_dirs()
        if not dirs:
            return False
        available = self.ctx.host.read(dirs[0] / "scaling_available_governors") or ""
        return defaults.CPU_GOVERNOR in available.split()

    def governor_ok(self) -> bool:
        if not self.governor_available():
            return True  # nothing this phase can set; reported as a warning when it runs
        return all(
            self.ctx.host.read(d / "scaling_governor") == defaults.CPU_GOVERNOR
            for d in self.cpufreq_dirs()
        )

    def account_groups(self) -> list[str] | None:
        result = self.ctx.runner.run(
            ["id", "-nG", defaults.ENGINE_USER], timeout=30, ok_codes=(0, 1)
        )
        return result.stdout.split() if result.returncode == 0 else None

    def account_ok(self) -> bool:
        groups = self.account_groups()
        return groups is not None and all(g in groups for g in defaults.ENGINE_GROUPS)

    def root_volume(self, step: str = "root-volume") -> dict[str, Any] | None:
        """Where / lives in LVM: device, filesystem, LV size, VG size and free, extent size.

        None when / is not on a logical volume (nothing to extend).
        """
        found = self._run(["findmnt", "-n", "-o", "SOURCE,FSTYPE", "/"], step).stdout.split()
        if len(found) < 2:
            raise PhaseError(step, "findmnt names no source for /")
        device, fstype = found[0], found[1]
        lvs = self.ctx.runner.run(
            [
                "lvs",
                "--reportformat",
                "json",
                "--units",
                "b",
                "--nosuffix",
                "-o",
                "vg_name,lv_name,lv_path,lv_size",
                device,
            ],
            timeout=60,
            ok_codes=(0,),
        )
        if not lvs.ok:
            return None
        try:
            lv = json.loads(lvs.stdout)["report"][0]["lv"][0]
            vg_name = lv["vg_name"]
        except (json.JSONDecodeError, KeyError, IndexError, TypeError):
            return None
        vgs = self._run(
            [
                "vgs",
                "--reportformat",
                "json",
                "--units",
                "b",
                "--nosuffix",
                "-o",
                "vg_name,vg_size,vg_free,vg_extent_size",
                vg_name,
            ],
            step,
            timeout=60,
        )
        try:
            vg = json.loads(vgs.stdout)["report"][0]["vg"][0]
            return {
                "device": device,
                "fstype": fstype,
                "vg": vg_name,
                "lv": lv["lv_name"],
                "lv_path": lv["lv_path"],
                "lv_size": int(lv["lv_size"]),
                "vg_size": int(vg["vg_size"]),
                "vg_free": int(vg["vg_free"]),
                "extent": int(vg["vg_extent_size"]),
            }
        except (json.JSONDecodeError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise PhaseError(step, f"cannot read the volume group {vg_name}: {exc}") from exc

    def filesystem_size(self, device: str, step: str) -> int:
        out = self._run(["dumpe2fs", "-h", device], step, timeout=60).stdout
        parsed = parse_dumpe2fs(out)
        if parsed is None:
            raise PhaseError(step, f"dumpe2fs printed no block count for {device}")
        return parsed[0] * parsed[1]

    def volume_ok(self, info: dict[str, Any] | None, step: str = "root-volume") -> bool:
        if info is None:
            return True
        if info["vg_free"] >= info["extent"]:
            return False
        if info["fstype"] != "ext4":
            return True  # not grown by this phase; reported
        return self.filesystem_size(info["device"], step) == info["lv_size"]

    # --- the phase ------------------------------------------------------------------------

    def check(self) -> bool:
        apt = self.apt
        versions = apt.versions(PACKAGES + PURGE)
        if not all(installed(versions.get(p)) for p in PACKAGES):
            return False
        if not all(absent(versions.get(p)) for p in PURGE):
            return False
        if not apt.audit_clean():
            return False
        if not apt.simulate(UPGRADE_ARGS, "check").changes_nothing:
            return False
        host = self.ctx.host
        for path, text in self.rendered().items():
            if not files.same(host, path, text, FILE_MODE):
                return False
        if not (self.sysctl_ok() and self.governor_ok() and self.account_ok()):
            return False
        self.volume = self.root_volume("check")
        return self.volume_ok(self.volume, "check")

    def _note(self, sim: Simulation) -> None:
        for name, old, new in sim.installs:
            key = "upgraded" if old is not None else "installed"
            self.record[key].append([name, old, new] if old is not None else [name, new])
        for name, version in sim.removals:
            self.record["removed"].append([name, version])
        self.record["held"].extend(h for h in sim.held if h not in self.record["held"])

    def _dry(self, step: str, msg: str) -> None:
        self.ctx.emitter.emit(self.id, step, "done", msg=f"dry run: {msg}")

    def run(self) -> None:
        apt, host, dry = self.apt, self.ctx.host, self.ctx.dry_run
        with self.step("dpkg-repair", pct=5, msg="finishing any interrupted package work (G36)"):
            if dry:
                self._dry("dpkg-repair", f"dpkg --audit is clean: {apt.audit_clean()}")
            else:
                apt.repair("dpkg-repair")
        with self.step("apt-update", pct=10, msg="refreshing the package lists"):
            if not dry:
                apt.update("apt-update")
        with self.step("upgrade", pct=20, msg="bringing the installed packages up to date"):
            self._note(apt.simulate_and_apply(UPGRADE_ARGS, "upgrade"))
        with self.step("install", pct=40, msg="HWE stack, Vulkan, wpasupplicant"):
            self._note(apt.simulate_and_apply(("install", *PACKAGES), "install"))
        with self.step("purge-snapd", pct=55, msg="purging snapd"):
            self._note(apt.simulate_and_apply(("purge", *PURGE), "purge-snapd", PURGE_ALLOWED))
            if not dry:
                files.install(host, defaults.APT_PIN, self.rendered()[defaults.APT_PIN], FILE_MODE)
        with self.step("sysctl", pct=65, msg="IPv4 forwarding and gateway hardening"):
            if not dry:
                text = self.rendered()[defaults.SYSCTL_CONF]
                files.install(host, defaults.SYSCTL_CONF, text, FILE_MODE)
                self._run(["sysctl", "-p", str(host.path(defaults.SYSCTL_CONF))], "sysctl")
        with self.step("governor", pct=72, msg=f"CPU governor {defaults.CPU_GOVERNOR}"):
            self._governor(dry)
        with self.step("accounts", pct=80, msg=f"the engine's account {defaults.ENGINE_USER}"):
            self._account(dry)
        with self.step("root-volume", pct=90, msg="the root volume into all free space (D29)"):
            self._extend(dry)

    def _governor(self, dry: bool) -> None:
        host = self.ctx.host
        if not self.governor_available():
            self.ctx.emitter.emit(
                self.id,
                "governor",
                "warning",
                msg=f"this CPU offers no {defaults.CPU_GOVERNOR} governor; left as it is",
            )
        if dry:
            return
        text = self.rendered()[defaults.GOVERNOR_TMPFILES]
        files.install(host, defaults.GOVERNOR_TMPFILES, text, FILE_MODE)
        if self.governor_available():
            path = str(host.path(defaults.GOVERNOR_TMPFILES))
            self._run(["systemd-tmpfiles", "--create", path], "governor")

    def _account(self, dry: bool) -> None:
        missing = []
        for group in defaults.ENGINE_GROUPS:
            got = self.ctx.runner.run(["getent", "group", group], timeout=30, ok_codes=(0, 2))
            if not (got.ok and got.stdout.strip()):
                missing.append(group)
        if missing:
            raise PhaseError("accounts", f"groups missing on this box: {', '.join(missing)}")
        groups = self.account_groups()
        if dry:
            self._dry("accounts", f"{defaults.ENGINE_USER} exists: {groups is not None}")
            return
        joined = ",".join(defaults.ENGINE_GROUPS)
        if groups is None:
            self._run(
                [
                    "useradd",
                    "--system",
                    "--no-create-home",
                    "--home-dir",
                    "/nonexistent",
                    "--shell",
                    "/usr/sbin/nologin",
                    "--user-group",
                    "--groups",
                    joined,
                    defaults.ENGINE_USER,
                ],
                "accounts",
            )
        elif not all(g in groups for g in defaults.ENGINE_GROUPS):
            self._run(["usermod", "--append", "--groups", joined, defaults.ENGINE_USER], "accounts")

    def _extend(self, dry: bool) -> None:
        step = "root-volume"
        info = self.root_volume(step)
        if info is None:
            self.ctx.emitter.emit(
                self.id, step, "warning", msg="/ is not on a logical volume; nothing to extend"
            )
            return
        if dry:
            self._dry(step, f"{info['vg_free']} bytes free in {info['vg']}")
            self.volume = info
            return
        if info["vg_free"] >= info["extent"]:
            self._run(["lvextend", "-l", "+100%FREE", info["lv_path"]], step, timeout=600)
        if info["fstype"] == "ext4":
            self._run(["resize2fs", info["device"]], step, timeout=3600)
        else:
            self.ctx.emitter.emit(
                self.id, step, "warning", msg=f"/ is {info['fstype']}, not grown by this phase"
            )
        # D29, checked in the same step: no cut between the extension and its check.
        self.volume = self.root_volume(step)
        if not self.volume_ok(self.volume, step):
            raise PhaseError(step, "the root volume or its filesystem does not fill the group")

    def verify(self) -> None:
        if self.ctx.dry_run:
            return
        versions = self.apt.versions(PACKAGES + PURGE)
        missing = [p for p in PACKAGES if not installed(versions.get(p))]
        if missing:
            raise PhaseError("verify", f"not installed: {', '.join(missing)}")
        if not all(absent(versions.get(p)) for p in PURGE):
            raise PhaseError("verify", "snapd is still installed")
        if not self.sysctl_ok():
            raise PhaseError("verify", "the sysctl readback differs from 60-symbiont.conf")
        if not self.governor_ok():
            raise PhaseError("verify", f"not every CPU runs {defaults.CPU_GOVERNOR}")
        if not self.account_ok():
            raise PhaseError("verify", f"{defaults.ENGINE_USER} lacks its groups")
        if not self.volume_ok(self.volume, "verify"):
            raise PhaseError("verify", "the root volume does not fill its volume group")

    def final_data(self) -> dict[str, Any]:
        versions = self.apt.versions(PACKAGES)
        return {
            "reboot_required": self.apt.reboot_required(),
            "packages": dict(self.record),
            "named": {p: versions[p][0] for p in PACKAGES if p in versions},
            "root_volume": self.volume,
        }


PHASE = BasePhase
