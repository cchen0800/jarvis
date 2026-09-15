"""The live stream: every frame guard writes, down one open connection.

A still asked for once a second read as ten seconds behind through the
tunnel, because the requests queued behind each other. This is the same
pictures sent instead of fetched, which is what makes it video.
"""
from __future__ import annotations

import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401  (dev profile before server imports)

import server

JPEG = b"\xff\xd8" + b"frame" * 200 + b"\xff\xd9"


class Sink:
    """A socket the test can read, and can break on demand."""

    def __init__(self, break_after: int = 0):
        self.body = b""
        self.writes = 0
        self.break_after = break_after

    def write(self, chunk: bytes) -> None:
        self.writes += 1
        if self.break_after and self.writes > self.break_after:
            raise BrokenPipeError("he closed the sheet")
        self.body += chunk


class TheStream(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.live = self.root / "live.jpg"
        self.patches = [
            mock.patch.object(server, "CAM_ROOT", self.root),
            mock.patch.object(server, "LIVE_IDLE_S", 0.4),
            mock.patch.object(server, "LIVE_MAX_S", 5.0),
            mock.patch.object(server, "LIVE_POLL_S", 0.01),
        ]
        for p in self.patches:
            p.start()
        self.writers: list[threading.Thread] = []

    def tearDown(self):
        # Join the writers before the folder goes, or a thread writes into a
        # deleted temp directory and prints a traceback over a green run.
        for t in self.writers:
            t.join(timeout=2)
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def _stream(self, sink: Sink | None = None) -> dict:
        sent: dict = {"code": None, "headers": {}, "sink": sink or Sink()}
        h = server.Handler.__new__(server.Handler)
        h.client_address = ("127.0.0.1", 5000)
        h.headers = {}
        h.wfile = sent["sink"]
        h.close_connection = False
        h.send_response = lambda code: sent.__setitem__("code", code)
        h.send_header = lambda k, v: sent["headers"].__setitem__(k, v)
        h.end_headers = lambda: None
        h._reply = lambda code, body: (sent.__setitem__("code", code),
                                       sent.__setitem__("json", body))
        h._serve_live()
        sent["body"] = sent["sink"].body
        return sent

    def _write_frames(self, n: int, gap: float = 0.05,
                      blob: bytes = JPEG) -> threading.Thread:
        def run():
            for i in range(n):
                time.sleep(gap)
                try:
                    self.live.write_bytes(blob + bytes([i % 7]) + b"\xff\xd9")
                except OSError:
                    return
        t = threading.Thread(target=run, daemon=True)
        t.start()
        self.writers.append(t)
        return t

    def test_no_picture_at_all_is_a_404(self):
        sent = self._stream()
        self.assertEqual(sent["code"], 404)

    def test_the_type_is_the_one_an_img_will_play(self):
        self.live.write_bytes(JPEG)
        sent = self._stream()
        self.assertEqual(sent["code"], 200)
        self.assertEqual(sent["headers"]["Content-Type"],
                         "multipart/x-mixed-replace; boundary=jarviseye")
        # A cached stream is not a stream, and a proxy that buffers it is a
        # picture that arrives in bursts.
        self.assertEqual(sent["headers"]["Cache-Control"], "no-store")
        self.assertEqual(sent["headers"]["X-Accel-Buffering"], "no")

    def test_every_new_frame_is_a_part(self):
        self.live.write_bytes(JPEG)
        self._write_frames(4)
        sent = self._stream()
        parts = sent["body"].count(b"--jarviseye\r\n")
        self.assertGreaterEqual(parts, 4, sent["body"][:200])
        self.assertIn(b"Content-Type: image/jpeg", sent["body"])
        self.assertIn(b"Content-Length: ", sent["body"])

    def test_a_frame_is_sent_once(self):
        """The file sits still between writes; a stream that re-sent it would
        be the poll again, with a connection held open for nothing."""
        self.live.write_bytes(JPEG)
        sent = self._stream()
        self.assertEqual(sent["body"].count(b"--jarviseye\r\n"), 1)

    def test_half_a_picture_is_never_sent(self):
        self.live.write_bytes(JPEG)
        self._write_frames(3, blob=b"\xff\xd8" + b"torn")
        sent = self._stream()
        # The whole frame, then three torn ones that are skipped.
        self.assertEqual(sent["body"].count(b"--jarviseye\r\n"), 1)
        self.assertNotIn(b"torn", sent["body"])

    def test_a_dead_eye_hangs_up(self):
        self.live.write_bytes(JPEG)
        started = time.time()
        self._stream()
        # LIVE_IDLE_S is 0.4 here: it must not sit on the connection.
        self.assertLess(time.time() - started, 2.0)

    def test_a_closed_sheet_is_not_an_error(self):
        self.live.write_bytes(JPEG)
        self._write_frames(6)
        sent = self._stream(Sink(break_after=2))
        self.assertTrue(sent["sink"].writes >= 2)

    def test_whole_jpeg_knows_the_difference(self):
        self.assertTrue(server.whole_jpeg(JPEG))
        self.assertFalse(server.whole_jpeg(b""))
        self.assertFalse(server.whole_jpeg(b"\xff\xd8" + b"x" * 600))
        self.assertFalse(server.whole_jpeg(b"x" * 600 + b"\xff\xd9"))
        self.assertFalse(server.whole_jpeg(b"\xff\xd8\xff\xd9"))


class TheDoor(unittest.TestCase):

    def test_the_stream_is_not_a_static_file(self):
        """Two days of the bedroom are on the other side of it."""
        self.assertNotIn("/cam/live.mjpg", server.STATIC_FILES)
        self.assertFalse(server.page_allowed("10.0.0.9", "", False, False))


if __name__ == "__main__":
    unittest.main()


class TheHandshake(unittest.TestCase):
    """The WebRTC offer goes through jarvis, the video does not. go2rtc
    listens on the loopback, so this route is the only way to it, and it
    carries no video at all: that comes straight from the Mini over
    Tailscale, which is why the camera is the one part of the app that wants
    Tailscale and every other part still wants none."""

    def test_an_empty_offer_is_refused(self):
        self.assertFalse(server.webrtc_offer({})["ok"])
        self.assertFalse(server.webrtc_offer({"sdp": ""})["ok"])

    def test_go2rtc_being_down_is_an_answer_not_a_crash(self):
        with mock.patch.object(server, "GO2RTC_API", "http://127.0.0.1:1"):
            out = server.webrtc_offer({"sdp": "v=0"})
        self.assertFalse(out["ok"])
        self.assertIn("go2rtc", out["error"])

    def test_the_answer_comes_back_whole(self):
        sent = {}

        class Fake:
            def read(self):
                return b'{"type": "answer", "sdp": "v=0 answered"}'

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake_open(req, timeout=0):
            sent["url"] = req.full_url
            sent["body"] = req.data
            return Fake()

        with mock.patch.object(server.urllib.request, "urlopen", fake_open):
            out = server.webrtc_offer({"sdp": "v=0 offered"})
        self.assertTrue(out["ok"])
        self.assertEqual(out["sdp"], "v=0 answered")
        self.assertIn("src=room", sent["url"])
        self.assertIn(b"v=0 offered", sent["body"])

    def test_the_handshake_is_behind_the_lock(self):
        self.assertIn("/cam/webrtc", server.ROUTES["POST"])
        self.assertNotIn("/cam/webrtc", server.STATIC_FILES)
