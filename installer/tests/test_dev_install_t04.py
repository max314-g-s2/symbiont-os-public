# ruff: noqa: E501
# Test data reproduces lines as the box prints them, whole.
"""scripts/dev_install.py, the T04 steps (phases 04 and 05, the cells, the reboot).

No test touches the network, ssh or a subprocess: the driver's runner is the fake of
test_dev_install.py, its clock, sleep and monotonic are fakes (D62), the box side runs with an
injected runner, web and subprocess function, and the engine's key is the dummy below.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from symbiont_install import defaults, engine
from tests.helpers import CallRecorder, FakeResponse, FakeWeb
from tests.test_dev_install import Clock, FakeSSH, dev

Result = dev.Result
KEY = "example-not-a-secret-key-0000000000000000000"
CLOCK = dt.datetime(2026, 11, 21, 8, 0, tzinfo=dt.UTC)
STEPS = dev.STEPS_T04
BY_LABEL = {s.label: s for s in STEPS}


class Case(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.ssh = FakeSSH()
        self.clock = Clock()
        self.said: list[str] = []
        self.ssh.answers["id"] = Result(
            0, b"uid=1000(installer) gid=1000(installer) groups=27(sudo)\n"
        )
        self.ssh.answers["hostname"] = Result(0, b"symbiont\n")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def driver(self):
        return dev.Driver(
            task="T04",
            host="symbiont-box",
            lan_host="symbiont-box-lan",
            unlock_host="symbiont-box-unlock",
            runner=self.ssh,
            out_root=self.tmp / "runs",
            fetched=self.tmp / "fetched",
            clock=lambda: CLOCK,
            sleep=self.clock.sleep,
            monotonic=self.clock.monotonic,
            say=self.said.append,
            home="/home/someone",
            repo=self.tmp,
        )

    def sent(self) -> list[str]:
        return [c[-1] for c in self.ssh.calls if c[0] == "ssh" and c[1] != "-v"]

    @property
    def out(self) -> Path:
        return self.tmp / "runs" / "2026-11-21_T04"


class ListTest(unittest.TestCase):
    def test_marks_hows_labels_and_expect_lines(self) -> None:
        labels = [s.label for s in STEPS]
        self.assertEqual(len(labels), len(set(labels)))
        for st in STEPS:
            self.assertIn(st.mark, dev.MARKS, st.label)
            self.assertIn(st.how, ("router", "lan", "unlock", "local"), st.label)
            self.assertTrue(st.expect, st.label)
            self.assertEqual(st.task, "T04")
        self.assertEqual([s.label for s in STEPS if s.how == "router"], ["probe/router-side"])
        writing = {s.label for s in STEPS if s.mark != "read-only"}
        self.assertEqual(
            writing,
            {
                "upload/tree",
                "run/all",
                "local/known-answers",
                "diag/sandbox",
                "run/all-again",
                "cells/stop",
                "cells/dir",
                *(f"cell/{n}" for n in range(1, 9)),
                "cells/clean",
                "cells/start",
                "local/cells",
                "upload/tree-2",
                "run/05",
                "box/reboot",
                "local/record",
            },
        )
        # the revisions of round 1 stand in the list
        for label in ("probe/stack", "probe/after-boot-memory"):
            self.assertIn(label, BY_LABEL)
        self.assertLess(
            BY_LABEL["probe/after-boot-first"].index, BY_LABEL["probe/after-boot-memory"].index
        )

    def test_list_with_and_without_the_task(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(dev.main(["--list", "--task", "T04"]), 0)
        lines = out.getvalue().splitlines()
        self.assertEqual(lines, dev.list_lines("T04"))
        self.assertTrue(lines[0].startswith("dev_install.py: the T04 step list"))
        split = next(i for i, line in enumerate(lines) if line.startswith("== split point"))
        self.assertLess(
            lines.index(next(x for x in lines if x.startswith("probe/engine-ns "))), split
        )
        self.assertGreater(
            lines.index(next(x for x in lines if x.startswith("run/all-again "))), split
        )
        both = dev.list_lines()
        t03 = len(dev.list_lines("T03"))
        self.assertEqual(both[:t03], dev.list_lines("T03"))
        self.assertEqual(both[t03 : t03 + len(lines)], lines)
        # T05's list follows T04's in --list (T05), T06's follows T05's (T06), and T06a's
        # follows T06's (T06a)
        t05 = dev.list_lines("T05")
        self.assertEqual(both[t03 + len(lines) : t03 + len(lines) + len(t05)], t05)
        t06 = dev.list_lines("T06")
        start = t03 + len(lines) + len(t05)
        self.assertEqual(both[start : start + len(t06)], t06)
        self.assertEqual(both[start + len(t06) :], dev.list_lines("T06a"))

    def test_running_needs_the_task(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            dev.main(["--host", "a", "--lan-host", "b", "--unlock-host", "c"])

    def test_no_machine_in_the_list(self) -> None:
        text = "\n".join(dev.list_lines("T04"))
        for word in ("enp1", "wlx0", "/home/", defaults.LAN_SUBNET.rsplit(".", 1)[0] + "."):
            self.assertNotIn(word, text)

    def test_only_stat_touches_the_key_file(self) -> None:
        for st in STEPS:
            command = dev.fill(st.command, {"L": "x", "CORES": "14", "RUNSTART": "t", "UNIT": "u"})
            if engine.key_path() in command or "engine-api-key" in command:
                self.assertTrue(command.startswith("sudo -n stat -c '%i %Y %a %U:%G' "), st.label)

    def test_every_probe_after_the_key_goes_through_the_box_side(self) -> None:
        first = BY_LABEL["probe/stack"].index
        for st in STEPS[first:]:
            if st.mark == "read-only" and st.how == "lan" and st.label not in ("wait/lan",):
                ok = (
                    st.command.startswith("@B@")
                    or st.command.startswith("sudo -n stat")
                    or st.command.startswith("ls -l --time-style")
                )
                self.assertTrue(ok, st.label)


class PartOneTest(Case):
    def test_part_1_sends_exactly_the_list(self) -> None:
        self.ssh.answers["df -B1 -T /"] = Result(
            0,
            b"Filesystem Type 1B-blocks Used Available Use% Mounted on\n/dev/mapper/x ext4 980650221568 1 926576893952 1% /\n",
        )
        self.ssh.answers["ls -d"] = Result(
            2, b"", b"ls: cannot access '/opt/symbiont-llm': No such file or directory\n"
        )
        code = self.driver().run(through="probe/state")
        self.assertEqual(code, 0, self.said)
        expected = [dev.fill(s.command, {}) for s in STEPS[: BY_LABEL["probe/state"].index + 1]]
        self.assertEqual(self.sent(), expected)
        self.assertEqual(self.ssh.calls[3][-2], "symbiont-box")  # the router side, once
        record = [
            json.loads(line) for line in (self.out / "commands.jsonl").read_text().splitlines()
        ]
        self.assertEqual(
            [r["label"] for r in record][:3], ["probe/connect", "probe/id", "probe/hostname"]
        )

    def test_too_little_space_stops(self) -> None:
        self.ssh.answers["df -B1 -T /"] = Result(
            0,
            b"Filesystem Type 1B-blocks Used Available Use% Mounted on\n/dev/mapper/x ext4 2 1 1000 1% /\n",
        )
        self.assertEqual(self.driver().run(through="probe/df"), 3)
        self.assertIn("the lineup needs more", self.said[-1])

    def test_a_removal_in_the_gomp_simulation_stops(self) -> None:
        self.ssh.answers["apt-get -s install libgomp1"] = Result(
            0, b"Inst libgomp1 (1)\nRemv libfoo [1]\n"
        )
        self.assertEqual(self.driver().run(through="probe/sim-gomp"), 3)


def finals(**overrides):
    base = {
        "00_preflight": {"phase": "00_preflight", "step": None, "status": "done", "msg": ""},
        "01_base": {"phase": "01_base", "step": None, "status": "done", "msg": dev.IN_PLACE},
        "02_network": {"phase": "02_network", "step": None, "status": "done", "msg": dev.IN_PLACE},
        "03_encryption": {
            "phase": "03_encryption",
            "step": None,
            "status": "done",
            "msg": dev.IN_PLACE,
        },
        "04_engine": {
            "phase": "04_engine",
            "step": None,
            "status": "done",
            "msg": "",
            "data": {"backend": "vulkan", "archive_fetched": True},
        },
        "05_models": {
            "phase": "05_models",
            "step": None,
            "status": "done",
            "msg": "",
            "data": {"threads": 14, "fetched_bytes": 119230212864},
        },
        "06_kvm": {
            "phase": "06_kvm",
            "step": None,
            "status": "failed",
            "msg": "not implemented yet (phase 06_kvm is implemented in S5)",
        },
    }
    for key, value in overrides.items():
        base[key] = {**base[key], **value}
    return list(base.values())


class RunTest(Case):
    def progress(self, events) -> None:
        self.ssh.progress = "".join(json.dumps(e) + "\n" for e in events)

    def run_step(self, label, driver=None):
        driver = driver or self.driver()
        driver.state["attempts"][label] = 0
        driver.step(BY_LABEL[label])
        return driver

    def test_run_all_fetches_the_header_forms_and_learns_the_values(self) -> None:
        self.progress(finals())
        self.ssh.unit_states = ["ActiveState=active\nSubState=exited\nExecMainStatus=1\n"]
        driver = self.run_step("run/all")
        unit = "symbiont-install-t04-all-1"
        allowed = {
            dev.COUNT_COMMAND,
            dev.start_command("all", unit),
            dev.poll_command(unit),
            *dev.fetch_commands(unit, 0, "T04").values(),
        }
        self.assertEqual(set(self.sent()), allowed)
        self.assertIn(f"{dev.BOX} show engine", self.sent())
        self.assertEqual(driver.values["BACKEND"], "vulkan")
        self.assertEqual(driver.values["L"], "/opt/symbiont-llm/vulkan/llama-b12359")
        self.assertEqual(driver.values["CORES"], "14")
        self.assertEqual(driver.values["RUNSTART"], "2026-11-21 08:00:00 UTC")
        self.assertTrue((self.out / "run-all.progress.txt").exists())

    def test_resume_reattaches_to_a_running_unit(self) -> None:
        driver = self.driver()
        driver.state["units"]["run/all"] = {
            "unit": "symbiont-install-t04-all-1",
            "since": 7,
            "attempt": 1,
        }
        self.ssh.unit_states = [
            "ActiveState=active\nSubState=running\n",  # the check before re-attaching
            "ActiveState=active\nSubState=running\n",
            "ActiveState=active\nSubState=exited\nExecMainStatus=1\n",
        ]
        self.progress(finals())
        driver.state["attempts"]["run/all"] = 1
        driver.step(BY_LABEL["run/all"])
        self.assertFalse(any(c.startswith("sudo -n systemd-run") for c in self.sent()))
        self.assertIn(f"{dev.BOX} show progress --from 7", self.sent())
        self.assertIn("re-attached to symbiont-install-t04-all-1, which still runs", self.said)

    def test_the_long_run_limit_leaves_the_unit_running(self) -> None:
        self.ssh.unit_states = ["ActiveState=active\nSubState=running\n"] * 2000
        with self.assertRaises(dev.Stop) as ctx:
            self.run_step("run/all")
        self.assertIn("left running", str(ctx.exception))
        self.assertGreaterEqual(self.clock.t, dev.LONG_RUN_LIMIT_S)
        self.assertFalse(any("systemctl stop" in c for c in self.sent()))

    def test_verdicts(self) -> None:
        st_all, st_again, st_05 = BY_LABEL["run/all"], BY_LABEL["run/all-again"], BY_LABEL["run/05"]
        self.assertIsNone(dev.phase_verdict(st_all, 1, finals()))
        self.assertIsNotNone(
            dev.phase_verdict(
                st_all,
                1,
                finals(**{"05_models": {"status": "failed", "msg": "deep did not answer"}}),
            )
        )
        again = finals(
            **{
                "04_engine": {"msg": dev.IN_PLACE, "data": {"archive_fetched": False}},
                "05_models": {"msg": dev.IN_PLACE, "data": {"fetched_bytes": 0}},
            }
        )
        self.assertIsNone(dev.phase_verdict(st_again, 1, again))
        upgraded = [dict(e, msg="") if e["phase"] == "01_base" else e for e in again]
        self.assertIsNone(dev.phase_verdict(st_again, 1, upgraded))  # R5: reported, no failure
        fetched = finals(
            **{
                "04_engine": {"msg": dev.IN_PLACE, "data": {"archive_fetched": False}},
                "05_models": {"msg": dev.IN_PLACE, "data": {"fetched_bytes": 5}},
            }
        )
        self.assertIn("fetched 5 bytes", dev.phase_verdict(st_again, 1, fetched))
        ran = finals(**{"04_engine": {"msg": dev.IN_PLACE}})
        self.assertIn("05_models ran again", dev.phase_verdict(st_again, 1, ran))
        self.assertIsNone(
            dev.phase_verdict(st_05, 0, [{"phase": "05_models", "step": None, "status": "done"}])
        )

    def test_the_key_stat_must_not_change(self) -> None:
        driver = self.driver()
        self.ssh.answers[f"sudo -n stat -c '%i %Y %a %U:%G' {engine.key_path()}"] = Result(
            0, b"4242 1795 600 root:root\n"
        )
        self.run_step("probe/key-before", driver)
        self.run_step("probe/key-after", driver)
        self.ssh.answers[f"sudo -n stat -c '%i %Y %a %U:%G' {engine.key_path()}"] = Result(
            0, b"4243 1796 600 root:root\n"
        )
        with self.assertRaises(dev.Stop):
            self.run_step("probe/key-after", driver)

    def test_conditional_steps_are_skipped_unless_their_value_is_set(self) -> None:
        driver = self.driver()
        for label in ("diag/sandbox", "upload/tree-2", "run/05"):
            driver.step(BY_LABEL[label])
        self.assertEqual(self.sent(), [])
        record = [
            json.loads(line) for line in (self.out / "commands.jsonl").read_text().splitlines()
        ]
        self.assertTrue(all(r["status"].startswith("skipped") for r in record))

    def test_a_unit_that_is_not_active_stops(self) -> None:
        self.ssh.answers[dev.fill(BY_LABEL["probe/units"].command, {})] = Result(
            0, b"active\ninactive\nenabled\n"
        )
        with self.assertRaises(dev.Stop):
            self.run_step("probe/units")


def bench_rows(tg0, tg4096=None, *, gpu=False, pp=(60.0, 0.5)):
    rows = []
    for depth, tg in ((0, tg0), (4096, tg4096)):
        if tg is None:
            continue
        common = {
            "build_number": 12359,
            "build_commit": "b1b770d90",
            "backends": "Vulkan",
            "gpu_info": "Intel(R) Arc(tm) Graphics (MTL)",
            "devices": "auto" if gpu else "none",
            "n_gpu_layers": 99 if gpu else -1,
            "n_threads": 4 if gpu else 14,
            "n_depth": depth,
        }
        rows.append({**common, "n_prompt": 512, "n_gen": 0, "avg_ts": pp[0], "stddev_ts": pp[1]})
        rows.append({**common, "n_prompt": 0, "n_gen": 128, "avg_ts": tg[0], "stddev_ts": tg[1]})
    return rows


class CellsRuleTest(unittest.TestCase):
    def cells(self, moe_on, moe_off, vision_on, vision_off):
        return {
            3: bench_rows((12.0, 0.05), moe_on),
            4: bench_rows((11.9, 0.05), moe_off),
            5: bench_rows((15.0, 0.1), vision_on),
            6: bench_rows((15.1, 0.1), vision_off),
        }

    def test_both_entries_name_the_same_winner(self) -> None:
        state, verdicts = dev.flash_attention_rule(
            self.cells((9.0, 0.1), (10.0, 0.1), (8.0, 0.1), (9.0, 0.1))
        )
        self.assertEqual((state, verdicts), ("off", {"deep-moe": "off", "fast-vision": "off"}))
        state, _ = dev.flash_attention_rule(
            self.cells((10.0, 0.1), (9.0, 0.1), (9.0, 0.1), (8.0, 0.1))
        )
        self.assertEqual(state, "on")

    def test_a_tie_or_two_winners_give_off(self) -> None:
        tie = self.cells((10.0, 0.3), (10.2, 0.3), (9.0, 0.1), (8.0, 0.1))
        self.assertEqual(
            dev.flash_attention_rule(tie), ("off", {"deep-moe": "tie", "fast-vision": "on"})
        )
        split = self.cells((10.0, 0.1), (9.0, 0.1), (8.0, 0.1), (9.0, 0.1))
        self.assertEqual(dev.flash_attention_rule(split)[0], "off")

    def test_the_d50_finding_and_the_report(self) -> None:
        cells = {
            1: bench_rows((13.5, 0.02), (12.7, 0.09), gpu=True),
            2: bench_rows((2.4, 0.05), gpu=True),
            3: bench_rows((12.0, 0.05), (9.0, 0.1)),
            4: bench_rows((11.9, 0.05), (10.0, 0.1)),
            5: bench_rows((15.0, 0.1), (8.0, 0.1)),
            6: bench_rows((15.1, 0.1), (9.0, 0.1)),
            7: bench_rows((12.2, 0.07)),
            8: bench_rows((2.7, 0.05)),
        }
        t02 = {1: bench_rows((13.52, 0.02), gpu=True)}
        lines, state, findings = dev.cells_report(cells, t02)
        self.assertEqual(state, "off")
        self.assertEqual(findings, ["D50: deep GPU 2.40 ± 0.05 below CPU 2.70 ± 0.05"])
        text = "\n".join(lines)
        self.assertIn(
            "1 fast: T04 tg128 13.50 ± 0.02, pp512 60.00 ± 0.50; T02 tg128 13.52 ± 0.02", text
        )
        self.assertIn("the lineup's rate of deep-moe: cell 4, tg128 at depth 0 11.90 ± 0.05", text)
        self.assertIn("fast: GPU 13.50 ± 0.02, CPU 12.20 ± 0.07: no finding", text)

    def test_the_t02_files_named_exist(self) -> None:
        for path in dev.T02_CELLS.values():
            self.assertTrue((dev.REPO / path).is_file(), path)

    def test_cell_validity(self) -> None:
        gpu_args = BY_LABEL["cell/1"].cell[1]
        cpu_args = BY_LABEL["cell/7"].cell[1]
        good_gpu = json.dumps(bench_rows((13.5, 0.1), (12.7, 0.1), gpu=True)).encode()
        self.assertIsNone(dev.cell_validity(good_gpu, gpu_args, "14"))
        # R7: gpu_info names the Arc in a -dev none row too; devices and layers decide
        cpu_rows_as_gpu = json.dumps(bench_rows((12.0, 0.1), (11.0, 0.1))).encode()
        self.assertIn("R7", dev.cell_validity(cpu_rows_as_gpu, gpu_args, "14"))
        self.assertIsNone(
            dev.cell_validity(json.dumps(bench_rows((12.0, 0.1))).encode(), cpu_args, "14")
        )
        self.assertIsNotNone(
            dev.cell_validity(json.dumps(bench_rows((12.0, 0.1))).encode(), cpu_args, "18")
        )
        other = [dict(r, build_number=12360) for r in bench_rows((12.0, 0.1))]
        self.assertEqual(
            dev.cell_validity(json.dumps(other).encode(), cpu_args, "14"),
            "a result of another build",
        )
        self.assertIsNotNone(dev.cell_validity(b"not json", cpu_args, "14"))


class CellRunTest(Case):
    def setUp(self) -> None:
        super().setUp()
        self.rows = json.dumps(bench_rows((12.2, 0.07))).encode()
        self.backgrounds = [b"inactive\n" * 9 + b"0.10 0.20 0.30 1/200 999\n"] * 4

    def fake(self):
        real = self.ssh.run

        def run(argv, timeout, stdin=None):
            command = argv[-1]
            if command == dev.BACKGROUND_COMMAND:
                self.ssh.calls.append(list(argv))
                return Result(0, self.backgrounds.pop(0))
            if command.startswith("sudo -n cat ") and command.endswith(".json"):
                self.ssh.calls.append(list(argv))
                return Result(0, self.rows)
            return real(argv, timeout, stdin)

        self.ssh.run = run

    def test_a_cell_runs_as_the_engines_account_and_is_fetched(self) -> None:
        self.fake()
        driver = self.driver()
        driver.values.update(L="/opt/symbiont-llm/vulkan/llama-b12359", CORES="14")
        driver.state["attempts"]["cell/7"] = 0
        driver.step(BY_LABEL["cell/7"])
        start = next(c for c in self.sent() if c.startswith("sudo -n systemd-run"))
        self.assertIn("--uid=symbiont-llm --gid=symbiont-llm", start)
        self.assertIn("-p SupplementaryGroups=render -p SupplementaryGroups=video", start)
        self.assertIn("StandardOutput=file:/var/lib/symbiont/t04-cells/cell-7-1.json", start)
        self.assertTrue(
            start.endswith(
                "/opt/symbiont-llm/vulkan/llama-b12359/llama-bench -m /srv/symbiont/models/Qwen3.6-35B-A3B-Q4_K_M.gguf -p 512 -n 128 -r 3 -o json -dev none -t 14 -fa 1 -d 0"
            )
        )
        self.assertEqual(driver.values["CELL7"], "1")
        self.assertTrue((self.out / "cell-7.json").exists())

    def test_a_disturbed_cell_runs_once_more_and_the_second_counts(self) -> None:
        self.backgrounds[0] = b"activating\n" + b"inactive\n" * 8 + b"1.0 1.0 1.0 2/200 999\n"
        self.fake()
        driver = self.driver()
        driver.values.update(L="/opt/symbiont-llm/vulkan/llama-b12359", CORES="14")
        driver.state["attempts"]["cell/7"] = 0
        driver.step(BY_LABEL["cell/7"])
        starts = [c for c in self.sent() if c.startswith("sudo -n systemd-run")]
        self.assertEqual(len(starts), 2)
        self.assertIn("cell-7-2.json", starts[1])
        self.assertEqual(driver.values["CELL7"], "2")

    def cells_with_off_ahead(self):
        driver = self.driver()
        for n in range(1, 9):
            gpu = n in (1, 2)
            depth = (10.0, 0.1) if n in (3, 5) else (11.0, 0.1) if n in (4, 6) else None
            rows = bench_rows((12.0, 0.1), depth, gpu=gpu)
            path = self.tmp / "fetched" / f"cell-{n}" / "1" / "json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(rows))
            driver.values[f"CELL{n}"] = "1"
        return driver

    def test_local_cells_keeps_going_when_the_default_stands(self) -> None:
        driver = self.cells_with_off_ahead()
        with mock.patch.object(defaults, "ENGINE_CPU_FLASH_ATTN", "off"):
            driver.step(BY_LABEL["local/cells"])
        self.assertEqual(driver.values["FA_CHANGED"], "0")

    def test_local_cells_stops_for_a_changed_default(self) -> None:
        driver = self.cells_with_off_ahead()
        with (
            mock.patch.object(defaults, "ENGINE_CPU_FLASH_ATTN", "on"),
            self.assertRaises(dev.Stop) as ctx,
        ):
            driver.step(BY_LABEL["local/cells"])
        self.assertEqual(ctx.exception.code, 4)
        self.assertEqual((driver.values["FA_CHANGED"], driver.values["FA_STATE"]), ("1", "off"))
        self.assertIn("local/cells", driver.state["done"])
        self.assertIn("the CPU presets take: off", (self.out / "cells.txt").read_text())


class KnownAnswerTableTest(Case):
    def write_progress(self, answers) -> None:
        event = {
            "phase": "05_models",
            "step": None,
            "status": "done",
            "msg": "",
            "data": {"known_answers": answers, "threads": 14, "fetched_bytes": 1},
        }
        path = self.tmp / "fetched" / "run-all" / "1" / "progress"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(event) + "\n")

    def answer(self, entry, place, rss, drm=()):
        return {
            "entry": entry,
            "place": place,
            "status": 200,
            "pass": True,
            "why": "pass",
            "elapsed_s": 1.0,
            "content": "Paris",
            "instance": {"VmRSS": rss, "VmHWM": rss, "drm": list(drm)},
        }

    def test_the_table_and_the_condition_of_diag(self) -> None:
        self.write_progress(
            [
                self.answer("fast", "gpu", 1_673_986_048),
                self.answer("deep-moe", "cpu", 60_000_000_000),
            ]
        )
        driver = self.driver()
        driver.state["attempts"]["run/all"] = 1
        driver.step(BY_LABEL["local/known-answers"])
        self.assertEqual(driver.values["DIAG"], "0")
        table = (self.out / "known-answers.txt").read_text()
        self.assertIn("fast gpu 200 True pass", table)

    def test_a_gpu_entry_with_its_weights_in_host_memory_sets_diag(self) -> None:
        self.write_progress([self.answer("fast", "gpu", 19_000_000_000)])
        driver = self.driver()
        driver.state["attempts"]["run/all"] = 1
        driver.step(BY_LABEL["local/known-answers"])
        self.assertEqual(driver.values["DIAG"], "1")
        # DRM keys that name memory are evidence of the device
        answer = self.answer("fast", "gpu", 19_000_000_000, [{"drm-total-system0": "20 GiB"}])
        self.assertFalse(dev.gpu_evidence_missing(answer, 20_542_732_576))

    def test_df_available(self) -> None:
        text = "Filesystem Type 1B-blocks Used Available Use% Mounted on\n/dev/x ext4 9 1 926576893952 1% /\n"
        self.assertEqual(dev.df_available(text), 926576893952)
        self.assertIsNone(dev.df_available("nonsense"))


# --- the box side: the key's mask ---------------------------------------------------------------


class EngineBoxRunner(CallRecorder):
    def handle(self, argv, kwargs):
        if argv[:2] == ("systemctl", "is-active"):
            on = argv[2] == "symbiont-llm.service"
            return self.result(argv, 0 if on else 3, "active\n" if on else "inactive\n", ok=(0, 3))
        if argv[:2] == ("systemctl", "show"):
            return "0"
        if argv[0] == "journalctl":
            return f"[   12.500000] symbiont llama-server[1]: srv load: (startup) loading model fast {KEY}\n[   20.250000] x: model loaded\n"
        raise AssertionError(argv)


class BoxKeyMaskTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        key_file = self.tmp / "engine-api-key"
        key_file.write_text(engine.render_key(KEY))
        self.patches = [
            mock.patch.object(dev, "KEY_FILE", str(key_file)),
            mock.patch.object(dev, "CONFIG", str(self.tmp / "absent-config.json")),
            mock.patch.object(dev, "REDACT_FILE", str(self.tmp / "absent-redact.json")),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self) -> None:
        for p in self.patches:
            p.stop()
        self._tmp.cleanup()

    def echo_web(self) -> FakeWeb:
        def echo(entry):
            auth = entry["headers"].get("Authorization", "")
            if entry["url"].endswith("/v1/models") and auth != f"Bearer {KEY}":
                return FakeResponse(401, b"{}")
            body = {
                "choices": [{"message": {"content": f"Paris, said {auth}"}}],
                "data": [{"id": "fast", "status": {"value": "loaded"}, "note": auth}],
            }
            return FakeResponse(200, json.dumps(body).encode())

        return FakeWeb({"*": echo})

    def test_box_run_masks_the_key(self) -> None:
        out, err = io.StringIO(), io.StringIO()

        def fake_run(command, **kwargs):
            return SimpleNamespace(
                stdout=f"a {KEY} b\n".encode(), stderr=KEY.encode(), returncode=0
            )

        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = dev.box_run(["journalctl"], dev._box_redactor(), run=fake_run)
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue(), "a [redacted] b\n")
        self.assertNotIn(KEY, err.getvalue())

    def test_the_engine_commands_print_codes_and_answers_never_the_key(self) -> None:
        for what in ("status", "first-answer"):
            with self.subTest(what=what):
                out = io.StringIO()
                code = dev.box_engine(
                    what, runner=EngineBoxRunner(), urlopen=self.echo_web(), out=out
                )
                text = out.getvalue()
                self.assertNotIn(KEY, text)
                data = json.loads(text)
                if what == "status":
                    self.assertEqual(code, 0)
                    self.assertEqual(
                        {k: data["ports"][0][k] for k in ("no_key", "wrong_key", "key")},
                        {"no_key": 401, "wrong_key": 401, "key": 200},
                    )
                else:
                    self.assertIn("[redacted]", text)  # the reply and a journal line echoed it
                    self.assertTrue(data["pass"])
                    self.assertEqual(
                        [m["line"].split(": ", 1)[-1][:10] for m in data["router_lines"]],
                        ["srv load: ", "model load"],
                    )

    def test_show_engine_is_masked_too(self) -> None:
        state = self.tmp / "state"
        state.mkdir()
        (state / defaults.ENGINE_FILE).write_text(json.dumps({"backend": "vulkan", "note": KEY}))
        out = io.StringIO()
        with mock.patch.object(dev, "STATE", str(state)), contextlib.redirect_stdout(out):
            self.assertEqual(dev.box_main(["show", "engine"]), 0)
        self.assertNotIn(KEY, out.getvalue())
        self.assertIn("vulkan", out.getvalue())


if __name__ == "__main__":
    unittest.main()
