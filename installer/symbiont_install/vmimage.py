"""Phase 06's images: the pinned cloud image (D77), the base image, each VM's own disk (T05).

- The cloud image is pinned by size and sha256 as the engine's archive is (D52, D77); the pin
  stands here as a constant with its decision, not in defaults.py (answer A2 of T04).
- The base is a standalone qcow2 copy of the cloud image, grown in place (R1 of the T05 plan
  review: ``virt-resize`` numbers the partitions anew and the copy no longer boots), then
  customised in four passes of ``virt-customize``: pass 0 without network grows partition 1 and
  its filesystem; passes 1 to 3 reach the Ubuntu archive through the host's user-mode network of
  the libguestfs appliance, each package step after a simulation the host judges (no removal).
  No VM exists while the base is built, and none is attached to a network for it (G25).
- Each VM's disk is an overlay on the base with its own seed, host key and login key, written by a
  pass without network. ``virt-customize`` writes a machine id into an empty
  ``/etc/machine-id`` before its first operation, so the last operation of the base's last pass
  and of each disk pass empties it again (R5): each VM's systemd makes its own at first boot.
- A file is finished only under its final name and with its record in ``vms.json``; everything
  before the rename carries ``.part``, so a cut leaves nothing that a check could take for done.
"""

from __future__ import annotations

import hashlib
import json
import os
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from symbiont_install import defaults
from symbiont_install.apt import APT_ENV
from symbiont_install.state import atomic_write_text

# --- the pin (D77; row noble_cloud_image_pin of docs/reference.md) ----------------------------


@dataclass(frozen=True)
class Image:
    url: str
    local_name: str
    size: int
    sha256: str


CLOUD_IMAGE = Image(
    url="https://cloud-images.ubuntu.com/releases/noble/release-20261017/"
    "ubuntu-24.04-server-cloudimg-amd64.img",
    local_name="noble-server-cloudimg-amd64-release-20261017.img",
    size=621284352,
    sha256="04e8f2461a16a44e78a370284471f29616cdd9baf1893df25807b71f985b6c94",
)

# D77: what the image gains from the Ubuntu archive on the day of the install.
IMAGE_PACKAGES = ("docker.io", "docker-compose-v2", "pandoc", "python3-venv")
# Reported beside them from the image's package record.
NAMED_IN_IMAGE = (*IMAGE_PACKAGES, "containerd", "runc", "openssh-server", "cloud-init", "python3")

# libguestfs runs QEMU itself for its appliance: no libvirt object, user-mode networking.
GUESTFS_ENV = {"LIBGUESTFS_BACKEND": "direct"}
# Inside the image: the simulations and the package record of the build (kept there).
IMAGE_RECORD_DIR = "/var/lib/symbiont-image"
SIM_UPGRADE = f"{IMAGE_RECORD_DIR}/sim-upgrade.txt"
SIM_INSTALL = f"{IMAGE_RECORD_DIR}/sim-install.txt"
PACKAGE_RECORD = f"{IMAGE_RECORD_DIR}/packages.txt"
SUDOERS = "/etc/sudoers.d/90-symbiont"
SSHD_DROPIN = "/etc/ssh/sshd_config.d/10-symbiont.conf"
HOST_KEY = "/etc/ssh/ssh_host_ed25519_key"
SEED_DIR = "/var/lib/cloud/seed/nocloud"
SEED_FILES = ("meta-data", "user-data", "network-config")
DIR_MODE = 0o711  # R6a: as Ubuntu sets /var/lib/libvirt/images; QEMU (libvirt-qemu) passes
FILE_MODE = 0o644


# --- paths ------------------------------------------------------------------------------------


def cloud_path() -> str:
    return f"{defaults.VM_IMAGE_DIR}/{CLOUD_IMAGE.local_name}"


def base_path() -> str:
    return f"{defaults.VM_IMAGE_DIR}/{defaults.VM_BASE_IMAGE}"


def disk_path(domain: str) -> str:
    return f"{defaults.VM_IMAGE_DIR}/{domain}.qcow2"


def part(path: str) -> str:
    return f"{path}.part"


def serial_log(domain: str) -> str:
    return f"{defaults.VM_LOG_DIR}/{domain}-serial.log"


def login_key() -> str:
    return f"{defaults.SECRETS_DIR}/{defaults.VM_LOGIN_KEY}"


def known_hosts(state_dir: Path) -> Path:
    return Path(state_dir) / defaults.VM_KNOWN_HOSTS


# --- the commands -----------------------------------------------------------------------------


def _env_prefix() -> str:
    return " ".join(f"{k}={v}" for k, v in APT_ENV.items())


APT_OPTIONS = "-o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold"


def copy_argv(cloud: str, target: str) -> list[str]:
    return ["qemu-img", "convert", "-O", "qcow2", cloud, target]


def resize_argv(target: str) -> list[str]:
    return ["qemu-img", "resize", target, f"{defaults.VM_BASE_GB}G"]


def pass0(target: str) -> list[str]:
    """R1: partition 1 (the root) grows in place, keeping the image's numbering 14, 15, 16, 1."""
    return [
        "virt-customize",
        "-a",
        target,
        "--no-network",
        "--run-command",
        "growpart /dev/sda 1",
        "--run-command",
        "resize2fs /dev/sda1",
    ]


def pass1(target: str) -> list[str]:
    return [
        "virt-customize",
        "-a",
        target,
        "--network",
        "--mkdir",
        IMAGE_RECORD_DIR,
        "--run-command",
        "apt-get update",
        "--run-command",
        f"apt-get -s upgrade --with-new-pkgs > {SIM_UPGRADE}",
    ]


def pass2(target: str) -> list[str]:
    return [
        "virt-customize",
        "-a",
        target,
        "--network",
        "--run-command",
        f"{_env_prefix()} apt-get -y {APT_OPTIONS} upgrade --with-new-pkgs",
        "--run-command",
        f"apt-get -s install {' '.join(IMAGE_PACKAGES)} > {SIM_INSTALL}",
    ]


def pass3(target: str, sudoers: str, sshd: str) -> list[str]:
    """The install, the account, the SSH drop-in, no host key, no seed, the package record, and
    last the empty machine id (R5). ``sudoers`` and ``sshd`` are the rendered files on the host."""
    return [
        "virt-customize",
        "-a",
        target,
        "--network",
        "--run-command",
        f"{_env_prefix()} apt-get -y {APT_OPTIONS} install {' '.join(IMAGE_PACKAGES)}",
        "--run-command",
        "apt-get clean",
        "--run-command",
        f"useradd --create-home --shell /bin/bash {defaults.VM_USER}",
        "--upload",
        f"{sudoers}:{SUDOERS}",
        "--chmod",
        f"0440:{SUDOERS}",
        "--run-command",
        f"visudo -c -f {SUDOERS}",
        "--upload",
        f"{sshd}:{SSHD_DROPIN}",
        "--chmod",
        f"0644:{SSHD_DROPIN}",
        "--delete",
        "/etc/ssh/ssh_host_*",
        "--delete",
        "/var/lib/systemd/random-seed",
        "--run-command",
        "dpkg-query -W -f='${Package}\\t${Version}\\t${db:Status-Abbrev}\\n' > " + PACKAGE_RECORD,
        "--truncate",
        "/etc/machine-id",
    ]


def cat_argv(target: str, path: str) -> list[str]:
    return ["virt-cat", "-a", target, path]


def overlay_argv(base: str, target: str) -> list[str]:
    return [
        "qemu-img",
        "create",
        "-f",
        "qcow2",
        "-F",
        "qcow2",
        "-b",
        base,
        target,
        f"{defaults.VM_DISK_GB}G",
    ]


def disk_pass(target: str, hostname: str, scratch: str, login_pub: str) -> list[str]:
    """Each VM's own disk, without network: its host name, its NoCloud seed, its host key, the
    host's login key, and last the empty machine id (R5)."""
    argv = ["virt-customize", "-a", target, "--no-network", "--hostname", hostname]
    argv += ["--mkdir", SEED_DIR]
    for name in SEED_FILES:
        argv += ["--upload", f"{scratch}/{name}:{SEED_DIR}/{name}"]
    key = f"{scratch}/{Path(HOST_KEY).name}"
    argv += ["--upload", f"{key}:{HOST_KEY}", "--chmod", f"0600:{HOST_KEY}"]
    argv += ["--upload", f"{key}.pub:{HOST_KEY}.pub", "--chmod", f"0644:{HOST_KEY}.pub"]
    argv += ["--ssh-inject", f"{defaults.VM_USER}:file:{login_pub}"]
    argv += ["--truncate", "/etc/machine-id"]
    return argv


def keygen_argv(path: str) -> list[str]:
    """A key pair without passphrase and without comment (no host name in it); quiet, so no
    fingerprint or picture reaches a log."""
    return ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", path]


def info_argv(path: str) -> list[str]:
    """``-U``: a running VM holds the disk's lock; the reading needs none."""
    return ["qemu-img", "info", "-U", "--output=json", path]


# --- inputs and records -----------------------------------------------------------------------


def base_inputs(sudoers: str, sshd: str) -> str:
    """The digest of everything the base is built from, so a finished base of other inputs is
    told apart (the pin, the size, the packages, the rendered files, the passes)."""
    passes = [
        copy_argv("<cloud>", "<base>"),
        resize_argv("<base>"),
        pass0("<base>"),
        pass1("<base>"),
        pass2("<base>"),
        pass3("<base>", "<sudoers>", "<sshd>"),
    ]
    data = {
        "pin": [CLOUD_IMAGE.url, CLOUD_IMAGE.size, CLOUD_IMAGE.sha256],
        "base_gb": defaults.VM_BASE_GB,
        "packages": list(IMAGE_PACKAGES),
        "sudoers": sudoers,
        "sshd": sshd,
        "passes": [shlex.join(p) for p in passes],
    }
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def stamp(path: Path) -> dict[str, int]:
    st = path.stat()
    return {"inode": st.st_ino, "size": st.st_size, "mtime_ns": st.st_mtime_ns}


def same_stamp(path: Path, recorded: dict[str, Any] | None) -> bool:
    if not recorded or not path.is_file():
        return False
    now = stamp(path)
    return all(recorded.get(k) == v for k, v in now.items())


def record_path(state_dir: Path) -> Path:
    return Path(state_dir) / defaults.VM_FILE


def read_record(state_dir: Path) -> dict[str, Any]:
    try:
        data = json.loads(record_path(state_dir).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        data = None
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        return {"schema_version": 1, "disks": {}}
    data.setdefault("disks", {})
    return data


def write_record(state_dir: Path, data: dict[str, Any]) -> None:
    atomic_write_text(record_path(state_dir), json.dumps(data, indent=2, sort_keys=True) + "\n")


def known_hosts_line(alias: str, public_line: str) -> str:
    """``<alias> <type> <body>``: the VM's host key under its domain's name (HostKeyAlias), the
    comment dropped."""
    fields = public_line.split()
    if len(fields) < 2:
        raise ValueError("not a public key line")
    return f"{alias} {fields[0]} {fields[1]}"


def replace_known_host(path: Path, alias: str, line: str) -> None:
    lines = []
    if path.exists():
        lines = [
            x for x in path.read_text(encoding="utf-8").splitlines() if x.split(" ", 1)[0] != alias
        ]
    lines.append(line)
    atomic_write_text(path, "\n".join(lines) + "\n", 0o644)


def remove_if_present(path: Path) -> bool:
    try:
        os.unlink(path)
        return True
    except FileNotFoundError:
        return False


# --- the rendered files -----------------------------------------------------------------------


def render_sudoers() -> str:
    from symbiont_install.templates import render_template

    return render_template("vm/sudoers.tmpl", {"user": defaults.VM_USER})


def render_sshd() -> str:
    from symbiont_install.templates import render_template

    return render_template("vm/sshd.conf.tmpl", {"user": defaults.VM_USER})


def render_seed(key: str, domain: str, mac: str) -> dict[str, str]:
    """The NoCloud seed of one VM: no secret in it (the host key travels apart)."""
    from symbiont_install.templates import render_template

    return {
        "meta-data": render_template("vm/meta-data.tmpl", {"instance_id": domain, "hostname": key}),
        "user-data": render_template("vm/user-data.tmpl", {}),
        "network-config": render_template("vm/network-config.tmpl", {"mac": mac}),
    }
