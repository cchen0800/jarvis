"""Jarvis's safe, hardware-sandboxed contract tests.

Discovery imports this package before any test module, so the dev profile
is pinned here, before the first homectl import. It used to live only in
support.py, which three early modules never import: on the laptop the suite
still passed, because .env says JARVIS_PROFILE=dev, and in a fresh worktree
(no .env, it is gitignored) those three imports computed devmode.ACTIVE as
False and every support assert after them failed. A suite whose sandbox
depends on a gitignored file and on alphabetical order is the kind of
silent trap this repo exists to kill. support.py keeps its assert as the
tripwire; this makes the order not matter.
"""
import os

os.environ["JARVIS_PROFILE"] = "dev"

from homectl import config  # noqa: E402

config.ENV["JARVIS_PROFILE"] = "dev"
