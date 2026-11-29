"""Phase 03_encryption: the disk unlock at boot (Plan 4.1, D16, D59; T03).

Where ``/`` is not on LUKS (the preflight's ``luks_root`` waived), the phase is done and installs
nothing. With ``features.luks_unlock: ssh`` (the default):

1. ``packages``: ``dropbear-initramfs``.
2. ``config``: dropbear's options and ``authorized_keys`` with the key of
   ``features.unlock_pubkey`` as its only entry, comment dropped, restricted to the unlock.
3. ``initramfs-ip``: the LAN address static in the initramfs on the LAN interface that phase 02
   kept (C6), and the boot script that keeps the unlock's netplan file, gateway ``0.0.0.0``
   included, out of the installed system (T03 plan review, R1).
4. ``host-key``: the fingerprints of the initramfs host keys, kept in ``unlock.json`` for the
   install report and carried in the final progress event (fingerprints only, never a key).
5. ``initramfs``: ``update-initramfs -u -k all``.

Verify, without a reboot: every initramfs image lists dropbear, the key file, the address
configuration, the boot script, ``cryptroot-unlock`` and the udev naming rules.

With ``features.luks_unlock: tpm`` the crypttab line is rendered and the phase stops at step
``tpm-enrol``: the enrolment needs the disk passphrase and this version has no channel for it
(O10). Nothing is written or enrolled.
"""

from __future__ import annotations

import contextlib
import json
import re
from typing import Any

from symbiont_install import defaults, files, hw, network, sshkey
from symbiont_install.apt import Apt, installed
from symbiont_install.phases.base import Phase, PhaseError
from symbiont_install.state import atomic_write_text
from symbiont_install.templates import render_template

PACKAGES = ("dropbear-initramfs",)
HOST_KEY_TYPES = ("rsa", "ecdsa", "ed25519")
UNLOCK_COMMAND = "/bin/cryptroot-unlock"
# The key can only unlock (cryptsetup's README.Debian §8); no forwarding of any kind. A pty stays
# allowed: cryptroot-unlock needs a terminal to hide the passphrase, so "restrict" is not used.
KEY_OPTIONS = f'no-port-forwarding,no-agent-forwarding,no-X11-forwarding,command="{UNLOCK_COMMAND}"'
# What every initramfs image must list (lsinitramfs paths).
IMAGE_ENTRIES = {
    "dropbear": re.compile(r"(^|/)s?bin/dropbear$"),
    "authorized_keys": re.compile(r"(^|/)root[^/]*/\.ssh/authorized_keys$"),
    "address": re.compile(r"(^|/)conf/conf\.d/symbiont-unlock$"),
    "boot script": re.compile(r"(^|/)scripts/init-bottom/symbiont-netplan$"),
    "cryptroot-unlock": re.compile(r"(^|/)cryptroot-unlock$"),
    "udev naming rules": re.compile(r"(^|/)80-net-setup-link\.rules$"),
    "default .link": re.compile(r"(^|/)99-default\.link$"),
}
O10_MESSAGE = (
    "the TPM enrolment needs the disk passphrase, and this version has no channel for it (O10); "
    "nothing was enrolled"
)


def ip_spec(lan: network.LanPlan, iface: str) -> str:
    """``client::gateway:netmask:hostname:device:autoconf`` with no gateway and no hostname."""
    return f"{lan.address}:::{lan.netmask}::{iface}:off"


def parse_dropbearkey(text: str) -> tuple[sshkey.PublicKey, str | None]:
    """``dropbearkey -y -f``: the public-key line and dropbear's own fingerprint line."""
    key = None
    printed = None
    for line in text.splitlines():
        line = line.strip()
        if line.split(" ", 1)[0] in sshkey.KEY_TYPES and key is None:
            key = sshkey.parse_public_key(line)
        elif line.startswith("Fingerprint:"):
            printed = line.split()[-1]
    if key is None:
        raise ValueError("no public-key line")
    return key, printed


def root_crypt(lsblk_json: str) -> tuple[str, str] | None:
    """(mapping name, LUKS UUID) of the crypt device under ``/`` from ``lsblk -J -o
    NAME,TYPE,FSTYPE,UUID,MOUNTPOINTS``."""
    try:
        devices = json.loads(lsblk_json)["blockdevices"]
    except (json.JSONDecodeError, KeyError, TypeError):
        return None

    def walk(node, chain):
        chain = [*chain, node]
        if "/" in (node.get("mountpoints") or []):
            return chain
        for child in node.get("children") or []:
            found = walk(child, chain)
            if found:
                return found
        return None

    for device in devices:
        chain = walk(device, [])
        if chain:
            for parent, node in zip(chain, chain[1:], strict=False):
                if node.get("type") == "crypt" and parent.get("fstype") == "crypto_LUKS":
                    return node["name"], parent.get("uuid")
    return None


# --- the initramfs images: phase 03's, shared with phase 04 (T06a addendum 1, R18) ------------


def initramfs_images(host) -> list[str]:
    """Every initramfs image in /boot (no link), sorted."""
    boot = host.path("/boot")
    return sorted(
        f"/boot/{p.name}" for p in boot.glob("initrd.img-*") if p.is_file() and not p.is_symlink()
    )


def initramfs_listing(runner, host, image: str, step: str = "verify") -> list[str]:
    """``lsinitramfs`` of one image: its paths."""
    result = runner.run(["lsinitramfs", str(host.path(image))], timeout=300)
    if not result.ok:
        raise PhaseError(step, f"lsinitramfs {image} exited {result.returncode}")
    return result.stdout.splitlines()


def missing_entries(listed: list[str]) -> list[str]:
    """The names of IMAGE_ENTRIES that a listing lacks."""
    return [n for n, rx in IMAGE_ENTRIES.items() if not any(rx.search(p) for p in listed)]


def rebuild_initramfs(runner, step: str) -> None:
    """``update-initramfs -u -k all``; a failure stops ``step`` with its last lines."""
    result = runner.run(["update-initramfs", "-u", "-k", "all"], timeout=1800)
    if not result.ok:
        last = (result.stderr.strip() or result.stdout.strip()).splitlines()[-3:]
        raise PhaseError(step, "update-initramfs failed: " + " / ".join(last))


class EncryptionPhase(Phase):
    id = "03_encryption"
    name = "encryption"
    title = "Disk unlock at boot"

    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self.apt = Apt(self)
        self.host_keys: list[dict[str, str]] = []
        self.kernels: list[str] = []
        self.skipped: str | None = None

    # --- inputs ---------------------------------------------------------------------------

    @property
    def mode(self) -> str:
        return self.ctx.config.features.luks_unlock if self.ctx.config else "ssh"

    def root_on_luks(self) -> bool:
        try:
            root = hw.detect_storage(self.ctx.host)["root"]
        except Exception as exc:  # noqa: BLE001 - any detection failure is this step's failure
            raise PhaseError("luks", f"cannot read where / lives: {exc}") from exc
        return bool(root and root.get("luks"))

    def roles(self) -> dict[str, Any]:
        roles = network.read_roles(self.ctx.state_dir)
        if roles is None:
            raise PhaseError(
                "initramfs-ip", "phase 02 has kept no cable roles (network.json); run phase 02"
            )
        return roles

    def rendered(self) -> dict[str, tuple[str, int]]:
        cfg = self.ctx.config
        if cfg is None or not cfg.features.unlock_pubkey:
            raise PhaseError("config", "features.unlock_pubkey is required for the SSH unlock")
        key = sshkey.parse_public_key(cfg.features.unlock_pubkey)
        roles = self.roles()
        lan = network.lan_plan(cfg.lan_subnet)
        values = {
            "port": defaults.UNLOCK_SSH_PORT,
            "command": UNLOCK_COMMAND,
            "key": {"options": KEY_OPTIONS, "type": key.type, "body": key.body},
            "ip": ip_spec(lan, roles["lan"]),
            "lan": {"iface": roles["lan"]},
        }
        d = defaults.DROPBEAR_DIR
        return {
            f"{d}/dropbear.conf": (render_template("dropbear/dropbear.conf.tmpl", values), 0o644),
            f"{d}/authorized_keys": (
                render_template("dropbear/authorized_keys.tmpl", values),
                0o600,
            ),
            defaults.INITRAMFS_UNLOCK_CONF: (
                render_template("initramfs/symbiont-unlock.tmpl", values),
                0o644,
            ),
            defaults.INITRAMFS_NETPLAN_SCRIPT: (
                render_template("initramfs/symbiont-netplan.tmpl", values),
                0o755,
            ),
        }

    def images(self) -> list[str]:
        return initramfs_images(self.ctx.host)

    def listing(self, image: str) -> list[str]:
        return initramfs_listing(self.ctx.runner, self.ctx.host, image)

    def missing_entries(self, image: str) -> list[str]:
        return missing_entries(self.listing(image))

    def read_host_keys(self, step: str) -> list[dict[str, str]]:
        keys = []
        for kind in HOST_KEY_TYPES:
            path = f"{defaults.DROPBEAR_DIR}/dropbear_{kind}_host_key"
            if not self.ctx.host.path(path).exists():
                continue
            out = self.ctx.runner.run(
                ["dropbearkey", "-y", "-f", str(self.ctx.host.path(path))], timeout=30
            )
            if not out.ok:
                raise PhaseError(step, f"dropbearkey cannot read the {kind} host key")
            try:
                key, printed = parse_dropbearkey(out.stdout)
            except ValueError as exc:
                raise PhaseError(step, f"the {kind} host key: {exc}") from exc
            if printed is not None and printed != key.fingerprint():
                raise PhaseError(step, f"the {kind} host key's fingerprints disagree")
            keys.append({"type": key.type, "fingerprint": key.fingerprint(), "public": key.line()})
        if not keys:
            raise PhaseError(step, "dropbear-initramfs left no host key")
        return keys

    # --- the phase ------------------------------------------------------------------------

    def check(self) -> bool:
        if not self.root_on_luks():
            self.skipped = "/ is not on LUKS (luks_root waived): nothing to unlock at boot"
            return True
        if self.mode != "ssh":
            return False
        try:
            wanted = self.rendered()
        except PhaseError:
            return False
        host = self.ctx.host
        versions = self.apt.versions(PACKAGES)
        if not all(installed(versions.get(p)) for p in PACKAGES):
            return False
        if not all(files.same(host, p, text, mode) for p, (text, mode) in wanted.items()):
            return False
        images = self.images()
        if not images:
            return False
        newest = max(host.path(p).stat().st_mtime for p in wanted)
        for image in images:
            if host.path(image).stat().st_mtime < newest or self.missing_entries(image):
                return False
        self.kernels = [i.removeprefix("/boot/initrd.img-") for i in images]
        try:
            self.host_keys = self.read_host_keys("check")
        except PhaseError:
            return False
        return True

    def run(self) -> None:
        if self.mode == "tpm":
            self._tpm()
            return
        dry = self.ctx.dry_run
        with self.step("packages", pct=10, msg="dropbear in the initramfs"):
            self.apt.simulate_and_apply(("install", *PACKAGES), "packages")
        wanted = self.rendered()
        if dry:
            self.ctx.emitter.emit(
                self.id, "config", "done", msg=f"dry run: {len(wanted)} files would be written"
            )
            return
        host = self.ctx.host
        with self.step("config", pct=30, msg="the unlock key, restricted to the unlock"):
            for path in (
                f"{defaults.DROPBEAR_DIR}/dropbear.conf",
                f"{defaults.DROPBEAR_DIR}/authorized_keys",
            ):
                files.install(host, path, *wanted[path])
        with self.step("initramfs-ip", pct=45, msg="the LAN address in the initramfs (C6)"):
            for path in (defaults.INITRAMFS_UNLOCK_CONF, defaults.INITRAMFS_NETPLAN_SCRIPT):
                files.install(host, path, *wanted[path])
        with self.step("host-key", pct=60, msg="the initramfs host keys, for the install report"):
            self.host_keys = self.read_host_keys("host-key")
            self._write_unlock_file()
        with self.step("initramfs", pct=75, msg="rebuilding the initramfs of every kernel"):
            rebuild_initramfs(self.ctx.runner, "initramfs")

    def _write_unlock_file(self) -> None:
        roles = self.roles()
        lan = network.lan_plan(self.ctx.config.lan_subnet)
        data = {
            "schema_version": 1,
            "port": defaults.UNLOCK_SSH_PORT,
            "address": lan.address,
            "interface": roles["lan"],
            "host_keys": self.host_keys,
        }
        atomic_write_text(
            self.ctx.state_dir / defaults.UNLOCK_FILE, json.dumps(data, indent=2) + "\n"
        )

    def _tpm(self) -> None:
        with self.step("tpm-render", pct=20, msg="the crypttab line for the TPM unlock"):
            out = self.ctx.runner.run(
                ["lsblk", "-J", "-o", "NAME,TYPE,FSTYPE,UUID,MOUNTPOINTS"], timeout=30
            )
            found = root_crypt(out.stdout) if out.ok else None
            if found is None:
                raise PhaseError("tpm-render", "cannot find the LUKS device under /")
            render_template("cryptsetup/crypttab-tpm.tmpl", {"name": found[0], "uuid": found[1]})
        self.current_step = "tpm-enrol"
        raise PhaseError("tpm-enrol", O10_MESSAGE)

    def verify(self) -> None:
        if self.ctx.dry_run:
            return
        images = self.images()
        if not images:
            raise PhaseError("verify", "no initramfs image in /boot")
        for image in images:
            missing = self.missing_entries(image)
            if missing:
                raise PhaseError("verify", f"{image} lacks: {', '.join(missing)}")
        self.kernels = [i.removeprefix("/boot/initrd.img-") for i in images]

    def final_data(self) -> dict[str, Any]:
        if self.skipped:
            return {"skipped": self.skipped}
        kept: dict[str, Any] = {}
        with contextlib.suppress(OSError, json.JSONDecodeError):
            kept = json.loads((self.ctx.state_dir / defaults.UNLOCK_FILE).read_text())
        return {
            "address": kept.get("address"),
            "interface": kept.get("interface"),
            "port": defaults.UNLOCK_SSH_PORT,
            "kernels": self.kernels,
            # fingerprints only: no key in an output that can leave the box
            "host_keys": [
                {"type": k["type"], "fingerprint": k["fingerprint"]} for k in self.host_keys
            ],
        }


PHASE = EncryptionPhase
