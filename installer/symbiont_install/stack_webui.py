"""Inside Open WebUI's container: the first admin and the settings (phase 07; the plan, 6.4 and 7).

Phase 07 runs ``docker compose exec -T open-webui python3 -I -c <stacks.BOOT>`` inside a VM and
sends this module's source and its data on standard input. The script talks to Open WebUI on
``127.0.0.1`` inside the container, on the internal network only (G22): it signs in with the
trusted header, which creates the admin at the first request (D15, D26), and keeps the token in
memory. It prints one JSON object of verdicts and status codes and never a token, a key or a
password. Standard library only; it runs under the image's Python and must not import the
installer.
"""

from __future__ import annotations

import ast
import base64
import hashlib
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

# Open WebUI's package in the pinned image (its WorkingDir is /app/backend).
CONFIG_PY = "/app/backend/open_webui/config.py"


class Web:
    """Requests to Open WebUI inside the container, with no proxy."""

    def __init__(self, base: str, opener=None) -> None:
        self.base = base.rstrip("/")
        self.opener = opener or urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.token: str | None = None

    def raw(self, route: str, timeout: float = 60.0):
        """(status, bytes) of a GET with the session token."""
        h = {"Authorization": "Bearer " + self.token} if self.token else {}
        req = urllib.request.Request(self.base + route, headers=h)  # noqa: S310
        try:
            with self.opener.open(req, timeout=timeout) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()
        except (urllib.error.URLError, OSError, ValueError):
            return None, b""

    def call(self, method: str, route: str, body=None, headers=None, timeout: float = 120.0):
        """(status, decoded JSON or None); status None when no answer came."""
        data = json.dumps(body).encode() if body is not None else None
        h = {"Content-Type": "application/json"} if data is not None else {}
        if self.token:
            h["Authorization"] = "Bearer " + self.token
        h.update(headers or {})
        req = urllib.request.Request(self.base + route, data=data, method=method, headers=h)  # noqa: S310
        try:
            with self.opener.open(req, timeout=timeout) as resp:
                raw = resp.read()
                status = resp.status
        except urllib.error.HTTPError as exc:
            raw, status = exc.read(), exc.code
        except (urllib.error.URLError, OSError, ValueError):
            return None, None
        try:
            return status, json.loads(raw.decode("utf-8")) if raw else None
        except ValueError:
            return status, None


def sign_in(web: Web, data: dict) -> dict:
    """The trusted-header sign-in (routers/auths.py lines 676 to 704 at the pin): the first one
    creates the user, and the only user becomes admin with sign-up off (lines 826 to 829)."""
    headers = {data["email_header"]: data["email"], data["name_header"]: data["username"]}
    status, body = web.call(
        "POST", "/api/v1/auths/signin", {"email": "", "password": ""}, headers=headers
    )
    body = body if isinstance(body, dict) else {}
    token = body.get("token")
    if status == 200 and isinstance(token, str) and token:
        web.token = token
    return {
        "status": status,
        "role": body.get("role"),
        "email": body.get("email"),
        "name": body.get("name"),
        "id": body.get("id"),
        "admin": status == 200 and body.get("role") == "admin",
        "address": body.get("email") == data["email"],
        "detail": None if status == 200 else str(body.get("detail"))[:200],
    }


def action_admin(web: Web, data: dict) -> dict:
    return {"signin": sign_in(web, data)}


def action_users(web: Web, data: dict) -> dict:
    """The count of users (D88's probe: a made-up header creates none)."""
    signin = sign_in(web, data)
    if not web.token:
        return {"signin": signin, "users": None}
    status, body = web.call("GET", "/api/v1/users/all")  # routers/users.py line 127 at the pin
    count = None
    if isinstance(body, dict):
        users = body.get("users")
        count = body.get("total", len(users) if isinstance(users, list) else None)
    return {"signin": signin, "users": count, "status": status}


def _numbers(value, prefix: str = "") -> dict:
    """The numeric leaves of a usage object by dotted key; text, lists and flags left out."""
    out: dict = {}
    if isinstance(value, dict):
        for k, v in value.items():
            out.update(_numbers(v, f"{prefix}{k}."))
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        out[prefix[:-1]] = value
    return out


def _utc(stamp) -> str | None:
    """An epoch stamp in seconds (or milliseconds) as a UTC time."""
    if not isinstance(stamp, (int, float)) or isinstance(stamp, bool):
        return None
    seconds = stamp / 1000 if stamp > 1e11 else stamp
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


def action_usage(web: Web, data: dict) -> dict:
    """The stored usage of every answer in the user's chats, read as the page reads a chat
    (routers/chats.py lines 335 and 1464 at the pin): numbers only, never a title or a message's
    text (R16 C2)."""
    signin = sign_in(web, data)
    if not web.token:
        return {"signin": signin, "chats": None}
    status, listing = web.call("GET", "/api/v1/chats/?page=1")
    items = [c for c in listing if isinstance(c, dict)] if isinstance(listing, list) else []
    chats = []
    for n, item in enumerate(sorted(items, key=lambda c: c.get("created_at") or 0), 1):
        code, chat = web.call("GET", "/api/v1/chats/" + urllib.parse.quote(str(item.get("id"))))
        body = (chat or {}).get("chat") if isinstance(chat, dict) else None
        history = (body or {}).get("history") if isinstance(body, dict) else None
        messages = (history or {}).get("messages") if isinstance(history, dict) else None
        found = [m for m in (messages or {}).values() if isinstance(m, dict)]
        found.sort(key=lambda m: m.get("timestamp") or 0)
        answers = []
        for m in found:
            if m.get("role") != "assistant":
                continue
            model = m.get("model")
            answers.append(
                {
                    "time": _utc(m.get("timestamp")),
                    "model": model if isinstance(model, str) else None,
                    "done": m.get("done") if isinstance(m.get("done"), bool) else None,
                    "error": bool(m.get("error")),
                    "usage": _numbers(m.get("usage") or {}),
                }
            )
        chats.append(
            {
                "chat": n,
                "status": code,
                "created": _utc(item.get("created_at")),
                "user_messages": sum(1 for m in found if m.get("role") == "user"),
                "answers": answers,
            }
        )
    return {"signin": signin, "status": status, "chats": chats}


# --- the retrieval templates (the plan's section 8) ---------------------------------------------


def default_template(path: str = CONFIG_PY) -> str | None:
    """DEFAULT_RAG_TEMPLATE of the image's own config.py, read with ast (nothing imported)."""
    try:
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
    except (OSError, SyntaxError):
        return None
    for node in tree.body:
        named = isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "DEFAULT_RAG_TEMPLATE" for t in node.targets
        )
        if named and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            return node.value.value
    return None


def compose_templates(default: str, latex: str, strict: str, sha256: str) -> dict[str, str]:
    """Normal: the LaTeX paragraph, then the default unchanged. Strict: the LaTeX paragraph, the
    strict paragraph, then the default without its guideline list's fifth item (the one that
    permits an answer from the model's own knowledge), found by its position in the text that the
    sha256 fixes."""
    if hashlib.sha256(default.encode("utf-8")).hexdigest() != sha256:
        raise ValueError("Open WebUI's default retrieval template is not the pinned one")
    lines = default.split("\n")
    start = lines.index("### Guidelines:")
    items = [i for i in range(start + 1, len(lines)) if lines[i].startswith("- ")]
    kept = [line for i, line in enumerate(lines) if i != items[4]]
    return {
        "normal": latex + "\n\n" + default,
        "strict": latex + "\n\n" + strict + "\n\n" + "\n".join(kept),
    }


# --- the settings (the plan's section 7; G22: the database wins after the first start) ---------


def _verdicts(have: dict, want: dict) -> dict[str, bool]:
    return {k: have.get(k) == v for k, v in want.items()}


class Settings:
    """Reads every group back, writes a group whose values differ (when ``write``), reads it
    again; verdicts by name, never a value."""

    def __init__(self, web: Web, data: dict, write: bool) -> None:
        self.web, self.data, self.write = web, data, write
        self.verdicts: dict[str, dict[str, bool]] = {}
        self.written: list[str] = []
        self.errors: dict[str, int | None] = {}

    def group(self, name, read, want, update) -> None:
        status, have = read()
        if status != 200 or not isinstance(have, dict):
            self.errors[name] = status
            self.verdicts[name] = {k: False for k in want(None)}
            return
        verdicts = want(have)
        if self.write and not all(verdicts.values()):
            code = update(have)
            self.written.append(name)
            if code != 200:
                self.errors[name] = code
            status, have = read()
            verdicts = want(have if isinstance(have, dict) else {})
        self.verdicts[name] = verdicts

    def get(self, route):
        return lambda: self.web.call("GET", route)

    def post(self, route, body):
        return self.web.call("POST", route, body)[0]

    def run(self, templates: dict[str, str] | None) -> None:
        d = self.data
        key = d["engine_key"]

        def admin(have):
            return _verdicts(have or {}, d["admin"])

        self.group(
            "admin",
            self.get("/api/v1/auths/admin/config"),
            admin,
            lambda have: self.post("/api/v1/auths/admin/config", {**have, **d["admin"]}),
        )

        wanted = dict(d["retrieval"])
        if templates is not None:
            wanted["RAG_TEMPLATE"] = templates[d["templates"]["active"]]

        def retrieval(have):
            have = have or {}
            out = _verdicts(have, wanted)
            out["RAG_EXTERNAL_RERANKER_API_KEY"] = have.get("RAG_EXTERNAL_RERANKER_API_KEY") == key
            web = have.get("web") or {}
            out.update({"web." + k: web.get(k) == v for k, v in d["web"].items()})
            return out

        def retrieval_update(have):
            body = {k: v for k, v in wanted.items() if have.get(k) != v}
            body["RAG_EXTERNAL_RERANKER_API_KEY"] = key
            body["web"] = dict(d["web"])
            return self.post("/api/v1/retrieval/config/update", body)

        self.group("retrieval", self.get("/api/v1/retrieval/config"), retrieval, retrieval_update)

        emb = d["embedding"]

        def embedding(have):
            have = have or {}
            cfg = have.get("openai_config") or {}
            return {
                "RAG_EMBEDDING_ENGINE": have.get("RAG_EMBEDDING_ENGINE")
                == emb["RAG_EMBEDDING_ENGINE"],
                "RAG_EMBEDDING_MODEL": have.get("RAG_EMBEDDING_MODEL")
                == emb["RAG_EMBEDDING_MODEL"],
                "openai_config.url": cfg.get("url") == emb["url"],
                "openai_config.key": cfg.get("key") == key,
            }

        self.group(
            "embedding",
            self.get("/api/v1/retrieval/embedding"),
            embedding,
            lambda have: self.post(
                "/api/v1/retrieval/embedding/update",
                {
                    "RAG_EMBEDDING_ENGINE": emb["RAG_EMBEDDING_ENGINE"],
                    "RAG_EMBEDDING_MODEL": emb["RAG_EMBEDDING_MODEL"],
                    "openai_config": {"url": emb["url"], "key": key},
                },
            ),
        )

        op = d["openai"]

        def openai(have):
            have = have or {}
            cfg = (have.get("OPENAI_API_CONFIGS") or {}).get("0") or {}
            return {
                "ENABLE_OPENAI_API": have.get("ENABLE_OPENAI_API") is True,
                "OPENAI_API_BASE_URLS": have.get("OPENAI_API_BASE_URLS") == [op["url"]],
                "OPENAI_API_KEYS": have.get("OPENAI_API_KEYS") == [key],
                "provider": cfg.get("provider") == op["provider"],
            }

        def openai_update(have):
            cfg = dict((have.get("OPENAI_API_CONFIGS") or {}).get("0") or {})
            cfg.update(enable=True, provider=op["provider"])
            cfg.setdefault("connection_type", "external")
            return self.post(
                "/openai/config/update",
                {
                    "ENABLE_OPENAI_API": True,
                    "OPENAI_API_BASE_URLS": [op["url"]],
                    "OPENAI_API_KEYS": [key],
                    "OPENAI_API_CONFIGS": {"0": cfg},
                },
            )

        self.group("openai", self.get("/openai/config"), openai, openai_update)

        self.group(
            "tasks",
            self.get("/api/v1/tasks/config"),
            lambda have: _verdicts(have or {}, d["tasks"]),
            lambda have: self.post("/api/v1/tasks/config/update", {**have, **d["tasks"]}),
        )

        def features(have):
            feats = (have or {}).get("features") or {}
            return {"features." + k: feats.get(k) == v for k, v in d["features"].items()}

        def features_update(have):
            body = dict(have)
            body["features"] = {**(have.get("features") or {}), **d["features"]}
            return self.post("/api/v1/users/default/permissions", body)

        self.group(
            "permissions",
            self.get("/api/v1/users/default/permissions"),
            features,
            features_update,
        )

        want_models = {"DEFAULT_MODELS": d["default_models"]}
        self.group(
            "default_models",
            self.get("/api/v1/configs/models"),
            lambda have: _verdicts(have or {}, want_models),
            lambda have: self.post("/api/v1/configs/models", {**have, **want_models}),
        )

        for profile in d["profiles"]:
            self.profile(profile)
        if d.get("avatar_png_b64"):
            self.avatar(d["avatar_png_b64"])
        self.readings()

    def profile(self, p: dict) -> None:
        route = "/api/v1/models/model?id=" + urllib.parse.quote(p["id"])

        def read():
            status, have = self.web.call("GET", route)
            if status == 200 and have is None:
                return 200, {}
            return (200, {}) if status in (401, 404) else (status, have)

        def want(have):
            have = have or {}
            meta = have.get("meta") or {}
            out = {
                "exists": have.get("id") == p["id"],
                "name": have.get("name") == p["name"],
                "system": (have.get("params") or {}).get("system") == p["system"],
                "function_calling": (have.get("params") or {}).get("function_calling")
                == p["function_calling"],
            }
            if p.get("vision") is not None:
                out["vision"] = (meta.get("capabilities") or {}).get("vision") == p["vision"]
            return out

        def update(have):
            meta = dict(have.get("meta") or {})
            if p.get("vision") is not None:
                meta["capabilities"] = {**(meta.get("capabilities") or {}), "vision": p["vision"]}
            params = {
                **(have.get("params") or {}),
                "system": p["system"],
                "function_calling": p["function_calling"],
            }
            form = {
                "id": p["id"],
                "base_model_id": have.get("base_model_id"),
                "name": p["name"],
                "meta": meta,
                "params": params,
                "is_active": True,
            }
            if have.get("id") == p["id"]:
                return self.post("/api/v1/models/model/update", form)
            return self.post("/api/v1/models/create", form)

        self.group("profile " + p["id"], read, want, update)

    def avatar(self, png_b64: str) -> None:
        user_id = self.data.get("user_id")
        route = f"/api/v1/users/{user_id}/profile/image"
        png = base64.b64decode(png_b64)

        def read():
            status, body = self.web.raw(route)
            return (200, {"same": body == png}) if status == 200 else (status, None)

        def update(have):
            return self.post(
                "/api/v1/auths/update/profile",
                {
                    "name": self.data["username"],
                    "profile_image_url": "data:image/png;base64," + png_b64,
                },
            )

        self.group("avatar", read, lambda have: {"image": bool((have or {}).get("same"))}, update)

    def readings(self) -> None:
        """Read only: what the environment set and no route writes (R8 a)."""
        status, cfg = self.web.call("GET", "/api/config")
        feats = (cfg or {}).get("features") or {} if isinstance(cfg, dict) else {}
        out = {
            "enable_signup off": feats.get("enable_signup") is False,
            "version check off": feats.get("enable_version_update_check") is False,
            "trusted header": feats.get("auth_trusted_header") is True,
        }
        status, upd = self.web.call("GET", "/api/version/updates")
        upd = upd if isinstance(upd, dict) else {}
        out["version route: latest equals current"] = (
            status == 200
            and upd.get("latest") is not None
            and upd.get("latest") == upd.get("current")
        )
        status, oll = self.web.call("GET", "/ollama/config")
        out["ollama off"] = isinstance(oll, dict) and oll.get("ENABLE_OLLAMA_API") is False
        self.verdicts["readings"] = out


def action_settings(web: Web, data: dict, write: bool = True) -> dict:
    signin = sign_in(web, data)
    result: dict = {"signin": signin}
    if not web.token:
        return result
    data = dict(data, user_id=signin.get("id"))
    templates = None
    default = default_template(data.get("config_py", CONFIG_PY))
    t = data["templates"]
    try:
        if default is None:
            raise ValueError("Open WebUI's default retrieval template was not found")
        templates = compose_templates(default, t["latex"], t["strict"], t["default_sha256"])
        result["template"] = "the pinned default"
    except ValueError as exc:
        result["template"] = str(exc)
    settings = Settings(web, data, write)
    settings.run(templates)
    result["settings"] = settings.verdicts
    result["written"] = settings.written
    result["errors"] = settings.errors
    result["ok"] = templates is not None and all(
        all(group.values()) for group in settings.verdicts.values()
    )
    return result


def action_read(web: Web, data: dict) -> dict:
    return action_settings(web, data, write=False)


ACTIONS = {
    "admin": action_admin,
    "users": action_users,
    "usage": action_usage,
    "settings": action_settings,
    "read": action_read,
}


def main(data: dict, opener=None, out=None) -> int:
    out = out or sys.stdout
    web = Web(data["webui"], opener)
    result = ACTIONS[data["action"]](web, data)
    out.write(json.dumps(result, sort_keys=True) + "\n")
    signin = result.get("signin") or {}
    if not (signin.get("admin") and signin.get("address")):
        return 1
    return 0 if result.get("ok", True) else 1
