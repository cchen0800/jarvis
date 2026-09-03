#!/usr/bin/env python3
"""Command line for homectl. Also the entry point Shortcuts and hooks call."""
from __future__ import annotations

import argparse
import json
import sys

from homectl import audio, cloud, express, lights, scenes, speech


def main() -> int:
    p = argparse.ArgumentParser(prog="homectl", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("lights", help="list lights and their transport")
    sp = sub.add_parser("state", help="read one light's state"); sp.add_argument("name")

    sp = sub.add_parser("set", help="change a light ('all' for every light)")
    sp.add_argument("name")
    sp.add_argument("--on", dest="on", action="store_true")
    sp.add_argument("--off", dest="off", action="store_true")
    sp.add_argument("--brightness", type=int)
    sp.add_argument("--color")
    sp.add_argument("--temp", type=int, dest="color_temp")

    sp = sub.add_parser("scene", help="apply a named scene"); sp.add_argument("name", nargs="?")
    sub.add_parser("scenes", help="list scenes")

    sp = sub.add_parser("express", help="show an agent state in the room")
    sp.add_argument("state")
    sp.add_argument("--hold", type=float, default=2.5)
    sp.add_argument("--no-restore", action="store_true")
    sp.add_argument("--force", action="store_true")

    sub.add_parser("costs", help="what Jarvis costs to run this month")

    sp = sub.add_parser("log", help="review what Jarvis heard, did and said")
    sp.add_argument("--limit", type=int, default=25)
    sp.add_argument("--hours", type=float, default=12)
    sp.add_argument("--problems", action="store_true",
                    help="only turns that look wrong")

    sp = sub.add_parser("bugs", help="what Jarvis got wrong, and the evidence")
    sp.add_argument("id", nargs="?", help="one bug, e.g. b-0007")
    sp.add_argument("--status", default="open",
                    help="open, fixed, wontfix, cannot_reproduce, all")
    sp.add_argument("--area")
    sp.add_argument("-q", "--query", help="match the words of the report")
    sp.add_argument("--limit", type=int, default=20)
    sp.add_argument("--records", action="store_true",
                    help="the whole flight recorder for one bug")

    sp = sub.add_parser("bug", help="write one down from the terminal")
    sp.add_argument("what", help="what went wrong, in plain words")
    sp.add_argument("--area")
    sp.add_argument("--severity", help="annoying, broken, unusable")

    sp = sub.add_parser("fixed", help="close a bug out")
    sp.add_argument("id")
    sp.add_argument("--fix", default="", help="what actually fixed it")
    sp.add_argument("--status", default="fixed",
                    help="fixed, wontfix, cannot_reproduce, open")

    sp = sub.add_parser("say", help="speak on a HomePod")
    sp.add_argument("text")
    sp.add_argument("--speaker")
    sp.add_argument("--volume", type=float)
    sp.add_argument("--voice")
    sp.add_argument("--rate", type=int)

    sp = sub.add_parser("signal", help="pulse the room to announce something")
    sp.add_argument("kind")

    sp = sub.add_parser("reactive", help="make the lights react to sound")
    sp.add_argument("action", choices=["start", "stop", "status", "devices"])
    sp.add_argument("--device", help="input device name fragment, e.g. camo")
    sp.add_argument("--seconds", type=float, default=0, help="0 = until stopped")

    sp = sub.add_parser("audio", help="where the Mini's sound comes out")
    sp.add_argument("action", nargs="?", default="status",
                    choices=["status", "tv", "speaker", "check"],
                    help="check re-proves the trip home after granting "
                         "Accessibility")

    sub.add_parser("speakers", help="list AirPlay speakers")
    sub.add_parser("usage", help="Govee cloud quota used today")

    a = p.parse_args()
    try:
        if a.cmd == "lights":
            out = lights.inventory()
        elif a.cmd == "state":
            out = lights.get_state(a.name)
        elif a.cmd == "set":
            on = True if a.on else False if a.off else None
            out = lights.set_light(a.name, on=on, brightness=a.brightness,
                                   color=a.color, color_temp=a.color_temp)
        elif a.cmd == "scene":
            out = scenes.apply_scene(a.name) if a.name else {"current": scenes.current()}
        elif a.cmd == "scenes":
            out = scenes.list_scenes()
        elif a.cmd == "express":
            out = express.express(a.state, hold=a.hold, restore=not a.no_restore,
                                  force=a.force)
        elif a.cmd == "signal":
            out = express.signal(a.kind)
        elif a.cmd == "reactive":
            if a.action == "start":
                out = audio.start(a.device, a.seconds)
            elif a.action == "stop":
                out = audio.stop()
            elif a.action == "devices":
                out = audio.devices()
            else:
                out = audio.status()
        elif a.cmd == "costs":
            from homectl import costs
            print(costs.render())
            return 0
        elif a.cmd == "log":
            from homectl import convo
            rows = (convo.problems(a.limit, a.hours) if a.problems
                    else convo.read(a.limit, a.hours))
            if not rows:
                print("nothing logged in that window")
                return 0
            print(convo.render(rows))
            if not a.problems:
                bad = [r for r in rows if r.get("flags")]
                print(f"\n{len(rows)} entries, {len(bad)} worth a look "
                      f"(homectl log --problems)")
            return 0
        elif a.cmd == "bugs":
            from homectl import bugs
            if a.id:
                out = bugs.get(a.id, with_records=a.records)
                if out.get("ok") and not a.records:
                    print(out["screen"]["title"])
                    print(out["screen"]["body"])
                    if out["bug"].get("shot_path"):
                        print(f"\nscreenshot: {out['bug']['shot_path']}")
                    if out["bug"].get("audio_path"):
                        print(f"room audio:  {out['bug']['audio_path']}")
                    return 0
            else:
                out = bugs.listing(status=a.status, area=a.area or "",
                                   limit=a.limit, query=a.query or "")
                if out.get("ok"):
                    print(out["screen"]["body"])
                    counts = ", ".join(f"{v} {k}" for k, v in
                                       sorted(out["counts"].items()))
                    print(f"\n{counts or 'nothing filed'}")
                    return 0
        elif a.cmd == "bug":
            from homectl import bugs
            out = bugs.report(a.what, area=a.area or "",
                              severity=a.severity or "", source="cli")
        elif a.cmd == "fixed":
            from homectl import bugs
            out = bugs.resolve(a.id, status=a.status, fix=a.fix, source="cli")
        elif a.cmd == "say":
            out = speech.announce(a.text, speaker=a.speaker, volume=a.volume,
                                  voice=a.voice, rate=a.rate)
        elif a.cmd == "audio":
            from homectl import audioout
            if a.action == "tv":
                out = audioout.to_tv()
            elif a.action == "speaker":
                out = audioout.to_speaker()
            elif a.action == "check":
                out = audioout.recheck()
            else:
                out = {"output": audioout.current(),
                       "outputs": audioout.outputs(),
                       "can_return": audioout.can_return()}
        elif a.cmd == "speakers":
            out = speech.speakers()
        elif a.cmd == "usage":
            out = cloud.usage_today()
        else:
            p.error("unknown command")
        print(json.dumps(out, indent=2))
        return 0
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}, indent=2), file=sys.stdout)
        return 1


if __name__ == "__main__":
    sys.exit(main())
