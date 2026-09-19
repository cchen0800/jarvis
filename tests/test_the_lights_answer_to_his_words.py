"""A light answers to what Chris calls it, not what Govee sold it as.

"Turn just the lamp on", 2026-08-27 08:23. `resolve` matched a spoken name
against the device's own name and nothing else, so "lamp" found nothing in
"Bedroom bulb", "Chris Light Bars" or "RGBIC TV Backlight". His next sentence
was "The lamp didn't turn on."

Four days later the exam asked for the same thing and got a politer failure:
"I'm not seeing a light called 'lamp'. I can turn on the light bars, the
backlight, or the bulb, which one?" Reading the catalogue back is not an
answer to a man standing in a room with one lamp in it.
"""
import unittest

from homectl import config, lights


def _as_inventory(rows, room):
    """Stand in for lights.inventory(), rooms and all.

    Since 2026-09-19 inventory() takes a room and every caller passes one, so
    a stub that ignores it throws a TypeError from deep inside resolve() and
    52 tests report as broken code when the only thing wrong is the fake.
    Each row is placed by the real room table, so the fake cannot drift from
    where the lights actually are.
    """
    want = config.resolve_room(room)
    rows = [dict(d, room=config.room_of(d["name"]) or config.DEFAULT_ROOM)
            for d in rows]
    if want == config.EVERYWHERE:
        return rows
    return [d for d in rows if d["room"] == want]

class WhatChrisCallsThemTests(unittest.TestCase):

    def _fake(self):
        """The whole apartment. The alias table covers both rooms since
        2026-09-19, and a fake with only the bedroom in it would report the
        living room words as naming nothing."""
        return [{"name": "Chris Light Bars", "id": "a", "transport": "lan"},
                {"name": "RGBIC TV Backlight", "id": "b", "transport": "lan"},
                {"name": "Bedroom bulb", "id": "c", "transport": "cloud"},
                {"name": "Living room lamp", "id": "d", "transport": "cloud"},
                {"name": "living room TV light", "id": "e", "transport": "cloud"},
                {"name": "Living room ikea lamp", "id": "f", "transport": "lan"}]

    def setUp(self):
        self._real = lights.inventory
        lights.inventory = lambda refresh=False, room=None: _as_inventory(self._fake(), room)

    def tearDown(self):
        lights.inventory = self._real

    def test_the_lamp_is_the_bedroom_bulb(self):
        """The exact word that failed in the room."""
        for word in ("lamp", "the lamp", "bulb", "bedside lamp"):
            with self.subTest(word=word):
                self.assertEqual(lights.resolve(word)["name"], "Bedroom bulb")

    def test_the_bars_are_the_light_bars(self):
        for word in ("light bar", "light bars", "bars", "the bars"):
            with self.subTest(word=word):
                self.assertEqual(lights.resolve(word)["name"],
                                 "Chris Light Bars")

    def test_the_tv_lights_are_the_backlight(self):
        """Four real calls passed 'tv'. It worked by substring; now it is meant."""
        for word in ("tv", "tv lights", "backlight", "behind the tv"):
            with self.subTest(word=word):
                self.assertEqual(lights.resolve(word)["name"],
                                 "RGBIC TV Backlight")

    def test_a_word_that_could_mean_any_of_them_still_asks(self):
        """"room light" is deliberately not an alias.

        It could be any of the three or all of them, and a guess that lands on
        the wrong bulb is worse than a question. The point of the table is the
        words with exactly one referent.
        """
        with self.assertRaises(ValueError):
            lights.resolve("room light")

    def test_the_refusal_names_words_that_work(self):
        """Jarvis reads this sentence out loud, so it has to be usable.

        Listing "RGBIC TV Backlight" tells Chris nothing he can say back. The
        message now carries the spoken word beside each light.
        """
        with self.assertRaises(ValueError) as caught:
            lights.resolve("chandelier")
        said = str(caught.exception)
        self.assertIn("lamp", said)
        self.assertIn("light bar", said)

    def test_the_real_names_still_win(self):
        """An alias must never shadow a light's actual name."""
        for real in ("Bedroom bulb", "Chris Light Bars", "RGBIC TV Backlight"):
            with self.subTest(real=real):
                self.assertEqual(lights.resolve(real)["name"], real)

    def test_every_alias_names_exactly_one_light(self):
        """The table is only correct if no word points at two bulbs."""
        for device, words in lights.ALIASES.items():
            for word in words:
                with self.subTest(device=device, word=word):
                    self.assertEqual(lights.resolve(word)["name"], device)


if __name__ == "__main__":
    unittest.main()
