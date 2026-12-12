"""Recolor the finished render lavender->pink  =>  blue->yellow, no re-render.
Each pixel's chromaticity is matched back to the original texture ramp to recover its
density position t; the new ramp is applied at t and the pixel's own shading is kept.
usage: python recolor.py in.png out.png"""
import sys
import numpy as np
from PIL import Image

src, dst = sys.argv[1:3]
hexrgb = lambda s: np.array([int(s[i:i + 2], 16) for i in (1, 3, 5)], float) / 255
ramp = lambda stops, n=256: np.stack([np.interp(np.linspace(0, 1, n), [p for p, _ in stops],
                                                [hexrgb(c)[k] for _, c in stops]) for k in range(3)], 1)

old = ramp([(0, "#ddd8f3"), (.25, "#c0b8ee"), (.5, "#d79be0"), (.75, "#e15fae"), (1, "#b5126b")])
new = ramp([(0, "#8db6dc"), (.3, "#4f8cc9"), (.55, "#14589b"), (.68, "#6f9fb0"), (.8, "#fecc02"), (1, "#f5b800")])

im = np.asarray(Image.open(src).convert("RGB")).astype(np.float32) / 255
mx = im.max(2, keepdims=True)
sat = (mx - im.min(2, keepdims=True)) / np.maximum(mx, 1e-3)
chrom = im / np.maximum(mx, 1e-3)
old_ch = (old / old.max(1, keepdims=True)).astype(np.float32)

flat = chrom.reshape(-1, 3)
t = np.empty(len(flat), np.int32)
for i in range(0, len(flat), 400000):  # chunked nearest-chromaticity match
    d = ((flat[i:i + 400000, None, :] - old_ch[None]) ** 2).sum(2)
    t[i:i + 400000] = d.argmin(1)
t = t.reshape(im.shape[:2])

shade = mx / old.max(1)[t][..., None]  # how bright this pixel is vs its flat texture colour
blue = np.clip(new[t] * shade, 0, 1)
# pink end of the old ramp reads as red-minus-blue; that is where the yellow goes
f = (im[..., 0:1] - im[..., 2:3]) / np.maximum(mx, 1e-3)
p = np.clip((f - 0.005) / 0.13, 0, 1)
yellow = np.clip(hexrgb("#fecc02") * np.clip(mx / 0.88, 0, 1.1), 0, 1)
rec = blue * (1 - p) + yellow * p
# paper is warm and barely saturated; lavender and its shadows lean blue; pink is saturated
colored = (im[..., 2:3] >= im[..., 0:1] - 0.02) | (sat > 0.15)
# paper noise flips isolated pixels into "colored"; keep only pixels inside solid colored regions
from scipy.ndimage import uniform_filter
solid = uniform_filter(colored[..., 0].astype(np.float32), 9) > 0.5
w = (colored[..., 0] & (solid | (sat[..., 0] > 0.15))).astype(np.float32)[..., None]  # thin pink spike tips are not "solid"
out = im * (1 - w) + rec * w
Image.fromarray((out * 255).astype(np.uint8)).save(dst)
