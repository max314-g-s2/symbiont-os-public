"""Subprocess runner (Plan Section 6, rule 5; gotchas G15, G16, G17).

Every external command goes through :meth:`Runner.run`:

- argv lists only, never ``shell=True``: no word splitting and no redirection under sudo (G17).
- A non-zero exit never raises. The caller decides which codes mean success (``ok_codes``),
  because tools such as ``smartctl`` return bit flags on healthy systems and ``grep`` returns 1
  for "no match" (G15, G16). :meth:`CommandResult.check_ok` raises only when asked to.
- ``LC_ALL=C`` is added to a copy of the environment, so the output that ``hw.py`` parses does
  not depend on the box's locale. PATH and the rest of the environment are kept.
- stdin is ``/dev/null`` unless input is given, so a command that wants to prompt fails instead
  of hanging on the SSH channel (G37).
- The command runs in its own session; on timeout the whole process group is killed.
- Output is decoded as UTF-8 with replacement characters, and the command line, its output and its
  exit code go to the redacted log tail that ``state.json`` keeps on failure.
"""

from __future__ import annotations

import contextlib
import os
import shlex
import shutil
import signal
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from symbiont_install.progress import LogTail, Redactor


class CommandError(Exception):
    """Base class for runner errors."""


class CommandNotFound(CommandError):
    def __init__(self, program: str) -> None:
        super().__init__(f"command not found: {program}")
        self.program = program


class CommandTimeout(CommandError):
    def __init__(self, argv: tuple[str, ...], timeout: float) -> None:
        super().__init__(f"timed out after {timeout:g}s: {shlex.join(argv)}")
        self.argv = argv
        self.timeout = timeout


class CommandFailed(CommandError):
    def __init__(self, result: CommandResult) -> None:
        detail = result.stderr.strip().splitlines()[-1:] or result.stdout.strip().splitlines()[-1:]
        suffix = f": {detail[0]}" if detail else ""
        super().__init__(f"exit {result.returncode}: {shlex.join(result.argv)}{suffix}")
        self.result = result


@dataclass(frozen=True)
class CommandResult:
    argv: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str
    ok_codes: tuple[int, ...] = (0,)

    @property
    def ok(self) -> bool:
        return self.returncode in self.ok_codes

    def check_ok(self) -> CommandResult:
        """Return self if the exit code is in ``ok_codes``; raise :class:`CommandFailed` if not."""
        if not self.ok:
            raise CommandFailed(self)
        return self


class Runner:
    def __init__(self, log_tail: LogTail | None = None, redactor: Redactor | None = None) -> None:
        self._redact = redactor or Redactor()
        self._log_tail = log_tail

    def which(self, program: str) -> str | None:
        return shutil.which(program)

    def run(
        self,
        argv: Sequence[str],
        *,
        timeout: float = 60.0,
        ok_codes: Sequence[int] = (0,),
        input_text: str | None = None,
        env: Mapping[str, str] | None = None,
    ) -> CommandResult:
        args = tuple(str(a) for a in argv)
        if not args:
            raise ValueError("empty argv")
        full_env = dict(os.environ)
        full_env.update(env or {})
        full_env["LC_ALL"] = "C"
        self._log(f"$ {shlex.join(args)}")
        try:
            proc = subprocess.Popen(
                args,
                stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=full_env,
                start_new_session=True,
            )
        except FileNotFoundError:
            self._log(f"command not found: {args[0]}")
            raise CommandNotFound(args[0]) from None
        stdin_bytes = input_text.encode("utf-8") if input_text is not None else None
        try:
            out, err = proc.communicate(input=stdin_bytes, timeout=timeout)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
            self._log(f"timed out after {timeout:g}s")
            raise CommandTimeout(args, timeout) from None
        result = CommandResult(
            argv=args,
            returncode=proc.returncode,
            stdout=out.decode("utf-8", errors="replace"),
            stderr=err.decode("utf-8", errors="replace"),
            ok_codes=tuple(ok_codes),
        )
        self._log(result.stdout)
        self._log(result.stderr)
        self._log(f"exit {result.returncode}")
        return result

    def _log(self, text: str) -> None:
        if self._log_tail is not None and text:
            self._log_tail.add(self._redact(text))
