"""Phase 06_kvm: KVM and libvirt, the two networks, the base image, the two VMs (Plan 4.1; T05).

D68, D75 to D78. In this order, ``check()`` first and read-only:

1. ``inputs``: config.json, the roles phase 02 kept (the WAN), the include line at the end of
   phase 02's ruleset (D75 item 1).
2. ``packages``: QEMU, libvirt, guestfs-tools, xmllint, dnsmasq-base and the ISC DHCP client of
   the image tools' appliance, without recommends, after a simulation that may remove nothing.
3. ``kvm``: ``/dev/kvm`` and ``virt-host-validate qemu`` without a FAIL line.
4. ``libvirt``: the system instance answers as its packages set it up, and starts at boot.
5. ``default-network``: libvirt's default network stopped and removed.
6. ``firewall``: the bridges' part of phase 02's table, checked with ``nft -c -f`` in a scratch
   directory, then a load of /etc/nftables.conf; libvirt's own tables stay (G6, G7).
7. ``networks``: the Vault's (no forward element, ever: refused before it is defined and after
   libvirt gives it back) and the Studio's (NAT), each with one static reservation (G26),
   validated, defined, started, set to start with libvirt.
8. ``space``, ``image``: the image directory (root, 0711) and its free space; the pinned cloud
   image (D77) by size and sha256, kept once verified.
9. ``base``: the base image, a copy grown in place and customised in four passes (vmimage.py).
10. ``keypair``: the host's key pair for the VMs, made on the box and kept.
11. ``disks``: each VM's disk on the base, with its seed, its host key (made on the host, so the
    host knows it before the first connection) and the login key.
12. ``domains``, ``boot``: the hardened domains validated, guarded (one interface, on its own
    network), defined, autostarted, started; SSH by key with the known host key, then cloud-init.
13. ``sockets``: the engine's key-checking ports on the two bridge gateway addresses (D68): per
    bridge and selected role a socket with ``FreeBind=yes`` and a proxy of its own joined to the
    engine's namespace; no engine unit and no loopback socket of phase 04 changes.

Verify: both networks active, persistent and autostarted, read back from libvirt; the Vault's
without a forward element; both domains running with the row's hardening; inside each VM over SSH
Docker, compose v2, pandoc and python3 answer and Docker is active; the two machine ids differ
and neither is the host's; from inside each VM, without the key, ``/health`` 200 and
``/v1/models`` 401 on the engine's ports at its gateway; from the host the loopback ports 200 with
the key and 401 without and with a wrong one; the namespace probe of phase 04 (D68).

Gotchas: G6, G7, G25, G26 (docs/troubleshooting.md).
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import stat
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from symbiont_install import defaults, download, engine, files, kvm, network, vmimage, waits
from symbiont_install.apt import Apt, installed, parse_dpkg_query, parse_simulation
from symbiont_install.phases.base import Phase, PhaseError
from symbiont_install.phases.p04_engine import verify_rejection
from symbiont_install.proc import CommandError, CommandResult

# The host's packages (the plan's 4.2, R3 and R4): installed without recommends.
PACKAGES = (
    "qemu-system-x86",
    "qemu-utils",
    "libvirt-daemon-system",
    "libvirt-clients",
    "guestfs-tools",
    "libxml2-utils",
    "dnsmasq-base",
    "isc-dhcp-client",
)
LIBVIRTD = "libvirtd.service"
DEFAULT_NETWORK = "default"
PART_MODE = 0o644
SSH_POLL_S = 5.0
GIB = 1024**3


class KvmPhase(Phase):
    id = "06_kvm"
    name = "kvm"
    title = "KVM and libvirt"

    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self.apt = Apt(self)
        self.machines = kvm.vms()
        self.wan: str | None = None
        self.record: dict[str, Any] = {
            "packages": {"installed": []},
            "kvm_warnings": [],
            "libvirtd_enabled_by_phase": False,
            "default_network": None,
            "part_changed": False,
            "tables_kept": None,
            "networks": {},
            "free_bytes": None,
            "image_fetched": False,
            "fetched_bytes": 0,
            "base_built": False,
            "login_key": None,
            "disks_built": [],
            "domains_defined": [],
            "domains_started": [],
            "boot_seconds": {},
            "cloud_init": {},
            "domains": {},
            "vms": {},
            "sockets_changed": [],
            "engine_from_vms": {},
            "key_codes": {},
            "namespace": None,
        }
        self.started_at: dict[str, float] = {}
        self.key: str | None = None

    # --- inputs ---------------------------------------------------------------------------

    @property
    def config(self):
        if self.ctx.config is None:
            raise PhaseError("inputs", "phase 06 needs config.json")
        return self.ctx.config

    def inputs(self, step: str) -> None:
        _ = self.config
        roles = network.read_roles(self.ctx.state_dir)
        if not roles or not roles.get("wan"):
            raise PhaseError(step, f"no {defaults.NETWORK_FILE}: phase 02 has not run")
        self.wan = roles["wan"]
        base = files.read(self.ctx.host, defaults.NFTABLES_CONF) or ""
        if base.splitlines().count(kvm.include_line()) != 1:
            raise PhaseError(
                step,
                f"{defaults.NFTABLES_CONF} does not end with the include of the later phases' "
                "parts (D75): run phase 02 first",
            )

    # --- commands -------------------------------------------------------------------------

    def _run(
        self, argv, step: str, *, ok_codes=(0,), timeout: float = 120.0, env=None
    ) -> CommandResult:
        result = self.ctx.runner.run(argv, timeout=timeout, ok_codes=ok_codes, env=env)
        if not result.ok:
            last = (result.stderr.strip() or result.stdout.strip()).splitlines()[-3:]
            raise PhaseError(step, f"{argv[0]} exited {result.returncode}: {' / '.join(last)}")
        return result

    def virsh(self, *args: str, step: str, ok_codes=(0,), timeout: float = 120.0):
        return self._run([*kvm.VIRSH, *args], step, ok_codes=ok_codes, timeout=timeout)

    def quiet(self, argv, *, ok_codes=(0, 1), timeout: float = 60.0) -> CommandResult:
        """A reading whose failure is an answer, not an error."""
        return self.ctx.runner.run(argv, timeout=timeout, ok_codes=ok_codes)

    def unit_state(self, verb: str, unit: str) -> str:
        return self.quiet(["systemctl", verb, unit], ok_codes=(0, 1, 3, 4)).stdout.strip()

    @contextlib.contextmanager
    def scratch(self, prefix: str) -> Iterator[Path]:
        """A directory private to root under /run, removed afterwards whatever happens."""
        run_dir = self.ctx.host.path("/run")
        run_dir.mkdir(parents=True, exist_ok=True)
        path = Path(tempfile.mkdtemp(prefix=prefix, dir=run_dir))  # mode 0700
        try:
            yield path
        finally:
            shutil.rmtree(path, ignore_errors=True)

    # --- readings -------------------------------------------------------------------------

    def packages_installed(self) -> bool:
        versions = self.apt.versions(PACKAGES)
        return all(installed(versions.get(p)) for p in PACKAGES)

    def kvm_device(self) -> bool:
        return (self.ctx.host.dev_root / "kvm").exists()

    def libvirt_answers(self) -> bool:
        return self.quiet([*kvm.VIRSH, "version"]).returncode == 0

    def defined_networks(self) -> list[str]:
        result = self.quiet([*kvm.VIRSH, "net-list", "--all", "--name"])
        return [line.strip() for line in result.stdout.splitlines() if line.strip()]

    def net_info(self, name: str) -> dict[str, str]:
        result = self.quiet([*kvm.VIRSH, "net-info", name])
        return kvm.parse_net_info(result.stdout) if result.returncode == 0 else {}

    def net_xml(self, name: str, *, inactive: bool = False) -> str | None:
        argv = [*kvm.VIRSH, "net-dumpxml", *(["--inactive"] if inactive else []), name]
        result = self.quiet(argv)
        return result.stdout if result.returncode == 0 else None

    def network_ok(self, machine: kvm.Vm) -> bool:
        info = self.net_info(machine.network)
        if not all(info.get(k) == "yes" for k in ("active", "persistent", "autostart")):
            return False
        text = self.net_xml(machine.network)
        if text is None:
            return False
        try:
            verdicts = kvm.network_verdicts(text, machine)
            if machine.isolated:
                kvm.refuse_forward(text)
        except kvm.GuardError:
            return False
        return all(verdicts.values())

    def part_text(self) -> str:
        return kvm.render_bridges_part(self.machines, self.wan)

    def tables(self) -> list[str]:
        result = self.quiet(["nft", "list", "tables"], ok_codes=(0,))
        return sorted(line.strip() for line in result.stdout.splitlines() if line.strip())

    def guard_first(self) -> bool:
        result = self.quiet(["nft", "list", "chain", "inet", defaults.NFT_TABLE, "input"])
        return result.returncode == 0 and kvm.guard_first(result.stdout, self.machines)

    def path(self, absolute: str) -> Path:
        return self.ctx.host.path(absolute)

    def vm_record(self) -> dict[str, Any]:
        return vmimage.read_record(self.ctx.state_dir)

    def cloud_ok(self, record: dict[str, Any]) -> bool:
        kept = record.get("cloud_image") or {}
        return kept.get("sha256") == vmimage.CLOUD_IMAGE.sha256 and vmimage.same_stamp(
            self.path(vmimage.cloud_path()), kept
        )

    def base_inputs(self) -> str:
        return vmimage.base_inputs(vmimage.render_sudoers(), vmimage.render_sshd())

    def base_finished(self, record: dict[str, Any]) -> bool:
        kept = record.get("base") or {}
        return kept.get("inputs") == self.base_inputs() and vmimage.same_stamp(
            self.path(vmimage.base_path()), kept
        )

    def login_pair_ok(self) -> bool:
        private = self.path(vmimage.login_key())
        try:
            st = private.lstat()
        except FileNotFoundError:
            return False
        if not stat.S_ISREG(st.st_mode) or stat.S_IMODE(st.st_mode) != 0o600:
            return False
        return Path(f"{private}.pub").is_file()

    def disk_ok(self, machine: kvm.Vm, record: dict[str, Any]) -> bool:
        disk = self.path(vmimage.disk_path(machine.domain))
        base = self.path(vmimage.base_path())
        kept = (record.get("disks") or {}).get(machine.key) or {}
        if not disk.is_file() or not base.is_file():
            return False
        if kept.get("base_inode") != base.stat().st_ino:
            return False
        info = self.quiet(vmimage.info_argv(str(disk)), ok_codes=(0,))
        try:
            backing = json.loads(info.stdout or "{}").get("backing-filename")
        except json.JSONDecodeError:
            return False
        return info.ok and backing == str(base)

    def defined_domains(self) -> list[str]:
        result = self.quiet([*kvm.VIRSH, "list", "--all", "--name"])
        return [line.strip() for line in result.stdout.splitlines() if line.strip()]

    def dom_info(self, domain: str) -> dict[str, str]:
        result = self.quiet([*kvm.VIRSH, "dominfo", domain])
        return kvm.parse_dominfo(result.stdout) if result.returncode == 0 else {}

    def dom_xml(self, domain: str, *, inactive: bool = False) -> str | None:
        argv = [*kvm.VIRSH, "dumpxml", *(["--inactive"] if inactive else []), domain]
        result = self.quiet(argv)
        return result.stdout if result.returncode == 0 else None

    def disk_arg(self, machine: kvm.Vm) -> str:
        return str(self.path(vmimage.disk_path(machine.domain)))

    def domain_verdicts(self, machine: kvm.Vm, text: str) -> dict[str, bool]:
        return kvm.domain_verdicts(text, machine, self.config.vm_ram_gb, self.disk_arg(machine))

    def domain_ok(self, machine: kvm.Vm) -> bool:
        info = self.dom_info(machine.domain)
        if info.get("state") != "running" or info.get("autostart") != "enable":
            return False
        text = self.dom_xml(machine.domain)
        if text is None:
            return False
        try:
            kvm.refuse_other_networks(text, machine)
            verdicts = self.domain_verdicts(machine, text)
        except kvm.GuardError:
            return False
        return all(verdicts.values())

    def vm_ssh(
        self, machine: kvm.Vm, command: str, *, timeout: float | None = None, ok_codes=(0,)
    ) -> CommandResult | None:
        """One command inside a VM, by key and with the known host key; None without an
        answer in time."""
        argv = kvm.ssh_argv(
            machine,
            command,
            key=str(self.path(vmimage.login_key())),
            known_hosts=str(vmimage.known_hosts(self.ctx.state_dir)),
        )
        try:
            return self.ctx.runner.run(
                argv, timeout=timeout or defaults.VM_COMMAND_TIMEOUT_S, ok_codes=ok_codes
            )
        except CommandError:
            return None

    def ssh_ok(self, machine: kvm.Vm) -> bool:
        result = self.vm_ssh(machine, "true", timeout=30)
        return result is not None and result.returncode == 0

    def roles(self) -> list[str]:
        return kvm.selected_roles(self.config.models)

    def bridge_units(self) -> dict[str, tuple[str, int]]:
        return kvm.render_bridge_units(self.machines, self.roles())

    def sockets_ok(self) -> bool:
        host = self.ctx.host
        wanted = self.bridge_units()
        if not all(files.same(host, p, text, mode) for p, (text, mode) in wanted.items()):
            return False
        if any(self.path(p).exists() for p in kvm.all_bridge_units() if p not in wanted):
            return False
        for path in wanted:
            if path.endswith(".socket"):
                name = Path(path).name
                if self.unit_state("is-enabled", name) != "enabled":
                    return False
                if self.unit_state("is-active", name) != "active":
                    return False
        return True

    # --- the phase ------------------------------------------------------------------------

    def check(self) -> bool:
        try:
            self.inputs("check")
        except PhaseError:
            return False
        if not self.packages_installed() or not self.kvm_device():
            return False
        if not self.libvirt_answers() or self.unit_state("is-enabled", LIBVIRTD) != "enabled":
            return False
        if DEFAULT_NETWORK in self.defined_networks():
            return False
        if not files.same(self.ctx.host, kvm.part_path(), self.part_text(), PART_MODE):
            return False
        if not self.guard_first():
            return False
        if not all(self.network_ok(m) for m in self.machines.values()):
            return False
        record = self.vm_record()
        if not self.cloud_ok(record) or not self.base_finished(record):
            return False
        if not self.login_pair_ok():
            return False
        for machine in self.machines.values():
            if not self.disk_ok(machine, record) or not self.domain_ok(machine):
                return False
        if not all(self.ssh_ok(m) for m in self.machines.values()):
            return False
        if not self.sockets_ok():
            return False
        if record.get("verified") is not True:
            return False  # a phase whose verify failed runs again
        self.record["default_network"] = "absent"
        self.record["login_key"] = "kept"
        return True

    def run(self) -> None:
        with self.step("inputs", pct=2, msg="the roles of phase 02 and its ruleset's include"):
            self.inputs("inputs")
        with self.step("packages", pct=5, msg="QEMU, libvirt, guestfs-tools, without recommends"):
            sim = self.apt.simulate_and_apply(
                ("install", "--no-install-recommends", *PACKAGES), "packages"
            )
            self.record["packages"]["installed"] = [[n, new] for n, _old, new in sim.new]
        if self.ctx.dry_run:
            self.ctx.emitter.emit(
                self.id, "kvm", "done", msg="dry run: the packages' simulation only"
            )
            return
        with self.step("kvm", pct=10, msg="KVM usable before anything is built"):
            self._kvm()
        with self.step("libvirt", pct=12, msg="libvirt's system instance"):
            self._libvirt()
        with self.step("default-network", pct=14, msg="libvirt's default network removed"):
            self._default_network()
        with self.step("firewall", pct=16, msg="the bridges' part of the ruleset (D75)"):
            self._firewall()
        with self.step("networks", pct=20, msg="the Vault's and the Studio's networks"):
            for machine in self.machines.values():
                self._network(machine)
        record = self.vm_record()
        record["verified"] = False
        vmimage.write_record(self.ctx.state_dir, record)
        with self.step("space", pct=24, msg="the image directory and its free space"):
            self._space(record)
        with self.step("image", pct=28, msg=vmimage.CLOUD_IMAGE.local_name):
            self._image(record)
        with self.step("base", pct=35, msg="the base image (D77): a copy grown, four passes"):
            self._base(record)
        with self.step("keypair", pct=60, msg="the host's key pair for the VMs"):
            self._keypair()
        with self.step("disks", pct=62, msg="each VM's disk on the base"):
            for machine in self.machines.values():
                self._disk(machine, record)
        with self.step("domains", pct=70, msg="the two hardened domains"):
            for machine in self.machines.values():
                self._domain(machine)
        with self.step("boot", pct=75, msg="SSH by key with the known host key, then cloud-init"):
            for machine in self.machines.values():
                self._boot(machine)
        with self.step("sockets", pct=85, msg="the engine's ports on the two bridges (D68)"):
            self._sockets()

    def _kvm(self) -> None:
        if not self.kvm_device():
            raise PhaseError("kvm", "KVM is not usable: /dev/kvm is missing")
        result = self.quiet(["virt-host-validate", "qemu"], ok_codes=(0, 1, 2), timeout=120)
        lines = [line.strip() for line in (result.stdout + result.stderr).splitlines()]
        failed = [line for line in lines if line.endswith(": FAIL") or ": FAIL " in line]
        self.record["kvm_warnings"] = [line for line in lines if ": WARN" in line]
        if failed:
            raise PhaseError("kvm", "KVM is not usable: " + " / ".join(failed[:5]))

    def _libvirt(self) -> None:
        if not self.libvirt_answers():
            raise PhaseError("libvirt", "libvirt does not start: virsh gets no answer")
        if self.unit_state("is-enabled", LIBVIRTD) != "enabled":
            # Autostart of networks and domains happens when the daemon starts (A2 item 6).
            self._run(["systemctl", "enable", LIBVIRTD], "libvirt")
            self.record["libvirtd_enabled_by_phase"] = True

    def _default_network(self) -> None:
        if DEFAULT_NETWORK not in self.defined_networks():
            self.record["default_network"] = "absent"
            return
        if self.net_info(DEFAULT_NETWORK).get("active") == "yes":
            self.virsh("net-destroy", DEFAULT_NETWORK, step="default-network")
        self.virsh("net-undefine", DEFAULT_NETWORK, step="default-network")
        self.record["default_network"] = "removed"

    def _firewall(self) -> None:
        host = self.ctx.host
        part = self.part_text()
        base = files.read(host, defaults.NFTABLES_CONF) or ""
        with self.scratch("symbiont-nft-") as scratch:
            checked = base.replace(kvm.include_line(), f'include "{scratch}/*.nft"', 1)
            (scratch / "nftables.conf").write_text(checked, encoding="utf-8")
            (scratch / defaults.NFT_BRIDGES_PART).write_text(part, encoding="utf-8")
            result = self.quiet(["nft", "-c", "-f", str(scratch / "nftables.conf")], ok_codes=(0,))
            if not result.ok:
                message = (result.stderr.strip() or result.stdout.strip()).splitlines()[-5:]
                raise PhaseError(
                    "firewall",
                    "nft -c rejects the bridges' part; nothing was changed: " + " / ".join(message),
                )
        before = self.tables()
        if files.install(host, kvm.part_path(), part, PART_MODE):
            self.record["part_changed"] = True
        # Always the base file, never the part alone (row nft_dropin_workspace).
        self._run(["nft", "-f", str(host.path(defaults.NFTABLES_CONF))], "firewall")
        after = self.tables()
        lost = [t for t in before if t not in after]
        self.record["tables_kept"] = not lost
        if lost:
            raise PhaseError("firewall", f"the load removed other tables: {', '.join(lost)}")
        if not self.guard_first():
            raise PhaseError("firewall", "the guard is not the first rule of the input chain")

    def _network(self, machine: kvm.Vm) -> None:
        step = "networks"
        try:
            text = kvm.render_network(machine)
        except kvm.GuardError as exc:
            raise PhaseError(step, f"{machine.network}: {exc}; nothing was defined") from exc
        if machine.network in self.defined_networks():
            dumped = self.net_xml(machine.network, inactive=True) or ""
            self._judge(machine, dumped, undefine=False)
        else:
            with self.scratch("symbiont-net-") as scratch:
                path = scratch / f"{machine.network}.xml"
                path.write_text(text, encoding="utf-8")
                self._run(["virt-xml-validate", str(path), "network"], step)
                self.virsh("net-define", str(path), step=step)
            dumped = self.net_xml(machine.network, inactive=True) or ""
            self._judge(machine, dumped, undefine=True)
        info = self.net_info(machine.network)
        if info.get("active") != "yes":
            self.virsh("net-start", machine.network, step=step)
        if info.get("autostart") != "yes":
            self.virsh("net-autostart", machine.network, step=step)
        if machine.isolated:
            self._judge(machine, self.net_xml(machine.network) or "", undefine=False)
        self.record["networks"][machine.key] = kvm.network_verdicts(
            self.net_xml(machine.network) or "", machine
        )

    def _judge(self, machine: kvm.Vm, dumped: str, *, undefine: bool) -> None:
        """The read-back before a start: the Vault's guard, then every verdict."""
        try:
            if machine.isolated:
                kvm.refuse_forward(dumped)
            verdicts = kvm.network_verdicts(dumped, machine)
        except kvm.GuardError as exc:
            if undefine:
                self.virsh("net-undefine", machine.network, step="networks")
            raise PhaseError("networks", f"{machine.network} as libvirt holds it: {exc}") from exc
        failed = sorted(k for k, ok in verdicts.items() if not ok)
        if failed:
            if undefine:
                self.virsh("net-undefine", machine.network, step="networks")
            raise PhaseError(
                "networks",
                f"{machine.network} as libvirt holds it differs from this version's in: "
                + ", ".join(failed),
            )

    # --- images ---------------------------------------------------------------------------

    def _space(self, record: dict[str, Any]) -> None:
        image_dir = self.path(defaults.VM_IMAGE_DIR)
        image_dir.mkdir(parents=True, exist_ok=True, mode=vmimage.DIR_MODE)
        image_dir.chmod(vmimage.DIR_MODE)  # R6a: root, 0711, as Ubuntu sets its parent
        need = 0
        if not self.cloud_ok(record):
            need += vmimage.CLOUD_IMAGE.size
        if not self.base_finished(record):
            need += defaults.VM_BASE_GB * GIB
        free = self.ctx.host.disk_usage(str(image_dir)).free
        self.record["free_bytes"] = free
        if free < need:
            raise PhaseError(
                "space",
                f"{free} bytes free in {defaults.VM_IMAGE_DIR}, the images need {need}: "
                "nothing was fetched",
            )

    def _image(self, record: dict[str, Any]) -> None:
        pin = vmimage.CLOUD_IMAGE
        target = self.path(vmimage.cloud_path())
        if self.cloud_ok(record):
            return
        if target.is_file():
            if target.stat().st_size == pin.size and download.sha256_file(target) == pin.sha256:
                self._keep_cloud(record, target)
                return
            target.unlink()
        host = self.ctx.host
        try:
            result = download.fetch(
                pin.url,
                target,
                pin.size,
                pin.sha256,
                urlopen=host.urlopen,
                sleep=host.sleep,
                monotonic=host.monotonic,
                read_timeout=defaults.DOWNLOAD_READ_TIMEOUT_S,
                retries=defaults.DOWNLOAD_RETRIES,
                retry_wait=defaults.DOWNLOAD_RETRY_WAIT_S,
            )
        except download.DownloadError as exc:
            suffix = "; the pin is D77's" if exc.kind == "mismatch" else ""
            raise PhaseError("image", f"{pin.local_name}: {exc}{suffix}") from exc
        self.record["image_fetched"] = True
        self.record["fetched_bytes"] = result.fetched_bytes
        self._keep_cloud(record, target)

    def _keep_cloud(self, record: dict[str, Any], target: Path) -> None:
        target.chmod(vmimage.FILE_MODE)
        pin = vmimage.CLOUD_IMAGE
        record["cloud_image"] = {
            "name": pin.local_name,
            "sha256": pin.sha256,
            **vmimage.stamp(target),
        }
        vmimage.write_record(self.ctx.state_dir, record)

    def _guestfs(self, argv: list[str], what: str) -> CommandResult:
        self.ctx.emitter.emit(self.id, "base", "running", msg=what)
        return self._run(
            argv, "base", timeout=defaults.VM_CUSTOMIZE_TIMEOUT_S, env=vmimage.GUESTFS_ENV
        )

    def _image_file(self, target: str, path: str) -> str:
        return self._run(vmimage.cat_argv(target, path), "base", env=vmimage.GUESTFS_ENV).stdout

    def _judge_simulation(self, text: str, what: str) -> dict[str, int]:
        sim = parse_simulation(text)
        if sim.summary is None:
            raise PhaseError("base", f"the image's {what} simulation printed no summary")
        if sim.removals:
            names = ", ".join(name for name, _ in sim.removals)
            raise PhaseError(
                "base", f"the image's {what} simulation would remove {names}; nothing was applied"
            )
        return {"upgraded": len(sim.upgrades), "new": len(sim.new)}

    def _base(self, record: dict[str, Any]) -> None:
        base = self.path(vmimage.base_path())
        target = self.path(vmimage.part(vmimage.base_path()))
        if self.base_finished(record):
            vmimage.remove_if_present(target)
            return
        if base.exists():
            disks = [
                m.domain
                for m in self.machines.values()
                if self.path(vmimage.disk_path(m.domain)).exists()
            ]
            if disks:
                raise PhaseError(
                    "base",
                    "the base was built from other inputs and the disks of "
                    + ", ".join(disks)
                    + " stand on it; a rebuild would remove them: a question to the thread",
                )
            base.unlink()
        vmimage.remove_if_present(target)
        cloud, part = str(self.path(vmimage.cloud_path())), str(target)
        self._run(vmimage.copy_argv(cloud, part), "base", timeout=defaults.VM_CUSTOMIZE_TIMEOUT_S)
        self._run(vmimage.resize_argv(part), "base")
        self._guestfs(vmimage.pass0(part), "pass 0, no network: partition 1 grown in place")
        self._guestfs(vmimage.pass1(part), "pass 1: apt-get update, the upgrade simulated")
        sims = {
            "upgrade": self._judge_simulation(
                self._image_file(part, vmimage.SIM_UPGRADE), "upgrade"
            )
        }
        self._guestfs(vmimage.pass2(part), "pass 2: the upgrade, the install simulated")
        sims["install"] = self._judge_simulation(
            self._image_file(part, vmimage.SIM_INSTALL), "install"
        )
        with self.scratch("symbiont-base-") as scratch:
            sudoers, sshd = scratch / "90-symbiont", scratch / "10-symbiont.conf"
            sudoers.write_text(vmimage.render_sudoers(), encoding="utf-8")
            sshd.write_text(vmimage.render_sshd(), encoding="utf-8")
            self._guestfs(
                vmimage.pass3(part, str(sudoers), str(sshd)),
                "pass 3: Docker, compose v2, pandoc, python3-venv; the account; no host key",
            )
        packages = parse_dpkg_query(self._image_file(part, vmimage.PACKAGE_RECORD))
        versions = {n: v for n, (v, status) in packages.items() if status.startswith("ii")}
        missing = [n for n in vmimage.IMAGE_PACKAGES if n not in versions]
        if missing:
            raise PhaseError("base", f"the image lacks {', '.join(missing)} after pass 3")
        self._run(["qemu-img", "check", part], "base", timeout=600)
        target.chmod(vmimage.FILE_MODE)
        os.replace(target, base)
        record["base"] = {
            **vmimage.stamp(base),
            "inputs": self.base_inputs(),
            "simulations": sims,
            "packages": versions,
        }
        record["disks"] = {}
        vmimage.write_record(self.ctx.state_dir, record)
        self.record["base_built"] = True

    # --- the key pair, the disks, the domains --------------------------------------------

    def _keypair(self) -> None:
        private = self.path(vmimage.login_key())
        public = Path(f"{private}.pub")
        if private.is_file():
            if stat.S_IMODE(private.stat().st_mode) != 0o600:
                private.chmod(0o600)
            if not public.is_file():
                line = self._run(["ssh-keygen", "-y", "-f", str(private)], "keypair").stdout
                files.install(self.ctx.host, f"{vmimage.login_key()}.pub", line, 0o644)
            self.record["login_key"] = "kept"
            return
        private.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        vmimage.remove_if_present(public)
        self._run(vmimage.keygen_argv(str(private)), "keypair")
        private.chmod(0o600)
        self.record["login_key"] = "created"

    def _disk(self, machine: kvm.Vm, record: dict[str, Any]) -> None:
        disk = self.path(vmimage.disk_path(machine.domain))
        target = self.path(vmimage.part(vmimage.disk_path(machine.domain)))
        if self.disk_ok(machine, record):
            return
        if disk.exists():
            raise PhaseError(
                "disks",
                f"{disk.name} exists but is not recorded as built on this base: "
                "a question to the thread (no disk is replaced)",
            )
        vmimage.remove_if_present(target)
        base = self.path(vmimage.base_path())
        with self.scratch("symbiont-disk-") as scratch:
            seed = vmimage.render_seed(machine.key, machine.domain, machine.mac)
            for name, text in seed.items():
                (scratch / name).write_text(text, encoding="utf-8")
            key = scratch / Path(vmimage.HOST_KEY).name
            self._run(vmimage.keygen_argv(str(key)), "disks")
            self._run(vmimage.overlay_argv(str(base), str(target)), "disks")
            self._run(
                vmimage.disk_pass(
                    str(target), machine.key, str(scratch), f"{self.path(vmimage.login_key())}.pub"
                ),
                "disks",
                timeout=defaults.VM_CUSTOMIZE_TIMEOUT_S,
                env=vmimage.GUESTFS_ENV,
            )
            public = Path(f"{key}.pub").read_text(encoding="utf-8")
            vmimage.replace_known_host(
                vmimage.known_hosts(self.ctx.state_dir),
                machine.domain,
                vmimage.known_hosts_line(machine.domain, public),
            )
        # The record before the rename: a cut in between leaves a .part, built again next time.
        record.setdefault("disks", {})[machine.key] = {"base_inode": base.stat().st_ino}
        vmimage.write_record(self.ctx.state_dir, record)
        target.chmod(0o600)
        os.replace(target, disk)
        self.record["disks_built"].append(machine.key)

    def _judge_domain(self, machine: kvm.Vm, dumped: str, *, undefine: bool) -> None:
        try:
            kvm.refuse_other_networks(dumped, machine)
            verdicts = self.domain_verdicts(machine, dumped)
        except kvm.GuardError as exc:
            if undefine:
                self.virsh("undefine", machine.domain, step="domains")
            raise PhaseError("domains", f"{machine.domain} as libvirt holds it: {exc}") from exc
        failed = sorted(k for k, ok in verdicts.items() if not ok)
        if failed:
            if undefine:
                self.virsh("undefine", machine.domain, step="domains")
            raise PhaseError(
                "domains",
                f"{machine.domain} as libvirt holds it differs in: {', '.join(failed)} "
                "(no hardening element is dropped without a decision)",
            )

    def _domain(self, machine: kvm.Vm) -> None:
        step = "domains"
        log = str(self.path(vmimage.serial_log(machine.domain)))
        try:
            text = kvm.render_domain(machine, self.config.vm_ram_gb, self.disk_arg(machine), log)
        except kvm.GuardError as exc:
            raise PhaseError(step, f"{machine.domain}: {exc}; nothing was defined") from exc
        if machine.domain in self.defined_domains():
            dumped = self.dom_xml(machine.domain, inactive=True) or ""
            if self._memory_alone_differs(machine, dumped):
                self._resize(machine, dumped)
            else:
                self._judge_domain(machine, dumped, undefine=False)
        else:
            with self.scratch("symbiont-dom-") as scratch:
                path = scratch / f"{machine.domain}.xml"
                path.write_text(text, encoding="utf-8")
                self._run(["virt-xml-validate", str(path), "domain"], step)
                self.virsh("define", str(path), step=step)
            self.record["domains_defined"].append(machine.key)
            self._judge_domain(
                machine, self.dom_xml(machine.domain, inactive=True) or "", undefine=True
            )
        info = self.dom_info(machine.domain)
        if info.get("autostart") != "enable":
            self.virsh("autostart", machine.domain, step=step)
        if info.get("state") != "running":
            self.started_at[machine.key] = self.ctx.host.monotonic()
            self.virsh("start", machine.domain, step=step, timeout=300)
            self.record["domains_started"].append(machine.key)

    # --- a changed memory (T06a, the plan's 4.7; D106, D107) ---------------------------------

    def _memory_alone_differs(self, machine: kvm.Vm, dumped: str) -> bool:
        try:
            kvm.refuse_other_networks(dumped, machine)
            verdicts = self.domain_verdicts(machine, dumped)
        except kvm.GuardError:
            return False
        return kvm.only_memory_differs(verdicts)

    def _instance_name(self, machine: kvm.Vm) -> str:
        return getattr(self.config.instance_names, machine.key, machine.key)

    def _resize(self, machine: kvm.Vm, dumped: str) -> None:
        """Shut the guest down, define it again with the config's memory and every other element
        as libvirt holds it, and leave the start to ``_domain``; a guest that takes longer than
        its measured shutdown is reported and never forced off (D106, point 4)."""
        step, host = "domains", self.ctx.host
        held = kvm.memory_gib(dumped)
        wanted = self.config.vm_ram_gb
        held_text = f"{held:g}" if held is not None else "an unknown amount of"
        self.ctx.emitter.emit(
            self.id,
            step,
            "running",
            pct=70,
            msg=(
                f"{self._instance_name(machine)}: the VM restarts to change its memory from "
                f"{held_text} GiB to {wanted} GiB; what its stack is working on now ends with it"
            ),
            data={
                "instance": machine.key,
                "domain": machine.domain,
                "memory_held_gib": held,
                "memory_config_gib": wanted,
            },
        )
        started = host.monotonic()
        if self.dom_info(machine.domain).get("state") != "shut off":
            self.virsh("shutdown", "--mode", "acpi", machine.domain, step=step)

            def until_shut_off() -> None:
                while self.dom_info(machine.domain).get("state") != "shut off":
                    host.sleep(SSH_POLL_S)

            waits.watch(
                until_shut_off,
                what=f"the shutdown of {machine.domain}",
                measured_s=defaults.VM_SHUTDOWN_MEASURED_S,
                report=lambda msg, data: self.ctx.emitter.emit(
                    self.id, step, "running", msg=msg, data=data
                ),
                monotonic=host.monotonic,
                wait=host.wait,
            )
        shutdown_s = round(host.monotonic() - started, 1)
        text = kvm.with_memory(dumped, wanted)
        try:
            kvm.refuse_other_networks(text, machine)
        except kvm.GuardError as exc:
            raise PhaseError(step, f"{machine.domain}: {exc}; nothing was defined") from exc
        self._define(machine, text)
        back = self.dom_xml(machine.domain, inactive=True) or ""
        try:
            kvm.refuse_other_networks(back, machine)
            failed = sorted(k for k, ok in self.domain_verdicts(machine, back).items() if not ok)
        except kvm.GuardError as exc:
            failed = [str(exc)]
        if failed:
            self._define(machine, dumped)
            raise PhaseError(
                step,
                f"{machine.domain} defined with {wanted} GiB differs in: {', '.join(failed)}; "
                "its definition before was defined again and it is left shut off",
            )
        resized = {
            "instance": machine.key,
            "memory_before_gib": held,
            "memory_after_gib": wanted,
            "shutdown_s": shutdown_s,
        }
        self.record.setdefault("domains_resized", []).append(resized)
        record = self.vm_record()
        record.setdefault("resized", []).append(resized)
        vmimage.write_record(self.ctx.state_dir, record)

    def _define(self, machine: kvm.Vm, text: str) -> None:
        with self.scratch("symbiont-dom-") as scratch:
            path = scratch / f"{machine.domain}.xml"
            path.write_text(text, encoding="utf-8")
            self._run(["virt-xml-validate", str(path), "domain"], "domains")
            self.virsh("define", str(path), step="domains")

    def _boot(self, machine: kvm.Vm) -> None:
        host = self.ctx.host
        deadline = host.monotonic() + defaults.VM_BOOT_TIMEOUT_S
        while not self.ssh_ok(machine):
            if host.monotonic() >= deadline:
                raise PhaseError(
                    "boot",
                    f"{machine.domain} does not answer SSH by key within "
                    f"{defaults.VM_BOOT_TIMEOUT_S} s; its serial log: "
                    f"{vmimage.serial_log(machine.domain)}",
                )
            host.sleep(SSH_POLL_S)
        started = self.started_at.get(machine.key)
        if started is not None:
            self.record["boot_seconds"][machine.key] = round(host.monotonic() - started, 1)
        result = self.vm_ssh(
            machine,
            "sudo -n cloud-init status --wait",
            timeout=defaults.VM_BOOT_TIMEOUT_S,
            ok_codes=(0, 2),
        )
        if result is None or result.returncode not in (0, 2):
            code = None if result is None else result.returncode
            raise PhaseError("boot", f"cloud-init in {machine.domain} ended with {code}")
        status = {"exit": result.returncode, "status": result.stdout.strip().splitlines()[-1:]}
        if result.returncode == 2:
            # R7: a recoverable error, accepted and reported with its lines.
            detail = self.vm_ssh(machine, "sudo -n cloud-init status --long", ok_codes=(0, 2))
            status["long"] = detail.stdout.strip().splitlines() if detail else None
        self.record["cloud_init"][machine.key] = status

    # --- the engine's ports on the bridges ------------------------------------------------

    def _sockets(self) -> None:
        host = self.ctx.host
        wanted = self.bridge_units()
        names = [Path(p).name for p in wanted]
        with self.scratch("symbiont-units-") as scratch:
            for path, (text, _mode) in wanted.items():
                (scratch / Path(path).name).write_text(text, encoding="utf-8")
            result = self.quiet(
                ["systemd-analyze", "verify", "--recursive-errors=one"]
                + [str(scratch / n) for n in names],
                ok_codes=(0, 1),
                timeout=120,
            )
        rejected = verify_rejection(
            result.returncode, (result.stdout + "\n" + result.stderr).strip(), names
        )
        if rejected:
            raise PhaseError(
                "sockets",
                "systemd-analyze verify rejects the bridge units; nothing was installed: "
                + " / ".join(rejected[:5]),
            )
        changed = []
        for path, (text, mode) in wanted.items():
            name = Path(path).name
            if files.same(host, path, text, mode):
                continue
            if name.endswith(".socket") and self.unit_state("is-active", name) == "active":
                # a socket does not start while its service runs: both stop before the change
                service = name.removesuffix(".socket") + ".service"
                self._run(["systemctl", "stop", service, name], "sockets", ok_codes=(0, 5))
            files.install(host, path, text, mode)
            changed.append(path)
        stale = [p for p in kvm.all_bridge_units() if p not in wanted and self.path(p).exists()]
        if stale:
            stale_names = [Path(p).name for p in stale]
            self._run(
                ["systemctl", "disable", "--now", *stale_names], "sockets", ok_codes=(0, 1, 5)
            )
            for path in stale:
                files.remove(host, path)
            changed += stale
        if changed:
            self._run(["systemctl", "daemon-reload"], "sockets")
        sockets = [n for n in names if n.endswith(".socket")]
        self._run(["systemctl", "enable", "--now", *sockets], "sockets")
        self.record["sockets_changed"] = changed

    def engine_from_vm(self, machine: kvm.Vm) -> dict[str, Any]:
        result = self.vm_ssh(machine, kvm.vm_engine_probe_command(machine, self.roles()))
        if result is None or result.returncode != 0:
            return {}
        try:
            return json.loads(result.stdout or "{}")
        except json.JSONDecodeError:
            return {}

    def _verify_engine(self) -> None:
        host = self.ctx.host
        roles = self.roles()
        for machine in self.machines.values():
            codes = self.engine_from_vm(machine)
            self.record["engine_from_vms"][machine.key] = codes
            want = {str(engine.ROLES[r].port): {"health": 200, "models": 401} for r in roles}
            if codes != want:
                raise PhaseError(
                    "verify",
                    f"from inside {machine.domain} the engine's ports at {machine.gateway} "
                    f"answered {codes}, expected /health 200 and /v1/models 401 without the key",
                )
        key = engine.read_key(files.read(host, engine.key_path()))
        if key is None:
            raise PhaseError("verify", "the engine's key file holds no key: run phase 04")
        self.ctx.emitter.add_secret(key)
        for role in roles:
            health, _ = engine.request(host.urlopen, "GET", engine.url(role, "/health"))
            codes = engine.key_codes(host.urlopen, role, key)
            self.record["key_codes"][role] = {"health": health, **codes}
            if health != 200 or codes != engine.KEY_CODES_OK:
                raise PhaseError(
                    "verify", f"the loopback port of {role} answered {health} and {codes}"
                )
        report = engine.probe(host, self.ctx.runner, roles, self.config.lan_subnet)
        self.record["namespace"] = report
        if not report["ok"]:
            raise PhaseError(
                "verify",
                "an engine port answers from the host's namespace other than through a proxy "
                f"socket, or a namespace is shared: {report['accepted']}",
            )

    # --- verify ---------------------------------------------------------------------------

    def vm_facts(self, machine: kvm.Vm) -> dict[str, Any]:
        """Inside the VM over SSH: the versions of D77's tools and Docker's state."""
        out: dict[str, Any] = {}
        for name, command in kvm.VM_FACTS.items():
            result = self.vm_ssh(machine, command, ok_codes=(0, 3))
            text = result.stdout.strip() if result is not None and result.returncode == 0 else ""
            out[name] = text.splitlines()[0] if text else None
        return out

    def verify(self) -> None:
        if self.ctx.dry_run:
            return
        for machine in self.machines.values():
            if not self.network_ok(machine):
                raise PhaseError(
                    "verify", f"{machine.network} is not active, autostarted and as rendered"
                )
        ids = {}
        for machine in self.machines.values():
            if not self.domain_ok(machine):
                raise PhaseError(
                    "verify", f"{machine.domain} is not running, autostarted and hardened"
                )
            self.record["domains"][machine.key] = self.domain_verdicts(
                machine, self.dom_xml(machine.domain) or ""
            )
            facts = self.vm_facts(machine)
            missing = [k for k, v in facts.items() if not v]
            if missing or facts["docker_service"] != "active":
                raise PhaseError(
                    "verify", f"inside {machine.domain}: {', '.join(missing) or 'docker inactive'}"
                )
            ids[machine.key] = facts.pop("machine_id")
            self.record["vms"][machine.key] = facts
        own = (files.read(self.ctx.host, "/etc/machine-id") or "").strip()
        distinct = len(set(ids.values())) == len(ids) and own not in ids.values()
        self.record["machine_ids_distinct"] = distinct
        if not distinct:
            raise PhaseError("verify", "the VMs' machine ids are not their own")
        self._verify_engine()
        record = self.vm_record()
        record["verified"] = True
        vmimage.write_record(self.ctx.state_dir, record)

    def final_data(self) -> dict[str, Any]:
        versions = self.apt.versions(PACKAGES)
        return {
            "packages": self.record["packages"],
            "named": {p: versions[p][0] for p in PACKAGES if p in versions},
            "kvm_warnings": self.record["kvm_warnings"],
            "libvirtd_enabled_by_phase": self.record["libvirtd_enabled_by_phase"],
            "default_network": self.record["default_network"],
            "part_changed": self.record["part_changed"],
            "tables_kept": self.record["tables_kept"],
            "networks": self.record["networks"],
            "free_bytes": self.record["free_bytes"],
            "image_fetched": self.record["image_fetched"],
            "fetched_bytes": self.record["fetched_bytes"],
            "base_built": self.record["base_built"],
            "image": self.image_data(),
            "login_key": self.record["login_key"],  # created or kept; never a value or a hash
            "disks_built": self.record["disks_built"],
            "domains_defined": self.record["domains_defined"],
            "domains_started": self.record["domains_started"],
            "domains_resized": self.record.get("domains_resized", []),
            "boot_seconds": self.record["boot_seconds"],
            "cloud_init": self.record["cloud_init"],
            "domains": self.record["domains"],
            "vms": self.record["vms"],
            "machine_ids_distinct": self.record.get("machine_ids_distinct"),
            "roles": self.roles() if self.ctx.config is not None else None,
            "sockets_changed": self.record["sockets_changed"],
            "engine_from_vms": self.record["engine_from_vms"],
            "key_codes": self.record["key_codes"],
            "namespace": self.record["namespace"],
        }

    def image_data(self) -> dict[str, Any]:
        base = self.vm_record().get("base") or {}
        packages = base.get("packages") or {}
        return {
            "named": {n: packages[n] for n in vmimage.NAMED_IN_IMAGE if n in packages},
            "count": len(packages),
            "simulations": base.get("simulations"),
        }


PHASE = KvmPhase
