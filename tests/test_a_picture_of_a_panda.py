"""Chris asked for a photo of a panda and got the broken-image glyph.

The model supplied a Wikimedia thumbnail address out of its own memory. A
remembered image address is a guess: the hash directories in that path have
to match the file, and that one returned 400. Nothing checked it, so the
screen rendered the failure, said nothing, and Burse said "there you go".
"""
from __future__ import annotations

import unittest
from unittest.mock import patch

from tests import support  # dev profile before any actuator import  # noqa: F401

import server


class CheckingTheAddressTests(unittest.TestCase):

    def test_something_that_is_not_a_web_address_never_gets_up(self) -> None:
        self.assertIn("full http", server._not_an_image("Grosser_Panda.JPG"))

    def test_a_dead_address_is_refused_and_says_what_works(self) -> None:
        with patch.object(server.urllib.request, "urlopen",
                          side_effect=OSError("HTTP Error 400")):
            why = server._not_an_image("https://example.com/panda.jpg")
        self.assertTrue(why)
        self.assertIn("look_up", why, "name the thing that does work")
        self.assertIn("guess", why, "and name the habit that caused it")

    def test_a_page_is_not_a_picture(self) -> None:
        class _R:
            headers = {"Content-Type": "text/html; charset=utf-8"}
            def __enter__(self): return self
            def __exit__(self, *a): return False
        with patch.object(server.urllib.request, "urlopen", return_value=_R()):
            why = server._not_an_image("https://example.com/panda")
        self.assertIn("text/html", why)

    def test_a_real_picture_goes_up(self) -> None:
        class _R:
            headers = {"Content-Type": "image/jpeg"}
            def __enter__(self): return self
            def __exit__(self, *a): return False
        with patch.object(server.urllib.request, "urlopen", return_value=_R()):
            self.assertEqual(server._not_an_image("https://x.test/p.jpg"), "")


class AskingToSeeSomethingTests(unittest.TestCase):
    """"A photo of a panda" is a search for pictures, not for prose."""

    def test_asking_for_a_photo_searches_pictures(self) -> None:
        for said in ("a photo of a panda", "pictures of otters",
                     "show me a red panda", "what does a quokka look like"):
            self.assertEqual(server._guess_kind(said), "images", said)

    def test_directions_still_win(self) -> None:
        self.assertEqual(server._guess_kind("directions to the nearest bar"),
                         "maps")

    def test_and_an_ordinary_question_is_still_the_web(self) -> None:
        self.assertEqual(server._guess_kind("who won the game last night"),
                         "web")


class AnInlinePictureTests(unittest.TestCase):
    """A data URI carries its own bytes, so there is nothing to fetch and
    nothing to be wrong about."""

    def test_it_goes_up_without_asking_the_network(self) -> None:
        with patch.object(server.urllib.request, "urlopen",
                          side_effect=AssertionError("should not be called")):
            self.assertEqual(
                server._not_an_image("data:image/png;base64,iVBORw0KGgo="), "")

    def test_but_a_data_uri_that_is_not_a_picture_is_still_refused(self) -> None:
        self.assertTrue(server._not_an_image("data:text/html,<b>hi</b>"))
