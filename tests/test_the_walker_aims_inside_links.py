"""The center of a reported box must hit a visible fragment of its link."""
import unittest
from pathlib import Path

from . import support  # noqa: F401
from homectl import browse
from tools import headless

PAGE = Path(__file__).parent / "fixtures/pages/wrapped-links.html"


@unittest.skipUnless(headless.Chrome.available(), "no Chrome on this machine")
class ClickableFragmentsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = headless.Chrome(size=(800, 600)).__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.chrome.__exit__(None, None, None)

    def setUp(self):
        self.chrome.goto(headless.file_url(PAGE))
        self.snap = self.chrome.evaluate(browse.SNAPSHOT_JS)

    def row(self, label):
        return next(e for e in self.snap["elements"] if e["label"] == label)

    def hit(self, row):
        b, vp = row["box"], self.snap["viewport"]
        x, y = (b["x"] + b["w"] / 2) * vp["w"], (b["y"] + b["h"] / 2) * vp["h"]
        return self.chrome.evaluate(f"document.elementFromPoint({x}, {y}).closest('a')?.id"), x, y

    def test_wrapped_link_center_is_clickable(self):
        # Prove this fixture exposes the old enclosing-rectangle bug.
        old_hit = self.chrome.evaluate("""(() => {
          const e = document.getElementById('wrapped'), r = e.getBoundingClientRect();
          return {fragments: e.getClientRects().length,
                  hit: document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)?.id};
        })()""")
        self.assertGreater(old_hit["fragments"], 1)
        self.assertNotEqual(old_hit.get("hit"), "wrapped")
        hit, x, y = self.hit(self.row("two linked words"))
        self.assertEqual(hit, "wrapped")
        self.chrome.click(x, y)
        self.assertEqual(self.chrome.evaluate("location.hash"), "#arrived")

    def test_partial_link_box_stays_in_the_viewport(self):
        row = self.row("Partly visible")
        self.assertTrue(row["onscreen"])
        b = row["box"]
        self.assertLessEqual(b["x"] + b["w"], 1.001)
        self.assertLessEqual(b["y"] + b["h"], 1.001)
        self.assertEqual(self.hit(row)[0], "partial")

    def test_horizontal_and_vertical_offscreen_links_are_marked_offscreen(self):
        for label in ("Outside view", "Below view"):
            self.assertFalse(self.row(label)["onscreen"])

    def test_changed_layout_recomputes_the_fragment(self):
        self.chrome.evaluate("document.querySelector('main').style.width='260px'")
        self.snap = self.chrome.evaluate(browse.SNAPSHOT_JS)
        self.assertEqual(self.hit(self.row("two linked words"))[0], "wrapped")

    def test_inserting_controls_does_not_renumber_an_existing_link(self):
        before = self.row("two linked words")["ref"]
        self.chrome.evaluate("""(() => {
          const b = document.createElement('button'); b.textContent = 'New topic';
          document.body.prepend(b);
        })()""")
        self.snap = self.chrome.evaluate(browse.SNAPSHOT_JS)
        self.assertEqual(self.row("two linked words")["ref"], before)
        self.assertNotEqual(self.row("New topic")["ref"], before)

    def test_replacement_element_cannot_inherit_the_old_handle(self):
        before = self.row("two linked words")["ref"]
        # Even a cloned data-jv attribute must not transfer identity.
        self.chrome.evaluate("""(() => {
          const a = document.getElementById('wrapped');
          a.replaceWith(a.cloneNode(true));
        })()""")
        self.snap = self.chrome.evaluate(browse.SNAPSHOT_JS)
        self.assertNotEqual(self.row("two linked words")["ref"], before)

    def test_hidden_then_visible_element_keeps_its_identity(self):
        before = self.row("two linked words")["ref"]
        self.chrome.evaluate("document.getElementById('wrapped').style.display='none'")
        self.chrome.evaluate(browse.SNAPSHOT_JS)
        self.chrome.evaluate("document.getElementById('wrapped').style.display=''")
        self.snap = self.chrome.evaluate(browse.SNAPSHOT_JS)
        self.assertEqual(self.row("two linked words")["ref"], before)
