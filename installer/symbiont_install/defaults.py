"""Product defaults: the single place for default subnets, ports, paths and thresholds.

CLAUDE.md: "Default subnets live in one place (defaults.py)". Nothing in this module describes a
particular machine. Interface names, the addresses a box ends up with, usernames and keys come
from ``config.json`` or from detection (``hw.py``). Values with a config key in Plan Section 6
are only the defaults for that key.
"""

from __future__ import annotations

# --- Network (Plan Sections 3 and 6) ---------------------------------------------------------

# LAN between the box and the Fedora host; config key ``lan_subnet``. The box takes the first
# host address and serves DHCP and DNS on it.
LAN_SUBNET = "10.10.10.0/24"
# libvirt networks: Vault on the isolated bridge, Studio on the NAT bridge.
VAULT_SUBNET = "192.168.100.0/24"
STUDIO_SUBNET = "192.168.200.0/24"

# v0.1 implements only the appliance mode (D17); ``server`` is roadmap.
NETWORK_MODES = ("appliance",)

# --- Ports (Plan Section 3) ------------------------------------------------------------------

PORT_VAULT = 3000
PORT_STUDIO = 3001
PORT_DEEP_RESEARCH = 5000
PORT_CONSOLE = 8443
# Engine instances; nftables admits only loopback and the two VM bridges.
PORT_ENGINE_CHAT = 8081
PORT_ENGINE_EMBEDDINGS = 8082

# --- Instances and VMs (Plan Section 6) ------------------------------------------------------

INSTANCE_NAMES = {"vault": "Vault", "studio": "Studio"}
VM_RAM_GB = 16

# --- Paths on the box ------------------------------------------------------------------------

CONFIG_PATH = "/opt/symbiont/config.json"
# Installer state: state.json, install.lock, progress.jsonl, hardware.json. Root only.
STATE_DIR = "/var/lib/symbiont"
STATE_DIR_MODE = 0o700
STATE_FILE = "state.json"
LOCK_FILE = "install.lock"
PROGRESS_FILE = "progress.jsonl"
HARDWARE_FILE = "hardware.json"
SECRETS_DIR = "/etc/symbiont/secrets"

# --- Preflight (Plan Section 4.1, phase 00) --------------------------------------------------

# /etc/os-release ID -> accepted VERSION_ID values (D4: Ubuntu Server 24.04.x).
SUPPORTED_OS = {"ubuntu": ("24.04",)}

# PROVISIONAL floors: the plan defines no thresholds. RAM: Section 10's smallest tier is a
# 32 GB box, minus slack because MemTotal is lower than the installed RAM (firmware and iGPU
# reservations). Disk: an estimate from the Fast tier, embeddings, reranker and recogniser,
# two VM disks and the container images.
# TODO(S2): set both from the engine benchmark and the frozen model manifest.
MIN_RAM_BYTES = 30 * 1024**3
MIN_FREE_DISK_BYTES = 200 * 1000**3

# Hosts the later phases download from (llama.cpp releases, models). The Ubuntu archive mirrors
# are read from the box's apt sources at run time.
INTERNET_PROBE_URLS = ("https://github.com", "https://huggingface.co")
INTERNET_PROBE_TIMEOUT_S = 10.0

# --- Progress and state ----------------------------------------------------------------------

LOG_TAIL_LINES = 50  # Plan Section 6, rule 4
