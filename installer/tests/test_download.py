"""download.fetch against a web inside the test process (no socket; an injected clock, D62)."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
import urllib.error
from pathlib import Path

from symbiont_install import download
from tests.helpers import FakeClock, FakeResponse, FakeWeb

BODY = bytes(range(256)) * 40  # 10240 bytes
SHA = hashlib.sha256(BODY).hexdigest()
SIZE = len(BODY)
URL = "https://example.invalid/models/file.gguf"


def whole(entry):
    return FakeResponse(200, BODY, {"Content-Length": str(len(BODY))})


def ranged(entry):
    header = entry["headers"].get("Range")
    if not header:
        return whole(entry)
    start = int(header.removeprefix("bytes=").rstrip("-"))
    return FakeResponse(
        206, BODY[start:], {"Content-Range": f"bytes {start}-{len(BODY) - 1}/{len(BODY)}"}
    )


class FetchCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.target = self.dir / "file.gguf"
        self.part = download.partial_path(self.target)
        self.clock = FakeClock()
        self.events: list[tuple[int, int, dict]] = []

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def fetch(self, web, size=SIZE, sha=SHA, retries=5):
        return download.fetch(
            URL,
            self.target,
            size,
            sha,
            urlopen=web,
            sleep=self.clock.sleep,
            monotonic=self.clock.monotonic,
            read_timeout=60,
            retries=retries,
            retry_wait=30,
            progress=lambda done, total, info: self.events.append((done, total, info)),
            chunk=1000,
        )


class FetchTest(FetchCase):
    def test_a_fresh_download_lands_in_place(self) -> None:
        web = FakeWeb({URL: whole})
        result = self.fetch(web)
        self.assertEqual(self.target.read_bytes(), BODY)
        self.assertFalse(self.part.exists())
        self.assertEqual(result.fetched_bytes, len(BODY))
        self.assertNotIn("Range", web.requests[0]["headers"])
        self.assertEqual(web.requests[0]["timeout"], 60)
        # progress events carry the bytes done and the total
        self.assertEqual(self.events[0][:2], (0, len(BODY)))
        self.assertEqual(self.events[-1][:2], (len(BODY), len(BODY)))

    def test_a_partial_file_is_resumed_with_a_range_request(self) -> None:
        self.part.write_bytes(BODY[:4000])
        web = FakeWeb({URL: ranged})
        result = self.fetch(web)
        self.assertEqual(web.requests[0]["headers"]["Range"], "bytes=4000-")
        self.assertEqual((result.resumed_from, result.fetched_bytes), (4000, len(BODY) - 4000))
        self.assertFalse(result.restarted)
        self.assertEqual(self.target.read_bytes(), BODY)
        self.assertEqual(self.events[0][2], {"resumed_from": 4000})

    def test_a_range_answered_with_the_whole_file_starts_again(self) -> None:
        # status line 1m of the T02 thread: 200 where 206 was asked for
        self.part.write_bytes(BODY[:4000])
        web = FakeWeb({URL: whole})
        result = self.fetch(web)
        self.assertTrue(result.restarted)
        self.assertEqual(result.fetched_bytes, len(BODY))
        self.assertEqual(self.target.read_bytes(), BODY)
        self.assertTrue(self.events[-1][2].get("restarted"))

    def test_a_partial_longer_than_the_size_starts_again(self) -> None:
        self.part.write_bytes(BODY + b"x")
        result = self.fetch(FakeWeb({URL: whole}))
        self.assertIsNone(result.resumed_from)
        self.assertEqual(self.target.read_bytes(), BODY)

    def test_a_complete_partial_needs_no_request(self) -> None:
        self.part.write_bytes(BODY)
        web = FakeWeb({URL: whole})
        self.fetch(web)
        self.assertEqual(web.requests, [])
        self.assertEqual(self.target.read_bytes(), BODY)

    def test_a_stall_is_retried_with_resume(self) -> None:
        calls = {"n": 0}

        def stall_once(entry):
            calls["n"] += 1
            if calls["n"] == 1:
                return FakeResponse(200, BODY, cut=3000, error=TimeoutError("timed out"))
            return ranged(entry)

        web = FakeWeb({URL: stall_once})
        result = self.fetch(web)
        self.assertEqual(web.requests[1]["headers"]["Range"], "bytes=3000-")
        self.assertEqual(self.clock.slept, [30])
        self.assertEqual(result.attempts, 2)
        self.assertEqual(self.target.read_bytes(), BODY)

    def test_retries_exhausted_keep_the_partial_and_stop(self) -> None:
        calls = {"n": 0}

        def first_then_nothing(entry):
            calls["n"] += 1
            if calls["n"] == 1:
                return FakeResponse(200, BODY, cut=2000)
            raise urllib.error.URLError("unreachable")

        with self.assertRaises(download.DownloadError) as ctx:
            self.fetch(FakeWeb({URL: first_then_nothing}), retries=3)
        self.assertEqual(ctx.exception.kind, "network")
        self.assertIn("2000 of 10240 bytes kept", str(ctx.exception))
        self.assertEqual(self.part.stat().st_size, 2000)
        self.assertFalse(self.target.exists())
        # the attempt that brought bytes resets the count; then three without a byte
        self.assertEqual(self.clock.slept, [30, 30, 30])

    def test_a_wrong_sha256_at_the_end_removes_the_file(self) -> None:
        with self.assertRaises(download.DownloadError) as ctx:
            self.fetch(FakeWeb({URL: whole}), sha="0" * 64)
        self.assertEqual(ctx.exception.kind, "mismatch")
        self.assertFalse(self.part.exists())
        self.assertFalse(self.target.exists())

    def test_more_bytes_than_the_size_is_a_mismatch(self) -> None:
        with self.assertRaises(download.DownloadError) as ctx:
            self.fetch(FakeWeb({URL: whole}), size=len(BODY) - 10)
        self.assertEqual(ctx.exception.kind, "mismatch")
        self.assertFalse(self.part.exists())

    def test_an_error_status_stops_at_once(self) -> None:
        with self.assertRaises(download.DownloadError) as ctx:
            self.fetch(FakeWeb({URL: lambda entry: FakeResponse(404, b"not found")}))
        self.assertEqual(ctx.exception.kind, "http")
        self.assertEqual(self.clock.slept, [])

    def test_sha256_file(self) -> None:
        self.target.write_bytes(BODY)
        self.assertEqual(download.sha256_file(self.target, chunk=999), SHA)


if __name__ == "__main__":
    unittest.main()
