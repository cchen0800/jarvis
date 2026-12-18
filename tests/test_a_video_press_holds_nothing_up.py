"""A video press does not make the next press wait (Chris, 2026-12-18:
"Make the TV presses faster too, and lights instant").

The TV answers a video press only once the page shows it landed, up to
0.4 s later, and comments always take that long. The phone sent every
press one at a time, so an arrow pressed after Comments waited 402 ms in
the preview. Now it leaves at once (23 ms after a press 20 ms later)."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "web" / "remote.js").read_text()


class AVideoPressHoldsNothingUp(unittest.TestCase):
    def test_a_video_press_waits_for_what_came_before_and_holds_nothing_after(self) -> None:
        body = re.search(r"async function unheld\(path, payload\) \{(.*?)\n  \}", JS, re.S).group(1)
        self.assertIn("while (busy || queue.length || flying)", body)
        self.assertNotIn("busy = true", body)
        self.assertIn("action.type === 'media' ? unheld : ordered", JS)

    def test_comments_are_drawn_at_once_and_put_back_on_a_failure(self) -> None:
        body = re.search(r"async function commentsToggle\(\) \{(.*?)\n  \}", JS, re.S).group(1)
        self.assertLess(body.index("setComments(!was"), body.index("await tvAction"))
        self.assertIn("setComments(was, r)", body)


class LightsAreACut(unittest.TestCase):
    def test_a_look_and_all_on_or_off_have_no_glide(self) -> None:
        from homectl import fade
        self.assertEqual((fade.LOOK_S, fade.OFF_S), (0.0, 0.0))


if __name__ == "__main__":
    unittest.main()
