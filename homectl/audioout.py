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
    ok, out = _sound_pane("pick")
    landed = ""
    for _ in range(16):              # the HomePod takes a moment to reconnect
        time.sleep(0.5)
        landed = current()
        if SPEAKER_OUT.strip().lower() in landed.strip().lower():
            return {"ok": True, "output": landed, "via": "the Sound pane"}
    return {"ok": False, "output": landed or current(), "via": "the Sound pane",
            "error": out or "the Sound pane did not take"}


# --- the trip home ---------------------------------------------------------
# System Settings' Sound pane can list AirPlay speakers that CoreAudio has
# already dropped, so clicking the row is the way back. Two hard-won details:
#
# 1. The pane's content is NOT in the accessibility tree until its sidebar row
#    is selected. `reveal anchor` alone leaves the right-hand side empty, which
#    reads exactly like "the speaker is not listed" (2026-08-27).
# 2. A row is selected by setting `selected`, not by clicking its static text.
#    The text has no actions and clicking it does nothing.
#
# JXA rather than AppleScript because this needs recursion: System Settings is
# SwiftUI and `entire contents` returns an empty list on its windows.

_PICK_JS = r"""
const se = Application('System Events')
const proc = se.processes['System Settings']
if (proc.windows.length === 0) { throw new Error('System Settings has no window') }
const win = proc.windows[0]

// The right-hand pane is not in the tree until Sound is the selected row.
try {
  const side = win.groups[0].splitterGroups[0].groups[0].scrollAreas[0].outlines[0]
  for (const r of side.rows()) {
    let v = ''
    try { v = String(r.uiElements[0].staticTexts[0].value()) } catch (e) {}
    if (v === 'Sound') { r.selected = true; break }
  }
} catch (e) {}
delay(2.5)

const want = %WANT%
const mode = %MODE%
let target = null
const seen = []
function label(row) {
  let found = ''
  const dig = (el, d) => {
    if (d > 3 || found) return
    let kids = []
    try { kids = el.uiElements() } catch (e) { return }
    for (const k of kids) {
      let v = ''
      try { v = String(k.value() || '') } catch (e) {}
      if (v.trim() && !found) { found = v.trim(); return }
      dig(k, d + 1)
    }
  }
  dig(row, 0)
  return found
}
function walk(el, depth) {
  if (target || depth > 14) return
  let kids = []
  try { kids = el.uiElements() } catch (e) { return }
  for (const k of kids) {
    let cls = ''
    try { cls = k.class() } catch (e) {}
    if (cls === 'row') {
      const l = label(k)
      if (l) seen.push(l)
      if (l === want) { target = k; return }
    }
    walk(k, depth + 1)
  }
}
walk(win, 0)
if (!target) { 'MISSING|' + seen.join(',') }
else if (mode === 'check') { 'PRESENT' }
else { target.selected = true; 'SELECTED' }
"""


# Whether the trip home works, proved once per process.
_RETURN: dict = {"checked": False, "ok": False, "error": ""}


def _osascript(script: str, lang: str = "AppleScript") -> tuple[bool, str]:
    p = subprocess.run(["osascript", "-l", lang, "-e", script],
                       capture_output=True, text=True, timeout=90)
    return p.returncode == 0, ((p.stdout or "") + (p.stderr or "")).strip()


def _sound_pane(mode: str) -> tuple[bool, str]:
    """mode "check" asks whether the speaker's row exists; "pick" selects it."""
    import json
    script = (_PICK_JS
              .replace("%WANT%", json.dumps(SPEAKER_UI))
              .replace("%MODE%", json.dumps(mode)))
    ok, out = _osascript(script, lang="JavaScript")
    return ok, out


def accessible() -> bool:
    """Whether this process may script the UI at all. It must be this probe:
    `get name of every process` succeeds WITHOUT Accessibility and reported a
    false pass on the first try (2026-08-27), which would have let to_tv()
    strand the HomePod on the very thing the guard exists to prevent."""
    ok, out = _osascript(
        'tell application "System Events" to return UI elements enabled')
    return ok and out.strip().lower() == "true"


def can_return() -> dict:
    """Prove the trip home works before any trip out.

    Permission alone is NOT proof, which was the first version's mistake. The
    Sound pane only lists an AirPlay speaker while macOS is discovering it, and
    the HomePod has been observed present one minute and gone the next while
    still answering pings. So this checks the row is actually there, and
    to_tv() refuses when it is not. Cached per process; call recheck() after
    granting a permission or waking the speaker.
    """
    if devmode.faking("audio"):
        return {"ok": True, "via": "dev"}
    if _RETURN.get("checked"):
        return dict(_RETURN)
    if not accessible():
        _RETURN.update({"checked": True, "ok": False,
                        "error": "Accessibility is not granted for this "
                                 "process, so the Sound pane cannot be used"})
        return dict(_RETURN)
    ok, out = _sound_pane("check")
    present = ok and out.startswith("PRESENT")
    _RETURN.update({
        "checked": True, "ok": present,
        "error": "" if present else
        f"the Sound pane does not list {SPEAKER_UI!r}, so sound could not be "
        f"handed back: {out}"})
    return dict(_RETURN)


def recheck() -> dict:
    """Forget the cached proof, for after a permission or a woken speaker."""
    _RETURN.update({"checked": False, "ok": False, "error": ""})
    return can_return()
