"""The model manifest ``models.json``: reading, the selection of D71 and the places of D50.

The manifest is frozen (D51): this module reads it and never writes it. Each entry names its file,
its url at a fixed revision, its sha256 and size in bytes, its ``use`` and, per backend, whether
it runs on the GPU or the CPU (``device``, D50). The memory fields (D104, D112; the T06a plan's
4.4 and R27): ``min_ram`` (B), ``window_ram`` (R), ``checkpoint_ram`` (C, chat entries only) and
``min_vram``; null where nothing was measured, and a selected entry with a null field of the sum
stops phase 05 before any load (``memory.null_fields``).

- :func:`select`: an empty selection is the default lineup, every entry whose ``use`` is not
  ``optional``; a selection that names entries is exactly those, each once, in manifest order
  (D71). A name the manifest does not hold is a config error, which the loader raises
  (``config.py``) before any phase runs.
- :func:`place`: ``gpu`` or ``cpu`` for the box's backend: every entry is on the CPU with the
  ``cpu`` backend, and an entry whose ``device`` has no key for the backend is on the CPU too
  ("every model not checked on that backend", D50, D71).
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MANIFEST_PATH = Path(__file__).resolve().parent / "models.json"
SCHEMA_VERSION = 1
OPTIONAL = "optional"
# ``use`` -> the engine process that serves the entry (D69 item 1).
ROLE_OF_USE = {
    "fast": "chat",
    "fast-vision": "chat",
    "deep": "chat",
    "deep-moe": "chat",
    "optional": "chat",
    "embedding": "embed",
    "reranker": "rerank",
}
PLACES = ("gpu", "cpu")
MEMORY_FIELDS = ("min_ram", "min_vram", "window_ram", "checkpoint_ram")


class ManifestError(ValueError):
    """models.json cannot be read or does not have the frozen shape."""


@dataclass(frozen=True)
class Entry:
    name: str
    file: str
    url: str
    sha256: str
    size: int
    min_ram: int | None
    min_vram: int | None
    use: str
    licence: str
    device: dict[str, str] = field(default_factory=dict, hash=False)
    window_ram: int | None = None
    checkpoint_ram: int | None = None

    @property
    def role(self) -> str:
        """``chat`` (the router), ``embed`` or ``rerank`` (a server of its own)."""
        return ROLE_OF_USE[self.use]


def _entry(raw: Any) -> Entry:
    try:
        entry = Entry(
            name=raw["name"],
            file=raw["file"],
            url=raw["url"],
            sha256=raw["sha256"],
            size=raw["size"],
            min_ram=raw["min_ram"],
            min_vram=raw["min_vram"],
            use=raw["use"],
            licence=raw["licence"],
            device=dict(raw["device"]),
            window_ram=raw["window_ram"],
            checkpoint_ram=raw["checkpoint_ram"],
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ManifestError(f"a manifest entry lacks a field or has the wrong type: {exc}") from exc
    for name in MEMORY_FIELDS:
        value = getattr(entry, name)
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, int) or value < 0
        ):
            raise ManifestError(f"entry {entry.name!r}: {name} must be null or a count of bytes")
    if entry.use not in ROLE_OF_USE:
        raise ManifestError(f"entry {entry.name!r}: unknown use {entry.use!r}")
    if any(place not in PLACES for place in entry.device.values()):
        raise ManifestError(f"entry {entry.name!r}: a device place is not gpu or cpu")
    if isinstance(entry.size, bool) or not isinstance(entry.size, int) or entry.size <= 0:
        raise ManifestError(f"entry {entry.name!r}: size must be a positive number of bytes")
    return entry


def load(path: Path | str = MANIFEST_PATH) -> tuple[Entry, ...]:
    """Every entry of the manifest, in its order."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ManifestError(f"cannot read the model manifest {path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
        raise ManifestError(f"the model manifest {path} is not schema_version {SCHEMA_VERSION}")
    entries = tuple(_entry(raw) for raw in data.get("models") or [])
    names = [e.name for e in entries]
    if len(names) != len(set(names)):
        raise ManifestError("the model manifest names an entry twice")
    return entries


def names(entries: Iterable[Entry]) -> list[str]:
    return [e.name for e in entries]


def unknown(entries: Sequence[Entry], wanted: Iterable[str]) -> list[str]:
    """The names of ``wanted`` that the manifest does not hold, in the order given."""
    known = set(names(entries))
    return list(dict.fromkeys(w for w in wanted if w not in known))


def select(entries: Sequence[Entry], wanted: Iterable[str] = ()) -> list[Entry]:
    """D71: the default lineup for an empty selection, else exactly the named entries."""
    wanted = list(wanted)
    missing = unknown(entries, wanted)
    if missing:
        raise ManifestError(f"not in the model manifest: {', '.join(missing)}")
    if not wanted:
        return [e for e in entries if e.use != OPTIONAL]
    chosen = set(wanted)
    return [e for e in entries if e.name in chosen]


def place(entry: Entry, backend: str) -> str:
    """``gpu`` or ``cpu`` for ``entry`` on ``backend`` (D50, D71)."""
    if backend == "cpu":
        return "cpu"
    return entry.device.get(backend, "cpu")


def total_bytes(entries: Iterable[Entry]) -> int:
    return sum(e.size for e in entries)


def by_role(entries: Iterable[Entry], role: str) -> list[Entry]:
    return [e for e in entries if e.role == role]
