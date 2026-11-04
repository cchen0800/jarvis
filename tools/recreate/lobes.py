"""The petals' proportions on a picture of the flower: python3 lobes.py IMG...

The proportion method (Chris, 2026-10-30: "make the petals this shape
exactly, i want you to use the proportion method again"): measure the same
ratios on the reel and on a drawing of the theme at the same moment, and
change the petal until they agree. Rows 260 to 1500 keep clear of the phone
app's overlays in this recording. Set BLUE=1 when the stem is blue at that
moment: it then comes off by colour and the lobes in front of it count.

Head = not ground, minus blue in the stem's band, biggest piece. Along its
lower edge, in the middle 70% of the head: the lobe bottoms (lowest points,
at least 4% of the head's width apart and standing out by 0.8%), the median
gap between neighbouring lobe bottoms (one lobe's width), the median hang
(lobe bottom below the highest point between two lobes) and the median
roundness (radius of the bottom curve, over the lobe's width)."""
import os, sys, numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter1d, binary_opening, label
from scipy.signal import find_peaks
BG = np.array([206, 215, 234], np.float32)
for path in sys.argv[1:]:
    im = np.asarray(Image.open(path).convert("RGB")).astype(np.float32)[260:1500]
    H, W = im.shape[:2]
    mask = np.abs(im - BG).sum(-1) > 40
    yb = np.nonzero(mask)[0].max(); cols = np.nonzero(mask[yb - 37])[0]; s0, s1 = cols.min(), cols.max()
    blue = (im[..., 2] > im[..., 0] + 15) & (im[..., 2] > im[..., 1] + 15)
    head = mask.copy()
    # A blue stem comes off by colour; any other stem, cut its band out
    # under the head and leave those columns out of the lobe count.
    stem_blue = os.environ.get("BLUE") == "1" or blue[yb - 120:yb - 37, s0 + 5:s1 - 5].mean() > .8
    if stem_blue:
        head[:, s0 - 8:s1 + 8] &= ~blue[:, s0 - 8:s1 + 8]
    else:
        side = [x for x in range(W) if (x < s0 - 8 or x > s1 + 8) and mask[:, x].any()]
        lowside = max(np.nonzero(mask[:, x])[0].max() for x in side)
        head[lowside + 1:, s0 - 8:s1 + 8] = False
    head = binary_opening(head, iterations=2)
    lab, n = label(head); head = lab == 1 + np.argmax(np.bincount(lab.ravel())[1:])
    hy, hx = np.nonzero(head); x0, x1 = hx.min(), hx.max(); hw = x1 - x0; top = hy.min()
    prof = np.array([np.nonzero(head[:, x])[0].max() if head[:, x].any() else top for x in range(x0, x1 + 1)], float)
    prof = gaussian_filter1d(prof, 2)
    c0, c1 = int(.15 * hw), int(.85 * hw)
    seg = prof[c0:c1]
    pk, _ = find_peaks(seg, distance=int(.04 * hw), prominence=.008 * hw)
    if not stem_blue:
        band = (np.arange(c0, c1) + x0 >= s0 - 30) & (np.arange(c0, c1) + x0 <= s1 + 30)
        pk = np.array([q for q in pk if not band[q]])
    gaps = np.diff(pk)
    hangs, rads = [], []
    for i in range(len(pk) - 1):
        nb = pk[i] + np.argmin(seg[pk[i]:pk[i + 1]])
        hangs.append(((seg[pk[i]] + seg[pk[i + 1]]) / 2 - seg[nb]))
    for p in pk:
        w = int(np.median(gaps) // 4) if len(gaps) else 10
        lo, hi = max(p - w, 0), min(p + w + 1, len(seg))
        c2 = np.polyfit(np.arange(lo, hi) - p, seg[lo:hi], 2)[0]
        rads.append(1 / (2 * abs(c2)))
    g = np.median(gaps) if len(gaps) else np.nan
    print(f"{path.split('/')[-1]:14s} {'blue stem' if stem_blue else 'stem cut '} head {hw}px tall {(prof.max() - top) / hw:.2f} | lobes {len(pk)} | lobe width {g / hw:.3f} of head"
          f" | hang {np.median(hangs) / g:.2f} of lobe width | bottom radius {np.median(rads) / g:.2f} of lobe width")
