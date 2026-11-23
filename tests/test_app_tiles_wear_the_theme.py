"""The app tiles wear the theme, on both TVs and on the phone.

Chris, 2026-11-22: "For a lot of the themes, can you redesign the apps, and
the app icons, especially in the remote and on the T V to match the theme?"
Shown a mockup, he chose the logos in the theme's own colours.

- Every app has a one-colour logo (livingroom/public/logos/marks, made by
  tools/logo_marks.mjs), so a theme can paint it in its own ink.
- Every theme and scene has a look (tvos/skins-data.js, made by
  tools/theme_skins.mjs): one of eight styles and colours read from its
  poster. The photos have none, and keep the brand tiles.
- The bedroom TV (tvos/os.js), the living room TV
  (livingroom/public/app.js) and the phone (web/remote.js) load the same
  three files and dress their tiles with the same helper.
- The layout varies with the theme too (Chris, the same evening: "modify
  the layout and make it vary for each theme"): the tile's shape, where the
  row sits across the screen, and how high.
"""
from __future__ import annotations

import io
import json
import re
import unittest
from pathlib import Path

from tests import support  # noqa: F401  dev profile before actuator imports
import server
from tests.test_the_tv_os_remote import Sink

ROOT = Path(server.config.APP_DIR)
STYLES = {"glass", "paper", "riso", "dot", "pixel", "soft", "block", "neon"}


def skins() -> dict:
    text = (ROOT / "tvos" / "skins-data.js").read_text()
    return json.loads(text[text.index("{"):text.rindex("}") + 1])


def themes() -> list[dict]:
    text = (ROOT / "design" / "screensavers" / "themes.js").read_text()
    return json.loads(text[text.index("["):text.rindex("]") + 1])


def get(path: str) -> tuple[str, bytes]:
    h = object.__new__(server.Handler)
    h.wfile, h.rfile = Sink(), io.BytesIO(b"")
    h.request_version, h.requestline = "HTTP/1.1", f"GET {path} HTTP/1.1"
    h.command, h.path, h.headers = "GET", path, {}
    h.client_address, h.close_connection, h.server = ("127.0.0.1", 5555), False, None
    h._handle("GET")
    head, _, body = h.wfile.getvalue().partition(b"\r\n\r\n")
    return head.decode(), body


class EveryAppHasALogoInOneColour(unittest.TestCase):
    def test_every_app_on_the_list_has_a_mark(self) -> None:
        apps = json.loads((ROOT / "tvos" / "apps.json").read_text())["apps"]
        missing = [a["id"] for a in apps
                   if not (ROOT / "livingroom/public/logos/marks" / (a["id"] + ".png")).is_file()]
        self.assertEqual(missing, [], "run node tools/logo_marks.mjs")

    def test_the_bedroom_serves_a_mark_for_a_day(self) -> None:
        head, body = get("/tvos/logos/marks/netflix.png")
        self.assertIn(" 200 ", head.split("\r\n")[0])
        self.assertIn("Content-Type: image/png", head)
        self.assertIn("Cache-Control: public, max-age=86400", head)
        self.assertTrue(body.startswith(b"\x89PNG"))

    def test_only_an_app_on_the_list_has_a_mark(self) -> None:
        for path in ("/tvos/logos/marks/unknown.png", "/tvos/logos/marks/../netflix.svg",
                     "/tvos/logos/marks/netflix.svg", "/tvos/logos/marks/../../server.py"):
            head, _ = get(path)
            self.assertIn(" 404 ", head.split("\r\n")[0], path)

    def test_the_living_room_serves_the_marks_and_the_look(self) -> None:
        js = (ROOT / "livingroom" / "server.mjs").read_text()
        self.assertIn(r"/^\/logos\/marks\/[a-z0-9]+\.png$/", js)
        for name in ("/skins.css", "/skins.js", "/skins-data.js"):
            self.assertIn(f"'{name}'", js)


class EveryThemeHasALook(unittest.TestCase):
    def test_every_theme_and_scene_has_one(self) -> None:
        got = skins()
        missing = [t["id"] for t in themes() if t["id"] not in got]
        self.assertEqual(missing, [], "run node tools/theme_skins.mjs")
        for scene in ("smiski", "flow", "aurora", "sky"):
            self.assertIn(scene, got)
        # The photos are someone's picture: the brand tiles stay.
        self.assertNotIn("photos", got)

    def test_a_look_is_a_known_style_with_colours(self) -> None:
        for sid, k in skins().items():
            self.assertIn(k["s"], STYLES, sid)
            for key in ("bg", "ink", "acc"):
                self.assertRegex(k[key], r"^#[0-9a-f]{6}$", (sid, key))
            if k["s"] == "block":
                self.assertEqual(len(k["ink2"]), 4, sid)
            if k["s"] == "riso":
                self.assertRegex(k["ink2"], r"^#[0-9a-f]{6}$", sid)

    def test_every_style_has_its_rules(self) -> None:
        css = (ROOT / "tvos" / "skins.css").read_text()
        for s in STYLES:
            self.assertIn(f"[data-skin={s}]", css, s)

    def test_the_logo_reads_on_its_tile(self) -> None:
        # Paper, soft, dot and pixel draw a solid tile; the logo on it must
        # read. Glass and neon sit over the theme and are checked by eye.
        def lum(h: str) -> float:
            def f(v: int) -> float:
                v /= 255
                return v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
            r, g, b = (int(h[i:i + 2], 16) for i in (1, 3, 5))
            return .2126 * f(r) + .7152 * f(g) + .0722 * f(b)
        for sid, k in skins().items():
            if k["s"] in ("paper", "soft", "dot", "pixel"):
                a, b = sorted((lum(k["ink"]), lum(k["bg"])), reverse=True)
                self.assertGreaterEqual((a + .05) / (b + .05), 3, sid)


class TheLayoutVariesWithTheTheme(unittest.TestCase):
    def test_every_look_names_a_layout(self) -> None:
        got = skins()
        for sid, k in got.items():
            l = k.get("l")
            self.assertIsInstance(l, dict, sid)
            self.assertIn(l["shape"], {"wide", "small", "square", "tall", "round"}, sid)
            self.assertIn(l["x"], {"full", "left", "center", "right"}, sid)
            self.assertIn(l["y"], {"bottom", "lifted"}, sid)
        # It really varies: more than one of each.
        for key in ("shape", "x", "y"):
            self.assertGreater(len({k["l"][key] for k in got.values()}), 1, key)

    def test_both_tvs_take_the_row_from_the_layout(self) -> None:
        css = (ROOT / "tvos" / "skins.css").read_text()
        self.assertIn(":root[data-row] :is(.mn-row,.app-row)", css)
        self.assertIn(":root[data-row] :is(.tile.row,.app-track>button)", css)
        # Each TV slides by the layout's tile size, not a fixed 280 px.
        os_js = (ROOT / "tvos" / "os.js").read_text()
        living = (ROOT / "livingroom" / "public" / "app.js").read_text()
        self.assertIn("window.JarvisSkins?.row?.()", os_js)
        self.assertIn("window.JarvisSkins?.row?.()", living)
        self.assertIn("(i-r.lead)*r.step", os_js)
        self.assertIn("(i - r.lead) * r.step", living)

    def test_the_photos_keep_the_old_row(self) -> None:
        helper = (ROOT / "tvos" / "skins.js").read_text()
        self.assertIn("unplace(root);\n    if (!k)", helper)
        self.assertIn("const DEFAULT_ROW = {step: 280, view: 1728, w: 256, lead: 2};", helper)


class AllThreeScreensWearIt(unittest.TestCase):
    def test_each_page_loads_the_three_files(self) -> None:
        home = (ROOT / "tvos" / "home.html").read_text()
        remote = (ROOT / "web" / "remote.html").read_text()
        living = (ROOT / "livingroom" / "public" / "tv.html").read_text()
        for page, base in ((home, "__TVOS_ASSETS__/"), (remote, "/tvos/"), (living, "/")):
            for name in ("skins.css", "skins-data.js", "skins.js"):
                self.assertIn(base + name, page)
        # The look's data and helper load before the page's own script.
        self.assertLess(home.index("skins.js"), home.index("os.js"))
        self.assertLess(remote.index("skins.js"), remote.index("remote.js"))
        self.assertLess(living.index("skins.js"), living.index("app.js"))

    def test_the_bedroom_serves_the_three_files(self) -> None:
        for name in ("skins.css", "skins.js", "skins-data.js"):
            head, _ = get("/tvos/" + name)
            self.assertIn(" 200 ", head.split("\r\n")[0], name)

    def test_each_screen_dresses_its_tiles_and_wears_the_look(self) -> None:
        os_js = (ROOT / "tvos" / "os.js").read_text()
        remote = (ROOT / "web" / "remote.js").read_text()
        living = (ROOT / "livingroom" / "public" / "app.js").read_text()
        self.assertIn("JarvisSkins?.dress(face,app.id,'/tvos/logos/marks/')", os_js)
        self.assertIn("JarvisSkins?.dress(b, a.id, '/tvos/logos/marks/')", remote)
        self.assertIn('JarvisSkins?.dress(b, s.id, "/logos/marks/")', living)
        # A TV wears what rests under Home; the phone what the room's TV shows.
        self.assertIn("window.JarvisSkins?.wear(root,saver?.where?.()?.scene)", os_js)
        self.assertIn("window.JarvisSkins?.wear(root, saver?.where?.()?.scene)", living)
        self.assertIn("wear(document.documentElement, saverShown())", remote)
        # The brand logo hides only while a look is worn.
        for js in (os_js, remote, living):
            self.assertIn("skin-brand", js)

    def test_a_tile_keeps_its_brand_logo_with_no_look(self) -> None:
        css = (ROOT / "tvos" / "skins.css").read_text()
        self.assertRegex(css, r"(?m)^\.skin-mark\{display:none\}")
        self.assertIn("[data-skin] .skin-tile .skin-brand{display:none!important}", css)
        helper = (ROOT / "tvos" / "skins.js").read_text()
        # A mark that fails to load gives the tile its brand logo back.
        self.assertIn("probe.onerror = () => { mark.remove(); face.classList.remove('skin-tile'); };", helper)

    def test_sizes_measure_the_tile_not_the_screen(self) -> None:
        # cqh on the face itself would measure the screen (it is its own
        # container), and every tile became a pill. The surface is the mark.
        css = (ROOT / "tvos" / "skins.css").read_text()
        for line in css.splitlines():
            m = re.match(r"\[data-skin(?:=\w+)?\] \.skin-tile\{(.*)\}$", line)
            if m:
                self.assertNotIn("cqh", m.group(1), line)


if __name__ == "__main__":
    unittest.main()
