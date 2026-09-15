#!/usr/bin/env python3
"""Install the pinned speech gate atomically; verify its actual inference API."""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "var/models/silero_vad.onnx"
URL = ("https://raw.githubusercontent.com/snakers4/silero-vad/"
       "867c2aa692646a1f1de3e94a15c9dd9f614c0acb/src/silero_vad/data/silero_vad.onnx")
SHA256 = "1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3"


def verify(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError("speech model checksum mismatch")
    import numpy as np
    import onnxruntime as ort
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.log_severity_level = 3
    model = ort.InferenceSession(str(path), sess_options=opts,
                                providers=["CPUExecutionProvider"])
    prob, state = model.run(None, {"input": np.zeros((1, 576), np.float32),
                                  "state": np.zeros((2, 1, 128), np.float32),
                                  "sr": np.array(16000, np.int64)})
    if not np.isfinite(prob).all() or state.shape != (2, 1, 128):
        raise ValueError("speech model failed inference check")


def install():
    if DEST.exists():
        try:
            verify(DEST)
            print("speech model present, checksum and inference verified")
            return
        except ValueError:
            pass
    DEST.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=DEST.parent, suffix=".onnx")
    path = Path(name)
    try:
        with os.fdopen(fd, "wb") as f, urllib.request.urlopen(URL, timeout=30) as response:
            data = response.read(10 * 1024 * 1024 + 1)
            if len(data) > 10 * 1024 * 1024:
                raise ValueError("speech model download too large")
            f.write(data)
        verify(path)
        os.replace(path, DEST)
        print("speech model installed; checksum and inference verified")
    finally:
        path.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        install()
    except Exception as e:
        print(f"voice model installation failed: {type(e).__name__}: {e}", file=sys.stderr)
        raise SystemExit(1)
