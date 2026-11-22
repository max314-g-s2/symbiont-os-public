from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from symbiont_install import phases
from symbiont_install.phases import PHASE_MODULES
from symbiont_install.phases.base import Context, Phase, PhaseError, PlaceholderPhase, run_phase
from symbiont_install.proc import Runner
from symbiont_install.progress import Emitter, LogTail
from symbiont_install.state import StateStore


class Recorder(Phase):
    id = "99_test"
    name = "test"
    title = "Test phase"

    def __init__(self, ctx, *, done=False, fail=None):
        super().__init__(ctx)
        self.done, self.fail, self.calls = done, fail, []

    def check(self):
        self.calls.append("check")
        return self.done

    def run(self):
        self.calls.append("run")
        with self.step("write-config", pct=50):
            self.ctx.log_tail.add("detail line")
            if self.fail is not None:
                raise self.fail

    def verify(self):
        self.calls.append("verify")


class Placeholder(PlaceholderPhase):
    id = "98_later"
    name = "later"
    title = "Later"
    session = "S9"


class RunPhaseTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.out = io.StringIO()
        self.tail = LogTail()
        self.state = StateStore(self.dir)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def ctx(self, dry_run: bool = False) -> Context:
        return Context(
            emitter=Emitter(stream=self.out, log_tail=self.tail),
            runner=Runner(log_tail=self.tail),
            host=None,  # type: ignore[arg-type]  # these phases never touch the host
            log_tail=self.tail,
            state_dir=self.dir,
            state=self.state,
            dry_run=dry_run,
        )

    def events(self) -> list[dict]:
        return [json.loads(line) for line in self.out.getvalue().splitlines()]

    def test_check_true_skips_run_and_verify(self) -> None:
        phase = Recorder(self.ctx(), done=True)
        self.assertTrue(run_phase(phase, phase.ctx))
        self.assertEqual(phase.calls, ["check"])
        self.assertEqual(self.events()[-1]["status"], "done")
        self.assertEqual(self.state.phase("99_test")["message"], "already in place")

    def test_success_runs_check_run_verify_and_steps(self) -> None:
        phase = Recorder(self.ctx())
        self.assertTrue(run_phase(phase, phase.ctx))
        self.assertEqual(phase.calls, ["check", "run", "verify"])
        statuses = [(e["step"], e["status"]) for e in self.events()]
        self.assertEqual(
            statuses,
            [
                (None, "running"),
                ("write-config", "running"),
                ("write-config", "done"),
                (None, "done"),
            ],
        )
        self.assertTrue(self.state.is_done("99_test"))

    def test_phase_error_records_step_and_log_tail(self) -> None:
        phase = Recorder(self.ctx(), fail=PhaseError("write-config", "dnsmasq refused the config"))
        self.assertFalse(run_phase(phase, phase.ctx))
        entry = self.state.phase("99_test")
        self.assertEqual(entry["status"], "failed")
        self.assertEqual(entry["failed_step"], "write-config")
        self.assertEqual(entry["message"], "dnsmasq refused the config")
        self.assertIn("detail line", entry["log_tail"])
        self.assertEqual(self.events()[-1]["status"], "failed")
        self.assertEqual(phase.calls, ["check", "run"])

    def test_unexpected_exception_is_contained(self) -> None:
        phase = Recorder(self.ctx(), fail=ValueError("bad value"))
        with mock.patch("sys.stderr", io.StringIO()):
            self.assertFalse(run_phase(phase, phase.ctx))
        entry = self.state.phase("99_test")
        self.assertEqual(entry["failed_step"], "write-config")
        self.assertEqual(entry["message"], "ValueError: bad value")
        self.assertTrue(any("Traceback" in line for line in entry["log_tail"]))

    def test_placeholder_fails_cleanly_naming_the_session(self) -> None:
        ctx = self.ctx()
        self.assertFalse(run_phase(Placeholder(ctx), ctx))
        entry = self.state.phase("98_later")
        self.assertEqual(
            entry["message"], "not implemented yet (phase 98_later is implemented in S9)"
        )

    def test_dry_run_writes_no_state(self) -> None:
        phase = Recorder(self.ctx(dry_run=True))
        self.assertTrue(run_phase(phase, phase.ctx))
        self.assertFalse(self.state.path.exists())

    def test_keyboard_interrupt_is_recorded_and_reraised(self) -> None:
        phase = Recorder(self.ctx(), fail=KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            run_phase(phase, phase.ctx)
        self.assertEqual(self.state.phase("99_test")["message"], "interrupted")

    def test_log_tail_is_cleared_between_phases(self) -> None:
        self.tail.add("from an earlier phase")
        phase = Recorder(self.ctx(), fail=PhaseError(None, "boom"))
        run_phase(phase, phase.ctx)
        self.assertNotIn("from an earlier phase", self.state.phase("99_test")["log_tail"])


class RegistryTest(unittest.TestCase):
    def test_phases_follow_plan_4_1_order(self) -> None:
        loaded = phases.all_phases()
        self.assertEqual([p.id for p in loaded][0], "00_preflight")
        self.assertEqual([int(p.id[:2]) for p in loaded], list(range(13)))
        for module, phase in zip(PHASE_MODULES, loaded, strict=True):
            self.assertEqual(module[1:3], phase.id[:2])
            self.assertTrue(phase.title and phase.name)
            self.assertIn("Plan 4.1", sys.modules[phase.__module__].__doc__)
        self.assertEqual(len({p.name for p in loaded}), 13)
        self.assertEqual(loaded[-1].id, "12_verify")

    def test_resolve_by_id_number_and_name(self) -> None:
        for selector in ("02_network", "02", "2", "network"):
            with self.subTest(selector=selector):
                self.assertEqual([p.id for p in phases.resolve(selector)], ["02_network"])
        self.assertEqual(len(phases.resolve("all")), 13)
        self.assertEqual(phases.resolve("vm-stacks")[0].id, "07_vm_stacks")
        with self.assertRaises(KeyError):
            phases.resolve("13")
        with self.assertRaises(KeyError):
            phases.resolve("nonsense")

    def test_placeholders_name_their_session(self) -> None:
        # Phases 01 to 03 are implemented since T03, 04 and 05 since T04, 06 since T05, 07 and 08
        # since T06; 09 to 12 are placeholders.
        for phase in phases.all_phases()[9:]:
            self.assertTrue(issubclass(phase, PlaceholderPhase), phase.id)
            self.assertRegex(phase.session, r"^S\d+$")


if __name__ == "__main__":
    unittest.main()
