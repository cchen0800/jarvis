"""The phone's Minecraft pad, on its way to the game.

Chris, 2026-11-06: Minecraft (Java, his own copy) as one of the bedroom's
apps, played from the phone. The game is a Mac app on the Mini, not a page,
so the TV app does the typing (BurseStage/Sources/BurseStage/GameHands.swift).
This file checks each press and sends it there as one JSON datagram on the
loopback. Nothing leaves this Mac, and nothing waits for an answer, so a
thumb on the stick never queues behind the TV.

A press is {"type": "mc", ...} with exactly one of:
- "key" and "down": a key held or let go (KEYS)
- "button" and "down": the left (break) or right (place) mouse button
- "look": [dx, dy], the mouse moved by that many points
- "beat": true, a finger is still down. The TV app lets go of every key
  when the beats stop, so a phone that loses its line never leaves you
  walking off a cliff.
- "let_go": true, every key and button up
"""
from __future__ import annotations

import json
import socket

PORT = 18152          # GameHands.port
KEYS = frozenset({"w", "a", "s", "d", "space", "shift", "control", "e", "q", "f",
                  "escape", "f5", *"123456789"})
LOOK_MAX = 400        # points in one look, far more than a thumb moves in 50 ms

_sock: socket.socket | None = None


def validate(action: dict) -> dict:
    given = [k for k in ("key", "button", "look", "beat", "let_go") if k in action]
    if len(given) != 1:
        raise ValueError("A Minecraft press is one of key, button, look, beat or let_go.")
    kind = given[0]
    if kind == "key":
        if action["key"] not in KEYS or not isinstance(action.get("down"), bool):
            raise ValueError("Unknown Minecraft key.")
        return {"type": "mc", "key": action["key"], "down": action["down"]}
    if kind == "button":
        if action["button"] not in ("left", "right") or not isinstance(action.get("down"), bool):
            raise ValueError("The button is left or right, down or up.")
        return {"type": "mc", "button": action["button"], "down": action["down"]}
    if kind == "look":
        v = action["look"]
        if (not isinstance(v, list) or len(v) != 2
                or not all(isinstance(n, (int, float)) and not isinstance(n, bool)
                           and n == n and -LOOK_MAX <= n <= LOOK_MAX for n in v)):
            raise ValueError("A look is two numbers, dx and dy.")
        return {"type": "mc", "look": [round(float(v[0]), 1), round(float(v[1]), 1)]}
    if action[kind] is not True:
        raise ValueError(f"{kind} is true or left out.")
    return {"type": "mc", kind: True}


def send(msg: dict) -> None:
    """One message to the TV app. A TV app that is not running drops it,
    the way a key pressed at a dark screen does nothing."""
    global _sock
    body = {k: v for k, v in msg.items() if k != "type"}
    if "let_go" in body:
        body = {"do": "let_go"}
    try:
        if _sock is None:
            _sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        _sock.sendto(json.dumps(body, separators=(",", ":")).encode(), ("127.0.0.1", PORT))
    except OSError:
        pass


def open_game() -> None:
    send({"do": "open"})


def leave() -> None:
    send({"do": "leave"})
