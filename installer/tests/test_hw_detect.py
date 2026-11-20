from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from symbiont_install import hw
from symbiont_install.proc import CommandResult
from tests.helpers import build_k9_host, fixture, k9_outputs


class K9DetectTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_full_report(self) -> None:
        report = hw.detect_all(build_k9_host(self.root))
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["os"]["id"], "ubuntu")
        self.assertTrue(report["os"]["uefi"])
        self.assertEqual(report["privileges"], {"euid": 0, "sudo_user": "installer"})
        self.assertEqual(report["cpu"]["virt_flag"], "vmx")
        self.assertTrue(report["cpu"]["kvm_device"])
        self.assertEqual(report["cpu"]["iommu"], {"acpi_table": "DMAR", "active_units": 2})
        self.assertEqual(report["memory"]["total_bytes"], 100777136128)
        self.assertTrue(report["storage"]["root"]["luks"])
        self.assertEqual(report["storage"]["volume_groups"][0]["name"], "ubuntu-vg")
        self.assertEqual(report["storage"]["root_free_bytes"], 85 * 1000**3)
        self.assertEqual([d["path"] for d in report["storage"]["disks"]], ["/dev/nvme0n1"])
        self.assertEqual(report["default_route_iface"], "enp171s0")
        self.assertEqual(
            report["tpm"], {"present": True, "version_major": 2, "resource_manager": True}
        )
        self.assertTrue(all(p["reachable"] for p in report["internet"]))

    def test_nics_physical_virtual_and_wireless(self) -> None:
        # The synthetic files: the real box has no bridge and no Wi-Fi adapter plugged in.
        nics = {n["name"]: n for n in hw.detect_nics(build_k9_host(self.root, nics="synthetic"))}
        self.assertEqual(
            sorted(nics), ["docker0", "enp170s0", "enp171s0", "lo", "virbr0", "wlx00005e005303"]
        )
        lan = nics["enp170s0"]
        self.assertEqual(
            (lan["physical"], lan["bus"], lan["driver"], lan["pci_slot"]),
            (True, "pci", "igc", "0000:aa:00.0"),
        )
        self.assertEqual(lan["mac"], "00:00:5e:00:53:01")
        self.assertIsNone(lan["carrier"])  # unreadable while the port is down
        self.assertIsNone(lan["speed_mbps"])
        wan = nics["enp171s0"]
        self.assertEqual((wan["carrier"], wan["speed_mbps"], wan["operstate"]), (True, 2500, "up"))
        wifi = nics["wlx00005e005303"]
        self.assertEqual((wifi["bus"], wifi["driver"], wifi["wireless"]), ("usb", "mt7921u", True))
        for name in ("lo", "docker0", "virbr0"):
            self.assertFalse(nics[name]["physical"], name)
        wired = [n["name"] for n in hw.wired_nics(nics.values())]
        self.assertEqual(wired, ["enp170s0", "enp171s0"])

    def test_real_ports_carry_r8169_and_are_up(self) -> None:
        nics = {n["name"]: n for n in hw.detect_nics(build_k9_host(self.root))}
        self.assertEqual(sorted(nics), ["enp170s0", "enp171s0", "lo"])
        for name in ("enp170s0", "enp171s0"):
            nic = nics[name]
            self.assertEqual((nic["driver"], nic["bus"], nic["admin_up"]), ("r8169", "pci", True))

    def test_administrative_state_from_flags(self) -> None:
        host = build_k9_host(
            self.root, nic_attrs={"enp170s0": {"flags": "0x1002"}, "enp171s0": {"flags": "0x1003"}}
        )
        nics = {n["name"]: n for n in hw.detect_nics(host)}
        self.assertIs(nics["enp170s0"]["admin_up"], False)
        self.assertIs(nics["enp171s0"]["admin_up"], True)
        self.assertIs(nics["lo"]["admin_up"], True)  # lo is up (flags 0x9 in the capture)

    def test_graphics(self) -> None:
        graphics = hw.detect_gpus(build_k9_host(self.root))
        self.assertEqual(
            [(g["vendor"], g["driver"]) for g in graphics["gpus"]], [("intel", "i915")]
        )
        self.assertEqual(graphics["render_nodes"], [str(self.root / "dev/dri/renderD128")])
        self.assertIsNone(graphics["vulkan"])  # not installed on a fresh server
        self.assertEqual(
            graphics["nvidia"], {"module_loaded": False, "version": None, "nouveau_loaded": False}
        )

    def test_vulkan_is_read_when_installed(self) -> None:
        outputs = k9_outputs()
        outputs[hw.VULKANINFO_ARGV] = fixture("vulkaninfo_summary_k9.txt")
        graphics = hw.detect_gpus(build_k9_host(self.root, outputs=outputs))
        self.assertEqual(graphics["vulkan"]["devices"][0]["deviceID"], "0x7d55")

    def test_internet_probes_apt_mirrors_then_defaults(self) -> None:
        seen = []

        def probe(url: str, timeout: float) -> hw.ProbeResult:
            seen.append(url)
            return hw.ProbeResult(url, url != "https://huggingface.co", error="timed out")

        results = hw.detect_internet(build_k9_host(self.root, probe=probe))
        self.assertEqual(
            seen,
            [
                "http://us.archive.ubuntu.com/ubuntu/",
                "http://security.ubuntu.com/ubuntu/",
                "https://github.com",
                "https://huggingface.co",
            ],
        )
        self.assertEqual([r["reachable"] for r in results], [True, True, True, False])

    def test_missing_tools_become_errors_not_exceptions(self) -> None:
        host = build_k9_host(self.root, outputs={})
        report = hw.detect_all(host)
        self.assertIsNone(report["memory"])
        self.assertIsNone(report["storage"])
        self.assertIsNone(report["graphics"])
        self.assertEqual(
            sorted(e.split(":")[0] for e in report["errors"]), ["graphics", "memory", "storage"]
        )
        self.assertIsNotNone(report["nics"])

    def test_failing_command_is_an_error(self) -> None:
        failed = CommandResult(hw.FREE_ARGV, 1, "", "free: boom")
        report = hw.detect_all(
            build_k9_host(self.root, outputs=k9_outputs() | {hw.FREE_ARGV: failed})
        )
        self.assertIsNone(report["memory"])
        self.assertIn("free: boom", report["errors"][0])

    def test_vgs_failure_leaves_an_empty_list(self) -> None:
        outputs = k9_outputs()
        del outputs[hw.VGS_ARGV]
        storage = hw.detect_storage(build_k9_host(self.root, outputs=outputs))
        self.assertEqual(storage["volume_groups"], [])
        self.assertTrue(storage["root"]["luks"])


if __name__ == "__main__":
    unittest.main()
