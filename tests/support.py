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
