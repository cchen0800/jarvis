#!/usr/bin/env python3
"""Write and sign "Send to Jarvis", the Shortcut in the phone's share sheet.

    python3 tools/send_shortcut.py OUT_DIR

Chris, 2026-12-02: "be on YouTube and somehow find a way to send a video
I'm watching to Jarvis to put it on one of the TVs."

In YouTube (or any app) he taps Share, then "Send to Jarvis". The Shortcut
opens https://jarvis.leveragedxlabs.com/?send=<the link>. The remote asks
which TV and plays it there (web/remote.js, "sent from another app"). It
goes through the Google gate like any open of the remote, so the file holds
no key and may run on any Mac with Shortcuts.
"""
from __future__ import annotations

import plistlib
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

BASE = "https://jarvis.leveragedxlabs.com/?send="
OBJ = "￼"     # where Shortcuts puts a variable in a piece of text


def shortcut() -> dict:
    enc = str(uuid.uuid4()).upper()
    return {
        "WFWorkflowActions": [
            {   # the shared link, made safe for an address
                "WFWorkflowActionIdentifier": "is.workflow.actions.urlencode",
                "WFWorkflowActionParameters": {
                    "UUID": enc,
                    "WFInput": {"Value": {"Type": "ExtensionInput"},
                                "WFSerializationType": "WFTextTokenAttachment"},
                },
            },
            {   # the remote, with the link in its address
                "WFWorkflowActionIdentifier": "is.workflow.actions.openurl",
                "WFWorkflowActionParameters": {
                    "UUID": str(uuid.uuid4()).upper(),
                    "WFInput": {
                        "Value": {"string": BASE + OBJ,
                                  "attachmentsByRange": {f"{{{len(BASE)}, 1}}": {
                                      "Type": "ActionOutput", "OutputUUID": enc,
                                      "OutputName": "URL Encoded Text"}}},
                        "WFSerializationType": "WFTextTokenString",
                    },
                },
            },
        ],
        "WFWorkflowClientVersion": "2605.0.5",
        "WFWorkflowMinimumClientVersion": 900,
        "WFWorkflowMinimumClientVersionString": "900",
        "WFWorkflowHasOutputFallback": False,
        "WFWorkflowHasShortcutInputVariables": True,
        "WFWorkflowIcon": {"WFWorkflowIconStartColor": 4282601983, "WFWorkflowIconGlyphNumber": 59511},
        "WFWorkflowImportQuestions": [],
        # In the share sheet, for a link or text that holds one.
        "WFWorkflowInputContentItemClasses": ["WFURLContentItem", "WFStringContentItem"],
        "WFWorkflowTypes": ["ActionExtension"],
        "WFQuickActionSurfaces": [],
    }


def main(out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        # `shortcuts sign` reads only a file whose name ends in .shortcut.
        raw = Path(tmp) / "send.shortcut"
        with raw.open("wb") as f:
            plistlib.dump(shortcut(), f, fmt=plistlib.FMT_BINARY)
        signed = out / "Send to Jarvis.shortcut"
        subprocess.run(["shortcuts", "sign", "--mode", "anyone", "-i", str(raw), "-o", str(signed)],
                       check=True, capture_output=True)
        print("wrote", signed)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
