"""Phase 06, KVM and libvirt, against a fake box (no subprocess, no network; an injected clock).

The fake keeps libvirt's networks as the XML it was given, with libvirt's own additions on the
read-back; nft, apt, dpkg and systemctl answer from its state (D62: no machine, no clock).
"""

from __future__ import annotations

import hashlib
import json
import re
import shlex
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from symbiont_install import defaults, engine, kvm, network, vmimage
from symbiont_install.config import parse_config
from symbiont_install.phases.base import run_phase
from symbiont_install.phases.p06_kvm import PACKAGES, KvmPhase
from symbiont_install.templates import render_template
from tests.helpers import (
    CallRecorder,
    DiskUsage,
    FakeClock,
    FakeResponse,
    FakeWeb,
    events,
    phase_context,
    ssh_key_body,
)
from tests.test_config import MINIMAL

WAN = "wan0"
BASE_VALUES = {
    "lan": {"iface": "lan0", "subnet": "192.0.2.0/24"},
    "wan": {"iface": WAN},
    "ssh_port": 22,
    "table": defaults.NFT_TABLE,
    "parts": f"{defaults.NFT_PARTS_DIR}/*.nft",
}
LIBVIRT_TABLES = ["table ip filter", "table ip nat", "table ip mangle", "table ip6 filter"]
# A small stand-in for the pinned cloud image (D77's pin is tested in test_vmimage.py).
CLOUD_BYTES = b"QFI\xfb" + bytes(4092)
SMALL_PIN = vmimage.Image(
    url="https://cloud-images.example.invalid/noble.img",
    local_name="noble-test.img",
    size=len(CLOUD_BYTES),
    sha256=hashlib.sha256(CLOUD_BYTES).hexdigest(),
)
KEY = "example-not-a-secret-engine-key-0123456789"
IMAGE_DPKG = "".join(f"{n}\t1.0-0ubuntu1\tii \n" for n in vmimage.NAMED_IN_IMAGE)


def sim_text(names, removals=()) -> str:
    lines = [f"Inst {n} (1.0-0ubuntu1 Ubuntu:24.04/noble-updates [amd64])" for n in names]
    lines += [f"Remv {n} [1.0]" for n in removals]
    lines.append(
        f"0 upgraded, {len(names)} newly installed, {len(removals)} to remove and 0 not upgraded."
    )
    return "\n".join(lines) + "\n"


class FakeKvmBox(CallRecorder):
    """dpkg-query, apt-get, virt-host-validate, virsh, virt-xml-validate, nft, systemctl."""

    def __init__(self, root: Path) -> None:
        super().__init__()
        self.root = root
        self.installed: set[str] = set()
        self.removals: tuple[str, ...] = ()
        self.validate_lines = [
            "QEMU: Checking for hardware virtualization                                 : PASS",
            "QEMU: Checking if device '/dev/kvm' exists                                 : PASS",
            "QEMU: Checking for secure guest support : WARN (Unknown if this platform has it)",
        ]
        self.libvirt_ok = True
        self.libvirtd_enabled = True
        # name -> {"xml": text, "active": bool, "autostart": bool}
        self.nets: dict[str, dict] = {}
        self.inject_forward = False  # libvirt "gives back" a forward element for the Vault
        self.tables = ["table inet symbiont", *LIBVIRT_TABLES]
        self.lose_table = False
        self.loaded_part: str | None = None
        self.checked: list[str] = []
        # images: path -> {"backing": path or None, "files": {path in the image: text}}
        self.images: dict[str, dict] = {}
        self.image_removals: dict[str, tuple[str, ...]] = {}  # "upgrade" or "install" -> names
        self.guestfs: list[tuple[tuple[str, ...], dict | None]] = []  # argv, env
        self.keygens = 0
        # domains: name -> {"xml": text, "running": bool, "autostart": bool}
        self.doms: dict[str, dict] = {}
        # T06a: how many readings of dominfo a guest still runs after `virsh shutdown`.
        self.shutdown_reads = 0
        self.defined: list[str] = []
        self.ssh_silent: dict[str, int] = {}  # address -> SSH calls without an answer left
        self.cloud_init_exit = 0
        self.machine_ids = {"vault": "1" * 32, "studio": "2" * 32}
        self.uploads: list[tuple[str, str]] = []  # source text, destination
        self.units_enabled: set[str] = set()
        self.units_active: set[str] = set()
        self.analyze = (0, "")
        self.vm_engine: dict[str, dict] | None = None  # None: the right codes

    def add_default_network(self, active: bool = True) -> None:
        self.nets["default"] = {
            "xml": "<network><name>default</name><forward mode='nat'/></network>",
            "active": active,
            "autostart": True,
        }

    def handle(self, argv, kwargs):
        if argv[0] == "dpkg-query":
            names = [a for a in argv[4:]]
            return "".join(f"{n}\t1.0-0ubuntu1\tii \n" for n in names if n in self.installed)
        if argv[:2] == ("apt-get", "-s"):
            wanted = [a for a in argv if a in PACKAGES and a not in self.installed]
            return sim_text(wanted, self.removals)
        if argv[0] == "apt-get":
            self.installed.update(a for a in argv if a in PACKAGES)
            return ""
        if argv[0] == "virt-host-validate":
            return "\n".join(self.validate_lines) + "\n"
        if argv[:3] == kvm.VIRSH:
            return self.virsh(argv[3:])
        if argv[0] == "virt-xml-validate":
            return self.result(argv, 0, f"{argv[1]} validates\n")
        if argv[0] == "nft":
            return self.nft(argv[1:])
        if argv[0] == "systemctl":
            return self.systemctl(argv[1:])
        if argv[0] == "qemu-img":
            return self.qemu_img(argv[1:])
        if argv[0] in ("virt-customize", "virt-cat"):
            return self.guestfs_tool(argv, kwargs.get("env"))
        if argv[0] == "ssh-keygen":
            return self.keygen(argv[1:])
        if argv[0] == "ssh":
            return self.ssh(argv)
        if argv[:2] == ("systemd-analyze", "verify"):
            code, text = self.analyze
            return self.result(argv, code, "", text, ok=(0, 1))
        raise AssertionError(f"unexpected command: {argv}")

    # -- images --

    def qemu_img(self, args):
        if args[0] == "convert":
            Path(args[-1]).write_bytes(Path(args[-2]).read_bytes())
            self.images[args[-1]] = {"backing": None, "files": {}}
            return ""
        if args[0] == "resize":
            return "Image resized.\n"
        if args[0] == "create":
            backing = args[args.index("-b") + 1]
            Path(args[-2]).write_bytes(b"QFI\xfb overlay")
            self.images[args[-2]] = {"backing": backing, "files": {}}
            return ""
        if args[0] == "check":
            return "No errors were found on the image.\n"
        if args[0] == "info":
            path = args[-1]
            known = self.images.get(path) or self.images.get(f"{path}.part") or {}
            info = {"filename": path, "format": "qcow2", "virtual-size": 1}
            if known.get("backing"):
                info["backing-filename"] = known["backing"]
            return json.dumps(info)
        raise AssertionError(f"unexpected qemu-img {args}")

    def guestfs_tool(self, argv, env):
        self.guestfs.append((argv, env))
        target = argv[argv.index("-a") + 1]
        files = self.images[target]["files"]
        if argv[0] == "virt-cat":
            return files[argv[-1]]
        commands = [argv[i + 1] for i, a in enumerate(argv) if a == "--run-command"]
        if any(c.startswith("apt-get -s upgrade") for c in commands):
            removals = self.image_removals.get("upgrade", ())
            files[vmimage.SIM_UPGRADE] = sim_text(["openssl"], removals)
        if any(c.startswith("apt-get -s install") for c in commands):
            removals = self.image_removals.get("install", ())
            files[vmimage.SIM_INSTALL] = sim_text(vmimage.IMAGE_PACKAGES, removals)
        if any("dpkg-query" in c for c in commands):
            files[vmimage.PACKAGE_RECORD] = IMAGE_DPKG
        for i, a in enumerate(argv):
            if a == "--upload":
                source, dest = argv[i + 1].split(":", 1)
                self.uploads.append((Path(source).read_text(encoding="utf-8"), dest))
            if a == "--ssh-inject":
                source = argv[i + 1].split(":file:", 1)[1]
                assert Path(source).read_text().startswith("ssh-ed25519 "), source
        return ""

    def keygen(self, args):
        if args[0] == "-y":
            return Path(args[-1] + ".pub").read_text()
        self.keygens += 1
        path = Path(args[args.index("-f") + 1])
        assert args[args.index("-C") + 1] == "" and args[args.index("-N") + 1] == ""
        path.write_text("example-not-a-secret\n")
        path.chmod(0o600)
        body = ssh_key_body("ssh-ed25519", bytes([self.keygens]) * 32)
        Path(f"{path}.pub").write_text(f"ssh-ed25519 {body}\n")
        return ""

    # -- the VMs over SSH --

    def ssh(self, argv):
        assert "StrictHostKeyChecking=yes" in argv and "BatchMode=yes" in argv, argv
        destination, command = argv[-2], argv[-1]
        address = destination.split("@", 1)[1]
        key = next(m.key for m in kvm.vms().values() if m.address == address)
        machine = kvm.vm(key)
        dom = self.doms.get(machine.domain)
        option = next(a for a in argv if a.startswith("UserKnownHostsFile="))
        known = Path(option.split("=", 1)[1])
        if not dom or not dom["running"]:
            return self.result(argv, 255, "", "ssh: connect to host: No route to host")
        if not known.exists() or not any(
            line.startswith(f"{machine.domain} ") for line in known.read_text().splitlines()
        ):
            return self.result(argv, 255, "", "Host key verification failed.")
        if self.ssh_silent.get(address, 0) > 0:
            self.ssh_silent[address] -= 1
            return self.result(argv, 255, "", "ssh: connect to host: Connection refused")
        answers = {
            "true": "",
            "sudo -n cloud-init status --long": "status: degraded done\nrecoverable_errors: x\n",
            "sudo -n docker compose version --short": "2.40.3\n",
            "pandoc --version": "pandoc 3.1.3\nFeatures: +server +lua\n",
            "python3 --version": "Python 3.12.3\n",
            "systemctl is-active docker": "active\n",
            "cat /etc/machine-id": self.machine_ids[key] + "\n",
        }
        if command.startswith("python3 -I -c "):
            args = shlex.split(command)
            ports = args[5:]
            codes = {port: {"health": 200, "models": 401} for port in ports}
            assert args[4] == machine.gateway
            return json.dumps(self.vm_engine if self.vm_engine is not None else codes)
        if command == "sudo -n cloud-init status --wait":
            return self.result(argv, self.cloud_init_exit, "status: done\n")
        if command.startswith("sudo -n docker version"):
            return "29.1.3 29.1.3\n"
        if command in answers:
            return answers[command]
        raise AssertionError(f"unexpected command inside the VM: {command}")

    # -- libvirt --

    def dumped(self, name: str) -> str:
        """libvirt's read-back: the given XML with a uuid and a bridge MAC of its own."""
        text = self.nets[name]["xml"]
        text = re.sub(r"<!--.*?-->\s*", "", text, flags=re.S)
        text = text.replace(
            f"<name>{name}</name>",
            f"<name>{name}</name>\n  <uuid>00000000-0000-0000-0000-000000000000</uuid>",
        )
        text = text.replace("<forward mode='nat'/>", "<forward mode='nat'><nat/></forward>")
        if self.inject_forward and name == defaults.LIBVIRT_NETWORKS["vault"]:
            text = text.replace("<bridge", "<forward mode='nat'/>\n  <bridge")
        return text

    def virsh(self, args):
        cmd, rest = args[0], list(args[1:])
        if not self.libvirt_ok:
            return self.result(args, 1, "", "error: failed to connect to the hypervisor")
        if cmd == "version":
            return "Compiled against library: libvirt 10.0.0\n"
        if cmd == "net-list":
            return "".join(f"{n}\n" for n in self.nets) + "\n"
        if cmd in (
            "list",
            "define",
            "dumpxml",
            "dominfo",
            "autostart",
            "start",
            "undefine",
            "shutdown",
            "destroy",
        ):
            return self.virsh_domain(cmd, rest)
        name = rest[-1]
        if cmd == "net-define":
            text = Path(name).read_text(encoding="utf-8")
            net = re.search(r"<name>([^<]+)</name>", text).group(1)
            self.nets[net] = {"xml": text, "active": False, "autostart": False}
            return f"Network {net} defined from {name}\n"
        if name not in self.nets:
            return self.result(args, 1, "", f"error: network '{name}' not found")
        net = self.nets[name]
        if cmd == "net-info":
            yes = {True: "yes", False: "no"}
            return (
                f"Name:           {name}\nActive:         {yes[net['active']]}\n"
                f"Persistent:     yes\nAutostart:      {yes[net['autostart']]}\n"
            )
        if cmd == "net-dumpxml":
            return self.dumped(name)
        if cmd == "net-start":
            net["active"] = True
        elif cmd == "net-autostart":
            net["autostart"] = True
        elif cmd == "net-destroy":
            net["active"] = False
        elif cmd == "net-undefine":
            del self.nets[name]
        else:
            raise AssertionError(f"unexpected virsh {cmd}")
        return ""

    def dumped_domain(self, name: str, live: bool) -> str:
        """libvirt's read-back of a domain: memory in KiB, the versioned machine, the chipset's
        own devices, PCI root ports, the interface's live target; comments gone."""
        text = re.sub(r"<!--.*?-->\s*", "", self.doms[name]["xml"], flags=re.S)
        text = re.sub(
            r"<(memory|currentMemory) unit='GiB'>(\d+)<",
            lambda m: f"<{m.group(1)} unit='KiB'>{int(m.group(2)) * 1024**2}<",
            text,
        )
        text = text.replace("machine='q35'", "machine='pc-q35-noble'")
        extra = (
            "<controller type='sata' index='0'/>\n    "
            "<controller type='pci' index='0' model='pcie-root'/>\n    "
            "<input type='mouse' bus='ps2'/>\n    <audio id='1' type='none'/>\n    "
            "<watchdog model='itco' action='reset'/>\n    "
        )
        text = text.replace("<memballoon", extra + "<memballoon")
        if live:
            text = text.replace(
                "<model type='virtio'/>", "<target dev='vnet0'/>\n      <model type='virtio'/>"
            )
        return text

    def virsh_domain(self, cmd, rest):
        if cmd == "list":
            return "".join(f"{n}\n" for n in self.doms) + "\n"
        if cmd == "define":
            text = Path(rest[-1]).read_text(encoding="utf-8")
            name = re.search(r"<name>([^<]+)</name>", text).group(1)
            kept = self.doms.get(name, {})  # libvirt keeps a defined domain's autostart
            self.doms[name] = {
                "xml": text,
                "running": kept.get("running", False),
                "autostart": kept.get("autostart", False),
            }
            self.defined.append(text)
            return f"Domain '{name}' defined from {rest[-1]}\n"
        name = rest[-1]
        if name not in self.doms:
            return self.result(rest, 1, "", f"error: failed to get domain '{name}'")
        dom = self.doms[name]
        if cmd == "dumpxml":
            return self.dumped_domain(name, live="--inactive" not in rest)
        if cmd == "dominfo":
            if dom.get("stopping", 0) > 0:
                dom["stopping"] -= 1
                if dom["stopping"] == 0:
                    dom["running"] = False
            state = "running" if dom["running"] else "shut off"
            auto = "enable" if dom["autostart"] else "disable"
            return f"Name:           {name}\nState:          {state}\nAutostart:      {auto}\n"
        if cmd == "autostart":
            dom["autostart"] = True
        elif cmd == "start":
            dom["running"] = True
        elif cmd == "shutdown":
            dom["stopping"] = self.shutdown_reads
            if self.shutdown_reads <= 0:
                dom["running"] = False
        elif cmd == "undefine":
            del self.doms[name]
        return ""

    # -- nft and systemctl --

    def nft(self, args):
        if args[:2] == ("-c", "-f"):
            self.checked.append(Path(args[2]).read_text(encoding="utf-8"))
            return ""
        if args[0] == "-f":
            part = self.root / kvm.part_path().lstrip("/")
            self.loaded_part = part.read_text(encoding="utf-8") if part.exists() else None
            if self.lose_table:
                self.tables = [t for t in self.tables if t != "table ip nat"]
            return ""
        if args[:2] == ("list", "tables"):
            return "\n".join(self.tables) + "\n"
        if args[:2] == ("list", "chain"):
            first = (
                '\t\tiifname != { "lo", "virbr1", "virbr2" } tcp dport { 8081, 8082, 8083 } '
                "counter packets 0 bytes 0 drop\n"
                if self.loaded_part
                else ""
            )
            return (
                "table inet symbiont {\n\tchain input {\n"
                "\t\ttype filter hook input priority filter; policy drop;\n"
                f"{first}\t\tct state established,related accept\n\t}}\n}}\n"
            )
        raise AssertionError(f"unexpected nft {args}")

    def systemctl(self, args):
        if args[0] == "is-enabled" and args[1] == "libvirtd.service":
            on = self.libvirtd_enabled
            return self.result(args, 0 if on else 1, "enabled\n" if on else "disabled\n")
        if args[:2] == ("enable", "libvirtd.service"):
            self.libvirtd_enabled = True
            return ""
        if args[0] == "is-enabled":
            on = args[1] in self.units_enabled
            return self.result(args, 0 if on else 1, "enabled\n" if on else "disabled\n")
        if args[0] == "is-active":
            on = args[1] in self.units_active
            return self.result(args, 0 if on else 3, "active\n" if on else "inactive\n")
        if args[:2] == ("enable", "--now"):
            self.units_enabled.update(args[2:])
            self.units_active.update(args[2:])
            return ""
        if args[:2] == ("disable", "--now"):
            self.units_enabled.difference_update(args[2:])
            self.units_active.difference_update(args[2:])
            return ""
        if args[0] == "stop":
            self.units_active.difference_update(args[1:])
            return ""
        if args[0] == "daemon-reload":
            return ""
        raise AssertionError(f"unexpected systemctl {args}")


def engine_web(cloud: dict) -> FakeWeb:
    """The cloud image's server and the engine's loopback ports, which check the key."""

    def models(entry):
        ok = entry["headers"].get("Authorization") == f"Bearer {KEY}"
        return FakeResponse(200 if ok else 401, b"{}")

    routes = {SMALL_PIN.url: lambda entry: FakeResponse(200, cloud["bytes"])}
    for role in engine.ROLES.values():
        routes[f"http://127.0.0.1:{role.port}/health"] = lambda entry: FakeResponse(200, b"{}")
        routes[f"http://127.0.0.1:{role.port}/v1/models"] = models
    return FakeWeb(routes)


def config():
    return parse_config(dict(MINIMAL))


class PhaseCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.box = FakeKvmBox(self.root)
        self.clock = FakeClock()
        (self.root / "dev").mkdir(parents=True)
        (self.root / "dev" / "kvm").write_text("")
        etc = self.root / "etc"
        etc.mkdir(parents=True)
        (etc / "nftables.conf").write_text(
            render_template("nftables/nftables.conf.tmpl", BASE_VALUES), encoding="utf-8"
        )
        self.state_dir = self.root / "var" / "lib" / "symbiont"
        self.state_dir.mkdir(parents=True)
        network.write_roles(self.state_dir, network.Roles(lan="lan0", wan=WAN, wan_kind="ethernet"))
        (etc / "machine-id").write_text("0" * 32 + "\n")
        (self.root / defaults.SECRETS_DIR.lstrip("/")).mkdir(parents=True, mode=0o700)
        secrets = self.root / defaults.SECRETS_DIR.lstrip("/")
        (secrets / defaults.ENGINE_KEY_FILE).write_text(engine.render_key(KEY))
        self.served = {"bytes": CLOUD_BYTES}
        self.web = engine_web(self.served)
        self.free = 100 * 1000**3
        pin = mock.patch.object(vmimage, "CLOUD_IMAGE", SMALL_PIN)
        pin.start()
        self.addCleanup(pin.stop)
        # The namespace probe reads processes of a real box; it has tests of its own
        # (test_engine.py, test_engine_bridges.py). Here its verdict is given.
        self.probe = {"ok": True, "accepted": [], "units": [], "namespaces_ok": True}
        probe = mock.patch.object(engine, "probe", side_effect=lambda *a, **k: self.probe)
        self.probe_calls = probe.start()
        self.addCleanup(probe.stop)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def context(self, cfg=None):
        ctx, out = phase_context(
            self.root, self.box, config=cfg or config(), clock=self.clock, urlopen=self.web
        )
        ctx.host.disk_usage = lambda path: DiskUsage(10**15, 0, self.free)
        return ctx, out

    def run_once(self, cfg=None):
        ctx, out = self.context(cfg)
        phase = KvmPhase(ctx)
        ok = run_phase(phase, ctx)
        return ok, events(out), phase

    def checked(self) -> bool:
        ctx, _ = self.context()
        return KvmPhase(ctx).check()

    def image(self, path: str) -> Path:
        return self.root / path.lstrip("/")

    def fetches(self) -> list[dict]:
        return [r for r in self.web.requests if r["url"] == SMALL_PIN.url]

    def failure(self, evs) -> dict:
        failed = [e for e in evs if e["status"] == "failed"]
        self.assertTrue(failed, evs)
        return failed[-1]

    def calls(self, *prefix) -> list[tuple[str, ...]]:
        return self.box.ran(*prefix)


class RunTest(PhaseCase):
    def test_check_run_check_and_a_second_run(self) -> None:
        self.assertFalse(self.checked())
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs)
        running = [e["step"] for e in evs if e["status"] == "running" and e["step"]]
        self.assertEqual(
            list(dict.fromkeys(running)),
            [
                "inputs",
                "packages",
                "kvm",
                "libvirt",
                "default-network",
                "firewall",
                "networks",
                "space",
                "image",
                "base",
                "keypair",
                "disks",
                "domains",
                "boot",
                "sockets",
            ],
        )
        self.assertTrue(self.checked())
        before = len(self.box.calls)
        ok, evs, _ = self.run_once()
        self.assertTrue(ok)
        self.assertEqual(evs[-1]["msg"], "already in place, nothing to do")
        changing = {"net-define", "net-start", "net-autostart", "net-undefine", "net-destroy"}
        changing |= {"define", "start", "autostart", "undefine"}
        later = self.box.calls[before:]
        self.assertFalse([c for c in later if c[:3] == kvm.VIRSH and c[3] in changing])
        self.assertFalse([c for c in later if c[:2] == ("nft", "-f")])
        self.assertFalse([c for c in later if c[0] == "apt-get" and "-y" in c])
        tools = ("virt-customize", "ssh-keygen", "qemu-img")
        self.assertFalse([c for c in later if c[0] in tools and c[1] != "info"])
        self.assertEqual(len(self.fetches()), 1)  # one fetch, in the first run

    def test_the_install_is_without_recommends_and_names_eight_packages(self) -> None:
        ok, _, phase = self.run_once()
        self.assertTrue(ok)
        self.assertEqual(len(PACKAGES), 8)
        self.assertIn("isc-dhcp-client", PACKAGES)  # R3: the appliance's DHCP client
        self.assertIn("dnsmasq-base", PACKAGES)  # R4: only a Recommends of libvirt
        for call in self.calls("apt-get"):
            i = call.index("install")
            self.assertEqual(call[i + 1], "--no-install-recommends", call)
            self.assertEqual(call[i + 2 :], PACKAGES)
        sim = self.calls("apt-get", "-s")
        self.assertEqual(len(sim), 1)
        applied = [c for c in self.calls("apt-get") if "-y" in c]
        self.assertEqual(len(applied), 1)
        self.assertEqual(len(phase.record["packages"]["installed"]), 8)

    def test_a_removal_in_the_simulation_stops_before_anything_is_applied(self) -> None:
        self.box.removals = ("ufw",)
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("would remove", self.failure(evs)["msg"])
        self.assertFalse([c for c in self.calls("apt-get") if "-y" in c])
        self.assertFalse(self.calls(*kvm.VIRSH))

    def test_kvm_not_usable_stops(self) -> None:
        (self.root / "dev" / "kvm").unlink()
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("KVM is not usable", self.failure(evs)["msg"])
        (self.root / "dev" / "kvm").write_text("")
        self.box.validate_lines.append(
            "QEMU: Checking if device '/dev/kvm' is accessible                          : FAIL"
        )
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertEqual(self.failure(evs)["step"], "kvm")
        self.assertFalse(self.calls(*kvm.VIRSH, "net-define"))

    def test_warnings_of_the_host_check_are_reported(self) -> None:
        ok, evs, _ = self.run_once()
        self.assertTrue(ok)
        final = evs[-1]["data"]
        self.assertEqual(len(final["kvm_warnings"]), 1)

    def test_libvirt_that_does_not_answer_stops(self) -> None:
        self.box.libvirt_ok = False
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("libvirt does not start", self.failure(evs)["msg"])

    def test_libvirtd_left_disabled_is_enabled(self) -> None:
        self.box.libvirtd_enabled = False
        ok, evs, _ = self.run_once()
        self.assertTrue(ok)
        self.assertTrue(evs[-1]["data"]["libvirtd_enabled_by_phase"])
        self.assertEqual(
            self.calls("systemctl", "enable", "libvirtd.service"),
            [("systemctl", "enable", "libvirtd.service")],
        )

    def test_the_default_network_present_and_absent(self) -> None:
        self.box.add_default_network(active=True)
        ok, evs, _ = self.run_once()
        self.assertTrue(ok)
        self.assertEqual(evs[-1]["data"]["default_network"], "removed")
        self.assertNotIn("default", self.box.nets)
        self.assertEqual(len(self.calls(*kvm.VIRSH, "net-destroy", "default")), 1)
        self.assertEqual(len(self.calls(*kvm.VIRSH, "net-undefine", "default")), 1)
        # absent: a second run finds it absent and touches nothing of it
        before = len(self.box.calls)
        ok, evs, _ = self.run_once()
        self.assertTrue(ok)
        later = self.box.calls[before:]
        removing = ("net-destroy", "net-undefine")
        self.assertFalse([c for c in later if c[:3] == kvm.VIRSH and c[3] in removing])
        self.assertEqual(evs[-1]["data"]["default_network"], "absent")

    def test_the_include_missing_stops_naming_phase_02(self) -> None:
        values = dict(BASE_VALUES, parts="/elsewhere/*.nft")
        (self.root / "etc" / "nftables.conf").write_text(
            render_template("nftables/nftables.conf.tmpl", values)
        )
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("run phase 02 first", self.failure(evs)["msg"])
        self.assertFalse(self.calls("apt-get"))


class FirewallTest(PhaseCase):
    def test_the_part_is_checked_in_scratch_before_the_base_file_is_loaded(self) -> None:
        ok, _, phase = self.run_once()
        self.assertTrue(ok)
        nft = [c for c in self.box.calls if c[0] == "nft" and c[1] in ("-c", "-f")]
        self.assertEqual([c[1] for c in nft], ["-c", "-f"])
        checked = self.box.checked[0]
        scratch = re.search(r'include "([^"]+)/\*\.nft"', checked).group(1)
        self.assertTrue(scratch.startswith(str(self.root / "run")))
        self.assertFalse(Path(scratch).exists())  # removed afterwards
        self.assertNotIn(kvm.include_line(), checked)
        # the load is a load of the base file, never of the part alone
        self.assertEqual(nft[1], ("nft", "-f", str(self.root / "etc" / "nftables.conf")))
        part = self.root / kvm.part_path().lstrip("/")
        self.assertEqual(part.stat().st_mode & 0o777, 0o644)
        self.assertEqual(self.box.loaded_part, part.read_text())
        self.assertIn(f'oifname "{WAN}"', part.read_text())
        self.assertTrue(phase.record["tables_kept"])

    def test_a_table_lost_by_the_load_stops(self) -> None:
        self.box.lose_table = True
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        failure = self.failure(evs)
        self.assertEqual(failure["step"], "firewall")
        self.assertIn("table ip nat", failure["msg"])
        self.assertFalse(self.calls(*kvm.VIRSH, "net-define"))


class NetworkTest(PhaseCase):
    def test_both_networks_defined_started_and_autostarted(self) -> None:
        ok, evs, _ = self.run_once()
        self.assertTrue(ok)
        for key, machine in kvm.vms().items():
            net = self.box.nets[machine.network]
            self.assertTrue(net["active"] and net["autostart"], key)
            self.assertTrue(all(evs[-1]["data"]["networks"][key].values()), key)
        validated = self.calls("virt-xml-validate")
        self.assertEqual([c[2] for c in validated], ["network", "network", "domain", "domain"])
        # the Vault's network is defined and judged before the Studio's
        defined = [c[-1] for c in self.calls(*kvm.VIRSH, "net-define")]
        self.assertTrue(defined[0].endswith(f"{defaults.LIBVIRT_NETWORKS['vault']}.xml"))

    def test_the_guard_refuses_a_forward_element_before_anything_is_defined(self) -> None:
        real = kvm.render_template

        def with_forward(template, values, **kw):
            text = real(template, values, **kw)
            if template == "libvirt/network-vault.xml.tmpl":
                text = text.replace("<bridge", "<forward mode='nat'/>\n  <bridge")
            return text

        with mock.patch.object(kvm, "render_template", with_forward):
            ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        failure = self.failure(evs)
        self.assertIn("forward element", failure["msg"])
        self.assertIn("nothing was defined", failure["msg"])
        self.assertFalse(self.calls(*kvm.VIRSH, "net-define"))
        self.assertFalse(self.calls(*kvm.VIRSH, "net-start"))

    def test_the_guard_refuses_a_forward_element_in_the_read_back(self) -> None:
        self.box.inject_forward = True
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("forward element", self.failure(evs)["msg"])
        vault = defaults.LIBVIRT_NETWORKS["vault"]
        self.assertEqual(
            self.calls(*kvm.VIRSH, "net-undefine", vault), [(*kvm.VIRSH, "net-undefine", vault)]
        )
        self.assertFalse(self.calls(*kvm.VIRSH, "net-start"))
        self.assertNotIn(vault, self.box.nets)

    def test_check_refuses_a_vault_network_that_gained_a_forward_element(self) -> None:
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs)
        self.assertTrue(self.checked())
        self.box.inject_forward = True
        self.assertFalse(self.checked())

    def test_a_config_with_another_lan_subnet_changes_no_network(self) -> None:
        # No config key sets a VM subnet (the schema does not change); lan_subnet is the one the
        # config can change, and the Vault's network stays without a forward element.
        cfg = parse_config(dict(MINIMAL, lan_subnet="198.51.100.0/24"))
        ok, evs, _ = self.run_once(cfg)
        self.assertTrue(ok, evs)
        vault = self.box.nets[defaults.LIBVIRT_NETWORKS["vault"]]["xml"]
        self.assertEqual(vault, kvm.render_network(kvm.vm("vault")))
        self.assertNotIn("forward", vault)

    def test_a_network_defined_otherwise_stops(self) -> None:
        studio = kvm.vm("studio")
        self.box.nets[studio.network] = {
            "xml": kvm.render_network(studio).replace(studio.mac, "00:00:5e:00:53:09"),
            "active": True,
            "autostart": True,
        }
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("reservation_matches", self.failure(evs)["msg"])
        self.assertIn(studio.network, self.box.nets)  # never undefined: it was not ours

    def test_the_rendered_files_never_name_a_literal_address(self) -> None:
        ok, _, _ = self.run_once()
        self.assertTrue(ok)
        for call in self.calls(*kvm.VIRSH):
            self.assertFalse(any(re.search(r"\d+\.\d+\.\d+\.\d+", a) for a in call), call)


class ImageTest(PhaseCase):
    def test_the_image_is_fetched_once_checked_and_kept(self) -> None:
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs)
        data = evs[-1]["data"]
        self.assertTrue(data["image_fetched"])
        self.assertEqual(data["fetched_bytes"], len(CLOUD_BYTES))
        cloud = self.image(vmimage.cloud_path())
        self.assertEqual(cloud.read_bytes(), CLOUD_BYTES)
        self.assertEqual(cloud.stat().st_mode & 0o777, 0o644)
        image_dir = self.image(defaults.VM_IMAGE_DIR)
        self.assertEqual(image_dir.stat().st_mode & 0o777, 0o711)  # R6a
        record = vmimage.read_record(self.state_dir)
        self.assertEqual(record["cloud_image"]["sha256"], SMALL_PIN.sha256)
        # a later run with the base gone builds again from the kept file: no fetch
        self.image(vmimage.base_path()).unlink()
        for machine in kvm.vms().values():
            self.image(vmimage.disk_path(machine.domain)).unlink()
            del self.box.doms[machine.domain]
        record["disks"] = {}
        vmimage.write_record(self.state_dir, record)
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs)
        self.assertEqual(len(self.fetches()), 1)
        self.assertFalse(evs[-1]["data"]["image_fetched"])

    def test_an_image_of_another_size_is_removed_and_stops(self) -> None:
        self.served["bytes"] = CLOUD_BYTES + b"x"
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        failure = self.failure(evs)
        self.assertEqual(failure["step"], "image")
        self.assertIn("D77", failure["msg"])
        self.assertFalse(self.image(vmimage.cloud_path()).exists())
        self.assertFalse(self.image(vmimage.cloud_path() + ".part").exists())
        self.assertFalse(self.calls("qemu-img"))

    def test_an_image_with_another_sha256_is_removed_and_stops(self) -> None:
        self.served["bytes"] = b"QFI\xfa" + CLOUD_BYTES[4:]
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("sha256", self.failure(evs)["msg"])
        self.assertFalse(self.image(vmimage.cloud_path()).exists())
        self.assertFalse(self.calls("qemu-img"))

    def test_a_kept_file_that_differs_is_replaced(self) -> None:
        cloud = self.image(vmimage.cloud_path())
        cloud.parent.mkdir(parents=True)
        cloud.write_bytes(b"\0" * len(CLOUD_BYTES))
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs)
        self.assertEqual(cloud.read_bytes(), CLOUD_BYTES)

    def test_too_little_space_stops_before_a_byte_is_fetched(self) -> None:
        self.free = SMALL_PIN.size
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertEqual(self.failure(evs)["step"], "space")
        self.assertEqual(self.fetches(), [])


class BaseTest(PhaseCase):
    def guestfs_argv(self) -> list[tuple[str, ...]]:
        return [argv for argv, _env in self.box.guestfs]

    def test_the_build_in_order_grown_in_place(self) -> None:
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs)
        part = str(self.image(vmimage.part(vmimage.base_path())))
        build = [
            c
            for c in self.box.calls
            if c[0] in ("qemu-img", "virt-customize", "virt-cat") and part in c
        ]
        kinds = []
        for c in build:
            if c[0] == "qemu-img":
                kinds.append(f"qemu-img {c[1]}")
            elif c[0] == "virt-cat":
                kinds.append(f"cat {Path(c[-1]).name}")
            else:
                kinds.append("pass " + ("no-network" if "--no-network" in c else "network"))
        self.assertEqual(
            kinds,
            [
                "qemu-img convert",
                "qemu-img resize",
                "pass no-network",
                "pass network",
                "cat sim-upgrade.txt",
                "pass network",
                "cat sim-install.txt",
                "pass network",
                "cat packages.txt",
                "qemu-img check",
            ],
        )
        self.assertFalse(self.calls("virt-resize"))  # R1
        pass0 = build[2]
        commands = [pass0[i + 1] for i, a in enumerate(pass0) if a == "--run-command"]
        self.assertEqual(commands, ["growpart /dev/sda 1", "resize2fs /dev/sda1"])
        self.assertEqual(build[1][-1], f"{defaults.VM_BASE_GB}G")
        for _argv, env in self.box.guestfs:
            self.assertEqual(env, {"LIBGUESTFS_BACKEND": "direct"})
        base = self.image(vmimage.base_path())
        self.assertTrue(base.is_file())
        self.assertFalse(Path(part).exists())
        record = vmimage.read_record(self.state_dir)["base"]
        self.assertEqual(record["inode"], base.stat().st_ino)
        self.assertEqual(record["simulations"]["install"], {"upgraded": 0, "new": 4})
        named = evs[-1]["data"]["image"]["named"]
        self.assertEqual(set(vmimage.IMAGE_PACKAGES) - set(named), set())

    def removal_stops(self, which: str, passes: int) -> None:
        self.box.image_removals = {which: ("cloud-init",)}
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        failure = self.failure(evs)
        self.assertEqual(failure["step"], "base")
        self.assertIn(f"{which} simulation would remove cloud-init", failure["msg"])
        customize = [a for a in self.guestfs_argv() if a[0] == "virt-customize"]
        self.assertEqual(len(customize), passes)  # nothing after the simulation was applied
        self.assertFalse(self.image(vmimage.base_path()).exists())

    def test_a_removal_in_the_images_upgrade_simulation_stops(self) -> None:
        self.removal_stops("upgrade", 2)

    def test_a_removal_in_the_images_install_simulation_stops(self) -> None:
        self.removal_stops("install", 3)

    def test_a_partial_base_is_built_again(self) -> None:
        part = self.image(vmimage.part(vmimage.base_path()))
        part.parent.mkdir(parents=True)
        part.write_bytes(b"left by a cut")
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs)
        self.assertTrue(evs[-1]["data"]["base_built"])
        self.assertFalse(part.exists())
        self.assertTrue(self.image(vmimage.base_path()).is_file())

    def test_a_base_of_other_inputs_under_disks_stops(self) -> None:
        ok, _, _ = self.run_once()
        self.assertTrue(ok)
        record = vmimage.read_record(self.state_dir)
        record["base"]["inputs"] = "other"
        vmimage.write_record(self.state_dir, record)
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        failure = self.failure(evs)
        self.assertEqual(failure["step"], "base")
        self.assertIn("a question to the thread", failure["msg"])
        self.assertTrue(self.image(vmimage.base_path()).exists())


class VmTest(PhaseCase):
    def test_the_disks_the_known_host_keys_and_the_domains(self) -> None:
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs)
        known = vmimage.known_hosts(self.state_dir).read_text().splitlines()
        self.assertEqual(
            [line.split()[0] for line in known], [m.domain for m in kvm.vms().values()]
        )
        for machine in kvm.vms().values():
            disk = self.image(vmimage.disk_path(machine.domain))
            self.assertEqual(disk.stat().st_mode & 0o777, 0o600)
            create = [c for c in self.calls("qemu-img", "create") if c[-2] == f"{disk}.part"][0]
            self.assertEqual(create[create.index("-b") + 1], str(self.image(vmimage.base_path())))
            self.assertEqual(create[-1], f"{defaults.VM_DISK_GB}G")
            dom = self.box.doms[machine.domain]
            self.assertTrue(dom["running"] and dom["autostart"])
            verdicts = evs[-1]["data"]["domains"][machine.key]
            self.assertTrue(all(verdicts.values()), verdicts)
        # the disk passes: no network, the seed, the host key, the login key, the empty id last
        disk_passes = [a for a in self.box.guestfs if "--hostname" in a[0]]
        self.assertEqual(len(disk_passes), 2)
        for argv, _env in disk_passes:
            self.assertIn("--no-network", argv)
            self.assertEqual(argv[-2:], ("--truncate", "/etc/machine-id"))
        seeds = {dest for _text, dest in self.box.uploads if dest.startswith(vmimage.SEED_DIR)}
        self.assertEqual(seeds, {f"{vmimage.SEED_DIR}/{n}" for n in vmimage.SEED_FILES})
        # the private host keys left the host's scratch with it
        self.assertEqual(list((self.root / "run").iterdir()), [])
        self.assertEqual(evs[-1]["data"]["login_key"], "created")
        self.assertTrue(evs[-1]["data"]["machine_ids_distinct"])
        self.assertEqual(evs[-1]["data"]["vms"]["vault"]["pandoc"], "pandoc 3.1.3")

    def test_network_only_in_the_base_passes_and_before_any_disk(self) -> None:
        ok, _, _ = self.run_once()
        self.assertTrue(ok)
        order = [
            c
            for c in self.box.calls
            if c[0] in ("virt-customize",) or c[:2] == ("qemu-img", "create")
        ]
        networked = [i for i, c in enumerate(order) if "--network" in c]
        first_disk = next(i for i, c in enumerate(order) if c[:2] == ("qemu-img", "create"))
        self.assertEqual(len(networked), 3)
        self.assertTrue(all(i < first_disk for i in networked))

    def test_the_login_key_is_kept_on_a_second_run(self) -> None:
        ok, _, _ = self.run_once()
        self.assertTrue(ok)
        key = self.image(vmimage.login_key())
        before = key.stat()
        record = vmimage.read_record(self.state_dir)
        record["verified"] = False  # a verify that failed: the phase runs again
        vmimage.write_record(self.state_dir, record)
        keygens = self.box.keygens
        calls = len(self.box.calls)
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs)
        self.assertEqual(self.box.keygens, keygens)
        self.assertEqual(
            (key.stat().st_ino, key.stat().st_mtime_ns), (before.st_ino, before.st_mtime_ns)
        )
        self.assertEqual(evs[-1]["data"]["login_key"], "kept")
        # a domain already defined and running is neither defined again nor restarted
        later = self.box.calls[calls:]
        self.assertFalse(
            [c for c in later if c[:4] in ((*kvm.VIRSH, "define"), (*kvm.VIRSH, "start"))]
        )
        self.assertEqual(evs[-1]["data"]["domains_started"], [])

    def test_the_wait_for_ssh_runs_out(self) -> None:
        vault = kvm.vm("vault")
        self.box.ssh_silent[vault.address] = 10**6
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        failure = self.failure(evs)
        self.assertEqual(failure["step"], "boot")
        self.assertIn(vault.domain, failure["msg"])
        self.assertIn("serial log", failure["msg"])
        self.assertGreaterEqual(sum(self.clock.slept), defaults.VM_BOOT_TIMEOUT_S)

    def test_a_late_answer_is_waited_for_and_timed(self) -> None:
        self.box.ssh_silent[kvm.vm("studio").address] = 3
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs)
        self.assertEqual(evs[-1]["data"]["boot_seconds"]["studio"], 15.0)

    def test_cloud_init_exit_2_is_accepted_and_reported(self) -> None:
        self.box.cloud_init_exit = 2
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs)
        status = evs[-1]["data"]["cloud_init"]["vault"]
        self.assertEqual(status["exit"], 2)
        self.assertIn("status: degraded done", status["long"])

    def test_a_second_interface_is_refused_before_define(self) -> None:
        real = kvm.render_template

        def two_nics(template, values, **kw):
            text = real(template, values, **kw)
            if template == "libvirt/domain.xml.tmpl":
                text = text.replace(
                    "<controller type='usb'",
                    "<interface type='network'><source network='other'/></interface>\n"
                    "    <controller type='usb'",
                )
            return text

        with mock.patch.object(kvm, "render_template", two_nics):
            ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("network interfaces, not one", self.failure(evs)["msg"])
        self.assertFalse(self.calls(*kvm.VIRSH, "define"))

    def test_a_hardening_element_lost_on_the_read_back_stops_and_undefines(self) -> None:
        real = self.box.dumped_domain

        def ballooned(name, live):
            return real(name, live).replace(
                "<memballoon model='none'/>", "<memballoon model='virtio'/>"
            )

        self.box.dumped_domain = ballooned
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        failure = self.failure(evs)
        self.assertIn("no_memballoon", failure["msg"])
        self.assertIn("no hardening element is dropped", failure["msg"])
        self.assertEqual(self.box.doms, {})
        self.assertFalse(self.calls(*kvm.VIRSH, "start"))

    def test_machine_ids_shared_by_the_vms_fail_the_verify(self) -> None:
        self.box.machine_ids["studio"] = self.box.machine_ids["vault"]
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("machine ids", self.failure(evs)["msg"])
        self.assertIsNot(vmimage.read_record(self.state_dir).get("verified"), True)


class SocketsTest(PhaseCase):
    def bridge_sockets(self, roles=("chat", "embed", "rerank")) -> set[str]:
        return {
            f"{defaults.ENGINE_BRIDGE_PROXIES[k][r]}.socket" for k in kvm.INSTANCES for r in roles
        }

    def test_the_bridge_sockets_are_verified_installed_and_started(self) -> None:
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs)
        verify = self.calls("systemd-analyze", "verify")
        self.assertEqual(len(verify), 1)
        self.assertEqual(len(verify[0]) - 3, 12)
        self.assertTrue(all(a.startswith(str(self.root / "run")) for a in verify[0][3:]))
        sockets = self.bridge_sockets()
        self.assertEqual(self.box.units_enabled, sockets)
        self.assertEqual(self.box.units_active, sockets)
        for path in kvm.all_bridge_units():
            self.assertTrue(self.image(path).is_file(), path)
        # no unit of phase 04 is written, started or stopped
        names = {Path(p).name for p in kvm.all_bridge_units()}
        for call in self.calls("systemctl"):
            for unit in call[2:]:
                if unit.endswith((".socket", ".service")) and unit != "libvirtd.service":
                    self.assertIn(unit, names, call)
        data = evs[-1]["data"]
        self.assertEqual(data["roles"], ["chat", "embed", "rerank"])
        for key in kvm.INSTANCES:
            self.assertEqual(
                data["engine_from_vms"][key],
                {str(p): {"health": 200, "models": 401} for p in kvm.ENGINE_PORTS},
            )
        self.assertEqual(
            data["key_codes"]["chat"], {"health": 200, "no_key": 401, "wrong_key": 401, "key": 200}
        )
        self.assertNotIn(KEY, json.dumps(evs))
        self.assertTrue(self.probe_calls.called)

    def test_a_rejection_of_systemd_analyze_installs_nothing(self) -> None:
        name = f"{defaults.ENGINE_BRIDGE_PROXIES['vault']['chat']}.socket"
        self.box.analyze = (1, f"{name}:5: Unknown key name 'FreeBnd' in section 'Socket'")
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertEqual(self.failure(evs)["step"], "sockets")
        self.assertFalse(any(self.image(p).exists() for p in kvm.all_bridge_units()))
        self.assertEqual(self.box.units_enabled, set())

    def test_unselected_roles_get_no_units_and_lose_old_ones(self) -> None:
        ok, _, _ = self.run_once()
        self.assertTrue(ok)
        cfg = parse_config(dict(MINIMAL, models=["fast", "deep"]))
        ok, evs, _ = self.run_once(cfg)
        self.assertTrue(ok, evs)
        self.assertEqual(self.box.units_enabled, self.bridge_sockets(("chat",)))
        disabled = self.calls("systemctl", "disable", "--now")
        self.assertEqual(len(disabled), 1)
        for key in kvm.INSTANCES:
            for role in ("embed", "rerank"):
                for name in kvm.bridge_unit_names(key, role):
                    self.assertIn(name, disabled[0])
                    self.assertFalse(self.image(engine.unit_path(name)).exists())

    def test_check_needs_every_bridge_socket_active(self) -> None:
        ok, _, _ = self.run_once()
        self.assertTrue(ok)
        self.assertTrue(self.checked())
        self.box.units_active.discard(
            f"{defaults.ENGINE_BRIDGE_PROXIES['studio']['rerank']}.socket"
        )
        self.assertFalse(self.checked())

    def test_an_engine_port_that_answers_otherwise_inside_a_vm_fails(self) -> None:
        self.box.vm_engine = {"8081": {"health": 200, "models": 200}}
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("/v1/models 401 without the key", self.failure(evs)["msg"])

    def test_a_port_reachable_beside_the_proxy_fails_the_verify(self) -> None:
        self.probe = {
            "ok": False,
            "accepted": [{"unit": "symbiont-llm.service", "port": 8081, "scope": "lan"}],
        }
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("other than through a proxy socket", self.failure(evs)["msg"])
        self.assertIsNot(vmimage.read_record(self.state_dir).get("verified"), True)


if __name__ == "__main__":
    unittest.main()


class ResizeTest(PhaseCase):
    """T06a, the plan's 4.7 (D106, D107): a changed vm_ram_gb shuts the guest down, defines it
    again with only the memory changed and starts it; any other difference still fails."""

    def lowered(self):
        return parse_config(dict(MINIMAL, vm_ram_gb=10))

    def resize(self, *, wait=None, measured=None):
        # the domains as T06 left them, at 12 GiB (the default is D112's since T06a)
        ok, evs, _ = self.run_once(parse_config(dict(MINIMAL, vm_ram_gb=12)))
        self.assertTrue(ok, evs[-1])
        ctx, out = self.context(self.lowered())
        real_emit = ctx.emitter.emit

        def marking_emit(phase, step, status, **kw):
            self.box.calls.append(("EVENT", step or "", status, kw.get("msg", "")))
            return real_emit(phase, step, status, **kw)

        ctx.emitter.emit = marking_emit
        if wait is not None:
            ctx.host.wait = wait
        with mock.patch.object(defaults, "VM_SHUTDOWN_MEASURED_S", measured):
            ok = run_phase(KvmPhase(ctx), ctx)
        return ok, events(out)

    def test_a_changed_memory_is_shut_down_defined_again_and_started(self) -> None:
        ok, evs = self.resize()
        self.assertTrue(ok, evs[-1])
        for key, machine in kvm.vms().items():
            with self.subTest(key=key):
                dom = self.box.doms[machine.domain]
                self.assertTrue(dom["running"] and dom["autostart"])
                self.assertEqual(
                    kvm.memory_gib(self.box.dumped_domain(machine.domain, live=False)), 10
                )
                self.assertTrue(all(evs[-1]["data"]["domains"][key].values()))
        resized = evs[-1]["data"]["domains_resized"]
        self.assertEqual(
            [(r["instance"], r["memory_before_gib"], r["memory_after_gib"]) for r in resized],
            [("vault", 12, 10), ("studio", 12, 10)],
        )
        self.assertEqual(len(self.calls(*kvm.VIRSH, "shutdown")), 2)
        self.assertEqual(self.calls(*kvm.VIRSH, "undefine"), [])
        # a further run finds it in place
        ctx, _ = self.context(self.lowered())
        self.assertTrue(KvmPhase(ctx).check())

    def test_the_report_comes_before_the_first_command_that_changes_the_domain(self) -> None:
        ok, _ = self.resize()
        self.assertTrue(ok)
        calls = self.box.calls
        for machine in kvm.vms().values():
            report = next(
                i
                for i, c in enumerate(calls)
                if c[0] == "EVENT"
                and machine.domain not in c[3]
                and "the VM restarts" in c[3]
                and ("Vault" in c[3] if machine.key == "vault" else "Studio" in c[3])
            )
            shutdown = next(i for i, c in enumerate(calls) if c[-2:] == ("acpi", machine.domain))
            self.assertLess(report, shutdown)
            self.assertIn("from 12 GiB to 10 GiB", calls[report][3])
            self.assertIn("what its stack is working on now ends with it", calls[report][3])

    def test_only_the_memory_changes_and_the_vault_keeps_its_one_interface(self) -> None:
        ok, _ = self.resize()
        self.assertTrue(ok)
        machine = kvm.vm("vault")
        redefined = [t for t in self.box.defined if "symbiont-vault" in t][-1]
        kvm.refuse_other_networks(redefined, machine)  # one interface, on its own network
        root = kvm.parse_xml(redefined)
        self.assertEqual(root.find("memory").text, str(10 * 1024**2))
        self.assertEqual(root.find("currentMemory").text, str(10 * 1024**2))
        self.assertIsNotNone(root.find("memoryBacking/locked"))
        self.assertNotIn("forward", redefined)

    def test_a_slow_guest_is_reported_as_running_and_never_forced_off(self) -> None:
        self.box.shutdown_reads = 3
        periods = {"n": 0}

        def slow_wait(event, seconds):
            periods["n"] += 1
            if periods["n"] <= 2:
                self.clock.now += seconds
                return False
            return event.wait(10)

        ok, evs = self.resize(wait=slow_wait, measured=42.0)
        self.assertTrue(ok, evs[-1])
        reports = [e for e in evs if e["step"] == "domains" and "still working" in e["msg"]]
        self.assertEqual(len(reports), 2)
        self.assertEqual(reports[0]["data"]["measured_s"], 42.0)
        self.assertIn("the shutdown of symbiont-vault", reports[0]["msg"])
        self.assertEqual(self.calls(*kvm.VIRSH, "destroy"), [])

    def test_without_a_measured_duration_the_event_says_so(self) -> None:
        ok, evs = self.resize(measured=None)
        self.assertTrue(ok)
        self.assertTrue(
            any(
                "no record holds a measured duration" in e["msg"]
                for e in evs
                if e["step"] == "domains"
            )
        )

    def test_another_difference_beside_the_memory_still_fails(self) -> None:
        ok, evs, _ = self.run_once()
        self.assertTrue(ok)
        real = self.box.dumped_domain
        self.box.dumped_domain = lambda name, live: real(name, live).replace(
            "<memballoon model='none'/>", "<memballoon model='virtio'/>"
        )
        ok, evs, _ = self.run_once(self.lowered())
        self.assertFalse(ok)
        failure = self.failure(evs)
        self.assertIn("memory_from_config", failure["msg"])
        self.assertIn("no_memballoon", failure["msg"])
        self.assertEqual(self.calls(*kvm.VIRSH, "shutdown"), [])

    def test_a_failed_read_back_defines_the_old_definition_again(self) -> None:
        ok, _, _ = self.run_once(parse_config(dict(MINIMAL, vm_ram_gb=12)))  # as T06 left them
        self.assertTrue(ok)
        real = self.box.dumped_domain

        def unlocked(name, live):
            text = real(name, live)
            return re.sub(r"<locked\s*/>", "", text) if ">10485760</memory>" in text else text

        self.box.dumped_domain = unlocked
        starts = len(self.calls(*kvm.VIRSH, "start"))
        ok, evs, _ = self.run_once(self.lowered())
        self.assertFalse(ok)
        failure = self.failure(evs)
        self.assertIn("memory_locked", failure["msg"])
        self.assertIn("defined again", failure["msg"])
        vault = [t for t in self.box.defined if "symbiont-vault" in t]
        self.assertEqual(kvm.memory_gib(vault[-1]), 12)  # the definition before, again
        self.assertEqual(len(self.calls(*kvm.VIRSH, "start")), starts)
        self.assertFalse(self.box.doms["symbiont-vault"]["running"])
