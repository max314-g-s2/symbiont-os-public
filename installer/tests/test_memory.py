"""memory.py: the sum of the T06a plan's 4.4 with made-up figures (no box, no probe).

The figures are made up in GiB-sized round steps so that the arithmetic can be read; none is a
measurement, and none is a value the build sets (those come from stage 1 and the revision).
"""

from __future__ import annotations

import dataclasses
import unittest
from types import SimpleNamespace

from symbiont_install import memory

GIB = memory.GIB
MIB = 1024**2


def need(name="deep", window=262144, base=20 * GIB, per=8 * GIB):
    return memory.Need(name, window, base, per)


class SumTest(unittest.TestCase):
    def setUp(self) -> None:
        self.qemu = {"vault": 400 * MIB, "studio": 500 * MIB}
        self.vms = memory.vms_term(12, self.qemu, ("vault", "studio"))
        self.small = memory.small_term(
            [(need("embed", 32768, GIB, 2 * GIB), 2), (need("rerank", 40960, GIB, 2 * GIB), 2)]
        )
        self.space = memory.room(94 * GIB, self.vms, self.small, 2 * GIB)

    def test_the_terms(self) -> None:
        self.assertEqual(self.vms, 24 * GIB + 900 * MIB)
        self.assertEqual(self.small, 10 * GIB)
        self.assertEqual(self.space, 94 * GIB - 24 * GIB - 900 * MIB - 10 * GIB - 2 * GIB)

    def test_windows_that_fit_and_the_count_bounded_by_the_sum(self) -> None:
        n = need()  # 20 + 8n GiB in about 57.1 GiB: 4 windows
        self.assertTrue(memory.holds(n, 4, self.space))
        self.assertFalse(memory.holds(n, 5, self.space))
        self.assertEqual(memory.largest(n, self.space), 4)
        self.assertEqual(memory.slots(n, 4, self.space), 4)
        self.assertEqual(memory.slots(n, 6, self.space), 4)  # bounded by the sum
        self.assertEqual(memory.slots(n, 2, self.space), 2)  # bounded by the count

    def test_one_window_that_does_not_fit_is_a_stop_naming_everything(self) -> None:
        n = need("deep-moe", 131072, 59 * GIB, 3 * GIB)
        with self.assertRaises(memory.SumError) as ctx:
            memory.slots(n, 4, self.space)
        text = str(ctx.exception)
        self.assertIn("deep-moe", text)
        self.assertIn("131072 tokens", text)
        self.assertIn(str(n.bytes(1)), text)
        self.assertIn(str(self.space), text)
        self.assertIn("not started with a smaller one", text)

    def test_the_qemu_term_is_per_instance(self) -> None:
        with self.assertRaisesRegex(memory.SumError, "studio"):
            memory.vms_term(12, {"vault": 400 * MIB}, ("vault", "studio"))
        self.assertEqual(memory.vms_term(10, self.qemu, ("vault", "studio")), 20 * GIB + 900 * MIB)

    def test_the_same_inputs_give_the_same_counts(self) -> None:
        # no term is read from the box at the moment (D105, condition 3)
        counts = {memory.slots(need(), 4, self.space) for _ in range(3)}
        self.assertEqual(counts, {4})

    def test_the_floor(self) -> None:
        chat = [
            need("fast", 262144, 20 * GIB, 3 * GIB),
            need("deep-moe", 131072, 59 * GIB, 3 * GIB),
        ]
        self.assertEqual(
            memory.floor(self.vms, self.small, 2 * GIB, chat),
            self.vms + self.small + 2 * GIB + 62 * GIB,
        )
        with self.assertRaises(memory.SumError):
            memory.floor(self.vms, self.small, 2 * GIB, [])

    def test_a_count_below_one_is_refused(self) -> None:
        with self.assertRaises(memory.SumError):
            memory.slots(need(), 0, self.space)

    def test_need_of_a_manifest_entry(self) -> None:
        # R27: a chat entry's need carries its checkpoints (D111)
        def fast(base, per):
            return SimpleNamespace(
                name="fast", role="chat", min_ram=base, window_ram=per, checkpoint_ram=GIB
            )

        self.assertEqual(
            memory.need_of(fast(20 * GIB, 3 * GIB), 262144),
            memory.Need("fast", 262144, 20 * GIB, 3 * GIB, GIB),
        )
        for base, per in ((None, 3 * GIB), (20 * GIB, None), (20 * GIB, 0), (True, 3 * GIB)):
            with self.subTest(base=base, per=per), self.assertRaises(memory.SumError):
                memory.need_of(fast(base, per), 262144)


class TermFormulaTest(unittest.TestCase):
    """H and Q_k over made-up fields of the memory probe (D105, condition 3)."""

    def test_qemu(self) -> None:
        self.assertEqual(memory.qemu_term(12 * GIB + 400 * MIB, 12 * GIB), 400 * MIB)

    def test_host(self) -> None:
        engine = [
            {"RssAnon": 300 * MIB, "RssShmem": 10 * MIB, "drm_resident": 20 * GIB},
            {"RssAnon": 1 * GIB, "RssShmem": 0},
        ]
        h = memory.host_term(
            94 * GIB, 47 * GIB, [12 * GIB + 400 * MIB, 12 * GIB + 500 * MIB], engine
        )
        self.assertEqual(h, 94 * GIB - 47 * GIB - (24 * GIB + 900 * MIB) - (21 * GIB + 310 * MIB))

    def test_engine_part_counts_anonymous_shared_and_device_memory(self) -> None:
        self.assertEqual(
            memory.engine_part({"RssAnon": 1, "RssShmem": 2, "drm_resident": 3, "RssFile": 99}), 6
        )


def entry(name, role, place="cpu", **fields):
    use = {"chat": "deep", "embed": "embedding", "rerank": "reranker"}[role]
    values = {"min_ram": None, "window_ram": None, "checkpoint_ram": None, "size": 30 * GIB}
    values.update(fields)
    return SimpleNamespace(name=name, role=role, use=use, place=place, **values)


class CheckpointTest(unittest.TestCase):
    """R27 (D111): each slot of a chat entry holds its window and its full list of checkpoints."""

    def test_the_sum_counts_each_slots_checkpoints(self) -> None:
        e = entry("deep", "chat", min_ram=20 * GIB, window_ram=8 * GIB, checkpoint_ram=5 * GIB)
        n = memory.need_of(e, 262144)
        self.assertEqual(n.bytes(2), 20 * GIB + 2 * (8 * GIB + 5 * GIB))
        # 46 GiB hold 2 slots of 13 GiB beside the base, not the 3 that windows alone would give
        self.assertEqual(memory.largest(n, 46 * GIB), 2)
        self.assertEqual(
            memory.largest(memory.Need("deep", 262144, 20 * GIB, 8 * GIB), 46 * GIB), 3
        )

    def test_the_small_servers_have_no_checkpoint_term(self) -> None:
        e = entry("embed", "embed", min_ram=GIB, window_ram=2 * GIB, checkpoint_ram=7 * GIB)
        n = memory.need_of(e, 32768)
        self.assertEqual(n.checkpoints, 0)
        self.assertEqual(memory.small_term([(n, 1)]), 3 * GIB)
        # even a Need with checkpoints adds none to S
        self.assertEqual(memory.small_term([(memory.Need("x", 1, GIB, GIB, 9 * GIB), 2)]), 3 * GIB)
        self.assertEqual(memory.null_fields(entry("rerank", "rerank", min_ram=1, window_ram=1)), [])

    def test_the_file_part_stands_in_the_base_of_a_cpu_entry(self) -> None:
        # R27 b: on the CPU min_ram is the measured base plus its file part; the file's size is
        # not added again (4.4's "plus the pages of the model's file" is void)
        e = entry(
            "deep-moe",
            "chat",
            min_ram=62 * GIB,
            window_ram=2 * GIB,
            checkpoint_ram=MIB,
            size=59 * GIB,
        )
        n = memory.need_of(e, 131072)
        self.assertEqual(n.base, 62 * GIB)
        self.assertEqual(n.bytes(1), 62 * GIB + 2 * GIB + MIB)

    def test_the_floor_takes_the_largest_base_window_and_checkpoints(self) -> None:
        a = memory.Need("a", 1, 60 * GIB, 2 * GIB, 0)  # 62 GiB
        b = memory.Need("b", 1, 55 * GIB, 3 * GIB, 5 * GIB)  # 63 GiB: the checkpoints decide
        self.assertEqual(memory.floor(9 * GIB, 6 * GIB, 2 * GIB, [a, b]), 17 * GIB + 63 * GIB)

    def test_a_null_field_names_the_entry_and_the_fields(self) -> None:
        e = entry("qwen3-32b", "chat")
        self.assertEqual(memory.null_fields(e), ["min_ram", "window_ram", "checkpoint_ram"])
        text = memory.not_measured(e)
        self.assertTrue(
            text.startswith(
                "qwen3-32b: its memory at its own window was not measured; it cannot be "
                "selected in this version"
            ),
            text,
        )
        self.assertIn("min_ram, window_ram, checkpoint_ram", text)
        with self.assertRaises(memory.SumError):
            memory.need_of(e, 40960)


class BoxValuesTest(unittest.TestCase):
    """R27's sum with the values of D112 and D120 at 4 GiB VMs: every chat entry of the default
    lineup holds 2 slots with a margin, and the floor is MIN_RAM_BYTES (R58 points 4 and 7)."""

    def test_the_default_lineup_at_the_reference_box(self) -> None:
        from symbiont_install import defaults, engine, manifest

        entries = manifest.select(manifest.load(), [])
        total = 100777140224  # stage 1's MemTotal (T): stage1-report.md, probe/memory 1
        vms = memory.vms_term(defaults.VM_RAM_GB, defaults.VM_QEMU_RAM_BYTES, ("vault", "studio"))
        small = memory.small_term(
            [
                (
                    memory.need_of(e, 1),
                    engine.SLOTS_EMBED if e.role == "embed" else engine.SLOTS_RERANK,
                )
                for e in entries
                if e.role != "chat"
            ]
        )
        space = memory.room(total, vms, small, defaults.HOST_RAM_BYTES)
        self.assertEqual(space, 83097981408)
        chat = [memory.need_of(e, 1) for e in entries if e.role == "chat"]
        bounds = {n.name: memory.largest(n, space) for n in chat}
        self.assertEqual(bounds, {"fast": 12, "fast-vision": 8, "deep": 4, "deep-moe": 6})
        self.assertEqual(
            {n.name: memory.slots(n, engine.SLOTS, space) for n in chat},
            {"fast": 2, "fast-vision": 2, "deep": 2, "deep-moe": 2},
        )
        margins = {n.name: space - n.bytes(2) for n in chat}
        self.assertEqual(
            margins,
            {"fast": 51458109152, "fast-vision": 41360180224, "deep": 33787567008,
             "deep-moe": 10889519584},
        )  # fmt: skip
        # R58 point 4 b: deep-moe's excess of 54505856 in its base, or spread over its two slots,
        # gives the same largest slot count
        moe = next(n for n in chat if n.name == "deep-moe")
        spread = dataclasses.replace(moe, base=moe.base - 54505856,
                                     per_window=moe.per_window + 54505856 // 2)  # fmt: skip
        self.assertEqual(spread.bytes(2), moe.bytes(2))
        self.assertEqual(memory.largest(spread, space), memory.largest(moe, space))
        self.assertEqual(
            memory.floor(vms, small, defaults.HOST_RAM_BYTES, chat), defaults.MIN_RAM_BYTES
        )


if __name__ == "__main__":
    unittest.main()
