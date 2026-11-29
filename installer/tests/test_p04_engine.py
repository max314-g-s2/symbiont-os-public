# ruff: noqa: E501
# Test data reproduces lines as /proc, systemd-analyze and the server print them, whole.
"""Phase 04, the engine, against a fake box (no subprocess, no network; an injected clock, D62).

The release archive is a small tarball made here, served by a web inside the test process; the
pin is patched to its size and sha256 (the real pin is tested against row llama_cpp_pin in
test_engine.py). The engine on loopback is a fake that checks the key.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from symbiont_install import defaults, engine
from symbiont_install.config import parse_config
from symbiont_install.phases.base import run_phase
from symbiont_install.phases.p04_engine import EnginePhase, verify_rejection
from tests.helpers import (
    TEST_UNLOCK_PUBKEY,
    CallRecorder,
    FakeResponse,
    FakeWeb,
    events,
    fixture,
    phase_context,
)

KEY = "example-not-a-secret-key-0000000000000000000"
SIM_GOMP = (
    "The following NEW packages will be installed:\n  libgomp1\n"
    "0 upgraded, 1 newly installed, 0 to remove and 0 not upgraded.\n"
    "Inst libgomp1 (14.2.0-4ubuntu2~24.04.1 Ubuntu:24.04/noble-updates [amd64])\n"
)
VERSION_LINE = (
    "version: 1.0.0-dev (build 12359, commit b1b770d90)\nbuilt with GNU 13.3.0 for Linux x86_64\n"
)
UNIT_NAMES = [
    "symbiont-llm.service",
    "symbiont-llm-embed.service",
    "symbiont-llm-rerank.service",
    *(
        f"symbiont-llm-proxy-{r}.{k}"
        for r in ("chat", "embed", "rerank")
        for k in ("socket", "service")
    ),
]


def make_archive() -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in (
            ("llama-server", b"#!/bin/sh\n"),
            ("llama-bench", b"#!/bin/sh\n"),
            ("libllama.so.1.0.0", b"elf"),
        ):
            info = tarfile.TarInfo(f"llama-b12359/{name}")
            info.size = len(data)
            info.mode = 0o755
            tar.addfile(info, io.BytesIO(data))
        link = tarfile.TarInfo("llama-b12359/libllama.so.1")
        link.type = tarfile.SYMTYPE
        link.linkname = "libllama.so.1.0.0"
        tar.addfile(link)
    return buf.getvalue()


ARCHIVE = make_archive()
TEST_PIN = {
    "vulkan": engine.Archive(
        "llama-b12359-bin-ubuntu-vulkan-x64.tar.gz",
        len(ARCHIVE),
        hashlib.sha256(ARCHIVE).hexdigest(),
    ),
    "cpu": engine.Archive(
        "llama-b12359-bin-ubuntu-x64.tar.gz", len(ARCHIVE), hashlib.sha256(ARCHIVE).hexdigest()
    ),
}


def config(**changes):
    data = {
        "server_name": "Research Box",
        "admin_username": "researcher",
        "admin_password": "correct horse battery staple",
        "timezone": "UTC",
        "lan_subnet": "198.51.100.0/24",
        "features": {"unlock_pubkey": TEST_UNLOCK_PUBKEY},
    }
    data.update(changes)
    return parse_config(data)


class FakeBox(CallRecorder):
    """dpkg, apt, lspci, vulkaninfo, runuser, systemd-analyze, systemctl, ip."""

    def __init__(self, root: Path) -> None:
        super().__init__()
        self.root = root
        self.gomp = False
        self.sim = SIM_GOMP
        self.version_out = ("", VERSION_LINE)  # stdout, stderr
        self.verify_result = (0, "")
        self.enabled: set[str] = set()
        self.active: set[str] = set()
        self.lspci = fixture("lspci_nn_k9.txt")
        self.tagged = (
            False  # D115: udev gave the render nodes the systemd tag (the rule, a trigger)
        )

    def handle(self, argv, kwargs):
        if argv[0] == "dpkg-query":
            return "libgomp1\t14.2.0-4ubuntu2~24.04.1\tii \n" if self.gomp else ""
        if argv[:3] == ("apt-get", "-s", "install"):
            return self.sim
        if argv[0] == "apt-get" and "install" in argv:
            self.gomp = True
            return ""
        if argv == ("lspci", "-nn"):
            return self.lspci
        if argv == ("vulkaninfo", "--summary"):
            return fixture("vulkaninfo_summary_k9.txt")
        if argv[0] == "runuser":
            out, err = self.version_out
            return self.result(argv, 0, out, err)
        if argv[:2] == ("systemd-analyze", "verify"):
            code, text = self.verify_result
            return self.result(argv, code, "", text, ok=(0, 1))
        if argv[0] == "systemctl":
            return self.systemctl(argv)
        if argv[0] == "udevadm":
            rule = self.root / defaults.RENDER_RULE_FILE.lstrip("/")
            if argv[1] == "trigger" and rule.exists():
                self.tagged = True
            return ""
        if argv == ("ip", "-j", "addr"):
            return json.dumps([{"ifname": "lo", "addr_info": [{"local": "127.0.0.1"}]}])
        raise AssertionError(f"unexpected command: {argv}")

    def systemctl(self, argv):
        verb = argv[1]
        if verb in ("daemon-reload", "try-restart"):
            return ""
        if verb == "enable":
            for unit in argv[3:]:
                self.enabled.add(unit)
                self.active.add(unit)
            return ""
        if verb == "is-enabled":
            return self.result(
                argv,
                0 if argv[2] in self.enabled else 1,
                "enabled\n" if argv[2] in self.enabled else "disabled\n",
            )
        if verb == "is-active":
            on = argv[2] in self.active
            return self.result(argv, 0 if on else 3, "active\n" if on else "inactive\n")
        if verb == "show" and argv[2].endswith(".device"):
            dropin = self.root / engine.device_wait_path(argv[2]).lstrip("/")
            wait = "infinity" if dropin.exists() else "1min 30s"
            state = (
                "ActiveState=active\nSubState=plugged"
                if self.tagged
                else ("ActiveState=inactive\nSubState=dead")
            )
            return f"{state}\nJobRunningTimeoutUSec={wait}\n"
        if verb == "show" and "Requires" in argv:
            unit = self.root / "etc" / "systemd" / "system" / argv[2]
            text = unit.read_text() if unit.exists() else ""
            props = {"Requires": [], "After": []}
            for line in text.splitlines():
                key, _, value = line.partition("=")
                if key in props:
                    props[key] += value.split()
            return "".join(f"{k}={' '.join(v)}\n" for k, v in props.items())
        if verb == "show":
            prop, unit = argv[3], argv[5]
            if unit == "symbiont-llm.service":
                return "4242" if prop == "MainPID" else "/system.slice/symbiont-llm.service"
            return "0" if prop == "MainPID" else ""
        raise AssertionError(argv)


def engine_web(key_box: dict, archive: bytes = ARCHIVE) -> FakeWeb:
    """The release server and the engine on loopback, which checks the key."""

    def release(entry):
        return FakeResponse(200, archive)

    def models(entry):
        auth = entry["headers"].get("Authorization")
        if auth == f"Bearer {key_box.get('key')}":
            return FakeResponse(200, b'{"data": []}')
        return FakeResponse(401, b'{"error": "Invalid API Key"}')

    return FakeWeb(
        {
            TEST_PIN["vulkan"].url: release,
            TEST_PIN["cpu"].url: release,
            "http://127.0.0.1:8081/health": lambda e: FakeResponse(200, b'{"status":"ok"}'),
            "http://127.0.0.1:8081/v1/models": models,
        }
    )


class PhaseCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.box = FakeBox(self.root)
        self.key_box = {"key": KEY}
        self.web = engine_web(self.key_box)
        (self.root / "dev" / "dri").mkdir(parents=True)
        (self.root / "dev" / "dri" / "renderD128").write_text("")
        self.fake_proc()
        self.patches = [
            mock.patch.object(engine, "ARCHIVES", TEST_PIN),
            mock.patch.object(engine, "new_key", lambda: KEY),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self) -> None:
        for p in self.patches:
            p.stop()
        self._tmp.cleanup()

    def fake_proc(self) -> None:
        proc = self.root / "proc"
        for pid, link in (("self", "net:[1]"), ("4242", "net:[2]")):
            (proc / pid / "ns").mkdir(parents=True, exist_ok=True)
            os.symlink(link, proc / pid / "ns" / "net")
        group = self.root / "sys" / "fs" / "cgroup" / "system.slice" / "symbiont-llm.service"
        group.mkdir(parents=True)
        (group / "cgroup.procs").write_text("4242\n")
        (proc / "4242" / "fd").mkdir()
        os.symlink("socket:[77]", proc / "4242" / "fd" / "5")
        (proc / "4242" / "net").mkdir()
        (proc / "4242" / "net" / "tcp").write_text(
            "  sl  local_address rem_address   st\n"
            "   0: 0100007F:1F91 00000000:0000 0A 00000000:00000000 00:00000000 00000000 999 0 77 1\n"
        )

    def context(self, cfg=None, dry_run=False):
        connect = lambda host, port, timeout: port == 8081  # noqa: E731 - the proxy's socket
        return phase_context(
            self.root,
            self.box,
            config=cfg or config(),
            dry_run=dry_run,
            urlopen=self.web,
            connect=connect,
        )

    def run_once(self, cfg=None):
        ctx, out = self.context(cfg)
        ok = run_phase(EnginePhase(ctx), ctx)
        return ok, events(out), ctx

    def path(self, absolute: str) -> Path:
        return self.root / absolute.lstrip("/")


class EnginePhaseTest(PhaseCase):
    def test_check_before_and_after_run_and_the_order_of_the_steps(self) -> None:
        ctx, _ = self.context()
        self.assertFalse(EnginePhase(ctx).check())
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        steps = [e["step"] for e in evs if e["status"] == "running" and e["step"]]
        self.assertEqual(
            list(dict.fromkeys(steps)),
            [
                "backend",
                "packages",
                "archive",
                "unpack",
                "version",
                "dirs",
                "key",
                "render-node",  # D115, D117 (addendum 3)
                "units",
                "i915-timeout",
                "start",
            ],
        )
        final = evs[-1]["data"]
        self.assertEqual(
            (final["backend"], final["archive_fetched"], final["key_file"]),
            ("vulkan", True, "created"),
        )
        self.assertEqual(final["key_codes"], {"no_key": 401, "wrong_key": 401, "key": 200})
        self.assertTrue(final["namespace"]["ok"])
        self.assertEqual(final["packages"]["installed"], [["libgomp1", "14.2.0-4ubuntu2~24.04.1"]])
        ctx2, _ = self.context()
        self.assertTrue(EnginePhase(ctx2).check())
        # what is on the box
        self.assertTrue(self.path(engine.server_path("vulkan")).is_file())
        self.assertTrue(self.path(engine.preset_path()).is_file())
        for name in UNIT_NAMES:
            self.assertTrue(self.path(f"{defaults.SYSTEMD_UNIT_DIR}/{name}").is_file(), name)
        state = json.loads((ctx.state_dir / defaults.ENGINE_FILE).read_text())
        self.assertEqual(
            (state["backend"], state["build"], state["commit"]), ("vulkan", 12359, "b1b770d90")
        )
        self.assertEqual(oct(self.path(defaults.SECRETS_DIR).stat().st_mode & 0o777), "0o700")
        self.assertEqual(oct(self.path(engine.key_path()).stat().st_mode & 0o777), "0o600")
        self.assertIn(
            (
                "systemctl",
                "enable",
                "--now",
                "symbiont-llm.service",
                "symbiont-llm-proxy-chat.socket",
            ),
            self.box.calls,
        )

    def test_the_downloaded_binary_never_runs_as_root(self) -> None:
        self.run_once()
        runs = [c for c in self.box.calls if c and c[-1] == "--version"]
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0][:4], ("runuser", "-u", "symbiont-llm", "--"))

    def test_a_second_run_keeps_the_key(self) -> None:
        self.run_once()
        key_file = self.path(engine.key_path())
        before = (key_file.stat().st_ino, key_file.stat().st_mtime_ns, key_file.read_text())
        self.path(f"{defaults.SYSTEMD_UNIT_DIR}/symbiont-llm.service").write_text("changed\n")
        ctx, out = self.context()
        phase = EnginePhase(ctx)
        self.assertFalse(phase.check())
        with mock.patch.object(engine, "new_key", side_effect=AssertionError("a new key")):
            self.assertTrue(run_phase(EnginePhase(ctx), ctx))
        after = (key_file.stat().st_ino, key_file.stat().st_mtime_ns, key_file.read_text())
        self.assertEqual(before, after)
        self.assertEqual(events(out)[-1]["data"]["key_file"], "kept")
        self.assertFalse(events(out)[-1]["data"]["archive_fetched"])  # kept archive, no fetch

    def test_the_key_is_in_no_argv_input_event_or_state(self) -> None:
        ok, evs, ctx = self.run_once()
        self.assertTrue(ok)
        for argv in self.box.calls:
            self.assertNotIn(KEY, " ".join(argv))
        for text in self.box.inputs:
            self.assertNotIn(KEY, text or "")
        self.assertNotIn(KEY, json.dumps(evs))
        for name in ("state.json", defaults.ENGINE_FILE):
            self.assertNotIn(KEY, (ctx.state_dir / name).read_text())
        # the key reached the engine in a header only
        sent = [
            r for r in self.web.requests if r["headers"].get("Authorization") == f"Bearer {KEY}"
        ]
        self.assertEqual(len(sent), 1)

    def test_the_key_is_masked_where_a_command_prints_it(self) -> None:
        self.box.verify_result = (0, f"note: {KEY}\n")
        ok, evs, ctx = self.run_once()
        self.assertTrue(ok)
        self.assertNotIn(KEY, json.dumps(evs))
        self.assertIn("[redacted]", json.dumps(evs[-1]["data"]["verify_messages"]))


class FailedVerifyTest(PhaseCase):
    def test_an_engine_that_answers_without_the_key_fails_and_runs_again(self) -> None:
        self.web.routes["http://127.0.0.1:8081/v1/models"] = lambda e: FakeResponse(200, b"{}")
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertIn("expected 401, 401, 200", evs[-1]["msg"])
        ctx, _ = self.context()
        self.assertFalse(EnginePhase(ctx).check())  # a failed verify is never "in place"


class StopTest(PhaseCase):
    def assert_stopped(self, step: str, evs) -> None:
        failed = evs[-1]
        self.assertEqual((failed["status"], failed["step"]), ("failed", step), failed)

    def test_an_archive_with_a_wrong_size_is_removed_and_stops(self) -> None:
        self.web = engine_web(self.key_box, ARCHIVE + b"x")
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assert_stopped("archive", evs)
        self.assertIn("no build from source without a decision", evs[-1]["msg"])
        self.assertEqual(list(self.path(defaults.ENGINE_ARCHIVE_DIR).iterdir()), [])
        self.assertFalse(self.path(f"{defaults.ENGINE_DIR}/vulkan").exists())

    def test_an_archive_with_a_wrong_sha256_is_removed_and_stops(self) -> None:
        other = bytearray(ARCHIVE)
        other[-1] ^= 0xFF
        self.web = engine_web(self.key_box, bytes(other))
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assert_stopped("archive", evs)
        self.assertIn("sha256", evs[-1]["msg"])
        self.assertEqual(list(self.path(defaults.ENGINE_ARCHIVE_DIR).iterdir()), [])

    def test_a_wrong_build_or_a_commit_that_is_no_prefix_stops(self) -> None:
        for line in (
            "version: 1.0.0-dev (build 12360, commit b1b770d90)\n",
            "version: 1.0.0-dev (build 12359, commit 0123456ab)\n",
        ):
            with self.subTest(line=line):
                self.box.version_out = ("", line)
                ok, evs, _ = self.run_once()
                self.assertFalse(ok)
                self.assert_stopped("version", evs)
                self.assertFalse(self.path(f"{defaults.ENGINE_DIR}/vulkan").exists())

    def test_the_version_line_on_stdout_counts_too(self) -> None:
        # R2: stderr at the pin; both streams are read
        self.box.version_out = (VERSION_LINE, "")
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])

    def test_a_simulation_that_removes_a_package_stops_before_anything_changes(self) -> None:
        self.box.sim = SIM_GOMP + "Remv libfoo1 [1.0]\n"
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assert_stopped("packages", evs)
        self.assertFalse(self.box.gomp)
        self.assertEqual(self.web.requests, [])

    def test_cuda_stops_at_backend_and_fetches_nothing(self) -> None:
        ok, evs, _ = self.run_once(config(backend="cuda"))
        self.assertFalse(ok)
        self.assert_stopped("backend", evs)
        self.assertIn("pins no CUDA archive (O14)", evs[-1]["msg"])
        self.assertEqual(self.web.requests, [])
        self.assertFalse(any(c[0] == "apt-get" for c in self.box.calls))

    def test_auto_without_a_gpu_takes_the_cpu_archive(self) -> None:
        self.box.lspci = (
            "00:1f.0 ISA bridge [0601]: Intel Corporation Device [8086:7e02] (rev 20)\n"
        )
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        self.assertEqual(evs[-1]["data"]["backend"], "cpu")
        self.assertEqual(self.web.requests[0]["url"], TEST_PIN["cpu"].url)
        router = self.path(f"{defaults.SYSTEMD_UNIT_DIR}/symbiont-llm.service").read_text()
        self.assertIn("PrivateDevices=yes", router)


class VerifyUnitsTest(PhaseCase):
    """R1: systemd-analyze verify --recursive-errors=one before anything is installed."""

    def test_a_clean_verify_passes(self) -> None:
        ok, _, _ = self.run_once()
        self.assertTrue(ok)
        verify = next(c for c in self.box.calls if c[:2] == ("systemd-analyze", "verify"))
        self.assertEqual(verify[2], "--recursive-errors=one")
        self.assertEqual(
            [Path(a).name for a in verify[3:]], sorted(UNIT_NAMES, key=UNIT_NAMES.index)
        )

    def test_a_warning_on_one_of_the_nine_stops_with_nothing_installed(self) -> None:
        self.box.verify_result = (
            0,
            "/run/symbiont-units-x/symbiont-llm.service:30: Unknown key name 'ProtectClok' in section 'Service', ignoring.\n",
        )
        ok, evs, _ = self.run_once()
        self.assertFalse(ok)
        self.assertEqual(evs[-1]["step"], "units")
        self.assertIn("Unknown key name", evs[-1]["msg"])
        for name in UNIT_NAMES:
            self.assertFalse(self.path(f"{defaults.SYSTEMD_UNIT_DIR}/{name}").exists(), name)
        # D115: the step render-node reloads systemd for the device units' drop-ins before the
        # units are checked; after the rejected check nothing is reloaded
        at = next(i for i, c in enumerate(self.box.calls) if c[:2] == ("systemd-analyze", "verify"))
        after = self.box.calls[at:]
        self.assertFalse(any(c[:2] == ("systemctl", "daemon-reload") for c in after))

    def test_a_message_about_a_foreign_unit_with_exit_0_passes_and_is_recorded(self) -> None:
        message = "/usr/lib/systemd/system/other.service:5: Unknown key name 'Foo' in section 'Unit', ignoring."
        self.box.verify_result = (0, message + "\n")
        ok, evs, _ = self.run_once()
        self.assertTrue(ok, evs[-1])
        self.assertEqual(evs[-1]["data"]["verify_messages"], [message])

    def test_a_non_zero_exit_rejects(self) -> None:
        self.assertEqual(verify_rejection(1, "", ["a.service"]), ["exit 1"])
        self.assertEqual(verify_rejection(0, "x.service: fine\n", ["a.service"]), [])


if __name__ == "__main__":
    unittest.main()
