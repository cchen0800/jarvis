"""Jarvis answers the person who called him, and nobody else.

The complaint these cover, in Chris's words: "we're having conversations in
the room and Jarvis just keeps butting in". Three separate things had to be
true for that, and each one gets its own contract here.

  1. The switch. Off has to mean off, everywhere, at once.
  2. The gate. Inside an open conversation the room's audio only reaches the
     model while Jarvis is being addressed. Not "he is asked to stay quiet":
     the audio is not sent, so there is nothing for him to answer.
  3. The door. "Exit" ends it, and nothing generous lets him back in.
"""
from __future__ import annotations

import time
import unittest
import unittest.mock

import numpy as np

from tests import support  # dev profile before any actuator import  # noqa: F401
from homectl import ambient, live, settings, standby, stage, voices


class _Files:
    """Point a module's on-disk state at a scratch file for one test."""

    def __init__(self, module, name: str) -> None:
        self.module, self.real = module, module.FILE
        self.scratch = module.FILE.with_name(name)

    def __enter__(self):
        self.scratch.unlink(missing_ok=True)
        self.module.FILE = self.scratch
        self.module._mtime = -1.0
        self.module._cache = None
        return self.module

    def __exit__(self, *exc):
        self.scratch.unlink(missing_ok=True)
        self.module.FILE = self.real
        self.module._mtime = -1.0
        self.module._cache = None


def power(name="power.test.json"):
    return _Files(standby, name)


def voicebook(name="voices.test.json"):
    return _Files(voices, name)


# --------------------------------------------------------------- the switch

class PowerSwitchTests(unittest.TestCase):
    def test_it_defaults_to_on_with_no_file_at_all(self) -> None:
        with power():
            self.assertTrue(standby.is_on())

    def test_a_corrupt_file_reads_as_on_not_as_off(self) -> None:
        """A truncated write must never leave the room deaf with no way to
        say so out loud. On is the only safe way to fail."""
        with power() as sw:
            sw.FILE.write_text("{not json")
            self.assertTrue(standby.is_on())

    def test_off_then_on_round_trips(self) -> None:
        with power():
            self.assertFalse(standby.set_power(False, by="test")["on"])
            self.assertTrue(standby.is_off())
            self.assertTrue(standby.toggle(by="test")["on"])
            self.assertTrue(standby.is_on())

    def test_off_silences_an_announcement_and_holds_nothing_for_morning(self) -> None:
        with power():
            standby.set_power(False, by="test")
            out = ambient.announce("Your sister called.", signal="call")
            self.assertFalse(out["spoken"])
            self.assertEqual(out["reason"], "Jarvis is off")
            self.assertNotIn("held", out)

    def test_off_stops_the_ambient_clock_entirely(self) -> None:
        """No mood repaint, no alarm, no morning brief while he is off."""
        with power():
            standby.set_power(False, by="test")
            ambient._LAST_TICK = 0.0
            self.assertEqual(ambient.tick(force=True), {"off": True})

    def test_the_tv_learns_about_it_on_the_fast_poll(self) -> None:
        """power_on rides /tv/state beside speaking and listening, because a
        version-gated long poll would show a live screen for 25 more seconds."""
        with power():
            standby.set_power(False, by="test")
            self.assertFalse(stage.state()["power_on"])
            standby.set_power(True, by="test")
            self.assertTrue(stage.state()["power_on"])


class AnnounceToggleTests(unittest.TestCase):
    """The phone panel's "Spoken announcements" switch used to write a setting
    nothing read: ambient held the value in a module constant off .env. Chris
    could turn announcements off, watch the panel agree, and be talked at."""

    def setUp(self) -> None:
        self.before = settings.get("announce")

    def tearDown(self) -> None:
        settings.update({"announce": self.before})

    def test_turning_announcements_off_actually_stops_one(self) -> None:
        with power():
            settings.update({"announce": False})
            self.assertFalse(ambient.announce_enabled())
            out = ambient.announce("A text landed.", signal="message")
            self.assertFalse(out["spoken"])
            self.assertEqual(out["reason"], "announcements are off")

    def test_an_urgent_line_still_gets_through(self) -> None:
        with power():
            settings.update({"announce": False})
            self.assertTrue(ambient.announce_enabled() is False)
            # urgent is the morning brief and anything Chris asked for.
            out = ambient.announce("", signal="alert", urgent=True)
            self.assertTrue(out["ok"])


class QuietPulseTests(unittest.TestCase):
    """A muted room must not flash either.

    One day's watcher log held 76 events. Every one was suppressed as words,
    and every one still turned all three bedroom lights on, pulsed them cyan
    and turned them off: spam at 22:52, Dad at 02:26. From across the room
    that is "the lights randomly turn on", and it is worse than the
    announcement it stood in for, because nothing explains it.
    """

    def setUp(self) -> None:
        self.before = settings.get("announce")
        self.pulses = []
        self.real = ambient.express.signal
        ambient.express.signal = lambda kind, *a, **k: (
            self.pulses.append(kind) or {"ok": True, "signal": kind})

    def tearDown(self) -> None:
        ambient.express.signal = self.real
        settings.update({"announce": self.before})

    def test_announcements_off_does_not_flash_the_room(self) -> None:
        with power():
            settings.update({"announce": False})
            ambient.announce("Megan texted you.", signal="message")
            self.assertEqual(self.pulses, [])

    def test_quiet_hours_holds_the_words_and_stays_dark(self) -> None:
        night = time.mktime(time.strptime("2026-08-28 02:26", "%Y-%m-%d %H:%M"))
        with power():
            settings.update({"announce": True})
            with unittest.mock.patch.object(ambient, "is_quiet",
                                            lambda now=None: True):
                out = ambient.announce("Dad texted you.", signal="message")
            self.assertEqual(self.pulses, [])
            self.assertEqual(out["reason"], "quiet hours")
            self.assertTrue(out["held"], "the words must still wait for morning")
        # And 02:26 really is inside the window, not just the patch saying so.
        self.assertTrue(ambient.is_quiet(night))

    def test_the_switch_being_off_stays_dark(self) -> None:
        with power():
            standby.set_power(False, by="test")
            ambient.announce("A text landed.", signal="message")
            self.assertEqual(self.pulses, [])

    def test_a_timer_still_flashes_at_three_in_the_morning(self) -> None:
        """Urgent is what Chris asked for himself. It speaks and it pulses."""
        with power():
            settings.update({"announce": False})
            with unittest.mock.patch.object(ambient, "is_quiet",
                                            lambda now=None: True):
                with unittest.mock.patch.object(ambient.speech, "say",
                                                lambda *a, **k: {"ok": True}):
                    out = ambient.announce("Your timer is up.", signal="alert",
                                           urgent=True)
            self.assertEqual(self.pulses, ["alert"])
            self.assertTrue(out["spoken"])

    def test_a_spoken_announcement_still_flashes(self) -> None:
        with power():
            settings.update({"announce": True})
            with unittest.mock.patch.object(ambient, "is_quiet",
                                            lambda now=None: False):
                with unittest.mock.patch.object(ambient.speech, "say",
                                                lambda *a, **k: {"ok": True}):
                    out = ambient.announce("Megan texted you.", signal="message")
            self.assertEqual(self.pulses, ["message"])
            self.assertTrue(out["spoken"])


class PulseSerialisationTests(unittest.TestCase):
    """Two overlapping pulses is not two flashes, it is a light left on: the
    second snapshots the first one's lit state and faithfully restores it."""

    def test_two_pulses_never_run_at_once(self) -> None:
        import threading
        from homectl import express
        overlap, inside = [], []
        lock = threading.Lock()

        def fake(kind, restore):
            with lock:
                inside.append(kind)
                if len(inside) > 1:
                    overlap.append(kind)
            time.sleep(0.05)
            with lock:
                inside.remove(kind)
            return {"ok": True, "signal": kind}

        real, express._signal = express._signal, fake
        try:
            threads = [threading.Thread(target=express.signal, args=("message",))
                       for _ in range(6)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        finally:
            express._signal = real
        self.assertEqual(overlap, [])


# ----------------------------------------------------------------- the gate

class _Session(live.LiveSession):
    """A LiveSession with no cloud behind it. Only the gate is under test."""

    def __init__(self) -> None:
        object.__setattr__(self, "route", "tv")
        self._engaged_until = 0.0
        self._engaged_tail = 0.0
        self._asked = False
        self.ended_by_phrase = False
        self.on_event = lambda kind, text: None
        self._last_voice = time.time()


class AddressingGateTests(unittest.TestCase):
    def setUp(self) -> None:
        live._SPEAK_CACHE[:] = [0.0, time.time()]      # nothing is playing
        self.before = {"address_mode": settings.get("address_mode"),
                       "engage_s": settings.get("engage_s")}
        self.sess = _Session()

    def tearDown(self) -> None:
        settings.update(self.before)

    def test_a_fresh_session_is_engaged_because_the_wake_word_just_fired(self) -> None:
        settings.update({"address_mode": "smart"})
        sess = _Session()
        sess._engaged_until = time.time() + live.ENGAGE_ON_WAKE_S
        self.assertTrue(sess.engaged())

    def test_smart_hands_the_floor_back_for_the_reply_window(self) -> None:
        settings.update({"address_mode": "smart", "engage_s": 12})
        with voicebook():
            self.assertAlmostEqual(self.sess.reply_window(), 12.0, places=3)

    def test_strict_shuts_the_gate_the_moment_he_stops_talking(self) -> None:
        settings.update({"address_mode": "strict"})
        with voicebook():
            self.assertEqual(self.sess.reply_window(), live.STRICT_TAIL_S)

    def test_a_question_he_asked_still_earns_an_answer_in_strict(self) -> None:
        """He is allowed to ask "which lamp?" and then hear the answer."""
        settings.update({"address_mode": "strict"})
        self.sess._asked = True
        with voicebook():
            self.assertGreaterEqual(self.sess.reply_window(),
                                    live.QUESTION_GRACE_S)

    def test_a_second_voice_in_the_room_makes_the_name_mandatory(self) -> None:
        """This is the whole complaint. Two people talking is a conversation
        Jarvis is not in, so smart mode collapses to strict on its own."""
        settings.update({"address_mode": "smart", "engage_s": 12})
        with voicebook():
            # Both of them talking, because that is what the rule is about.
            # One stray utterance is a cough or a badly heard shout, and
            # letting that count is how Chris alone read as a crowd.
            for pcm in (_voice(115), _voice(115), _voice(215), _voice(215)):
                voices.observe(pcm)
            self.assertTrue(voices.crowded())
            self.assertEqual(self.sess.reply_window(), live.STRICT_TAIL_S)

    def test_one_stray_voice_does_not_invent_a_roommate(self) -> None:
        """Chris shouting his own name split him into three fingerprints in
        two minutes, and Jarvis then told the only person in the room that he
        was staying out of it."""
        settings.update({"address_mode": "smart", "engage_s": 12})
        with voicebook():
            for pcm in (_voice(115), _voice(115), _voice(115), _voice(215)):
                voices.observe(pcm)
            self.assertFalse(voices.crowded())
            self.assertEqual(self.sess.reply_window(), 12.0)

    def test_always_never_shuts_the_gate(self) -> None:
        settings.update({"address_mode": "always"})
        self.sess._engaged_until = 0.0
        self.assertTrue(self.sess.engaged())

    def test_engage_never_shortens_an_open_window(self) -> None:
        settings.update({"address_mode": "smart"})
        self.sess.engage(30.0, "long")
        far = self.sess._engaged_until
        self.sess.engage(1.0, "short")
        self.assertEqual(self.sess._engaged_until, far)

    def test_the_name_reopens_a_shut_gate(self) -> None:
        settings.update({"address_mode": "strict"})
        self.sess._engaged_until = 0.0
        self.assertFalse(self.sess.engaged())
        self.sess.reopen("his name")
        self.assertTrue(self.sess.engaged())

    def test_the_reply_window_starts_when_his_voice_stops_not_before(self) -> None:
        """turn_complete fires when the MODEL finished generating. On the TV
        route the sentence player has not even started, so a long answer used
        to eat the whole window before Chris had heard the end of it."""
        settings.update({"address_mode": "smart", "engage_s": 12})
        with voicebook():
            self.sess._end_of_turn()
        # He is still talking, and will be for another 30 seconds.
        live._SPEAK_CACHE[:] = [time.time() + 30, time.time()]
        self.sess._engaged_until = 0.0            # the "from now" floor lapsed
        self.assertTrue(self.sess.engaged())


# ----------------------------------------------------------------- the door

class EndPhraseTests(unittest.TestCase):
    def test_exit_ends_the_conversation(self) -> None:
        for phrase in ("exit", "okay exit", "exit jarvis", "that's all",
                       "never mind", "go away", "all good thanks"):
            self.assertTrue(live._is_end_phrase(phrase), phrase)

    def test_a_real_command_that_contains_an_end_word_does_not(self) -> None:
        for phrase in ("stop the music", "are the lights all good",
                       "exit the video and put the clock up",
                       "thanks for that, what's the weather"):
            self.assertFalse(live._is_end_phrase(phrase), phrase)

    def test_the_ears_dismiss_on_the_same_words_without_a_follow_up_window(self) -> None:
        """"Hey Jarvis, exit" has to work, not only "exit" said into an open
        window. The wider END_WORDS set stays follow-up-only, because "stop"
        straight after the wake word means stop the music."""
        import ears
        for word in ("exit", "never mind", "go away", "that's all"):
            self.assertIn(word, ears.DISMISS_WORDS, word)
        self.assertNotIn("stop", ears.DISMISS_WORDS)
        self.assertIn("stop", ears.END_WORDS)


# --------------------------------------------------------------- the voices

def _voice(f0: float, seconds: float = 1.4, seed: int = 0) -> np.ndarray:
    """A crude synthetic larynx: a buzz at f0 shaped by fixed formants.

    Not speech, but it has the one property under test - two different f0 and
    formant sets are two different throats, and the fingerprint has to say so.
    """
    rng = np.random.default_rng(seed)
    formants = {115: [(620, 110), (1180, 170), (2480, 300)],
                215: [(880, 140), (1850, 220), (3050, 320)]}[f0]
    t = np.arange(int(seconds * voices.RATE)) / voices.RATE
    sig = np.zeros_like(t)
    for h in range(1, 45):
        amp = 1.0 / h + sum(2.5 * np.exp(-((h * f0 - fc) / bw) ** 2)
                            for fc, bw in formants)
        sig += amp * np.sin(2 * np.pi * h * f0 * t + rng.random() * 6)
    sig = sig * np.clip(np.sin(2 * np.pi * 3.5 * t) * 3, 0, 1)
    sig += 0.004 * rng.standard_normal(len(t))
    return (sig / np.abs(sig).max() * 9000).astype(np.int16)


class VoiceFingerprintTests(unittest.TestCase):
    def test_one_throat_matches_itself_and_not_another(self) -> None:
        me, me_again, them = (_voice(115, seed=1), _voice(115, seed=2),
                              _voice(215, seed=3))
        mine = voices.embed(me)
        self.assertGreater(voices.similarity(mine, voices.embed(me_again)),
                           voices.MATCH)
        self.assertLess(voices.similarity(mine, voices.embed(them)),
                        voices.MATCH)

    def test_a_frame_of_nothing_makes_no_claim_about_anybody(self) -> None:
        """Silence and a cough must read as "I cannot tell", never as a
        speaker. Guessing here is what would put a phantom person in the room
        and gag Jarvis for no reason."""
        self.assertIsNone(voices.embed(np.zeros(200, dtype=np.int16)))
        self.assertIsNone(voices.embed(np.zeros(16000, dtype=np.int16)))

    def test_a_steadily_voiced_stretch_still_fingerprints(self) -> None:
        """The first voiced-frame rule kept frames above the median energy,
        which threw away every frame of a steady note and returned nothing."""
        t = np.arange(16000) / 16000
        steady = (np.sin(2 * np.pi * 220 * t) * 9000).astype(np.int16)
        self.assertIsNotNone(voices.embed(steady))

    def test_one_person_talking_is_not_a_crowd(self) -> None:
        with voicebook():
            for seed in (1, 2, 3):
                voices.observe(_voice(115, seed=seed), "hey jarvis")
            self.assertFalse(voices.crowded())
            self.assertEqual(len(voices.present()), 1)

    def test_the_busiest_voice_is_presumed_to_be_chris(self) -> None:
        with voicebook():
            for seed in (1, 2, 3):
                voices.observe(_voice(115, seed=seed))
            voices.observe(_voice(215, seed=9))
            self.assertEqual(voices.name_of(voices.primary()), "Chris")

    def test_a_named_voice_keeps_its_name_through_more_turns(self) -> None:
        with voicebook():
            voices.observe(_voice(115, seed=1))
            sid = voices.primary()
            voices.label(sid, "Chris")
            voices.note(sid, "hates preamble")
            voices.observe(_voice(115, seed=2))
            self.assertEqual(voices.profile(sid)["name"], "Chris")
            self.assertIn("hates preamble", voices.context_line())

    def test_a_crowded_room_names_the_conversation_he_is_in(self) -> None:
        """He is only ever handed this line because his name was just said.

        It used to end "say nothing unless someone says your name", which at
        that moment is a contradiction. He resolved it by refusing the person
        who called him: "there are other people in the room, so I'm staying
        out of it." The crowd is a reason to ignore the rest of the room, not
        a reason to ignore Chris.
        """
        with voicebook():
            for seed in (1, 2):
                voices.observe(_voice(115, seed=seed))
            for seed in (3, 4):
                voices.observe(_voice(215, seed=seed))
            line = voices.context_line()
            self.assertIn("more than one person", line)
            self.assertIn("called by name", line)
            self.assertNotIn("Say nothing", line)

    def test_room_audio_never_invents_a_resident(self) -> None:
        """Eleven fragments of Chris shouting became a second person in his
        own bedroom, and the room then read as crowded all evening."""
        with voicebook():
            voices.observe(_voice(115, seed=1), "hey jarvis")
            before = len(voices.roster()["speakers"])
            for seed in (40, 41, 42):
                out = voices.observe(_voice(215, seed=seed), enrol=False)
                self.assertFalse(out["new"])
                self.assertEqual(out["speaker"], "", "counted, but not enrolled")
            self.assertEqual(len(voices.roster()["speakers"]), before)

    def test_but_something_actually_said_still_enrols(self) -> None:
        # The stranger who speaks to him is a person, and gets a place on the
        # roster. Only the room's own noise is refused one.
        with voicebook():
            voices.observe(_voice(115, seed=1), "hey jarvis")
            out = voices.observe(_voice(215, seed=2), "who is that")
            self.assertTrue(out["new"])

    def test_a_voice_heard_once_is_present_but_not_a_talker(self) -> None:
        with voicebook():
            for seed in (1, 2):
                voices.observe(_voice(115, seed=seed))
            voices.observe(_voice(215, seed=3))
            self.assertEqual(len(voices.present()), 2)
            self.assertEqual(len(voices.talkers()), 1)


if __name__ == "__main__":
    unittest.main()
