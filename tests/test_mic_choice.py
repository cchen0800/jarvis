"""Choosing the microphone from the page must reach the ear.

The laptop has more than one usable input (a webcam on the desk, the
built-in when the lid is open), and the only way to switch was an .env
edit plus a daemon restart. Now ears follows `mic_name` in the shared
state and publishes the inputs it can see to var/mics.json; the server
serves that list at GET /mic and writes the choice at POST /mic; ears
reopens its capture stream on the new device within seconds.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # dev profile before any actuator import  # noqa: F401

import ears
import server


class MicRouteTests(unittest.TestCase):
    def test_the_routes_are_registered(self) -> None:
        self.assertIn("/mic/inputs", server.ROUTES["GET"])
        self.assertIn("/mic/inputs", server.ROUTES["POST"])

    def test_a_choice_lands_in_shared_state(self) -> None:
        with mock.patch.object(server.config, "update_state") as up:
            out = server._mic_set({"name": "HD Pro Webcam C920"})
        up.assert_called_once_with(mic_name="hd pro webcam c920")
        self.assertTrue(out["ok"])

    def test_an_empty_choice_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            server._mic_set({"name": "  "})

    def test_no_published_list_is_an_empty_list_not_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(server.config, "APP_DIR", Path(td)), \
                 mock.patch.object(server.config, "read_state",
                                   return_value={}):
                got = server._mic_get()
        self.assertEqual(got["devices"], [])


class EarFollowsTheChoiceTests(unittest.TestCase):
    def test_state_outranks_the_env_default(self) -> None:
        with mock.patch.object(ears.config, "read_state",
                               return_value={"mic_name": " C920 "}):
            self.assertEqual(ears._wanted_mic(), "c920")

    def test_no_choice_falls_back_to_env(self) -> None:
        with mock.patch.object(ears.config, "read_state", return_value={}):
            self.assertEqual(ears._wanted_mic(), ears.EARS_MIC_NAME)


if __name__ == "__main__":
    unittest.main()
