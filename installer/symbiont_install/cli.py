"""Command line of ``symbiont-install`` (Plan Section 6).

``sudo python3 -m symbiont_install --config /opt/symbiont/config.json [--phase NAME|all]
[--resume] [--dry-run]``

- stdout carries only JSON-lines progress, and stderr carries human-readable diagnostics.
- ``--config`` is required, except for ``--phase preflight`` alone. That is the Companion's
  connection test, which runs before the wizard has produced a config.
- ``--dry-run`` writes nothing: no state, no lock, no progress file, no ``hardware.json``.
- ``--resume`` skips phases that ``state.json`` records as done.
- ``--state-dir`` overrides the state directory (development and tests).
- SIGHUP is ignored, so the run survives the SSH session ending (G36).

Exit codes: 0 success, 1 a phase failed, 2 usage, config or state-file error, 3 another installer
run holds the lock.
"""

from __future__ import annotations

import argparse
import contextlib
import signal
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import IO

from symbiont_install import __version__, defaults, phases
from symbiont_install.config import Config, ConfigError, load_config
from symbiont_install.hw import Host
from symbiont_install.phases.base import Context, run_phase, summary_event
from symbiont_install.proc import Runner
from symbiont_install.progress import Emitter, LogTail, Redactor
from symbiont_install.state import StateCorrupt, StateLocked, StateStore

EXIT_OK = 0
EXIT_PHASE_FAILED = 1
EXIT_USAGE = 2
EXIT_LOCKED = 3

PREFLIGHT_ID = "00_preflight"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="symbiont-install",
        description="SymbiontOS installer. Progress is printed as JSON lines on stdout.",
    )
    parser.add_argument("--config", type=Path, help="path to config.json (mode 600)")
    parser.add_argument(
        "--phase", default="all", help="phase id, number or name, or 'all' (default: all)"
    )
    parser.add_argument("--resume", action="store_true", help="skip phases already done")
    parser.add_argument("--dry-run", action="store_true", help="detect and report, write nothing")
    parser.add_argument(
        "--state-dir",
        type=Path,
        default=Path(defaults.STATE_DIR),
        help=f"state directory (default: {defaults.STATE_DIR})",
    )
    parser.add_argument("--version", action="version", version=f"symbiont-install {__version__}")
    return parser


def _err(message: str) -> None:
    print(f"symbiont-install: {message}", file=sys.stderr)


def main(
    argv: Sequence[str] | None = None,
    *,
    host: Host | None = None,
    stdout: IO[str] | None = None,
    handle_signals: bool = True,
) -> int:
    args = build_parser().parse_args(argv)
    if handle_signals:
        signal.signal(signal.SIGHUP, signal.SIG_IGN)

    try:
        selected = phases.resolve(args.phase)
    except KeyError as exc:
        _err(str(exc.args[0]))
        return EXIT_USAGE

    config: Config | None = None
    if args.config is not None:
        try:
            config = load_config(args.config)
        except ConfigError as exc:
            for error in exc.errors:
                _err(f"config: {error}")
            return EXIT_USAGE
    elif [p.id for p in selected] != [PREFLIGHT_ID]:
        _err("--config is required (only '--phase preflight' runs without it)")
        return EXIT_USAGE

    redactor = Redactor(
        config.secrets() if config else (), words=config.redacted_words() if config else ()
    )
    log_tail = LogTail(redactor=redactor)
    runner = Runner(log_tail=log_tail, redactor=redactor)
    host = host or Host(runner=runner)

    state: StateStore | None = None
    tee: Path | None = None
    if not args.dry_run:
        state = StateStore(args.state_dir)
        try:
            state.ensure_dir()
        except OSError as exc:
            _err(f"cannot use state directory {args.state_dir}: {exc}")
            return EXIT_USAGE
        tee = args.state_dir / defaults.PROGRESS_FILE

    emitter = Emitter(stream=stdout, tee_path=tee, redactor=redactor, log_tail=log_tail)
    ctx = Context(
        emitter=emitter,
        runner=runner,
        host=host,
        log_tail=log_tail,
        state_dir=args.state_dir,
        state=state,
        config=config,
        dry_run=args.dry_run,
    )
    lock = state.lock() if state is not None else contextlib.nullcontext()
    try:
        with lock:
            for phase_cls in selected:
                if args.resume and state is not None and state.is_done(phase_cls.id):
                    emitter.emit(phase_cls.id, None, "skipped", msg="done in an earlier run")
                    continue
                if not run_phase(phase_cls(ctx), ctx):
                    return EXIT_PHASE_FAILED
            summary_event(ctx)
    except StateLocked as exc:
        _err(str(exc))
        return EXIT_LOCKED
    except StateCorrupt as exc:
        _err(str(exc))
        return EXIT_USAGE
    finally:
        emitter.close()
    return EXIT_OK
