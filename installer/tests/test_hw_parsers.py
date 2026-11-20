from __future__ import annotations

import json
import unittest

from symbiont_install import hw
from tests.helpers import fixture


class OsReleaseTest(unittest.TestCase):
    def test_ubuntu(self) -> None:
        info = hw.parse_os_release(fixture("os_release_ubuntu_24_04_5.txt"))
        self.assertEqual(info["ID"], "ubuntu")
        self.assertEqual(info["VERSION_ID"], "24.04")
        self.assertEqual(info["VERSION"], "24.04.5 LTS (Noble Numbat)")
        self.assertEqual(info["PRETTY_NAME"], "Ubuntu 24.04.5 LTS")

    def test_fedora_and_odd_lines(self) -> None:
        info = hw.parse_os_release(
            fixture("os_release_fedora.txt") + "\n# comment\nBROKEN\nQ='a b'\n"
        )
        self.assertEqual((info["ID"], info["VERSION_ID"]), ("fedora", "43"))
        self.assertEqual(info["VERSION_CODENAME"], "")
        self.assertEqual(info["Q"], "a b")


class CpuinfoTest(unittest.TestCase):
    def test_k9(self) -> None:
        cpu = hw.parse_cpuinfo(fixture("cpuinfo_k9.txt"))
        self.assertEqual(cpu["model"], "Intel(R) Core(TM) Ultra 5 125H")
        self.assertEqual(cpu["logical_cpus"], 18)  # the full capture of the K9
        self.assertEqual(cpu["virt_flag"], "vmx")
        # T04: 18 logical CPUs on 14 cores (6 with two threads, 8 with one); D50 uses the cores.
        self.assertEqual(cpu["physical_cores"], 14)
        self.assertEqual(cpu["physical_cores_counted"], "core ids")

    def test_without_core_ids_the_logical_count_stands_in_and_says_so(self) -> None:
        text = "processor\t: 0\nflags\t\t: fpu vmx\n\nprocessor\t: 1\nflags\t\t: fpu vmx\n"
        cpu = hw.parse_cpuinfo(text)
        self.assertEqual((cpu["logical_cpus"], cpu["physical_cores"]), (2, 2))
        self.assertEqual(cpu["physical_cores_counted"], "logical count")

    def test_two_sockets_count_their_cores_apart(self) -> None:
        blocks = [
            f"processor\t: {i}\nphysical id\t: {sock}\ncore id\t\t: {core}\n"
            for i, (sock, core) in enumerate([(0, 0), (0, 1), (1, 0), (1, 1), (1, 1)])
        ]
        cpu = hw.parse_cpuinfo("\n".join(blocks))
        self.assertEqual((cpu["logical_cpus"], cpu["physical_cores"]), (5, 4))

    def test_vmx_flags_line_is_not_the_flags_line(self) -> None:
        text = "processor\t: 0\nvmx flags\t: ept vpid\nflags\t\t: fpu sse2\n"
        self.assertIsNone(hw.parse_cpuinfo(text)["virt_flag"])

    def test_amd_svm(self) -> None:
        self.assertEqual(hw.parse_cpuinfo("processor : 0\nflags : fpu svm\n")["virt_flag"], "svm")


class FreeTest(unittest.TestCase):
    def test_k9(self) -> None:
        mem = hw.parse_free_bytes(fixture("free_b_k9.txt"))
        self.assertEqual(
            mem,
            {
                "total_bytes": 100777136128,
                "available_bytes": 99339268096,
                "swap_total_bytes": 8589930496,
            },
        )

    def test_garbage_raises(self) -> None:
        for text in ("", "Mem: 1 2 3\n", "  total used\nMem: x y\n"):
            with self.subTest(text=text), self.assertRaises(hw.ParseError):
                hw.parse_free_bytes(text)


class LsblkTest(unittest.TestCase):
    def test_k9_root_is_lvm_on_luks(self) -> None:
        devices = hw.parse_lsblk(fixture("lsblk_k9_luks.json"))
        root = hw.root_storage(devices)
        self.assertEqual(root["device"], "/dev/mapper/ubuntu--vg-ubuntu--lv")
        self.assertEqual(root["disk"], "/dev/nvme0n1")
        self.assertEqual(root["disk_model"], "Samsung SSD 990 PRO 1TB")
        self.assertTrue(root["luks"])
        self.assertTrue(root["lvm"])
        self.assertEqual(root["chain"], ["disk", "part", "crypt", "lvm"])

    def test_null_mountpoints_and_model_padding_are_normalized(self) -> None:
        # The synthetic file keeps Session 0's USB stick with its padded model name.
        devices = hw.parse_lsblk(fixture("lsblk_synthetic_usb_stick.json"))
        usb = next(d for d in devices if d["name"] == "sda")
        self.assertEqual(usb["mountpoints"], [])
        self.assertEqual(usb["model"], "USB Flash Disk")
        self.assertTrue(usb["rm"])

    def test_plain_root_is_not_luks(self) -> None:
        root = hw.root_storage(hw.parse_lsblk(fixture("lsblk_plain.json")))
        self.assertFalse(root["luks"])
        self.assertFalse(root["lvm"])
        self.assertEqual(root["device"], "/dev/nvme0n1p2")

    def test_old_util_linux_strings_and_single_mountpoint(self) -> None:
        text = json.dumps(
            {
                "blockdevices": [
                    {
                        "name": "vda",
                        "type": "disk",
                        "size": "42",
                        "rm": "0",
                        "ro": "1",
                        "mountpoint": "/",
                    }
                ]
            }
        )
        dev = hw.parse_lsblk(text)[0]
        self.assertEqual(
            (dev["path"], dev["size"], dev["rm"], dev["ro"]), ("/dev/vda", 42, False, True)
        )
        self.assertEqual(hw.root_storage([dev])["device"], "/dev/vda")

    def test_no_root_mount(self) -> None:
        self.assertIsNone(hw.root_storage([]))

    def test_bad_json_raises(self) -> None:
        for text in ("{", "{}", "[]"):
            with self.subTest(text=text), self.assertRaises(hw.ParseError):
                hw.parse_lsblk(text)


class VgsTest(unittest.TestCase):
    def test_k9(self) -> None:
        self.assertEqual(
            hw.parse_vgs(fixture("vgs_k9.json")),
            [{"name": "ubuntu-vg", "size_bytes": 996906369024, "free_bytes": 889532186624}],
        )

    def test_empty_and_suffixed(self) -> None:
        self.assertEqual(hw.parse_vgs(""), [])
        text = '{"report":[{"vg":[{"vg_name":"v","vg_size":"10B","vg_free":"4B"}]}]}'
        self.assertEqual(hw.parse_vgs(text)[0]["free_bytes"], 4)


class LspciTest(unittest.TestCase):
    def test_k9_gpu_and_nics(self) -> None:
        devices = hw.parse_lspci(fixture("lspci_nn_k9.txt"))
        self.assertEqual(len(devices), 27)
        gpus = hw.gpus_from_pci(devices)
        self.assertEqual(len(gpus), 1)
        gpu = gpus[0]
        self.assertEqual(gpu["slot"], "0000:00:02.0")
        self.assertEqual(
            (gpu["vendor"], gpu["vendor_id"], gpu["device_id"]), ("intel", "8086", "7d55")
        )
        self.assertEqual(gpu["description"], "Intel Corporation Meteor Lake-P [Intel Arc Graphics]")
        self.assertEqual(gpu["rev"], "08")
        nics = [d for d in devices if d["class_code"] == "0200"]
        self.assertEqual([n["slot"] for n in nics], ["0000:aa:00.0", "0000:ab:00.0"])
        nvme = next(d for d in devices if d["class_code"] == "0108")
        self.assertIsNone(nvme["rev"])

    def test_nvidia_box_with_amd_igpu(self) -> None:
        gpus = hw.gpus_from_pci(hw.parse_lspci(fixture("lspci_nn_nvidia_synthetic.txt")))
        self.assertEqual([g["vendor"] for g in gpus], ["nvidia", "amd"])
        self.assertEqual(
            gpus[1]["description"],
            "Advanced Micro Devices, Inc. [AMD/ATI] Granite Ridge [Radeon Graphics]",
        )

    def test_amd_discrete(self) -> None:
        gpus = hw.gpus_from_pci(hw.parse_lspci(fixture("lspci_nn_amd_synthetic.txt")))
        self.assertEqual([(g["vendor"], g["device_id"]) for g in gpus], [("amd", "744c")])

    def test_domain_prefix_3d_and_display_classes(self) -> None:
        text = (
            "10000:e0:06.0 PCI bridge [0604]: Intel Corporation Device [8086:a74d]\n"
            "0001:01:00.0 3D controller [0302]: NVIDIA Corporation Device [10de:2330] (rev a1)\n"
            "02:00.0 Display controller [0380]: Example Vendor Device [1234:5678]\n"
            "not an lspci line\n"
        )
        devices = hw.parse_lspci(text)
        self.assertEqual(
            [d["slot"] for d in devices], ["10000:e0:06.0", "0001:01:00.0", "0000:02:00.0"]
        )
        self.assertEqual([g["vendor"] for g in hw.gpus_from_pci(devices)], ["nvidia", "other"])


class VulkaninfoTest(unittest.TestCase):
    def test_k9_intel_and_llvmpipe(self) -> None:
        info = hw.parse_vulkaninfo_summary(fixture("vulkaninfo_summary_k9.txt"))
        self.assertEqual(info["instance_version"], "1.3.275")
        self.assertEqual(len(info["devices"]), 2)
        gpu0, gpu1 = info["devices"]
        self.assertEqual(gpu0["index"], "0")
        self.assertEqual(gpu0["vendorID"], "0x8086")
        self.assertEqual(gpu0["deviceID"], "0x7d55")
        self.assertEqual(gpu0["deviceType"], "PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU")
        self.assertEqual(gpu0["deviceName"], "Intel(R) Arc(tm) Graphics (MTL)")
        self.assertEqual(gpu1["driverID"], "DRIVER_ID_MESA_LLVMPIPE")

    def test_llvmpipe_only(self) -> None:
        info = hw.parse_vulkaninfo_summary(fixture("vulkaninfo_summary_llvmpipe.txt"))
        self.assertEqual([d["deviceType"] for d in info["devices"]], ["PHYSICAL_DEVICE_TYPE_CPU"])

    def test_spaces_instead_of_tabs(self) -> None:
        text = fixture("vulkaninfo_summary_k9.txt").replace("\t", "    ")
        self.assertEqual(len(hw.parse_vulkaninfo_summary(text)["devices"]), 2)

    def test_error_output_raises(self) -> None:
        with self.assertRaises(hw.ParseError):
            hw.parse_vulkaninfo_summary(
                "ERROR: [Loader Message] Code 0 : vkCreateInstance failed\n"
            )


class RouteTest(unittest.TestCase):
    def test_k9_default_route(self) -> None:
        self.assertEqual(hw.parse_proc_net_route(fixture("proc_net_route_k9.txt")), "enp171s0")

    def test_lowest_metric_wins_and_down_routes_are_ignored(self) -> None:
        header = fixture("proc_net_route_k9.txt").splitlines()[0]
        rows = [
            "wlan9\t00000000\t010200C0\t0003\t0\t0\t600\t00000000\t0\t0\t0",
            "eth9\t00000000\t010200C0\t0003\t0\t0\t100\t00000000\t0\t0\t0",
            "eth8\t00000000\t010200C0\t0002\t0\t0\t1\t00000000\t0\t0\t0",
        ]
        self.assertEqual(hw.parse_proc_net_route("\n".join([header, *rows])), "eth9")

    def test_all_default_routes_with_metrics(self) -> None:
        header = fixture("proc_net_route_k9.txt").splitlines()[0]
        rows = [
            "lan0\t00000000\t00000000\t0001\t0\t0\t0\t00000000\t0\t0\t0",
            "wan0\t00000000\t010200C0\t0003\t0\t0\t100\t00000000\t0\t0\t0",
            "down0\t00000000\t010200C0\t0002\t0\t0\t5\t00000000\t0\t0\t0",
            "wan0\t000200C0\t00000000\t0001\t0\t0\t100\t00FFFFFF\t0\t0\t0",
        ]
        self.assertEqual(
            hw.parse_default_routes("\n".join([header, *rows])), [(0, "lan0"), (100, "wan0")]
        )
        self.assertEqual(hw.parse_default_routes(header), [])

    def test_no_default_route(self) -> None:
        self.assertIsNone(hw.parse_proc_net_route(fixture("proc_net_route_k9.txt").splitlines()[0]))


class AptSourcesTest(unittest.TestCase):
    def test_deb822_and_legacy(self) -> None:
        legacy = (
            "# deb http://ignored.example/ubuntu noble main\n"
            "deb [arch=amd64] http://mirror.example/ubuntu noble main\n"
            "deb cdrom:[Ubuntu]/ noble main\n"
        )
        self.assertEqual(
            hw.parse_apt_sources(fixture("ubuntu_sources.txt"), legacy),
            [
                "http://us.archive.ubuntu.com/ubuntu/",
                "http://security.ubuntu.com/ubuntu/",
                "http://mirror.example/ubuntu",
            ],
        )


class ProbeTest(unittest.TestCase):
    def test_non_http_scheme_is_not_probed(self) -> None:
        result = hw.probe_url("file:///etc/passwd", 1.0)
        self.assertFalse(result.reachable)
        self.assertIn("only http", result.error)


if __name__ == "__main__":
    unittest.main()
