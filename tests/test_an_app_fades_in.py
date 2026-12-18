"""An app fades in on both TVs, the last app never shows, and Home is quicker.

Chris, 2026-12-04: "I think it's too sudden when we enter an app. It just
kind of flicks on the screen ... I want faster times for pressing home or
entering stuff." The same day, of the zoom out of the tile that followed:
"it looks ugly just like do a fade into the page", and "when I close one
app and open another, it shows the previous app very quickly".
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OS_JS = (ROOT / "tvos/os.js").read_text()
OS_CSS = (ROOT / "tvos/os.css").read_text()
APP_JS = (ROOT / "livingroom/public/app.js").read_text()
BROWSER = (ROOT / "livingroom/browser.mjs").read_text()
SERVER_MJS = (ROOT / "livingroom/server.mjs").read_text()
PANEL = (ROOT / "BurseStage/Sources/BurseStage/BrowserPanel.swift").read_text()


class Bedroom(unittest.TestCase):
    def test_the_launcher_does_not_zoom_out_of_the_tile(self):
        self.assertNotIn("growApp", OS_JS)
        self.assertNotIn("launch-cover", OS_CSS)
        self.assertNotIn("tileFrame", APP_JS)

    def test_the_app_page_fades_in_and_out_at_its_full_size(self):
        self.assertIn("animate(to: r.target, alpha: 1, from: r.target)", PANEL)
        self.assertNotIn("arriveInset", PANEL)
        self.assertNotIn('forKey: "leave"', PANEL)

    def test_the_last_app_is_out_of_sight_until_the_new_page_draws(self):
        show = PANEL[PANEL.index("func show(url: URL?"):]
        self.assertLess(show.index("if web.url?.host != nil || web.url == nil { coverPage() }"), show.index("web.load(URLRequest(url: url))"))
        commit = PANEL[PANEL.index("didCommit nav: WKNavigation!)"):]
        self.assertIn("uncoverWhenDrawn()", commit[:600])
        self.assertIn("requestAnimationFrame(() => requestAnimationFrame(r))", PANEL)
        for handler in ("didFinish nav", "didFail nav", "didFailProvisionalNavigation nav"):
            body = PANEL[PANEL.index(handler):][:700]
            self.assertIn("uncoverPage()", body, handler)

    def test_a_press_on_the_tv_row_goes_at_once(self):
        self.assertIn("setTimeout(flush,['move','scroll'].includes(action.type)?30:0)", OS_JS)

    def test_home_waits_at_most_0_6_s_for_the_videos_place(self):
        import server
        self.assertLessEqual(server.PLACE_READ_S, 0.6)


class LivingRoom(unittest.TestCase):
    def test_a_phone_launch_fades_too(self):
        self.assertIn("grow: (id) => {", APP_JS)
        self.assertIn("browser.grow?.(service.id).catch(()=>{});", SERVER_MJS)
        self.assertIn("async grow(id) {", BROWSER)
        self.assertIn("cover.animate([{ opacity: 0 }, { opacity: 1 }], {", APP_JS)

    def test_home_comes_to_the_front_before_the_pause(self):
        home = BROWSER[BROWSER.index("async homePage("):]
        self.assertLess(home.index("Page.bringToFront"), home.index("mediaCall(script,'pause'"))

    def test_the_place_read_and_the_row_press_are_quick(self):
        self.assertIn("const PLACE_READ_MS=600;", SERVER_MJS)
        self.assertIn('setTimeout(flush, ["move", "scroll"].includes(action.type) ? 30 : 0)', APP_JS)


if __name__ == "__main__":
    unittest.main()
