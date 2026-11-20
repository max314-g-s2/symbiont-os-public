"""Downloads by size and sha256, resumable (phases 04 and 05; D7: the standard library only).

A file is fetched to ``<target>.part`` beside its target and moved into place in one step once its
size and sha256 equal the pinned ones:

- a partial file is hashed as far as it goes, then resumed with ``Range: bytes=<have>-``;
- 206 with the matching ``Content-Range`` is appended; 200 where 206 was asked for means the
  server sent the whole file, so the partial file is dropped and the file starts again from zero
  (status line 1m of the T02 thread's packet); so does a partial file longer than the size;
- a read that yields nothing for the read timeout, a reset or an early end is retried with resume;
  after ``retries`` attempts in a row without a new byte the download stops and the partial file
  is kept; an HTTP error status stops at once;
- at the size, the sha256 of the whole file decides: a difference removes the file and raises
  :class:`DownloadError` with kind ``mismatch``.

Waits use the injected ``sleep`` and ``monotonic`` (D62); requests go through the injected
``urlopen`` (``Host.urlopen``), so tests serve the bytes from inside the test process.
"""

from __future__ import annotations

import hashlib
import http.client
import os
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

CHUNK = 1 << 20
PROGRESS_EVERY_S = 10.0
_CONTENT_RANGE = re.compile(r"bytes (\d+)-(\d+)/(\d+|\*)")
_NETWORK_ERRORS = (urllib.error.URLError, OSError, http.client.HTTPException)


class DownloadError(Exception):
    """kind: ``mismatch`` (size or sha256), ``http`` (an error status) or ``network``."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


@dataclass
class Result:
    path: Path
    fetched_bytes: int = 0
    resumed_from: int | None = None
    restarted: bool = False
    attempts: int = 0
    events: list[str] = field(default_factory=list)


def partial_path(target: Path) -> Path:
    return target.with_name(target.name + ".part")


def sha256_file(path: Path, chunk: int = CHUNK) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            digest.update(block)
    return digest.hexdigest()


def _fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _status(resp: Any) -> int:
    return int(getattr(resp, "status", None) or resp.getcode())


def fetch(
    url: str,
    target: Path,
    size: int,
    sha256: str,
    *,
    urlopen: Callable[..., Any],
    sleep: Callable[[float], None],
    monotonic: Callable[[], float],
    read_timeout: float,
    retries: int,
    retry_wait: float,
    progress: Callable[[int, int, dict[str, Any]], None] | None = None,
    chunk: int = CHUNK,
) -> Result:
    """Fetch ``url`` into ``target`` (see the module's docstring)."""
    part = partial_path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    result = Result(path=target)
    hasher = hashlib.sha256()
    have = 0
    if part.exists():
        have = part.stat().st_size
        if have > size:
            part.unlink()
            have = 0
            result.events.append("partial file longer than the size: started again")
        elif have:
            with open(part, "rb") as f:
                while block := f.read(chunk):
                    hasher.update(block)
            result.resumed_from = have
    failures = 0
    last_report = monotonic() - PROGRESS_EVERY_S
    info: dict[str, Any] = {}
    if result.resumed_from:
        info["resumed_from"] = result.resumed_from

    def report(force: bool = False) -> None:
        nonlocal last_report
        now = monotonic()
        if progress is not None and (force or now - last_report >= PROGRESS_EVERY_S):
            last_report = now
            progress(have, size, dict(info))

    def restart(reason: str) -> None:
        nonlocal have, hasher
        part.unlink(missing_ok=True)
        have = 0
        hasher = hashlib.sha256()
        result.restarted = True
        info["restarted"] = True
        result.events.append(reason)

    def failed(progressed: bool, why: str) -> None:
        nonlocal failures
        failures = 0 if progressed else failures + 1
        result.events.append(why)
        if failures >= retries:
            raise DownloadError(
                "network",
                f"{failures} attempts in a row without a new byte ({why}); "
                f"{have} of {size} bytes kept in {part.name}",
            )
        sleep(retry_wait)

    report(force=True)
    while have < size:
        result.attempts += 1
        headers = {"Range": f"bytes={have}-"} if have else {}
        request = urllib.request.Request(url, headers=headers)  # noqa: S310 - https of the pin
        try:
            resp = urlopen(request, timeout=read_timeout)
        except urllib.error.HTTPError as exc:
            if exc.code == 416 and have:
                restart("the server refused the range (416): started again")
                failed(False, "range refused")
                continue
            raise DownloadError("http", f"the server answered {exc.code}") from exc
        except _NETWORK_ERRORS as exc:
            failed(False, f"no answer: {type(exc).__name__}")
            continue
        progressed = False
        try:
            with resp:
                status = _status(resp)
                if have and status == 200:
                    restart("a range request answered with the whole file (200): started again")
                elif have and status == 206:
                    m = _CONTENT_RANGE.fullmatch(resp.headers.get("Content-Range", "") or "")
                    if m is None or int(m.group(1)) != have:
                        restart("a range answered from another offset: started again")
                        continue
                elif status not in (200, 206):
                    raise DownloadError("http", f"the server answered {status}")
                with open(part, "ab" if have else "wb") as out:
                    try:
                        while True:
                            block = resp.read(chunk)
                            if not block:
                                break
                            if have + len(block) > size:
                                out.close()
                                part.unlink(missing_ok=True)
                                raise DownloadError(
                                    "mismatch", f"more bytes than the pinned size {size}"
                                )
                            out.write(block)
                            hasher.update(block)
                            have += len(block)
                            result.fetched_bytes += len(block)
                            progressed = True
                            report()
                    finally:
                        if not out.closed:
                            out.flush()
                            os.fsync(out.fileno())
        except DownloadError:
            raise
        except _NETWORK_ERRORS as exc:
            failed(progressed, f"cut after {have} bytes: {type(exc).__name__}")
            continue
        if have < size:
            failed(progressed, f"the answer ended at {have} of {size} bytes")
    report(force=True)
    digest = hasher.hexdigest()
    if digest != sha256:
        part.unlink(missing_ok=True)
        raise DownloadError(
            "mismatch", f"sha256 {digest} differs from the pinned {sha256}; the file was removed"
        )
    os.replace(part, target)
    _fsync_dir(target.parent)
    return result
