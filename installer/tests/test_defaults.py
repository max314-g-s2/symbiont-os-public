"""The two product defaults of D54 (acceptance item 7 of T03), set anew by D112 and D120 (T06a)."""

from __future__ import annotations

import unittest

from symbiont_install import defaults
from symbiont_install.config import parse_config
from tests.test_config import MINIMAL


class D54Test(unittest.TestCase):
    def test_ram_floor_is_the_sum_of_r27_e(self) -> None:
        # T06a, R27 e: V + S + H + deep-moe's B + R + C, with the values of D120 (R58)
        self.assertEqual(defaults.MIN_RAM_BYTES, 9737928704 + 6042971680 + 1898258432 + 69538400448)
        self.assertEqual(defaults.MIN_RAM_BYTES, 87217559264)

    def test_vm_ram_default_is_4_gib(self) -> None:
        self.assertEqual(defaults.VM_RAM_GB, 4)
        self.assertEqual(parse_config(MINIMAL).vm_ram_gb, 4)


if __name__ == "__main__":
    unittest.main()
