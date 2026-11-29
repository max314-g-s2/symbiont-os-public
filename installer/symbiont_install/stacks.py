"""Phase 07's stacks: the pins, the instances and the files each VM's compose project needs.

The plan of T06 (sections 4 to 9), approved by the T06 thread in three rounds:

- the images are pinned by their linux/amd64 manifest digest (D80), pulled in the Studio VM and
  carried into the Vault VM with ``docker save``, ``scp`` and ``docker load``;
- nginx is the only service with a published port and the only way between the services (D91):
  Open WebUI shares its Docker network with nginx alone and reaches Docling, SearXNG and the
  engine through nginx's inner servers, which pass exactly the routes Open WebUI calls (G32);
- nginx admits a request with valid Basic credentials or with a session Open WebUI confirms, and
  sets the trusted header only from the name Basic established (D15, D26, D88);
- the Vault's nginx refuses Tether's route, the only way of "direct connections" at the pin (D89);
- the settings and texts reach Open WebUI through the in-container script ``stack_webui`` (G22).

The engine's key, the session secrets and the users line stand only in the two environment files
and the users file of a VM (``WEBUI_SECRET_KEY`` and the keys in ``webui.env``), never in the
compose file or nginx's configuration.
"""

from __future__ import annotations

import base64
import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from symbiont_install import defaults, engine, kvm, manifest
from symbiont_install.templates import render_template

# --- the pins (D80; read at the registries on 2026-11-21, approved by name) -------------------


@dataclass(frozen=True)
class Pin:
    name: str
    repository: str
    tag: str  # the release's tag, a comment: never pulled
    digest: str  # the linux/amd64 manifest digest, the one pulled
    config: str  # the config digest: the image id under Docker's classic store
    index: str  # the index digest at the registry, recorded only
    layers: int
    compressed: int  # bytes of the compressed layers at the registry
    release: str
    licence: str

    @property
    def ref(self) -> str:
        return f"{self.repository}@{self.digest}"

    @property
    def local_tag(self) -> str:
        """The tag a loaded image gets in its own repository in the Vault (R2)."""
        return f"{self.repository}:{defaults.STACK_LOCAL_TAG}"

    def image_id(self, store: str) -> str:
        """The id ``docker image inspect`` shows: under the containerd store the digest the image
        was pulled by, under the classic store the config digest."""
        if store == STORE_CONTAINERD:
            return self.digest
        if store == STORE_CLASSIC:
            return self.config
        raise ValueError(f"unknown image store {store!r}")


PINS: dict[str, Pin] = {
    p.name: p
    for p in (
        Pin(
            "nginx",
            "docker.io/library/nginx",
            "1.30.7-alpine",
            "sha256:4d1d4ce08432dc7dfe4af762cb224ce6b5273ae878f41e020ea2425d02ea91a4",
            "sha256:d5f49e5ab196322ceaca86fd802279f6ace122b19c43fa67d80b029f23936f53",
            "sha256:caf4e1e032a20f9c3c5e28fc7f25ffd768ad8677b4975c54193075997b3a97e3",
            8,
            26055355,
            "release-1.30.7, 2026-11-18",
            "BSD-2-Clause",
        ),
        Pin(
            "open-webui",
            "ghcr.io/open-webui/open-webui",
            "v0.13.4",
            "sha256:aa90751262a383d1279d76542fadab3a80c28b527f5415e9ed774182062525c1",
            "sha256:2003e3974c95004cc3c0f42e3f61fa82b7a9b61348b6428475e954c82d31eb51",
            "sha256:d5168bfbc28609eff5bea1b438dd864cf64d185cf6582c02244865e18385b901",
            19,
            1645040116,
            "v0.13.4 at 0666e59, 2026-11-17",
            "Open WebUI License",
        ),
        Pin(
            "docling",
            "ghcr.io/docling-project/docling-serve-cpu",
            "v1.38.2",
            "sha256:7b31b3c2efa17534dfcffb61665b71bbc959ad309b5b7ed82c3bbdcc63cc3d58",
            "sha256:4007b4efcf2bd14cf484307b48b1c0a84c3d2f2b0994d8cb5a3ce41c643d2a34",
            "sha256:7a480a1604fa3b42efeddc7db9527690d9f9bc903226136013e2bfe6b1a4dfb0",
            14,
            2217541197,
            "v1.38.2 at 9c058db, 2026-10-27",
            "MIT",
        ),
        Pin(
            "searxng",
            "docker.io/searxng/searxng",
            "2026.11.21-c6ee3e9fd",
            "sha256:27c6f6eca6aa5284eb8ec6ec40eee787cc4fe3014fad0c82059991a631ea741f",
            "sha256:be131d45cb5daf22a1f47c530b6d11063c76e53bf0efa99d047b07e4b3d4274d",
            "sha256:fc1d81d7e9d04d3c8b3e23c7162feddf5c3d6aecd32e67a56eaabcb8d8747f79",
            5,
            103036929,
            "the date tag of commit c6ee3e9, 2026-11-21",
            "AGPL-3.0",
        ),
        Pin(
            "valkey",
            "docker.io/valkey/valkey",
            "9.2.0-alpine",
            "sha256:e99efc1c5573be5e444c9ddeef424ad65f15b5e948206159274a2ca1c01f5541",
            "sha256:60fbc356e84d1b67b74f41b146fe2d4c122d99e42f38f312416645d94fd15ee4",
            "sha256:c8e2d17498838af5d91e12eb7c11220b3434a7b7131a333e3af52ad5e0b80882",
            7,
            24201575,
            "9.2.0 at d23684e, 2026-11-19",
            "BSD-3-Clause",
        ),
    )
}
IMAGE_SETS = {
    "vault": ("nginx", "open-webui", "docling"),
    "studio": ("nginx", "open-webui", "docling", "searxng", "valkey"),
}
STORE_CONTAINERD = "containerd"
STORE_CLASSIC = "classic"
# The services of each project that run Python (G2: PYTHONUNBUFFERED=1).
PYTHON_SERVICES = ("open-webui", "docling", "searxng")

# --- constants (the T06 plan, 4.3): each value in one place --------------------------------------

NGINX_PORT = 80  # nginx's inner port, the image's EXPOSE
NGINX_HEALTH_PORT = 8099  # the health server, on 127.0.0.1 inside nginx's container only
WEBUI_PORT = 8080  # Open WebUI's config blob: ExposedPorts 8080/tcp, PORT=8080
DOCLING_PORT = 5001  # docling-serve settings.py line 32, Containerfile line 124 at 9c058db
SEARXNG_PORT = 8080  # SearXNG container/Dockerfile lines 55, 56 and 65 at c6ee3e9
VALKEY_PORT = 6379  # valkey.conf line 139
NGINX_GID = 101  # docker-nginx stable/alpine-slim/Dockerfile lines 16 and 17: nginx's workers
NGINX_USERS_PATH = "/etc/nginx/symbiont/users"
# Open WebUI's default retrieval template at the pin (config.py lines 1075 to 1099 at 0666e59),
# read from the image at run time and never copied into the repository.
DEFAULT_RAG_TEMPLATE_SHA256 = "f2f714118e466964ef3c4ffa621f35b92bd24595c89a6b1df7e7e42d603a1d7e"
# The name of the wholeness test's container in the Vault (R14): CHECK_CONTAINER_PREFIX + pin.
CHECK_CONTAINER_PREFIX = "symbiont-check-"
# The tiers' display names (spec section 8).
TIER_NAMES = {
    "fast": "Fast",
    "fast-vision": "Fast vision",
    "deep": "Deep",
    "deep-moe": "Deep MoE",
    "qwen3-32b": "Qwen3 32B",
}
# Entries that Open WebUI shows as text models (D81: no projector in T06).
TEXT_ONLY = ("fast-vision",)
# D92: the function-calling mode of every profile, beside its system prompt. At the pin a chat
# from the page runs "native" unless the request or the profile says otherwise (main.py lines 1324
# to 1328), and a request with a session then carries Open WebUI's built-in tools
# (utils/middleware.py lines 2086 to 2090); in that mode the page's chats use neither the retrieval
# template (utils/tools.py lines 618 to 623) nor the web search pipeline (utils/middleware.py lines
# 2396 to 2405), all at 0666e59.
PROFILE_FUNCTION_CALLING = "legacy"

# The files of a stack inside its VM, under STACK_DIR.
COMPOSE = "compose.yml"
NGINX_CONF = "nginx.conf"
USERS = "users"
WEBUI_ENV = "webui.env"
SEARXNG_SETTINGS = "searxng-settings.yml"
SEARXNG_ENV = "searxng.env"


def stack_path(name: str) -> str:
    return f"{defaults.STACK_DIR}/{name}"


# --- the instances -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Instance:
    key: str  # vault, studio
    name: str  # WEBUI_NAME: the config's instance name (D5)
    vm: kvm.Vm

    @property
    def product(self) -> str:
        return defaults.INSTANCE_NAMES[self.key]

    @property
    def port(self) -> int:
        return {"vault": defaults.PORT_VAULT, "studio": defaults.PORT_STUDIO}[self.key]

    @property
    def domain(self) -> str:
        return defaults.INTERNAL_DOMAINS[self.key]

    @property
    def search(self) -> bool:
        return self.key == "studio"

    @property
    def pins(self) -> list[Pin]:
        return [PINS[n] for n in IMAGE_SETS[self.key]]

    def address_of(self, username: str) -> str:
        return f"{username}@{self.domain}"


def instances(
    names: Mapping[str, str] | None = None, subnets: Mapping[str, str] | None = None
) -> dict[str, Instance]:
    machines = kvm.vms(subnets)
    names = names or defaults.INSTANCE_NAMES
    return {key: Instance(key, names[key], machines[key]) for key in kvm.INSTANCES}


def from_config(config) -> dict[str, Instance]:
    names = {"vault": config.instance_names.vault, "studio": config.instance_names.studio}
    return instances(names)


# --- the whole-text number (D101; the T06a plan's 4.8) -----------------------------------------

# Open WebUI's one number of characters for all models: the environment's seed and the key of
# /api/v1/retrieval/config and its update (routers/retrieval.py at v0.13.4, RETRIEVAL_CONFIG_KEYS
# and ConfigForm; config.py lines 964 to 972, rag.full_context_char_threshold).
WHOLE_TEXT_SETTING = "RAG_FULL_TEXT_CHAR_THRESHOLD"


class StackError(ValueError):
    """A value the stack needs cannot be derived."""


def whole_text_number(
    entries: Iterable[manifest.Entry],
    windows: Mapping[str, int],
    pairs: Mapping[str, tuple[int, int]],
) -> int:
    """The smallest of ``floor(window * characters / tokens)`` over the selected chat entries:
    each entry's own window (its file's header) times the fewest characters per token its own
    vocabulary gives on the representative documents (D100, D101). Under it no model refuses a
    document for its size alone; a chat entry without its window or its pair stops."""
    numbers = []
    for e in entries:
        if e.role != "chat":
            continue
        if e.name not in windows:
            raise StackError(f"{e.name}: no window recorded (phase 05 records it)")
        pair = pairs.get(e.name)
        if not pair or len(pair) != 2 or pair[1] <= 0 or pair[0] <= 0:
            raise StackError(
                f"{e.name}: no characters per token in WHOLE_TEXT_CHARS_PER_TOKEN for the "
                "whole-text number (D101)"
            )
        characters, tokens = pair
        numbers.append(windows[e.name] * characters // tokens)
    if not numbers:
        raise StackError("the selection has no chat entry for the whole-text number")
    return min(numbers)


# --- quoting ------------------------------------------------------------------------------------


def compose_quoted(value: str) -> str:
    """A compose value: ``$`` doubled (compose interpolates it), then a YAML double-quoted scalar,
    which keeps every other character as it is (G38)."""
    return json.dumps(str(value).replace("$", "$$"), ensure_ascii=False)


TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{16,}$")


def env_value(value: str) -> str:
    """A value of an env file of compose: only made tokens stand there, which need no quoting."""
    if not TOKEN_RE.fullmatch(value):
        raise ValueError("an env file holds only made tokens of [A-Za-z0-9_-]")
    return value


# --- Open WebUI's environment (the plan's section 7) -------------------------------------------


def engine_url(role: str) -> str:
    """Open WebUI's URL of an engine port: nginx's inner server of that port (Q2, D91)."""
    return f"http://nginx:{engine.ROLES[role].port}"


def webui_environment(
    instance: Instance, default_model: str, whole_text: int | None = None
) -> list[tuple[str, str]]:
    """The variables of Open WebUI's environment, in the plan's order; the keys are in the env
    file. Settings with a database key are seeds of the first start (G22). ``whole_text`` is the
    whole-text number of D101 (T06a); None leaves Open WebUI's own as T06 did."""
    vault = instance.key == "vault"
    connection = {"0": {"enable": True, "provider": "llama.cpp", "connection_type": "external"}}
    env = [
        ("PYTHONUNBUFFERED", "1"),
        ("WEBUI_NAME", instance.name),
        ("WEBUI_AUTH_TRUSTED_EMAIL_HEADER", defaults.TRUSTED_EMAIL_HEADER),
        ("WEBUI_AUTH_TRUSTED_NAME_HEADER", defaults.TRUSTED_NAME_HEADER),
        ("ENABLE_PASSWORD_AUTH", "true"),
        ("ENABLE_SIGNUP", "false"),
        ("ENABLE_LOGIN_FORM", "false"),
        ("JWT_EXPIRES_IN", defaults.SESSION_LIFETIME),
        ("SESSION_EXPIRES_IN", defaults.SESSION_LIFETIME),
        ("OFFLINE_MODE", "true"),
        ("ENABLE_OLLAMA_API", "false"),
        ("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        ("ENABLE_OPENAI_API", "true"),
        ("OPENAI_API_BASE_URLS", engine_url("chat") + "/v1"),
        ("OPENAI_API_CONFIGS", json.dumps(connection, separators=(",", ":"))),
        ("DEFAULT_MODELS", default_model),
        ("TASK_MODEL", ""),
        ("TASK_MODEL_EXTERNAL", ""),
        ("ENABLE_EVALUATION_ARENA_MODELS", "false"),
        ("ENABLE_API_KEYS", "false"),
        ("USER_PERMISSIONS_FEATURES_API_KEYS", "false"),
        ("ENABLE_COMMUNITY_SHARING", "false"),
        ("ENABLE_USER_WEBHOOKS", "false"),
        ("ENABLE_CHANNELS", "false"),
    ]
    if vault:
        env += [
            ("ENABLE_MEMORIES", "false"),
            ("USER_PERMISSIONS_FEATURES_MEMORIES", "false"),
            ("ENABLE_WEB_SEARCH", "false"),
            ("USER_PERMISSIONS_FEATURES_WEB_SEARCH", "false"),
        ]
    else:
        env += [
            ("ENABLE_WEB_SEARCH", "true"),
            ("USER_PERMISSIONS_FEATURES_WEB_SEARCH", "true"),
            ("WEB_SEARCH_ENGINE", "searxng"),
            ("SEARXNG_QUERY_URL", f"http://nginx:{SEARXNG_PORT}/search?q=<query>"),
            ("BYPASS_WEB_SEARCH_WEB_LOADER", "true"),
            ("BYPASS_WEB_SEARCH_EMBEDDING_AND_RETRIEVAL", "true"),
        ]
    env += [
        ("CONTENT_EXTRACTION_ENGINE", "docling"),
        ("DOCLING_SERVER_URL", f"http://nginx:{DOCLING_PORT}"),
        ("RAG_EMBEDDING_ENGINE", "openai"),
        ("RAG_EMBEDDING_MODEL", "embed"),
        ("RAG_OPENAI_API_BASE_URL", engine_url("embed") + "/v1"),
        ("RAG_RERANKING_ENGINE", "external"),
        ("RAG_RERANKING_MODEL", "rerank"),
        ("RAG_EXTERNAL_RERANKER_URL", engine_url("rerank") + "/v1/rerank"),
        ("ENABLE_RAG_HYBRID_SEARCH", "true"),
        ("RAG_TOP_K", str(defaults.RAG_TOP_K)),
        ("RAG_TOP_K_RERANKER", str(defaults.RAG_TOP_K)),
        ("RAG_TEXT_SPLITTER", "token"),
        ("TIKTOKEN_ENCODING_NAME", defaults.RAG_TOKEN_ENCODING),
        ("CHUNK_SIZE", str(defaults.RAG_CHUNK_TOKENS)),
        ("CHUNK_OVERLAP", str(defaults.RAG_CHUNK_OVERLAP)),
        ("ENABLE_MARKDOWN_HEADER_TEXT_SPLITTER", "true"),
    ]
    if whole_text is not None:
        env.append((WHOLE_TEXT_SETTING, str(whole_text)))
    return env


# Variables of the env file: the secrets, never in the compose file.
WEBUI_SECRET_VARIABLES = (
    "WEBUI_SECRET_KEY",
    "OPENAI_API_KEYS",
    "RAG_OPENAI_API_KEY",
    "RAG_EXTERNAL_RERANKER_API_KEY",
)


def _environment_block(pairs: Iterable[tuple[str, str]], indent: int = 6) -> str:
    pad = " " * indent
    return "\n".join(f"{pad}{key}: {compose_quoted(value)}" for key, value in pairs)


# --- rendering ----------------------------------------------------------------------------------


def default_model(entries: Iterable[manifest.Entry]) -> str:
    fast = [e.name for e in entries if e.use == "fast"]
    if not fast:
        raise ValueError("the selection has no entry of use fast")
    return fast[0]


def render_compose(
    instance: Instance, default_chat_model: str = "fast", whole_text: int | None = None
) -> str:
    pins = {p.name.replace("-", "_"): compose_quoted(p.ref) for p in instance.pins}
    values = {
        "project": compose_quoted(defaults.STACK_PROJECT),
        "image": pins,
        "publish": compose_quoted(f"{instance.vm.address}:{instance.port}:{NGINX_PORT}"),
        "health_url": compose_quoted(f"http://127.0.0.1:{NGINX_HEALTH_PORT}/"),
        "nginx_conf": compose_quoted(f"./{NGINX_CONF}:/etc/nginx/conf.d/default.conf:ro"),
        "users": compose_quoted(f"./{USERS}:{NGINX_USERS_PATH}:ro"),
        "webui_env": compose_quoted(WEBUI_ENV),
        "webui_environment": _environment_block(
            webui_environment(instance, default_chat_model, whole_text)
        ),
        "webui_health": compose_quoted(
            f"curl --silent --fail http://localhost:{WEBUI_PORT}/health"
        ),
        "docling_sync_wait": compose_quoted(str(defaults.DOCLING_SYNC_WAIT_S)),
        "docling_ready": compose_quoted(
            f"import urllib.request as u; u.urlopen('http://127.0.0.1:{DOCLING_PORT}/ready')"
        ),
        "searxng_env": compose_quoted(SEARXNG_ENV),
        "searxng_settings": compose_quoted(f"./{SEARXNG_SETTINGS}:/etc/searxng/settings.yml:ro"),
    }
    template = f"stack/compose-{instance.key}.yml.tmpl"
    return render_template(template, values)


def compose_sidecars(instance: Instance) -> list[str]:
    """Files the compose file names beside itself (stand-ins for ``docker compose config``)."""
    names = [NGINX_CONF, USERS, WEBUI_ENV]
    if instance.search:
        names += [SEARXNG_SETTINGS, SEARXNG_ENV]
    return names


def _upstream_settings(indent: int = 4) -> str:
    pad = " " * indent
    lines = [
        f"client_max_body_size {defaults.NGINX_BODY_LIMIT};",
        "proxy_http_version 1.1;",
        "proxy_buffering off;",
        "proxy_request_buffering off;",
        f"proxy_read_timeout {defaults.NGINX_TIMEOUT_S}s;",
        f"proxy_send_timeout {defaults.NGINX_TIMEOUT_S}s;",
    ]
    return "\n".join(pad + line for line in lines)


# Tether's one route (routers/tether.py line 34 at 0666e59, mounted under /api/v1/tether).
TETHER_ROUTE = "/api/v1/tether/connect"


def render_nginx(instance: Instance) -> str:
    settings = _upstream_settings()
    if instance.search:
        tether = "    # Tether's route passes in the Studio (D89)."
        search = render_template(
            "stack/nginx-search.conf.tmpl",
            {"port": SEARXNG_PORT, "upstream_settings": settings},
            comment=None,
        ).rstrip("\n")
    else:
        tether = (
            "    # D89: Tether's route (direct connections) is refused in the Vault.\n"
            f"    location = {TETHER_ROUTE} {{ return 403; }}"
        )
        search = "# SearXNG: none in the Vault."
    values = {
        "realm": f"SymbiontOS {instance.product}",
        "domain": instance.domain,
        "email_header": defaults.TRUSTED_EMAIL_HEADER,
        "name_header": defaults.TRUSTED_NAME_HEADER,
        "users": NGINX_USERS_PATH,
        "nginx_port": NGINX_PORT,
        "health_port": NGINX_HEALTH_PORT,
        "webui": f"open-webui:{WEBUI_PORT}",
        "docling": f"docling:{DOCLING_PORT}",
        "docling_port": DOCLING_PORT,
        "gateway": instance.vm.gateway,
        "ports": {role: r.port for role, r in engine.ROLES.items()},
        "upstream_settings": settings,
        "tether_location": tether,
        "search_server": search,
    }
    return render_template("stack/nginx.conf.tmpl", values)


def render_webui_env(session_secret: str, engine_key: str) -> str:
    values = {
        "session_secret": env_value(session_secret),
        "engine_key": env_value(engine_key),
    }
    return render_template("stack/webui-environment.tmpl", values)


def render_searxng_env(search_secret: str) -> str:
    return render_template("stack/searxng-environment.tmpl", {"secret": env_value(search_secret)})


def render_searxng_settings() -> str:
    values = {"valkey": compose_quoted(f"valkey://valkey:{VALKEY_PORT}/0")}
    return render_template("stack/searxng-settings.yml.tmpl", values)


USERS_LINE_RE = re.compile(
    r"^(?P<user>[a-z0-9][a-z0-9._-]{0,63}):"
    r"(?P<hash>\$6\$(?P<salt>[^$]{1,16})\$[./0-9A-Za-z]{86})$"
)


def render_users(line: str) -> str:
    if not USERS_LINE_RE.fullmatch(line):
        raise ValueError("the users line is not <user>:<SHA-512 crypt hash>")
    return render_template("stack/nginx-users.tmpl", {"line": line})


def users_salt(line: str) -> str | None:
    m = USERS_LINE_RE.fullmatch(line or "")
    return m.group("salt") if m else None


# --- the product's texts (the plan's section 8) ------------------------------------------------


def text(name: str) -> str:
    return render_template(f"stack/{name}.txt.tmpl", {}, comment=None)


def profiles(entries: Iterable[manifest.Entry]) -> list[dict[str, Any]]:
    """One profile per chat entry of the selection: the engine's model id, the tier's name, the
    one system prompt, the function-calling mode (D92); fast-vision as a text model (D81)."""
    prompt = text("system-prompt").strip()
    out = []
    for e in entries:
        if e.role != "chat":
            continue
        out.append(
            {
                "id": e.name,
                "name": TIER_NAMES.get(e.name, e.name),
                "system": prompt,
                "function_calling": PROFILE_FUNCTION_CALLING,
                "vision": False if e.name in TEXT_ONLY else None,
            }
        )
    return out


# --- the files of a VM ------------------------------------------------------------------------


@dataclass(frozen=True)
class VmFile:
    path: str
    text: str
    mode: int
    uid: int = 0
    gid: int = 0

    def bundle(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "text": self.text,
            "mode": self.mode,
            "uid": self.uid,
            "gid": self.gid,
        }


@dataclass(frozen=True)
class Secrets:
    engine_key: str
    sessions: Mapping[str, str]  # by instance
    search: str
    users_line: str


def stack_files(
    instance: Instance,
    secrets: Secrets,
    default_chat_model: str = "fast",
    whole_text: int | None = None,
) -> list[VmFile]:
    files = [
        VmFile(
            stack_path(COMPOSE), render_compose(instance, default_chat_model, whole_text), 0o644
        ),
        VmFile(stack_path(NGINX_CONF), render_nginx(instance), 0o644),
        VmFile(stack_path(USERS), render_users(secrets.users_line), 0o640, 0, NGINX_GID),
        VmFile(
            stack_path(WEBUI_ENV),
            render_webui_env(secrets.sessions[instance.key], secrets.engine_key),
            0o600,
        ),
    ]
    if instance.search:
        files += [
            VmFile(stack_path(SEARXNG_SETTINGS), render_searxng_settings(), 0o644),
            VmFile(stack_path(SEARXNG_ENV), render_searxng_env(secrets.search), 0o600),
        ]
    return files


# --- the settings payload for the in-container script ------------------------------------------


def settings_payload(
    instance: Instance,
    *,
    username: str,
    engine_key: str,
    entries: Iterable[manifest.Entry],
    avatar_png_b64: str | None = None,
    whole_text: int | None = None,
) -> dict[str, Any]:
    """What ``stack_webui`` gets on standard input: who signs in, what each route must hold.
    ``whole_text`` (T06a, D101) joins the retrieval group; None leaves it as T06 did."""
    entries = list(entries)
    vault = instance.key == "vault"
    admin = {
        "ENABLE_SIGNUP": False,
        "ENABLE_API_KEYS": False,
        "JWT_EXPIRES_IN": defaults.SESSION_LIFETIME,
        "ENABLE_COMMUNITY_SHARING": False,
        "ENABLE_CHANNELS": False,
        "ENABLE_USER_WEBHOOKS": False,
    }
    if vault:
        admin["ENABLE_MEMORIES"] = False
    web: dict[str, Any] = {"ENABLE_WEB_SEARCH": not vault}
    if not vault:
        web.update(
            WEB_SEARCH_ENGINE="searxng",
            SEARXNG_QUERY_URL=f"http://nginx:{SEARXNG_PORT}/search?q=<query>",
            BYPASS_WEB_SEARCH_WEB_LOADER=True,
            BYPASS_WEB_SEARCH_EMBEDDING_AND_RETRIEVAL=True,
        )
    retrieval = {
        "TOP_K": defaults.RAG_TOP_K,
        "ENABLE_RAG_HYBRID_SEARCH": True,
        "TOP_K_RERANKER": defaults.RAG_TOP_K,
        "CONTENT_EXTRACTION_ENGINE": "docling",
        "DOCLING_SERVER_URL": f"http://nginx:{DOCLING_PORT}",
        "RAG_RERANKING_ENGINE": "external",
        "RAG_RERANKING_MODEL": "rerank",
        "RAG_EXTERNAL_RERANKER_URL": engine_url("rerank") + "/v1/rerank",
        "TEXT_SPLITTER": "token",
        "CHUNK_SIZE": defaults.RAG_CHUNK_TOKENS,
        "CHUNK_OVERLAP": defaults.RAG_CHUNK_OVERLAP,
        "ENABLE_MARKDOWN_HEADER_TEXT_SPLITTER": True,
    }
    if whole_text is not None:
        retrieval[WHOLE_TEXT_SETTING] = whole_text
    features = {"api_keys": False}
    if vault:
        features.update(memories=False, web_search=False)
    if avatar_png_b64 is not None:
        base64.b64decode(avatar_png_b64, validate=True)  # the loader checked it is a PNG
    return {
        "instance": instance.key,
        "webui": f"http://127.0.0.1:{WEBUI_PORT}",
        "email_header": defaults.TRUSTED_EMAIL_HEADER,
        "name_header": defaults.TRUSTED_NAME_HEADER,
        "username": username,
        "email": instance.address_of(username),
        "engine_key": engine_key,
        "admin": admin,
        "retrieval": retrieval,
        "web": web,
        "embedding": {
            "RAG_EMBEDDING_ENGINE": "openai",
            "RAG_EMBEDDING_MODEL": "embed",
            "url": engine_url("embed") + "/v1",
        },
        "openai": {
            "ENABLE_OPENAI_API": True,
            "url": engine_url("chat") + "/v1",
            "provider": "llama.cpp",
        },
        "tasks": {"TASK_MODEL": "", "TASK_MODEL_EXTERNAL": ""},
        "features": features,
        "default_models": default_model(entries),
        "profiles": profiles(entries),
        "templates": {
            "latex": text("rag-latex").strip(),
            "strict": text("rag-strict").strip(),
            "default_sha256": DEFAULT_RAG_TEMPLATE_SHA256,
            "active": "normal",
        },
        "avatar_png_b64": avatar_png_b64,
        "vault": vault,
    }


# --- space (the plan's 6.1 step 3, R5) -------------------------------------------------------


def studio_space_needed(missing: Iterable[Pin]) -> int:
    """Free bytes the Studio needs: the factor times the compressed bytes still to pull, plus the
    one archive docker save writes there, bounded by the factor times the largest Vault image."""
    largest = max(PINS[n].compressed for n in IMAGE_SETS["vault"])
    pulls = sum(p.compressed for p in missing)
    return defaults.STACK_SPACE_FACTOR * (pulls + largest)


def vault_space_needed(pin: Pin, archive_bytes: int) -> int:
    return archive_bytes + defaults.STACK_SPACE_FACTOR * pin.compressed


# --- the scripts that run in a VM or a container ------------------------------------------------

# The command line names no value: the script and its data arrive as one JSON object on standard
# input, and the script's ``main(data)`` gives the exit code.
BOOT = (
    "import json,sys;d=json.load(sys.stdin);g={'__name__':'symbiont'};"
    "exec(compile(d['script'],'symbiont','exec'),g);sys.exit(g['main'](d['data']))"
)


def script_input(module, data: Mapping[str, Any]) -> str:
    """The standard input of ``python3 -I -c BOOT`` for one of the script modules."""
    import inspect

    return json.dumps({"script": inspect.getsource(module), "data": dict(data)})


# --- commands into the VMs ----------------------------------------------------------------------


def ssh_options(machine: kvm.Vm, key: str, known_hosts: str) -> list[str]:
    """Phase 06's SSH options (by key, with the known host key and no other)."""
    return kvm.ssh_argv(machine, "true", key=key, known_hosts=known_hosts)[1:-2]


def remote(machine: kvm.Vm, path: str) -> str:
    return f"{defaults.VM_USER}@{machine.address}:{path}"


def scp_argv(options: list[str], source: str, target: str) -> list[str]:
    return ["scp", "-q", *options, source, target]


def compose_command(*args: str) -> str:
    import shlex

    return shlex.join(
        [
            "sudo",
            "-n",
            "docker",
            "compose",
            "-p",
            defaults.STACK_PROJECT,
            "-f",
            stack_path(COMPOSE),
            *args,
        ]
    )


def boot_command(*prefix: str) -> str:
    """``<prefix> python3 -I -c BOOT``: the script and its data come on standard input."""
    import shlex

    return shlex.join([*prefix, "python3", "-I", "-c", BOOT])


def vm_helper_command() -> str:
    return boot_command("sudo", "-n")


def webui_command() -> str:
    """The in-container script, run in Open WebUI's container of the project."""
    import shlex

    return (
        compose_command("exec", "-T", "open-webui")
        + " "
        + shlex.join(["python3", "-I", "-c", BOOT])
    )


def image_store(info: Mapping[str, Any]) -> str:
    """containerd or classic, from ``docker info --format '{{json .}}'``."""
    status = info.get("DriverStatus") or []
    flat = " ".join(" ".join(str(x) for x in pair) for pair in status if isinstance(pair, list))
    if "io.containerd.snapshotter" in flat:
        return STORE_CONTAINERD
    return STORE_CLASSIC


def archive_name(pin: Pin) -> str:
    return f"{pin.name}.tar"


def check_container(pin: Pin) -> str:
    return CHECK_CONTAINER_PREFIX + pin.name


# --- requests through nginx from the host --------------------------------------------------------


def http(
    urlopen,
    method: str,
    url: str,
    *,
    body: Any = None,
    headers: Mapping[str, str] | None = None,
    basic: tuple[str, str] | None = None,
    timeout: float = 60.0,
) -> tuple[int | None, dict[str, str], bytes]:
    """(status, headers, body); status None when no answer came. Basic credentials go in a header
    of the request only."""
    import urllib.error
    import urllib.request

    data = json.dumps(body).encode() if body is not None else None
    h = {"Content-Type": "application/json"} if data is not None else {}
    h.update(headers or {})
    if basic is not None:
        token = base64.b64encode(f"{basic[0]}:{basic[1]}".encode()).decode("ascii")
        h["Authorization"] = "Basic " + token
    req = urllib.request.Request(url, data=data, method=method, headers=h)  # noqa: S310
    try:
        with urlopen(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers or {}), exc.read()
    except (urllib.error.URLError, OSError, ValueError):
        return None, {}, b""


def published_url(instance: Instance, route: str = "/") -> str:
    return f"http://{instance.vm.address}:{instance.port}{route}"
