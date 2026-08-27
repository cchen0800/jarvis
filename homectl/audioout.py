"""The Mini's system output, so sound comes from wherever the picture is.

Chris's rule: Spotify and podcasts play on the HomePod, and anything with a
picture on the TV plays out of the TV. The kiosk browser is the reason this
module exists. That Chrome runs on the Mini and is only *displayed* over
HDMI 2, so a YouTube video's audio follows the Mini's system output, which is
the HomePod. The video was on the TV and the sound was across the room.

Chrome cannot route one tab, so the system output is the only lever. Two
owners move it and nobody else: `sites.py` claims the TV when the kiosk starts
a video and hands it back when the stage returns, and `spotify.py` claims the
speaker before it plays. Both go through `claim()`, which is a no-op when the
output is already right, so a paused-then-resumed video does not click the
output back and forth.

Jarvis's own voice is unaffected: `speech.py` plays it on the TV device
directly with `_play_on_device`, without touching the system output.

THE ONE-WAY DOOR, learned the expensive way 2026-08-27. macOS drops the
AirPlay device out of CoreAudio the moment it stops being the active output:
`SwitchAudioSource -a -t output` lists it while it is selected and not one
second later, so the tool that moves the output to the TV cannot move it back,
and the HomePod is stranded until someone clicks it in System Settings. The
HomePod is also absent from Spotify Connect (only the Mini, the Fire TV and
two laptops), so the system output is the *only* way music reaches it. Losing
it is not cosmetic.

The way back is therefore GUI scripting of the Sound pane, which needs
Accessibility permission for whatever process runs it (JarvisAgent.app for the
daemons). Because that permission can be revoked, and because a stranded
HomePod is worse than video audio in the wrong room, `to_tv()` REFUSES to move
anything until `can_return()` has proved the trip home works. No one-way
doors: the fallback is the old annoyance, never a broken speaker.
"""
from __future__ import annotations

import subprocess
import time

from . import config, devmode

# Homebrew's PATH is missing from a non-interactive shell, which is the same
# gotcha as adb. Absolute path, always.
SWITCH = "/opt/homebrew/bin/SwitchAudioSource"

# The TV as CoreAudio names it. Same value SPEECH_DEVICE already uses, and it
# is a substring match, so "INSIGNIA-TV" and "INSIGNIA" both work.
TV_OUT = config.ENV.get("AUDIO_TV_OUT", config.ENV.get(
    "SPEECH_DEVICE", "INSIGNIA-TV")).strip().strip('"')
# Where sound lives the rest of the time: the HomePod, over AirPlay. This is
# what CoreAudio calls it while it is selected.
SPEAKER_OUT = config.ENV.get("AUDIO_SPEAKER_OUT", "AirPlay").strip().strip('"')
# What the Sound pane calls the same speaker, which is its AirPlay name rather
# than the generic "AirPlay". Only used by the GUI trip home.
SPEAKER_UI = config.ENV.get("AUDIO_SPEAKER_UI", "Main Bedroom").strip().strip('"')


def _run(*args: str) -> str:
    p = subprocess.run([SWITCH, *args], capture_output=True, text=True,
                       timeout=15)
    return ((p.stdout or "") + (p.stderr or "")).strip()


def outputs() -> list[str]:
    if devmode.faking("audio"):
        return [TV_OUT, SPEAKER_OUT]
    try:
        return [l.strip() for l in _run("-a", "-t", "output").splitlines()
                if l.strip()]
    except Exception:
        return []


def current() -> str:
    """The system output right now, or "" when it cannot be read."""
    if devmode.faking("audio"):
        return devmode.audio_out()
    try:
        return _run("-c")
    except Exception:
        return ""


def _resolve(want: str) -> str | None:
    """Match a wanted name against the real device list, case-insensitively
    and by substring, because CoreAudio names drift with firmware."""
    want = want.strip().lower()
    if not want:
        return None
    names = outputs()
    for name in names:
        if name.strip().lower() == want:
            return name
    for name in names:
        if want in name.strip().lower():
            return name
    return None


def claim(where: str) -> dict:
    """Point the system output at "tv" or "speaker". Idempotent: already
    being there is a success that costs nothing, which is what makes it safe
    to call on every play."""
    want = TV_OUT if where == "tv" else SPEAKER_OUT
    if devmode.faking("audio"):
        devmode.audio_claim(where, want)
        return {"ok": True, "output": want, "via": "dev"}
    have = current()
    if have and want.strip().lower() in have.strip().lower():
        return {"ok": True, "output": have, "via": "already there"}
    name = _resolve(want)
    if name is None:
        return {"ok": False, "error": f"no output matching {want!r}",
                "outputs": outputs()}
    try:
        _run("-t", "output", "-s", name)
    except Exception as e:
        return {"ok": False, "error": str(e)}
    landed = current()
    return {"ok": name.strip().lower() in landed.strip().lower(),
            "output": landed or name, "was": have}


def to_tv() -> dict:
    """Claim the TV speakers, but only when the trip home is proven. See the
    one-way-door note at the top: stranding the HomePod is worse than video
    audio coming out of the wrong room."""
    back = can_return()
    if not back.get("ok"):
        return {"ok": False, "skipped": "the way back is not proven",
                "error": back.get("error", ""), "output": current()}
    return claim("tv")


def to_speaker() -> dict:
    """Hand sound back to the HomePod. CoreAudio cannot do this once AirPlay
    has dropped off the device list, so the GUI pane is the real path and
    SwitchAudioSource is only the fast case."""
    if devmode.faking("audio"):
        return claim("speaker")
    have = current()
    if have and SPEAKER_OUT.strip().lower() in have.strip().lower():
        return {"ok": True, "output": have, "via": "already there"}
    fast = claim("speaker")          # works only while AirPlay is still listed
    if fast.get("ok"):
        return fast
    ok, out = _pick_speaker_in_gui()
    landed = ""
    for _ in range(16):              # the HomePod takes a moment to reconnect
        time.sleep(0.5)
        landed = current()
        if SPEAKER_OUT.strip().lower() in landed.strip().lower():
            return {"ok": True, "output": landed, "via": "the Sound pane"}
    return {"ok": False, "output": landed or current(), "via": "the Sound pane",
            "error": out or "the Sound pane did not take"}


# --- the trip home ---------------------------------------------------------
# System Settings' Sound pane lists AirPlay speakers whether or not they are
# connected, which is exactly what CoreAudio will not do. Clicking the row
# reconnects the HomePod and it reappears as an output device.

_PICK = r"""
tell application "System Settings"
  activate
  reveal anchor "output" of pane id "com.apple.Sound-Settings.extension"
end tell
delay 1.2
tell application "System Events" to tell process "System Settings"
  set deadline to 0
  repeat until (exists window 1) or deadline > 40
    delay 0.25
    set deadline to deadline + 1
  end repeat
  set hits to (every static text of window 1 whose value is "%NAME%")
  if hits is {} then error "no row named %NAME% in the Sound pane"
  click item 1 of hits
  delay 0.6
end tell
"""


# Whether the trip home works, proved once per process.
_RETURN: dict = {"checked": False, "ok": False, "error": ""}


def _osascript(script: str) -> tuple[bool, str]:
    p = subprocess.run(["osascript", "-e", script],
                       capture_output=True, text=True, timeout=60)
    return p.returncode == 0, ((p.stdout or "") + (p.stderr or "")).strip()


def _pick_speaker_in_gui() -> tuple[bool, str]:
    return _osascript(_PICK.replace("%NAME%", SPEAKER_UI))


def can_return() -> dict:
    """Prove the trip home works before any trip out. Cached for the process:
    Accessibility is granted once and does not flap, and the check costs a
    window open."""
    if devmode.faking("audio"):
        return {"ok": True, "via": "dev"}
    if _RETURN.get("checked"):
        return dict(_RETURN)
    have = current()
    on_speaker = bool(have) and SPEAKER_OUT.strip().lower() in have.strip().lower()
    if not on_speaker:
        # Already off the speaker, so the only useful proof is doing it.
        ok, out = _pick_speaker_in_gui()
        landed = ""
        for _ in range(16):
            time.sleep(0.5)
            landed = current()
            if SPEAKER_OUT.strip().lower() in landed.strip().lower():
                break
        ok = SPEAKER_OUT.strip().lower() in (landed or "").strip().lower()
        _RETURN.update({"checked": True, "ok": ok,
                        "error": "" if ok else out or "the Sound pane did not take"})
        return dict(_RETURN)
    # On the speaker now, so nothing needs moving. Prove the permission
    # instead. It must be THIS probe: `get name of every process` succeeds
    # without Accessibility and reported a false pass on the first try
    # (2026-08-27), which would have let to_tv() strand the HomePod anyway.
    ok, out = _osascript(
        'tell application "System Events" to return UI elements enabled')
    ok = ok and out.strip().lower() == "true"
    _RETURN.update({"checked": True, "ok": ok,
                    "error": "" if ok else
                    "Accessibility is not granted for this process, so the "
                    "HomePod could not be selected again: " + out})
    return dict(_RETURN)



def recheck() -> dict:
    """Forget the cached proof, for after Accessibility is granted."""
    _RETURN.update({"checked": False, "ok": False, "error": ""})
    return can_return()
