"""Phase 04_engine: the engine, ``symbiont-llm`` (Plan 4.1; D52, D68, D69; T04).

In this order:

1. ``backend``: ``auto`` becomes a backend after phase 01's packages (an Intel or AMD GPU with a
   Vulkan device that is not of type CPU gives ``vulkan``, no GPU gives ``cpu``); ``cuda`` stops
   here, nothing is downloaded (O14). The result is kept in ``engine.json`` for phase 05.
2. ``packages``: ``libgomp1`` (D52), after a simulation that may remove nothing.
3. ``archive``: the pinned release archive for the backend, by size and sha256 (D52); a
   difference removes the file and stops (no build from source without a decision).
4. ``unpack``: into ``ENGINE_DIR/<backend>/`` with tarfile's ``data`` filter.
5. ``version``: ``llama-server --version`` as the engine's account; build 12359 and a commit that
   is a prefix of the pinned commit, never the label (D52).
6. ``dirs``: the models, the secrets and the preset's directory.
7. ``key``: made on the box with ``secrets`` unless a key is there (a second run keeps it); it
   joins the redactor at once, so no output carries it.
8. ``units``: the nine units and the start helper, checked with ``systemd-analyze verify
   --recursive-errors=one`` in a scratch directory before anything is installed (R1); the
   preset with ``[*]`` only when none exists (phase 05 owns its content).
9. ``i915-timeout`` (T06a, D108): where a GPU's driver is i915 and the kernel has the
   parameter, ``/etc/modprobe.d/symbiont-i915.conf`` sets its request timeout off for the next
   start of the box; an image that lists ``i915.ko`` is rebuilt with phase 03's functions and
   checked (addendum 1, R18). The running device keeps its value until the box restarts, and
   the final data says ``reboot_due`` while it does.
10. ``start``: the router and its socket enabled and started; the two servers are phase 05's,
   which also restarts them after a change of their units (T06a, R4).

Verify: the router and its socket active; ``/health`` through the proxied port 200;
``/v1/models`` 401 without the key and with a wrong one, 200 with it; no port of the router
accepts a connection from the host's namespace but through the proxy (D68).

Gotchas: G3 (no container), G4, G5 (the default model stays loaded; phase 05), G28.
"""

from __future__ import annotations

import json
import re
import shutil
import stat
import tarfile
import tempfile
from pathlib import Path
from typing import Any

from symbiont_install import defaults, download, engine, files, hw, manifest, waits
from symbiont_install.apt import Apt, installed
from symbiont_install.phases.base import Phase, PhaseError
from symbiont_install.phases.p03_encryption import (
    initramfs_images,
    initramfs_listing,
    missing_entries,
    rebuild_initramfs,
)
from symbiont_install.state import atomic_write_text

PACKAGES = ("libgomp1",)
UNIT_COUNT = 9
# T06a, D108 (addendum 1): the running value of i915's request timeout, the module in an
# initramfs image, and the option file inside one.
I915_PARAM = "module/i915/parameters/request_timeout_ms"
I915_MODULE_RE = re.compile(r"(^|/)i915\.ko(\.(zst|xz|gz))?$")
I915_CONF_RE = re.compile(r"(^|/)" + re.escape(defaults.I915_MODPROBE_CONF.lstrip("/")) + "$")
I915_EFFECT = "Until the box restarts, long requests on the GPU can come back wrong, with no error"


def verify_rejection(returncode: int, output: str, names: list[str]) -> list[str]:
    """R1: a non-zero exit, or every message line that names one of our units (an unknown
    directive is only such a warning, and systemd would ignore the line)."""
    ours = [line for line in output.splitlines() if any(n in line for n in names)]
    if returncode != 0 and not ours:
        ours = [line for line in output.splitlines() if line.strip()][-5:] or [f"exit {returncode}"]
    return ours


class EnginePhase(Phase):
    id = "04_engine"
    name = "engine"
    title = "Engine (symbiont-llm)"
    reboot_effect = I915_EFFECT

    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self.apt = Apt(self)
        self.backend: str | None = None
        self.reason: str | None = None
        self.render_nodes: list[str] = []
        self.graphics: dict[str, Any] = {}
        self.i915: dict[str, Any] | None = None
        self.key: str | None = None
        self.record: dict[str, Any] = {
            "packages": {"installed": []},
            "archive_fetched": False,
            "key": None,
            "units_changed": [],
            "verify_messages": [],
        }
        self.codes: dict[str, Any] = {}
        self.namespace: dict[str, Any] | None = None

    # --- inputs ---------------------------------------------------------------------------

    @property
    def config(self):
        if self.ctx.config is None:
            raise PhaseError("backend", "phase 04 needs config.json")
        return self.ctx.config

    def resolve(self, step: str) -> None:
        try:
            graphics = hw.detect_gpus(self.ctx.host)
        except Exception as exc:  # noqa: BLE001 - detection failures are this step's failure
            raise PhaseError(step, f"cannot detect the GPU: {exc}") from exc
        try:
            self.backend, self.reason = engine.resolve_backend(self.config.backend, graphics)
        except engine.EngineError as exc:
            raise PhaseError(step, str(exc)) from exc
        self.graphics = graphics
        self.render_nodes = list(graphics.get("render_nodes") or [])

    def servers(self) -> dict[str, manifest.Entry]:
        entries = manifest.load()
        out = {}
        for role in ("embed", "rerank"):
            found = manifest.by_role(entries, role)
            if found:
                out[role] = found[0]
        return out

    def wanted(self) -> dict[str, tuple[str, int]]:
        return engine.render_units(self.backend, self.render_nodes, self.servers())

    def gpu_nodes(self) -> list[str]:
        """The render nodes the router's unit names (its device lines; the vulkan backend)."""
        return list(self.render_nodes) if self.backend == "vulkan" else []

    def archive(self) -> engine.Archive:
        return engine.ARCHIVES[self.backend]

    def dest(self) -> Path:
        return self.ctx.host.path(f"{defaults.ENGINE_DIR}/{self.backend}")

    def key_status(self) -> str | None:
        """The kept key, if the key file holds one valid line."""
        return engine.read_key(files.read(self.ctx.host, engine.key_path()))

    def key_mode_ok(self) -> bool:
        try:
            st = self.ctx.host.path(engine.key_path()).lstat()
        except FileNotFoundError:
            return False
        return stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode) == 0o600

    def unit_state(self, verb: str, unit: str) -> str:
        result = self.ctx.runner.run(["systemctl", verb, unit], timeout=30, ok_codes=(0, 1, 3, 4))
        return result.stdout.strip()

    def _run(self, argv, step, *, ok_codes=(0,), timeout=120.0):
        result = self.ctx.runner.run(argv, timeout=timeout, ok_codes=ok_codes)
        if not result.ok:
            last = (result.stderr.strip() or result.stdout.strip()).splitlines()[-3:]
            raise PhaseError(step, f"{argv[0]} exited {result.returncode}: {' / '.join(last)}")
        return result

    def _start_watched(self, argv, step, what):
        """An engine unit's start as a report (D96 point 3, D104): no timeout of ours; one
        running event per measured duration that passes with the start still working."""
        return waits.watch(
            lambda: self._run(argv, step, timeout=None),
            what=what,
            measured_s=defaults.ENGINE_START_MEASURED_S,
            report=lambda msg, data: self.ctx.emitter.emit(
                self.id, step, "running", msg=msg, data=data
            ),
            monotonic=self.ctx.host.monotonic,
            wait=self.ctx.host.wait,
        )

    # --- the render nodes' device units (T06a, D115, D117; addendum 3) ---------------------

    def render_files(self) -> dict[str, tuple[str, int]]:
        """Path -> (text, mode): the udev rule and each node's drop-in; none without a node."""
        nodes = self.gpu_nodes()
        if not nodes:
            return {}
        out = {defaults.RENDER_RULE_FILE: (engine.render_render_rule(), 0o644)}
        for unit in engine.device_units(nodes):
            out[engine.device_wait_path(unit)] = (engine.render_device_wait(), 0o644)
        return out

    def device_state(self, unit: str) -> dict[str, str]:
        props = ("ActiveState", "SubState", "JobRunningTimeoutUSec")
        result = self.ctx.runner.run(
            ["systemctl", "show", unit, *(a for p in props for a in ("-p", p))],
            timeout=30,
            ok_codes=(0, 1),
        )
        return dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)

    @staticmethod
    def device_ok(state: dict[str, str]) -> bool:
        return state.get("ActiveState") == "active" and state.get("JobRunningTimeoutUSec") == (
            "infinity"
        )

    def devices_in_place(self) -> bool:
        host = self.ctx.host
        for path, (text, mode) in self.render_files().items():
            if not files.same(host, path, text, mode):
                return False
        return all(
            self.device_ok(self.device_state(u)) for u in engine.device_units(self.gpu_nodes())
        )

    def _udev(self, argv: list[str], step: str, what: str) -> float:
        """A udev call through the wait reports (R36): no measured duration yet, so its report
        says "not measured"; it ends by itself and nothing of ours ends it (D96). Its seconds,
        the first measurement, go into the record."""
        start = self.ctx.host.monotonic()
        waits.watch(
            lambda: self._run(argv, step, timeout=None),
            what=what,
            measured_s=None,
            report=lambda msg, data: self.ctx.emitter.emit(
                self.id, step, "running", msg=msg, data=data
            ),
            monotonic=self.ctx.host.monotonic,
            wait=self.ctx.host.wait,
            unmeasured=f"{what}: not measured; waited for without a measured duration (R36)",
        )
        return round(self.ctx.host.monotonic() - start, 3)

    def _render_node(self) -> None:
        step = "render-node"
        nodes = self.gpu_nodes()
        units = engine.device_units(nodes)
        data: dict[str, Any] = {"nodes": nodes, "device_units": units}
        if not nodes:
            msg = "no render node on this backend: the router waits for no device"
            self.record["render_node"] = data
            self.ctx.emitter.emit(self.id, step, "done", pct=60, msg=msg, data=data)
            return
        host = self.ctx.host
        changed = [p for p, (t, m) in self.render_files().items() if files.install(host, p, t, m)]
        data["changed"] = changed
        if changed:
            self._run(["systemctl", "daemon-reload"], step)
        before = {u: self.device_state(u) for u in units}
        if defaults.RENDER_RULE_FILE in changed or not all(
            s.get("ActiveState") == "active" for s in before.values()
        ):
            data["udev_reload_s"] = self._udev(
                ["udevadm", "control", "--reload"], step, "udev's rules reloaded"
            )
            data["udev_trigger_s"] = self._udev(
                ["udevadm", "trigger", "--action=change", "--subsystem-match=drm",
                 "--sysname-match=renderD*", "--settle"],
                step,
                "udev's change event for the render nodes",
            )  # fmt: skip
        states = {u: self.device_state(u) for u in units}
        data["states"] = states
        self.record["render_node"] = data
        unlimited = {
            u: s for u, s in states.items() if s.get("JobRunningTimeoutUSec") != "infinity"
        }
        if unlimited:
            raise PhaseError(
                step,
                "the wait for a render node's device unit is not without limit after its drop-in "
                "(D117): " + "; ".join(f"{u}: {s}" for u, s in unlimited.items()),
            )
        # R38: a node that has not come is no failure here; the router's start waits for its
        # device unit with no limit, and the start step's reports name the unit it waits for.
        absent = [u for u, s in states.items() if s.get("ActiveState") != "active"]
        msg = f"the router waits for {', '.join(units)}, with no limit on the wait (D115, D117)"
        if absent:
            msg += f"; not active yet: {', '.join(absent)}, the router's start waits for it"
        self.ctx.emitter.emit(self.id, step, "done", pct=60, msg=msg, data=data)

    def _router_what(self, verb: str) -> str:
        units = engine.device_units(self.gpu_nodes())
        router = engine.ROLES["chat"].unit
        return f"{router} {verb}" + (f" after {', '.join(units)}" if units else "")

    # --- the i915 request timeout (T06a, D108; addendum 1) ---------------------------------

    def gpu_driver(self) -> tuple[bool, str | None]:
        """(whether the box has a GPU, the driver that decides): i915 where any GPU is on it."""
        drivers = [g.get("driver") for g in self.graphics.get("gpus") or []]
        if not drivers:
            return False, None
        return True, "i915" if "i915" in drivers else drivers[0]

    def running_timeout(self) -> tuple[bool, int | None]:
        """(whether the kernel has the parameter, its running value in ms)."""
        path = self.ctx.host.sys(I915_PARAM)
        if not path.exists():
            return False, None
        text = self.ctx.host.read(path)
        return True, int(text) if text and text.isdigit() else None

    def i915_images(self, step: str) -> list[tuple[str, list[str]]]:
        """The images that list i915.ko, with the lines of their listings that matter here. An
        image whose size and mtime are those of its last listing is not listed again (its
        verdicts are kept in engine.json), so that a further invocation lists nothing."""
        host = self.ctx.host
        state = engine.read_state(self.ctx.state_dir) or {}
        kept = state.get("initramfs") if isinstance(state.get("initramfs"), dict) else {}
        seen: dict[str, Any] = {}
        out = []
        for image in initramfs_images(host):
            st = host.path(image).stat()
            mark = {"size": st.st_size, "mtime_ns": st.st_mtime_ns}
            old = kept.get(image) or {}
            if {k: old.get(k) for k in mark} == mark and "module" in old:
                module, conf = old["module"], old["conf"]
            else:
                listed = initramfs_listing(self.ctx.runner, host, image, step)
                module = any(I915_MODULE_RE.search(p) for p in listed)
                conf = any(I915_CONF_RE.search(p) for p in listed)
            seen[image] = {**mark, "module": module, "conf": conf}
            if module:
                out.append((image, [defaults.I915_MODPROBE_CONF.lstrip("/")] if conf else []))
        if state and seen != kept:
            state["initramfs"] = seen
            self._save_state(state)
        return out

    def i915_case(self) -> dict[str, Any] | None:
        """None where the step writes nothing; else the running value (the file's case)."""
        any_gpu, driver = self.gpu_driver()
        if not any_gpu:
            return {
                "msg": "no GPU: no request timeout of i915 to set",
                "data": {"driver": None, "reboot_due": False},
            }
        if driver is None:
            return {
                "msg": "the GPU has no driver bound: no request timeout of i915 to set",
                "data": {"driver": None, "reboot_due": False},
            }
        if driver != "i915":
            return {
                "msg": f"the GPU's driver is {driver}: no request timeout of i915 to set",
                "data": {"driver": driver, "reboot_due": False},
            }
        has, running = self.running_timeout()
        if not has:
            return {
                "msg": "this kernel's i915 driver has no request timeout (built without it): "
                "nothing to set",
                "data": {"driver": "i915", "request_timeout_ms": None, "reboot_due": False},
            }
        due = running != defaults.I915_REQUEST_TIMEOUT_MS
        data = {
            "driver": "i915",
            "file": defaults.I915_MODPROBE_CONF,
            "request_timeout_ms": defaults.I915_REQUEST_TIMEOUT_MS,
            "running_ms": running,
            "reboot_due": due,
        }
        msg = (
            "the GPU's request timeout is set off for the next start of the box. "
            f"{I915_EFFECT}: restart the box before long work"
            if due
            else "the GPU's request timeout is off, as the running driver has it"
        )
        return {"msg": msg, "data": data, "write": True}

    def i915_in_place(self) -> bool:
        case = self.i915_case()
        self.i915 = case
        if not case.get("write"):
            return True
        host = self.ctx.host
        if not files.same(host, defaults.I915_MODPROBE_CONF, engine.render_i915_conf(), 0o644):
            return False
        try:
            images = self.i915_images("check")
        except PhaseError:
            return False
        return all(any(I915_CONF_RE.search(p) for p in listed) for _, listed in images)

    def _i915(self) -> None:
        step = "i915-timeout"
        case = self.i915_case()
        self.i915 = case
        if case.get("write"):
            host = self.ctx.host
            files.install(host, defaults.I915_MODPROBE_CONF, engine.render_i915_conf(), 0o644)
            images = self.i915_images(step)
            if images and not all(any(I915_CONF_RE.search(p) for p in ls) for _, ls in images):
                rebuild_initramfs(self.ctx.runner, step)
                self._i915_verify_images(step)
        self.ctx.emitter.emit(self.id, step, "done", pct=85, msg=case["msg"], data=case["data"])

    def _i915_verify_images(self, step: str) -> None:
        """After the rebuild: every image that lists i915.ko lists the file, and every image
        holds phase 03's entries where phase 03 installed the unlock (its unlock.json)."""
        unlock = (self.ctx.state_dir / defaults.UNLOCK_FILE).is_file()
        state = engine.read_state(self.ctx.state_dir) or {}
        kept: dict[str, Any] = {}
        for image in initramfs_images(self.ctx.host):
            listed = initramfs_listing(self.ctx.runner, self.ctx.host, image, step)
            entries = missing_entries(listed) if unlock else []
            module = any(I915_MODULE_RE.search(p) for p in listed)
            st = self.ctx.host.path(image).stat()
            kept[image] = {
                "size": st.st_size,
                "mtime_ns": st.st_mtime_ns,
                "module": module,
                "conf": any(I915_CONF_RE.search(p) for p in listed),
            }
            conf = (
                []
                if not module or any(I915_CONF_RE.search(p) for p in listed)
                else [defaults.I915_MODPROBE_CONF]
            )
            if entries:
                raise PhaseError(
                    step,
                    f"{image} lacks after the rebuild: {', '.join(entries + conf)}; do not restart "
                    "the box before phase 03 has run again (symbiont-install --phase "
                    "03_encryption): without them the disk cannot be unlocked over the network",
                )
            if conf:
                raise PhaseError(
                    step,
                    f"{image} lacks after the rebuild: {conf[0]}; the GPU's request timeout "
                    "does not reach the i915 module that this image loads",
                )
        if state:
            state["initramfs"] = kept
            self._save_state(state)

    # --- the phase ------------------------------------------------------------------------

    def check(self) -> bool:
        try:
            self.resolve("check")
        except PhaseError:
            return False
        state = engine.read_state(self.ctx.state_dir)
        if not state or state.get("backend") != self.backend:
            return False
        if state.get("archive", {}).get("name") != self.archive().name:
            return False
        if state.get("build") != engine.BUILD or state.get("verified") is not True:
            return False  # a phase whose verify failed runs again
        versions = self.apt.versions(PACKAGES)
        if not all(installed(versions.get(p)) for p in PACKAGES):
            return False
        dest = self.dest()
        if not dest.is_dir() or engine.tree_digest(dest) != state.get("tree_digest"):
            return False
        key = self.key_status()
        if key is None or not self.key_mode_ok():
            return False
        self.key = key
        self.ctx.emitter.add_secret(key)
        host = self.ctx.host
        for path, (text, mode) in self.wanted().items():
            if not files.same(host, path, text, mode):
                return False
        if not host.path(engine.preset_path()).is_file():
            return False
        chat = engine.ROLES["chat"]
        for unit in (chat.unit, chat.socket):
            if self.unit_state("is-enabled", unit) != "enabled":
                return False
            if self.unit_state("is-active", unit) != "active":
                return False
        if not self.i915_in_place():
            return False
        if not self.devices_in_place():
            return False
        self.record["key"] = "kept"
        return True

    def run(self) -> None:
        dry = self.ctx.dry_run
        with self.step("backend", pct=5, msg="the engine build for this box"):
            self.resolve("backend")
            self.ctx.emitter.emit(
                self.id, "backend", "running", msg=f"{self.backend}: {self.reason}"
            )
        with self.step("packages", pct=10, msg="libgomp1 (D52)"):
            sim = self.apt.simulate_and_apply(("install", *PACKAGES), "packages")
            self.record["packages"]["installed"] = [[n, new] for n, _old, new in sim.new]
        if dry:
            self.ctx.emitter.emit(
                self.id,
                "archive",
                "done",
                msg=f"dry run: would install {self.archive().name} and {UNIT_COUNT} units",
            )
            return
        with self.step("archive", pct=20, msg=self.archive().name):
            self._archive()
        with self.step("unpack", pct=35, msg=f"into {defaults.ENGINE_DIR}/{self.backend}"):
            digest = self._unpack()
        with self.step("version", pct=45, msg=f"build {engine.BUILD} at {engine.COMMIT[:9]}"):
            commit = self._version()
            self._write_state(digest, commit)
        with self.step("dirs", pct=50, msg="the models, the secrets, the preset"):
            self._dirs()
        with self.step("key", pct=55, msg="the engine's API key, made on this box"):
            self._key()
        self.ctx.emitter.emit(
            self.id, "render-node", "running", pct=60, msg="the router waits for its render nodes"
        )
        self.current_step = "render-node"
        self._render_node()
        with self.step(
            "units", pct=65, msg=f"{UNIT_COUNT} units, checked before they are installed"
        ):
            self._units()
        self.ctx.emitter.emit(
            self.id, "i915-timeout", "running", pct=85, msg="the GPU's request timeout (D108)"
        )
        self.current_step = "i915-timeout"
        self._i915()
        with self.step("start", pct=90, msg="the router and its socket"):
            self._start()

    def _archive(self) -> None:
        host, arch = self.ctx.host, self.archive()
        target = host.path(f"{defaults.ENGINE_ARCHIVE_DIR}/{arch.name}")
        if target.is_file() and target.stat().st_size == arch.size:
            if download.sha256_file(target) == arch.sha256:
                return
            target.unlink()
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
        try:
            download.fetch(
                arch.url,
                target,
                arch.size,
                arch.sha256,
                urlopen=host.urlopen,
                sleep=host.sleep,
                monotonic=host.monotonic,
                read_timeout=defaults.DOWNLOAD_READ_TIMEOUT_S,
                retries=defaults.DOWNLOAD_RETRIES,
                retry_wait=defaults.DOWNLOAD_RETRY_WAIT_S,
            )
        except download.DownloadError as exc:
            suffix = "; no build from source without a decision" if exc.kind == "mismatch" else ""
            raise PhaseError("archive", f"{arch.name}: {exc}{suffix}") from exc
        self.record["archive_fetched"] = True

    def _unpack(self) -> str:
        host, arch = self.ctx.host, self.archive()
        dest = self.dest()
        state = engine.read_state(self.ctx.state_dir) or {}
        if (
            dest.is_dir()
            and state.get("backend") == self.backend
            and engine.tree_digest(dest) == state.get("tree_digest")
        ):
            return state["tree_digest"]
        source = host.path(f"{defaults.ENGINE_ARCHIVE_DIR}/{arch.name}")
        tmp = dest.with_name(f".{dest.name}.new")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True, mode=0o755)
        try:
            with tarfile.open(source) as tar:
                tar.extractall(tmp, filter="data")
        except (tarfile.TarError, OSError) as exc:
            shutil.rmtree(tmp, ignore_errors=True)
            raise PhaseError("unpack", f"{arch.name} does not unpack: {exc}") from exc
        if not (tmp / engine.TOP_DIR / "llama-server").is_file():
            shutil.rmtree(tmp, ignore_errors=True)
            raise PhaseError("unpack", f"{arch.name} holds no {engine.TOP_DIR}/llama-server")
        shutil.rmtree(dest, ignore_errors=True)
        tmp.replace(dest)
        return engine.tree_digest(dest)

    def _version(self) -> str:
        server = str(self.ctx.host.path(engine.server_path(self.backend)))
        result = self.ctx.runner.run(
            ["runuser", "-u", defaults.ENGINE_USER, "--", server, "--version"],
            timeout=120,
            ok_codes=(0, 1),
        )
        # R2: at the pin the version line goes to stderr.
        try:
            _build, commit = engine.check_version(result.stderr + "\n" + result.stdout)
        except engine.EngineError as exc:
            shutil.rmtree(self.dest(), ignore_errors=True)
            raise PhaseError("version", f"{exc}; the unpacked tree was removed") from exc
        return commit

    def _write_state(self, digest: str, commit: str) -> None:
        arch = self.archive()
        data = {
            "schema_version": 1,
            "backend": self.backend,
            "backend_reason": self.reason,
            "archive": {"name": arch.name, "size": arch.size, "sha256": arch.sha256},
            "build": engine.BUILD,
            "commit": commit,
            "server": engine.server_path(self.backend),
            "bench": engine.bench_path(self.backend),
            "tree_digest": digest,
            "render_nodes": self.render_nodes,
            "verified": False,
        }
        self._save_state(data)

    def _save_state(self, data: dict[str, Any]) -> None:
        atomic_write_text(
            self.ctx.state_dir / defaults.ENGINE_FILE, json.dumps(data, indent=2) + "\n"
        )

    def _dirs(self) -> None:
        host = self.ctx.host
        for path, mode in (
            (defaults.MODELS_DIR, 0o755),
            (str(Path(defaults.SECRETS_DIR).parent), 0o755),
            (defaults.SECRETS_DIR, 0o700),
            (defaults.ENGINE_CONF_DIR, 0o755),
        ):
            target = host.path(path)
            target.mkdir(parents=True, exist_ok=True, mode=mode)
            target.chmod(mode)

    def _key(self) -> None:
        host = self.ctx.host
        key = self.key_status()
        if key is not None:
            if not self.key_mode_ok():
                host.path(engine.key_path()).chmod(0o600)
            self.record["key"] = "kept"
        else:
            key = engine.new_key()
            self.ctx.emitter.add_secret(key)
            files.install(host, engine.key_path(), engine.render_key(key), 0o600)
            self.record["key"] = "created"
        self.key = key
        self.ctx.emitter.add_secret(key)

    def _units(self) -> None:
        host = self.ctx.host
        wanted = self.wanted()
        units = {p: v for p, v in wanted.items() if p != defaults.ENGINE_HELPER}
        if files.install(host, defaults.ENGINE_HELPER, *wanted[defaults.ENGINE_HELPER]):
            self.record["units_changed"].append(defaults.ENGINE_HELPER)
        run_dir = host.path("/run")
        run_dir.mkdir(parents=True, exist_ok=True)
        scratch = Path(tempfile.mkdtemp(prefix="symbiont-units-", dir=run_dir))  # mode 0700
        names = [Path(p).name for p in units]
        try:
            for path, (text, _mode) in units.items():
                (scratch / Path(path).name).write_text(text, encoding="utf-8")
            result = self.ctx.runner.run(
                ["systemd-analyze", "verify", "--recursive-errors=one"]
                + [str(scratch / n) for n in names],
                timeout=120,
                ok_codes=(0, 1),
            )
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        output = (result.stdout + "\n" + result.stderr).strip()
        rejected = verify_rejection(result.returncode, output, names)
        others = [line for line in output.splitlines() if line.strip() and line not in rejected]
        self.record["verify_messages"] = others
        if rejected:
            raise PhaseError(
                "units",
                "systemd-analyze verify rejects the units; nothing was installed: "
                + " / ".join(rejected[:5]),
            )
        for path, (text, mode) in units.items():
            if files.install(host, path, text, mode):
                self.record["units_changed"].append(path)
        if not host.path(engine.preset_path()).exists():
            files.install(host, engine.preset_path(), engine.render_preset([]), 0o644)
        self._run(["systemctl", "daemon-reload"], "units")
        # R4 (T06a): the router only; the two servers read phase 05's files, so phase 05 alone
        # starts and restarts them, after it has written those files.
        router = engine.ROLES["chat"].unit
        if any(Path(p).name == router for p in self.record["units_changed"]):
            self._start_watched(
                ["systemctl", "try-restart", router], "units", self._router_what("restarts")
            )

    def _start(self) -> None:
        chat = engine.ROLES["chat"]
        self._start_watched(
            ["systemctl", "enable", "--now", chat.unit, chat.socket],
            "start",
            self._router_what("starts"),
        )

    def verify(self) -> None:
        if self.ctx.dry_run:
            return
        host, chat = self.ctx.host, engine.ROLES["chat"]
        for unit in (chat.unit, chat.socket):
            if self.unit_state("is-active", unit) != "active":
                raise PhaseError("verify", f"{unit} is not active")
        self._verify_devices()
        status, _ = engine.request(host.urlopen, "GET", engine.url("chat", "/health"))
        if status != 200:
            raise PhaseError("verify", f"/health through the proxied port answered {status}")
        self.codes = engine.key_codes(host.urlopen, "chat", self.key)
        if self.codes != engine.KEY_CODES_OK:
            raise PhaseError("verify", f"/v1/models answered {self.codes}, expected 401, 401, 200")
        self.namespace = engine.probe(host, self.ctx.runner, ["chat"], self.config.lan_subnet)
        if not self.namespace["ok"]:
            raise PhaseError(
                "verify",
                "an engine port answers from the host's namespace other than through the proxy, "
                f"or a namespace is shared: {self.namespace['accepted']}",
            )
        state = engine.read_state(self.ctx.state_dir) or {}
        state["verified"] = True
        self._save_state(state)

    def _verify_devices(self) -> None:
        """R37, R38: the router's Requires= and After= name each node's device unit, read back
        from systemd; each device unit is active and its JobRunningTimeoutUSec reads infinity."""
        units = engine.device_units(self.gpu_nodes())
        if not units:
            return
        router = engine.ROLES["chat"].unit
        result = self.ctx.runner.run(
            ["systemctl", "show", router, "-p", "Requires", "-p", "After"],
            timeout=30,
            ok_codes=(0, 1),
        )
        props = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
        for prop in ("Requires", "After"):
            missing = [u for u in units if u not in props.get(prop, "").split()]
            if missing:
                raise PhaseError("verify", f"{router}'s {prop}= does not name {', '.join(missing)}")
        for unit in units:
            state = self.device_state(unit)
            if not self.device_ok(state):
                raise PhaseError("verify", f"{unit}: {state}, not active with infinity")

    def final_data(self) -> dict[str, Any]:
        arch = engine.ARCHIVES.get(self.backend) if self.backend else None
        versions = self.apt.versions(PACKAGES)
        return {
            "backend": self.backend,
            "backend_reason": self.reason,
            "archive": {"name": arch.name, "size": arch.size, "sha256": arch.sha256}
            if arch
            else None,
            "archive_fetched": self.record["archive_fetched"],
            "build": engine.BUILD,
            "packages": self.record["packages"],
            "named": {p: versions[p][0] for p in PACKAGES if p in versions},
            "key_file": self.record["key"],  # created or kept; never a value or a hash
            "units_changed": self.record["units_changed"],
            "verify_messages": self.record["verify_messages"],
            "key_codes": self.codes,
            "namespace": self.namespace,
            "render_node": self.record.get("render_node"),
            **self.reboot_data(),
        }

    def reboot_data(self) -> dict[str, Any]:
        """``i915`` with the step's data; ``reboot_due`` and, while it is, its reason."""
        case = self.i915 or {}
        data = case.get("data") or {}
        out: dict[str, Any] = {"i915": data or None, "reboot_due": bool(data.get("reboot_due"))}
        if out["reboot_due"]:
            out["reboot_reason"] = (
                "the GPU's request timeout is off from the next start of the box and still "
                f"{data.get('running_ms')} ms now. {I915_EFFECT}: restart the box before long work"
            )
        return out


PHASE = EnginePhase
