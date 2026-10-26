"""The TV stage: one shared screen state, whatever Jarvis wants shown.

server.py owns this state, and it survives him: every change is written to
var/stage.json, so a deploy restart puts back the page Chris was reading
instead of wiping the screen to idle. The one stage page (web/os.html, the
built OS) long-polls GET /tv/state, repaints when the version moves, and
acks what it drew. Other processes (the MCP server, fast lanes) change the
state through POST /tv/show or show() directly.

Kinds: idle/os (the OS deck), face, text, cards, html (sandboxed fragment),
image, url, panel (the native browser), symbol, dashboard, black.
"""
from __future__ import annotations

import json
import threading
import time
import uuid

from . import config

_FLAG = config.APP_DIR / "var" / "speaking_until"
# ears.py stamps this while a conversation is open, so the TV can show that
# Jarvis is listening rather than leaving Chris guessing whether he woke.
_EARS = config.APP_DIR / "var" / "listening_until"

# Media verbs that leave something running, and the ones that stop it. Any
# other verb (a read of the video, captions, full screen, mute, a toggle the
# page has not answered yet) is a touch and no more.
_PLAYS = frozenset({"play", "resume", "unpause", "forward", "back", "seek",
                    "skip", "next", "previous", "restart"})
_STOPS = frozenset({"pause", "stop"})

_COND = threading.Condition()
# Marks have their own counter so the page can tell "a new doodle" from "the
# same doodle, seen again on the next poll".
_MARKS = {"id": 0}
# Same idea for anything done TO the page rather than shown on it. Scrolling
# is an event, not a state: "scrolled down" is not a thing the screen is, and
# publishing it as one would re-scroll on every reconnect.
_ACTS = {"id": 0, "epoch": uuid.uuid4().hex[:12]}
_STATE: dict = {"version": 1, "kind": "idle", "payload": {}, "at": time.time(),
                "expires_at": None, "held": False}
# What the page last confirmed drawing. See ack().
_ACK: dict = {}

_SAVE = config.APP_DIR / "var" / "stage.json"
# The six facts worth keeping. Marks and acts are events, not state: a
# restored scroll would re-scroll a page nobody touched.
_KEEP = ("version", "kind", "payload", "at", "expires_at", "held")


def _persist() -> None:
    """Called with _COND held. Best-effort: a screen that cannot be saved is
    still a screen, and the failure mode is only the old restart-wipe."""
    try:
        tmp = _SAVE.with_suffix(".tmp")
        tmp.write_text(json.dumps({k: _STATE.get(k) for k in _KEEP}))
        tmp.replace(_SAVE)
    except Exception:
        pass


def _restore() -> None:
    """Seed the state from the last run, so a deploy does not wipe the screen.

    The version continues rather than resetting to 1, which is what kept
    every long-polling client blocked for a full timeout after a restart:
    their `since` was higher than the newborn counter. Not in the dev
    profile: the tests and dev.sh want a fresh stage every run.
    """
    if config.ENV.get("JARVIS_PROFILE") == "dev":
        return
    try:
        saved = json.loads(_SAVE.read_text())
        if isinstance(saved, dict) and int(saved.get("version") or 0) > 0:
            _STATE.update(
                version=int(saved["version"]),
                kind=str(saved.get("kind") or "idle"),
                payload=saved.get("payload") or {},
                at=float(saved.get("at") or time.time()),
                expires_at=saved.get("expires_at"),
                held=bool(saved.get("held")))
    except Exception:
        pass


_restore()


def _snap() -> dict:
    out = dict(_STATE)
    try:
        out["speaking"] = time.time() < float(_FLAG.read_text())
    except Exception:
        out["speaking"] = False
    try:
        out["listening"] = time.time() < float(_EARS.read_text())
    except Exception:
        out["listening"] = False
    # The power switch rides the same poll as speaking and listening, and for
    # the same reason: the version-gated long-poll would otherwise show a
    # screen that is still awake up to 25 seconds after Chris switched him off.
    try:
        from . import standby
        out["power_on"] = standby.is_on()
    except Exception:
        out["power_on"] = True
    return out


def act(payload: dict | None = None) -> dict:
    """Do something to the page the panel is showing, without changing what
    it shows.

    Rides beside `kind` for the same reason `mark` does: scrolling a page must
    not replace the page, and the long-poll returns the whole snapshot every
    time, so the id is what stops one scroll firing on every wake.
    """
    with _COND:
        _ACTS["id"] += 1
        row = dict(payload or {}, id=_ACTS["id"], epoch=_ACTS["epoch"])
        _STATE["act"] = row
        # The last few, not only the last one. Two acts inside one poll used
        # to leave only the second: a key press followed by the pilot's bar
        # note was a key press the screen never saw, and the room waited six
        # seconds for an answer that was never coming. The page runs every
        # act with an id above the last one it ran.
        _STATE["acts"] = ((_STATE.get("acts") or []) + [row])[-12:]
        _STATE["version"] += 1
        _touch()
        # Starting something playing is not the same as touching the screen:
        # it is the last thing that will happen to it for the length of the
        # video. A pause is a touch, so it drops back to the ordinary clock.
        # Any other verb is left to `_touch`, which never shortens a lease.
        # The phone reads the video every four seconds (verb "status"), and
        # each read used to count as a pause: the hours an app holds were cut
        # to a minute, and the TV went home a minute after the phone looked
        # away (Chris, 2026-10-02: "the app tends to crash often").
        if row.get("do") == "media" and _STATE.get("expires_at") is not None:
            verb = str(row.get("verb") or "").lower()
            if verb in _PLAYS:
                _STATE["expires_at"] = time.time() + PLAYING_LEASE
            elif verb in _STOPS:
                _paused()
        _persist()
        _COND.notify_all()
        return _snap()


_POINT = {"n": 0}


def point(x: float, y: float) -> dict:
    """Where the remote's pointer is, as fractions of the screen.

    State, not an act. "The pointer is here" is a thing the screen is, so
    only the latest position matters: a screen that fell behind draws the
    newest one and never replays the ten before it. That is the difference
    between a pointer that glides and one that catches up in jumps. The
    counter `n` lets the appliance tell a new position from the same one
    seen again on the next poll. Not saved to disk: a pointer from before a
    restart means nothing.
    """
    with _COND:
        _POINT["n"] += 1
        _STATE["pointer"] = {"x": round(max(0.0, min(1.0, float(x))), 4),
                             "y": round(max(0.0, min(1.0, float(y))), 4),
                             "n": _POINT["n"], "at": time.time()}
        _STATE["version"] += 1
        _touch()
        _COND.notify_all()
        return _snap()


def _touch() -> None:
    """Push the current screen's lease back out to a full term.

    Caller holds _COND. The lease used to run from the moment the screen went
    up, so a page Chris was reading, scrolling and asking about died on the
    same clock as a page nobody had looked at since it opened. Idle is time
    since anyone last touched it, not time since it appeared.

    A touch never shortens a lease. An app opened from the launcher holds the
    screen for hours, because a film runs longer than the panel's minute.
    Every press of the remote inside it is a touch, and each one used to cut
    the hours back to a minute, so a video went home a minute after the last
    press (Chris, 2026-10-02). Only a pause gives the minute back, and only
    to a page nobody is holding (see `_paused`).
    """
    due = _STATE.get("expires_at")
    if due is None:
        return
    ttl = LEASE.get(_STATE.get("kind"), 300.0)
    if ttl:
        _STATE["expires_at"] = max(due, time.time() + ttl)


def _paused() -> None:
    """A video stopped. Caller holds _COND. A page the room opened by itself
    goes back to its idle clock. An app a person opened keeps its hours: he
    paused it, he did not leave."""
    if not _STATE.get("held"):
        _STATE["expires_at"] = time.time() + LEASE.get(_STATE.get("kind"), 300.0)


def video(playing: bool) -> dict:
    """What the page says its video is doing, read back after a press or a
    look. A toggle is a play or a pause and only the page knows which, so the
    lease follows the answer, never the request."""
    with _COND:
        if _STATE.get("expires_at") is not None:
            if playing:
                _STATE["expires_at"] = time.time() + PLAYING_LEASE
            else:
                _paused()
            _persist()
        return _snap()


def touch() -> dict:
    """Somebody is using this screen; start its idle clock again."""
    with _COND:
        _touch()
        _persist()
        return _snap()


# For a screen that is RUNNING rather than sitting there. The browser's idle
# clock counts time since anybody drove it, and nobody drives a video: it
# plays for ten minutes with nothing touched, so a one-minute lease collects
# it before the first chorus. Three hours covers a film and still means an
# abandoned browser goes away the same evening.
PLAYING_LEASE = 3 * 3600.0


def hold(seconds: float = PLAYING_LEASE) -> dict:
    """Give the screen a longer lease than its kind's default.

    Only for a thing Chris asked to run. A screen with no lease at all (home,
    the deck, a black frame he asked for) is left alone: those ARE home, and
    handing them an expiry would send home home.
    """
    with _COND:
        if _STATE.get("expires_at") is not None:
            _STATE["expires_at"] = time.time() + max(0.0, float(seconds))
            # A person is behind this screen, so a pause does not take its
            # hours away (see `_paused`).
            _STATE["held"] = True
            _persist()
        return _snap()


def busy() -> bool:
    """True while the room is mid-conversation with the screen.

    The sweeper asks before it collects an expired lease. Sending the screen
    home under a question Chris is halfway through asking is worse than
    leaving the circle up a minute longer than the lease said.
    """
    snap = _snap()
    return bool(snap.get("speaking") or snap.get("listening"))


def mark(payload: dict | None = None) -> dict:
    """Draw on top of the screen without changing what the screen is showing.

    A doodle is an event, not a state. Circling a link must not replace the
    page the link is on, so this rides alongside `kind` rather than becoming
    one. The id is what the page dedupes on: the long-poll returns the whole
    snapshot every time, and a mark must fire once, not on every wake.
    """
    with _COND:
        _MARKS["id"] += 1
        _STATE["mark"] = dict(payload or {}, id=_MARKS["id"])
        _STATE["version"] += 1
        _persist()
        _COND.notify_all()
        return _snap()


# How long each kind holds the screen before the room goes home, in seconds.
# Nothing Burse puts up is permanent: he can open a page and never think about
# it again, and without a lease that page is still there at three in the
# morning. None means it holds until something replaces it, which is only
# right for states that ARE home, and for a black screen Chris asked for.
LEASE = {
    "answer": 600.0, "text": 120.0, "image": 180.0, "html": 180.0, "dashboard": 180.0,
    "url": 300.0, "cards": 600.0, "symbol": 60.0, "echo": 30.0,
    # The browser. Chris, 2026-09-08: "get rid of the browser if it is idle
    # for more than one minute." It was fifteen, which is how a page opened
    # to answer one question stayed up through the evening. A minute is only
    # short if the clock is wrong, and it is not: `_touch` restamps on every
    # scroll, click, type and read (see `act`), so this counts time since
    # anybody last drove it, and the sweeper will not collect it while the
    # room is talking to it or while the pilot has a job in flight.
    "panel": 60.0,
    # The wake screen has a lease now. It never used to: /tv/pop shows "os",
    # the circle owns the frame, and the room's own deck was gone until
    # something else replaced it -- which, if Chris only ever asked a
    # question, was nothing, so the circle sat on the television for hours.
    # Chris, 2026-09-02: "if it's idle, the screen should always go back to
    # the home after idle." Two minutes of a quiet room is idle. The lease is
    # restamped by every wake, and the sweeper will not collect a screen
    # while anybody is talking to it.
    "os": 120.0,
    "idle": None, "face": None, "black": None,
}


def _plain(payload: dict | None) -> dict | None:
    """Apply the house style to every string the screen will render.

    Walks the payload rather than naming fields, because the kinds carry text
    under different keys (title, text, headline, body, label) and a new kind
    would otherwise quietly opt out of the rule. Skips anything that looks like
    a URL or markup, where a dash is structural rather than punctuation.
    """
    from . import style

    def walk(node):
        if isinstance(node, str):
            if node.startswith(("http://", "https://", "<", "data:")):
                return node
            return style.plain(node)
        if isinstance(node, dict):
            return {k: walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(payload) if payload else payload


# Called just before an open app (a panel) is closed or replaced, while the
# page is still on screen, with nothing held: server.py saves the page and
# its second here (_before_close), so every close passes one spot, whoever
# asked for it. None until server.py sets it.
on_close = None


def _closing(kind: str, payload: dict | None) -> None:
    if on_close is None:
        return
    with _COND:
        was_kind = _STATE.get("kind")
        was_src = (_STATE.get("payload") or {}).get("src")
    if was_kind != "panel" or (kind == "panel" and (payload or {}).get("src") == was_src):
        return
    try:
        on_close()
    except Exception:
        pass                   # never the reason the screen does not change


def show(kind: str, payload: dict | None = None,
         ttl: float | None = -1.0) -> dict:
    """Put something on the screen, with a lease on it.

    ttl of -1 means "use the default for this kind". None means it holds until
    something replaces it. Anything else is seconds.
    """
    if ttl == -1.0:
        ttl = LEASE.get(kind, 300.0)
    payload = _plain(payload)
    _closing(kind, payload)
    # A deck the room painted itself IS home, so it never expires into home.
    if kind == "cards" and (payload or {}).get("ambient"):
        ttl = None
    with _COND:
        _STATE.update(version=_STATE["version"] + 1, kind=kind,
                      payload=payload or {}, at=time.time(),
                      expires_at=(time.time() + ttl) if ttl else None,
                      held=False)
        _persist()
        _COND.notify_all()
        return _snap()


# Where a panel sits. Everything else in its payload is what it shows.
_PLACE = ("size", "at", "x", "y", "w", "h")


def move(place: dict) -> dict | None:
    """Put the open panel somewhere else, and change nothing else about it.

    A move used to be a second `show` of the address the panel opened on,
    and that was two faults (the bedroom TV, 2026-10-04: Full screen on an
    HBO Max title page went back to HBO Max's Home, and the app closed a
    minute later). `show` starts the panel's one-minute clock and drops
    `held`, so an app with three hours left had sixty seconds. And `show`
    moves `at`, which is how the page knows an address was asked for again,
    so the app loaded the first address over the page the person had
    clicked to.

    So the address and `at` stay, because nobody asked for a page. `held`
    stays. The lease stays too: a move is a touch, which never shortens one.
    The new place replaces the old one whole, so a panel that filled the
    screen by its own numbers (x, y, w, h) can go back to a named size.
    None when no panel is open.
    """
    with _COND:
        if _STATE.get("kind") != "panel":
            return None
        shows = {k: v for k, v in (_STATE.get("payload") or {}).items()
                 if k not in _PLACE}
        _STATE["payload"] = dict(shows, **{k: place[k] for k in _PLACE if k in place})
        _STATE["version"] += 1
        _touch()
        _persist()
        _COND.notify_all()
        return _snap()


def expired(now: float | None = None) -> bool:
    """True when the current screen has outlived its lease."""
    with _COND:
        due = _STATE.get("expires_at")
        return bool(due) and (now or time.time()) >= due


def ack(payload: dict | None = None) -> dict:
    """What the page says it actually drew.

    Every signal upstream of this reports intent. The appliance's report
    proves the window and the panel exist; only the page knows whether the
    named screen rendered, so it posts back every version it commits and
    /tv/report compares. Without this, "Systems is up" was a belief.
    """
    p = payload or {}
    with _COND:
        try:
            # Frames per second, counted by the page itself. Everything else
            # here is about WHAT was drawn; this is whether drawing is
            # happening at all, which is the question a frozen screen asks and
            # nothing outside the page can answer.
            fps = max(0, min(240, int(p.get("fps") or 0)))
        except (TypeError, ValueError):
            fps = 0
        _ACK.update(version=int(p.get("version") or 0),
                    kind=str(p.get("kind") or "")[:24],
                    screen=str(p.get("screen") or "")[:40],
                    ok=bool(p.get("ok", True)),
                    why=str(p.get("why") or "")[:200],
                    fps=fps,
                    # Which card of a deck is up right now, in the page's own
                    # words. The server knows the deck; only the page knows
                    # which card it is on, so "what's that?" reads this.
                    about=str(p.get("about") or "")[:240],
                    # And where that card came from, when it came from
                    # somewhere. Chris, 2026-09-02: he asks for the story
                    # behind the headline on the screen and expects the
                    # article to open. He was describing the headline back to
                    # a model that had only ever been handed the headline, so
                    # the best it could do was search for it. This is the
                    # real address of the thing he is looking at.
                    source=str(p.get("source") or "")[:400],
                    answer_id=str(p.get("answer_id") or "")[:64],
                    t=time.time())
    return {"ok": True}


def last_ack() -> dict:
    with _COND:
        return dict(_ACK)


def state() -> dict:
    with _COND:
        return _snap()


def summary(now: float | None = None) -> dict:
    """What the screen is doing, in words a model can read back.

    Built for "what are you doing?": the answer comes from the stage's own
    record (what kind is up, and the last drawing with the `because` written
    when it was drawn), never from the model remembering what it meant.
    A drawing older than its hold is reported as gone, with its age, so a
    three-hour-old drawing is never described as on the screen."""
    now = now or time.time()
    with _COND:
        st = dict(_STATE)
    out = {"showing": st.get("kind", "idle"),
           "for_s": int(max(0.0, now - float(st.get("at") or now)))}
    payload = st.get("payload") or {}
    if st.get("kind") == "cards" and payload.get("ambient"):
        # The room's own resting deck, not an answer he asked for. Callers
        # that must not draw over his reading need the difference.
        out["ambient"] = True
    if st.get("kind") in ("cards", "text", "image"):
        # The card the page says it is on right now, if the page is current;
        # otherwise the deck as a whole, so the brain still knows the subject.
        ack = dict(_ACK)
        if (ack.get("version") == st.get("version") and ack.get("about")
                and now - float(ack.get("t") or 0) < 60):
            out["on_screen"] = ack["about"]
            if ack.get("source"):
                # The page Chris is looking at a card of. "Pull that up"
                # opens this, instead of guessing at a search.
                out["on_screen_url"] = ack["source"]
        else:
            cards = payload.get("cards") or []
            abouts = [c.get("about") or c.get("headline") for c in cards if isinstance(c, dict)]
            if abouts:
                out["deck"] = [str(a)[:120] for a in abouts if a][:14]
            elif payload.get("title") or payload.get("body"):
                out["on_screen"] = f"{payload.get('title') or ''}: {payload.get('body') or ''}"[:240]
    if st.get("kind") == "panel":
        # A browser is up. Say which page at the least, and when the room's
        # server is in this process (it registers `panel_summary`), what is
        # on it: the page's kind and the first things a person would count,
        # numbered as stage_pick counts them. `showing: panel` alone left the
        # brain describing a screen it could not see.
        src = str(payload.get("src") or "")
        if src:
            out["on_screen_url"] = src
        hook = globals().get("panel_summary")
        if callable(hook):
            try:
                out.update(hook(now) or {})
            except Exception:
                pass
    m = st.get("mark") or {}
    if m.get("objects") or m.get("strokes"):
        age = max(0.0, now - float(m.get("at") or now))
        up = age < float(m.get("hold") or 0)
        out["drawing"] = {"about": m.get("about", ""),
                          "because": m.get("because", ""),
                          "ago_s": int(age),
                          "still_up": up}
        # And it goes in `on_screen` too, because it IS on the screen.
        #
        # Chris, 2026-09-08: asked what he was doodling, Jarvis did not know.
        # Everything needed was already here and in the tool description, and
        # it still did not work, because `on_screen` is the field the prompt
        # calls "the thing on the screen" and the drawing was in a key beside
        # it. Over the bare circle there was no `on_screen` at all, so a
        # doodle he had just drawn read as an empty screen.
        #
        # One fact, one field. Every reader that already asks what is on the
        # screen -- the brain, the phone, the exam -- gets the drawing for
        # free, and none of them had to be taught a second key.
        if up and m.get("about"):
            out["on_screen"] = (f"{out['on_screen']}, with {m['about']} drawn "
                                "over it") if out.get("on_screen") else m["about"]
    return out


# When the TV page last asked for the state. It asks at least every 30 s, so
# an older time means no screen is there to answer an act (a test, or the
# app is down), and a caller can skip a read that would only time out.
_POLLED = {"t": 0.0}


def page_seen(within: float = 60.0) -> bool:
    return time.time() - _POLLED["t"] <= within


def wait(since: int, timeout: float = 0.0) -> dict:
    """Return the state, holding up to timeout seconds for a version > since.
    This is the long-poll the TV page sits on."""
    deadline = time.time() + max(0.0, min(timeout, 30.0))
    _POLLED["t"] = time.time()
    with _COND:
        while _STATE["version"] <= since:
            left = deadline - time.time()
            if left <= 0:
                break
            _COND.wait(left)
        return _snap()
