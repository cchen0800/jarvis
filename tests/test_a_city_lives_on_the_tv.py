"""A living city is a theme that never repeats and answers the remote.

Chris, 2026-10-06, with a picture of a crowded sunlit city seen from a
cluttered room: "permanent living cities that will be shown full screen",
"the news is to the side", not "like the other fonts and boxes that held the
news", and "you can interact with it with the remote somehow".

So themes 79 to 83 are five places in one painted city, and
design/screensavers/city.js makes each one live: traffic, aircraft, weather,
the news on a board that belongs to the room. The remote looks closer. What
these tests hold:

- each city has its page, its backdrop, its tile and its line in the list,
  and both TV servers hand out what it loads (and not the picture it was
  painted from);
- on the screensaver OK still wakes the TV, as it always did;
- Up looks closer, and from then the arrows, OK and Back are the city's:
  Right goes to the next place and not to the next theme, OK asks for the
  next story, Back gives the keys back;
- OK on a lamp switches that one light of the room, and no other;
- a theme that is not a city gets no keys, so nothing changed for the other
  sixty.
"""
from __future__ import annotations

import functools
import http.server
import json
import re
import threading
import unittest
from pathlib import Path

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import wallpapers
from tools import headless
import server
from tests.test_the_tv_os_remote import get

ROOT = Path(__file__).resolve().parent.parent
THEMES = ROOT / "design" / "screensavers"
CITIES = ["79-high-window", "80-cloud-deck", "81-harbour-shop", "82-golden-roof", "83-blue-hour"]


class EachCityIsWholeTests(unittest.TestCase):
    def test_each_city_has_its_page_its_backdrop_its_tile_and_its_line(self) -> None:
        listed = {r["id"]: r for r in wallpapers.themes()}
        for city in CITIES:
            page = (THEMES / f"{city}.html").read_text()
            self.assertIn(f'data-id="{city}"', page)
            picture = re.search(r"image: '(pictures/city-[a-z]+\.jpg)'", page)
            self.assertTrue(picture, city)
            self.assertTrue((THEMES / picture.group(1)).is_file(), city)
            self.assertTrue((THEMES / "thumbs" / f"{city}.jpg").is_file(), city)
            self.assertEqual(listed[city]["group"], "Cities")
            # The remote has somewhere to look, and the news has a board.
            self.assertIn("places: [", page, city)
            self.assertIn("board: {kind:", page, city)

    def test_the_bedroom_server_hands_out_what_a_city_loads(self) -> None:
        for path in ("/tvos/themes/79-high-window.html", "/tvos/themes/city.js", "/tvos/themes/city.css",
                     "/tvos/themes/pictures/city-window.jpg", "/tvos/themes/thumbs/83-blue-hour.jpg"):
            status, _ = get(path, peer="192.168.1.77")
            self.assertEqual(status, 200, path)
        # The picture Chris sent is the model the cities were painted from. It stays at home.
        status, _ = get("/tvos/themes/pictures/city-source.webp", peer="192.168.1.77")
        self.assertEqual(status, 404)

    def test_the_living_room_server_knows_the_same_files(self) -> None:
        text = (ROOT / "livingroom" / "server.mjs").read_text()
        rule = re.search(r"const THEME_FILE=/(.+?)/;", text).group(1).replace("\\/", "/")
        for name in ("/themes/city.js", "/themes/city.css", "/themes/80-cloud-deck.html"):
            self.assertRegex(name, rule)
        self.assertRegex("city.js", server.THEME_FILE)


class Quiet(http.server.SimpleHTTPRequestHandler):
    """The repo over HTTP, with the themes where a TV finds them (/tvos/themes/)."""

    def translate_path(self, path: str) -> str:
        if path.startswith("/tvos/themes/"):
            path = "/design/screensavers/" + path[len("/tvos/themes/"):]
        return super().translate_path(path)

    def log_message(self, *args) -> None:
        pass


# What the city in the screensaver's frame shows now.
CITY = """(()=>{const d=document.querySelector('.jsb-under iframe')?.contentDocument;if(!d) return null;
  return {looking:d.documentElement.classList.contains('city-looking'),place:d.querySelector('.city-cap-n').textContent,
    text:d.querySelector('.city-cap-d span')?.textContent||'',error:d.getElementById('fr-error')?.textContent||''};})()"""
ROOM = """saver.update({room:'Test',weather:{temp:61,sky:'clear',low:52},
  headlines:[{title:'Story one',source:'A',at:Date.now()/1000-600},{title:'Story two',source:'B',at:Date.now()/1000-60}],
  lights:[{key:'lamp',name:'Lamp',on:true,color:'#ffaa55',brightness:50},{key:'strip',name:'Strip',on:false,color:'#7aa8ff'}]});"""


@unittest.skipUnless(headless.Chrome.available(), "no Chrome on this machine")
class TheRemoteLooksCloserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
        threading.Thread(target=cls.web.serve_forever, daemon=True).start()
        cls.chrome = headless.Chrome(size=(1280, 720)).__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.chrome.__exit__(None, None, None)
        cls.web.shutdown()
        cls.web.server_close()

    def start(self, scene: str) -> None:
        self.chrome.goto(f"http://127.0.0.1:{self.web.server_address[1]}/tests/fixtures/pages/standby-home.html")
        self.run_js(ROOM + "saver.show({scene:%s});" % json.dumps(scene) + """
          for(let i=0;i<80;i++) {await wait(100);const f=document.querySelector('.jsb-under iframe');
            if(f?.contentWindow?.Frame && f.contentDocument.readyState==='complete') break;}
          await wait(400);""")

    def run_js(self, body: str):
        return self.chrome.evaluate("(async()=>{await ready;%s})()" % body)

    def press(self, *names: str) -> list:
        """Each press, and whether the screensaver used it (false: the page wakes the TV)."""
        return self.run_js("const out=[];for(const k of %s) {out.push(saver.key(k));await wait(250);}return out;" % json.dumps(list(names)))

    def city(self) -> dict:
        return self.chrome.evaluate(CITY)

    def test_ok_still_wakes_the_tv_and_up_looks_closer(self) -> None:
        self.start("79-high-window")
        self.assertEqual(self.city()["error"], "")
        self.assertEqual(self.press("enter"), [False], "OK is not the city's until Up")
        self.assertFalse(self.city()["looking"])
        self.assertEqual(self.press("up"), [True])
        self.assertTrue(self.city()["looking"])

    def test_the_arrows_and_ok_are_the_citys_until_back(self) -> None:
        self.start("79-high-window")
        self.assertEqual(self.press("up", "right"), [True, True])
        self.assertEqual(self.run_js("return saver.where().scene;"), "79-high-window", "Right went to a place, not to the next theme")
        self.run_js("await wait(2600);")           # the camera arrives, then the words do
        here = self.city()
        self.assertEqual(here["place"], "Clock Roof")
        self.assertIn("61°", here["text"])
        self.assertEqual(self.press("escape"), [True])
        self.assertFalse(self.city()["looking"])
        self.assertEqual(self.press("escape", "enter"), [False, False], "after Back the keys are the page's again")

    def test_ok_on_the_news_asks_for_the_next_story(self) -> None:
        self.start("79-high-window")
        self.press("up")
        self.run_js("await wait(2600);")
        self.assertEqual(self.city()["text"], "Story one")
        self.assertEqual(self.press("enter"), [True])
        self.run_js("await wait(300);")
        self.assertEqual(self.city()["text"], "Story two")

    def test_ok_on_a_lamp_switches_that_light_and_no_other(self) -> None:
        self.start("79-high-window")
        # The Circus, right to Clock Roof, down to the light on the right wall.
        self.assertEqual(self.press("up", "right", "down"), [True, True, True])
        self.run_js("await wait(2600);")
        self.assertEqual(self.city()["place"], "Wall light")
        self.assertEqual(self.run_js("return toggled;"), [])
        self.press("enter")
        self.assertEqual(self.run_js("return toggled;"), ["lamp"])

    def test_the_phones_next_theme_takes_the_keys_back(self) -> None:
        self.start("79-high-window")
        self.press("up")
        self.assertNotEqual(self.run_js("return saver.step(1).scene;"), "79-high-window")

    def test_a_theme_that_is_not_a_city_gets_no_keys(self) -> None:
        self.start("12-moon-sea")
        self.assertEqual(self.press("enter", "escape"), [False, False])
        # Up and down are the cards' as before, left and right the scenes'.
        self.assertEqual(self.press("down", "up", "right"), [True, True, True])
        self.assertNotEqual(self.run_js("return saver.where().scene;"), "12-moon-sea")


if __name__ == "__main__":
    unittest.main()
