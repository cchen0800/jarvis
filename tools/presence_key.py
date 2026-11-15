#!/usr/bin/env python3
"""Make the key one person's phone uses to say home or away.

    .venv/bin/python tools/presence_key.py chris

Prints the key once. Only its hash is kept (var/presence_keys.json), so a
lost key cannot be read back: make a new one, and the old one stops working.
Run it on the Mini, where the server reads the file.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from homectl import presence  # noqa: E402

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(presence.new_key(sys.argv[1]))
