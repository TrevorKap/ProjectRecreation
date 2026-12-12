"""Flatten the render's light falloff so the bare ground becomes the cream paper colour,
then lift the pitch-black shadows toward a warm grey (the Italia reference has soft ones).
usage: python post.py in.png out.png"""
import sys
import numpy as np
from PIL import Image

src, dst = sys.argv[1:3]
im = np.asarray(Image.open(src).convert("RGB")).astype(float)
h, w, _ = im.shape
cream = np.array([0xFC, 0xF5, 0xF1], float)

yy, xx = np.mgrid[0:h, 0:w]
x, y = xx / w, yy / h
ground = (x < 0.22) | (x > 0.80) | (y < 0.25)  # nothing but backdrop out there
terms = lambda x, y: np.stack([np.ones_like(x), x, y, x * x, x * y, y * y], -1)
A = terms(x[ground], y[ground])
sel = np.random.default_rng(0).choice(len(A), 200000, replace=False)
T = terms(x, y)
model = np.empty_like(im)
for c in range(3):
    coef, *_ = np.linalg.lstsq(A[sel], im[..., c][ground][sel], rcond=None)
    model[..., c] = T @ coef
model = np.clip(model, 30, None)
out = np.clip(im * cream / model, 0, 255) / 255

floor = np.array([0.30, 0.27, 0.33])  # darkest shadow colour
out = floor + (1 - floor) * out
Image.fromarray((out * 255).astype(np.uint8)).save(dst)
print("ground range", model.min(axis=(0, 1)).round(), model.max(axis=(0, 1)).round())
