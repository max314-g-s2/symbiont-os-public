from __future__ import annotations

import os
import sys
import time
import unittest
from unittest import mock

from symbiont_install.proc import (
    CommandFailed,
    CommandNotFound,
    CommandTimeout,
    Runner,
)
from symbiont_install.progress import LogTail, Redactor

PY = sys.executable


def py(code: str) -> list[str]:
    return [PY, "-I", "-c", code]


class RunnerTest(unittest.TestCase):
    def test_non_zero_exit_is_returned_not_raised(self) -> None:
        result = Runner().run(py("import sys; print('out'); sys.exit(3)"))
        self.assertEqual(result.returncode, 3)
        self.assertFalse(result.ok)
        self.assertEqual(result.stdout, "out\n")

    def test_ok_codes_accept_bitmask_style_exits(self) -> None:
        # G15: smartctl-style tools return non-zero codes on healthy systems.
        result = Runner().run(py("import sys; sys.exit(4)"), ok_codes=(0, 4))
        self.assertTrue(result.ok)
        self.assertIs(result.check_ok(), result)

    def test_check_ok_raises_with_last_stderr_line(self) -> None:
        result = Runner().run(py("import sys; sys.stderr.write('a\\nboom\\n'); sys.exit(2)"))
        with self.assertRaises(CommandFailed) as ctx:
            result.check_ok()
        self.assertIn("exit 2", str(ctx.exception))
        self.assertIn("boom", str(ctx.exception))

    def test_stderr_and_invalid_utf8_are_captured(self) -> None:
        code = "import sys; sys.stdout.buffer.write(b'caf\\xe9'); sys.stderr.write('warn')"
        result = Runner().run(py(code))
        self.assertEqual(result.stdout, "caf\ufffd")
        self.assertEqual(result.stderr, "warn")

    def test_environment_is_copied_with_c_locale(self) -> None:
        code = "import os; e = os.environ; print(e['LC_ALL'], e['EXTRA'], bool(e.get('PATH')))"
        with mock.patch.dict(os.environ, {"LC_ALL": "de_DE.UTF-8"}):
            result = Runner().run(py(code), env={"EXTRA": "x y"})
        self.assertEqual(result.stdout.split(), ["C", "x", "y", "True"])

    def test_stdin_is_devnull_unless_input_given(self) -> None:
        reader = py("import sys; print(repr(sys.stdin.read()))")
        self.assertEqual(Runner().run(reader, timeout=10).stdout.strip(), "''")
        given = Runner().run(reader, input_text="Gödel\n", timeout=10)
        self.assertEqual(given.stdout.strip(), repr("Gödel\n"))

    def test_timeout_kills_and_raises(self) -> None:
        start = time.monotonic()
        with self.assertRaises(CommandTimeout):
            Runner().run(py("import time; time.sleep(30)"), timeout=0.5)
        self.assertLess(time.monotonic() - start, 10)

    def test_missing_program_raises_command_not_found(self) -> None:
        with self.assertRaises(CommandNotFound) as ctx:
            Runner().run(["symbiont-no-such-program-xyz"])
        self.assertEqual(ctx.exception.program, "symbiont-no-such-program-xyz")

    def test_empty_argv_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            Runner().run([])

    def test_command_output_and_exit_go_to_redacted_log_tail(self) -> None:
        redactor = Redactor(["s3cr3t-value"])
        tail = LogTail(redactor=redactor)
        Runner(log_tail=tail, redactor=redactor).run(py("print('token s3cr3t-value')"))
        lines = tail.lines()
        self.assertTrue(lines[0].startswith("$ "))
        self.assertIn("token [redacted]", lines)
        self.assertEqual(lines[-1], "exit 0")
        self.assertNotIn("s3cr3t-value", "\n".join(lines))


if __name__ == "__main__":
    unittest.main()
