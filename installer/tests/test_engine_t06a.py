# ruff: noqa: E501
# Test data reproduces the router's journal lines and the servers' argument lists whole.
"""engine.py for T06a: the window, the slots, the cache, flash attention and the fit as
parameters of the renders, and the load line read back (the plan's 4.1, 4.3; R13).

No model file, no server, no journal of a box: the journal lines are made up in the form the
router writes them (``-o cat``; T04's ``probe-engine-journal.txt``), without the engine's own
stamp, and the ports are made-up numbers.
"""

from __future__ import annotations

import hashlib
import json
import shlex
import unittest

from symbiont_install import defaults, engine, manifest
from tests.test_t04_templates import NODES, entries, sections

# The renders of main at 06fa265 (phases 04 and 05 as T06 left the box), by digest: the units of
# both backends with both servers, and the default lineup's preset with 14 threads and off.
T06_DIGESTS = {
    "vulkan": "5e5c7f7d2f6dd32578f8bcc4417789878df70c7a0976714a144b15b359e14d5c",
    "cpu": "c44973a1a445c05c0820717231156a42e3b37a36557cbc84bb0eee0605b38467",
    "preset-vulkan": "e9213a0c49ea0738b7797912f0e6de874c40e96cce29c55bc92c7ab6cee5e0e2",
    "preset-cpu": "c15276739e811f7f37839a4fa257524172cfbfe068ece8caccdfe7958cfacb01",
}

# T06a's commit 6 changes the helper (4.6: it reports past the measured start and ends nothing),
# so T06's parameters reproduce T06's units but not its helper: main's digests of the units
# alone, and the digest of main's helper, which the build's differs from.
T06_UNIT_DIGESTS = {
    "vulkan": "5d1241aff721b79a6665bc2460a66ddacf1beaa7d963146b2e8d3e739cf280e8",
    "cpu": "710caef81ef1f196bc3b40fd10eaf27ae2d3020b2b2c4c591b28bac2d3ca9957",
}
T06_HELPER_DIGEST = "c0350cf0c7cccdecf0cc15e5cc2095ca83cdd0cb7fe495115c971f0f81facc97"

T06A_UNITS = engine.UnitSettings(
    start_s=61,
    timeout_start="infinity",
    windows_from_file=True,
    cache_type="q8_0",
    flash_attn="on",
    fit="off",
    ctx=None,
)


def units_digest(backend: str, settings: engine.UnitSettings, helper: bool = True) -> str:
    es = entries()
    rendered = engine.render_units(
        backend, NODES, {"embed": es["embed"], "rerank": es["rerank"]}, settings
    )
    h = hashlib.sha256()
    for path in sorted(rendered):
        if not helper and path == defaults.ENGINE_HELPER:
            continue
        text, mode = rendered[path]
        h.update(f"{path}\n{mode}\n{text}\n".encode())
    return h.hexdigest()


def t06a_units(backend: str = "vulkan") -> dict[str, str]:
    es = entries()
    rendered = engine.render_units(
        backend, NODES, {"embed": es["embed"], "rerank": es["rerank"]}, T06A_UNITS
    )
    return {path.rsplit("/", 1)[-1]: text for path, (text, _mode) in rendered.items()}


class T06RendersTest(unittest.TestCase):
    def test_t06s_parameters_render_t06s_files(self) -> None:
        # T06's flash attention off on both places, its context in [*]; its units without the
        # helper (commit 6 changes the helper by design)
        t06 = {"fast": "off", "deep": "off", "fast-vision": "off", "deep-moe": "off"}
        for backend in ("vulkan", "cpu"):
            with self.subTest(backend=backend):
                self.assertEqual(
                    units_digest(backend, engine.T06_UNITS, helper=False),
                    T06_UNIT_DIGESTS[backend],
                )
                selected = manifest.select(manifest.load(), [])
                settings = {n: engine.ChatSettings(flash_attn=v) for n, v in t06.items()}
                preset = engine.preset_for(selected, backend, 14, "off", settings, ctx=8192)
                self.assertEqual(
                    hashlib.sha256(preset.encode()).hexdigest(), T06_DIGESTS[f"preset-{backend}"]
                )

    def test_the_helper_is_no_longer_t06s(self) -> None:
        text = engine.render_units("vulkan", NODES, {})[defaults.ENGINE_HELPER][0]
        self.assertNotEqual(hashlib.sha256(text.encode()).hexdigest(), T06_HELPER_DIGEST)
        self.assertNotIn("return 1", text)  # no exit for time (4.6)


class T06aServerUnitTest(unittest.TestCase):
    def test_the_small_servers_name_window_slots_cache_flash_attention_and_fit(self) -> None:
        rendered = t06a_units()
        es = entries()
        for unit, role, port in (
            ("symbiont-llm-embed.service", "embed", 8082),
            ("symbiont-llm-rerank.service", "rerank", 8083),
        ):
            with self.subTest(unit=unit):
                service = sections(rendered[unit])["Service"]
                self.assertEqual(service["Environment"], ["LC_ALL=C"])
                self.assertEqual(service["EnvironmentFile"], [f"/etc/symbiont/engine/{role}.env"])
                argv = shlex.split(service["ExecStart"][0])
                self.assertEqual(argv[1:11], [
                    "--host", "127.0.0.1", "--port", str(port), "--api-key-file", "%d/engine-key",
                    "-m", f"/srv/symbiont/models/{es[role].file}",
                    "--embedding" if role == "embed" else "--rerank", "--device",
                ])  # fmt: skip
                self.assertEqual(argv[11:], [
                    "none",
                    "--parallel", "${SYMBIONT_SLOTS}", "--kv-unified-per-slot", "${SYMBIONT_WINDOW}",
                    "--cache-type-k", "q8_0", "--cache-type-v", "q8_0",
                    "--flash-attn", "on", "--fit", "off", "--cache-ram", "0", "--no-webui",
                ])  # fmt: skip
                self.assertNotIn("-c", argv)
                self.assertEqual(service["TimeoutStartSec"], ["infinity"])
                self.assertEqual(shlex.split(service["ExecStartPost"][0])[-1], "61")

    def test_the_router_keeps_its_command_line(self) -> None:
        service = sections(t06a_units()["symbiont-llm.service"])["Service"]
        argv = shlex.split(service["ExecStart"][0])
        self.assertIn("--models-max", argv)
        self.assertEqual(argv[argv.index("--models-max") + 1], "1")
        self.assertEqual(service["TimeoutStartSec"], ["infinity"])
        self.assertNotIn("EnvironmentFile", service)


class T06aPresetTest(unittest.TestCase):
    def preset(self, backend: str = "vulkan") -> dict:
        selected = manifest.select(manifest.load(), [])
        settings = {
            e.name: engine.ChatSettings(
                window=131072 if e.name == "deep-moe" else 262144,
                slots=2,
                cache_type="q8_0",
                flash_attn="on",
                fit="off",
            )
            for e in selected
            if e.role == "chat"
        }
        return sections(engine.preset_for(selected, backend, 14, "on", settings, ctx=None))

    def test_no_context_in_the_shared_section(self) -> None:
        self.assertEqual(self.preset()["*"], {"cache-ram": ["0"]})

    def test_every_section_names_its_window_slots_cache_flash_attention_and_fit(self) -> None:
        doc = self.preset()
        es = entries()
        for name in ("fast", "fast-vision", "deep", "deep-moe"):
            with self.subTest(name=name):
                s = doc[name]
                self.assertEqual(s["model"], [f"/srv/symbiont/models/{es[name].file}"])
                self.assertEqual(s["parallel"], ["2"])
                self.assertEqual(
                    s["kv-unified-per-slot"], ["131072" if name == "deep-moe" else "262144"]
                )
                self.assertEqual((s["cache-type-k"], s["cache-type-v"]), (["q8_0"], ["q8_0"]))
                self.assertEqual(s["flash-attn"], ["on"])
                self.assertEqual(s["fit"], ["off"])
                self.assertNotIn("c", s)
        self.assertEqual(doc["fast"]["n-gpu-layers"], ["99"])
        self.assertEqual(doc["fast"]["load-on-startup"], ["true"])
        self.assertEqual(doc["deep-moe"]["device"], ["none"])
        self.assertEqual(doc["deep-moe"]["threads"], ["14"])

    def test_an_entry_without_settings_keeps_t06s_section(self) -> None:
        # the form without a window of its own; flash attention now as D95 has it on the GPU
        selected = manifest.select(manifest.load(), ["fast", "deep"])
        doc = sections(
            engine.preset_for(
                selected,
                "vulkan",
                14,
                "off",
                {"fast": engine.ChatSettings(window=262144, slots=1)},
                ctx=None,
            )
        )
        self.assertEqual(
            doc["deep"],
            {"model": [doc["deep"]["model"][0]], "n-gpu-layers": ["99"], "flash-attn": ["on"]},
        )
        self.assertEqual(doc["fast"]["parallel"], ["1"])


ROUTER = """\
srv  load_startup: (startup) loading model fast
[50001] I srv    load_model: loading model '/srv/symbiont/models/fast.gguf'
[50001] I srv    load_model: initializing, n_slots = 4, n_ctx_slot = 262144, kv_unified = 'false'
[50001] I srv  server_run_i: model loaded
I srv  update_slots: all slots are idle
[50002] I srv    load_model: loading model '/srv/symbiont/models/deep.gguf'
[50003] I srv    load_model: initializing, n_slots = 9, n_ctx_slot = 9, kv_unified = 'false'
[50002] I srv    load_model: initializing, n_slots = 2, n_ctx_slot = 262144, kv_unified = 'false'
"""


class LoadLineTest(unittest.TestCase):
    def test_the_load_before_the_request_is_found(self) -> None:
        # R13 (a): fast loads at the router's start and answers without another load
        line = engine.router_load_line(ROUTER, "/srv/symbiont/models/fast.gguf")
        self.assertEqual(line, engine.LoadLine(4, 262144, False))

    def test_the_line_of_the_same_port_after_the_loading_line(self) -> None:
        line = engine.router_load_line(ROUTER, "/srv/symbiont/models/deep.gguf")
        self.assertEqual(line, engine.LoadLine(2, 262144, False))  # not port 50003's line

    def test_two_loads_of_the_same_file_the_later_counts(self) -> None:
        journal = ROUTER + (
            "[50004] I srv    load_model: loading model '/srv/symbiont/models/fast.gguf'\n"
            "[50004] I srv    load_model: initializing, n_slots = 3, n_ctx_slot = 262144, kv_unified = 'false'\n"
        )
        self.assertEqual(
            engine.router_load_line(journal, "/srv/symbiont/models/fast.gguf"),
            engine.LoadLine(3, 262144, False),
        )

    def test_no_line_is_none_and_the_message_says_so(self) -> None:
        self.assertIsNone(engine.router_load_line(ROUTER, "/srv/symbiont/models/deep-moe.gguf"))
        message = engine.load_mismatch("deep-moe", 1, 131072, None)
        self.assertIn("no load line stands in the journal", message)
        self.assertIn("named 1 slots of 131072 tokens", message)

    def test_a_small_servers_last_load_line(self) -> None:
        journal = (
            "I srv    load_model: initializing, n_slots = 4, n_ctx_slot = 8192, kv_unified = 'true'\n"
            "I srv    load_model: initializing, n_slots = 2, n_ctx_slot = 32768, kv_unified = 'false'\n"
        )
        self.assertEqual(engine.server_load_line(journal), engine.LoadLine(2, 32768, False))
        self.assertIsNone(engine.server_load_line("nothing here\n"))

    def test_another_window_or_slot_count_fails_with_both_values(self) -> None:
        self.assertIsNone(
            engine.load_mismatch("fast", 4, 262144, engine.LoadLine(4, 262144, False))
        )
        message = engine.load_mismatch("fast", 4, 262144, engine.LoadLine(4, 65536, False))
        self.assertIn("named 4 slots of 262144 tokens", message)
        self.assertIn("4 slots of 65536 tokens", message)
        self.assertIn(
            "unified", engine.load_mismatch("fast", 4, 262144, engine.LoadLine(4, 262144, True))
        )

    def test_the_instances_own_reading(self) -> None:
        props = json.dumps(
            {"total_slots": 2, "default_generation_settings": {"n_ctx": 262144}}
        ).encode()
        slots = json.dumps([{"id": 0, "n_ctx": 262144}, {"id": 1, "n_ctx": 262144}]).encode()
        reading = engine.props_reading(props, slots)
        self.assertEqual(reading, (2, [262144, 262144]))
        line = engine.LoadLine(2, 262144, False)
        self.assertIsNone(engine.load_mismatch("deep", 2, 262144, line, reading))
        wrong = engine.props_reading(
            props, json.dumps([{"n_ctx": 262144}, {"n_ctx": 16640}]).encode()
        )
        self.assertIn("16640", engine.load_mismatch("deep", 2, 262144, line, wrong))
        self.assertEqual(engine.props_reading(b"not json", b"[]"), (None, []))


class CheckpointsConstantTest(unittest.TestCase):
    def test_ctx_checkpoints_is_the_pinned_default(self) -> None:
        # R27 d, A15 point 4: the box's own llama-server --help at b12359 (probe/help 1), whose
        # "-ctxcp" text stands on line 21 of the run folder's probe-help.txt; its lines joined
        # by single spaces as R14 has it
        import re
        from pathlib import Path

        path = Path(__file__).resolve().parents[2] / "docs/runs/2026-11-24_T06a/probe-help.txt"
        lines = path.read_text(encoding="utf-8").splitlines()
        self.assertTrue(lines[20].startswith('  "-ctxcp,": '), lines[20])
        text = json.loads(path.read_text(encoding="utf-8"))["lines"]["-ctxcp,"]
        joined = " ".join(part.strip() for part in text.splitlines())
        self.assertIn("max number of context checkpoints to create per slot (default: 32)", joined)
        m = re.search(r"per slot \(default: (\d+)\)", joined)
        self.assertEqual(int(m.group(1)), engine.CTX_CHECKPOINTS)


if __name__ == "__main__":
    unittest.main()


class RouterTimeoutTest(unittest.TestCase):
    """D114 (R35): the router is started with --timeout 2147483; the small servers name none."""

    def argv(self, text: str) -> list[str]:
        line = next(x for x in text.splitlines() if x.startswith("ExecStart="))
        return shlex.split(line.removeprefix("ExecStart="))

    def test_the_value_is_the_options_own_arithmetic(self) -> None:
        # the seconds reach poll as milliseconds in a C int (vendor/cpp-httplib/httplib.cpp lines
        # 1872 and 1940 at b12359): the largest whole number of seconds that fits
        value = defaults.ENGINE_ROUTER_TIMEOUT_S
        self.assertEqual(value, 2147483)
        self.assertLessEqual(value * 1000, 2**31 - 1)
        self.assertGreater((value + 1) * 1000, 2**31 - 1)

    def test_the_router_alone_names_it(self) -> None:
        servers = {k: entries()[k] for k in ("embed", "rerank")}
        for backend in ("vulkan", "cpu"):
            rendered = engine.render_units(backend, NODES, servers)
            router = self.argv(rendered[engine.unit_path(defaults.ENGINE_UNIT)][0])
            self.assertEqual(router[router.index("--timeout") + 1], "2147483", backend)
            self.assertEqual(router.count("--timeout"), 1)
            for unit in (defaults.ENGINE_EMBED_UNIT, defaults.ENGINE_RERANK_UNIT):
                small = self.argv(rendered[engine.unit_path(unit)][0])
                self.assertNotIn("--timeout", small, unit)
                self.assertNotIn("-to", small, unit)

    def test_t06s_units_name_no_timeout(self) -> None:
        self.assertEqual(engine.T06_UNITS.router_options(), "")
        rendered = engine.render_units("vulkan", NODES, {}, engine.T06_UNITS)
        self.assertNotIn("--timeout", rendered[engine.unit_path(defaults.ENGINE_UNIT)][0])
