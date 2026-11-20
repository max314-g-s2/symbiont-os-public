# ruff: noqa: E501, S104
# Test data reproduces lines as the box prints them, whole, and the DHCP sender binds 0.0.0.0:68.
"""scripts/dev_install.py, the T03 dev driver.

No test touches the network, ssh or a subprocess: the driver's runner is injected (``FakeSSH``),
its clock, sleep and monotonic are fakes (D62), and the box side runs against a temporary
directory. Test data uses the example names of docs/install.md section 12 (the login
``installer``, the host name ``symbiont``) and ``/home/someone`` for the qube's home.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import importlib.util
import io
import json
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from symbiont_install import defaults

REPO = Path(__file__).resolve().parents[2]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


dev = _load("dev_install", REPO / "scripts" / "dev_install.py")
Result = dev.Result
LOGIN, HOST = "installer", "symbiont"
BASE = defaults.LAN_SUBNET.rsplit(".", 1)[0]
CLOCK = dt.datetime(2026, 11, 20, 9, 30, tzinfo=dt.UTC)


class Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def monotonic(self) -> float:
        return self.t

    def sleep(self, s: float) -> None:
        self.t += s


class FakeSSH:
    """Answers each command the driver may send; records argv and stdin."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.stdins: list = []
        self.answers: dict[str, Result] = {}
        self.unit_states: list[str] = []
        self.progress = ""
        self.lan_up = True
        self.router_up = True
        self.unlock_stderr = b""

    def run(self, argv, timeout, stdin=None):
        self.calls.append(list(argv))
        self.stdins.append(stdin)
        if argv[0] == "git":
            if argv[3] == "status":
                return Result(0, b"")
            if argv[3] == "rev-parse":
                return Result(0, b"0123abc\n")
            if argv[3] == "archive":
                return Result(0, make_tar({"bootstrap.sh": b"#!/bin/sh\n"}))
        if argv[:2] == ["ssh", "-v"]:
            return Result(255, b"", self.unlock_stderr)
        alias, command = argv[-2], argv[-1]
        if alias == "symbiont-box-lan" and not self.lan_up:
            return Result(255, b"", b"ssh: connect to host: Connection timed out")
        if alias == "symbiont-box" and not self.router_up:
            return Result(255, b"", b"ssh: connect to host: Connection timed out")
        for key, result in self.answers.items():
            if command == key or command.startswith(key):
                return result
        if command == dev.COUNT_COMMAND:
            return Result(0, b"0\n")
        if command.startswith("sudo -n systemd-run"):
            return Result(0)
        if command.startswith("systemctl show -p ActiveState"):
            state = (
                self.unit_states.pop(0)
                if self.unit_states
                else "ActiveState=active\nSubState=exited\nExecMainStatus=0\n"
            )
            return Result(0, state.encode())
        if command.startswith(dev.BOX + " show progress"):
            return Result(0, self.progress.encode())
        if command.startswith(dev.BOX):
            return Result(0, b"")
        return Result(0, b"output of " + command.encode()[:40] + b"\n")


def make_tar(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class DriverCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.ssh = FakeSSH()
        self.clock = Clock()
        self.said: list[str] = []
        self.ssh.answers["id"] = Result(
            0, f"uid=1000({LOGIN}) gid=1000({LOGIN}) groups=27(sudo)\n".encode()
        )
        self.ssh.answers["hostname"] = Result(0, f"{HOST}\n".encode())

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def driver(self, **kwargs) -> object:
        return dev.Driver(
            task="T03",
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
            **kwargs,
        )

    def sent(self) -> list[str]:
        return [c[-1] for c in self.ssh.calls if c[0] == "ssh" and c[1] != "-v"]


class ListTest(unittest.TestCase):
    def test_marks_hows_and_unique_labels(self) -> None:
        labels = [s.label for s in dev.STEPS]
        self.assertEqual(len(labels), len(set(labels)))
        for st in dev.STEPS:
            self.assertIn(st.mark, dev.MARKS, st.label)
            self.assertIn(st.how, dev.HOWS, st.label)
            self.assertTrue(st.expect, st.label)
        writing = {s.label for s in dev.STEPS if s.mark != "read-only"}
        self.assertEqual(
            writing,
            {
                "upload/tree",
                "config/write",
                "local/compare-v1",
                "local/fixtures",
                "run/00",
                "run/01",
                "run/02",
                "run/03",
                "run/all",
                "box/reboot",
                "run/all-after-boot",
                "config/merge-wifi",
                "run/02-wifi",
                "run/all-wifi",
                "config/drop-wifi",
                "run/02-cable",
                "run/all-cable",
                "local/record",
            },
        )
        self.assertEqual(STEP_INDEX("run/02") < STEP_INDEX("run/03"), True)

    def test_list_prints_header_and_table(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(dev.main(["--list"]), 0)
        lines = out.getvalue().splitlines()
        self.assertEqual(lines, dev.list_lines())
        self.assertTrue(lines[0].startswith("dev_install.py: the T03 step list."))
        self.assertTrue(any(line.startswith("== split point") for line in lines))
        split = lines.index(next(line for line in lines if line.startswith("== split point")))
        self.assertLess(
            lines.index(next(line for line in lines if line.startswith("probe/dnsmasq-offer"))),
            split,
        )
        self.assertGreater(
            lines.index(next(line for line in lines if line.startswith("run/03 "))), split
        )

    def test_no_machine_in_the_list(self) -> None:
        text = "\n".join(dev.list_lines())
        for word in ("enp1", "wlx0", "/home/", BASE + "."):
            self.assertNotIn(word, text)

    def test_aliases_are_required(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            dev.main(["--host", "a"])


def STEP_INDEX(label: str) -> int:  # noqa: N802
    return dev.STEP_BY_LABEL[label].index


class ProbeRunTest(DriverCase):
    def test_part_1_sends_exactly_the_list_and_redacts(self) -> None:
        self.ssh.answers["ip -br addr"] = Result(
            0,
            f"enp171s0 UP 192.168.7.23/24 fe80::200:5eff:fe00:5302/64\nenp170s0 UP {BASE}.1/24\n".encode(),
        )
        code = self.driver().run(through="probe/nft")
        self.assertEqual(code, 0, self.said)
        expected = [s.command for s in dev.STEPS[: STEP_INDEX("probe/nft") + 1]]
        self.assertEqual(self.sent(), expected)
        out = self.tmp / "runs" / "2026-11-20_T03"
        self.assertFalse((out / "probe-hostname.txt").exists())  # never written
        addr = (out / "probe-addr.txt").read_text()
        self.assertIn("<ipv4>/24", addr)
        self.assertIn(f"{BASE}.1/24", addr)  # the product's LAN default stays
        self.assertNotIn("fe80::", addr)
        self.assertIn("uid=1000(<login>)", (out / "probe-id.txt").read_text())
        record = [json.loads(line) for line in (out / "commands.jsonl").read_text().splitlines()]
        self.assertEqual(
            [r["label"] for r in record],
            [s.label for s in dev.STEPS[: STEP_INDEX("probe/nft") + 1]],
        )
        self.assertTrue(all(r["status"] == "done" for r in record))
        # originals stay outside the clone
        self.assertIn(
            "192.168.7.23", (self.tmp / "fetched" / "probe-addr" / "1" / "stdout").read_text()
        )

    def test_an_unnamed_removal_in_the_purge_simulation_stops(self) -> None:
        self.ssh.answers["apt-get -s purge snapd"] = Result(
            0,
            b"Purg snapd [2.68]\nPurg ubuntu-server-minimal [1.539.2]\nRemv cryptsetup [2:2.7.0]\n",
        )
        code = self.driver().run(through="probe/nft")
        self.assertEqual(code, 3)
        self.assertIn("cryptsetup", self.said[-1])
        self.assertNotIn("ubuntu-server-minimal", self.said[-1].split("remove")[-1])
        self.assertEqual(self.sent()[-1], "apt-get -s purge snapd")

    def test_the_two_named_removals_pass(self) -> None:
        self.ssh.answers["apt-get -s purge snapd"] = Result(
            0, b"Purg snapd [2.68]\nPurg ubuntu-server-minimal [1.5]\n"
        )
        self.assertEqual(self.driver().run(through="probe/sim-purge-snapd"), 0)

    def test_no_answer_at_the_start_is_exit_1(self) -> None:
        self.ssh.router_up = False
        self.assertEqual(self.driver().run(), 1)

    def test_an_unexpected_exit_code_stops(self) -> None:
        self.ssh.answers["uname -r"] = Result(2, b"", b"boom")
        self.assertEqual(self.driver().run(), 3)
        self.assertIn("probe/uname exited 2", self.said[-1])

    def test_only_runs_one_step_again(self) -> None:
        self.driver().run(through="probe/uname")
        before = len(self.sent())
        self.assertEqual(self.driver().run(only="probe/id"), 0)
        self.assertEqual(self.sent()[before:], ["id"])

    def test_resume_continues_after_the_last_done_step(self) -> None:
        self.driver().run(through="probe/uname")
        before = len(self.sent())
        self.driver().run(resume=True, through="probe/packages")
        self.assertEqual(
            self.sent()[before:],
            ["cat /etc/os-release", dev.STEP_BY_LABEL["probe/packages"].command],
        )


class PhaseRunTest(DriverCase):
    def progress(self, *events) -> None:
        self.ssh.progress = "".join(json.dumps(e) + "\n" for e in events)

    def run_step(self, label: str, driver=None):
        driver = driver or self.driver()
        st = dev.STEP_BY_LABEL[label]
        driver.state["attempts"][label] = 0
        driver.step(st)
        return driver

    def test_start_polls_and_fetches_only_the_header_forms(self) -> None:
        self.progress(
            {
                "phase": "01_base",
                "step": None,
                "status": "done",
                "msg": "",
                "data": {
                    "packages": {
                        "upgraded": [["software-properties-common", "0.99.49.3", "0.99.49.4"]]
                    }
                },
            }
        )
        self.ssh.unit_states = [
            "ActiveState=active\nSubState=running\n",
            "ActiveState=active\nSubState=exited\nExecMainStatus=0\n",
        ]
        self.run_step("run/01")
        unit = "symbiont-install-01-1"
        allowed = {
            dev.COUNT_COMMAND,
            dev.start_command("01", unit),
            dev.poll_command(unit),
            *dev.fetch_commands(unit, 0).values(),
        }
        self.assertEqual(set(self.sent()), allowed)
        self.assertEqual(self.clock.t, dev.POLL_S)  # one wait between the two polls
        progress = (self.tmp / "runs" / "2026-11-20_T03" / "run-01.progress.txt").read_text()
        self.assertIn("0.99.49.4", progress)  # R7 a: versions in the data stay

    def test_a_failed_phase_stops(self) -> None:
        self.progress(
            {
                "phase": "01_base",
                "step": "purge-snapd",
                "status": "failed",
                "msg": "the simulation would remove cryptsetup",
            }
        )
        self.ssh.unit_states = ["ActiveState=failed\nSubState=failed\nExecMainStatus=1\n"]
        with self.assertRaises(dev.Stop) as ctx:
            self.run_step("run/01")
        self.assertIn("cryptsetup", str(ctx.exception))

    def test_run_all_expects_phase_04_not_implemented(self) -> None:
        done = [
            {"phase": p, "step": None, "status": "done", "msg": ""}
            for p in ("00_preflight", "01_base", "02_network", "03_encryption")
        ]
        engine = {
            "phase": "04_engine",
            "step": None,
            "status": "failed",
            "msg": "not implemented yet (phase 04_engine is implemented in S4)",
        }
        self.assertIsNone(dev.phase_verdict(dev.STEP_BY_LABEL["run/all"], 1, [*done, engine]))
        self.assertIsNotNone(
            dev.phase_verdict(dev.STEP_BY_LABEL["run/all"], 1, [*done[:3], engine])
        )
        self.assertIsNotNone(dev.phase_verdict(dev.STEP_BY_LABEL["run/all"], 0, [*done, engine]))

    def test_phase_02_moves_to_the_lan_alias(self) -> None:
        self.progress({"phase": "02_network", "step": None, "status": "done", "msg": ""})
        self.ssh.answers[dev.BOX + " show network"] = Result(
            0, json.dumps({"lan": "enp170s0", "wan": "enp171s0"}).encode()
        )
        driver = self.run_step("run/02")
        self.assertEqual(driver.state["path"], "lan")
        self.assertEqual((driver.values["LAN"], driver.values["WAN"]), ("enp170s0", "enp171s0"))
        polls = [c for c in self.ssh.calls if c[-1].startswith("systemctl show")]
        self.assertEqual(polls[0][-2], "symbiont-box-lan")

    def test_the_box_counts_as_lost_after_600_s_on_neither_path(self) -> None:
        driver = self.driver()
        st = dev.STEP_BY_LABEL["run/02"]
        driver.state["attempts"]["run/02"] = 0
        calls = {"n": 0}
        real_run = self.ssh.run

        def run(argv, timeout, stdin=None):
            if argv[-1].startswith("systemctl show"):
                calls["n"] += 1
                return Result(255, b"", b"timed out")
            return real_run(argv, timeout, stdin)

        self.ssh.run = run
        with self.assertRaises(dev.Stop) as ctx:
            driver.step(st)
        self.assertIn("neither path", str(ctx.exception))
        self.assertEqual(self.clock.t, dev.LOST_AFTER_S)


class UnlockTest(DriverCase):
    def test_the_presented_key_is_the_one_phase_03_reported(self) -> None:
        driver = self.driver()
        driver.state["fingerprints"] = {"ssh-ed25519": "SHA256:abc"}
        self.ssh.unlock_stderr = (
            b"debug1: Reading configuration data /home/someone/.ssh/config\n"
            b"debug1: Connecting to 192.168.7.23 port 22.\n"
            b"debug1: Server host key: ssh-ed25519 SHA256:abc\n"
            b"Permission denied (publickey).\n"
        )
        st = dev.STEP_BY_LABEL["wait/unlock"]
        driver.state["attempts"]["wait/unlock"] = 0
        driver.step(st)
        written = (self.tmp / "runs" / "2026-11-20_T03" / "wait-unlock.txt").read_text()
        self.assertEqual(
            written, "Server host key: ssh-ed25519 SHA256:abc\n"
        )  # R6 c: this line only
        argv = self.ssh.calls[-1]
        self.assertIn("PreferredAuthentications=none", argv)  # nothing runs in the initramfs

    def test_a_different_key_stops_at_the_limit(self) -> None:
        driver = self.driver()
        driver.state["fingerprints"] = {"ssh-ed25519": "SHA256:abc"}
        self.ssh.unlock_stderr = b"debug1: Server host key: ssh-ed25519 SHA256:xyz\n"
        driver.state["attempts"]["wait/unlock"] = 0
        with self.assertRaises(dev.Stop) as ctx:
            driver.step(dev.STEP_BY_LABEL["wait/unlock"])
        self.assertIn("C6", str(ctx.exception))
        self.assertIn("SHA256:xyz", str(ctx.exception))
        self.assertEqual(self.clock.t, dev.UNLOCK_WAIT_S)

    def test_the_systems_own_key_before_the_shutdown_is_passed_over(self) -> None:
        driver = self.driver()
        driver.state["fingerprints"] = {"ssh-ed25519": "SHA256:abc"}
        answers = [
            b"debug1: Server host key: ssh-ed25519 SHA256:system\n",
            b"",
            b"debug1: Server host key: ssh-ed25519 SHA256:abc\n",
        ]
        real_run = self.ssh.run

        def run(argv, timeout, stdin=None):
            if argv[:2] == ["ssh", "-v"]:
                return Result(255, b"", answers.pop(0))
            return real_run(argv, timeout, stdin)

        self.ssh.run = run
        driver.state["attempts"]["wait/unlock"] = 0
        driver.step(dev.STEP_BY_LABEL["wait/unlock"])
        self.assertEqual(self.clock.t, 2 * dev.UNLOCK_POLL_S)

    def test_no_answer_within_600_s_stops(self) -> None:
        driver = self.driver()
        driver.state["attempts"]["wait/unlock"] = 0
        with self.assertRaises(dev.Stop):
            driver.step(dev.STEP_BY_LABEL["wait/unlock"])
        self.assertEqual(self.clock.t, dev.UNLOCK_WAIT_S)


class StdinTest(DriverCase):
    def test_the_wifi_file_goes_on_stdin_unread(self) -> None:
        wifi = self.tmp / "wifi.json"
        wifi.write_text('{"ssid": "x", "psk": "yyyyyyyy"}\n')
        driver = self.driver(wifi_file=wifi)
        seen = {}
        real_run = self.ssh.run

        def run(argv, timeout, stdin=None):
            if argv[-1].endswith("merge-wifi"):
                seen["type"] = type(stdin)
                seen["pos"] = stdin.tell()
                seen["name"] = stdin.name
            return real_run(argv, timeout, stdin)

        self.ssh.run = run
        driver.state["attempts"]["config/merge-wifi"] = 0
        driver.step(dev.STEP_BY_LABEL["config/merge-wifi"])
        self.assertEqual(seen["pos"], 0)  # the driver never read it
        self.assertEqual(seen["name"], str(wifi))
        record = (self.tmp / "runs" / "2026-11-20_T03" / "commands.jsonl").read_text()
        self.assertNotIn(str(wifi), record)
        self.assertNotIn("yyyyyyyy", record)
        self.assertIn("(stdin: wifi file)", record)

    def test_the_unlock_key_loses_its_comment(self) -> None:
        from tests.helpers import ssh_key_body

        key = self.tmp / "k.pub"
        body = ssh_key_body("ssh-ed25519")
        key.write_text(f"ssh-ed25519 {body} max@qube\n")
        driver = self.driver(unlock_key=key)
        driver.state["attempts"]["config/write"] = 0
        driver.step(dev.STEP_BY_LABEL["config/write"])
        stdin = self.ssh.stdins[-1]
        self.assertEqual(stdin, f"ssh-ed25519 {body}\n".encode())
        record = (self.tmp / "runs" / "2026-11-20_T03" / "commands.jsonl").read_text()
        self.assertNotIn(body, record)
        self.assertNotIn(str(key), record)

    def test_upload_needs_a_clean_tree(self) -> None:
        real_run = self.ssh.run
        self.ssh.run = lambda argv, timeout, stdin=None: (
            Result(0, b" M file\n") if argv[3:4] == ["status"] else real_run(argv, timeout, stdin)
        )
        driver = self.driver()
        driver.state["attempts"]["upload/tree"] = 0
        with self.assertRaises(dev.Stop):
            driver.step(dev.STEP_BY_LABEL["upload/tree"])


class RedactionTest(unittest.TestCase):
    def redact(self, text: str) -> str:
        return dev.redact_text(text, login=LOGIN, host=HOST, home="/home/someone")

    def test_package_versions_stay_in_their_positions(self) -> None:
        # R7 a: two noble versions that parse as IPv4 addresses.
        for line in (
            "software-properties-common 0.99.49.4 ii ",
            "update-notifier-common 3.192.68.2 ii ",
            "Inst software-properties-common [0.99.49.3] (0.99.49.4 Ubuntu:24.04/noble-updates [all])",
            "Inst update-notifier-common [3.192.68.1] (3.192.68.2 Ubuntu:24.04/noble-updates [all])",
            "Setting up update-notifier-common (3.192.68.2) ...",
            "Preparing to unpack .../software-properties-common_0.99.49.4_all.deb ...",
        ):
            with self.subTest(line=line):
                self.assertEqual(self.redact(line), line)
        self.assertEqual(
            self.redact("default via 3.192.68.2 dev enp171s0"), "default via <ipv4> dev enp171s0"
        )

    def test_addresses(self) -> None:
        text = (
            f"inet 192.168.7.23/24 brd 192.168.7.255; {BASE}.1/24; 127.0.0.1; 0.0.0.0; 255.255.255.0; 192.0.2.5\n"
            "inet6 fe80::200:5eff:fe00:5302/64 ::1 ff02::1 2001:db8::7\n"
        )
        out = self.redact(text)
        self.assertNotIn("192.168.7.", out)
        for kept in (
            f"{BASE}.1/24",
            "127.0.0.1",
            "0.0.0.0",
            "255.255.255.0",
            "192.0.2.5",
            "::1",
            "ff02::1",
        ):
            self.assertIn(kept, out)
        self.assertNotIn("fe80::", out)
        self.assertNotIn("2001:db8::7", out)

    def test_names_macs_uuids_and_home(self) -> None:
        text = (
            f"uid=1000({LOGIN}) {HOST} kernel: symbiontic installers wlx00005e005303 00:00:5e:00:53:03 "
            "Filesystem UUID: 3f2c1a7e-0b4d-4c8e-9a1f-2b3c4d5e6f70 /home/someone/x UUID=abcd-1234\n"
        )
        out = self.redact(text)
        for gone in (
            f"({LOGIN})",
            "00:00:5e:00:53:03",
            "3f2c1a7e",
            "/home/someone",
            "abcd-1234",
            "wlx00005e005303",
        ):
            self.assertNotIn(gone, out)
        self.assertIn("symbiontic installers", out)  # R7 c: whole words only
        self.assertIn("<host> kernel", out)

    def test_disk_ids_in_systemd_unit_names(self) -> None:
        # the shapes of systemd-analyze blame after the reboot; the ids are made up
        text = (
            "  35ms systemd-fsck@dev-disk-by\\x2duuid-1A2B\\x2d3C4D.service\n"
            "  31ms systemd-fsck@dev-disk-by\\x2duuid-0a1b2c3d\\x2d4e5f\\x2d4a6b\\x2d8c7d"
            "\\x2d9e0f1a2b3c4d.service\n"
            "  10ms dev-disk-by\\x2did-nvme\\x2dExample_SSD_S0ME5ERIAL.device\n"
            "  24ms systemd-cryptsetup@dm_crypt\\x2d0.service\n"
        )
        out = self.redact(text)
        for gone in ("1A2B", "0a1b2c3d", "9e0f1a2b3c4d", "S0ME5ERIAL"):
            self.assertNotIn(gone, out)
        self.assertIn("systemd-fsck@dev-disk-by\\x2duuid-<id>.service", out)
        self.assertIn("dev-disk-by\\x2did-<id>.device", out)
        self.assertIn("systemd-cryptsetup@dm_crypt\\x2d0.service", out)

    def test_conformance_versions_stay(self) -> None:
        line = "\tconformanceVersion = 1.4.0.0"
        self.assertEqual(self.redact(line), line)

    def test_route_addresses_in_hex_are_masked(self) -> None:
        header = (
            "Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT"
        )
        rows = [
            "enp171s0\t00000000\t010200C0\t0003\t0\t0\t100\t00000000\t0\t0\t0",
            "enp171s0\t4B6433C6\t010200C0\t0007\t0\t0\t100\tFFFFFFFF\t0\t0\t0",
            "lan0\t000A0A0A\t00000000\t0001\t0\t0\t0\t00FFFFFF\t0\t0\t0",
        ]
        out = dev.redact_route("\n".join([header, *rows]))
        self.assertNotIn("010200C0", out)
        self.assertNotIn("4B6433C6", out)
        self.assertIn("00000000", out)
        self.assertIn("FFFFFFFF", out)
        self.assertIn("000A0A0A", out)  # the LAN subnet of the product's default stays
        self.assertEqual(out.splitlines()[0], header)

    def test_progress_json_keeps_package_versions(self) -> None:
        event = {
            "phase": "01_base",
            "msg": "via 192.168.7.1",
            "data": {
                "packages": {"upgraded": [["a", "3.192.68.1", "3.192.68.2"]]},
                "named": {"x": "0.99.49.4"},
            },
        }
        out = json.loads(dev.redact_progress(json.dumps(event)))
        self.assertEqual(out["data"]["packages"]["upgraded"][0][2], "3.192.68.2")
        self.assertEqual(out["data"]["named"]["x"], "0.99.49.4")
        self.assertEqual(out["msg"], "via <ipv4>")


class FixtureTest(unittest.TestCase):
    def test_attrs_conversion(self) -> None:
        text = (
            "enp170s0 type=1 flags=0x1003 op=up carrier=1 speed=1000 drv=r8169 sub=pci wireless=\n"
            "enp171s0 type=1 flags=0x1002 op=down carrier=cat: /sys/class/net/enp171s0/carrier: Invalid argument speed=cat: x: Invalid argument drv=r8169 sub=pci wireless=\n"
            "lo type=772 flags=0x9 op=unknown carrier=1 speed=cat: y: Invalid argument drv=. sub=. wireless=\n"
        )
        data = json.loads(dev.convert_attrs(text))
        self.assertEqual(data["enp170s0"]["address"], "00:00:5e:00:53:01")
        self.assertEqual(data["enp171s0"]["carrier"], None)
        self.assertEqual(data["enp171s0"]["flags"], "0x1002")
        self.assertEqual(
            (data["enp170s0"]["subsystem"], data["enp170s0"]["driver"]), ("pci", "r8169")
        )
        self.assertNotIn("subsystem", data["lo"])
        self.assertEqual(data["lo"]["address"], "00:00:00:00:00:00")

    def test_write_fixtures_keeps_the_documentation_macs_of_the_conversion(self) -> None:
        captured = {label: "x\n" for label in dev.FIXTURE_SOURCES.values()}
        captured["capture/sys-class-net-attrs"] = (
            "eth0 type=1 flags=0x1003 op=up carrier=1 speed=1000 drv=r8169 sub=pci wireless=\n"
            "eth1 type=1 flags=0x1003 op=up carrier=1 speed=1000 drv=r8169 sub=pci wireless=\n"
        )
        captured["capture/lspci"] = "addr 08:00:27:aa:bb:cc\n"
        with tempfile.TemporaryDirectory() as tmp:
            dev.write_fixtures(Path(tmp), captured, lambda argv: Result(0), Path(tmp))
            attrs = json.loads((Path(tmp) / "sys_class_net_k9_attrs.json").read_text())
            self.assertEqual(
                [attrs["eth0"]["address"], attrs["eth1"]["address"]],
                ["00:00:5e:00:53:01", "00:00:5e:00:53:02"],
            )
            self.assertEqual(
                (Path(tmp) / "lspci_nn_k9.txt").read_text(), "addr 00:00:5e:00:53:ff\n"
            )

    def test_route_addresses_move_into_the_documentation_net(self) -> None:
        header = (
            "Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT"
        )
        text = (
            header
            + "\nenp171s0\t00000000\t0107A8C0\t0003\t0\t0\t100\t00000000\t0\t0\t0\nenp171s0\t0007A8C0\t00000000\t0001\t0\t0\t100\t00FFFFFF\t0\t0\t0\n"
        )
        out = dev.route_fixture(text)
        self.assertIn("010200C0", out)  # 192.0.2.1
        self.assertIn("000200C0", out)  # 192.0.2.0
        self.assertNotIn("A8C0", out)

    def test_vulkan_uuids_are_zeroed(self) -> None:
        out = dev.vulkan_fixture(
            "deviceUUID = 8680557d-0800-0000-0002-000000000000\ndriverUUID = 9a1b2c3d-4e5f-6a7b-8c9d-0e1f2a3b4c5d\n"
        )
        self.assertIn("00000000-0000-0000-0000-000000000001", out)
        self.assertIn("00000000-0000-0000-0000-000000000002", out)

    def test_v1_compare_reports_format_and_values(self) -> None:
        real = {"memory": {"total_bytes": 2}, "cpu": {"model": "x"}, "nics": [], "extra": 1}
        s0 = {"memory": {"total_bytes": 1}, "cpu": {"model": "x"}, "nics": []}
        lines = dev.compare_v1(real, s0)
        self.assertIn("  only in the real report: $.extra (int)", lines)
        self.assertIn("  memory total: differs: real 2; fixtures 1", lines)
        self.assertIn("  CPU: same: real 'x'; fixtures 'x'", lines)

    def test_tar_and_tree_digests_agree(self) -> None:
        files = {"bootstrap.sh": b"#!/bin/sh\n", "installer/a.py": b"x = 1\n"}
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in files.items():
                (Path(tmp) / name).parent.mkdir(parents=True, exist_ok=True)
                (Path(tmp) / name).write_bytes(data)
            self.assertEqual(dev.tar_digest(make_tar(files)), dev.tree_digest(Path(tmp)))
            cache = Path(tmp) / "installer" / "__pycache__"
            cache.mkdir()
            (cache / "a.cpython-312.pyc").write_bytes(b"bytecode")
            self.assertEqual(dev.tar_digest(make_tar(files)), dev.tree_digest(Path(tmp)))


class BoxSideTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.patches = [
            mock.patch.object(dev, "CONFIG", str(self.tmp / "opt" / "config.json")),
            mock.patch.object(dev, "REDACT_FILE", str(self.tmp / "opt" / "redact.json")),
            mock.patch.object(dev, "STATE", str(self.tmp / "state")),
        ]
        for p in self.patches:
            p.start()
        (self.tmp / "state").mkdir()

    def tearDown(self) -> None:
        for p in self.patches:
            p.stop()
        self._tmp.cleanup()

    def box(self, *argv: str, stdin: bytes = b"") -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        fake_in = io.TextIOWrapper(io.BytesIO(stdin), encoding="utf-8")
        with (
            mock.patch.object(sys, "stdin", fake_in),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            code = dev.box_main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_config_wifi_merge_and_drop_never_print_values(self) -> None:
        from tests.helpers import ssh_key_body

        key = f"ssh-ed25519 {ssh_key_body('ssh-ed25519')}"
        code, out, _ = self.box("write-config", stdin=(key + "\n").encode())
        self.assertEqual((code, out), (0, "config written, mode 600, unlock key ssh-ed25519\n"))
        config = Path(dev.CONFIG)
        self.assertEqual(oct(config.stat().st_mode & 0o777), "0o600")
        data = json.loads(config.read_text())
        self.assertGreaterEqual(len(data["admin_password"]), 12)
        self.assertNotIn(data["admin_password"], out)
        wifi = {"ssid": "Lab Net", "psk": "a long phrase"}
        code, out, err = self.box("merge-wifi", stdin=json.dumps(wifi).encode())
        self.assertEqual((code, out), (0, "wifi key merged\n"))
        self.assertEqual(json.loads(config.read_text())["wifi"], wifi)
        (Path(dev.STATE) / defaults.PROGRESS_FILE).write_text(
            '{"msg": "joined Lab Net with a long phrase"}\n'
        )
        code, out, _ = self.box("show", "progress")
        self.assertNotIn("Lab Net", out)
        self.assertNotIn("a long phrase", out)
        code, out, _ = self.box("drop-wifi")
        self.assertEqual(out, "wifi key removed\n")
        self.assertNotIn("wifi", json.loads(config.read_text()))
        code, out, _ = self.box("show", "progress")
        self.assertNotIn("Lab Net", out)  # still masked after the drop (the kept name)
        code, out, _ = self.box("show", "progress", "--count")
        self.assertEqual(out, "1\n")

    def test_a_wifi_file_of_another_form_is_refused_without_values(self) -> None:
        from tests.helpers import ssh_key_body

        self.box("write-config", stdin=f"ssh-ed25519 {ssh_key_body('ssh-ed25519')}\n".encode())
        for bad in (
            b"Lab Net\nsecret phrase\n",
            b'{"ssid": "Lab Net"}',
            b'{"ssid": "Lab Net", "psk": "short"}',
        ):
            with self.subTest(bad=bad):
                code, out, err = self.box("merge-wifi", stdin=bad)
                self.assertEqual(code, 2)
                self.assertNotIn("Lab Net", out + err)
                self.assertNotIn("short", out + err)


class DiscoverTest(unittest.TestCase):
    MAC = bytes.fromhex("00005e005302")

    def test_the_packet(self) -> None:
        pkt = dev.discover_packet(self.MAC, 0x1234ABCD)
        self.assertEqual(pkt[0], 1)  # BOOTREQUEST
        self.assertEqual(pkt[4:8], bytes.fromhex("1234ABCD"))
        self.assertEqual(pkt[10:12], b"\x80\x00")  # broadcast flag
        self.assertEqual(pkt[28:34], self.MAC)
        self.assertEqual(pkt[236:240], dev.DHCP_MAGIC)
        self.assertEqual(pkt[240:243], bytes([53, 1, 1]))  # DHCPDISCOVER, never a REQUEST

    def offer(self, xid: int, kind: int = 2) -> bytes:
        body = bytearray(dev.discover_packet(self.MAC, xid))
        body[0] = 2
        body[16:20] = bytes([192, 0, 2, 57])
        body[240:] = bytes([53, 1, kind, 54, 4, 192, 0, 2, 1, 255])
        return bytes(body)

    def test_parse_offer(self) -> None:
        self.assertEqual(dev.parse_offer(self.offer(7), 7), ("192.0.2.57", "192.0.2.1"))
        self.assertIsNone(dev.parse_offer(self.offer(7), 8))
        self.assertIsNone(dev.parse_offer(self.offer(7, kind=5), 7))

    def test_send_one_and_listen(self) -> None:
        test = self

        class FakeSocket:
            sent: list = []

            def setsockopt(self, *a):
                pass

            def bind(self, addr):
                test.assertEqual(addr, ("0.0.0.0", 68))

            def sendto(self, data, addr):
                FakeSocket.sent.append((data, addr))

            def settimeout(self, t):
                pass

            def recvfrom(self, n):
                if not hasattr(self, "done"):
                    self.done = True
                    return test.offer(99), ("192.0.2.1", 67)
                raise TimeoutError

            def close(self):
                pass

        said = []
        code = dev.qube_discover(
            "dev0", sock_factory=FakeSocket, mac=self.MAC, xid=99, say=said.append
        )
        self.assertEqual(code, 0)
        self.assertEqual(len(FakeSocket.sent), 1)
        self.assertEqual(FakeSocket.sent[0][1], ("255.255.255.255", 67))
        self.assertEqual(said[-1], "offer of 192.0.2.57 from 192.0.2.1")


if __name__ == "__main__":
    unittest.main()
