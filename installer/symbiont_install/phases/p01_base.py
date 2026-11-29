"""Phase 01_base: the base system (Plan 4.1; T03).

In this order:

0. ``needrestart``: before its first apt call, the file that makes needrestart list what needs a
   restart and restart nothing on its own, for Ubuntu's automatic upgrades as for the installer's
   runs (D118).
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
6. ``automatic-upgrades``: Ubuntu's automatic upgrades stay and leave alone what this phase
   upgrades under its checks: the kernel's packages and linux-firmware, libvirt, nftables and the
   GPU's user space, read from dpkg after the install; their two timers do not catch a missed run
   up at a boot (D119).
7. ``sysctl``, 8. ``governor``, 9. ``accounts`` (the engine's account ``symbiont-llm`` with the
   groups of the render node), 10. ``root-volume`` (D29: the logical volume of ``/`` into all free
   space of its volume group, then the filesystem; checked exactly in the same step).
11. ``restart-due``: needrestart's own list in batch mode, the services and the kernel's state,
    through the wait reports; "not read" where needrestart is absent (R49).

Every package operation is preceded by a simulation, and a simulation that would remove a package
this phase does not name stops it. ``check()`` needs no network. The phase does not reboot; its
final progress event says whether a reboot is pending and which packages changed.

Gotchas: G15 (return codes), G17 (files from Python), G36 (dpkg repair, resumable).
"""

from __future__ import annotations

import json
import re
from typing import Any

from symbiont_install import defaults, files, waits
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
NEEDRESTART = "/usr/sbin/needrestart"
SOURCE_QUERY = "-f=${db:Status-Abbrev}\t${Package}\t${source:Package}\n"


def timer_dropin(timer: str) -> str:
    return f"/etc/systemd/system/{timer}.d/{defaults.APT_TIMER_DROPIN}"


def parse_needrestart_batch(text: str) -> dict[str, Any]:
    """needrestart's batch mode (``-b``): the units of its NEEDRESTART-SVC lines and the kernel's
    state (NEEDRESTART-KCUR, -KEXP, -KSTA: 0 unknown, 1 none pending, 2 an ABI-compatible upgrade
    pending, 3 a version upgrade pending)."""
    services: list[str] = []
    kernel: dict[str, Any] = {}
    for line in text.splitlines():
        key, sep, value = line.partition(":")
        value = value.strip()
        if not sep:
            continue
        if key == "NEEDRESTART-SVC" and value:
            services.append(value)
        elif key == "NEEDRESTART-KCUR":
            kernel["current"] = value
        elif key == "NEEDRESTART-KEXP":
            kernel["expected"] = value
        elif key == "NEEDRESTART-KSTA":
            kernel["state"] = int(value) if value.isdigit() else value
    return {"services": sorted(set(services)), "kernel": kernel}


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
        self.written: list[str] = []
        self.to_write: list[str] = []  # a dry run's files that differ from their renders
        self.upgrades: dict[str, Any] | None = None
        self.restart_due: dict[str, Any] | str = "not read: the phase did not run"
        self.restart_due_s: float | None = None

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
            defaults.NEEDRESTART_CONF: render_template("needrestart/symbiont.conf.tmpl", {}),
        }

    def gpu_userspace(self) -> list[str]:
        """R50 d: the installed binary packages built from mesa's source, and libvulkan1."""
        result = self.ctx.runner.run(
            ["dpkg-query", "-W", SOURCE_QUERY], timeout=60, ok_codes=(0, 1)
        )
        names = set(defaults.GPU_USERSPACE_PACKAGES)
        for line in result.stdout.splitlines():
            status, _, rest = line.partition("\t")
            name, _, source = rest.partition("\t")
            if status.strip() == "ii" and source.strip() == defaults.GPU_USERSPACE_SOURCE:
                names.add(name.strip())
        return sorted(names)

    def blacklist(self) -> list[str]:
        """D119: the entries, each installed package of the GPU's user space as its escaped name
        with "$", the form unattended-upgrade builds itself."""
        return [*defaults.UNATTENDED_BLACKLIST, *(re.escape(p) + "$" for p in self.gpu_userspace())]

    def upgrade_files(self, entries: list[str] | None = None) -> dict[str, str]:
        """The apt file of Ubuntu's automatic upgrades and the two timers' drop-ins (D119)."""
        entries = self.blacklist() if entries is None else entries
        lines = "\n".join(f'    "{e}";' for e in entries)
        out = {
            defaults.UNATTENDED_CONF: render_template(
                "apt/52symbiont-unattended-upgrades.tmpl", {"entries": lines}, comment="//"
            )
        }
        dropin = render_template("systemd/apt-timer-no-catch-up.conf.tmpl", {})
        out.update({timer_dropin(t): dropin for t in defaults.APT_TIMERS})
        return out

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
        for path, text in {**self.rendered(), **self.upgrade_files()}.items():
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
        with self.step("needrestart", pct=2, msg="needrestart lists and restarts nothing (D118)"):
            self._needrestart(dry)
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
        with self.step(
            "automatic-upgrades", pct=60, msg="Ubuntu's upgrades leave this phase's packages alone"
        ):
            self._automatic_upgrades(dry)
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
        with self.step("restart-due", pct=95, msg="what needs a restart, by needrestart's list"):
            self._restart_due(dry)

    def _needrestart(self, dry: bool) -> None:
        path, text = defaults.NEEDRESTART_CONF, self.rendered()[defaults.NEEDRESTART_CONF]
        if dry:
            same = files.same(self.ctx.host, path, text, FILE_MODE)
            if not same:
                self.to_write.append(path)
            self._dry("needrestart", f"{path} in place: {same}")
            return
        if files.install(self.ctx.host, path, text, FILE_MODE):
            self.written.append(path)

    def _automatic_upgrades(self, dry: bool) -> None:
        step, host = "automatic-upgrades", self.ctx.host
        entries = self.blacklist()
        texts = self.upgrade_files(entries)
        self.upgrades = {"blacklist": entries}
        if dry:
            differ = [p for p, t in texts.items() if not files.same(host, p, t, FILE_MODE)]
            self.upgrades["to_write"] = differ
            self.to_write.extend(differ)
            self._dry(
                step, f"to write: {', '.join(differ) or 'nothing'}; entries {', '.join(entries)}"
            )
            return
        changed = [p for p, t in texts.items() if files.install(host, p, t, FILE_MODE)]
        self.written.extend(changed)
        self.upgrades["written"] = changed
        if any(p != defaults.UNATTENDED_CONF for p in changed):
            self._run(["systemctl", "daemon-reload"], step)
            self.upgrades["daemon_reload"] = True

    def _restart_due(self, dry: bool) -> None:
        """R49: needrestart's list through the wait reports; no measured duration yet, so its
        report says "not measured"; its seconds, the first measurement, go into the record."""
        step = "restart-due"
        if dry:
            self.restart_due = "not read: dry run"
            self._dry(step, "needrestart -b is read by the run")
            return
        if not self.ctx.host.path(NEEDRESTART).exists():
            self.restart_due = "not read: needrestart is not installed"
            return
        what = "needrestart's list (needrestart -b)"
        start = self.ctx.host.monotonic()
        result = waits.watch(
            lambda: self.ctx.runner.run(
                ["needrestart", "-b"], timeout=None, ok_codes=tuple(range(256))
            ),
            what=what,
            measured_s=None,
            report=lambda msg, data: self.ctx.emitter.emit(
                self.id, step, "running", msg=msg, data=data
            ),
            monotonic=self.ctx.host.monotonic,
            wait=self.ctx.host.wait,
            unmeasured=f"{what}: not measured; waited for without a measured duration (R49)",
        )
        self.restart_due_s = round(self.ctx.host.monotonic() - start, 3)
        if result.returncode != 0:
            self.restart_due = f"not read: needrestart -b exited {result.returncode}"
            return
        self.restart_due = parse_needrestart_batch(result.stdout)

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
        host = self.ctx.host
        for path, text in {**self.rendered(), **self.upgrade_files()}.items():
            if not files.same(host, path, text, FILE_MODE):
                raise PhaseError("verify", f"{path} differs from its render")

    def final_data(self) -> dict[str, Any]:
        versions = self.apt.versions(PACKAGES)
        return {
            "reboot_required": self.apt.reboot_required(),
            "restart_due": self.restart_due,
            "restart_due_s": self.restart_due_s,
            "written": list(self.written),
            "to_write": list(self.to_write),
            "automatic_upgrades": self.upgrades,
            "packages": dict(self.record),
            "named": {p: versions[p][0] for p in PACKAGES if p in versions},
            "root_volume": self.volume,
        }


PHASE = BasePhase
