"""gguf.py: the header of a model file, on made-up headers written by the test (no model file).

The values are the thread's readings of the manifest's files (row ``model_own_context`` and
``tokens/transcript_headers.txt``), used here as the shapes a header has; the installer reads the
real ones from the files on the box.
"""

from __future__ import annotations

import io
import struct
import tempfile
import unittest
from pathlib import Path

from symbiont_install import gguf

U32, U64, F32, BOOL, STR, ARR, I32 = 4, 10, 6, 7, 8, 9, 5


def s(text: str, version: int = 3) -> bytes:
    raw = text.encode()
    return struct.pack("<Q" if version >= 2 else "<I", len(raw)) + raw


def kv(key: str, kind: int, value, version: int = 3, element: int | None = None) -> bytes:
    out = s(key, version) + struct.pack("<I", kind)
    if kind == U32:
        return out + struct.pack("<I", value)
    if kind == U64:
        return out + struct.pack("<Q", value)
    if kind == I32:
        return out + struct.pack("<i", value)
    if kind == F32:
        return out + struct.pack("<f", value)
    if kind == BOOL:
        return out + struct.pack("<?", value)
    if kind == STR:
        return out + s(value, version)
    if kind == ARR:
        n = struct.pack("<Q" if version >= 2 else "<I", len(value))
        body = b"".join(s(v, version) if element == STR else struct.pack("<i", v) for v in value)
        return out + struct.pack("<I", element) + n + body
    raise AssertionError(kind)


def header(entries: list[bytes], version: int = 3, tensors: int = 3) -> bytes:
    return b"GGUF" + struct.pack("<IQQ", version, tensors, len(entries)) + b"".join(entries)


def parse(data: bytes) -> gguf.Header:
    return gguf.parse(io.BytesIO(data), len(data))


QWEN35MOE = [
    kv("general.architecture", STR, "qwen35moe"),
    kv("general.name", STR, "a made-up name"),
    kv("qwen35moe.context_length", U32, 262144),
    kv("qwen35moe.block_count", U32, 8),
    kv("qwen35moe.attention.head_count_kv", U32, 2),
    kv("qwen35moe.attention.key_length", U32, 256),
    kv("qwen35moe.attention.value_length", U32, 256),
    kv("qwen35moe.attention.recurrent_layers", ARR, [1, 1, 1, 0, 1, 1, 1, 0], element=I32),
    kv("tokenizer.ggml.tokens", ARR, ["a", "bb", "ccc", "dddd", "e"], element=STR),
    kv("tokenizer.ggml.scores", ARR, [1, 2, 3, 4, 5], element=I32),
]


class ContextLengthTest(unittest.TestCase):
    def test_the_window_of_several_architectures(self) -> None:
        for arch, kind, value in (
            ("qwen35moe", U32, 262144),
            ("gemma4", U32, 262144),
            ("gpt-oss", U32, 131072),
            ("qwen3", U32, 32768),
            ("qwen3", U64, 40960),
        ):
            with self.subTest(arch=arch, value=value):
                h = parse(
                    header(
                        [
                            kv("general.architecture", STR, arch),
                            kv(f"{arch}.context_length", kind, value),
                        ]
                    )
                )
                self.assertEqual((h.architecture, h.context_length), (arch, value))

    def test_version_2_reads_too(self) -> None:
        h = parse(
            header(
                [
                    kv("general.architecture", STR, "qwen3", version=2),
                    kv("qwen3.context_length", U32, 40960, version=2),
                ],
                version=2,
            )
        )
        self.assertEqual(h.context_length, 40960)

    def test_the_tokenizer_arrays_are_skipped_and_counted(self) -> None:
        h = parse(header(QWEN35MOE))
        self.assertEqual(h.vocabulary, 5)
        self.assertIsNone(h.metadata["tokenizer.ggml.tokens"].values)
        self.assertIsNone(h.metadata["tokenizer.ggml.scores"].values)
        self.assertEqual(
            h.metadata["qwen35moe.attention.recurrent_layers"].values[:4], (1, 1, 1, 0)
        )
        self.assertEqual(h.metadata_end, len(header(QWEN35MOE)))

    def test_from_a_file(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "made-up.gguf"
            path.write_bytes(header(QWEN35MOE) + b"\0" * 64)  # tensor data, never read
            self.assertEqual(gguf.context_length(path), 262144)


class BrokenHeaderTest(unittest.TestCase):
    def test_not_gguf(self) -> None:
        with self.assertRaisesRegex(gguf.HeaderError, "not a GGUF file"):
            parse(b"GGUX" + bytes(20))

    def test_an_unknown_version(self) -> None:
        with self.assertRaisesRegex(gguf.HeaderError, "version 7"):
            parse(b"GGUF" + struct.pack("<IQQ", 7, 0, 0))

    def test_truncated_at_every_point(self) -> None:
        data = header(QWEN35MOE)
        for cut in (3, 10, 24, 40, len(data) // 2, len(data) - 1):
            with self.subTest(cut=cut), self.assertRaisesRegex(gguf.HeaderError, "truncated"):
                parse(data[:cut])

    def test_a_length_past_the_end_of_the_file(self) -> None:
        data = header(
            [s("general.architecture") + struct.pack("<I", STR) + struct.pack("<Q", 10**9)]
        )
        with self.assertRaisesRegex(gguf.HeaderError, "truncated"):
            parse(data)

    def test_no_architecture(self) -> None:
        h = parse(header([kv("qwen3.context_length", U32, 32768)]))
        with self.assertRaisesRegex(gguf.HeaderError, "general.architecture"):
            _ = h.context_length

    def test_no_context_length(self) -> None:
        h = parse(header([kv("general.architecture", STR, "qwen3")]))
        with self.assertRaisesRegex(gguf.HeaderError, "qwen3.context_length"):
            _ = h.context_length

    def test_a_context_length_that_is_not_a_positive_integer(self) -> None:
        for kind, value in ((F32, 32768.0), (U32, 0), (BOOL, True)):
            with self.subTest(kind=kind):
                h = parse(
                    header(
                        [
                            kv("general.architecture", STR, "qwen3"),
                            kv("qwen3.context_length", kind, value),
                        ]
                    )
                )
                with self.assertRaises(gguf.HeaderError):
                    _ = h.context_length


class AttentionSummaryTest(unittest.TestCase):
    """The cache per token by the thread's arithmetic (row model_cache_bytes_per_token)."""

    def test_recurrent_layers_attend_not(self) -> None:
        summary = gguf.attention_summary(parse(header(QWEN35MOE)))
        self.assertEqual(summary["recurrent_layers"], 6)
        self.assertEqual(summary["full_attention_layers"], 2)
        self.assertEqual(summary["bytes_per_token_f16"], 2 * 2 * (256 + 256) * 2)

    def test_a_sliding_window_pattern(self) -> None:
        h = parse(
            header(
                [
                    kv("general.architecture", STR, "gemma4"),
                    kv("gemma4.context_length", U32, 262144),
                    kv("gemma4.block_count", U32, 6),
                    kv("gemma4.attention.head_count_kv", ARR, [8, 8, 8, 8, 8, 2], element=I32),
                    kv("gemma4.attention.key_length", U32, 512),
                    kv("gemma4.attention.value_length", U32, 512),
                    kv("gemma4.attention.sliding_window", U32, 1024),
                    kv(
                        "gemma4.attention.sliding_window_pattern",
                        ARR,
                        [1, 1, 1, 1, 1, 0],
                        element=I32,
                    ),
                ]
            )
        )
        summary = gguf.attention_summary(h)
        self.assertEqual(summary["full_attention_layers"], 1)
        self.assertEqual(summary["bytes_per_token_f16"], 2 * (512 + 512) * 2)

    def test_a_sliding_window_without_a_pattern_gives_no_figure(self) -> None:
        h = parse(
            header(
                [
                    kv("general.architecture", STR, "gpt-oss"),
                    kv("gpt-oss.context_length", U32, 131072),
                    kv("gpt-oss.block_count", U32, 4),
                    kv("gpt-oss.attention.head_count_kv", U32, 8),
                    kv("gpt-oss.attention.key_length", U32, 64),
                    kv("gpt-oss.attention.value_length", U32, 64),
                    kv("gpt-oss.attention.sliding_window", U32, 128),
                ]
            )
        )
        summary = gguf.attention_summary(h)
        self.assertIsNone(summary["full_attention_layers"])
        self.assertIsNone(summary["bytes_per_token_f16"])

    def test_every_layer_attends(self) -> None:
        h = parse(
            header(
                [
                    kv("general.architecture", STR, "qwen3"),
                    kv("qwen3.context_length", U32, 32768),
                    kv("qwen3.block_count", U32, 28),
                    kv("qwen3.attention.head_count_kv", U32, 8),
                    kv("qwen3.attention.key_length", U32, 128),
                    kv("qwen3.attention.value_length", U32, 128),
                ]
            )
        )
        # row small_models_kv_header: 896 MiB at 8192 tokens
        self.assertEqual(gguf.attention_summary(h)["bytes_per_token_f16"] * 8192, 896 * 2**20)


if __name__ == "__main__":
    unittest.main()
