"""Package work for phases 01 to 03: dpkg repair, lock waits, simulations and the removal guard.

Every package operation is preceded by a simulation (``apt-get -s``). A simulation that would
remove a package the phase does not name stops the phase before anything is applied (T03
handoff). Applying runs non-interactively and keeps modified configuration files:

- ``DEBIAN_FRONTEND=noninteractive``: no debconf prompt on the detached run (G37).
- ``NEEDRESTART_MODE=l``: needrestart lists what would need a restart and restarts nothing in the
  middle of an install; the phase reports whether a reboot is pending instead. needrestart reads
  the environment before its configuration (``/usr/sbin/needrestart`` lines 278 and 279 at
  3.6-7ubuntu4.6). Phase 01's file ``defaults.NEEDRESTART_CONF`` sets the same mode for every
  other apt run, Ubuntu's automatic upgrades among them (D118): without it the hook's ``-m u``
  gives Ubuntu's mode, which restarts on its own (lines 262 to 275).
- ``--force-confdef --force-confold``: a configuration file that a phase rendered stays.

Ubuntu's own apt services (``apt-daily``, ``apt-daily-upgrade`` with unattended-upgrades) may hold
the package locks when a phase starts (T02 status line 6). apt waits for the dpkg frontend lock
itself (``DPkg::Lock::Timeout``); ``apt-get update`` and ``dpkg --configure -a`` do not, so they
are retried while their output names a lock, up to ``defaults.APT_LOCK_TIMEOUT_S``. Waits use the
host's injected clock and sleep, so tests never wait (D62).
"""

from __future__ import annotations

import re
import shlex
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from symbiont_install import defaults
from symbiont_install.phases.base import PhaseError
from symbiont_install.proc import CommandResult

APT_ENV = {
    "DEBIAN_FRONTEND": "noninteractive",
    "NEEDRESTART_MODE": "l",
    "APT_LISTCHANGES_FRONTEND": "none",
}
LOCK_MARKERS = (
    "Could not get lock",
    "Unable to lock",
    "Unable to acquire the dpkg frontend lock",
    "is locked by another process",
)
LOCK_RETRY_S = 10.0
APPLY_TIMEOUT_S = 3600.0
UPDATE_TIMEOUT_S = 900.0

_INST = re.compile(r"^Inst (\S+) (?:\[(\S+)\] )?\((\S+)")
_REMOVE = re.compile(r"^(Remv|Purg) (\S+)(?: \[(\S+)\])?")
_SUMMARY = re.compile(
    r"^(\d+) upgraded, (\d+) newly installed, (\d+) to remove and (\d+) not upgraded\.$"
)
_HELD_HEADERS = ("kept back:", "deferred due to phasing:")


@dataclass
class Simulation:
    """What ``apt-get -s`` says it would do."""

    installs: list[tuple[str, str | None, str]] = field(default_factory=list)  # name, old, new
    removals: list[tuple[str, str | None]] = field(default_factory=list)  # name, version
    held: list[str] = field(default_factory=list)  # kept back or deferred by phasing
    summary: str | None = None

    @property
    def upgrades(self) -> list[tuple[str, str | None, str]]:
        return [i for i in self.installs if i[1] is not None]

    @property
    def new(self) -> list[tuple[str, str | None, str]]:
        return [i for i in self.installs if i[1] is None]

    @property
    def changes_nothing(self) -> bool:
        return not self.installs and not self.removals


def parse_simulation(text: str) -> Simulation:
    sim = Simulation()
    in_held = False
    for line in text.splitlines():
        if in_held:
            if line.startswith(" "):
                sim.held.extend(line.split())
                continue
            in_held = False
        if line.rstrip().endswith(_HELD_HEADERS):
            in_held = True
            continue
        if m := _INST.match(line):
            sim.installs.append((m[1], m[2], m[3]))
        elif m := _REMOVE.match(line):
            if m[2] not in (r[0] for r in sim.removals):
                sim.removals.append((m[2], m[3]))
        elif _SUMMARY.match(line.strip()):
            sim.summary = line.strip()
    return sim


def parse_dpkg_query(text: str) -> dict[str, tuple[str, str]]:
    """``dpkg-query -W -f '${Package}\\t${Version}\\t${db:Status-Abbrev}\\n'`` lines."""
    result: dict[str, tuple[str, str]] = {}
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and parts[0]:
            result[parts[0]] = (parts[1], parts[2].strip())
    return result


DPKG_QUERY_FORMAT = "${Package}\\t${Version}\\t${db:Status-Abbrev}\\n"


def installed(status: tuple[str, str] | None) -> bool:
    return status is not None and status[1].startswith("ii")


def absent(status: tuple[str, str] | None) -> bool:
    """Not installed and no configuration left (dpkg's ``un`` or ``pn``, or unknown)."""
    return status is None or (len(status[1]) >= 2 and status[1][1] == "n")


class Apt:
    """dpkg and apt through the phase's runner, with lock waits and the removal guard."""

    def __init__(self, phase) -> None:
        self.phase = phase
        self.ctx = phase.ctx
        self.runner = phase.ctx.runner
        self.host = phase.ctx.host

    def _run(
        self,
        argv: Sequence[str],
        step: str,
        *,
        timeout: float,
        ok_codes: Sequence[int] = (0,),
        retry_on_lock: bool = True,
    ) -> CommandResult:
        deadline = self.host.monotonic() + defaults.APT_LOCK_TIMEOUT_S
        waited = False
        while True:
            result = self.runner.run(argv, timeout=timeout, ok_codes=ok_codes, env=APT_ENV)
            if result.ok:
                return result
            text = result.stdout + result.stderr
            locked = any(marker in text for marker in LOCK_MARKERS)
            if retry_on_lock and locked and self.host.monotonic() < deadline:
                if not waited:
                    self.ctx.emitter.emit(
                        self.phase.id,
                        step,
                        "warning",
                        msg="waiting for the package lock (Ubuntu's own apt service runs)",
                    )
                    waited = True
                self.host.sleep(LOCK_RETRY_S)
                continue
            last = (result.stderr.strip() or result.stdout.strip()).splitlines()[-1:]
            detail = f": {last[0]}" if last else ""
            raise PhaseError(step, f"{shlex.join(argv)} exited {result.returncode}{detail}")

    # --- reading --------------------------------------------------------------------------

    def versions(self, packages: Iterable[str]) -> dict[str, tuple[str, str]]:
        """Version and dpkg status of each package dpkg knows; unknown ones are missing."""
        argv = ["dpkg-query", "-W", "-f", DPKG_QUERY_FORMAT, *packages]
        result = self.runner.run(argv, timeout=60, ok_codes=(0, 1))
        return parse_dpkg_query(result.stdout)

    def audit_clean(self) -> bool:
        result = self.runner.run(["dpkg", "--audit"], timeout=120, ok_codes=(0, 1))
        return result.ok and not result.stdout.strip()

    def simulate(self, args: Sequence[str], step: str) -> Simulation:
        result = self._run(["apt-get", "-s", *args], step, timeout=600)
        return parse_simulation(result.stdout)

    def reboot_required(self) -> bool:
        return self.host.path("/run/reboot-required").exists()

    # --- changing -------------------------------------------------------------------------

    def repair(self, step: str) -> None:
        """G36: finish a half-configured dpkg before any other package work."""
        self._run(["dpkg", "--configure", "-a"], step, timeout=APPLY_TIMEOUT_S)

    def update(self, step: str) -> None:
        self._run(["apt-get", "update"], step, timeout=UPDATE_TIMEOUT_S)

    def guard(self, sim: Simulation, allowed: Iterable[str], step: str) -> None:
        """Stop before anything changes if the simulation removes a package the plan names not."""
        allowed = set(allowed)
        unnamed = sorted(name for name, _ in sim.removals if name not in allowed)
        if unnamed:
            raise PhaseError(
                step,
                "the simulation would remove packages this phase does not name: "
                + ", ".join(unnamed)
                + "; nothing was changed",
            )

    def apply(self, args: Sequence[str], step: str) -> None:
        argv = [
            "apt-get",
            "-y",
            "-o",
            f"DPkg::Lock::Timeout={defaults.APT_LOCK_TIMEOUT_S}",
            "-o",
            "Dpkg::Options::=--force-confdef",
            "-o",
            "Dpkg::Options::=--force-confold",
            *args,
        ]
        self._run(argv, step, timeout=APPLY_TIMEOUT_S)

    def simulate_and_apply(
        self, args: Sequence[str], step: str, allowed_removals: Iterable[str] = ()
    ) -> Simulation:
        """Simulate, guard, and apply unless the simulation changes nothing or this is a dry run."""
        sim = self.simulate(args, step)
        self.guard(sim, allowed_removals, step)
        if sim.changes_nothing or self.ctx.dry_run:
            return sim
        self.apply(args, step)
        return sim
