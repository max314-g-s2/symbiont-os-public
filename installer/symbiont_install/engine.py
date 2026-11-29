"""The engine, ``symbiont-llm``: the pin, the units, the requests and the namespace probe.

Phases 04 and 05 and the dev driver's box side share this module (spec §2: one code path).

- The pin (D52, row ``llama_cpp_pin``) and the values of D69 and D50 are their own decision
  lines, so they stand here as constants with their decision in a comment, not in defaults.py
  (D70 excludes them; answer A2 of the T04 plan review).
- Three engine units, each in a network namespace of its own (``PrivateNetwork=yes``, D68): the
  router of the chat models and the servers of the embedding and reranker models (D69 item 1).
  Each key-checking port is carried out by ``systemd-socket-proxyd``, started by a socket unit in
  the host's namespace and joined to its engine's namespace (``JoinsNamespaceOf=``).
- The key reaches the engine as a systemd credential (``LoadCredential=``); the file stays root
  0600, and the server is given only its path (``%d`` is the credential directory).
- The namespace probe finds the ports an engine process listens on from the processes
  themselves (the unit's cgroup, their socket inodes, ``/proc/<pid>/net/tcp`` of their own
  namespace) and tries each from the host's namespace (D68, G28). From phase 06 on the proxy
  sockets stand on loopback and on the two bridge gateway addresses, and only there does an
  accepted connection count as one through the proxy (T05).
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import math
import os
import re
import secrets
import unicodedata
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from symbiont_install import defaults
from symbiont_install.manifest import Entry
from symbiont_install.templates import render_template

# --- the pin (D52; row llama_cpp_pin of docs/reference.md) ------------------------------------

BUILD = 12359
COMMIT = "b1b770d90d94cad9e9ea5b993bdbc383a522fb28"
RELEASE_URL = "https://github.com/ggml-org/llama.cpp/releases/download/b12359/"
TOP_DIR = "llama-b12359"  # the archives' top directory


@dataclass(frozen=True)
class Archive:
    name: str
    size: int
    sha256: str

    @property
    def url(self) -> str:
        return RELEASE_URL + self.name


ARCHIVES = {
    "vulkan": Archive(
        "llama-b12359-bin-ubuntu-vulkan-x64.tar.gz",
        36153377,
        "19b60f00395a3f4954e46a5037695bc1d843404fc9d3124f82a612ecd8fbe9f0",
    ),
    "cpu": Archive(
        "llama-b12359-bin-ubuntu-x64.tar.gz",
        23311084,
        "0bc1f091e8916102b6d8f2cf944233a620e90a0f856c72d0ce41150c65c2e72e",
    ),
}
CUDA_MESSAGE = "this version pins no CUDA archive (O14); nothing was downloaded"

# --- values of D69 and D50 (decision lines; they change only by a decision) -------------------

# D69 item 3 named a context of 8192 tokens for every preset and server; D93 gives each model its
# own window, read from its file (gguf.py), named per slot (--kv-unified-per-slot). T06's value
# stays only for the record of T06's renders (T06_UNITS, test_engine_t06a).
T06_CONTEXT_TOKENS = 8192
MODELS_MAX = 1  # D69 item 2: the router holds one chat model at a time
CACHE_RAM_MIB = 0  # D69 item 4: the prompt cache in RAM off, per instance
# D110 (R26 b): two requests in flight per chat model: one chat with its title request in one
# instance; a request of the other instance waits in the server's queue. The memory sum bounds it
# (memory.slots). The two small servers one slot each: more slots bought no time (stage 1,
# serve/embed 1 and serve/rerank 1 in docs/runs/2026-11-24_T06a/measurements.txt).
SLOTS = 2
SLOTS_EMBED = 1
SLOTS_RERANK = 1
# R27 d (D111): the pinned server's own count of context checkpoints per slot, which the build
# leaves in place (common/common.h line 654, n_ctx_checkpoints = 32; the help's "-ctxcp" line,
# docs/runs/2026-11-24_T06a/probe-help.txt line 21). No --ctx-checkpoints is named: the
# constant only enters the memory sum.
CTX_CHECKPOINTS = 32
GPU_LAYERS = 99  # T02's serves (-ngl 99), D50
# D95: the 8-bit context cache for every model, and flash attention on, which the 8-bit V cache
# requires (point 3); D102 point 6: the fit off, so that no argument a later change leaves unset
# is fitted to the free memory of the moment (the window, the layers and the device are named).
GPU_FLASH_ATTN = "on"
CACHE_TYPE = "q8_0"
FIT = "off"
# D69 items 6 and 7: never on a command line or in a preset.
EXCLUDED_OPTIONS = (
    "--tools",
    "--tools-runtime",
    "--allow-unauthenticated-tools",
    "--agent",
    "--mcp-servers-config",
    "--mcp-servers-json",
    "--ui-mcp-proxy",
    "--connect",
    "--connect-code",
    "--metrics",
    "--props",
    "--slot-save-path",
    "--sleep-idle-seconds",
    "-lv",
    "--verbosity",
    "--log-verbosity",
)

CREDENTIAL = "engine-key"
LOOPBACK = "127.0.0.1"
# The router logs at info level when an instance is up (tools/server/server.cpp line 708).
MODEL_LOADED_LINE = "model loaded"


# --- roles, units and ports -------------------------------------------------------------------


@dataclass(frozen=True)
class Role:
    name: str  # chat, embed, rerank
    unit: str
    proxy: str  # the stem of the proxy's .socket and .service
    port: int
    what: str  # for the units' descriptions

    @property
    def socket(self) -> str:
        return f"{self.proxy}.socket"

    @property
    def proxy_service(self) -> str:
        return f"{self.proxy}.service"


ROLES = {
    "chat": Role(
        "chat",
        defaults.ENGINE_UNIT,
        defaults.ENGINE_PROXIES["chat"],
        defaults.PORT_ENGINE_CHAT,
        "chat router",
    ),
    "embed": Role(
        "embed",
        defaults.ENGINE_EMBED_UNIT,
        defaults.ENGINE_PROXIES["embed"],
        defaults.PORT_ENGINE_EMBEDDINGS,
        "embedding",
    ),
    "rerank": Role(
        "rerank",
        defaults.ENGINE_RERANK_UNIT,
        defaults.ENGINE_PROXIES["rerank"],
        defaults.PORT_ENGINE_RERANK,
        "reranker",
    ),
}
SERVER_FLAGS = {"embed": "--embedding", "rerank": "--rerank"}


def server_dir(backend: str) -> str:
    return f"{defaults.ENGINE_DIR}/{backend}/{TOP_DIR}"


def server_path(backend: str) -> str:
    return f"{server_dir(backend)}/llama-server"


def bench_path(backend: str) -> str:
    return f"{server_dir(backend)}/llama-bench"


def key_path() -> str:
    return f"{defaults.SECRETS_DIR}/{defaults.ENGINE_KEY_FILE}"


def preset_path() -> str:
    return f"{defaults.ENGINE_CONF_DIR}/{defaults.PRESET_FILE}"


def model_path(entry: Entry) -> str:
    return f"{defaults.MODELS_DIR}/{entry.file}"


def cache_name() -> str:
    """The name systemd's ``CacheDirectory=`` takes: the path relative to /var/cache."""
    prefix = "/var/cache/"
    if not defaults.ENGINE_CACHE_DIR.startswith(prefix):
        raise ValueError("ENGINE_CACHE_DIR must lie under /var/cache (CacheDirectory=)")
    return defaults.ENGINE_CACHE_DIR[len(prefix) :]


def url(role: str, route: str) -> str:
    return f"http://{LOOPBACK}:{ROLES[role].port}{route}"


# --- the sandbox: one table for the templates and the diagnosis -------------------------------


@dataclass(frozen=True)
class Directive:
    key: str
    value: str
    group: str  # what diag/sandbox removes together (the T04 plan, 3.2)
    reason: str


SANDBOX: tuple[Directive, ...] = (
    Directive("PrivateNetwork", "yes", "network", "D68: a loopback of its own; never removed"),
    Directive("UMask", "0077", "files", "the shader cache is private to the account"),
    Directive("ProtectSystem", "strict", "files", "the tree read-only (spec §10)"),
    Directive("ProtectHome", "yes", "files", "no home directory is the engine's"),
    Directive("PrivateTmp", "yes", "files", "a /tmp of its own"),
    Directive("NoNewPrivileges", "yes", "privileges", "no setuid escalation"),
    Directive("CapabilityBoundingSet", "", "privileges", "the engine needs no capability"),
    Directive("AmbientCapabilities", "", "privileges", "the engine needs no capability"),
    Directive("ProtectKernelTunables", "yes", "protect", "the kernel's settings are not its"),
    Directive("ProtectKernelModules", "yes", "protect", "no module loading"),
    Directive("ProtectKernelLogs", "yes", "protect", "no kernel log"),
    Directive("ProtectControlGroups", "yes", "protect", "the cgroup tree read-only"),
    Directive("ProtectClock", "yes", "protect", "no clock setting"),
    Directive("ProtectHostname", "yes", "protect", "no host name change"),
    Directive("ProtectProc", "invisible", "protect", "other users' processes hidden"),
    Directive(
        "RestrictAddressFamilies",
        "AF_UNIX AF_INET AF_INET6",
        "restrict",
        "loopback HTTP and local sockets only",
    ),
    Directive("RestrictNamespaces", "yes", "restrict", "no new namespaces"),
    Directive("RestrictRealtime", "yes", "restrict", "no realtime scheduling"),
    Directive("RestrictSUIDSGID", "yes", "restrict", "no setuid or setgid files"),
    Directive("LockPersonality", "yes", "restrict", "no execution domain change"),
    Directive("RemoveIPC", "yes", "restrict", "its IPC objects go with it"),
    Directive("SystemCallArchitectures", "native", "syscalls", "native calls only"),
    Directive("SystemCallFilter", "@system-service", "syscalls", "systemd's service allowlist"),
    Directive("SystemCallErrorNumber", "EPERM", "syscalls", "a refused call fails, no kill"),
)
GROUPS = ("devices", "syscalls", "protect", "restrict", "privileges", "files")


def device_directives(render_nodes: Sequence[str] | None) -> list[Directive]:
    """The GPU router: the render nodes only (spec §10); everything else: no device at all."""
    if render_nodes:
        return [Directive("DevicePolicy", "closed", "devices", "only what is listed")] + [
            Directive("DeviceAllow", f"{node} rw", "devices", "the render node")
            for node in render_nodes
        ]
    return [Directive("PrivateDevices", "yes", "devices", "--device none needs no device")]


def sandbox(render_nodes: Sequence[str] | None = None) -> list[Directive]:
    return [*SANDBOX[:1], *device_directives(render_nodes), *SANDBOX[1:]]


def sandbox_text(render_nodes: Sequence[str] | None = None) -> str:
    return "\n".join(f"{d.key}={d.value}" for d in sandbox(render_nodes))


def diag_variants(render_nodes: Sequence[str]) -> dict[str, list[Directive]]:
    """The full set, then the set without one group at a time (PrivateNetwork in every one).

    Without the device pair ``ProtectClock=yes`` goes too: it implies ``DeviceAllow=char-rtc r``,
    and with any DeviceAllow= the default policy admits only what is listed (R9).
    """
    full = sandbox(render_nodes)
    variants = {"all": full}
    for group in GROUPS:
        kept = [d for d in full if d.group != group]
        if group == "devices":
            kept = [d for d in kept if d.key != "ProtectClock"]
        variants[f"without {group}"] = kept
    return variants


# --- rendering --------------------------------------------------------------------------------

# T06a (the plan's 4.1 and 4.3): the window named per slot, the slots explicit, the cache's type,
# flash attention and the fit; the two small servers read their window and slots from a file of
# phase 05's, which knows the model file's header and the memory sum.
SERVER_WINDOW_VAR = "SYMBIONT_WINDOW"
SERVER_SLOTS_VAR = "SYMBIONT_SLOTS"


@dataclass(frozen=True)
class UnitSettings:
    """What the units name beyond their model: the start condition and the servers' options."""

    start_s: int | float  # the helper's measured duration (T06: its limit)
    timeout_start: int | str  # TimeoutStartSec (T06: the limit plus 30 s)
    windows_from_file: bool  # the small servers' window and slots from phase 05's file
    cache_type: str | None = None  # None: the server's own default (f16)
    flash_attn: str | None = None  # None: the server's own default
    fit: str | None = None  # None: the server's own default (on)
    ctx: int | None = None  # T06's -c; None names no context (D93)
    wait_for_devices: bool = False  # D115: the router's Requires= and After= on its nodes
    router_timeout: int | None = None  # the router's --timeout; None: the server's own (3600)

    def environment(self, role: str) -> str:
        lines = ["Environment=LC_ALL=C"]
        if self.windows_from_file:
            lines.append(f"EnvironmentFile={server_env_path(role)}")
        return "\n".join(lines)

    def server_options(self) -> str:
        opts: list[str] = []
        if self.windows_from_file:
            opts += [
                "--parallel",
                "${" + SERVER_SLOTS_VAR + "}",
                "--kv-unified-per-slot",
                "${" + SERVER_WINDOW_VAR + "}",
            ]
        elif self.ctx is not None:
            opts += ["-c", str(self.ctx)]
        if self.cache_type is not None:
            opts += ["--cache-type-k", self.cache_type, "--cache-type-v", self.cache_type]
        if self.flash_attn is not None:
            opts += ["--flash-attn", self.flash_attn]
        if self.fit is not None:
            opts += ["--fit", self.fit]
        opts += ["--cache-ram", str(CACHE_RAM_MIB)]
        return " ".join(opts)

    def device_order(self, gpu_nodes: Sequence[str]) -> str:
        """The router's lines after ``After=local-fs.target`` (D115, R37): Requires= and After=
        on each render node's device unit, each with a leading newline; none on T06's units."""
        if not self.wait_for_devices:
            return ""
        return "".join(f"\nRequires={u}\nAfter={u}" for u in device_units(gpu_nodes))

    def router_options(self) -> str:
        """The router's own options beyond T06's line, each with a leading space (D114)."""
        if self.router_timeout is None:
            return ""
        return f" --timeout {self.router_timeout}"


# T06's units, byte for byte, for the record of T06's renders (test_engine_t06a's digests): its
# start limit of 300 s (ENGINE_START_TIMEOUT_S until T06a) and TimeoutStartSec 30 s beyond it.
T06_UNITS = UnitSettings(
    start_s=300,
    timeout_start=330,
    windows_from_file=False,
    ctx=T06_CONTEXT_TOKENS,
)


def unit_settings() -> UnitSettings:
    """The units as this version installs them (the T06a plan's 4.3 and 4.6): the helper reports
    past the measured start and ends nothing, systemd waits without a limit, and the small
    servers (on the CPU) take their window and slots from phase 05's file."""
    return UnitSettings(
        start_s=defaults.ENGINE_START_MEASURED_S,
        timeout_start="infinity",
        windows_from_file=True,
        cache_type=CACHE_TYPE,
        flash_attn=defaults.ENGINE_CPU_FLASH_ATTN,
        fit=FIT,
        ctx=None,
        router_timeout=defaults.ENGINE_ROUTER_TIMEOUT_S,
        wait_for_devices=True,
    )


def chat_settings(window: int, slots: int) -> ChatSettings:
    """A chat entry's section as this version writes it: its own window per slot, its slot
    count, the 8-bit cache, flash attention as its place has it (on, both) and the fit off."""
    return ChatSettings(window=window, slots=slots, cache_type=CACHE_TYPE, fit=FIT)


def server_env_path(role: str) -> str:
    """The small server's file of phase 05: its window and slot count."""
    return f"{defaults.ENGINE_CONF_DIR}/{role}.env"


def render_server_env(window: int, slots: int) -> str:
    """The file a small server's unit reads (``EnvironmentFile=``), written by phase 05."""
    for name, value in (("window", window), ("slots", slots)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"the server's {name} must be a positive integer")
    return render_template("engine/server-window.tmpl", {"window": window, "slots": slots})


def _common(
    backend: str, render_nodes: Sequence[str] | None, settings: UnitSettings
) -> dict[str, Any]:
    return {
        "user": defaults.ENGINE_USER,
        "credential": CREDENTIAL,
        "key_path": key_path(),
        "server": server_path(backend),
        "python": defaults.PYTHON3,
        "helper": defaults.ENGINE_HELPER,
        "start_timeout": str(settings.start_s),
        "timeout_start": str(settings.timeout_start),
        "sandbox": sandbox_text(render_nodes),
    }


def unit_path(name: str) -> str:
    return f"{defaults.SYSTEMD_UNIT_DIR}/{name}"


def render_units(
    backend: str,
    render_nodes: Sequence[str],
    servers: Mapping[str, Entry],
    settings: UnitSettings | None = None,
) -> dict[str, tuple[str, int]]:
    """Path -> (text, mode) of the units and the helper (phase 04).

    ``servers`` maps ``embed`` and ``rerank`` to their manifest entries; a role without an entry
    gets no unit. The router gets the render nodes on the ``vulkan`` backend, every other unit
    no device. ``settings`` defaults to :func:`unit_settings`.
    """
    settings = settings or unit_settings()
    gpu_nodes = list(render_nodes) if backend == "vulkan" else []
    out: dict[str, tuple[str, int]] = {}
    chat = ROLES["chat"]
    values = {
        **_common(backend, gpu_nodes or None, settings),
        "port": chat.port,
        "what": chat.what,
        "preset": preset_path(),
        "models_max": MODELS_MAX,
        "router_options": settings.router_options(),
        "device_order": settings.device_order(gpu_nodes),
        "cache_dir": defaults.ENGINE_CACHE_DIR,
        "cache_name": cache_name(),
    }
    out[unit_path(chat.unit)] = (render_template("engine/symbiont-llm.service.tmpl", values), 0o644)
    active_roles = ["chat"]
    for role_name in ("embed", "rerank"):
        entry = servers.get(role_name)
        if entry is None:
            continue
        role = ROLES[role_name]
        values = {
            **_common(backend, None, settings),
            "port": role.port,
            "what": role.what,
            "model": model_path(entry),
            "flag": SERVER_FLAGS[role_name],
            "environment": settings.environment(role_name),
            "server_options": settings.server_options(),
        }
        out[unit_path(role.unit)] = (
            render_template("engine/symbiont-llm-server.service.tmpl", values),
            0o644,
        )
        active_roles.append(role_name)
    for role_name in active_roles:
        role = ROLES[role_name]
        values = {
            "what": role.what,
            "port": role.port,
            "user": defaults.ENGINE_USER,
            "engine_unit": role.unit,
            "proxyd": defaults.SOCKET_PROXYD,
            "sandbox": sandbox_text(None),
        }
        out[unit_path(role.socket)] = (render_template("engine/proxy.socket.tmpl", values), 0o644)
        out[unit_path(role.proxy_service)] = (
            render_template("engine/proxy.service.tmpl", values),
            0o644,
        )
    out[defaults.ENGINE_HELPER] = (render_template("engine/wait-health.py.tmpl", {}), 0o755)
    return out


def preset_section(name: str, options: Sequence[tuple[str, Any]]) -> str:
    lines = [f"[{name}]"]
    for key, value in options:
        text = str(value).lower() if isinstance(value, bool) else str(value)
        lines.append(f"{key} = {text}")
    return "\n".join(lines)


@dataclass(frozen=True)
class ChatSettings:
    """What a chat entry's section of the preset names beside its model, its device and its
    threads (the T06a plan's 4.3). ``window`` None is T06's form: no slot count, no window of its
    own, the context in ``[*]``."""

    window: int | None = None  # kv-unified-per-slot: the window of each slot (D93, D102)
    slots: int | None = None  # parallel: an explicit slot count (D102)
    cache_type: str | None = None  # cache-type-k and cache-type-v (D95)
    flash_attn: str | None = None  # None: T06's states (D50 on the GPU; the CPU's argument)
    fit: str | None = None  # fit (D102, point 6)


def preset_options(
    entry: Entry,
    place: str,
    threads: int,
    cpu_flash_attn: str,
    settings: ChatSettings | None = None,
) -> list:
    """The options of a chat entry's section (the T04 plan, 3.3; the T06a plan, 4.3)."""
    s = settings or ChatSettings()
    options: list[tuple[str, Any]] = [("model", model_path(entry))]
    if place == "gpu":
        options.append(("n-gpu-layers", GPU_LAYERS))
        flash = GPU_FLASH_ATTN
    else:
        options += [("device", "none"), ("threads", threads)]
        flash = cpu_flash_attn
    if s.slots is not None:
        options.append(("parallel", s.slots))
    if s.window is not None:
        options.append(("kv-unified-per-slot", s.window))
    if s.cache_type is not None:
        options += [("cache-type-k", s.cache_type), ("cache-type-v", s.cache_type)]
    options.append(("flash-attn", s.flash_attn if s.flash_attn is not None else flash))
    if s.fit is not None:
        options.append(("fit", s.fit))
    if entry.use == "fast":
        options.append(("load-on-startup", True))  # G4: the default model stays loaded
    return options


def preset_for(
    selected: Iterable[Entry],
    backend: str,
    threads: int,
    cpu_flash_attn: str,
    settings: Mapping[str, ChatSettings] | None = None,
    ctx: int | None = None,
) -> str:
    """The preset of the selected chat entries on ``backend`` (D50, D69, D70; T06a's 4.3).
    ``settings`` by entry name; ``ctx`` the context of ``[*]``, None for none (D93)."""
    from symbiont_install import manifest

    settings = settings or {}
    sections = [
        (
            e.name,
            preset_options(
                e, manifest.place(e, backend), threads, cpu_flash_attn, settings.get(e.name)
            ),
        )
        for e in selected
        if e.role == "chat"
    ]
    return render_preset(sections, ctx)


def render_preset(
    sections: Sequence[tuple[str, Sequence[tuple[str, Any]]]], ctx: int | None = None
) -> str:
    """The preset INI (D69): ``[*]`` with the cache (and T06's context), then one section each."""
    shared = ([f"c = {ctx}"] if ctx is not None else []) + [f"cache-ram = {CACHE_RAM_MIB}"]
    body = "".join("\n\n" + preset_section(name, options) for name, options in sections)
    values = {"shared": "\n".join(shared), "sections": body}
    return render_template("engine/presets.ini.tmpl", values, comment=";")


DRM_UNITS = {"": 1, "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3}


def drm_memory(keys: Sequence[Mapping[str, str]]) -> dict[str, int | None]:
    """The device memory of a process's render-node descriptors (their drm keys, the kernel's
    drm-usage-stats): the sums of the drm-resident-* and of the drm-total-* keys in bytes, None
    where no descriptor has a key of that kind."""
    sums: dict[str, int | None] = {"resident": None, "total": None}
    for fd in keys:
        for key, value in fd.items():
            kind = (
                "resident"
                if key.startswith("drm-resident-")
                else ("total" if key.startswith("drm-total-") else None)
            )
            parts = value.split()
            if kind is None or not parts or not parts[0].isdigit():
                continue
            factor = DRM_UNITS.get(parts[1] if len(parts) > 1 else "", 1)
            sums[kind] = (sums[kind] or 0) + int(parts[0]) * factor
    return sums


def gpu_guard(instance: Mapping[str, Any] | None) -> dict[str, Any]:
    """D116 (R39): after a GPU entry's known answer, its instance holds a drm client and its drm
    keys read device memory above 0; a client whose driver gives no memory key is "no reading"
    and passes. The anonymous and the device reading stand beside each other."""
    instance = instance or {}
    out: dict[str, Any] = {"anonymous": instance.get("RssAnon")}
    keys = instance.get("drm") or []
    if not instance:
        return {**out, "device": None, "pass": False, "why": "its instance was not found"}
    if not keys:
        return {**out, "device": None, "pass": False,
                "why": "its instance holds no drm client (no render node open)"}  # fmt: skip
    memory = drm_memory(keys)
    device = memory["resident"] if memory["resident"] is not None else memory["total"]
    if device is None:
        return {**out, "device": "no reading", "pass": True,
                "why": "a drm client whose driver gives no memory key: no reading"}  # fmt: skip
    if device == 0:
        return {**out, "device": 0, "pass": False, "why": "its drm keys read no device memory"}
    return {**out, "device": device, "pass": True, "why": "device memory held"}


def path_unit_name(path: str, suffix: str) -> str:
    """systemd's escaping of a path into a unit name (man/systemd.unit.xml lines 279 to 300 at
    v255.4, "String Escaping for Inclusion in Unit Names"): the path simplified, its leading "/"
    dropped, "/" as "-", every other character outside ASCII alphanumerics, ":", "_" and "." as
    a C-style \\xNN escape of its bytes, and a leading "." escaped too; the root is "-"."""
    parts = [p for p in path.split("/") if p and p != "."]
    if not parts:
        return f"-.{suffix}"
    out = []
    for i, ch in enumerate("/".join(parts)):
        if ch == "/":
            out.append("-")
        elif ch.isascii() and (ch.isalnum() or ch in ":_.") and not (i == 0 and ch == "."):
            out.append(ch)
        else:
            out.extend(f"\\x{b:02x}" for b in ch.encode("utf-8"))
    return "".join(out) + "." + suffix


def device_units(render_nodes: Sequence[str]) -> list[str]:
    """The device unit of each render node (D115): ``/dev/dri/renderD128`` is
    ``dev-dri-renderD128.device``."""
    return [path_unit_name(node, "device") for node in render_nodes]


def device_wait_path(unit: str) -> str:
    """The drop-in of a render node's device unit (D117)."""
    return f"{defaults.SYSTEMD_UNIT_DIR}/{unit}.d/{defaults.DEVICE_WAIT_DROPIN}"


def render_render_rule() -> str:
    """The udev rule of the product (D115): every render node gets a device unit."""
    return render_template("engine/symbiont-render.rules.tmpl", {})


def render_device_wait() -> str:
    """The drop-in of a render node's device unit (D117): the job that waits for it has no limit."""
    return render_template("engine/device-wait.conf.tmpl", {})


def render_i915_conf() -> str:
    """The i915 module's option file (T06a, D108; phase 04's step ``i915-timeout``)."""
    return render_template(
        "engine/symbiont-i915.conf.tmpl",
        {"request_timeout_ms": defaults.I915_REQUEST_TIMEOUT_MS},
    )


# --- the key ----------------------------------------------------------------------------------

KEY_RE = re.compile(r"^[A-Za-z0-9_-]{32,}$")


def new_key() -> str:
    return secrets.token_urlsafe(32)


def read_key(text: str | None) -> str | None:
    """The one key line of the key file (``--api-key-file`` skips lines that start with #)."""
    if text is None:
        return None
    lines = [line.strip() for line in text.splitlines()]
    keys = [line for line in lines if line and not line.startswith("#")]
    if len(keys) == 1 and KEY_RE.fullmatch(keys[0]):
        return keys[0]
    return None


def render_key(key: str) -> str:
    return render_template("engine/engine-api-key.tmpl", {"key": key})


def wrong_key(key: str) -> str:
    """A random key, never the engine's, for the 401 check."""
    while True:
        other = secrets.token_urlsafe(32)
        if other != key:
            return other


# --- the backend ------------------------------------------------------------------------------


class EngineError(Exception):
    def __init__(self, step: str, message: str) -> None:
        super().__init__(message)
        self.step = step


def vulkan_devices(graphics: Mapping[str, Any]) -> list[dict[str, str]]:
    """The Vulkan devices that are not of type CPU (llvmpipe is one of type CPU)."""
    devices = ((graphics.get("vulkan") or {}).get("devices")) or []
    return [d for d in devices if d.get("deviceType") and "CPU" not in d["deviceType"]]


def resolve_backend(configured: str, graphics: Mapping[str, Any]) -> tuple[str, str]:
    """(backend, how it was decided). ``auto`` after phase 01's packages (the T04 plan, 3.2)."""
    if configured == "cuda":
        raise EngineError("backend", CUDA_MESSAGE)
    if configured in ("vulkan", "cpu"):
        return configured, "named in config.json"
    if configured != "auto":
        raise EngineError("backend", f"unknown backend {configured!r}")
    gpus = list(graphics.get("gpus") or [])
    vendors = {g.get("vendor") for g in gpus}
    if not gpus:
        return "cpu", "auto: no GPU"
    if "nvidia" in vendors:
        raise EngineError("backend", f"auto found an NVIDIA GPU, which needs cuda: {CUDA_MESSAGE}")
    usable = vulkan_devices(graphics)
    if vendors & {"intel", "amd"} and usable:
        return "vulkan", f"auto: {usable[0].get('deviceName', 'a Vulkan device')}"
    raise EngineError(
        "backend",
        "auto found a GPU without a Vulkan device of another type than CPU; "
        "set backend: cpu to run on the CPU",
    )


VERSION_RE = re.compile(r"build (\d+), commit ([0-9a-f]+)")


def check_version(text: str) -> tuple[int, str]:
    """Build number and printed commit of ``llama-server --version`` (D52: never the label)."""
    m = VERSION_RE.search(text)
    if m is None:
        raise EngineError("version", "the server printed no build number and commit")
    build, commit = int(m.group(1)), m.group(2)
    if build != BUILD:
        raise EngineError("version", f"build {build}, not the pinned {BUILD}")
    if len(commit) < 7 or not COMMIT.startswith(commit):
        raise EngineError("version", f"commit {commit} is not a prefix of the pinned {COMMIT}")
    return build, commit


def tree_digest(root: Path) -> str:
    """sha256 over the sorted lines '<path> <sha256>' (a link: '<path> -> <target>')."""
    lines = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            lines.append(f"{rel} -> {os.readlink(path)}")
        elif path.is_file():
            lines.append(f"{rel} {hashlib.sha256(path.read_bytes()).hexdigest()}")
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def read_state(state_dir: Path) -> dict[str, Any] | None:
    try:
        data = json.loads((state_dir / defaults.ENGINE_FILE).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


# --- requests ---------------------------------------------------------------------------------


def request(
    urlopen: Callable[..., Any],
    method: str,
    target: str,
    body: Any = None,
    key: str | None = None,
    timeout: float = defaults.ENGINE_REQUEST_TIMEOUT_S,
) -> tuple[int | None, bytes]:
    """(status, body); status None when no answer came. The key goes in a header only."""
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(target, data=data, method=method, headers=headers)  # noqa: S310
    try:
        with urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return None, str(exc).encode()


def key_codes(urlopen: Callable[..., Any], role: str, key: str) -> dict[str, int | None]:
    """``/v1/models`` without the key, with a wrong one, with the key (acceptance 4)."""
    route = url(role, "/v1/models")
    return {
        "no_key": request(urlopen, "GET", route)[0],
        "wrong_key": request(urlopen, "GET", route, key=wrong_key(key))[0],
        "key": request(urlopen, "GET", route, key=key)[0],
    }


KEY_CODES_OK = {"no_key": 401, "wrong_key": 401, "key": 200}

# --- the known-answer request (T02's prompt 1 and judge, scripts/bench_engine.py) -------------

PROMPT = "What is the capital of France? Answer with the city name only."
EXPECTED = r"\bparis\b"
ANSWER_MAX_CHARS = 200
EMBED_INPUT = "the capital of France"
RERANK_QUERY = "What is the capital of France?"
RERANK_DOCUMENTS = (
    "Paris is the capital of France.",
    "Berlin is a city in Germany.",
    "Bananas are yellow.",
)


def chat_body(model: str) -> dict[str, Any]:
    """T02's ``chat_body`` with the model's name and a reasoning budget of 0 tokens (the condition
    T02 ran under through ``--reasoning-budget 0``; server-common.cpp lines 1588 to 1596)."""
    return {
        "model": model,
        "messages": [{"role": "user", "content": PROMPT}],
        "temperature": 0,
        "seed": 42,
        "max_tokens": 256,
        "cache_prompt": False,
        "chat_template_kwargs": {"enable_thinking": False},
        "stream": False,
        "reasoning_budget_tokens": 0,
    }


def normalise_answer(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"[*_`]", "", text).strip()


def judge(content: str | None) -> tuple[bool, str]:
    """T02's judge: the final answer only; reasoning is never judged."""
    if content is None or not content.strip():
        return False, "no final answer"
    text = normalise_answer(content)
    if len(text) > ANSWER_MAX_CHARS:
        return False, f"longer than {ANSWER_MAX_CHARS} characters"
    if re.search(EXPECTED, text, flags=re.IGNORECASE):
        return True, "pass"
    return False, "expected content missing"


def _json(body: bytes) -> Any:
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None


def chat_content(body: bytes) -> str | None:
    data = _json(body)
    try:
        return data["choices"][0]["message"].get("content")
    except (KeyError, IndexError, TypeError, AttributeError):
        return None


def judge_embedding(status: int | None, body: bytes) -> tuple[bool, str, int]:
    """One vector of finite numbers for the fixed sentence."""
    if status != 200:
        return False, f"status {status}", 0
    data = _json(body)
    items = data.get("data") if isinstance(data, dict) else None
    if not isinstance(items, list) or len(items) != 1:
        return False, "not exactly one item", 0
    vector = items[0].get("embedding") if isinstance(items[0], dict) else None
    if not isinstance(vector, list) or not vector:
        return False, "no vector", 0
    finite = all(
        isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v) for v in vector
    )
    if not finite:
        return False, "a value is not a finite number", len(vector)
    return True, "pass", len(vector)


def judge_rerank(status: int | None, body: bytes) -> tuple[bool, str, list[float]]:
    """The relevant document of three (index 0) has the highest score."""
    if status != 200:
        return False, f"status {status}", []
    data = _json(body)
    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, list) or len(results) != len(RERANK_DOCUMENTS):
        return False, "not one result per document", []
    try:
        scores = {int(r["index"]): float(r["relevance_score"]) for r in results}
    except (KeyError, TypeError, ValueError):
        return False, "a result without index or score", []
    ordered = [scores.get(i, float("nan")) for i in range(len(RERANK_DOCUMENTS))]
    top = max(scores, key=lambda i: scores[i])
    if top != 0:
        return False, f"the highest score is at index {top}", ordered
    return True, "pass", ordered


def rerank_body() -> dict[str, Any]:
    return {"query": RERANK_QUERY, "documents": list(RERANK_DOCUMENTS)}


# --- processes, memory and the namespace probe ------------------------------------------------

LISTEN_STATE = "0A"


def _hex_address(text: str, v6: bool) -> str:
    raw = bytes.fromhex(text)
    if not v6:
        return str(ipaddress.IPv4Address(raw[::-1]))
    words = b"".join(raw[i : i + 4][::-1] for i in range(0, 16, 4))
    return str(ipaddress.IPv6Address(words))


def parse_proc_net_tcp(text: str, v6: bool = False) -> list[tuple[str, int, int]]:
    """Listening sockets of /proc/<pid>/net/tcp or tcp6: (address, port, inode)."""
    rows = []
    for line in text.splitlines()[1:]:
        fields = line.split()
        if len(fields) < 10 or fields[3] != LISTEN_STATE:
            continue
        address, _, port = fields[1].partition(":")
        try:
            rows.append((_hex_address(address, v6), int(port, 16), int(fields[9])))
        except ValueError:
            continue
    return rows


def _systemctl_value(runner, prop: str, unit: str) -> str:
    result = runner.run(["systemctl", "show", "-p", prop, "--value", unit], timeout=30)
    return result.stdout.strip() if result.ok else ""


def main_pid(runner, unit: str) -> int | None:
    value = _systemctl_value(runner, "MainPID", unit)
    return int(value) if value.isdigit() and int(value) > 0 else None


def unit_pids(host, runner, unit: str) -> list[int]:
    """Every process of the unit's cgroup (the router's instances included)."""
    group = _systemctl_value(runner, "ControlGroup", unit)
    if not group:
        return []
    root = host.sys_root / "fs" / "cgroup" / group.lstrip("/")
    pids: set[int] = set()
    for procs in [root / "cgroup.procs", *sorted(root.rglob("*/cgroup.procs"))]:
        text = host.read(procs) or ""
        pids.update(int(p) for p in text.split() if p.isdigit())
    return sorted(pids)


def netns(host, pid: int | str) -> str | None:
    try:
        return os.readlink(host.proc_root / str(pid) / "ns" / "net")
    except OSError:
        return None


def socket_inodes(host, pid: int) -> set[int]:
    inodes = set()
    fd_dir = host.proc_root / str(pid) / "fd"
    try:
        entries = list(fd_dir.iterdir())
    except OSError:
        return inodes
    for fd in entries:
        try:
            target = os.readlink(fd)
        except OSError:
            continue
        m = re.fullmatch(r"socket:\[(\d+)\]", target)
        if m:
            inodes.add(int(m.group(1)))
    return inodes


def cmdline(host, pid: int) -> list[str]:
    try:
        raw = (host.proc_root / str(pid) / "cmdline").read_bytes()
    except OSError:
        return []
    return [part.decode("utf-8", "replace") for part in raw.split(b"\0") if part]


def listeners(host, runner, unit: str) -> list[dict[str, Any]]:
    """TCP listeners of the unit's processes, read from their own namespace."""
    found = []
    for pid in unit_pids(host, runner, unit):
        inodes = socket_inodes(host, pid)
        if not inodes:
            continue
        comm = host.read(host.proc_root / str(pid) / "comm") or "?"
        for name, v6 in (("tcp", False), ("tcp6", True)):
            text = host.read(host.proc_root / str(pid) / "net" / name) or ""
            for address, port, inode in parse_proc_net_tcp(text, v6):
                if inode in inodes:
                    found.append({"pid": pid, "comm": comm, "address": address, "port": port})
    return found


VM_SUBNETS = (defaults.VAULT_SUBNET, defaults.STUDIO_SUBNET)


def bridge_gateways() -> dict[str, str]:
    """The first host of each VM subnet: where phase 06's proxy sockets listen (D68, T05)."""
    keys = ("vault", "studio")
    return {
        key: str(ipaddress.IPv4Network(subnet).network_address + 1)
        for key, subnet in zip(keys, VM_SUBNETS, strict=True)
    }


def scope(address: str, lan_subnet: str) -> str:
    addr = ipaddress.ip_address(address)
    if addr.is_loopback:
        return "loopback"
    if addr.version == 4 and addr in ipaddress.IPv4Network(lan_subnet):
        return "lan"
    if addr.version == 4 and any(addr in ipaddress.IPv4Network(s) for s in VM_SUBNETS):
        return "bridge"
    return "other"


def bridge_proxies(role: str) -> list[str]:
    """The proxy services phase 06 installs for ``role``, one per bridge."""
    return [f"{stems[role]}.service" for stems in defaults.ENGINE_BRIDGE_PROXIES.values()]


def host_addresses(runner) -> list[str]:
    """Every address of the box's interfaces but IPv6 link-local (it needs a zone)."""
    result = runner.run(["ip", "-j", "addr"], timeout=30)
    try:
        links = json.loads(result.stdout or "[]") if result.ok else []
    except json.JSONDecodeError:
        links = []
    addresses = []
    for link in links:
        for info in link.get("addr_info", []):
            local = info.get("local")
            if not local:
                continue
            try:
                addr = ipaddress.ip_address(local)
            except ValueError:
                continue
            if addr.version == 6 and addr.is_link_local:
                continue
            if local not in addresses:
                addresses.append(local)
    return addresses


def probe(host, runner, roles: Iterable[str], lan_subnet: str) -> dict[str, Any]:
    """D68: no port an engine process listens on accepts a connection from the host's namespace
    but through the proxy's sockets, which stand on loopback (phase 04) and on the two bridge
    gateway addresses (phase 06): an engine port accepted at any other address of the box is a
    finding. Every proxy of a role runs in its engine's namespace or not at all. Addresses
    appear as scopes with counts (R6 b)."""
    proxy_ports = {ROLES[r].port for r in ROLES}
    gateways = set(bridge_gateways().values())
    own = netns(host, "self")
    targets = list(dict.fromkeys([LOOPBACK, "::1", *host_addresses(runner)]))
    report: dict[str, Any] = {"host_netns": own, "units": [], "accepted": [], "namespaces_ok": True}
    for role_name in roles:
        role = ROLES[role_name]
        engine_pid = main_pid(runner, role.unit)
        proxy_pid = main_pid(runner, role.proxy_service)
        engine_ns = netns(host, engine_pid) if engine_pid else None
        proxy_ns = netns(host, proxy_pid) if proxy_pid else None
        bridge_ns = {}
        for service in bridge_proxies(role_name):
            pid = main_pid(runner, service)
            bridge_ns[service] = netns(host, pid) if pid else None
        ns_ok = (
            engine_ns is not None
            and engine_ns != own
            and proxy_ns in (None, engine_ns)
            and all(ns in (None, engine_ns) for ns in bridge_ns.values())
        )
        report["namespaces_ok"] = report["namespaces_ok"] and ns_ok
        ports = []
        for item in listeners(host, runner, role.unit):
            port = item["port"]
            outcomes: dict[str, dict[str, int]] = {}
            for target in targets:
                accepted = host.connect(target, port, 2.0)
                where = scope(target, lan_subnet)
                proxied = port in proxy_ports and (where == "loopback" or target in gateways)
                if proxied:
                    outcome = "through the proxy" if accepted else "refused"
                else:
                    outcome = "accepted" if accepted else "refused"
                outcomes.setdefault(where, {}).setdefault(outcome, 0)
                outcomes[where][outcome] += 1
                if outcome == "accepted":
                    report["accepted"].append({"unit": role.unit, "port": port, "scope": where})
            ports.append(
                {
                    "port": port,
                    "listener": "own" if item["pid"] == engine_pid else "instance",
                    "comm": item["comm"],
                    "bound": scope(item["address"], lan_subnet),
                    "from_host": outcomes,
                }
            )
        report["units"].append(
            {
                "unit": role.unit,
                "engine_netns": engine_ns,
                "proxy_netns": proxy_ns,
                "bridge_proxy_netns": bridge_ns,
                "netns_ok": ns_ok,
                "listeners": ports,
            }
        )
    report["ok"] = not report["accepted"] and report["namespaces_ok"]
    return report


def _kib_fields(text: str, names: Sequence[str]) -> dict[str, int]:
    out = {}
    for line in text.splitlines():
        key, _, value = line.partition(":")
        if key in names:
            parts = value.split()
            if parts and parts[0].isdigit():
                out[key] = int(parts[0]) * 1024
    return out


def process_memory(host, pid: int) -> dict[str, int]:
    """The process's resident memory and, for the sum as built (T06a, R30 c), its anonymous,
    file and shared parts and its swap, as /proc/<pid>/status gives them."""
    text = host.read(host.proc_root / str(pid) / "status") or ""
    return _kib_fields(text, ("VmRSS", "VmHWM", "RssAnon", "RssFile", "RssShmem", "VmSwap"))


def mem_available(host) -> int | None:
    text = host.read(host.proc_root / "meminfo") or ""
    return _kib_fields(text, ("MemAvailable",)).get("MemAvailable")


def drm_keys(host, pid: int) -> list[dict[str, str]]:
    """The ``drm-*`` keys of the process's render-node descriptors, where the driver reports
    them (/proc/<pid>/fdinfo)."""
    out = []
    fd_dir = host.proc_root / str(pid) / "fd"
    try:
        entries = sorted(fd_dir.iterdir(), key=lambda p: p.name)
    except OSError:
        return out
    for fd in entries:
        try:
            target = os.readlink(fd)
        except OSError:
            continue
        if not target.startswith("/dev/dri/renderD"):
            continue
        text = host.read(host.proc_root / str(pid) / "fdinfo" / fd.name) or ""
        keys = {}
        for line in text.splitlines():
            key, _, value = line.partition(":")
            if key.startswith("drm-"):
                keys[key.strip()] = value.strip()
        if keys:
            out.append(keys)
    return out


def instance_pid(host, runner, alias: str) -> int | None:
    """The router's child that serves ``alias`` (its arguments carry ``--alias <name>``)."""
    for pid in unit_pids(host, runner, ROLES["chat"].unit):
        args = cmdline(host, pid)
        for i, arg in enumerate(args[:-1]):
            if arg == "--alias" and args[i + 1] == alias:
                return pid
    return None


def instance_ports(host, runner) -> list[int]:
    """The ports the router's instances listen on (not the router's own)."""
    router = main_pid(runner, ROLES["chat"].unit)
    return sorted(
        {i["port"] for i in listeners(host, runner, ROLES["chat"].unit) if i["pid"] != router}
    )


# --- the load line read back (T06a, the plan's 4.1, R13) --------------------------------------

LOADING_RE = re.compile(r"load_model: loading model '([^']*)'")
LOAD_LINE_RE = re.compile(
    r"load_model: initializing, n_slots = (\d+), n_ctx_slot = (\d+), kv_unified = '(\w+)'"
)
PORT_PREFIX_RE = re.compile(r"^\[(\d+)\] ")


@dataclass(frozen=True)
class LoadLine:
    slots: int
    window: int
    unified: bool


def _load_line(line: str) -> LoadLine | None:
    m = LOAD_LINE_RE.search(line)
    if m is None:
        return None
    return LoadLine(int(m.group(1)), int(m.group(2)), m.group(3) == "true")


def _port(line: str) -> str | None:
    m = PORT_PREFIX_RE.match(line)
    return m.group(1) if m else None


def router_load_line(journal: str, model_file: str) -> LoadLine | None:
    """The router's journal since its main process started (``-o cat``): the last line
    ``loading model '<path>'`` whose path is the entry's file, and the first load line of the
    same bracketed port after it; with ``--models-max 1`` that is the instance that answered.
    None where no such line stands (R13: a failure of its own, never a wrong value)."""
    lines = journal.splitlines()
    found: int | None = None
    port: str | None = None
    for i, line in enumerate(lines):
        m = LOADING_RE.search(line)
        if m and m.group(1) == model_file:
            found, port = i, _port(line)
    if found is None:
        return None
    for line in lines[found + 1 :]:
        if _port(line) != port:
            continue
        load = _load_line(line)
        if load is not None:
            return load
    return None


def server_load_line(journal: str) -> LoadLine | None:
    """A small server's journal since its start: its last load line."""
    found = None
    for line in journal.splitlines():
        load = _load_line(line)
        if load is not None:
            found = load
    return found


def start_epoch(runner, unit: str) -> str | None:
    """The unit's main process start as ``@<seconds>``, for ``journalctl --since`` (R13: the
    main process's start, not the unit's activation, which comes after the helper)."""
    result = runner.run(
        ["systemctl", "show", "--timestamp=unix", "-p", "ExecMainStartTimestamp", "--value", unit],
        timeout=30,
    )
    value = result.stdout.strip() if result.ok else ""
    return value if re.fullmatch(r"@\d+", value) else None


def journal_since(runner, unit: str, since: str) -> str:
    """The unit's journal since ``since``, the messages only (``-o cat``)."""
    result = runner.run(
        ["journalctl", "-u", unit, "--since", since, "-o", "cat", "--no-pager"],
        timeout=120,
        ok_codes=(0, 1),
    )
    return result.stdout


def server_argv(backend: str, role: str, entry: Entry, window: int, slots: int) -> list[str]:
    """A small server's command line as its unit and phase 05's file give it, ``%d`` left as
    systemd writes it in the unit (R4: phase 05 compares it with the running process's)."""
    import shlex

    units = render_units(backend, [], {role: entry})
    text, _mode = units[unit_path(ROLES[role].unit)]
    line = next(x for x in text.splitlines() if x.startswith("ExecStart="))
    values = {SERVER_WINDOW_VAR: str(window), SERVER_SLOTS_VAR: str(slots)}
    return [
        values.get(w[2:-1], w) if w.startswith("${") and w.endswith("}") else w
        for w in shlex.split(line.removeprefix("ExecStart="))
    ]


def argv_matches(expected: Sequence[str], running: Sequence[str]) -> bool:
    """The running command line is the expected one; a ``%d/<name>`` argument matches the
    credential's path that systemd gave it (``/run/credentials/<unit>/<name>``)."""
    if len(expected) != len(running):
        return False
    for want, have in zip(expected, running, strict=True):
        if want.startswith("%d/"):
            if not have.endswith("/" + want[3:]):
                return False
        elif want != have:
            return False
    return True


def props_reading(props: bytes, slots: bytes) -> tuple[int | None, list[int]]:
    """``GET /props`` (``total_slots``) and ``GET /slots`` (each slot's ``n_ctx``) of an
    instance: its slot count and the windows of its slots."""
    p, s = _json(props), _json(slots)
    total = p.get("total_slots") if isinstance(p, dict) else None
    windows = []
    for item in s if isinstance(s, list) else []:
        if isinstance(item, dict) and isinstance(item.get("n_ctx"), int):
            windows.append(item["n_ctx"])
    return (total if isinstance(total, int) else None), windows


def load_mismatch(
    name: str,
    slots: int,
    window: int,
    line: LoadLine | None,
    reading: tuple[int | None, list[int]] | None = None,
) -> str | None:
    """None when the load line (and the instance's own reading) name the slots and the window
    the installer gave; else the message, with both values."""
    named = f"{slots} slots of {window} tokens, not unified"
    if line is None:
        return f"{name}: no load line stands in the journal for it (named {named})"
    if (line.slots, line.window, line.unified) != (slots, window, False):
        unified = "unified" if line.unified else "not unified"
        return (
            f"{name}: named {named}; the load line says {line.slots} slots of "
            f"{line.window} tokens, {unified}"
        )
    if reading is not None:
        total, windows = reading
        if total != slots or len(windows) != slots or any(w != window for w in windows):
            return (
                f"{name}: named {named}; the instance reports {total} slots with windows {windows}"
            )
    return None
