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
# D54: two VMs of 12 GiB beside the Deep MoE model loaded alone fit a box of the 96 GB class.
VM_RAM_GB = 12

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

# Floors (D54). RAM: v0.1 requires a box of the 96 GB class; 89 GiB are two VMs of 12 GiB,
# 61 GiB for the Deep MoE model loaded alone, 2 GiB for the embedding and reranker models and
# 2 GiB for the host. Disk: still PROVISIONAL (D54): the model part of the lineup is known, the
# VM disks, the images and the Library are measured in T05 and T06.
MIN_RAM_BYTES = 89 * 1024**3
MIN_FREE_DISK_BYTES = 200 * 1000**3

# Hosts the later phases download from (llama.cpp releases, models). The Ubuntu archive mirrors
# are read from the box's apt sources at run time.
INTERNET_PROBE_URLS = ("https://github.com", "https://huggingface.co")
INTERNET_PROBE_TIMEOUT_S = 10.0

# --- Phases 01 to 03 (D60: each value named in the T03 plan and approved by its thread) ------

# Phase 01, base. The CPU governor of every core (the reference build's choice).
CPU_GOVERNOR = "performance"
# The engine's account (spec 4.1) and the groups of the render node (T02 ran its GPU steps so).
ENGINE_USER = "symbiont-llm"
ENGINE_GROUPS = ("render", "video")
# How long dpkg and apt wait for a lock held by Ubuntu's own apt services. An assumption.
APT_LOCK_TIMEOUT_S = 600

SYSCTL_CONF = "/etc/sysctl.d/60-symbiont.conf"
GOVERNOR_TMPFILES = "/etc/tmpfiles.d/symbiont-governor.conf"
APT_PIN = "/etc/apt/preferences.d/symbiont-no-snapd"

# Phase 02, network. The DHCP pool as host offsets inside lan_subnet, and its lease time
# (the reference build's range in its /24).
DHCP_POOL_OFFSETS = (50, 150)
DHCP_LEASE_TIME = "24h"
# Local names live under .lan, never .local (G11).
LOCAL_DOMAIN = "lan"
# Unbound listens on loopback only, on this port; dnsmasq forwards to it.
RESOLVER_PORT = 5353
# The stable name a USB Wi-Fi adapter gets before netplan runs (G8); outside the kernel's own
# names, which systemd.link(5) warns against.
WIFI_IFACE_NAME = "symwifi0"
# OpenSSH on the box, accepted on the WAN side as in the reference build (O11 is open).
SSH_PORT = 22
# SymbiontOS's own nftables table.
NFT_TABLE = "symbiont"
# How long phase 02 waits after an apply for the LAN address, the default route, a Wi-Fi lease.
# An assumption.
NETWORK_SETTLE_TIMEOUT_S = 90

NETWORK_FILE = "network.json"  # in STATE_DIR: the resolved cable roles
NETWORK_BACKUP_DIR = "/var/lib/symbiont/network-backup"
NETPLAN_DIR = "/etc/netplan"
NETPLAN_LAN = "60-symbiont-lan.yaml"
NETPLAN_WAN = "60-symbiont-wan.yaml"
NETWORKD_DIR = "/etc/systemd/network"
WIFI_LINK = "10-symbiont-wifi.link"
LAN_CARRIER_DROPIN = "symbiont-carrier.conf"
DNSMASQ_CONF = "/etc/dnsmasq.d/symbiont.conf"
DNSMASQ_DROPIN = "/etc/systemd/system/dnsmasq.service.d/symbiont-lan.conf"
UNBOUND_CONF = "/etc/unbound/unbound.conf.d/symbiont.conf"
RESOLV_CONF = "/etc/resolv.conf"
NFTABLES_CONF = "/etc/nftables.conf"
CLOUD_INIT_NET_CFG = "/etc/cloud/cloud.cfg.d/99-symbiont-network.cfg"

# Phase 03, disk unlock at boot. dropbear in the initramfs answers here (spec 4.3, 5b).
UNLOCK_SSH_PORT = 22
UNLOCK_FILE = "unlock.json"  # in STATE_DIR: the initramfs host keys for the install report
DROPBEAR_DIR = "/etc/dropbear/initramfs"
INITRAMFS_UNLOCK_CONF = "/etc/initramfs-tools/conf.d/symbiont-unlock"
INITRAMFS_NETPLAN_SCRIPT = "/etc/initramfs-tools/scripts/init-bottom/symbiont-netplan"

# --- Phases 04 and 05 (D70: each value named in the T04 plan and approved by its thread) -------

# The engine's units (spec §11: symbiont-llm is the engine service): the router of the chat
# models and the servers of the embedding and reranker models (D69 item 1), and per port the
# proxy's .socket and .service (D68).
ENGINE_UNIT = "symbiont-llm.service"
ENGINE_EMBED_UNIT = "symbiont-llm-embed.service"
ENGINE_RERANK_UNIT = "symbiont-llm-rerank.service"
ENGINE_PROXIES = {
    "chat": "symbiont-llm-proxy-chat",
    "embed": "symbiont-llm-proxy-embed",
    "rerank": "symbiont-llm-proxy-rerank",
}
# The reranker's port, after Session 0's two above; inside each engine namespace the engine
# listens on the same number as its socket outside.
PORT_ENGINE_RERANK = 8083

# Binaries and the start helper (root, 0755; /opt/symbiont is root-only, D33), the checked
# archive, the models (root 0755, files 0644), the preset, the key (SECRETS_DIR, root 600), the
# shader cache (systemd's CacheDirectory=: writable, kept across restarts and boots).
ENGINE_DIR = "/opt/symbiont-llm"
ENGINE_ARCHIVE_DIR = "/opt/symbiont-llm/archives"
ENGINE_HELPER = "/opt/symbiont-llm/wait-health"
MODELS_DIR = "/srv/symbiont/models"
ENGINE_CONF_DIR = "/etc/symbiont/engine"
PRESET_FILE = "presets.ini"
ENGINE_KEY_FILE = "engine-api-key"
ENGINE_CACHE_DIR = "/var/cache/symbiont-llm"
ENGINE_FILE = "engine.json"  # in STATE_DIR: the resolved backend, the build, the tree digest
MODEL_FILES_FILE = "model-files.json"  # in STATE_DIR: the record of verified model files
SYSTEMD_UNIT_DIR = "/etc/systemd/system"
SOCKET_PROXYD = "/usr/lib/systemd/systemd-socket-proxyd"
PYTHON3 = "/usr/bin/python3"

# Flash attention of the models on the CPU, one state for all (D69 item 5). "on" for the first
# run, then settled by T04's cells at depth 4096 (docs/runs/2026-11-20_T04/cells.txt): deep-moe
# a tie, fast-vision with off ahead; two different verdicts give off by the handoff's rule.
ENGINE_CPU_FLASH_ATTN = "off"

# Limits in seconds. The start condition: 5 times T02's slowest start to health (60.10 s); a
# known-answer request: twice (69.45 s, the slowest start to first token, plus 256 tokens at
# 2.58 tok/s), 337 s, rounded up; other requests to a loaded server.
ENGINE_START_TIMEOUT_S = 300
KNOWN_ANSWER_TIMEOUT_S = 360
ENGINE_REQUEST_TIMEOUT_S = 60
# Downloads. Assumptions of the session: a minute without a byte is a stall; five failures in a
# row without a new byte stop the phase; half a minute between attempts.
DOWNLOAD_READ_TIMEOUT_S = 60
DOWNLOAD_RETRIES = 5
DOWNLOAD_RETRY_WAIT_S = 30

# --- Phase 06 (D75: each value named in the T05 plan and approved by its thread, A1) ------------

# The libvirt networks, their bridges and the two domains, by instance (spec §11; the bridges'
# names as spec §10 draws them). A bridge's name is an interface name and stands only here.
LIBVIRT_NETWORKS = {"vault": "symbiont-vault-net", "studio": "symbiont-studio-net"}
VM_BRIDGES = {"vault": "virbr1", "studio": "virbr2"}
VM_DOMAINS = {"vault": "symbiont-vault", "studio": "symbiont-studio"}
# The reservation's host offset in VAULT_SUBNET and STUDIO_SUBNET: the gateway is the first host,
# the one VM the next. The VMs' hardware addresses are fixed values in QEMU's prefix, so the
# reservation and the domain agree without state; the bridges are the host's own.
VM_HOST_OFFSET = 2
VM_MACS = {"vault": "52:54:00:00:01:01", "studio": "52:54:00:00:02:01"}
# Assumptions of the session, measured in T06 and T06b: virtual CPUs per VM; a VM's disk and the
# base image in GiB, both thin qcow2 (virtual sizes).
VM_VCPUS = 4
VM_DISK_GB = 40
VM_BASE_GB = 8
# Under libvirt's own image directory (its AppArmor helper and its ownership handling expect
# it); the serial logs in libvirt's own log directory (virtlogd).
VM_IMAGE_DIR = "/var/lib/libvirt/images/symbiont"
VM_BASE_IMAGE = "symbiont-base.qcow2"
VM_LOG_DIR = "/var/log/libvirt/qemu"
VM_FILE = "vms.json"  # in STATE_DIR: the verified cloud image, the base, the disks, the verify
VM_KNOWN_HOSTS = "vm-known-hosts"  # in STATE_DIR: the VMs' public host keys by domain name
VM_LOGIN_KEY = "vm-login"  # in SECRETS_DIR (root 0600), ".pub" beside it
VM_USER = "symbiont"
# Limits in seconds, assumptions of the session: one virt-customize invocation; a VM's first boot
# until SSH answers by key (and the wait for cloud-init); one command inside a VM over SSH.
VM_CUSTOMIZE_TIMEOUT_S = 1800
VM_BOOT_TIMEOUT_S = 600
VM_COMMAND_TIMEOUT_S = 120
# The engine's ports on the two bridges (D68, D75 item 3): per instance and role a socket and a
# proxy service of their own, joined to the same engine namespace.
ENGINE_BRIDGE_PROXIES = {
    "vault": {
        "chat": "symbiont-llm-proxy-chat-vault",
        "embed": "symbiont-llm-proxy-embed-vault",
        "rerank": "symbiont-llm-proxy-rerank-vault",
    },
    "studio": {
        "chat": "symbiont-llm-proxy-chat-studio",
        "embed": "symbiont-llm-proxy-embed-studio",
        "rerank": "symbiont-llm-proxy-rerank-studio",
    },
}
# The parts of later phases that the base ruleset of phase 02 includes (D75 item 1), and phase
# 06's part: the bridges'.
NFT_PARTS_DIR = "/etc/symbiont/nftables.d"
NFT_BRIDGES_PART = "06-bridges.nft"

# --- Phases 07 and 08 (D80: each value named in the T06 plan and approved by its thread) -------

# Phase 07, the stacks. Inside each VM: the compose project's directory (root 0700) and name. On
# the host: the phase's record in STATE_DIR and the directory an archive passes through on its way
# into the Vault (root 0700); in each VM the account's directory for an archive (0700).
STACK_DIR = "/opt/symbiont/stack"
STACK_PROJECT = "symbiont"
STACK_FILE = "stacks.json"
STACK_IMAGE_DIR = "/var/lib/symbiont/images"
VM_IMAGE_TMP = "/var/tmp/symbiont-images"  # noqa: S108 - inside a VM, the account's own 0700
# The per-install secrets of the stacks in SECRETS_DIR (root 0600, D8): nginx's users line, the
# session secret of each Open WebUI and SearXNG's secret.
STACK_SECRET_FILES = {
    "htpasswd": "stack-htpasswd",
    "vault": "stack-vault-session",
    "studio": "stack-studio-session",
    "search": "stack-studio-search",
}
# The login (D15, D26, D88): the header nginx sets from the name Basic authentication established,
# the user's display name beside it, and the internal domains.
TRUSTED_EMAIL_HEADER = "X-Symbiont-Email"
TRUSTED_NAME_HEADER = "X-Symbiont-Name"
INTERNAL_DOMAINS = {"vault": "vault.invalid", "studio": "studio.invalid"}
# G29: a session with an end. An assumption: a working day; the page signs in again by itself
# through the trusted header while the browser holds the Basic credentials.
SESSION_LIFETIME = "12h"
# nginx (row ref_build_nginx_settings): the body limit and the read and send timeouts of every
# server; Docling may convert for as long as a request may wait.
NGINX_BODY_LIMIT = "50m"
NGINX_TIMEOUT_S = 600
DOCLING_SYNC_WAIT_S = 600
# Retrieval (row ref_build_rag_settings).
RAG_CHUNK_TOKENS = 1024
RAG_CHUNK_OVERLAP = 100
RAG_TOP_K = 10
RAG_TOKEN_ENCODING = "cl100k_base"  # noqa: S105 - a tokeniser's name, no secret
# Phase 08: the socket proxies of the Vault's and the Studio's ports on the LAN address (D83).
PORT_PROXIES = {"vault": "symbiont-port-vault", "studio": "symbiont-port-studio"}
# Limits in seconds, assumptions of the session: one pull in the Studio; one scp leg of an archive;
# one docker save or load; docker compose up --wait of one stack; the settings script.
STACK_PULL_TIMEOUT_S = 1800
STACK_COPY_TIMEOUT_S = 1800
STACK_LOAD_TIMEOUT_S = 900
STACK_START_TIMEOUT_S = 900
STACK_API_TIMEOUT_S = 600
# Free bytes needed per compressed byte still to pull: the thread's replica measured 3.41 to 3.92
# bytes on disk per compressed byte for the five pinned images (round 1 of the plan review, R5).
STACK_SPACE_FACTOR = 4
# The local tag a loaded image gets in its own repository in the Vault, so that
# <repository>@<digest> resolves after docker load (round 1, R2).
STACK_LOCAL_TAG = "symbiont-pin"

# --- Progress and state ----------------------------------------------------------------------

LOG_TAIL_LINES = 50  # Plan Section 6, rule 4
