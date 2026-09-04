"""The room API on a scratch port, simulated, silent.

Forces the dev profile (tests.support), then serves server.Handler on
127.0.0.1:<port> without server.main(), so no speech engine warms up, no TV
poll starts, and nothing plays. Use night/devserver.sh to start and stop it.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
os.chdir(HERE)

import tests.support  # noqa: E402,F401  forces JARVIS_PROFILE=dev
from homectl import config, devmode  # noqa: E402

PORT = int(os.environ.get("NIGHT_PORT", "18150"))
config.ENV["HOMECTL_PORT"] = str(PORT)
config.ENV["HOMECTL_TOKEN"] = ""      # loopback only
config.ENV["BURSE_BIN"] = ""          # no ssh to the Mini, ever
assert devmode.ACTIVE, "the night server must run in the simulated room"

import server  # noqa: E402

server.PORT = PORT
Path("var").mkdir(exist_ok=True)
Path("var/night-devserver.pid").write_text(str(os.getpid()))
srv = server.QuietHTTPServer(("127.0.0.1", PORT), server.Handler)
print(f"night devserver on http://127.0.0.1:{PORT} (simulated room)", file=sys.stderr)
srv.serve_forever()
