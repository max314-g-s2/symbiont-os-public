# ruff: noqa: E501
# Test data reproduces lines as the box prints them, whole.
"""scripts/dev_install.py, the T05 steps (phase 06, the probes, the measurements, the reboot).

No test touches the network, ssh or a subprocess: the driver's runner is the fake of
test_dev_install.py, its clock, sleep and monotonic are fakes (D62); the box side's kvm commands
run with an injected runner, a temporary state directory and a resolver that answers from the
test (no name is looked up).
"""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import re
import shlex
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from symbiont_install import defaults, engine, kvm, vmimage
from symbiont_install.config import parse_config
from tests.helpers import CallRecorder
from tests.test_config import MINIMAL
from tests.test_dev_install import Clock, FakeSSH, dev

Result = dev.Result
CLOCK = dt.datetime(2026, 11, 21, 8, 0, tzinfo=dt.UTC)
STEPS = dev.STEPS_T05
BY_LABEL = {s.label: s for s in STEPS}
KEYWORDS = (
    "key",
    "token",
    "secret",
    "password",
    "passwd",
    "auth",
    "api",
    "access",
    "credential",
    "creds",
)
FILLED = {"L": "/opt/x", "CORES": "14", "RUNSTART": "t", "UNIT": "u", "KASTART": "k"}


def output_names(st) -> list[str]:
    """Every file name the run folder can get from a step (D74: no scanner keyword in one)."""
    names = []
    for suffix in ("", ".a2", ".a3"):
        names += [
            f"{st.slug}{suffix}.txt",
            f"{st.slug}{suffix}.stderr.txt",
            f"{st.slug}{suffix}.json",
        ]
        for part in (
            "progress",
            "state",
            "network",
            "journal",
            "engine",
            "kvm",
            "background-before",
            "background-after",
        ):
            names.append(f"{st.slug}{suffix}.{part}.txt")
    return names


class ListTest(unittest.TestCase):
    def test_marks_hows_labels_and_expect_lines(self) -> None:
        labels = [s.label for s in STEPS]
        self.assertEqual(len(labels), len(set(labels)))
        self.assertEqual(len(STEPS), 80)
        # added after the approval, read-only, by the thread's answer before run/all (D73)
        upgrade = BY_LABEL["probe/engine-through-upgrade"]
        self.assertEqual(
            (upgrade.mark, upgrade.index), ("read-only", BY_LABEL["run/all"].index + 1)
        )
        for st in STEPS:
            self.assertIn(st.mark, dev.MARKS, st.label)
            self.assertIn(st.how, ("router", "lan", "unlock", "local", "max"), st.label)
            self.assertTrue(st.expect, st.label)
            self.assertEqual(st.task, "T05")
        self.assertEqual([s.label for s in STEPS if s.how == "router"], ["probe/router-side"])
        self.assertEqual([s.label for s in STEPS if s.how == "max"], ["max/dev-link-probe"])
        writing = {s.label: s.mark for s in STEPS if s.mark != "read-only"}
        self.assertEqual(
            writing,
            {
                "upload/tree": "writing:upload",
                "run/all": "writing:install",
                "probe/vm-vault-routed": "writing:vm-route",
                "run/all-again": "writing:install",
                "measure/known-answers": "writing:requests",
                "cells/stop": "writing:engine",
                "cells/dir": "writing:cells",
                "cell/4": "writing:cells",
                "cells/clean": "writing:cells",
                "cells/start": "writing:engine",
                "local/measurements": "writing:repo",
                "box/reboot": "writing:reboot",
                "local/record": "writing:repo",
            },
        )

    def test_list_and_split_point(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(dev.main(["--list", "--task", "T05"]), 0)
        lines = out.getvalue().splitlines()
        self.assertEqual(lines, dev.list_lines("T05"))
        self.assertTrue(lines[0].startswith("dev_install.py: the T05 step list"))
        split = next(i for i, line in enumerate(lines) if line.startswith("== split point"))
        index = {
            line.split()[0]: i
            for i, line in enumerate(lines)
            if line and not line.startswith((" ", "=", "label"))
        }
        for label in (
            "run/all",
            "probe/networks",
            "probe/vm-vault",
            "probe/vm-vault-routed",
            "probe/memory-vms",
        ):
            self.assertLess(index[label], split, label)
        for label in ("run/all-again", "measure/known-answers", "max/dev-link-probe", "box/reboot"):
            self.assertGreater(index[label], split, label)

    def test_no_machine_in_the_list(self) -> None:
        text = "\n".join(dev.list_lines("T05"))
        for word in ("enp1", "wlx0", "/home/", defaults.LAN_SUBNET.rsplit(".", 1)[0] + "."):
            self.assertNotIn(word, text)
        for subnet in engine.VM_SUBNETS:
            self.assertNotIn(subnet.rsplit(".", 1)[0] + ".", text)

    def test_no_scanner_keyword_in_an_output_files_name(self) -> None:
        names = [n for st in STEPS for n in output_names(st)]
        names += ["measurements.txt", "qube-bridge-probe.txt", "commands.jsonl"]
        hits = [n for n in names for k in KEYWORDS if k in n.lower()]
        self.assertEqual(hits, [])

    def test_placeholders_fill_every_command(self) -> None:
        for st in STEPS:
            if st.how in ("local", "max", "unlock") or st.phase or st.cell:
                continue
            command = dev.fill(st.command, FILLED)
            self.assertNotRegex(command, r"@[A-Z]+@", st.label)
        sockets = dev.fill("@BSOCKETS@", {}).split()
        self.assertEqual(len(sockets), 6)
        self.assertTrue(all(s.endswith(".socket") and "-proxy-" in s for s in sockets))
        self.assertEqual(len(dev.fill("@SOCKETS@", {}).split()), 3)
        self.assertEqual(len(dev.fill("@BPROXIES@", {}).split()), 6)
        self.assertEqual(dev.fill("@PKGS@", {}).split()[-2:], ["dnsmasq-base", "isc-dhcp-client"])
        self.assertEqual(dev.fill("@LOGIN@", {}), vmimage.login_key())

    def test_only_stat_touches_the_login_key(self) -> None:
        for st in STEPS:
            command = dev.fill(st.command, FILLED) if "@" in st.command else st.command
            if vmimage.login_key() in command or defaults.VM_LOGIN_KEY in command:
                self.assertTrue(command.startswith("sudo -n stat -c '%i %Y %a %U:%G' "), st.label)

    def test_every_probe_after_the_upload_goes_through_the_box_side(self) -> None:
        first = BY_LABEL["probe/tree"].index
        for st in STEPS[first:]:
            if st.mark == "read-only" and st.how == "lan" and st.label not in ("wait/lan",):
                ok = st.command.startswith(("@B@", "sudo -n stat", "sudo -n @T@/bootstrap.sh"))
                self.assertTrue(ok, st.label)


class RedactionTest(unittest.TestCase):
    def test_the_engines_stamp_stays_and_an_address_beside_it_goes(self) -> None:
        line = "llama-server[4242]: 198.51.100.201 I srv  load_model: from 203.0.113.9 and 203.0.113.200"
        out = dev.redact_text(line)
        self.assertIn("198.51.100.201 I srv", out)
        self.assertNotIn("203.0.113.200", out)
        self.assertIn("<ipv4>", out)
        for level in "DIWE":
            self.assertIn(
                f"198.51.100.202 {level} ", dev.redact_text(f"x 198.51.100.202 {level} y")
            )
        # the same shape without a level letter after it is an address
        self.assertNotIn("198.51.100.201", dev.redact_text("to 198.51.100.201 X done"))
        self.assertNotIn("198.51.100.201", dev.redact_text("to 198.51.100.201"))

    def test_the_vm_subnets_stay_only_where_kept(self) -> None:
        vault_gw = engine.bridge_gateways()["vault"]
        text = f"listening on {vault_gw}:8081"
        self.assertNotIn(vault_gw, dev.redact_text(text))
        self.assertIn(vault_gw, dev.redact_text(text, kept=engine.VM_SUBNETS))

    def test_t05s_driver_keeps_them_t04s_does_not(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for task, kept in (("T04", False), ("T05", True)):
                driver = dev.Driver(
                    task=task,
                    host="a",
                    lan_host="b",
                    unlock_host="c",
                    runner=FakeSSH(),
                    out_root=Path(tmp) / "runs",
                    fetched=Path(tmp) / f"f-{task}",
                    clock=lambda: CLOCK,
                    say=lambda _: None,
                    home="/nowhere",
                )
                self.assertEqual("kept" in driver.names(), kept)


class VerdictTest(unittest.TestCase):
    def events(self, **changes) -> list[dict]:
        IN = dev.IN_PLACE
        finals = {
            "00_preflight": ("done", ""),
            "01_base": ("done", IN),
            "02_network": ("done", ""),
            "03_encryption": ("done", IN),
            "04_engine": ("done", IN),
            "05_models": ("done", IN),
            "06_kvm": ("done", ""),
            "07_vm_stacks": (
                "failed",
                "not implemented yet (phase 07_vm_stacks is implemented in S6)",
            ),
        }
        finals.update(changes)
        out = []
        for phase, (status, msg) in finals.items():
            data = {"changed": [defaults.NFTABLES_CONF]} if phase == "02_network" else {}
            out.append({"phase": phase, "step": None, "status": status, "msg": msg, "data": data})
        return out

    def test_run_all(self) -> None:
        st = BY_LABEL["run/all"]
        self.assertIsNone(dev.phase_verdict(st, 1, self.events()))
        self.assertIn(
            "ran again", dev.phase_verdict(st, 1, self.events(**{"04_engine": ("done", "")}))
        )
        bad = self.events()
        bad[2]["data"]["changed"] = [defaults.NFTABLES_CONF, defaults.DNSMASQ_CONF]
        self.assertIn("phase 02 changed", dev.phase_verdict(st, 1, bad))
        self.assertIn(
            "in place before",
            dev.phase_verdict(st, 1, self.events(**{"06_kvm": ("done", dev.IN_PLACE)})),
        )
        self.assertIn(
            "not done", dev.phase_verdict(st, 1, self.events(**{"06_kvm": ("failed", "x")}))
        )
        self.assertIn("exit 0", dev.phase_verdict(st, 0, self.events()))

    def test_run_all_again(self) -> None:
        st = BY_LABEL["run/all-again"]
        IN = dev.IN_PLACE
        good = self.events(**{"02_network": ("done", IN), "06_kvm": ("done", IN)})
        self.assertIsNone(dev.phase_verdict(st, 1, good))
        self.assertIn(
            "06_kvm ran again",
            dev.phase_verdict(st, 1, self.events(**{"02_network": ("done", IN)})),
        )
        fetched = self.events(**{"02_network": ("done", IN), "06_kvm": ("done", IN)})
        fetched[6]["data"] = {"fetched_bytes": 5}
        self.assertIn("fetched", dev.phase_verdict(st, 1, fetched))

    def test_helpers(self) -> None:
        sim = "Inst libvirt0 (10.0.0-2ubuntu8.19 Ubuntu:24.04/noble-updates [amd64])\nInst linux-image-6.8.0-90-generic (6.8.0-90.91 Ubuntu [amd64])\n"
        self.assertEqual(dev.kernel_installs(sim), ["linux-image-6.8.0-90-generic"])
        text = "== nft -s list table inet symbiont\ntable inet symbiont {\n}\n== nft list tables\ntable ip nat\n"
        self.assertEqual(dev.stateless_table(text), "table inet symbiont {\n}")
        a = json.dumps(
            {
                "domains": {"d": {"id": "1", "uptime_s": 10.0}},
                "files": {"b": 1},
                "ruleset_digest": "x",
            }
        )
        later = json.dumps(
            {
                "domains": {"d": {"id": "1", "uptime_s": 50.0}},
                "files": {"b": 1},
                "ruleset_digest": "x",
            }
        )
        self.assertIsNone(dev.marks_differ(a, later))
        self.assertIn("restarted", dev.marks_differ(a, later.replace('"id": "1"', '"id": "3"')))
        self.assertIn("rebooted", dev.marks_differ(a, later.replace("50.0", "5.0")))
        self.assertIn("ruleset", dev.marks_differ(a, later.replace('"x"', '"y"')))
        self.assertIn("image file", dev.marks_differ(a, later.replace('"b": 1', '"b": 2')))

    def test_t05s_cells_have_names_of_their_own(self) -> None:
        command = dev.cell_command(4, 1, "/opt/x", "-m m -d 0", "T05")
        self.assertIn("--unit=symbiont-t05-cell-4-1", command)
        self.assertIn(f"{dev.STATE}/t05-cells/cell-4-1.json", command)
        self.assertIn("symbiont-t04-cell-4-1", dev.cell_command(4, 1, "/opt/x", "-m m"))


class DriverTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.ssh = FakeSSH()
        self.clock = Clock()
        self.said: list[str] = []
        self.ssh.answers["id"] = Result(
            0, b"uid=1000(installer) gid=1000(installer) groups=27(sudo)\n"
        )
        self.ssh.answers["hostname"] = Result(0, b"symbiont\n")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def driver(self):
        return dev.Driver(
            task="T05",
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
        )

    def test_part_1_sends_exactly_the_list(self) -> None:
        self.ssh.answers["df -B1 -T /"] = Result(
            0,
            b"Filesystem Type 1B-blocks Used Available Use% Mounted on\n/dev/x ext4 1 1 807510806528 1% /\n",
        )
        self.ssh.answers["sudo -n systemctl"] = Result(0, b"")
        self.ssh.answers[dev.BOX + " run -- sh -c 'systemctl is-active"] = Result(
            0, b"active\n" * 6 + b"enabled\n" * 6
        )
        driver = self.driver()
        self.assertEqual(driver.run(through="probe/state"), 0)
        part1 = [s for s in STEPS if s.section.startswith("part 1")]
        sent = [c[-1] for c in self.ssh.calls if c[0] == "ssh"]
        self.assertEqual(sent, [dev.fill(s.command, {}) for s in part1])

    def test_a_kernel_in_the_hosts_simulation_stops(self) -> None:
        self.ssh.answers["apt-get -s install --no-install-recommends"] = Result(
            0,
            b"Inst linux-modules-extra-6.8.0-90-generic (6.8.0-90.91 Ubuntu [amd64])\n0 upgraded, 1 newly installed, 0 to remove and 0 not upgraded.\n",
        )
        code = self.driver().run(through="probe/sim-kvm")
        self.assertEqual(code, 3)
        self.assertTrue(any("a question to the thread" in s for s in self.said))

    def test_too_little_space_stops(self) -> None:
        self.ssh.answers["df -B1 -T /"] = Result(
            0,
            b"Filesystem Type 1B-blocks Used Available Use% Mounted on\n/dev/x ext4 1 1 1000 1% /\n",
        )
        self.assertEqual(self.driver().run(through="probe/df"), 3)

    def test_the_diagnoses_run_only_with_only(self) -> None:
        driver = self.driver()
        driver.step(BY_LABEL["diag/serial"])
        self.assertFalse([c for c in self.ssh.calls if "kvm serial-tail" in c[-1]])
        self.assertEqual(driver.run(only="diag/serial"), 0)
        self.assertTrue([c for c in self.ssh.calls if "kvm serial-tail" in c[-1]])

    def test_the_dev_link_probe_asks_max_and_waits(self) -> None:
        driver = self.driver()
        driver.state["done"] = [
            s.label for s in STEPS if s.index < BY_LABEL["max/dev-link-probe"].index
        ]
        self.assertEqual(driver.run(resume=True), 4)
        self.assertTrue(any("the thread's block" in s for s in self.said))

    def test_the_login_key_stat_must_not_change(self) -> None:
        driver = self.driver()
        self.ssh.answers["sudo -n stat -c '%i %Y %a %U:%G' "] = Result(
            0, b"77 1795189859 600 root:root\n"
        )
        driver.step(BY_LABEL["probe/login-stat-before"])
        self.ssh.answers["sudo -n stat -c '%i %Y %a %U:%G' "] = Result(
            0, b"78 1795189999 600 root:root\n"
        )
        with self.assertRaises(dev.Stop):
            driver.step(BY_LABEL["probe/login-stat-after"])

    def test_the_requests_start_is_kept_for_the_journal(self) -> None:
        driver = self.driver()
        self.ssh.answers[dev.BOX + " engine known-answers"] = Result(0, b"{}\n")
        driver.step(BY_LABEL["measure/known-answers"])
        self.assertEqual(driver.values["KASTART"], "2026-11-21 08:00:00 UTC")


class RecordTest(unittest.TestCase):
    """local/record: each output holds the digest of the last record that names it."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.clock = Clock()
        self.said: list[str] = []

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def driver(self):
        return dev.Driver(
            task="T05",
            host="symbiont-box",
            lan_host="symbiont-box-lan",
            unlock_host="symbiont-box-unlock",
            runner=FakeSSH(),
            out_root=self.tmp / "runs",
            fetched=self.tmp / "fetched",
            clock=lambda: CLOCK,
            sleep=self.clock.sleep,
            monotonic=self.clock.monotonic,
            say=self.said.append,
            home="/home/someone",
            repo=self.tmp,
        )

    def write(self, driver, label: str, attempt: int, name: str, text: str) -> None:
        st = BY_LABEL[label]
        outputs = driver.write_local(st, attempt, name, [text])
        driver.record(st, attempt, "x", 0, 0.0, outputs, "done")

    def records(self, driver) -> list[dict]:
        lines = (driver.out / "commands.jsonl").read_text().splitlines()
        return [json.loads(line) for line in lines]

    def test_a_local_step_run_three_times_is_recorded_with_its_superseded_attempts(self) -> None:
        driver = self.driver()
        self.write(driver, "local/measurements", 1, "measurements.txt", "old")
        self.write(driver, "local/measurements", 2, "measurements.txt", "old")
        self.write(driver, "local/measurements", 3, "measurements.txt", "new")
        driver.local_record(BY_LABEL["local/record"], 1)
        last = self.records(driver)[-1]
        self.assertEqual((last["label"], last["status"], last["exit"]), ("local/record", "done", 0))
        self.assertEqual(
            last["note"],
            "superseded by a later attempt: measurements.txt of local/measurements attempt 1, "
            "measurements.txt of local/measurements attempt 2",
        )

    def test_without_a_superseded_record_there_is_no_note(self) -> None:
        driver = self.driver()
        self.write(driver, "local/measurements", 1, "measurements.txt", "one")
        driver.local_record(BY_LABEL["local/record"], 1)
        self.assertNotIn("note", self.records(driver)[-1])

    def test_a_file_changed_after_its_last_record_stops(self) -> None:
        driver = self.driver()
        self.write(driver, "local/measurements", 1, "measurements.txt", "old")
        self.write(driver, "local/measurements", 2, "measurements.txt", "new")
        (driver.out / "measurements.txt").write_text("edited\n")
        with self.assertRaises(dev.Stop) as cm:
            driver.local_record(BY_LABEL["local/record"], 1)
        self.assertIn("measurements.txt", str(cm.exception))
        self.assertEqual(self.records(driver)[-1]["status"], "failed")

    def test_a_name_another_step_wrote_over_stops(self) -> None:
        driver = self.driver()
        self.write(driver, "local/measurements", 1, "measurements.txt", "mine")
        self.write(driver, "local/record", 1, "measurements.txt", "another step's")
        with self.assertRaises(dev.Stop):
            driver.local_record(BY_LABEL["local/record"], 1)


# --- the box side ----------------------------------------------------------------------------


class KvmBox(CallRecorder):
    """virsh, nft, ss, qemu-img and SSH into the VMs, as the box answers them."""

    def __init__(self, root: Path) -> None:
        super().__init__()
        self.root = root
        self.vault_reaches: set[str] = set()
        self.vault_v6_default = 0
        self.studio_internet = True
        self.vault_resolves = False
        self.vault_route = False  # a default route added inside the Vault for the routed probe

    def handle(self, argv, kwargs):
        if argv[:3] == kvm.VIRSH:
            return self.virsh(argv[3:])
        if argv[0] == "ssh":
            return self.ssh(argv)
        if argv[0] == "nft":
            return self.nft(argv[1:])
        raise AssertionError(argv)

    def virsh(self, args):
        cmd, name = args[0], args[-1]
        machines = {m.network: m for m in kvm.vms().values()} | {
            m.domain: m for m in kvm.vms().values()
        }
        if cmd == "net-list":
            return "symbiont-vault-net\nsymbiont-studio-net\n"
        m = machines.get(name)
        if cmd == "net-info":
            return "Active: yes\nPersistent: yes\nAutostart: yes\n"
        if cmd == "net-dumpxml":
            return kvm.render_network(m)
        if cmd == "dominfo":
            return "State: running\nAutostart: enable\n"
        if cmd == "dumpxml":
            return kvm.render_domain(
                m, 12, vmimage.disk_path(m.domain), vmimage.serial_log(m.domain)
            )
        if cmd == "domid":
            return "1\n" if m.key == "vault" else "2\n"
        if cmd == "net-dhcp-leases":
            return (
                " Expiry Time   MAC address   Protocol   IP address   Hostname   Client ID or DUID\n"
                f" 2026-11-21 09:00:00   {m.mac}   ipv4   {m.address}/24   {m.key}   ff:00:00:00:00:00:01\n"
            )
        raise AssertionError(args)

    def nft(self, args):
        if args[:2] == ("list", "tables"):
            return "table inet symbiont\ntable ip filter\ntable ip nat\n"
        if args[:1] == ("-s",) and args[-1] == "forward":
            return 'table inet symbiont {\n\tchain forward {\n\t\tiifname "virbr2" oifname "wan0" accept\n\t}\n}\n'
        if args[:1] == ("-s",):
            return "table inet symbiont {\n}\n"
        if args[:2] == ("list", "ruleset"):
            return "table ip filter {\n\tchain LIBVIRT_INP {\n\t}\n}\n"
        if args[:2] == ("list", "chain"):
            return (
                "table inet symbiont {\n\tchain input {\n\t\ttype filter hook input priority filter; policy drop;\n"
                '\t\tiifname != { "lo", "virbr1", "virbr2" } tcp dport { 8081, 8082, 8083 } counter packets 9 bytes 540 drop\n\t}\n}\n'
            )
        raise AssertionError(args)

    def ssh(self, argv):
        machine = next(m for m in kvm.vms().values() if argv[-2].endswith(f"@{m.address}"))
        command = argv[-1]
        if command == "true":
            return ""
        if (
            command.startswith("python3 -I -c ")
            and "vm_engine" not in command
            and "connect(" in command
        ):
            spec = json.loads(shlex.split(command)[-1])
            conns = {}
            for label in spec["targets"]:
                if label.startswith(dev.OWN_ENGINE):
                    conns[label] = "connected"
                elif machine.isolated:
                    conns[label] = "connected" if label in self.vault_reaches else "no answer"
                else:
                    internet = label.startswith("the internet") and self.studio_internet
                    conns[label] = "connected" if internet else "no answer"
            report = {
                "default_routes_v4": (1 if self.vault_route else 0) if machine.isolated else 1,
                "default_via_gateway": not machine.isolated,
                "default_routes_v6": self.vault_v6_default if machine.isolated else 0,
                "global_v6_addresses": 0,
                "resolves_outside_name": (not machine.isolated) or self.vault_resolves,
                "connections": conns,
                "uptime_s": 120.5,
            }
            return json.dumps(report)
        if command.startswith("python3 -I -c "):
            ports = shlex.split(command)[5:]
            return json.dumps({p: {"health": 200, "models": 401} for p in ports})
        answers = {
            "sudo -n docker compose version --short": "2.40.3\n",
            "pandoc --version": "pandoc 3.1.3\n",
            "python3 --version": "Python 3.12.3\n",
            "systemctl is-active docker": "active\n",
            "cat /etc/machine-id": ("1" if machine.isolated else "2") * 32 + "\n",
            "cat /etc/apt/sources.list.d/ubuntu.sources": "URIs: http://archive.ubuntu.com/ubuntu/\nURIs: http://security.ubuntu.com/ubuntu/\n",
            f"cat {vmimage.HOST_KEY}.pub": f"ssh-ed25519 BODY{machine.key} root@{machine.key}\n",
            "ip -j -4 route show default": "[]",
        }
        if command.startswith("sudo -n docker version"):
            return "29.1.3 29.1.3\n"
        if command.startswith("sudo -n ip route add default"):
            self.vault_route = True
            return ""
        if command.startswith("sudo -n ip route del default"):
            self.vault_route = False
            return ""
        return answers[command]


class BoxKvmTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.box = KvmBox(self.root)
        (self.root / defaults.VM_KNOWN_HOSTS).write_text(
            "".join(f"{m.domain} ssh-ed25519 BODY{m.key}\n" for m in kvm.vms().values())
        )
        from symbiont_install import network

        network.write_roles(self.root, network.Roles(lan="lan0", wan="wan0", wan_kind="ethernet"))
        patches = [
            mock.patch.object(dev, "STATE", str(self.root)),
            mock.patch.object(dev, "_config", lambda: parse_config(dict(MINIMAL))),
            mock.patch.object(dev, "_box_redactor", lambda: lambda text: text),
            mock.patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("192.0.2.80", 443))]),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.host = mock.Mock()
        self.host.read = lambda path: "0" * 32 + "\n" if str(path) == "/etc/machine-id" else None
        self.box.run_ip = None

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_box(
        self, what: str, name: str | None = None, with_route: bool = False
    ) -> tuple[int, str]:
        out = io.StringIO()
        original = self.box.handle

        def handle(argv, kwargs):
            if argv[:2] == ("ip", "-j"):
                return json.dumps([{"addr_info": [{"local": "192.0.2.10"}]}])
            return original(argv, kwargs)

        self.box.handle = handle
        with mock.patch.object(
            dev, "_box_host", lambda runner=None: mock.Mock(runner=self.box, read=self.host.read)
        ):
            code = dev.box_kvm(what, name, with_route, runner=self.box, out=out)
        return code, out.getvalue()

    def assert_no_identifier(self, text: str) -> None:
        for machine in kvm.vms().values():
            self.assertNotIn(machine.mac, text)
            self.assertNotIn(machine.address, text)
        self.assertNotIn("1" * 32, text)
        self.assertNotIn("BODY", text)
        self.assertNotIn("192.0.2.80", text)
        self.assertNotIn("192.0.2.10", text)
        self.assertNotIn("ff:00:00", text)

    def test_networks_domains_leases_print_verdicts(self) -> None:
        for what in ("networks", "leases"):
            code, text = self.run_box(what)
            self.assertEqual(code, 0, text)
            self.assert_no_identifier(text)
        data = json.loads(self.run_box("networks")[1])
        self.assertTrue(data["vault"]["verdicts"]["no_forward_element"])
        self.assertTrue(data["default_network_absent"])
        leases = json.loads(self.run_box("leases")[1])
        self.assertTrue(leases["vault"]["the_reservations_address_at_its_hardware_address"])

    def test_the_vault_reaches_nothing_and_the_studio_the_internet(self) -> None:
        code, text = self.run_box("probe", "vault")
        self.assertEqual(code, 0, text)
        data = json.loads(text)
        self.assertEqual(data["verdict"], "reaches beyond its bridge: no")
        self.assertTrue(data["apt_hosts_ubuntu_only"])
        self.assertEqual(data["engine_without_the_key"]["8081"], {"health": 200, "models": 401})
        self.assert_no_identifier(text)
        code, text = self.run_box("probe", "studio")
        self.assertEqual(code, 0, text)
        self.assertEqual(json.loads(text)["verdict"], "reaches the internet: yes")
        # the addresses went to the VM in the probe's argument, never into the output
        sent = [c[-1] for c in self.box.calls if c[0] == "ssh" and "targets" in c[-1]]
        self.assertTrue(sent)

    def test_a_vault_that_reaches_beyond_its_bridge_is_exit_3(self) -> None:
        for change in ("LAN", "resolve", "v6"):
            with self.subTest(change=change):
                self.box.vault_reaches = {"the box's LAN address"} if change == "LAN" else set()
                self.box.vault_resolves = change == "resolve"
                self.box.vault_v6_default = 1 if change == "v6" else 0  # R6d
                code, text = self.run_box("probe", "vault")
                self.assertEqual(code, 3, text)
                self.assertIn("reaches beyond its bridge: yes", text)

    def test_the_routed_probe_adds_and_removes_the_route(self) -> None:
        code, text = self.run_box("probe", "vault", with_route=True)
        commands = [c[-1] for c in self.box.calls if c[0] == "ssh"]
        add = next(
            i for i, c in enumerate(commands) if c.startswith("sudo -n ip route add default via")
        )
        delete = next(
            i for i, c in enumerate(commands) if c.startswith("sudo -n ip route del default via")
        )
        probe = next(i for i, c in enumerate(commands) if "targets" in c)
        self.assertLess(add, probe)
        self.assertLess(probe, delete)
        data = json.loads(text)
        self.assertEqual(code, 0, text)
        self.assertTrue(data["route_added_for_the_probe"])
        self.assertEqual(data["isolation"]["default_routes_v4"], 1)  # during the probe
        self.assertEqual(data["default_routes_v4_after"], 0)
        self.assertEqual(data["verdict"], "reaches beyond its bridge: no")

    def test_a_studio_without_the_internet_is_exit_3(self) -> None:
        self.box.studio_internet = False
        code, text = self.run_box("probe", "studio")
        self.assertEqual(code, 3)
        self.assertIn("reaches the internet: no", text)

    def test_identity_ruleset_guard(self) -> None:
        code, text = self.run_box("identity")
        self.assertEqual(code, 0, text)
        self.assertTrue(all(json.loads(text).values()))
        self.assert_no_identifier(text)
        code, text = self.run_box("ruleset")
        self.assertEqual(code, 0, text)
        self.assertIn("== nft -s list table inet symbiont", text)
        self.assertIn('"vault_bridge_in_no_forward_rule": true', text)
        code, text = self.run_box("guard")
        self.assertEqual(json.loads(text), {"guard_first": True, "packets": 9})

    def test_listeners_name_every_holder(self) -> None:
        gw = kvm.vm("vault").gateway
        text = (
            f'LISTEN 0 4096 {gw}:8081 0.0.0.0:* users:(("systemd-socket-",pid=52011,fd=3),("systemd",pid=1,fd=170))\n'
            'LISTEN 0 32 127.0.0.1:53 0.0.0.0:* users:(("dnsmasq",pid=900,fd=5))\n'
        )
        rows = dev.ss_rows(text, "tcp")
        self.assertEqual(
            rows[0],
            {
                "proto": "tcp",
                "address": gw,
                "port": 8081,
                "holders": ["systemd", "systemd-socket-"],
            },
        )
        self.assertEqual(rows[1]["holders"], ["dnsmasq"])
        self.assertNotIn("52011", json.dumps(rows))

    def test_the_box_side_command_line(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(dev.box_main(["kvm", "probe"]), 2)
            self.assertEqual(dev.box_main(["kvm", "networks", "--with-route"]), 2)


class MeasurementsTest(unittest.TestCase):
    def test_the_report_from_the_fetched_outputs(self) -> None:
        def ev(ts, step, status, msg="", data=None, phase="06_kvm"):
            e = {"ts": ts, "phase": phase, "step": step, "status": status, "msg": msg}
            if data is not None:
                e["data"] = data
            return json.dumps(e)

        progress = "\n".join(
            [
                ev("2026-11-21T08:00:00.000Z", None, "running"),
                ev("2026-11-21T08:00:10.000Z", "image", "running"),
                ev("2026-11-21T08:00:20.500Z", "image", "done"),
                ev("2026-11-21T08:00:21.000Z", "base", "running", "the base image"),
                ev("2026-11-21T08:00:30.000Z", "base", "running", "pass 0, no network"),
                ev("2026-11-21T08:05:30.000Z", "base", "running", "pass 1"),
                ev("2026-11-21T08:10:00.000Z", "base", "done"),
                ev(
                    "2026-11-21T08:20:00.000Z", None, "done", data={"boot_seconds": {"vault": 41.0}}
                ),
            ]
        )
        outputs = {
            (
                "probe/df",
                "stdout",
            ): "Filesystem Type 1B-blocks Used Available Use% Mounted on\n/dev/x ext4 1 1 807510806528 1% /\n",
            ("probe/images", "stdout"): json.dumps(
                {
                    "available_on_root": 790000000000,
                    "files": {"base": {"virtual": 8589934592, "allocated": 3000000000}},
                }
            ),
            ("run/all", "progress"): progress,
            (
                "probe/meminfo",
                "stdout",
            ): "MemTotal:       98415172 kB\nMemAvailable:   96986576 kB\n",
            ("probe/memory-vms", "stdout"): json.dumps(
                {"MemAvailable": 50000000000, "qemu": {"vault": {"VmRSS": 1, "VmLck": 12884901888}}}
            ),
            ("measure/known-answers", "stdout"): json.dumps(
                {
                    "before": 1,
                    "answers": [
                        {
                            "entry": "deep-moe",
                            "pass": True,
                            "elapsed_s": 70.1,
                            "MemAvailable_after": 2,
                            "instance": {"VmRSS": 3},
                        }
                    ],
                }
            ),
            ("probe/oom", "stdout"): "-- No entries --\n",
        }

        def fetched(label, part="stdout", attempt=None):
            return outputs.get((label, part), "")

        lines = dev.measurements_report(fetched, {}, dev.REPO)
        text = "\n".join(lines)
        disks = 2 * defaults.VM_DISK_GB * 1024**3
        total = (
            disks
            + defaults.VM_BASE_GB * 1024**3
            + vmimage.CLOUD_IMAGE.size
            + dev.manifest_default_bytes()
        )
        self.assertEqual(total, 214340777728)  # the plan's section 6
        self.assertIn(
            f"with the models' 119230212864: {total}, above the preflight's floor of 200000000000 by 14340777728",
            text,
        )
        self.assertIn("step image: 10.5", text)
        self.assertIn("pass 0, no network: 300.0", text)
        self.assertIn("pass 1: 270.0", text)  # the last pass ends at the step's done event
        self.assertIn("first boot of vault until SSH answered by key: 41.0", text)
        self.assertIn("phase 06 as a whole: 1200.0", text)
        self.assertIn("before the VMs (probe/meminfo): 99314253824", text)
        self.assertIn("vault's QEMU: VmRSS 1, VmLck 12884901888", text)
        self.assertIn("T04 11.34 ± 0.05", text)
        self.assertIn("the kernel's out-of-memory lines: run 0", text)
        self.assertFalse(re.search(r"\b10\.10\.10\.", text))


if __name__ == "__main__":
    unittest.main()
