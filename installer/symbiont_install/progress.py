"""JSON-lines progress for the Symbiont Companion (Plan Section 6, rule 3).

stdout carries nothing but progress events, one JSON object per line, so the Companion can parse
it over SSH. Human-readable diagnostics go to stderr. Every line is also appended to
``<state_dir>/progress.jsonl``, so a Companion that reconnects after an SSH drop can catch up
(gotcha G36).

Event fields:

``ts``
    UTC time, ISO 8601 with milliseconds and a ``Z`` suffix.
``phase``
    Phase id, e.g. ``"00_preflight"``.
``step``
    Step name within the phase, or ``null`` for events about the phase as a whole.
``status``
    One of :data:`STATUSES`.
``pct``
    Integer 0 to 100, or ``null`` when unknown.
``msg``
    Human-readable text.
``data``
    Optional JSON object; present only on events that carry a result (e.g. the preflight report).

Lines are ASCII-only (``ensure_ascii``): non-ASCII text survives as JSON escapes whatever the SSH
channel's encoding is (G38). Known secrets are masked in ``msg`` and ``data`` before anything is
written.
"""

from __future__ import annotations

import collections
import json
import os
import re
import sys
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import IO, Any

from symbiont_install import defaults

STATUSES = frozenset({"running", "done", "failed", "skipped", "warning", "waived"})


def utc_timestamp(now: datetime | None = None) -> str:
    """Return ``now`` (default: the current time) as ``YYYY-MM-DDTHH:MM:SS.mmmZ`` in UTC."""
    now = now or datetime.now(UTC)
    return now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class Redactor:
    """Masks known secret values (passwords, keys) in text before it is logged or emitted.

    ``secrets`` are masked wherever they occur. ``words`` (names such as a Wi-Fi network's) are
    masked as whole words only, because a short name can occur inside a longer word.
    """

    MASK = "[redacted]"

    def __init__(self, secrets: Iterable[str] = (), words: Iterable[str] = ()) -> None:
        self._secrets: list[str] = []
        self._words: list[str] = []
        self._word_re: re.Pattern[str] | None = None
        for secret in secrets:
            self.add(secret)
        for word in words:
            self.add_word(word)

    def add(self, secret: str) -> None:
        if secret and secret not in self._secrets:
            self._secrets.append(secret)
            # Longest first, so a secret that contains another is masked whole.
            self._secrets.sort(key=len, reverse=True)

    def add_word(self, word: str) -> None:
        if word and word not in self._words:
            self._words.append(word)
            self._words.sort(key=len, reverse=True)
            alternatives = "|".join(re.escape(w) for w in self._words)
            self._word_re = re.compile(rf"(?<![0-9A-Za-z_])(?:{alternatives})(?![0-9A-Za-z_])")

    def __call__(self, text: str) -> str:
        for secret in self._secrets:
            text = text.replace(secret, self.MASK)
        if self._word_re is not None:
            text = self._word_re.sub(self.MASK, text)
        return text

    def redact_obj(self, obj: Any) -> Any:
        """Return a copy of a JSON-like structure with every string redacted."""
        if isinstance(obj, str):
            return self(obj)
        if isinstance(obj, dict):
            return {self(str(k)): self.redact_obj(v) for k, v in obj.items()}
        if isinstance(obj, list | tuple):
            return [self.redact_obj(v) for v in obj]
        return obj


class LogTail:
    """The last N log lines of the running phase, kept for ``state.json`` on failure (rule 4)."""

    def __init__(self, maxlen: int = defaults.LOG_TAIL_LINES, redactor: Redactor | None = None):
        self._lines: collections.deque[str] = collections.deque(maxlen=maxlen)
        self._redact = redactor or Redactor()

    def add(self, text: str) -> None:
        for line in text.splitlines():
            self._lines.append(self._redact(line.rstrip()))

    def lines(self) -> list[str]:
        return list(self._lines)

    def clear(self) -> None:
        self._lines.clear()


class Emitter:
    """Writes progress events to stdout (or ``stream``) and to an optional tee file."""

    def __init__(
        self,
        stream: IO[str] | None = None,
        tee_path: Path | None = None,
        redactor: Redactor | None = None,
        log_tail: LogTail | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._stream: IO[str] | None = stream if stream is not None else sys.stdout
        self._redact = redactor or Redactor()
        self._log_tail = log_tail
        self._clock = clock or (lambda: datetime.now(UTC))
        self._tee: IO[str] | None = None
        if tee_path is not None:
            fd = os.open(tee_path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            self._tee = os.fdopen(fd, "a", encoding="ascii")
        self.stdout_lost = False

    def redact(self, text: str) -> str:
        """The emitter's redaction, for text that is stored elsewhere (``state.json``)."""
        return self._redact(text)

    def add_secret(self, secret: str) -> None:
        """Mask a secret learnt during the run (the engine's key, T04) from now on. The CLI hands
        the same redactor to the runner and the log tail, so they mask it too."""
        self._redact.add(secret)

    def emit(
        self,
        phase: str,
        step: str | None,
        status: str,
        *,
        pct: int | None = None,
        msg: str = "",
        data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if status not in STATUSES:
            raise ValueError(f"unknown progress status {status!r}")
        if pct is not None and (
            isinstance(pct, bool) or not isinstance(pct, int) or not 0 <= pct <= 100
        ):
            raise ValueError(f"pct must be an integer 0..100 or None, got {pct!r}")
        event: dict[str, Any] = {
            "ts": utc_timestamp(self._clock()),
            "phase": phase,
            "step": step,
            "status": status,
            "pct": pct,
            "msg": self._redact(msg),
        }
        if data is not None:
            event["data"] = self._redact.redact_obj(data)
        line = json.dumps(event, ensure_ascii=True, separators=(",", ":"), default=str)
        self._write_stream(line)
        if self._tee is not None:
            self._tee.write(line + "\n")
            self._tee.flush()
        if self._log_tail is not None:
            where = f"{phase}/{step}" if step else phase
            self._log_tail.add(f"{event['ts']} [{where}] {status}: {event['msg']}")
        return event

    def _write_stream(self, line: str) -> None:
        if self._stream is None:
            return
        try:
            self._stream.write(line + "\n")
            self._stream.flush()
        except (BrokenPipeError, ConnectionResetError, ValueError):
            # The SSH channel is gone (or stdout was closed). Keep going: the tee file still
            # records everything and the Companion re-attaches with --resume (G36).
            self._stream = None
            self.stdout_lost = True

    def close(self) -> None:
        if self._tee is not None:
            self._tee.close()
            self._tee = None
