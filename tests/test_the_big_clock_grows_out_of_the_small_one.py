"""The screensaver comes up and goes away as one move in two directions.

Chris, 2026-10-04: "a really nice, beautiful one when I hit the wake button
and get rid of the screensaver and vice versa". The clock is the hinge. The
home screen's small clock and the screensaver's big one are the same clock:
the big one grows out of the small one, and shrinks back onto it on a wake.
tvos/standby.js runs it for both rooms.

Chris, 2026-10-05, after he saw it on the bedroom TV: "all the stuff moves
around a little bit before the animation starts. Like the tiles, they don't
stay put", and "the time should stay fixed, right? But it moves, it gets
smaller". So the home screen holds still under the picture, and the two
clocks are the same picture at the moment one takes over from the other.

What must hold, and what these tests check in a real browser engine:

- the big clock starts and ends exactly on the small one, so no digit jumps
  when one takes over from the other;
- the width of a digit's cell is written down for every clock font, so a
  measure taken before the font loaded can never give the two clocks cells
  of two widths;
- a home clock that is not the same picture as the big one (another font,
  another width) is not stood in for at all;
- coming up, the home screen's apps are never touched: not moved, not
  faded; on a wake they rise into place, one a beat after the last, when
  the page names them (`rise`, both TV pages since 2026-10-26);
- under a picture that is see-through (a theme that runs under the page),
  the home screen fades as one thing, in its place;
- the home screen is never left with a part switched off, under the picture
  or after a wake;
- a press in the middle of either move turns it round from where it is;
- every part of a move starts at the same moment, held on its first frame
  until that frame is drawn, and no part waits with a delay (on the bedroom
  TV a part that started late lost its first frames and jumped);
- both ends of every part's move are written down (the bedroom TV's engine
  gets a frame it must work out wrong, and the part jumps at the end);
- a page that says nothing about its home screen still gets a screensaver.

Chris, 2026-10-09: "themes match when the screen is unlocked". The picture
does not leave on a wake any more. A scene of the screensaver's own drops
behind the page and stays there, under the home screen, which fades in over
it; only the clock, the cards and the rest of the screensaver's own parts go.
"""
import unittest
from pathlib import Path

from . import support  # noqa: F401
from tools import headless

PAGE = Path(__file__).parent / "fixtures/pages/standby-home.html"

# Every move jumps to its last frame, so a test does not wait two seconds
# for a picture to dissolve.
FINISH = "moves().forEach(a=>a.finish());await wait(30);"
# After a wake's moves are finished, the screensaver is put away when its
# own time is up.
AWAY = "moves().forEach(a=>a.finish());await wait(JarvisStandby.awayMs+400);"


@unittest.skipUnless(headless.Chrome.available(), "no Chrome on this machine")
class TheClockIsTheHingeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = headless.Chrome(size=(1280, 720)).__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.chrome.__exit__(None, None, None)

    def open(self, query=""):
        self.chrome.goto(headless.file_url(PAGE) + query)

    def run_js(self, body):
        return self.chrome.evaluate("(async()=>{await ready;%s})()" % body)

    def assertSameBoxes(self, big, small):
        self.assertEqual(len(big), len(small))
        self.assertGreater(len(big), 3)
        for a, b in zip(big, small):
            for x, y in zip(a, b):
                self.assertAlmostEqual(x, y, delta=0.5)

    def test_the_home_clock_is_drawn_in_cells_of_one_width(self):
        self.open()
        got = self.run_js("JarvisStandby.digits($('#time'),'10:41');return {text:$('#time').textContent,w:$$('#time .jsb-cell').map(n=>n.getBoundingClientRect().width)};")
        self.assertEqual(got["text"], "10:41")
        self.assertEqual(len(got["w"]), 4)
        # A 1 is as wide as a 0, so the clock keeps its width every minute.
        self.assertLess(max(got["w"]) - min(got["w"]), 0.01)

    def test_coming_up_the_big_clock_starts_on_the_small_one(self):
        self.open()
        # Read at once: the move holds on its first frame by itself.
        got = self.run_js("saver.show({scene:'aurora'});return look();")
        self.assertSameBoxes(got["big"], got["small"])
        self.assertEqual(got["digits"], "hidden", "the small digits step aside while the big ones stand in")
        self.assertEqual(got["veil"], 0, "the picture has not started to cover the home screen")

    def test_under_the_picture_the_home_screen_is_whole_again(self):
        self.open()
        got = self.run_js("saver.show({scene:'aurora'});" + FINISH + "return look();")
        self.assertEqual(got["veil"], 1)
        self.assertEqual(got["top"], "none")
        self.assertEqual(got["digits"], "visible")
        self.assertEqual(got["tiles"], [1, 1, 1, 1])
        self.assertEqual(got["parts"], [1, 1])
        self.assertEqual(got["moving"], 0, "nothing runs on once the picture is up")

    def test_a_wake_shrinks_the_clock_onto_the_small_one_and_leaves_nothing_behind(self):
        self.open()
        got = self.run_js("saver.show({scene:'aurora'});" + FINISH + """saver.hide();
          const first=look();
          // Read in the same moment. A frame later the screensaver lets its
          // held parts go, and a part let go at its end starts over.
          moves().forEach(a=>{a.pause();a.currentTime=a.effect.getComputedTiming().endTime;});
          const last=look();
          """ + AWAY + """
          return {first,last,after:look()};""")
        first, last, after = got["first"], got["last"], got["after"]
        self.assertTrue(first["passes"], "the home screen takes presses from the first moment")
        self.assertEqual(first["digits"], "hidden")
        self.assertSameBoxes(last["big"], last["small"])
        self.assertTrue(after["rested"], "the picture stays, under the home screen")
        self.assertEqual(got["after"]["under"], "aurora", "and the page is told which")
        self.assertEqual(after["digits"], "visible")
        self.assertEqual(after["tiles"], [1, 1, 1, 1])
        self.assertEqual(after["parts"], [1, 1])
        self.assertEqual(after["moving"], 0)
        # The focused app rose and landed lifted, as its own style has it.
        self.assertEqual(after["lifted"], "matrix(1.08, 0, 0, 1.08, 0, 0)")

    def test_a_wake_in_the_middle_of_coming_up_turns_round_on_the_spot(self):
        self.open()
        got = self.run_js("""saver.show({scene:'aurora'});await wait(450);
          const before=look();saver.hide();const turned=look();
          await wait(120);const later=look();
          """ + AWAY + """
          return {before,turned,later,after:look()};""")
        before, turned, later, after = got["before"], got["turned"], got["later"], got["after"]
        self.assertGreater(before["veil"], 0)
        self.assertLess(before["veil"], 1)
        self.assertAlmostEqual(turned["veil"], before["veil"], delta=0.02, msg="the picture does not jump at the turn")
        self.assertEqual(turned["top"], before["top"], "the clock does not jump at the turn")
        self.assertGreaterEqual(later["veil"], turned["veil"] - 0.02, "and it stays, under the home screen")
        self.assertTrue(after["rested"])
        self.assertEqual(after["home"], 1, "the home screen was never taken away")
        self.assertEqual(after["digits"], "visible")
        self.assertEqual(after["tiles"], [1, 1, 1, 1])
        self.assertEqual(after["moving"], 0)

    def test_a_sleep_in_the_middle_of_a_wake_turns_round_too(self):
        self.open()
        got = self.run_js("saver.show({scene:'aurora'});" + FINISH + """saver.hide();await wait(200);
          const before=look();saver.show({scene:'aurora'});const turned=look();
          """ + AWAY + """
          return {before,turned,after:look(),showing:saver.showing};""")
        before, turned, after = got["before"], got["turned"], got["after"]
        self.assertAlmostEqual(turned["veil"], before["veil"], delta=0.02)
        self.assertEqual(turned["top"], before["top"])
        self.assertFalse(turned["passes"], "it takes the screen back")
        self.assertTrue(got["showing"])
        self.assertFalse(after["saverHidden"], "the wake's own ending does not put it away")
        self.assertEqual(after["veil"], 1)
        self.assertEqual(after["top"], "none")
        self.assertEqual(after["digits"], "visible")
        self.assertEqual(after["moving"], 0)

    def test_every_part_of_a_move_starts_together(self):
        self.open()
        read = """({n:moves().length,
            states:[...new Set(moves().map(a=>a.playState))],
            starts:[...new Set(moves().map(a=>Math.round(a.startTime)))].length,
            delays:moves().filter(a=>a.effect.getTiming().delay).length,
            veil:Number(getComputedStyle($('.jsb-veil')).opacity),tiles:look().tiles})"""
        got = self.run_js("""saver.show({scene:'aurora'});const upHeld=%s;await wait(200);const upRunning=%s;
          moves().forEach(a=>a.finish());await wait(30);
          saver.hide();const awayHeld=%s;await wait(200);const awayRunning=%s;
          return {upHeld,upRunning,awayHeld,awayRunning};""" % (read, read, read, read))
        for way in ("up", "away"):
            held, running = got[way + "Held"], got[way + "Running"]
            self.assertGreater(held["n"], 6, way)
            self.assertEqual(held["states"], ["paused"], "%s: every part waits for the first frame" % way)
            self.assertEqual(held["delays"], 0, "%s: a part's wait is inside its frames, never a delay" % way)
            self.assertEqual(running["states"], ["running"], "%s: then all of them run" % way)
            self.assertEqual(running["starts"], 1, "%s: and they started at the same moment" % way)
        # Held, the picture is as it was: nothing shows before the move starts.
        self.assertEqual(got["upHeld"]["veil"], 0)
        self.assertEqual(got["upHeld"]["tiles"], [1, 1, 1, 1])
        self.assertEqual(got["awayHeld"]["veil"], 1)
        self.assertEqual(got["awayHeld"]["tiles"], [1, 1, 1, 1])

    def test_on_a_wake_the_row_rises_and_coming_up_it_holds_still(self):
        """Chris, 2026-10-26: "beautiful frame motion animations when i hit
        wake on both the tv and the remote". The row of apps rises into
        place on a wake. Coming up it holds still, as it has since
        2026-10-05 ("the tiles, they don't stay put")."""
        self.open("?rise")
        got = self.run_js("""saver.show({scene:'aurora'});const up=look();""" + FINISH + """
          saver.hide();
          const row=moves().filter(a=>a.effect.target?.closest?.('#row')),k=row.map(a=>a.effect.getKeyframes());
          const out={upMoves:up.rowMoves,n:row.length,delays:row.filter(a=>a.effect.getTiming().delay).length,
            first:k.map(f=>[f[0].opacity,f[0].transform]),last:k.map(f=>[f[f.length-1].opacity,f[f.length-1].transform]),
            holds:k.map(f=>f.length===3?f[1].computedOffset:0),states:[...new Set(row.map(a=>a.playState))]};
          """ + AWAY + """return {...out,after:look()};""")
        self.assertEqual(got["upMoves"], 0, "coming up, no move has hold of a tile")
        self.assertEqual(got["n"], 4, "every tile on the screen rises, and the hidden one does not")
        self.assertEqual(got["delays"], 0, "each tile's wait is inside its frames")
        self.assertEqual(got["states"], ["paused"], "the tiles start with the rest of the move")
        for opacity, transform in got["first"]:
            self.assertEqual(float(opacity), 0)
            self.assertIn("translateY(56px)", transform)
        # Each ends where it stands, the lifted tile at its own size.
        self.assertEqual([float(o) for o, _ in got["last"]], [1, 1, 1, 1])
        self.assertIn("1.08", got["last"][0][1])
        self.assertEqual(got["holds"], sorted(got["holds"]))
        self.assertLess(got["holds"][0], got["holds"][-1], "one tile a beat after the last")
        after = got["after"]
        self.assertEqual(after["tiles"], [1, 1, 1, 1])
        self.assertEqual(after["rowMoves"], 0)
        self.assertIn("1.08", after["lifted"])

    def test_both_ends_of_every_part_are_written_down(self):
        """A frame left for the browser to work out is wrong in the bedroom
        TV's engine: when the part's style changes on the way, the part
        stops where it is and jumps at the end. Each card popped in."""
        self.open()
        read = """moves().map(a=>{const k=a.effect.getKeyframes(),
            names=f=>Object.keys(f).filter(n=>!['offset','computedOffset','easing','composite'].includes(n)).sort().join();
            return {first:k[0].computedOffset,last:k[k.length-1].computedOffset,a:names(k[0]),z:names(k[k.length-1])};})"""
        got = self.run_js("saver.show({scene:'aurora'});const up=%s;" % read + FINISH + "saver.hide();return {up,away:%s};" % read)
        for way in ("up", "away"):
            self.assertGreater(len(got[way]), 6, way)
            for part in got[way]:
                self.assertEqual((part["first"], part["last"]), (0, 1), way)
                self.assertTrue(part["a"], way)
                self.assertEqual(part["a"], part["z"], "%s: the same things are named at both ends" % way)

    def test_the_home_screens_apps_hold_still(self):
        """The picture dissolves over them and off them. They are never
        moved or faded, at any moment of either move."""
        self.open()
        got = self.run_js("""const seen=[],see=what=>{const l=look();seen.push([what,l.row,l.rowMoves]);};
          see('at rest');
          saver.show({scene:'aurora'});see('up, held');await wait(250);see('up, moving');await wait(500);see('up, later');
          """ + FINISH + """see('up, done');
          saver.hide();see('away, held');await wait(250);see('away, moving');await wait(400);see('away, later');
          """ + AWAY + """see('home again');return seen;""")
        rest = got[0][1]
        self.assertIn("matrix(1.08", rest, "the focused app is lifted, as its own style has it")
        for what, row, moves in got:
            self.assertEqual(row, rest, what)
            self.assertEqual(moves, 0, "%s: no move has hold of an app" % what)

    def test_under_a_see_through_picture_the_home_screen_fades_as_one(self):
        """A theme that runs under the page has a see-through picture, which
        cannot cover the home screen. The home screen then fades in its
        place, as one thing. Under a solid picture it is never faded."""
        self.open()
        solid = self.run_js("""saver.show({scene:'aurora'});await wait(500);const up=look().home;
          """ + FINISH + """saver.hide();await wait(400);const away=look().home;""" + AWAY + """return {up,away,after:look().home};""")
        self.assertEqual(solid["up"], 1, "a solid picture covers the home screen by itself")
        self.assertGreater(solid["away"], 0)
        self.assertLess(solid["away"], 1, "on a wake the home screen fades in over the picture, which stays")
        self.assertEqual(solid["after"], 1)
        self.open()
        got = self.run_js("""$('.jsb-veil').style.background='transparent';
          saver.show({scene:'aurora'});const first=look();await wait(500);const mid=look();
          moves().forEach(a=>{a.pause();a.currentTime=a.effect.getComputedTiming().endTime;});const last=look();
          """ + FINISH + """saver.hide();const back=look();await wait(450);const rising=look();
          """ + AWAY + """return {first:first.home,mid:mid.home,last:last.home,row:[first.row===mid.row,mid.rowMoves],
            back:back.home,rising:rising.home,after:look().home,moving:look().moving};""")
        self.assertEqual(got["first"], 1, "it starts whole")
        self.assertGreater(got["mid"], 0)
        self.assertLess(got["mid"], 1, "and fades")
        self.assertEqual(got["last"], 0, "until it is gone")
        self.assertEqual(got["row"], [True, 0], "its apps keep their places, and no move has hold of one")
        self.assertEqual(got["back"], 0, "a wake starts from nothing")
        self.assertGreater(got["rising"], 0)
        self.assertLess(got["rising"], 1)
        self.assertEqual((got["after"], got["moving"]), (1, 0))

    def test_the_cells_of_every_clock_font_are_written_down_right(self):
        """The list in standby.js against the fonts themselves."""
        self.open()
        got = self.run_js("""const out={};
          for(const name of saver.fonts) {
            await saver.configure({font:name});
            const root=$('.jsb'),c=getComputedStyle($('.jsb .jsb-digits'));
            const spec=`${c.fontStyle} ${c.fontWeight} 100px ${c.fontFamily}`;
            await document.fonts.load(spec,'0123456789:');
            const ctx=document.createElement('canvas').getContext('2d');ctx.font=spec;
            let w=0;for(let d=0;d<10;d++) w=Math.max(w,ctx.measureText(String(d)).width);
            out[name]={loaded:document.fonts.check(spec,'0123456789:'),
              digit:[parseFloat(root.style.getPropertyValue('--digit')),w/100*1.02],
              colon:[parseFloat(root.style.getPropertyValue('--colon')),Math.max(ctx.measureText(':').width/100,.18)+.04]};
          }
          await saver.configure({font:'Condensed bold'});return out;""")
        self.assertEqual(len(got), 7)
        for name, row in got.items():
            self.assertTrue(row["loaded"], name)
            self.assertAlmostEqual(row["digit"][0], row["digit"][1], delta=0.0011, msg=name)
            self.assertAlmostEqual(row["colon"][0], row["colon"][1], delta=0.0011, msg=name)

    def test_a_wrong_measure_cannot_reach_a_clock_font(self):
        """On the bedroom TV a measure taken before the font had loaded gave
        the two clocks cells of two widths, until the page restarted. A font
        in the list is not measured at all."""
        self.open()
        got = self.run_js("""CanvasRenderingContext2D.prototype.measureText=()=>({width:77});
          const n=document.createElement('span');$('#clock').append(n);JarvisStandby.digits(n,'10:41');
          await saver.configure({font:'Condensed bold'});
          return {home:n.style.getPropertyValue('--digit'),big:$('.jsb').style.getPropertyValue('--digit'),
            first:$('#time').style.getPropertyValue('--digit')};""")
        self.assertEqual(got["home"], "0.504em")
        self.assertEqual(got["big"], "0.504em")
        self.assertEqual(got["first"], "0.504em")

    def test_a_home_clock_that_does_not_match_is_not_stood_in_for(self):
        """A stand-in that is not the same picture is a jump. The big clock
        then comes in by itself and the home clock is left alone."""
        for what, change in (("cells of another width", "$('#time').style.setProperty('--digit','0.567em');"),
                             ("another font", "$('#clock').style.fontFamily='\"JSB Geist\",sans-serif';")):
            self.open()
            got = self.run_js(change + """saver.show({scene:'aurora'});const up=look();""" + FINISH + """
              saver.hide();const away=look();""" + AWAY + """return {up,away,after:look()};""")
            for way in ("up", "away"):
                self.assertEqual(got[way]["digits"], "visible", "%s, %s: the home clock stays" % (what, way))
                self.assertEqual(got[way]["parts"], [1, 1], "%s, %s: and so do the parts beside it" % (what, way))
            self.assertNotEqual(got["up"]["big"][0][:2], got["up"]["small"][0][:2], what)
            self.assertTrue(got["after"]["away"], what)
            self.assertEqual(got["after"]["moving"], 0, what)

    def test_a_page_that_says_nothing_about_its_home_screen_still_works(self):
        self.open("?bare")
        got = self.run_js("""saver.show({scene:'aurora'});const first=look();""" + FINISH + """const up=look();
          saver.hide();""" + AWAY + """return {first,up,after:look()};""")
        self.assertEqual(got["first"]["digits"], "visible", "no clock is asked to step aside")
        self.assertEqual(got["up"]["veil"], 1)
        self.assertEqual(got["up"]["top"], "none")
        self.assertTrue(got["after"]["away"])
        self.assertEqual(got["after"]["tiles"], [1, 1, 1, 1])
        self.assertEqual(got["after"]["moving"], 0)


    def test_a_scene_rests_under_the_home_screen_and_comes_back_up_from_there(self):
        """Chris, 2026-10-09: the screen he unlocks matches the screensaver.
        After a wake the scene keeps running under the home screen, with
        none of the screensaver's own words left; the next time it comes up
        it is already there, so nothing dissolves in or out."""
        self.open()
        got = self.run_js("""saver.show({scene:'aurora'});""" + FINISH + """saver.hide();""" + AWAY + """
          const rested=look(),stage=getComputedStyle($('.jsb-stage')).visibility,clicks=getComputedStyle($('.jsb')).pointerEvents;
          const z=getComputedStyle($('.jsb')).zIndex;
          saver.show({scene:'aurora'});const veils=[look().veil];await wait(300);veils.push(look().veil);const mid=look();
          """ + FINISH + """return {rested,stage,clicks,z,veils,mid,up:look()};""")
        self.assertTrue(got["rested"]["rested"])
        self.assertEqual(got["rested"]["under"], "aurora")
        self.assertEqual(got["stage"], "hidden", "the clock and the cards are gone")
        self.assertEqual(got["clicks"], "none", "a press goes to the home screen")
        self.assertEqual(got["z"], "-1", "the picture lies under the page")
        self.assertEqual(got["rested"]["home"], 1)
        self.assertEqual(got["veils"], [1, 1], "the picture is already up: it does not dissolve in again")
        self.assertLess(got["mid"]["home"], 1, "the home screen fades off it instead")
        self.assertFalse(got["up"]["rested"])
        self.assertFalse(got["up"]["low"], "once up, the screensaver is on top again")
        self.assertEqual(got["up"]["top"], "none")
        self.assertEqual(got["up"]["moving"], 0)

    def test_the_phones_pick_rests_under_the_home_screen(self):
        self.open()
        got = self.run_js("""saver.rest({scene:'sky'});const sky=look();
          saver.pause(true);const paused=getComputedStyle($('.jsb')).visibility;saver.pause(false);
          const back=getComputedStyle($('.jsb')).visibility;
          saver.rest({scene:'not-a-scene'});return {sky,paused,back,none:look()};""")
        self.assertTrue(got["sky"]["rested"])
        self.assertEqual(got["sky"]["under"], "sky")
        self.assertEqual(got["paused"], "hidden", "an app over the home screen stops it being drawn")
        self.assertEqual(got["back"], "visible")
        self.assertTrue(got["none"]["saverHidden"], "a pick it does not know leaves nothing under the page")
        self.assertIsNone(got["none"]["under"])

    def test_the_home_screen_wears_a_themes_type_and_only_a_safe_one(self):
        self.open()
        got = self.run_js("""const html=document.documentElement,css=v=>html.style.getPropertyValue(v);
          JarvisStandby.wear({clock:{family:'"Instrument Serif", serif',weight:'400',style:'italic',spacing:'-0.025em'},
            css:['https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@1&display=swap','https://evil.example/x.css','javascript:alert(1)']});
          const on={typed:html.classList.contains('jsb-typed'),font:css('--theme-clock-font'),style:css('--theme-clock-style'),
            text:css('--theme-text-font'),links:$$('link[rel=stylesheet]').map(l=>l.href).filter(h=>h.startsWith('http'))};
          JarvisStandby.wear({clock:{family:'x"; } body { display:none',weight:900}});
          const bad={typed:html.classList.contains('jsb-typed'),font:css('--theme-clock-font')};
          JarvisStandby.wear(null);
          return {on,bad,off:{typed:html.classList.contains('jsb-typed'),font:css('--theme-clock-font')}};""")
        self.assertTrue(got["on"]["typed"])
        self.assertEqual(got["on"]["font"], '"Instrument Serif","JSB Instrument Serif","JSB Geist",sans-serif',
                         "a face the TVs carry is drawn from their own files when the web font is late")
        self.assertEqual(got["on"]["style"], "italic")
        self.assertEqual(got["on"]["text"], got["on"]["font"], "with no face for the date, the date wears the clock's")
        self.assertEqual(got["on"]["links"], ["https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@1&display=swap"])
        self.assertEqual(got["bad"], {"typed": False, "font": ""}, "a name that is not a font name is not worn")
        self.assertEqual(got["off"], {"typed": False, "font": ""})

if __name__ == "__main__":
    unittest.main()
