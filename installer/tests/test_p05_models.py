# ruff: noqa: E501
# Test data reproduces lines of /proc whole.
"""Phase 05, the models, against a fake box and a web inside the test process (no network,
no subprocess, no llama-server; an injected clock, D62).

The manifest is replaced by seven small entries with the real names, uses and places, so that
the downloads are a few kilobytes; each file begins with a made-up GGUF header that states its
window (the thread's readings of the real files' headers, row model_own_context), and the memory
fields are made-up round figures in GiB. The engine on loopback is a fake that checks the key,
writes its load lines into the fake journal as the router does and answers /props and /slots.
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
from tests.test_gguf import STR, U32, header, kv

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
GIB = 1024**3
WINDOWS = {
    "fast": 262144,
    "fast-vision": 262144,
    "deep": 262144,
    "deep-moe": 131072,
    "embed": 32768,
    "rerank": 40960,
    "qwen3-32b": 40960,
}
ARCH = {
    "fast": "qwen35moe",
    "fast-vision": "gemma4",
    "deep": "qwen35",
    "deep-moe": "gpt-oss",
    "embed": "qwen3",
    "rerank": "qwen3",
    "qwen3-32b": "qwen3",
}


def body(name: str, i: int) -> bytes:
    head = header(
        [
            kv("general.architecture", STR, ARCH[name]),
            kv(f"{ARCH[name]}.context_length", U32, WINDOWS[name]),
        ]
    )
    return head + (name.encode() * 1000)[: 3000 + 100 * i]


def memory_fields(use: str, device: dict) -> dict:
    if use in ("embedding", "reranker"):
        return {"min_ram": GIB, "min_vram": None, "window_ram": GIB, "checkpoint_ram": None}
    on_gpu = "gpu" in device.values()
    return {
        "min_ram": 10 * GIB,
        "min_vram": 9 * GIB if on_gpu else None,
        "window_ram": GIB,
        "checkpoint_ram": GIB // 2,
    }


BODIES = {name: body(name, i) for i, (name, _, _) in enumerate(NAMES)}
ENTRIES = tuple(
    Entry(
        name=name,
        file=f"{name}.gguf",
        url=f"https://example.invalid/{name}.gguf",
        sha256=hashlib.sha256(BODIES[name]).hexdigest(),
        size=len(BODIES[name]),
        use=use,
        licence="apache-2.0",
        device=device,
        **memory_fields(use, device),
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


FREE = (
    "               total        used        free      shared  buff/cache   available\n"
    f"Mem:    {100 * GIB} 2000000000 90000000000 1000 10000000000 95000000000\n"
    "Swap:   8589930496 0 8589930496\n"
)
START = "@1700000000"  # a made-up start of a unit's main process


def load_lines(name: str, slots: int, port: int | None) -> list[str]:
    prefix = f"[{port}] " if port else ""
    return [
        f"{prefix}I srv    load_model: loading model '/srv/symbiont/models/{name}.gguf'",
        f"{prefix}I srv    load_model: initializing, n_slots = {slots}, n_ctx_slot = "
        f"{WINDOWS[name]}, kv_unified = 'false'",
    ]


class FakeBox(CallRecorder):
    """systemctl, ip, free, virsh, journalctl; the units' processes live in the fake /proc of
    the test. A restart of the router writes fast's load lines into its journal (load-on-startup);
    a start of a small server writes its command line from its file of phase 05 into /proc."""

    PIDS = {
        "symbiont-llm.service": 100,
        "symbiont-llm-embed.service": 200,
        "symbiont-llm-rerank.service": 300,
        "symbiont-llm-proxy-chat.service": 110,
        "symbiont-llm-proxy-embed.service": 210,
        "symbiont-llm-proxy-rerank.service": 310,
    }

    def __init__(self, root: Path | None = None) -> None:
        super().__init__()
        self.root = root
        self.enabled: set[str] = set()
        self.active: set[str] = {"symbiont-llm.service", "symbiont-llm-proxy-chat.socket"}
        self.domains: dict[str, int | None] = {"symbiont-vault": 4, "symbiont-studio": 4}
        self.journals: dict[str, list[str]] = {"symbiont-llm.service": []}
        self.router_slots = 2
        self.server_starts: list[tuple[str, bool]] = []  # (unit, its file existed)
        self.loaded: str | None = None
        # D116 (R39): the router's instance 101 holds the render node with device memory; a test
        # sets the drm keys of its descriptor (None: no descriptor, no drm client)
        self.drm: str | None = "drm-driver:\ti915\ndrm-resident-system0:\t25000000 KiB\n"

    def instance_answers(self, name: str) -> None:
        """The router's child now serves ``name`` (its --alias), with the box's drm descriptor."""
        proc = self.root / "proc" / "101"
        (proc / "cmdline").write_bytes(f"llama-server\0--alias\0{name}\0".encode())
        fd, info = proc / "fd" / "5", proc / "fdinfo" / "5"
        info.parent.mkdir(exist_ok=True)
        if fd.is_symlink():
            fd.unlink()
        if self.drm is not None:
            fd.symlink_to("/dev/dri/renderD128")
            info.write_text("pos:\t0\n" + self.drm)

    def server_started(self, unit: str) -> None:
        role = "embed" if "embed" in unit else "rerank"
        path = self.root / engine.server_env_path(role).lstrip("/")
        self.server_starts.append((unit, path.exists()))
        values = dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)
        window, slots = int(values["SYMBIONT_WINDOW"]), int(values["SYMBIONT_SLOTS"])
        argv = engine.server_argv("vulkan", role, BY_NAME[role], window, slots)
        argv = [f"/run/credentials/{unit}/{a[3:]}" if a.startswith("%d/") else a for a in argv]
        pid = self.PIDS[unit]
        (self.root / "proc" / str(pid) / "cmdline").write_bytes(
            b"".join(a.encode() + b"\0" for a in argv)
        )
        self.journals[unit] = load_lines(role, slots, None)[1:]

    def router_started(self) -> None:
        self.journals["symbiont-llm.service"] = load_lines("fast", self.router_slots, 50001)
        self.loaded = "fast"

    def handle(self, argv, kwargs):
        if argv == ("ip", "-j", "addr"):
            return json.dumps([{"ifname": "lo", "addr_info": [{"local": "127.0.0.1"}]}])
        if argv == ("free", "-b"):
            return FREE
        if argv[:4] == ("virsh", "--connect", "qemu:///system", "dominfo"):
            gib = self.domains.get(argv[4])
            if gib is None:
                return self.result(argv, 1, "", "error: failed to get domain", ok=(0, 1))
            return f"Name:           {argv[4]}\nMax memory:     {gib * 1024**2} KiB\n"
        if argv[0] == "journalctl":
            return "\n".join(self.journals.get(argv[2], [])) + "\n"
        if argv[0] != "systemctl":
            raise AssertionError(argv)
        verb = argv[1]
        if verb == "show" and argv[2] == "--timestamp=unix":
            return START if argv[-1] in self.active else ""
        if verb == "restart":
            self.active.add(argv[2])
            if argv[2] == "symbiont-llm.service":
                self.router_started()
            elif argv[2] in ("symbiont-llm-embed.service", "symbiont-llm-rerank.service"):
                self.server_started(argv[2])
            return ""
        if verb == "enable":
            for unit in argv[3:]:
                self.enabled.add(unit)
                if (
                    unit not in self.active
                    and unit.startswith("symbiont-llm-")
                    and (unit.endswith("embed.service") or unit.endswith("rerank.service"))
                ):
                    self.active.add(unit)
                    self.server_started(unit)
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
    """The router, the embedding server and the reranker on their proxied ports; the router
    loads the model a request names, with a load line in the fake journal."""

    def __init__(self, box: FakeBox | None = None) -> None:
        self.box = box
        self.replies = {name: "Paris" for name, _, _ in NAMES}
        self.asked: list[str] = []
        self.timeouts: dict[str, list] = {}
        self.port = 50001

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
            if self.box is not None and self.box.root is not None:
                self.box.instance_answers(name)
            if self.box is not None and self.box.loaded != name:
                self.port += 1
                journal = self.box.journals["symbiont-llm.service"]
                journal += load_lines(name, self.box.router_slots, self.port)
                self.box.loaded = name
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
        box = self.box
        for entry in ENTRIES:
            n = entry.name
            if entry.role == "chat":
                count = (lambda: box.router_slots) if box else (lambda: 2)
                base, query = "http://127.0.0.1:8081", f"?model={n}"
            else:
                count = lambda: 1  # noqa: E731
                port = 8082 if entry.role == "embed" else 8083
                base, query = f"http://127.0.0.1:{port}", ""
            out[f"{base}/props{query}"] = lambda e, c=count: FakeResponse(
                200, json.dumps({"total_slots": c()}).encode()
            )
            out[f"{base}/slots{query}"] = lambda e, c=count, w=WINDOWS[n]: FakeResponse(
                200, json.dumps([{"id": i, "n_ctx": w} for i in range(c())]).encode()
            )
        return out


class PhaseCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.box = FakeBox(self.root)
        self.engine = FakeEngine(self.box)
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
        # the two servers as T06 left them: -c 8192 (the upgrade of R4)
        for pid in (200, 300):
            (proc / str(pid) / "cmdline").write_bytes(b"llama-server\0-c\08192\0")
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
        # D116: the fake instance holds the render node; fast's guard reads its device memory
        drm = [{"drm-driver": "i915", "drm-resident-system0": "25000000 KiB"}]
        self.assertEqual(
            data["known_answers"][-1]["instance"], {"VmRSS": 1024000, "VmHWM": 2048000, "drm": drm}
        )
        self.assertEqual(
            data["known_answers"][-1]["guard"],
            {
                "anonymous": None,
                "device": 25000000 * 1024,
                "pass": True,
                "why": "device memory held",
            },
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
            "[fast]\nmodel = /srv/symbiont/models/fast.gguf\nn-gpu-layers = 99\nparallel = 2\n"
            "kv-unified-per-slot = 262144\ncache-type-k = q8_0\ncache-type-v = q8_0\n"
            "flash-attn = on\nfit = off\nload-on-startup = true",
            preset,
        )
        self.assertIn(
            "[deep-moe]\nmodel = /srv/symbiont/models/deep-moe.gguf\ndevice = none\nthreads = 14\n"
            "parallel = 2\nkv-unified-per-slot = 131072\ncache-type-k = q8_0\ncache-type-v = q8_0\n"
            "flash-attn = on\nfit = off",
            preset,
        )
        self.assertNotIn("\nc = ", preset)
        # the windows from the headers, the sum's terms, the load lines read back
        self.assertEqual(data["windows"], {n: WINDOWS[n] for n in DEFAULT})
        self.assertEqual(
            {n: s["n"] for n, s in data["slots"].items()},
            {"fast": 2, "fast-vision": 2, "deep": 2, "deep-moe": 2, "embed": 1, "rerank": 1},
        )
        self.assertEqual(
            {n: (v["line"]["slots"], v["line"]["window"]) for n, v in data["load_lines"].items()},
            {n: (2 if n not in ("embed", "rerank") else 1, WINDOWS[n]) for n in DEFAULT},
        )
        for role, window in (("embed", 32768), ("rerank", 40960)):
            env = self.path(engine.server_env_path(role)).read_text()
            self.assertIn(f"SYMBIONT_WINDOW={window}\nSYMBIONT_SLOTS=1\n", env)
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
        # T06a, scope item 5 (D104): the known answer is a report; its request has no timeout.
        self.assertEqual(set(self.engine.timeouts["chat"]), {None})
        self.assertEqual(set(self.engine.timeouts["embed"]), {60})
        self.assertEqual(set(self.engine.timeouts["rerank"]), {60})
        downloads = [r["timeout"] for r in self.web.requests if r["url"].startswith("https://")]
        self.assertEqual(set(downloads), {defaults.DOWNLOAD_READ_TIMEOUT_S})

    def test_a_known_answer_longer_than_its_measured_duration_is_reported_and_answered(
        self,
    ) -> None:
        # T06a, scope item 5: the phase watches the request (waits.py, tested with its clock in
        # test_waits); here a watch that reports twice before it lets the call run.
        from symbiont_install.phases import p05_models

        real = p05_models.waits.watch
        seen: list[tuple[str, float | None]] = []

        def reporting_watch(call, *, what, measured_s, report, monotonic, wait):
            seen.append((what, measured_s))
            if what == "the known answer of deep-moe":
                for n in (1, 2):
                    report(f"{what}: still working", {"waiting_for": what, "report": n})
            return real(
                call,
                what=what,
                measured_s=measured_s,
                report=report,
                monotonic=monotonic,
                wait=wait,
            )

        with mock.patch.object(p05_models.waits, "watch", reporting_watch):
            ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        reports = [e for e in evs if e["step"] == "known-answer" and e["status"] == "running"]
        self.assertEqual([e["data"]["report"] for e in reports], [1, 2])
        answered = [e for e in evs if e["step"] == "known-answer" and e["status"] == "done"]
        self.assertIn("deep-moe", " ".join(e["msg"] for e in answered))
        self.assertIn(("the known answer of deep-moe", defaults.KNOWN_ANSWER_MEASURED_S), seen)
        self.assertTrue(any(w.endswith("restarts") or w.endswith("starts") for w, _ in seen))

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


class T06aModelsTest(PhaseCase):
    """The T06a plan's 4.1 to 4.4 with R27 and A2, and R4's order of the servers' files."""

    def with_entry(self, name: str, **fields):
        entries = tuple(Entry(**{**e.__dict__, **fields}) if e.name == name else e for e in ENTRIES)
        self.patch.stop()
        self.patch = mock.patch.object(manifest, "load", lambda path=None: entries)
        self.patch.start()

    def systemctl_calls(self) -> list:
        return [c for c in self.box.calls if c and c[0] == "systemctl"]

    def test_a_selected_entry_with_a_null_memory_field_stops_before_any_load(self) -> None:
        self.with_entry("qwen3-32b", min_ram=None, window_ram=None, checkpoint_ram=None)
        ok, evs, _ = self.run_once(config(models=["fast", "qwen3-32b", "embed", "rerank"]))
        self.assertFalse(ok)
        self.assertEqual((evs[-1]["status"], evs[-1]["step"]), ("failed", "select"))
        self.assertTrue(
            evs[-1]["msg"].startswith(
                "qwen3-32b: its memory at its own window was not measured; it cannot be "
                "selected in this version"
            ),
            evs[-1]["msg"],
        )
        self.assertIn("min_ram, window_ram, checkpoint_ram", evs[-1]["msg"])
        self.assertEqual(self.systemctl_calls(), [])
        self.assertEqual(self.downloads(), [])

    def test_the_final_event_names_n_the_bound_k_and_the_three_terms(self) -> None:
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        data = evs[-1]["data"]
        room = data["sum"]["room"]
        self.assertEqual(
            room, data["sum"]["T"] - data["sum"]["V"] - data["sum"]["S"] - data["sum"]["H"]
        )
        self.assertEqual(data["sum"]["H"], defaults.HOST_RAM_BYTES)
        self.assertEqual(data["sum"]["S"], 2 * (GIB + GIB))  # one slot each, no checkpoints
        fast = data["slots"]["fast"]
        self.assertEqual(
            fast,
            {
                "n": 2,
                "bound": (room - 10 * GIB) // (GIB + GIB // 2),
                "k": engine.SLOTS,
                "B": 10 * GIB,
                "R": GIB,
                "C": GIB // 2,
            },
        )
        self.assertEqual(
            data["slots"]["embed"],
            {"n": 1, "bound": None, "k": engine.SLOTS_EMBED, "B": GIB, "R": GIB, "C": None},
        )

    def test_the_counts_do_not_follow_memavailable(self) -> None:
        ok, evs, _ = self.run_once()
        first = {n: s["n"] for n, s in evs[-1]["data"]["slots"].items()}
        global FREE
        before = FREE
        try:
            FREE = FREE.replace("95000000000", "1000")  # the box nearly full at this moment
            ok, evs, _ = self.run_once()
        finally:
            FREE = before
        self.assertTrue(ok, evs[-1])
        self.assertEqual({n: s["n"] for n, s in evs[-1]["data"]["slots"].items()}, first)

    def test_a_window_the_box_does_not_hold_stops_before_the_preset(self) -> None:
        self.with_entry("deep-moe", min_ram=90 * GIB)
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertEqual(evs[-1]["step"], "memory")
        self.assertIn("deep-moe: one window of 131072 tokens needs", evs[-1]["msg"])
        self.assertIn("not started with a smaller one", evs[-1]["msg"])
        self.assertFalse(self.path(engine.preset_path()).exists())
        self.assertNotIn(("systemctl", "restart", "symbiont-llm.service"), self.box.calls)

    def test_a_header_without_its_window_stops_naming_the_entry(self) -> None:
        bad = header([kv("general.architecture", STR, "qwen35")])
        BODIES_DEEP = bad + b"x" * 100
        self.with_entry(
            "deep", size=len(BODIES_DEEP), sha256=hashlib.sha256(BODIES_DEEP).hexdigest()
        )
        self.web.routes[BY_NAME["deep"].url] = lambda e: FakeResponse(200, BODIES_DEEP)
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertEqual(evs[-1]["step"], "windows")
        self.assertIn("deep: the header of deep.gguf", evs[-1]["msg"])
        self.assertIn("qwen35.context_length", evs[-1]["msg"])

    def test_a_load_line_with_another_slot_count_fails_with_both_values(self) -> None:
        self.box.router_slots = 3  # the router came up with 3 slots where the phase named 2
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertEqual(evs[-1]["step"], "load-line")
        self.assertIn("named 2 slots of 262144 tokens", evs[-1]["msg"])
        self.assertIn("3 slots of 262144 tokens", evs[-1]["msg"])

    def test_a_domain_that_holds_more_than_the_config_stops_before_any_load(self) -> None:
        self.box.domains["symbiont-vault"] = 12
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertEqual((evs[-1]["step"], evs[-1]["status"]), ("domains", "failed"))
        self.assertEqual(
            evs[-1]["msg"],
            "the Vault VM holds 12 GiB and config.json asks for 4 GiB: phase 06 changes its "
            "memory first (symbiont-install --phase 06_kvm); no model was loaded",
        )
        self.assertEqual(self.systemctl_calls(), [])
        self.assertEqual(self.downloads(), [])

    def test_a_domain_at_or_under_the_config_or_none_goes_on(self) -> None:
        for vault, studio in ((4, 4), (2, 4), (None, None)):
            with self.subTest(vault=vault, studio=studio):
                self.box.domains = {"symbiont-vault": vault, "symbiont-studio": studio}
                ok, evs, _ = self.run_once()
                self.assertTrue(ok, evs[-1])
        self.box.which = lambda program: None if program == "virsh" else f"/usr/bin/{program}"
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        self.assertEqual(evs[-1]["data"]["domains_gib"], {"vault": None, "studio": None})

    def test_a_dry_run_reports_the_domains_stop_and_goes_on(self) -> None:
        self.box.domains["symbiont-studio"] = 12
        ctx, out = self.context(dry_run=True)
        ok = run_phase(ModelsPhase(ctx), ctx)
        evs = events(out)
        self.assertTrue(ok, evs[-1])
        reported = [e["msg"] for e in evs if e["step"] == "domains" and e["status"] == "running"]
        self.assertIn(
            "dry run: the phase would stop: the Studio VM holds 12 GiB", " ".join(reported)
        )

    def test_the_upgrade_writes_the_servers_files_before_any_start_and_restarts_them(self) -> None:
        # R4: from T06's state the two servers run with -c 8192 (the fake /proc's command line)
        self.box.active |= {
            "symbiont-llm-embed.service",
            "symbiont-llm-rerank.service",
            "symbiont-llm-proxy-embed.socket",
            "symbiont-llm-proxy-rerank.socket",
        }
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        self.assertTrue(self.box.server_starts)
        self.assertTrue(
            all(existed for _, existed in self.box.server_starts), self.box.server_starts
        )
        for unit in ("symbiont-llm-embed.service", "symbiont-llm-rerank.service"):
            self.assertIn(("systemctl", "restart", unit), self.box.calls)
        self.assertEqual(
            sorted(evs[-1]["data"]["servers_restarted"]),
            ["symbiont-llm-embed.service", "symbiont-llm-rerank.service"],
        )
        # a further run: in place, nothing restarted
        self.box.calls.clear()
        ok, evs, _ = self.run_once()
        self.assertTrue(ok)
        self.assertEqual(evs[-1]["msg"], "already in place, nothing to do")
        self.assertFalse(any(c[1:2] == ("restart",) for c in self.systemctl_calls()))

    def test_a_server_whose_command_line_differs_is_restarted(self) -> None:
        self.run_once()
        (self.root / "proc" / "200" / "cmdline").write_bytes(b"llama-server\0-c\08192\0")
        ctx, _ = self.context()
        self.assertFalse(ModelsPhase(ctx).check())
        self.box.calls.clear()
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        self.assertIn(("systemctl", "restart", "symbiont-llm-embed.service"), self.box.calls)
        self.assertNotIn(("systemctl", "restart", "symbiont-llm-rerank.service"), self.box.calls)


class GpuGuardTest(PhaseCase):
    """D116 (R39): after a GPU entry's known answer, its instance holds a drm client with device
    memory; the CPU entries are not read for it."""

    def guards(self, evs) -> dict:
        return {e["data"]["entry"]: e["data"].get("guard") for e in evs
                if e["step"] == "known-answer" and e["status"] in ("done", "failed") and e.get("data")}  # fmt: skip

    def test_no_drm_client_fails_at_the_entry_with_both_readings(self) -> None:
        self.box.drm = None
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertEqual((evs[-1]["step"], evs[-1]["status"]), ("known-answer", "failed"))
        self.assertIn("deep is placed on the GPU", evs[-1]["msg"])
        self.assertIn("no drm client", evs[-1]["msg"])
        self.assertIn("anonymous", evs[-1]["msg"])
        self.assertIn("device None", evs[-1]["msg"])
        guards = self.guards(evs)
        self.assertIsNone(guards.get("fast-vision"))  # a CPU entry: not read

    def test_device_memory_that_reads_0_fails(self) -> None:
        self.box.drm = "drm-driver:\ti915\ndrm-resident-system0:\t0\n"
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("read no device memory", evs[-1]["msg"])
        self.assertIn("device 0", evs[-1]["msg"])

    def test_a_client_whose_driver_gives_no_memory_key_is_no_reading(self) -> None:
        self.box.drm = "drm-driver:\ti915\ndrm-client-id:\t7\n"
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        guards = self.guards(evs)
        self.assertEqual(guards["fast"]["device"], "no reading")
        self.assertTrue(guards["deep"]["pass"])
        self.assertNotIn("deep-moe", {k for k, v in guards.items() if v})

    def test_the_verified_marker_carries_the_guard(self) -> None:
        ok, evs, ctx = self.run_once()
        self.assertTrue(ok, evs[-1])
        self.assertEqual(ModelsPhase(ctx).verified_marker()["gpu_guard"], "D116")


class OrderTest(unittest.TestCase):
    def test_fast_comes_last(self) -> None:
        self.assertEqual(
            [e.name for e in chat_order(list(ENTRIES))],
            ["fast-vision", "deep", "deep-moe", "qwen3-32b", "fast"],
        )


if __name__ == "__main__":
    unittest.main()
