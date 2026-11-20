"""The manifest reader (T04): the selection of D71 and the places of D50. No network."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from symbiont_install import manifest

DEFAULT = ["fast", "fast-vision", "deep", "deep-moe", "embed", "rerank"]


class SelectTest(unittest.TestCase):
    def setUp(self) -> None:
        self.entries = manifest.load()

    def test_empty_selection_is_the_default_lineup(self) -> None:
        chosen = manifest.select(self.entries, [])
        self.assertEqual(manifest.names(chosen), DEFAULT)
        # row model_tier_bytes: 119230212864 bytes for the default lineup
        self.assertEqual(manifest.total_bytes(chosen), 119230212864)

    def test_a_named_list_selects_exactly_those_in_manifest_order(self) -> None:
        chosen = manifest.select(self.entries, ["rerank", "fast", "qwen3-32b"])
        self.assertEqual(manifest.names(chosen), ["fast", "rerank", "qwen3-32b"])

    def test_a_repeated_name_selects_its_entry_once(self) -> None:
        chosen = manifest.select(self.entries, ["deep", "embed", "deep"])
        self.assertEqual(manifest.names(chosen), ["deep", "embed"])

    def test_an_unknown_name_is_refused(self) -> None:
        with self.assertRaises(manifest.ManifestError) as ctx:
            manifest.select(self.entries, ["fast", "nope"])
        self.assertIn("nope", str(ctx.exception))
        self.assertEqual(manifest.unknown(self.entries, ["nope", "fast", "nope"]), ["nope"])

    def test_roles(self) -> None:
        roles = {e.name: e.role for e in self.entries}
        self.assertEqual(roles["embed"], "embed")
        self.assertEqual(roles["rerank"], "rerank")
        for name in ("fast", "fast-vision", "deep", "deep-moe", "qwen3-32b"):
            self.assertEqual(roles[name], "chat")


class PlaceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.by_name = {e.name: e for e in manifest.load()}

    def test_vulkan_places_of_d50(self) -> None:
        places = {n: manifest.place(e, "vulkan") for n, e in self.by_name.items()}
        self.assertEqual(
            places,
            {
                "fast": "gpu",
                "fast-vision": "cpu",
                "deep": "gpu",
                "deep-moe": "cpu",
                "embed": "cpu",
                "rerank": "cpu",
                "qwen3-32b": "cpu",
            },
        )

    def test_the_cpu_backend_puts_every_entry_on_the_cpu(self) -> None:
        for entry in self.by_name.values():
            self.assertEqual(manifest.place(entry, "cpu"), "cpu")

    def test_an_entry_without_a_key_for_the_backend_is_on_the_cpu(self) -> None:
        # D71: "every model not checked on that backend"
        self.assertEqual(manifest.place(self.by_name["fast"], "cuda"), "cpu")


class LoadTest(unittest.TestCase):
    def test_a_manifest_of_another_shape_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "models.json"
            shapes = ({"schema_version": 2, "models": []}, {"schema_version": 1, "models": [{}]})
            for data in shapes:
                path.write_text(json.dumps(data))
                with self.subTest(data=data), self.assertRaises(manifest.ManifestError):
                    manifest.load(path)


if __name__ == "__main__":
    unittest.main()
