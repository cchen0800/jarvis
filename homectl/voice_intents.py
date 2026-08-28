"""Dependency-free recognition helpers shared by Jarvis's voice paths."""
from __future__ import annotations

import re


_GO_HOME_RE = re.compile(
    r"\b(?:(?:go|come)(?: back)? home|(?:take|bring) me(?: back)? home|"
    r"(?:show|open|load) (?:the )?(?:jarvis )?(?:home|home screen|ui))\b")


def is_go_home_command(text: str) -> bool:
    """Recognize a complete Home command even when STT mangles 'Jarvis'."""
    return bool(_GO_HOME_RE.search(" ".join(text.lower().split())))
