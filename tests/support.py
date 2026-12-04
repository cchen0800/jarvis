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
