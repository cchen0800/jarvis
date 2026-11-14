"""YouTube's results come back to the phone (homectl/ytsearch.py).

Chris, 2026-10-21: "i want to significantly improve the youtube experience on
the remote, main difficulty is using youtube search", then "latency is
critical here as in i don't want to see any". Before, the TV opened YouTube's
results page and he picked with one blind tap at the middle of the screen.

These tests hold what the speed rests on (one trip per set of words, kept
answers, a failure that is not kept) and the doors a search may come
through: the public door for the owner and for Aaron, and the Wi-Fi line.
"""
from __future__ import annotations

import asyncio
import inspect
import json
import re
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from tests.test_aaron_has_the_living_room_remote import AARON, CHRIS, AtTheDoor, ask
import server
from homectl import rtc, ytsearch

ROOT = Path(__file__).resolve().parent.parent


def video(vid, title, url=None, length="4:05", badges=None):
    nav = {"commandMetadata": {"webCommandMetadata": {"url": url or "/watch?v=" + vid}}}
    nav["reelWatchEndpoint" if (url or "").startswith("/shorts/") else "watchEndpoint"] = {"videoId": vid}
    row = {"videoId": vid, "title": {"runs": [{"text": title}]},
           "ownerText": {"runs": [{"text": "A channel"}]},
           "shortViewCountText": {"simpleText": "1.2M views"},
           "publishedTimeText": {"simpleText": "2 years ago"},
           "navigationEndpoint": nav}
    if length:
        row["lengthText"] = {"simpleText": length}
    if badges:
        row["badges"] = badges
    return {"videoRenderer": row}


def shorts_shelf(*ids):
    return {"gridShelfViewModel": {"contents": [
        {"shortsLockupViewModel": {
            "onTap": {"innertubeCommand": {"reelWatchEndpoint": {"videoId": i}}},
            "overlayMetadata": {"primaryText": {"content": "Short " + i},
                                "secondaryText": {"content": "9K views"}}}} for i in ids]}}


def answer(*items):
    return {"contents": {"twoColumnSearchResultsRenderer": {"primaryContents": {"sectionListRenderer": {
        "contents": [{"itemSectionRenderer": {"contents": list(items)}},
                     {"continuationItemRenderer": {}}]}}}}}


ANSWER = answer(
    video("aaaaaaaaaaa", "First video"),
    shorts_shelf("sssssssssss", "ttttttttttt"),
    video("bbbbbbbbbbb", "A Short in the list", url="/shorts/bbbbbbbbbbb", length=""),
    video("ccccccccccc", "Live now", length="",
          badges=[{"metadataBadgeRenderer": {"label": "LIVE"}}]),
    video("aaaaaaaaaaa", "First video again"),
    {"channelRenderer": {"channelId": "x"}},
)


class Fresh(unittest.TestCase):
    """Each test starts with nothing kept and a pretend YouTube."""

    def setUp(self):
        ytsearch._cache.clear()
        self.asked, self.how = [], []

        def fake(q, background=False):
            self.asked.append(q)
            self.how.append(background)
            return ANSWER
        p = patch.object(ytsearch, "_ask", side_effect=fake)
        self.ask = p.start()
        self.addCleanup(p.stop)
        self.addCleanup(ytsearch._cache.clear)


class TheAnswer(Fresh):
    def test_videos_in_youtubes_order_with_shorts_marked(self):
        items = ytsearch.parse(ANSWER)
        self.assertEqual([v["id"] for v in items],
                         ["aaaaaaaaaaa", "sssssssssss", "ttttttttttt", "bbbbbbbbbbb", "ccccccccccc"])
        first = items[0]
        self.assertEqual(first, {"id": "aaaaaaaaaaa", "title": "First video", "channel": "A channel",
                                 "length": "4:05", "views": "1.2M views", "age": "2 years ago",
                                 "live": False, "short": False})
        self.assertEqual([v["short"] for v in items], [False, True, True, True, False])
        self.assertEqual(items[1]["title"], "Short sssssssssss")
        self.assertTrue(items[4]["live"])

    def test_an_answer_with_no_results_is_an_error_not_an_empty_list(self):
        with self.assertRaises(ValueError):
            ytsearch.parse({"responseContext": {}})

    def test_shorts_stay_out_unless_asked_for(self):
        out = ytsearch.search("skate")
        self.assertTrue(out["ok"])
        self.assertEqual([v["id"] for v in out["results"]], ["aaaaaaaaaaa", "ccccccccccc"])
        out = ytsearch.search("skate", shorts=True)
        self.assertEqual(len(out["results"]), 5)

    def test_empty_words_are_refused(self):
        self.assertFalse(ytsearch.search("   ")["ok"])
        self.assertFalse(ytsearch.search(None)["ok"])
        self.assertEqual(self.asked, [])

    def test_words_are_tidied_and_cut_short(self):
        self.assertEqual(ytsearch.clean("  white   lotus \n"), "white lotus")
        self.assertEqual(len(ytsearch.clean("x" * 900)), ytsearch.MAX_WORDS)


class TheSpeed(Fresh):
    def test_the_same_words_ask_youtube_once(self):
        a = ytsearch.search("Viking river")
        b = ytsearch.search("viking   RIVER")
        self.assertFalse(a["cached"])
        self.assertTrue(b["cached"])
        self.assertEqual(self.asked, ["Viking river"])

    def test_an_old_answer_is_asked_again(self):
        with patch.object(ytsearch.time, "monotonic", return_value=1000.0):
            ytsearch.search("viking")
        with patch.object(ytsearch.time, "monotonic", return_value=1000.0 + ytsearch.KEEP_S + 1):
            ytsearch.search("viking")
        self.assertEqual(len(self.asked), 2)

    def test_two_asks_at_once_share_one_trip(self):
        gate = threading.Event()

        def slow(q, background=False):
            self.asked.append(q)
            gate.wait(5)
            return ANSWER
        self.ask.side_effect = slow
        outs = []
        threads = [threading.Thread(target=lambda: outs.append(ytsearch.search("sam alfred")))
                   for _ in range(3)]
        for t in threads:
            t.start()
        time.sleep(0.2)
        gate.set()
        for t in threads:
            t.join(5)
        self.assertEqual(self.asked, ["sam alfred"])
        self.assertEqual(len(outs), 3)
        self.assertTrue(all(o["ok"] and len(o["results"]) == 2 for o in outs))

    def test_a_failure_is_said_plainly_and_not_kept(self):
        self.ask.side_effect = TimeoutError("timed out")
        out = ytsearch.search("fox")
        self.assertFalse(out["ok"])
        self.assertEqual(out["error"], "YouTube did not answer in time.")
        self.ask.side_effect = lambda q, background=False: ANSWER
        self.assertTrue(ytsearch.search("fox")["ok"])

    def test_warm_fetches_suggestions_ahead(self):
        started = ytsearch.warm(["white lotus season 3", "white lotus theme song", "", "x", "y"])
        self.assertEqual(started, ytsearch.WARM_MAX - 1)  # the empty one is skipped
        deadline = time.monotonic() + 5
        while len(self.asked) < 2 and time.monotonic() < deadline:
            time.sleep(0.02)
        time.sleep(0.05)
        self.assertTrue(ytsearch.search("white lotus season 3")["cached"])
        self.assertTrue(ytsearch.search("white lotus theme song")["cached"])

    def test_a_warm_never_takes_the_last_open_connection(self):
        # Chris types a word, the phone asks for three suggestions ahead of
        # it, and those three could leave the search he is waiting for to
        # open a connection of its own, which costs it a round trip or two.
        kept = (time.monotonic(), object())
        ytsearch._idle[:] = [kept]
        self.addCleanup(ytsearch._idle.clear)
        conn, used = ytsearch._take(background=True)
        self.assertFalse(used, "a warm left the one open connection alone")
        self.assertEqual(ytsearch._idle, [kept])
        self.assertEqual(ytsearch._take()[1], True, "the search in front takes it")

    def test_a_warm_says_it_is_one(self):
        ytsearch.warm(["white lotus season 3"])
        deadline = time.monotonic() + 5
        while not self.how and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertEqual(self.how, [True])
        self.assertEqual(ytsearch.search("fox")["cached"], False)
        self.assertEqual(self.how[-1], False, "a search of his own is not a warm")

    def test_warm_skips_what_is_already_here(self):
        ytsearch.search("fox")
        self.assertEqual(ytsearch.warm(["fox"]), 0)


class TheDoor(AtTheDoor):
    def setUp(self):
        super().setUp()
        ytsearch._cache.clear()
        self.addCleanup(ytsearch._cache.clear)
        p = patch.object(ytsearch, "_ask", return_value=ANSWER)
        p.start()
        self.addCleanup(p.stop)

    def test_the_owner_gets_the_list(self):
        code, _, out = ask("/youtube/search?q=crooked+grind", who=CHRIS)
        self.assertEqual(code, 200)
        out = json.loads(out)
        self.assertEqual(out["q"], "crooked grind")
        self.assertEqual(len(out["results"]), 2)

    def test_shorts_on_asks_for_them(self):
        code, _, out = ask("/youtube/search?q=skate&shorts=1", who=CHRIS)
        self.assertEqual(len(json.loads(out)["results"]), 5)

    def test_the_words_never_reach_the_log(self):
        # The phone asks at every few letters, so the log held everything
        # he typed, letter by letter (2026-10-21 audit).
        import io
        h = server.Handler.__new__(server.Handler)
        with patch("sys.stderr", new=io.StringIO()) as err:
            h.log_message('"%s" %s %s', "GET /youtube/search?q=my+private+words&shorts=1 HTTP/1.1", "200", "-")
        line = err.getvalue()
        self.assertIn("/youtube/search", line)
        self.assertIn("shorts=1", line)
        self.assertNotIn("private", line)

    def test_aaron_searches_too(self):
        # A search reads YouTube and touches neither room.
        code, _, out = ask("/youtube/search?q=fox", who=AARON)
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(out)["ok"])

    def test_no_words_is_a_bad_request_and_prime_is_not(self):
        code, _, _ = ask("/youtube/search", who=CHRIS)
        self.assertEqual(code, 400)
        with patch.object(ytsearch, "prime") as prime:
            code, _, out = ask("/youtube/search?prime=1", who=CHRIS)
        self.assertEqual(code, 200)
        prime.assert_called_once()

    def test_a_stranger_gets_nothing(self):
        code, _, _ = ask("/youtube/search?q=fox", who="stranger@example.com")
        self.assertIn(code, (401, 403))


class FakeChannel:
    readyState = "open"

    def __init__(self):
        self.sent = []

    def send(self, text):
        self.sent.append(json.loads(text))


class TheLine(Fresh):
    """A search on the Wi-Fi line answers like the door, and is no press."""

    def hear(self, message):
        channel = FakeChannel()
        line = rtc._Line(None)
        asyncio.run(rtc._hear(line, channel, json.dumps(message), lambda room, actions: (500, {})))
        return channel.sent, line

    def test_a_search_on_the_line(self):
        sent, line = self.hear({"id": "search-001", "yt": {"q": "white lotus"}})
        self.assertEqual(sent[0], {"id": "search-001", "got": True})
        self.assertEqual(sent[1]["status"], 200)
        self.assertEqual([v["id"] for v in sent[1]["out"]["results"]], ["aaaaaaaaaaa", "ccccccccccc"])
        self.assertEqual(line.presses, 0)

    def test_shorts_ride_the_line_too(self):
        sent, _ = self.hear({"id": "search-002", "yt": {"q": "white lotus", "shorts": True}})
        self.assertEqual(len(sent[1]["out"]["results"]), 5)

    def test_no_words_opens_the_connection_and_runs_nothing(self):
        with patch.object(ytsearch, "prime") as prime:
            sent, _ = self.hear({"id": "search-003", "yt": {}})
        prime.assert_called_once()
        self.assertEqual(sent[1]["out"], {"ok": True})
        self.assertEqual(self.asked, [])

    def test_a_search_is_not_claimed_like_a_press(self):
        # The same id twice is two searches, not a press sent again.
        self.hear({"id": "search-004", "yt": {"q": "fox"}})
        sent, _ = self.hear({"id": "search-004", "yt": {"q": "fox"}})
        self.assertNotIn("again", sent[1]["out"])

    def test_a_long_answer_fits_one_message(self):
        many = answer(*[video(f"v{n:010d}", "A rather long title for a video " * 3) for n in range(40)])
        self.ask.side_effect = lambda q, background=False: many
        sent, _ = self.hear({"id": "search-005", "yt": {"q": "long"}})
        self.assertLess(len(json.dumps(sent[1])), rtc.MAX_REPLY)
        self.assertEqual(len(sent[1]["out"]["results"]), 40)


class ThePage(unittest.TestCase):
    def setUp(self):
        self.js = (ROOT / "web" / "remote.js").read_text()

    def test_the_page_asks_the_paths_the_mini_answers(self):
        self.assertIn("call('/youtube/search?'", self.js)
        self.assertIn("/youtube/search", server.REMOTE_PATHS)
        self.assertIn("dc.send(JSON.stringify({id, yt: ask}))", self.js)

    def test_the_chips_are_fetched_ahead_on_the_mini_not_on_the_phone(self):
        # The phone used to ask the Mini for all three lists at every pause
        # in his typing, three round trips sharing the line with the search
        # he is actually waiting for (2026-11-13). The Mini fetches all
        # three now, in one ask, and the phone downloads only the first,
        # which is the chip he taps most.
        body = self.js[self.js.index("function ytSugg("):self.js.index("function ytPaint(")]
        self.assertIn("ytWarm(words.slice(0, 3));", body)
        self.assertIn("if (words[0]) ytFetch(words[0])", body)
        self.assertNotIn("for (const s of words.slice(0, 3)) ytFetch", body)
        self.assertIn("p.set('warm', ask.warm.join('|'))", self.js)
        self.assertIn("warm", server.ROUTES["GET"]["/youtube/search"].__doc__ or
                      inspect.getsource(server._youtube_search))

    def test_a_tap_opens_the_video_by_its_link(self):
        self.assertIn("send({type: 'open', url})", self.js)
        self.assertRegex(self.js, r"'https://www\.youtube\.com/' \+ \(v\.short \? 'shorts/' \+ encodeURIComponent\(v\.id\)")
        # A mix or a playlist from the TV's own list plays as that list.
        self.assertIn("(v.list ? '&list=' + encodeURIComponent(v.list) : '')", self.js)

    def test_no_name_is_declared_twice(self):
        # remote.js is one scope: a second declaration of a name breaks the page.
        names = re.findall(r"^\s*(?:const|let|function)\s+([A-Za-z_$][\w$]*)", self.js, re.M)
        tops = [n for n in names if n.startswith("yt")]
        self.assertEqual(len(tops), len(set(tops)), sorted(n for n in tops if tops.count(n) > 1))


if __name__ == "__main__":
    unittest.main()
