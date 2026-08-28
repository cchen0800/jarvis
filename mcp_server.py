#!/usr/bin/env python3
"""MCP server exposing Chris's lights, room scenes and HomePod to AI agents.

Run over stdio. Claude Code reaches it with:
    ssh mac-mini '~/apps/homectl/.venv/bin/python ~/apps/homectl/mcp_server.py'
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp.server.mcpserver import MCPServer

from homectl import cloud, express as express_mod, lights, scenes, speech

mcp = MCPServer("home", instructions="Control Chris's Govee lights, room scenes, and speak on his HomePod.")


def _j(value) -> str:
    return json.dumps(value, indent=2, default=str)


def _homectl_post(path: str, body: dict, timeout: float = 30) -> str:
    import urllib.request
    from homectl import config as _cfg
    req = urllib.request.Request(
        f"http://127.0.0.1:{_cfg.ENV.get('HOMECTL_PORT', '18130')}{path}",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {_cfg.ENV.get('HOMECTL_TOKEN', '')}"},
        method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode()


@mcp.tool()
def list_lights() -> str:
    """List every light, with the transport used to reach it (lan is instant and
    unmetered, cloud is capped at 10k calls/day)."""
    return _j(lights.inventory())


@mcp.tool()
def light_state(name: str) -> str:
    """Read one light's current power, brightness and colour."""
    return _j(lights.get_state(name))


@mcp.tool()
def display(kind: str, content: str = "", title: str = "") -> str:
    """Put content on the bedroom TV. It wakes the TV and switches to the
    right input by itself. kind: text (title + content as a big card), html
    (content is a complete HTML fragment rendered fullscreen on a 4K TV in a
    dark room, scripts and CSS animation allowed, be bold), image (content is
    an image URL), url (content is a page URL to embed), clear (back to the
    active screen), dashboard (the active screen with the info tiles forward:
    time, now playing, Kalshi equity, room scene, last thing said), black (a
    completely black screen, nothing drawn, for night mode), face (the active
    screen with his face owning the frame; it moves while speech plays).
    Prefer html for anything visual: art, moods, one-off views. The active
    screen is the default and shows his face, so clear is how you hand the
    screen back to him."""
    body = {"kind": kind, "title": title}
    body[{"html": "html", "image": "src", "url": "src"}.get(kind, "body")] = content
    return _homectl_post("/tv/show", body)


@mcp.tool()
def go_home() -> str:
    """Immediately wake the bedroom TV, select the Mac Mini on HDMI 2, and
    load Jarvis Home. Use this whenever Chris says "go home" or asks for
    Jarvis's Home UI; do not substitute the Fire TV/Insignia home screen."""
    return _homectl_post("/home", {}, timeout=5)


@mcp.tool()
def music(action: str, value: str = "") -> str:
    """Spotify control (Premium, Web API). Actions: play (value: a search query
    like an artist, song, album, or mood); playlist (value: one of Chris's
    playlist names, fuzzy matched); podcast (value: a show or episode to
    search for); resume; pause; next; previous; volume
    (value: 0-100); current (what is playing); devices; playlists."""
    from homectl import spotify as sp
    import os
    dev = os.environ.get("SPOTIFY_DEVICE", "")
    if action == "play":
        return _j(sp.play(query=value, device=dev))
    if action == "playlist":
        return _j(sp.play(playlist=value, device=dev))
    if action == "podcast":
        return _j(sp.play_show(value, device=dev))
    if action == "resume":
        return _j(sp.play(device=dev))
    if action == "pause":
        return _j(sp.pause())
    if action == "next":
        return _j(sp.skip())
    if action == "previous":
        return _j(sp.skip(back=True))
    if action == "volume":
        return _j(sp.set_volume(int(value or "50")))
    if action == "current":
        return _j(sp.current())
    if action == "devices":
        return _j(sp.devices())
    if action == "playlists":
        return _j(sp.my_playlists())
    return _j({"error": f"unknown action {action!r}"})


@mcp.tool()
def tv(action: str, value: str = "") -> str:
    """Control the bedroom TV over ADB. Actions: status; on; off; fire_home
    (the Insignia/Fire OS launcher); volume_up; volume_down; mute; input (value:
    mini|hdmi1|hdmi2|hdmi3, the Mac Mini is hdmi2/mini); app (value:
    spotify|netflix|youtube|hulu|disney); page (value: a URL -> fullscreen
    browser on the TV via the Mini); page_close; brightness (value: the panel
    level 10-255, 102 is normal and 10 is the dimmest the backlight goes; no
    value reads the current level). Use go_home for Jarvis Home. The legacy
    home action is accepted but routes to that same immediate function."""
    from homectl import firetv
    if action == "status":
        return _j(firetv.status())
    if action == "on":
        return _j(firetv.on())
    if action == "off":
        return _j(firetv.power(False))
    if action == "home":
        return _homectl_post("/home", {}, timeout=5)
    if action == "fire_home":
        return _j(firetv.home())
    if action == "brightness":
        return _j(firetv.brightness(int(value) if value.strip() else None))
    if action in ("volume_up", "volume_down", "mute"):
        return _j(firetv.volume(action.replace("volume_", "")))
    if action == "input":
        return _j(firetv.switch_input(value or "mini"))
    if action == "app":
        return _j(firetv.launch(value))
    if action == "page":
        return _j(firetv.show_page(value))
    if action == "page_close":
        return _j(firetv.close_page())
    return _j({"error": f"unknown action {action!r}"})


@mcp.tool()
def set_light(name: str, on: bool | None = None, brightness: int | None = None,
              color: str | None = None, color_temp: int | None = None) -> str:
    """Change a light. Use 'all' for every light. Colour takes any colour name
    (every CSS name plus room words like warm, mint, burgundy, terracotta),
    a modifier and a name ('dark red', 'pale sky blue'), #RRGGBB, or 'R,G,B'.
    Pass the words Chris used; do not translate them to hex first.
    color_temp is kelvin, roughly 2000-9000."""
    return _j(lights.set_light(name, on=on, brightness=brightness,
                               color=color, color_temp=color_temp))


@mcp.tool()
def list_scenes() -> str:
    """List the saved room looks. Chris makes these himself from his phone,
    so read them fresh rather than assuming: each one has a name, a label, and
    a desc saying when it suits. Pick by desc when he asks for a feeling
    ("make it cosy") rather than a name."""
    return _j(scenes.list_scenes())


@mcp.tool()
def apply_scene(name: str) -> str:
    """Set the whole room to one saved look, by its name from list_scenes.
    The set of looks is Chris's, not fixed, so call list_scenes first unless
    he named one exactly. night is the blackout: every light off and the TV in
    standby over a black frame, so the room goes fully dark. Any other look
    restores the panel level and the idle clock, but never wakes the TV; use
    the tv tool for that."""
    return _j(scenes.apply_scene(name))


@mcp.tool()
def express(state: str, hold: float = 2.5) -> str:
    """Show an agent state in the room using the lights. States: working,
    thinking, needs_you, success, error, listening, idle. success and error
    flash briefly then restore the previous look."""
    return _j(express_mod.express(state, hold=hold))


@mcp.tool()
def say(text: str, speaker: str | None = None, volume: float | None = None) -> str:
    """Speak text aloud on a HomePod. Defaults to the Main Bedroom speaker.
    Use this to reach Chris when he is not looking at a screen."""
    return _j(speech.say(text, speaker=speaker, volume=volume))


@mcp.tool()
def list_speakers() -> str:
    """List AirPlay speakers that can be spoken to."""
    return _j(speech.speakers())


@mcp.tool()
def cloud_quota() -> str:
    """How much of today's Govee cloud API budget is used."""
    return _j(cloud.usage_today())


if __name__ == "__main__":
    mcp.run()
