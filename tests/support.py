"""Load Jarvis in the dev profile before any actuator module is imported."""
from __future__ import annotations

import os

os.environ["JARVIS_PROFILE"] = "dev"

from homectl import config  # noqa: E402

# config reads .env once at import time and devmode deliberately prefers that
# mapping. Force the test process to the simulator even on the production Mini.
config.ENV["JARVIS_PROFILE"] = "dev"

from homectl import devmode  # noqa: E402

assert devmode.ACTIVE, "QA must never drive real room hardware"

# A YouTube link opened in a test would start the full screen follow
# (homectl/autofull.py): a thread that reads the pretend TV for 20 s and may
# press it. Tests that want it turn it on themselves.
from homectl import autofull  # noqa: E402

autofull.ON = False


# The night of 2026-12-09: with the lid shut and the screen asleep, this
# laptop woke a 10 ms sleep about 70 ms late, in every process, with no
# Jarvis code loaded. The lamp tests time a bulb's wake (every 0.41 s) to
# within 12 ms, so all of them read red, the gate threw away every session's
# work, and the code under them had not changed. A test that judges code by
# the wall clock asks this first and steps aside when the clock cannot keep
# time. On a healthy machine a 10 ms sleep takes about 10 ms and nothing
# changes. The same idea, for one test, is _timers_stretch in
# tests/test_the_two_brains_think_at_the_same_time.py (the night of
# 2026-09-04).
SLEEP_PROBE_S = 0.01
STRETCHED_IF_LATE_S = 0.006


def sleep_lateness() -> float:
    """How late a 10 ms sleep wakes, in seconds: the best of three, so one
    busy moment on a healthy machine never reads as a stretched clock."""
    import time
    late = []
    for _ in range(3):
        t = time.perf_counter()
        time.sleep(SLEEP_PROBE_S)
        late.append(time.perf_counter() - t - SLEEP_PROBE_S)
    return min(late)


def skip_if_the_clock_stretches(test) -> None:
    """Skip `test` when this machine wakes short sleeps too late to judge a
    timing to the millisecond. The skip names how late, so a run that skips
    says why."""
    late = sleep_lateness()
    if late > STRETCHED_IF_LATE_S:
        test.skipTest(f"this machine wakes a 10 ms sleep {late * 1000:.0f} ms late, "
                      "so a timing to the millisecond cannot be judged here")
