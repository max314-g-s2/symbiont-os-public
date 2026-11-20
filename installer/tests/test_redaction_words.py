"""Whole-word masks of the Redactor and the two forms of the Wi-Fi values (T03 review, R7 c)."""

from __future__ import annotations

import copy
import unittest

from symbiont_install.config import parse_config
from symbiont_install.progress import Redactor
from tests.test_config import MINIMAL


class WordsTest(unittest.TestCase):
    def test_a_short_name_inside_a_longer_word_stays(self) -> None:
        redact = Redactor(words=["lab"])
        self.assertEqual(
            redact("joined lab; labels stay, collaboration too"),
            "joined [redacted]; labels stay, collaboration too",
        )

    def test_secrets_are_masked_anywhere(self) -> None:
        self.assertEqual(Redactor(["abc"])("xabcx"), "x[redacted]x")

    def test_config_gives_raw_and_yaml_forms(self) -> None:
        data = copy.deepcopy(MINIMAL)
        data["wifi"] = {"ssid": 'Net "A"', "psk": 'pw "with" quotes'}
        cfg = parse_config(data)
        self.assertIn('pw "with" quotes', cfg.secrets())
        self.assertIn('pw \\"with\\" quotes', cfg.secrets())
        self.assertEqual(cfg.redacted_words(), ['Net "A"', 'Net \\"A\\"'])
        redact = Redactor(cfg.secrets(), words=cfg.redacted_words())
        out = redact('ssid "Net \\"A\\"" psk "pw \\"with\\" quotes" and Net "A"')
        self.assertNotIn("Net", out)
        self.assertNotIn("with", out)

    def test_no_wifi_no_words(self) -> None:
        self.assertEqual(parse_config(MINIMAL).redacted_words(), [])


if __name__ == "__main__":
    unittest.main()
