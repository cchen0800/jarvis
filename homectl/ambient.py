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
    """
    t = datetime.fromtimestamp(now or time.time())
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
             speak: bool = True, speaker: str | None = None) -> dict:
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
        spoken = speech.announce(text, speaker=speaker)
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
    """The schedule adjusts a room in use. It never turns lights on by itself."""
    try:
        inventory = lights.inventory()
    except Exception:
        return False
    for target in inventory:
        try:
            if lights.get_state(target["name"]).get("on"):
                return True
        except Exception:
            continue
    return False


def mood_tick(now: float | None = None) -> dict | None:
    """Move the room to the look the clock asks for. Returns what it did."""
    now = now or time.time()
    if not MOOD_ENABLED:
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
    if not _room_is_lit():
        return None                      # dark room, leave it dark
    prior_manual = state.get("last_manual_at", 0)
    result = scenes.apply_scene(scene)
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
    a spoken question uses. Without it, a doodle that takes eighty seconds is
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


def compose_brief(now: float | None = None) -> str:
    """Write the morning brief, folding in whatever the night held back."""
    now = now or time.time()
    overnight = held(clear=True)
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


def deliver_brief(now: float | None = None) -> dict:
    """Speak the brief, and put it on the TV if the TV is already on the Mini."""
    now = now or time.time()
    today = datetime.fromtimestamp(now).strftime("%Y-%m-%d")
    config.update_state(brief_done_on=today, brief_done_at=now)
    text = compose_brief(now)
    shown = None
    try:
        from . import firetv
        if firetv._showing_hdmi():
            shown = _post("/tv/show", {"kind": "text", "title": "Morning brief",
                                       "body": text})
    except Exception:
        shown = None
    spoken = announce(text, signal="", urgent=True)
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

# --- idle doodles ----------------------------------------------------------
# Once in a while, when nobody asked, he draws something small on the idle
# deck: a stick figure, an arrow at the clock, a cat. It is rung 1 on the
# initiative ladder (the screen, nothing louder), so the ceiling, the power
# switch and the TV lock all apply, and every doodle is logged with the
# `because` written at the time, which is what "what are you doing?" reads
# back. The deep brain draws, not the live model: this is idle time, a slow
# careful hand is fine, and it costs a few cents a day at most.
DOODLE_ENABLED = config.ENV.get("AMBIENT_DOODLE", "on").lower() != "off"
# Every ten minutes in the daytime, and each drawing stays up until the next
# one, so he is always drawing while the room is awake (Chris, 2026-09-01).
DOODLE_EVERY_S = float(config.ENV.get("AMBIENT_DOODLE_EVERY_S", "600"))
DOODLE_HOLD_S = int(DOODLE_EVERY_S)
DOODLE_RETRY_S = 300.0           # after an empty answer, not the whole hour
# Only over his own deck. A page Chris is reading, a card he asked for, a
# face mid-sentence: none of those get drawn on. The ambient card deck the
# room paints itself counts as his own deck too; /room marks it `ambient`.
_DOODLE_DECK = ("idle", "os", "dashboard")

DOODLE_PROMPT = """You are Jarvis's drawing hand. The bedroom TV is on its
idle screen and nobody asked for anything, so you draw something on it: a
cat asleep on a windowsill, a wave curling over, a skyline at dusk, a scene
from Chris's day, a visual joke. No information and no chart; this is play.
Answer from this text only; do not open files or use tools.

Draw like an illustrator, not a stick-figure cartoonist. Use smooth curves
(C and Q) rather than straight segments. Build the picture in layers: big
filled silhouettes first (a stroke with "fill"), then the outlines over
them, then thin details last. Shade with a second darker filled shape or
with a few hatching lines. Vary the line: a thick outer contour (width 6
to 8), thin inner detail (width 2 to 3). A cat has a body, a curled tail,
ears, whiskers and a face; a wave has a body of water, a curling crest and
foam; a skyline has buildings of different heights with lit windows. Use
40 to 100 strokes. It should read as a drawing from across a room.

Draw from the world as readily as from his day. A flood in the news is a
wave; a heat wave is a melting sun; a rocket launch is a rocket; a market
crash is a little figure at the edge of a cliff; the song that is playing
is a scene from it; rain outside is rain. Pick ONE thing below and make
one picture of it. The caption may name what it is about.

Now: {now}.
Going on right now, in the room and in the world:
{world}
{carried}
Recent doodles, do not repeat them: {recent}

Answer with ONE JSON object and nothing else:
{{"strokes": [
   {{"d": "M15 70 C30 55 50 85 85 65 L85 90 L15 90 Z", "color": "azure",
    "width": 3, "fill": "azure", "opacity": 0.55}},
   {{"d": "M15 70 C30 55 50 85 85 65", "color": "ink", "width": 7}}],
 "caption": "a few words under it, or empty",
 "because": "one plain sentence for Chris on why you drew this"}}

Rules: d is SVG path data (M, L, Q, C, Z) in a 100 by 100 square, keep
everything between 8 and 92, each d under 1000 characters; color and fill
are one of chalk, ink, coral, azure, peri, flame, blush; fill is optional
and opacity (0.1 to 1) only matters with a fill; width 2 to 8."""


def _salvage(body: str) -> dict | None:
    """A hand-written drawing with one typo in it must not cost the picture.

    The brain writes a hundred stroke objects by hand and now and then one
    carries a stray quote after a number or a trailing comma, which makes
    the whole answer invalid JSON. Take every stroke that parses on its own
    (after the two common typos are undone), drop the one that does not,
    and read the caption and the because by pattern."""
    strokes = []
    for m in re.finditer(r'\{[^{}]*"d"\s*:[^{}]*\}', body):
        piece = m.group(0)
        try:
            strokes.append(json.loads(piece))
            continue
        except ValueError:
            pass
        # A quote after a bare number value (`"opacity": 0.15"`), never the
        # quote that closes a string that happens to end in a digit.
        fixed = re.sub(r'(:\s*-?\d+(?:\.\d+)?)"(\s*[,}])', r'\1\2', piece)
        fixed = re.sub(r",\s*}", "}", fixed)
        try:
            strokes.append(json.loads(fixed))
        except ValueError:
            continue
    if not strokes:
        return None

    def field(name: str) -> str:
        hit = re.search(r'"%s"\s*:\s*"((?:[^"\\]|\\.)*)"' % name, body)
        return hit.group(1) if hit else ""

    return {"strokes": strokes, "caption": field("caption"),
            "because": field("because"), "salvaged": True}


def _doodle_spec(text: str) -> dict | None:
    """The one JSON object in a brain answer, or None. The brain is asked for
    nothing else, but a stray sentence around it, a code fence, or one typo
    inside it must not cost the doodle."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    body = text[start:end + 1]
    try:
        spec = json.loads(body)
    except ValueError:
        spec = _salvage(body)
    if not isinstance(spec, dict) or not isinstance(spec.get("strokes"), list):
        return None
    return spec


def _recent_doodles(limit: int = 5) -> list[str]:
    from . import initiative
    out = []
    for row in initiative.recent(limit=80, hours=48.0):
        if row.get("kind") != "doodle":
            continue
        line = str(row.get("caption") or row.get("because") or "").strip()
        if line:
            out.append(line[:60])
        if len(out) >= limit:
            break
    return out


def _world_lines(room: dict) -> list[str]:
    """What the room already knows, as plain lines for the drawing hand: the
    headlines the deck shows, the forecast, the song. Each source fails on
    its own; a dead feed costs a line, never the doodle."""
    lines: list[str] = []
    try:
        from . import dashboard
        for item in (dashboard.news().get("items") or [])[:6]:
            title = str(item.get("title") or "").strip()
            if title:
                lines.append(f"news ({item.get('source') or 'news'}): {title}")
    except Exception:
        pass
    try:
        from . import weather
        data = weather.forecast()
        if data.get("days"):
            lines.append("weather in Los Angeles: " + weather.spoken(data))
    except Exception:
        pass
    try:
        from . import spotify as sp
        cur = sp.current()
        if cur.get("playing"):
            lines.append(f"playing: {cur.get('track')} by {cur.get('artist')}")
    except Exception:
        pass
    if room.get("scene"):
        lines.append(f"the lights are set to: {room['scene']}")
    return lines


def doodle_tick(now: float | None = None) -> dict | None:
    """Draw on the idle deck when it is his turn: at most once an hour, room
    lit, TV on its own deck and unlocked, nothing else drawn there, daytime.
    Returns what happened, or None when it was not his turn."""
    now = now or time.time()
    if not DOODLE_ENABLED or is_quiet(now):
        return None
    state = config.read_state()
    if now - float(state.get("last_doodle_at") or 0) < DOODLE_EVERY_S:
        return None
    from . import doodle, initiative, tvlock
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
    own_deck = (showing in _DOODLE_DECK
                or (showing == "cards" and screen.get("ambient")))
    if not own_deck:
        return None                     # never over a page he is reading
    if (screen.get("doodle") or {}).get("still_up"):
        return None
    # Stamped before the ask, so a brain that hangs or answers nonsense is
    # asked once an hour, not once a minute.
    config.update_state(last_doodle_at=now)
    from . import journal
    prompt = DOODLE_PROMPT.format(
        now=now_line(now),
        world="\n".join(_world_lines(room)) or "(nothing in particular)",
        carried=journal._yesterday_state()[:600],
        recent=", ".join(_recent_doodles()) or "none yet")
    # A long leash, as the nightly distill has: a drawing with a hundred
    # strokes is a long answer, and a brain restarted by a deploy pays its
    # full boot on the first ask. Nobody is waiting for a doodle.
    # Background, and with no tools at all. This is the call that hogged the
    # room: 20 to 85 seconds of stroke JSON, every ten minutes, on the same
    # session a spoken question needs. The prompt already tells it to answer
    # from its own text and open nothing, so taking the tools away costs it
    # nothing and makes that true rather than requested.
    spec = _doodle_spec(brain(prompt, timeout=300, background=True,
                              tools=False))
    if not spec:
        # Nothing came back: the brain is down or cold. Try again in a few
        # minutes rather than losing the hour, but never every minute.
        config.update_state(last_doodle_at=now - DOODLE_EVERY_S + DOODLE_RETRY_S)
        return {"skipped": "the brain drew nothing"}
    try:
        body = doodle.normalize(spec, now=now)
    except ValueError as e:
        return {"skipped": f"undrawable: {e}"}
    try:
        _post("/tv/mark", {"strokes": body["strokes"], "caption": body["caption"],
                           "because": body["because"], "hold": DOODLE_HOLD_S})
    except Exception as e:
        return {"error": f"the stage refused it: {e}"}
    # No `text` key on purpose: noticing() would otherwise put the caption on
    # the home screen as a notice, and a doodle is not news.
    initiative.log({"kind": "doodle", "rung": 1, "asked": 1,
                    "ceiling": initiative.ceiling(), "caption": body["caption"],
                    "because": body["because"], "strokes": len(body["strokes"]),
                    "did": "drew on the idle deck", "reason": "idle"})
    return {"ok": True, "caption": body["caption"], "because": body["because"],
            "strokes": len(body["strokes"])}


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
    from . import standby
    if standby.is_off():
        # Off is off: no mood repaint, no alarm, no morning brief. The room
        # keeps whatever look it has and waits for the switch.
        return {"off": True}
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
    try:
        woke = wake_tick(now)
        if woke:
            out["wake"] = woke
    except Exception as e:
        out["wake_error"] = str(e)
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
        drew = doodle_tick(now)
        if drew:
            out["doodle"] = drew
    except Exception as e:
        out["doodle_error"] = str(e)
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
            "doodle_enabled": DOODLE_ENABLED,
            "doodle_every_s": DOODLE_EVERY_S,
            "last_doodle_at": state.get("last_doodle_at"),
            "held": len(held())}
