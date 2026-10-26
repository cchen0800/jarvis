"""A picture Chris pins becomes a theme, with its own layout.

Chris, 2026-10-05: "the pinterest board to tv one ... hook it up to a FAL
api video generator, i also want the layout to be different every time and i
can choose where i want the time news etc, also animations should differ".

Three parts hold that up, and each is checked here with no network, no
model and no TV:

- design/screensavers/picture.js chooses a layout for a picture
  (`PictureLayout.choose`): the same picture gets the same layout on every
  screen, the next one asked for is another, a busy picture gets glass
  cards, and words never lie on the thing the picture is about.
- tools/picture_theme.py `read` writes the map that choice reads.
- tools/board.py reads a Pinterest board's feed and asks fal.ai for a clip
  that starts and ends on the same frame.
- The phone sends a layout for a theme (web/remote.js, Settings). The Mini
  keeps it (homectl/wallpapers.py) and both TVs read it from there: the
  bedroom's page in its screensaver data, the living room's through the
  P3's helper on the Mini. Only text in the layout's own grammar is kept,
  because a TV page puts it in an address.
"""
from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before the room's code loads
from homectl import wallpapers
import server

ROOT = Path(__file__).resolve().parent.parent
THEMES = ROOT / "design" / "screensavers"
sys.path.insert(0, str(ROOT / "tools"))
import board  # noqa: E402
import picture_theme  # noqa: E402

PICTURE_THEMES = ("73-seaside-kitchen", "74-cloud-door", "75-under-the-sky")
NODE = shutil.which("node")


def layouts(script: str):
    """Runs `script` in node with PictureLayout and each theme's map and
    focus in hand, and returns what it prints as JSON."""
    pages = {}
    for theme in PICTURE_THEMES:
        text = (THEMES / f"{theme}.html").read_text()
        focus = re.search(r"focus: \[([\d.]+), ([\d.]+)\]", text)
        pages[theme] = {"map": re.search(r"map: '([0-9a-f]+)'", text).group(1),
                        "focus": [float(focus.group(1)), float(focus.group(2))],
                        "seed": theme[3:] + ".jpg"}
    code = ("global.window={};global.document={};require(" + json.dumps(str(THEMES / "picture.js")) + ");"
            "const L=window.PictureLayout,T=" + json.dumps(pages) + ";"
            "const pick=(t,n,more)=>L.choose({...T[t],n,...(more||{})});"
            "console.log(JSON.stringify((()=>{" + script + "})()));")
    got = subprocess.run([NODE, "-e", code], capture_output=True, text=True, timeout=30)
    if got.returncode:
        raise AssertionError(got.stderr[-800:])
    return json.loads(got.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class TheLayoutIsChosenForThePicture(unittest.TestCase):
    def test_the_same_picture_gets_the_same_layout_and_the_next_is_another(self) -> None:
        got = layouts("return Object.keys(T).map(t=>[0,0,1,2,3,4].map(n=>L.text(pick(t,n))));")
        for row in got:
            self.assertEqual(row[0], row[1], "asked twice, one answer: both TVs must agree")
            self.assertEqual(len(set(row[1:])), 5, f"five asks, five layouts: {row}")
        # The calm pictures get every look in turn; no two in a row match.
        for row in got[1:]:
            looks = [text.split(",")[0] for text in row[1:]]
            self.assertEqual(len(set(looks)), 5, looks)
        self.assertNotEqual(got[1][0], got[2][0], "two pictures, two layouts")

    def test_a_busy_picture_gets_glass_cards(self) -> None:
        """Bare words cannot be read over the shelves of the kitchen."""
        got = layouts("return [0,1,2,3,4,5].map(n=>pick('73-seaside-kitchen',n).look);")
        self.assertEqual(set(got), {"glass"})
        # A look that was asked for by name is given all the same: the choice is Chris's.
        self.assertEqual(layouts("return pick('73-seaside-kitchen',0,{look:'serif'}).look;"), "serif")

    def test_no_part_lies_on_the_subject_or_on_another_part(self) -> None:
        got = layouts("""return Object.keys(T).flatMap(t=>[0,1,2,3,4,5].map(n=>{const l=pick(t,n),b=L.boxes(l),f=T[t].focus;
          const on=Object.values(b).some(r=>f[0]*1920>r[0]&&f[0]*1920<r[2]&&f[1]*1080>r[1]&&f[1]*1080<r[3]);
          const keys=Object.keys(b);
          const hit=keys.some((k,i)=>keys.slice(i+1).some(o=>l[k]!==l[o]&&b[k][0]<b[o][2]&&b[o][0]<b[k][2]&&b[k][1]<b[o][3]&&b[o][1]<b[k][3]));
          return [t,n,L.text(l),on,hit];}));""")
        for theme, n, text, on_subject, overlap in got:
            self.assertFalse(on_subject, f"{theme} {n} {text}: a part covers the subject")
            self.assertFalse(overlap, f"{theme} {n} {text}: two groups overlap")

    def test_a_layout_is_made_whole_and_a_wrong_value_is_dropped(self) -> None:
        got = layouts("""return [L.text(L.parse('poster,wipe,ml,ml,ml,br,off')), L.text(L.parse('nope,spin,zz,tl')),
          L.text(L.parse({look:'fine',news:'off'})), L.text(L.FOOT)];""")
        self.assertEqual(got[0], "poster,wipe,ml,ml,ml,br,off")
        self.assertEqual(got[1], "glass,rise,bl,tl,bl,br,bl", "what is wrong falls back to the glass cards at the foot")
        self.assertEqual(got[2], "fine,rise,bl,bl,bl,off,bl")
        self.assertEqual(got[3], "glass,rise,bl,bl,bl,br,bl")


class TheMapOfAPicture(unittest.TestCase):
    def test_every_picture_theme_carries_a_map_and_an_ink(self) -> None:
        for theme in PICTURE_THEMES:
            text = (THEMES / f"{theme}.html").read_text()
            self.assertRegex(text, r"\n  map: '[0-9a-f]{2304}',", theme)
            self.assertRegex(text, r"\n  ink: '#[0-9a-f]{6}',", theme)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    def test_the_map_knows_a_bright_cloud_from_a_dark_sea(self) -> None:
        hexmap, ink = picture_theme.measure(THEMES / "pictures" / "cloud-door.jpg")
        self.assertEqual(len(hexmap), 32 * 18 * 4)
        lum = [int(hexmap[i * 2:i * 2 + 2], 16) for i in range(32 * 18)]
        busy = [int(hexmap[(576 + i) * 2:(576 + i) * 2 + 2], 16) for i in range(32 * 18)]
        cloud, sea, sky = 4 * 32 + 16, 17 * 32 + 2, 1 * 32 + 2          # the cloud's head, the foot at the left, the head at the left
        self.assertGreater(lum[cloud], lum[sea] + 60)
        self.assertGreater(busy[cloud], busy[sky] + 10, "a cloud's edge is detail; an empty sky is not")
        self.assertRegex(ink, r"^#[0-9a-f]{6}$")
        r, g, b = (int(ink[i:i + 2], 16) for i in (1, 3, 5))
        self.assertGreater(b, r, "a blue picture gives a blue ink")
        self.assertLess(r + g + b, 200, "and a dark one")


FEED = """<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>Sky</title>
<item><title>A door in the sea &amp; a cloud</title><link>https://www.pinterest.com/pin/222/</link>
<description>&lt;a href="https://www.pinterest.com/pin/222/"&gt;&lt;img src="https://i.pinimg.com/236x/03/2c/95/032c95d3b48830a5620cb8df01fe934c.jpg"&gt;&lt;/a&gt;A door</description></item>
<item><title>No picture here</title><link>https://www.pinterest.com/pin/333/</link><description>words only</description></item>
<item><title>Storm</title><link>https://www.pinterest.com/pin/111/</link>
<description>&lt;img src="https://i.pinimg.com/236x/4b/07/3e/4b073e59b72b96a21e4bea6c24b66ab7.png"&gt;</description></item>
</channel></rss>"""


class TheBoard(unittest.TestCase):
    def test_a_boards_address_becomes_its_feed(self) -> None:
        for address in ("https://www.pinterest.com/chris/tv-themes/", "pinterest.com/chris/tv-themes",
                        "https://www.pinterest.com/chris/tv-themes.rss"):
            self.assertEqual(board.feed(address), "https://www.pinterest.com/chris/tv-themes.rss")
        for address in ("https://example.com/chris/tv-themes/", "https://www.pinterest.com/pin/123/x/y", "chris"):
            with self.assertRaises(SystemExit, msg=address):
                board.feed(address)

    def test_the_pins_come_out_newest_first_at_full_size(self) -> None:
        with patch.object(board, "fetch", return_value=FEED.encode()) as fetch:
            got = board.pins("https://www.pinterest.com/chris/tv-themes/")
        self.assertEqual(fetch.call_args.args[0], "https://www.pinterest.com/chris/tv-themes.rss")
        self.assertEqual([p["id"] for p in got], ["222", "111"], "an item with no picture is left out")
        self.assertEqual(got[0]["image"], "https://i.pinimg.com/originals/03/2c/95/032c95d3b48830a5620cb8df01fe934c.jpg")
        self.assertEqual(got[0]["title"], "A door in the sea & a cloud")
        self.assertTrue(got[1]["image"].endswith(".png"))

    def test_a_theme_gets_the_next_number(self) -> None:
        taken = max(int(p.name[:2]) for p in THEMES.glob("[0-9][0-9]-*.html"))
        if taken >= 99:
            # Every two-digit number is used (99 Smear and Sky panes,
            # 2026-10-26): it says so and makes nothing.
            with self.assertRaises(SystemExit):
                board.next_id("a-new-one")
            return
        self.assertEqual(board.next_id("a-new-one"), f"{taken + 1:02d}-a-new-one")


class TheClipFromFal(unittest.TestCase):
    def test_the_backdrop_is_the_first_frame_and_the_last(self) -> None:
        """So the clip ends where it began, and the loop on the TV has no
        jump. No sound, 1080p, and the key goes in the header fal.ai names."""
        calls, naps = [], []
        answers = [
            {"request_id": "r1", "status_url": "https://queue.fal.run/x/requests/r1/status",
             "response_url": "https://queue.fal.run/x/requests/r1"},
            {"status": "IN_QUEUE"}, {"status": "IN_PROGRESS"}, {"status": "COMPLETED"},
            {"video": {"url": "https://v3.fal.media/files/clip.mp4"}},
        ]

        def fetch(url, data=None, headers=None, timeout=60):
            calls.append((url, data, headers or {}))
            return b"MP4" if url.endswith("clip.mp4") else json.dumps(answers[len(calls) - 1]).encode()

        with patch.object(board, "fetch", fetch), patch.object(board, "env", lambda name: {"FAL_KEY": "k-test"}.get(name, "")):
            got = board.fal_clip(b"\xff\xd8jpeg", "The cloud billows.", sleep=naps.append)
        self.assertEqual(got, b"MP4")
        url, data, headers = calls[0]
        self.assertEqual(url, "https://queue.fal.run/fal-ai/veo3.1/fast/first-last-frame-to-video")
        self.assertEqual(headers["Authorization"], "Key k-test")
        body = json.loads(data)
        self.assertEqual(body["first_frame_url"], body["last_frame_url"])
        self.assertTrue(body["first_frame_url"].startswith("data:image/jpeg;base64,"))
        self.assertEqual((body["duration"], body["resolution"], body["generate_audio"], body["aspect_ratio"]),
                         ("8s", "1080p", False, "16:9"))
        self.assertEqual([c[0] for c in calls[1:4]], ["https://queue.fal.run/x/requests/r1/status"] * 3)
        self.assertTrue(all(c[2].get("Authorization") == "Key k-test" for c in calls[1:5]))
        self.assertNotIn("Authorization", calls[5][2], "the key does not go to the host that holds the file")
        self.assertEqual(len(naps), 2, "it waits between two looks at the job")

    def test_no_key_and_a_failed_job_both_stop_with_a_plain_line(self) -> None:
        with patch.object(board, "env", lambda name: ""), self.assertRaises(SystemExit) as stop:
            board.fal_clip(b"x", "p")
        self.assertIn("FAL_KEY", str(stop.exception))
        answers = iter([{"status_url": "s", "response_url": "r"}, {"status": "FAILED"}])
        with patch.object(board, "fetch", lambda *a, **k: json.dumps(next(answers)).encode()), \
                patch.object(board, "env", lambda name: "k" if name == "FAL_KEY" else ""), \
                self.assertRaises(SystemExit) as stop:
            board.fal_clip(b"x", "p", sleep=lambda s: None)
        self.assertIn("FAILED", str(stop.exception))

    def test_the_words_for_the_clip_hold_the_camera_still(self) -> None:
        said = board.motion_of("74-cloud-door")
        self.assertIn("camera is locked off", said)
        self.assertIn("last frame is the same as the first frame", said)


class TheLayoutThePhoneChose(unittest.TestCase):
    def setUp(self) -> None:
        self.home = Path(tempfile.mkdtemp())
        self.file = self.home / "apps" / "homectl" / "var" / "theme_layouts.json"
        self.file.parent.mkdir(parents=True)
        p = patch.object(wallpapers, "LAYOUTS_FILE", self.file)
        p.start()
        self.addCleanup(p.stop)

    def test_a_picture_theme_keeps_a_layout_and_gives_it_back(self) -> None:
        got = wallpapers.set_layout("74-cloud-door", "serif,rise,tl,tl,tl,br,off")
        self.assertEqual((got["ok"], got["layout"]), (True, "serif,rise,tl,tl,tl,br,off"))
        wallpapers.set_layout("75-under-the-sky", "auto:3")
        self.assertEqual(wallpapers.layouts(), {"74-cloud-door": "serif,rise,tl,tl,tl,br,off", "75-under-the-sky": "auto:3"})
        # Empty gives the theme its own layout back.
        self.assertEqual(wallpapers.set_layout("74-cloud-door", "")["layouts"], {"75-under-the-sky": "auto:3"})
        self.assertEqual(wallpapers.set_layout("75-under-the-sky", None)["layouts"], {})

    def test_only_a_picture_theme_and_only_a_real_layout(self) -> None:
        for theme in ("01-molten-chrome", "99-not-a-theme", "", None, "../server"):
            with self.assertRaises(ValueError, msg=theme):
                wallpapers.set_layout(theme, "auto")
        for layout in ("serif", "serif,rise,tl,tl,tl,br", "serif,rise,tl,tl,tl,br,xx", "neon,rise,tl,tl,tl,br,bl",
                       "auto:999", "auto:1&x=1", "<script>", 7, {"look": "serif"}):
            with self.assertRaises(ValueError, msg=str(layout)):
                wallpapers.set_layout("74-cloud-door", layout)
        self.assertEqual(wallpapers.layouts(), {})
        # A file somebody edited by hand: what is not a layout is not handed on.
        self.file.write_text(json.dumps({"74-cloud-door": "poster,wipe,ml,ml,ml,ml,bl", "75-under-the-sky": "\"><script>",
                                         "../x": "auto", "73-seaside-kitchen": 5}))
        self.assertEqual(wallpapers.layouts(), {"74-cloud-door": "poster,wipe,ml,ml,ml,ml,bl"})

    def test_both_tvs_and_the_phone_read_the_same_layouts(self) -> None:
        wallpapers.set_layout("74-cloud-door", "fine,wipe,bl,tl,tl,br,tr")
        want = {"74-cloud-door": "fine,wipe,bl,tl,tl,br,tr"}
        # The bedroom's page, in its screensaver data.
        self.assertEqual(server._tvos_standby()["layouts"], want)
        # The living room's, through the P3's helper on the Mini.
        spec = importlib.util.spec_from_file_location("lights_bridge_for_layouts", ROOT / "livingroom" / "bridge" / "lights_bridge.py")
        bridge = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bridge)

        def no_call(*args, **kwargs):
            raise OSError("no room in a test")
        with patch.object(Path, "home", return_value=self.home):
            self.assertEqual(bridge.ambient(no_call)["layouts"], want)
            self.file.write_text(json.dumps({**want, "75-under-the-sky": "nope", "bad id": "auto"}))
            self.assertEqual(bridge.ambient(no_call)["layouts"], want, "the helper checks the file again itself")
        self.file.unlink()
        with patch.object(Path, "home", return_value=self.home):
            self.assertEqual(bridge.ambient(no_call)["layouts"], {})

    def test_the_tvs_page_and_the_theme_hold_the_same_grammar(self) -> None:
        """Four places check a layout's text: the Mini, its helper for the
        P3, the P3, and the screensaver page. One that falls behind would
        drop a layout the others pass."""
        mine = wallpapers.LAYOUT.pattern
        for path in ("tvos/standby.js", "livingroom/ambient.mjs", "livingroom/bridge/lights_bridge.py"):
            text = re.sub(r'"\s*\n\s*r"', "", (ROOT / path).read_text())      # a pattern written over two lines
            self.assertIn(mine, text.replace("\\\\", "\\"), path)
        page = (THEMES / "picture.js").read_text()
        for word in re.findall(r"[a-z]{2,6}", mine):
            if word not in ("auto", "off"):
                self.assertIn(f"'{word}'", page, f"picture.js does not know {word}")


if __name__ == "__main__":
    unittest.main()
