#!/usr/bin/env python3
"""Write and sign the two phone Shortcuts that tell Jarvis home or away.

    .venv/bin/python tools/presence_shortcut.py chris OUT_DIR

Run it on the Mini. It makes a new presence key for that person (the old
one stops working), puts it inside "Jarvis home" and "Jarvis away", and
signs both with `shortcuts sign`, so the phone can add them with a tap. The
key is never printed. The signed files hold it, so send them only to that
person's phone.

The phone's own step, which nothing outside the phone may do: Shortcuts,
Automation, New, Arrive (and Leave), Home, Run Immediately, then pick the
matching Shortcut.
"""
from __future__ import annotations

import plistlib
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from homectl import presence  # noqa: E402

URL = "https://jarvis.leveragedxlabs.com/presence/report"


def _text(s: str) -> dict:
    return {"Value": {"string": s}, "WFSerializationType": "WFTextTokenString"}


def shortcut(state: str, key: str) -> dict:
    """One action: POST {"state": state} with the key in its own header."""
    return {
        "WFWorkflowActions": [{
            "WFWorkflowActionIdentifier": "is.workflow.actions.downloadurl",
            "WFWorkflowActionParameters": {
                "UUID": str(uuid.uuid4()).upper(),
                "WFURL": URL,
                "WFHTTPMethod": "POST",
                "WFHTTPBodyType": "Json",
                "WFHTTPHeaders": {
                    "Value": {"WFDictionaryFieldValueItems": [{
                        "WFItemType": 0, "WFKey": _text(presence.HEADER), "WFValue": _text(key)}]},
                    "WFSerializationType": "WFDictionaryFieldValue",
                },
                "WFJSONValues": {
                    "Value": {"WFDictionaryFieldValueItems": [{
                        "WFItemType": 0, "WFKey": _text("state"), "WFValue": _text(state)}]},
                    "WFSerializationType": "WFDictionaryFieldValue",
                },
            },
        }],
        "WFWorkflowClientVersion": "2605.0.5",
        "WFWorkflowMinimumClientVersion": 900,
        "WFWorkflowMinimumClientVersionString": "900",
        "WFWorkflowHasOutputFallback": False,
        "WFWorkflowHasShortcutInputVariables": False,
        "WFWorkflowIcon": {"WFWorkflowIconStartColor": 463140863 if state == "home" else 4282601983,
                           "WFWorkflowIconGlyphNumber": 59511},
        "WFWorkflowImportQuestions": [],
        "WFWorkflowInputContentItemClasses": [],
        "WFWorkflowTypes": [],
        "WFQuickActionSurfaces": [],
    }


def main(who: str, out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    key = presence.new_key(who)
    with tempfile.TemporaryDirectory() as tmp:
        for state in presence.STATES:
            # `shortcuts sign` reads only a file whose name ends in .shortcut.
            raw = Path(tmp) / f"{state}.shortcut"
            with raw.open("wb") as f:
                plistlib.dump(shortcut(state, key), f, fmt=plistlib.FMT_BINARY)
            signed = out / f"Jarvis {state}.shortcut"
            subprocess.run(["shortcuts", "sign", "--mode", "anyone", "-i", str(raw), "-o", str(signed)],
                           check=True, capture_output=True)
            signed.chmod(0o600)
            print("wrote", signed)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
