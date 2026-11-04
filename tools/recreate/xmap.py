"""Read each reel pixel back to its place on the colour loop.

xmap(frames_uint8, pos, col, smooth) -> (cos, sin of 2 pi x) [N,H,W,2] and a
confidence [N,H,W]: 1 where the colour lies close to the loop, falling to 0
where it lies far (the soft edge against the ground, odd blends).
"""
import numpy as np
import torch
from render import palette


def xmap(a, pos, col, smooth, K=512, dev="cpu"):
    with torch.no_grad():
        xs = torch.arange(K, device=dev, dtype=torch.float32) / K
        curve = palette(xs, pos.to(dev), col.to(dev), smooth.to(dev)) * 255        # K x 3
        im = torch.tensor(a.astype(np.float32), device=dev)
        out, conf = [], []
        for f in range(len(im)):
            d = ((im[f][:, :, None, :] - curve[None, None]) ** 2).sum(-1)
            dmin, k = d.min(-1)
            x = k.float() / K
            out.append(torch.stack([torch.cos(2 * np.pi * x), torch.sin(2 * np.pi * x)], -1))
            conf.append(torch.clamp(1 - dmin.sqrt() / 40, 0, 1))
        bgm = (im - torch.tensor([206., 215., 234.], device=dev)).abs().sum(-1) < 24
        conf = torch.stack(conf) * (~bgm)
        return torch.stack(out), conf
