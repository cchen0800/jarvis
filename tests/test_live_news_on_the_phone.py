"""Live news on the phone's Home: local and world channels, live on the TV.

Chris, 2026-12-04: "can we put news on here as well like local news as well
as global", then "No, I mean live news."
"""
import re
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401
import server
from homectl import livenews

ROOT = Path(__file__).resolve().parents[1]
LIVE_PAGE = ('<link rel="canonical" href="https://www.youtube.com/watch?v=s3iVFJoxrYc">'
             '<meta name="title" content="LIVE: ABC7 Eyewitness News &amp; more">"isLiveNow":true')
OFF_PAGE = '<link rel="canonical" href="https://www.youtube.com/channel/UCSWoppsVL0TLxFQ2qP_DLqQ">'


class Page:
    def __init__(self, text):
        self.text = text

    def read(self):
        return self.text.encode()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Channels(unittest.TestCase):
    def setUp(self):
        livenews._CACHE.clear()
        self.addCleanup(livenews._CACHE.clear)

    def read(self, pages):
        def opened(req, timeout):
            handle = req.full_url.split("/@")[1].split("/")[0]
            return Page(pages.get(handle, OFF_PAGE))
        return mock.patch.object(livenews.urllib.request, "urlopen", side_effect=opened)

    def test_a_live_channel_plays_the_video_youtube_lands_on_now(self):
        with mock.patch.object(livenews.devmode, "faking", return_value=False), self.read({"ABC7": LIVE_PAGE}):
            out = livenews.channels()
        abc7 = next(c for c in out["local"] if c["id"] == "abc7")
        self.assertEqual(abc7["url"], "https://www.youtube.com/watch?v=s3iVFJoxrYc")
        self.assertEqual(abc7["video"], "s3iVFJoxrYc")
        self.assertEqual(abc7["title"], "LIVE: ABC7 Eyewitness News & more")
        self.assertTrue(abc7["live"])

    def test_a_station_not_live_on_youtube_opens_its_own_live_page(self):
        with mock.patch.object(livenews.devmode, "faking", return_value=False), self.read({}):
            out = livenews.channels()
        ids = [c["id"] for c in out["local"]]
        self.assertEqual(ids, ["nbc4", "cbsla"], "a channel with no live video and no site is left off")
        self.assertEqual(out["local"][0]["url"], "https://www.nbclosangeles.com/watch/")
        self.assertFalse(out["local"][0]["live"])
        self.assertEqual(out["world"], [])

    def test_a_failed_read_tries_again_in_a_minute_not_ten(self):
        with mock.patch.object(livenews.devmode, "faking", return_value=False), \
                mock.patch.object(livenews.urllib.request, "urlopen", side_effect=OSError("down")):
            got = livenews._stream("ABC7", False)
        self.assertIsNone(got["id"])
        self.assertLess(livenews.time.time() - got["at"], livenews.FRESH_S)
        self.assertGreater(livenews.time.time() - got["at"], livenews.FRESH_S - 70)

    def test_the_dev_profile_reads_no_network(self):
        with mock.patch.object(livenews.urllib.request, "urlopen", side_effect=AssertionError("network")):
            out = livenews.channels()
        self.assertTrue(out["local"] and out["world"])

    def test_both_tabs_have_local_and_world_channels(self):
        self.assertEqual(set(livenews.CHANNELS), {"local", "world"})
        names = {c[1] for c in livenews.CHANNELS["world"]}
        self.assertIn("BBC News", names)
        self.assertIn("ABC7", {c[1] for c in livenews.CHANNELS["local"]})


class Door(unittest.TestCase):
    def test_the_route_is_there_and_no_guest_reaches_it(self):
        self.assertIn("/news/live", server.ROUTES["GET"])
        for role in server.GUEST_ROLES:
            self.assertNotIn("/news/live", server.allowed_paths(role))
        self.assertFalse(server.island_guest_path("/news/live"))


class Phone(unittest.TestCase):
    js = (ROOT / "web/remote.js").read_text()
    css = (ROOT / "web/remote.css").read_text()

    def test_home_paints_the_row_and_a_tap_opens_the_channel_on_the_tv(self):
        self.assertIn("paintLive();", self.js[self.js.index("function paintHome()"):][:900])
        block = self.js[self.js.index("// ----------------------------------------------------------- Live news"):]
        self.assertIn("send({type: 'open', url: c.url})", block[:3000])
        self.assertIn("!LOCK && features().has('links')", block[:3000])

    def test_a_group_name_in_all_apps_is_not_shaped_like_a_tile(self):
        # It took a 16:9 tile shape across three columns: 203 px tall.
        self.assertIn(".app-grid .app:not(.group-head) { aspect-ratio: 16 / 9;", self.css)
        skins = (ROOT / "tvos/skins.css").read_text()
        self.assertFalse(re.search(r"\.app-grid \.app\{aspect-ratio", skins))


class LightsKey(unittest.TestCase):
    """Chris, 2026-12-04: "can you add the lights option to the menu bar at
    the bottom"."""
    html = (ROOT / "web/remote.html").read_text()
    js = (ROOT / "web/remote.js").read_text()

    def test_lights_stands_where_back_was_and_back_is_hidden(self):
        # Chris, 2026-12-04: "Go back to the original layout but replace the
        # back button with lights."
        strip = self.html[self.html.index('id="key-strip"'):self.html.index('<nav id="bar"')]
        left = strip[strip.index('keys-left'):strip.index('id="home-key"')]
        self.assertLess(left.index('id="mode-key"'), left.index('id="lights-key"'))
        self.assertIn('#i-bulb', left[left.index('id="lights-key"'):][:300])
        back = left[left.index('id="back-key"'):]
        self.assertIn(' hidden>', back[:back.index('>') + 1])
        right = strip[strip.index('keys-right'):]
        self.assertNotIn('lights-key', right)

    def test_two_quick_presses_on_home_are_back(self):
        # "Make it so if I double press the home button it goes back."
        self.assertIn("const HOME_TWICE_MS = 300;", self.js)
        tap = self.js[self.js.index("function homeTap()"):][:300]
        self.assertIn("keyPress('back'); return;", tap)
        self.assertIn("setTimeout(() => { homeWait = 0; goHome(); }, HOME_TWICE_MS);", tap)
        self.assertIn("onPress(b, homeTap);", self.js)

    def test_a_tap_opens_lights_and_a_second_tap_goes_back(self):
        self.assertIn("show(panel === 'lights' && !wide ? 'tv' : 'lights');", self.js)

    def test_the_screens_key_wears_no_second_bulb(self):
        self.assertIn("on === 'lights' ? 'grid' : TAB_ICONS[on]", self.js)


if __name__ == "__main__":
    unittest.main()
