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
                for field in ("min_ram", "min_vram"):
                    value = entry[field]
                    self.assertTrue(value is None or _is_bytes(value), (field, value))
                if entry["min_ram"] is not None and entry["min_vram"] is not None:
                    self.assertGreaterEqual(entry["min_ram"], entry["min_vram"])
                self.assertIn(entry["use"], USES)
                device = entry["device"]
                self.assertIsInstance(device, dict)
                self.assertLessEqual(set(device), DEVICE_BACKENDS)
                for place in device.values():
                    self.assertIn(place, DEVICE_PLACES)


if __name__ == "__main__":
    unittest.main()
