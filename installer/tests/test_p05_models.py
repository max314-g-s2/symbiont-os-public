# ruff: noqa: E501
# Test data reproduces lines of /proc whole.
"""Phase 05, the models, against a fake box and a web inside the test process (no network,
no subprocess, no llama-server; an injected clock, D62).

The manifest is replaced by seven small entries with the real names, uses and places, so that
the downloads are a few kilobytes; the engine on loopback is a fake that checks the key.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from symbiont_install import defaults, download, engine, manifest
from symbiont_install.config import parse_config
from symbiont_install.manifest import Entry
from symbiont_install.phases.base import run_phase
from symbiont_install.phases.p05_models import ModelsPhase, chat_order
from tests.helpers import (
    TEST_UNLOCK_PUBKEY,
    CallRecorder,
    DiskUsage,
    FakeClock,
    FakeResponse,
    FakeWeb,
    events,
    fixture,
    phase_context,
)

KEY = "example-not-a-secret-key-0000000000000000000"
NAMES = [
    ("fast", "fast", {"vulkan": "gpu"}),
    ("fast-vision", "fast-vision", {"vulkan": "cpu"}),
    ("deep", "deep", {"vulkan": "gpu"}),
    ("deep-moe", "deep-moe", {"vulkan": "cpu"}),
    ("embed", "embedding", {"vulkan": "cpu"}),
    ("rerank", "reranker", {"vulkan": "cpu"}),
    ("qwen3-32b", "optional", {"vulkan": "cpu"}),
]
BODIES = {name: (name.encode() * 700)[: 3000 + 100 * i] for i, (name, _, _) in enumerate(NAMES)}
ENTRIES = tuple(
    Entry(
        name=name,
        file=f"{name}.gguf",
        url=f"https://example.invalid/{name}.gguf",
        sha256=hashlib.sha256(BODIES[name]).hexdigest(),
        size=len(BODIES[name]),
        min_ram=None,
        min_vram=None,
        use=use,
        licence="apache-2.0",
        device=device,
    )
    for name, use, device in NAMES
)
BY_NAME = {e.name: e for e in ENTRIES}
DEFAULT = ["fast", "fast-vision", "deep", "deep-moe", "embed", "rerank"]


def config(**changes):
    data = {
        "server_name": "Research Box",
        "admin_username": "researcher",
        "admin_password": "correct horse battery staple",
        "timezone": "UTC",
        "lan_subnet": "198.51.100.0/24",
        "features": {"unlock_pubkey": TEST_UNLOCK_PUBKEY},
    }
    data.update(changes)
    return parse_config(data)


class FakeBox(CallRecorder):
    """systemctl, ip; the units' processes live in the fake /proc of the test."""

    PIDS = {
        "symbiont-llm.service": 100,
        "symbiont-llm-embed.service": 200,
        "symbiont-llm-rerank.service": 300,
        "symbiont-llm-proxy-chat.service": 110,
        "symbiont-llm-proxy-embed.service": 210,
        "symbiont-llm-proxy-rerank.service": 310,
    }

    def __init__(self) -> None:
        super().__init__()
        self.enabled: set[str] = set()
        self.active: set[str] = {"symbiont-llm.service", "symbiont-llm-proxy-chat.socket"}

    def handle(self, argv, kwargs):
        if argv == ("ip", "-j", "addr"):
            return json.dumps([{"ifname": "lo", "addr_info": [{"local": "127.0.0.1"}]}])
        if argv[0] != "systemctl":
            raise AssertionError(argv)
        verb = argv[1]
        if verb == "restart":
            self.active.add(argv[2])
            return ""
        if verb == "enable":
            for unit in argv[3:]:
                self.enabled.add(unit)
                self.active.add(unit)
            return ""
        if verb == "disable":
            for unit in argv[3:]:
                self.enabled.discard(unit)
                self.active.discard(unit)
            return ""
        if verb == "is-enabled":
            on = argv[2] in self.enabled
            return self.result(argv, 0 if on else 1, "enabled\n" if on else "disabled\n")
        if verb == "is-active":
            on = argv[2] in self.active
            return self.result(argv, 0 if on else 3, "active\n" if on else "inactive\n")
        if verb == "show":
            prop, unit = argv[3], argv[5]
            pid = (
                self.PIDS.get(unit, 0)
                if unit in self.active or unit.endswith("proxy-chat.service")
                else 0
            )
            if prop == "MainPID":
                return str(pid)
            return f"/system.slice/{unit}" if pid else ""
        raise AssertionError(argv)


class FakeEngine:
    """The router, the embedding server and the reranker on their proxied ports."""

    def __init__(self) -> None:
        self.replies = {name: "Paris" for name, _, _ in NAMES}
        self.asked: list[str] = []
        self.timeouts: dict[str, list] = {}

    def authorised(self, entry) -> bool:
        return entry["headers"].get("Authorization") == f"Bearer {KEY}"

    def routes(self) -> dict:
        def models(entry):
            if not self.authorised(entry):
                return FakeResponse(401, b'{"error": "Invalid API Key"}')
            return FakeResponse(
                200, json.dumps({"data": [{"id": "fast", "status": {"value": "loaded"}}]}).encode()
            )

        def chat(entry):
            self.timeouts.setdefault("chat", []).append(entry["timeout"])
            if not self.authorised(entry):
                return FakeResponse(401, b"{}")
            name = json.loads(entry["data"])["model"]
            self.asked.append(name)
            body = {"choices": [{"message": {"content": self.replies[name]}}]}
            return FakeResponse(200, json.dumps(body).encode())

        def embeddings(entry):
            self.timeouts.setdefault("embed", []).append(entry["timeout"])
            return FakeResponse(
                200, json.dumps({"data": [{"embedding": [0.1, -0.2, 0.3]}]}).encode()
            )

        def rerank(entry):
            self.timeouts.setdefault("rerank", []).append(entry["timeout"])
            results = [
                {"index": 0, "relevance_score": 0.99},
                {"index": 1, "relevance_score": 0.01},
                {"index": 2, "relevance_score": 0.001},
            ]
            return FakeResponse(200, json.dumps({"results": results}).encode())

        out = {
            "http://127.0.0.1:8081/v1/models": models,
            "http://127.0.0.1:8082/v1/models": models,
            "http://127.0.0.1:8083/v1/models": models,
            "http://127.0.0.1:8081/models": models,
            "http://127.0.0.1:8081/v1/chat/completions": chat,
            "http://127.0.0.1:8082/v1/embeddings": embeddings,
            "http://127.0.0.1:8083/v1/rerank": rerank,
        }
        for entry in ENTRIES:
            out[entry.url] = lambda e, body=BODIES[entry.name]: FakeResponse(200, body)
        return out


class PhaseCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.box = FakeBox()
        self.engine = FakeEngine()
        self.web = FakeWeb(self.engine.routes())
        self.clock = FakeClock()
        self.free = 100 * 1000**3
        self.patch = mock.patch.object(manifest, "load", lambda path=None: ENTRIES)
        self.patch.start()
        self.box_tree()

    def tearDown(self) -> None:
        self.patch.stop()
        self._tmp.cleanup()

    def path(self, absolute: str) -> Path:
        return self.root / absolute.lstrip("/")

    def box_tree(self) -> None:
        (self.root / "proc").mkdir()
        (self.root / "proc" / "cpuinfo").write_text(fixture("cpuinfo_k9.txt"))
        key = self.path(engine.key_path())
        key.parent.mkdir(parents=True)
        key.write_text(engine.render_key(KEY))
        key.chmod(0o600)
        state = self.root / "var" / "lib" / "symbiont"
        state.mkdir(parents=True)
        (state / defaults.ENGINE_FILE).write_text(json.dumps({"backend": "vulkan"}))
        proc = self.root / "proc"
        for pid, ns in (
            ("self", 1),
            (100, 2),
            (110, 2),
            (101, 2),
            (200, 3),
            (210, 3),
            (300, 4),
            (310, 4),
        ):
            (proc / str(pid) / "ns").mkdir(parents=True)
            os.symlink(f"net:[{ns}]", proc / str(pid) / "ns" / "net")
        for unit, pids, ports in (
            ("symbiont-llm.service", (100, 101), (8081, 40001)),
            ("symbiont-llm-embed.service", (200,), (8082,)),
            ("symbiont-llm-rerank.service", (300,), (8083,)),
        ):
            group = self.root / "sys" / "fs" / "cgroup" / "system.slice" / unit
            group.mkdir(parents=True)
            (group / "cgroup.procs").write_text("\n".join(map(str, pids)) + "\n")
            for pid, port in zip(pids, ports, strict=True):
                (proc / str(pid) / "fd").mkdir()
                os.symlink(f"socket:[{pid}]", proc / str(pid) / "fd" / "4")
                (proc / str(pid) / "net").mkdir()
                (proc / str(pid) / "net" / "tcp").write_text(
                    "  sl  local_address rem_address   st\n"
                    f"   0: 0100007F:{port:04X} 00000000:0000 0A 00000000:00000000 00:00000000 00000000 999 0 {pid} 1\n"
                )
        (proc / "101" / "cmdline").write_bytes(b"llama-server\0--alias\0fast\0")
        (proc / "101" / "status").write_text("VmRSS:\t 1000 kB\nVmHWM:\t 2000 kB\n")

    def context(self, cfg=None, dry_run=False):
        ctx, out = phase_context(
            self.root,
            self.box,
            config=cfg or config(),
            dry_run=dry_run,
            clock=self.clock,
            urlopen=self.web,
            connect=lambda host, port, timeout: port in (8081, 8082, 8083),
        )
        ctx.host.disk_usage = lambda path: DiskUsage(10**15, 0, self.free)
        return ctx, out

    def run_once(self, cfg=None):
        ctx, out = self.context(cfg)
        ok = run_phase(ModelsPhase(ctx), ctx)
        return ok, events(out), ctx

    def model(self, name: str) -> Path:
        return self.path(f"{defaults.MODELS_DIR}/{name}.gguf")

    def downloads(self) -> list[str]:
        return [r["url"] for r in self.web.requests if r["url"].startswith("https://")]


class ModelsPhaseTest(PhaseCase):
    def test_a_fresh_run_fetches_the_default_lineup_and_answers(self) -> None:
        ctx, _ = self.context()
        self.assertFalse(ModelsPhase(ctx).check())
        ok, evs, ctx = self.run_once()
        self.assertTrue(ok, evs[-1])
        data = evs[-1]["data"]
        self.assertEqual(data["selected"], DEFAULT)
        self.assertEqual(data["fetched_bytes"], sum(BY_NAME[n].size for n in DEFAULT))
        self.assertEqual(sorted(self.downloads()), sorted(BY_NAME[n].url for n in DEFAULT))
        self.assertFalse(self.model("qwen3-32b").exists())
        for name in DEFAULT:
            self.assertEqual(self.model(name).read_bytes(), BODIES[name])
            self.assertEqual(oct(self.model(name).stat().st_mode & 0o777), "0o644")
        # the chat entries in turn, ending with fast (G4)
        self.assertEqual(self.engine.asked, ["fast-vision", "deep", "deep-moe", "fast"])
        self.assertTrue(all(a["pass"] for a in data["known_answers"]))
        self.assertEqual(
            data["known_answers"][-1]["instance"], {"VmRSS": 1024000, "VmHWM": 2048000, "drm": []}
        )
        self.assertEqual((data["embedding"]["pass"], data["rerank"]["pass"]), (True, True))
        self.assertEqual(data["threads"], 14)
        self.assertTrue(data["preset_changed"])
        self.assertTrue(data["namespace"]["ok"], data["namespace"])
        self.assertEqual(
            data["router_models"]["models"], [{"id": "fast", "status": "loaded"}]
        )  # no memory field (R8)
        self.assertIn(("systemctl", "restart", "symbiont-llm.service"), self.box.calls)
        for role in ("embed", "rerank"):
            self.assertIn(
                (
                    "systemctl",
                    "enable",
                    "--now",
                    f"symbiont-llm-{role}.service",
                    f"symbiont-llm-proxy-{role}.socket",
                ),
                self.box.calls,
            )
        preset = self.path(engine.preset_path()).read_text()
        self.assertIn(
            "[fast]\nmodel = /srv/symbiont/models/fast.gguf\nn-gpu-layers = 99\nflash-attn = off\nload-on-startup = true",
            preset,
        )
        self.assertIn(
            "[deep-moe]\nmodel = /srv/symbiont/models/deep-moe.gguf\ndevice = none\nthreads = 14\nflash-attn = off",
            preset,
        )
        # progress events carry bytes and total
        progress = [e["data"] for e in evs if e["step"] == "download-fast" and e.get("data")]
        self.assertEqual(progress[-1]["bytes"], progress[-1]["total"])
        # a second run: complete by record, nothing fetched
        before = len(self.web.requests)
        ctx2, _ = self.context()
        self.assertTrue(ModelsPhase(ctx2).check())
        self.assertEqual(len(self.web.requests), before)

    def test_the_second_invocation_reports_zero_bytes(self) -> None:
        self.run_once()
        ok, evs, _ = self.run_once()
        self.assertTrue(ok)
        self.assertEqual(evs[-1]["msg"], "already in place, nothing to do")
        self.assertEqual(evs[-1]["data"]["fetched_bytes"], 0)
        self.assertTrue(
            all(v["complete_by"] == "record" for v in evs[-1]["data"]["entries"].values())
        )

    def test_a_file_of_the_right_size_without_a_record_is_hashed_not_fetched(self) -> None:
        self.model("fast").parent.mkdir(parents=True)
        self.model("fast").write_bytes(BODIES["fast"])
        ok, evs, _ = self.run_once()
        self.assertTrue(ok)
        self.assertNotIn(BY_NAME["fast"].url, self.downloads())
        self.assertEqual(evs[-1]["data"]["entries"]["fast"]["complete_by"], "hash")

    def test_a_partial_file_is_resumed(self) -> None:
        body = BODIES["deep"]

        def ranged(entry):
            start = int(entry["headers"]["Range"].removeprefix("bytes=").rstrip("-"))
            return FakeResponse(
                206, body[start:], {"Content-Range": f"bytes {start}-{len(body) - 1}/{len(body)}"}
            )

        self.web.routes[BY_NAME["deep"].url] = ranged
        part = download.partial_path(self.model("deep"))
        part.parent.mkdir(parents=True)
        part.write_bytes(body[:1000])
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        info = evs[-1]["data"]["entries"]["deep"]
        self.assertEqual((info["resumed_from"], info["fetched_bytes"]), (1000, len(body) - 1000))
        self.assertEqual(self.model("deep").read_bytes(), body)

    def test_a_range_answered_with_the_whole_file_starts_again(self) -> None:
        part = download.partial_path(self.model("deep"))
        part.parent.mkdir(parents=True)
        part.write_bytes(b"x" * 1000)  # even a wrong partial is fine: it is dropped
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        self.assertTrue(evs[-1]["data"]["entries"]["deep"]["restarted"])
        self.assertEqual(self.model("deep").read_bytes(), BODIES["deep"])

    def test_a_wrong_sha256_at_the_end_stops_naming_the_entry(self) -> None:
        self.web.routes[BY_NAME["deep-moe"].url] = lambda e: FakeResponse(
            200, BODIES["deep-moe"][::-1]
        )
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertEqual((evs[-1]["status"], evs[-1]["step"]), ("failed", "download-deep-moe"))
        self.assertIn("deep-moe", evs[-1]["msg"])
        self.assertIn("sha256", evs[-1]["msg"])
        self.assertFalse(self.model("deep-moe").exists())
        self.assertFalse(download.partial_path(self.model("deep-moe")).exists())

    def test_too_little_free_space_stops_before_a_byte(self) -> None:
        self.free = sum(BY_NAME[n].size for n in DEFAULT) - 1
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertEqual(evs[-1]["step"], "space")
        self.assertEqual(self.downloads(), [])

    def test_the_known_answer_judge_on_a_wrong_and_an_empty_reply(self) -> None:
        for reply, why in (("London", "expected content missing"), ("", "no final answer")):
            with self.subTest(reply=reply):
                self.engine.replies["deep"] = reply
                self.engine.asked.clear()
                ok, evs, _ = self.run_once()
                self.assertFalse(ok)
                self.assertEqual(evs[-1]["step"], "known-answer")
                self.assertIn(f"deep did not answer: {why}", evs[-1]["msg"])
                # C10: not asked again; the entries after it are not asked
                self.assertEqual(self.engine.asked, ["fast-vision", "deep"])

    def test_the_limits_of_the_requests(self) -> None:
        self.run_once()
        self.assertEqual(set(self.engine.timeouts["chat"]), {360})
        self.assertEqual(set(self.engine.timeouts["embed"]), {60})
        self.assertEqual(set(self.engine.timeouts["rerank"]), {60})
        downloads = [r["timeout"] for r in self.web.requests if r["url"].startswith("https://")]
        self.assertEqual(set(downloads), {defaults.DOWNLOAD_READ_TIMEOUT_S})

    def test_the_key_is_masked_in_the_events(self) -> None:
        self.engine.replies["fast-vision"] = f"Paris {KEY}"
        ok, evs, ctx = self.run_once()
        self.assertTrue(ok)
        text = json.dumps(evs)
        self.assertNotIn(KEY, text)
        self.assertIn("Paris [redacted]", text)
        self.assertNotIn(KEY, (ctx.state_dir / defaults.MODEL_FILES_FILE).read_text())
        for argv in self.box.calls:
            self.assertNotIn(KEY, " ".join(argv))

    def test_the_optional_entry_selected_and_a_server_left_out(self) -> None:
        ok, evs, _ = self.run_once(config(models=["fast", "qwen3-32b", "embed"]))
        self.assertTrue(ok, evs[-1])
        self.assertEqual(self.engine.asked, ["qwen3-32b", "fast"])
        self.assertIn(
            (
                "systemctl",
                "disable",
                "--now",
                "symbiont-llm-proxy-rerank.socket",
                "symbiont-llm-rerank.service",
            ),
            self.box.calls,
        )
        self.assertIsNone(evs[-1]["data"]["rerank"])

    def test_an_unchanged_preset_does_not_restart_the_router(self) -> None:
        self.run_once()
        self.box.calls.clear()
        # one file loses its record: the phase runs again, hashes it, keeps the preset
        records = self.root / "var" / "lib" / "symbiont" / defaults.MODEL_FILES_FILE
        data = json.loads(records.read_text())
        data["files"].pop("fast.gguf")
        records.write_text(json.dumps(data))
        ok, evs, _ = self.run_once()
        self.assertTrue(ok)
        self.assertFalse(evs[-1]["data"]["preset_changed"])
        self.assertNotIn(("systemctl", "restart", "symbiont-llm.service"), self.box.calls)

    def test_phase_04_first(self) -> None:
        (self.root / "var" / "lib" / "symbiont" / defaults.ENGINE_FILE).unlink()
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("phase 04 has not run", evs[-1]["msg"])


class OrderTest(unittest.TestCase):
    def test_fast_comes_last(self) -> None:
        self.assertEqual(
            [e.name for e in chat_order(list(ENTRIES))],
            ["fast-vision", "deep", "deep-moe", "qwen3-32b", "fast"],
        )


if __name__ == "__main__":
    unittest.main()
