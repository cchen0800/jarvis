"""The pilot: Jarvis working a web page toward a goal, as a job.

design/BROWSER.md, Part 2. The hands (BrowserPanel+Acts.swift and the
/stage routes) do one physical thing each. This package is the thing that
decides which hand to use next: it looks at the page (the walker's tree and
a photograph), picks an act, runs it, looks again, until the goal is done
or it hits a wall. It is a job, so it can be started, watched and killed
from any door.

Nothing in here knows about lights, music or the voice. It talks to the
room the way the voice does, over the room's own HTTP API on loopback, so
it can be started from the live session, from Telegram, from a test, or
from another process, and every one of those gets the same pilot.

    job.start(goal)      begin; returns at once
    job.status()         where it is: the step log, the one-liner, the end
    job.stop(why)        end it inside a step; the page stays where it is
"""
