"""The header of a GGUF model file, read as data: nothing in it is executed (T06a; D93).

The window of every model is the context length its own file states (D93): the entry
``<architecture>.context_length`` of the file's metadata, where ``<architecture>`` is the value of
``general.architecture``. Phase 05 reads it here after a file's download and hash, and the dev
driver's box side reads the other entries for stage 1's arithmetic of the context cache.

The format (version 2 and 3; the four chat files of the manifest are version 3): the magic
``GGUF``, a 32-bit version, a 64-bit count of tensors and one of metadata entries, then each entry
as a key (a 64-bit length and its bytes), a 32-bit type and a value; every number little-endian.
The reader stops at the end of the metadata and never reads the tensor data. The arrays of the
tokenizer (``tokenizer.*``, 248320 strings for the Fast model) are skipped element by element and
only their lengths are kept. No length of ours bounds a read: the file's own size does, and a
length that points past the end is a truncated header.
"""

from __future__ import annotations

import os
import struct
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, BinaryIO

MAGIC = b"GGUF"
VERSIONS = (2, 3)

# The value types of the format (gguf_type of ggml/include/gguf.h).
UINT8, INT8, UINT16, INT16, UINT32, INT32, FLOAT32, BOOL, STRING, ARRAY = range(10)
UINT64, INT64, FLOAT64 = 10, 11, 12
SCALARS = {
    UINT8: "<B",
    INT8: "<b",
    UINT16: "<H",
    INT16: "<h",
    UINT32: "<I",
    INT32: "<i",
    FLOAT32: "<f",
    BOOL: "<?",
    UINT64: "<Q",
    INT64: "<q",
    FLOAT64: "<d",
}
INTEGERS = {UINT8, INT8, UINT16, INT16, UINT32, INT32, UINT64, INT64}
# Arrays under these prefixes are skipped; only their length is kept.
SKIPPED_PREFIXES = ("tokenizer.",)


class HeaderError(ValueError):
    """The file is not a GGUF file, or its header ends early or lacks an entry."""


@dataclass(frozen=True)
class Array:
    """An array entry: its element type, its length and, unless skipped, its values."""

    element_type: int
    length: int
    values: tuple[Any, ...] | None = None


@dataclass(frozen=True)
class Header:
    version: int
    tensor_count: int
    metadata: Mapping[str, Any] = field(repr=False)
    metadata_end: int  # the byte after the last metadata entry

    @property
    def architecture(self) -> str:
        arch = self.metadata.get("general.architecture")
        if not isinstance(arch, str) or not arch:
            raise HeaderError("the header names no general.architecture")
        return arch

    def arch_value(self, name: str) -> Any:
        """``<architecture>.<name>``, or None where the header has no such entry."""
        return self.metadata.get(f"{self.architecture}.{name}")

    @property
    def context_length(self) -> int:
        """The window the model's own file states (D93)."""
        key = f"{self.architecture}.context_length"
        if key not in self.metadata:
            raise HeaderError(f"the header has no {key}")
        value = self.metadata[key]
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise HeaderError(f"{key} is not a positive integer")
        return value

    @property
    def vocabulary(self) -> int | None:
        tokens = self.metadata.get("tokenizer.ggml.tokens")
        return tokens.length if isinstance(tokens, Array) else None


class _Reader:
    def __init__(self, stream: BinaryIO, size: int) -> None:
        self.stream = stream
        self.size = size
        self.pos = 0

    def take(self, n: int, what: str) -> bytes:
        if n < 0 or self.pos + n > self.size:
            raise HeaderError(f"the header is truncated at byte {self.pos} ({what})")
        data = self.stream.read(n)
        if len(data) != n:
            raise HeaderError(f"the header is truncated at byte {self.pos} ({what})")
        self.pos += n
        return data

    def skip(self, n: int, what: str) -> None:
        if n < 0 or self.pos + n > self.size:
            raise HeaderError(f"the header is truncated at byte {self.pos} ({what})")
        self.stream.seek(n, os.SEEK_CUR)
        self.pos += n

    def number(self, fmt: str, what: str) -> Any:
        return struct.unpack(fmt, self.take(struct.calcsize(fmt), what))[0]

    def length(self, version: int, what: str) -> int:
        return self.number("<Q" if version >= 2 else "<I", what)

    def string(self, version: int, what: str) -> str:
        n = self.length(version, what)
        return self.take(n, what).decode("utf-8", "replace")

    def skip_string(self, version: int, what: str) -> None:
        self.skip(self.length(version, what), what)

    def value(self, kind: int, version: int, key: str) -> Any:
        if kind in SCALARS:
            return self.number(SCALARS[kind], key)
        if kind == STRING:
            return self.string(version, key)
        if kind == ARRAY:
            element = self.number("<I", key)
            n = self.length(version, key)
            keep = not key.startswith(SKIPPED_PREFIXES)
            if element in SCALARS:
                size = struct.calcsize(SCALARS[element])
                if not keep:
                    self.skip(n * size, key)
                    return Array(element, n)
                fmt = "<" + SCALARS[element][1] * n
                values = struct.unpack(fmt, self.take(n * size, key)) if n else ()
                return Array(element, n, tuple(values))
            if element == STRING:
                if not keep:
                    for _ in range(n):
                        self.skip_string(version, key)
                    return Array(element, n)
                return Array(element, n, tuple(self.string(version, key) for _ in range(n)))
            raise HeaderError(f"{key}: an array of element type {element} is not readable")
        raise HeaderError(f"{key}: unknown value type {kind}")


def parse(stream: BinaryIO, size: int) -> Header:
    """The header of a GGUF file of ``size`` bytes, read from the start of ``stream``."""
    r = _Reader(stream, size)
    if r.take(4, "magic") != MAGIC:
        raise HeaderError("not a GGUF file (no GGUF magic)")
    version = r.number("<I", "version")
    if version not in VERSIONS:
        raise HeaderError(f"GGUF version {version} is not read (versions {VERSIONS})")
    tensors = r.number("<Q", "tensor count")
    count = r.number("<Q", "metadata count")
    metadata: dict[str, Any] = {}
    for _ in range(count):
        key = r.string(version, "a key")
        kind = r.number("<I", key)
        metadata[key] = r.value(kind, version, key)
    return Header(version, tensors, metadata, r.pos)


def read(path: Path | str) -> Header:
    """The header of the file at ``path``."""
    with open(path, "rb") as f:
        size = os.fstat(f.fileno()).st_size
        return parse(f, size)


def context_length(path: Path | str) -> int:
    return read(path).context_length


# --- what stage 1 reads beside the window (the dev driver's box side) ---------------------------


def _per_layer(value: Any, layers: int) -> list[int] | None:
    if isinstance(value, Array) and value.values is not None:
        return [int(v) for v in value.values]
    if isinstance(value, int) and not isinstance(value, bool):
        return [value] * layers
    return None


def attention_summary(header: Header) -> dict[str, Any]:
    """What the header says about the context cache: the layers, the ones that attend over the
    whole context (not recurrent, not of a sliding window), their KV heads and the key and value
    lengths; the bytes per token of window at 16 bits by the thread's arithmetic (row
    ``model_cache_bytes_per_token``) where the header gives every part of it."""
    layers = header.arch_value("block_count")
    out: dict[str, Any] = {
        "architecture": header.architecture,
        "context_length": header.context_length,
        "block_count": layers,
        "vocabulary": header.vocabulary,
        "key_length": header.arch_value("attention.key_length"),
        "value_length": header.arch_value("attention.value_length"),
        "sliding_window": header.arch_value("attention.sliding_window"),
    }
    if not isinstance(layers, int) or isinstance(layers, bool) or layers <= 0:
        out["full_attention_layers"] = None
        out["bytes_per_token_f16"] = None
        return out
    heads = _per_layer(header.arch_value("attention.head_count_kv"), layers)
    recurrent = _per_layer(header.arch_value("attention.recurrent_layers"), layers)
    swa = _per_layer(header.arch_value("attention.sliding_window_pattern"), layers)
    if out["sliding_window"] is not None and swa is None:
        # A sliding window without a pattern (gpt-oss): which layers attend over the whole
        # context is not in the header; the thread took it from a measured buffer.
        out["full_attention_layers"] = None
        out["bytes_per_token_f16"] = None
        return out
    full = [i for i in range(layers) if not (recurrent and recurrent[i]) and not (swa and swa[i])]
    out["recurrent_layers"] = sum(1 for v in recurrent or [] if v)
    out["sliding_window_layers"] = sum(1 for v in swa or [] if v)
    out["full_attention_layers"] = len(full)
    k, v = out["key_length"], out["value_length"]
    if heads is None or not isinstance(k, int) or not isinstance(v, int):
        out["bytes_per_token_f16"] = None
        return out
    out["bytes_per_token_f16"] = sum(heads[i] * (k + v) * 2 for i in full)
    return out
