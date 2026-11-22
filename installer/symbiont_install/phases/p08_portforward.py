"""Phase 08_portforward: the Vault's and the Studio's ports on the LAN address (Plan 4.1; D83).

Per instance a socket on the LAN address (the first host of ``lan_subnet``) and a
``systemd-socket-proxyd`` service that carries each connection to the nginx of its VM, on the port
nginx publishes there. No DNAT, no MASQUERADE, no rule that forwards into or out of a bridge: the
forward chain stays as phase 06 left it, and phase 08 renders no rule and writes into no file of
another phase. Local Deep Research is left out of T06, so port 5000 gets no socket.

In this order, ``check()`` first: ``inputs`` (the config, the LAN address, the VMs' addresses);
``units`` (checked with ``systemd-analyze verify --recursive-errors=one`` in a root scratch
directory before they are installed; a socket whose service runs is stopped with it before a
change; a stale unit of this phase disabled and removed); ``start`` (the sockets enabled and
started). The sockets bind with ``FreeBind=yes`` before the LAN port holds its address and are
bound to no device, so no boot waits for them (row ``systemd_socket_bindtodevice``).

Verify: both sockets active and enabled; from the host a request to each port on the LAN address
is answered by nginx's challenge (401 with ``WWW-Authenticate: Basic``).

Gotchas: G6, G7 (superseded by D83), G26 (docs/troubleshooting.md).
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any

from symbiont_install import defaults, engine, files, network, stacks
from symbiont_install.phases.base import Phase, PhaseError
from symbiont_install.phases.p04_engine import verify_rejection
from symbiont_install.templates import render_template

UNIT_MODE = 0o644


def sandbox_text() -> str:
    """The engine's sandbox without PrivateNetwork: the proxy must reach the bridge."""
    return "\n".join(
        f"{d.key}={d.value}" for d in engine.sandbox(None) if d.key != "PrivateNetwork"
    )


def unit_names(key: str) -> tuple[str, str]:
    stem = defaults.PORT_PROXIES[key]
    return f"{stem}.socket", f"{stem}.service"


def all_units() -> list[str]:
    return [engine.unit_path(n) for key in defaults.PORT_PROXIES for n in unit_names(key)]


def render_units(
    lan_address: str, instances: dict[str, stacks.Instance]
) -> dict[str, tuple[str, int]]:
    """Path -> (text, mode) of each instance's socket and proxy."""
    out: dict[str, tuple[str, int]] = {}
    for key in defaults.PORT_PROXIES:
        inst = instances[key]
        socket, service = unit_names(key)
        values = {"instance": inst.product, "address": lan_address, "port": inst.port}
        out[engine.unit_path(socket)] = (
            render_template("portforward/port.socket.tmpl", values),
            UNIT_MODE,
        )
        proxy = {
            "instance": inst.product,
            "proxyd": defaults.SOCKET_PROXYD,
            "target": f"{inst.vm.address}:{inst.port}",
            "sandbox": sandbox_text(),
        }
        out[engine.unit_path(service)] = (
            render_template("portforward/port.service.tmpl", proxy),
            UNIT_MODE,
        )
    return out


class PortforwardPhase(Phase):
    id = "08_portforward"
    name = "portforward"
    title = "The Vault's and the Studio's ports on the LAN address"

    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self.lan: str | None = None
        self.instances: dict[str, stacks.Instance] = {}
        self.record: dict[str, Any] = {"changed": [], "removed": [], "verify": {}}

    @property
    def config(self):
        if self.ctx.config is None:
            raise PhaseError("inputs", "phase 08 needs config.json")
        return self.ctx.config

    def inputs(self, step: str) -> None:
        try:
            self.lan = network.lan_plan(self.config.lan_subnet).address
        except ValueError as exc:
            raise PhaseError(step, f"lan_subnet: {exc}") from exc
        self.instances = stacks.from_config(self.config)

    def wanted(self) -> dict[str, tuple[str, int]]:
        return render_units(self.lan, self.instances)

    def unit_state(self, verb: str, unit: str) -> str:
        r = self.ctx.runner.run(["systemctl", verb, unit], timeout=30, ok_codes=(0, 1, 3, 4))
        return r.stdout.strip()

    def _run(self, argv, step: str, *, ok_codes=(0,), timeout: float = 120.0):
        result = self.ctx.runner.run(argv, timeout=timeout, ok_codes=ok_codes)
        if not result.ok:
            last = (result.stderr.strip() or result.stdout.strip()).splitlines()[-3:]
            raise PhaseError(step, f"{argv[0]} exited {result.returncode}: {' / '.join(last)}")
        return result

    def check(self) -> bool:
        try:
            self.inputs("check")
        except PhaseError:
            return False
        host = self.ctx.host
        wanted = self.wanted()
        if not all(files.same(host, p, text, mode) for p, (text, mode) in wanted.items()):
            return False
        if any(host.path(p).exists() for p in all_units() if p not in wanted):
            return False
        for key in defaults.PORT_PROXIES:
            socket = unit_names(key)[0]
            if self.unit_state("is-enabled", socket) != "enabled":
                return False
            if self.unit_state("is-active", socket) != "active":
                return False
        return True

    def run(self) -> None:
        with self.step("inputs", pct=5, msg="the LAN address and the VMs' addresses"):
            self.inputs("inputs")
        if self.ctx.dry_run:
            self.ctx.emitter.emit(self.id, "units", "done", msg="dry run: nothing installed")
            return
        with self.step("units", pct=40, msg="each port's socket and proxy, checked first"):
            self._units("units")
        with self.step("start", pct=80, msg="the sockets enabled and started"):
            sockets = [unit_names(k)[0] for k in defaults.PORT_PROXIES]
            self._run(["systemctl", "enable", "--now", *sockets], "start")

    def _units(self, step: str) -> None:
        host = self.ctx.host
        wanted = self.wanted()
        names = [Path(p).name for p in wanted]
        run_dir = host.path("/run")
        run_dir.mkdir(parents=True, exist_ok=True)
        scratch = Path(tempfile.mkdtemp(prefix="symbiont-units-", dir=run_dir))  # mode 0700
        try:
            for path, (text, _mode) in wanted.items():
                (scratch / Path(path).name).write_text(text, encoding="utf-8")
            result = self.ctx.runner.run(
                ["systemd-analyze", "verify", "--recursive-errors=one"]
                + [str(scratch / n) for n in names],
                timeout=120,
                ok_codes=(0, 1),
            )
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        rejected = verify_rejection(
            result.returncode, (result.stdout + "\n" + result.stderr).strip(), names
        )
        if rejected:
            raise PhaseError(
                step,
                "systemd-analyze verify rejects the port units; nothing was installed: "
                + " / ".join(rejected[:5]),
            )
        for path, (text, mode) in wanted.items():
            name = Path(path).name
            if files.same(host, path, text, mode):
                continue
            if name.endswith(".socket") and self.unit_state("is-active", name) == "active":
                # a socket does not start while its service runs: both stop before the change
                service = name.removesuffix(".socket") + ".service"
                self._run(["systemctl", "stop", service, name], step, ok_codes=(0, 5))
            files.install(host, path, text, mode)
            self.record["changed"].append(path)
        stale = [p for p in all_units() if p not in wanted and host.path(p).exists()]
        if stale:
            stale_names = [Path(p).name for p in stale]
            self._run(["systemctl", "disable", "--now", *stale_names], step, ok_codes=(0, 1, 5))
            for path in stale:
                files.remove(host, path)
            self.record["removed"] = stale
        self._run(["systemctl", "daemon-reload"], step)

    def verify(self) -> None:
        if self.ctx.dry_run:
            return
        for key, inst in self.instances.items():
            socket = unit_names(key)[0]
            v: dict[str, Any] = {
                "active": self.unit_state("is-active", socket) == "active",
                "enabled": self.unit_state("is-enabled", socket) == "enabled",
            }
            status, headers, _ = stacks.http(
                self.ctx.host.urlopen, "GET", f"http://{self.lan}:{inst.port}/", timeout=30
            )
            challenge = {k.lower(): val for k, val in headers.items()}.get("www-authenticate", "")
            v["status"] = status
            v["challenge"] = challenge.startswith("Basic ")
            self.record["verify"][key] = v
            if not (v["active"] and v["enabled"] and status == 401 and v["challenge"]):
                raise PhaseError("verify", f"the {inst.product}'s port on the LAN address: {v}")

    def final_data(self) -> dict[str, Any]:
        return {
            "units_changed": self.record["changed"],
            "units_removed": self.record["removed"],
            "verify": self.record["verify"],
            "rules": "none (D83)",
        }


PHASE = PortforwardPhase
