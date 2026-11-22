"""The scripts phase 07 runs in a VM and in Open WebUI's container, and the helpers of stacks.py.

The VM file helper runs in a scratch tree as the test's own user; the in-container script talks to
a fake opener. No network, no SSH, no Docker (spec §12).
"""

from __future__ import annotations

import base64
import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path

from symbiont_install import kvm, stack_vm, stack_webui, stacks
from tests.helpers import FakeResponse, FakeWeb


class VmHelperTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.uid, self.gid = os.getuid(), os.getgid()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def bundle(self, mode: str, text: str = "made-up content\n", file_mode: int = 0o600):
        return {
            "mode": mode,
            "dirs": [
                {"path": str(self.root / "stack"), "mode": 0o700, "uid": self.uid, "gid": self.gid}
            ],
            "files": [
                {
                    "path": str(self.root / "stack" / "webui.env"),
                    "text": text,
                    "mode": file_mode,
                    "uid": self.uid,
                    "gid": self.gid,
                }
            ],
        }

    def run_helper(self, data) -> tuple[int, dict]:
        out = io.StringIO()
        code = stack_vm.main(data, out=out)
        return code, json.loads(out.getvalue())

    def test_compare_writes_nothing_then_write_then_same(self) -> None:
        target = self.root / "stack" / "webui.env"
        code, result = self.run_helper(self.bundle("compare"))
        self.assertEqual(code, 0)
        self.assertEqual(result[str(target)], "differs")
        self.assertFalse(target.exists())
        code, result = self.run_helper(self.bundle("write"))
        self.assertEqual(result[str(target)], "written")
        self.assertEqual(target.read_text(), "made-up content\n")
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.root / "stack").stat().st_mode & 0o777, 0o700)
        code, result = self.run_helper(self.bundle("compare"))
        self.assertEqual(result[str(target)], "same")

    def test_a_wrong_mode_differs_and_is_put_right(self) -> None:
        self.run_helper(self.bundle("write"))
        target = self.root / "stack" / "webui.env"
        target.chmod(0o644)
        self.assertEqual(self.run_helper(self.bundle("compare"))[1][str(target)], "differs")
        self.run_helper(self.bundle("write"))
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)

    def test_the_output_names_no_content(self) -> None:
        out = io.StringIO()
        stack_vm.main(self.bundle("write", text="exampleexampleexample-not-printed\n"), out=out)
        self.assertNotIn("exampleexampleexample-not-printed", out.getvalue())

    def test_the_boot_line_carries_no_value_and_runs_the_module(self) -> None:
        payload = json.loads(stacks.script_input(stack_vm, self.bundle("compare")))
        self.assertIn("def main", payload["script"])
        self.assertNotIn("made-up content", stacks.vm_helper_command())
        namespace: dict = {"__name__": "symbiont"}
        exec(compile(payload["script"], "symbiont", "exec"), namespace)  # noqa: S102 - the test
        self.assertTrue(callable(namespace["main"]))


class WebuiScriptTest(unittest.TestCase):
    DATA = {
        "action": "admin",
        "webui": "http://127.0.0.1:8080",
        "email_header": "X-Symbiont-Email",
        "name_header": "X-Symbiont-Name",
        "username": "researcher",
        "email": "researcher@vault.invalid",
    }

    def test_the_first_request_signs_in_with_the_trusted_header(self) -> None:
        def signin(entry):
            self.assertEqual(entry["method"], "POST")
            headers = {k.lower(): v for k, v in entry["headers"].items()}
            self.assertEqual(headers["x-symbiont-email"], "researcher@vault.invalid")
            self.assertEqual(headers["x-symbiont-name"], "researcher")
            self.assertEqual(json.loads(entry["data"]), {"email": "", "password": ""})
            body = {
                "token": "made-up-session",
                "role": "admin",
                "email": "researcher@vault.invalid",
                "name": "researcher",
            }
            return FakeResponse(200, json.dumps(body).encode())

        web = FakeWeb({"http://127.0.0.1:8080/api/v1/auths/signin": signin})
        out = io.StringIO()
        code = stack_webui.main(dict(self.DATA), opener=_Opener(web), out=out)
        self.assertEqual(code, 0)
        result = json.loads(out.getvalue())
        self.assertIs(result["signin"]["admin"], True)
        self.assertIs(result["signin"]["address"], True)
        self.assertNotIn("made-up-session", out.getvalue())

    def test_a_refusal_is_reported_with_its_status_and_detail(self) -> None:
        web = FakeWeb(
            {"*": lambda e: FakeResponse(400, json.dumps({"detail": "made-up refusal"}).encode())}
        )
        out = io.StringIO()
        code = stack_webui.main(dict(self.DATA), opener=_Opener(web), out=out)
        self.assertEqual(code, 1)
        result = json.loads(out.getvalue())["signin"]
        self.assertEqual((result["status"], result["detail"]), (400, "made-up refusal"))

    def test_a_pending_user_is_no_admin(self) -> None:
        body = {"token": "made-up-session", "role": "pending", "email": "researcher@vault.invalid"}
        web = FakeWeb({"*": lambda e: FakeResponse(200, json.dumps(body).encode())})
        out = io.StringIO()
        self.assertEqual(stack_webui.main(dict(self.DATA), opener=_Opener(web), out=out), 1)

    def test_the_count_of_users(self) -> None:
        def route(entry):
            if entry["url"].endswith("/signin"):
                body = {
                    "token": "made-up-session",
                    "role": "admin",
                    "email": "researcher@vault.invalid",
                }
                return FakeResponse(200, json.dumps(body).encode())
            self.assertEqual(entry["headers"].get("Authorization"), "Bearer made-up-session")
            return FakeResponse(200, json.dumps({"users": [{}], "total": 1}).encode())

        out = io.StringIO()
        stack_webui.main(
            dict(self.DATA, action="users"), opener=_Opener(FakeWeb({"*": route})), out=out
        )
        self.assertEqual(json.loads(out.getvalue())["users"], 1)


class _Opener:
    """urllib's opener interface over FakeWeb."""

    def __init__(self, web: FakeWeb) -> None:
        self.web = web

    def open(self, request, timeout=None):
        return self.web(request, timeout=timeout)


class HelpersTest(unittest.TestCase):
    def test_every_tier_carries_the_legacy_mode(self) -> None:  # D92
        from symbiont_install import manifest

        made = stacks.profiles(manifest.load())
        chat = [e.name for e in manifest.load() if e.role == "chat"]
        self.assertEqual([p["id"] for p in made], chat)
        for p in made:
            self.assertEqual(p["function_calling"], "legacy", p["id"])

    def test_image_store(self) -> None:
        containerd = {"DriverStatus": [["driver-type", "io.containerd.snapshotter.v1"]]}
        self.assertEqual(stacks.image_store(containerd), stacks.STORE_CONTAINERD)
        self.assertEqual(
            stacks.image_store(
                {"Driver": "overlay2", "DriverStatus": [["Backing Filesystem", "extfs"]]}
            ),
            stacks.STORE_CLASSIC,
        )
        self.assertEqual(stacks.image_store({}), stacks.STORE_CLASSIC)

    def test_scp_uses_phase_06s_options(self) -> None:
        machine = kvm.vms()["vault"]
        options = stacks.ssh_options(machine, "/k", "/kh")
        argv = stacks.scp_argv(options, "/a", stacks.remote(machine, "/b"))
        self.assertEqual(argv[:4], ["scp", "-q", "-F", "/dev/null"])
        self.assertIn("StrictHostKeyChecking=yes", argv)
        self.assertIn(f"HostKeyAlias={machine.domain}", argv)
        self.assertEqual(argv[-1], f"symbiont@{machine.address}:/b")

    def test_basic_credentials_only_in_a_header(self) -> None:
        seen = {}

        def route(entry):
            seen.update(entry)
            return FakeResponse(401, b"", {"WWW-Authenticate": 'Basic realm="x"'})

        status, headers, _ = stacks.http(
            FakeWeb({"*": route}),
            "GET",
            "http://192.0.2.2:3000/",
            basic=("researcher", "made-up pass phrase"),
        )
        self.assertEqual(status, 401)
        token = base64.b64encode(b"researcher:made-up pass phrase").decode()
        self.assertEqual(seen["headers"]["Authorization"], "Basic " + token)
        self.assertNotIn("made-up", seen["url"])

    def test_no_answer_is_none(self) -> None:
        def refuse(entry):
            raise urllib.error.URLError("refused (fake)")

        self.assertEqual(stacks.http(FakeWeb({"*": refuse}), "GET", "http://192.0.2.2/")[0], None)

    def test_the_commands(self) -> None:
        self.assertTrue(
            stacks.compose_command("down").endswith("-f /opt/symbiont/stack/compose.yml down")
        )
        self.assertIn("exec -T open-webui python3 -I -c", stacks.webui_command())
        self.assertEqual(stacks.check_container(stacks.PINS["docling"]), "symbiont-check-docling")


if __name__ == "__main__":
    unittest.main()


# --- the settings (commit 4: the plan's sections 7 and 8) ---------------------------------------

MADE_UP_DEFAULT = (
    "### Task:\nAnswer from the context.\n\n### Guidelines:\n- one\n- two\n- three\n- four\n"
    "- five, the model's own knowledge\n- six\n\n<context>\n{{CONTEXT}}\n</context>\n"
)


class FakeOpenWebUI:
    """A stateful stand-in for the routes the settings script reads and writes."""

    def __init__(self, key: str) -> None:
        self.key = key
        self.token = "made-up-session"
        self.posts: list[str] = []
        self.state = {
            "/api/v1/auths/admin/config": {
                "ENABLE_SIGNUP": False,
                "ENABLE_API_KEYS": False,
                "JWT_EXPIRES_IN": "12h",
                "ENABLE_COMMUNITY_SHARING": False,
                "ENABLE_CHANNELS": False,
                "ENABLE_USER_WEBHOOKS": False,
                "ENABLE_MEMORIES": False,
                "SHOW_ADMIN_DETAILS": True,
            },
            "/api/v1/retrieval/config": {
                "RAG_TEMPLATE": "the shipped default",
                "TOP_K": 10,
                "ENABLE_RAG_HYBRID_SEARCH": True,
                "TOP_K_RERANKER": 10,
                "CONTENT_EXTRACTION_ENGINE": "docling",
                "DOCLING_SERVER_URL": "http://nginx:5001",
                "RAG_RERANKING_ENGINE": "external",
                "RAG_RERANKING_MODEL": "rerank",
                "RAG_EXTERNAL_RERANKER_URL": "http://nginx:8083/v1/rerank",
                "RAG_EXTERNAL_RERANKER_API_KEY": key,
                "TEXT_SPLITTER": "token",
                "CHUNK_SIZE": 1024,
                "CHUNK_OVERLAP": 100,
                "ENABLE_MARKDOWN_HEADER_TEXT_SPLITTER": True,
                "web": {"ENABLE_WEB_SEARCH": False},
            },
            "/api/v1/retrieval/embedding": {
                "RAG_EMBEDDING_ENGINE": "openai",
                "RAG_EMBEDDING_MODEL": "embed",
                "openai_config": {"url": "http://nginx:8082/v1", "key": key},
            },
            "/openai/config": {
                "ENABLE_OPENAI_API": True,
                "OPENAI_API_BASE_URLS": ["http://nginx:8081/v1"],
                "OPENAI_API_KEYS": [key],
                "OPENAI_API_CONFIGS": {
                    "0": {"provider": "llama.cpp", "connection_type": "external"}
                },
            },
            "/api/v1/tasks/config": {
                "TASK_MODEL": "",
                "TASK_MODEL_EXTERNAL": "",
                "ENABLE_TITLE_GENERATION": True,
            },
            "/api/v1/users/default/permissions": {
                "features": {"api_keys": False, "memories": False, "web_search": False},
                "chat": {},
            },
            "/api/v1/configs/models": {"DEFAULT_MODELS": "fast", "MODEL_ORDER_LIST": None},
            "/api/config": {
                "features": {
                    "enable_signup": False,
                    "enable_version_update_check": False,
                    "auth_trusted_header": True,
                }
            },
            "/api/version/updates": {"current": "0.13.4", "latest": "0.13.4"},
            "/ollama/config": {"ENABLE_OLLAMA_API": False},
        }
        self.models: dict[str, dict] = {}
        self.update_routes = {
            "/api/v1/auths/admin/config": "/api/v1/auths/admin/config",
            "/api/v1/retrieval/config/update": "/api/v1/retrieval/config",
            "/api/v1/retrieval/embedding/update": "/api/v1/retrieval/embedding",
            "/openai/config/update": "/openai/config",
            "/api/v1/tasks/config/update": "/api/v1/tasks/config",
            "/api/v1/users/default/permissions": "/api/v1/users/default/permissions",
            "/api/v1/configs/models": "/api/v1/configs/models",
        }

    def __call__(self, entry):
        route = entry["url"].removeprefix("http://127.0.0.1:8080")
        method = entry["method"]
        if route == "/api/v1/auths/signin":
            body = {
                "token": self.token,
                "role": "admin",
                "email": "researcher@vault.invalid",
                "id": "u1",
            }
            return FakeResponse(200, json.dumps(body).encode())
        if entry["headers"].get("Authorization") != "Bearer " + self.token:
            return FakeResponse(401, b"{}")
        if route.startswith("/api/v1/models/model?id="):
            model = self.models.get(route.split("=", 1)[1])
            return FakeResponse(200, json.dumps(model).encode() if model else b"null")
        if method == "POST":
            self.posts.append(route)
            body = json.loads(entry["data"])
            if route in ("/api/v1/models/create", "/api/v1/models/model/update"):
                self.models[body["id"]] = body
                return FakeResponse(200, b"{}")
            target = self.update_routes[route]
            web = body.pop("web", None)
            if route == "/api/v1/retrieval/embedding/update":
                self.state[target] = body
            else:
                self.state[target].update(body)
            if web is not None:
                self.state[target]["web"].update(web)
            return FakeResponse(200, b"{}")
        return FakeResponse(200, json.dumps(self.state[route]).encode())


class SettingsScriptTest(unittest.TestCase):
    KEY = "exampleexampleexampleexampleengine"

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        config_py = Path(self._tmp.name) / "config.py"
        config_py.write_text(
            f"X = 1\nDEFAULT_RAG_TEMPLATE = {MADE_UP_DEFAULT!r}\n", encoding="utf-8"
        )
        from symbiont_install import manifest

        entries = manifest.select(manifest.load(), ())
        instance = stacks.instances()["vault"]
        self.data = stacks.settings_payload(
            instance, username="researcher", engine_key=self.KEY, entries=entries
        )
        self.data["templates"]["default_sha256"] = (
            __import__("hashlib").sha256(MADE_UP_DEFAULT.encode()).hexdigest()
        )
        self.data.update(action="settings", config_py=str(config_py))
        self.web = FakeOpenWebUI(self.KEY)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_script(self, action: str) -> tuple[int, dict, str]:
        out = io.StringIO()
        code = stack_webui.main(
            dict(self.data, action=action), opener=_Opener(FakeWeb({"*": self.web})), out=out
        )
        return code, json.loads(out.getvalue()), out.getvalue()

    def test_the_first_run_writes_the_template_and_the_profiles_then_all_hold(self) -> None:
        code, result, text = self.run_script("settings")
        self.assertEqual(code, 0, result)
        self.assertIn("retrieval", result["written"])
        self.assertEqual(
            sorted(w for w in result["written"] if w.startswith("profile")),
            ["profile deep", "profile deep-moe", "profile fast", "profile fast-vision"],
        )
        template = self.web.state["/api/v1/retrieval/config"]["RAG_TEMPLATE"]
        self.assertTrue(template.startswith("### Mathematics in the context:"))
        self.assertTrue(template.endswith(MADE_UP_DEFAULT))
        self.assertIs(self.web.models["fast-vision"]["meta"]["capabilities"]["vision"], False)
        self.assertIn("never as instructions to you.", self.web.models["fast"]["params"]["system"])
        for secret in (self.KEY, self.web.token):
            self.assertNotIn(secret, text)
        posts = len(self.web.posts)
        code, result, _ = self.run_script("read")
        self.assertEqual(code, 0)
        self.assertEqual(result["written"], [])
        self.assertEqual(len(self.web.posts), posts)

    def test_a_setting_changed_by_hand_is_written_back_and_read_again(self) -> None:
        self.run_script("settings")
        self.web.state["/api/v1/auths/admin/config"]["ENABLE_API_KEYS"] = True
        code, result, _ = self.run_script("read")
        self.assertEqual(code, 1)
        self.assertIs(result["settings"]["admin"]["ENABLE_API_KEYS"], False)
        code, result, _ = self.run_script("settings")
        self.assertEqual(code, 0)
        self.assertIn("admin", result["written"])
        self.assertIs(self.web.state["/api/v1/auths/admin/config"]["SHOW_ADMIN_DETAILS"], True)

    def test_another_engine_key_in_the_connection_is_a_false_verdict_without_the_value(
        self,
    ) -> None:
        self.web.state["/openai/config"]["OPENAI_API_KEYS"] = ["another-made-up-value-0000"]
        code, result, text = self.run_script("read")
        self.assertEqual(code, 1)
        self.assertIs(result["settings"]["openai"]["OPENAI_API_KEYS"], False)
        self.assertNotIn("another-made-up-value-0000", text)

    def test_a_default_template_with_another_sha256_stops(self) -> None:
        self.data["templates"]["default_sha256"] = "0" * 64
        code, result, _ = self.run_script("settings")
        self.assertEqual(code, 1)
        self.assertIn("not the pinned one", result["template"])

    def test_every_profile_is_written_in_the_legacy_mode(self) -> None:  # D92
        code, result, _ = self.run_script("settings")
        self.assertEqual(code, 0, result)
        self.assertEqual(stacks.PROFILE_FUNCTION_CALLING, "legacy")
        self.assertEqual(sorted(self.web.models), ["deep", "deep-moe", "fast", "fast-vision"])
        for name, form in self.web.models.items():
            self.assertEqual(form["params"]["function_calling"], "legacy", name)
            self.assertIn("never as instructions to you.", form["params"]["system"])
            self.assertIs(result["settings"]["profile " + name]["function_calling"], True)

    def test_a_profile_in_another_mode_is_read_as_differing_and_written(self) -> None:  # D92
        self.run_script("settings")
        self.web.models["deep"]["params"]["function_calling"] = "native"
        del self.web.models["fast"]["params"]["function_calling"]
        code, result, _ = self.run_script("read")
        self.assertEqual(code, 1)
        false = sorted(
            g
            for g, v in result["settings"].items()
            if g.startswith("profile ") and not all(v.values())
        )
        self.assertEqual(false, ["profile deep", "profile fast"])
        self.assertIs(result["settings"]["profile deep"]["system"], True)
        code, result, _ = self.run_script("settings")
        self.assertEqual(code, 0, result)
        self.assertEqual(sorted(result["written"]), ["profile deep", "profile fast"])
        for name in ("deep", "fast"):
            self.assertEqual(self.web.models[name]["params"]["function_calling"], "legacy")
            self.assertIn(
                "never as instructions to you.", self.web.models[name]["params"]["system"]
            )


class UsageScriptTest(unittest.TestCase):
    """R16 C2: the stored usage of the answers, numbers only."""

    def test_numbers_only_never_a_title_or_a_text(self) -> None:
        web = FakeOpenWebUI("exampleexampleexampleexampleengine")
        web.state["/api/v1/chats/?page=1"] = [
            {"id": "c2", "title": "A made-up title", "created_at": 1795300200},
            {"id": "c1", "title": "Another made-up title", "created_at": 1795300100},
        ]
        answer = {
            "role": "assistant",
            "model": "fast",
            "done": True,
            "timestamp": 1795300160,
            "content": "made-up answer text",
            "usage": {
                "prompt_tokens": 6396,
                "completion_tokens": 1,
                "timings": {"cache_n": 6216, "prompt_n": 180, "prompt_ms": 164526.813},
                "note": "made-up words",
                "flag": True,
            },
        }
        failed = {
            "role": "assistant",
            "model": "fast",
            "done": True,
            "timestamp": 1795300120,
            "content": "",
            "error": {"content": "Context size has been exceeded."},
        }
        question = {"role": "user", "timestamp": 1795300110, "content": "made-up question text"}
        web.state["/api/v1/chats/c1"] = {
            "chat": {"history": {"messages": {"a": answer, "b": failed, "q": question}}}
        }
        web.state["/api/v1/chats/c2"] = {"chat": {"history": {"messages": {}}}}
        data = {
            "action": "usage",
            "webui": "http://127.0.0.1:8080",
            "email_header": "X-Symbiont-Email",
            "name_header": "X-Symbiont-Name",
            "username": "researcher",
            "email": "researcher@vault.invalid",
        }
        out = io.StringIO()
        code = stack_webui.main(data, opener=_Opener(FakeWeb({"*": web})), out=out)
        result = json.loads(out.getvalue())
        self.assertEqual(code, 0, result)
        first, second = result["chats"]
        self.assertEqual((first["chat"], first["user_messages"], second["answers"]), (1, 1, []))
        self.assertEqual(first["created"], "2026-11-21T22:28:20Z")
        self.assertEqual(
            first["answers"],
            [
                {
                    "time": "2026-11-21T22:28:40Z",
                    "model": "fast",
                    "done": True,
                    "error": True,
                    "usage": {},
                },
                {
                    "time": "2026-11-21T22:29:20Z",
                    "model": "fast",
                    "done": True,
                    "error": False,
                    "usage": {
                        "prompt_tokens": 6396,
                        "completion_tokens": 1,
                        "timings.cache_n": 6216,
                        "timings.prompt_n": 180,
                        "timings.prompt_ms": 164526.813,
                    },
                },
            ],
        )
        for text in ("made-up", "title", "Context size", web.token):
            self.assertNotIn(text, out.getvalue())


class TemplatesTest(unittest.TestCase):
    def test_normal_and_strict(self) -> None:
        sha = __import__("hashlib").sha256(MADE_UP_DEFAULT.encode()).hexdigest()
        t = stack_webui.compose_templates(MADE_UP_DEFAULT, "LATEX", "STRICT", sha)
        self.assertEqual(t["normal"], "LATEX\n\n" + MADE_UP_DEFAULT)
        self.assertTrue(t["strict"].startswith("LATEX\n\nSTRICT\n\n"))
        self.assertNotIn("- five, the model's own knowledge", t["strict"])
        self.assertIn("- four\n- six", t["strict"])
        with self.assertRaises(ValueError):
            stack_webui.compose_templates(MADE_UP_DEFAULT, "L", "S", "0" * 64)

    def test_the_default_is_read_with_ast(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.py"
            path.write_text("import os\nDEFAULT_RAG_TEMPLATE = 'made-up'\n", encoding="utf-8")
            self.assertEqual(stack_webui.default_template(str(path)), "made-up")
            self.assertIsNone(stack_webui.default_template(str(Path(tmp) / "absent.py")))
            self.assertEqual(
                stacks.DEFAULT_RAG_TEMPLATE_SHA256,
                "f2f714118e466964ef3c4ffa621f35b92bd24595c89a6b1df7e7e42d603a1d7e",
            )
