"""Ambient behaviour: when Jarvis speaks first, and how the room drifts.

Three rules live here.

  Quiet hours  Jarvis never starts audio between 23:00 and 08:00. It pulses
               the lights instead and holds the words until morning.
  announce()   every unprompted message passes through this one gate.
  Mood         the room follows the clock, unless Chris moved it himself.

Nothing here answers a question. A question Chris asks is answered out loud at
any hour. Only speech that Chris did not ask for is gated.
"""
from __future__ import annotations

import json
import random
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

from . import config, express, lights, scenes, settings, speech

HELD_FILE = config.APP_DIR / "var" / "held.jsonl"
SPEAK_FLAG = config.APP_DIR / "var" / "speaking_until"

QUIET_START = int(config.ENV.get("AMBIENT_QUIET_START", "23"))
QUIET_END = int(config.ENV.get("AMBIENT_QUIET_END", "8"))
BRIEF_HOUR = int(config.ENV.get("AMBIENT_BRIEF_HOUR", "8"))
# The alarm: the one moment Jarvis is allowed to end night mode on his own.
# Time, days and on/off live in settings so Chris can change them from the
# phone. Only the scene it wakes into stays a machine fact.
WAKE_SCENE = config.ENV.get("AMBIENT_WAKE_SCENE", "deep_work")
WAKE_WINDOW_S = 2700.0    # a late tick (the Mini was down) must not wake him
ALARM_DAYS = {"weekdays": (0, 1, 2, 3, 4), "weekends": (5, 6),
              "every": (0, 1, 2, 3, 4, 5, 6), "never": ()}
MANUAL_GRACE_S = float(config.ENV.get("AMBIENT_MANUAL_GRACE_S", "7200"))
MOOD_ENABLED = config.ENV.get("AMBIENT_MOOD", "on").lower() != "off"


def announce_enabled() -> bool:
    """Read at the moment of use, never cached.

    This used to be a module constant off .env, so the "Spoken announcements"
    toggle in the phone panel wrote a setting nothing ever read: Chris turned
    Jarvis's announcements off, the panel said off, and he kept talking. The
    setting falls back to AMBIENT_ANNOUNCE when it has never been touched.
    """
    from . import settings, standby
    if standby.is_off():
        return False
    try:
        return bool(settings.get("announce"))
    except Exception:
        return config.ENV.get("AMBIENT_ANNOUNCE", "on").lower() != "off"

MOOD_WINDOW_S = 3600.0    # give up on a mood slot an hour after its boundary
MOOD_EVERY_S = 60.0       # how often the schedule is even considered
BRIEF_SETTLE_S = 6.0      # let the room go quiet before the brief starts
HELD_KEEP = 40            # cap the overnight log

# Hour of the day -> the look the room drifts to. The schedule only adjusts a
# room that is already lit, so a dark bedroom is never woken by the clock.
MOOD_SLOTS = ((8, "deep_work"), (18, "evening"), (22, "wind_down"))


# ------------------------------------------------------------------- the clock

def now_line(now: float | None = None) -> str:
    """The time, said the way a person in this room would say it.

    Spelled out with the day, the date and the city on purpose. The live
    model carries its own clock and that clock is UTC, seven hours ahead of
    the bedroom. Handed a bare "23:28" it twice preferred its own and told
    Chris it was 6:28 in the morning, adding that he was up early. A bare
    number is an invitation to convert; a named place is not.

    The line names Los Angeles, so it reads Los Angeles's clock, not the
    machine's: a laptop abroad said "8:28 AM in Los Angeles" at 11:28 PM.
    """
    from zoneinfo import ZoneInfo
    t = datetime.fromtimestamp(now or time.time(), ZoneInfo("America/Los_Angeles"))
    return t.strftime("%A %-d %B %Y, %-I:%M %p") + " in Los Angeles"


# ---------------------------------------------------------------- quiet hours

def is_quiet(now: float | None = None) -> bool:
    """True while unprompted speech is banned."""
    if QUIET_START == QUIET_END:
        return False
    hour = datetime.fromtimestamp(now or time.time()).hour
    if QUIET_START < QUIET_END:
        return QUIET_START <= hour < QUIET_END
    return hour >= QUIET_START or hour < QUIET_END


def _speaking() -> bool:
    try:
        return time.time() < float(SPEAK_FLAG.read_text())
    except Exception:
        return False


# ------------------------------------------------------------------- holding

def hold(text: str, kind: str = "event") -> None:
    """Park something the room could not say out loud, for the morning brief."""
    try:
        HELD_FILE.parent.mkdir(parents=True, exist_ok=True)
        with HELD_FILE.open("a") as fh:
            fh.write(json.dumps({"at": time.time(), "kind": kind,
                                 "text": text}) + "\n")
    except Exception:
        pass


def held(clear: bool = False) -> list[dict]:
    """Everything held while Jarvis was quiet, oldest first."""
    try:
        rows = [json.loads(line) for line in
                HELD_FILE.read_text().splitlines() if line.strip()]
    except Exception:
        rows = []
    rows = rows[-HELD_KEEP:]
    if clear:
        try:
            HELD_FILE.unlink(missing_ok=True)
        except Exception:
            pass
    return rows


# ------------------------------------------------------------------ announce

def announce(text: str, signal: str = "message", urgent: bool = False,
             speak: bool = True, speaker: str | None = None,
             volume: float | None = None) -> dict:
    """Say something Chris did not ask for.

    **The pulse follows the same permission as the words.** If the room may not
    tell him about this out loud, it may not flash about it either.

    That is a reversal, and it was earned. The pulse used to fire before any of
    the checks below, so a muted room still lit up: one day's watcher log held
    76 events, every one of them suppressed as words, and every one of them
    still turned all three bedroom lights on, pulsed them cyan and turned them
    off again. Spam at 22:52, Dad at 02:26. From across the room that is
    "the lights randomly turn on", and it is worse than the announcement it
    was standing in for, because there is nothing to explain it.

    Two overlapping pulses could also leave a light on for good: the second
    one snapshots the first one's lit state and faithfully restores it. That
    is fixed in express.signal, but not flashing at all is the better fix.

    Quiet hours still hold the words for the morning brief. Urgent callers
    (the brief itself, a timer Chris set) speak and pulse whatever the hour,
    because he asked for those.
    """
    from . import standby
    text = (text or "").strip()
    if standby.is_off():
        # Off is off: no words, no pulse, and nothing held for the morning.
        return {"ok": True, "spoken": False, "reason": "Jarvis is off",
                "text": text}
    if text:
        # The active screen shows the last thing the room heard, so record it
        # whether it gets spoken now or held for the morning.
        config.update_state(last_announce={"text": text, "kind": signal or "event",
                                          "at": time.time()})

    # May the room mention this at all? Answered BEFORE anything lights up.
    if not urgent:
        if not announce_enabled():
            return {"ok": True, "spoken": False,
                    "reason": "announcements are off", "text": text}
        if is_quiet():
            if text:
                hold(text, kind=signal or "event")
            return {"ok": True, "spoken": False, "reason": "quiet hours",
                    "held": bool(text), "text": text}

    pulsed = None
    if signal:
        try:
            pulsed = express.signal(signal)
        except Exception as e:
            pulsed = {"ok": False, "error": str(e)}
    if not text or not speak:
        return {"ok": True, "spoken": False, "reason": "signal only",
                "text": text, "signal": pulsed}
    try:
        spoken = speech.announce(text, speaker=speaker, volume=volume)
    except Exception as e:
        hold(text, kind=signal or "event")
        return {"ok": False, "spoken": False, "error": str(e), "held": True,
                "text": text, "signal": pulsed}
    return {"ok": True, "spoken": True, "text": text, "signal": pulsed,
            "said": spoken}


# ---------------------------------------------------------------------- mood

def _slot_for(now: float) -> tuple[str, float] | None:
    """The mood slot in force right now, and the moment it started."""
    local = datetime.fromtimestamp(now)
    current = None
    for hour, scene in MOOD_SLOTS:
        boundary = local.replace(hour=hour, minute=0, second=0,
                                 microsecond=0).timestamp()
        if boundary <= now and (current is None or boundary > current[1]):
            current = (scene, boundary)
    return current


def _room_is_lit() -> bool:
    """The schedule adjusts a room in use. It never turns lights on by itself.
    The bedroom's lights only: a lit living room is not a lit bedroom, and
    before 2026-10-25 it would have let the clock light a dark bedroom."""
    try:
        inventory = lights.inventory(room=config.DEFAULT_ROOM)
    except Exception:
        return False
    for target in inventory:
        try:
            if lights.get_state(target["name"]).get("on"):
                return True
        except Exception:
            continue
    return False


def _his_show_plays() -> bool:
    """A light show he started plays in the room the clock changes. This
    runs in the watcher, where no show plays and wallshow.stop does
    nothing: the clock's look went on top of his show and ended it
    (2026-10-21 audit). So the show's record on disk is asked."""
    try:
        from . import wallshow
        return wallshow.his_show(config.DEFAULT_ROOM) is not None
    except Exception:
        return False


# Looks Chris put on for a purpose. The clock never moves the room off one.
# Movie: the audit of 2026-10-25 warned a 22:00 Wind Down would undo it
# mid-film. Night and Sleep: a clock look leaving Night would lift its black
# screen.
LOOKS_THE_CLOCK_LEAVES = ("movie", "night", "sleep")


def clock_looks_on() -> bool:
    """The "Clock looks" switch in Settings. It is its own switch since
    2026-10-25: the old voice switch (var/power.json) had stopped the looks
    by accident since 30 Sep."""
    from . import settings
    try:
        return bool(settings.get("clock_looks"))
    except Exception:
        return True


def mood_tick(now: float | None = None) -> dict | None:
    """Move the room to the look the clock asks for. Returns what it did."""
    now = now or time.time()
    if not MOOD_ENABLED or not clock_looks_on():
        return None
    slot = _slot_for(now)
    if slot is None:
        return None
    scene, boundary = slot
    tag = f"{scene}@{int(boundary)}"
    state = config.read_state()
    if state.get("mood_slot") == tag:
        return None
    if now - boundary > MOOD_WINDOW_S:
        config.update_state(mood_slot=tag, mood_result="missed")
        return None
    if state.get("last_manual_at", 0) > now - MANUAL_GRACE_S:
        return None                      # Chris is driving; try again in a minute
    if (state.get("room_scenes") or {}).get(config.DEFAULT_ROOM, state.get("scene")) in LOOKS_THE_CLOCK_LEAVES:
        return None                      # a look he put on for a purpose
    if _his_show_plays():
        return None                      # a light show he started; try again in a minute
    if not _room_is_lit():
        return None                      # dark room, leave it dark
    prior_manual = state.get("last_manual_at", 0)
    # chosen=False: the clock is not Chris, so the TV glow stays on.
    result = scenes.apply_scene(scene, chosen=False)
    # apply_scene stamps last_manual_at. This change was the clock, not Chris,
    # so put his own last touch back.
    config.update_state(mood_slot=tag, mood_result="applied",
                        last_manual_at=prior_manual)
    # The TV glow sits on top of whatever the clock chose.
    try:
        from . import glow
        glow.after_clock_scene()
    except Exception:
        pass
    return {"scene": scene, "result": result}


# --------------------------------------------------------------------- brief

def brain(prompt: str, timeout: float = 60.0, background: bool = False,
          tools: bool = True) -> str:
    """Ask the warm brain something on Jarvis's own behalf, not Chris's.
    Returns "" when the brain is down, so every caller needs a fallback.

    `background` is the important one. Set it for anything nobody is waiting
    on: the daemon then answers it on a session of its own instead of the one
    a spoken question uses. Without it, a brief that takes eighty seconds is
    eighty seconds in which the room cannot answer Chris.
    """
    return _brain(prompt, timeout, background=background, tools=tools)


def _brain(prompt: str, timeout: float = 240.0, background: bool = False,
           tools: bool = True) -> str:
    """Ask the warm brain directly. Returns "" when it is down.

    Sixty seconds was the old ceiling and the morning brief needs more. The
    brief asks the brain to read INDEX.md and whichever context branches
    matter today, which is real work: measured on the Mini on 2026-09-01 it
    took **75 seconds**, so the brief timed out EVERY morning and Chris heard
    "my brain is not answering right now" instead of his day.

    Nothing is waiting on this the way a voice turn waits. The brief fires
    once, after Chris has already stirred, and a late brief is a brief.
    """
    try:
        payload = {"text": prompt}
        if background:
            payload.update(background=True, tools=tools)
        req = urllib.request.Request(
            "http://127.0.0.1:18134/ask",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        started = time.perf_counter()
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out = (json.load(r).get("answer") or "").strip()
        print(f"ambient: the brain answered in "
              f"{time.perf_counter() - started:.1f}s", file=sys.stderr)
        return out
    except Exception as e:
        # Never swallow this. A silent failure is the normal failure here, and
        # the whole reason the brief was broken for days is that the only
        # evidence was Chris hearing the fallback line out loud.
        print(f"ambient: the brain did not answer ({type(e).__name__}: {e})",
              file=sys.stderr)
        return ""


def _post(path: str, body: dict, timeout: float = 15.0) -> dict:
    """Reach the room server, which owns the TV stage."""
    port = config.ENV.get("HOMECTL_PORT", "18130")
    token = config.ENV.get("HOMECTL_TOKEN", "")
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {token}"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _get(path: str, timeout: float = 10.0) -> dict:
    """Read from the room server. The stage lives in that process, so a direct
    stage.show() from here would repaint an in-memory state nobody renders."""
    port = config.ENV.get("HOMECTL_PORT", "18130")
    token = config.ENV.get("HOMECTL_TOKEN", "")
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


# --- the ambient screen ----------------------------------------------------
# The stage is always on, so "nothing to show" still shows something. This
# builds a deck out of facts the room already has, and Burse is free to push
# over it whenever he has something better. Deterministic and free on purpose:
# the model is for judgement, not for repainting a clock every five minutes.

SCREEN_EVERY_S = float(config.ENV.get("AMBIENT_SCREEN_EVERY_S", "300"))
SCREEN_DWELL_S = int(config.ENV.get("AMBIENT_SCREEN_DWELL_S", "20"))
# How many of the cached stories ride the deck at once. The window
# slides by this much every repaint, so the feed keeps turning.
NEWS_ON_DECK = int(config.ENV.get("AMBIENT_NEWS_ON_DECK", "4"))
# Only these kinds may be painted over. Anything Chris or Burse put up stays.
_YIELDS = ("idle", "os", "face")
_LAST_SCREEN = 0.0


def _money(v: float) -> str:
    return f"${v:,.0f}" if abs(v) >= 100 else f"${v:,.2f}"


def _ago(at: float, now: float) -> str:
    d = max(0.0, now - at)
    if d < 90:
        return "just now"
    if d < 3600:
        return f"{int(d // 60)}m ago"
    if d < 86400:
        return f"{int(d // 3600)}h ago"
    return f"{int(d // 86400)}d ago"


def ambient_cards(data: dict, now: float) -> list[dict]:
    """Turn whatever /screen is carrying into cards. Skips what it does not
    have, so a missing source shortens the deck instead of breaking it."""
    cards: list[dict] = []

    # Rung 1 goes first. The ambient screen is Burse's resting face: it holds
    # whatever he is currently noticing, which is what makes noticing free. A
    # thing he can put here is a thing he never has to interrupt Chris with.
    from . import initiative
    for row in initiative.noticing()[:3]:
        card = {"eyebrow": row.get("watching") or "noticing",
                "headline": str(row.get("text") or "")[:180], "notice": True}
        if row.get("at"):
            card["meta"] = _ago(float(row["at"]), now)
        cards.append(card)

    money = data.get("money") or {}
    if money.get("equity"):
        card = {"eyebrow": "kalshi", "headline": _money(float(money["equity"]))}
        today = float(money.get("today") or 0)
        if today:
            card["body"] = ("up " if today > 0 else "down ") + _money(abs(today)) + " today"
        cards.append(card)

    playing = data.get("playing") or {}
    if playing.get("playing") and playing.get("track"):
        card = {"eyebrow": "playing",
                "headline": str(playing["track"])[:180],
                "body": str(playing.get("artist") or "")[:180]}
        # A card that says "playing" over a silent room is a card that lies,
        # even when Spotify is telling the truth. Say the speaker, and say
        # the volume when it is too low to hear across the bedroom.
        vol = playing.get("volume")
        where = str(playing.get("device") or "").strip()
        bits = [where] if where else []
        if isinstance(vol, (int, float)) and vol <= 25:
            bits.append(f"volume {int(vol)}%")
        if bits:
            card["meta"] = " - ".join(bits)[:80]
        cards.append(card)

    n = int(data.get("held") or 0)
    if n:
        cards.append({"eyebrow": "held", "headline": f"{n} held until morning",
                      "body": "Nothing woke you."})

    # His own day: the training row and last night's sleep. Nothing about
    # drinks or the knee reaches a screen a guest can see; those stay spoken.
    try:
        from . import today
        cards.extend(today.cards(now))
    except Exception:
        pass

    # What is waiting on the TV. It comes from the server as a finished card
    # so the deck cannot disagree with the tool that answers "what's next?".
    # The "where you left off" card used to ride along as `desk`; Chris asked
    # for it off the stage (2026-09-04). "Where was I?" still answers out loud.
    for key in ("queue",):
        card = data.get(key)
        if isinstance(card, dict) and card.get("headline"):
            cards.append(dict(card))

    # The rest of the world. Chris asked (2026-09-01) for more than the same
    # three numbers going round: the news, the weather, a fact, a photo. Each
    # source fails on its own and costs a card, never the deck.
    cards.extend(_world_cards(now))

    # Every card says what it is in one plain line, so the brain can answer
    # "what's that on the screen?" from the stage's own record.
    for card in cards:
        card.setdefault("about", _about(card))

    # The notices stay first; everything after them is shuffled so the deck
    # does not open on the same card every time it repaints.
    head = [c for c in cards if c.get("notice")]
    rest = [c for c in cards if not c.get("notice")]
    random.shuffle(rest)
    return (head + rest)[:14]


def _about(card: dict) -> str:
    bits = [str(card.get(k) or "").strip() for k in ("eyebrow", "headline", "body")]
    return ": ".join(b for b in bits if b)[:240]


_FACT_URL = "https://uselessfacts.jsph.pl/api/v2/facts/random?language=en"
_FACT: dict = {"at": 0.0, "text": ""}


def _fun_fact(now: float) -> str:
    """One fact per repaint, fetched fresh at most every few minutes."""
    # The clock alone, not the clock AND having something to say. Requiring
    # both meant a source that has never once answered was never cached, so
    # a dead service was called on every repaint of the deck for as long as
    # it stayed dead. An empty fact is simply no fact card; the caller has
    # always handled that.
    if now - _FACT["at"] < 240:
        return _FACT["text"]
    try:
        with urllib.request.urlopen(_FACT_URL, timeout=4) as r:
            text = str(json.loads(r.read().decode()).get("text") or "").strip()
    except Exception:
        # Back off on the failure as well as on the answer. Only the success
        # used to move the clock, so a fact service that is down was retried
        # on EVERY repaint of the deck, and this call sits on the path that
        # paints the screen: measured 2026-09-02 with the source answering
        # 500, seven tenths of a second added to every "go home", which is
        # the latency budget in test_voice_contracts failing.
        _FACT["at"] = now
        return _FACT["text"]
    if text:
        _FACT.update(at=now, text=text[:220])
    return _FACT["text"]


def _news_cards(now: float) -> list[dict]:
    """News, always turning.

    Chris (2026-09-02): the news has to keep revolving. Two things were
    stopping it. The feed is cached for fifteen minutes and the deck always
    took the same first four stories, so three repaints in a row showed the
    same headlines. And every card was words only.

    So: the window slides. Twelve stories are cached, NEWS_ON_DECK of them
    ride the deck, and which ones advances by NEWS_ON_DECK on every repaint,
    which walks the whole feed before it comes back around. The step is the
    repaint clock, so the page and the brain agree on which stories are up.

    Each card also carries the story's picture as `hero` (the page caps it,
    see stage.jsx) and the article address as `open`, so "pull that up" can
    open the real page instead of searching for it."""
    try:
        from . import dashboard
        items = [row for row in (dashboard.news().get("items") or [])
                 if str(row.get("title") or "").strip()]
    except Exception as e:
        print(f"news cards: {e}", file=sys.stderr)
        return []
    if not items:
        return []
    step = int(now // SCREEN_EVERY_S) * NEWS_ON_DECK
    cards = []
    for i in range(min(NEWS_ON_DECK, len(items))):
        item = items[(step + i) % len(items)]
        title = str(item["title"]).strip()[:180]
        source = str(item.get("source") or "news")[:40]
        card = {"eyebrow": source, "headline": title, "meta": "news",
                "about": f"a news story from {source}: {title}"}
        if item.get("image"):
            # Through the room's own /photo route, never straight from the
            # publisher: hotlinked to the television the LA Times CDN serves a
            # 1x1 pixel, and a 1x1 pixel fires `onload`, so the card drew a
            # grey smear and called it a photograph. server.PHOTO_HOSTS holds
            # the four CDNs these feeds use.
            card["hero"] = "/photo?src=" + urllib.parse.quote(
                str(item["image"]), safe="")
        if item.get("link"):
            card["open"] = str(item["link"])
        cards.append(card)
    return cards


def _world_cards(now: float) -> list[dict]:
    cards: list[dict] = []
    cards.extend(_news_cards(now))
    try:
        from . import weather
        data = weather.forecast()
        if data.get("days"):
            cards.append({"eyebrow": "weather", "headline": weather.spoken(data)[:180],
                          "meta": "Los Angeles"})
    except Exception:
        pass
    fact = _fun_fact(now)
    if fact:
        cards.append({"eyebrow": "did you know", "headline": fact[:180],
                      "body": fact[180:360] or None})
    # A photo: a full-bleed picture with nothing on it. The seed changes with
    # every repaint, so it is a new picture every few minutes and the page
    # and the brain agree on which one it was.
    seed = int(now // SCREEN_EVERY_S)
    # Off the wallpaper pool, which is Bing's daily 4K landscape and a
    # curated wall of wallhaven. It used to be picsum, and Chris said what
    # that was worth: "the photos you put in there kinda suck."
    #
    # Through the room's own /photo route rather than straight from the
    # host: the page samples the picture for the TV glow, and a canvas may
    # only read pixels from an image served from its own origin.
    from . import wallpapers
    shot = wallpapers.pick(seed, now)
    if shot:
        card = {"eyebrow": "photo",
                "image": "/photo?src=" + urllib.parse.quote(shot["src"], safe=""),
                "about": (shot.get("credit") or shot.get("title")
                          or "a wallpaper, changing every few minutes")}
        cards.append(card)
    else:
        # An empty pool is a first run or a night with no internet. Say
        # nothing rather than showing a broken frame; the rest of the deck
        # is still a screen.
        pass
    return [c for c in cards if c]


def screen_tick(now: float | None = None, force: bool = False) -> dict | None:
    """Repaint the ambient deck, if the stage is free and the hour allows it.

    Three rules, and all three are about not intruding:
      - Quiet hours paint nothing. A deck cycling at 3am is a light source.
      - Only an idle stage yields. Anything Chris or Burse put up stays.
      - wake=false always, so this never pulls the TV off what he is watching.
    """
    global _LAST_SCREEN
    now = now or time.time()
    if not force and now - _LAST_SCREEN < SCREEN_EVERY_S:
        return None
    _LAST_SCREEN = now
    if is_quiet(now):
        return None

    try:
        state = _get("/tv/state?wait=0")
    except Exception as e:
        return {"error": f"stage unreadable: {e}"}
    if not state.get("power_on", True):
        return None
    kind = state.get("kind")
    mine = kind == "cards" and (state.get("payload") or {}).get("ambient")
    if kind not in _YIELDS and not mine:
        return {"skipped": kind}

    try:
        data = _get("/screen")
    except Exception as e:
        return {"error": f"screen unreadable: {e}"}
    cards = ambient_cards(data, now)
    if not cards:
        return None

    try:
        # One definition of home, and it lives in the server. This used to
        # build its own deck, which meant two places could disagree about what
        # the room looks like when nothing is happening.
        _post("/tv/home", {"wake": False})
    except Exception as e:
        return {"error": f"stage refused: {e}"}
    return {"cards": len(cards)}


def compose_brief(now: float | None = None, keep_held: bool = False) -> str:
    """Write the morning brief, folding in whatever the night held back.
    `keep_held` leaves the night's list for the real morning brief."""
    now = now or time.time()
    overnight = held(clear=not keep_held)
    when = datetime.fromtimestamp(now).strftime("%A, %B %-d")
    prompt = (
        f"Give Chris his morning brief out loud. Today is {when}. "
        "Read INDEX.md and only the context branches that matter today. "
        "Cover anything time-sensitive, then name one thing to focus on. "
        "At most four short sentences of plain spoken English. "
        "No markdown, no lists, no dates you cannot verify.")
    if overnight:
        lines = "; ".join(row["text"] for row in overnight[-6:])
        prompt += f" While he was asleep the room held these back: {lines}. "
        prompt += "Mention them first, briefly."
    # The facts he has, as facts, so the brief is composed from the day and
    # not from a walk through the file tree. Sleep, the gym day, the weather
    # and who owes him were never in the brief before this.
    try:
        from . import today
        known = today.facts(now, force=True).get("lines") or []
    except Exception:
        known = []
    if known:
        prompt += (" What you already know about today, use it and do not "
                   "re-read files for it: " + " ".join(known))
    # Background: the brief reads INDEX.md and whichever branches matter, and
    # measured 75 s doing it. Chris has stirred but he is not standing there
    # waiting on this one sentence, and while it ran he could not ask for
    # anything else. It keeps its tools, because reading those files is the
    # whole job. The facts above cut what it has to read, they do not replace
    # the read.
    answer = _brain(prompt, background=True)
    if answer:
        # Styled here, not at the speaker. `deliver_brief` puts this same
        # string on the TV before it ever reaches `speech.say`, so leaving it
        # raw put an em dash on the screen even though the spoken copy was
        # clean. One brief, one style, both surfaces.
        from . import style
        return style.no_plumbing(style.no_offer(style.plain(answer)))
    if overnight:
        return ("Good morning. While you were asleep: "
                + "; ".join(row["text"] for row in overnight[-4:]))
    # Not "my brain is not answering". Chris does not have a brain daemon, he
    # has a morning, and being told which of Jarvis's parts is broken helps
    # him with none of it.
    return f"Good morning. It is {when}. I have nothing for you this morning."


def deliver_brief(now: float | None = None, asked: bool = False,
                  speak: bool = True, speaker: str | None = None) -> dict:
    """Speak the brief, and put it on the TV if the TV is already on the Mini.

    `asked` is a brief Chris asked for ("what's my brief"). It is an answer,
    so it goes out the way every answer does: spoken only if the asker wants
    it spoken, never through the off switch, and not as an urgent
    announcement. Asked before the morning brief is due (quiet hours, or
    before BRIEF_HOUR), it is a look ahead: it does not mark the day done
    and does not use up what the night held back, so the morning brief
    still comes. Asked at 1 AM, it used to do both, and the morning brief
    never came (2026-10-21 audit)."""
    now = now or time.time()
    stamp = datetime.fromtimestamp(now)
    due = stamp.hour >= BRIEF_HOUR and not is_quiet(now)
    if not asked or due:
        config.update_state(brief_done_on=stamp.strftime("%Y-%m-%d"),
                            brief_done_at=now)
    text = compose_brief(now, keep_held=asked and not due)
    shown = None
    try:
        from . import firetv
        if firetv._showing_hdmi():
            shown = _post("/tv/show", {"kind": "text", "title": "Morning brief",
                                       "body": text})
    except Exception:
        shown = None
    if not asked:
        spoken = announce(text, signal="", urgent=True)
    elif speak and not speech.hush(asked=True):
        spoken = speech.say(text, speaker=speaker)
    else:
        spoken = None
    return {"ok": True, "brief": text, "spoken": spoken, "shown": shown}


def brief_tick(now: float | None = None) -> dict | None:
    """Arm the brief at the brief hour, then wait for Chris to stir.

    The clock alone cannot tell whether he is awake, so the brief fires on his
    first light change or first question of the day. Nothing wakes him.
    """
    now = now or time.time()
    stamp = datetime.fromtimestamp(now)
    today = stamp.strftime("%Y-%m-%d")
    state = config.read_state()
    if state.get("brief_done_on") == today:
        return None
    if stamp.hour < BRIEF_HOUR or is_quiet(now):
        return None
    if state.get("brief_armed_on") != today:
        config.update_state(brief_armed_on=today, brief_armed_at=now)
        return None
    armed_at = state.get("brief_armed_at", now)
    stirred = max(state.get("last_manual_at", 0), state.get("last_voice_at", 0))
    if stirred <= armed_at:
        return None
    if _speaking() or now - stirred < BRIEF_SETTLE_S:
        return None
    return deliver_brief(now)


# ----------------------------------------------------------------- the alarm

def alarm() -> dict:
    """The alarm as the phone panel has it set."""
    hour, minute = (int(part) for part in settings.get("alarm_time").split(":"))
    days = settings.get("alarm_days")
    return {"on": bool(settings.get("alarm")), "hour": hour, "minute": minute,
            "days": days, "weekdays": ALARM_DAYS.get(days, ())}


def wake_tick(now: float | None = None) -> dict | None:
    """End night mode at the alarm: TV back on the Mini, lights back up.

    This runs once a day and only while night mode is still in force, so it
    never fights a room Chris already brought back himself.
    """
    now = now or time.time()
    stamp = datetime.fromtimestamp(now)
    today = stamp.strftime("%Y-%m-%d")
    state = config.read_state()
    if state.get("wake_done_on") == today:
        return None
    clock = alarm()
    if not clock["on"] or stamp.weekday() not in clock["weekdays"]:
        return None          # no stamp: tomorrow decides for itself
    due = stamp.replace(hour=clock["hour"], minute=clock["minute"],
                        second=0, microsecond=0).timestamp()
    if now < due:
        return None
    config.update_state(wake_done_on=today)
    if now - due > WAKE_WINDOW_S:
        return {"ok": True, "woke": False, "reason": "the alarm window passed"}
    if state.get("scene") != "night":
        return {"ok": True, "woke": False, "reason": "night mode was already over"}
    out: dict = {"ok": True, "woke": True, "at": stamp.strftime("%H:%M")}
    try:
        out["tv"] = _post("/tv", {"action": "on"})
        out["input"] = _post("/tv", {"action": "input", "value": "mini"})
    except Exception as e:
        out["tv_error"] = str(e)
    try:
        out["scene"] = _post("/presets/apply", {"name": WAKE_SCENE})
    except Exception as e:
        out["scene_error"] = str(e)
    try:
        out["screen"] = _post("/tv/show", {"kind": "dashboard"})
    except Exception as e:
        out["screen_error"] = str(e)
    return out


# ---------------------------------------------------------------------- tick

# --- idle drawings ----------------------------------------------------------
# Once in a while, when nobody asked, he draws on the idle deck: a torus knot
# turning in a corner, a tunnel of rings, a surface rippling over a floor
# grid. It is rung 1 on the initiative ladder (the screen, nothing louder),
# so the ceiling, the power switch and the TV lock all apply, and every
# drawing is logged with the `because` written at the time, which is what
# "what are you doing?" reads back.
#
# No model draws this. Until 2026-09-02 the deep brain wrote a hundred SVG
# strokes by hand every ten minutes, 20 to 85 seconds a time, and the picture
# was a cat as often as not. Chris asked for 3D shapes instead, and a shape
# is a name and a few numbers, so a seeded recipe (homectl/shape.py) picks
# one for free and it is on the screen inside a second.
SHAPES_ENABLED = config.ENV.get(
    "AMBIENT_SHAPES", config.ENV.get("AMBIENT_DOODLE", "on")).lower() != "off"
# Every ten minutes in the daytime, and each drawing stays up until the next
# one, so he is always drawing while the room is awake (Chris, 2026-09-01).
SHAPES_EVERY_S = float(config.ENV.get(
    "AMBIENT_SHAPES_EVERY_S", config.ENV.get("AMBIENT_DOODLE_EVERY_S", "600")))
SHAPES_HOLD_S = int(SHAPES_EVERY_S)
# How often the idle hand is freehand rather than three-dimensional. Half,
# because Chris asked for the doodling back without asking for the shapes to
# go (2026-09-08).
DOODLE_SHARE = float(config.ENV.get("AMBIENT_DOODLE_SHARE", "0.5"))
# And how often the freehand hand draws TODAY rather than a recipe. Chris,
# 2026-09-08: "I like the doodles that were also representative of things
# that were going on in this world, as if it was a custom doodle every
# time." A headline does not always contain a drawable thing, so this is how
# often he TRIES; when nothing in the story can be drawn he falls back to a
# recipe rather than putting a blank on the television.
TODAY_SHARE = float(config.ENV.get("AMBIENT_DOODLE_TODAY_SHARE", "0.6"))
# Only over his own deck. A page Chris is reading, a card he asked for, a
# face mid-sentence: none of those get drawn on. The ambient card deck the
# room paints itself counts as his own deck too; /room marks it `ambient`.
_OWN_DECK = ("idle", "os", "dashboard")


def _recent_drawings(limit: int = 3) -> list[str]:
    """What he drew lately, so the recipe does not come round twice."""
    from . import initiative
    out = []
    for row in initiative.recent(limit=40, hours=6.0):
        if row.get("kind") != "drawing":
            continue
        line = str(row.get("recipe") or "").strip()
        if line:
            out.append(line)
        if len(out) >= limit:
            break
    return out


def _headlines() -> list[str]:
    """Today's stories. Its own function because dashboard.news() reaches
    four RSS feeds, and a test of the idle screen must not."""
    from . import dashboard
    return [str(row.get("title") or "").strip()
            for row in (dashboard.news().get("items") or [])
            if str(row.get("title") or "").strip()]


def _todays_doodle(now: float, hold: int) -> dict | None:
    """A doodle about something in today's news, or None when nothing in it
    can be drawn. Tries a few stories: plenty of headlines are about a
    council vote or a person's name and hold no drawable thing at all."""
    from . import doodle
    try:
        heads = _headlines()
    except Exception as e:
        print(f"today's doodle: no news ({e})", file=sys.stderr)
        return None
    r = random.Random(now)
    for title in r.sample(heads, min(6, len(heads))):
        spec = doodle.about_today(title, seed=now, hold=hold)
        if spec and spec.get("recipe") not in _recent_drawings():
            return spec
    return None


def shape_tick(now: float | None = None) -> dict | None:
    """Draw on the idle deck when it is his turn: on the cadence, room lit,
    TV on its own deck and unlocked, nothing else drawn there, daytime.
    Returns what happened, or None when it was not his turn."""
    now = now or time.time()
    if not SHAPES_ENABLED or is_quiet(now):
        return None
    state = config.read_state()
    if now - float(state.get("last_drawing_at") or 0) < SHAPES_EVERY_S:
        return None
    from . import doodle, initiative, shape, tvlock
    if tvlock.locked() or initiative.ceiling() < 1:
        return None                     # the screen is not his right now
    try:
        room = _get("/room")
    except Exception:
        return None                     # no server, no stage, nothing to draw on
    if not any(l.get("on") for l in room.get("lights") or []):
        return None                     # a dark room: nobody is looking
    screen = room.get("screen") or {}
    showing = screen.get("showing")
    own_deck = (showing in _OWN_DECK
                or (showing == "cards" and screen.get("ambient")))
    if not own_deck:
        return None                     # never over a page he is reading
    if (screen.get("drawing") or {}).get("still_up"):
        return None
    config.update_state(last_drawing_at=now)
    # Two hands, and they take turns. Chris, 2026-09-08: "Bring back
    # doodling. I like the doodling." The 3D shapes are the other one and he
    # likes those too, so the idle screen alternates rather than choosing.
    # Three hands, and they take turns: a doodle about today, a doodle from
    # a recipe, or a turning 3D shape.
    r = random.Random(now)
    spec, hand, which = None, doodle, "freehand"
    if r.random() < TODAY_SHARE:
        spec = _todays_doodle(now, SHAPES_HOLD_S)
        if spec:
            which = "today"
    if spec is None:
        hand = doodle if r.random() < DOODLE_SHARE else shape
        which = "freehand" if hand is doodle else "shapes"
        spec = hand.compose(seed=now, avoid=_recent_drawings(), hold=SHAPES_HOLD_S)
    try:
        body = hand.normalize(spec, now=now)
    except ValueError as e:
        return {"skipped": f"undrawable: {e}"}
    try:
        _post("/tv/mark", spec)
    except Exception as e:
        return {"error": f"the stage refused it: {e}"}
    # No `text` key on purpose: noticing() would otherwise put the line on
    # the home screen as a notice, and a drawing is not news.
    marks = len(body.get("objects") or body["strokes"])
    initiative.log({"kind": "drawing", "rung": 1, "asked": 1,
                    "ceiling": initiative.ceiling(), "about": body["about"],
                    "recipe": spec.get("recipe", ""), "hand": which,
                    "because": body["because"], "objects": marks,
                    "did": "drew on the idle deck", "reason": "idle"})
    return {"ok": True, "about": body["about"], "because": body["because"],
            "hand": which, "objects": marks}

_LAST_TICK = 0.0


def tick(now: float | None = None, force: bool = False) -> dict:
    """One pass of the ambient rules. The watcher calls this every few seconds;
    the schedule itself is only considered once a minute."""
    global _LAST_TICK
    now = now or time.time()
    if not force and now - _LAST_TICK < MOOD_EVERY_S:
        return {}
    _LAST_TICK = now
    out = {}
    try:
        from . import personal
        out["personal"] = personal.tick(now)
    except Exception as e:
        out["personal_error"] = type(e).__name__
    from . import standby
    if standby.is_off():
        # The old voice switch: no alarm, no morning brief, no deck. Since
        # 2026-10-25 the clock looks and the reminders have switches of their
        # own in Settings, so they run here too when those are on.
        # Personal work is on the phone and continues while the bedroom is off.
        from . import settings
        try:
            from . import messaging, watches
            if settings.get("proactive"):
                out["delivered"] = messaging.drain()
                out["watches"] = watches.tick(now)
            else:
                out['delivered'] = messaging.drain(key_prefix='personal:')
        except Exception as e:
            out['delivery_error'] = type(e).__name__
        try:
            mood = mood_tick(now)
            if mood:
                out["mood"] = mood
        except Exception as e:
            out["mood_error"] = str(e)
        return {"off": True, **{k: v for k, v in out.items() if v}}
    try:
        from . import messaging, watches
        out["delivered"] = messaging.drain()
        out["watches"] = watches.tick(now)
    except Exception as e:
        out["delivery_error"] = type(e).__name__
    try:
        # The wallpaper pool, topped up here and nowhere else. Reading it is
        # on the path that paints the deck; filling it is two HTTP calls and
        # belongs on a clock nobody is waiting on.
        from . import wallpapers
        if wallpapers.stale(now):
            out["wallpapers"] = wallpapers.refresh(now)
    except Exception as e:
        out["wallpapers_error"] = str(e)
    try:
        mood = mood_tick(now)
        if mood:
            out["mood"] = mood
    except Exception as e:
        out["mood_error"] = str(e)
    # The alarm rings from the server now (homectl/wake.py, 2026-10-28): a
    # sunrise, the morning screen and music, whatever the voice switch says.
    # wake_tick stays for its tests and the status below, and no longer runs.
    try:
        brief = brief_tick(now)
        if brief:
            out["brief"] = brief
    except Exception as e:
        out["brief_error"] = str(e)
    try:
        screen = screen_tick(now)
        if screen:
            out["screen"] = screen
    except Exception as e:
        out["screen_error"] = str(e)
    try:
        drew = shape_tick(now)
        if drew:
            out["drawing"] = drew
    except Exception as e:
        out["drawing_error"] = str(e)
    return out


def status(now: float | None = None) -> dict:
    now = now or time.time()
    state = config.read_state()
    slot = _slot_for(now)
    from . import standby
    return {"announce_enabled": announce_enabled(),
            "power": standby.state(),
            "quiet_hours": is_quiet(now),
            "quiet_window": f"{QUIET_START:02d}:00-{QUIET_END:02d}:00",
            "mood_enabled": MOOD_ENABLED,
            "mood_slot": slot[0] if slot else None,
            "mood_applied": state.get("mood_result"),
            "brief_hour": BRIEF_HOUR,
            "alarm": alarm(),
            "wake_scene": WAKE_SCENE,
            "wake_done_on": state.get("wake_done_on"),
            "brief_done_on": state.get("brief_done_on"),
            "shapes_enabled": SHAPES_ENABLED,
            "shapes_every_s": SHAPES_EVERY_S,
            "doodle_share": DOODLE_SHARE,
            "doodle_today_share": TODAY_SHARE,
            "last_drawing_at": state.get("last_drawing_at"),
            "held": len(held())}
