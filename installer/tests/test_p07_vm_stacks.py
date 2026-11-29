"""Phase 07 against a fake box: two VMs behind SSH and scp, openssl, Open WebUI behind nginx.

No network, no Docker daemon, no SSH (spec §12): every command goes through the fake runner, and
the web through a fake opener. Made-up values come from the documentation ranges (D84); made-up
secrets are plain words.
"""

from __future__ import annotations

import base64
import hashlib
import json
import shlex
import tempfile
import unittest
from pathlib import Path

from symbiont_install import defaults, engine, files, stacks, vmimage
from symbiont_install.config import parse_config
from symbiont_install.phases.base import run_phase
from symbiont_install.phases.p07_vm_stacks import VmStacksPhase, parse_inspect, read_token
from tests.helpers import CallRecorder, FakeResponse, FakeWeb, events, phase_context
from tests.test_config import MINIMAL

KEY = "exampleexampleexampleexampleengine"
ALPHABET = "./0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
SERVICES = {
    "vault": ("nginx", "open-webui", "docling"),
    "studio": ("nginx", "open-webui", "docling", "searxng", "valkey"),
}


def fake_crypt(password: str, salt: str) -> str:
    digest = hashlib.sha512((salt + password).encode()).digest() * 2
    return f"$6${salt}$" + "".join(ALPHABET[b % 64] for b in digest[:86])


class Vm:
    def __init__(self, key: str, machine) -> None:
        self.key = key
        self.machine = machine
        self.images: dict[str, dict] = {}  # id -> {"names": set, "whole": bool}
        self.archives: dict[str, bytes] = {}
        self.files: dict[str, dict] = {}
        self.containers: dict[str, dict] = {}  # service -> container
        self.checks: set[str] = set()  # wholeness-test containers by name
        self.free = 30 * 1000**3
        self.store = "containerd"
        self.events: list[str] = []

    def by_ref(self, ref: str) -> str | None:
        if ref in self.images:
            return ref
        for image_id, image in self.images.items():
            if ref in image["names"]:
                return image_id
        return None


class StackBox(CallRecorder):
    def __init__(self, root: Path) -> None:
        super().__init__()
        self.root = root
        machines = stacks.instances()
        self.vms = {k: Vm(k, i.vm) for k, i in machines.items()}
        self.by_address = {v.machine.address: v for v in self.vms.values()}
        self.password: str | None = None
        self.users: dict[str, set] = {"vault": set(), "studio": set()}
        self.load_fail: dict[str, list] = {}  # pin name -> list of "error" or "exit1" to apply
        self.damaged: set[str] = set()  # pin names whose load leaves an image that is not whole
        self.archive_bytes: dict[str, bytes] = {}
        self.corrupt_leg: str | None = None  # "host" or "vault"
        self.openssl = True
        self.settings_calls: list = []
        self.settings_false: dict[str, list] = {}
        # D92: a profile's function-calling mode as the box holds it; absent = as the phase wants
        self.modes: dict[str, dict[str, str | None]] = {"vault": {}, "studio": {}}
        self.retrieval_written: set[str] = set()

    # -- the parts of a command line --

    def vm_of(self, argv) -> Vm:
        target = argv[-2] if argv[0] == "ssh" else None
        return self.by_address[target.split("@", 1)[1]]

    def handle(self, argv, kwargs):
        if argv[0] == "openssl":
            if not self.openssl:
                return self.result(argv, 127, "", "not found")
            salt = argv[argv.index("-salt") + 1]
            return fake_crypt(kwargs["input_text"].rstrip("\n"), salt) + "\n"
        if argv[0] == "scp":
            return self.scp(argv)
        if argv[0] == "ssh":
            return self.ssh(self.vm_of(argv), argv[-1], kwargs.get("input_text"), argv)
        raise NotImplementedError(argv)

    def scp(self, argv):
        source, target = argv[-2], argv[-1]
        if "@" in source:
            vm = self.by_address[source.split("@", 1)[1].split(":", 1)[0]]
            data = vm.archives[source.split(":", 1)[1]]
            if self.corrupt_leg == "host":
                data = data + b"x"
            Path(target).write_bytes(data)
        else:
            vm = self.by_address[target.split("@", 1)[1].split(":", 1)[0]]
            data = Path(source).read_bytes()
            if self.corrupt_leg == "vault":
                data = data + b"y"
            vm.archives[target.split(":", 1)[1]] = data
        return ""

    def ssh(self, vm: Vm, command: str, stdin: str | None, argv):
        if command == stacks.vm_helper_command():
            return self.helper(vm, json.loads(stdin)["data"])
        if command == stacks.webui_command():
            return self.webui(vm, json.loads(stdin)["data"])
        words = shlex.split(command)
        if words[:2] == ["sh", "-c"]:
            inner = words[2]
            if inner.startswith("install -d"):
                return ""
            if "ps -a -q" in inner:
                return self.inspect(vm)
            raise NotImplementedError(inner)
        if words[:4] == ["sudo", "-n", "sh", "-c"] and words[4].startswith("rm -f "):
            vm.archives.clear()
            return ""
        if words[:2] == ["sudo", "-n"]:
            words = words[2:]
        if words[:2] == ["docker", "info"]:
            driver = (
                [["driver-type", "io.containerd.snapshotter.v1"]]
                if vm.store == "containerd"
                else [["Backing Filesystem", "extfs"]]
            )
            return json.dumps({"ServerVersion": "29.1.3", "DriverStatus": driver})
        if words[0] == "df":
            return f"Avail\n{vm.free}\n"
        if words[:3] == ["docker", "image", "inspect"]:
            found = vm.by_ref(words[-1])
            return found + "\n" if found else self.result(argv, 1, "", "No such image")
        if words[:2] == ["docker", "pull"]:
            if vm.key == "vault":
                raise AssertionError("the Vault was asked to pull")
            pin = next(p for p in stacks.PINS.values() if p.ref == words[2])
            vm.images[pin.digest] = {"names": {pin.ref}, "whole": True}
            vm.events.append("pull")
            return ""
        if words[:2] == ["docker", "save"]:
            pin = next(p for p in stacks.PINS.values() if p.ref == words[-1])
            vm.archives[words[3]] = self.archive_bytes.setdefault(
                pin.name, b"archive " + pin.name.encode()
            )
            vm.events.append("save")
            return ""
        if words[0] in ("chown", "chmod"):
            return ""
        if words[0] == "sha256sum":
            return hashlib.sha256(vm.archives[words[1]]).hexdigest() + "  " + words[1] + "\n"
        if words[:2] == ["rm", "-f"]:
            vm.archives.pop(words[2], None)
            return ""
        if words[:2] == ["docker", "load"]:
            data = vm.archives[words[3]]
            pin = next(p for p in stacks.PINS.values() if data == b"archive " + p.name.encode())
            todo = self.load_fail.get(pin.name, [])
            vm.events.append("load")
            if todo and todo[0] == "exit1":
                todo.pop(0)
                return self.result(argv, 1, "", "unexpected EOF")
            whole = pin.name not in self.damaged
            vm.images[pin.digest] = {"names": set(), "whole": whole}
            out = f"Loaded image ID: {pin.digest}\n"
            if todo and todo[0] == "error":
                todo.pop(0)
                vm.images[pin.digest]["whole"] = False
                out += "Error unpacking image: failed to extract layer\n"
            return out
        if words[:3] == ["docker", "rm", "-f"]:
            if words[3] in vm.checks:
                vm.checks.discard(words[3])
                return ""
            return self.result(
                argv, 1, "", f"Error response from daemon: No such container: {words[3]}"
            )
        if words[:2] == ["docker", "create"]:
            name, image = words[words.index("--name") + 1], words[-1]
            if name in vm.checks:
                return self.result(argv, 1, "", "Conflict. The container name is already in use")
            img = vm.images.get(image)
            if img is None or not img["whole"]:
                return self.result(argv, 1, "", "failed to extract layer")
            vm.checks.add(name)
            return "created\n"
        if words[:4] == ["docker", "image", "rm", "-f"]:
            if any(
                c["image"] == words[4] and c["status"] == "running" for c in vm.containers.values()
            ):
                return self.result(
                    argv, 1, "", "cannot be forced - image is being used by running container"
                )
            vm.images.pop(words[4], None)
            return ""
        if words[:2] == ["docker", "tag"]:
            pin = next(p for p in stacks.PINS.values() if p.local_tag == words[3])
            vm.images[words[2]]["names"].add(pin.ref)
            vm.events.append("tag")
            return ""
        if words[:2] == ["docker", "compose"]:
            return self.compose(vm, words)
        raise NotImplementedError(command)

    def helper(self, vm: Vm, data: dict) -> str:
        out = {}
        for d in data.get("dirs", []):
            out[d["path"]] = "same"
        for f in data["files"]:
            have = vm.files.get(f["path"])
            same = have is not None and have == f
            if not same and data["mode"] == "write":
                vm.files[f["path"]] = dict(f)
                out[f["path"]] = "written"
            else:
                out[f["path"]] = "same" if same else "differs"
        return json.dumps(out)

    def compose(self, vm: Vm, words):
        if "down" in words:
            vm.containers.clear()
            return ""
        if "up" in words:
            assert "--pull" in words and words[words.index("--pull") + 1] == "never"
            for service in SERVICES[vm.key]:
                pin = stacks.PINS[service]
                image = vm.by_ref(pin.ref)
                if image is None:
                    return self.result(words, 1, "", f"No such image: {pin.ref}")
                existing = vm.containers.get(service)
                if existing and existing["status"] == "running":
                    continue
                vm.containers[service] = {
                    "service": service,
                    "status": "running",
                    "image": image,
                    "created": f"2026-01-01T00:00:0{len(vm.containers)}Z",
                }
            return ""
        raise NotImplementedError(words)

    def inspect(self, vm: Vm) -> str:
        if not vm.containers:
            return ""
        out = []
        for service, c in vm.containers.items():
            nets = {"nginx": ["webui", "convert", "edge"], "open-webui": ["webui"]}.get(
                service, ["convert"] if service == "docling" else ["edge", "cache"]
            )
            if service == "valkey":
                nets = ["cache"]
            ports = {}
            if service == "nginx":
                inst = stacks.instances()[vm.key]
                ports = {"80/tcp": [{"HostIp": inst.vm.address, "HostPort": str(inst.port)}]}
            out.append(
                {
                    "Config": {"Labels": {"com.docker.compose.service": service}},
                    "State": {"Status": c["status"], "Health": {"Status": "healthy"}},
                    "Image": c["image"],
                    "Created": c["created"],
                    "HostConfig": {"PortBindings": ports},
                    "NetworkSettings": {
                        "Networks": {f"{defaults.STACK_PROJECT}_{n}": {} for n in nets}
                    },
                }
            )
        return json.dumps(out)

    def webui(self, vm: Vm, data: dict) -> str:
        users = self.users[vm.key]
        first = not users
        users.add(data["email"])
        signin = {
            "status": 200,
            "role": "admin" if first or data["email"] in users else "pending",
            "email": data["email"],
            "name": data["username"],
            "admin": True,
            "address": True,
            "detail": None,
        }
        result = {"signin": signin}
        if data["action"] in ("settings", "read"):
            self.settings_calls.append((vm.key, data["action"], data))
            written = []
            if data["action"] == "settings":
                if vm.key not in self.retrieval_written:
                    self.retrieval_written.add(vm.key)
                    written.append("retrieval")
                modes = self.modes[vm.key]
                for profile in data["profiles"]:
                    if (
                        modes.get(profile["id"], profile["function_calling"])
                        != profile["function_calling"]
                    ):
                        modes[profile["id"]] = profile["function_calling"]
                        written.append("profile " + profile["id"])
            verdicts = self.settings_verdicts(vm.key, data["profiles"])
            result.update(
                settings=verdicts,
                written=written,
                errors={},
                template="the pinned default",
                ok=all(all(v.values()) for v in verdicts.values()),
            )
        return json.dumps(result)

    def settings_verdicts(self, key: str, profiles=()) -> dict:
        verdicts = {
            "admin": {
                "ENABLE_API_KEYS": True,
                "ENABLE_MEMORIES": True,
                "ENABLE_COMMUNITY_SHARING": True,
                "ENABLE_CHANNELS": True,
                "ENABLE_USER_WEBHOOKS": True,
            },
            "retrieval": {"RAG_TEMPLATE": True, "web.ENABLE_WEB_SEARCH": True},
            "permissions": {
                "features.api_keys": True,
                "features.web_search": True,
                "features.memories": True,
            },
            "readings": {"version check off": True},
        }
        for profile in profiles:
            mode = self.modes[key].get(profile["id"], profile["function_calling"])
            verdicts["profile " + profile["id"]] = {
                "exists": True,
                "name": True,
                "system": True,
                "function_calling": mode == profile["function_calling"],
            }
        for group, name in self.settings_false.get(key, []):
            verdicts[group][name] = False
        return verdicts

    def ran_in(self, key: str, *prefix: str) -> list[str]:
        address = self.vms[key].machine.address
        start = " ".join(prefix)
        return [
            c[-1]
            for c in self.calls
            if c[0] == "ssh" and c[-2].endswith("@" + address) and c[-1].startswith(start)
        ]


def nginx_web(box: StackBox, config) -> FakeWeb:
    user, password = config.admin_username, config.admin_password.reveal()
    good = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()

    def route(entry):
        auth = entry["headers"].get("Authorization")
        if auth != good:
            return FakeResponse(401, b"", {"WWW-Authenticate": 'Basic realm="x"'})
        url = entry["url"]
        key = next(k for k, v in box.vms.items() if f"//{v.machine.address}:" in url)
        if url.endswith("/api/v1/auths/signin"):
            email = f"{user}@{defaults.INTERNAL_DOMAINS[key]}"
            return FakeResponse(200, json.dumps({"role": "admin", "email": email}).encode())
        if url.endswith(stacks.TETHER_ROUTE):
            return FakeResponse(403 if key == "vault" else 400, b"")
        if url.endswith("/api/config"):
            return FakeResponse(200, json.dumps({"features": {"enable_signup": False}}).encode())
        return FakeResponse(200, b"<html>")

    return FakeWeb({"*": route})


# T06a: the windows phase 05 records beside each verified file (the thread's readings of the
# headers, row model_own_context), from which phase 07 takes the whole-text number (D101).
WINDOWS = {
    "fast": 262144,
    "fast-vision": 262144,
    "deep": 262144,
    "deep-moe": 131072,
    "embed": 32768,
    "rerank": 40960,
    "qwen3-32b": 40960,
}


def write_windows(state_dir: Path) -> None:
    from symbiont_install import manifest

    records = {e.file: {"context_length": WINDOWS[e.name]} for e in manifest.load()}
    (state_dir / defaults.MODEL_FILES_FILE).write_text(
        json.dumps({"schema_version": 1, "files": records})
    )


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.box = StackBox(self.root)
        self.config = parse_config(MINIMAL)
        self.web = nginx_web(self.box, self.config)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def context(self, dry_run: bool = False):
        ctx, out = phase_context(
            self.root, self.box, config=self.config, dry_run=dry_run, urlopen=self.web
        )
        host = ctx.host
        files.install(host, engine.key_path(), engine.render_key(KEY), 0o600)
        files.install(host, vmimage.login_key(), "made-up private half\n", 0o600)
        ctx.state_dir.mkdir(parents=True, exist_ok=True)
        vmimage.write_record(ctx.state_dir, {"schema_version": 1, "verified": True})
        if not getattr(self, "no_windows", False):
            write_windows(ctx.state_dir)
        return ctx, out

    def run_once(self, dry_run: bool = False):
        ctx, out = self.context(dry_run)
        phase = VmStacksPhase(ctx)
        ok = run_phase(phase, ctx)
        return ok, events(out), phase, ctx


class PhaseTest(Base):
    # -- the whole phase --

    def test_a_fresh_box_then_a_second_run_in_place(self) -> None:
        ok, evs, phase, ctx = self.run_once()
        self.assertTrue(ok, evs[-1])
        steps = [e["step"] for e in evs if e["status"] == "running" and e["step"]]
        self.assertEqual(
            steps[:9],
            ["inputs", "secrets", "space", "pull", "carry", "files", "up", "admin", "settings"],
        )
        self.assertEqual(sorted(phase.record["pulled"]), sorted(stacks.IMAGE_SETS["studio"]))
        self.assertEqual(sorted(phase.record["carried"]), sorted(stacks.IMAGE_SETS["vault"]))
        self.assertEqual(self.box.vms["vault"].events.count("pull"), 0)
        self.assertEqual(self.box.vms["vault"].events.count("load"), 3)
        self.assertEqual(self.box.vms["vault"].events.count("tag"), 3)
        record = json.loads((ctx.state_dir / defaults.STACK_FILE).read_text())
        self.assertIs(record["verified"], True)
        calls_before = len(self.box.calls)
        ok, evs, phase, _ = self.run_once()
        self.assertTrue(ok)
        self.assertEqual(evs[-1]["msg"], "already in place, nothing to do")
        later = self.box.calls[calls_before:]
        self.assertFalse([c for c in later if "docker pull" in c[-1] or "docker load" in c[-1]])
        self.assertFalse([c for c in later if " up " in c[-1] or " down" in c[-1]])

    def test_check_is_false_on_a_fresh_box(self) -> None:
        ctx, _ = self.context()
        self.assertFalse(VmStacksPhase(ctx).check())

    def test_the_secrets_are_made_once_and_kept(self) -> None:
        self.run_once()
        ctx, _ = self.context()
        line = files.read(ctx.host, f"{defaults.SECRETS_DIR}/stack-htpasswd")
        tokens = {
            n: files.read(ctx.host, f"{defaults.SECRETS_DIR}/{defaults.STACK_SECRET_FILES[n]}")
            for n in ("vault", "studio", "search")
        }
        for name in ("stack-htpasswd", *(defaults.STACK_SECRET_FILES[n] for n in tokens)):
            st = ctx.host.path(f"{defaults.SECRETS_DIR}/{name}").stat()
            self.assertEqual(st.st_mode & 0o777, 0o600)
        self.run_once()
        self.assertEqual(files.read(ctx.host, f"{defaults.SECRETS_DIR}/stack-htpasswd"), line)
        for n, text in tokens.items():
            path = f"{defaults.SECRETS_DIR}/{defaults.STACK_SECRET_FILES[n]}"
            self.assertEqual(files.read(ctx.host, path), text)
        self.assertEqual(len(set(tokens.values())), 3)

    def test_the_hash_is_made_with_the_password_on_standard_input(self) -> None:
        self.run_once()
        password = self.config.admin_password.reveal()
        crypts = [
            i for c, i in zip(self.box.calls, self.box.inputs, strict=True) if c[0] == "openssl"
        ]
        self.assertTrue(crypts)
        self.assertTrue(all(i == password + "\n" for i in crypts))
        for call in self.box.calls:
            self.assertNotIn(password, " ".join(call))

    def test_a_changed_password_makes_a_new_line(self) -> None:
        ok, *_ = self.run_once()
        ctx, _ = self.context()
        before = files.read(ctx.host, f"{defaults.SECRETS_DIR}/stack-htpasswd")
        self.config = parse_config(dict(MINIMAL, admin_password="another made-up pass phrase"))
        self.web = nginx_web(self.box, self.config)
        ok, evs, phase, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        after = files.read(ctx.host, f"{defaults.SECRETS_DIR}/stack-htpasswd")
        self.assertNotEqual(before, after)
        self.assertEqual(phase.record["secrets"]["htpasswd"], "made")

    def test_no_secret_in_an_argv_an_event_the_state_or_the_log_tail(self) -> None:
        ok, evs, phase, ctx = self.run_once()
        secret_values = [KEY, self.config.admin_password.reveal()]
        line = files.read(ctx.host, f"{defaults.SECRETS_DIR}/stack-htpasswd").strip()
        secret_values += [line.split(":", 1)[1], stacks.users_salt(line)]
        for n in ("vault", "studio", "search"):
            path = f"{defaults.SECRETS_DIR}/{defaults.STACK_SECRET_FILES[n]}"
            secret_values.append(files.read(ctx.host, path).strip())
        text = json.dumps(evs) + (ctx.state_dir / "state.json").read_text()
        text += "\n".join(ctx.log_tail.lines())
        text += (ctx.state_dir / defaults.STACK_FILE).read_text()
        argv_text = "\n".join(" ".join(c) for c in self.box.calls)
        for value in secret_values:
            self.assertNotIn(value, text)
            if value != stacks.users_salt(line):
                self.assertNotIn(value, argv_text)

    def test_pulls_only_in_the_studio_by_digest_and_the_vault_never_without_pull_never(
        self,
    ) -> None:
        self.run_once()
        studio_pulls = self.box.ran_in("studio", "sudo -n docker pull")
        self.assertEqual(len(studio_pulls), 5)
        for command in studio_pulls:
            self.assertRegex(command.split()[-1], r"@sha256:[0-9a-f]{64}$")
        self.assertEqual(self.box.ran_in("vault", "sudo -n docker pull"), [])
        for command in self.box.ran_in("vault", ""):
            if " up " in f" {command} " or "docker create" in command:
                self.assertIn("--pull never", command)
        self.assertFalse([c for c in self.box.calls if c[-1].endswith(" restart")])

    def test_the_archives_way_with_owner_mode_and_three_sha256(self) -> None:
        self.run_once()
        self.assertEqual(len(self.box.ran_in("studio", "sudo -n chown")), 3)
        self.assertEqual(len(self.box.ran_in("vault", "chmod 0600")), 3)
        self.assertEqual(len(self.box.ran_in("studio", "sha256sum")), 3)
        self.assertEqual(len(self.box.ran_in("vault", "sha256sum")), 3)
        self.assertEqual(self.box.vms["vault"].archives, {})
        self.assertEqual(self.box.vms["studio"].archives, {})
        self.assertEqual(list((self.root / defaults.STACK_IMAGE_DIR.lstrip("/")).glob("*")), [])

    def test_a_damaged_copy_on_the_host_stops(self) -> None:
        self.box.corrupt_leg = "host"
        ok, evs, *_ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("differs from the Studio's", evs[-1]["msg"])

    def test_a_damaged_copy_in_the_vault_stops(self) -> None:
        self.box.corrupt_leg = "vault"
        ok, evs, *_ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("differs from the host's", evs[-1]["msg"])

    def test_leftover_archives_are_removed_before_a_copy(self) -> None:
        self.box.vms["studio"].archives["/var/tmp/symbiont-images/old.tar"] = b"cut"
        host_dir = self.root / defaults.STACK_IMAGE_DIR.lstrip("/")
        host_dir.mkdir(parents=True)
        (host_dir / "old.tar").write_bytes(b"cut")
        ok, *_ = self.run_once()
        self.assertTrue(ok)
        self.assertFalse((host_dir / "old.tar").exists())

    # -- R3 and R14: the wholeness of a loaded image --

    def test_a_load_with_an_error_line_is_removed_and_loaded_again(self) -> None:
        self.box.load_fail["docling"] = ["error"]
        ok, evs, phase, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        self.assertEqual(self.box.vms["vault"].events.count("load"), 4)

    def test_a_load_with_exit_1_is_loaded_again(self) -> None:
        self.box.load_fail["nginx"] = ["exit1"]
        ok, evs, *_ = self.run_once()
        self.assertTrue(ok, evs[-1])
        self.assertEqual(self.box.vms["vault"].events.count("load"), 4)

    def test_a_failed_wholeness_test_twice_stops(self) -> None:
        self.box.damaged.add("open-webui")
        ok, evs, phase, _ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("did not load whole twice", evs[-1]["msg"])
        self.assertIn({"image": "open-webui", "whole": False}, phase.record["tested"])

    def test_an_image_present_without_a_running_container_is_tested_and_carried_again(self) -> None:
        self.run_once()
        vault = self.box.vms["vault"]
        vault.containers.clear()
        vault.images[stacks.PINS["docling"].digest]["whole"] = False
        ok, evs, phase, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        self.assertEqual(phase.record["carried"], ["docling"])

    def test_a_leftover_test_container_does_not_make_a_whole_image_fail(self) -> None:  # R14
        self.box.vms["vault"].checks.add(stacks.check_container(stacks.PINS["nginx"]))
        ok, evs, phase, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        self.assertTrue(all(t["whole"] for t in phase.record["tested"]))

    def test_a_refused_image_removal_stops(self) -> None:  # R14's wording
        self.run_once()
        vault = self.box.vms["vault"]
        pin = stacks.PINS["docling"]
        vault.images[pin.digest]["names"].discard(pin.ref)  # the tag gone: not in place
        vault.images[pin.digest]["whole"] = False
        vault.containers["nginx"]["image"] = pin.digest  # a running container still uses it
        ok, evs, *_ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("docker image rm was refused", evs[-1]["msg"])

    def test_the_tag_in_the_images_own_repository(self) -> None:  # R2
        self.run_once()
        tags = self.box.ran_in("vault", "sudo -n docker tag")
        self.assertEqual(len(tags), 3)
        for command, name in zip(sorted(tags), sorted(stacks.IMAGE_SETS["vault"]), strict=True):
            pin = next(p for p in stacks.PINS.values() if p.local_tag in command)
            self.assertTrue(command.endswith(f"{pin.repository}:{defaults.STACK_LOCAL_TAG}"))
            self.assertIn(name, stacks.IMAGE_SETS["vault"])

    def test_a_pulled_image_with_another_id_stops(self) -> None:
        original = self.box.ssh

        def ssh(vm, command, stdin, argv):
            out = original(vm, command, stdin, argv)
            if command.startswith("sudo -n docker pull") and "nginx" in command:
                vm.images["sha256:" + "0" * 64] = vm.images.pop(stacks.PINS["nginx"].digest)
            return out

        self.box.ssh = ssh
        ok, evs, *_ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("not the pinned one", evs[-1]["msg"])

    def test_the_classic_store_stops(self) -> None:
        self.box.vms["vault"].store = "classic"
        ok, evs, *_ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("classic store", evs[-1]["msg"])

    def test_too_little_space_stops_before_a_byte_moves(self) -> None:
        self.box.vms["studio"].free = 10 * 1000**3
        ok, evs, *_ = self.run_once()
        self.assertFalse(ok)
        self.assertEqual(evs[-1]["step"], "space")
        self.assertEqual(self.box.ran_in("studio", "sudo -n docker pull"), [])
        # the Studio's archive is counted (R5)
        need = stacks.studio_space_needed(stacks.instances()["studio"].pins)
        largest = max(stacks.PINS[n].compressed for n in stacks.IMAGE_SETS["vault"])
        pulls = sum(p.compressed for p in stacks.PINS.values())
        self.assertEqual(need, defaults.STACK_SPACE_FACTOR * (pulls + largest))

    # -- files and the start (G1) --

    def test_a_changed_file_means_down_then_up(self) -> None:
        self.run_once()
        studio = self.box.vms["studio"]
        path = stacks.stack_path(stacks.NGINX_CONF)
        studio.files[path] = dict(studio.files[path], text="changed by hand\n")
        n = len(self.box.calls)
        ok, evs, phase, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        later = [c[-1] for c in self.box.calls[n:]]
        downs = [i for i, c in enumerate(later) if c.endswith(" down")]
        ups = [i for i, c in enumerate(later) if " up -d " in c]
        self.assertEqual(len(downs), 1)
        self.assertEqual(len(ups), 1)
        self.assertLess(downs[0], ups[0])
        self.assertEqual(phase.record["files"]["studio"], [path])
        self.assertEqual(phase.record["files"]["vault"], [])

    def test_the_files_go_on_standard_input_with_their_modes(self) -> None:
        self.run_once()
        vault = self.box.vms["vault"]
        env = vault.files[stacks.stack_path(stacks.WEBUI_ENV)]
        self.assertEqual(env["mode"], 0o600)
        self.assertIn(KEY, env["text"])
        users = vault.files[stacks.stack_path(stacks.USERS)]
        self.assertEqual((users["mode"], users["gid"]), (0o640, stacks.NGINX_GID))
        for call in self.box.calls:
            self.assertNotIn(KEY, " ".join(call))

    # -- the first admin, verify, the dry run --

    def test_the_first_admin_with_its_address(self) -> None:
        ok, evs, phase, _ = self.run_once()
        self.assertTrue(ok)
        for key in ("vault", "studio"):
            self.assertEqual(phase.record["admin"][key]["role"], "admin")
            self.assertIs(phase.record["verify"][key]["address"], True)
            self.assertEqual(phase.record["verify"][key]["no_credentials"], 401)
            self.assertEqual(phase.record["verify"][key]["wrong_credentials"], 401)
            self.assertIs(phase.record["verify"][key]["webui_network_alone"], True)

    def test_a_refused_first_admin_stops_with_open_webuis_answer(self) -> None:  # C4
        def webui(vm, data):
            return json.dumps(
                {
                    "signin": {
                        "status": 400,
                        "role": None,
                        "admin": False,
                        "address": False,
                        "detail": "made-up refusal",
                    }
                }
            )

        self.box.webui = webui
        ok, evs, *_ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("made-up refusal", evs[-1]["msg"])
        self.assertIn("(C4)", evs[-1]["msg"])

    def test_open_webuis_port_answering_fails_the_verify(self) -> None:
        ctx, out = self.context()
        ctx.host.connect = lambda host, port, timeout: port == stacks.WEBUI_PORT
        ok = run_phase(VmStacksPhase(ctx), ctx)
        self.assertFalse(ok)
        self.assertIn("webui_port_unanswered", events(out)[-1]["msg"])

    def test_a_dry_run_touches_no_vm(self) -> None:
        ok, evs, *_ = self.run_once(dry_run=True)
        self.assertTrue(ok, evs[-1])
        self.assertFalse([c for c in self.box.calls if c[0] in ("ssh", "scp")])

    def test_without_the_engines_key_or_phase_06_it_stops(self) -> None:
        ctx, out = self.context()
        files.install(ctx.host, engine.key_path(), "# no key\n", 0o600)
        self.assertFalse(run_phase(VmStacksPhase(ctx), ctx))
        self.assertIn("engine's key", events(out)[-1]["msg"])
        ctx, out = self.context()
        vmimage.write_record(ctx.state_dir, {"schema_version": 1, "verified": False})
        self.assertFalse(run_phase(VmStacksPhase(ctx), ctx))
        self.assertIn("phase 06", events(out)[-1]["msg"])

    def test_without_openssl_it_stops_cleanly(self) -> None:
        self.box.openssl = False
        ok, evs, *_ = self.run_once()
        self.assertFalse(ok)
        self.assertEqual(evs[-1]["step"], "secrets")


class HelpersTest(unittest.TestCase):
    def test_read_token(self) -> None:
        self.assertEqual(
            read_token("# a comment\nexampleexampleexample\n"), "exampleexampleexample"
        )
        self.assertIsNone(read_token("two\nlines\n"))
        self.assertIsNone(read_token(None))

    def test_parse_inspect(self) -> None:
        text = json.dumps(
            [
                {
                    "Config": {"Labels": {"com.docker.compose.service": "nginx"}},
                    "State": {"Status": "exited", "ExitCode": 128, "Error": "made-up bind error"},
                    "Image": "sha256:" + "1" * 64,
                    "HostConfig": {
                        "PortBindings": {"80/tcp": [{"HostIp": "192.0.2.2", "HostPort": "3000"}]}
                    },
                    "NetworkSettings": {"Networks": {"symbiont_webui": {}}},
                }
            ]
        )
        (c,) = parse_inspect(text)
        self.assertEqual(c["published"], ["192.0.2.2:3000"])
        self.assertEqual((c["status"], c["exit_code"], c["error"]), ("exited", 128, True))
        self.assertEqual(parse_inspect(""), [])
        self.assertEqual(parse_inspect("not json"), [])


class WholeTextTest(Base):
    """T06a, D101 (the plan's 4.8): the number from the selection and phase 05's windows."""

    def test_the_number_reaches_the_seed_and_the_route(self) -> None:
        ok, evs, _phase, _ctx = self.run_once()
        self.assertTrue(ok, evs[-1])
        self.assertEqual(evs[-1]["data"]["whole_text"], 322579)  # deep-moe's, the minimum
        for key, vm in self.box.vms.items():
            with self.subTest(key=key):
                compose = vm.files[stacks.stack_path(stacks.COMPOSE)]["text"]
                self.assertIn("RAG_FULL_TEXT_CHAR_THRESHOLD", compose)
                self.assertIn("322579", compose)
        sent = [d for _k, action, d in self.box.settings_calls if action == "settings"]
        self.assertTrue(sent)
        for data in sent:
            self.assertEqual(data["retrieval"]["RAG_FULL_TEXT_CHAR_THRESHOLD"], 322579)

    def test_a_dry_run_before_phase_05_reports_the_missing_windows(self) -> None:
        self.no_windows = True
        ok, evs, _phase, _ctx = self.run_once(dry_run=True)
        self.assertTrue(ok, evs[-1])
        said = [e["msg"] for e in evs if e["status"] == "running" and e["step"] == "inputs"]
        self.assertTrue(any("dry run: the whole-text number (D101)" in m for m in said), said)

    def test_no_window_recorded_stops_naming_phase_05(self) -> None:
        self.no_windows = True
        ok, evs, _phase, _ctx = self.run_once()
        self.assertFalse(ok)
        self.assertIn("the whole-text number (D101)", evs[-1]["msg"])
        self.assertIn("no window recorded (phase 05 records it)", evs[-1]["msg"])


if __name__ == "__main__":
    unittest.main()


class SettingsStepTest(Base):
    def test_the_settings_go_on_standard_input_and_are_read_back(self) -> None:
        ok, evs, phase, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        writes = [c for c in self.box.settings_calls if c[1] == "settings"]
        self.assertEqual(sorted(k for k, *_ in writes), ["studio", "vault"])
        data = writes[0][2]
        self.assertEqual(data["engine_key"], KEY)
        self.assertEqual(data["templates"]["active"], "normal")
        self.assertEqual(
            {p["id"] for p in data["profiles"]}, {"fast", "fast-vision", "deep", "deep-moe"}
        )
        self.assertEqual(phase.record["settings"]["vault"]["written"], ["retrieval"])
        g31 = phase.record["settings"]["vault"]["g31"]
        self.assertTrue(all(v is True for k, v in g31.items() if k != "direct connections"))
        self.assertIs(phase.record["verify"]["vault"]["tether_refused"], True)
        self.assertEqual(phase.record["verify"]["studio"]["tether_code"], 400)
        n = len(self.box.settings_calls)
        self.run_once()
        self.assertEqual([c[1] for c in self.box.settings_calls[n:]], ["read", "read"])

    def test_profiles_in_another_mode_are_written_and_nothing_else(self) -> None:  # D92
        ok, evs, *_ = self.run_once()
        self.assertTrue(ok, evs[-1])
        writes = [c for c in self.box.settings_calls if c[1] == "settings"]
        for key, _action, data in writes:
            modes = {p["id"]: p["function_calling"] for p in data["profiles"]}
            self.assertEqual(set(modes.values()), {"legacy"}, key)
        for key in ("vault", "studio"):
            self.box.modes[key] = {"fast": "native", "deep": None}
        n = len(self.box.calls)
        ok, evs, phase, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        self.assertNotEqual(evs[-1]["msg"], "already in place, nothing to do")
        for key in ("vault", "studio"):
            self.assertEqual(
                sorted(phase.record["settings"][key]["written"]), ["profile deep", "profile fast"]
            )
            self.assertEqual(phase.record["files"].get(key) or [], [])
        for part in ("pulled", "carried", "tested", "started"):
            self.assertEqual(phase.record[part], [], part)
        later = [" ".join(map(str, c)) for c in self.box.calls[n:]]
        for word in ("docker pull", "docker load", "docker save", " up -d", " down"):
            self.assertFalse([c for c in later if word in c], word)
        self.assertFalse([c for c in self.box.calls[n:] if c[0] == "scp"])
        ok, evs, *_ = self.run_once()
        self.assertTrue(ok)
        self.assertEqual(evs[-1]["msg"], "already in place, nothing to do")

    def test_a_setting_not_as_wanted_stops_by_name_without_a_value(self) -> None:
        self.box.settings_false["vault"] = [("admin", "ENABLE_API_KEYS")]
        ok, evs, *_ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("admin: ENABLE_API_KEYS", evs[-1]["msg"])
        self.assertNotIn(KEY, evs[-1]["msg"])

    def test_the_vault_without_tethers_refusal_fails_the_verify(self) -> None:  # D89
        route = self.web.routes["*"]

        def web(entry):
            if entry["url"].endswith(stacks.TETHER_ROUTE):
                return FakeResponse(101, b"")
            return route(entry)

        self.web = FakeWeb({"*": web})
        ok, evs, *_ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("tether_refused", evs[-1]["msg"])
