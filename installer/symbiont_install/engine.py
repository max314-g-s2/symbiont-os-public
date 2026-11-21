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

CONTEXT_TOKENS = 8192  # D69 item 3: the context of every preset and server
MODELS_MAX = 1  # D69 item 2: the router holds one chat model at a time
CACHE_RAM_MIB = 0  # D69 item 4: the prompt cache in RAM off, per instance
GPU_LAYERS = 99  # T02's serves (-ngl 99), D50
GPU_FLASH_ATTN = "off"  # D50: the state of the GPU models' verdict cells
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


def _common(backend: str, render_nodes: Sequence[str] | None) -> dict[str, Any]:
    return {
        "user": defaults.ENGINE_USER,
        "credential": CREDENTIAL,
        "key_path": key_path(),
        "server": server_path(backend),
        "python": defaults.PYTHON3,
        "helper": defaults.ENGINE_HELPER,
        "start_timeout": defaults.ENGINE_START_TIMEOUT_S,
        "timeout_start": defaults.ENGINE_START_TIMEOUT_S + 30,
        "ctx": CONTEXT_TOKENS,
        "cache_ram": CACHE_RAM_MIB,
        "sandbox": sandbox_text(render_nodes),
    }


def unit_path(name: str) -> str:
    return f"{defaults.SYSTEMD_UNIT_DIR}/{name}"


def render_units(
    backend: str, render_nodes: Sequence[str], servers: Mapping[str, Entry]
) -> dict[str, tuple[str, int]]:
    """Path -> (text, mode) of the units and the helper (phase 04).

    ``servers`` maps ``embed`` and ``rerank`` to their manifest entries; a role without an entry
    gets no unit. The router gets the render nodes on the ``vulkan`` backend, every other unit
    no device.
    """
    gpu_nodes = list(render_nodes) if backend == "vulkan" else []
    out: dict[str, tuple[str, int]] = {}
    chat = ROLES["chat"]
    values = {
        **_common(backend, gpu_nodes or None),
        "port": chat.port,
        "what": chat.what,
        "preset": preset_path(),
        "models_max": MODELS_MAX,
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
            **_common(backend, None),
            "port": role.port,
            "what": role.what,
            "model": model_path(entry),
            "flag": SERVER_FLAGS[role_name],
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


def preset_options(entry: Entry, place: str, threads: int, cpu_flash_attn: str) -> list:
    """The options of a chat entry's section (the T04 plan, 3.3, with their sources)."""
    options: list[tuple[str, Any]] = [("model", model_path(entry))]
    if place == "gpu":
        options += [("n-gpu-layers", GPU_LAYERS), ("flash-attn", GPU_FLASH_ATTN)]
    else:
        options += [("device", "none"), ("threads", threads), ("flash-attn", cpu_flash_attn)]
    if entry.use == "fast":
        options.append(("load-on-startup", True))  # G4: the default model stays loaded
    return options


def preset_for(selected: Iterable[Entry], backend: str, threads: int, cpu_flash_attn: str) -> str:
    """The preset of the selected chat entries on ``backend`` (D50, D69, D70)."""
    from symbiont_install import manifest

    sections = [
        (e.name, preset_options(e, manifest.place(e, backend), threads, cpu_flash_attn))
        for e in selected
        if e.role == "chat"
    ]
    return render_preset(sections)


def render_preset(sections: Sequence[tuple[str, Sequence[tuple[str, Any]]]]) -> str:
    """The preset INI (D69): ``[*]`` with the context and the cache, then one section each."""
    body = "".join("\n\n" + preset_section(name, options) for name, options in sections)
    values = {"ctx": CONTEXT_TOKENS, "cache_ram": CACHE_RAM_MIB, "sections": body}
    return render_template("engine/presets.ini.tmpl", values, comment=";")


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
    text = host.read(host.proc_root / str(pid) / "status") or ""
    return _kib_fields(text, ("VmRSS", "VmHWM"))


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
