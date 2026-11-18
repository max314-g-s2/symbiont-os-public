"""scripts/check-compose.py: the CI step that validates rendered compose templates."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check-compose.py"
spec = importlib.util.spec_from_file_location("check_compose", SCRIPT)
check_compose = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_compose)


def run(*args: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = check_compose.main(list(args))
    return code, out.getvalue()


class CheckComposeTest(unittest.TestCase):
    def test_self_test_template_is_found_and_renders(self) -> None:
        names = [p.name for p in check_compose.find_templates()]
        self.assertIn("selftest.yml.tmpl", names)
        code, out = run("--render-only")
        self.assertEqual(code, 0, out)
        self.assertIn("selftest.yml.tmpl (rendered only)", out)

    def test_template_with_a_missing_dummy_value_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            compose = Path(tmp) / "compose"
            compose.mkdir()
            (compose / "broken.yml.tmpl").write_text("services:\n  x:\n    image: {{ nope }}\n")
            with (
                mock.patch.object(check_compose, "TEMPLATE_ROOTS", (Path(tmp),)),
                mock.patch.object(check_compose, "REPO", Path(tmp)),
            ):
                code, out = run("--render-only")
        self.assertEqual(code, 1)
        self.assertIn("missing values: nope", out)

    def test_no_templates_passes_with_a_notice(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(check_compose, "TEMPLATE_ROOTS", (Path(tmp),)),
        ):
            code, out = run("--render-only")
        self.assertEqual(code, 0)
        self.assertIn("nothing to check", out)


if __name__ == "__main__":
    unittest.main()
