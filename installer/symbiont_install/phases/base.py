"""Phase base class and the orchestration every phase runs under (Plan Section 6).

A phase is a class with ``id`` (``"02_network"``), ``name`` (``"network"``), ``title`` and three
methods:

``check()``
    True if the phase's end state is already in place. It runs first, every time (rule 1), so
    running a phase twice is safe and ``--phase all`` can be repeated (G36).
``run()``
    Brings the box to that end state. Work is split into named steps with :meth:`Phase.step`,
    which emits ``running`` and ``done`` events. Raise :class:`PhaseError` with the step name on
    failure.
``verify()``
    Proves the end state after ``run()`` (the "Verify step" column of Plan 4.1).

:func:`run_phase` wraps all three. Any exception, including ``NotImplementedError`` from a
placeholder phase, is turned into a ``failed`` event and a ``state.json`` entry with the failing
step and the last 50 log lines (rule 4). The run then stops cleanly instead of printing a
traceback.
"""

from __future__ import annotations

import contextlib
import sys
import traceback
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from symbiont_install.proc import Runner
from symbiont_install.progress import Emitter, LogTail

if TYPE_CHECKING:
    from symbiont_install.config import Config
    from symbiont_install.hw import Host
    from symbiont_install.state import StateStore


class PhaseError(Exception):
    """A phase failed in a known way at a named step."""

    def __init__(self, step: str | None, message: str) -> None:
        super().__init__(message)
        self.step = step


@dataclass
class Context:
    """What a phase may use. Nothing else: no globals, no machine literals."""

    emitter: Emitter
    runner: Runner
    host: Host
    log_tail: LogTail
    state_dir: Path
    state: StateStore | None = None  # None in --dry-run: nothing is written
    config: Config | None = None  # None only for phase 00 without --config
    dry_run: bool = False
    # The phases whose final data says ``reboot_due`` true, with what the restart changes, for
    # the invocation's summary line (T06a addendum 1, R20).
    reboot_due: list[tuple[str, str]] = field(default_factory=list)


class Phase:
    id: str = ""
    name: str = ""
    title: str = ""
    # What a user meets until the box restarts, where this phase's final data says
    # ``reboot_due`` true; the invocation's summary line carries it.
    reboot_effect: str = ""

    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx
        self.current_step: str | None = None

    def check(self) -> bool:
        raise NotImplementedError

    def run(self) -> None:
        raise NotImplementedError

    def verify(self) -> None:
        raise NotImplementedError

    def final_data(self) -> dict | None:
        """Data for the phase's final ``done`` event, on both paths (run, or already in place).

        For example the packages a phase changed, a pending reboot or the initramfs host keys.
        """
        return None

    @contextlib.contextmanager
    def step(self, name: str, pct: int | None = None, msg: str = "") -> Iterator[None]:
        """Emit ``running`` for a step, and ``done`` when the block finishes without error."""
        self.current_step = name
        self.ctx.emitter.emit(self.id, name, "running", pct=pct, msg=msg)
        yield
        self.ctx.emitter.emit(self.id, name, "done", pct=pct)


class PlaceholderPhase(Phase):
    """A phase from Plan 4.1 that a later session implements."""

    session: str = ""

    def check(self) -> bool:
        raise NotImplementedError(f"phase {self.id} is implemented in {self.session}")


def run_phase(phase: Phase, ctx: Context) -> bool:
    """Run one phase under the Section 6 rules. Returns True on success."""
    ctx.log_tail.clear()
    state = None if ctx.dry_run else ctx.state
    ctx.emitter.emit(phase.id, None, "running", msg=phase.title)
    if state is not None:
        state.mark_running(phase.id)
    try:
        if phase.check():
            phase.current_step = "report"
            data = phase.final_data()
            ctx.emitter.emit(
                phase.id, None, "done", pct=100, msg="already in place, nothing to do", data=data
            )
            if state is not None:
                state.mark_done(phase.id, "already in place")
            _note_reboot(ctx, phase, data)
            return True
        phase.run()
        phase.current_step = "verify"
        phase.verify()
        phase.current_step = "report"
        data = phase.final_data()
    except PhaseError as exc:
        step, message = exc.step or phase.current_step, str(exc)
    except NotImplementedError as exc:
        step, message = None, f"not implemented yet ({exc})"
    except KeyboardInterrupt:
        _record_failure(ctx, state, phase.id, phase.current_step, "interrupted")
        raise
    except Exception as exc:
        # Unexpected: keep the traceback for the support bundle, but stop cleanly.
        ctx.log_tail.add(traceback.format_exc())
        print(traceback.format_exc(), file=sys.stderr)
        step, message = phase.current_step, f"{type(exc).__name__}: {exc}"
    else:
        ctx.emitter.emit(phase.id, None, "done", pct=100, data=data)
        if state is not None:
            state.mark_done(phase.id)
        _note_reboot(ctx, phase, data)
        return True
    _record_failure(ctx, state, phase.id, step, message)
    return False


def _note_reboot(ctx: Context, phase: Phase, data: dict | None) -> None:
    if isinstance(data, dict) and data.get("reboot_due") is True:
        ctx.reboot_due.append((phase.id, phase.reboot_effect))


def summary_event(ctx: Context) -> None:
    """The invocation's summary line, only where a phase's final data says ``reboot_due`` true
    (T06a addendum 1, R20): every other invocation's output stays as it was."""
    if not ctx.reboot_due:
        return
    ids = [pid for pid, _ in ctx.reboot_due]
    effects = list(dict.fromkeys(effect for _, effect in ctx.reboot_due if effect))
    msg = f"done; a restart of the box is due ({', '.join(ids)})"
    if effects:
        msg += ". " + ". ".join(effects)
    ctx.emitter.emit("all", None, "done", pct=100, msg=msg, data={"reboot_due": ids})


def _record_failure(
    ctx: Context, state: StateStore | None, phase_id: str, step: str | None, message: str
) -> None:
    ctx.emitter.emit(phase_id, step, "failed", msg=message)
    if state is not None:
        # The message can quote command output; state.json gets it masked like the events.
        state.mark_failed(phase_id, step, ctx.emitter.redact(message), ctx.log_tail.lines())
