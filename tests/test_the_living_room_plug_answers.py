"""The EP10 in the living room, and the two things that make it odd.

Nothing here touches the real plug. The point is to hold down the shape of
the conversation, because both halves of it were surprises: the plug will not
speak the simple old protocol, and it will not understand the modern words
either. Change one without the other and it answers "module not support"
instead of failing, which reads like a dead plug rather than a wrong question.
"""
from __future__ import annotations

import hashlib
import json
import unittest
from unittest.mock import patch

from tests import support  # must precede actuator imports  # noqa: F401
from homectl import kasa


def _auth(user: str, password: str) -> bytes:
    sha1 = lambda b: hashlib.sha1(b).digest()
    return hashlib.sha256(sha1(user.encode()) + sha1(password.encode())).digest()


class FakePlug:
    """Just enough EP10 to answer a handshake and one command."""

    def __init__(self, user="chris@example.com", password="secret"):
        self.auth = _auth(user, password)
        self.relay = 0
        self.asked: list[dict] = []
        self.mine = b""

    def handshake1(self, their_seed: bytes) -> bytes:
        self.mine = bytes(range(16))
        proof = hashlib.sha256(their_seed + self.mine + self.auth).digest()
        self.their_seed = their_seed
        return self.mine + proof

    def session(self):
        seed = self.their_seed + self.mine + self.auth
        iv_seq = hashlib.sha256(b"iv" + seed).digest()
        return (hashlib.sha256(b"lsk" + seed).digest()[:16], iv_seq[:12],
                int.from_bytes(iv_seq[-4:], "big", signed=True))

    def answer(self, payload: dict) -> dict:
        self.asked.append(payload)
        if "system" in payload and "get_sysinfo" in payload["system"]:
            return {"system": {"get_sysinfo": {
                "alias": "Living room ikea lamp", "model": "EP10(US)",
                "mac": kasa.MAC, "relay_state": self.relay, "rssi": -31,
                "err_code": 0}}}
        if "system" in payload and "set_relay_state" in payload["system"]:
            self.relay = payload["system"]["set_relay_state"]["state"]
            return {"system": {"set_relay_state": {"err_code": 0}}}
        # What the real plug says to the modern question. Not an error, which
        # is exactly why it fooled us for an afternoon.
        return {"params": {"err_code": -1, "err_msg": "module not support"}}


def _wire(plug: FakePlug, user="chris@example.com", password="secret"):
    """Point the module at the fake plug instead of the network."""
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    class Opener:
        def open(self, req, timeout=None):
            body = req.data
            url = req.full_url
            if url.endswith("handshake1"):
                out = plug.handshake1(body)
            elif "handshake2" in url:
                out = b""
            else:
                key, iv, seq0 = plug.session()
                seq = int(url.split("seq=")[1])
                nonce = iv + seq.to_bytes(4, "big", signed=True)
                dec = Cipher(algorithms.AES(key), modes.CBC(nonce)).decryptor()
                plain = dec.update(body[32:]) + dec.finalize()
                asked = json.loads(plain[:-plain[-1]])
                reply = json.dumps(plug.answer(asked)).encode()
                pad = 16 - len(reply) % 16
                reply += bytes([pad]) * pad
                enc = Cipher(algorithms.AES(key), modes.CBC(nonce)).encryptor()
                out = b"\x00" * 32 + enc.update(reply) + enc.finalize()

            class R:
                def read(self_inner):
                    return out
            return R()

    kasa._session = None
    return (patch.object(kasa, "address", return_value="10.0.0.9"),
            patch.object(kasa, "credentials", return_value=(user, password)),
            patch("urllib.request.build_opener", return_value=Opener()))


class PlugTests(unittest.TestCase):
    def setUp(self) -> None:
        kasa._session = None

    def tearDown(self) -> None:
        kasa._session = None

    def test_it_is_asked_in_the_old_words_inside_the_new_envelope(self) -> None:
        plug = FakePlug()
        with self._patched(plug):
            kasa.sysinfo()
        self.assertEqual(plug.asked[0], {"system": {"get_sysinfo": {}}})

    def test_the_modern_question_is_the_one_that_fails(self) -> None:
        """Guards the trap: get_device_info answers, it just says nothing."""
        plug = FakePlug()
        self.assertEqual(plug.answer({"method": "get_device_info", "params": {}}),
                         {"params": {"err_code": -1, "err_msg": "module not support"}})

    def test_a_wrong_password_says_so_instead_of_looking_dead(self) -> None:
        plug = FakePlug(password="secret")
        with self._patched(plug, password="wrong"):
            with self.assertRaises(RuntimeError) as caught:
                kasa.sysinfo()
        self.assertIn("refused the TP-Link login", str(caught.exception))

    def test_it_reads_back_as_a_light_with_one_knob(self) -> None:
        plug = FakePlug()
        plug.relay = 1
        with self._patched(plug):
            state = kasa.state()
        self.assertEqual(state["supports"], ["turn"])
        self.assertTrue(state["on"])
        self.assertEqual(state["brightness"], 100)
        self.assertEqual(state["name"], "Living room ikea lamp")

    def test_off_reads_as_zero_brightness_not_a_missing_number(self) -> None:
        plug = FakePlug()
        with self._patched(plug):
            state = kasa.state()
        self.assertFalse(state["on"])
        self.assertEqual(state["brightness"], 0)

    def test_switching_it_moves_the_relay(self) -> None:
        plug = FakePlug()
        with self._patched(plug):
            kasa.set_on(True)
            self.assertEqual(plug.relay, 1)
            kasa.set_on(False)
            self.assertEqual(plug.relay, 0)

    def test_missing_credentials_name_the_two_keys(self) -> None:
        with patch.dict(kasa.config.ENV, {}, clear=True):
            with self.assertRaises(RuntimeError) as caught:
                kasa.credentials()
        self.assertIn("TPLink_User", str(caught.exception))
        self.assertIn("TPLink_Pass", str(caught.exception))

    def test_the_keys_are_read_whatever_case_he_typed(self) -> None:
        with patch.dict(kasa.config.ENV,
                        {"TPLINK_USER": "a@b.c", "tplink_pass": "shh"}, clear=True):
            self.assertEqual(kasa.credentials(), ("a@b.c", "shh"))

    def test_discovery_ignores_a_different_device(self) -> None:
        """A house full of gadgets answers the probe. Only our MAC counts."""
        packets = [(b"\x00" * 16 + json.dumps(
            {"result": {"mac": "AA-BB-CC-DD-EE-FF"}}).encode(), ("10.0.0.5", 20002))]

        class Sock:
            def setsockopt(self, *a): pass
            def settimeout(self, *a): pass
            def sendto(self, *a): pass
            def close(self): pass
            def recvfrom(self, n):
                if packets:
                    return packets.pop()
                raise OSError("empty")

        with patch("socket.socket", return_value=Sock()):
            self.assertIsNone(kasa.discover(timeout=0.2))

    # -- helper ------------------------------------------------------------
    def _patched(self, plug, **kw):
        patches = _wire(plug, **kw)

        class Both:
            def __enter__(self_inner):
                for p in patches:
                    p.start()
                return plug
            def __exit__(self_inner, *exc):
                for p in patches:
                    p.stop()
        return Both()


if __name__ == "__main__":
    unittest.main()
