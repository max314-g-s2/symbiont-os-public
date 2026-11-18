#!/usr/bin/env python3
"""Capture the reference build read-only over SSH into an archive outside the clone (T01).

Developer tool, run once from the dev machine against the old box before its drive is pulled
(D1). It runs a fixed, declarative list of read-only items (``ITEMS``) over ``ssh`` with
``BatchMode=yes``, one ``ssh`` subprocess per item, ``sudo -n`` where root is needed, and writes:

- ``<group>/<label>.txt`` for text items and ``<group>/<label>/<path>`` for configuration trees,
  every text redacted before it is written (``Redactor``);
- ``documents/<group>/``: the Open WebUI uploads and the drop folders, copied as they are, never
  redacted, hashed into the manifest;
- ``commands.log`` (JSON lines: every command line as sent, its exit code, duration and status),
  ``REDACTIONS.txt`` (per file: which pattern matched how many times), ``hostkey.txt`` (the SSH
  host key fingerprints seen) and ``MANIFEST.sha256`` (``sha256sum -c`` format, written last).

The VMs are reached as ``ssh <lease address>`` from this machine; the jump through the host and
the key come from the user's own ssh configuration, which this script never reads. Each VM's
address is the DHCP lease of its MAC, read on the host with ``virsh net-dhcp-leases``.

Nothing in this file names a machine: addresses, users, domain, network and container names are
arguments or are discovered at run time (``@NAME@`` placeholders, validated, shell-quoted).

``--compare-fixtures <archive>`` compares the format of the captured outputs with the Session 0
fixtures of ``installer/tests/fixtures`` and prints one Markdown row per fixture.

Exit codes: 0 done (some items may be recorded as not captured), 1 the host does not answer on
SSH, 2 usage error, 3 the documents exceed the size limit (nothing else captured).
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import fnmatch
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import xml.etree.ElementTree as ET  # noqa: S405 - parses libvirt's own XML output
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import IO, Any, Protocol

REPO = Path(__file__).resolve().parents[1]
FIXTURES = REPO / "installer" / "tests" / "fixtures"
DEFAULT_OUT = "~/symbiont-archive/reference-build-{date}"

# The handoff's stop condition: more than 30 GB of documents stops the run before copying.
DOCUMENTS_LIMIT_BYTES = 30 * 1000**3
LOCAL_MARGIN_BYTES = 2 * 1000**3
MEMBER_LIMIT_BYTES = 1000**2  # a tree member above 1 MB is hashed, not kept
BINARY_PROBE_BYTES = 8192
CHUNK = 1 << 16

SSH_OPTIONS = (
    "-T",
    "-o",
    "BatchMode=yes",
    "-o",
    "StrictHostKeyChecking=accept-new",
    "-o",
    "ConnectTimeout=10",
)

PHASES = ("discover", "size", "capture", "documents")
KINDS = ("probe", "text", "tree", "documents")
TIMEOUTS = {"probe": 30.0, "text": 180.0, "tree": 900.0, "documents": 4 * 3600.0}


# --- the committed item list --------------------------------------------------------------------

# Runs inside the Open WebUI container. No single quote (the command is single-quoted for the
# box's shell), no "<" or ">" (the guard treats ">" as a redirect). The database is opened
# read-only. It prints counts, collection names and type histograms; never a title or filename.
INVENTORY_CODE = """\
import collections, json, os, sqlite3
out = {"version": None, "collections": [], "files": None, "tables": None}
try:
    out["version"] = json.load(open("/app/package.json")).get("version")
except Exception as exc:
    out["version_error"] = type(exc).__name__
db = sqlite3.connect("file:/app/backend/data/webui.db?mode=ro", uri=True)
rows = db.execute("select name from sqlite_master where type = ?", ("table",))
tables = sorted(r[0] for r in rows)
out["tables"] = len(tables)
links = None
if "knowledge_file" in tables:
    links = collections.Counter(r[0] for r in db.execute("select knowledge_id from knowledge_file"))
if "knowledge" in tables:
    for kid, name, data in db.execute("select id, name, data from knowledge"):
        if links is not None:
            n = links[kid]
        else:
            try:
                n = len((json.loads(data or "{}") or {}).get("file_ids") or [])
            except Exception:
                n = None
        out["collections"].append({"name": name, "documents": n})
if "file" in tables:
    count, total = 0, 0
    types, exts = collections.Counter(), collections.Counter()
    for filename, meta in db.execute("select filename, meta from file"):
        m = json.loads(meta or "{}") or {}
        count += 1
        total += int(m.get("size") or 0)
        types[m.get("content_type") or "unknown"] += 1
        exts[os.path.splitext(filename or "")[1].lower() or "none"] += 1
    out["files"] = {"count": count, "total_bytes": total,
                    "by_content_type": dict(types), "by_extension": dict(exts)}
print(json.dumps(out, indent=1, sort_keys=True))
"""

# The attribute loop of installer/tests/fixtures/README.md, verbatim.
SYS_CLASS_NET_ATTRS = (
    'for i in /sys/class/net/*/; do n=$(basename "$i"); echo "$n type=$(cat "$i/type") '
    'op=$(cat "$i/operstate") carrier=$(cat "$i/carrier" 2>&1) speed=$(cat "$i/speed" 2>&1) '
    'drv=$(basename "$(readlink -f "$i/device/driver")") '
    'sub=$(basename "$(readlink -f "$i/device/subsystem")") '
    'wireless=$(test -e "$i/wireless" && echo 1)"; done'
)
DOCKER_PS = "sudo -n docker ps --all --no-trunc --format '{{json .}}'"
DOCKER_IMAGES = "sudo -n docker images --digests --no-trunc --format '{{json .}}'"
LSBLK = "LC_ALL=C lsblk -J -b -o NAME,PATH,TYPE,SIZE,FSTYPE,MOUNTPOINTS,MODEL,TRAN,RM,RO"
VGS = "LC_ALL=C sudo -n vgs --reportformat json --units b --nosuffix -o vg_name,vg_size,vg_free"
SYSTEMD_UNITS = "systemctl list-units --all --no-pager --plain --type=service,timer"


def tree(*paths: str) -> str:
    return "sudo -n tar --ignore-failed-read -C / -cf - " + " ".join(paths)


@dataclass(frozen=True)
class Item:
    """One read-only capture item. ``label`` is ``host/<name>`` or ``vm/<name>``."""

    label: str
    phase: str
    kind: str
    command: str

    @property
    def target(self) -> str:
        return self.label.split("/", 1)[0]

    @property
    def name(self) -> str:
        return self.label.split("/", 1)[1]

    @property
    def sudo(self) -> bool:
        return bool(re.search(r"\bsudo\b", self.command))

    @property
    def placeholders(self) -> list[str]:
        return PLACEHOLDER.findall(self.command)


PLACEHOLDER = re.compile(r"@([A-Z_]+)@")

ITEMS: tuple[Item, ...] = (
    # discover: the host
    Item("host/connect", "discover", "probe", "true"),
    Item("host/hostname", "discover", "text", "hostname"),
    Item("host/virsh-list-names", "discover", "text", "sudo -n virsh list --all --name"),
    Item("host/virsh-net-list-names", "discover", "text", "sudo -n virsh net-list --all --name"),
    Item("host/virsh-net-dumpxml", "discover", "text", "sudo -n virsh net-dumpxml @NETWORK@"),
    Item("host/virsh-domiflist", "discover", "text", "sudo -n virsh domiflist @DOMAIN@"),
    Item(
        "host/virsh-net-dhcp-leases", "discover", "text", "sudo -n virsh net-dhcp-leases @NETWORK@"
    ),
    Item("host/docker-ps", "discover", "text", DOCKER_PS),
    Item("host/docker-inspect", "discover", "text", "sudo -n docker inspect @CONTAINERS@"),
    # discover: each VM
    Item("vm/connect", "discover", "probe", "true"),
    Item("vm/hostname", "discover", "text", "hostname"),
    Item("vm/docker-ps", "discover", "text", DOCKER_PS),
    Item("vm/docker-inspect", "discover", "text", "sudo -n docker inspect @CONTAINERS@"),
    # size: the documents, measured before anything else is captured
    Item(
        "vm/du-uploads",
        "size",
        "text",
        "sudo -n docker exec @OWUI@ du -sb /app/backend/data/uploads",
    ),
    Item("vm/du-drop", "size", "text", "sudo -n du -sb /srv/knowledge-drop"),
    # capture: the host
    Item("host/uname", "capture", "text", "uname -a"),
    Item("host/os-release", "capture", "text", "cat /etc/os-release"),
    Item("host/ubuntu-sources", "capture", "text", "cat /etc/apt/sources.list.d/ubuntu.sources"),
    Item("host/dpkg-l", "capture", "text", "dpkg -l"),
    Item("host/cpuinfo", "capture", "text", "cat /proc/cpuinfo"),
    Item("host/lspci-nn", "capture", "text", "LC_ALL=C lspci -nn"),
    Item("host/free-b", "capture", "text", "LC_ALL=C free -b"),
    Item("host/lsblk", "capture", "text", LSBLK),
    Item("host/vgs", "capture", "text", VGS),
    Item("host/vulkaninfo", "capture", "text", "LC_ALL=C vulkaninfo --summary"),
    Item("host/sys-class-net", "capture", "text", "ls -l /sys/class/net"),
    Item("host/sys-class-net-attrs", "capture", "text", SYS_CLASS_NET_ATTRS),
    Item("host/proc-net-route", "capture", "text", "cat /proc/net/route"),
    Item("host/ip-br-link", "capture", "text", "ip -br link"),
    Item("host/ip-br-addr", "capture", "text", "ip -br addr"),
    Item("host/ip-6-addr", "capture", "text", "ip -6 addr"),
    Item("host/netplan", "capture", "tree", tree("etc/netplan")),
    Item("host/networkd", "capture", "tree", tree("etc/systemd/network")),
    Item("host/dnsmasq", "capture", "tree", tree("etc/dnsmasq.conf", "etc/dnsmasq.d")),
    Item("host/unbound", "capture", "tree", tree("etc/unbound")),
    Item("host/resolv-conf", "capture", "text", "cat /etc/resolv.conf"),
    Item("host/resolv-conf-attr", "capture", "text", "lsattr /etc/resolv.conf"),
    Item("host/nft-ruleset", "capture", "text", "sudo -n nft list ruleset"),
    Item("host/nftables-conf", "capture", "text", "sudo -n cat /etc/nftables.conf"),
    Item("host/iptables-save", "capture", "text", "sudo -n iptables-save"),
    Item("host/sysctl-d", "capture", "tree", tree("etc/sysctl.d")),
    Item("host/cpufreq", "capture", "text", "cat /etc/default/cpufrequtils"),
    Item("host/virsh-list", "capture", "text", "sudo -n virsh list --all"),
    Item("host/virsh-net-list", "capture", "text", "sudo -n virsh net-list --all"),
    Item("host/virsh-dumpxml", "capture", "text", "sudo -n virsh dumpxml @DOMAIN@"),
    Item("host/virsh-version", "capture", "text", "sudo -n virsh version"),
    Item("host/systemd-units", "capture", "text", SYSTEMD_UNITS),
    Item(
        "host/systemd-unit-files", "capture", "text", "systemctl list-unit-files --no-pager --plain"
    ),
    Item("host/systemd-timers", "capture", "text", "systemctl list-timers --all --no-pager"),
    Item("host/systemd-system", "capture", "tree", tree("etc/systemd/system")),
    Item("host/local-scripts", "capture", "tree", tree("usr/local/bin", "usr/local/sbin")),
    Item("host/opt-listing", "capture", "text", "ls -l /opt"),
    Item("host/audit-logger", "capture", "tree", tree("opt/audit-logger")),
    Item("host/airgap-config", "capture", "tree", tree("etc/airgap")),
    Item("host/nvme-tamper", "capture", "tree", tree("etc/nvme-tamper")),
    Item(
        "host/cron-logrotate",
        "capture",
        "tree",
        tree("etc/cron.d", "etc/cron.daily", "etc/logrotate.d"),
    ),
    Item("host/udev-rules", "capture", "tree", tree("etc/udev/rules.d")),
    Item("host/usbguard", "capture", "tree", tree("etc/usbguard")),
    Item("host/audit-rules", "capture", "tree", tree("etc/audit/rules.d")),
    Item("host/auditctl", "capture", "text", "sudo -n auditctl -l"),
    Item("host/apparmor-status", "capture", "text", "sudo -n aa-status"),
    Item("host/apparmor-engine", "capture", "text", "sudo -n cat /etc/apparmor.d/@APPARMOR@"),
    Item("host/sudoers-d-names", "capture", "text", "sudo -n ls -l /etc/sudoers.d"),
    Item("host/sudoers-d", "capture", "tree", tree("etc/sudoers.d")),
    Item("host/docker-version", "capture", "text", "sudo -n docker version"),
    Item("host/docker-images", "capture", "text", DOCKER_IMAGES),
    Item("host/ollama-list", "capture", "text", "sudo -n docker exec @ENGINE@ ollama list"),
    Item(
        "host/ollama-tags",
        "capture",
        "text",
        "curl -sS --max-time 10 http://127.0.0.1:11434/api/tags",
    ),
    # capture: each VM
    Item("vm/uname", "capture", "text", "uname -a"),
    Item("vm/os-release", "capture", "text", "cat /etc/os-release"),
    Item("vm/ip-br-addr", "capture", "text", "ip -br addr"),
    Item("vm/netplan", "capture", "tree", tree("etc/netplan")),
    Item("vm/docker-version", "capture", "text", "sudo -n docker version"),
    Item("vm/docker-images", "capture", "text", DOCKER_IMAGES),
    Item("vm/docker-daemon", "capture", "text", "cat /etc/docker/daemon.json"),
    Item(
        "vm/compose",
        "capture",
        "tree",
        "sudo -n tar --ignore-failed-read -C @COMPOSE_DIR@ -cf - .",
    ),
    Item(
        "vm/watchdog",
        "capture",
        "tree",
        "sudo -n tar --ignore-failed-read --exclude=venv -C / -cf - "
        "opt/knowledge-watcher etc/knowledge-watcher",
    ),
    Item("vm/systemd-system", "capture", "tree", tree("etc/systemd/system")),
    Item("vm/systemd-units", "capture", "text", SYSTEMD_UNITS),
    Item(
        "vm/knowledge-inventory",
        "capture",
        "text",
        "sudo -n docker exec @OWUI@ python3 -c '" + INVENTORY_CODE + "'",
    ),
    # documents: each VM, last
    Item(
        "vm/documents-uploads",
        "documents",
        "documents",
        "sudo -n docker exec @OWUI@ tar -C /app/backend/data -cf - uploads",
    ),
    Item(
        "vm/documents-drop",
        "documents",
        "documents",
        "sudo -n tar --ignore-failed-read -C /srv -cf - knowledge-drop",
    ),
)
TEMPLATES = {item.command for item in ITEMS}


def item_by_label(label: str) -> Item:
    for item in ITEMS:
        if item.label == label:
            return item
    raise KeyError(label)


# --- the read-only guard (a test runs it over ITEMS) --------------------------------------------

READ_VERBS = {
    "systemctl": {"list-units", "list-unit-files", "list-timers"},
    "virsh": {
        "list",
        "dumpxml",
        "domiflist",
        "version",
        "net-list",
        "net-dumpxml",
        "net-dhcp-leases",
    },
    "docker": {"ps", "images", "inspect", "version", "exec"},
    "nft": {"list"},
    "ollama": {"list"},
}
IP_WRITING_ACTIONS = {"set", "add", "del", "delete", "flush", "change", "replace", "append"}

# Command words that write; matched as whole shell words (a path such as /etc/apt/ is not one).
FORBIDDEN_WORDS = {
    "tee": "tee",
    "rm": "rm",
    "mv": "mv",
    "cp": "cp",
    "scp": "scp or rsync",
    "rsync": "scp or rsync",
    "chmod": "chmod, chown, chgrp, chattr",
    "chown": "chmod, chown, chgrp, chattr",
    "chgrp": "chmod, chown, chgrp, chattr",
    "chattr": "chmod, chown, chgrp, chattr",
    "apt": "apt",
    "apt-get": "apt",
    "dd": "dd",
    "truncate": "truncate, mkdir, touch, ln",
    "mkdir": "truncate, mkdir, touch, ln",
    "touch": "truncate, mkdir, touch, ln",
    "ln": "truncate, mkdir, touch, ln",
    "kill": "kill",
    "pkill": "kill",
    "killall": "kill",
    "reboot": "reboot or shutdown",
    "shutdown": "reboot or shutdown",
    "poweroff": "reboot or shutdown",
    "halt": "reboot or shutdown",
    "mount": "mount",
    "umount": "mount",
    "useradd": "user or password change",
    "usermod": "user or password change",
    "userdel": "user or password change",
    "passwd": "user or password change",
    "chpasswd": "user or password change",
    "crontab": "crontab",
    "modprobe": "kernel modules",
    "rmmod": "kernel modules",
    "insmod": "kernel modules",
    "cryptsetup": "cryptsetup",
    "wget": "wget",
    "iptables": "iptables other than iptables-save",
    "ip6tables": "iptables other than iptables-save",
    "ebtables": "iptables other than iptables-save",
    "ufw": "iptables other than iptables-save",
}
WORD_SPLIT = re.compile(r"[\s;&|()<>`$\"'{}]+")
LVM_WRITE = re.compile(r"(?:lv|vg|pv)(?:create|extend|reduce|remove|change|resize|rename)")

FORBIDDEN: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("redirect to a path", re.compile(r">(?!&)")),
    ("dpkg other than dpkg -l", re.compile(r"(?<![\w/.-])dpkg\s+(?!-l\b)\S+")),
    ("sudo without -n", re.compile(r"(?<![\w/.-])sudo\b(?!\s+-n\b)")),
    ("sed -i", re.compile(r"(?<![\w/.-])sed\b[^;]*\s-i")),
    ("sysctl write", re.compile(r"(?<![\w/.-])sysctl\s+(?:-w\b|\S+=)")),
    ("python write mode", re.compile(r"""open\([^)]*,\s*["'][wax+]""")),
)


def _words(command: str) -> list[str]:
    """Shell words, each reduced to its last path component (``/usr/bin/rm`` is ``rm``)."""
    return [w.rsplit("/", 1)[-1] for w in WORD_SPLIT.split(command) if w and not w.endswith("/")]


def _verbs(tool: str, command: str) -> list[str]:
    """The first non-option word after each occurrence of ``tool``."""
    pattern = re.compile(rf"(?<![\w-]){re.escape(tool)}\s+((?:-\S+\s+)*)([^\s;|&)]+)")
    return [m.group(2) for m in pattern.finditer(command)]


def guard(command: str) -> list[str]:
    """Writing forms found in ``command``; an empty list means read-only."""
    problems = [name for name, pattern in FORBIDDEN if pattern.search(command)]
    for word in _words(command):
        if word in FORBIDDEN_WORDS:
            problems.append(FORBIDDEN_WORDS[word])
        elif LVM_WRITE.fullmatch(word):
            problems.append("lvm change")
        elif word.startswith("virt-"):
            problems.append("virt tools")
    for tool, allowed in READ_VERBS.items():
        for verb in _verbs(tool, command):
            if verb not in allowed:
                problems.append(f"{tool} {verb}")
    for m in re.finditer(r"(?<![\w-])docker\s+exec\s+((?:-\S+\s+)*)", command):
        for option in m.group(1).split():
            if option in ("--interactive", "--tty", "--privileged") or re.fullmatch(
                r"-[a-zA-Z]*[it][a-zA-Z]*", option
            ):
                problems.append(f"docker exec {option}")
    for m in re.finditer(r"(?<![\w-])ip\s+(?:-\S+\s+)*(\S+)(?:\s+(\S+))?", command):
        if m.group(2) in IP_WRITING_ACTIONS:
            problems.append(f"ip {m.group(1)} {m.group(2)}")
    if re.search(r"(?<![\w-])nft\s+(?:\S+\s+)*-f\b", command):
        problems.append("nft -f")
    if re.search(r"(?<![\w-])tar\b", command):
        if "-cf -" not in command:
            problems.append("tar without -cf -")
        if re.search(
            r"\s(?:-x\w*|--extract|--get|--delete|--remove-files|--append|--update"
            r"|--to-command\S*|--checkpoint-action\S*|--use-compress-program\S*)",
            command,
        ):
            problems.append("tar writing option")
    if re.search(r"(?<![\w-])find\b", command) and re.search(
        r"\s-(?:delete|exec|execdir|ok|okdir|fprint|fprintf|fprint0|fls)\b", command
    ):
        problems.append("find with a writing action")
    if re.search(r"(?<![\w-])curl\b", command) and re.search(
        r"\s(?:-X|--request|-d|--data\S*|-F|--form\S*|-T|--upload-file|-o|--output|-O"
        r"|--remote-name\S*)(?:\s|=|$)",
        command,
    ):
        problems.append("curl with a writing option")
    if "sqlite3.connect" in command and "mode=ro" not in command:
        problems.append("sqlite3.connect without mode=ro")
    return problems


def is_read_only(command: str) -> bool:
    return not guard(command)


# --- redaction ----------------------------------------------------------------------------------

DOC_MAC = "00:00:5e:00:53:{:02x}"  # RFC 7042 documentation range
WHOLE_FILE_NAMES = ("*.key", "*.pem", "*secret*", "htpasswd", "shadow", "*.gpg")
KEY_SUFFIXES = (
    "webui_secret_key",
    "owui_api_key",
    "openai_api_key",
    "searxng_secret",
    "secret_key",
    "hmac_key",
    "api_key",
    "passphrase",
    "password",
    "passwd",
    "secret",
    "token",
    "psk",
)
KEEP_VALUES = {"", "true", "false", "yes", "no", "on", "off", "none", "null"}

PEM_RE = re.compile(
    r"(-----BEGIN ((?:[A-Z0-9]+ )*)PRIVATE KEY((?: BLOCK)?)-----)(.*?)"
    r"(-----END \2PRIVATE KEY\3-----)",
    re.DOTALL,
)
HTPASSWD_RE = re.compile(r"(?m)^([^:\s#]+):(\$(?:apr1|2[aby]|1|5|6|y)\$\S+|\{SHA\}\S+)")
JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*")
OWUI_KEY_RE = re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")
BEARER_RE = re.compile(r"(?i)\b(bearer)(\s+)[A-Za-z0-9._~+/=-]{16,}")
URL_USERINFO_RE = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)([^:/@\s\"'\[]*):([^@/\s\"']+)@")
KEY_SEP_RE = re.compile(
    r"(?<![A-Za-z0-9_.-])(?P<q>[\"']?)(?P<key>[A-Za-z0-9_.-]*?(?:"
    + "|".join(KEY_SUFFIXES)
    + r")s?)(?P=q)(?P<sep>[ \t]*[=:](?![=:])[ \t]*)",
    re.IGNORECASE,
)
CLIENT_ID_RE = re.compile(r"(?<![0-9A-Fa-f:])(?:[0-9A-Fa-f]{2}:){6,}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:])")
MAC_RE = re.compile(r"(?<![0-9A-Fa-f:])(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:])")
EUI64_RE = re.compile(
    r"(?<=:)([0-9A-Fa-f]{1,4}):([0-9A-Fa-f]{0,2}[Ff]{2}):([Ff][Ee][0-9A-Fa-f]{2}):"
    r"([0-9A-Fa-f]{1,4})(?![0-9A-Fa-f:])"
)
KEPT_MACS = {"ff:ff:ff:ff:ff:ff", "00:00:00:00:00:00"}


class RedactionError(RuntimeError):
    pass


def placeholder(pattern: str) -> str:
    return f"[REDACTED:{pattern}]"


def whole_file_match(path: str) -> bool:
    name = PurePosixPath(path).name.lower()
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in WHOLE_FILE_NAMES)


def whole_file_line(path: str, data: bytes) -> str:
    return f"{placeholder('whole_file')} {path} sha256 {hashlib.sha256(data).hexdigest()}\n"


class Redactor:
    """Redacts text before it is written. Holds the MAC numbering of one run."""

    def __init__(self) -> None:
        self.macs: dict[str, int] = {}

    def mac_number(self, mac: str) -> int:
        mac = mac.lower()
        if mac not in self.macs:
            if len(self.macs) >= 255:
                raise RedactionError("more than 255 distinct MAC addresses")
            self.macs[mac] = len(self.macs) + 1
        return self.macs[mac]

    def redact(self, text: str, path: str) -> tuple[str, dict[str, int]]:
        counts: dict[str, int] = {}

        def bump(pattern: str, n: int = 1) -> None:
            if n:
                counts[pattern] = counts.get(pattern, 0) + n

        if whole_file_match(path):
            bump("whole_file")
            return whole_file_line(path, text.encode("utf-8", "surrogateescape")), counts

        text, n = PEM_RE.subn(rf"\1\n{placeholder('pem_private_key')}\n\5", text)
        bump("pem_private_key", n)
        text, n = HTPASSWD_RE.subn(rf"\1:{placeholder('htpasswd')}", text)
        bump("htpasswd", n)
        text, n = JWT_RE.subn(placeholder("jwt"), text)
        bump("jwt", n)
        text, n = OWUI_KEY_RE.subn(placeholder("owui_api_key"), text)
        bump("owui_api_key", n)
        text, n = BEARER_RE.subn(rf"\1\2{placeholder('bearer')}", text)
        bump("bearer", n)
        text, n = URL_USERINFO_RE.subn(rf"\1\2:{placeholder('url_userinfo')}@", text)
        bump("url_userinfo", n)
        text, n = redact_key_values(text)
        bump("key_value", n)
        text, n = CLIENT_ID_RE.subn(placeholder("client_id"), text)
        bump("client_id", n)
        text, n = EUI64_RE.subn(self._eui64, text)
        bump("eui64", n)
        mac_hits = 0

        def mac(m: re.Match[str]) -> str:
            nonlocal mac_hits
            value = m.group(0).lower()
            if value in KEPT_MACS:
                return m.group(0)
            mac_hits += 1
            return DOC_MAC.format(self.mac_number(value))

        text = MAC_RE.sub(mac, text)
        bump("mac", mac_hits)
        return text, counts

    def redact_bytes(self, data: bytes, path: str) -> tuple[str, dict[str, int]]:
        if whole_file_match(path):
            return whole_file_line(path, data), {"whole_file": 1}
        return self.redact(data.decode("utf-8", "replace"), path)

    def _eui64(self, m: re.Match[str]) -> str:
        high = int(m.group(1), 16)
        mac_bytes = [
            (high >> 8) ^ 0x02,
            high & 0xFF,
            int(m.group(2), 16) >> 8,
            int(m.group(3), 16) & 0xFF,
            int(m.group(4), 16) >> 8,
            int(m.group(4), 16) & 0xFF,
        ]
        number = self.mac_number(":".join(f"{b:02x}" for b in mac_bytes))
        return f"200:5eff:fe00:53{number:02x}"


def _value_span(line: str, pos: int, enclosing: str | None = None) -> tuple[int, int] | None:
    """The span of the value that starts at ``pos``: inside quotes, or bare to the line end.

    ``enclosing`` is the quote of a string the whole ``KEY=value`` sits in (a JSON string such as
    ``"KEY=value",``): a bare value ends at that quote, and that quote right at ``pos`` means an
    empty value, not the start of a quoted one.
    """
    if pos >= len(line):
        return None
    quote = line[pos]
    if enclosing is not None:
        if quote == enclosing:
            return None
        end = line.find(enclosing, pos)
        end = len(line) if end == -1 else end
        stripped = line[pos:end].rstrip()
        return (pos, pos + len(stripped)) if stripped else None
    if quote in "\"'":
        end = pos + 1
        while end < len(line) and line[end] != quote:
            end += 2 if line[end] == "\\" and quote == '"' else 1
        return pos + 1, min(end, len(line))
    match = re.compile(r'[^"\n]*').match(line, pos)
    value = match.group(0) if match else ""
    stripped = value.rstrip().rstrip(",;)]}").rstrip()
    if not stripped or stripped[0] in "{[|>#":
        return None
    return pos, pos + len(stripped)


def redact_key_values(text: str) -> tuple[str, int]:
    """``KEY=value``, ``KEY: value``, quoted or bare, for keys that end in a ``KEY_SUFFIXES``."""
    count = 0
    lines = text.split("\n")
    for index, line in enumerate(lines):
        pieces: list[str] = []
        cursor = 0
        for m in KEY_SEP_RE.finditer(line):
            if m.start() < cursor:
                continue
            before = line[m.start() - 1] if m.start() else ""
            enclosing = before if before and before in "\"'" and not m.group("q") else None
            span = _value_span(line, m.end(), enclosing)
            if span is None:
                continue
            start, end = span
            value = line[start:end]
            if value.strip().lower() in KEEP_VALUES or value.startswith("[REDACTED:"):
                continue
            pieces.append(line[cursor:start])
            pieces.append(placeholder("key_value"))
            cursor = end
            count += 1
        if pieces:
            pieces.append(line[cursor:])
            lines[index] = "".join(pieces)
    return "\n".join(lines), count


def redact(text: str, path: str, redactor: Redactor | None = None) -> tuple[str, dict[str, int]]:
    """The handoff's ``redact(text, path) -> (text, counts)``; one Redactor per run."""
    return (redactor or Redactor()).redact(text, path)


# --- the manifest -------------------------------------------------------------------------------


def manifest_line(digest: str, relpath: str) -> str:
    """One ``sha256sum`` line, with GNU coreutils' escaping for backslash and newline."""
    if "\\" in relpath or "\n" in relpath:
        escaped = relpath.replace("\\", "\\\\").replace("\n", "\\n")
        return f"\\{digest}  {escaped}\n"
    return f"{digest}  {relpath}\n"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_manifest(root: Path, name: str = "MANIFEST.sha256") -> Path:
    """Hash every file under ``root`` except the manifest; text groups first, documents last."""
    files = [
        p
        for p in root.rglob("*")
        if p.is_file() and not p.is_symlink() and p.relative_to(root).as_posix() != name
    ]

    def key(p: Path) -> tuple[int, str]:
        rel = p.relative_to(root).as_posix()
        return (1 if rel.startswith("documents/") else 0, rel)

    lines = [
        manifest_line(sha256_file(p), p.relative_to(root).as_posix())
        for p in sorted(files, key=key)
    ]
    out = root / name
    out.write_text("".join(lines), encoding="utf-8")
    out.chmod(0o600)
    return out


# --- discovery parsers --------------------------------------------------------------------------

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
PATH_RE = re.compile(r"^/[A-Za-z0-9_./-]+$")
IPV4_RE = re.compile(r"^(?:\d{1,3}\.){3}\d{1,3}$")


def valid_value(name: str, value: str) -> bool:
    if name == "COMPOSE_DIR":
        return bool(PATH_RE.match(value)) and ".." not in value.split("/")
    return bool(NAME_RE.match(value))


def parse_names(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def _table_rows(text: str) -> list[list[str]]:
    rows: list[list[str]] = []
    seen_rule = False
    for line in text.splitlines():
        if re.fullmatch(r"\s*-{5,}\s*", line):
            seen_rule = True
            continue
        if seen_rule and line.strip():
            rows.append(line.split())
    return rows


def parse_domiflist(text: str) -> list[dict[str, str]]:
    """``virsh domiflist``: Interface, Type, Source, Model, MAC."""
    return [
        {"interface": r[0], "type": r[1], "source": r[2], "model": r[3], "mac": r[-1].lower()}
        for r in _table_rows(text)
        if len(r) >= 5
    ]


def parse_leases(text: str) -> list[dict[str, str]]:
    """``virsh net-dhcp-leases``: expiry date and time, MAC, protocol, address, hostname, id."""
    leases = []
    for r in _table_rows(text):
        if len(r) >= 5 and MAC_RE.fullmatch(r[2]):
            leases.append(
                {
                    "expiry": f"{r[0]} {r[1]}",
                    "mac": r[2].lower(),
                    "protocol": r[3],
                    "address": r[4].split("/", 1)[0],
                }
            )
    return leases


def parse_network_xml(text: str) -> dict[str, Any]:
    root = ET.fromstring(text)  # noqa: S314 - libvirt's own output from the box
    forward = root.find("forward")
    bridge = root.find("bridge")
    return {
        "name": root.findtext("name"),
        "has_forward": forward is not None,
        "forward_mode": forward.get("mode") if forward is not None else None,
        "bridge": bridge.get("name") if bridge is not None else None,
    }


def parse_docker_ps(text: str) -> list[str]:
    names = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            names.extend(n for n in json.loads(line).get("Names", "").split(",") if n)
        except (json.JSONDecodeError, AttributeError):
            continue
    return names


def parse_inspect(text: str) -> dict[str, list[str]]:
    """Engine, AppArmor profile, Open WebUI container and compose directories from inspect."""
    found: dict[str, list[str]] = {"ENGINE": [], "APPARMOR": [], "OWUI": [], "COMPOSE_DIR": []}
    try:
        containers = json.loads(text)
    except json.JSONDecodeError:
        return found
    for c in containers if isinstance(containers, list) else []:
        name = str(c.get("Name", "")).lstrip("/")
        config = c.get("Config") or {}
        env_keys = [str(e).split("=", 1)[0] for e in config.get("Env") or []]
        mounts = c.get("Mounts") or []
        labels = config.get("Labels") or {}
        options = (c.get("HostConfig") or {}).get("SecurityOpt") or []
        if any(k.startswith("OLLAMA_") for k in env_keys):
            found["ENGINE"].append(name)
            for option in options:
                m = re.match(r"apparmor[=:](.+)", str(option))
                if m and m.group(1) not in found["APPARMOR"]:
                    found["APPARMOR"].append(m.group(1))
        if any(m.get("Destination") == "/app/backend/data" for m in mounts):
            found["OWUI"].append(name)
        workdir = labels.get("com.docker.compose.project.working_dir")
        if workdir and workdir not in found["COMPOSE_DIR"]:
            found["COMPOSE_DIR"].append(workdir)
    return found


def parse_du(text: str) -> int | None:
    fields = text.split()
    return int(fields[0]) if fields and fields[0].isdigit() else None


HOSTKEY_RE = re.compile(r"Server host key: (\S+) (\S+)")


def parse_hostkey(stderr: str) -> tuple[str, str] | None:
    """The last host key ssh -v reports: the target's, after any jump host's."""
    matches = HOSTKEY_RE.findall(stderr)
    return matches[-1] if matches else None


def assign_groups(
    networks: dict[str, dict[str, Any]], domain_networks: dict[str, str | None]
) -> tuple[dict[str, str], bool]:
    """Archive group per domain, and whether the roles were determined (R2).

    ``vm-isolated`` and ``vm-nat`` only when exactly one network has a forward element and the
    domains map one to one onto the two roles; otherwise ``vm-<bridge>``.
    """
    forward = [n for n, info in networks.items() if info.get("has_forward")]
    roles: dict[str, str] = {}
    for domain, net in domain_networks.items():
        if net in networks:
            roles[domain] = "vm-nat" if networks[net].get("has_forward") else "vm-isolated"
    determined = (
        len(forward) == 1
        and len(roles) == len(domain_networks) == 2
        and sorted(roles.values()) == ["vm-isolated", "vm-nat"]
    )
    if determined:
        return roles, True
    groups: dict[str, str] = {}
    used: set[str] = set()
    for index, domain in enumerate(sorted(domain_networks), start=1):
        net = domain_networks[domain]
        bridge = networks.get(net or "", {}).get("bridge") if net else None
        base = f"vm-{bridge}" if bridge and NAME_RE.match(bridge) else f"vm-{index}"
        name, n = base, 1
        while name in used:
            n += 1
            name = f"{base}-{n}"
        used.add(name)
        groups[domain] = name
    return groups, False


def command_matches_template(template: str, command: str) -> bool:
    """True if ``command`` is ``template`` with its placeholders filled by validated values."""
    parts = PLACEHOLDER.split(template)
    pattern = ""
    for i, part in enumerate(parts):
        if i % 2 == 0:
            pattern += re.escape(part)
        elif part == "CONTAINERS":
            pattern += r"[A-Za-z0-9][A-Za-z0-9_.-]*(?: [A-Za-z0-9][A-Za-z0-9_.-]*)*"
        elif part == "COMPOSE_DIR":
            pattern += r"/[A-Za-z0-9_./-]+"
        else:
            pattern += r"[A-Za-z0-9][A-Za-z0-9_.-]*"
    return re.fullmatch(pattern, command, flags=re.DOTALL) is not None


def is_committed_command(template: str, command: str) -> bool:
    return template in TEMPLATES and command_matches_template(template, command)


# --- running commands ---------------------------------------------------------------------------


@dataclass
class Result:
    returncode: int
    stdout: bytes = b""
    stderr: bytes = b""
    duration: float = 0.0
    timed_out: bool = False


class Runner(Protocol):
    def run(self, argv: list[str], timeout: float) -> Result: ...

    def stream(
        self, argv: list[str], timeout: float, consume: Callable[[IO[bytes]], None]
    ) -> Result: ...


class SubprocessRunner:
    """argv lists only, stdin from /dev/null, own session, LC_ALL=C, explicit return codes."""

    @staticmethod
    def _env() -> dict[str, str]:
        env = dict(os.environ)
        env["LC_ALL"] = "C"
        return env

    def run(self, argv: list[str], timeout: float) -> Result:
        start = time.monotonic()
        try:
            proc = subprocess.Popen(
                argv,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=self._env(),
                start_new_session=True,
            )
        except FileNotFoundError as exc:
            return Result(127, b"", str(exc).encode(), time.monotonic() - start)
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
            out, err = proc.communicate()
            return Result(proc.returncode, out, err, time.monotonic() - start, timed_out=True)
        return Result(proc.returncode, out, err, time.monotonic() - start)

    def stream(
        self, argv: list[str], timeout: float, consume: Callable[[IO[bytes]], None]
    ) -> Result:
        start = time.monotonic()
        with tempfile.TemporaryFile() as errfile:
            try:
                proc = subprocess.Popen(
                    argv,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=errfile,
                    env=self._env(),
                    start_new_session=True,
                )
            except FileNotFoundError as exc:
                return Result(127, b"", str(exc).encode(), time.monotonic() - start)
            fired = threading.Event()

            def kill() -> None:
                fired.set()
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)

            timer = threading.Timer(timeout, kill)
            timer.start()
            stdout = proc.stdout
            if stdout is None:
                raise RuntimeError("no stdout pipe")
            try:
                try:
                    consume(stdout)
                finally:
                    while stdout.read(CHUNK):
                        pass
                    stdout.close()
                    proc.wait()
            finally:
                timer.cancel()
            errfile.seek(0)
            err = errfile.read()
        return Result(proc.returncode, b"", err, time.monotonic() - start, timed_out=fired.is_set())


# --- the capture --------------------------------------------------------------------------------


@dataclass
class Target:
    group: str
    address: str | None
    user: str | None
    domain: str | None = None
    reason: str | None = None  # set when nothing can be sent to this target
    values: dict[str, list[str]] = field(default_factory=dict)

    def argv(self, command: str, verbose: bool = False) -> list[str]:
        argv = ["ssh", *SSH_OPTIONS]
        if verbose:
            argv.append("-v")
        if self.user:
            argv += ["-l", self.user]
        argv += [str(self.address), command]
        return argv


class UsageError(Exception):
    pass


class HostUnreachable(Exception):
    pass


def last_line(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    lines = [line for line in lines if not line.startswith("debug")] or lines
    return lines[-1] if lines else ""


def human(n: int) -> str:
    """Decimal units, one rounding: 31234567890 is "31.2 GB"."""
    if n < 1000:
        return f"{n} B"
    value = float(n)
    for unit in ("kB", "MB", "GB", "TB"):
        value /= 1000
        if value < 1000 or unit == "TB":
            break
    return f"{value:.1f} {unit}"


def inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
    except ValueError:
        return False
    return True


def safe_member_path(name: str) -> PurePosixPath | None:
    parts = [p for p in PurePosixPath(name).parts if p not in ("", ".", "/")]
    if not parts or any(p == ".." for p in parts):
        return None
    return PurePosixPath(*parts)


class Capture:
    def __init__(
        self,
        out: Path,
        host: str,
        user: str | None,
        vm_user: str | None,
        runner: Runner,
        only: str | None = None,
        print_fn: Callable[[str], None] = print,
        free_bytes: Callable[[Path], int] | None = None,
    ) -> None:
        self.out = out
        self.runner = runner
        self.only = only
        self.say = print_fn
        self.free_bytes = free_bytes or (lambda p: shutil.disk_usage(p).free)
        self.redactor = Redactor()
        self.host = Target("host", host, user)
        self.vm_user = vm_user
        self.vms: list[Target] = []
        self.written: set[Path] = set()
        self.redactions: dict[str, dict[str, int]] = {}
        self.hostkeys: list[str] = []
        self.summary: list[str] = []
        self.sizes: dict[str, int] = {}
        self.domain_group: dict[str, str] = {}
        self.log_handle: IO[str] | None = None

    # -- archive writing --

    def _path(self, rel: str) -> Path:
        path = self.out / rel
        if path in self.written or path.exists():
            raise RuntimeError(f"refusing to write {rel} twice")
        self.written.add(path)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        return path

    def write_text(self, rel: str, text: str, counts: dict[str, int]) -> int:
        path = self._path(rel)
        data = text.encode("utf-8", "surrogateescape")
        path.write_bytes(data)
        path.chmod(0o600)
        self.redactions[rel] = counts
        return len(data)

    def log(self, entry: dict[str, Any]) -> None:
        if self.log_handle is None:
            raise RuntimeError("commands.log is not open")
        self.log_handle.write(json.dumps(entry, sort_keys=True) + "\n")
        self.log_handle.flush()

    def record(
        self,
        item: Item,
        target: Target,
        command: str | None,
        status: str,
        result: Result | None = None,
        nbytes: int = 0,
    ) -> None:
        self.log(
            {
                "time": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                "phase": item.phase,
                "label": item.label,
                "group": target.group,
                "template": item.command,
                "command": command,
                "exit": None if result is None else result.returncode,
                "duration_s": None if result is None else round(result.duration, 3),
                "bytes": nbytes,
                "status": status,
            }
        )

    # -- classification --

    def classify(self, result: Result) -> str:
        err = result.stderr.decode("utf-8", "replace")
        if result.timed_out:
            return "not captured: timed out"
        if result.returncode == 0:
            return "captured"
        if "a password is required" in err or "a terminal is required" in err:
            return "not captured: sudo needs a password"
        if result.returncode == 127 or "command not found" in err:
            return "not present: command not found"
        line, _ = self.redactor.redact(last_line(err), "stderr")
        if "No such file or directory" in err or "No such container" in err:
            return f"not present: {line}"
        return f"not captured: exit {result.returncode}: {line}"

    # -- expansion --

    def expand(self, item: Item, target: Target) -> tuple[list[tuple[str | None, str]], str | None]:
        names = item.placeholders
        if not names:
            return [(None, item.command)], None
        command = item.command
        iterate: tuple[str, list[str]] | None = None
        for name in names:
            values = target.values.get(name) or []
            if not values:
                return [], f"not captured: nothing discovered for @{name}@"
            if not all(valid_value(name, v) for v in values):
                return [], "not captured: discovered value rejected"
            if name == "CONTAINERS":
                command = command.replace("@CONTAINERS@", " ".join(shlex.quote(v) for v in values))
            else:
                iterate = (name, values)
        if iterate is None:
            return [(None, command)], None
        name, values = iterate
        runs = []
        for index, value in enumerate(values, start=1):
            if name == "DOMAIN":
                suffix = self.domain_group.get(value, f"domain-{index}")
            elif name == "NETWORK":
                suffix = value
            else:
                suffix = None if len(values) == 1 else str(index)
            runs.append((suffix, command.replace(f"@{name}@", shlex.quote(value))))
        return runs, None

    # -- one item --

    def run_item(
        self, item: Item, target: Target, defer: bool = False
    ) -> list[tuple[str | None, str, bytes]]:
        """Run ``item`` on ``target``; returns (suffix, status, stdout) per expansion."""
        if target.reason:
            self.record(item, target, None, target.reason)
            return []
        runs, problem = self.expand(item, target)
        if problem:
            self.record(item, target, None, problem)
            return []
        results = []
        for suffix, command in runs:
            stem = f"{target.group}/{item.name}" + (f".{suffix}" if suffix else "")
            if item.kind == "tree":
                status, nbytes = self._tree(item, target, command, stem)
                results.append((suffix, status, b""))
                continue
            if item.kind == "documents":
                status, nbytes = self._documents(item, target, command)
                results.append((suffix, status, b""))
                continue
            result = self.runner.run(target.argv(command), TIMEOUTS[item.kind])
            status = self.classify(result)
            nbytes = 0
            if result.stdout and not defer:
                text, counts = self.redactor.redact_bytes(result.stdout, f"{stem}.txt")
                nbytes = self.write_text(f"{stem}.txt", text, counts)
            self.record(item, target, command, status, result, nbytes or len(result.stdout))
            results.append((suffix, status, result.stdout))
        return results

    def write_deferred(self, item: Item, target: Target, suffix: str, stdout: bytes) -> None:
        stem = f"{target.group}/{item.name}.{suffix}"
        text, counts = self.redactor.redact_bytes(stdout, f"{stem}.txt")
        self.write_text(f"{stem}.txt", text, counts)

    def probe(self, item: Item, target: Target) -> bool:
        if target.reason:
            self.record(item, target, None, target.reason)
            return False
        argv = target.argv(item.command, verbose=True)
        result = self.runner.run(argv, TIMEOUTS["probe"])
        err = result.stderr.decode("utf-8", "replace")
        hostkey = parse_hostkey(err)
        if hostkey:
            self.hostkeys.append(f"{target.group}\t{hostkey[0]}\t{hostkey[1]}")
        if result.returncode == 0 and not result.timed_out:
            self.record(item, target, item.command, "captured", result)
            return True
        if "Permission denied" in err:
            reason = "not captured: no key"
        else:
            reason = f"not captured: unreachable: {last_line(err) or 'timed out'}"
        self.record(item, target, item.command, reason, result)
        target.reason = reason
        if target is self.host:
            raise HostUnreachable(shlex.join(argv) + "\n" + err)
        return False

    # -- trees and documents --

    def _tree(self, item: Item, target: Target, command: str, stem: str) -> tuple[str, int]:
        index: list[str] = []
        total = 0
        stream_error: list[str] = []

        def consume(stream: IO[bytes]) -> None:
            try:
                read_tree(stream)
            except tarfile.TarError as exc:
                stream_error.append(str(exc))

        def read_tree(stream: IO[bytes]) -> None:
            nonlocal total
            with tarfile.open(fileobj=stream, mode="r|") as archive:
                for member in archive:
                    rel = safe_member_path(member.name)
                    kind = (
                        "file"
                        if member.isreg()
                        else "dir"
                        if member.isdir()
                        else "link"
                        if member.issym() or member.islnk()
                        else "other"
                    )
                    line = (
                        f"{kind}\t{member.mode:04o}\t{member.uname or member.uid}:"
                        f"{member.gname or member.gid}\t{member.size}\t{member.name}"
                    )
                    if member.issym() or member.islnk():
                        line += f" -> {member.linkname}"
                    if rel is None:
                        index.append(line + "\tskipped: unsafe path")
                        continue
                    if not member.isreg():
                        index.append(line)
                        continue
                    handle = archive.extractfile(member)
                    if handle is None:
                        index.append(line + "\tskipped: unreadable member")
                        continue
                    remote = "/" + str(rel) if " -C / " in f" {command} " else str(rel)
                    if member.size > MEMBER_LIMIT_BYTES:
                        digest = hashlib.sha256()
                        chunk = handle.read(CHUNK)
                        while chunk:
                            digest.update(chunk)
                            chunk = handle.read(CHUNK)
                        index.append(line + f"\twithheld: over 1 MB, sha256 {digest.hexdigest()}")
                        continue
                    data = handle.read()
                    if b"\0" in data[:BINARY_PROBE_BYTES]:
                        digest_hex = hashlib.sha256(data).hexdigest()
                        index.append(line + f"\twithheld: binary, sha256 {digest_hex}")
                        continue
                    text, counts = self.redactor.redact_bytes(data, remote)
                    total += self.write_text(f"{stem}/{rel}", text, counts)
                    index.append(line)

        result = self.runner.stream(target.argv(command), TIMEOUTS["tree"], consume)
        err = result.stderr.decode("utf-8", "replace")
        missing = re.findall(r"tar: (.+?): (?:Warning: )?Cannot (?:stat|open)", err)
        status = self.classify(result)
        if status == "captured" and stream_error:
            status = f"not captured: tar stream error: {stream_error[0]}"
        if status == "captured" and missing:
            status = "captured; not present: " + ", ".join(missing)
        for path in missing:
            index.append(f"missing\t-\t-\t-\t{path}\tnot present")
        index_text, counts = self.redactor.redact("\n".join(index) + "\n", f"{stem}.index.txt")
        self.write_text(f"{stem}.index.txt", index_text, counts)
        self.record(item, target, command, status, result, total)
        return status, total

    def _documents(self, item: Item, target: Target, command: str) -> tuple[str, int]:
        dest = self.out / "documents" / target.group
        dest.mkdir(parents=True, exist_ok=True, mode=0o700)
        count = 0
        total = 0
        stream_error: list[str] = []

        def consume(stream: IO[bytes]) -> None:
            try:
                extract(stream)
            except (tarfile.TarError, OSError, RuntimeError) as exc:
                stream_error.append(str(exc))

        def extract(stream: IO[bytes]) -> None:
            nonlocal count, total
            with tarfile.open(fileobj=stream, mode="r|") as archive:
                for member in archive:
                    rel = safe_member_path(member.name)
                    if rel is None or not (member.isreg() or member.isdir()):
                        continue
                    if (dest / rel).exists() and not member.isdir():
                        raise RuntimeError(f"refusing to overwrite documents/{target.group}/{rel}")
                    archive.extract(member, dest, filter="data")
                    if member.isreg():
                        count += 1
                        total += member.size

        result = self.runner.stream(target.argv(command), TIMEOUTS["documents"], consume)
        status = self.classify(result)
        if status == "captured" and stream_error:
            status = f"not captured: tar stream error: {stream_error[0]}"
        elif status == "captured":
            status = f"captured: {count} files"
        self.record(item, target, command, status, result, total)
        return status, total

    # -- phases --

    def selected(self, item: Item) -> bool:
        if self.only is None:
            return True
        if item.label == self.only:
            return True
        wanted = item_by_label(self.only)
        if item.phase != "discover":
            return item.phase == "size" and wanted.phase == "documents"
        return item.target == "host" or wanted.target == "vm"

    def discover_host(self) -> None:
        host = self.host
        values = host.values
        self.run_item(item_by_label("host/hostname"), host)
        domains = self._names("host/virsh-list-names", host)
        networks = self._names("host/virsh-net-list-names", host)
        values["DOMAIN"], values["NETWORK"] = domains, networks
        net_info: dict[str, dict[str, Any]] = {}
        for suffix, status, stdout in self.run_item(item_by_label("host/virsh-net-dumpxml"), host):
            if status == "captured" and suffix:
                with contextlib.suppress(ET.ParseError):
                    net_info[suffix] = parse_network_xml(stdout.decode("utf-8", "replace"))
        iflists = self.run_item(item_by_label("host/virsh-domiflist"), host, defer=True)
        domain_ifaces: dict[str, list[dict[str, str]]] = {}
        for domain, (_suffix, status, stdout) in zip(domains, iflists, strict=False):
            domain_ifaces[domain] = (
                parse_domiflist(stdout.decode("utf-8", "replace")) if status == "captured" else []
            )
        leases: dict[str, list[dict[str, str]]] = {}
        for suffix, status, stdout in self.run_item(
            item_by_label("host/virsh-net-dhcp-leases"), host
        ):
            if status == "captured" and suffix:
                leases[suffix] = parse_leases(stdout.decode("utf-8", "replace"))
        domain_networks = {
            d: (domain_ifaces[d][0]["source"] if domain_ifaces.get(d) else None) for d in domains
        }
        groups, determined = assign_groups(net_info, domain_networks)
        self.domain_group = groups
        for domain, (_suffix, _status, stdout) in zip(domains, iflists, strict=False):
            if stdout:
                self.write_deferred(
                    item_by_label("host/virsh-domiflist"), host, groups[domain], stdout
                )
        self.summary.append(
            "VM roles: "
            + ("determined" if determined else "role undetermined")
            + "; groups: "
            + ", ".join(sorted(groups.values()))
        )
        for domain in domains:
            target = Target(groups[domain], None, self.vm_user, domain=domain)
            address = None
            for iface in domain_ifaces.get(domain, []):
                for lease in leases.get(iface["source"], []):
                    if lease["mac"] == iface["mac"] and lease["protocol"] == "ipv4":
                        address = lease["address"]
            if address and IPV4_RE.match(address):
                target.address = address
            else:
                target.reason = "not captured: no DHCP lease"
            self.vms.append(target)
        values["CONTAINERS"] = self._containers(host)
        inspect = self.run_item(item_by_label("host/docker-inspect"), host)
        if inspect and inspect[0][1] == "captured":
            found = parse_inspect(inspect[0][2].decode("utf-8", "replace"))
            values["ENGINE"], values["APPARMOR"] = found["ENGINE"], found["APPARMOR"]

    def _names(self, label: str, target: Target) -> list[str]:
        results = self.run_item(item_by_label(label), target)
        if results and results[0][1] == "captured":
            return parse_names(results[0][2].decode("utf-8", "replace"))
        return []

    def _containers(self, target: Target) -> list[str]:
        label = "host/docker-ps" if target is self.host else "vm/docker-ps"
        results = self.run_item(item_by_label(label), target)
        if results and results[0][1] == "captured":
            return parse_docker_ps(results[0][2].decode("utf-8", "replace"))
        return []

    def discover_vm(self, vm: Target) -> None:
        if not self.probe(item_by_label("vm/connect"), vm):
            for item in ITEMS:
                if item.target == "vm" and item.label != "vm/connect" and self.selected(item):
                    self.record(item, vm, None, str(vm.reason))
            return
        self.run_item(item_by_label("vm/hostname"), vm)
        vm.values["CONTAINERS"] = self._containers(vm)
        inspect = self.run_item(item_by_label("vm/docker-inspect"), vm)
        if inspect and inspect[0][1] == "captured":
            found = parse_inspect(inspect[0][2].decode("utf-8", "replace"))
            vm.values["OWUI"], vm.values["COMPOSE_DIR"] = found["OWUI"], found["COMPOSE_DIR"]

    def measure(self, vm: Target) -> None:
        total = 0
        for label in ("vm/du-uploads", "vm/du-drop"):
            for _suffix, status, stdout in self.run_item(item_by_label(label), vm):
                size = parse_du(stdout.decode("utf-8", "replace")) if status == "captured" else None
                if size:
                    total += size
                    self.say(f"{vm.group} {label}: {size} bytes ({human(size)})")
        self.sizes[vm.group] = total

    def run(self) -> int:
        if self.out.exists() and any(self.out.iterdir()):
            raise UsageError(f"{self.out} is not empty")
        self.out.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.out.chmod(0o700)
        self.log_handle = (self.out / "commands.log").open("w", encoding="utf-8")
        self.written.add(self.out / "commands.log")
        try:
            code = self._run()
        finally:
            self.log_handle.close()
            self.log_handle = None
        self.finish()
        return code

    def _run(self) -> int:
        self.log(
            {
                "header": "target",
                "group": "host",
                "address": self.host.address,
                "user": self.host.user,
                "ssh": " ".join(SSH_OPTIONS),
            }
        )
        try:
            self.probe(item_by_label("host/connect"), self.host)
        except HostUnreachable as exc:
            self.say("The host does not answer on SSH. Command and output:\n" + str(exc))
            return 1
        self.discover_host()
        wants_vm = self.only is None or item_by_label(self.only).target == "vm"
        if wants_vm:
            for vm in self.vms:
                self.log(
                    {
                        "header": "target",
                        "group": vm.group,
                        "address": vm.address,
                        "user": vm.user,
                        "ssh": " ".join(SSH_OPTIONS),
                    }
                )
                self.discover_vm(vm)
        wants_documents = self.only is None or item_by_label(self.only).phase == "documents"
        if wants_vm and wants_documents:
            for vm in self.vms:
                if not vm.reason:
                    self.measure(vm)
            total = sum(self.sizes.values())
            self.say(f"documents total: {total} bytes ({human(total)})")
            if total > DOCUMENTS_LIMIT_BYTES:
                self.say(
                    f"documents exceed {human(DOCUMENTS_LIMIT_BYTES)}: stopping before any copy"
                )
                return 3
        for item in ITEMS:
            if item.phase != "capture" or not self.selected(item):
                continue
            if item.target == "host":
                self.run_item(item, self.host)
            elif wants_vm:
                for vm in self.vms:
                    if vm.reason:
                        continue
                    self.run_item(item, vm)
        if wants_vm and wants_documents:
            self._documents_phase()
        return 0

    def _documents_phase(self) -> None:
        need = sum(self.sizes.values()) + LOCAL_MARGIN_BYTES
        free = self.free_bytes(self.out)
        for item in ITEMS:
            if item.phase != "documents" or not self.selected(item):
                continue
            for vm in self.vms:
                if vm.reason:
                    continue
                if free < need:
                    self.record(
                        item,
                        vm,
                        None,
                        f"not captured: local disk ({human(free)} free, {human(need)} needed)",
                    )
                    continue
                self.run_item(item, vm)

    def finish(self) -> None:
        (self.out / "commands.log").chmod(0o600)
        lines = ["# REDACTIONS: per written text file, pattern=count, or none", ""]
        totals: dict[str, int] = {}
        for rel in sorted(self.redactions):
            counts = self.redactions[rel]
            for k, v in counts.items():
                totals[k] = totals.get(k, 0) + v
            text = " ".join(f"{k}={v}" for k, v in sorted(counts.items())) or "none"
            lines.append(f"{rel}\t{text}")
        lines += ["", "# totals"] + [f"{k}={v}" for k, v in sorted(totals.items())]
        self.summary += [
            f"documents measured {group}: {n} bytes" for group, n in self.sizes.items()
        ]
        finals = {
            "REDACTIONS.txt": "\n".join(lines) + "\n",
            "hostkey.txt": "".join(f"{line}\n" for line in self.hostkeys),
            "SUMMARY.txt": "".join(f"{line}\n" for line in self.summary),
        }
        for name, text in finals.items():
            path = self._path(name)
            path.write_text(text, encoding="utf-8")
            path.chmod(0o600)
        manifest = write_manifest(self.out)
        checked, bad = check_log(self.out / "commands.log")
        self.say(
            f"commands.log: {checked} entries, "
            + ("all from the committed list" if not bad else f"{len(bad)} NOT from the list")
        )
        self.say(f"MANIFEST.sha256 sha256 {sha256_file(manifest)}")


def check_log(path: Path) -> tuple[int, list[str]]:
    """Entries checked and the ones whose command is not its committed template filled in."""
    checked, bad = 0, []
    for line in path.read_text(encoding="utf-8").splitlines():
        entry = json.loads(line)
        if "header" in entry:
            continue
        checked += 1
        command = entry.get("command")
        template = entry.get("template")
        if template not in TEMPLATES or (
            command is not None and not command_matches_template(template, command)
        ):
            bad.append(entry.get("label", "?"))
    return checked, bad


# --- --list -------------------------------------------------------------------------------------


def list_lines() -> list[str]:
    header = f"{'label':<27} {'target':<6} {'phase':<9} {'kind':<9} {'sudo':<4} {'ro':<9} command"
    lines = [header]
    for item in ITEMS:
        ro = "read-only" if is_read_only(item.command) else "WRITES"
        command = item.command.replace("\n", "\\n")
        lines.append(
            f"{item.label:<27} {item.target:<6} {item.phase:<9} {item.kind:<9} "
            f"{'yes' if item.sudo else 'no':<4} {ro:<9} {command}"
        )
    return lines


# --- fixture comparison (format, not values) ----------------------------------------------------


class NotComparable(Exception):
    pass


def _hw() -> Any:
    sys.path.insert(0, str(REPO / "installer"))
    from symbiont_install import hw

    return hw


def _json_signature(value: Any, path: str = "$") -> set[str]:
    out: set[str] = set()
    if isinstance(value, dict):
        out.add(f"{path}: object with keys {','.join(sorted(value))}")
        for k, v in value.items():
            out |= _json_signature(v, f"{path}.{k}")
    elif isinstance(value, list):
        if not value:
            out.add(f"{path}: empty list")
        for v in value:
            out |= _json_signature(v, f"{path}[]")
    else:
        kind = type(value).__name__ if value is not None else "null"
        if isinstance(value, str) and value.isdigit():
            kind = "digit string"
        out.add(f"{path}: {kind}")
    return out


def _lsblk_signature(text: str) -> set[str]:
    data = json.loads(text)
    sig: set[str] = {f"top-level keys {','.join(sorted(data))}"}

    def walk(node: dict[str, Any]) -> None:
        for key, value in node.items():
            if key == "children":
                for child in value:
                    walk(child)
                continue
            if key == "mountpoints":
                kinds = sorted({"null" if m is None else "string" for m in value}) or ["empty"]
                sig.add(f"mountpoints: list of {'/'.join(kinds)}")
            else:
                kind = "null" if value is None else type(value).__name__
                sig.add(f"{key}: {kind}")

    for device in data.get("blockdevices", []):
        walk(device)
    return sig


def _features_lspci(text: str) -> set[str]:
    hw = _hw()
    lines = [line for line in text.splitlines() if line.strip()]
    feats = {
        "slot with PCI domain" if re.match(r"^[0-9a-f]{4,5}:", line) else "slot without PCI domain"
        for line in lines
    }
    if any("(rev " in line for line in lines):
        feats.add("seen: (rev xx) suffix")
    if any("(prog-if " in line for line in lines):
        feats.add("seen: (prog-if) suffix")
    if len(hw.parse_lspci(text)) != len(lines):
        feats.add("PARSER: lines that parse_lspci does not read")
    return feats


def _features_ls_net(text: str) -> set[str]:
    feats = set()
    for line in text.splitlines():
        fields = line.split()
        if line.startswith("total "):
            feats.add("total line")
        elif line.startswith("-"):
            feats.add("seen: plain file entry")
        elif " -> " in line:
            feats.add(f"symlink entry with {len(fields)} fields")
            target = fields[-1]
            if "/virtual/" in target:
                feats.add("seen: target under ../../devices/virtual/")
            elif target.startswith("../../devices/pci"):
                feats.add("seen: target under ../../devices/pci")
            else:
                feats.add("target outside ../../devices/")
    return feats


def _features_attrs_fixture(text: str) -> set[str]:
    data = {k: v for k, v in json.loads(text).items() if not k.startswith("_")}
    names = {"operstate": "op", "subsystem": "sub", "driver": "drv"}
    feats = set()
    for info in data.values():
        for key in info:
            feats.add(f"field {names.get(key, key)}")
        if info.get("carrier") is None and info.get("operstate") == "down":
            feats.add("seen: carrier unreadable on a down port")
        if info.get("speed") == "-1":
            feats.add("seen: speed -1 on a down port")
    feats.discard("field address")  # sysfs address, not printed by the loop
    return feats


def _features_attrs_real(text: str) -> set[str]:
    feats = set()
    for line in text.splitlines():
        pairs = dict(re.findall(r"(\w+)=(\S*)", line))
        for key in pairs:
            feats.add(f"field {key}")
        if "Invalid argument" in line:
            feats.add("seen: carrier unreadable on a down port")
        if pairs.get("speed") == "-1":
            feats.add("seen: speed -1 on a down port")
    return feats


def _features_free(text: str) -> set[str]:
    hw = _hw()
    feats = set()
    for line in text.splitlines():
        fields = line.split()
        if fields and fields[0] == "total":
            feats.add("header " + " ".join(fields))
        elif fields:
            feats.add(f"row {fields[0]} with {len(fields) - 1} values")
    try:
        hw.parse_free_bytes(text)
    except hw.ParseError:
        feats.add("PARSER: parse_free_bytes fails")
    return feats


def _features_lsblk(text: str) -> set[str]:
    hw = _hw()
    feats = _lsblk_signature(text)
    try:
        hw.parse_lsblk(text)
    except hw.ParseError:
        feats.add("PARSER: parse_lsblk fails")
    return feats


def _features_vgs(text: str) -> set[str]:
    hw = _hw()
    feats = _json_signature(json.loads(text)) if text.strip() else {"empty output"}
    try:
        hw.parse_vgs(text)
    except hw.ParseError:
        feats.add("PARSER: parse_vgs fails")
    return feats


def _features_vulkan(text: str) -> set[str]:
    hw = _hw()
    feats = set()
    lines = text.splitlines()
    for i, line in enumerate(lines[:-1]):
        if line.strip() and re.fullmatch(r"=+|-+", lines[i + 1].strip() or "x"):
            feats.add("section " + re.sub(r"count = \d+", "count = n", line.strip()))
    for line in lines:
        if " = " in line and re.match(r"^\s+\w", line):
            feats.add("device key indented by " + ("tab" if line.startswith("\t") else "spaces"))
            feats.add("device key " + line.split("=")[0].strip())
    try:
        hw.parse_vulkaninfo_summary(text)
    except hw.ParseError:
        feats.add("PARSER: parse_vulkaninfo_summary fails")
    return feats


def _features_os_release(text: str) -> set[str]:
    feats = set()
    for line in text.splitlines():
        if "=" in line and not line.startswith("#"):
            key, _, value = line.partition("=")
            feats.add(f"key {key}" + (" quoted" if value.startswith('"') else ""))
    return feats


def _features_cpuinfo(text: str) -> set[str]:
    hw = _hw()
    block = text.split("\n\n", 1)[0]
    feats = {"key " + line.split(":", 1)[0].strip() for line in block.splitlines() if ":" in line}
    parsed = hw.parse_cpuinfo(text)
    if not parsed["model"] or not parsed["logical_cpus"]:
        feats.add("PARSER: parse_cpuinfo finds no model or no CPU")
    return feats


def _features_route(text: str) -> set[str]:
    lines = text.splitlines()
    feats = {"header " + " ".join(lines[0].split())} if lines else set()
    feats |= {f"row with {len(line.split())} fields" for line in lines[1:] if line.strip()}
    if lines and "\t" in lines[0]:
        feats.add("tab separated")
    return feats


def _features_sources(text: str) -> set[str]:
    return {
        "field " + line.split(":", 1)[0]
        for line in text.splitlines()
        if ":" in line and not line.startswith(("#", " "))
    }


FeatureFn = Callable[[str], set[str]]
COMPARISONS: tuple[tuple[str, str | None, FeatureFn | None, FeatureFn | None, str], ...] = (
    # fixture, archive file, features of the fixture, features of the real output, note
    ("lspci_nn_k9.txt", "host/lspci-nn.txt", _features_lspci, _features_lspci, ""),
    ("sys_class_net_k9.txt", "host/sys-class-net.txt", _features_ls_net, _features_ls_net, ""),
    (
        "sys_class_net_k9_attrs.json",
        "host/sys-class-net-attrs.txt",
        _features_attrs_fixture,
        _features_attrs_real,
        "",
    ),
    ("free_b_k9.txt", "host/free-b.txt", _features_free, _features_free, ""),
    ("lsblk_k9_luks.json", "host/lsblk.txt", _features_lsblk, _features_lsblk, ""),
    ("lsblk_plain.json", "host/lsblk.txt", None, None, "synthetic fixture"),
    ("vgs_k9.json", "host/vgs.txt", _features_vgs, _features_vgs, ""),
    ("vulkaninfo_summary_k9.txt", "host/vulkaninfo.txt", _features_vulkan, _features_vulkan, ""),
    (
        "vulkaninfo_summary_llvmpipe.txt",
        "host/vulkaninfo.txt",
        _features_vulkan,
        _features_vulkan,
        "",
    ),
    (
        "os_release_ubuntu_24_04_5.txt",
        "host/os-release.txt",
        _features_os_release,
        _features_os_release,
        "",
    ),
    ("cpuinfo_k9.txt", "host/cpuinfo.txt", _features_cpuinfo, _features_cpuinfo, ""),
    ("proc_net_route_k9.txt", "host/proc-net-route.txt", _features_route, _features_route, ""),
    ("ubuntu_sources.txt", "host/ubuntu-sources.txt", _features_sources, _features_sources, ""),
    ("os_release_fedora.txt", None, None, None, "no capture: rejection example"),
    ("lspci_nn_nvidia_synthetic.txt", None, None, None, "synthetic fixture"),
    ("lspci_nn_amd_synthetic.txt", None, None, None, "synthetic fixture"),
    ("compose/selftest.yml.tmpl", None, None, None, "not a capture fixture"),
    ("dummy_values.json", None, None, None, "not a capture fixture"),
)


def compare_features(fixture: set[str], real: set[str]) -> str:
    """Format verdict. ``seen:`` features are forms that depend on the box's state: one that
    only the real output shows is a difference (the fixture does not exercise it); one that only
    the fixture shows is a note ("not observed")."""
    parser = sorted(f.removeprefix("PARSER: ") for f in real if f.startswith("PARSER:"))
    fixture = {f for f in fixture if not f.startswith("PARSER:")}
    real = {f for f in real if not f.startswith("PARSER:")}
    only_real = sorted(f.removeprefix("seen: ") for f in real - fixture)
    only_fixture = sorted(f for f in fixture - real if not f.startswith("seen:"))
    not_observed = sorted(f.removeprefix("seen: ") for f in fixture - real if f.startswith("seen:"))
    note = f" (not observed in the real output: {'; '.join(not_observed)})" if not_observed else ""
    if not (parser or only_real or only_fixture):
        return "format identical" + note
    parts = []
    if only_real:
        parts.append("only in the real output: " + "; ".join(only_real))
    if only_fixture:
        parts.append("only in the fixture: " + "; ".join(only_fixture))
    if parser:
        parts.append("finding for T03: " + "; ".join(parser))
    return "differences: " + ". ".join(parts) + note


def statuses_from_log(archive: Path) -> dict[str, str]:
    statuses: dict[str, str] = {}
    log = archive / "commands.log"
    if log.exists():
        for line in log.read_text(encoding="utf-8").splitlines():
            entry = json.loads(line)
            if "label" in entry and entry.get("group") == "host":
                statuses[entry["label"]] = entry["status"]
    return statuses


def compare_fixtures(archive: Path, fixtures: Path = FIXTURES) -> list[str]:
    statuses = statuses_from_log(archive)
    rows = ["| fixture | real output | verdict |", "|---|---|---|"]
    for name, rel, fixture_fn, real_fn, note in COMPARISONS:
        real_name = f"`{rel}`" if rel else "none"
        if fixture_fn is None or real_fn is None or rel is None:
            verdict = f"not comparable: {note}"
            if name == "lsblk_plain.json" and (archive / "host/lsblk.txt").exists():
                keys_fixture = _lsblk_keys(fixtures / name)
                keys_real = _lsblk_keys(archive / "host/lsblk.txt")
                same = "same" if keys_fixture == keys_real else "different"
                verdict += f" (device keys {same} as the real lsblk)"
        elif not (archive / rel).exists() or not statuses.get(
            "host/" + rel.split("/", 1)[1].removesuffix(".txt"), ""
        ).startswith("captured"):
            status = statuses.get("host/" + rel.split("/", 1)[1].removesuffix(".txt"), "")
            reason = (
                "tool absent on the reference build"
                if "command not found" in status
                else "no capture"
            )
            verdict = f"not comparable: {reason}"
        else:
            try:
                fixture_text = (fixtures / name).read_text(encoding="utf-8")
                real_text = (archive / rel).read_text(encoding="utf-8")
                verdict = compare_features(fixture_fn(fixture_text), real_fn(real_text))
            except (ValueError, KeyError) as exc:
                verdict = f"differences: finding for T03: the real output does not load ({exc})"
        rows.append(f"| `{name}` | {real_name} | {verdict.replace('|', ' or ')} |")
    return rows


def _lsblk_keys(path: Path) -> set[str]:
    keys: set[str] = set()

    def walk(node: dict[str, Any]) -> None:
        keys.update(k for k in node if k != "children")
        for child in node.get("children") or []:
            walk(child)

    for device in json.loads(path.read_text(encoding="utf-8")).get("blockdevices", []):
        walk(device)
    return keys


# --- command line -------------------------------------------------------------------------------


def default_out(today: dt.date | None = None) -> Path:
    date = (today or dt.date.today()).isoformat()
    return Path(DEFAULT_OUT.format(date=date)).expanduser()


def main(
    argv: list[str] | None = None,
    runner: Runner | None = None,
    print_fn: Callable[[str], None] = print,
    free_bytes: Callable[[Path], int] | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", help="the old box's address on the dev link")
    parser.add_argument("--user", help="the SSH user on the host")
    parser.add_argument("--vm-user", help="the SSH user in the VMs (default: ssh's own config)")
    parser.add_argument("--out", type=Path, help="archive directory outside the clone")
    parser.add_argument("--list", action="store_true", help="print the item list and exit")
    parser.add_argument("--only", metavar="LABEL", help="run one item (and what it needs)")
    parser.add_argument("--compare-fixtures", type=Path, metavar="ARCHIVE")
    args = parser.parse_args(argv)

    if args.list:
        for line in list_lines():
            print_fn(line)
        return 0
    if args.compare_fixtures:
        for line in compare_fixtures(args.compare_fixtures.expanduser()):
            print_fn(line)
        return 0
    if not args.host:
        print_fn("capture: --host is required")
        return 2
    if args.only:
        try:
            item_by_label(args.only)
        except KeyError:
            print_fn(f"capture: unknown label {args.only}")
            return 2
    out = (args.out.expanduser() if args.out else default_out()).absolute()
    if inside(out, REPO):
        print_fn(f"capture: {out} is inside the clone; the archive stays outside")
        return 2
    capture = Capture(
        out,
        args.host,
        args.user,
        args.vm_user,
        runner or SubprocessRunner(),
        args.only,
        print_fn,
        free_bytes,
    )
    try:
        return capture.run()
    except UsageError as exc:
        print_fn(f"capture: {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
