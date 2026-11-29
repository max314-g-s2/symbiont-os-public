"""waits.py: a wait of ours reports and ends nothing (D96, D104), with an injected clock (D62).

The watched call blocks on a gate that the fake wait opens after a given number of measured
durations, so the order of events is fixed and nothing waits for real time.
"""

from __future__ import annotations

import threading
import unittest

from symbiont_install import waits


class FakeWaiter:
    """``wait(event, seconds)``: moves the clock by ``seconds``; after ``release_after`` periods
    it opens the call's gate and then waits for the call for real (it returns at once)."""

    def __init__(self, release_after: int) -> None:
        self.now = 1000.0
        self.periods = 0
        self.release_after = release_after
        self.gate = threading.Event()

    def monotonic(self) -> float:
        return self.now

    def wait(self, event: threading.Event, seconds: float | None) -> bool:
        if seconds is not None:
            self.now += seconds
        self.periods += 1
        if self.periods >= self.release_after:
            self.gate.set()
            return event.wait(10)
        return False


class WatchTest(unittest.TestCase):
    def run_watch(self, release_after: int, measured: float | None, call=None):
        waiter = FakeWaiter(release_after)
        reports: list[tuple[str, dict]] = []

        def default_call():
            waiter.gate.wait(10)
            return "answered"

        result = waits.watch(
            call or default_call,
            what="the known answer of deep-moe",
            measured_s=measured,
            report=lambda msg, data: reports.append((msg, data)),
            monotonic=waiter.monotonic,
            wait=waiter.wait,
        )
        return result, reports, waiter

    def test_a_call_longer_than_its_measured_duration_is_reported_and_not_ended(self) -> None:
        result, reports, _ = self.run_watch(release_after=3, measured=74.0)
        self.assertEqual(result, "answered")  # the call ran to its end
        self.assertEqual(len(reports), 2)  # two measured durations passed with it working
        self.assertEqual([d["report"] for _, d in reports], [1, 2])
        self.assertEqual([d["elapsed_s"] for _, d in reports], [74.0, 148.0])
        self.assertTrue(all(d["measured_s"] == 74.0 for _, d in reports))
        self.assertIn("still working after 148 s; the measured duration is 74 s", reports[1][0])
        self.assertTrue(all(d["waiting_for"] == "the known answer of deep-moe" for _, d in reports))

    def test_a_call_that_ends_in_time_gets_no_report(self) -> None:
        result, reports, _ = self.run_watch(release_after=1, measured=74.0)
        self.assertEqual((result, reports), ("answered", []))

    def test_without_a_measured_duration_one_event_says_so(self) -> None:
        result, reports, waiter = self.run_watch(release_after=1, measured=None)
        self.assertEqual(result, "answered")
        self.assertEqual(len(reports), 1)
        self.assertIn("no record holds a measured duration", reports[0][0])
        self.assertIsNone(reports[0][1]["measured_s"])
        self.assertEqual(waiter.now, 1000.0)  # waited without a period

    def test_a_failure_is_the_callers(self) -> None:
        def failing():
            raise RuntimeError("the unit exited 1")

        with self.assertRaisesRegex(RuntimeError, "exited 1"):
            self.run_watch(release_after=1, measured=74.0, call=failing)


if __name__ == "__main__":
    unittest.main()
