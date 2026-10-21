"""Chris, 2026-09-02: "music should come out the homepod."

The HomePod is not a Spotify Connect speaker, so nothing in the Spotify API
can send music there. The room runs its own player instead (librespot),
appears in Spotify as an ordinary device, and streams its samples to the
HomePod over AirPlay. These tests hold the three things that were actually
wrong or surprising, rather than the plumbing in between.
"""
from __future__ import annotations

import asyncio
import unittest
from unittest import mock

from homectl import airmusic, spotify


class _Enough(Exception):
    """Stops an endless pump once a test has seen what it came for."""


class Sink:
    """Stands in for ffmpeg's stdin, and records how it was written to."""

    def __init__(self, stop_after: int | None, bridge) -> None:
        self.writes: list[bytes] = []
        self.drains = 0
        self.bridge = bridge
        self._stop_after = stop_after

    def write(self, data: bytes) -> None:
        self.writes.append(data)

    async def drain(self) -> None:
        self.drains += 1
        if self._stop_after is not None and len(self.writes) >= self._stop_after:
            raise _Enough


class TheStreamHasNoLengthTests(unittest.TestCase):
    """The reason the container is FLAC and not WAV.

    A WAV header must state a length. ffmpeg writes none down a pipe and
    miniaudio then refuses to start (`DecodeError -17`); writing the header
    here works, but the biggest promise a 32-bit size field can make is 3.4
    hours of samples, and Chris plays music for longer than that. This test is
    the arithmetic that ruled WAV out, so nobody reaches for it again.
    """

    def test_a_wav_header_could_not_have_lasted_the_evening(self) -> None:
        biggest = 0xFFFFFFFF / (44100 * 4) / 3600
        self.assertLess(biggest, 7, "even the absolute maximum is one evening")

    def test_the_encoder_is_asked_for_flac(self) -> None:
        argv = airmusic.Bridge()._ffmpeg_argv()
        self.assertIn("flac", argv)
        self.assertNotIn("wav", argv)

    def test_it_reads_exactly_what_librespot_writes(self) -> None:
        argv = airmusic.Bridge()._ffmpeg_argv()
        joined = " ".join(argv)
        self.assertIn("-f s16le", joined)
        self.assertIn("-ar 44100", joined)
        self.assertIn("-ac 2", joined)

    def test_librespot_is_told_to_emit_that(self) -> None:
        argv = airmusic.Bridge()._librespot_argv()
        joined = " ".join(argv)
        self.assertIn("--backend pipe", joined)
        self.assertIn("--format S16", joined)

    def test_compression_costs_nothing_on_a_link_this_short(self) -> None:
        argv = airmusic.Bridge()._ffmpeg_argv()
        self.assertEqual(argv[argv.index("-compression_level") + 1], "0")


class SilenceHoldsTheLinkOpenTests(unittest.TestCase):
    """librespot stops writing when nothing plays, and a starved AirPlay
    stream drops. The first song after a pause used to arrive on a dead
    link."""

    def _run(self, feed, stop_after: int | None = None) -> Sink:
        """Pump one source into a recording sink, on a real event loop."""
        bridge = airmusic.Bridge()
        sink = Sink(stop_after, bridge)

        async def go():
            src = asyncio.StreamReader()
            feed(src)
            with mock.patch.object(airmusic, "STARVE_S", 0.01):
                try:
                    await asyncio.wait_for(bridge.pump(src, sink), 5)
                except asyncio.TimeoutError:
                    pass
                except _Enough:
                    pass

        asyncio.run(go())
        sink.bridge = bridge
        return sink

    def test_a_pause_reads_as_silence_not_as_the_end(self) -> None:
        # Fed nothing and never closed: librespot is idle, not gone.
        sink = self._run(lambda src: None, stop_after=3)
        self.assertEqual(len(sink.writes), 3)
        for quiet in sink.writes:
            self.assertTrue(quiet, "a pause must not end the stream")
            self.assertEqual(set(quiet), {0}, "a pause is silence")

    def test_silence_is_a_whole_number_of_frames(self) -> None:
        # A stereo 16-bit frame is 4 bytes. Half a frame shifts every sample
        # after it and turns the music into noise.
        sink = self._run(lambda src: None, stop_after=2)
        for quiet in sink.writes:
            self.assertEqual(len(quiet) % 4, 0)

    def test_librespot_going_away_does_end_the_pump(self) -> None:
        # The one case that must NOT be papered over with silence: the player
        # itself is gone, and the run loop has to rebuild both halves.
        def gone(src):
            src.feed_eof()

        sink = self._run(gone)
        self.assertEqual(sink.writes, [], "nothing to send, and it returned")

    def test_the_samples_pass_through_untouched(self) -> None:
        song = b"\xde\xad\xbe\xef" * 16

        def playing(src):
            src.feed_data(song)
            src.feed_eof()

        sink = self._run(playing)
        self.assertEqual(b"".join(sink.writes), song)

    def test_it_counts_music_and_silence_apart(self) -> None:
        # "Why is the HomePod quiet" needs the difference read back, not
        # guessed: a link carrying only silence is a player nobody is using.
        song = b"\x01\x02\x03\x04" * (airmusic.RATE // 2)   # 0.5 s

        def playing(src):
            src.feed_data(song)
            src.feed_eof()

        sink = self._run(playing)
        self.assertAlmostEqual(sink.bridge.audio_s, 0.5, places=2)
        self.assertEqual(sink.bridge.silence_s, 0.0)

    def test_every_write_waits_for_the_encoder(self) -> None:
        # The pacing. Without a drain after each write, a long pause queues
        # silence at disk speed and the next song plays minutes late.
        sink = self._run(lambda src: None, stop_after=3)
        self.assertEqual(sink.drains, len(sink.writes))


class AMissingSpeakerLeavesNothingRunningTests(unittest.TestCase):
    """2026-10-21 audit: _serve started librespot and ffmpeg, then looked
    for the HomePod outside its finally. Each NoSpeaker retry left both
    running, two more processes every 13 s while the speaker was away."""

    def test_no_homepod_means_no_player_left_behind(self) -> None:
        class Proc:
            def __init__(self) -> None:
                self.returncode, self.killed = None, False
                self.stdout = self.stdin = None

            def kill(self) -> None:
                self.killed, self.returncode = True, -9

        made: list = []

        async def spawn(argv, stdin=None):
            p = Proc()
            made.append(p)
            music._procs.append(p)
            return p

        async def pump(src, dst):
            await asyncio.sleep(3600)

        async def nobody(name):
            raise airmusic.airplay.NoSpeaker(f"No speaker named {name!r}")

        music = airmusic.Bridge()
        with mock.patch.object(music, "_spawn", side_effect=spawn), \
                mock.patch.object(music, "pump", side_effect=pump), \
                mock.patch.object(airmusic.airplay, "_pyatv", return_value=mock.Mock()), \
                mock.patch.object(airmusic.airplay, "find", side_effect=nobody), \
                mock.patch.object(airmusic, "CACHE", mock.Mock()):
            with self.assertRaises(airmusic.airplay.NoSpeaker):
                asyncio.run(music._serve())
        self.assertEqual(len(made), 2)
        self.assertTrue(all(p.killed for p in made), "librespot and ffmpeg outlived the try")
        self.assertEqual(music._procs, [])


class ItNeverRefusesToPlayTests(unittest.TestCase):
    """The bridge can be missing: not signed in, not running, HomePod off the
    network. Falling back to the old speaker is better than silence, because
    music out of the television is still music."""

    def _devices(self, *names):
        return [{"name": n, "id": n, "active": False,
                 "type": "Computer", "volume": 50} for n in names]

    def test_the_homepod_bridge_wins_when_spotify_can_see_it(self) -> None:
        with (mock.patch.object(spotify, "devices",
                                return_value=self._devices("Bedroom", "the mini")),
              mock.patch.dict(spotify.config.ENV, {"SPOTIFY_DEVICE": "the mini"})):
            self.assertEqual(spotify.music_device(), "Bedroom")

    def test_it_falls_back_when_the_bridge_is_not_there(self) -> None:
        with (mock.patch.object(spotify, "devices",
                                return_value=self._devices("the mini")),
              mock.patch.dict(spotify.config.ENV, {"SPOTIFY_DEVICE": "the mini"})):
            self.assertEqual(spotify.music_device(), "the mini")

    def test_spotify_being_unreachable_is_not_a_refusal(self) -> None:
        with (mock.patch.object(spotify, "devices",
                                side_effect=RuntimeError("offline")),
              mock.patch.dict(spotify.config.ENV, {"SPOTIFY_DEVICE": "the mini"})):
            self.assertEqual(spotify.music_device(), "the mini")

    def test_with_nothing_configured_it_asks_for_no_device(self) -> None:
        # "" already means "whatever is active" to spotify.play.
        env = dict(spotify.config.ENV)
        env.pop("SPOTIFY_DEVICE", None)
        with (mock.patch.object(spotify, "devices", return_value=[]),
              mock.patch.object(spotify.config, "ENV", env)):
            self.assertEqual(spotify.music_device(), "")


class ItStaysOffWhereItDoesNotBelongTests(unittest.TestCase):
    """A laptop run must not put a second speaker called "Bedroom" on Chris's
    Spotify account. The bridge needs librespot installed AND signed in."""

    def test_it_will_not_start_without_librespot(self) -> None:
        with mock.patch.object(airmusic, "available", return_value=False):
            with self.assertRaises(RuntimeError) as caught:
                airmusic.Bridge().start()
        self.assertIn("librespot", str(caught.exception))

    def test_the_status_says_which_half_is_missing(self) -> None:
        st = airmusic.Bridge().status()
        for key in ("up", "installed", "signed_in", "speaker", "name"):
            self.assertIn(key, st)
        self.assertFalse(st["up"])

    def test_the_sign_in_is_a_command_chris_can_run(self) -> None:
        cmd = airmusic.oauth_cmd()
        self.assertIn("--enable-oauth", cmd)
        self.assertIn(airmusic.DEVICE_NAME, cmd)


class OneNameForTheSpeakerTests(unittest.TestCase):
    """The player advertises a name and the chooser looks for a name. Two
    copies of that string would drift, and the failure is silent: music goes
    to the TV and nothing says why."""

    def test_the_chooser_reads_the_bridges_own_name(self) -> None:
        import inspect
        body = inspect.getsource(spotify.music_device)
        self.assertIn("from .airmusic import DEVICE_NAME", body)
        self.assertNotIn("AIRMUSIC_NAME", body)


class EverySurfacePicksTheSameSpeakerTests(unittest.TestCase):
    """Four places used to read SPOTIFY_DEVICE out of the env by hand. Any one
    of them left behind would keep sending music to the television."""

    def test_no_caller_reads_the_env_var_directly(self) -> None:
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent
        for name in ("server.py", "ears.py", "homectl/live.py"):
            src = (root / name).read_text()
            self.assertNotIn('ENV.get("SPOTIFY_DEVICE"', src,
                             f"{name} picks its own speaker")


if __name__ == "__main__":
    unittest.main()
