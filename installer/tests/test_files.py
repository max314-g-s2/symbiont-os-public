"""Installing rendered files under the host's root (phases 01 to 03)."""

from __future__ import annotations

import os
import stat
import tempfile
import unittest
from pathlib import Path

from symbiont_install import files
from tests.helpers import CallRecorder, phase_host


class FilesTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.host = phase_host(self.root, CallRecorder())

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_install_compare_and_mode(self) -> None:
        path = "/etc/x/y.conf"
        self.assertFalse(files.same(self.host, path, "a\n"))
        self.assertTrue(files.install(self.host, path, "a\n", 0o600))
        self.assertTrue(files.same(self.host, path, "a\n", 0o600))
        self.assertFalse(files.install(self.host, path, "a\n", 0o600))
        self.assertEqual(stat.S_IMODE(os.stat(self.root / "etc/x/y.conf").st_mode), 0o600)
        self.assertTrue(files.install(self.host, path, "a\n", 0o644))  # mode alone differs

    def test_a_symlink_is_replaced_by_a_file(self) -> None:
        (self.root / "etc").mkdir(exist_ok=True)
        os.symlink("../run/elsewhere", self.root / "etc" / "resolv.conf")
        self.assertFalse(files.same(self.host, "/etc/resolv.conf", ""))
        files.install(self.host, "/etc/resolv.conf", "nameserver 127.0.0.1\n", 0o644)
        self.assertFalse((self.root / "etc" / "resolv.conf").is_symlink())

    def test_backup_keeps_identical_and_numbers_different(self) -> None:
        for text in ("one\n", "one\n", "two\n"):
            files.install(self.host, "/etc/netplan/50-cloud-init.yaml", text, 0o600)
            files.move_to_backup(self.host, "/etc/netplan/50-cloud-init.yaml", "/var/lib/b")
        backup = self.root / "var" / "lib" / "b"
        self.assertEqual(
            sorted(p.name for p in backup.iterdir()), ["50-cloud-init.yaml", "50-cloud-init.yaml.1"]
        )
        self.assertEqual(stat.S_IMODE(os.stat(backup).st_mode), 0o700)
        self.assertFalse((self.root / "etc" / "netplan" / "50-cloud-init.yaml").exists())

    def test_relative_paths_are_refused(self) -> None:
        with self.assertRaises(ValueError):
            self.host.path("etc/passwd")


if __name__ == "__main__":
    unittest.main()
