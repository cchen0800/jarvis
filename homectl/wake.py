"""The bedroom's wake up and Night (design/WAKE_AND_SLEEP.md).

Chris chose every part of this on 2026-10-28, one question at a time: the
alarm at 8:35 on weekdays, the same minute as his phone. A sunrise on the
bedroom lights from twenty minutes before. At the alarm the TV shows his
morning (the time, his sleep, the weather, every meeting, and on a weekday
his three brokerage balances) and a calm Latin jazz playlist plays on the
TV, a different one each day. Any press stops the music and the sunrise and
does nothing else, so the meetings stay up; the next press acts as normal.
Night is the other end: lights off, the TV's app closed, the black frame at
the dimmest and every speaker stopped, all at once.

How it runs:
- One thread in the server (start()) looks every TICK_S. The sunrise starts
  SUNRISE_S before the alarm and the morning rings at the alarm minute. A
  server that comes up late in that window starts a shorter sunrise; more
  than LATE_S after the alarm the day is missed, never rung late. The day
  is stamped (`wake_rang_on`), so a restart never rings it twice.
- It rings only into a dark bedroom: a lit room with no Night on means he
  is already up. The phone's Morning press skips every check and starts a
  one-minute sunrise now.
- The TV is taken only when it is not his (firetv.his_screen): a lit panel
  on a Fire TV app is somebody watching, and the morning waits behind it
  with no music. The TV lock (Megan) keeps the TV and the music out of it;
  the lights still rise.
- A press on the phone reaches press() through tvos.Remote. The Fire TV's
  own remote is read from the TV's last user activity while it rings
  (_remote_ago); a press there stops it the same way.
- The music stops itself after RING_MAX_S, and the morning screen goes home
  after SCREEN_MAX_S (its stage lease), so an empty room is not loud and lit
  all day.
- The alarm's time, days and switch are the old alarm's settings (`alarm`,
  `alarm_time`, `alarm_days`), which the voice era's ambient.wake_tick used.
  That tick no longer runs: this is the one alarm.
"""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import date, datetime

from . import config

TICK_S = 15.0
SUNRISE_S = 20 * 60.0       # the lights start rising this long before the alarm
QUICK_S = 60.0              # the phone's Morning press: a one-minute sunrise
LATE_S = 15 * 60.0          # a server back this late after the alarm lets the day go
RING_MAX_S = 60 * 60.0      # the music stops itself after an hour
SCREEN_MAX_S = 3 * 3600.0   # the morning screen goes home after three hours
REFRESH_S = 180.0           # the morning screen's numbers, sent again
REMOTE_EVERY_S = 4.0        # how often the Fire TV's remote is read while it rings
REMOTE_AFTER_S = 8.0        # the TV's own wake-up counts as activity; look after it
RAMP_S = 180.0              # the music rises from quiet to his level
RAMP_STEP_S = 15.0
# The sunrise: where the lights are at each point of it, as a share of the
# whole. A deep red at the lowest level, a warm amber halfway, and a bright
# warm white at the alarm.
SUNRISE = ((0.0, "ff2a0a", 1), (0.5, "ff8a2e", 35), (1.0, "fff0dc", 100))
WEEKDAYS = (0, 1, 2, 3, 4)
# The music plays on the Mini's own Spotify, whose sound goes to the TV over
# HDMI ("morning music on the tv"), never the HomePod that
# spotify.music_device would pick when its bridge is up.
MUSIC_DEVICE = (config.ENV.get("WAKE_MUSIC_DEVICE")
                or config.ENV.get("SPOTIFY_DEVICE") or "").strip()
MUSIC_FILE = config.APP_DIR / "var" / "wake_music.json"
MUSIC_KEEP = 14             # days before a playlist may come back
# Searches for a calm Latin jazz playlist. The model writes one each day
# (_ask_model); these are the floor when it does not answer.
MUSIC_FLOOR = ("calm latin jazz morning", "bossa nova coffee", "latin jazz cafe",
               "brazilian jazz morning", "soft bossa nova", "latin jazz piano",
               "afro cuban jazz chill")
MUSIC_ASK = ("Chris wakes up to music on his bedroom TV. Pick today's: one "
             "Spotify search phrase that finds a calm Latin jazz playlist for "
             "a weekday morning (bossa nova, Afro-Cuban, Latin piano and the "
             "like). Make it different from these recent ones: {recent}. "
             "Answer with the phrase only, at most six words.")

# Set by server.py at start. on_tv wakes the TV onto the Mini (a person set
# this alarm, so it may move the input when the TV is not his). on_ring
# forgets the app Night closed, so the morning's first press never reopens
# last night's video.
on_tv = None
on_ring = None

_lock = threading.RLock()
_run: dict = {}             # the morning in progress; empty when there is none


# ---------------------------------------------------------------- the alarm

def _clock() -> dict:
    from . import ambient
    return ambient.alarm()


def next_alarm(now: float | None = None) -> datetime | None:
    """The next alarm still to ring, within a week, or None."""
    now = now or time.time()
    clock = _clock()
    if not clock["on"] or not clock["weekdays"]:
        return None
    stamp = datetime.fromtimestamp(now).astimezone()
    rang = config.read_state().get("wake_rang_on")
    for ahead in range(8):
        day = date.fromordinal(stamp.date().toordinal() + ahead)
        if day.weekday() not in clock["weekdays"]:
            continue
        at = stamp.replace(year=day.year, month=day.month, day=day.day,
                           hour=clock["hour"], minute=clock["minute"],
                           second=0, microsecond=0)
        if at.timestamp() > now and not (ahead == 0 and rang == day.isoformat()):
            return at
    return None


def _short(at: datetime) -> str:
    """8:35, as the phone and the TV write a time."""
    return f"{at.hour % 12 or 12}:{at.minute:02d}"


def status(now: float | None = None) -> dict:
    clock = _clock()
    nxt = next_alarm(now)
    with _lock:
        state, music = _run.get("state", "idle"), _run.get("music")
    return {"ok": True, "on": clock["on"],
            "time": f"{clock['hour']:02d}:{clock['minute']:02d}",
            "days": clock["days"], "next": nxt.isoformat() if nxt else None,
            "state": state, "music": music}


def change(body: dict) -> dict:
    """The phone's Wake up row: {"on": bool} and {"time": "HH:MM"}."""
    from . import settings
    changes: dict = {}
    if "on" in body:
        changes["alarm"] = bool(body["on"])
    if "time" in body:
        changes["alarm_time"] = str(body["time"])
    if "days" in body:
        changes["alarm_days"] = str(body["days"])
    if not changes:
        raise ValueError("Send on, time or days.")
    settings.update(changes)             # checks the time and the days
    return status()


def _today_alarm(now: float) -> float | None:
    clock = _clock()
    stamp = datetime.fromtimestamp(now)
    if not clock["on"] or stamp.weekday() not in clock["weekdays"]:
        return None
    return stamp.replace(hour=clock["hour"], minute=clock["minute"],
                         second=0, microsecond=0).timestamp()


def _already_up() -> bool:
    """A lit bedroom with no Night on: he is up, and the alarm stays out."""
    from . import ambient, stage
    state = config.read_state()
    look = (state.get("room_scenes") or {}).get(config.DEFAULT_ROOM, state.get("scene"))
    if look == "night" or (stage.state() or {}).get("kind") == "black":
        return False
    try:
        return ambient._room_is_lit()
    except Exception:
        return False


def tick(now: float | None = None) -> dict | None:
    """One look at the clock. Returns what it did, or None."""
    now = now or time.time()
    with _lock:
        if _run:
            return _step(now)
    at = _today_alarm(now)
    if at is None or now < at - SUNRISE_S:
        return None
    day = datetime.fromtimestamp(now).strftime("%Y-%m-%d")
    if config.read_state().get("wake_rang_on") == day:
        return None
    config.update_state(wake_rang_on=day)
    if now > at + LATE_S:
        return {"woke": False, "why": "the alarm window passed"}
    if _already_up():
        return {"woke": False, "why": "the bedroom was already lit"}
    return begin(max(at, now + QUICK_S), now)


def morning_now() -> dict:
    """The phone's Morning press: a one-minute sunrise, then the morning,
    whatever the day and whatever the room."""
    now = time.time()
    with _lock:
        if _run.get("state") in ("ringing", "showing"):
            return {"ok": True, "message": "Good morning"}
    return begin(now + QUICK_S, now)


def begin(ring_at: float, now: float | None = None) -> dict:
    """Start the sunrise now; the morning rings at `ring_at`."""
    now = now or time.time()
    from . import tvlock
    with _lock:
        _run.clear()
        _run.update(state="sunrise", began=now, ring_at=ring_at,
                    tv=not tvlock.locked(), music=None, pick=None,
                    shown_at=0.0, refreshed=0.0, ramp_stop=False)
        mine = now
    # The clock's 8:00 look would take a lit room; a light he set this
    # recently is his for two hours (ambient.mood_tick).
    config.update_state(last_manual_at=now)
    threading.Thread(target=_sunrise, args=(mine, now, ring_at),
                     daemon=True, name="wake-sunrise").start()
    if _run["tv"]:
        threading.Thread(target=_pick_music, args=(mine,), daemon=True,
                         name="wake-music").start()
    return {"ok": True, "message": "Good morning",
            "ring_at": datetime.fromtimestamp(ring_at).astimezone().isoformat()}


def _live(mine: float, *states: str) -> bool:
    with _lock:
        return _run.get("began") == mine and _run.get("state") in states


# ---------------------------------------------------------------- the lights

def _bedroom_lights() -> list[dict]:
    from . import lights
    return [light for light in lights.inventory(room=config.DEFAULT_ROOM)
            if not lights.feeds_lamps(light)]


def _lights_to(colour: str, level: int, seconds: float) -> None:
    """Every bedroom light to one colour and level, gliding (homectl/fade.py)."""
    from . import lights
    room = _bedroom_lights()
    for light in room:
        try:
            lights.apply(light, on=True, brightness=level, color=colour, fade_s=seconds)
        except Exception as e:
            print(f"wake: {light['name']} did not take the sunrise: {e}")
    lights.claim([light["name"] for light in room],
                 look={"on": True, "brightness": level, "color": colour})


def _sunrise(mine: float, start: float, end: float) -> None:
    span = max(1.0, end - start)
    _, colour, level = SUNRISE[0]
    _lights_to(colour, level, 2.0)
    time.sleep(3.0)
    for (f0, _, _), (f1, colour, level) in zip(SUNRISE, SUNRISE[1:]):
        if not _live(mine, "sunrise"):
            return
        until = start + f1 * span
        _lights_to(colour, level, max(1.0, until - time.time()))
        while time.time() < until:
            if not _live(mine, "sunrise"):
                return
            time.sleep(1.0)


def _freeze_lights() -> None:
    """A press stops the sunrise where it is."""
    from . import fade
    try:
        fade.cancel([light["name"] for light in _bedroom_lights()])
    except Exception as e:
        print(f"wake: the sunrise did not stop: {e}")


# ---------------------------------------------------------------- the music

def _music_kept() -> dict:
    try:
        return json.loads(MUSIC_FILE.read_text())
    except Exception:
        return {}


def _music_keep(data: dict) -> None:
    MUSIC_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = MUSIC_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(MUSIC_FILE)


def set_music(body: dict) -> dict:
    """Today's playlist, chosen by someone else (OpenClaw can send it):
    {"uri": "spotify:playlist:...", "name": "..."}."""
    uri = str(body.get("uri") or "").strip()
    if not re.fullmatch(r"spotify:(playlist|album):[A-Za-z0-9]+", uri):
        raise ValueError("Send a Spotify playlist or album address as uri.")
    kept = _music_kept()
    kept.update(day=date.today().isoformat(), uri=uri,
                name=str(body.get("name") or "")[:80], by=str(body.get("by") or "sent"))
    _music_keep(kept)
    return {"ok": True, "music": kept["name"] or uri}


def _ask_model(recent: list[str]) -> str:
    """One search phrase from the model, on the profile with no room in
    reach. "" when it does not answer: the floor takes over."""
    from . import suggest
    try:
        said = suggest._ask(MUSIC_ASK.format(recent=", ".join(recent) or "none"))
    except Exception:
        return ""
    said = said.strip().strip('"').splitlines()[0] if said.strip() else ""
    return said if 0 < len(said) <= 60 else ""


def _pick_music(mine: float | None = None) -> dict | None:
    """Today's playlist, picked during the sunrise so the alarm never waits.
    A pick already made for today (sent, or an earlier start) is kept."""
    from . import spotify
    today = date.today()
    kept = _music_kept()
    if kept.get("day") == today.isoformat() and kept.get("uri"):
        pick = {"name": kept.get("name") or "", "uri": kept["uri"]}
    else:
        seen = list(kept.get("seen") or [])
        recent = [s.get("query") or "" for s in seen[-5:]]
        floor = MUSIC_FLOOR[today.toordinal() % len(MUSIC_FLOOR)]
        asked = _ask_model(recent)
        pick = None
        for query in dict.fromkeys(q for q in (asked, floor, *MUSIC_FLOOR) if q):
            try:
                found = spotify.find_playlists(query)
            except Exception as e:
                print(f"wake: no playlists for {query!r}: {e}")
                continue
            used = {s.get("uri") for s in seen}
            fresh = [p for p in found if p["uri"] not in used]
            if fresh:
                pick = {"name": fresh[0]["name"], "uri": fresh[0]["uri"], "query": query}
                break
        if pick is None:
            return None
        seen.append({"day": today.isoformat(), "uri": pick["uri"], "query": pick["query"]})
        _music_keep({"day": today.isoformat(), "uri": pick["uri"], "name": pick["name"],
                     "by": "model" if pick["query"] == asked else "floor",
                     "seen": seen[-MUSIC_KEEP:]})
    with _lock:
        if mine is None or _run.get("began") == mine:
            _run["pick"] = pick
    return pick


def _music_on(mine: float) -> None:
    from . import firetv, spotify
    with _lock:
        pick = _run.get("pick")
    if pick is None:
        pick = _pick_music(mine)
    if not pick or not _live(mine, "ringing"):
        return
    with _lock:
        worker = _run.get("tv_up")
    if worker is not None:
        worker.join(timeout=30)          # the TV hears nothing while it boots
    if not _live(mine, "ringing"):
        return
    try:
        target = int((firetv.volume_level() or {}).get("level") or 0)
    except Exception:
        target = 0
    target = max(target, 8)
    low = max(2, target // 4)
    try:
        firetv.volume_set_soon(low)
    except Exception:
        target = 0                       # the TV did not take a level: no ramp
    try:
        spotify.play_uri(pick["uri"], device=MUSIC_DEVICE, name=pick["name"])
    except Exception as e:
        print(f"wake: the music did not start: {e}")
        return
    with _lock:
        if _run.get("began") == mine:
            _run["music"] = pick["name"]
    _refresh(force=True)
    if not target:
        return
    steps = max(1, int(RAMP_S / RAMP_STEP_S))
    for n in range(1, steps + 1):
        time.sleep(RAMP_STEP_S)
        with _lock:
            if _run.get("began") != mine or _run.get("state") != "ringing" or _run.get("ramp_stop"):
                return
        try:
            firetv.volume_set_soon(round(low + (target - low) * n / steps))
        except Exception:
            return


# ---------------------------------------------------------------- the morning

def _ring(now: float) -> None:
    with _lock:
        if _run.get("state") != "sunrise":
            return
        _run.update(state="ringing", rang=now)
        mine, tv = _run["began"], _run["tv"]
    # The room is out of Night: the clock's looks may come back later in
    # the day, after the two hours a change of his holds them off.
    state = config.read_state()
    wearing = dict(state.get("room_scenes") or {})
    wearing[config.DEFAULT_ROOM] = "morning"
    config.update_state(room_scenes=wearing, scene="morning", last_manual_at=now)
    if on_ring:
        try:
            on_ring()
        except Exception:
            pass
    if not tv:
        _end()                           # the TV lock: the lights were the whole morning
        return
    _screen(mine)
    with _lock:
        if _run.get("theirs") and _run.get("began") == mine:
            # Somebody is watching: the morning waits behind the programme,
            # silent, and a press is theirs, not the alarm's.
            _run["state"] = "showing"
            return
    threading.Thread(target=_music_on, args=(mine,), daemon=True, name="wake-ramp").start()
    threading.Thread(target=_watch_remote, args=(mine, now), daemon=True,
                     name="wake-remote").start()


def _screen(mine: float) -> None:
    """The morning on the TV. A TV that is his (a Fire TV app on a lit
    panel) keeps its programme, and the morning waits behind it."""
    from . import firetv
    try:
        theirs = bool(firetv.his_screen())
    except Exception:
        theirs = False
    with _lock:
        if _run.get("began") == mine:
            _run["theirs"] = theirs
    _refresh(force=True)
    if theirs:
        return
    saved = config.mutate_state(lambda state: state.pop("tv_brightness_saved", None))

    def up():
        if on_tv:
            try:
                on_tv()
            except Exception as e:
                print(f"wake: the TV did not come up: {e}")
        if saved is not None:
            try:
                firetv.brightness(saved)
            except Exception as e:
                print(f"wake: the TV kept its night brightness: {e}")
    worker = threading.Thread(target=up, daemon=True, name="wake-tv")
    with _lock:
        if _run.get("began") == mine:
            _run["tv_up"] = worker
    worker.start()


def _refresh(force: bool = False, now: float | None = None) -> None:
    """Send the morning screen again with fresh numbers. Its lease counts
    from the first time it went up, so a refresh never keeps it up longer."""
    from . import stage
    now = now or time.time()
    with _lock:
        if not _run or _run.get("state") not in ("ringing", "showing") or not _run.get("tv"):
            return
        if not force and now - _run.get("refreshed", 0.0) < REFRESH_S:
            return
        first = not _run.get("shown_at")
        if not first and (stage.state() or {}).get("kind") != "morning":
            return
        _run["refreshed"] = now
        if first:
            _run["shown_at"] = now
        ttl = max(60.0, SCREEN_MAX_S - (now - _run["shown_at"]))
        ringing = _run.get("state") == "ringing"
    stage.show("morning", payload(ringing, now), ttl=ttl)


def _step(now: float) -> dict | None:
    from . import stage
    with _lock:
        if now - _run.get("began", now) > 12 * 3600:
            _run.clear()                 # never one morning into the next
            return {"ended": "twelve hours"}
        state = _run.get("state")
        ring_at, rang = _run.get("ring_at", 0.0), _run.get("rang", 0.0)
        shown = bool(_run.get("shown_at"))
    if state == "sunrise":
        if now >= ring_at:
            _ring(now)
            return {"woke": True, "rang": True}
        return None
    kind = (stage.state() or {}).get("kind")
    if shown and kind != "morning":
        # A press lifted it, or something else took the screen.
        if state == "ringing":
            stop(why="the screen changed")
        _end()
        return {"ended": True}
    if state == "ringing" and now - rang > RING_MAX_S:
        stop(why="an hour of music")
        return {"stopped": "an hour of music"}
    _refresh(now=now)
    return None


def press(volume: bool = False) -> bool:
    """A press on the bedroom remote. True when it stopped the alarm: the
    press does nothing else then. A volume press stops only the music's
    rise, so he can turn it up or down."""
    with _lock:
        state = _run.get("state")
        if state not in ("sunrise", "ringing"):
            return False
        if volume:
            _run["ramp_stop"] = True
            return False
    stop()
    return True


def stop(why: str = "press") -> dict:
    """Stop the music and the sunrise; the morning screen stays. A stop
    during the sunrise puts the morning up now: he is awake to see it."""
    from . import spotify
    with _lock:
        was = _run.get("state")
        if was not in ("sunrise", "ringing"):
            return {"ok": True, "message": "Alarm off"}
        _run.update(state="showing", ramp_stop=True, stopped=time.time())
        mine, played, tv = _run["began"], _run.get("music"), _run.get("tv")
        _run["music"] = None
    print(f"wake: alarm off ({why})")
    _freeze_lights()
    if played:
        try:
            spotify.pause()
        except Exception as e:
            print(f"wake: the music did not stop: {e}")
    if was == "sunrise":
        state = config.read_state()
        wearing = dict(state.get("room_scenes") or {})
        wearing[config.DEFAULT_ROOM] = "morning"
        config.update_state(room_scenes=wearing, scene="morning",
                            last_manual_at=time.time())
        if on_ring:
            try:
                on_ring()
            except Exception:
                pass
        if tv:
            _screen(mine)
        else:
            _end()
    else:
        _refresh(force=True)
    return {"ok": True, "message": "Alarm off"}


def _end() -> None:
    with _lock:
        _run.clear()


def lift() -> bool:
    """The press after the alarm: the morning screen goes, and the press
    acts as normal. True when there was a morning screen to lift."""
    from . import stage
    if (stage.state() or {}).get("kind") != "morning":
        return False
    _end()
    return True


# ---------------------------------------------------------------- the Fire TV remote

def _remote_ago() -> float | None:
    """Seconds since the bedroom Fire TV last saw a person (its own remote),
    or None when it does not say."""
    from . import firetv
    out = firetv._adb("shell", "dumpsys power | grep mLastUserActivityTime=",
                      retry=False, timeout=6)
    found = re.search(r"mLastUserActivityTime=\d+ \((\d+) ms ago\)", out or "")
    return int(found.group(1)) / 1000.0 if found else None


def _watch_remote(mine: float, rang: float) -> None:
    watch_from = rang + REMOTE_AFTER_S
    while time.time() < watch_from:
        if not _live(mine, "ringing"):
            return
        time.sleep(1.0)
    while _live(mine, "ringing"):
        try:
            ago = _remote_ago()
        except Exception:
            ago = None
        if ago is not None and ago < time.time() - watch_from:
            stop(why="the Fire TV remote")
            return
        time.sleep(REMOTE_EVERY_S)


# ---------------------------------------------------------------- what it shows

def _sleep_line() -> str | None:
    from . import health
    got = health.sleep()
    hours = got.get("hours")
    if not got.get("logged") or not hours:
        return None
    whole = int(hours)
    minutes = round((hours - whole) * 60)
    if minutes == 60:
        whole, minutes = whole + 1, 0
    return f"Slept {whole} h {minutes:02d} m"


def _weather() -> dict | None:
    from . import weather
    got = weather.forecast(days=1)
    now, days = got.get("now") or {}, got.get("days") or []
    if "temp" not in now:
        return None
    out = {"now": now["temp"], "text": str(now.get("sky") or "").capitalize() or None}
    if days:
        out.update(high=days[0].get("high"), low=days[0].get("low"))
    return out


def _meetings(now: float) -> dict | None:
    from . import agenda
    got = agenda.agenda(now=now)
    if not got.get("calendars"):
        return None                      # no calendar links yet: no block
    rows = []
    for m in (got.get("today") or {}).get("meetings") or []:
        start = datetime.fromisoformat(m["start"])
        end = datetime.fromisoformat(m["end"])
        rows.append({"time": "All day" if m.get("all_day") else _short(start),
                     "end": "" if m.get("all_day") else _short(end),
                     "title": m.get("title") or "Busy", "video": m.get("video"),
                     "all_day": bool(m.get("all_day")),
                     "past": end.timestamp() <= now})
    return {"label": "Today", "rows": rows, "empty": "No meetings today",
            "stale": bool(got.get("stale"))}


def _dollars(amount: float, sign: bool = False) -> str:
    text = f"${abs(amount):,.0f}"
    if not sign:
        return text
    return ("+" if amount >= 0 else "−") + text


def _money() -> dict | None:
    """Chris, 2026-10-28: Schwab, Robinhood and Wells Fargo, each with its
    balance and the move since the close, on weekdays. The one place a
    dollar amount reaches a TV (CLAUDE.md, "A TV is a screen a guest can
    see")."""
    from . import finhub
    got = finhub.brokerages()
    if not got.get("ok"):
        return None
    pct = got.get("pct")
    return {"rows": [{"name": a["name"], "amount": _dollars(a["value"])}
                     for a in got["accounts"]],
            "total": _dollars(got["total"]),
            "change": _dollars(got["change"], sign=True),
            "pct": None if pct is None else ("+" if pct >= 0 else "−") + f"{abs(pct):.1f}%",
            "up": got["change"] >= 0}


def _part(fn, *args):
    try:
        return fn(*args)
    except Exception as e:
        print(f"wake: {getattr(fn, '__name__', fn)} gave nothing: {type(e).__name__}: {e}")
        return None


def payload(ringing: bool, now: float | None = None) -> dict:
    """What the morning screen says (the contract in design/WAKE_AND_SLEEP.md).
    Every part stands alone: one that fails is left out, never the screen."""
    now = now or time.time()
    t = datetime.fromtimestamp(now)
    greet = ("Good morning" if t.hour < 12 else
             "Good afternoon" if t.hour < 18 else "Good evening")
    with _lock:
        music = _run.get("music")
    return {"greeting": f"{greet}, Chris",
            "date": f"{t:%A}, {t:%B} {t.day}",
            "ringing": ringing,
            "sleep": _part(_sleep_line),
            "weather": _part(_weather),
            "music": music,
            "meetings": _part(_meetings, now),
            "money": _part(_money) if t.weekday() in WEEKDAYS else None}


# ---------------------------------------------------------------- Night

def night() -> dict:
    """Chris's Night (2026-10-28): "make a dedicated night mode, upgrade it
    from just a light, i hit it when i go to sleep". All at once: the lights
    off, the TV's app closed and the black frame at the dimmest (the Night
    look), and every speaker stopped."""
    from . import presets, spotify
    _end()
    out = presets.apply("night")

    def hush():
        try:
            spotify.pause()
        except Exception as e:
            print(f"wake: Night found no music to stop: {e}")
    threading.Thread(target=hush, daemon=True, name="night-hush").start()
    nxt = next_alarm()
    soon = nxt is not None and nxt.timestamp() - time.time() < 24 * 3600
    return {"ok": out.get("ok", True), "message": "Good night",
            "alarm": _short(nxt) if soon else None, "look": out}


# ---------------------------------------------------------------- the thread

def start() -> threading.Thread:
    def loop():
        while True:
            try:
                did = tick()
                if did:
                    print(f"wake: {did}")
            except Exception as e:
                print(f"wake: the tick failed: {type(e).__name__}: {e}")
            time.sleep(TICK_S)
    t = threading.Thread(target=loop, daemon=True, name="wake")
    t.start()
    return t
