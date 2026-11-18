from __future__ import annotations

import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from symbiont_install.state import SCHEMA_VERSION, StateCorrupt, StateLocked, StateStore


class StateStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name) / "state"
        self.store = StateStore(self.dir)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_missing_file_loads_empty_state(self) -> None:
        self.assertEqual(self.store.load(), {"schema_version": SCHEMA_VERSION, "phases": {}})
        self.assertFalse(self.store.is_done("00_preflight"))

    def test_running_then_done_round_trip(self) -> None:
        self.store.mark_running("00_preflight")
        self.assertEqual(self.store.phase("00_preflight")["status"], "running")
        self.store.mark_done("00_preflight", "all checks passed")
        entry = self.store.phase("00_preflight")
        self.assertEqual(entry["status"], "done")
        self.assertEqual(entry["attempts"], 1)
        self.assertEqual(entry["message"], "all checks passed")
        self.assertIsNotNone(entry["started"])
        self.assertIsNotNone(entry["finished"])
        self.assertTrue(self.store.is_done("00_preflight"))

    def test_attempts_count_up_and_failure_keeps_last_50_lines(self) -> None:
        self.store.mark_running("02_network")
        self.store.mark_failed("02_network", "dnsmasq", "exit 2", [f"l{i}" for i in range(80)])
        self.store.mark_running("02_network")
        self.store.mark_failed("02_network", "unbound", "exit 1", [f"m{i}" for i in range(80)])
        entry = self.store.phase("02_network")
        self.assertEqual(entry["attempts"], 2)
        self.assertEqual(entry["status"], "failed")
        self.assertEqual(entry["failed_step"], "unbound")
        self.assertEqual(entry["message"], "exit 1")
        self.assertEqual(len(entry["log_tail"]), 50)
        self.assertEqual(entry["log_tail"][0], "m30")

    def test_file_and_directory_modes(self) -> None:
        self.store.mark_running("00_preflight")
        self.assertEqual(stat.S_IMODE(os.stat(self.store.path).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.dir).st_mode), 0o700)

    def test_existing_wide_directory_is_tightened(self) -> None:
        self.dir.mkdir(mode=0o755)
        os.chmod(self.dir, 0o755)  # noqa: S103 - deliberately too wide for this test
        self.store.ensure_dir()
        self.assertEqual(stat.S_IMODE(os.stat(self.dir).st_mode), 0o700)

    def test_failed_write_leaves_previous_file_and_no_temp_files(self) -> None:
        self.store.mark_running("00_preflight")
        before = self.store.path.read_text()
        with (
            mock.patch("symbiont_install.state.os.replace", side_effect=OSError("disk full")),
            self.assertRaises(OSError),
        ):
            self.store.mark_done("00_preflight")
        self.assertEqual(self.store.path.read_text(), before)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["state.json"])

    def test_corrupt_file_is_reported_and_not_overwritten(self) -> None:
        self.store.ensure_dir()
        self.store.path.write_text("{not json")
        with self.assertRaises(StateCorrupt):
            self.store.mark_running("00_preflight")
        self.assertEqual(self.store.path.read_text(), "{not json")

    def test_unknown_schema_version_is_corrupt(self) -> None:
        self.store.ensure_dir()
        self.store.path.write_text(json.dumps({"schema_version": 99, "phases": {}}))
        with self.assertRaises(StateCorrupt):
            self.store.load()

    def test_second_lock_is_refused_while_first_is_held(self) -> None:
        self.store.ensure_dir()
        with self.store.lock():
            other = StateStore(self.dir)
            with self.assertRaises(StateLocked) as ctx, other.lock():
                pass
            self.assertIn(str(os.getpid()), str(ctx.exception))
        with StateStore(self.dir).lock():
            pass

    def test_lock_file_survives_state_saves(self) -> None:
        # The lock must be on a file that os.replace never swaps out.
        self.store.ensure_dir()
        with self.store.lock():
            inode = os.stat(self.store.lock_path).st_ino
            self.store.mark_running("00_preflight")
            self.store.mark_done("00_preflight")
            self.assertEqual(os.stat(self.store.lock_path).st_ino, inode)


if __name__ == "__main__":
    unittest.main()
