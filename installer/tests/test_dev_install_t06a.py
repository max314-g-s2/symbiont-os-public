# ruff: noqa: E501
# Test data reproduces lines as the box and the pinned server print them, whole.
"""scripts/dev_install.py, the T06a lists (stage 1 measures; stage 2 follows the revision) and their
box side (the plan's sections 5 to 7).

No test touches the network, ssh or a subprocess: the driver's runner is the fake of
test_dev_install.py with a fake progress, its clock, sleep and monotonic are fakes (D62); the box
side's builders are pure. Made-up values only.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from symbiont_install import defaults, manifest
from tests.test_dev_install import Clock, FakeSSH, dev
from tests.test_dev_install_t05 import KEYWORDS, output_names

Result = dev.Result
CLOCK = dt.datetime(2026, 11, 24, 8, 0, tzinfo=dt.UTC)
STEPS = dev.STEPS_T06A
BY_LABEL = {s.label: s for s in STEPS}
FILLED = {
    "SINCE": "2026-11-24 08:30:00 UTC",
    "SLOTSK": "4",
    "STAGESTART": "2026-11-24 08:00:00 UTC",
    "RUNSTART": "2026-11-25 09:00:00 UTC",
    "TRIALSTART": "2026-11-25 10:00:00 UTC",
}


class ListTest(unittest.TestCase):
    def test_marks_hows_labels_and_expect_lines(self) -> None:
        labels = [s.label for s in STEPS]
        self.assertEqual(len(labels), len(set(labels)))
        for st in STEPS:
            self.assertIn(st.mark, dev.MARKS)
            self.assertIn(st.how, dev.HOWS)
            self.assertTrue(st.expect, st.label)
            self.assertIn(dev.stage_of(st), (1, 2), st.label)
        self.assertEqual(dev.TASKS["T06a"][2], STEPS)
        self.assertTrue(dev.list_lines("T06a")[0].startswith("dev_install.py: the T06a step list"))

    def test_stage_one_from_the_state_to_its_record(self) -> None:
        one = [s for s in STEPS if dev.stage_of(s) == 1]
        self.assertEqual((one[0].label, one[-1].label), ("probe/connect", "local/record-s1"))
        order = [s.label for s in one]
        for before, after in (
            ("upload/tree-s1", "probe/memory"),
            ("serve/dir", "serve/texts"),
            ("serve/texts", "measure/counts"),
            ("max/two-questions", "probe/journal-two"),
            ("probe/journal-two", "serve/fast-q8-k"),
            ("engine/stop-chat", "serve/embed"),
            ("serve/embed", "serve/bound"),
            ("depth/fast-q8", "ask/projection"),
            ("ask/projection", "serve/deep-q8-1"),
            ("engine/start-chat", "probe/terms-end"),
            ("probe/oom", "serve/clean"),
        ):
            self.assertLess(order.index(before), order.index(after), (before, after))

    def test_no_scanner_keyword_in_an_output_files_name(self) -> None:
        for st in STEPS:
            for name in output_names(st):
                self.assertFalse(any(k in name for k in KEYWORDS), name)

    def test_this_tasks_box_side_runs_only_after_the_upload(self) -> None:
        order = [s.label for s in STEPS]
        upload = order.index("upload/tree-s1")
        for i, st in enumerate(STEPS):
            if dev.stage_of(st) == 1 and "@B@ measure" in st.command:
                self.assertGreater(i, upload, st.label)

    def test_placeholders_fill_every_command(self) -> None:
        for st in STEPS:
            with self.subTest(label=st.label):
                filled = dev.fill(st.command, FILLED)
                # R58 point 6: ssh's destination is the VM's login at its address (@VAULTSSH@)
                filled = filled.replace(f" {defaults.VM_USER}@", " ")
                self.assertNotIn("@", filled.replace("@vault", "").replace("@studio", ""))

    def test_every_long_step_is_a_measure_of_the_box_side(self) -> None:
        long = [s for s in STEPS if dev.long_kind(s)]
        self.assertTrue(
            all(
                s.mark in ("writing:serve", "writing:requests", "writing:kernel", "read-only")
                for s in long
            )
        )
        self.assertIn("measure/counts", [s.label for s in long])
        self.assertTrue(
            all(
                s.label.startswith(
                    (
                        "serve/",
                        "depth/",
                        "depth-probe/",
                        "ckpt/",
                        "ppl/",
                        "measure/",
                        "trial/",
                        "probe/rate-",
                    )  # A20 III names its probes probe/rate-*
                )  # fmt: skip
                for s in long
            )
        )

    def test_the_two_runs_of_a9_stand_before_the_open_question(self) -> None:
        order = [s.label for s in STEPS]
        off, small = BY_LABEL["depth/fast-f16-wd0"], BY_LABEL["depth/fast-f16-ub128"]
        self.assertEqual((off.mark, small.mark), ("writing:kernel", "writing:serve"))
        self.assertIn(dev.GPU_LIMIT_OFF, off.command)
        self.assertNotIn(dev.GPU_LIMIT_OFF, small.command)
        self.assertTrue(small.command.endswith("--cache f16 --ubatch 128"))
        self.assertEqual((dev.long_kind(off), dev.long_kind(small)), ("depth", "depth"))
        for label in ("depth/fast-f16-wd0", "depth/fast-f16-ub128"):
            self.assertLess(order.index("depth/fast-q8"), order.index(label))
            self.assertLess(order.index(label), order.index("ask/projection"))

    def test_the_run_of_a11_is_depth_fast_q8_with_the_limit_off(self) -> None:
        order = [s.label for s in STEPS]
        q8, run = BY_LABEL["depth/fast-q8"], BY_LABEL["depth/fast-q8-wd0"]
        self.assertEqual(run.mark, "writing:kernel")
        self.assertEqual(run.command, q8.command + " " + dev.GPU_LIMIT_OFF)
        self.assertEqual(dev.long_kind(run), "depth")
        self.assertLess(order.index("depth/fast-f16-ub128"), order.index("depth/fast-q8-wd0"))
        self.assertLess(order.index("depth/fast-q8-wd0"), order.index("ask/projection"))

    def test_no_machine_in_the_list(self) -> None:
        text = "\n".join(dev.list_lines("T06a"))
        self.assertNotIn(defaults.LAN_SUBNET.rsplit(".", 1)[0], text)
        self.assertNotIn("/home/", text)

    def test_the_task_needs_its_stage(self) -> None:
        with self.assertRaisesRegex(ValueError, "--stage"):
            dev.Driver(task="T06a", host="a", lan_host="b", unlock_host="c", runner=FakeSSH())


class ProgressSSH(FakeSSH):
    """The box side's progress answers, one per poll, then the unit's end."""

    def __init__(self, progresses: list[dict], result: dict | None = None) -> None:
        super().__init__()
        self.progresses = progresses
        self.result = result or {"exit": 0}

    def run(self, argv, timeout, stdin=None):
        command = argv[-1] if argv and argv[0] == "ssh" else ""
        if command.startswith(dev.BOX + " measure progress"):
            self.calls.append(list(argv))
            return Result(0, json.dumps(self.progresses.pop(0)).encode())
        if command.startswith(dev.BOX + " measure fetch"):
            self.calls.append(list(argv))
            return Result(0, json.dumps(self.result).encode())
        return super().run(argv, timeout, stdin)


def running(counters: dict, line: str | None = None, **extra) -> dict:
    return {"unit": {"ActiveState": "active", "SubState": "running", "ExecMainStatus": "0"},
            "counters": counters, "progress_line": line, **extra}  # fmt: skip


def counter(cpu: int | None, *, gpu: int = 0, read: int | str = 0, live: bool = True) -> dict:
    return {"running": live, "cpu_usec": cpu, "gpu_engine": gpu, "read_bytes": read}


DONE = {
    "unit": {"ActiveState": "active", "SubState": "exited", "ExecMainStatus": "0"},
    "counters": {},
}


class LongStepTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.clock = Clock()
        self.said: list[str] = []

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def driver(self, ssh) -> dev.Driver:
        d = dev.Driver(
            task="T06a",
            stage=1,
            host="symbiont-box",
            lan_host="symbiont-box-lan",
            unlock_host="symbiont-box-unlock",
            runner=ssh,
            out_root=self.tmp / "runs",
            fetched=self.tmp / "fetched",
            clock=lambda: CLOCK,
            sleep=self.clock.sleep,
            monotonic=self.clock.monotonic,
            say=self.said.append,
            home="/home/someone",
            repo=self.tmp,
        )
        d.values.update(FILLED)
        return d

    def test_a_step_whose_counters_grow_goes_on_and_reports_its_projected_end(self) -> None:
        line = "slot update_slots: id  0 | task 0 | prompt processing progress, n_tokens = 2048, batch.n_tokens = 2048, progress = 0.25"
        ssh = ProgressSSH([
            running({"s.service": counter(1)}),
            running({"s.service": counter(2)}, line),
            running({"s.service": counter(2, gpu=5)}, line),
            DONE,
        ])  # fmt: skip
        d = self.driver(ssh)
        self.assertEqual(d.run(only="depth/fast-q8"), 0, self.said)
        started = [c[-1] for c in ssh.calls if c[-1].startswith("sudo -n systemd-run")]
        self.assertEqual(len(started), 1)
        self.assertIn("--unit=symbiont-t06a-depth-fast-q8-1", started[0])
        self.assertIn(
            "python3 -I /opt/symbiont/tree/scripts/dev_install.py box measure depth fast --cache q8_0 --run depth-fast-q8-1",
            started[0],
        )
        self.assertTrue(any("2048 tokens, 25.0% after" in s for s in self.said), self.said)
        self.assertFalse(any("systemctl stop" in c[-1] for c in ssh.calls))
        record = (self.tmp / "runs").glob("*_T06a/commands.jsonl")
        self.assertTrue(next(record).read_text())

    def test_a_step_whose_counters_rest_between_two_polls_hangs_and_is_left_running(self) -> None:
        same = {"s.service": counter(7, gpu=3, read=9)}
        ssh = ProgressSSH([running(same), running(same)])
        d = self.driver(ssh)
        self.assertEqual(d.run(only="serve/fast-q8-1"), 3)
        self.assertIn("no work counter grew between two polls", self.said[-1])
        self.assertIn("left running", self.said[-1])
        self.assertFalse(any("systemctl stop" in c[-1] for c in ssh.calls))
        out = next((self.tmp / "runs").glob("*_T06a"))
        lines = [json.loads(x) for x in (out / "commands.jsonl").read_text().splitlines()]
        stop = lines[-1]
        self.assertEqual((stop["label"], stop["exit"]), ("serve/fast-q8-1", 3))
        self.assertEqual(stop["status"], "stopped: no work counter grew; left running")
        self.assertEqual(
            stop["command"],
            f"{dev.BOX} measure progress --run serve-fast-q8-1-1 --kind serve",
        )
        polls = json.loads((out / "serve-fast-q8-1.polls.txt").read_text())
        self.assertEqual(polls["after"]["counters"], same)
        self.assertEqual(list(stop["outputs"]), ["serve-fast-q8-1.polls.txt"])

    def test_a_live_sum_that_falls_while_the_groups_cpu_grows_is_working(self) -> None:
        # measure/counts (A5): one short process per text; the cgroup's usage_usec counts the
        # ended ones, so the poll after a process ended still shows growth.
        ssh = ProgressSSH([
            running({"c.service": counter(64_000_000)}),
            running({"c.service": counter(64_400_000)}),
            DONE,
        ])  # fmt: skip
        self.assertEqual(self.driver(ssh).run(only="measure/counts"), 0, self.said)

    def test_bytes_not_accounted_are_said_once_and_the_cpu_decides(self) -> None:
        rest = {"c.service": counter(9, read=dev.NOT_ACCOUNTED)}
        ssh = ProgressSSH([running(rest), running(rest)])
        self.assertEqual(self.driver(ssh).run(only="measure/counts"), 3)
        said = [s for s in self.said if "bytes read: not accounted" in s]
        self.assertEqual(len(said), 1, self.said)
        self.assertIn("no work counter grew", self.said[-1])

    def test_an_unreadable_cpu_counter_is_neither_a_hang_nor_a_pass(self) -> None:
        ssh = ProgressSSH([running({"c.service": counter(None)})])
        d = self.driver(ssh)
        self.assertEqual(d.run(only="measure/counts"), 3)
        self.assertIn("cannot be read while it runs", self.said[-1])
        self.assertIn("neither a hang nor a pass", self.said[-1])
        out = next((self.tmp / "runs").glob("*_T06a"))
        stop = json.loads((out / "commands.jsonl").read_text().splitlines()[-1])
        self.assertEqual(stop["status"], "stopped: cpu.stat not readable; left running")
        # an ended unit's cgroup is gone: no counter is asked of it
        self.assertEqual(dev.unreadable_cpu({"counters": {"c": counter(None, live=False)}}), [])

    def resumed(self, fields: str, progresses: list[dict]) -> tuple[ProgressSSH, int]:
        ssh = ProgressSSH(progresses, {"texts": {}, "models": []})
        ssh.unit_states = [fields]
        d = self.driver(ssh)
        d.state["units"]["measure/counts"] = {"name": "measure-counts-1", "attempt": 1}
        d.state["attempts"]["measure/counts"] = 1
        return ssh, d.run(only="measure/counts")

    def test_resume_takes_the_result_of_the_unit_that_ran(self) -> None:
        # A5, point 3: the count is not run again; its result comes under the same label.
        ended = dict(DONE, unit=dict(DONE["unit"], ExecMainStartTimestampMonotonic="1000000",
                                     ExecMainExitTimestampMonotonic="33000000"))  # fmt: skip
        ssh, code = self.resumed("ActiveState=active\nSubState=exited\nExecMainStatus=0\n", [ended])
        self.assertEqual(code, 0, self.said)
        self.assertFalse(any("systemd-run" in c[-1] for c in ssh.calls))
        self.assertIn(
            "re-attached to measure-counts-1, which has ended; its result is taken", self.said
        )
        out = next((self.tmp / "runs").glob("*_T06a"))
        done = json.loads((out / "commands.jsonl").read_text().splitlines()[-1])
        self.assertEqual((done["attempt"], done["status"]), (1, "done"))
        self.assertEqual(
            done["note"], "the unit's main process ran 32.0 s (systemd's monotonic stamps)"
        )
        self.assertTrue((out / "measure-counts.json").exists())

    def test_resume_with_the_unit_gone_starts_nothing(self) -> None:
        ssh, code = self.resumed("ActiveState=inactive\nSubState=dead\nExecMainStatus=0\n", [])
        self.assertEqual(code, 3)
        self.assertIn("neither running nor ended", self.said[-1])
        self.assertFalse(any("systemd-run" in c[-1] for c in ssh.calls))

    def test_a_unit_that_comes_or_goes_is_no_hang(self) -> None:
        a = {"s-1.service": counter(7)}
        b = {"s-2.service": counter(1)}
        ssh = ProgressSSH([running(a), running(b), DONE])
        self.assertEqual(self.driver(ssh).run(only="serve/embed"), 0, self.said)

    def test_a_step_with_a_measured_duration_stops_past_it(self) -> None:
        ssh = ProgressSSH([running({}), running({}), running({})] * 20)
        d = self.driver(ssh)
        self.assertEqual(d.run(only="measure/vm-convert-vault"), 3)
        self.assertIn("longer than its measured 189.9 s", self.said[-1])
        self.assertIn("left running", self.said[-1])

    def test_the_load_prints_the_known_answer_at_8192_beside_it_and_no_limit(self) -> None:
        ssh = ProgressSSH([DONE])
        self.assertEqual(self.driver(ssh).run(only="serve/deep-moe-q8-1"), 0)
        self.assertTrue(any("73.436 s" in s and "no limit" in s for s in self.said), self.said)

    def test_a_failed_step_stops_with_its_result_kept(self) -> None:
        failed = {
            "unit": {"ActiveState": "active", "SubState": "exited", "ExecMainStatus": "3"},
            "counters": {},
        }
        ssh = ProgressSSH([failed], {"exit": 3, "why": "not started: needs 2, available 1"})
        d = self.driver(ssh)
        self.assertEqual(d.run(only="serve/fast-q8-1"), 3)
        out = next((self.tmp / "runs").glob("*_T06a"))
        self.assertTrue((out / "serve-fast-q8-1.json").exists())


class CounterTest(unittest.TestCase):
    def test_growth_rules(self) -> None:
        a = {"counters": {"u": counter(1)}}
        self.assertTrue(dev.counters_grew(None, a))
        self.assertFalse(dev.counters_grew(a, a))
        self.assertTrue(dev.counters_grew(a, {"counters": {"u": counter(1, read=1)}}))
        self.assertTrue(dev.counters_grew(a, {"counters": {"u": counter(2)}}))

    def test_bytes_not_accounted_are_no_part_of_the_verdict(self) -> None:
        a = {"counters": {"u": counter(1, read=dev.NOT_ACCOUNTED)}}
        self.assertFalse(dev.counters_grew(a, a))
        self.assertTrue(
            dev.counters_grew(a, {"counters": {"u": counter(2, read=dev.NOT_ACCOUNTED)}})
        )
        self.assertEqual(dev.not_accounted(a), ["u"])

    def test_the_containers_cpu_counts_only_above_its_idle_growth(self) -> None:
        a = {"counters": {}, "container_cpu_usec": 1000}
        self.assertFalse(
            dev.counters_grew(a, {"counters": {}, "container_cpu_usec": 1400}, idle=500)
        )
        self.assertTrue(
            dev.counters_grew(a, {"counters": {}, "container_cpu_usec": 1600}, idle=500)
        )

    def test_the_projected_end(self) -> None:
        line = "prompt processing progress, n_tokens = 4096, batch.n_tokens = 2048, progress = 0.5"
        self.assertEqual(
            dev.projected_end(line, 100.0),
            "4096 tokens, 50.0% after 100 s; at this rate about 100 s more",
        )
        self.assertIsNone(dev.projected_end("nothing", 1.0))


def task(n: int, slot: int, start: str, released: str) -> dict:
    return {"task": n, "slot": slot, "start": f"2026-11-24T08:{start}+00:00",
            "released": f"2026-11-24T08:{released}+00:00"}  # fmt: skip


class JournalTest(unittest.TestCase):
    """busy_at_once on stack look-journal's shape: per unit its children, each with its load line
    and its tasks; made-up stamps, a release and the next launch on lines of their own."""

    def journal(self, tasks: list[dict], slots: int = 2) -> dict:
        load = {
            "line": f"load_model: initializing, n_slots = {slots}, n_ctx_slot = 8192, kv_unified = 'true'"
        }
        return {
            "symbiont-llm.service": {"children": {"57723#2": {"load": load, "tasks": tasks}}},
            "symbiont-llm-embed.service": {"children": {}},
        }

    def test_busy_at_once_and_the_tasks_that_waited(self) -> None:
        journal = self.journal([
            task(1, 0, "00:01.000", "05:00.000"),
            task(2, 1, "00:01.500", "03:00.000"),
            task(3, 1, "03:00.070", "04:00.000"),  # in the slot that 2 left, 70 ms later
        ])  # fmt: skip
        most, waited = dev.busy_at_once(journal)
        self.assertEqual(most, 2)
        # every slot was busy before 2's release: 3 waited or arrived after it
        self.assertEqual(waited, ["task 3 in slot 1"])

    def test_a_launch_after_a_release_with_a_slot_free_is_no_wait(self) -> None:
        journal = self.journal([
            task(1, 0, "00:01.000", "02:00.000"),
            task(2, 1, "00:01.500", "03:00.000"),
            task(3, 0, "03:00.100", "04:00.000"),  # slot 0 free since 02:00
        ])  # fmt: skip
        self.assertEqual(dev.busy_at_once(journal), (2, []))

    def test_the_step_keeps_its_summary_and_the_reason_it_ran_again(self) -> None:
        journal = self.journal([
            task(1, 0, "00:01.000", "05:00.000"),
            task(2, 1, "00:01.500", "03:00.000"),
            task(3, 1, "03:00.070", "04:00.000"),
        ])  # fmt: skip
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            ssh = FakeSSH()
            ssh.answers[dev.BOX + " stack look-journal"] = Result(0, json.dumps(journal).encode())
            said: list[str] = []
            drv = dev.Driver(
                task="T06a", stage=1, host="symbiont-box", lan_host="symbiont-box-lan",
                unlock_host="symbiont-box-unlock", runner=ssh, out_root=root / "runs",
                fetched=root / "fetched", clock=lambda: CLOCK, say=said.append,
                home="/home/someone", repo=root, note="run again: the made-up reason",
            )  # fmt: skip
            drv.values.update(FILLED)
            self.assertEqual(drv.run(only="probe/journal-two"), 0, said)
            line = json.loads(next((root / "runs").glob("*_T06a/commands.jsonl")).read_text())
            self.assertEqual(
                line["note"],
                "run again: the made-up reason; 2 tasks busy at once; launched right after a "
                "release while every slot was busy (waited, or arrived after it): task 3 in slot 1",
            )
            self.assertEqual(drv.values["SLOTSK"], "2")
            self.assertIn("@SLOTSK@ = 2", said[-2])

    def test_no_load_line_names_no_wait(self) -> None:
        journal = self.journal(
            [task(1, 0, "00:01.000", "02:00.000"), task(2, 0, "02:00.050", "03:00.000")], slots=1
        )
        self.assertEqual(dev.busy_at_once(journal), (1, ["task 2 in slot 0"]))
        del journal["symbiont-llm.service"]["children"]["57723#2"]["load"]
        self.assertEqual(dev.busy_at_once(journal), (1, []))


class TextsTest(unittest.TestCase):
    def test_the_set_leaves_out_the_expectations_files(self) -> None:
        listing = "CLAUDE.md\nREADME.md\ndocs/STATUS.md\ndocs/handoffs/expectations_x.md\ndocs/handoffs/handoff_x.md\ninstaller/README.md\nscripts/x.py\n"
        seen: list[list[str]] = []

        def runner(argv):
            seen.append(argv)
            if "ls-tree" in argv:
                return Result(0, listing.encode())
            return Result(0, b"text of " + argv[-1].encode())

        names = [n for n, _ in dev.t06a_texts(Path("/repo"), runner)]
        self.assertEqual(names, ["CLAUDE.md", "README.md", "docs__STATUS.md", "docs__handoffs__handoff_x.md",
                                 "pr18__diff-whole.txt", "pr18__diff-without-run-folder.txt"])  # fmt: skip
        self.assertFalse(any("expectations_x" in " ".join(a) for a in seen if "show" in a))
        diffs = [a for a in seen if "diff" in a]
        self.assertTrue(all(":(exclude)docs/handoffs/expectations_*" in a for a in diffs))
        self.assertIn(":(exclude)docs/runs", diffs[1])

    def test_the_tar_has_flat_names(self) -> None:
        raw = dev.tar_of([("a.md", b"x"), ("b.txt", b"yy")])
        with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
            self.assertEqual(
                [(m.name, m.size, m.mtime) for m in tar.getmembers()],
                [("a.md", 1, 0), ("b.txt", 2, 0)],
            )

    def test_the_five_fewest_characters_per_token(self) -> None:
        counts = {"models": ["deep-moe"], "texts": {
            f"t{i}": {"characters": 300 + i, "deep-moe": 100} for i in range(7)
        }}  # fmt: skip
        row = dev.whole_text_rows(counts)[0]
        self.assertTrue(row.startswith("  deep-moe: t0 300/100 = 3.0000"))
        self.assertEqual(row.count("/100 ="), 5)


class BoxBuildersTest(unittest.TestCase):
    def setUp(self) -> None:
        self.entries = {e.name: e for e in manifest.load()}

    def test_the_serve_names_window_slots_cache_flash_attention_and_fit(self) -> None:
        argv = dev.serve_argv(
            self.entries["deep-moe"],
            "cpu",
            slots=2,
            cache="q8_0",
            fa="on",
            window=131072,
            threads=14,
            unit="symbiont-t06a-serve-x",
        )
        opts = dict(zip(argv[1::2], argv[2::2], strict=False))
        self.assertEqual(argv[argv.index("--parallel") + 1], "2")
        self.assertEqual(argv[argv.index("--kv-unified-per-slot") + 1], "131072")
        self.assertEqual(
            (argv[argv.index("--cache-type-k") + 1], argv[argv.index("--cache-type-v") + 1]),
            ("q8_0", "q8_0"),
        )
        self.assertEqual(
            (argv[argv.index("--flash-attn") + 1], argv[argv.index("--fit") + 1]), ("on", "off")
        )
        self.assertEqual(argv[argv.index("--cache-ram") + 1], "0")
        self.assertNotIn("-c", argv)
        self.assertIn("--device", argv)
        self.assertEqual(opts.get("--host"), "127.0.0.1")
        # A5, point 5: a transient unit's command line keeps specifiers literal, so the path is
        # the credential's fixed one, with the unit's full name.
        self.assertEqual(
            argv[argv.index("--api-key-file") + 1],
            "/run/credentials/symbiont-t06a-serve-x.service/engine-key",
        )
        self.assertFalse(any("%" in a for a in argv))
        gpu = dev.serve_argv(
            self.entries["fast"], "gpu", slots=1, cache="f16", fa="on", window=262144, threads=14,
            unit="symbiont-t06a-serve-y",
        )  # fmt: skip
        self.assertEqual(gpu[gpu.index("-ngl") + 1], "99")

    def test_a_physical_batch_only_where_a_run_names_one(self) -> None:
        kw = {"slots": 1, "cache": "f16", "fa": "on", "window": 262144, "threads": 14, "unit": "u"}
        plain = dev.serve_argv(self.entries["fast"], "gpu", **kw)
        small = dev.serve_argv(self.entries["fast"], "gpu", **kw, ubatch=128)
        self.assertNotIn("--ubatch-size", plain)
        self.assertEqual(small[small.index("--ubatch-size") + 1], "128")
        self.assertEqual(small[: len(plain)], plain)

    def test_the_transient_unit_is_bounded_and_in_the_engines_sandbox(self) -> None:
        argv = dev.transient_argv(
            "symbiont-t06a-serve-x", ["/bin/server"], bound=12345, gpu=False, log="/l"
        )
        self.assertIn("MemoryMax=12345", argv)
        self.assertIn("MemorySwapMax=0", argv)
        self.assertIn("OOMScoreAdjust=1000", argv)
        self.assertIn("IOAccounting=yes", argv)
        self.assertIn("--property=PrivateNetwork=yes", argv)
        self.assertIn("--property=PrivateDevices=yes", argv)
        self.assertIn(f"--uid={defaults.ENGINE_USER}", argv)
        self.assertIn("LoadCredential=engine-key:/etc/symbiont/secrets/engine-api-key", argv)
        self.assertEqual(argv[-1], "/bin/server")

    def test_the_help_quotes_are_contained_where_the_binary_breaks_its_lines(self) -> None:
        help_text = (
            "-c,    --ctx-size N                    size of the prompt context (default: 0, 0 = loaded from\n"
            "                                        model)\n"
            "                                        (env: LLAMA_ARG_CTX_SIZE)\n"
            "-np,   --parallel N                    number of server slots (default: -1, -1 = auto)\n"
            "                                        (env: LLAMA_ARG_N_PARALLEL)\n"
            "-kvu,  --kv-unified, -no-kvu, --no-kv-unified\n"
            "                                        use single unified KV buffer shared across all sequences\n"
            "                                        (default: enabled if number of slots is auto)\n"
            "--kv-unified-per-slot N                context limit per parallel slot (default: unset, behavior\n"
            "                                        unchanged).\n"
            "                                        when set without -c/--ctx-size, the shared KV pool is sized\n"
            "                                        to n_parallel*N\n"
            "-fit,  --fit [on|off]                  whether to adjust unset arguments to fit in device memory\n"
            "                                        ('on' or 'off', default: 'on')\n"
            "-cms,  --checkpoint-min-step N         minimum spacing between context checkpoints in tokens\n"
            "                                        (default: 8192, 0 = no minimum)\n"
            "-ctxcp, --ctx-checkpoints, --swa-checkpoints N\n"
            "                                        max number of context checkpoints to create per slot (default:\n"
            "                                        32)[(more info)](https://example.invalid/15293)\n"
        )
        blocks = dev._help_blocks(help_text)
        import re

        for opt, quote in dev.HELP_QUOTES.items():
            with self.subTest(opt=opt):
                self.assertIn(quote, re.sub(r"\s+", " ", blocks[opt]))

    def test_the_trials_verdicts(self) -> None:
        self.assertEqual(dev.judge_trial("(1) 2026-01-28 (2) 63 minutes")[0], True)
        self.assertEqual(dev.judge_trial("(1) January 28, 2026 (2) 63")[0], True)
        self.assertEqual(dev.judge_trial("(1) 2026-01-28 (2) 33.5 hours")[0], False)
        self.assertEqual(dev.judge_trial("0e8d:7961 and symbiont-pin", "reference")[0], True)

    def test_the_threads_windows_cover_the_manifest(self) -> None:
        self.assertEqual(set(dev.THREAD_WINDOWS), set(self.entries))

    def test_the_put_texts_refuses_a_name_with_a_folder(self) -> None:
        raw = dev.tar_of([("../x", b"y")])
        with tempfile.TemporaryDirectory() as d:
            old = dev.T06A_TEXTS
            dev.T06A_TEXTS = d
            stdin = dev.sys.stdin
            try:
                dev.sys.stdin = io.TextIOWrapper(io.BytesIO(raw))
                with self.assertRaises(ValueError):
                    dev.measure_put_texts()
            finally:
                dev.sys.stdin = stdin
                dev.T06A_TEXTS = old


class MaxReportTest(unittest.TestCase):
    """local/max-report-1: @SINCE@ is the box's clock on line 1 of Max's file (his date -u line,
    read just before he pressed Enter), not the moment the step was reached."""

    setUp = LongStepTest.setUp
    tearDown = LongStepTest.tearDown
    driver = LongStepTest.driver

    def report(self, first_line: str) -> tuple[dev.Driver, int]:
        path = self.tmp / "max.txt"
        path.write_text(f"{first_line}\nVault: answered.\nStudio: answered.\n", encoding="utf-8")
        d = self.driver(FakeSSH())
        d.max_file = path
        d.values.pop("SINCE", None)
        return d, d.run(only="local/max-report-1")

    def test_the_window_starts_at_line_1(self) -> None:
        d, code = self.report("Tue Nov 24 07:41:01 UTC 2026")
        self.assertEqual(code, 0, self.said)
        self.assertEqual(d.values["SINCE"], "2026-11-24 07:41:01 UTC")
        out = next((self.tmp / "runs").glob("*_T06a"))
        line = json.loads((out / "commands.jsonl").read_text().splitlines()[-1])
        self.assertEqual(
            line["note"],
            "@SINCE@ = 2026-11-24 07:41:01 UTC, line 1 of Max's file (the box's clock as he pressed "
            "Enter); his chats precede the stage's first step (2026-11-24 08:00:00 UTC)",
        )
        self.assertIn(
            "--since '2026-11-24 07:41:01 UTC'",
            dev.fill(BY_LABEL["probe/journal-two"].command, d.values),
        )

    def test_a_first_line_that_is_no_date_stops(self) -> None:
        for line in (
            "both answered",
            "Wed Nov 24 07:41:01 UTC 2026",
            "Tue Nov 24 07:41:01 CET 2026",
        ):
            with self.subTest(line=line):
                self.said.clear()
                d, code = self.report(line)
                self.assertEqual(code, 2)
                self.assertIn("not a line of date -u", self.said[-1])
                self.assertNotIn("SINCE", d.values)

    def test_the_date_line_is_read_without_the_locale(self) -> None:
        self.assertEqual(
            dev.date_line_utc("Sun Feb  1 00:00:09 UTC 2026"), "2026-02-01 00:00:09 UTC"
        )
        self.assertIsNone(dev.date_line_utc("Mon Feb 30 00:00:09 UTC 2026"))


class BoxCountersTest(unittest.TestCase):
    """The box side's work counters (A5): the unit's cgroup's cpu.stat usage_usec and io.stat
    rbytes; a fake sysfs and procfs, a fake systemctl."""

    def setUp(self) -> None:
        from symbiont_install import hw

        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.group = root / "sys/fs/cgroup/system.slice/c.service"
        self.group.mkdir(parents=True)
        self.shows: list[str] = []
        outer = self

        class Runner:
            def run(self, argv, timeout=None, ok_codes=(0,), input_text=None):
                from unittest import mock

                if argv[:2] == ["systemctl", "show"] and "--value" in argv:
                    return mock.Mock(stdout="/system.slice/c.service\n", ok=True, returncode=0)
                state = outer.shows.pop(0) if outer.shows else "active\nrunning"
                active, sub = state.split("\n")
                text = (
                    f"ActiveState={active}\nSubState={sub}\nControlGroup=/system.slice/c.service\n"
                )
                return mock.Mock(stdout=text, ok=True, returncode=0)

        self.runner = Runner()
        self.host = hw.Host(runner=self.runner, sys_root=root / "sys", proc_root=root / "proc")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def reading(self, procs: str, usage: int | None, io_stat: str | None) -> dict:
        (self.group / "cgroup.procs").write_text(procs)
        cpu = self.group / "cpu.stat"
        cpu.unlink(missing_ok=True)
        if usage is not None:
            cpu.write_text(f"usage_usec {usage}\nuser_usec 1\nsystem_usec 2\n")
        io_file = self.group / "io.stat"
        io_file.unlink(missing_ok=True)
        if io_stat is not None:
            io_file.write_text(io_stat)
        return {"counters": dev.work_counters(self.host, self.runner, ["c.service"])}

    def test_the_groups_cpu_grows_while_short_processes_come_and_go(self) -> None:
        # One short process per text: the live sum falls when one ends; usage_usec does not.
        a = self.reading("4100\n", 64_000_000, "259:0 rbytes=100 wbytes=0\n")
        b = self.reading("4101\n", 64_400_000, "259:0 rbytes=100 wbytes=0\n")
        self.assertEqual(
            (a["counters"]["c.service"]["cpu_usec"], b["counters"]["c.service"]["cpu_usec"]),
            (64_000_000, 64_400_000),
        )
        self.assertTrue(dev.counters_grew(a, b))
        self.assertFalse(dev.counters_grew(b, b))

    def test_the_bytes_read_are_the_groups_or_not_accounted(self) -> None:
        both = self.reading("", 5, "259:0 rbytes=100 wbytes=7\n8:0 rbytes=23 wbytes=0\n")
        self.assertEqual(both["counters"]["c.service"]["read_bytes"], 123)
        absent = self.reading("", 5, None)
        self.assertEqual(absent["counters"]["c.service"]["read_bytes"], "not accounted")
        self.assertEqual(dev.not_accounted(absent), ["c.service"])

    def test_an_unreadable_cpu_stat_of_a_running_unit_is_named(self) -> None:
        self.shows = ["active\nrunning", "active\nrunning"]
        data = self.reading("", None, None)
        self.assertEqual(data["counters"]["c.service"]["cpu_usec"], None)
        self.assertEqual(dev.unreadable_cpu(data), ["c.service"])
        # one that ended between the two readings is not
        self.shows = ["active\nrunning", "active\nexited"]
        self.assertEqual(dev.unreadable_cpu(self.reading("", None, None)), [])


class KeyCheckTest(unittest.TestCase):
    def check(self, statuses: list[int]) -> dict:
        from unittest import mock

        seen = []

        class Runner:
            def run(self, argv, timeout=None, ok_codes=(0,), input_text=None):
                seen.append(json.loads(input_text)["key"])
                return mock.Mock(stdout=json.dumps([{"status": statuses.pop(0)}]), returncode=0)

        data = dev.key_check(4242, "example-not-a-secret", Runner())
        self.assertEqual(seen, [None, "example-not-a-secret"])
        return data

    def test_401_without_the_key_and_200_with_it(self) -> None:
        self.assertEqual(
            self.check([401, 200]), {"without_the_key": 401, "with_the_key": 200, "pass": True}
        )
        self.assertFalse(self.check([200, 200])["pass"])
        self.assertFalse(self.check([401, 401])["pass"])
        self.assertTrue(dev._key_failed({"key_check": {"pass": False}}))
        self.assertFalse(dev._key_failed({}))


if __name__ == "__main__":
    unittest.main()


class EngineFolderTest(unittest.TestCase):
    """A4 (D73): @W@ root 0700, @E@ the engine's account's; serve/dir proves the account's reach."""

    def run_dirs(self, codes: dict[str, int]):
        from unittest import mock

        class Runner:
            def run(self, argv, timeout=None, ok_codes=(0,), input_text=None):
                return mock.Mock(returncode=codes[argv[-2]])

        with tempfile.TemporaryDirectory() as d, mock.patch.object(dev, "T06A_DIR", f"{d}/w"), \
                mock.patch.object(dev, "T06A_ENGINE_DIR", f"{d}/e"), mock.patch.object(dev.shutil, "chown"):  # fmt: skip
            data, code = dev.measure_dirs(Runner())
            mode = oct(Path(f"{d}/w").stat().st_mode & 0o777)
            clean, gone = dev.measure_clean(Runner())
        return data, code, mode, clean, gone

    def test_the_folders_and_the_verdicts(self) -> None:
        data, code, mode, clean, gone = self.run_dirs({"-w": 0, "-e": 1})
        self.assertEqual((code, mode), (0, "0o700"))
        self.assertTrue(data["engine_folder_writable_for_the_account"])
        self.assertFalse(data["scratch_folder_reachable_for_the_account"])
        self.assertEqual((gone, all(clean["gone"].values())), (0, True))

    def test_a_reachable_scratch_folder_stops(self) -> None:
        self.assertEqual(self.run_dirs({"-w": 0, "-e": 0})[1], 3)
        self.assertEqual(self.run_dirs({"-w": 1, "-e": 1})[1], 3)

    def test_the_list_runs_them_through_the_box_side(self) -> None:
        self.assertEqual(BY_LABEL["serve/dir"].command, "@B@ measure dirs")
        self.assertEqual(BY_LABEL["serve/clean"].command, "@B@ measure clean")
        self.assertEqual(dev.T06A_ENGINE_DIR, "/srv/symbiont/t06a-engine")


DEVICE = "0000:00:0f.0"


class GpuLimitTest(unittest.TestCase):
    """A9, point 3: the i915 device's request timeout in a made-up debugfs, one device under
    three names as the kernel gives them (its own directory and its two minors' links)."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "dri"
        own = self.root / DEVICE
        (own / "i915_params").mkdir(parents=True)
        (own / "name").write_text(f"i915 dev={DEVICE} unique={DEVICE}\n")
        self.file = own / "i915_params" / "request_timeout_ms"
        self.file.write_text("20000\n")
        for minor in ("1", "128"):
            (self.root / minor).symlink_to(own)
        other = self.root / "2"
        other.mkdir()
        (other / "name").write_text(
            "simpledrm dev=simple-framebuffer.0 unique=simple-framebuffer.0\n"
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def value(self) -> str:
        return self.file.read_text().strip()

    def measure(self, depth, **kw):
        from unittest import mock

        with mock.patch.object(dev, "_depth", depth):
            return dev.measure_depth(
                None, None, "depth-fast-f16-wd0-1", "fast", "f16", gpu_limit_off=True,
                now=lambda: CLOCK, dri=str(self.root), **kw,
            )  # fmt: skip

    def test_the_device_under_its_names_written_through_its_card(self) -> None:
        dirs = dev.gpu_limit_dirs(str(self.root))
        self.assertEqual([d.name for d in dirs], [DEVICE, "1", "128"])
        self.assertEqual(dev.read_gpu_limit(dirs), {DEVICE: "20000", "1": "20000", "128": "20000"})
        done = dev.set_gpu_limit(0, dirs)
        self.assertEqual((done["through"], done["pass"]), ("1", True))
        self.assertEqual(self.value(), "0")
        self.assertEqual(dev.measure_gpu_limit(20000, str(self.root))[1], 0)
        self.assertEqual(self.value(), "20000")
        self.assertEqual(
            dev.measure_gpu_limit(None, str(self.root)), ({"read": dev.read_gpu_limit(dirs)}, 0)
        )

    def test_a_write_that_does_not_take_is_no_pass(self) -> None:
        self.file.unlink()
        self.file.mkdir()  # a file that cannot be written or read, whoever runs the test
        done = dev.set_gpu_limit(0, dev.gpu_limit_dirs(str(self.root)))
        self.assertFalse(done["pass"])
        self.assertTrue(done["why"].startswith("not written"))
        self.assertEqual(dev.measure_gpu_limit(20000, str(self.root))[1], 3)
        self.assertEqual(dev.measure_gpu_limit(None, str(Path(self._tmp.name) / "none"))[1], 3)

    def test_the_serve_starts_after_0_is_read_back_and_20000_comes_back(self) -> None:
        seen = []

        def depth(host, runner, name, model, cache, *, ubatch, since):
            seen.append((self.value(), ubatch, since))
            return {"model": model, "unit_pid": 4242}, 0

        data, code = self.measure(depth)
        self.assertEqual(seen, [("0", None, "2026-11-24 08:00:00 UTC")])
        self.assertEqual((code, self.value()), (0, "20000"))
        limit = data["gpu_limit"]
        self.assertEqual(limit["before"][DEVICE], "20000")
        self.assertTrue(limit["off"]["pass"] and limit["back"]["pass"])

    def test_a_run_that_fails_or_raises_still_has_it_written_back(self) -> None:
        data, code = self.measure(lambda *a, **k: ({"model": "fast", "loaded": False}, 3))
        self.assertEqual((code, self.value()), (3, "20000"))
        self.assertTrue(data["gpu_limit"]["back"]["pass"])

        def boom(*a, **k):
            raise RuntimeError("the request broke off")

        with self.assertRaises(RuntimeError):
            self.measure(boom)
        self.assertEqual(self.value(), "20000")

    def test_another_value_before_the_run_writes_nothing_and_starts_nothing(self) -> None:
        self.file.write_text("12345\n")
        called = []
        data, code = self.measure(lambda *a, **k: called.append(1))
        self.assertEqual((code, called, self.value()), (3, [], "12345"))
        self.assertIn("nothing written", data["gpu_limit"]["why"])

    def test_the_small_batch_leaves_the_kernel_alone_and_reads_its_lines(self) -> None:
        from unittest import mock

        seen = []

        def depth(host, runner, name, model, cache, *, ubatch, since):
            seen.append((self.value(), ubatch, since))
            return {}, 0

        with mock.patch.object(dev, "_depth", depth):
            dev.measure_depth(
                None, None, "n", "fast", "f16", ubatch=128, now=lambda: CLOCK, dri=str(self.root)
            )
            dev.measure_depth(None, None, "n", "fast", "f16", now=lambda: CLOCK, dri=str(self.root))
        self.assertEqual(seen, [("20000", 128, "2026-11-24 08:00:00 UTC"), ("20000", None, None)])

    def test_the_kernels_lines_for_the_pid_and_of_a_hang_or_reset(self) -> None:
        from unittest import mock

        text = "\n".join([
            f"Nov 24 08:01:00 box kernel: Fence expiration time out i915-{DEVICE}:llama-server[4242]:af9c!",
            f"Nov 24 08:01:00 box kernel: Fence expiration time out i915-{DEVICE}:llama-server[4242]:af9a!",
            f"Nov 24 08:02:00 box kernel: Fence expiration time out i915-{DEVICE}:llama-bench[77]:b3da!",
            f"Nov 24 08:03:00 box kernel: i915 {DEVICE}: [drm] Resetting rcs0 for preemption time out",
        ]) + "\n"  # fmt: skip
        calls = []

        class Runner:
            def run(self, argv, timeout=None, ok_codes=(0,)):
                calls.append(argv)
                return mock.Mock(stdout=text, returncode=0)

        got = dev.kernel_gpu_lines(Runner(), "2026-11-24 08:00:00 UTC", 4242)
        self.assertEqual((got["lines"], got["for_the_pid"], got["hang_or_reset"]), (4, 2, 1))
        self.assertEqual(calls[0][:4], ["journalctl", "-k", "--since", "2026-11-24 08:00:00 UTC"])
        self.assertEqual(calls[0][calls[0].index("--grep") + 1], dev.KERNEL_GPU_GREP)

    def test_journalctls_own_lines_are_no_line_of_the_kernel(self) -> None:
        """A10, point 2: where nothing matched, journalctl prints "-- No entries --" and exits 1
        (probe-kernel-gpu-wd0.a2.txt); that line, and a boot's separator, count as nothing."""
        from unittest import mock

        outputs = {
            "-- No entries --\n": 0,
            "Nov 24 08:01:00 box kernel: i915 drm line one\n-- Boot 0123456789abcdef --\n"
            "Nov 24 08:02:00 box kernel: i915 drm line two\n": 2,
        }
        for text, count in outputs.items():
            runner = mock.Mock()
            runner.run.return_value = mock.Mock(stdout=text, returncode=0 if count else 1)
            got = dev.kernel_gpu_lines(runner, "2026-11-24 08:00:00 UTC", 4242)
            self.assertEqual(
                (got["lines"], got["for_the_pid"], got["hang_or_reset"]), (count, 0, 0)
            )


LIMIT_BACK = dev.BOX + f" measure gpu-limit --set {dev.T06A_GPU_LIMIT_MS}"


class GpuLimitDriverTest(unittest.TestCase):
    """A9, point 3: the driver writes the device's value back whenever the run ends, a stop
    included, and stops first where it does not read back."""

    setUp = LongStepTest.setUp
    tearDown = LongStepTest.tearDown
    driver = LongStepTest.driver

    def back(self, ssh, code: int = 0, value: str = "20000") -> None:
        body = {"pass": code == 0, "read_back": {"1": value}, "written": 20000}
        ssh.answers[LIMIT_BACK] = Result(code, json.dumps(body).encode())

    def lines(self) -> list[dict]:
        out = next((self.tmp / "runs").glob("*_T06a"))
        return [json.loads(x) for x in (out / "commands.jsonl").read_text().splitlines()]

    def test_the_value_is_written_back_after_the_run(self) -> None:
        ssh = ProgressSSH(
            [running({"s.service": counter(1)}), running({"s.service": counter(2)}), DONE]
        )
        self.back(ssh)
        d = self.driver(ssh)
        self.assertEqual(d.run(only="depth/fast-f16-wd0"), 0, self.said)
        sent = [c[-1] for c in ssh.calls]
        self.assertIn("box measure depth fast --cache f16 --gpu-limit-off --run depth-fast-f16-wd0-1",
                      next(c for c in sent if c.startswith("sudo -n systemd-run")))  # fmt: skip
        self.assertGreater(
            sent.index(LIMIT_BACK), max(i for i, c in enumerate(sent) if "measure fetch" in c)
        )
        last = self.lines()[-1]
        self.assertEqual(
            (last["command"], last["mark"], last["exit"]), (LIMIT_BACK, "writing:kernel", 0)
        )
        self.assertTrue(any("written back and read back: 20000" in s for s in self.said))

    def test_a_stop_of_the_run_has_it_written_back_too(self) -> None:
        same = {"s.service": counter(7, gpu=3, read=9)}
        ssh = ProgressSSH([running(same), running(same)])
        self.back(ssh)
        d = self.driver(ssh)
        self.assertEqual(d.run(only="depth/fast-f16-wd0"), 3)
        self.assertIn("no work counter grew between two polls", self.said[-1])
        statuses = [(x["command"], x["status"]) for x in self.lines()]
        self.assertTrue(statuses[-2][1].startswith("stopped: no work counter grew"))
        self.assertEqual(statuses[-1][0], LIMIT_BACK)
        self.assertFalse(any("systemctl stop" in c[-1] for c in ssh.calls))

    def test_a_read_back_other_than_the_value_stops_and_is_said_first(self) -> None:
        ssh = ProgressSSH([running({"s.service": counter(1)}), DONE])
        self.back(ssh, code=3, value="0")
        d = self.driver(ssh)
        self.assertEqual(d.run(only="depth/fast-f16-wd0"), 3)
        self.assertIn(
            "depth/fast-f16-wd0: the device's request timeout reads {'1': '0'} after the write-back, not 20000",
            self.said[-1],
        )

    def test_the_small_batch_reports_kernel_lines_at_the_poll_and_goes_on(self) -> None:
        ssh = ProgressSSH([
            running({"s.service": counter(1)}, kernel_for_the_pid=0),
            running({"s.service": counter(2)}, kernel_for_the_pid=2),
            running({"s.service": counter(3)}, kernel_for_the_pid=2),
            DONE,
        ])  # fmt: skip
        d = self.driver(ssh)
        self.assertEqual(d.run(only="depth/fast-f16-ub128"), 0, self.said)
        told = [s for s in self.said if "kernel line(s) name the serve's pid" in s]
        self.assertEqual(len(told), 1)
        self.assertIn("2 kernel line(s)", told[0])
        self.assertFalse(any(c[-1] == LIMIT_BACK for c in ssh.calls))


class A12ListTest(unittest.TestCase):
    """A12 part II: the probes of depth, the limit off where a run puts deep work on the GPU."""

    def test_the_probes_of_depth_after_the_perplexity_runs(self) -> None:
        order = [s.label for s in STEPS]
        probes = ("depth-probe/deep", "depth-probe/fast-vision", "depth-probe/deep-moe")
        for label in probes:
            st = BY_LABEL[label]
            self.assertEqual(dev.long_kind(st), "depth")
            self.assertTrue(st.command.endswith("--first-tokens 16384"), st.command)
            self.assertIn("--cache q8_0", st.command)
            self.assertLess(order.index("ppl/deep-moe-max-q8"), order.index(label))
            self.assertLess(order.index(label), order.index("engine/start-chat"))
        self.assertEqual(BY_LABEL["depth-probe/deep"].mark, "writing:kernel")
        self.assertIn(dev.GPU_LIMIT_OFF, BY_LABEL["depth-probe/deep"].command)
        for label in probes[1:]:
            self.assertEqual(BY_LABEL[label].mark, "writing:serve")
            self.assertNotIn(dev.GPU_LIMIT_OFF, BY_LABEL[label].command)

    def test_the_limit_off_where_deep_work_goes_to_the_gpu(self) -> None:
        off = ("ppl/fast-max-base", "ppl/fast-max-q8", "depth/deep-f16", "depth/deep-q8",
               "ppl/deep-max-base", "ppl/deep-max-q8")  # fmt: skip
        for label in off:
            self.assertEqual(BY_LABEL[label].mark, "writing:kernel", label)
            self.assertTrue(BY_LABEL[label].command.endswith(dev.GPU_LIMIT_OFF), label)
        for label in ("ppl/fast-512-base", "ppl/fast-512-q8", "ppl/deep-512-base",
                      "ppl/deep-512-q8", "serve/deep-q8-1", "serve/deep-f16-1"):  # fmt: skip
            self.assertEqual(BY_LABEL[label].mark, "writing:serve", label)
            self.assertNotIn(dev.GPU_LIMIT_OFF, BY_LABEL[label].command)
            self.assertIn("R23", BY_LABEL[label].expect)
        self.assertEqual(
            [s.label for s in STEPS if s.mark == "writing:kernel"],
            ["depth/fast-f16-wd0", "depth/fast-q8-wd0", "depth/deep-f16", "depth/deep-q8",
             "ppl/fast-max-base", "ppl/fast-max-q8", "ppl/deep-max-base", "ppl/deep-max-q8",
             "depth-probe/deep", "depth-probe/deep-f16", "ckpt/deep"],
        )  # fmt: skip


FENCE = (
    f"Nov 24 08:01:00 box kernel: Fence expiration time out i915-{DEVICE}:llama-server[4242]:af9c!"
)


class JournalRunner:
    """journalctl's answers by the order of the calls; every argv kept."""

    def __init__(self, *texts: str) -> None:
        self.texts, self.calls = list(texts), []

    def run(self, argv, timeout=None, ok_codes=(0,), input_text=None):
        from unittest import mock

        self.calls.append(argv)
        text = self.texts.pop(0) if self.texts else "-- No entries --\n"
        return mock.Mock(stdout=text, returncode=0 if text.startswith("Nov") else 1)


class FenceTest(unittest.TestCase):
    """R23: a step that puts work on the GPU reads its own fence lines in its window at its end."""

    def test_the_lines_of_its_own_process_in_its_window(self) -> None:
        other = FENCE.replace("llama-server[4242]", "llama-bench[77]")
        runner = JournalRunner(f"{FENCE}\n{other}\n")
        got = dev.fence_lines(
            runner, "2026-11-24 08:00:00 UTC", "2026-11-24 08:30:00 UTC", "[4242]"
        )
        self.assertEqual((got["lines"], got["own"], got["own_lines"]), (2, 1, [FENCE]))
        argv = runner.calls[0]
        self.assertEqual(argv[:6], ["journalctl", "-k", "--since", "2026-11-24 08:00:00 UTC",
                                    "--until", "2026-11-24 08:30:00 UTC"])  # fmt: skip
        self.assertEqual(argv[argv.index("--grep") + 1], dev.FENCE_GREP)
        none = dev.fence_lines(JournalRunner(), "a", "b", "[4242]")
        self.assertEqual((none["lines"], none["own"]), (0, 0))

    def serve(self, place: str, journal: JournalRunner):
        from unittest import mock

        data = {
            "place": place, "started": True, "loaded": True, "unit_pid": 4242, "window": 262144,
            "key_check": {"pass": True}, "known_answer": {"pass": True},
            "load_line": {"slots": 1, "window": 262144, "unified": False},
        }  # fmt: skip
        with (
            mock.patch.object(dev, "_entry", lambda m: m),
            mock.patch.object(dev, "_run_serve", lambda *a, **k: dict(data)),
            mock.patch.object(dev, "_stop_serve", lambda *a: None),
        ):
            return dev.measure_serve(None, journal, "n", "deep", 1, "q8_0", now=lambda: CLOCK)

    def test_a_serve_on_the_gpu_with_a_fence_line_is_cut(self) -> None:
        data, code = self.serve("gpu", JournalRunner(FENCE + "\n"))
        self.assertEqual((code, data["cut"], data["fence"]["own"]), (3, dev.CUT, 1))
        data, code = self.serve("gpu", JournalRunner())
        self.assertEqual((code, data["fence"]["own"]), (0, 0))
        self.assertNotIn("cut", data)

    def test_a_serve_on_the_cpu_leaves_the_kernel_alone(self) -> None:
        journal = JournalRunner(FENCE + "\n")
        data, code = self.serve("cpu", journal)
        self.assertEqual((code, journal.calls), (0, []))
        self.assertNotIn("fence", data)

    def test_the_perplexity_tool_by_its_name(self) -> None:
        line = FENCE.replace("llama-server[4242]", "llama-perplexit[505]")
        out: dict = {}
        cut = dev.ppl_kernel(out, JournalRunner(line + "\n"), "gpu", since="s", now=lambda: CLOCK,
                             gpu_limit_off=False)  # fmt: skip
        self.assertEqual((cut, out["cut"], out["fence"]["own"]), (True, dev.CUT, 1))
        out = {}
        self.assertFalse(dev.ppl_kernel(out, JournalRunner(line + "\n"), "gpu", since="s",
                                        now=lambda: CLOCK, gpu_limit_off=True))  # fmt: skip
        self.assertEqual((out["kernel"]["for_the_pid"], "fence" in out), (1, False))
        out = {}
        journal = JournalRunner(line + "\n")
        self.assertFalse(dev.ppl_kernel(out, journal, "cpu", since="s", now=lambda: CLOCK,
                                        gpu_limit_off=False))  # fmt: skip
        self.assertEqual((out, journal.calls), ({}, []))


class PplLimitTest(unittest.TestCase):
    """A12 part II, point 1: ppl/fast-max-* with the device's value off for the run."""

    setUp = GpuLimitTest.setUp
    tearDown = GpuLimitTest.tearDown
    value = GpuLimitTest.value

    def test_the_tool_runs_at_0_and_20000_comes_back(self) -> None:
        from unittest import mock

        seen = []

        def ppl(*a, **k):
            seen.append((self.value(), k["gpu_limit_off"], k["since"]))
            return {"model": "fast"}, 0

        with mock.patch.object(dev, "_ppl", ppl):
            data, code = dev.measure_ppl(None, None, "n", "fast", "max", None, "f16", "on", False,
                                         gpu_limit_off=True, now=lambda: CLOCK, dri=str(self.root))  # fmt: skip
        self.assertEqual(seen, [("0", True, "2026-11-24 08:00:00 UTC")])
        self.assertEqual(
            (code, self.value(), data["gpu_limit"]["back"]["pass"]), (0, "20000", True)
        )
        with mock.patch.object(dev, "_ppl", lambda *a, **k: ({"model": "fast"}, 0)):
            data, code = dev.measure_ppl(None, None, "n", "fast", "512", 16, "f16", "on", False,
                                         now=lambda: CLOCK, dri=str(self.root))  # fmt: skip
        self.assertNotIn("gpu_limit", data)


class DepthProbeTest(unittest.TestCase):
    """A12 part II, point 2: the first tokens by the model's own tokenizer, the question on D2's
    date, its verdict, the progress lines and the fit of the stretches."""

    def test_the_first_tokens_by_the_serves_tokenizer(self) -> None:
        from unittest import mock

        asked = []

        def requests(pid, key, reqs, runner):
            asked.append(reqs[0])
            if reqs[0]["url"].endswith("/tokenize"):
                return [{"status": 200, "body": json.dumps({"tokens": list(range(10))})}]
            return [{"status": 200, "body": json.dumps({"content": "the first four"})}]

        with (
            mock.patch.object(dev, "_requests", requests),
            mock.patch.object(dev, "_engine_key", lambda: None),
        ):
            text, cut = dev._first_tokens(4242, "the whole log", 4, None)
        self.assertEqual((text, cut), ("the first four", {"asked": 4, "of": 10, "characters": 14}))
        self.assertEqual(asked[0]["body"], {"content": "the whole log"})
        self.assertEqual(asked[1]["body"], {"tokens": [0, 1, 2, 3]})
        with mock.patch.object(dev, "_requests", lambda *a: [{"status": 503, "body": ""}]), \
                mock.patch.object(dev, "_engine_key", lambda: None):  # fmt: skip
            self.assertEqual(
                dev._first_tokens(1, "t", 4, None),
                (None, {"asked": 4, "why": "tokenize: status 503"}),
            )

    def test_the_fit_of_the_stretches(self) -> None:
        def at(n):  # 2 s + 0.001 s per token of depth for every stretch of 2048
            return sum(2 + 0.001 * (a + 1024) for a in range(0, n, 2048))

        points = [(n, at(n)) for n in range(2048, 16385, 2048)] + [(16900, at(16384) + 40.0)]
        fit = dev.stretch_fit(points)
        self.assertEqual((fit["size"], fit["stretches"]), (2048, 8))
        self.assertAlmostEqual(fit["seconds_at_0"], 2.0, places=3)
        self.assertAlmostEqual(fit["seconds_per_token_of_depth"], 0.001, places=9)
        self.assertEqual(fit["misfit_max_s"], 0.0)
        self.assertIsNone(dev.stretch_fit([]))

    def test_the_request_and_its_verdict(self) -> None:
        from unittest import mock

        sent = []
        answer = {"choices": [{"message": {"content": "IPEX-LLM was archived on 2026-01-28."},
                               "finish_reason": "stop", "logprobs": {"content": []}}],
                  "timings": {"prompt_n": 16420}, "usage": {}}  # fmt: skip
        log = "\n".join(
            f"0.00.0 I slot print_timing: id  0 | task 0 | prompt processing, n_tokens = {n}, "
            f"progress = 0.{n // 2048}, t = {n / 100:.2f} s / 100.00 tokens per second"
            for n in range(2048, 16385, 2048)
        )

        def requests(pid, key, reqs, runner):
            sent.append(reqs[0]["body"])
            return [{"status": 200, "body": json.dumps(answer), "seconds": 170.0}]

        with (
            mock.patch.object(dev, "_entry", lambda m: m),
            mock.patch.object(
                dev, "_run_serve", lambda *a, **k: {"loaded": True, "unit_pid": 4242}
            ),
            mock.patch.object(dev, "_texts", lambda: {"docs__decision_log.md": "the whole log"}),
            mock.patch.object(
                dev, "_first_tokens", lambda pid, t, n, r: ("the cut log", {"asked": n})
            ),
            mock.patch.object(dev, "_requests", requests),
            mock.patch.object(dev, "_engine_key", lambda: None),
            mock.patch.object(dev, "_process_fields", lambda h, p: {}),
            mock.patch.object(dev, "_serve_log", lambda n: log),
            mock.patch.object(dev, "_stop_serve", lambda *a: None),
        ):
            data, code = dev.measure_depth(None, None, "n", "fast-vision", "q8_0", first_tokens=16384,
                                           now=lambda: CLOCK)  # fmt: skip
        self.assertEqual(code, 0)
        self.assertEqual(
            sent[0]["messages"][0]["content"], "the cut log\n\n" + dev.T06A_QUESTION_PROBE
        )
        depth = data["depth"]
        self.assertEqual((depth["pass"], depth["why"]), (True, "date True"))
        self.assertEqual(depth["first_tokens"], {"asked": 16384})
        self.assertEqual(len(depth["progress_lines"]), 8)
        self.assertEqual(depth["fit"]["stretches"], 8)
        self.assertNotIn("kernel", depth)  # a CPU entry: the kernel is not read


class A13JudgeTest(unittest.TestCase):
    """A13 point 2: the verdict is on the date, not on the characters."""

    def test_the_dashes_of_deep_moes_answer_count_as_hyphens(self) -> None:
        recorded = "Intel archived IPEX‑LLM on 2026‑01‑28."
        self.assertEqual(dev.judge_trial(recorded, "date"), (True, "date True"))
        self.assertEqual(dev.judge_trial("on 2026–01–28", "date")[0], True)
        self.assertEqual(dev.judge_trial("on 2026−01−28", "date")[0], True)
        self.assertEqual(dev.judge_trial("on 2026‑01‑29", "date")[0], False)
        self.assertEqual(dev.as_hyphens("a‐b—c−d~e"), "a-b-c-d~e")

    def test_the_known_answers_judge_is_the_products(self) -> None:
        import inspect

        self.assertNotIn("as_hyphens", inspect.getsource(dev.engine.judge))


PPL_BASE_LOG = (
    "0.12.546.414 I perplexity: saving all logits to /e/ppl-m-512.base\n"
    "0.15.508.314 I perplexity: 2.80 seconds per pass - ETA 0.73 minutes\n"
    "[1]15.9612,[2]18.6867,\n"
    "1.22.120.007 I Final estimate: PPL = 15.4783 +/- 0.69511\n"
)
PPL_REFUSED_LOG = (
    "0.13.824.020 E perplexity: you need at least 136192 tokens to evaluate perplexity with a context of 68096\n"
    "0.13.824.020 E perplexity: the data file you provided tokenizes to only 106452 tokens\n"
)


class A13PplTest(unittest.TestCase):
    """A13 point 3: the result decides (D3, D4), the base stays (D1), the chunk by the tool's
    rule and the corrected memory rule (D2), the group read while it exists (D5)."""

    def test_the_text_as_the_tool_reads_it(self) -> None:
        self.assertEqual(dev.as_the_tool_reads("log\n\n"), "log\n")
        self.assertEqual(dev.as_the_tool_reads("log"), "log")

    def test_the_tools_count_is_taken_of_that_text(self) -> None:
        from unittest import mock

        seen = []

        class Runner:
            def run(self, argv, timeout=None, ok_codes=(0,), input_text=None):
                seen.append((argv, input_text))
                return mock.Mock(stdout="[1, 2]\nTotal number of tokens: 106452\n", returncode=0)

        entry = manifest.load()[0]
        self.assertEqual(dev.tool_tokens(Runner(), entry, "the log\n"), 106452)
        argv, text = seen[0]
        self.assertEqual(text, "the log")
        self.assertEqual(argv[:4], ["runuser", "-u", defaults.ENGINE_USER, "--"])
        self.assertTrue(argv[4].endswith("/llama-tokenize"))
        self.assertIn("--stdin", argv)

    def test_the_tools_half_of_the_text_binds(self) -> None:
        b = dev.chunk_bounds(tokens=10000, window=262144, vocab=100, batch=2048, need_one=1000,
                             load_window=262144, per_token=2, available=10**9)  # fmt: skip
        self.assertEqual(
            (b["bound_tool"], b["chunk"], b["binds"]), (4608, 4608, "the tool's half of the text")
        )
        self.assertEqual(b["arithmetic"]["chunk_values_4CV"], 4 * 4608 * 100)
        self.assertEqual(b["arithmetic"]["batch_outputs_4BV"], 4 * 2048 * 100)
        self.assertEqual(b["arithmetic"]["need_at_C"], 1000 - 2 * 262144 + 2 * 4608)

    def test_memory_binds_with_four_bytes_and_the_batch(self) -> None:
        kw = {"tokens": 10**6, "window": 262144, "vocab": 1000, "batch": 2048, "need_one": 600000,
              "load_window": 1000, "per_token": 100}  # fmt: skip
        # 4 C V + 4 B V + need(C) at C = 8192: 32768000 + 8192000 + 1319200 = 42279200
        b = dev.chunk_bounds(**kw, available=42279200)
        self.assertEqual((b["bound_memory"], b["chunk"], b["binds"]), (8192, 8192, "memory"))
        self.assertEqual(b["arithmetic"]["total"], 42279200)
        self.assertEqual(dev.chunk_bounds(**kw, available=42279199)["chunk"], 7680)
        self.assertEqual(b["bound_tool"], 262144)  # never above the window

    def test_the_chunk_of_a_base_file(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "b"
            path.write_bytes(b"_logits_" + (52736).to_bytes(4, "little") + b"\x00" * 8)
            self.assertEqual(dev.base_chunk(str(path)), 52736)
            path.write_bytes(b"_other__" + (52736).to_bytes(4, "little"))
            self.assertIsNone(dev.base_chunk(str(path)))
            self.assertIsNone(dev.base_chunk(str(Path(d) / "none")))

    def test_the_result_decides_never_the_exit_code(self) -> None:
        ok = dev.ppl_verdict(PPL_BASE_LOG, compare=False, base_size=2026356628)
        self.assertEqual(ok["result"], True)
        self.assertEqual(ok["final"], ["Final estimate: PPL = 15.4783 +/- 0.69511"])
        refused = dev.ppl_verdict(PPL_REFUSED_LOG, compare=False, base_size=12)
        self.assertEqual(
            (refused["result"], refused["why"]), (False, "no result: no final estimate")
        )
        self.assertEqual(refused["error_lines"], PPL_REFUSED_LOG.splitlines())
        header_only = dev.ppl_verdict(PPL_BASE_LOG, compare=False, base_size=12)
        self.assertEqual(header_only["result"], False)
        self.assertIn("12 bytes", header_only["why"])
        gone = "0.08.024.992 E kl_divergence: failed to open /e/ppl-m-512.base\n"
        missing = dev.ppl_verdict(gone, compare=True, base_size=None)
        self.assertEqual((missing["result"], missing["error_lines"]), (False, [gone.strip()]))
        kld = "Mean    KLD:   0.004831 ±   0.000133\nSame top p: 95.098 ± 0.338 %\n"
        self.assertEqual(dev.ppl_verdict(kld, compare=True, base_size=None)["result"], True)

    def test_the_final_estimate_after_the_etas_text_without_a_line_end(self) -> None:
        lead = "0.15.021.260 I perplexity: 13.86 seconds per pass - ETA 0.30.151.226 I Final estimate: PPL = 43.9194 +/- 3.58354\n"
        self.assertEqual(
            dev.ppl_verdict(lead, compare=False, base_size=99)["final"],
            ["Final estimate: PPL = 43.9194 +/- 3.58354"],
        )

    def test_the_measured_one_slot_load(self) -> None:
        with tempfile.TemporaryDirectory() as d:

            def put(name, **data):
                (Path(d) / name).write_text(json.dumps(data))

            put("serve-deep-f16-1-1.json", started=True, slots=1, need=10, window=100)
            put("serve-deep-f16-1-2.json", started=True, slots=1, need=11, window=100)
            put("serve-deep-f16-1-2.latest.json", model="deep")
            put("serve-deep-moe-f16-1-1.json", started=True, slots=1, need=99, window=50)
            put("serve-deep-q8-1-1.json", started=True, slots=1, need=7, window=100)
            self.assertEqual(
                dev.one_slot_load("deep", "f16", d), {"need": 11, "window": 100, "attempt": 2}
            )
            self.assertEqual(dev.one_slot_load("deep-moe", "f16", d)["need"], 99)
            self.assertEqual(dev.one_slot_load("deep", "q8_0", d)["need"], 7)
            self.assertIsNone(dev.one_slot_load("fast", "f16", d))

    def test_a_counter_that_could_not_be_read_is_named_absent(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            unit = Path(d) / "u.service"
            unit.mkdir()
            (unit / "memory.peak").write_text("4096\n")
            got = dev._group_counters("u.service", root=d)
            self.assertEqual(got["memory.peak"], 4096)
            self.assertEqual(got["absent"], ["memory.current", "memory.events", "memory.stat"])
            self.assertEqual(
                dev._group_counters("gone.service", root=d), {"absent": list(dev.GROUP_COUNTERS)}
            )

    def test_the_tools_counters_stand_as_absent_with_their_cause(self) -> None:
        """A14 point 2: systemd removes the tool's group when its service enters "exited", so
        run_tool_unit reads no counter; the four stand as absent with that cause."""
        from unittest import mock

        calls = []
        states = ["ActiveState=active\nSubState=running\n", "ActiveState=active\nSubState=exited\n",
                  "Result=success\nExecMainCode=1\nExecMainStatus=0\n"]  # fmt: skip

        class Runner:
            def run(self, argv, timeout=None, ok_codes=(0,), input_text=None):
                calls.append(argv[:2])
                out = states.pop(0) if argv[:2] == ["systemctl", "show"] else ""
                return mock.Mock(stdout=out, returncode=0, stderr="")

        with mock.patch.object(dev, "_group_counters", side_effect=AssertionError("read")):
            ran = dev.run_tool_unit(Runner(), ["systemd-run", "x"], "u", sleep=lambda s: None)
        self.assertEqual((ran["exit"], ran["unit"]["Result"]), (0, "success"))
        self.assertEqual(
            calls,
            [["systemd-run", "x"], ["systemctl", "show"], ["systemctl", "show"],
             ["systemctl", "show"], ["systemctl", "stop"], ["systemctl", "reset-failed"]],
        )  # fmt: skip
        self.assertEqual(dev.PPL_GROUP_ABSENT["absent"], list(dev.GROUP_COUNTERS))
        self.assertIn(
            "src/core/service.c lines 1262 to 1265 at v255.4", dev.PPL_GROUP_ABSENT["why"]
        )

    def test_the_tools_unit_is_a_measuring_unit_kept_for_its_result(self) -> None:
        props = dev.ppl_props(
            "symbiont-t06a-serve-p", ["/bin/tool"], bound=4321, gpu=True, log="/l"
        )
        for prop in ("MemoryMax=4321", "MemorySwapMax=0", "OOMScoreAdjust=1000", "RemainAfterExit=yes",
                     f"ReadWritePaths={dev.T06A_ENGINE_DIR}"):  # fmt: skip
            self.assertIn(prop, props)
        self.assertNotIn("--wait", props)
        self.assertNotIn("--collect", props)
        self.assertEqual(props[-1], "/bin/tool")

    def ppl(self, d, *, ctx, cache, compare, log, chunks=None, tokens=106452, available=10**12):
        from unittest import mock

        from symbiont_install import gguf

        entry = manifest.load()[0]
        seen: dict = {}

        def tool_unit(runner, props, unit, **k):
            seen["argv"] = props
            return {"started": True, "exit": 0, "unit": {"Result": "success"}}

        header = mock.Mock(vocabulary=100, context_length=262144)
        with (
            mock.patch.object(dev, "T06A_ENGINE_DIR", d),
            mock.patch.object(dev, "_entry", lambda m: entry),
            mock.patch.object(dev, "_place", lambda e: "gpu"),
            mock.patch.object(gguf, "read", lambda p: header),
            mock.patch.object(dev, "tool_tokens", lambda r, e, t: tokens),
            mock.patch.object(dev, "one_slot_load", lambda m, c: {"need": 1000, "window": 262144, "attempt": 1}),
            mock.patch.object(dev, "cache_per_token", lambda e, c: 2),
            mock.patch.object(dev, "_meminfo", lambda h: {"MemAvailable": available}),
            mock.patch.object(dev, "run_tool_unit", tool_unit),
            mock.patch.object(dev, "_serve_log", lambda n: log),
            mock.patch.object(dev, "ppl_kernel", lambda *a, **k: False),
        ):  # fmt: skip
            (Path(d) / "decision_log.md").write_text("the log\n")
            data, code = dev._ppl(None, None, "n", entry.name, ctx, chunks, cache, "on", compare,
                                  since="s", gpu_limit_off=False, now=lambda: CLOCK)  # fmt: skip
        return data, code, seen.get("argv")

    def test_a_base_run_at_the_largest_chunk_and_its_pair(self) -> None:
        entry = manifest.load()[0]
        with tempfile.TemporaryDirectory() as d:
            base = Path(d) / f"ppl-{entry.name}-max.base"
            data, code, argv = self.ppl(
                d, ctx="max", cache="f16", compare=False, log=PPL_REFUSED_LOG
            )
            self.assertEqual(data["largest_chunk"]["chunk"], 53248 - 512)  # 106452 // 2 = 53226
            self.assertEqual(argv[argv.index("-c") + 1], "52736")
            self.assertEqual(
                (code, data["result"], data["group"]), (3, False, dev.PPL_GROUP_ABSENT)
            )
            base.write_bytes(b"_logits_" + (52736).to_bytes(4, "little") + b"\x00" * 64)
            data, code, _ = self.ppl(d, ctx="max", cache="f16", compare=False, log=PPL_BASE_LOG)
            self.assertEqual((code, data["result"]), (0, True))
            kld = "Mean    KLD:   0.004831 ±   0.000133\n"
            data, code, argv = self.ppl(
                d, ctx="max", cache="q8_0", compare=True, log=kld, available=1
            )
            self.assertEqual((code, data["chunk"], data["chunk_from_base"]), (0, 52736, 52736))
            self.assertEqual(argv[argv.index("-c") + 1], "52736")
            self.assertTrue(base.exists())  # D1: the base stays for a later reader

    def test_a_comparing_run_without_its_base_fails(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            gone = "0.08.024.992 E kl_divergence: failed to open /e/base\n"
            data, code, _ = self.ppl(d, ctx="512", chunks=16, cache="f16", compare=True, log=gone)
            self.assertEqual(
                (code, data["result"], data["error_lines"]), (3, False, [gone.strip()])
            )
            data, code, argv = self.ppl(d, ctx="max", cache="q8_0", compare=True, log="")
            self.assertEqual((code, data["started"], argv), (3, False, None))

    def test_a_one_slot_load_starts_against_its_own_measured_figure(self) -> None:
        from unittest import mock

        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "serve-deep-f16-1-1.json").write_text(
                json.dumps({"started": True, "slots": 1, "need": 38016643072, "window": 262144})
            )
            with mock.patch.object(dev, "T06A_DIR", d):
                earlier = dev._earlier("deep", "f16")
            self.assertEqual(earlier, {"one": 38016643072, "base": None, "per_window": None})
            entry = manifest.load()[0]
            self.assertEqual(
                dev._predicted_need(entry, "gpu", 1, "f16", 262144, earlier), 38016643072
            )


class A13ListTest(unittest.TestCase):
    """A13 point 4: the 16-bit probes after the 8-bit ones."""

    def test_the_sixteen_bit_probes(self) -> None:
        order = [s.label for s in STEPS]
        for model, mark in (("deep", "writing:kernel"), ("fast-vision", "writing:serve"),
                            ("deep-moe", "writing:serve")):  # fmt: skip
            st = BY_LABEL[f"depth-probe/{model}-f16"]
            self.assertEqual((dev.long_kind(st), st.mark), ("depth", mark))
            self.assertIn(f"measure depth {model} --cache f16", st.command)
            self.assertIn("--first-tokens 16384", st.command)
            self.assertEqual(dev.GPU_LIMIT_OFF in st.command, model == "deep")
            self.assertLess(order.index("depth-probe/deep-moe"), order.index(st.label))
            self.assertLess(order.index(st.label), order.index("engine/start-chat"))


class MeasurementsReportTest(unittest.TestCase):
    """measurements.txt carries the probes, a base run's final estimate, and "not run" for a step
    of the list that left no output (A14 point 1: the held runs)."""

    def test_the_probes_a_base_run_and_the_steps_not_run(self) -> None:
        outputs = {
            "depth-probe/deep": {"depth": {"status": 200, "seconds": 1.5, "timings": {},
                                           "fit": {"seconds_at_0": 2.0}, "why": "date True"}},
            "ppl/fast-max-base": {"chunk": 48128, "result": True, "lines": [],
                                  "final": ["Final estimate: PPL = 5.7765 +/- 0.06327"],
                                  "group": dev.PPL_GROUP_ABSENT},
        }  # fmt: skip

        def fetched(label: str, part: str = "stdout") -> str:
            return json.dumps(outputs[label]) if label in outputs else ""

        lines = dev.measurements_report_t06a(fetched, {}, Path("."))
        probe = next(x for x in lines if x.startswith("  depth-probe/deep:"))
        self.assertIn("fit {'seconds_at_0': 2.0}", probe)
        base = next(x for x in lines if x.startswith("  ppl/fast-max-base:"))
        self.assertIn(
            "chunk 48128, result True, ['Final estimate: PPL = 5.7765 +/- 0.06327']", base
        )
        self.assertIn("'absent': ['memory.peak'", base)
        self.assertIn("  depth/deep-f16: not run", lines)
        self.assertIn("  ppl/deep-max-q8: not run", lines)


CKPT_LOG = """0.00.020.730 I srv    load_model: loading model '/srv/m.gguf'
0.31.002.118 T slot create_check: id  0 | task 0 | created context checkpoint 1 of 32 (pos_min = 0, pos_max = 8191, n_tokens = 8192, size = 62.813 MiB)
0.58.441.905 T slot create_check: id  0 | task 0 | created context checkpoint 2 of 32 (pos_min = 8192, pos_max = 15898, n_tokens = 15899, size = 62.813 MiB)
1.02.511.004 T slot create_check: id  0 | task 0 | created context checkpoint 3 of 32 (pos_min = 15899, pos_max = 16410, n_tokens = 16411, size = 63.500 MiB)
1.02.600.004 I slot print_timing: id  0 | task 0 | prompt processing, n_tokens =  16415, progress = 1.00, t = 62.60 s / 262.2 tokens per second
"""


class Part0Test(unittest.TestCase):
    """R29: the size of one checkpoint, before the build (stage 2, part 0)."""

    def test_the_steps_and_their_order(self) -> None:
        part = [s.label for s in STEPS if s.section.startswith("stage 2, part 0")]
        self.assertEqual(
            part,
            ["upload/tree-p0", "probe/tree-p0", "engine/stop-chat-p0", "probe/stopped-p0",
             "serve/dir-p0", "serve/texts-p0", "ckpt/fast", "ckpt/deep", "ckpt/fast-vision",
             "ckpt/deep-moe", "engine/start-chat-p0", "probe/status-p0", "serve/clean-p0",
             "local/record-p0"],
        )  # fmt: skip
        order = [s.label for s in STEPS]
        self.assertLess(order.index("local/record-s1"), order.index("upload/tree-p0"))
        self.assertLess(order.index("local/record-p0"), order.index("probe/connect-s2"))
        for model in ("fast", "deep", "fast-vision", "deep-moe"):
            st = BY_LABEL[f"ckpt/{model}"]
            self.assertEqual((dev.long_kind(st), dev.stage_of(st)), ("depth", 2))
            self.assertIn(f"measure depth {model} --cache q8_0 --first-tokens 16384", st.command)
            self.assertIn("--checkpoints", st.command)
            self.assertEqual(dev.GPU_LIMIT_OFF in st.command, model == "deep")
            self.assertEqual(st.mark, "writing:kernel" if model == "deep" else "writing:serve")
        self.assertIn("R23", BY_LABEL["ckpt/fast"].expect)
        self.assertEqual(dev.STDIN_STEPS["upload/tree-p0"], "archive")
        self.assertEqual(dev.STDIN_STEPS["serve/texts-p0"], "texts")

    def test_the_server_logs_at_trace_level(self) -> None:
        from unittest import mock

        entry = manifest.load()[0]
        with mock.patch.object(dev.engine, "read_state", lambda p: {}):
            plain = dev.serve_argv(entry, "gpu", slots=1, cache="q8_0", fa="on", window=262144,
                                   threads=4, unit="u")  # fmt: skip
            traced = dev.serve_argv(entry, "gpu", slots=1, cache="q8_0", fa="on", window=262144,
                                    threads=4, unit="u", verbosity=dev.CKPT_VERBOSITY)  # fmt: skip
        self.assertNotIn("-lv", plain)
        self.assertEqual(traced[-2:], ["-lv", "4"])

    def test_the_reading_of_the_checkpoint_lines(self) -> None:
        got = dev.checkpoint_reading(CKPT_LOG)
        self.assertEqual((got["count"], got["of"], got["largest_mib"]), (3, [32], "63.500"))
        self.assertEqual(got["size_bytes"], 66584576)  # 63.5 MiB
        self.assertEqual(got["checkpoint_ram"], 32 * 66584576)
        self.assertTrue(got["lines"][0].startswith("created context checkpoint 1 of 32"))

    def test_no_line_derives_nothing(self) -> None:
        got = dev.checkpoint_reading("0.00.020.730 I srv    load_model: loading model\n")
        self.assertEqual((got["count"], got["size_bytes"], got["checkpoint_ram"]), (0, None, None))
        self.assertIn("nothing derived", got["why"])
        mixed = CKPT_LOG.replace("checkpoint 3 of 32", "checkpoint 3 of 16")
        got = dev.checkpoint_reading(mixed)
        self.assertEqual((got["of"], got["checkpoint_ram"]), ([16, 32], None))

    def test_the_growth_over_the_request(self) -> None:
        self.assertEqual(
            dev.instance_growth(
                {"RssAnon": 10, "drm_resident": 5}, {"RssAnon": 25, "drm_resident": 9}
            ),
            {"RssAnon": 15, "drm_resident": 4},
        )
        self.assertEqual(
            dev.instance_growth({}, {"RssAnon": 1}), {"RssAnon": None, "drm_resident": None}
        )

    def test_a_fence_line_of_the_serve_cuts_fasts_result(self) -> None:
        from unittest import mock

        served = {"place": "gpu", "unit_pid": 4242, "checkpoints": {"count": 3}}
        with (
            mock.patch.object(dev, "_depth", lambda *a, **k: (dict(served), 0)),
            mock.patch.object(dev, "fence_lines", lambda r, s, u, own: {"own": 1 if own == "[4242]" else 0}),
        ):  # fmt: skip
            data, code = dev.measure_depth(None, None, "n", "fast", "q8_0", first_tokens=16384,
                                           checkpoints=True, now=lambda: CLOCK)  # fmt: skip
        self.assertEqual((code, data["cut"]), (3, dev.CUT))
        quiet = {"place": "cpu", "unit_pid": 7}
        with mock.patch.object(dev, "_depth", lambda *a, **k: (dict(quiet), 0)):
            data, code = dev.measure_depth(None, None, "n", "deep-moe", "q8_0", first_tokens=16384,
                                           checkpoints=True, now=lambda: CLOCK)  # fmt: skip
        self.assertEqual((code, "fence" in data), (0, False))


class Stage2ListTest(unittest.TestCase):
    """R30 (A15) and addendum 1's R25: stage 2's list after the thread's answer to part 0."""

    def labels(self) -> list[str]:
        return [s.label for s in STEPS if dev.stage_of(s) == 2]

    def test_the_trials_order(self) -> None:
        trial = [x for x in self.labels() if x.startswith("trial/")]
        self.assertEqual(
            trial,
            [
                "trial/body-vault",
                "trial/body-studio",
                "trial/silence-vault",
                "trial/silence-studio",
                "trial/doc-under",
                "trial/doc-above",
                "trial/refuse-idle",
                "trial/refuse-busy",
                "trial/two",
                "trial/log-fast",
                "trial/log-deep",
                "trial/log-fast-vision",
                "trial/log-deep-moe",
            ],
        )
        for label in trial:
            self.assertEqual(dev.long_kind(BY_LABEL[label]), "trial", label)
            self.assertEqual(BY_LABEL[label].mark, "writing:requests")
        self.assertIn("--model deep-moe", BY_LABEL["trial/refuse-idle"].command)
        self.assertIn("--model fast", BY_LABEL["trial/refuse-busy"].command)

    def test_the_runs_not_made_are_absent(self) -> None:
        # D113: trial/review-<m>, trial/fill-<m> and trial/doc-whole are not made
        for label in self.labels():
            self.assertFalse(label.startswith(dev.T06A_NOT_MADE), label)

    def test_the_three_waits_are_r30_hs_sums_with_their_locators(self) -> None:
        waits = dev.T06A_RUN_WAITS
        self.assertEqual(set(waits), {"run/06-s2", "run/all-s2", "run/all-again-s2"})
        self.assertEqual(round(0.8 + 5.163 + 5.179 + 3.5 + 38.0 + 0.6, 1), waits["run/06-s2"][0])
        for label, (parts, _note) in dev.T06A_RUN_SUMS.items():
            self.assertEqual(round(sum(s for _w, s, _l in parts), 1), waits[label][0], label)
        parts = (20.9, 0.6, 1.7, 1.7, 0.6, 13.9, 3.586, 11.3, 0.622, 70.9, 3.708, 8.0, 1.237,
                 0.8, 66.0, 1.5, 1.7)  # fmt: skip
        self.assertEqual(round(sum(parts), 1), waits["run/all-s2"][0])
        self.assertEqual(waits["run/all-again-s2"][0], 20.9)
        for label, (_s, where) in waits.items():
            self.assertIn("t0", where, label)  # each names its row
            self.assertEqual(BY_LABEL[label].command.split()[0], "start")
        self.assertIn("A15 point 3", waits["run/06-s2"][1])

    def test_probe_help_quotes_ctxcp(self) -> None:
        self.assertEqual(
            dev.HELP_QUOTES["-ctxcp,"],
            "max number of context checkpoints to create per slot (default: 32)",
        )
        self.assertIn("-ctxcp", BY_LABEL["probe/help-s2"].expect)

    def test_the_order_of_the_runs_the_reboot_and_the_trial(self) -> None:
        order = self.labels()
        for a, b in (
            ("run/06-s2", "probe/front-doors-s2"),
            ("probe/front-doors-s2", "run/all-s2"),
            ("run/all-s2", "probe/terms-s2"),
            ("probe/oom-s2", "box/reboot-s2"),
            ("box/reboot-s2", "wait/unlock-s2"),
            ("wait/stacks-s2", "probe/i915-limit"),
            ("probe/after-boot-chat-studio", "trial/body-vault"),
            ("trial/log-deep-moe", "measure/vm-trial"),
            ("probe/fence-trial", "max/look"),
            # A16 point 3: the further invocation after part 3's probes, before the reboot
            ("probe/oom-s2", "probe/marks-before2"),
            ("probe/marks-before2", "run/all-again-s2"),
            ("run/all-again-s2", "probe/marks-after2"),
            ("probe/marks-after2", "box/reboot-s2"),
        ):
            self.assertLess(order.index(a), order.index(b), (a, b))
        self.assertEqual(order.count("box/reboot-s2"), 1)  # R24: one reboot
        self.assertEqual(dev.codes_for(BY_LABEL["box/reboot-s2"]), (0, 255))
        self.assertEqual(dev.codes_for(BY_LABEL["probe/fence-trial"]), (1,))
        self.assertEqual(dev.codes_for(BY_LABEL["dry/all-s2"]), (1,))  # 09 not implemented
        # the host name fills the redaction and is never written under the run folder
        self.assertLessEqual({"probe/hostname", "probe/hostname-s2"}, dev.NO_OUTPUT)

    def test_the_run_verdicts(self) -> None:
        def final(phase, msg="", **data):
            return {"phase": phase, "step": None, "status": "done", "msg": msg, "data": data}

        ip = dev.IN_PLACE
        s06 = BY_LABEL["run/06-s2"]
        resized = [
            {"instance": k, "memory_before_gib": 12, "memory_after_gib": 4}
            for k in ("vault", "studio")
        ]
        self.assertIsNone(
            dev.phase_verdict_t06a(s06, 0, {"06_kvm": final("06_kvm", domains_resized=resized)})
        )
        self.assertIn(
            "resized",
            dev.phase_verdict_t06a(
                s06, 0, {"06_kvm": final("06_kvm", domains_resized=resized[:1])}
            ),
        )
        finals = {p: final(p, ip) for p in dev.PHASES_T06}
        finals["09_security"] = {"phase": "09_security", "step": None, "status": "failed",
                                 "msg": "not implemented yet (x)"}  # fmt: skip
        slots = {n: {"n": 2} for n in ("fast", "fast-vision", "deep", "deep-moe")}
        slots |= {"embed": {"n": 1}, "rerank": {"n": 1}}
        for p in ("00_preflight", "04_engine", "05_models", "07_vm_stacks"):
            finals[p] = final(p)
        finals["05_models"]["data"] = {"slots": slots}
        finals["04_engine"]["data"] = {"reboot_due": True}
        sall = BY_LABEL["run/all-s2"]
        self.assertIsNone(dev.phase_verdict_t06a(sall, 1, finals))
        finals["05_models"]["data"] = {"slots": {**slots, "deep": {"n": 1}}}
        self.assertIn("R30 b expects", dev.phase_verdict_t06a(sall, 1, finals))
        finals["05_models"]["data"] = {"slots": slots}
        finals["04_engine"]["data"] = {"reboot_due": False}
        self.assertIn("no reboot due", dev.phase_verdict_t06a(sall, 1, finals))
        again = {p: final(p, ip) for p in dev.PHASES_T06}
        again["00_preflight"] = final("00_preflight")
        again["09_security"] = finals["09_security"]
        again["04_engine"]["data"] = {"reboot_due": True}  # before the reboot (A16 point 3)
        self.assertIsNone(dev.phase_verdict_t06a(BY_LABEL["run/all-again-s2"], 1, again))
        again["04_engine"]["data"] = {"reboot_due": False}
        self.assertIn(
            "no reboot due", dev.phase_verdict_t06a(BY_LABEL["run/all-again-s2"], 1, again)
        )
        again["04_engine"]["data"] = {"reboot_due": True}
        again["05_models"] = final("05_models")
        self.assertIn("ran again", dev.phase_verdict_t06a(BY_LABEL["run/all-again-s2"], 1, again))


class Stage2DriverTest(LongStepTest):
    """The driver's waits of stage 2 (R30 h) and the trial's stops at its polls (R31, R12 b,
    addendum 1 f): reported, the unit or the request left running (D96)."""

    def stage2(self, ssh) -> dev.Driver:
        d = self.driver(ssh)
        d.stage = 2
        return d

    # A17 point 5: an installer run followed by its counters, its events and its reports

    def run_box(self, schedule: list[list[dict]], states: list[str], counters: list[dict]):
        """``schedule[i]``: the events visible at poll i; ``states[i]``: the unit's state."""

        class Box(FakeSSH):
            polls = -1

            def run(box, argv, timeout, stdin=None):  # noqa: N805 - the fake's own self
                command = argv[-1] if argv and argv[0] == "ssh" else ""
                if command.startswith("systemctl show -p ActiveState"):
                    box.polls += 1
                    state = states[min(box.polls, len(states) - 1)]
                    return Result(0, state.encode())
                if command.startswith(dev.BOX + " show progress --from"):
                    start = int(command.split("--from")[1].split()[0])
                    visible = schedule[min(max(box.polls, 0), len(schedule) - 1)]
                    return Result(
                        0, "".join(json.dumps(e) + "\n" for e in visible[start:]).encode()
                    )
                if " measure progress " in command and "--kind install" in command:
                    c = counters[min(max(box.polls, 0), len(counters) - 1)]
                    return Result(0, json.dumps({"counters": c}).encode())
                if command.endswith("show progress --count"):
                    return Result(0, b"0\n")
                return super().run(argv, timeout, stdin)

        return Box()

    RUNNING = "ActiveState=active\nSubState=running\nExecMainStatus=0\n"
    ENDED = "ActiveState=active\nSubState=exited\nExecMainStatus=0\n"

    def ev(self, step, status, msg="", second=0, **data):
        e = {"ts": f"2026-11-25T03:00:{second:02d}.000Z", "phase": "06_kvm", "step": step,
             "status": status, "pct": None, "msg": msg}  # fmt: skip
        if data:
            e["data"] = data
        return e

    def final06(self, second=50):
        resized = [
            {"instance": k, "memory_before_gib": 12, "memory_after_gib": 4}
            for k in ("vault", "studio")
        ]
        return self.ev(None, "done", "", second, domains_resized=resized)

    def report(self, second=10):
        return self.ev("domains", "running", "the Vault's shutdown: still working after 5 s; the measured duration is 5.179 s",
                       second, waiting_for="the Vault's shutdown", elapsed_s=5.2, measured_s=5.179, report=1)  # fmt: skip

    def test_a_report_whose_step_ended_at_the_poll_goes_on_and_is_recorded(self) -> None:
        begin = [
            self.ev(None, "running", "KVM"),
            self.ev("domains", "running", "the two domains", 1),
        ]
        done = [
            *begin,
            self.report(10),
            self.ev("domains", "done", "", 12),
            self.ev("boot", "running", "", 13),
            self.final06(),
        ]
        box = self.run_box([begin, done], [self.RUNNING, self.ENDED], [{}])
        d = self.stage2(box)
        self.assertEqual(d.run(only="run/06-s2"), 0, self.said)
        self.assertTrue(
            any("the installer reports: 06_kvm domains" in s for s in self.said), self.said
        )
        self.assertTrue(
            any("ended late, after 7.2 s against its measured 5.179 s" in s for s in self.said),
            self.said,
        )
        out = next((self.tmp / "runs").glob("*_T06a"))
        last = json.loads((out / "commands.jsonl").read_text().splitlines()[-1])
        self.assertEqual((last["label"], last["status"]), ("run/06-s2", "done"))
        self.assertIn("ended late", last["note"])
        self.assertIn("R30 h's sum 53.2 s, a report that ends nothing", last["note"])

    def test_a_report_whose_step_is_open_at_the_poll_stops(self) -> None:
        open_ = [
            self.ev(None, "running", "KVM"),
            self.ev("domains", "running", "", 1),
            self.report(10),
        ]
        box = self.run_box([open_], [self.RUNNING], [{}])
        d = self.stage2(box)
        self.assertEqual(d.run(only="run/06-s2"), 3)
        self.assertIn(
            "a wait of the installer ran out (D96): the Vault's shutdown, past its measured 5.179 s",
            self.said[-1],
        )
        self.assertIn("runs on, --resume re-attaches on the thread's word", self.said[-1])
        self.assertFalse(
            any("systemctl stop" in c[-1] or "systemctl kill" in c[-1] for c in box.calls)
        )
        self.assertEqual(d.state["units"]["run/06-s2"]["reported"], [2])

    def test_a_quiet_guest_side_step_does_not_read_as_a_hang(self) -> None:
        boot = [self.ev(None, "running", "KVM"), self.ev("boot", "running", "SSH by key", 1)]
        same = {"symbiont-install-t06a-06-s2-1.service": counter(5)}
        box = self.run_box([boot, boot, boot, boot, [*boot, self.final06()]],
                           [self.RUNNING] * 4 + [self.ENDED], [same])  # fmt: skip
        self.assertEqual(self.stage2(box).run(only="run/06-s2"), 0, self.said)
        self.assertTrue(
            any(
                "06_kvm boot: the work is in the guest: no counter is read" in s for s in self.said
            ),
            self.said,
        )
        self.assertTrue(any("polled every 15 s (POLL_S; A17)" in s for s in self.said), self.said)

    def test_a_quiet_host_side_step_reads_as_a_hang(self) -> None:
        host = [
            self.ev(None, "running", "KVM"),
            self.ev("sockets", "running", "the engine's ports", 1),
        ]
        same = {"symbiont-install-t06a-06-s2-1.service": counter(5)}
        box = self.run_box([host], [self.RUNNING], [same])
        self.assertEqual(self.stage2(box).run(only="run/06-s2"), 3)
        self.assertIn("no new event and no work counter", self.said[-1])
        self.assertIn("at 06_kvm sockets (6.2)", self.said[-1])
        self.assertIn("left running", self.said[-1])

    def test_the_sums_are_printed_part_by_part(self) -> None:
        events = [self.ev(None, "running", "KVM", 0), self.final06(40)]
        lines = dev.sums_beside("run/06-s2", events)
        self.assertEqual(
            lines[0],
            "run/06-s2: elapsed 40.0 s by its events; R30 h's sum 53.2 s, a report that ends nothing",
        )
        self.assertIn("  part: the boot step of both VMs 38 s (row t05_phase06_times)", lines)
        self.assertIn("  phase 06_kvm: 40.0 s", lines)

    def trial_stop(self, trial: dict) -> int:
        poll = running({"s.service": counter(1)}, trial=trial)
        ssh = ProgressSSH([poll, poll])
        return self.stage2(ssh).run(only="trial/log-fast")

    def test_a_fence_line_of_the_engine_stops_the_trial(self) -> None:
        self.assertEqual(
            self.trial_stop({"fence_own": 1, "fence_own_lines": ["x"], "stops": []}), 3
        )
        self.assertIn("kernel fence line(s) name an engine process", self.said[-1])
        self.assertIn("left running", self.said[-1])

    def test_a_stop_of_r31_stops_the_trial_and_leaves_it_running(self) -> None:
        stop = "MemAvailable 1 is under deep-moe's file part 5775151104 plus the swap in use 0 (R31, A19)"
        self.assertEqual(self.trial_stop({"fence_own": 0, "stops": [stop]}), 3)
        self.assertIn(stop, self.said[-1])
        out = next((self.tmp / "runs").glob("*_T06a"))
        last = json.loads((out / "commands.jsonl").read_text().splitlines()[-1])
        self.assertEqual(last["exit"], 3)
        self.assertIn("left running", last["status"])


class TrialMemoryTest(unittest.TestCase):
    """R31 and R34: memory through the trial, read at every poll and at each run's end."""

    NAMED = {
        "slots": {"fast": {"n": 2, "B": 21524766720, "R": 2949898240, "C": 2107654528}},
        "sum": {"room": 83787530720},
    }

    def test_growth_beside_n_checkpoints(self) -> None:
        with mock.patch.object(dev, "_phase05_final", lambda runner=None: self.NAMED):
            g = dev.trial_growth(
                "fast",
                {"RssAnon": 1000, "drm_resident": 10},
                {"RssAnon": 501000, "drm_resident": 110},
                [{"prompt_tokens": 106470}],
            )
            margin = dev.trial_margin(
                None, None, "fast",
                mock.Mock(host_low={"MemAvailable": 9, "SwapFree": 8}),
            )  # fmt: skip
        self.assertEqual(g["growth"], {"RssAnon": 500000, "drm_resident": 100})
        self.assertEqual(g["n_times_checkpoint_ram"], 2 * 2107654528)
        self.assertEqual(g["part0"], dev.T06A_PART0_GROWTH["fast"])  # R34 a
        self.assertEqual(g["part0"]["prompt_tokens"], 16427)
        self.assertEqual(g["prompt_tokens"], [106470])
        self.assertEqual(margin["margin"], 52147658464)  # part 0's figure at 4 GiB VMs

    def test_swap_of_an_engine_process_stops(self) -> None:
        # A19 point 2: swap of an engine process alone does not stop; MemAvailable under the
        # entry's file part plus the box's swap in use does; with no swap in use the file-part
        # rule reads as before
        def host(avail: int, used: int, swap: dict | None = None) -> dict:
            return {"MemAvailable": avail, "swap_in_use": used, "engine_swap": swap or {}}

        at_the_stop = {"model": None, "host": host(65367908352, 4575371264,
                       {"chat:1661": 53432320, "embed:1659": 1997090816, "rerank:1660": 2513276928})}  # fmt: skip
        self.assertEqual(dev.trial_stops(at_the_stop), [])  # trial/body-vault's poll: no stop
        under = {"model": "deep-moe", "host": host(5775151104 + 4575371264 - 1, 4575371264)}
        stops = dev.trial_stops(under)
        self.assertEqual(len(stops), 1)
        self.assertIn("file part 5775151104 plus the swap in use 4575371264", stops[0])
        at = {"model": "deep-moe", "host": host(5775151104 + 4575371264, 4575371264)}
        self.assertEqual(dev.trial_stops(at), [])
        gpu = {"model": "fast", "host": host(4575371263, 4575371264)}
        self.assertEqual(len(dev.trial_stops(gpu)), 1)  # no file part on the GPU: the swap alone
        no_swap = {"model": "deep-moe", "host": host(5775151103, 0)}
        self.assertIn("file part 5775151104", dev.trial_stops(no_swap)[0])
        self.assertEqual(dev.trial_stops({"model": "deep-moe", "host": host(5775151104, 0)}), [])

    def test_memavailable_under_the_file_part_stops(self) -> None:
        # with no swap in use (A19 point 2: the file-part rule as it was)
        under = {
            "model": "deep-moe",
            "host": {"engine_swap": {}, "MemAvailable": 5775151103, "swap_in_use": 0},
        }
        self.assertIn("file part 5775151104", dev.trial_stops(under)[0])
        at = {
            "model": "deep-moe",
            "host": {"engine_swap": {}, "MemAvailable": 5775151104, "swap_in_use": 0},
        }
        self.assertEqual(dev.trial_stops(at), [])
        # an entry on the GPU has no file part: nothing to stand under (A15 point 5)
        gpu = {"model": "fast", "host": {"engine_swap": {}, "MemAvailable": 1, "swap_in_use": 0}}
        self.assertEqual(dev.trial_stops(gpu), [])

    def test_the_readings_at_start_extreme_and_end(self) -> None:
        # A19 point 3: kept at every poll, given at the run's start, extreme and end
        s = dev._Sampler(mock.Mock(), mock.Mock(), {}, "trial-log-deep-moe-1", "deep-moe", "x")
        hosts = iter([
            {"MemAvailable": 20 * 10**9, "SwapFree": 8, "swap_in_use": 10**9, "engine_swap": {"embed:1": 5}, "instance": {"VmSwap": 0}},
            {"MemAvailable": 9 * 10**9, "SwapFree": 4, "swap_in_use": 2 * 10**9, "engine_swap": {"embed:1": 9}, "instance": {"VmSwap": 7}},
            {"MemAvailable": 15 * 10**9, "SwapFree": 6, "swap_in_use": 10**9, "engine_swap": {"embed:1": 2}, "instance": {"VmSwap": 0}},
        ])  # fmt: skip
        with (
            mock.patch.object(dev, "_host_sample", lambda host, runner, model: next(hosts)),
            mock.patch.object(dev, "_write_latest", lambda name, data: None),
        ):
            for _ in range(3):
                s.once()
        summary = s.summary()
        self.assertEqual(summary["host_at_start"]["MemAvailable"], 20 * 10**9)
        self.assertEqual(summary["host_at_end"]["MemAvailable"], 15 * 10**9)
        self.assertEqual(summary["host_lowest"], {"MemAvailable": 9 * 10**9, "SwapFree": 4})
        self.assertEqual(summary["engine_swap_most"], {"embed:1": 9})
        self.assertEqual(
            summary["lowest_beyond_file_part_and_swap"], 9 * 10**9 - 5775151104 - 2 * 10**9
        )
        self.assertEqual(summary["instance_swap_most"], 7)  # named, no stop (A19 point 3 c)

    def test_a_vm_above_the_need_that_set_vm_ram_gb_stops(self) -> None:
        latest = {"model": "fast", "host": {"engine_swap": {}},
                  "vm": {"vault": {"need": dev.T06A_VM_NEED + 1}, "studio": {"need": 1}}}  # fmt: skip
        stops = dev.trial_stops(latest)
        self.assertEqual(len(stops), 1)
        self.assertIn("the vault VM uses", stops[0])


class TrialVerdictTest(unittest.TestCase):
    """The verdicts of R30 e's runs (the plan's section 7) on made-up results."""

    LOG = "(1) 2026-01-28 (2) 63 minutes"
    REF = "(1) 0e8d:7961 (2) symbiont-pin"

    def test_the_body_is_not_refused_for_its_size(self) -> None:
        self.assertTrue(dev.trial_verdict("body", {"status": 200, "deleted": 200}, [])[0])
        self.assertFalse(dev.trial_verdict("body", {"status": 413}, [])[0])

    def test_the_silence_needs_more_than_600_s_and_its_answer(self) -> None:
        ok = {"status": 200, "seconds_to_first_byte": 812.4, "answer": self.REF}
        self.assertTrue(dev.trial_verdict("silence", ok, [])[0])
        self.assertFalse(dev.trial_verdict("silence", dict(ok, seconds_to_first_byte=590.0), [])[0])

    def test_the_documents_by_their_tokens(self) -> None:
        whole = [{"prompt_tokens": 49400}]
        pieces = [{"prompt_tokens": 12000}]
        self.assertTrue(dev.trial_verdict("doc-under", {"status": 200}, whole)[0])
        self.assertFalse(dev.trial_verdict("doc-under", {"status": 200}, pieces)[0])
        self.assertTrue(dev.trial_verdict("doc-above", {"status": 200}, pieces)[0])
        self.assertFalse(
            dev.trial_verdict("doc-above", {"status": 200}, [{"prompt_tokens": 106500}])[0]
        )

    def test_the_refusals(self) -> None:
        self.assertTrue(dev.trial_verdict("refuse-idle", {"status": 400, "seconds": 71.0}, [])[0])
        self.assertFalse(dev.trial_verdict("refuse-idle", {"status": 200}, [])[0])
        busy = {"refused": {"status": 400, "seconds": 0.8}, "busy": {"answer": self.REF}}
        self.assertTrue(dev.trial_verdict("refuse-busy", busy, [])[0])
        self.assertFalse(dev.trial_verdict("refuse-busy", dict(busy, busy={"answer": ""}), [])[0])

    def test_two_and_the_log(self) -> None:
        two = {"vault": {"answer": self.LOG}, "studio": {"answer": self.REF}}
        self.assertTrue(dev.trial_verdict("two", two, [])[0])
        self.assertFalse(dev.trial_verdict("two", dict(two, studio={"answer": "?"}), [])[0])
        self.assertTrue(dev.trial_verdict("log", {"status": 200, "answer": self.LOG}, [])[0])


class TrialReadingTest(unittest.TestCase):
    """The box side's readings of a trial run: the streamed answer and the engine's timings."""

    def test_a_streamed_answer_and_its_first_token(self) -> None:
        lines = [
            b": ping\n",
            b'data: {"choices": [{"delta": {"content": "(1) 2026-01-28"}}]}\n',
            b'data: {"choices": [{"delta": {"content": " (2) 63"}}], "usage": {"prompt_tokens": 106470}}\n',
            b"data: [DONE]\n",
        ]

        class Response(io.BytesIO):
            status = 200

            def __iter__(self):
                return iter(lines)

        host = mock.Mock(urlopen=lambda req, timeout=None: Response())
        inst = dev.stacks.instances()["vault"]
        out = dev._chat(host, inst, "example-not-a-secret", "fast", "text", True)
        self.assertEqual(out["status"], 200)
        self.assertEqual(out["answer"], "(1) 2026-01-28 (2) 63")
        self.assertIsNotNone(out["seconds_to_first_token"])
        self.assertEqual(out["usage"], {"prompt_tokens": 106470})
        self.assertTrue(dev.judge_trial(out["answer"], "log")[0])

    def test_the_engines_timings_from_the_routers_journal(self) -> None:
        journal = (
            "[50002] I slot print_timing: id  0 | task 12 | \n"
            "[50002] prompt eval time =  819000.00 ms / 106470 tokens (    7.69 ms per token,   130.00 tokens per second)\n"
            "[50002]        eval time =    4000.00 ms /    20 tokens (  200.00 ms per token,     5.00 tokens per second)\n"
        )
        runner = mock.Mock()
        runner.run.return_value = mock.Mock(stdout=journal, ok=True)
        timings = dev._timings(runner, "2026-11-25 10:00:00 UTC")
        self.assertEqual(len(timings), 1)
        self.assertEqual((timings[0]["prompt_tokens"], timings[0]["eval_tokens"]), (106470, 20))
        self.assertEqual(timings[0]["prompt_per_second"], 130.0)
        self.assertEqual(timings[0]["eval_per_second"], 5.0)


class DryVerdictTest(unittest.TestCase):
    def events(self, **msgs) -> str:
        lines = []
        for phase in (*dev.PHASES_T06, "09_security"):
            status, msg = msgs.get(phase, ("done", dev.IN_PLACE))
            lines.append(json.dumps({"phase": phase, "step": None, "status": status, "msg": msg}))
        return "\n".join(lines) + "\n"

    def test_the_dry_run_before_run_06(self) -> None:
        good = {
            "00_preflight": ("done", ""),
            "04_engine": ("done", ""),
            "05_models": ("done", ""),
            "06_kvm": ("done", ""),
            "07_vm_stacks": ("done", ""),
            "09_security": ("failed", "not implemented yet (x)"),
        }
        self.assertIsNone(dev.dry_verdict_t06a(self.events(**good)))
        self.assertIn(
            "06_kvm",
            dev.dry_verdict_t06a(self.events(**{**good, "06_kvm": ("done", dev.IN_PLACE)})),
        )
        self.assertIn(
            "02_network not in place",
            dev.dry_verdict_t06a(self.events(**{**good, "02_network": ("done", "")})),
        )


class Phase01UpgradeTest(unittest.TestCase):
    """A16 point 1 (C10): phase 01 changed by its upgrade step alone, on made-up events."""

    DRY = [["tzdata", "2026e-0ubuntu0.24.04.1", "2026f-0ubuntu0.24.04.1"],
           ["libssh-4", "0.10.6-2ubuntu0.5", "0.10.6-2ubuntu0.6"],
           ["python3-oauthlib", "3.2.2-1", "3.2.2-1ubuntu0.1"]]  # fmt: skip

    def final(self, upgraded=None, removed=(), installed=(), reboot=False) -> dict:
        packages = {"installed": list(installed), "upgraded": upgraded if upgraded is not None else self.DRY,
                    "removed": list(removed), "held": ["libsqlite3-0"]}  # fmt: skip
        return {"phase": "01_base", "step": None, "status": "done", "msg": "",
                "data": {"reboot_required": reboot, "packages": packages}}  # fmt: skip

    def test_the_three_packages_of_the_dry_run_pass_and_are_reported(self) -> None:
        stop, report = dev.phase01_upgrades(self.final())
        self.assertIsNone(stop)
        self.assertIn("tzdata 2026e-0ubuntu0.24.04.1 to 2026f-0ubuntu0.24.04.1", report)
        self.assertIn("libssh-4", report)
        self.assertIn("python3-oauthlib 3.2.2-1 to 3.2.2-1ubuntu0.1", report)
        self.assertEqual(dev.phase01_upgrades({"status": "done", "msg": dev.IN_PLACE})[0], None)

    def test_a_mesa_package_stops(self) -> None:
        for name in ("mesa-vulkan-drivers", "mesa-libgallium"):
            with self.subTest(name=name):
                stop, _ = dev.phase01_upgrades(self.final([*self.DRY, [name, "25.2.8", "25.2.9"]]))
                self.assertIn(name, stop)
                self.assertIn("C10", stop)

    def test_a_removal_stops(self) -> None:
        stop, _ = dev.phase01_upgrades(self.final(removed=[["libfoo1", "1.0"]]))
        self.assertIn("removes", stop)

    def test_probe_stacks_list_a_kernel_or_a_pending_reboot_stops(self) -> None:
        for extra in (["systemd", "255.4-1ubuntu8.11", "255.4-1ubuntu8.12"],
                      ["linux-image-7.0.0-44-generic", "", "7.0.0-44.44"]):  # fmt: skip
            with self.subTest(extra=extra[0]):
                self.assertIsNotNone(dev.phase01_upgrades(self.final([*self.DRY, extra]))[0])
        self.assertIn("reboot", dev.phase01_upgrades(self.final(reboot=True))[0])
        self.assertIn("installs", dev.phase01_upgrades(self.final(installed=[["x", "1"]]))[0])
        self.assertIn("upgrades nothing", dev.phase01_upgrades(self.final([]))[0])

    def test_the_dry_run_of_attempt_2_passes_now(self) -> None:
        text = (Path(__file__).resolve().parents[2]
                / "docs/runs/2026-11-24_T06a/dry-all-s2.a2.txt").read_text(encoding="utf-8")  # fmt: skip
        self.assertIsNone(dev.dry_verdict_t06a(text))


class A18Test(unittest.TestCase):
    """A18: the reboot starts 7.0.0-44; run/all-again's phase 01 before it; the checks after it."""

    def final(self, upgraded, installed=(), reboot=False) -> dict:
        packages = {"installed": list(installed), "upgraded": upgraded, "removed": [], "held": []}
        return {"phase": "01_base", "step": None, "status": "done", "msg": "",
                "data": {"reboot_required": reboot, "packages": packages}}  # fmt: skip

    def test_run_all_again_reports_a_kernel_and_stops_on_mesa_or_the_stack(self) -> None:
        kernel = self.final(
            [["linux-generic-hwe-24.04", "7.0.0-44.44~24.04.1", "7.0.0-45.45~24.04.1"]],
            installed=[["linux-image-7.0.0-45-generic", "7.0.0-45.45~24.04.1"]],
            reboot=True,
        )
        stop, report = dev.phase01_upgrades(kernel, kernel_reported=True)
        self.assertIsNone(stop)
        self.assertIn("linux-image-7.0.0-45-generic", report)
        self.assertIsNotNone(dev.phase01_upgrades(kernel)[0])  # run/all-s2's rule: a stop
        for name in ("mesa-vulkan-drivers", "libgl1-mesa-dri", "systemd"):
            with self.subTest(name=name):
                other = self.final([[name, "1", "2"]])
                self.assertIsNotNone(dev.phase01_upgrades(other, kernel_reported=True)[0])
        in_place = {"phase": "01_base", "step": None, "status": "done", "msg": dev.IN_PLACE,
                    "data": {"reboot_required": True}}  # fmt: skip
        self.assertIsNone(dev.phase01_upgrades(in_place, kernel_reported=True)[0])

    def test_the_order_after_the_boot(self) -> None:
        order = [s.label for s in STEPS]
        chain = ["box/reboot-s2", "wait/unlock-s2", "wait/lan-s2", "wait/stacks-s2", "probe/i915-limit",
                 "probe/after-boot-load-lines", "probe/after-boot-terms", "measure/known-answers-s2",
                 "trial/body-vault"]  # fmt: skip
        self.assertEqual([order.index(x) for x in chain], sorted(order.index(x) for x in chain))
        known = BY_LABEL["measure/known-answers-s2"]
        self.assertEqual((known.mark, dev.long_kind(known)), ("writing:requests", "known-answers"))
        self.assertEqual(BY_LABEL["wait/lan-s2"].command, "uname -r")
        self.assertIn("uname -r", BY_LABEL["probe/after-boot-units"].command)

    def test_another_kernel_after_the_boot_stops(self) -> None:
        d = dev.Driver(
            task="T06a", stage=2, host="a", lan_host="b", unlock_host="c", runner=FakeSSH()
        )
        st = BY_LABEL["probe/i915-limit"]
        with self.assertRaisesRegex(
            dev.Stop, "names the kernel 7.0.0-43-generic, not 7.0.0-44-generic"
        ):
            d.after_t06a(st, json.dumps({"kernel": "7.0.0-43-generic", "request_timeout_ms": "0"}))
        d.after_t06a(st, json.dumps({"kernel": dev.T06A_KERNEL, "request_timeout_ms": "0"}))

    def test_the_known_answers_stop_at_the_first_wrong_one(self) -> None:
        named = {"slots": {n: {"n": 2} for n in ("fast", "fast-vision", "deep", "deep-moe")},
                 "windows": {"fast": 262144, "fast-vision": 262144, "deep": 262144, "deep-moe": 131072}}  # fmt: skip
        asked: list[str] = []

        def request(urlopen, method, url, body=None, key=None, timeout=60):
            if url.endswith("/chat/completions"):
                asked.append(body["model"])
                answer = "London" if body["model"] == "deep" else "Paris"
                return 200, json.dumps({"choices": [{"message": {"content": answer}}]}).encode()
            model = url.split("model=")[1]
            if "/props" in url:
                return 200, json.dumps({"total_slots": 2}).encode()
            return 200, json.dumps([{"n_ctx": named["windows"][model]}] * 2).encode()

        def load_line(journal, path):
            name = path.rsplit("/", 1)[1]
            model = next(e.name for e in manifest.load() if e.file == name)
            return dev.engine.LoadLine(2, named["windows"][model], False)

        cfg = mock.Mock(models=[])
        args = ["llama-server", "--cache-type-k", "q8_0", "--cache-type-v", "q8_0"]
        with (
            mock.patch.object(dev, "_engine_key", lambda: "example-not-a-secret"),
            mock.patch.object(dev, "_config", lambda: cfg),
            mock.patch.object(dev, "_phase05_final", lambda runner=None: named),
            mock.patch.object(dev, "_write_latest", lambda name, data: None),
            mock.patch.object(
                dev, "fence_lines", lambda *a: {"lines": 0, "own": 0, "own_lines": []}
            ),
            mock.patch.object(dev.engine, "request", request),
            mock.patch.object(dev.engine, "start_epoch", lambda runner, unit: "@1"),
            mock.patch.object(dev.engine, "journal_since", lambda runner, unit, since: ""),
            mock.patch.object(dev.engine, "router_load_line", load_line),
            mock.patch.object(dev.engine, "instance_pid", lambda host, runner, alias: 7),
            mock.patch.object(dev.engine, "cmdline", lambda host, pid: args),
        ):
            out, code = dev.measure_known_answers_s2(mock.Mock(), mock.Mock(), "known-1")
        self.assertEqual(code, 3)
        self.assertEqual(asked, ["fast-vision", "deep"])  # C10: not asked again, nothing after it
        self.assertEqual([a["pass"] for a in out["answers"]], [True, False])
        self.assertTrue(out["answers"][0]["cache_q8_0"])
        self.assertIsNone(out["answers"][0]["load_mismatch"])
        self.assertIn("kernel", out)


class FolderOrderTest(unittest.TestCase):
    def test_every_long_step_of_stage_2_comes_after_its_folder(self) -> None:
        # measure/known-answers-s2 attempt 1: its unit could not open its output in @W@, which
        # serve/clean-p0 had removed (systemd's exit 209); serve/dir-s2 makes it again first
        order = [s.label for s in STEPS if dev.stage_of(s) == 2]
        for label in order:
            st = BY_LABEL[label]
            if not dev.long_kind(st):
                continue
            made = [
                i
                for i, x in enumerate(order)
                if x.startswith("serve/dir-") and i < order.index(label)
            ]
            cleaned = [
                i
                for i, x in enumerate(order)
                if x.startswith("serve/clean-") and i < order.index(label)
            ]
            with self.subTest(label=label):
                self.assertTrue(made, label)
                self.assertTrue(not cleaned or max(made) > max(cleaned), label)


class SwapProbeTest(unittest.TestCase):
    """probe/swap-s2 (A19 point 7): what each swap lies on, down to the disk."""

    def run_probe(self, swaps: str, chain: str) -> tuple[dict, int]:
        runner = mock.Mock()
        runner.run.side_effect = lambda argv, **kw: mock.Mock(
            stdout="/dev/mapper/vg-root\n" if argv[0] == "findmnt" else chain
        )
        with mock.patch.object(dev.Path, "read_text", lambda self, *a, **k: swaps):
            return dev.measure_swap(runner)

    SWAPS = "Filename\tType\tSize\tUsed\tPriority\n/swap.img\tfile\t8388604\t4468136\t-2\n"

    def test_a_swap_file_inside_the_encrypted_volume(self) -> None:
        out, code = self.run_probe(self.SWAPS, "lvm\ncrypt\npart\ndisk\n")
        self.assertEqual(code, 0)
        self.assertEqual(out["swaps"][0]["lies_on"], ["file", "lvm", "crypt", "part", "disk"])
        self.assertTrue(out["swaps"][0]["inside_the_encrypted_volume"])
        self.assertEqual(out["swaps"][0]["used_bytes"], 4468136 * 1024)

    def test_a_swap_outside_stops(self) -> None:
        out, code = self.run_probe(self.SWAPS, "part\ndisk\n")
        self.assertEqual(code, 3)
        self.assertFalse(out["ok"])


class A20Test(unittest.TestCase):
    """A20 (the thread's, D73): the readings after trial/silence-vault and the rate of fast."""

    def labels(self) -> list[str]:
        return [s.label for s in STEPS if dev.stage_of(s) == 2]

    def test_the_steps_after_silence_vault_and_before_the_rest_of_the_trial(self) -> None:
        order = self.labels()
        a20 = list(dev.T06A_A20)
        self.assertEqual([x for x in order if x in a20], a20)
        steps = [
            "trial/silence-vault",
            "probe/slots-fast",
            "probe/silence-journal",
            "probe/fast-loads",
            "probe/box-state",
            "probe/rate-product",
            "engine/stop-chat-rate",
            "probe/stopped-rate",
            "probe/rate-serve-1",
            "probe/rate-serve-2",
            "engine/start-chat-rate",
            "probe/rate-load-line",
            *A21Test.LABELS,  # A21 part I, after the rate probes
            *A22Test.LABELS,  # A22, R42's new steps
            *A23Test.LABELS,  # A23 point 1, C11's reading, before the trial goes on
            "trial/silence-studio",
        ]
        self.assertEqual(order[order.index(steps[0]) : order.index(steps[-1]) + 1], steps)
        for label in ("probe/slots-fast", "probe/silence-journal", "probe/fast-loads", "probe/box-state",
                      "probe/stopped-rate", "probe/rate-load-line"):  # fmt: skip
            self.assertEqual(BY_LABEL[label].mark, "read-only", label)
        self.assertEqual(BY_LABEL["probe/rate-product"].mark, "writing:requests")
        for label in ("probe/rate-serve-1", "probe/rate-serve-2"):
            self.assertEqual(BY_LABEL[label].mark, "writing:serve")
        for label in ("engine/stop-chat-rate", "engine/start-chat-rate"):
            self.assertEqual(BY_LABEL[label].mark, "writing:engine")
        for label, kind in (("probe/rate-product", "rate"), ("probe/rate-serve-1", "rate"),
                            ("probe/rate-serve-2", "rate"), ("probe/rate-load-line", "load-line")):  # fmt: skip
            self.assertEqual(dev.long_kind(BY_LABEL[label]), kind, label)
        for label in (
            "probe/slots-fast",
            "probe/silence-journal",
            "probe/fast-loads",
            "probe/box-state",
        ):
            self.assertIsNone(dev.long_kind(BY_LABEL[label]), label)
        self.assertIn("--slots 2", BY_LABEL["probe/rate-serve-2"].command)
        self.assertNotIn(dev.GPU_LIMIT_OFF, BY_LABEL["probe/rate-serve-1"].command)  # D108 holds 0
        for label in dev.T06A_A20:
            self.assertNotIn(label, dev.T06A_MEASURED, label)  # A20 III: no wait is set

    def test_no_key_line_and_nothing_of_its_shape(self) -> None:
        lines = [
            "0.00.034.379 I srv  init_listene: api_keys: ****AbC1",
            "0.06.654.572 I srv    load_model: initializing, n_slots = 1, n_ctx_slot = 262144, kv_unified = 'false'",
            "x ****zz99 y",
        ]
        got = dev.keyless(lines)
        self.assertEqual(len(got), 2)
        self.assertNotIn("AbC1", "".join(got))
        self.assertEqual(got[1], "x ****<masked> y")

    ROUTER = [
        (
            "2026-11-25T03:01:10.000+00:00",
            "[40001] slot launch_slot_: id  1 | task 7 | processing task, is_child = 0",
        ),
        (
            "2026-11-25T03:02:00.000+00:00",
            "[40001] slot print_timing: id  1 | task 7 | prompt processing, n_tokens =   2048, progress = 0.04, t =  47.10 s / 43.48 tokens per second",
        ),
        (
            "2026-11-25T03:02:05.000+00:00",
            "[40001] srv  log_server_r: done request: GET /v1/models 127.0.0.1 200",
        ),
        (
            "2026-11-25T03:02:06.000+00:00",
            "[40001] srv  log_server_r: done request: GET /v1/models 127.0.0.1 200",
        ),
        (
            "2026-11-25T04:01:07.000+00:00",
            "srv  operator(): http client error: Failed to read connection",
        ),
        ("2026-11-25T04:01:30.000+00:00", "[40001] srv  cancel_tasks: cancel task, id_task = 7"),
        (
            "2026-11-25T04:01:31.000+00:00",
            "[40001] slot      release: id  1 | task 7 | stop processing: n_tokens = 36969, truncated = 0",
        ),
        ("2026-11-25T04:01:31.500+00:00", "[40001] srv  init_listene: api_keys: ****AbC1"),
    ]

    def test_the_routers_window(self) -> None:
        got = dev.router_window(self.ROUTER)
        self.assertEqual([b["n_tokens"] for b in got["batches"]], [2048])
        self.assertEqual(got["batches"][0]["t_s"], 47.1)
        self.assertEqual(len(got["client_errors"]), 1)
        self.assertEqual(got["cancels"][0]["time"], "2026-11-25T04:01:30.000+00:00")
        self.assertEqual([(t["task"], t["slot"], t["lines"]) for t in got["tasks"]], [(7, 1, 3)])
        self.assertEqual(got["tasks"][0]["last"], "2026-11-25T04:01:31.000+00:00")
        self.assertEqual(got["in_flight_at_once"], [])
        self.assertEqual(
            got["other_lines_by_form"],
            {"srv  log_server_r: done request: GET /vN/models N.N.N.N N": 2},
        )
        self.assertNotIn("AbC1", json.dumps(got))

    def test_two_tasks_in_flight_at_once_are_named(self) -> None:
        second = [
            (
                "2026-11-25T03:30:00.000+00:00",
                "[40001] slot launch_slot_: id  0 | task 9 | processing task, is_child = 0",
            ),
            (
                "2026-11-25T03:31:00.000+00:00",
                "[40001] slot      release: id  0 | task 9 | stop processing: n_tokens = 40, truncated = 0",
            ),
        ]
        got = dev.router_window(sorted(self.ROUTER + second))
        self.assertEqual(got["in_flight_at_once"], [(7, 9)])

    LOAD = [
        (
            "2026-11-25T02:44:50.000+00:00",
            "[40002] srv    load_model: loading model '/srv/symbiont/models/other.gguf'",
        ),
        (
            "2026-11-25T02:45:00.000+00:00",
            "[40003] srv    load_model: loading model '/srv/symbiont/models/fast.gguf'",
        ),
        ("2026-11-25T02:45:00.100+00:00", "[40003] srv  init_listene: api_keys: ****AbC1"),
        ("2026-11-25T02:45:00.200+00:00", "[40002] llama_context: flash_attn            = enabled"),
        ("2026-11-25T02:45:05.000+00:00", "[40003] llama_context: flash_attn            = enabled"),
        (
            "2026-11-25T02:45:05.100+00:00",
            "[40003] resolve_fused_ops: fused flash attn kv rows not supported, set to disabled",
        ),
        (
            "2026-11-25T02:45:05.200+00:00",
            "[40003] cmn          init: llama threadpool init, n_threads = 4",
        ),
        (
            "2026-11-25T02:45:06.000+00:00",
            "[40003] srv    load_model: initializing, n_slots = 2, n_ctx_slot = 262144, kv_unified = 'false'",
        ),
        ("2026-11-25T02:45:06.100+00:00", "[40003] srv  server_run_i: model loaded"),
        (
            "2026-11-25T02:45:07.000+00:00",
            "[40003] llama_context: flash_attn            = disabled",
        ),
    ]

    def test_the_load_block_of_the_last_load(self) -> None:
        got = dev.load_block(self.LOAD, "/srv/symbiont/models/fast.gguf")
        self.assertEqual((got["start"], got["end"], got["lines"]),
                         ("2026-11-25T02:45:00.000+00:00", "2026-11-25T02:45:06.100+00:00", 7))  # fmt: skip
        lines = [w["line"] for w in got["wanted"]]
        self.assertEqual(
            len(lines), 4
        )  # flash attention, the fused path, the threads, the load line
        self.assertIn("not supported", lines[1])
        self.assertNotIn("AbC1", json.dumps(got))
        self.assertEqual(got["load_line"], {"slots": 2, "window": 262144, "unified": False})
        self.assertIsNone(dev.load_block(self.LOAD, "/srv/symbiont/models/absent.gguf"))

    def test_the_load_block_of_a_serve_log_without_ports(self) -> None:
        log = [(None, m.split("] ", 1)[1]) for _s, m in self.LOAD[1:9] if m.startswith("[40003]")]
        got = dev.load_block(log, "/srv/symbiont/models/fast.gguf")
        self.assertEqual(got["load_line"], {"slots": 2, "window": 262144, "unified": False})

    def answers(self, models: dict, slots: list | None):
        calls = []

        def request(urlopen, method, target, body=None, key=None, timeout=None):
            calls.append(target)
            if target.endswith("/models"):
                return 200, json.dumps(models).encode()
            return 200, json.dumps(slots).encode()

        return calls, request

    def test_a_busy_slot_stops_and_an_idle_one_goes_on(self) -> None:
        models = {
            "data": [
                {"id": "fast", "status": {"value": "loaded"}},
                {"id": "deep", "status": {"value": "unloaded"}},
            ]
        }
        for slots, code, busy in (
            (
                [
                    {"id": 0, "is_processing": False, "n_ctx": 262144},
                    {"id": 1, "is_processing": False, "n_ctx": 262144},
                ],
                0,
                0,
            ),
            (
                [
                    {"id": 0, "is_processing": False, "n_ctx": 262144},
                    {"id": 1, "is_processing": True, "n_ctx": 262144},
                ],
                3,
                1,
            ),
        ):
            calls, request = self.answers(models, slots)
            with (
                mock.patch.object(dev.engine, "request", request),
                mock.patch.object(dev, "_engine_key", lambda: "example-not-a-secret"),
            ):
                data, got = dev.measure_slots(mock.Mock(), "fast")
            self.assertEqual((got, data["busy"]), (code, busy))
            self.assertTrue(calls[1].endswith("/slots?model=fast&autoload=false"))

    def test_a_model_not_loaded_is_reported_and_its_slots_not_asked(self) -> None:
        calls, request = self.answers(
            {"data": [{"id": "fast", "status": {"value": "unloaded"}}]}, None
        )
        with (
            mock.patch.object(dev.engine, "request", request),
            mock.patch.object(dev, "_engine_key", lambda: None),
        ):
            data, code = dev.measure_slots(mock.Mock(), "fast")
        self.assertEqual((code, len(calls)), (0, 1))
        self.assertIn("nothing loads", data["why"])

    def test_each_batch_beside_the_line(self) -> None:
        rows = dev.batch_table(
            [("a", 2048, 9.0), ("b", 4096, 25.0), ("c", 4096, 26.0), ("d", 4608, 29.0)]
        )
        self.assertEqual([r["n_tokens"] for r in rows], [2048, 4096, 4608])
        self.assertEqual([r["scaled"] for r in rows], [False, False, True])
        self.assertEqual(rows[2]["line_s"], round((7.2311 + 0.001832799 * 4352) * 512 / 2048, 3))
        line = round(7.2311 + 0.001832799 * 3072, 3)
        self.assertEqual(
            (rows[1]["seconds"], rows[1]["middle_depth"], rows[1]["line_s"]), (16.0, 3072.0, line)
        )
        self.assertEqual(rows[1]["ratio"], round(16.0 / (7.2311 + 0.001832799 * 3072), 3))
        self.assertEqual(dev.RATE_LINE, (7.2311, 0.001832799))

    def fake_proc(self, root: Path, ticks: dict[int, tuple[str, int]]) -> None:
        for tid, (comm, n) in ticks.items():
            d = root / "4242" / "task" / str(tid)
            d.mkdir(parents=True, exist_ok=True)
            fields = ["S"] + ["0"] * 10 + [str(n), "0"] + ["0"] * 30
            (d / "stat").write_text(f"{tid} ({comm}) " + " ".join(fields))

    def test_the_sampler_names_the_threads_that_worked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proc, sysfs = Path(tmp, "proc"), Path(tmp, "sys")
            card = sysfs / "class" / "drm" / "card1"
            (card / "device").mkdir(parents=True)
            (sysfs / "bus" / "pci" / "drivers" / "i915").mkdir(parents=True)
            (card / "device" / "driver").symlink_to(sysfs / "bus" / "pci" / "drivers" / "i915")
            (card / "gt_cur_freq_mhz").write_text("1500\n")
            (card / "gt_act_freq_mhz").write_text("1450\n")
            (card / "gt" / "gt0").mkdir(parents=True)
            (card / "gt" / "gt0" / "rps_act_freq_mhz").write_text("2200\n")
            t = iter([0.0, 15.0])
            self.fake_proc(
                proc, {11: ("llama-server", 100), 12: ("llama-server", 50), 13: ("httplib", 7)}
            )
            s = dev.RateSampler(proc, 4242, str(sysfs), clock=lambda: next(t))
            s.once()
            self.fake_proc(
                proc, {11: ("llama-server", 1600), 12: ("llama-server", 50), 13: ("httplib", 7)}
            )
            (card / "gt_cur_freq_mhz").write_text("300\n")
            (card / "gt" / "gt0" / "rps_act_freq_mhz").write_text("350\n")
            s.once()
            got = s.result(hz=100)
        self.assertEqual((got["threads"], got["threads_that_worked"]), (3, 1))
        self.assertEqual(got["per_thread_cpu_s"], [{"thread": "llama-server", "cpu_s": 15.0}])
        self.assertEqual(got["per_interval"][0]["cpu_s_per_s"], 1.0)
        self.assertEqual(
            got["per_interval"][0]["gpu_mhz"],
            {
                "card1/gt_cur_freq_mhz": 300,
                "card1/gt_act_freq_mhz": 1450,
                "card1/gt/gt0/rps_act_freq_mhz": 350,
            },
        )
        self.assertEqual(got["gpu_range"]["card1/gt/gt0/rps_act_freq_mhz"], [350, 2200])
        self.assertEqual(got["gpu_range"]["card1/gt_cur_freq_mhz"], [300, 1500])

    def test_the_box_state_names_each_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sysfs = Path(tmp)
            card = sysfs / "class" / "drm" / "card1"
            (card / "gt" / "gt0").mkdir(parents=True)
            (card / "device").mkdir()
            (sysfs / "drv" / "i915").mkdir(parents=True)
            (card / "device" / "driver").symlink_to(sysfs / "drv" / "i915")
            (sysfs / "class" / "drm" / "card1-DP-1").mkdir()
            for f, v in (
                ("gt_cur_freq_mhz", "300"),
                ("gt_max_freq_mhz", "2250"),
                ("gt_boost_freq_mhz", "2250"),
            ):
                (card / f).write_text(v + "\n")
            (card / "gt" / "gt0" / "throttle_reason_pl1").write_text("0\n")
            for n in range(3):
                d = sysfs / "devices" / "system" / "cpu" / f"cpu{n}"
                (d / "cpufreq").mkdir(parents=True)
                (d / "thermal_throttle").mkdir()
                (d / "cpufreq" / "scaling_governor").write_text(
                    "powersave\n" if n < 2 else "performance\n"
                )
                (d / "cpufreq" / "scaling_driver").write_text("intel_pstate\n")
                (d / "thermal_throttle" / "core_throttle_count").write_text("0\n")
            (sysfs / "devices" / "system" / "cpu" / "intel_pstate").mkdir()
            (sysfs / "devices" / "system" / "cpu" / "intel_pstate" / "status").write_text(
                "active\n"
            )
            z = sysfs / "class" / "thermal" / "thermal_zone0"
            z.mkdir(parents=True)
            (z / "type").write_text("x86_pkg_temp\n")
            (z / "temp").write_text("45000\n")
            runner = mock.Mock()
            runner.run.return_value = mock.Mock(
                stdout=json.dumps(
                    {
                        "MESSAGE": "i915 0000:00:02.0: [drm] GT0: example",
                        "__REALTIME_TIMESTAMP": "1764036000000000",
                        "_HOSTNAME": "example-host",
                    }
                )
                + "\n"
            )
            data, code = dev.measure_box_state(runner, str(sysfs))
        self.assertEqual(code, 0)
        self.assertEqual(sorted(data["gpu_files"]["card1"]), ["class/drm/card1/gt/gt0/throttle_reason_pl1",
                         "class/drm/card1/gt_boost_freq_mhz", "class/drm/card1/gt_cur_freq_mhz", "class/drm/card1/gt_max_freq_mhz"])  # fmt: skip
        self.assertEqual(
            data["cpufreq_by_value"]["scaling_governor"], {"powersave": "0-1", "performance": "2"}
        )
        self.assertEqual(data["throttle_by_value"]["core_throttle_count"], {"0": "0-2"})
        self.assertEqual(data["intel_pstate"], {"devices/system/cpu/intel_pstate/status": "active"})
        self.assertEqual(
            data["thermal_zones"]["thermal_zone0"]["class/thermal/thermal_zone0/temp"], "45000"
        )
        self.assertNotIn("example-host", json.dumps(data))  # the entry's message and time only
        argv = runner.run.call_args[0][0]
        self.assertEqual(argv[:4], ["journalctl", "-o", "json", "--no-pager"])
        self.assertIn("-k", argv)


class A21Test(unittest.TestCase):
    """A21 part I (the thread's, D73): the router's unit and the render node, read-only, through
    the box side already on the box (no upload: R35 does not reach the box, R35 d)."""

    LABELS = (
        "probe/boot-order",
        "probe/router-devices",
        "probe/instance-memory",
        "probe/fast-options",
    )

    def test_the_four_readings_after_the_rate_probes(self) -> None:
        order = [s.label for s in STEPS if dev.stage_of(s) == 2]
        at = order.index("probe/rate-load-line")
        self.assertEqual(tuple(order[at + 1 : at + 5]), self.LABELS)
        self.assertEqual(order[at + 5], A22Test.LABELS[0])  # A22's steps follow
        for label in self.LABELS:
            st = BY_LABEL[label]
            self.assertEqual(st.mark, "read-only", label)
            self.assertIsNone(dev.long_kind(st), label)
            self.assertTrue(
                st.command.startswith(("@B@ run -- sh -c '", "@B@ engine memory")), label
            )

    def test_the_commands_name_no_key_and_mask_an_api_key_value(self) -> None:
        cmd = BY_LABEL["probe/fast-options"].command
        self.assertIn('sed -E "/api-key/{n;s/.*/<masked>/}"', cmd)
        self.assertIn("LLAMA_API_KEY[^=]*)=.*/\\1=<masked>/", cmd)
        for label in self.LABELS:
            self.assertNotIn("secrets/engine-api-key", BY_LABEL[label].command, label)
        # the line systemd prints (src/core/bpf-devices.c line 374 at v255.4), as journalctl's
        # pattern matches it inside the single-quoted script
        self.assertIn('--grep "Couldn.t stat device"', BY_LABEL["probe/boot-order"].command)
        # pgrep's pattern does not match the script's own command line
        self.assertIn('pgrep -f -- "[-]-alias fast"', BY_LABEL["probe/router-devices"].command)


class A22Test(unittest.TestCase):
    """A22 (addendum 3 with R36 to R45; D115 to D117): R42's steps, their verdicts and stops."""

    LABELS = (
        "dry/all-a22",
        "run/all-a22",
        "probe/router-unit-a22",
        "run/all-again-a22",
        "probe/node-order",
        "probe/device-timeout",
        "local/void-boot0",
    )

    def test_the_steps_their_marks_and_codes(self) -> None:
        order = [s.label for s in STEPS if dev.stage_of(s) == 2]
        at = order.index(self.LABELS[0])
        self.assertEqual(tuple(order[at : at + len(self.LABELS)]), self.LABELS)
        self.assertEqual(order[at + len(self.LABELS)], A23Test.LABELS[0])  # A23 point 1
        marks = {
            "dry/all-a22": "read-only", "run/all-a22": "writing:install",
            "probe/router-unit-a22": "read-only", "run/all-again-a22": "writing:install",
            "probe/node-order": "read-only", "probe/device-timeout": "read-only",
            "local/void-boot0": "writing:repo",
        }  # fmt: skip
        for label, mark in marks.items():
            self.assertEqual(BY_LABEL[label].mark, mark, label)
            self.assertIsNone(dev.long_kind(BY_LABEL[label]), label)
        self.assertEqual(dev.codes_for(BY_LABEL["dry/all-a22"]), (1,))
        for label in ("run/all-a22", "run/all-again-a22"):
            self.assertEqual(BY_LABEL[label].command, "start all")
        self.assertEqual(BY_LABEL["local/void-boot0"].how, "local")
        # no literal device unit: each is read from the router's Requires=
        for label in ("probe/router-unit-a22", "probe/node-order", "probe/device-timeout"):
            self.assertNotIn("renderD128", BY_LABEL[label].command, label)

    @staticmethod
    def final(phase: str, msg: str = dev.IN_PLACE, status: str = "done", **data) -> dict:
        return {"phase": phase, "step": None, "status": status, "msg": msg, "data": data}

    def dry_text(self, **over) -> str:
        events = {
            "00_preflight": self.final("00_preflight", "ok"),
            "01_base": self.final("01_base"),
            "02_network": self.final("02_network"),
            "03_encryption": self.final("03_encryption"),
            "04_engine": self.final("04_engine", "would install"),
            "05_models": self.final("05_models", "would answer"),
            "06_kvm": self.final("06_kvm"),
            "07_vm_stacks": self.final("07_vm_stacks"),
            "08_portforward": self.final("08_portforward"),
            "09_security": self.final("09_security", "phase 09 is not implemented yet", "failed"),
        }
        events.update(over)
        return "\n".join(json.dumps(e) for e in events.values())

    def test_the_dry_run(self) -> None:
        self.assertEqual(dev.dry_verdict_a22(self.dry_text())[0], None)
        why, _ = dev.dry_verdict_a22(self.dry_text(**{"06_kvm": self.final("06_kvm", "resize")}))
        self.assertIn("06_kvm not in place", why)
        why, _ = dev.dry_verdict_a22(self.dry_text(**{"04_engine": self.final("04_engine")}))
        self.assertIn("04_engine", why)
        why, named = dev.dry_verdict_a22(
            self.dry_text(**{"07_vm_stacks": self.final("07_vm_stacks", "would write a setting")})
        )
        self.assertIsNone(why)
        self.assertIn("07_vm_stacks not in place: would write a setting", named)

    def run_finals(self, state=None, guard=True) -> dict:
        state = state or {"ActiveState": "active", "JobRunningTimeoutUSec": "infinity"}
        unit = "dev-dri-renderD129.device"
        four = self.final("04_engine", "engine", render_node={"device_units": [unit], "states": {unit: state}},
                          units_changed=["/etc/systemd/system/symbiont-llm.service"])  # fmt: skip
        answers = [
            {"entry": "fast", "place": "gpu", "guard": {"pass": guard}},
            {"entry": "fast-vision", "place": "cpu"},
        ]
        slots = {"fast": {"n": 2}, "fast-vision": {"n": 2}, "embed": {"n": 1}, "rerank": {"n": 1}}
        five = self.final("05_models", "models", slots=slots, known_answers=answers)
        out = {
            p: self.final(p) for p in ("02_network", "03_encryption", "06_kvm", "08_portforward")
        }
        return {**out, "04_engine": four, "05_models": five}

    def test_the_run(self) -> None:
        self.assertIsNone(dev.run_verdict_a22(self.run_finals()))
        why = dev.run_verdict_a22(
            self.run_finals({"ActiveState": "active", "JobRunningTimeoutUSec": "1min 30s"})
        )
        self.assertIn("1min 30s", why)
        self.assertIn("guard", dev.run_verdict_a22(self.run_finals(guard=False)))

    NODE_ORDER = (
        "running 7.0.0-44-generic\nnewest 7.0.0-44-generic\n-- couldnt-stat\n-- i915\n"
        "2026-11-26T01:00:01.065221+00:00 <host> kernel: [drm] Initialized i915 1.6.0 for 0000:00:02.0 on minor 1\n"
        "-- router-unit\n2026-11-26T01:00:01.300000+00:00 <host> systemd[1]: Starting symbiont-llm.service - SymbiontOS engine: the chat router (symbiont-llm)...\n"
    )

    def test_the_boots_lines(self) -> None:
        self.assertIsNone(dev.a22_stop("probe/node-order", self.NODE_ORDER))
        line = "2026-11-26T01:00:01.051804+00:00 <host> systemd[1]: Couldn't stat device /dev/dri/renderD129: No such file or directory\n"
        text = self.NODE_ORDER.replace("-- couldnt-stat\n", "-- couldnt-stat\n" + line)
        self.assertIn("Couldn't stat device", dev.a22_stop("probe/node-order", text))
        newer = self.NODE_ORDER.replace("newest 7.0.0-44-generic", "newest 7.0.0-45-generic")
        self.assertIn("not the newest installed", dev.a22_stop("probe/node-order", newer))

    ROUTER = (
        "7.0.0-44-generic\nRequires=system.slice dev-dri-renderD129.device\n"
        "After=local-fs.target dev-dri-renderD129.device\n"
        "ExecStart={ path=/opt/symbiont-llm/vulkan/llama-b12359/llama-server ; argv[]=/opt/symbiont-llm/vulkan/llama-b12359/llama-server --host 127.0.0.1 --port 8081 --api-key-file %d/engine-key --models-preset /etc/symbiont/engine/presets.ini --models-max 1 --timeout 2147483 --no-webui ; ignore_errors=no }\n"
        "DeviceAllow=/dev/dri/renderD129 rw\nDevicePolicy=closed\n"
        "Id=dev-dri-renderD129.device\nActiveState=active\nSubState=plugged\nJobRunningTimeoutUSec=infinity\n"
        "DropInPaths=/etc/systemd/system/dev-dri-renderD129.device.d/symbiont-wait.conf\n"
    )

    def test_the_routers_unit_read_back(self) -> None:
        self.assertIsNone(dev.a22_stop("probe/router-unit-a22", self.ROUTER))
        no_order = self.ROUTER.replace(
            "After=local-fs.target dev-dri-renderD129.device", "After=local-fs.target"
        )
        self.assertIn("After=", dev.a22_stop("probe/router-unit-a22", no_order))
        no_timeout = self.ROUTER.replace(" --timeout 2147483", "")
        self.assertIn("--timeout", dev.a22_stop("probe/router-unit-a22", no_timeout))
        limited = self.ROUTER.replace(
            "JobRunningTimeoutUSec=infinity", "JobRunningTimeoutUSec=1min 30s"
        )
        self.assertIn("1min 30s", dev.a22_stop("probe/router-unit-a22", limited))
        timeout = "7.0.0-44-generic\nDefaultDeviceTimeoutUSec=1min 30s\nId=dev-dri-renderD129.device\nJobRunningTimeoutUSec=infinity\nActiveState=active\n"
        self.assertIsNone(dev.a22_stop("probe/device-timeout", timeout))

    def test_the_rate_probes_stop(self) -> None:
        gpu = {
            "card1/gt/gt0/rps_cur_freq_mhz": [1633, 2200],
            "card1/gt/gt0/rps_min_freq_mhz": [800, 800],
        }
        on_gpu = {"samples": {"threads_that_worked": 2, "gpu_range": gpu}}
        self.assertIsNone(dev.rate_stop(on_gpu))
        four = {"samples": {"threads_that_worked": 5, "gpu_range": gpu, "per_thread_cpu_s": []}}
        self.assertIn("5 threads", dev.rate_stop(four))
        low = {**gpu, "card1/gt/gt0/rps_cur_freq_mhz": [800, 800]}
        self.assertIn(
            "minimum", dev.rate_stop({"samples": {"threads_that_worked": 2, "gpu_range": low}})
        )

    def test_a_side_requests_end_status_and_seconds(self) -> None:
        released = {
            "task": 3,
            "start": "2026-11-26T02:00:00.000000+00:00",
            "released": "2026-11-26T02:00:10.500000+00:00",
        }
        dev.task_end(released, [])
        self.assertEqual((released["seconds"], released["status"]), (10.5, "released (answered)"))
        long = {
            "task": 4,
            "start": "2026-11-26T02:00:00.000000+00:00",
            "cancelled": "2026-11-26T03:00:00.400000+00:00",
        }
        dev.task_end(long, ["2026-11-26T03:00:00.000000+00:00"])
        self.assertEqual(long["seconds"], 3600.4)
        self.assertIn("status 500", long["status"])
        open_task = {"task": 5, "start": "2026-11-26T02:00:00.000000+00:00"}
        dev.task_end(open_task, [])
        self.assertEqual(
            (open_task["seconds"], open_task["status"]), (None, "no end in the window")
        )

    def test_terms_keep_the_anonymous_and_the_device_memory_apart(self) -> None:
        entries = [e for e in manifest.load() if e.name in ("fast", "fast-vision")]
        named = {"slots": {"fast": {"n": 2}, "fast-vision": {"n": 2}}, "known_answers": []}
        cfg = mock.Mock(vm_ram_gb=4, models=None)
        terms = {
            "Q": {"vault": 1, "studio": 1},
            "H": 1,
            "guest_memory_gib": {"vault": 4, "studio": 4},
            "engine": [],
            "meminfo": {},
        }

        def run(drm, keys):
            runner = mock.Mock()
            runner.run.return_value = mock.Mock(stdout="")
            with (
                mock.patch.object(dev, "measure_terms", lambda h, r: terms),
                mock.patch.object(dev, "_config", lambda: cfg),
                mock.patch.object(dev, "_phase05_final", lambda: named),
                mock.patch("symbiont_install.manifest.select", lambda es, m: entries),
                mock.patch("symbiont_install.hw.parse_free_bytes", lambda t: {"total_bytes": 100 * 2**30}),
                mock.patch.object(dev.engine, "instance_pid", lambda h, r, n: 7 if n == "fast" else None),
                mock.patch.object(dev, "_process_fields", lambda h, p: {"RssAnon": 2000, "RssShmem": 0, "drm_resident": drm}),
                mock.patch.object(dev.engine, "drm_keys", lambda h, p: keys),
                mock.patch.object(dev, "_place", lambda e: "gpu" if e.name == "fast" else "cpu"),
            ):  # fmt: skip
                return dev.terms_against_set(mock.Mock(), runner)

        out, code = run(0, [])
        row = out["entries"]["fast"]
        self.assertEqual((row["anonymous"], row["device"], row["read"]), (2000, 0, "now"))
        self.assertEqual(
            (code, row["stop"]), (3, "a GPU entry's instance with no device memory (R40)")
        )
        self.assertNotIn("stop", out["entries"]["fast-vision"])
        out, _code = run(27 * 2**30, [{"drm-driver": "i915"}])
        self.assertNotIn("stop", out["entries"]["fast"])
        self.assertEqual(out["entries"]["fast"]["device"], 27 * 2**30)


class A23Test(unittest.TestCase):
    """A23 (the thread's; C11): the journal's reading of trial/silence-studio's cached prompt, the
    line before each named run's text (R46) and the engine's counts on each run's line (R47)."""

    LABELS = ("probe/c11-journal",)
    TEXTS = {
        "docs__reference.md": "REFERENCE",
        "docs__decision_log.md": "LOG",
        "pr18__diff-without-run-folder.txt": "REVIEW",
        "pr18__diff-whole.txt": "REVIEW-WHOLE",
    }

    def test_the_journals_step_stands_before_the_trial_goes_on(self) -> None:
        order = [s.label for s in STEPS if dev.stage_of(s) == 2]
        at = order.index("probe/c11-journal")
        self.assertEqual(order[at - 1], A22Test.LABELS[-1])
        self.assertEqual(order[at + 1], "trial/silence-studio")
        st = BY_LABEL["probe/c11-journal"]
        self.assertEqual((st.mark, st.how), ("read-only", "lan"))
        self.assertIsNone(dev.long_kind(st))
        # from trial/silence-vault attempt 2's start to trial/silence-studio attempt 1's end
        self.assertIn("--since '2026-11-25 07:40:24 UTC'", st.command)
        self.assertIn("--until '2026-11-25 08:10:30 UTC'", st.command)

    def test_each_named_runs_line_is_its_own_step_name(self) -> None:
        trial = [s for s in STEPS if s.label.startswith("trial/")]
        named = 0
        for st in trial:
            words = st.command.split()
            kind = words[words.index("--trial") + 1]
            target = words[words.index("trial") + 1]
            model = words[words.index("--model") + 1] if "--model" in words else None
            if kind not in dev.T06A_LINE_KINDS:
                with self.assertRaises(ValueError):
                    dev.trial_line(kind, target, model)
                continue
            if kind == "two":
                self.assertEqual(
                    [dev.trial_line(kind, k, model, half=k) for k in ("vault", "studio")],
                    ["trial/two vault", "trial/two studio"],
                )
            else:
                self.assertEqual(dev.trial_line(kind, target, model), st.label)
            named += 1
        # trial/silence-vault and -studio, trial/refuse-busy, trial/two and the four trial/log runs
        self.assertEqual(named, 8)
        for kind in ("body", "doc-under", "doc-above", "refuse-idle"):
            self.assertNotIn(kind, dev.T06A_LINE_KINDS)

    def test_the_prompt_is_the_line_an_empty_line_then_the_text_and_its_question(self) -> None:
        prompt = dev.trial_prompt("trial/log-fast", "TEXT", "QUESTION")
        self.assertEqual(prompt, "trial/log-fast\n\nTEXT\n\nQUESTION")
        self.assertEqual(prompt.split("\n")[:2], ["trial/log-fast", ""])

    def run_trial(self, kind: str, target: str, model: str) -> tuple[dict, list[tuple[str, str]]]:
        sent: list[tuple[str, str]] = []

        def chat(host, inst, token, model, content, stream, files=None):
            sent.append((inst, content))
            return {"status": 200, "answer": "", "stream": stream,
                    "usage": {"prompt_tokens": 9, "prompt_tokens_details": {"cached_tokens": 2}}}  # fmt: skip

        class Sampler:
            first_instance = last_instance = None
            host_low: dict = {}
            lowest_beyond = None
            instance_swap_most = 0

            def __init__(self, *a) -> None:
                pass

            def once(self, extra=None) -> dict:
                return {}

            def until(self, done, extra=None) -> None:
                done.wait()

            def summary(self) -> dict:
                return {}

        with (
            mock.patch.object(dev, "_config", lambda: {}),
            mock.patch.object(dev.stacks, "from_config", lambda cfg: {"vault": "V", "studio": "S"}),
            mock.patch.object(dev, "_texts", lambda: self.TEXTS),
            mock.patch.object(dev, "_Sampler", Sampler),
            mock.patch.object(dev, "_signed_in", lambda h, i, c: "example-not-a-secret"),
            mock.patch.object(dev, "_chat", chat),
            mock.patch.object(dev, "_progress_seen", lambda r, s: True),
            mock.patch.object(dev, "_timings", lambda r, s: []),
            mock.patch.object(dev, "fence_lines", lambda *a: {"own": 0}),
            mock.patch.object(dev, "trial_growth", lambda *a: {}),
            mock.patch.object(dev, "trial_margin", lambda *a: {}),
            mock.patch.object(dev, "stack_look_journal", lambda r, s: ({}, 0)),
            mock.patch.object(dev, "journal_summary", lambda t: (1, [], "")),
        ):
            out, _code = dev.measure_trial(mock.Mock(), mock.Mock(), "n", kind, target, model)
        return out, sent

    def test_the_four_kinds_send_their_line_and_the_others_do_not(self) -> None:
        ref, log = dev.T06A_QUESTION_REFERENCE, dev.T06A_QUESTION_LOG
        out, sent = self.run_trial("silence", "studio", "fast")
        self.assertEqual(sent, [("S", f"trial/silence-studio\n\nREFERENCE\n\n{ref}")])
        self.assertEqual(out["result"]["line"], "trial/silence-studio")
        out, sent = self.run_trial("log", "vault", "deep")
        self.assertEqual(sent, [("V", f"trial/log-deep\n\nLOG\n\n{log}")])
        out, sent = self.run_trial("two", "vault", "fast")
        self.assertEqual(sorted(sent), [("S", f"trial/two studio\n\nREFERENCE\n\n{ref}"),
                                        ("V", f"trial/two vault\n\nLOG\n\n{log}")])  # fmt: skip
        self.assertEqual(out["result"]["studio"]["line"], "trial/two studio")
        out, sent = self.run_trial("refuse-busy", "vault", "fast")
        # the busy request has its line; the refused one is as it was
        self.assertEqual(
            sent, [("V", f"trial/refuse-busy\n\nREFERENCE\n\n{ref}"), ("V", "REVIEW-WHOLE")]
        )
        self.assertEqual(out["result"]["busy"]["line"], "trial/refuse-busy")
        _out, sent = self.run_trial("refuse-idle", "vault", "deep-moe")
        self.assertEqual(sent, [("V", "REVIEW")])
        # R47 in the record: the engine's counts for each request
        self.assertEqual(
            out["counts"]["busy"],
            {"prompt": 9, "reused": 2, "read": 7, "read_from": "the prompt less the reused",
             "line": "trial/refuse-busy"},
        )  # fmt: skip

    def test_the_engines_counts_from_the_response(self) -> None:
        # trial/silence-studio attempt 1 as its record has it: no timings, the usage alone
        a1 = {"usage": {"prompt_tokens": 49489, "prompt_tokens_details": {"cached_tokens": 49485}}}
        self.assertEqual(
            dev.counts_text(dev.trial_counts("silence", a1)),
            "the engine's counts (R47): prompt 49489, reused 49485, read 4 (the prompt less the reused)",
        )
        timed = {"usage": {"prompt_tokens": 120}, "engine_timings": {"prompt_n": 117, "cache_n": 3}}
        self.assertEqual(dev.request_counts(timed), {"prompt": 120, "reused": 3, "read": 117,
                                                     "read_from": "the response's timings"})  # fmt: skip
        two = dev.trial_counts("two", {"vault": timed, "studio": {}})
        self.assertEqual(
            dev.counts_text(two),
            "the engine's counts (R47): vault: prompt 120, reused 3, read 117; "
            "studio: the response carries no counts",
        )
        self.assertEqual(dev.trial_counts("body", {}), {})

    def test_the_chat_keeps_the_engines_timings_counts_alone(self) -> None:
        timings = {"prompt_n": 117, "cache_n": 3, "predicted_n": 20, "prompt_ms": 1.5}
        lines = [
            b'data: {"choices": [{"delta": {"content": "x"}}]}\n',
            b'data: {"choices": [], "usage": {"prompt_tokens": 120}, "timings": '
            + json.dumps(timings).encode()
            + b"}\n",
            b"data: [DONE]\n",
        ]

        class Response(io.BytesIO):
            status = 200

            def __iter__(self):
                return iter(lines)

        inst = dev.stacks.instances()["vault"]
        host = mock.Mock(urlopen=lambda req, timeout=None: Response())
        out = dev._chat(host, inst, "example-not-a-secret", "fast", "text", True)
        self.assertEqual(out["engine_timings"], {"prompt_n": 117, "cache_n": 3, "predicted_n": 20})
        body = {"choices": [{"message": {"content": "y"}}], "timings": timings}
        host = mock.Mock(urlopen=lambda req, timeout=None: Response(json.dumps(body).encode()))
        out = dev._chat(host, inst, "example-not-a-secret", "fast", "text", False)
        self.assertEqual(out["engine_timings"]["prompt_n"], 117)

    def test_the_report_gives_each_attempt_its_own_line_and_counts(self) -> None:
        outputs = {
            1: {"kind": "silence", "pass": False, "why": "a1", "result": {"usage": {
                "prompt_tokens": 49489, "prompt_tokens_details": {"cached_tokens": 49485}}}},
            2: {"kind": "silence", "pass": True, "why": "a2", "result": {"line": "trial/silence-studio"}},
        }  # fmt: skip
        records = [{"label": "trial/silence-studio", "status": "failed", "attempt": 1},
                   {"label": "trial/silence-studio", "status": "done", "attempt": 2}]  # fmt: skip

        def fetched(label, part="stdout", attempt=None):
            return json.dumps(outputs[attempt]) if label.startswith("trial/") else ""

        lines = dev.measurements_report_t06a_s2(fetched, records)
        mine = [x for x in lines if x.startswith("  trial/silence-studio attempt")]
        self.assertEqual(len(mine), 2)
        self.assertIn(
            "pass False, a1; the engine's counts (R47): prompt 49489, reused 49485", mine[0]
        )
        self.assertIn(
            "attempt 2: pass True, a2; the engine's counts (R47): the response carries no counts",
            mine[1],
        )


class A24Test(unittest.TestCase):
    """A24 part I (the thread's, D73): probe/restart-window, the reading of the restart that ended
    trial/log-deep-moe's request, read-only, with the readings the tree on the box already has."""

    LABELS = ("probe/restart-window",)

    def script(self) -> str:
        return dev.fill(dev.restart_window_script(), {})

    def test_the_step_stands_after_the_last_trial_run(self) -> None:
        order = [s.label for s in STEPS if dev.stage_of(s) == 2]
        at = order.index("probe/restart-window")
        self.assertEqual(order[at - 1], "trial/log-deep-moe")
        self.assertEqual(order[at + 1], A25Test.LABELS[0])  # A25's readings follow
        st = BY_LABEL["probe/restart-window"]
        self.assertEqual((st.mark, st.how), ("read-only", "lan"))
        self.assertIsNone(dev.long_kind(st))
        self.assertEqual(st.command, "@B@ run -- sh -s")
        self.assertEqual(dev.STDIN_STEPS["probe/restart-window"], "restart window")

    def test_the_driver_sends_the_filled_script_as_the_steps_input(self) -> None:
        d = dev.Driver(
            task="T06a", stage=2, host="a", lan_host="b", unlock_host="c", runner=FakeSSH()
        )
        sent = d.stdin_for(BY_LABEL["probe/restart-window"]).decode()
        self.assertEqual(sent, self.script())
        self.assertNotRegex(sent, r"@[A-Z0-9]+@")  # every placeholder filled

    def test_the_thread_s_windows_and_the_key_line_dropped_on_the_box(self) -> None:
        s = self.script()
        for when in (*dev.T06A_RESTART_WINDOW, *dev.T06A_RESTART_SYSTEMD):
            self.assertIn(f"'{when}'", s)
        self.assertIn("DAY='2026-11-26'", s)
        self.assertIn("STAGE1='2026-11-24'", s)
        first = next(x for x in s.splitlines() if x.startswith("journalctl") and "symbiont-*" in x)
        self.assertTrue(first.endswith("| grep -v 'api_keys'"), first)
        self.assertIn("journalctl _PID=1", s)
        # no command reads the rest of the script from the step's input; the script exits 0
        self.assertTrue(s.endswith("}\nmain </dev/null\nexit 0\n"))

    def test_nothing_is_written_on_the_box(self) -> None:
        import re

        # the commands alone: no quoted pattern (grep's words for needrestart's lines) and no
        # heading of an echo
        s = "\n".join(x for x in self.script().splitlines() if not x.startswith("echo "))
        s = re.sub(r"'[^']*'", "''", s)
        for word in ("systemctl start", "systemctl stop", "systemctl restart", "systemctl enable",
                     "apt-get", "apt install", "apt upgrade", "dpkg -i", "rm ", "tee ", "mv ",
                     "virsh start", "virsh shutdown", "virsh destroy", "virsh define", "--now",
                     "unattended-upgrade ", "needrestart -r"):  # fmt: skip
            self.assertNotIn(word, s, word)
        # every redirection goes to /dev/null
        self.assertEqual(set(re.findall(r">(?!=)[^\s);]*", s)), {">/dev/null"})

    def test_the_box_side_calls_are_those_the_tree_on_the_box_has(self) -> None:
        calls = [x.split(" box ", 1)[1].split(";")[0] for x in self.script().splitlines()
                 if x.startswith("python3 -I /opt/symbiont/tree/scripts/dev_install.py box ")]  # fmt: skip
        self.assertEqual(tuple(calls), dev.T06A_RESTART_BOX_CALLS)
        self.assertLessEqual({"facts", "lan-ports"}, set(dev.STACK_COMMANDS))

    def test_point_4s_packages_are_stage_1s_probe_stack(self) -> None:
        import re

        st = BY_LABEL["probe/stack"]
        self.assertEqual(dev.stage_of(st), 1)
        listed = re.search(r"\\n' ([^;]+); uname -r", st.command).group(1).split()
        self.assertEqual(tuple(listed), dev.T06A_STACK_PACKAGES)
        s = self.script()
        self.assertIn(f"PKGS='{' '.join(listed)}'", s)
        self.assertIn(f"PKGRE='{'|'.join(listed)}'", s)


class A25Test(unittest.TestCase):
    """A25 points 1 and 2 (the thread's, D73): each VM's own upgrades, read-only, and the router's
    journal in trial/refuse-idle's window."""

    LABELS = ("probe/vm-updates", "probe/refuse-idle-journal")
    NOW = dt.datetime(2026, 11, 26, 9, 0, 0, tzinfo=dt.UTC)

    def outputs(self, zone: str = "Etc/UTC") -> dict[str, tuple[int, str]]:
        history = "\n".join([
            "Start-Date: 2026-11-20  06:10:00", "Commandline: /usr/bin/unattended-upgrade",
            "Upgrade: libold:amd64 (1.0, 1.1)", "End-Date: 2026-11-20  06:10:05", "",
            "Start-Date: 2026-11-25  06:30:00", "Commandline: /usr/bin/unattended-upgrade",
            "Upgrade: containerd:amd64 (1.7.1, 1.7.2)", "Requested-By: someone (1000)",
            "End-Date: 2026-11-25  06:30:20", "",
        ])  # fmt: skip
        dpkg = "\n".join([
            "Log started: 2026-11-25  06:30:00", "Setting up containerd (1.7.2) ...", "",
            "Restarting services...", " systemctl restart containerd.service docker.service", "",
            "Service restarts being deferred:", " /etc/needrestart/restart.d/dbus.service", "",
            "Log ended: 2026-11-25  06:30:20", "",
        ])  # fmt: skip
        uu = "\n".join(
            [
                "2026-11-20 06:09:58,100 INFO Starting unattended upgrades script",
                "2026-11-25 06:29:58,100 INFO Starting unattended upgrades script",
                "2026-11-25 06:30:21,100 INFO All upgrades installed",
            ]
        )
        containers = json.dumps([
            {"Config": {"Labels": {"com.docker.compose.service": "nginx"}},
             "State": {"StartedAt": "2026-11-25T06:30:50.123456789Z"}, "RestartCount": 0,
             "Created": "2026-11-21T10:00:00Z"},
            {"Config": {"Labels": {"com.docker.compose.service": "open-webui"}},
             "State": {"StartedAt": "2026-11-25T06:30:12.5Z"}, "RestartCount": 0,
             "Created": "2026-11-21T10:00:01Z"},
        ])  # fmt: skip
        return {
            "timezone": (0, zone + "\n"),
            "uptime": (0, "90000.00 1.0\n"),
            "needrestart": (0, "ii  3.6-7ubuntu4.6"),
            "unattended": (0, "ii  2.9.1+nmu4ubuntu1"),
            "configured": (1, ""),
            "hook": (0, 'DPkg::Post-Invoke {"/usr/lib/needrestart/apt-pinvoke -m u || true"; };\n'),
            "periodic": (0, 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n'),
            "timers": (0, "Id=apt-daily.timer\nLastTriggerUSec=Wed 2026-11-25 18:00:00 UTC\n"
                          "NextElapseUSecRealtime=Thu 2026-11-26 18:00:00 UTC\nPersistent=yes\n\n"
                          "Id=apt-daily-upgrade.timer\nLastTriggerUSec=Wed 2026-11-25 06:29:57 UTC\n"
                          "NextElapseUSecRealtime=Thu 2026-11-26 06:20:00 UTC\nPersistent=yes\n"),
            "units": (0, "Id=docker.service\nActiveEnterTimestamp=Wed 2026-11-25 06:30:15 UTC\n"
                         "ExecMainStartTimestamp=Wed 2026-11-25 06:30:14 UTC\nNRestarts=0\n\n"
                         "Id=containerd.service\nActiveEnterTimestamp=Wed 2026-11-25 06:30:10 UTC\n"),
            "history": (0, history),
            "uu_log": (0, uu),
            "uu_dpkg": (0, dpkg),
            "containers": (0, containers),
        }  # fmt: skip

    def test_the_two_steps_stand_after_probe_restart_window(self) -> None:
        order = [s.label for s in STEPS if dev.stage_of(s) == 2]
        at = order.index(self.LABELS[0])
        self.assertEqual(tuple(order[at - 1 : at + 3]),
                         ("probe/restart-window", *self.LABELS, A26Test.LABELS[0]))  # fmt: skip
        for label in self.LABELS:
            st = BY_LABEL[label]
            self.assertEqual((st.mark, st.how), ("read-only", "lan"), label)
            self.assertIsNone(dev.long_kind(st), label)
        self.assertEqual(BY_LABEL["probe/vm-updates"].command, "@B@ stack vm-updates")
        journal = BY_LABEL["probe/refuse-idle-journal"].command
        self.assertIn(
            "--since '2026-11-25 14:06:22 UTC' --until '2026-11-25 14:07:36 UTC'", journal
        )
        self.assertIn("-u symbiont-llm.service", journal)
        self.assertTrue(journal.endswith('| grep -v api_keys"'), journal)
        self.assertIn("vm-updates", dev.STACK_COMMANDS)

    def test_the_vm_commands_only_read(self) -> None:
        commands = dev.vm_update_commands()
        self.assertEqual(set(commands), {*dev.VM_UPDATE_COMMANDS, "containers"})
        for name, command in commands.items():
            for word in ("systemctl restart", "docker restart", "systemctl start", "systemctl stop", "apt-get", "apt install",
                         "unattended-upgrade ", "rm ", "tee ", "docker compose up", "docker rm",
                         "docker stop", "docker start"):  # fmt: skip
                self.assertNotIn(word, command, (name, word))
        self.assertIn("docker inspect", commands["containers"])
        self.assertEqual(dev.VM_UPDATES_DAYS, 3)  # the thread's three days

    def test_the_reading_names_each_start_against_the_upgrade_runs(self) -> None:
        r = dev.vm_updates_reading(self.outputs(), self.NOW)
        self.assertEqual(r["since"], "2026-11-23T09:00:00Z")
        self.assertEqual(r["booted"], "2026-11-25T08:00:00Z")
        self.assertEqual(r["needrestart"]["configured_restart_mode"], "none configured")
        self.assertIn("-m u", r["needrestart"]["apt_hook"])
        self.assertEqual(r["timers"]["apt-daily-upgrade.timer"]["LastTriggerUSec"],
                         "Wed 2026-11-25 06:29:57 UTC")  # fmt: skip
        # the run of 2026-11-20 lies before the three days; Requested-By is not kept
        self.assertEqual([h["start"] for h in r["history"]], ["2026-11-25T06:30:00Z"])
        self.assertEqual(r["history"][0]["upgrade"], [("containerd:amd64", "1.7.1, 1.7.2")])
        self.assertNotIn("someone", json.dumps(r))
        self.assertEqual(len(r["unattended_log"]), 2)
        run = r["dpkg_runs"][0]
        self.assertEqual(run["restarted"], ["systemctl restart containerd.service docker.service"])
        self.assertEqual(run["deferred"], ["/etc/needrestart/restart.d/dbus.service"])
        on = r["starts_on_runs"]
        self.assertEqual(on["docker.service"]["start"], "2026-11-25T06:30:15Z")
        self.assertEqual({k for k, _ in on["docker.service"]["inside"]},
                         {"apt history", "unattended-upgrades dpkg"})  # fmt: skip
        self.assertTrue(on["container open-webui"]["inside"])
        late = on["container nginx"]
        self.assertEqual(late["inside"], [])
        self.assertEqual(late["nearest_before"]["seconds_after_its_end"], 30.0)
        self.assertEqual(len(r["needrestart_named_docker"]), 1)

    def test_another_zone_is_not_compared(self) -> None:
        r = dev.vm_updates_reading(self.outputs(zone="Europe/Berlin"), self.NOW)
        self.assertIn("not compared", r["why"])
        self.assertNotIn("starts_on_runs", r)

    def test_not_installed_and_no_containers(self) -> None:
        got = self.outputs()
        got["needrestart"] = (1, "")
        got["containers"] = (0, "")
        r = dev.vm_updates_reading(got, self.NOW)
        self.assertEqual(r["needrestart"]["installed"], "not installed (exit 1)")
        self.assertEqual(r["containers"], [])

    def test_each_vm_is_read_through_its_own_account(self) -> None:
        seen: list[tuple[str, str]] = []
        outputs = self.outputs()

        def vm_run(runner, inst, command, stdin=None, timeout=120.0):
            name = next(n for n, c in dev.vm_update_commands().items() if c == command)
            seen.append((inst, name))
            code, out = outputs[name]
            return mock.Mock(returncode=code, stdout=out)

        with mock.patch.object(dev, "_vm_run", vm_run):
            data, code = dev.stack_vm_updates(None, {"vault": "V", "studio": "S"}, now=self.NOW)
        self.assertEqual(code, 0)
        self.assertEqual(set(data), {"vault", "studio"})
        self.assertEqual(len(seen), 2 * len(dev.vm_update_commands()))


class FakeBox:
    """The box side's runner for A26's readings: an answer per command, every call kept."""

    def __init__(self, answers: dict[str, tuple[int, str]]) -> None:
        self.answers, self.calls = answers, []

    def run(self, argv, timeout=None, ok_codes=(0,), input_text=None):
        self.calls.append(tuple(argv))
        key = next((k for k in self.answers if " ".join(argv).startswith(k)), None)
        code, out = self.answers.get(key, (0, ""))
        if callable(out):
            out = out()
        return mock.Mock(returncode=code, stdout=out, stderr="", ok=code in ok_codes)


class A26Test(unittest.TestCase):
    """A26 (the thread's; D118, D119): addendum 4 built with R48 to R56, its steps in R54's order,
    R53's guard and R55's reading."""

    LABELS = ("dry/all-a26", "run/all-a26", "probe/upgrades-a26", "probe/uu-dry-run-a26",
              "probe/marks-before-a26", "run/all-again-a26", "probe/marks-after-a26")  # fmt: skip
    FILES = list(dev.A26_FILES)

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_r54s_order_and_r55s_step(self) -> None:
        order = [s.label for s in STEPS if dev.stage_of(s) == 2]
        at = order.index(self.LABELS[0])
        self.assertEqual(tuple(order[at - 1 : at + len(self.LABELS) + 1]),
                         ("probe/refuse-idle-journal", *self.LABELS, "measure/vm-trial"))  # fmt: skip
        marks = {label: BY_LABEL[label].mark for label in self.LABELS}
        self.assertEqual(marks["run/all-a26"], "writing:install")
        self.assertEqual(marks["run/all-again-a26"], "writing:install")
        self.assertEqual(marks["probe/uu-dry-run-a26"], "writing:apt-cache")
        self.assertIn("writing:apt-cache", dev.MARKS)
        for label in ("dry/all-a26", "probe/upgrades-a26", "probe/marks-before-a26",
                      "probe/marks-after-a26"):  # fmt: skip
            self.assertEqual(marks[label], "read-only", label)
        self.assertEqual(dev.codes_for(BY_LABEL["dry/all-a26"]), (1,))
        late = order.index("probe/upgrade-run-a26")
        self.assertEqual(order[late - 1], "probe/terms-after-trial")
        self.assertLess(late, order.index("max/look"))
        self.assertIn(
            "--since '2026-11-27 06:00:00 UTC'", BY_LABEL["probe/upgrade-run-a26"].command
        )

    def test_r53_a_unit_started_again_sends_nothing(self) -> None:
        when = dt.datetime(2026, 11, 26, 12, 0, 0, tzinfo=dt.UTC)
        self.assertIsNone(dev.start_mark("trial-x-2", str(self.tmp), when))
        mark = self.tmp / "trial-x-2.started"
        self.assertEqual(mark.read_text(), "2026-11-26T12:00:00Z\n")
        self.assertEqual(mark.stat().st_mode & 0o777, 0o600)
        again = dev.start_mark("trial-x-2", str(self.tmp), when)
        self.assertIn("started again by another than the driver", again)
        self.assertIn("2026-11-26T12:00:00Z", again)
        self.assertIsNone(dev.start_mark("trial-x-3", str(self.tmp), when))  # a new attempt

    def test_r53_the_box_side_checks_its_mark_before_the_trial(self) -> None:
        import argparse

        args = argparse.Namespace(what="trial", run="trial-log-deep-moe-2", target="vault",
                                  trial="log", model="deep-moe")  # fmt: skip
        result = self.tmp / "r.json"
        with (
            mock.patch.object(dev, "start_mark", return_value="started again: nothing sent"),
            mock.patch.object(dev, "measure_trial") as trial,
            mock.patch.object(dev, "_box_host"),
            mock.patch.object(dev, "_box_redactor", return_value=lambda s: s),
            mock.patch.object(dev, "_t06a_paths", return_value={"result": str(result)}),
        ):
            code = dev.box_measure(args, out=io.StringIO())
        trial.assert_not_called()
        self.assertEqual(code, 3)
        self.assertEqual(json.loads(result.read_text())["why"], "started again: nothing sent")

    def finals_text(self, one: dict, others: dict | None = None) -> str:
        lines = [{"phase": "00_preflight", "step": None, "status": "done", "msg": "ok"}, one]
        for phase in dev.A26_IN_PLACE:
            lines.append({"phase": phase, "step": None, "status": "done",
                          "msg": (others or {}).get(phase, dev.IN_PLACE)})  # fmt: skip
        lines.append({"phase": "09_security", "step": None, "status": "failed",
                      "msg": "09_security is not implemented yet"})  # fmt: skip
        return "\n".join(json.dumps(x) for x in lines)

    def one(self, **data) -> dict:
        return {"phase": "01_base", "step": None, "status": "done", "msg": "done",
                "data": {"packages": {"upgraded": [], "installed": [], "removed": []},
                         "reboot_required": False, **data}}  # fmt: skip

    def test_the_dry_run_names_the_four_files(self) -> None:
        why, named = dev.dry_verdict_a26(self.finals_text(self.one(to_write=self.FILES)))
        self.assertIsNone(why)
        self.assertIn("files: " + ", ".join(self.FILES), named[0])
        why, _ = dev.dry_verdict_a26(self.finals_text(self.one(to_write=self.FILES[:1])))
        self.assertIn("addendum 4 names", why)
        why, _ = dev.dry_verdict_a26(
            self.finals_text(self.one(to_write=self.FILES), {"08_portforward": "done"})
        )
        self.assertIn("08_portforward not in place", why)
        # 07's dry run touches no VM and reports done with no text: named, as R42 b had it
        why, named = dev.dry_verdict_a26(
            self.finals_text(self.one(to_write=self.FILES), {"07_vm_stacks": ""})
        )
        self.assertIsNone(why)
        self.assertIn("07_vm_stacks a dry run", named[1])
        # the run reads the stacks: there 07 must be in place
        finals = dev._finals(self.finals_text(self.one(
            written=self.FILES, automatic_upgrades={"daemon_reload": True}, restart_due="x"),
            {"07_vm_stacks": ""}))  # fmt: skip
        self.assertIn("07_vm_stacks not in place", dev.run_verdict_a26(finals))
        # A16 point 1 still holds: a kernel package in its upgrade stops
        kernel = self.one(to_write=self.FILES)
        kernel["data"]["packages"]["upgraded"] = [["linux-image-generic-hwe-24.04", "a", "b"]]
        self.assertIn("a kernel or mesa", dev.dry_verdict_a26(self.finals_text(kernel))[0])

    def test_the_run_writes_the_four_files_and_reports_restart_due(self) -> None:
        finals = dev._finals(self.finals_text(self.one(
            written=self.FILES, automatic_upgrades={"daemon_reload": True},
            restart_due={"services": [], "kernel": {"state": 1}})))  # fmt: skip
        self.assertIsNone(dev.run_verdict_a26(finals))
        bare = dev._finals(self.finals_text(self.one(written=self.FILES)))
        why = dev.run_verdict_a26(bare)
        self.assertIn("reloaded no systemd", why)
        self.assertIn("no restart_due", why)
        stop, report = dev.phase01_upgrades(finals["01_base"])
        self.assertIsNone(stop)  # not in place by its files alone: no stop (A26 R54 b)
        self.assertIn("restart_due", report)

    def test_the_entries_as_apt_reads_them_and_what_each_takes(self) -> None:
        dump = (
            'Unattended-Upgrade::Package-Blacklist "";\n'
            'Unattended-Upgrade::Package-Blacklist:: "linux-";\n'
            'Unattended-Upgrade::Package-Blacklist:: "nftables$";\n'
            'Unattended-Upgrade::Package-Blacklist:: "mesa\\-vulkan\\-drivers$";\n'
            'APT::Periodic::Unattended-Upgrade "1";\n'
        )
        entries = dev.blacklist_entries(dump)
        self.assertEqual(entries, ["linux-", "nftables$", "mesa\\-vulkan\\-drivers$"])
        names = ["linux-firmware", "linux-image-7.0.0-44-generic", "nftables", "libnftables1",
                 "mesa-vulkan-drivers", "systemd"]  # fmt: skip
        self.assertEqual(dev.entry_matches(entries, names), {
            "linux-": ["linux-firmware", "linux-image-7.0.0-44-generic"],
            "nftables$": ["nftables"], "mesa\\-vulkan\\-drivers$": ["mesa-vulkan-drivers"]})  # fmt: skip
        self.assertIn("not a regular expression", dev.entry_matches(["("], names)["("][0])
        text = '// x\nUnattended-Upgrade::Package-Blacklist {\n    "linux-";\n    "a$";\n};\n'
        self.assertEqual(dev.file_entries(text), ["linux-", "a$"])

    def test_r51_the_kernels_in_boot(self) -> None:
        boot = self.tmp / "boot"
        boot.mkdir()
        for name, size in (("vmlinuz-7.0.0-44-generic", 100), ("initrd.img-7.0.0-44-generic", 50),
                           ("config-7.0.0-44-generic", 5), ("vmlinuz-6.8.0-151-generic", 80),
                           ("System.map-6.8.0-151-generic", 7)):  # fmt: skip
            (boot / name).write_bytes(b"x" * size)
        (boot / "vmlinuz").symlink_to("vmlinuz-7.0.0-44-generic")
        got = dev.boot_kernels(boot)
        self.assertEqual({v: k["bytes"] for v, k in got["kernels"].items()},
                         {"6.8.0-151-generic": 87, "7.0.0-44-generic": 155})  # fmt: skip
        self.assertIn("free", got)

    def upgrades_root(self, persistent: str = "no") -> tuple[Path, FakeBox]:
        root = self.tmp / "root"
        for path, text in (
            (defaults.NEEDRESTART_CONF, "# h\n$nrconf{restart} = 'l';\n"),
            (defaults.UNATTENDED_CONF, 'X {\n    "linux-";\n};\n'),
            ("/etc/needrestart/needrestart.conf", "a\nif(-d q(/etc/needrestart/conf.d)) {\n"),
            ("/usr/sbin/needrestart", "\n".join(f"line {i}" for i in range(1, 300))),
        ):
            f = root / path.lstrip("/")
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text)
        (root / "boot").mkdir(exist_ok=True)
        timers = "".join(f"Id={t}\nPersistent={persistent}\n\n" for t in defaults.APT_TIMERS)
        box = FakeBox({
            "dpkg-query -W -f=${Package}": (0, "needrestart 3.6-7ubuntu4.6\nunattended-upgrades 2.9.1\n"),
            "needrestart -m u -b": (0, "Disabling Ubuntu mode, explicit restart mode configured\n"),
            "apt-config dump": (0, 'Unattended-Upgrade::Package-Blacklist:: "linux-";\n'),
            "dpkg-query -W -f=${db:Status-Abbrev}": (0, "ii \tlinux-firmware\nii \tsystemd\n"),
            "systemctl show": (0, timers),
        })  # fmt: skip
        return root, box

    def test_probe_upgrades_reads_section_8_and_stops_on_a_difference(self) -> None:
        root, box = self.upgrades_root()
        data, code = dev.measure_upgrades(box, root)
        self.assertEqual(code, 0, data["odd"])
        self.assertEqual(data["matches"], {"linux-": ["linux-firmware"]})
        self.assertEqual(len(data["needrestart_mode_lines_210_to_285"]), 76)
        self.assertEqual(
            data["needrestart_conf_d_lines"], ["2: if(-d q(/etc/needrestart/conf.d)) {"]
        )
        self.assertIn("Disabling Ubuntu mode", data["needrestart_hook_batch"]["stdout"][0])
        root, box = self.upgrades_root(persistent="yes")
        data, code = dev.measure_upgrades(box, root)
        self.assertEqual(code, 3)
        self.assertTrue(any("Persistent=yes" in x for x in data["odd"]))

    def test_ubuntus_dry_run_changes_nothing_and_restarts_nothing(self) -> None:
        status = self.tmp / "status"
        status.write_text("Package: x\n")
        starts = iter(["Id=a.service\nExecMainStartTimestampMonotonic=1\n",
                       "Id=a.service\nExecMainStartTimestampMonotonic=1\n"])  # fmt: skip
        box = FakeBox({
            "systemctl list-units": (0, "a.service loaded active running A\n"),
            "systemctl show": (0, lambda: next(starts)),
            "apt-config dump": (0, 'Unattended-Upgrade::Package-Blacklist:: "linux-";\n'),
            "unattended-upgrade --dry-run --debug": (0, "Initial blacklist: linux-\nNo packages found\n"),
        })  # fmt: skip
        data, code = dev.measure_uu_dry_run(box, status)
        self.assertEqual(code, 0, data)
        self.assertEqual(data["initial_blacklist"], "Initial blacklist: linux-")
        starts = iter(["Id=a.service\nExecMainStartTimestampMonotonic=1\n",
                       "Id=a.service\nExecMainStartTimestampMonotonic=2\n"])  # fmt: skip
        data, code = dev.measure_uu_dry_run(box, status)
        self.assertEqual((code, data["units_restarted"]), (3, ["a.service"]))

    def test_r55_a_unit_of_the_product_restarted_by_ubuntus_run_stops(self) -> None:
        root = self.tmp / "r55"
        logs = root / "var/log/unattended-upgrades"
        logs.mkdir(parents=True)
        (root / "var/log/apt").mkdir(parents=True)
        (logs / "unattended-upgrades.log").write_text(
            "2026-11-27 06:24:00,1 INFO Starting unattended upgrades script\n"
        )
        (logs / "unattended-upgrades-dpkg.log").write_text(
            "Log started: 2026-11-27  06:24:05\nSetting up libx (2) ...\n\nRestarting services...\n"
            "\nLog ended: 2026-11-27  06:24:30\n")  # fmt: skip
        (root / "var/log/apt/history.log").write_text("")
        listed = ("symbiont-llm.service loaded active running X\n"
                  "symbiont-t06a-trial-x-1.service loaded active exited Y\n")  # fmt: skip

        def box(start: str) -> FakeBox:
            return FakeBox(
                {
                    "systemctl list-units": (0, listed),
                    "systemctl show": (
                        0,
                        f"Id=symbiont-llm.service\nExecMainStartTimestamp=Thu {start} UTC\n",
                    ),
                }
            )

        data, code = dev.measure_upgrade_run(
            box("2026-11-26 06:56:53"), "2026-11-27 06:00:00 UTC", root
        )
        self.assertEqual(code, 0, data)
        self.assertEqual(
            list(data["starts_on_runs"]), ["symbiont-llm.service"]
        )  # no transient unit
        data, code = dev.measure_upgrade_run(
            box("2026-11-27 06:24:10"), "2026-11-27 06:00:00 UTC", root
        )
        self.assertEqual((code, data["restarted_by_the_run"]), (3, ["symbiont-llm.service"]))


class A27Test(unittest.TestCase):
    """A27 (the thread's): after Max's look, one read-only reading of the router's journal over
    both attempts of trial/log-deep-moe (point 3 a), on the box side that ran since A20."""

    LABEL = "probe/deep-moe-journal"

    def test_the_reading_after_the_look_and_its_window(self) -> None:
        order = [s.label for s in STEPS if dev.stage_of(s) == 2]
        at = order.index(self.LABEL)
        self.assertEqual(order[at - 1], "probe/look-journal-s2")
        self.assertEqual(order[at + 1], "probe/apt-run-a29")  # A29's part 5b follows it
        st = BY_LABEL[self.LABEL]
        self.assertEqual((st.mark, st.how), ("read-only", "lan"))
        self.assertEqual(
            st.command,
            "@B@ measure engine-journal --since '2026-11-26 03:54:15 UTC' "
            "--until '2026-11-27 00:02:47 UTC'",
        )
        # the box side that probe/silence-journal ran
        self.assertTrue(callable(dev.measure_router_journal))


class A29Test(unittest.TestCase):
    """A29 point 3 (the thread's): two read-only readings after Max's look, through the box
    side's ``run`` (no upload), beside the steps of the list that it reads again."""

    def test_the_two_readings_their_place_and_their_marks(self) -> None:
        order = [s.label for s in STEPS if dev.stage_of(s) == 2]
        at = order.index("probe/apt-run-a29")
        self.assertEqual(
            order[at - 1 : at + 3],
            [
                "probe/deep-moe-journal",
                "probe/apt-run-a29",
                "probe/starts-a29",
                "probe/file-streams-r57",  # R58 point 6 follows it
            ],
        )
        for label in ("probe/apt-run-a29", "probe/starts-a29"):
            st = BY_LABEL[label]
            self.assertEqual((st.mark, st.how), ("read-only", "lan"))
            self.assertTrue(st.command.startswith("@B@ run -- "))

    def test_the_timers_and_the_services_from_the_box(self) -> None:
        command = BY_LABEL["probe/apt-run-a29"].command
        for part in ("LastTriggerUSec", "ExecMainExitTimestamp", "apt-daily-upgrade.timer",
                     "apt-daily-upgrade.service", "--timestamp=utc"):  # fmt: skip
            self.assertIn(part, command)

    def test_the_starts_print_an_alias_never_a_command_line(self) -> None:
        command = BY_LABEL["probe/starts-a29"].command
        # the bracket keeps the reading's own shell out of pgrep's matches
        self.assertIn('pgrep -f -- "[-]-alias "', command)
        # only the word after --alias leaves the instance's argv, which holds the engine's key
        self.assertIn('sed -n "/^--alias$/{n;p;}"', command)
        self.assertNotIn("args=", command)
        self.assertIn("@UNITS@", command)
        self.assertIn("/run/libvirt/qemu/$d.pid", command)

    def test_the_steps_read_again_are_in_the_list(self) -> None:
        for label in ("probe/slots-fast", "probe/look-journal-s2", "probe/upgrade-run-a26",
                      "probe/vm-updates", "probe/instance-memory", "probe/terms-after-trial"):  # fmt: skip
            st = BY_LABEL[label]
            self.assertEqual((dev.stage_of(st), st.mark), (2, "read-only"), label)


class R58Test(unittest.TestCase):
    """R58 points 6 and 7 (the thread's): the Vault nginx's lines by the host's usual way into the
    Vault, with the two placeholders filled on the qube's side; the runs of D120's values."""

    LABELS = ("probe/file-streams-r57", "dry/all-r58", "probe/marks-before-r58", "probe/pending-r59",
              "run/all-r58", "probe/pending-again-r59", "run/all-again-r58",
              "probe/marks-after-r58")  # fmt: skip
    LOG = [
        "2026-11-28T08:55:30.1Z 192.0.2.10 - made-up-user [28/Nov/2026:08:55:30 +0000] "
        '"POST /api/v1/files/?process=true HTTP/1.1" 200 812 "-" "made-up agent" "-"',
        "2026-11-28T09:08:25.2Z 192.0.2.10 - made-up-user [28/Nov/2026:09:08:25 +0000] "
        '"GET /api/v1/files/made-up-file-id/process/status?stream=true HTTP/1.1" 200 4096 "-" "a" "-"',
        "2026-11-28T08:55:38.3Z 192.0.2.20 - - [28/Nov/2026:08:55:38 +0000] "
        '"POST /v1/embeddings HTTP/1.1" 200 22000 "-" "b" "-"',
        "2026-11-28T09:05:38.4Z 192.0.2.20 - - [28/Nov/2026:09:05:38 +0000] "
        '"POST /v1/embeddings HTTP/1.1" 504 160 "-" "b" "-"',
        "2026-11-28T21:40:00.5Z 192.0.2.20 - - [28/Nov/2026:21:40:00 +0000] "
        '"POST /v1/rerank HTTP/1.1" 200 900 "-" "b" "-"',
        "2026/11/28 09:05:38 [error] 30#30: *5 upstream timed out (110: Connection timed out)",
        "2026-11-28T10:00:00.6Z 192.0.2.10 - made-up-user [28/Nov/2026:10:00:00 +0000] "
        '"GET /api/v1/files/made-up-file-id/content HTTP/1.1" 200 50 "-" "a" "-"',
    ]

    def layers(self) -> tuple[list[str], list[str]]:
        import shlex

        box = shlex.split(dev.fill(BY_LABEL["probe/file-streams-r57"].command, {}))
        return box, shlex.split(box[-1])

    def test_the_place_the_marks_and_the_codes(self) -> None:
        order = [s.label for s in STEPS if dev.stage_of(s) == 2]
        at = order.index(self.LABELS[0])
        self.assertEqual(tuple(order[at - 1 : at + len(self.LABELS) + 1]),
                         ("probe/starts-a29", *self.LABELS, "probe/final-state"))  # fmt: skip
        marks = {label: BY_LABEL[label].mark for label in self.LABELS}
        for label in ("run/all-r58", "run/all-again-r58"):
            self.assertEqual(marks.pop(label), "writing:install", label)
        self.assertEqual(set(marks.values()), {"read-only"})
        self.assertEqual({BY_LABEL[label].how for label in self.LABELS}, {"lan"})
        self.assertEqual(dev.codes_for(BY_LABEL["dry/all-r58"]), (1,))
        self.assertEqual(dev.codes_for(BY_LABEL["probe/file-streams-r57"]), (0,))

    def test_the_host_logs_into_the_vault_its_usual_way(self) -> None:
        import shlex

        from symbiont_install import kvm, stacks, vmimage

        box, vm = self.layers()
        self.assertEqual(box[: box.index("--")], [*shlex.split(dev.BOX), "run"])
        ssh = box[box.index("--") + 1 :]
        usual = kvm.ssh_argv(kvm.vm("vault"), "x", key=vmimage.login_key(),
                             known_hosts=str(vmimage.known_hosts(Path(dev.STATE))))  # fmt: skip
        self.assertEqual(ssh[:-1], usual[:-1])
        self.assertEqual(vm[: len(shlex.split(stacks.compose_command()))],
                         shlex.split(stacks.compose_command()))  # fmt: skip
        self.assertEqual(vm[vm.index("--since") + 1], "2026-11-28T08:50:00Z")
        self.assertEqual(vm[vm.index("--until") + 1], "2026-11-28T21:50:00Z")
        self.assertEqual(vm[vm.index("awk") - 2 : vm.index("awk")], ["nginx", "|"])
        self.assertEqual(vm[vm.index("awk") + 1], '-F"')

    def test_no_address_stands_in_the_list(self) -> None:
        from symbiont_install import kvm

        raw = BY_LABEL["probe/file-streams-r57"].command
        self.assertNotRegex(raw, r"\d+\.\d+\.\d+\.\d+")
        self.assertNotIn(kvm.vm("vault").address, raw)
        for name in ("@VAULTSSH@", "@COMPOSE@"):
            self.assertIn(name, raw)
            self.assertIn(name, dev.PLACEHOLDERS)

    def test_the_filter_prints_no_name_no_file_id_and_no_address(self) -> None:
        import subprocess

        _box, vm = self.layers()
        at = vm.index("awk")
        out = subprocess.run(
            ["awk", vm[at + 1], vm[at + 2]],
            input="\n".join(self.LOG) + "\n",
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        self.assertEqual(
            sorted(out.splitlines()),
            sorted(
                [
                    "2026-11-28T08:55:30.1Z POST upload 200 812",
                    "2026-11-28T09:08:25.2Z GET status 200 4096",
                    "count /v1/embeddings 200 1",
                    "count /v1/embeddings 504 1",
                    "count /v1/rerank 200 1",
                    "lines 7",
                ]
            ),
        )
        for part in ("made-up-user", "192.0.2.", "made-up-file-id", "agent"):
            self.assertNotIn(part, out)

    def test_the_verdict(self) -> None:
        good = (
            "a POST upload 200 812\nb GET status 200 4096\ncount /v1/embeddings 200 354\nlines 9\n"
        )
        why, summary = dev.file_streams_verdict(good)
        self.assertIsNone(why)
        self.assertIn("lines read: 9", summary)
        self.assertIn("upload: {'200': 1}", summary)
        why, _ = dev.file_streams_verdict(good + "count /v1/embeddings 504 3\n")
        self.assertIn("other than 200", why)
        self.assertIn("'504': 3", why)
        why, summary = dev.file_streams_verdict("lines 0\n")
        self.assertIsNone(why)
        self.assertIn("no access line in the window", summary[-1])

    def finals_text(self, others: dict | None = None) -> str:
        phases = ("00_preflight", "01_base", *dev.A26_IN_PLACE)
        lines = [{"phase": p, "step": None, "status": "done",
                  "msg": (others or {}).get(p, "ok" if p == "00_preflight" else dev.IN_PLACE)}
                 for p in phases]  # fmt: skip
        lines.append({"phase": "09_security", "step": None, "status": "failed",
                      "msg": "09_security is not implemented yet"})  # fmt: skip
        return "\n".join(json.dumps(x) for x in lines)

    def test_the_dry_run_and_the_two_runs_find_every_phase_in_place(self) -> None:
        self.assertEqual(dev.dry_verdict_r58(self.finals_text()), (None, []))
        why, _ = dev.dry_verdict_r58(self.finals_text({"05_models": "done"}))
        self.assertIn("05_models not in place", why)
        why, _ = dev.dry_verdict_r58(self.finals_text({"01_base": "done"}))
        self.assertIn("01_base not in place", why)
        why, named = dev.dry_verdict_r58(self.finals_text({"07_vm_stacks": ""}))
        self.assertIsNone(why)
        self.assertIn("07_vm_stacks a dry run", named[0])
        finals = dev._finals(self.finals_text())
        for label in ("run/all-r58", "run/all-again-r58"):
            self.assertIsNone(dev.phase_verdict_t06a(BY_LABEL[label], 1, finals), label)
            moved = dev._finals(self.finals_text({"05_models": "done"}))
            self.assertIn("05_models ran again", dev.phase_verdict_t06a(BY_LABEL[label], 1, moved))


class R59Test(unittest.TestCase):
    """R59 (the thread's answer to the stop at dry/all-r58): before each run, phase 01's pending set
    by its own dry run alone and the blacklist as apt reads it; point 3's cases stop before the run;
    the runs' verdicts by points 2 and 4; the engine units' start times before the runs."""

    DUMP = (
        'Unattended-Upgrade::Package-Blacklist "";\n'
        'Unattended-Upgrade::Package-Blacklist:: "linux-";\n'
        'Unattended-Upgrade::Package-Blacklist:: "libvirt";\n'
        'Unattended-Upgrade::Package-Blacklist:: "nftables$";\n'
        'Unattended-Upgrade::Package-Blacklist:: "libvulkan1$";\n'
        'Unattended-Upgrade::Package-Blacklist:: "mesa\\-vulkan\\-drivers$";\n'
    )
    ENTRIES = ["linux-", "libvirt", "nftables$", "libvulkan1$", "mesa\\-vulkan\\-drivers$"]

    def one(self, upgraded=(), installed=(), to_write=(), entries=None, msg="") -> str:
        data = {"reboot_required": False, "restart_due": "not read: dry run", "written": [],
                "to_write": list(to_write),
                "automatic_upgrades": {"blacklist": self.ENTRIES if entries is None else entries},
                "packages": {"installed": [list(p) for p in installed],
                             "upgraded": [list(p) for p in upgraded], "removed": [], "held": []}}  # fmt: skip
        event = {"phase": "01_base", "step": None, "status": "done", "msg": msg, "data": data}
        return self.DUMP + json.dumps(event) + "\n"

    def test_the_place_the_marks_and_the_command(self) -> None:
        order = [s.label for s in STEPS if dev.stage_of(s) == 2]
        at = order.index("probe/pending-r59")
        self.assertEqual(
            order[at - 1 : at + 5],
            ["probe/marks-before-r58", "probe/pending-r59", "run/all-r58",
             "probe/pending-again-r59", "run/all-again-r58", "probe/marks-after-r58"],
        )  # fmt: skip
        from symbiont_install import phases

        for label in ("probe/pending-r59", "probe/pending-again-r59"):
            st = BY_LABEL[label]
            self.assertEqual((st.mark, st.how), ("read-only", "lan"))
            self.assertEqual(dev.codes_for(st), (0,))
            first, dry = st.command.split("; ")
            self.assertEqual(first, f"apt-config dump | grep -F '{dev.A26_BLACKLIST_KEY}::'")
            self.assertEqual(dry, "sudo -n @T@/bootstrap.sh --config @C@ --phase 01_base --dry-run")
            self.assertEqual([c.id for c in phases.resolve("01_base")], ["01_base"])
        self.assertEqual(dev.codes_for(BY_LABEL["dry/all-r58"]), (1,))

    def test_in_place_or_every_pending_package_named(self) -> None:
        why, named = dev.pending_verdict_r59(self.one(msg=dev.IN_PLACE))
        self.assertIsNone(why)
        self.assertIn("nothing pending", named[-1])
        self.assertIn("linux-, libvirt, nftables$", named[0])
        why, named = dev.pending_verdict_r59(self.one(upgraded=[("libmadeup0", "1.0-1", "1.0-2")]))
        self.assertIsNone(why)
        self.assertIn("libmadeup0 1.0-1 to 1.0-2", " ".join(named))
        # from the start of the name: nftables$ takes nftables, not libnftables1
        why, _ = dev.pending_verdict_r59(self.one(upgraded=[("libnftables1", "1.0-1", "1.0-2")]))
        self.assertIsNone(why)

    def test_point_3s_cases_stop_before_the_run(self) -> None:
        cases = {
            "linux-image-0.0.0-1-generic": "a kernel's package",
            "linux-firmware": "firmware",
            "amd64-microcode": "firmware",
            "libvirt0": "the blacklist's libvirt",
            "libvulkan1": "the blacklist's libvulkan1$",
            "nftables": "the blacklist's nftables$",
        }
        for name, why_part in cases.items():
            why, _ = dev.pending_verdict_r59(self.one(upgraded=[(name, "1.0-1", "1.0-2")]))
            self.assertIn("the pending set holds", why, name)
            self.assertIn(why_part, why, name)
        why, _ = dev.pending_verdict_r59(self.one(installed=[("linux-image-0.0.0-2-generic", "1")]))
        self.assertIn("a kernel's package", why)

    def test_other_stops_before_the_run(self) -> None:
        why, _ = dev.pending_verdict_r59(self.one(to_write=["/etc/made-up"]))
        self.assertIn("addendum 4's files are not in place", why)
        why, _ = dev.pending_verdict_r59(
            self.one(upgraded=[("libmadeup0", "1", "2")], entries=["linux-"])
        )
        self.assertIn("apt reads the blacklist", why)
        why, _ = dev.pending_verdict_r59(
            self.one(msg=dev.IN_PLACE).replace("Blacklist::", "Other::")
        )
        self.assertIn("no entry of D119's blacklist", why)
        why, _ = dev.pending_verdict_r59(self.DUMP)
        self.assertIn("no final event", why)
        why, _ = dev.pending_verdict_r59(self.one(upgraded=[("systemd", "1", "2")]))
        self.assertIn("the run's own verdict", why)

    def finals(self, one: str) -> dict:
        text = R58Test().finals_text().splitlines()
        text = [line for line in text if '"01_base"' not in line]
        return dev._finals("\n".join([*text, one.splitlines()[-1]]))

    def test_the_two_runs(self) -> None:
        for label in dev.R59_RUNS:
            st = BY_LABEL[label]
            ok = self.finals(self.one(upgraded=[("libmadeup0", "1.0-1", "1.0-2")]))
            self.assertIsNone(dev.phase_verdict_t06a(st, 1, ok), label)
            fw = self.finals(self.one(upgraded=[("amd64-microcode", "1", "2")]))
            self.assertIn("R59 point 3's cases", dev.phase_verdict_t06a(st, 1, fw))
            wrote = json.loads(self.one(upgraded=[("libmadeup0", "1", "2")]).splitlines()[-1])
            wrote["data"]["written"] = ["/etc/made-up"]
            self.assertIn("four files in place", dev.run_verdict_r59(wrote))
            kernel = self.finals(self.one(upgraded=[("linux-image-0.0.0-1-generic", "1", "2")]))
            self.assertIsNotNone(dev.phase_verdict_t06a(st, 1, kernel))

    def test_the_engine_units_start_times(self) -> None:
        was = {"engine_times": {"a.service": "1", "b.service": "2"}}
        self.assertIsNone(
            dev.engine_times_verdict_r59(was, {"engine_times": dict(was["engine_times"])})
        )
        why = dev.engine_times_verdict_r59(
            was, {"engine_times": {"a.service": "1", "b.service": "3"}}
        )
        self.assertIn("['b.service']", why)
        self.assertIn("holds no engine times", dev.engine_times_verdict_r59({}, was))


class A28Test(unittest.TestCase):
    """A28 point 1: the run folder's file of every on-box command, from made-up records; the body's
    section names it; a second generation gives the same bytes."""

    RECORDS = [
        {"attempt": 1, "command": "true", "exit": 0, "how": "lan", "label": "probe/connect",
         "mark": "read-only", "path": "lan", "status": "done", "time": "2026-11-24T04:08:00Z"},
        {"attempt": 2, "command": "@B@ measure terms --against-set", "exit": 3, "how": "lan",
         "label": "probe/terms-after-trial", "mark": "read-only", "note": "attempt 2: why",
         "path": "lan", "status": "stopped", "time": "2026-11-27T06:30:00Z"},
        {"attempt": 1, "command": "the thread's block L", "exit": None, "how": "max",
         "label": "max/look", "mark": "read-only", "path": "max", "status": "asked",
         "time": "2026-11-27T05:40:50Z"},
        {"attempt": 1, "command": "x", "exit": 0, "how": "lan", "label": "probe/not-a-step",
         "mark": "writing:requests", "path": "lan", "status": "done", "time": "2026-11-25T01:00:00Z"},
    ]  # fmt: skip

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.run_dir = Path(self._tmp.name)
        raw = "".join(json.dumps(r, sort_keys=True) + "\n" for r in self.RECORDS)
        (self.run_dir / "commands.jsonl").write_text(raw)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_the_file_and_the_bodys_section(self) -> None:
        body = dev.write_command_file(self.run_dir, "T06a")
        text = (self.run_dir / dev.COMMAND_FILE).read_text()
        self.assertTrue(text.startswith("# Every on-box command of T06a\n"))
        self.assertIn("the expect line of the step of that label in the T06a list", text)
        self.assertIn(
            "4 records, 2026-11-24 04:08:00 to 2026-11-27 06:30:00 UTC; 3 read-only, 1 writing",
            text,
        )
        lines = text.split("\n")
        at = lines.index(
            "  2 2026-11-27 06:30:00 probe/terms-after-trial a2 read-only lan exit=3 stopped"
        )
        self.assertEqual(lines[at + 1], "      $ @B@ measure terms --against-set")
        self.assertEqual(lines[at + 2], "      note: attempt 2: why")
        self.assertEqual(
            lines[at + 3], "      expect: " + BY_LABEL["probe/terms-after-trial"].expect
        )
        self.assertIn("  3 2026-11-27 05:40:50 max/look a1 read-only max exit=- asked", lines)
        self.assertIn("      expect: none, no step of this label in the T06a list", lines)
        # the body: every line without its command, the counts, the file by path, sha256, size
        self.assertNotIn("$ ", body)
        self.assertIn("  1 2026-11-24 04:08:00 probe/connect a1 read-only lan exit=0 done", body)
        data = (self.run_dir / dev.COMMAND_FILE).read_bytes()
        self.assertIn(hashlib.sha256(data).hexdigest(), body)
        self.assertIn(f"{len(data)} bytes, 4 records", body)
        self.assertIn("GitHub refuses a body above 65536 characters", body)

    def test_a_second_generation_gives_the_same_bytes(self) -> None:
        dev.write_command_file(self.run_dir, "T06a")
        first = (self.run_dir / dev.COMMAND_FILE).read_bytes()
        dev.write_command_file(self.run_dir, "T06a")
        self.assertEqual((self.run_dir / dev.COMMAND_FILE).read_bytes(), first)

    def test_the_command_line_and_the_name(self) -> None:
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            code = dev.main(["--task", "T06a", "--command-file", str(self.run_dir)])
        self.assertEqual(code, 0)
        self.assertIn("4 records", out.getvalue())
        self.assertTrue((self.run_dir / dev.COMMAND_FILE).exists())
        self.assertFalse(any(k in dev.COMMAND_FILE for k in KEYWORDS))
