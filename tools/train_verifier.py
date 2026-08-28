#!/usr/bin/env python3
"""Teach the wake word one person's voice.

openwakeword ships a second gate: a small classifier over the base model's own
embeddings, trained on clips of one person saying the wake word against clips
of anyone else. It is the "learn my voice" every phone assistant has, and it
is the only real cure for a room that wakes on the television.

Until now there was no training set, because nothing in this repo wrote audio
to disk. ears.py now keeps every clip that fired the wake word in
var/wake_clips/, so the set builds itself just by using Jarvis.

    tools/train_verifier.py list                 # what you have to work with
    tools/train_verifier.py train                # build var/wake_verifier.pkl
    tools/train_verifier.py off                  # go back to the plain model

Sorting is the whole job and only Chris can do it. Move the clips that are NOT
him into var/wake_clips/other/ (the TV, a guest, a false trigger) and leave his
own in place. Twenty of each is enough to start; more is better.

ears.py picks the verifier up on its next restart and logs that it did.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import wave
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from homectl import config  # noqa: E402

CLIPS = config.APP_DIR / "var" / "wake_clips"
OTHER = CLIPS / "other"
OUT = config.APP_DIR / "var" / "wake_verifier.pkl"
MIN_EACH = 8


def _wavs(folder: Path) -> list[Path]:
    return sorted(p for p in folder.glob("*.wav") if p.is_file())


def _seconds(path: Path) -> float:
    try:
        with wave.open(str(path), "rb") as w:
            return w.getnframes() / float(w.getframerate())
    except Exception:
        return 0.0


def cmd_list() -> int:
    mine, theirs = _wavs(CLIPS), _wavs(OTHER) if OTHER.exists() else []
    print(f"{CLIPS}")
    print(f"  {len(mine):4d} clips said to be Chris "
          f"({sum(_seconds(p) for p in mine):.0f}s)")
    print(f"  {len(theirs):4d} clips in other/ "
          f"({sum(_seconds(p) for p in theirs):.0f}s)")
    if len(mine) < MIN_EACH or len(theirs) < MIN_EACH:
        print(f"\nNeed at least {MIN_EACH} of each. Play them back, then move "
              f"anything that is not Chris into {OTHER}.")
    else:
        print("\nReady. Run: tools/train_verifier.py train")
    print(f"\nverifier: {'installed' if OUT.exists() else 'not installed'} "
          f"({OUT})")
    return 0


def cmd_train(force: bool) -> int:
    mine, theirs = _wavs(CLIPS), _wavs(OTHER) if OTHER.exists() else []
    if not force and (len(mine) < MIN_EACH or len(theirs) < MIN_EACH):
        print(f"Not enough clips: {len(mine)} his, {len(theirs)} other. "
              f"Need {MIN_EACH} of each, or pass --force.")
        return 1
    try:
        from openwakeword.custom_verifier_model import train_custom_verifier
    except Exception as e:
        print(f"openwakeword is not installed here ({e}). Run this on the "
              f"Mini, where the ears live.")
        return 1
    if OUT.exists():
        shutil.copy2(OUT, OUT.with_suffix(".pkl.bak"))
    train_custom_verifier(
        positive_reference_clips=[str(p) for p in mine],
        negative_reference_clips=[str(p) for p in theirs],
        output_path=str(OUT),
        model_name="hey_jarvis")
    print(f"wrote {OUT} from {len(mine)} positive and {len(theirs)} negative "
          f"clips.\nRestart the ears to use it:\n"
          f"  launchctl kickstart -k gui/$(id -u)/com.chris.jarvis-ears")
    return 0


def cmd_off() -> int:
    if OUT.exists():
        OUT.rename(OUT.with_suffix(".pkl.off"))
        print(f"verifier parked at {OUT.with_suffix('.pkl.off')}. Restart the "
              f"ears to fall back to the plain wake model.")
    else:
        print("no verifier installed.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("list")
    train = sub.add_parser("train")
    train.add_argument("--force", action="store_true",
                       help="train on fewer clips than is sensible")
    sub.add_parser("off")
    args = ap.parse_args()
    if args.cmd == "train":
        return cmd_train(args.force)
    if args.cmd == "off":
        return cmd_off()
    return cmd_list()


if __name__ == "__main__":
    raise SystemExit(main())
