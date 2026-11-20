"""apt simulations, the removal guard and dpkg-query parsing (phases 01 to 03)."""

from __future__ import annotations

import unittest
from pathlib import Path

from symbiont_install import apt
from symbiont_install.phases.base import PhaseError

REPO = Path(__file__).resolve().parents[2]
# T02's committed simulations from the box (real apt output, redacted on fetch).
T02 = REPO / "docs" / "benchmarks" / "2026-11-k9"


class SimulationTest(unittest.TestCase):
    def test_t02_hwe_simulation(self) -> None:
        sim = apt.parse_simulation((T02 / "2026-11-18_pkg-sim-hwe.txt").read_text())
        self.assertEqual(len(sim.installs), 14)
        self.assertEqual(sim.removals, [])
        self.assertIn(("linux-generic-hwe-24.04", None, "7.0.0-43.43~24.04.1"), sim.installs)
        self.assertEqual(
            sim.summary, "0 upgraded, 14 newly installed, 0 to remove and 30 not upgraded."
        )
        self.assertFalse(sim.changes_nothing)

    def test_t02_vulkan_simulation(self) -> None:
        sim = apt.parse_simulation((T02 / "2026-11-18_pkg-sim-vulkan.txt").read_text())
        self.assertEqual(len(sim.new), 13)
        self.assertEqual(sim.upgrades, [])

    def test_upgrades_removals_and_held_packages(self) -> None:
        # Synthetic lines in apt's format.
        text = (
            "The following packages have been kept back:\n"
            "  software-properties-common update-notifier-common\n"
            "The following upgrades have been deferred due to phasing:\n"
            "  python3-update-manager\n"
            "Inst base-files [13ubuntu10.2] (13ubuntu10.3 Ubuntu:24.04/noble-updates [amd64])\n"
            "Remv ubuntu-server-minimal [1.539.2]\n"
            "Purg snapd [2.68.5+ubuntu24.04.1]\n"
            "Purg ubuntu-server-minimal [1.539.2]\n"
            "Conf base-files (13ubuntu10.3 Ubuntu:24.04/noble-updates [amd64])\n"
            "1 upgraded, 0 newly installed, 2 to remove and 3 not upgraded.\n"
        )
        sim = apt.parse_simulation(text)
        self.assertEqual(sim.upgrades, [("base-files", "13ubuntu10.2", "13ubuntu10.3")])
        self.assertEqual(
            sim.removals,
            [("ubuntu-server-minimal", "1.539.2"), ("snapd", "2.68.5+ubuntu24.04.1")],
        )
        self.assertEqual(
            sim.held,
            ["software-properties-common", "update-notifier-common", "python3-update-manager"],
        )

    def test_nothing_to_do(self) -> None:
        sim = apt.parse_simulation(
            "0 upgraded, 0 newly installed, 0 to remove and 0 not upgraded.\n"
        )
        self.assertTrue(sim.changes_nothing)


class GuardTest(unittest.TestCase):
    class _Phase:
        id = "99_test"

        class ctx:  # noqa: N801 - a stand-in namespace
            runner = None
            host = None

    def test_named_removals_pass_and_unnamed_ones_stop(self) -> None:
        guard = apt.Apt(self._Phase()).guard
        sim = apt.Simulation(removals=[("snapd", "2.68"), ("ubuntu-server-minimal", "1.539.2")])
        guard(sim, ("snapd", "ubuntu-server-minimal"), "purge-snapd")
        with self.assertRaises(PhaseError) as ctx:
            guard(sim, ("snapd",), "purge-snapd")
        self.assertEqual(ctx.exception.step, "purge-snapd")
        self.assertIn("ubuntu-server-minimal", str(ctx.exception))
        self.assertIn("nothing was changed", str(ctx.exception))


class DpkgQueryTest(unittest.TestCase):
    def test_states(self) -> None:
        got = apt.parse_dpkg_query("snapd\t2.68\tii \nwpasupplicant\t\tun \nfoo\t1\trc \n")
        self.assertTrue(apt.installed(got["snapd"]))
        self.assertTrue(apt.absent(got["wpasupplicant"]))
        self.assertTrue(apt.absent(None))
        self.assertFalse(apt.absent(got["foo"]))  # configuration files left
        self.assertFalse(apt.installed(got["foo"]))


if __name__ == "__main__":
    unittest.main()
