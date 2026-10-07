"""The room's server on a scratch port, pretend, silent.

It forces the dev profile (tests.support), then serves server.Handler on
127.0.0.1:<port> without server.main(). So no speech engine warms up, no TV
poll starts, nothing plays, and nothing leaves this machine. Start and stop
it with gameloop/serve.sh. (The night shift has the same thing on 18150.)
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

PORT = int(os.environ.get("ISLAND_PORT", "18160"))
config.ENV["HOMECTL_PORT"] = str(PORT)
config.ENV["HOMECTL_TOKEN"] = ""      # this machine only
config.ENV["BURSE_BIN"] = ""          # no ssh to the Mini, ever
assert devmode.ACTIVE, "the loop's server must run in the pretend room"

import server  # noqa: E402

server.PORT = PORT
Path("var").mkdir(exist_ok=True)
Path("var/island-serve.pid").write_text(str(os.getpid()))
srv = server.QuietHTTPServer(("127.0.0.1", PORT), server.Handler)
print(f"the pretend room is on http://127.0.0.1:{PORT}", file=sys.stderr)
srv.serve_forever()
