#!/usr/bin/env python3
"""The phone remote against the real chain, on this machine.

tools/remote_preview.py pretends the TV, and that was not enough. On
2026-10-02 the bedroom's phone showed the playback buttons over every menu,
and the fault sat in the one step a pretend TV skips: server.py threw away
most of the TV's answer. This tool runs the real pieces instead:

  the room server    server.py in the dev profile, so no light, TV or
                     speaker is real
  the TV app         BurseStage in a window, with no microphone
  three test pages   a menu with a small looping trailer, a film, and a page
                     of tiles. They open in the TV app's own browser. The
                     film is a silent ten-minute video made with ffmpeg, so
                     nothing plays out loud. "YouTube" on the phone opens the
                     test menu. "HBO Max" opens the tiles, which move their
                     own highlight with the arrow keys the way HBO Max does:
                     only once something on the page is selected, and the
                     first thing Tab selects is a "Skip to Main Content" link.
                     The real YouTube, TikTok and Instagram are the job of
                     tools/streaming_qa.py.
  the phone          its own API (/tvos/api/actions), and with --phone the
                     phone page itself, tapped by tools/remote_rpa.mjs

    tools/remote_real.py             the checks, then it closes everything
    tools/remote_real.py --phone     the checks, then the robot taps the page
    tools/remote_real.py --stay      leave it running, to try by hand

It needs a built TV app (swift build -c release --package-path BurseStage, or
--stage PATH) and ffmpeg. Its window sits under the desktop picture, with no
sound, so nothing shows on this Mac (--show puts it on the screen). It exits 1
when a check fails, and 2 when this machine cannot run it.

The intercom checks are the one part that is heard: the chime's two notes and
a very quiet tone play on this Mac, because whether the TV app's page may
play sound with nobody tapping it is the thing being checked.
"""
from __future__ import annotations

import argparse
import json
import re
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

MENU = """<!doctype html><meta charset="utf-8"><title>Test menu</title>
<style>html,body{margin:0;height:100%;background:#101418;color:#fff;font:28px system-ui}
a{position:fixed;inset:0;display:grid;place-items:center;color:#fff;text-decoration:none}
video{position:fixed;top:24px;left:24px;width:22%;border-radius:12px}</style>
<video src="trailer.mp4" autoplay muted loop playsinline></video>
<a href="film.html">The test menu. A click anywhere plays the film.</a>
"""
FILM = """<!doctype html><meta charset="utf-8"><title>The test film</title>
<style>html,body{margin:0;height:100%;background:#000}
#box{position:absolute;left:5%;top:5%;width:80%;height:80%}
video{width:100%;height:100%;background:#000}</style>
<div id="box"><video id="film" src="film.mp4" autoplay playsinline>
<track kind="captions" srclang="en" label="English" src="captions.vtt"></video></div>
<script>try{navigator.mediaSession.metadata=new MediaMetadata({title:'The test film',artist:'Jarvis'})}catch(e){}</script>
<script type="application/ld+json">{"@type":"TVEpisode","name":"The test film","episodeNumber":3,
"partOfSeason":{"seasonNumber":2},"partOfSeries":{"name":"The test show"}}</script>
"""
# The film with an ad's Skip button that takes only a real click, the way
# YouTube's does (2026-10-25: a script's click left the ad playing in 23 of
# 27 Skip presses). A script click leaves it; a trusted one takes it away.
ADFILM = FILM.replace("</div>", """</div>
<button id="skipad" style="position:absolute;right:40px;bottom:120px;font:20px system-ui;padding:10px 18px">Skip ad</button>
<script>document.getElementById('skipad').addEventListener('click',function(e){
if(e.isTrusted)this.remove();else document.title='script click ignored';});</script>""", 1)
# A page that moves its own highlight with the arrow keys, the way HBO Max
# does (seen on the bedroom TV, 2026-10-03). With nothing selected the arrows
# do nothing. The first thing Tab selects is a "Skip to Main Content" link.
# From it, Down goes to the menu button, Down again to the banner, and Down
# again to the first tile; then the arrows go tile to tile. OK on the skip
# link selects <main>, which is a place and not a thing to press, and a Tab
# from there selects the banner. A Tab that should not have gone in shows,
# because Tab also steps to the next thing.
# The page writes what it has selected into #says after every key and click.
TILES = """<!doctype html><meta charset="utf-8"><title>Test tiles</title>
<style>html,body{margin:0;height:100%;background:#0b0c10;color:#fff;font:22px system-ui}
#skip{position:absolute;left:8px;top:4px;font-size:13px;color:#fff;height:auto;background:none;display:inline}
#menu{position:absolute;left:40px;top:28px;font:inherit}
main{position:absolute;left:40px;top:80px;width:762px;height:298px;outline:none}
#banner{height:50px;margin-bottom:14px}
#grid{display:grid;grid-template-columns:repeat(4,180px);gap:14px}
a{display:grid;place-items:center;height:110px;background:#263042;color:#fff;text-decoration:none;border-radius:10px}
a:focus,button:focus{outline:5px solid #fff}</style>
<a id="skip" href="#main">Skip to Main Content</a>
<button id="menu">Menu</button>
<main id="main" tabindex="-1"><a id="banner" href="#b">Banner</a><div id="grid"></div></main>
<p id="says" style="position:absolute;left:40px;bottom:20px;margin:0;opacity:.5"></p>
<script>
const $=id=>document.getElementById(id),grid=$('grid'),main=$('main');
for(let i=1;i<=8;i++){const a=document.createElement('a');a.href='#t'+i;a.textContent='Tile '+i;grid.append(a);}
const tiles=[...grid.children];
$('skip').addEventListener('click',e=>{e.preventDefault();main.focus();});
addEventListener('keydown',e=>{
  const step={ArrowLeft:-1,ArrowRight:1,ArrowUp:-4,ArrowDown:4}[e.key];
  if(!step) return;
  const on=document.activeElement,go=to=>{to.focus();e.preventDefault();};
  if(on.id==='skip'){if(e.key==='ArrowDown') go($('menu'));return;}
  if(on.id==='menu'){if(e.key==='ArrowDown') go($('banner'));return;}
  if(on.id==='banner'){if(e.key==='ArrowDown') go(tiles[0]);return;}
  const i=tiles.indexOf(on);
  if(i<0) return;
  const next=tiles[i+step];
  if(next) go(next);else if(e.key==='ArrowUp') go($('banner'));
});
const says=$('says');
const tell=()=>setTimeout(()=>{const on=document.activeElement;says.textContent=!on || on===document.body?'nothing':on===main?'main':on.textContent;},0);
addEventListener('keydown',tell);addEventListener('keyup',tell);addEventListener('mousedown',tell);addEventListener('mouseup',tell);tell();
</script>
"""
# A long page with a list of its own at the side, for the wheel. It counts
# what it is sent: the wheel events, the times the page moved, the largest
# single wheel event, where the page and the list are, and how tall the
# screen is. The size of a jump is read off the wheel events and not off the
# page's moves: a page in a window behind other windows is told of its moves
# late and several at a time, though the picture moved each frame.
LONG = """<!doctype html><meta charset="utf-8"><title>Test long page</title>
<style>html,body{margin:0;background:#101418;color:#fff;font:24px system-ui}
#list{position:fixed;left:0;top:0;width:30%;height:100%;overflow:auto;background:#1c2530}
#list div{height:4000px}main{display:block;margin-left:34%;height:12000px}
#says{position:fixed;right:20px;top:20px;margin:0}</style>
<div id="list"><div>A list of its own</div></div><main>A long page</main><p id="says"></p>
<script>
let wheels=0,steps=0,big=0;
const says=document.getElementById('says'),list=document.getElementById('list');
const tell=()=>{says.textContent=[wheels,steps,Math.round(big),Math.round(scrollY),Math.round(list.scrollTop),innerHeight].join(' ');};
addEventListener('wheel',e=>{wheels++;big=Math.max(big,Math.abs(e.deltaY));tell();},{passive:true,capture:true});
addEventListener('scroll',()=>{steps++;tell();},{passive:true});
list.addEventListener('scroll',tell,{passive:true});tell();
</script>
"""
CAPTIONS = "WEBVTT\n\n00:00.000 --> 10:00.000\nThe test film\n"
KINDS = {".html": "text/html; charset=utf-8", ".mp4": "video/mp4", ".vtt": "text/vtt"}

failed = 0


def ok(good: bool, what: str, extra: object = "") -> bool:
    global failed
    if not good:
        failed += 1
    print(f"{'ok  ' if good else 'FAIL'}  {what}" + (f"  ({extra})" if extra != "" else ""), flush=True)
    return bool(good)


def make_site(folder: Path) -> None:
    """The two pages and their videos. No sound track, so nothing is heard."""
    def clip(name: str, seconds: int, look: str) -> None:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        f"testsrc=size=320x180:rate=5,{look}", "-t", str(seconds),
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                        "-g", "10", "-movflags", "+faststart", str(folder / name)], check=True)
    clip("film.mp4", 600, "null")
    clip("trailer.mp4", 20, "hue=s=0")
    (folder / "menu.html").write_text(MENU)
    (folder / "film.html").write_text(FILM)
    (folder / "adfilm.html").write_text(ADFILM)
    (folder / "tiles.html").write_text(TILES)
    (folder / "long.html").write_text(LONG)
    (folder / "captions.vtt").write_text(CAPTIONS)


def site_handler(folder: Path, facts: dict):
    class Site(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:
            pass

        def do_GET(self) -> None:
            if self.path in facts:
                # A fact about the pretend TV, for the robot (see /keys below).
                data = json.dumps(facts[self.path]()).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            f = folder / (self.path.split("?")[0].lstrip("/") or "menu.html")
            if not f.is_file() or f.parent != folder:
                return self.send_error(404)
            data = f.read_bytes()
            start, end = 0, len(data) - 1
            asked = self.headers.get("Range", "")
            # WebKit plays an mp4 only from a server that answers byte ranges.
            if asked.startswith("bytes="):
                a, _, b = asked[6:].partition("-")
                if a:
                    start, end = int(a), min(end, int(b)) if b else end
                else:
                    start = max(0, len(data) - int(b))
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
            else:
                self.send_response(200)
            self.send_header("Content-Type", KINDS.get(f.suffix, "application/octet-stream"))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            self.end_headers()
            try:
                self.wfile.write(data[start:end + 1])
            except (BrokenPipeError, ConnectionResetError):
                pass
    return Site


def find_stage(given: str | None) -> Path | None:
    places = [given, os.environ.get("BURSE_STAGE_BIN"),
              ROOT / "BurseStage/.build/release/BurseStage",
              ROOT / "BurseStage/.build/arm64-apple-macosx/release/BurseStage",
              ROOT / "BurseStage/BurseStage.app/Contents/MacOS/BurseStage"]
    for p in places:
        if p and Path(p).is_file():
            return Path(p)
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=18151)
    ap.add_argument("--stage", help="the built TV app (the BurseStage program)")
    ap.add_argument("--size", default="1536x864", help="the TV app's window; 1536x864 is what a page sees on the TV")
    ap.add_argument("--phone", action="store_true", help="then tap the phone page with tools/remote_rpa.mjs")
    ap.add_argument("--shots", help="a folder for pictures of the TV app and of the phone")
    ap.add_argument("--show", action="store_true", help="put the TV app's window on this screen; it runs under the desktop picture otherwise")
    ap.add_argument("--stay", action="store_true", help="leave everything running until Ctrl-C")
    args = ap.parse_args()

    binary = find_stage(args.stage)
    if binary is None:
        print("No built TV app. Run: swift build -c release --package-path BurseStage", file=sys.stderr)
        return 2
    if not shutil.which("ffmpeg"):
        print("ffmpeg is missing.", file=sys.stderr)
        return 2

    tmp = Path(tempfile.mkdtemp(prefix="jarvis-real-"))
    site_dir = tmp / "site"
    site_dir.mkdir()
    make_site(site_dir)
    facts: dict = {}
    site = ThreadingHTTPServer(("127.0.0.1", args.port + 1), site_handler(site_dir, facts))
    threading.Thread(target=site.serve_forever, daemon=True).start()
    site_url = f"http://127.0.0.1:{args.port + 1}"

    # The room, in the dev profile: every light, the TV and the speaker are
    # pretend. Only the stage and the TV app's browser are real.
    from tests import support  # noqa: F401
    from homectl import config
    config.ENV["HOMECTL_PORT"] = str(args.port)
    import server
    from homectl import devmode, stage, tvos
    # The volume keys the pretend TV has had. Presses over the Wi-Fi line make
    # no request the robot can see, so it counts them where they land.
    facts["/keys"] = lambda: {"volume_up": sum(
        1 for e in list(devmode._EVENTS) if e.get("key") == "KEYCODE_VOLUME_UP"),
        "volume": devmode._TV["volume"]}
    # A token of its own, made now and gone when this ends: the room's real
    # one never rides in this test's addresses.
    server.TOKEN = secrets.token_urlsafe(18)
    room = server.QuietHTTPServer(("127.0.0.1", args.port), server.Handler)
    threading.Thread(target=room.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{args.port}"
    tvos.BY_ID["youtube"]["url"] = site_url + "/menu.html"      # "YouTube" is the test menu
    # "HBO Max" is the page of tiles. It is on another name for this machine,
    # so the room tells the two test apps apart by their address.
    tvos.BY_ID["hbo"]["url"] = f"http://localhost:{args.port + 1}/tiles.html"
    server._tvos().recent = tvos.Recent(tmp / "recent.json")
    stage.show("idle")
    # As server.main() does: every close saves the page and its second.
    stage.on_close = server._before_close

    log = open(tmp / "stage.log", "w")
    app = subprocess.Popen([str(binary)], stdout=log, stderr=subprocess.STDOUT, env=dict(
        os.environ, BURSE_STAGE_URL=base + "/stage", BURSE_MIC="0", BURSE_ROOM="0",
        BURSE_WINDOW=args.size, BURSE_SHOT_S="0", BURSE_REPORT_DIR=str(tmp),
        BURSE_HIDDEN="0" if args.show else "1"))

    def call(path: str, body: dict | None = None) -> dict:
        req = urllib.request.Request(
            base + path, data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "X-Jarvis-Remote": "1",
                     "Authorization": "Bearer " + server.TOKEN})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())

    def tv_picture(name: str) -> None:
        """What the TV app shows now, saved as a picture (with --shots)."""
        if not args.shots:
            return
        req = urllib.request.Request(base + "/tvos/api/shot",
                                     headers={"Authorization": "Bearer " + server.TOKEN})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                Path(args.shots).mkdir(parents=True, exist_ok=True)
                (Path(args.shots) / f"tv-{name}.jpg").write_bytes(r.read())
        except Exception as e:
            print(f"      (no picture of the TV: {e})")

    def press(*actions: dict) -> dict:
        return call("/tvos/api/actions", {"actions": list(actions)})

    def video() -> dict | None:
        return press({"type": "media", "verb": "status"}).get("media")

    def selected() -> str:
        """The words on what the page of tiles has selected, "" for nothing,
        as the page itself says it."""
        got = server._act({"do": "dom", "selector": "#says"})
        said = ((got.get("dom") or [{}])[0].get("text") or "") if got.get("ok") else "?"
        return "" if said == "nothing" else said
    # For the robot, which taps the phone's arrows and looks at the TV.
    facts["/selected"] = lambda: {"text": selected()}

    def until(test, seconds: float = 12.0, every: float = 0.25):
        deadline = time.time() + seconds
        while time.time() < deadline:
            got = test()
            if got:
                return got
            time.sleep(every)
        return None

    def hours() -> float:
        due = stage.state().get("expires_at")
        return (due - time.time()) / 3600 if due else -1.0

    def video_share() -> float:
        """How much of the TV the film covers, 0 to 1, read off the page."""
        got = server._act({"do": "dom", "selector": "video#film"})
        box = ((got.get("dom") or [{}])[0].get("box") or {})
        return round(float(box.get("w") or 0) * float(box.get("h") or 0), 2)

    try:
        print(f"== the real chain: the room at {base}, the TV app in a {args.size} window")
        ok(until(lambda: stage._ACK.get("screen") == "launcher", 25), "the TV app drew the home screen",
           stage._ACK.get("screen") or "no word from the TV app")

        # --- a menu is not a video
        got = press({"type": "launch", "service": "youtube"})
        ok(got.get("ok") is not False, "the app opens", got.get("message") or got.get("error"))
        ok(until(lambda: (call("/tvos/api/status").get("title") or "") == "Test menu"),
           "the TV app loaded the menu", call("/tvos/api/status").get("title"))
        ok(hours() > 2.5, "an app a person opened has hours", f"{hours():.2f} h")
        reads = []
        for _ in range(4):
            reads.append(video())
            time.sleep(0.8)
        ok(all(r is None for r in reads), "a menu with a looping trailer shows no playback buttons",
           "the phone was told a video is on" if any(reads) else "")
        tv_picture("1-menu")

        # --- a click starts the film
        got = press({"type": "click"})
        row = until(video)
        ok(bool(row), "a click on the menu starts the film, and the phone hears it")
        # The pad shows what a click landed on (server.py _tvos_click_at).
        ok("test menu" in str(got.get("hit") or ""), "and the click says what it hit", repr(got.get("hit")))
        row = row or {}
        ok(row.get("title") == "The test film · Jarvis", "the title reaches the phone", row.get("title"))
        ok(row.get("episode") == {"show": "The test show", "season": 2, "number": 3, "name": "The test film"},
           "and which episode it is", row.get("episode"))
        ok(abs((row.get("length") or 0) - 600) <= 2 and row.get("paused") is False,
           "its length and that it plays", f"{row.get('length')} s, paused {row.get('paused')}")
        ok(row.get("captions") is False and row.get("fullscreen") is False,
           "captions are there and off, and it is not full screen",
           f"captions {row.get('captions')}, full screen {row.get('fullscreen')}")

        # --- video sync: the strip behind the TV copies the film
        # (homectl/videosync.py). The TV app reads the film in its own page
        # with tvos/videosync.js, and the pretend strip gets the frames.
        from homectl import firetv, strip as strip_mod, videosync
        was_tv = dict(devmode._TV)
        devmode._TV.update(power=True, input=firetv.MINI_HW)    # the TV is on, and shows the Mini
        videosync._seen.clear()
        videosync.FILE = tmp / "videosync.json"
        got = call("/videosync", {"room": "bedroom", "on": True})
        ok(got.get("on") is True, "Video sync turns on from the phone", got)
        ran = until(lambda: strip_mod.SYNC.status()["running"] and strip_mod.SYNC.status()["frames"] >= 20, 15)
        ok(bool(ran), "the TV app reads the film and the strip streams it", strip_mod.SYNC.status())
        cols = strip_mod.SYNC.last_frame.get("RGBIC TV Backlight") or []
        ok(len(cols) == 12 and len(set(cols)) >= 4, "each piece of the strip wears its own part of the film",
           [("%02x%02x%02x" % c) for c in cols])
        ok(call("/videosync?room=bedroom").get("state") == "playing", "the phone hears that a film is copied")
        try:
            read = json.loads((tmp / "status.json").read_text()).get("videosync") or {}
            print(f"      (a read costs the page {read.get('ms')} ms; {read.get('sent')} frames sent)")
        except (OSError, ValueError):
            pass
        call("/videosync", {"room": "bedroom", "on": False})
        ok(until(lambda: not strip_mod.SYNC.status()["running"], 5) is not None, "off gives the strip back at once")
        devmode._TV.clear()
        devmode._TV.update(was_tv)

        # --- a move is only a move (2026-10-04: Full screen on an HBO Max
        # title went back to HBO Max's Home, and the app closed a minute on).
        # The film is one click past the address the app opened on, so a move
        # that loads that address again shows the menu.
        def left_the_film() -> bool:
            """Asked of the TV app's page now. The room's last read of the
            page can be from before the click."""
            return not server._act({"do": "dom", "selector": "video#film"}).get("dom")

        def still_playing(since: float) -> tuple[bool, str]:
            gone = until(left_the_film, 4)              # a load of the menu lands inside this
            at = (video() or {}).get("at")
            return (gone is None and at is not None and at > since,
                    "the menu is back" if gone else f"at {since} s, then {at} s")

        def panel_width() -> int:
            """How wide the TV app says its panel is, as it measured it."""
            try:
                row = json.loads((tmp / "status.json").read_text()).get("panel") or {}
            except (OSError, ValueError):
                return 0
            return int((row.get("frame") or {}).get("w") or 0)

        whole = until(panel_width, 4) or 0
        seen = (video() or {}).get("at") or 0
        server._watch_on_panel("fullscreen", "", {})        # the voice's "full screen"
        ok(until(lambda: 0 < panel_width() < whole, 4) is not None, "the voice's full screen moves the app",
           f"{whole} wide, then {panel_width()}")
        good, saw = still_playing(seen)
        ok(good, "and the film the person clicked to plays on", saw)
        ok(hours() > 2.5, "with its hours", f"{hours():.2f} h")
        seen = (video() or {}).get("at") or 0
        call("/tv/show", dict(server._tvos_fill_body(), kind="move"))    # the whole screen again
        ok(until(lambda: panel_width() == whole, 4) is not None, "a second move puts it back",
           f"{panel_width()} wide of {whole}")
        good, saw = still_playing(seen)
        ok(good, "and leaves the film playing too", saw)
        ok(hours() > 2.5, "and its hours", f"{hours():.2f} h")

        # --- nothing the phone does closes the app
        for _ in range(6):
            video()
            time.sleep(0.4)
        ok(hours() > 2.5, "six looks at the video leave the app its hours", f"{hours():.2f} h")
        got = press({"type": "media", "verb": "toggle"})
        ok((got.get("media") or {}).get("paused") is True, "Pause pauses it")
        ok(hours() > 2.5, "a paused film keeps the app open", f"{hours():.2f} h")
        a = (video() or {}).get("at")
        time.sleep(1.5)
        b = (video() or {}).get("at")
        ok(a is not None and a >= 1 and a == b, "and it stays where it was paused", f"{a} s then {b} s")
        got = press({"type": "media", "verb": "toggle"})
        ok((got.get("media") or {}).get("paused") is False, "Play starts it again")

        # --- the bar, the captions, full screen
        got = press({"type": "media", "verb": "seek", "to": 300})
        at = (got.get("media") or {}).get("at") or 0
        ok(abs(at - 300) <= 3, "a jump on the bar lands there", f"at {at} s")
        got = press({"type": "media", "verb": "captions"})
        ok(got.get("message") == "Captions on" and (got.get("media") or {}).get("captions") is True,
           "Captions turn on", got.get("message"))
        got = press({"type": "media", "verb": "captions"})
        ok((got.get("media") or {}).get("captions") is False, "and off")
        small = video_share()
        tv_picture("2-film")
        got = press({"type": "key", "key": "fullscreen"})
        row = video() or {}
        big = video_share()
        ok(got.get("message") == "Full screen" and row.get("fullscreen") is True,
           "the pad's Full screen button fills the screen with the video", got.get("message"))
        ok(0 < small < 0.9 and big >= 0.99, "the film covers the whole TV",
           f"{small:.0%} of the screen, then {big:.0%}")
        tv_picture("3-film-full-screen")
        got = press({"type": "key", "key": "fullscreen"})
        ok(got.get("message") == "Full screen off" and (video() or {}).get("fullscreen") is False
           and video_share() == small, "a second press takes it back", got.get("message"))
        got = press({"type": "media", "verb": "fullscreen"})
        ok((got.get("media") or {}).get("fullscreen") is True, "the Video face's Full screen does the same")
        press({"type": "media", "verb": "exit_fullscreen"})

        # --- the volume keys answer at once
        t0 = time.time()
        for _ in range(8):
            press({"type": "key", "key": "volume_up"})
        took = time.time() - t0
        ok(took < 1.5, "eight volume taps are taken at once", f"{took:.2f} s for all eight")

        # --- the lease: a playing film is never sent home, an idle app is
        with stage._COND:
            stage._STATE["expires_at"] = time.time() - 1
        what = server._sweep_once()
        ok(what == "playing" and hours() > 2.5, "when the time runs out, a playing film gets three more hours",
           f"{what}, {hours():.2f} h")
        press({"type": "media", "verb": "seek", "to": 597})
        row = until(lambda: (video() or {}).get("paused") and video(), 10)
        ok(bool(row), "a film that reached its end reads as stopped", f"at {(row or {}).get('at')} of 600")
        with stage._COND:
            stage._STATE["expires_at"] = time.time() - 1
        what = server._sweep_once()
        ok(what == "home", "and an app whose film is over goes home when its time runs out", what)
        ok(until(lambda: call("/tvos/api/status").get("app") is None, 6) is not None,
           "the phone sees the home screen again")

        # --- back out of a film
        press({"type": "launch", "service": "youtube"})
        until(lambda: (call("/tvos/api/status").get("title") or "") == "Test menu")
        press({"type": "click"})
        ok(bool(until(video)), "the film plays again")
        press({"type": "key", "key": "back"})
        ok(until(lambda: video() is None and call("/tvos/api/status").get("title") == "Test menu", 8) is not None,
           "Back leaves the film: no playback buttons on the menu")
        press({"type": "home"})

        # --- Home and back comes back where it was, at the same second
        # (Chris, 2026-10-25: "I went home, I went back, it just reloads the
        # YouTube page"). The close saves the page and its second, the TV app
        # keeps the page behind Home, and the app's tile brings it back.
        until(lambda: call("/tvos/api/status").get("app") is None, 6)
        press({"type": "launch", "service": "youtube"})
        until(lambda: (call("/tvos/api/status").get("title") or "") == "Test menu")
        press({"type": "click"})
        until(video)
        press({"type": "media", "verb": "seek", "to": 200})
        until(lambda: ((video() or {}).get("at") or 0) >= 200, 5)
        press({"type": "home"})
        ok(until(lambda: call("/tvos/api/status").get("app") is None, 6) is not None, "Home closes the film")
        place = (call("/tvos/api/status").get("resume") or {}).get("youtube") or {}
        ok(200 <= (place.get("pos") or 0) <= 206 and place.get("title") == "The test film · Jarvis",
           "the place is the film and its second", place)
        time.sleep(1.0)                     # the TV app parks its page a moment after it closes
        t0 = time.time()
        got = press({"type": "launch", "service": "youtube"})
        row = until(lambda: ((video() or {}).get("at") or 0) >= 200 and video(), 10) or (video() or {})
        ok(got.get("ok") is not False and 200 <= (row.get("at") or 0) <= 212,
           "the app's tile brings the film back at that second",
           f"{row.get('title')} at {row.get('at')} s, {time.time() - t0:.1f} s after the tap")
        fake_seen = video() or {}
        got = press({"type": "launch", "service": "youtube"})
        ok(got.get("same") is True and (video() or {}).get("at", 0) >= fake_seen.get("at", 0),
           "a tap on the app already on screen reloads nothing", got)
        # Night's black frame keeps the film too: the next press brings it back.
        call("/tv/show", {"kind": "black", "why": "look"})
        ok(until(lambda: stage.state().get("kind") == "black", 4) is not None, "Night puts its black frame up")
        time.sleep(1.0)
        got = press({"type": "key", "key": "down"})
        row = until(lambda: ((video() or {}).get("at") or 0) >= 200 and video(), 10) or (video() or {})
        ok((got.get("message") or "").startswith("Back to") and (row.get("at") or 0) >= 200,
           "a press after Night brings the film back where it was", f"{got.get('message')}, at {row.get('at')} s")
        press({"type": "home"})

        # --- The last three apps wait behind Home (Chris, 2026-12-18). The
        # film waits while another app opens, and comes back at its second
        # from the page that waited, with no new load.
        until(lambda: call("/tvos/api/status").get("app") is None, 6)
        time.sleep(1.0)
        press({"type": "launch", "service": "hbo"})
        ok(until(lambda: (call("/tvos/api/status").get("title") or "") == "Test tiles") is not None,
           "another app opens while the film waits", call("/tvos/api/status").get("title"))
        press({"type": "home"})
        until(lambda: call("/tvos/api/status").get("app") is None, 6)
        time.sleep(1.0)
        t0 = time.time()
        got = press({"type": "launch", "service": "youtube"})
        row = until(lambda: ((video() or {}).get("at") or 0) >= 200 and video(), 10) or (video() or {})
        waited = [ln for ln in open(tmp / "stage.log", errors="replace") if "waiting app is back" in ln or "is back from waiting" in ln]
        ok(got.get("ok") is not False and (row.get("at") or 0) >= 200 and bool(waited),
           "the film comes back from waiting, at its second, with no load",
           f"at {row.get('at')} s, {time.time() - t0:.1f} s after the tap, {len(waited)} log line(s)")
        press({"type": "home"})

        # --- Skip is a real click (2026-10-25). The test ad's button takes
        # only a trusted click, as YouTube's does.
        until(lambda: call("/tvos/api/status").get("app") is None, 6)
        server._tvos_show(site_url + "/adfilm.html")
        row = until(lambda: (video() or {}).get("skip") and video(), 10) or {}
        ok(row.get("skip") == "Skip ad", "the ad's Skip button reaches the phone", row.get("skip"))
        got = press({"type": "media", "verb": "skip"})
        gone = until(lambda: not server._act({"do": "dom", "selector": "#skipad"}).get("dom"), 4)
        ok(got.get("ok") is not False and gone is not None,
           "Skip is a real click: the button that ignores a script's click goes",
           f"{got.get('message') or got.get('error')}; page title {call('/tvos/api/status').get('title')!r}")
        press({"type": "home"})

        # --- Back on the page an app opened on (2026-10-04: "stuck at
        # white"). An app comes back on the film it was left on. The only
        # page behind that film is the empty one the TV app holds while it is
        # closed, and Back used to go there.
        ok(until(lambda: call("/tvos/api/status").get("app") is None, 6) is not None, "home, with no app open")
        time.sleep(1.0)                     # the TV app empties its page a moment after it closes
        server._tvos_show(site_url + "/film.html")
        ok(bool(until(video)), "the app opens straight on its film")
        got = press({"type": "key", "key": "back"})
        ok(got.get("message") == "Back to YouTube"
           and until(lambda: call("/tvos/api/status").get("title") == "Test menu", 8) is not None,
           "Back there goes to the app's own menu, not to an empty page",
           f"{got.get('message') or got.get('error')}, then {call('/tvos/api/status').get('title')!r}")
        tv_picture("4-back-at-the-start")

        # --- the wheel (2026-10-04: far down YouTube the page went black, and
        # a tap after a scroll opened the wrong video). A scroll used to be a
        # jump of a tenth of the screen or more, ten times a second, with a
        # read of the whole page after each. It is real wheel events now, a
        # little each frame, and one read when it stops.
        def counts() -> dict:
            got = server._act({"do": "dom", "selector": "#says"})
            n = [float(x) for x in (((got.get("dom") or [{}])[0].get("text") or "").split() or ["0"] * 6)]
            return dict(zip(("wheels", "steps", "largest", "page", "list", "screen"), n + [0.0] * (6 - len(n))))

        server._tvos_show(site_url + "/long.html")
        ok(until(lambda: call("/tvos/api/status").get("title") == "Test long page", 10) is not None,
           "a long page opens")
        time.sleep(1.0)
        for _ in range(10):                 # the phone: a part of a screen, ten times a second
            press({"type": "scroll", "dx": 0, "dy": 150})
            time.sleep(0.1)
        time.sleep(1.5)
        c = counts()
        tall = c["screen"] or 1
        ok(c["wheels"] >= 20, "a scroll from the phone reaches the page as real wheel events",
           f"{c['wheels']:.0f} of them")
        ok(abs(c["page"] / tall - 2.5) <= 0.25, "the page goes as far as the phone asked",
           f"{c['page'] / tall:.2f} screens of 2.5")
        ok(c["steps"] >= 10 and 0 < c["largest"] / tall <= 0.1, "a little at a time, and no jump",
           f"the largest wheel event was {c['largest'] / tall:.3f} of a screen; the page told of {c['steps']:.0f} moves")
        ok(c["list"] == 0, "the list at the side stays where it is")
        seen = until(lambda: server._PANEL_TEXT.get("by") == "scroll"
                     and abs((server._PANEL_TEXT.get("y") or 0) - c["page"]) <= 2, 4)
        ok(bool(seen), "the room reads the page once it has stopped, and knows where it is",
           f"read by {server._PANEL_TEXT.get('by')!r} at {server._PANEL_TEXT.get('y')} of {c['page']:.0f}")
        wheeled = [ln for ln in open(tmp / "stage.log", errors="replace") if "panel wheeled" in ln]
        ok(len(wheeled) == 1, "ten messages from the phone were one scroll to the TV app", f"{len(wheeled)} in its log")
        # A list of its own under the pointer takes the wheel, as it does
        # under a mouse. The old scroll moved the window and nothing else.
        press({"type": "move", "dx": -0.35 * 1400, "dy": 0})        # from the middle to over the list
        time.sleep(0.3)
        for _ in range(5):
            press({"type": "scroll", "dx": 0, "dy": 150})
            time.sleep(0.1)
        time.sleep(1.2)
        d = counts()
        ok(d["list"] > 0.5 * tall and d["page"] == c["page"],
           "with the pointer over a list of its own, the list scrolls and the page stays",
           f"the list went {d['list'] / tall:.2f} screens, the page {(d['page'] - c['page']) / tall:.2f}")
        for _ in range(3):
            press({"type": "scroll", "dx": 0, "dy": -2000})
            time.sleep(0.1)
        e = counts()
        press({"type": "scroll", "dx": 0, "dy": 600})               # a turn the other way starts at once
        time.sleep(0.25)
        f = counts()
        ok(f["list"] > e["list"], "a turn the other way starts at once, not after what was left",
           f"the list at {e['list']:.0f}, then {f['list']:.0f}")
        press({"type": "home"})

        # --- the screensaver comes up and a wake puts it away (tvos/standby.js)
        # The TV page says when its screensaver comes and goes only after the
        # move has started without an error, and the phone reads that. So this
        # is the TV app's own browser engine running both moves, twice over.
        def asleep():
            return (call("/tvos/api/status").get("ambient") or {}).get("sleeping")

        ok(until(lambda: call("/tvos/api/status").get("app") is None, 6) is not None, "home again, for the screensaver")
        got = press({"type": "ambient"})
        ok(got.get("ok") is not False, "the phone asks for the screensaver", got.get("message") or got.get("error"))
        ok(until(lambda: asleep() is True, 8) is not None, "the screensaver comes up on the TV app",
           json.dumps(call("/tvos/api/status").get("ambient")))
        time.sleep(2.0)                                   # it has finished coming up
        press({"type": "key", "key": "escape"})           # the phone's Wake
        ok(until(lambda: asleep() is False, 6) is not None, "Wake puts it away")
        time.sleep(0.25)                                  # the wake is still on its way
        got = press({"type": "theme", "step": 1})         # the phone's Next theme starts it again
        ok(isinstance(got.get("theme"), dict), "a press in the middle of the wake brings it back",
           got.get("message") or got.get("error"))
        ok(until(lambda: asleep() is True, 6) is not None, "and the phone sees it up again")
        press({"type": "key", "key": "escape"})
        ok(until(lambda: asleep() is False, 6) is not None, "and Wake puts it away again")
        time.sleep(0.8)

        # --- the intercom and the effects (homectl/fx.py, tvos/fx.js)
        def post_voice(path: str, pcm: bytes) -> dict:
            req = urllib.request.Request(base + path, data=pcm, method="POST", headers={
                "Content-Type": "application/octet-stream", "X-Jarvis-Remote": "1",
                "Authorization": "Bearer " + server.TOKEN})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())

        def bedroom(got: dict) -> dict:
            return (got.get("rooms") or {}).get("bedroom") or {}

        ok(until(lambda: call("/tvos/api/status").get("app") is None, 6) is not None, "home again, for the effects")
        got = call("/fx", {"to": "bedroom", "kind": "burst", "name": "hearts"})
        mine = bedroom(got)
        ok(mine.get("ok") is True, "an effect starts on the home screen", got.get("message") or got.get("error"))
        ok(mine.get("audio") == "running", "the TV app's page plays sound with nobody tapping it", mine.get("audio"))
        ok((mine.get("lights") or {}).get("ok") is True, "and the bedroom's lights play along",
           (mine.get("lights") or {}).get("why") or ", ".join((mine.get("lights") or {}).get("lights") or []))
        # Stop, in the middle of it (Chris, 2026-10-04): the page ends its
        # picture and the lights are back as they were, well before the four
        # seconds the hearts had left.
        time.sleep(0.6)
        before_stop = time.time()
        got = call("/fx/stop", {"to": "bedroom"})
        mine = bedroom(got)
        ok(mine.get("ok") is True and got.get("message") == "Stopped.", "Stop ends an effect on the home screen",
           got.get("message") or got.get("error"))
        ok(mine.get("screen") == "clear", "the TV page says it draws nothing after it", mine.get("screen"))
        ok(mine.get("lights") == "back" and time.time() - before_stop < 3,
           "and the lights are back as they were", f"{mine.get('lights')}, {time.time() - before_stop:.1f} s")
        import math
        import struct
        from homectl import fx as fx_mod
        quiet = b"".join(struct.pack("<h", int(600 * math.sin(2 * math.pi * 220 * i / fx_mod.RATE)))
                         for i in range(fx_mod.RATE))
        got = post_voice("/intercom?to=bedroom&voice=echo", quiet)
        mine = bedroom(got)
        ok(mine.get("ok") is True and mine.get("audio") == "running",
           "a voice message plays: the page fetched its clip and decoded it", got.get("message") or got.get("error"))
        try:
            post_voice("/intercom?to=bedroom", bytes(fx_mod.RATE * 2))
            ok(False, "a silent clip is refused")
        except urllib.error.HTTPError as e:
            ok(e.code == 400, "a silent clip is refused, and nothing plays", json.loads(e.read()).get("error"))
        time.sleep(2.5)                     # the voice ends before the next one
        press({"type": "launch", "service": "youtube"})
        until(lambda: (call("/tvos/api/status").get("title") or "") == "Test menu")
        time.sleep(1.5)                     # the app's page has loaded, as it has when a person sends one
        got = call("/fx", {"to": "bedroom", "kind": "burst", "name": "balloons"})
        ok(bedroom(got).get("ok") is True, "an effect starts with an app open", got.get("message") or got.get("error"))
        drawn = until(lambda: (server._act({"do": "dom", "selector": "#__jarvis_fx"}).get("dom") or None), 4)
        ok(bool(drawn), "and it is drawn inside the app's page, over the app")
        tv_picture("4-balloons-over-the-app")
        gone = until(lambda: not (server._act({"do": "dom", "selector": "#__jarvis_fx"}).get("dom") or None), 9)
        ok(bool(gone), "the picture leaves the app's page when it ends")
        # Stop with an app open: the app's page stops drawing at once.
        call("/fx", {"to": "bedroom", "kind": "burst", "name": "balloons"})
        ok(bool(until(lambda: (server._act({"do": "dom", "selector": "#__jarvis_fx"}).get("dom") or None), 4)),
           "a second effect is drawn over the app")
        before_stop = time.time()
        got = call("/fx/stop", {"to": "bedroom"})
        gone = until(lambda: not (server._act({"do": "dom", "selector": "#__jarvis_fx"}).get("dom") or None), 2)
        ok(bedroom(got).get("ok") is True and bool(gone), "Stop takes it off the app's page at once",
           f"{time.time() - before_stop:.1f} s, {got.get('message') or got.get('error')}")

        # --- an app that moves its own highlight (HBO Max): the arrows wake it
        down, right = {"type": "key", "key": "down"}, {"type": "key", "key": "right"}
        press({"type": "launch", "service": "hbo"})
        ok(until(lambda: (call("/tvos/api/status").get("title") or "") == "Test tiles"),
           "the TV app loaded the page of tiles", call("/tvos/api/status").get("title"))
        ok("arrows" in call("/tvos/api/status").get("features", []),
           "the room says it can wake an app's own highlight")
        ok(selected() == "", "a fresh page has nothing selected", selected())
        sees = server._tvos_selected() is not None
        press(right)
        ok(until(lambda: selected() == "Banner", 4) is not None,
           "the first arrow wakes the highlight, past the skip link, on the banner", selected())
        ok(server._tvos_selected() == {"tag": "a", "text": "Banner"},
           "the room reads what is selected, with its words", server._tvos_selected())
        press(down)
        ok(until(lambda: selected() == "Tile 1", 4) is not None,
           "then the arrows are the page's own", selected())
        press(right, right)
        ok(until(lambda: selected() == "Tile 3", 4) is not None,
           "and no Tab rides with them", selected())
        press(down)
        ok(until(lambda: selected() == "Tile 7", 4) is not None, "down a row", selected())
        tv_picture("5-tiles")
        press({"type": "click"})                     # an empty spot: the highlight goes
        ok(until(lambda: selected() == "", 4) is not None, "a click on an empty spot takes the highlight away", selected())
        press(down)
        ok(until(lambda: selected() == "Banner", 4) is not None,
           "and the next arrow wakes it again", selected())
        print(f"      (the room {'can' if sees else 'cannot'} ask the page what is selected)")
        press({"type": "home"})

        # --- 2048, the real website (Chris, 2026-11-20): the arrows go in as
        # they are, with no Tab, and each one moves the tiles. Needs the
        # internet: play2048.co is the real site, not a test page.
        def score_2048() -> int | None:
            got = server._act({"do": "dom", "selector": "div.bg-sand"})
            for d in (got.get("dom") or []) if got.get("ok") else []:
                m = re.match(r"\s*score\D*(\d+)", d.get("text") or "", re.I)
                if m:
                    return int(m.group(1))
            return None

        press({"type": "launch", "service": "2048"})
        ok(until(lambda: "2048" in (call("/tvos/api/status").get("title") or ""), 20),
           "2048 opens the real website in the TV app", call("/tvos/api/status").get("title"))
        ok(call("/tvos/api/status").get("app") == "2048", "the room names the app 2048",
           call("/tvos/api/status").get("app"))
        ok(until(lambda: score_2048() is not None, 10) is not None, "the page shows its score", score_2048())
        moved = None
        for key in ("left", "up", "right", "down") * 6:
            press({"type": "key", "key": key})
            time.sleep(0.35)
            if (score_2048() or 0) > 0:
                moved = score_2048()
                break
        ok(moved is not None, "the arrows from the phone move the tiles: the score goes up", moved)
        tv_picture("5-2048")
        press({"type": "home"})

        # --- the games (design/GAMES.md): the TV app's own browser runs them,
        # and a key from the phone is a tap the game takes
        def game_look() -> str:
            """What the game's page says is up: "is-title", "is-play loud"."""
            got = server._act({"do": "dom", "selector": "canvas#stage"})
            return ((got.get("dom") or [{}])[0].get("cls") or "") if got.get("ok") else ""

        def game_is(scene: str, seconds: float = 8.0) -> bool:
            return until(lambda: game_look().startswith("is-" + scene), seconds) is not None

        got = press({"type": "game"})
        ok(got.get("ok") is not False and call("/tvos/api/status").get("game") == "menu",
           "Games opens the list of games", got.get("message") or got.get("error"))
        ok(game_is("list", 12), "the TV app drew the list", game_look() or "no word from the page")
        tv_picture("6-games")
        for game, name in tvos.GAMES.items():
            press({"type": "game", "id": game})
            ok(until(lambda: (lambda now: now.get("game") == game and now.get("title") == name)(
                call("/tvos/api/status")), 6) is not None, f"{name} opens", call("/tvos/api/status").get("title"))
            ok(game_is("title", 12), f"{name}: the TV app drew its title screen", game_look())
            press({"type": "key", "key": "enter"})
            ok(game_is("play"), f"{name}: OK starts the game", game_look())
            ok("loud" in game_look(), f"{name}: a press lets the page play sound", game_look())
            for key in ("left", "up", "right", "enter", "down"):
                press({"type": "key", "key": key})
                time.sleep(0.25)
            time.sleep(2)
            tv_picture("6-" + game)
            ok(game_look().startswith(("is-play", "is-over")), f"{name}: five taps later it still plays", game_look())
            press({"type": "key", "key": "back"})
            ok(game_is("paused") or game_look().startswith("is-over"), f"{name}: Back is Pause", game_look())
            ok(call("/tvos/api/status").get("game") == game, f"{name}: and Back did not leave the game",
               call("/tvos/api/status").get("game"))
        got = press({"type": "home"})
        ok(until(lambda: not call("/tvos/api/status").get("game"), 6) is not None, "Home closes the game",
           call("/tvos/api/status").get("game"))

        if args.phone:
            node = shutil.which("node")
            if not node:
                print("node is missing, so the phone page was not tapped.", file=sys.stderr)
                return 2
            cmd = [node, "tools/remote_rpa.mjs", "--real", f"{base}/remote?token={server.TOKEN}",
                   "--keys", site_url + "/keys", "--selected", site_url + "/selected"]
            if args.shots:
                cmd += ["--shots", args.shots]
            code = subprocess.run(cmd, cwd=ROOT).returncode
            if code == 2:
                return 2
            ok(code == 0, "the robot's taps on the phone page")
        if args.stay:
            print(f"\nrunning. The phone page: {base}/remote?token={server.TOKEN}   (Ctrl-C to stop)")
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                pass
    finally:
        app.terminate()
        try:
            app.wait(5)
        except subprocess.TimeoutExpired:
            app.kill()
        log.close()
        room.shutdown()
        site.shutdown()
        if failed:
            print(f"\nthe TV app's log: {tmp / 'stage.log'}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{failed} check(s) failed" if failed else "\nevery check passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
