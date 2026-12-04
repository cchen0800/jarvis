"""An app grows out of its tile on both TVs, and Home is quicker.

Chris, 2026-12-04: "I think it's too sudden when we enter an app. It just
kind of flicks on the screen ... I want faster times for pressing home or
entering stuff."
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
    def test_the_tile_grows_when_the_app_opens_and_shrinks_on_home(self):
        self.assertIn("if(panelUp) growApp(s.payload?.src || ''); else dropGrown();", OS_JS)
        self.assertIn(".launch-cover{position:absolute;left:0;top:0;width:1920px;height:1080px", OS_CSS)

    def test_the_grow_moves_transform_and_never_runs_over_a_screensaver(self):
        self.assertIn("if(!stage || standbyOn || morningUp || dark || document.hidden", OS_JS)
        self.assertIn("duration:calmMotion.matches?160:420", OS_JS)

    def test_the_app_page_comes_in_from_a_touch_smaller_and_leaves_smaller(self):
        self.assertIn("private static let arriveInset: CGFloat = 0.025", PANEL)
        self.assertIn('layer.add(leave, forKey: "leave")', PANEL)
        self.assertIn('layer?.removeAnimation(forKey: "leave")', PANEL)

    def test_a_press_on_the_tv_row_goes_at_once(self):
        self.assertIn("setTimeout(flush,['move','scroll'].includes(action.type)?30:0)", OS_JS)

    def test_home_waits_at_most_0_6_s_for_the_videos_place(self):
        import server
        self.assertLessEqual(server.PLACE_READ_S, 0.6)


class LivingRoom(unittest.TestCase):
    def test_a_phone_launch_grows_the_tile_too(self):
        self.assertIn("grow: (id) => {", APP_JS)
        self.assertIn("browser.grow?.(service.id).catch(()=>{});", SERVER_MJS)
        self.assertIn("async grow(id) {", BROWSER)

    def test_home_comes_to_the_front_before_the_pause(self):
        home = BROWSER[BROWSER.index("async homePage("):]
        self.assertLess(home.index("Page.bringToFront"), home.index("mediaCall(script,'pause'"))

    def test_the_place_read_and_the_row_press_are_quick(self):
        self.assertIn("const PLACE_READ_MS=600;", SERVER_MJS)
        self.assertIn('setTimeout(flush, ["move", "scroll"].includes(action.type) ? 30 : 0)', APP_JS)


if __name__ == "__main__":
    unittest.main()
