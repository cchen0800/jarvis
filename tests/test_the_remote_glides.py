"""What a change pushes aside on the phone remote glides to its new place.

Chris, 2026-10-12: "Add more frame or motion animations throughout the
entire Jarvis remote app for a much smoother UX experience."

The remote already moved in most places (tabs, faces, sheets, lists, a
press). What was left jumped: a key the TV's state shows or hides (Skip,
the feed's own buttons), a section that folds, a box that opens under its
key. Each of those was a plain `hidden`, and everything beside it snapped
to its new place in one frame. Now the place of each neighbour is read
before the change and after it, and the difference is played back as a
move.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"


class TheHelpers(unittest.TestCase):
    def setUp(self) -> None:
        self.js = (WEB / "remote.js").read_text()

    def body(self, name: str) -> str:
        start = self.js.index(f"function {name}(")
        return self.js[start:self.js.index("\n  }\n", start)]

    def test_a_glide_is_added_on_top_of_what_the_node_does(self) -> None:
        """A press scale or an entry on the same node must still show."""
        glide = self.body("glide")
        self.assertIn("composite: 'add'", glide)
        self.assertIn("{transform: 'translate(0px, 0px) scale(1, 1)'}", glide)

    def test_a_glide_reads_before_it_cancels_the_last_one(self) -> None:
        """The old place is where the node looks now, in the middle of a
        glide too. The new place is read with no glide on it."""
        glide = self.body("glide")
        read = glide.index("was.set(k, k.getBoundingClientRect())")
        cancel = glide.index("gliding.get(k)?.cancel()")
        change = glide.index("change();", cancel)
        self.assertLess(read, cancel)
        self.assertLess(cancel, change)

    def test_less_motion_gets_no_glide(self) -> None:
        self.assertIn("if (calm.matches || document.hidden || !box || !box.getClientRects().length) { change(); return 0; }",
                      self.body("glide"))

    def test_only_a_transform_moves(self) -> None:
        """The remote animates transform, opacity and a clip, nothing else."""
        for name in ("glide", "comeIn", "goOut", "appear", "setIcon"):
            for prop in re.findall(r"\{(\w+):", self.body(name)):
                self.assertIn(prop, ("transform", "opacity", "clipPath", "duration", "instant"), name)

    def test_no_clip_over_glass(self) -> None:
        """A clip, like a fade, makes glass under it go clear."""
        self.assertIn("isGlass(node) || node.querySelector('.glass')) return;", self.body("comeIn"))

    def test_the_first_call_only_sets_the_node(self) -> None:
        """That is how the page starts: nothing fades in on load. A view
        that has just come up arrives whole too."""
        appear = self.body("appear")
        self.assertIn("const first = node._shown === undefined", appear)
        self.assertIn("if (first || performance.now() - viewAt < 80 ||", appear)
        for where in ("function show(next) {\n    newView();", "function setRoom(key) {\n    newView();",
                      "if (on) {\n        newView();"):
            self.assertIn(where, self.js)

    def test_no_helper_takes_a_name_the_file_already_has(self) -> None:
        """remote.js is one scope. A second `show` would replace the tab
        switch with no error (2026-10-10: a second settle() did that)."""
        for name in ("glide", "comeIn", "goOut", "appear", "setIcon", "show", "reveal"):
            self.assertEqual(len(re.findall(rf"\n\s*(?:async )?function {name}\(", self.js)), 1, name)
        for name in ("gliding", "viewAt", "newView"):
            self.assertEqual(len(re.findall(rf"\b(?:const|let) {name}\b", self.js)), 1, name)


class WhereItIsUsed(unittest.TestCase):
    def setUp(self) -> None:
        self.js = (WEB / "remote.js").read_text()
        self.css = (WEB / "remote.css").read_text()

    def test_the_keys_the_tv_decides(self) -> None:
        for line in ("appear(skip, m.skip, 'rise');", "appear($('#np-next'), m.next);",
                     "appear($('#feed-speed'), on);", "appear(b, search);", "appear($('#pl-next'), m.next);",
                     "appear($('#apps'), !appsShut); appear($('#all-apps'), !appsShut);",
                     "appear($('#shows-block'), list.length);", "appear($('#scene-resume-row'), app);"):
            self.assertIn(line, self.js)

    def test_a_start_box_opens_and_shuts_with_the_page(self) -> None:
        self.assertIn("goOut(other, 'menu');\n      if (open) comeIn(box, 'menu'); else goOut(box, 'menu');", self.js)

    def test_play_turns_into_pause_with_a_pop(self) -> None:
        self.assertIn("setIcon(use, paused ? 'play' : 'pause');", self.js)

    def test_the_top_row_and_the_player_change_softly(self) -> None:
        for node in ("now-title", "now-sub", "pl-title", "np-title"):
            self.assertIn(f"setText($('#{node}'),", self.js)

    def test_a_bar_moves_between_its_readings(self) -> None:
        """The video's place is read four times a second. The bar slides
        from one reading to the next, and not under a finger."""
        fill = next(l for l in self.css.splitlines() if l.startswith(".scrub .fill"))
        self.assertIn("transition: transform .25s linear", fill)
        self.assertIn(".scrub.dragging .fill { transition: none; }", self.css)

    def test_a_key_that_lights_keeps_its_press(self) -> None:
        """A rule that sets `transition` replaces the button's own, so each
        one names the press move too."""
        for start in (".act, .tool {", ".vol-mute {", ".lp-names button {", ".power-row {", ".bar-light .bulb {"):
            line = next(l for l in self.css.splitlines() if l.startswith(start))
            self.assertIn("transition: transform var(--t-press) var(--ease-out), background-color .2s ease", line, start)


if __name__ == "__main__":
    unittest.main()
