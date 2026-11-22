from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from symbiont_install import cli
from symbiont_install.state import StateStore
from tests.test_config import MINIMAL


class CliTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.state_dir = self.dir / "state"
        self.config = self.dir / "config.json"
        self.config.write_text(json.dumps(MINIMAL), encoding="utf-8")
        os.chmod(self.config, 0o600)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_cli(self, *args: str) -> tuple[int, list[dict], str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(err):
            code = cli.main(
                ["--state-dir", str(self.state_dir), *args], stdout=out, handle_signals=False
            )
        events = [json.loads(line) for line in out.getvalue().splitlines()]
        return code, events, err.getvalue()

    def test_unknown_phase_is_a_usage_error(self) -> None:
        code, events, err = self.run_cli("--phase", "nonsense", "--config", str(self.config))
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertEqual(events, [])
        self.assertIn("unknown phase", err)

    def test_config_is_required_except_for_preflight(self) -> None:
        for selector in ("all", "01", "network"):
            with self.subTest(selector=selector):
                code, _, err = self.run_cli("--phase", selector)
                self.assertEqual(code, cli.EXIT_USAGE)
                self.assertIn("--config is required", err)

    def test_unsafe_config_is_refused_without_echoing_secrets(self) -> None:
        os.chmod(self.config, 0o644)
        code, _, err = self.run_cli("--config", str(self.config), "--phase", "01")
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("must be mode 600", err)
        self.assertNotIn(MINIMAL["admin_password"], err)

    def test_placeholder_phase_fails_with_state_entry(self) -> None:
        # Phase 09 is the first placeholder since T06 (phases 01 to 08 run real commands).
        code, events, _ = self.run_cli("--config", str(self.config), "--phase", "09")
        self.assertEqual(code, cli.EXIT_PHASE_FAILED)
        self.assertEqual(events[-1]["status"], "failed")
        self.assertIn("implemented in S7", events[-1]["msg"])
        entry = StateStore(self.state_dir).phase("09_security")
        self.assertEqual(entry["status"], "failed")
        progress = (self.state_dir / "progress.jsonl").read_text().splitlines()
        self.assertEqual([json.loads(line) for line in progress], events)

    def test_all_stops_at_the_first_failing_phase(self) -> None:
        # 00 to 08 recorded as done, so no real phase runs on the test machine; 09 is the first
        # placeholder and stops the run (T06).
        store = StateStore(self.state_dir)
        done = (
            "00_preflight",
            "01_base",
            "02_network",
            "03_encryption",
            "04_engine",
            "05_models",
            "06_kvm",
            "07_vm_stacks",
            "08_portforward",
        )
        for phase_id in done:
            store.mark_done(phase_id)
        code, events, _ = self.run_cli("--config", str(self.config), "--resume")
        self.assertEqual(code, cli.EXIT_PHASE_FAILED)
        self.assertEqual(
            [(e["phase"], e["status"]) for e in events[:9]], [(p, "skipped") for p in done]
        )
        self.assertEqual({e["phase"] for e in events[9:]}, {"09_security"})

    def test_lock_held_by_another_run(self) -> None:
        store = StateStore(self.state_dir)
        store.ensure_dir()
        with store.lock():
            code, _, err = self.run_cli("--config", str(self.config), "--phase", "01")
        self.assertEqual(code, cli.EXIT_LOCKED)
        self.assertIn("another installer run", err)

    def test_corrupt_state_is_a_usage_error(self) -> None:
        self.state_dir.mkdir(mode=0o700)
        (self.state_dir / "state.json").write_text("{")
        code, _, err = self.run_cli("--config", str(self.config), "--phase", "01")
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("not valid JSON", err)

    def test_dry_run_writes_nothing(self) -> None:
        # Phase 09 is the first placeholder since T06: a dry run of a real phase detects the
        # machine (D62, D79).
        code, events, _ = self.run_cli("--config", str(self.config), "--phase", "09", "--dry-run")
        self.assertEqual(code, cli.EXIT_PHASE_FAILED)
        self.assertTrue(events)
        self.assertFalse(self.state_dir.exists())


if __name__ == "__main__":
    unittest.main()
