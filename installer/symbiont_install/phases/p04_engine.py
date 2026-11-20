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
9. ``start``: the router and its socket enabled and started; the two servers are phase 05's.

Verify: the router and its socket active; ``/health`` through the proxied port 200;
``/v1/models`` 401 without the key and with a wrong one, 200 with it; no port of the router
accepts a connection from the host's namespace but through the proxy (D68).

Gotchas: G3 (no container), G4, G5 (the default model stays loaded; phase 05), G28.
"""

from __future__ import annotations

import json
import shutil
import stat
import tarfile
import tempfile
from pathlib import Path
from typing import Any

from symbiont_install import defaults, download, engine, files, hw, manifest
from symbiont_install.apt import Apt, installed
from symbiont_install.phases.base import Phase, PhaseError
from symbiont_install.state import atomic_write_text

PACKAGES = ("libgomp1",)
UNIT_COUNT = 9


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

    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self.apt = Apt(self)
        self.backend: str | None = None
        self.reason: str | None = None
        self.render_nodes: list[str] = []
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
        with self.step(
            "units", pct=65, msg=f"{UNIT_COUNT} units, checked before they are installed"
        ):
            self._units()
        with self.step("start", pct=80, msg="the router and its socket"):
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
        for path in self.record["units_changed"]:
            name = Path(path).name
            if name.endswith(".service") and not name.startswith(
                tuple(defaults.ENGINE_PROXIES.values())
            ):
                self._run(["systemctl", "try-restart", name], "units", timeout=600)

    def _start(self) -> None:
        chat = engine.ROLES["chat"]
        self._run(
            ["systemctl", "enable", "--now", chat.unit, chat.socket],
            "start",
            timeout=defaults.ENGINE_START_TIMEOUT_S + 120,
        )

    def verify(self) -> None:
        if self.ctx.dry_run:
            return
        host, chat = self.ctx.host, engine.ROLES["chat"]
        for unit in (chat.unit, chat.socket):
            if self.unit_state("is-active", unit) != "active":
                raise PhaseError("verify", f"{unit} is not active")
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
        }


PHASE = EnginePhase
