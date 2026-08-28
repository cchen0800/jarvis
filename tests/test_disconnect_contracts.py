"""A client that hangs up must not become an error in the log.

The phone, the TV stage and the room simulator all sit on long polls, so a
half-written response is the normal way a request ends here. Before this was
handled, each one wrote a two-deep BrokenPipeError traceback into homectl.log:
the write failed, the generic handler tried to reply 500, and that write failed
too. That buried the errors worth reading under hundreds of harmless ones.
"""
from __future__ import annotations

import io
import unittest

from tests import support  # noqa: F401  dev profile before actuator imports
import server


class DeadSocket(io.RawIOBase):
    """A wfile whose peer has gone, like a phone that just locked."""

    def write(self, _data):          # noqa: D102
        raise BrokenPipeError(32, "Broken pipe")

    def writable(self) -> bool:
        return True


def make_handler() -> server.Handler:
    """A Handler without the socket setup BaseHTTPRequestHandler does in init."""
    h = object.__new__(server.Handler)
    h.wfile = DeadSocket()
    h.rfile = io.BytesIO(b"")
    h.request_version = "HTTP/1.1"
    h.requestline = "GET /room HTTP/1.1"
    h.command = "GET"
    h.path = "/room"
    h.headers = {}
    h.close_connection = False
    h.server = None
    return h


class DisconnectContractTests(unittest.TestCase):
    def test_replying_to_a_client_that_left_is_not_an_error(self) -> None:
        h = make_handler()
        h._reply(200, {"ok": True})          # must not raise
        self.assertTrue(h.close_connection,
                        "a dead peer should end the connection")

    def test_a_failed_reply_never_double_faults_into_a_500(self) -> None:
        """The real bug: the 200 write broke, the generic except tried to send
        a 500, and that write broke too. The second failure is what escaped to
        socketserver and printed the traceback."""
        h = make_handler()
        try:
            try:
                h._reply(200, {"ok": True})
            except server.GONE:
                h._reply(500, {"ok": False, "error": "x"})
        except Exception as e:                # noqa: BLE001
            self.fail(f"a disconnect escaped as {type(e).__name__}")

    def test_the_server_does_not_log_a_traceback_for_a_disconnect(self) -> None:
        srv = object.__new__(server.QuietHTTPServer)
        try:
            raise BrokenPipeError(32, "Broken pipe")
        except BrokenPipeError:
            # Returns quietly instead of printing to stderr.
            self.assertIsNone(srv.handle_error(None, ("127.0.0.1", 1)))

    def test_a_real_error_is_still_reported(self) -> None:
        """Quieting disconnects must not quiet genuine failures."""
        srv = object.__new__(server.QuietHTTPServer)
        calls = []
        try:
            raise ValueError("a real bug")
        except ValueError:
            import http.server
            original = http.server.socketserver.BaseServer.handle_error
            http.server.socketserver.BaseServer.handle_error = (
                lambda self, r, c: calls.append("reported"))
            try:
                srv.handle_error(None, ("127.0.0.1", 1))
            finally:
                http.server.socketserver.BaseServer.handle_error = original
        self.assertEqual(calls, ["reported"])


if __name__ == "__main__":
    unittest.main()
