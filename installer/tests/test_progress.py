from __future__ import annotations

import io
import json
import os
import stat
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

from symbiont_install.progress import Emitter, LogTail, Redactor, utc_timestamp

FIXED = datetime(2026, 11, 17, 12, 30, 45, 123456, tzinfo=UTC)


def make_emitter(**kwargs):
    stream = io.StringIO()
    return Emitter(stream=stream, clock=lambda: FIXED, **kwargs), stream


class EmitterTest(unittest.TestCase):
    def test_event_is_one_json_line_with_plan_fields(self) -> None:
        emitter, stream = make_emitter()
        emitter.emit("02_network", "dnsmasq", "running", pct=42, msg="writing config")
        lines = stream.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        event = json.loads(lines[0])
        self.assertEqual(
            event,
            {
                "ts": "2026-11-17T12:30:45.123Z",
                "phase": "02_network",
                "step": "dnsmasq",
                "status": "running",
                "pct": 42,
                "msg": "writing config",
            },
        )

    def test_phase_level_event_has_null_step_and_pct(self) -> None:
        emitter, stream = make_emitter()
        emitter.emit("00_preflight", None, "done")
        event = json.loads(stream.getvalue())
        self.assertIsNone(event["step"])
        self.assertIsNone(event["pct"])
        self.assertNotIn("data", event)

    def test_rejects_unknown_status_and_bad_pct(self) -> None:
        emitter, _ = make_emitter()
        with self.assertRaises(ValueError):
            emitter.emit("p", "s", "ok")
        for bad in (-1, 101, 4.5, True, "50"):
            with self.subTest(pct=bad), self.assertRaises(ValueError):
                emitter.emit("p", "s", "running", pct=bad)

    def test_non_ascii_and_newlines_stay_on_one_ascii_line(self) -> None:
        # G38: names with quotes, spaces and non-ASCII characters must survive unchanged.
        emitter, stream = make_emitter()
        msg = 'Server "Gödel\'s Box" – Ω\nsecond line'
        emitter.emit("p", "s", "running", msg=msg)
        raw = stream.getvalue()
        self.assertEqual(raw.count("\n"), 1)
        raw.encode("ascii")  # must not raise
        self.assertEqual(json.loads(raw)["msg"], msg)

    def test_secrets_are_masked_in_msg_and_data(self) -> None:
        redactor = Redactor(["hunter2-not-real", "hunter2"])
        emitter, stream = make_emitter(redactor=redactor)
        emitter.emit(
            "p",
            "s",
            "failed",
            msg="login with hunter2-not-real failed",
            data={"argv": ["tool", "--password", "hunter2"], "nested": {"k": "x hunter2 y"}},
        )
        raw = stream.getvalue()
        self.assertNotIn("hunter2", raw)
        event = json.loads(raw)
        self.assertEqual(event["msg"], "login with [redacted] failed")
        self.assertEqual(event["data"]["argv"][2], "[redacted]")
        self.assertEqual(event["data"]["nested"]["k"], "x [redacted] y")

    def test_tee_file_gets_identical_lines_with_mode_0600(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tee = Path(tmp) / "progress.jsonl"
            emitter, stream = make_emitter(tee_path=tee)
            emitter.emit("p", "a", "running")
            emitter.emit("p", "a", "done")
            emitter.close()
            self.assertEqual(tee.read_text(), stream.getvalue())
            self.assertEqual(stat.S_IMODE(os.stat(tee).st_mode), 0o600)

    def test_broken_stdout_is_survived_and_tee_continues(self) -> None:
        class BrokenStream(io.StringIO):
            def write(self, s):
                raise BrokenPipeError(32, "Broken pipe")

        with tempfile.TemporaryDirectory() as tmp:
            tee = Path(tmp) / "progress.jsonl"
            emitter = Emitter(stream=BrokenStream(), tee_path=tee, clock=lambda: FIXED)
            emitter.emit("p", "a", "running")
            emitter.emit("p", "a", "done")
            emitter.close()
            self.assertTrue(emitter.stdout_lost)
            self.assertEqual(len(tee.read_text().splitlines()), 2)

    def test_events_feed_the_log_tail(self) -> None:
        tail = LogTail()
        emitter, _ = make_emitter(log_tail=tail)
        emitter.emit("02_network", "dnsmasq", "failed", msg="exit 2")
        self.assertEqual(
            tail.lines(), ["2026-11-17T12:30:45.123Z [02_network/dnsmasq] failed: exit 2"]
        )


class LogTailTest(unittest.TestCase):
    def test_keeps_only_the_last_50_lines(self) -> None:
        tail = LogTail()
        tail.add("\n".join(f"line {i}" for i in range(120)))
        lines = tail.lines()
        self.assertEqual(len(lines), 50)
        self.assertEqual(lines[0], "line 70")
        self.assertEqual(lines[-1], "line 119")

    def test_redacts_lines(self) -> None:
        tail = LogTail(redactor=Redactor(["s3cr3t-value"]))
        tail.add("psk=s3cr3t-value\n")
        self.assertEqual(tail.lines(), ["psk=[redacted]"])


class RedactorTest(unittest.TestCase):
    def test_empty_secret_is_ignored(self) -> None:
        self.assertEqual(Redactor([""])("unchanged"), "unchanged")


class TimestampTest(unittest.TestCase):
    def test_format(self) -> None:
        self.assertEqual(utc_timestamp(FIXED), "2026-11-17T12:30:45.123Z")


if __name__ == "__main__":
    unittest.main()
