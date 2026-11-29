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
# D112 (T06a, R28): each VM's measured need in whole GiB, the larger of the two: the Studio's
# 3709300736 bytes in use at its lowest MemAvailable during a 40-page conversion
# (docs/runs/2026-11-24_T06a/measurements.txt line 18, measure/vm-convert-studio 1) plus the
# 342704128 bytes that 12 GiB hold beyond the guest's MemTotal of 12542197760 there: 4052004864,
# up to whole GiB because the config key and the domain take whole GiB. Larger documents are
# T06b's to measure.
VM_RAM_GB = 4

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

# Floors. RAM (D112, D120, R27 e): the floor below which some model of the default lineup holds
# no window with its checkpoints: V + S + H + max over the lineup's chat entries of (B + R + C) =
# 9737928704 (two VMs of VM_RAM_GB with VM_QEMU_RAM_BYTES) + 6042971680 (embed and rerank at one
# slot, models.json as D120 sets them) + 1898258432 (HOST_RAM_BYTES) + 69538400448 (deep-moe), by
# memory.floor over models.json (tests/test_memory.py, BoxValuesTest). Disk: still PROVISIONAL
# (D54): the model part of the lineup is known, the VM disks, the images and the Library are
# measured in T05 and T06.
MIN_RAM_BYTES = 87217559264
MIN_FREE_DISK_BYTES = 200 * 1000**3
# The terms of the memory sum that are neither per model nor readable when phase 05 runs (D105),
# each the largest reading in T06a's records taken while no model was loading (D120), by
# memory.host_term and memory.qemu_term (the files under docs/runs/2026-11-24_T06a/):
# - the host as phases 00 to 08 leave it: probe/terms-after-trial 1 (probe-terms-after-trial.txt),
#   deep-moe loaded after its trial. Left out: the 2125340672 of probe/terms-end 1
#   (probe-terms-end.txt), read 2 s after engine/start-chat while fast's startup load ran; it
#   holds memory of the load, which stands in the model's term once the load has ended (D112,
#   D120). It holds the kernel's own memory that MemAvailable does not count as available and
#   every process of the host but the engine and QEMU; not the page cache, the engine or the VMs.
HOST_RAM_BYTES = 1898258432
# - what each VM's QEMU process holds beyond its guest, per instance (D105 point 2), both with
#   4 GiB guests: the Vault's from probe/terms-after-trial 1 (probe-terms-after-trial.txt), the
#   Studio's from probe/after-boot-terms 1 (probe-after-boot-terms.txt) (D120).
VM_QEMU_RAM_BYTES = {"vault": 600952832, "studio": 547041280}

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
# D118 (A26 R48): needrestart lists what needs a restart and restarts nothing on its own, for
# Ubuntu's runs as for the installer's; needrestart.conf evaluates conf.d/*.conf in sorted order
# (its lines 229 to 235 at 3.6-7ubuntu4.6).
NEEDRESTART_CONF = "/etc/needrestart/conf.d/symbiont.conf"
# D119 (A26 R50, Max's ruling): Ubuntu's automatic upgrades stay as the reference build had them
# and leave these to phase 01: Python regular expressions matched from the start of a package's
# name (50unattended-upgrades lines 20 to 40; unattended-upgrade lines 1005 to 1009 at
# 2.9.1+nmu4ubuntu1). The GPU's user space joins them by its installed binary packages.
UNATTENDED_CONF = "/etc/apt/apt.conf.d/52symbiont-unattended-upgrades"
UNATTENDED_BLACKLIST = ("linux-", "libvirt", "nftables$")
GPU_USERSPACE_SOURCE = "mesa"
GPU_USERSPACE_PACKAGES = ("libvulkan1",)
# D119: their two timers do not catch a missed run up at a boot (a drop-in each).
APT_TIMERS = ("apt-daily.timer", "apt-daily-upgrade.timer")
APT_TIMER_DROPIN = "symbiont.conf"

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

# Flash attention of the models on the CPU, one state for all (D69 item 5): on, because the
# 8-bit V cache requires it (D95, point 3; "quantized V cache requires flash_attn to be
# enabled", the thread's engine/server_kv_q8_fa_off.log.txt). T04's cells had settled off.
ENGINE_CPU_FLASH_ATTN = "on"

# Two waits as reports, never limits (D96 point 3, D104; the T06a plan's 4.6): a start of an
# engine unit, or a known answer, that takes longer than its measured duration is reported once
# per further duration and ended by nothing of ours.
# - The slowest start of an engine unit to its own /health 200 that stage 1 measured, over all
#   its settings: the reranker with 4 slots (docs/runs/2026-11-24_T06a/stage1-report.md line 174,
#   serve/rerank 1); the build's own state was not measured (D112).
ENGINE_START_MEASURED_S = 5.7
# - The slowest known answer, load included, over all of stage 1's settings: deep-moe with 4
#   slots at its own window, its load 75.1 s and its answer 9.839 s
#   (docs/runs/2026-11-24_T06a/measurements.txt line 49, serve/deep-moe-q8-k 1; D112).
KNOWN_ANSWER_MEASURED_S = 84.9
# Other requests to a loaded server (T04's; T06c's to settle).
ENGINE_REQUEST_TIMEOUT_S = 60
# T06a, D114 (R35): the router's read and write timeout (``--timeout``), which in router mode is
# also the read timeout of its proxy to an instance (tools/server/server-models.cpp lines 2680
# to 2682, the 500 of line 2805; common/arg.cpp lines 3581 to 3587, at b12359): the server's own
# default of 3600 s ended trial/silence-vault's request at 3600.026 s
# (docs/runs/2026-11-24_T06a/trial-silence-vault.json). The value is the option's own arithmetic:
# the pinned HTTP library hands the seconds to poll as milliseconds in a C int
# (vendor/cpp-httplib/httplib.cpp lines 1872 and 1940 at b12359), and 2147483 is the largest
# whole number of seconds that fits; above it the value overflows. The router only: the small
# servers are plain servers and end no request that is being worked on.
ENGINE_ROUTER_TIMEOUT_S = 2147483
# T06a, D108: the i915 driver's request timeout, "Default request/fence/batch buffer expiration
# timeout." in the kernel's own text (modinfo -p i915; docs/runs/2026-11-24_T06a/
# probe-i915-boot.txt line 4); 0 sets no expiry (gem/i915_gem_context.c lines 993 to 996 at
# v7.0). The module's option file, which the module loader applies when it loads i915.
I915_REQUEST_TIMEOUT_MS = 0
I915_MODPROBE_CONF = "/etc/modprobe.d/symbiont-i915.conf"
# T06a, D115 (addendum 3, 2.1): udev gives a render node no device unit (rules.d/99-systemd.rules.in
# has no drm line; 71-seat.rules.in line 34 tags card* for the seat only, at v255.4), so the
# product's rule tags every render node for systemd (man/systemd.device.xml lines 42 to 44 and 55
# to 56) and the router's unit can order itself after its nodes. The number places the file after
# 71-seat.rules and before 99-systemd.rules.
RENDER_RULE_FILE = "/etc/udev/rules.d/72-symbiont-render.rules"
# T06a, D117 (R38, Max: "No limit"): a job that waits for a device unit times out by default
# (src/core/device.c lines 127 to 132, the manager's default of 90 s, at v255.4), a number of
# systemd's; the drop-in of each render node's device unit sets JobRunningTimeoutSec=infinity,
# systemd's own way to set one device's wait (src/shared/generator.c lines 398 to 402;
# man/systemd.unit.xml lines 1114 to 1127; a device unit loads its drop-ins, src/core/device.c
# lines 150 to 153). The drop-in's file name inside the device unit's directory:
DEVICE_WAIT_DROPIN = "symbiont-wait.conf"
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
# T06a (D106, point 4): the guest's shutdown when its memory changes compares with the guests'
# shutdown at T06's reboot, the slower of the two (the Studio's; the Vault's 5.163 s):
# docs/runs/2026-11-24_T06a/measurements.txt line 10, probe/vm-shutdown 1 (D112). None would say
# that no record holds one. It is a report and ends nothing (D96).
VM_SHUTDOWN_MEASURED_S: float | None = 5.179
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
# G29: a session with an end: 24 hours, Max's policy as the owner of the product (D97); the
# page signs in again by itself through the trusted header while the browser holds the Basic
# credentials.
SESSION_LIFETIME = "24h"
# nginx on the way of a request or a document (the T06a plan's 4.8): no size check of ours, "0
# switches the check off" (row nginx_body_check_workspace); the read and send timeouts of every
# server at 2^62 ms in whole seconds, half the range of the signed comparison of nginx's timer
# tree (src/core/ngx_rbtree.c lines 121 to 147 at release-1.30.7; the plan's R3, R17): nginx has
# no value that switches them off, and the longest silence on the engine's path has no bound.
NGINX_BODY_LIMIT = "0"
NGINX_TIMEOUT_S = 4611686018427387
# Docling's synchronous wait: docling-serve's own max_document_timeout, 3_600 * 24 * 7
# (docling_serve/settings.py at v1.38.2; row docling_serve_limits), so the conversion's own limit
# is the one that can be reached.
DOCLING_SYNC_WAIT_S = 604800
# The whole-text number (D100, D101, D112; the T06a plan's 4.8): per chat entry the characters
# and the tokens of the representative text that gives it the fewest characters per token by its
# own vocabulary (docs/benchmarks/2026-11-k9.md at 06fa265, 82370 characters; measure/counts 1,
# docs/runs/2026-11-24_T06a/stage1-report.md lines 353 to 356); qwen3-32b by the thread's count
# on the head of its file with the pinned llama-tokenize over the same texts (its transcript in
# the thread's packet).
# Phase 07 takes the smallest floor(window * characters / tokens) over the selection.
WHOLE_TEXT_CHARS_PER_TOKEN = {
    "fast": (82370, 42323),
    "deep": (82370, 42323),
    "fast-vision": (82370, 45427),
    "deep-moe": (82370, 33469),
    "qwen3-32b": (82370, 41670),
}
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
