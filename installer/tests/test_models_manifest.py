"""Shape of the committed model manifest (answer A16 of the T02 thread). No network."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

MANIFEST = Path(__file__).resolve().parents[1] / "symbiont_install" / "models.json"

NAMES = ["fast", "fast-vision", "deep", "deep-moe", "embed", "rerank", "qwen3-32b"]
FIELDS = (
    "name",
    "file",
    "url",
    "sha256",
    "size",
    "min_ram",
    "min_vram",
    "window_ram",
    "checkpoint_ram",
    "use",
    "licence",
    "device",
)
USES = {"fast", "fast-vision", "deep", "deep-moe", "embedding", "reranker", "optional"}
DEVICE_BACKENDS = {"vulkan"}
DEVICE_PLACES = {"gpu", "cpu"}
SHA256 = re.compile(r"[0-9a-f]{64}")
REVISION = re.compile(r"/[0-9a-f]{40}/")


def _is_bytes(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


class ModelManifestShapeTest(unittest.TestCase):
    def test_models_json_shape(self) -> None:
        models = json.loads(MANIFEST.read_text(encoding="utf-8"))["models"]
        self.assertEqual([m.get("name") for m in models], NAMES)
        for entry in models:
            with self.subTest(name=entry.get("name")):
                for field in FIELDS:
                    self.assertIn(field, entry)
                self.assertIsNotNone(SHA256.fullmatch(entry["sha256"]), entry["sha256"])
                self.assertTrue(entry["url"].endswith("/" + entry["file"]), entry["url"])
                self.assertRegex(entry["url"], REVISION)
                self.assertTrue(_is_bytes(entry["size"]), entry["size"])
                for field in ("min_ram", "min_vram", "window_ram", "checkpoint_ram"):
                    value = entry[field]
                    self.assertTrue(value is None or _is_bytes(value), (field, value))
                # D104 (R27 b): min_ram is the base at the build's settings, which holds the
                # device memory of a GPU entry on a GPU that shares the system's memory
                if entry["min_ram"] is not None and entry["min_vram"] is not None:
                    self.assertGreaterEqual(entry["min_ram"], entry["min_vram"])
                if entry["use"] in ("embedding", "reranker"):
                    self.assertIsNone(entry["checkpoint_ram"])  # R27 d: no checkpoints
                self.assertIn(entry["use"], USES)
                device = entry["device"]
                self.assertIsInstance(device, dict)
                self.assertLessEqual(set(device), DEVICE_BACKENDS)
                for place in device.values():
                    self.assertIn(place, DEVICE_PLACES)

    def test_every_chat_entry_of_the_default_lineup_has_the_four_fields(self) -> None:
        # R27: B, R and C for the sum, and min_vram where the entry runs on the GPU (D50)
        models = json.loads(MANIFEST.read_text(encoding="utf-8"))["models"]
        for entry in models:
            if entry["use"] in ("optional", "embedding", "reranker"):
                continue
            with self.subTest(name=entry["name"]):
                for field in ("min_ram", "window_ram", "checkpoint_ram"):
                    self.assertTrue(_is_bytes(entry[field]), (field, entry[field]))
                on_gpu = "gpu" in entry["device"].values()
                self.assertEqual(entry["min_vram"] is not None, on_gpu)

    def test_the_optional_entry_carries_no_memory_figure(self) -> None:
        # R27 f: qwen3-32b was not measured at its own window
        (entry,) = [
            m for m in json.loads(MANIFEST.read_text())["models"] if m["name"] == "qwen3-32b"
        ]
        for field in ("min_ram", "min_vram", "window_ram", "checkpoint_ram"):
            self.assertIsNone(entry[field], field)


if __name__ == "__main__":
    unittest.main()
