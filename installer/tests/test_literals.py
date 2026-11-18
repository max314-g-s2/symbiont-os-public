"""Guard against machine-specific literals in code (CLAUDE.md non-negotiable, gotcha G14).

Interface names, addresses and home paths must come from config.json, from detection or from
defaults.py. This test scans the code that ships to the box and fails on the patterns that the
reference build hardcoded.
"""

from __future__ import annotations

import re
import tomllib
import unittest
from pathlib import Path

import symbiont_install

REPO = Path(__file__).resolve().parents[2]
SCANNED = [
    REPO / "installer" / "symbiont_install",
    REPO / "verify",
    REPO / "console" / "api",
    REPO / "scripts",
]
ALLOWED = {REPO / "installer" / "symbiont_install" / "defaults.py"}
SUFFIXES = {".py", ".sh", ".tmpl", ".json"}

FORBIDDEN = {
    "predictable PCI interface name": re.compile(r"\benp\d+s\d+(f\d+)?\b"),
    "MAC-based Wi-Fi interface name": re.compile(r"\bwlx[0-9a-f]{12}\b"),
    "default LAN subnet address": re.compile(r"\b10\.10\.10\.\d"),
    "VM subnet address": re.compile(r"\b192\.168\.(100|200)\.\d"),
    "home directory path": re.compile(r"/home/[a-z_][a-z0-9_-]*"),
}


def scanned_files() -> list[Path]:
    files = []
    for root in SCANNED:
        if root.is_dir():
            files.extend(p for p in root.rglob("*") if p.suffix in SUFFIXES and p.is_file())
    return [f for f in files if f not in ALLOWED]


class LiteralGuardTest(unittest.TestCase):
    def test_no_machine_literals_outside_defaults(self) -> None:
        hits = []
        for path in scanned_files():
            text = path.read_text(encoding="utf-8")
            for lineno, line in enumerate(text.splitlines(), start=1):
                for label, pattern in FORBIDDEN.items():
                    if pattern.search(line):
                        hits.append(f"{path.relative_to(REPO)}:{lineno}: {label}: {line.strip()}")
        self.assertEqual(hits, [], "machine-specific literals found:\n" + "\n".join(hits))

    def test_guard_patterns_match_reference_build_values(self) -> None:
        # The patterns must catch the values the reference build actually hardcoded.
        samples = ["enp170s0", "wlx00005e005301", "10.10.10.1", "192.168.100.1", "/home/someone"]
        for sample in samples:
            self.assertTrue(
                any(p.search(sample) for p in FORBIDDEN.values()), f"not caught: {sample}"
            )

    def test_scan_covers_the_installer(self) -> None:
        self.assertIn(REPO / "installer" / "symbiont_install" / "__init__.py", set(scanned_files()))


class VersionTest(unittest.TestCase):
    def test_pyproject_version_matches_package(self) -> None:
        with open(REPO / "installer" / "pyproject.toml", "rb") as f:
            project = tomllib.load(f)["project"]
        self.assertEqual(project["version"], symbiont_install.__version__)


if __name__ == "__main__":
    unittest.main()
