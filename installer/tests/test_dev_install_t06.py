# ruff: noqa: E501
# Test data reproduces lines as the box prints them, whole.
"""scripts/dev_install.py, the T06 steps (phases 07 and 08, the probes, Max's look, the reboot).

No test touches the network, ssh or a subprocess: the driver's runner is the fake of
test_dev_install.py, its clock, sleep and monotonic are fakes (D62); the box side's stack commands
run with an injected runner and host. Made-up values come from the documentation ranges (D84).
"""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from symbiont_install import defaults, engine, stacks
from symbiont_install.config import parse_config
from tests.helpers import CallRecorder, FakeResponse, FakeWeb
from tests.test_config import MINIMAL
from tests.test_dev_install import Clock, FakeSSH, dev
from tests.test_dev_install_t05 import KEYWORDS, output_names

Result = dev.Result
CLOCK = dt.datetime(2026, 11, 21, 8, 0, tzinfo=dt.UTC)
STEPS = dev.STEPS_T06
BY_LABEL = {s.label: s for s in STEPS}
FILLED = {
    "L": "/opt/x",
    "CORES": "14",
    "RUNSTART": "2026-11-21 08:00:00 UTC",
    "RUN2START": "2026-11-21 09:00:00 UTC",
    "UNIT": "u",
    "KASTART": "k",
    "SINCE": "2026-11-21 08:30:00 UTC",
}


class ListTest(unittest.TestCase):
    def test_marks_hows_labels_and_expect_lines(self) -> None:
        labels = [s.label for s in STEPS]
        self.assertEqual(len(labels), len(set(labels)))
        for st in STEPS:
            self.assertIn(st.mark, dev.MARKS)
            self.assertIn(st.how, dev.HOWS)
            self.assertTrue(st.expect, st.label)
        lines = dev.list_lines("T06")
        self.assertTrue(lines[0].startswith("dev_install.py: the T06 step list"))
        self.assertEqual(dev.TASKS["T06"][2], STEPS)

    def test_the_split_point_and_the_order(self) -> None:
        lines = dev.list_lines("T06")
        split = next(i for i, line in enumerate(lines) if line.startswith("== split point"))

        def at(label: str) -> int:
            return next(i for i, line in enumerate(lines) if line.startswith(label + " "))

        for label in (
            "run/all",
            "probe/login-vault",
            "probe/document-studio",
            "probe/ruleset-after",
        ):
            self.assertLess(at(label), split, label)
        for label in ("max/ports-and-look", "run/all-again", "box/reboot", "local/record"):
            self.assertGreater(at(label), split, label)
        self.assertLess(at("probe/chunk"), at("run/all"))  # D90: before the stacks are built

    def test_r18s_steps_stand_after_the_boot_and_before_the_final_state(self) -> None:
        labels = [st.label for st in dev.STEPS_T06]
        at = labels.index("probe/after-boot-analyze")
        self.assertEqual(
            labels[at + 1 : at + 5],
            ["upload/tree-r18", "probe/tree-r18", "probe/look-journal-r18", "probe/final-state"],
        )
        steps = {st.label: st for st in dev.STEPS_T06}
        self.assertEqual(steps["upload/tree-r18"].command, steps["upload/tree"].command)
        self.assertEqual(steps["upload/tree-r18"].mark, "writing:upload")
        look = steps["probe/look-journal-r18"]
        self.assertEqual(look.mark, "read-only")
        self.assertIn("--previous-boot", look.command)
        self.assertIn(
            "--since '2026-11-22 05:10:00 UTC' --until '2026-11-22 05:22:00 UTC'", look.command
        )
        self.assertEqual(dev.STDIN_STEPS["upload/tree-r18"], "archive")

    def test_r16s_steps_stand_between_max_and_his_report(self) -> None:
        order = [
            "max/ports-and-look",
            "upload/tree-d92",
            "probe/tree-d92",
            "probe/look-journal",
            "probe/usage-vault",
            "probe/usage-studio",
            "probe/marks-d92-before",
            "probe/engine-times-d92-before",
            "dry/d92",
            "run/d92",
            "probe/marks-d92-after",
            "probe/engine-times-d92-after",
            "probe/settings-vault-d92",
            "probe/settings-studio-d92",
            "max/look-d92",
            "local/max-report",
            "probe/usage-vault-2",
            "probe/usage-studio-2",
            "probe/marks-before",
        ]
        self.assertEqual(
            [BY_LABEL[x].index for x in order], sorted(BY_LABEL[x].index for x in order)
        )
        self.assertEqual(BY_LABEL["upload/tree-d92"].command, BY_LABEL["upload/tree"].command)
        self.assertEqual(dev.STDIN_STEPS["upload/tree-d92"], "archive")
        self.assertEqual(BY_LABEL["run/d92"].phase, "all")
        self.assertEqual(dev.codes_for(BY_LABEL["dry/d92"]), (1,))
        self.assertEqual(BY_LABEL["max/look-d92"].how, "max")
        self.assertIn("--since '@SINCE@'", BY_LABEL["probe/look-journal"].command)
        writing = [BY_LABEL[x].mark for x in order[1:] if BY_LABEL[x].mark != "read-only"]
        self.assertEqual(writing, ["writing:upload", "writing:install", "writing:repo"])

    def test_this_tasks_box_side_runs_only_after_the_upload(self) -> None:  # R11 a
        upload = BY_LABEL["upload/tree"].index
        for st in STEPS[:upload]:
            for word in ("@B@ stack", "@B@ engine chunk", "@B@ engine memory"):
                self.assertNotIn(word, st.command, st.label)

    def test_every_probe_after_the_upload_goes_through_the_box_side(self) -> None:
        first = BY_LABEL["probe/tree"].index
        for st in STEPS[first:]:
            if st.mark == "read-only" and st.how == "lan" and st.label not in ("wait/lan",):
                ok = st.command.startswith(("@B@", "sudo -n stat", "sudo -n @T@/bootstrap.sh"))
                self.assertTrue(ok, st.label)

    def test_no_machine_in_the_list(self) -> None:
        text = "\n".join(dev.list_lines("T06"))
        for word in ("enp1", "wlx0", "/home/", defaults.LAN_SUBNET.rsplit(".", 1)[0] + "."):
            self.assertNotIn(word, text)
        for subnet in engine.VM_SUBNETS:
            self.assertNotIn(subnet.rsplit(".", 1)[0] + ".", text)

    def test_no_scanner_keyword_in_an_output_files_name(self) -> None:
        names = [n for st in STEPS for n in output_names(st)]
        names += [f"{st.slug}.stack.txt" for st in STEPS if st.phase]
        names += ["measurements.txt", "max-ports.txt", "max-look.txt", "commands.jsonl"]
        hits = [n for n in names for k in KEYWORDS if k in n.lower()]
        self.assertEqual(hits, [])

    def test_placeholders_fill_every_command(self) -> None:
        for st in STEPS:
            if st.how in ("local", "max", "unlock") or st.phase or st.cell:
                continue
            self.assertNotRegex(dev.fill(st.command, FILLED), r"@[A-Z0-9]+@", st.label)

    def test_the_two_runs_and_the_two_cells(self) -> None:
        self.assertEqual(BY_LABEL["run/all"].phase, "all")
        self.assertEqual(BY_LABEL["run/all-again"].phase, "all")
        self.assertEqual(BY_LABEL["cell/4"].cell, BY_LABEL["cell/4-converting"].cell)
        a = dev.cell_command(4, 1, "/opt/x", "-m m", "T06", BY_LABEL["cell/4"].slug)
        b = dev.cell_command(4, 1, "/opt/x", "-m m", "T06", BY_LABEL["cell/4-converting"].slug)
        self.assertNotEqual(a, b)
        self.assertIn("--unit=symbiont-t06-cell-4-converting-1", b)
        self.assertIn(f"{dev.T06_CELLS_DIR}/cell-4-1.json", a)


def finals(**changes):
    IN = dev.IN_PLACE
    base = {
        "00_preflight": ("done", ""),
        "01_base": ("done", IN),
        "02_network": ("done", IN),
        "03_encryption": ("done", IN),
        "04_engine": ("done", IN),
        "05_models": ("done", IN),
        "06_kvm": ("done", IN),
        "07_vm_stacks": ("done", ""),
        "08_portforward": ("done", ""),
        "09_security": ("failed", "not implemented yet (phase 09_security is implemented in S7)"),
    }
    base.update(changes)
    return [{"phase": p, "step": None, "status": s, "msg": m} for p, (s, m) in base.items()]


class VerdictTest(unittest.TestCase):
    def test_run_all(self) -> None:
        st = BY_LABEL["run/all"]
        self.assertIsNone(dev.phase_verdict(st, 1, finals()))
        self.assertIn(
            "04_engine ran again", dev.phase_verdict(st, 1, finals(**{"04_engine": ("done", "")}))
        )
        self.assertIn(
            "in place before",
            dev.phase_verdict(st, 1, finals(**{"07_vm_stacks": ("done", dev.IN_PLACE)})),
        )
        self.assertIn(
            "not done", dev.phase_verdict(st, 1, finals(**{"08_portforward": ("failed", "x")}))
        )

    def test_run_all_again(self) -> None:
        st = BY_LABEL["run/all-again"]
        IN = dev.IN_PLACE
        again = finals(**{"07_vm_stacks": ("done", IN), "08_portforward": ("done", IN)})
        self.assertIsNone(dev.phase_verdict(st, 1, again))
        self.assertIn(
            "07_vm_stacks ran again",
            dev.phase_verdict(st, 1, finals(**{"08_portforward": ("done", IN)})),
        )


class DocumentTest(unittest.TestCase):
    def test_the_pdf_is_the_same_every_time_and_holds_the_sentence(self) -> None:
        a, b = dev.test_pdf(), dev.test_pdf()
        self.assertEqual(a, b)
        self.assertTrue(a.startswith(b"%PDF-1.4\n"))
        self.assertTrue(a.rstrip().endswith(b"%%EOF"))
        self.assertIn(dev._pdf_escape(dev.TEST_SENTENCE).encode(), a)
        self.assertEqual(a.count(b"/Type /Page "), 3)
        self.assertEqual(dev.test_pdf(40).count(b"/Type /Page "), 40)
        startxref = int(a.rsplit(b"startxref\n", 1)[1].split(b"\n", 1)[0])
        self.assertTrue(a[startxref:].startswith(b"xref\n"))

    def test_the_query_and_the_chunk(self) -> None:
        self.assertIn("calibration constant", dev.TEST_QUERY)
        self.assertIn("forty-seven point three", dev.TEST_SENTENCE)
        self.assertGreater(len(dev.CHUNK_TEXT), 4000)
        self.assertIn("\\frac", dev.CHUNK_TEXT)
        self.assertTrue(dev.CHUNK_TEXT.isascii())

    def test_multipart_and_the_docker_time(self) -> None:
        body, ctype = dev.multipart("file", "t.pdf", b"%PDF", "application/pdf")
        boundary = ctype.split("boundary=", 1)[1]
        self.assertTrue(body.startswith(f"--{boundary}\r\n".encode()))
        self.assertTrue(body.endswith(f"\r\n--{boundary}--\r\n".encode()))
        self.assertEqual(dev._docker_since("2026-11-21 08:00:00 UTC"), "2026-11-21T08:00:00Z")
        self.assertIsNone(dev._docker_since(None))


class D92VerdictTest(unittest.TestCase):
    IN = dev.IN_PLACE

    def events(self, written=("profile fast",), **data):
        IN = self.IN
        evs = finals(**{"08_portforward": ("done", IN)})
        seven = next(e for e in evs if e["phase"] == "07_vm_stacks")
        seven["data"] = {
            "pulled": [],
            "carried": [],
            "tested": [],
            "started": [],
            "files": {"vault": [], "studio": []},
            "settings": {k: {"written": list(written)} for k in ("vault", "studio")},
            **data,
        }
        return evs

    def test_run_d92_writes_the_profiles_and_nothing_else(self) -> None:
        st = BY_LABEL["run/d92"]
        self.assertIsNone(dev.phase_verdict(st, 1, self.events()))
        self.assertIn("did more", dev.phase_verdict(st, 1, self.events(started=["vault"])))
        self.assertIn(
            "did more", dev.phase_verdict(st, 1, self.events(files={"vault": ["/x/compose.yml"]}))
        )
        self.assertIn(
            "wrote more than the profiles: retrieval",
            dev.phase_verdict(st, 1, self.events(written=("retrieval", "profile fast"))),
        )
        self.assertIn("wrote no profile", dev.phase_verdict(st, 1, self.events(written=())))
        evs = self.events()
        next(e for e in evs if e["phase"] == "07_vm_stacks")["msg"] = self.IN
        self.assertIn("no profile was written", dev.phase_verdict(st, 1, evs))
        evs = self.events()
        next(e for e in evs if e["phase"] == "01_base")["msg"] = "done"
        self.assertIn("01_base ran again", dev.phase_verdict(st, 1, evs))

    def test_the_dry_run_guard(self) -> None:
        def text(**changes):
            evs = finals(**{"08_portforward": ("done", self.IN)}, **changes)
            noise = {"phase": "07_vm_stacks", "step": "inputs", "status": "done", "msg": "x"}
            return "\n".join(json.dumps(e) for e in [noise, *evs]) + "\n"

        self.assertIsNone(dev.dry_verdict_d92(text()))
        upgrade = text(**{"01_base": ("done", "dry run: would upgrade 3 packages")})
        self.assertIn("not in place: 01_base", dev.dry_verdict_d92(upgrade))
        self.assertIn(
            "07_vm_stacks", dev.dry_verdict_d92(text(**{"07_vm_stacks": ("failed", "x")}))
        )
        self.assertIn("09_security", dev.dry_verdict_d92(text(**{"09_security": ("done", "")})))


class LookJournalTest(unittest.TestCase):
    """R16 C1: the matched part of a line only, and the tasks busy at each failure."""

    def journal(self) -> str:
        from symbiont_install import manifest

        fast = next(e for e in manifest.load() if e.name == "fast").file.rsplit("/", 1)[-1]
        pre = "2026-11-21T08:{}+00:00 box llama-server[100]: [41000] 0.00.000.000 I "
        lines = [
            ("10:00.000001", f"srv    load_model: loading model '/srv/x/{fast}'"),
            (
                "10:05.000001",
                "srv    load_model: initializing, n_slots = 4, n_ctx_slot = 8192, kv_unified = 'true'",
            ),
            ("20:00.000001", "slot launch_slot_: id  0 | task 7 | processing task, is_child = 0"),
            ("31:00.000001", "slot launch_slot_: id  1 | task 8 | processing task, is_child = 0"),
            ("31:00.000002", "slot update_slots: id  1 | task 8 | made-up prompt words"),
            ("31:01.000001", "srv  log_server_r: request: POST /v1/chat/completions 192.0.2.7 500"),
            (
                "31:02.000001",
                "srv  update_slots: failed to find free space in the KV cache, retrying with smaller batch size, off = 0, n_batch = 256, ret = 1",
            ),
            (
                "31:03.000001",
                "srv  update_slots: Context size has been exceeded. off = 0, n_batch = 1, ret = 1",
            ),
            (
                "31:03.000002",
                "slot      release: id  0 | task 7 | stop processing: n_tokens = 6400, truncated = 0",
            ),
            (
                "31:03.000003",
                "slot      release: id  1 | task 8 | stop processing: n_tokens = 1800, truncated = 0",
            ),
            ("32:00.000001", "srv  update_slots: purging slot 2 with 700 tokens"),
        ]
        out = [pre.format(t) + rest for t, rest in lines]
        out.append(
            "2026-11-21T08:33:00.000001+00:00 box llama-server[100]: 0.00.000.000 I srv  join: request for name=fast queued at position 1"
        )
        return "\n".join(out) + "\n"

    def test_the_child_its_load_line_and_the_busy_tasks(self) -> None:
        from symbiont_install import manifest

        files = {e.file.rsplit("/", 1)[-1]: e.name for e in manifest.load()}
        data = dev.look_journal(self.journal(), "2026-11-21T08:30:00", files)
        (child,) = data["children"].values()
        self.assertEqual(child["model"], "fast")
        self.assertIn("n_slots = 4, n_ctx_slot = 8192, kv_unified = 'true'", child["load"]["line"])
        self.assertEqual(
            [(f["kind"], f["busy"]) for f in child["failures"]], [("free space", 2), ("error", 2)]
        )
        kinds = [x["kind"] for x in child["lines"]]
        self.assertEqual(kinds, ["launch", "free space", "error", "release", "release", "purge"])
        self.assertEqual(data["other_lines"], 3)
        text = json.dumps(data)
        for word in ("made-up", "192.0.2.7", "box", "[100]", "join"):
            self.assertNotIn(word, text)

    def test_the_box_side_reads_the_three_units_since_boot(self) -> None:
        journal = self.journal()

        class Units(CallRecorder):
            def handle(inner, argv, kwargs):
                return journal if argv[2] == defaults.ENGINE_UNIT else ""

        runner = Units()
        data, code = dev.stack_look_journal(runner, "2026-11-21 08:30:00 UTC")
        self.assertEqual(code, 0)
        self.assertEqual(
            sorted(data),
            sorted([defaults.ENGINE_UNIT, defaults.ENGINE_EMBED_UNIT, defaults.ENGINE_RERANK_UNIT]),
        )
        self.assertEqual(data[defaults.ENGINE_UNIT]["since"], "2026-11-21T08:30:00")
        self.assertTrue(all("-b" in c and "--utc" in c for c in runner.calls))
        self.assertEqual(dev.stack_look_journal(runner, None)[1], 2)

    def r18_journal(self) -> str:
        from symbiont_install import manifest

        fast = next(e for e in manifest.load() if e.name == "fast").file.rsplit("/", 1)[-1]
        pre = "2026-11-21T09:{}+00:00 box llama-server[100]: [41000] 0.00.000.000 I "
        lines = [
            ("00:00.000001", f"srv    load_model: loading model '/srv/x/{fast}'"),
            (
                "05:00.000001",
                "slot get_availabl: id  2 | task -1 | selected slot by LRU, n_tokens = 0, t_last = 41",
            ),
            ("05:00.000002", "slot launch_slot_: id  2 | task 3 | processing task, is_child = 0"),
            (
                "05:09.000001",
                "slot      release: id  2 | task 3 | stop processing: n_tokens = 90, truncated = 0",
            ),
            (
                "10:00.000001",
                "slot get_availabl: id  1 | task -1 | selected slot by LCP similarity, f_sim_best = 0.968 (> 0.100 thold), f_keep = 0.171",
            ),
            ("10:00.000002", "slot launch_slot_: id  1 | task 9 | processing task, is_child = 0"),
            ("10:00.000003", "slot update_slots: id  1 | task 9 | made-up prompt words"),
            (
                "10:00.500001",
                "slot print_timing: id  1 | task 9 | prompt eval time =     338.30 ms /     4 tokens (   84.58 ms per token,    11.82 tokens per second)",
            ),
            (
                "10:00.500002",
                "slot print_timing: id  1 | task 9 |        eval time =   43000.00 ms /   589 tokens (   73.00 ms per token,    13.70 tokens per second)",
            ),
            (
                "10:00.500003",
                "slot print_timing: id  1 | task 9 |       total time =   43338.30 ms /   593 tokens",
            ),
            (
                "10:44.000001",
                "slot      release: id  1 | task 9 | stop processing: n_tokens = 713, truncated = 0",
            ),
            ("11:00.000001", "slot get_availabl: id  0 | task 2 | selected slot by id (0)"),
            ("11:00.000002", "slot launch_slot_: id  0 | task 11 | processing task, is_child = 0"),
            ("30:00.000001", "slot launch_slot_: id  3 | task 40 | processing task, is_child = 0"),
        ]
        return "\n".join(pre.format(t) + rest for t, rest in lines) + "\n"

    def test_r18_each_task_its_slot_its_choice_and_its_tokens(self) -> None:
        from symbiont_install import manifest

        files = {e.file.rsplit("/", 1)[-1]: e.name for e in manifest.load()}
        data = dev.look_journal(
            self.r18_journal(), "2026-11-21T09:04:00", files, "2026-11-21T09:20:00"
        )
        (child,) = data["children"].values()
        self.assertEqual(child["model"], "fast")
        self.assertEqual(data["until"], "2026-11-21T09:20:00")
        self.assertEqual([t["task"] for t in child["tasks"]], [3, 9, 11])
        first, second, third = child["tasks"]
        self.assertEqual(first["start"], "2026-11-21T09:05:00.000002+00:00")
        self.assertEqual(first["selected"]["by"], "LRU")
        self.assertEqual(first["selected"]["n_tokens"], 0)
        self.assertEqual(first["n_tokens_at_release"], 90)
        self.assertEqual(second["slot"], 1)
        self.assertEqual(second["selected"]["by"], "LCP similarity")
        self.assertEqual(second["selected"]["f_sim_best"], 0.968)
        self.assertEqual(second["selected"]["f_keep"], 0.171)
        self.assertEqual((second["read_anew"], second["written"]), (4, 589))
        self.assertEqual((second["read_anew_ms"], second["written_ms"]), (338.3, 43000.0))
        self.assertEqual(second["n_tokens_at_release"], 713)
        self.assertEqual(third["selected"]["by"], "id")
        self.assertNotIn("released", third)
        text = json.dumps(data)
        for word in ("made-up", "box", "[100]", "total time", "t_last"):
            self.assertNotIn(word, text)

    def test_r18_reads_the_boot_before_this_one_and_says_when_it_cannot(self) -> None:
        journal = self.r18_journal()

        class Units(CallRecorder):
            def handle(inner, argv, kwargs):
                if argv[2] == defaults.ENGINE_UNIT:
                    return journal
                return inner.result(argv, 1, "", "no such boot", ok=(0, 1))

        runner = Units()
        data, code = dev.stack_look_journal(
            runner, "2026-11-21 09:08:00 UTC", "2026-11-21 09:20:00 UTC", previous_boot=True
        )
        self.assertEqual(code, 0)
        self.assertTrue(all(c[3:5] == ("-b", "-1") for c in runner.calls))
        chat = data[defaults.ENGINE_UNIT]
        self.assertEqual((chat["boot"], chat["read"]), ("the one before this", True))
        self.assertEqual(chat["until"], "2026-11-21T09:20:00")
        embed = data[defaults.ENGINE_EMBED_UNIT]
        self.assertEqual((embed["read"], embed["exit"], embed["children"]), (False, 1, {}))
        self.assertNotIn("no such boot", json.dumps(data))


class VmBox(CallRecorder):
    """Answers the box side's commands into the two VMs."""

    def __init__(self, store="containerd", events="") -> None:
        super().__init__()
        self.store = store
        self.events = events
        self.ids: dict[str, str] = {}

    def handle(self, argv, kwargs):
        if argv[0] != "ssh":
            raise NotImplementedError(argv)
        command = argv[-1]
        if "docker info" in command:
            status = (
                [["driver-type", "io.containerd.snapshotter.v1"]]
                if self.store == "containerd"
                else []
            )
            return json.dumps({"DriverStatus": status})
        if "docker image inspect --format '{{.Id}}'" in command:
            ref = command.rsplit(" ", 1)[1]
            pin = next(p for p in stacks.PINS.values() if p.ref == ref)
            return self.ids.get(pin.name, pin.digest) + "\n"
        if "{{.Size}}" in command:
            return "1000\n"
        if "docker image ls" in command:
            key = next(
                k for k, i in stacks.instances().items() if argv[-2].endswith("@" + i.vm.address)
            )
            return "\n".join(p.digest for p in stacks.instances()[key].pins) + "\n"
        if "docker events" in command:
            return self.events
        if "docker version" in command:
            return "29.1.3\n"
        if "compose version" in command:
            return "2.40.3\n"
        if command.startswith("df "):
            return "Avail\n30000000000\n"
        if "meminfo" in command:
            return "MemTotal: 12000000 kB\nMemAvailable: 9000000 kB\n"
        if "uptime" in command:
            return "88.71 100.0\n"
        raise NotImplementedError(command)


class BoxStackTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = parse_config(MINIMAL)
        self.instances = stacks.instances()
        patches = [
            mock.patch.object(dev, "_config", return_value=self.cfg),
            mock.patch.object(dev, "_box_redactor", return_value=lambda text: text),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def run_box(self, what, name=None, since=None, runner=None, host=None) -> tuple[int, dict]:
        out = io.StringIO()
        if host is None:
            host = mock.Mock(runner=runner)
        code = dev.box_stack(what, name, since, runner=runner, host=host, out=out)
        return code, json.loads(out.getvalue())

    def test_facts_and_the_classic_store(self) -> None:
        code, data = self.run_box("facts", "vault", runner=VmBox())
        self.assertEqual((code, data["store"], data["images"]), (0, "containerd", 3))
        self.assertEqual(data["MemAvailable"], 9000000 * 1024)
        code, data = self.run_box("facts", "vault", runner=VmBox(store="classic"))
        self.assertEqual((code, data["store"]), (3, "classic"))

    def test_images_judge_the_ids_and_the_vaults_pulls(self) -> None:
        code, data = self.run_box(
            "images",
            "vault",
            "2026-11-21 08:00:00 UTC",
            runner=VmBox(events="load\nload\nload\ntag\ntag\ntag\n"),
        )
        self.assertEqual(code, 0)
        self.assertEqual(data["events"], {"load": 3, "tag": 3})
        self.assertTrue(all(p["pinned_id"] for p in data["pins"].values()))
        self.assertEqual(data["other_images"], 0)
        code, data = self.run_box(
            "images", "vault", "2026-11-21 08:00:00 UTC", runner=VmBox(events="pull\n")
        )
        self.assertEqual(code, 3)
        box = VmBox()
        box.ids["nginx"] = "sha256:" + "0" * 64
        code, data = self.run_box("images", "studio", runner=box)
        self.assertEqual(code, 3)
        self.assertIs(data["pins"]["nginx"]["pinned_id"], False)

    def test_lan_ports(self) -> None:
        def route(entry):
            return FakeResponse(401, b"", {"WWW-Authenticate": 'Basic realm="x"'})

        host = mock.Mock(runner=None, urlopen=FakeWeb({"*": route}), connect=lambda h, p, t: False)
        code, data = self.run_box("lan-ports", host=host)
        self.assertEqual(code, 0)
        self.assertEqual(data["3000"], {"status": 401, "basic_challenge": True})
        self.assertEqual(data["5000"], {"connected": False})
        open_web = mock.Mock(
            runner=None,
            urlopen=FakeWeb({"*": lambda e: FakeResponse(200, b"")}),
            connect=lambda h, p, t: False,
        )
        self.assertEqual(self.run_box("lan-ports", host=open_web)[0], 3)

    def test_login_verdicts(self) -> None:
        cfg = self.cfg
        good = (
            __import__("base64")
            .b64encode(f"{cfg.admin_username}:{cfg.admin_password.reveal()}".encode())
            .decode()
        )

        def route(entry):
            auth = entry["headers"].get("Authorization", "")
            if auth != "Basic " + good:
                return FakeResponse(401, b"")
            if entry["url"].endswith("/api/v1/auths/signin"):
                return FakeResponse(
                    200,
                    json.dumps(
                        {"role": "admin", "email": f"{cfg.admin_username}@vault.invalid"}
                    ).encode(),
                )
            if entry["url"].endswith("/api/config"):
                return FakeResponse(
                    200, json.dumps({"features": {"enable_signup": False}}).encode()
                )
            if entry["url"].endswith(stacks.TETHER_ROUTE):
                return FakeResponse(403, b"")
            return FakeResponse(200, b"")

        host = mock.Mock(runner=None, urlopen=FakeWeb({"*": route}))
        with mock.patch.object(dev, "_users", return_value=1):
            code, data = self.run_box("login", "vault", host=host)
        self.assertEqual(code, 0, data)
        for probe in (
            "made_up_bearer",
            "made_up_cookie",
            "made_up_bearer_and_header_on_root",
            "made_up_bearer_and_header_on_signin",
        ):
            self.assertEqual(data[probe], 401)
        self.assertEqual((data["users_before"], data["users_after"]), (1, 1))
        self.assertNotIn(cfg.admin_password.reveal(), json.dumps(data))
        with mock.patch.object(dev, "_users", side_effect=[1, 2]):
            code, _ = self.run_box("login", "vault", host=host)
        self.assertEqual(code, 3)

    def test_usage_keeps_the_numbers_and_drops_the_sign_ins_details(self) -> None:  # R16 C2
        answer = {
            "signin": {"admin": True, "email": "researcher@vault.invalid", "id": "u-made-up"},
            "status": 200,
            "chats": [{"chat": 1, "answers": [{"usage": {"prompt_tokens": 1}}]}],
        }
        with mock.patch.object(dev, "_webui", return_value=answer):
            code, data = self.run_box("usage", "vault")
        self.assertEqual(code, 0)
        self.assertEqual(data["chats"], answer["chats"])
        self.assertNotIn("u-made-up", json.dumps(data))
        self.assertNotIn("invalid", json.dumps(data))
        with mock.patch.object(dev, "_webui", return_value={"signin": {"admin": False}}):
            self.assertEqual(self.run_box("usage", "studio")[0], 3)

    def test_the_box_side_command_line(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(dev.box_main(["stack", "login"]), 2)
            with self.assertRaises(SystemExit):
                dev.box_main(["stack", "nonsense"])


class MemoryTest(unittest.TestCase):
    def test_the_new_fields_of_c12(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            (proc / "42").mkdir()
            (proc / "42" / "status").write_text(
                "VmHWM:\t 2000 kB\nVmRSS:\t 1000 kB\nRssAnon:\t 600 kB\nRssFile:\t 400 kB\nVmSwap:\t 8 kB\n"
            )
            host = mock.Mock(proc_root=proc, read=lambda p: Path(p).read_text())
            self.assertEqual(
                dev._proc_memory(host, 42),
                {
                    "VmRSS": 1024000,
                    "VmHWM": 2048000,
                    "RssAnon": 614400,
                    "RssFile": 409600,
                    "VmSwap": 8192,
                },
            )


class DriverTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.ssh = FakeSSH()
        self.clock = Clock()
        self.said: list[str] = []

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def driver(self, max_file=None):
        return dev.Driver(
            task="T06",
            host="symbiont-box",
            lan_host="symbiont-box-lan",
            unlock_host="symbiont-box-unlock",
            runner=self.ssh,
            max_file=max_file,
            out_root=self.tmp / "runs",
            fetched=self.tmp / "fetched",
            clock=lambda: CLOCK,
            sleep=self.clock.sleep,
            monotonic=self.clock.monotonic,
            say=self.said.append,
            home="/home/someone",
            repo=self.tmp,
        )

    def test_max_is_asked_and_his_file_enters_the_record(self) -> None:
        driver = self.driver()
        self.assertEqual(driver.run(only="max/ports-and-look"), 4)
        self.assertIn("--max-file", self.said[-1])
        report = self.tmp / "max.txt"
        report.write_text(
            "LAN 3000: 401 with the Basic challenge\nLAN 3001: 401 with the Basic challenge\n"
            "LAN 5000: refused\nrouter side 22 (control): CONNECTED\nrouter side 3000: no answer\n"
            "router side 3001: no answer\nrouter side 5000: no answer\nRESULT: pass\n"
            "Vault: The browser showed its own dialog for name and password.\n"
        )
        driver = self.driver(max_file=report)
        self.assertEqual(driver.run(only="local/max-report"), 0)
        out = driver.out
        self.assertTrue((out / "max-ports.txt").read_text().rstrip().endswith("RESULT: pass"))
        self.assertIn("own dialog", (out / "max-look.txt").read_text())
        record = [json.loads(x) for x in (out / "commands.jsonl").read_text().splitlines()]
        self.assertEqual(set(record[-1]["outputs"]), {"max-ports.txt", "max-look.txt"})

    def test_a_failed_block_a_stops(self) -> None:
        report = self.tmp / "max.txt"
        report.write_text("router side 3000: refused\nRESULT: FAIL\n")
        self.assertEqual(self.driver(max_file=report).run(only="local/max-report"), 3)
        self.assertEqual(self.driver().run(only="local/max-report"), 2)

    def test_the_stops_after_a_step(self) -> None:
        driver = self.driver()
        driver.values["ENGINE_TIMES"] = "Id=a\nActiveEnterTimestamp=t1"
        with self.assertRaises(dev.Stop):
            driver.after_t06(BY_LABEL["probe/engine-times-after"], "Id=a\nActiveEnterTimestamp=t2")
        driver.after_t06(BY_LABEL["probe/engine-times-after"], "Id=a\nActiveEnterTimestamp=t1")
        marks = {
            "stack": {"vault": {"nginx": ["c1", "i1"]}},
            "users_files": {},
            "secrets": {},
            "units": {},
            "kvm": {},
        }
        driver.after_t06(BY_LABEL["probe/marks-before"], json.dumps(marks))
        changed = dict(marks, stack={"vault": {"nginx": ["c2", "i1"]}})
        with self.assertRaises(dev.Stop):
            driver.after_t06(BY_LABEL["probe/marks-after"], json.dumps(changed))
        with self.assertRaises(dev.Stop):
            driver.after_t06(
                BY_LABEL["probe/images-again-vault"], json.dumps({"events": {"load": 1}})
            )
        driver.after_t06(BY_LABEL["probe/images-again-vault"], json.dumps({"events": {}}))
        with self.assertRaises(dev.Stop):
            driver.after_t06(
                BY_LABEL["probe/stack"], "systemd 255\nnftables 1.0.9\n7.0.0-43-generic\n"
            )


class R16DriverTest(unittest.TestCase):
    setUp = DriverTest.setUp
    tearDown = DriverTest.tearDown
    driver = DriverTest.driver

    def test_the_second_look_asks_for_the_threads_blocks(self) -> None:
        self.assertEqual(self.driver().run(only="max/look-d92"), 4)
        self.assertIn("thread's blocks", self.said[-1])
        self.assertIn("--max-file", self.said[-1])

    def test_the_checks_around_run_d92(self) -> None:
        driver = self.driver()
        driver.values["ENGINE_TIMES"] = "Id=a\nActiveEnterTimestamp=t1"
        for label in ("probe/engine-times-d92-before", "probe/engine-times-d92-after"):
            driver.after_t06(BY_LABEL[label], "Id=a\nActiveEnterTimestamp=t1")
            with self.assertRaises(dev.Stop):
                driver.after_t06(BY_LABEL[label], "Id=a\nActiveEnterTimestamp=t2")
        marks = {"stack": {"vault": {"nginx": ["c1", "i1"]}}, "users_files": {}, "secrets": {}}
        marks |= {"units": {}, "kvm": {}}
        driver.after_t06(BY_LABEL["probe/marks-d92-before"], json.dumps(marks))
        driver.after_t06(BY_LABEL["probe/marks-d92-after"], json.dumps(marks))
        with self.assertRaises(dev.Stop):
            driver.after_t06(
                BY_LABEL["probe/marks-d92-after"],
                json.dumps(dict(marks, stack={"vault": {"nginx": ["c2", "i1"]}})),
            )
        self.assertNotIn("STACK_MARKS", driver.values)  # part 5's reading stays its own
        good = {"profile fast": {"function_calling": True}, "admin": {"x": True}}
        driver.after_t06(BY_LABEL["probe/settings-vault-d92"], json.dumps({"settings": good}))
        for bad in ({"profile fast": {"function_calling": False}}, {"admin": {"x": True}}):
            with self.assertRaises(dev.Stop):
                driver.after_t06(
                    BY_LABEL["probe/settings-studio-d92"], json.dumps({"settings": bad})
                )
        with self.assertRaises(dev.Stop):
            driver.after_t06(BY_LABEL["dry/d92"], "")


class MeasurementsTest(unittest.TestCase):
    def test_the_report_from_the_fetched_outputs(self) -> None:
        df = "Filesystem Type 1B-blocks Used Available Use% Mounted on\n/dev/x ext4 1 1 802242871296 1% /\n"
        texts = {
            "probe/df": df,
            "probe/df-after": df.replace("802242871296", "780000000000"),
            "probe/images-vault": json.dumps({"pins": {"nginx": {"size": 100}}}),
            "probe/chunk": json.dumps(
                {"servers": {"embed": {"status": 200, "prompt_tokens": 1500, "VmRSS": 10}}}
            ),
            "measure/stack-memory": json.dumps(
                {
                    "vms": {
                        "vault": {
                            "MemAvailable": 5,
                            "containers": {"symbiont-nginx-1": "10MiB / 12GiB"},
                        }
                    },
                    "host": {"MemAvailable": 7, "SwapFree": 8},
                }
            ),
        }

        def fetched(label, part="stdout", attempt=None):
            return texts.get(label, "") if part in ("stdout", "json") else ""

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            t04 = repo / dev.T04_CELL4
            t04.parent.mkdir(parents=True)
            t04.write_text("[]")
            lines = dev.measurements_report_t06(fetched, {}, repo)
        text = "\n".join(lines)
        self.assertIn("available on / before the run (probe/df): 802242871296", text)
        self.assertIn("after (probe/df-after): 780000000000", text)
        self.assertIn("the vault's image nginx: 100", text)
        self.assertIn("the embed server after the chunk: status 200, its count 1500", text)
        self.assertIn("SwapFree 8", text)


if __name__ == "__main__":
    unittest.main()
