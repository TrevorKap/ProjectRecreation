"""Poster layout for render.png: title, city labels with leader lines, credits.
Usage: python compose.py          -> lavender/rose on cream (as rendered)
       python compose.py green    -> recolored to green on white, no re-render
"""
import csv
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont

GREEN = "green" in sys.argv[1:]

render = Image.open("render.png").convert("RGB")
W, H0 = render.size
s = W / 1500  # offsets below are tuned in 1500-px preview units
CREAM = (255, 255, 255) if GREEN else (251, 246, 243)

# white-balance: the four corners are bare ground, map their median to cream
corners = [render.crop(b) for b in [(0, 0, 40, 40), (W - 40, 0, W, 40),
                                     (0, H0 - 40, 40, H0), (W - 40, H0 - 40, W, H0)]]
med = [sorted(v for c in corners for v in c.getchannel(i).get_flattened_data())[800] for i in range(3)]
render = Image.merge("RGB", [render.getchannel(i).point(lambda v, g=CREAM[i] / med[i]: min(255, v * g))
                             for i in range(3)])

# map extent = lavender pixels (blue above red); ground is cream (red above blue)
r_, _, b_ = render.split()
mask = ImageChops.subtract(b_, r_).point(lambda v: 255 if v > 4 else 0)
_, y0, _, y1 = mask.getbbox()
crop_top = max(0, y0 - int(100 * s))
render = render.crop((0, crop_top, W, min(H0, y1 + int(30 * s))))
H = render.height

if GREEN:
    # Lavender floor and rose spikes all sit in the purple/pink hue band; swing
    # that band to one green and darken with saturation so the faint floor goes
    # near-white and the densest tips go forest green. Ground and shadows
    # (warm grays, other hues) are left alone.
    hsv = np.asarray(render.convert("HSV")).astype(np.float32)
    h, sat, val = hsv[..., 0], hsv[..., 1] / 255, hsv[..., 2]
    band = ((h >= 160) | (h <= 3)) & (sat > 0.03)  # skip neutral white/gray ground
    h[band] = 104  # ~147 degrees
    # +30 saturation and a 6% darken lift the near-white floor off the
    # white ground; spikes keep their relative depth
    val[band] *= 0.94 * (1 - 0.42 * sat[band])
    hsv[..., 1][band] = np.minimum(255, hsv[..., 1][band] * 1.25 + 30)
    hsv[..., 2] = val
    render = Image.fromarray(hsv.clip(0, 255).astype(np.uint8), "HSV").convert("RGB")

TOP, BOTTOM = int(200 * s), int(100 * s)

# bands stretch the render's own edge rows so any light falloff has no seam
poster = Image.new("RGB", (W, H + TOP + BOTTOM), CREAM)
poster.paste(render.crop((0, 0, W, 1)).resize((W, TOP)), (0, 0))
poster.paste(render, (0, TOP))
poster.paste(render.crop((0, H - 1, W, H)).resize((W, BOTTOM)), (0, TOP + H))
BG = CREAM
d = ImageDraw.Draw(poster)
INK, LINE = (58, 58, 58), (120, 120, 120)


def font(size, weight):
    f = ImageFont.truetype("fonts/Inter.ttf", int(size * s))
    f.set_variation_by_name(weight)
    return f


def centered(text, y, f, fill=INK, spacing=0):
    w = d.textlength(text, font=f) + spacing * (len(text) - 1)
    x = (poster.width - w) / 2
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill)
        x += d.textlength(ch, font=f) + spacing


centered("POPULATION DENSITY MAP", 62 * s, font(15, "Regular"), spacing=1.2 * s)
centered("MEXICO", 82 * s, font(96, "Bold"), spacing=-1 * s)

# name: (dx, dy) label offset from the city's base in preview px
OFFSETS = {
    "TIJUANA": (0, -70), "CIUDAD JUÁREZ": (0, -75), "HERMOSILLO": (-95, -40),
    "CHIHUAHUA": (60, -70), "CULIACÁN": (-110, 30), "MONTERREY": (110, -95),
    "GUADALAJARA": (-120, 40), "LEÓN": (-60, -110), "CIUDAD DE MÉXICO": (40, -150),
    "PUEBLA": (90, 95), "VERACRUZ": (100, -70), "ACAPULCO": (-80, 70),
    "MÉRIDA": (-20, -80), "CANCÚN": (0, -90),
}
lab = font(14, "Regular")
for r in csv.DictReader(open("cities.csv", encoding="utf-8")):
    if r["name"] not in OFFSETS:
        continue
    dx, dy = (v * s for v in OFFSETS[r["name"]])
    ax, ay = float(r["fx"]) * W, float(r["fy"]) * H0 - crop_top + TOP
    lx, ly = ax + dx, ay + dy
    tw = d.textlength(r["name"], font=lab)
    th = 14 * s
    # text box sits beyond the end of the leader line
    if abs(dx) > abs(dy):
        tx = lx + 6 * s if dx > 0 else lx - 6 * s - tw
        ty = ly - th * 0.6
    else:
        tx = lx - tw / 2
        ty = ly - th - 6 * s if dy < 0 else ly + 4 * s
    tx = min(max(tx, 20 * s), W - tw - 20 * s)
    d.line([(ax, ay), (lx, ly)], fill=LINE, width=max(1, int(0.8 * s)))
    pad = 4 * s
    px = poster.getpixel((int(tx + tw / 2), int(ty + th / 2)))
    box = px if px[0] >= px[2] else BG  # match ground tint; cream over the map
    d.rectangle([tx - pad, ty - pad, tx + tw + pad, ty + th + pad], fill=box)
    d.text((tx, ty), r["name"], font=lab, fill=INK)

cred = font(10, "Regular")
y0 = poster.height - 78 * s
centered("DATA: KONTUR POPULATION 2022, 400 M HEXAGONS", y0, cred, spacing=0.6 * s)
centered("RENDERED IN R WITH RAYSHADER", y0 + 18 * s, cred, spacing=0.6 * s)
centered("SPIKE HEIGHT CAPPED AT 25,000 PEOPLE PER HEXAGON", y0 + 36 * s, cred, fill=(120, 120, 120), spacing=0.6 * s)

poster.save("mexico_population_density_green.png" if GREEN else "mexico_population_density.png")
print(poster.size)
