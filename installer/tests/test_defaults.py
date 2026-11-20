"""The two product defaults of D54 (acceptance item 7 of T03)."""

from __future__ import annotations

import unittest

from symbiont_install import defaults
from symbiont_install.config import parse_config
from tests.test_config import MINIMAL


class D54Test(unittest.TestCase):
    def test_ram_floor_is_89_gib(self) -> None:
        self.assertEqual(defaults.MIN_RAM_BYTES, 89 * 1024**3)
        self.assertEqual(defaults.MIN_RAM_BYTES, 95563022336)

    def test_vm_ram_default_is_12_gib(self) -> None:
        self.assertEqual(defaults.VM_RAM_GB, 12)
        self.assertEqual(parse_config(MINIMAL).vm_ram_gb, 12)


if __name__ == "__main__":
    unittest.main()
