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
    tools/train_verifier.py sort                 # tell his clips from strangers
    tools/train_verifier.py strangers            # make voices that are not his
    tools/train_verifier.py train                # build var/wake_verifier.pkl
    tools/train_verifier.py off                  # go back to the plain model

Sorting used to be the whole job, and it used to be Chris's: play back three
hundred clips and move the ones that are not him. `sort` does it with the
voice fingerprint in homectl/voices.py, which has heard him fourteen hundred
times and can tell. Anything it is unsure about goes to unsure/ rather than
into either pile, because a wrong label is worse than a missing clip.

`strangers` fills the other half. A verifier learns the difference between two
sets, and by the time there were three hundred clips of Chris there were five
of anybody else: he lives alone and the wake word rarely fires by accident.
This says the wake word in every voice the Mac has, which are not Chris and
not each other. They are cleaner than a television, so they are a floor and
not a substitute: real strangers arrive on their own and `sort` files them.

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
UNSURE = CLIPS / "unsure"
OUT = config.APP_DIR / "var" / "wake_verifier.pkl"
MIN_EACH = 8
# Below this the pile has no middle worth trusting: a handful of clips can be
# half one person and half another, and then the mean is nobody.
MIN_SORT = 30

# The Mac's own voices, minus the ones that are not people. Bells, Boing,
# Bubbles, Cellos, Organ, Trinoids, Wobble and Zarvox are sound effects, and
# teaching the wake word to reject a novelty synthesiser teaches it nothing
# about the room. These are the ones that read as somebody talking.
STRANGERS = ["Albert", "Aman", "Fred", "Junior", "Karen", "Kathy", "Moira",
             "Ralph", "Rishi", "Samantha", "Tara", "Tessa", "Daniel", "Alex"]
# Said at three speeds, because a stranger in a hurry and a stranger taking
# their time are different sounds, and one clip per voice is a thin set.
STRANGER_RATES = (150, 190, 230)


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


def _read(path: Path):
    import numpy as np
    with wave.open(str(path), "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)


def _middle_of(vecs, rounds: int = 3):
    """The centre of the pile, ignoring whatever is out at the edges.

    Deliberately NOT the live fingerprint in homectl/voices.py. That one moves:
    it learns a little from every sentence Chris says, so scoring three hundred
    clips against it gives a different answer every few minutes. Sorting the
    same clips twice gave 5 strangers, then 11, then 6, and nothing about the
    clips had changed.

    The pile answers the question by itself. It is 97% one person, so the mean
    IS that person, and two rounds of dropping the outliers and re-taking the
    mean sharpens it. Same clips in, same answer out, every time, with no
    dependency on how talkative he has been today.
    """
    import numpy as np
    centre = np.mean(vecs, axis=0)
    centre = centre / max(float(np.linalg.norm(centre)), 1e-6)
    for _ in range(rounds):
        near = [v for v in vecs if float(np.dot(v, centre)) >= 0.80]
        if len(near) < len(vecs) // 2:
            break              # no majority to be the middle of; keep what we have
        centre = np.mean(near, axis=0)
        centre = centre / max(float(np.linalg.norm(centre)), 1e-6)
    return centre


def cmd_sort(dry: bool) -> int:
    """Put every clip in the pile it belongs in.

    Three piles, not two. A clip the fingerprint is unsure about is worth less
    than nothing in either training set: it teaches the verifier that his
    voice and a stranger's are the same thing. It goes to unsure/ and waits
    for a person.
    """
    import numpy as np
    from homectl import voices
    paths, vecs = [], []
    quiet = 0
    for path in _wavs(CLIPS):
        vec = voices.embed(_read(path))
        if vec is None:
            quiet += 1                    # nothing to judge; leave it alone
            continue
        paths.append(path)
        vecs.append(vec)
    if len(vecs) < MIN_SORT:
        print(f"only {len(vecs)} clips: too few to tell a pile from an "
              f"outlier. Use Jarvis for a while first.")
        return 1
    centre = _middle_of(vecs)
    OTHER.mkdir(parents=True, exist_ok=True)
    UNSURE.mkdir(parents=True, exist_ok=True)
    kept = moved = unsure = 0
    for path, vec in zip(paths, vecs):
        score = float(np.dot(vec, centre))
        if score >= voices.MATCH:
            kept += 1
            continue
        dest, which = ((OTHER, "moved") if score < voices.NEW_BELOW
                       else (UNSURE, "unsure"))
        if which == "moved":
            moved += 1
        else:
            unsure += 1
        if not dry:
            path.rename(dest / path.name)
    name = voices.name_of(voices.primary()) or "the usual voice"
    print(f"{kept} clips are {name}")
    print(f"{moved} are somebody else -> {OTHER.name}/")
    print(f"{unsure} are too close to call -> {UNSURE.name}/")
    if quiet:
        print(f"{quiet} had too little voice in them to judge; left in place")
    if dry:
        print("\n(nothing moved: this was --dry)")
    return 0


def cmd_strangers(count: int) -> int:
    """Say the wake word in voices that are not his.

    A verifier learns a difference, so it needs both sides. Chris lives alone
    and the wake word rarely fires by accident, so after months of use there
    were 332 clips of him and 5 of anybody else.

    Honest about what this is: these are cleaner than a television and they
    all come from one synthesiser, so they teach the shape of "not his voice"
    and not the shape of a room. That is a floor to start from. Real strangers
    arrive on their own, and `sort` files them next to these.
    """
    import subprocess
    import tempfile
    OTHER.mkdir(parents=True, exist_ok=True)
    made = failed = 0
    for voice in STRANGERS:
        for rate in STRANGER_RATES:
            if made >= count:
                break
            out = OTHER / f"say-{voice.lower()}-{rate}.wav"
            with tempfile.TemporaryDirectory() as tmp:
                aiff = Path(tmp) / "v.aiff"
                try:
                    subprocess.run(["say", "-v", voice, "-r", str(rate),
                                    "-o", str(aiff), "hey jarvis"],
                                   check=True, capture_output=True, timeout=20)
                    # The same shape the real clips arrive in: 16 kHz, mono,
                    # 16-bit. A verifier fed a different sample rate is
                    # learning the resampler, not the voice.
                    subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@16000",
                                    "-c", "1", str(aiff), str(out)],
                                   check=True, capture_output=True, timeout=20)
                except Exception:
                    failed += 1
                    continue
            made += 1
    print(f"wrote {made} stranger clips to {OTHER}")
    if failed:
        print(f"{failed} voices are not installed on this Mac; skipped")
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
    sort = sub.add_parser("sort")
    sort.add_argument("--dry", action="store_true",
                      help="say what would move, and move nothing")
    strangers = sub.add_parser("strangers")
    strangers.add_argument("--count", type=int, default=40,
                           help="how many to make. 8 is the minimum that "
                                "trains; more is better")
    train = sub.add_parser("train")
    train.add_argument("--force", action="store_true",
                       help="train on fewer clips than is sensible")
    sub.add_parser("off")
    args = ap.parse_args()
    if args.cmd == "sort":
        return cmd_sort(args.dry)
    if args.cmd == "strangers":
        return cmd_strangers(args.count)
    if args.cmd == "train":
        return cmd_train(args.force)
    if args.cmd == "off":
        return cmd_off()
    return cmd_list()


if __name__ == "__main__":
    raise SystemExit(main())
