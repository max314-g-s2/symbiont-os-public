"""A wait of ours as a report (D96, point 3; D103; D104; scope item 5 of the T06a handoff).

A wait is a detector and not a limit: it says that a step of ours runs longer than its measured
duration, and it ends nothing. :func:`watch` runs the call (a ``systemctl`` start or restart of an
engine unit, the known-answer request, a guest's shutdown) in a worker thread with no timeout of
ours and waits for it one measured duration at a time; after each measured duration that passes
with the call still working, one ``running`` event goes to the progress stream with how long the
step has run and the measured duration beside it. Where no record holds a measured duration, one
event says so at the start and the call is waited for without one. A call that fails (an exit, a
status that is not 200) is a failure as before; time is never a failure.

The clock and the wait are injected (D62): ``monotonic`` is the host's clock and ``wait`` is
``threading.Event.wait`` on the box; a test gives a fake that moves its own clock.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

Report = Callable[[str, dict[str, Any]], None]  # (msg, data) of one running event


def event_wait(event: threading.Event, seconds: float | None) -> bool:
    return event.wait(seconds)


def watch[T](
    call: Callable[[], T],
    *,
    what: str,
    measured_s: float | None,
    report: Report,
    monotonic: Callable[[], float],
    wait: Callable[[threading.Event, float | None], bool] = event_wait,
    unmeasured: str | None = None,
) -> T:
    """``call()``'s result; one report after each measured duration that it is still working.
    ``unmeasured`` is the report's text where no measured duration exists yet (R36: "not
    measured" for a step whose first run gives it)."""
    done = threading.Event()
    outcome: dict[str, Any] = {}

    def worker() -> None:
        try:
            outcome["value"] = call()
        except BaseException as exc:  # noqa: BLE001 - carried to the caller's thread
            outcome["error"] = exc
        finally:
            done.set()

    start = monotonic()
    threading.Thread(target=worker, name=f"watch: {what}", daemon=True).start()
    if measured_s is None or measured_s <= 0:
        report(
            unmeasured or f"{what}: no record holds a measured duration; waited for without one",
            {"waiting_for": what, "elapsed_s": 0.0, "measured_s": None},
        )
        while not wait(done, None):
            pass
    else:
        count = 0
        while not wait(done, measured_s):
            count += 1
            elapsed = monotonic() - start
            report(
                f"{what}: still working after {elapsed:.0f} s; "
                f"the measured duration is {measured_s:g} s",
                {
                    "waiting_for": what,
                    "elapsed_s": round(elapsed, 1),
                    "measured_s": measured_s,
                    "report": count,
                },
            )
    if "error" in outcome:
        raise outcome["error"]
    return outcome["value"]
