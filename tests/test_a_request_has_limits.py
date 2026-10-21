"""A request to the room has limits: a size, and a time it may sit silent.

The 2026-10-21 audit found neither. The generic POST read whatever
Content-Length said, so one post through the public door could hold 100 MB
three times over on a Mini short of memory. And the handler had no socket
timeout, so a client that connected and sent nothing held a thread for the
life of the server.
"""
from __future__ import annotations

import socket
import threading
import time
import unittest

from tests import support  # noqa: F401  dev profile before actuator imports
from tests.test_aaron_has_the_living_room_remote import CHRIS, AtTheDoor, ask
import server


class TheSize(AtTheDoor):
    def test_a_body_past_the_cap_is_refused_before_it_is_read(self) -> None:
        status, _, _ = ask("/remote/scenes/save", who=CHRIS, body=b"{}",
                           headers={"Content-Length": str(server.MAX_POST_BYTES + 1)})
        self.assertEqual(status, 413)

    def test_a_length_that_is_not_a_number_is_a_400(self) -> None:
        for bad in ("lots", "-5"):
            status, _, _ = ask("/remote/scenes/save", who=CHRIS, body=b"{}", headers={"Content-Length": bad})
            self.assertEqual(status, 400, bad)

    def test_a_body_that_is_not_text_is_a_400(self) -> None:
        status, _, _ = ask("/remote/scenes/save", who=CHRIS, body=b'{"a":"\xff"}')
        self.assertEqual(status, 400)


class TheSilence(unittest.TestCase):
    def test_a_client_that_sends_nothing_lets_go_of_its_thread(self) -> None:
        self.assertIsNotNone(server.Handler.timeout)
        srv = server.QuietHTTPServer(("127.0.0.1", 0), server.Handler)
        self.addCleanup(srv.server_close)
        real = server.Handler.timeout
        server.Handler.timeout = 0.3
        self.addCleanup(setattr, server.Handler, "timeout", real)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        silent = socket.create_connection(srv.server_address)
        self.addCleanup(silent.close)
        silent.settimeout(5)
        t0 = time.time()
        self.assertEqual(silent.recv(1), b"", "the server should hang up on a silent client")
        self.assertLess(time.time() - t0, 4)


if __name__ == "__main__":
    unittest.main()
