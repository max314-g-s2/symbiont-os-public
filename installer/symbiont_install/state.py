"""Installer state: ``state.json`` and the install lock (Plan Section 6, rules 1 and 4).

``state.json`` records, per phase id: status (running, done, failed), start and finish time, the
number of attempts and, after a failure, the failing step, the error message and the last 50 log
lines. ``--resume`` uses it to skip phases already done, and the Companion shows it after a
reconnect.

Writes are atomic (temporary file in the same directory, fsync, ``os.replace``, directory fsync)
with mode 600, so a power cut or an SSH drop never leaves a half-written file (G17, G36). A file
that cannot be parsed is reported, never silently replaced.

``install.lock`` is a separate file that is never replaced. An exclusive, non-blocking ``flock``
on it keeps two installer runs from overlapping, e.g. when the Companion reconnects and starts
``--resume`` while the first run is still alive. This is the same locking pattern the audit logger
needs (G18).
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import tempfile
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from symbiont_install import defaults
from symbiont_install.progress import utc_timestamp

SCHEMA_VERSION = 1


def atomic_write_text(path: Path, text: str, mode: int = 0o600) -> None:
    """Write ``text`` to ``path`` so that readers see the old or the new file, never a mix.

    Temporary file in the same directory, fsync, ``os.replace``, then fsync of the directory.
    The file gets ``mode`` before any byte is written.
    """
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp_name)
        raise
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


class StateError(Exception):
    """Base class for state file problems."""


class StateCorrupt(StateError):
    """``state.json`` exists but cannot be used; it is left untouched for inspection."""


class StateLocked(StateError):
    """Another installer run holds the install lock."""


class StateStore:
    def __init__(self, state_dir: Path | str, clock: Callable[[], datetime] | None = None) -> None:
        self.dir = Path(state_dir)
        self.path = self.dir / defaults.STATE_FILE
        self.lock_path = self.dir / defaults.LOCK_FILE
        self._clock = clock or (lambda: datetime.now(UTC))

    # --- directory and lock ------------------------------------------------------------------

    def ensure_dir(self) -> None:
        """Create the state directory with mode 700, tightening an existing one."""
        self.dir.mkdir(parents=True, exist_ok=True, mode=defaults.STATE_DIR_MODE)
        os.chmod(self.dir, defaults.STATE_DIR_MODE)

    @contextlib.contextmanager
    def lock(self) -> Iterator[None]:
        """Hold the exclusive install lock for the duration of the block."""
        fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                holder = os.pread(fd, 64, 0).decode("ascii", "replace").strip() or "unknown"
                raise StateLocked(
                    f"another installer run holds {self.lock_path} (pid {holder})"
                ) from None
            os.ftruncate(fd, 0)
            os.pwrite(fd, f"{os.getpid()}\n".encode("ascii"), 0)
            try:
                yield
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    # --- reading and writing -----------------------------------------------------------------

    def load(self) -> dict[str, Any]:
        try:
            raw = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {"schema_version": SCHEMA_VERSION, "phases": {}}
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise StateCorrupt(
                f"{self.path} is not valid JSON ({exc}); inspect or remove it"
            ) from exc
        if not isinstance(data, dict) or not isinstance(data.get("phases"), dict):
            raise StateCorrupt(f"{self.path} has no 'phases' object; inspect or remove it")
        if data.get("schema_version") != SCHEMA_VERSION:
            raise StateCorrupt(
                f"{self.path} has schema_version {data.get('schema_version')!r}, "
                f"this installer understands {SCHEMA_VERSION}"
            )
        return data

    def save(self, data: dict[str, Any]) -> None:
        self.ensure_dir()
        atomic_write_text(self.path, json.dumps(data, indent=2, sort_keys=True) + "\n")

    # --- per-phase records -------------------------------------------------------------------

    def phase(self, phase_id: str) -> dict[str, Any] | None:
        return self.load()["phases"].get(phase_id)

    def is_done(self, phase_id: str) -> bool:
        entry = self.phase(phase_id)
        return entry is not None and entry.get("status") == "done"

    def mark_running(self, phase_id: str) -> None:
        data = self.load()
        entry = data["phases"].setdefault(phase_id, {"attempts": 0})
        entry.update(
            status="running",
            started=self._now(),
            finished=None,
            failed_step=None,
            message=None,
            log_tail=[],
            attempts=int(entry.get("attempts", 0)) + 1,
        )
        self.save(data)

    def mark_done(self, phase_id: str, message: str | None = None) -> None:
        self._finish(phase_id, status="done", failed_step=None, message=message, log_tail=[])

    def mark_failed(
        self, phase_id: str, step: str | None, message: str, log_tail: list[str]
    ) -> None:
        tail = list(log_tail)[-defaults.LOG_TAIL_LINES :]
        self._finish(phase_id, status="failed", failed_step=step, message=message, log_tail=tail)

    def _finish(self, phase_id: str, **fields: Any) -> None:
        data = self.load()
        entry = data["phases"].setdefault(phase_id, {"attempts": 0, "started": None})
        entry.update(finished=self._now(), **fields)
        self.save(data)

    def _now(self) -> str:
        return utc_timestamp(self._clock())
