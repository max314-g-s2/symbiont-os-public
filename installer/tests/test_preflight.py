from __future__ import annotations

import copy
import io
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path

from symbiont_install import cli, defaults, hw
from symbiont_install.config import parse_config
from symbiont_install.phases.base import Context, PhaseError, run_phase
from symbiont_install.phases.p00_preflight import CHECKS, PreflightPhase, evaluate_checks
from symbiont_install.proc import Runner
from symbiont_install.progress import Emitter, LogTail
from symbiont_install.state import StateStore
from tests.helpers import build_k9_host, fixture, k9_outputs
from tests.test_config import MINIMAL


def config(**changes):
    data = copy.deepcopy(MINIMAL)
    data.update(changes)
    return parse_config(data)


def by_id(results):
    return {r.id: r for r in results}


class EvaluateChecksTest(unittest.TestCase):
    """Pure check logic against a detected K9 report and targeted mutations of it."""

    @classmethod
    def setUpClass(cls) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cls.k9 = hw.detect_all(build_k9_host(Path(tmp)))

    def report(self):
        return copy.deepcopy(self.k9)

    def test_k9_passes_every_check(self) -> None:
        results = evaluate_checks(self.report(), None)
        self.assertEqual([r.id for r in results], list(CHECKS))
        self.assertEqual({r.id: r.status for r in results}, dict.fromkeys(CHECKS, "pass"))
        checks = by_id(results)
        self.assertIn("enp170s0, enp171s0", checks["nics"].detail)
        self.assertIn("default route via enp171s0", checks["nics"].detail)
        self.assertIn("8086:7d55", checks["gpu"].detail)
        self.assertIn("extended", checks["disk"].detail)  # 85 GB on / + VG free

    def test_non_ubuntu_fails_os(self) -> None:
        report = self.report()
        report["os"].update(id="fedora", version_id="43", pretty_name="Fedora Linux 43")
        check = by_id(evaluate_checks(report, None))["os"]
        self.assertEqual(check.status, "fail")
        self.assertIn("24.04", check.detail)

    def test_other_ubuntu_release_fails_os(self) -> None:
        report = self.report()
        report["os"]["version_id"] = "22.04"
        self.assertEqual(by_id(evaluate_checks(report, None))["os"].status, "fail")

    def test_not_root_fails_and_cannot_be_waived(self) -> None:
        report = self.report()
        report["privileges"]["euid"] = 1000
        self.assertEqual(by_id(evaluate_checks(report, None))["root"].status, "fail")
        with self.assertRaises(PhaseError) as ctx:
            evaluate_checks(report, config(preflight_waivers=["root"]))
        self.assertIn("cannot be waived: root", str(ctx.exception))

    def test_unknown_waiver_is_an_error(self) -> None:
        with self.assertRaises(PhaseError):
            evaluate_checks(self.report(), config(preflight_waivers=["luks"]))

    def test_missing_luks_fails_and_can_be_waived(self) -> None:
        report = self.report()
        report["storage"]["root"] = hw.root_storage(hw.parse_lsblk(fixture("lsblk_plain.json")))
        self.assertEqual(by_id(evaluate_checks(report, None))["luks_root"].status, "fail")
        waived = by_id(evaluate_checks(report, config(preflight_waivers=["luks_root"])))
        self.assertEqual(waived["luks_root"].status, "waived")
        self.assertIn("waived in config.json", waived["luks_root"].detail)

    def test_tpm_is_advisory_unless_tpm_unlock_is_chosen(self) -> None:
        report = self.report()
        report["tpm"] = {"present": False, "version_major": None, "resource_manager": False}
        default = by_id(evaluate_checks(report, config()))["tpm"]
        self.assertEqual((default.status, default.required), ("warn", False))
        chosen = by_id(evaluate_checks(report, config(features={"luks_unlock": "tpm"})))["tpm"]
        self.assertEqual((chosen.status, chosen.required), ("fail", True))

    def test_cpu_without_kvm_device_fails(self) -> None:
        report = self.report()
        report["cpu"]["kvm_device"] = False
        check = by_id(evaluate_checks(report, None))["cpu_virt"]
        self.assertEqual(check.status, "fail")
        self.assertIn("/dev/kvm", check.detail)

    def test_iommu_off_is_only_a_warning(self) -> None:
        report = self.report()
        report["cpu"]["iommu"] = {"acpi_table": None, "active_units": 0}
        check = by_id(evaluate_checks(report, None))["iommu"]
        self.assertEqual((check.status, check.required), ("warn", False))

    def test_low_ram_fails(self) -> None:
        report = self.report()
        report["memory"]["total_bytes"] = 16 * 1024**3
        self.assertEqual(by_id(evaluate_checks(report, None))["ram"].status, "fail")

    def test_disk_counts_unallocated_volume_group_space(self) -> None:
        report = self.report()
        report["storage"]["root_free_bytes"] = 300 * 1000**3
        self.assertNotIn("extended", by_id(evaluate_checks(report, None))["disk"].detail)
        report["storage"]["root_free_bytes"] = 10 * 1000**3
        report["storage"]["volume_groups"] = []
        self.assertEqual(by_id(evaluate_checks(report, None))["disk"].status, "fail")

    def test_one_wired_port_fails(self) -> None:
        report = self.report()
        report["nics"] = [n for n in report["nics"] if n["name"] != "enp170s0"]
        check = by_id(evaluate_checks(report, None))["nics"]
        self.assertEqual(check.status, "fail")
        self.assertIn("found 1", check.detail)

    def test_administratively_down_port_is_a_warning_inside_a_passing_check(self) -> None:
        # D31, C7: a port the Ubuntu installer left unconfigured stays down; phase 02 fixes it.
        report = self.report()
        for nic in report["nics"]:
            if nic["name"] == "enp170s0":
                nic["admin_up"] = False
        check = by_id(evaluate_checks(report, None))["nics"]
        self.assertEqual(check.status, "pass")
        self.assertIn("warning: administratively down: enp170s0", check.detail)
        self.assertIn("phase 02 configures both wired ports", check.detail)

    def test_ports_that_are_up_give_no_warning(self) -> None:
        report = self.report()
        for nic in report["nics"]:
            nic["admin_up"] = True
        self.assertNotIn("warning", by_id(evaluate_checks(report, None))["nics"].detail)

    def test_configured_interface_must_exist(self) -> None:
        checks = by_id(evaluate_checks(self.report(), config(lan_iface="eth7")))
        self.assertEqual(checks["nics"].status, "fail")
        ok = by_id(
            evaluate_checks(self.report(), config(lan_iface="enp170s0", wan_iface="enp171s0"))
        )
        self.assertEqual(ok["nics"].status, "pass")

    def test_gpu_is_advisory_unless_a_backend_is_named(self) -> None:
        report = self.report()
        report["graphics"]["gpus"] = []
        self.assertEqual(by_id(evaluate_checks(report, None))["gpu"].status, "warn")
        self.assertEqual(
            by_id(evaluate_checks(report, config(backend="vulkan")))["gpu"].status, "fail"
        )
        self.assertEqual(
            by_id(evaluate_checks(self.report(), config(backend="cuda")))["gpu"].status, "fail"
        )
        self.assertEqual(
            by_id(evaluate_checks(self.report(), config(backend="vulkan")))["gpu"].status, "pass"
        )
        self.assertEqual(
            by_id(evaluate_checks(report, config(backend="cpu")))["gpu"].status, "warn"
        )

    def test_unreachable_endpoint_fails_internet(self) -> None:
        report = self.report()
        report["internet"][-1].update(reachable=False, error="timed out")
        check = by_id(evaluate_checks(report, None))["internet"]
        self.assertEqual(check.status, "fail")
        self.assertIn("timed out", check.detail)

    def test_missing_sections_fail_instead_of_crashing(self) -> None:
        report = {"schema_version": 1, "errors": []}
        results = by_id(evaluate_checks(report, None))
        for check_id in ("os", "root", "cpu_virt", "ram", "disk", "luks_root", "nics", "internet"):
            self.assertEqual(results[check_id].status, "fail", check_id)


class PreflightPhaseTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.state_dir = self.root / "state"
        self.out = io.StringIO()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_preflight(self, host, *, cfg=None, dry_run=False) -> bool:
        tail = LogTail()
        state = StateStore(self.state_dir)
        state.ensure_dir()
        ctx = Context(
            emitter=Emitter(stream=self.out, log_tail=tail),
            runner=Runner(log_tail=tail),
            host=host,
            log_tail=tail,
            state_dir=self.state_dir,
            state=state,
            config=cfg,
            dry_run=dry_run,
        )
        return run_phase(PreflightPhase(ctx), ctx)

    def events(self) -> list[dict]:
        return [json.loads(line) for line in self.out.getvalue().splitlines()]

    def test_k9_passes_and_writes_hardware_json(self) -> None:
        self.assertTrue(self.run_preflight(build_k9_host(self.root)))
        path = self.state_dir / defaults.HARDWARE_FILE
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        report = json.loads(path.read_text())
        self.assertTrue(report["preflight"]["passed"])
        self.assertTrue(report["_generated_by"].startswith("symbiont-install "))
        self.assertEqual(report["storage"]["root"]["disk"], "/dev/nvme0n1")
        data_events = [e for e in self.events() if "data" in e]
        self.assertEqual(len(data_events), 1)
        self.assertEqual(data_events[0]["data"]["preflight"], report["preflight"])
        steps = [e["step"] for e in self.events() if e["step"] in CHECKS]
        self.assertEqual(steps, list(CHECKS))
        self.assertEqual(self.events()[-1]["status"], "done")
        self.assertTrue(StateStore(self.state_dir).is_done("00_preflight"))

    def test_failed_checks_still_write_the_report(self) -> None:
        outputs = k9_outputs()
        outputs[hw.LSBLK_ARGV] = fixture("lsblk_plain.json")
        self.assertFalse(self.run_preflight(build_k9_host(self.root, outputs=outputs, tpm=False)))
        report = json.loads((self.state_dir / defaults.HARDWARE_FILE).read_text())
        self.assertEqual(report["preflight"]["failed"], ["luks_root"])
        entry = StateStore(self.state_dir).phase("00_preflight")
        self.assertEqual(entry["failed_step"], "checks")
        self.assertIn("luks_root", entry["message"])
        statuses = {e["step"]: e["status"] for e in self.events() if e["step"] in CHECKS}
        self.assertEqual(statuses["luks_root"], "failed")
        self.assertEqual(statuses["tpm"], "warning")

    def test_waiver_lets_the_phase_pass(self) -> None:
        outputs = k9_outputs()
        outputs[hw.LSBLK_ARGV] = fixture("lsblk_plain.json")
        cfg = config(preflight_waivers=["luks_root"])
        self.assertTrue(self.run_preflight(build_k9_host(self.root, outputs=outputs), cfg=cfg))

    def test_dry_run_writes_nothing_but_reports(self) -> None:
        self.assertTrue(self.run_preflight(build_k9_host(self.root), dry_run=True))
        self.assertFalse((self.state_dir / defaults.HARDWARE_FILE).exists())
        self.assertFalse((self.state_dir / defaults.STATE_FILE).exists())
        self.assertTrue(any("data" in e for e in self.events()))

    def test_detection_errors_are_reported_as_warnings(self) -> None:
        outputs = k9_outputs()
        del outputs[hw.LSPCI_ARGV]
        self.assertTrue(self.run_preflight(build_k9_host(self.root, outputs=outputs)))
        warnings = [e for e in self.events() if e["step"] == "detect" and e["status"] == "warning"]
        self.assertEqual(len(warnings), 1)
        self.assertIn("lspci", warnings[0]["msg"])


class PreflightCliTest(unittest.TestCase):
    def test_preflight_runs_without_config_from_the_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = io.StringIO()
            code = cli.main(
                ["--phase", "preflight", "--state-dir", str(root / "state")],
                host=build_k9_host(root),
                stdout=out,
                handle_signals=False,
            )
            self.assertEqual(code, cli.EXIT_OK)
            self.assertTrue((root / "state" / "hardware.json").exists())
            events = [json.loads(line) for line in out.getvalue().splitlines()]
            self.assertEqual((events[-1]["phase"], events[-1]["status"]), ("00_preflight", "done"))

    def test_secrets_from_config_never_reach_the_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg_path = root / "config.json"
            # A password that also appears in detection output must still be masked.
            cfg_path.write_text(json.dumps({**MINIMAL, "admin_password": "Intel Corporation"}))
            os.chmod(cfg_path, 0o600)
            out = io.StringIO()
            cli.main(
                ["--config", str(cfg_path), "--phase", "preflight", "--state-dir", str(root / "s")],
                host=build_k9_host(root),
                stdout=out,
                handle_signals=False,
            )
            self.assertNotIn("Intel Corporation", out.getvalue())
            self.assertIn("[redacted]", out.getvalue())


if __name__ == "__main__":
    unittest.main()
