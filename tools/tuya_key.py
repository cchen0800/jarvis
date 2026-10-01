"""Fetch the local keys of Chris's Tuya devices (TJ's feeder) once.

Reads TUYA_ACCESS_ID and TUYA_ACCESS_SECRET from .env, asks the Tuya cloud
for every linked device, and writes var/tuya/devices.json. The file holds
the local keys, so it lives in var/ (gitignored) and this script never
prints a key. It only reads; nothing is sent to a device.

    .venv/bin/python tools/tuya_key.py
"""

import json
import os
import pathlib
import sys

import tinytuya

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "var" / "tuya" / "devices.json"


def env():
    values = {}
    for line in (ROOT / ".env").read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            values[k.strip()] = v.strip().strip('"').strip("'")
    return values


def main():
    e = env()
    key_id, secret = e.get("TUYA_ACCESS_ID"), e.get("TUYA_ACCESS_SECRET")
    if not key_id or not secret:
        sys.exit("Put TUYA_ACCESS_ID and TUYA_ACCESS_SECRET in .env first.")
    cloud = tinytuya.Cloud(apiRegion=e.get("TUYA_REGION", "us"),
                           apiKey=key_id, apiSecret=secret)
    if getattr(cloud, "error", None):
        sys.exit(f"Tuya refused the login: {cloud.error}")
    devices = cloud.getdevices(verbose=False)
    if not isinstance(devices, list):
        sys.exit(f"Tuya answered with an error: {devices}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(devices, indent=2))
    os.chmod(OUT, 0o600)
    for d in devices:
        has_key = "yes" if d.get("key") else "NO"
        print(f"{d.get('name')}  id={d.get('id')}  local key received: {has_key}")
    print(f"Wrote {len(devices)} device(s) to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
