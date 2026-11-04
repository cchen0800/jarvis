"""A renderer the fitter can steer: shapes met exactly by each ray, soft edges.

Every shape is an ellipsoid or a capsule (a tube with round ends), met by
each ray in closed form, so the picture is a smooth function of every
number and torch can say which way to nudge each one. An edge is soft over
`tau` pixels (a ray that passes near a shape covers part of the pixel), and
the shapes are laid front to back by depth.

The camera sits at the origin looking down -z. A pixel's ray is
normalize(uv, -foc), uv = (v - .5) * (W/H, 1), v from the bottom left: the
same camera as the theme shaders.

Shapes come as tensors with a leading batch of frames B and a count N:
  ellipsoid: centre C [B,N,3], axes A [B,N,3,3] (column k is axis k, unit),
             semi-axes S [B,N,3]
  capsule:   ends a, b [B,M,3], radius r [B,M]
Each returns, per frame, shape and pixel [B,N,P]: depth, edge (pixels,
positive inside), the normal [B,N,P,3], and `along`, a place along the
shape (ellipsoid: the hit point on the unit sphere [B,N,P,3]; capsule:
0 at a to 1 at b).
"""
import math
import torch

EPS = 1e-9


def rays(W, H, foc, dev):
    ys, xs = torch.meshgrid(torch.arange(H, device=dev), torch.arange(W, device=dev), indexing="ij")
    vx = (xs.float() + .5) / W
    vy = 1 - (ys.float() + .5) / H
    u = torch.stack([(vx - .5) * (W / H), vy - .5], -1).reshape(-1, 2)
    d = torch.cat([u, -foc * torch.ones_like(u[:, :1])], -1)
    return d / d.norm(dim=-1, keepdim=True)


def ellipsoids(rd, C, A, S, foc, H, tip=0.):
    """tip (0 to under 1) narrows the end along axis 0 like an egg: the width
    there shrinks by 1 - tip, so the end stays round but tighter. The outline
    is taken across the shape's middle, square to the ray (exact for tip 0)."""
    o = -C                                                       # ray origin minus centre
    ol = torch.einsum("bnjk,bnj->bnk", A, o) / S                 # in unit-sphere space
    dl = torch.einsum("bnjk,pj->bnpk", A, rd) / S[:, :, None]
    a = (dl * dl).sum(-1)
    bq = (dl * ol[:, :, None]).sum(-1)
    ts = -bq / a                                                 # closest approach
    q = ol[:, :, None] + ts[..., None] * dl
    lq = q[..., 0].clamp(0, 1)
    sw = 1 - tip * lq * lq                                       # the width left at this length
    h = (q[..., 0] ** 2 + (q[..., 1] ** 2 + q[..., 2] ** 2) / (sw * sw)).add(EPS).sqrt()
    hit = h < 1
    half = (1 - h * h).clamp_min(1e-10).sqrt() * torch.rsqrt(a)  # half the way through
    t = torch.where(hit, ts - half, ts)
    pl = torch.where(hit[..., None], q - half[..., None] * dl, q / h[..., None])
    n = torch.einsum("bnjk,bnpk->bnpj", A, pl / S[:, :, None])
    n = n * torch.rsqrt((n * n).sum(-1, keepdim=True).clamp_min(EPS))
    qn = q / h[..., None]
    scale = ((qn * S[:, :, None]) ** 2).sum(-1).add(EPS).sqrt()
    depth = t * (-rd[:, 2])
    edge = (1 - h) * scale * foc * H / depth.clamp_min(1e-3)
    # How squarely the point faces the ray in the unit sphere's own space:
    # 1 in the middle of the shape's outline, 0 at the outline, so rings of
    # it follow the outline whatever way the shape is turned.
    face = -(pl * dl).sum(-1) * torch.rsqrt(a)
    return depth, edge, n, pl, face


def capsules(rd, a, b, r, foc, H):
    ba = b - a
    oa = -a
    baba = (ba * ba).sum(-1)[:, :, None]
    bard = torch.einsum("bmj,pj->bmp", ba, rd)
    baoa = (ba * oa).sum(-1)[:, :, None]
    rdoa = torch.einsum("bmj,pj->bmp", oa, rd)
    oaoa = (oa * oa).sum(-1)[:, :, None]
    rr = (r * r)[:, :, None]
    # The exact hit (Inigo Quilez's capsule): the body, else a round end.
    qa = baba - bard * bard
    qb = baba * rdoa - baoa * bard
    qc = baba * oaoa - baoa * baoa - rr * baba
    hh = qb * qb - qa * qc
    tb = (-qb - hh.clamp_min(1e-12).sqrt()) / qa.clamp_min(1e-9)
    y = baoa + tb * bard
    body = (hh > 0) & (y > 0) & (y < baba)
    useA = y <= 0
    ocb = torch.where(useA[..., None], oa[:, :, None].expand(-1, -1, rd.shape[0], -1),
                      (-b)[:, :, None].expand(-1, -1, rd.shape[0], -1))
    b2 = (ocb * rd).sum(-1)
    c2 = (ocb * ocb).sum(-1) - rr
    h2 = b2 * b2 - c2
    tc = -b2 - h2.clamp_min(1e-12).sqrt()
    capok = (hh > 0) & ~body & (h2 > 0)
    # The closest approach of the ray's line to the axis, for the soft edge.
    den = (baba - bard * bard).clamp_min(1e-9)
    u = ((baoa - rdoa * bard) / den).clamp(0, 1)
    ts = u * bard - rdoa
    pts = ts[..., None] * rd - (a[:, :, None] + u[..., None] * ba[:, :, None])
    hd = (pts * pts).sum(-1).add(EPS).sqrt()
    hit = body | capok
    t = torch.where(body, tb, torch.where(capok, tc, ts))
    p = t[..., None] * rd
    uh = (((p - a[:, :, None]) * ba[:, :, None]).sum(-1) / baba).clamp(0, 1)
    axis = a[:, :, None] + uh[..., None] * ba[:, :, None]
    n = p - axis
    n = n * torch.rsqrt((n * n).sum(-1, keepdim=True).clamp_min(EPS))
    depth = t * (-rd[:, 2])
    edge = (r[:, :, None] - hd) * foc * H / depth.clamp_min(1e-3)
    return depth, edge, n, torch.where(hit, uh, u)


def composite(depth, alpha, colour, bg, soft=None):
    """Front to back. depth, alpha [B,N,P]; colour [B,N,P,3]; bg [3]. Returns the
    picture and how much of each pixel the shapes cover.

    soft [B,N,P] (no more than alpha) blends the shapes into each other: the
    colour is laid with soft and then scaled to the cover, and the cover
    against the ground still comes from alpha. A shape that fades out before
    its edge then melts into the shape behind it, but keeps a sharp edge
    against the ground. soft = alpha gives the plain lay."""
    order = depth.argsort(dim=1)
    al = alpha.gather(1, order)
    co = colour.gather(1, order[..., None].expand_as(colour))
    T = torch.cumprod(1 - al, 1)
    if soft is None:
        T0 = torch.cat([torch.ones_like(T[:, :1]), T[:, :-1]], 1)
        return (al[..., None] * T0[..., None] * co).sum(1) + T[:, -1, :, None] * bg, 1 - T[:, -1]
    sl = soft.gather(1, order)
    Ts = torch.cumprod(1 - sl, 1)
    w = sl * torch.cat([torch.ones_like(Ts[:, :1]), Ts[:, :-1]], 1)
    shape = (w[..., None] * co).sum(1) / w.sum(1).clamp_min(1e-6)[..., None]
    cover = 1 - T[:, -1]
    return shape * cover[..., None] + T[:, -1, :, None] * bg, cover


def to_lin(c):
    return torch.where(c <= .04045, c / 12.92, ((c + .055) / 1.055).clamp_min(1e-6) ** 2.4)


def to_srgb(c):
    c = c.clamp(0, 1)
    return torch.where(c <= .0031308, c * 12.92, 1.055 * c.clamp_min(1e-9) ** (1 / 2.4) - .055)


def palette(x, pos, col, smooth, linear=True):
    """A loop of colours: stop j at pos[j] (0 = pos[0] < ... < 1), colours col
    [M,3] in sRGB, blended in linear light; x counts loops (only its fraction
    matters). smooth (0..1) eases each blend. Written as a sum over the
    blends, not a lookup, so its gradient is quick."""
    xm = (x - torch.floor(x))[..., None]
    pe = torch.cat([pos[-1:] - 1, pos, pos[:1] + 1])
    ce = torch.cat([col[-1:], col, col[:1]])
    if linear:
        ce = to_lin(ce)
    a, b = pe[:-1], pe[1:]
    inside = ((xm >= a) & (xm < b)).to(x.dtype)
    u = ((xm - a) / (b - a)).clamp(0, 1)
    u = u + smooth * (u * u * (3 - 2 * u) - u)
    c = torch.einsum("...k,kc->...c", inside * (1 - u), ce[:-1]) + torch.einsum("...k,kc->...c", inside * u, ce[1:])
    return to_srgb(c) if linear else c


def rx(a):
    c, s, z, o = torch.cos(a), torch.sin(a), torch.zeros_like(a), torch.ones_like(a)
    return torch.stack([torch.stack([o, z, z], -1), torch.stack([z, c, -s], -1), torch.stack([z, s, c], -1)], -2)


def rz(a):
    c, s, z, o = torch.cos(a), torch.sin(a), torch.zeros_like(a), torch.ones_like(a)
    return torch.stack([torch.stack([c, -s, z], -1), torch.stack([s, c, z], -1), torch.stack([z, z, o], -1)], -2)


def blur(img, sigma):
    """A soft blur of [B,H,W,3] by sigma pixels (a tensor), for the coarse rounds."""
    if float(sigma) < .05:
        return img
    k = int(math.ceil(3 * float(sigma)))
    x = torch.arange(-k, k + 1, device=img.device, dtype=img.dtype)
    g = torch.exp(-x * x / (2 * sigma * sigma))
    g = g / g.sum()
    im = img.permute(0, 3, 1, 2)
    C = im.shape[1]
    im = torch.nn.functional.pad(im, (k, k, k, k), mode="replicate")
    im = torch.nn.functional.conv2d(im, g.view(1, 1, 1, -1).expand(C, 1, 1, -1), groups=C)
    im = torch.nn.functional.conv2d(im, g.view(1, 1, -1, 1).expand(C, 1, -1, 1), groups=C)
    return im.permute(0, 2, 3, 1)
