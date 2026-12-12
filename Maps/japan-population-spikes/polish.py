"""Title, place labels and credits on top of the rayshader render.

python polish.py      ->  japan_population_density.png      (cream / plum)
python polish.py red  ->  japan_population_density_red.png  (white / red)
Label anchors come from label_positions.csv (written by the R script).
"""
import csv
import sys
from PIL import Image, ImageChops, ImageDraw, ImageFont

F = "C:/Windows/Fonts/"
INK = (62, 58, 62)
SOFT = (125, 117, 125)
RED = sys.argv[1:] == ["red"]
CREAM = (255, 255, 255) if RED else (251, 246, 242)

raw = Image.open("japan_population_raw.png").convert("RGB")
g = raw.getpixel((10, 10))  # empty ground


def levels(im, target):
    """Rescale each channel so the ground color lands on `target`."""
    return Image.merge("RGB", [b.point(lambda v, k=c / max(gv, 1): min(255, round(v * k)))
                               for b, c, gv in zip(im.split(), target, g)])


# The render is lit under a dim grey sky for contrast; the empty ground
# becomes the page color.
img = levels(raw, CREAM)

if RED:
    # Recolor in post, no re-render. Land is toned so a bare plain sits at
    # LAND grey instead of clipping to the white page, then every hue turns
    # crimson. Value (lighting, shadows) is kept, so dark peaks go deep red.
    LAND = 214
    land = levels(raw, (LAND,) * 3)
    h, s_, v = land.convert("HSV").split()
    h = h.point(lambda _: 247)  # ~348 deg, the flag crimson #BC002D
    s_ = s_.point(lambda x: max(0, min(255, round((x - 14) * 1.8))))
    land = Image.merge("HSV", (h, s_, v)).convert("RGB")
    # Land mask: how far each raw pixel is from the ground color, soft edge.
    dist = ImageChops.difference(raw, Image.new("RGB", raw.size, g)).convert("L")
    alpha = dist.point(lambda d: max(0, min(255, (d - 2) * 40)))
    img = Image.composite(land, Image.new("RGB", raw.size, CREAM), alpha)

# Crop to the map with even margins (title lives in the empty Sea of Japan).
diff = ImageChops.difference(img, Image.new("RGB", img.size, CREAM)).convert("L")
x0, y0, x1, y1 = diff.point(lambda v: 255 if v > 10 else 0).getbbox()
m = 140
box = (max(0, x0 - m), max(0, y0 - m - 60), min(img.width, x1 + m), min(img.height, y1 + m))
img = img.crop(box)
W, H = img.size
d = ImageDraw.Draw(img)
u = W / 1000  # layout unit

light = lambda s: ImageFont.truetype(F + "segoeuil.ttf", round(s * u))
bold = ImageFont.truetype(F + "segoeuib.ttf", round(96 * u))

# Title block, top left over the Sea of Japan
d.text((60 * u, 70 * u), "POPULATION DENSITY MAP", font=light(17), fill=SOFT, anchor="ls")
d.text((54 * u, 80 * u), "JAPAN", font=bold, fill=INK, anchor="lt")

# Place labels: cities sit up-left of their peak like the France original;
# names in RIGHT go up-right instead to clear a taller neighbor.
RIGHT = {"SENDAI", "NAGOYA"}
nudge = {"OKINAWA": (60, 8)}  # (dx, dy) in layout units
city, sea = light(15), light(17)
with open("label_positions.csv") as f:
    for r in csv.DictReader(f):
        dx, dy = nudge.get(r["name"], (0, 0))
        x = float(r["sx"]) - box[0] + dx * u
        y = float(r["sy"]) - box[1] + dy * u
        if r["kind"] == "city":
            if r["name"] in RIGHT:
                d.text((x + 6 * u, y - 4 * u), r["name"], font=city, fill=INK, anchor="ls")
            else:
                d.text((x - 6 * u, y - 4 * u), r["name"], font=city, fill=INK, anchor="rs")
        else:
            d.text((x, y), r["name"], font=sea, fill=SOFT, anchor="mm")

small = light(11)
d.text((W - 50 * u, H - 64 * u), "DATA: KONTUR POPULATION 2022 (400 M HEXAGONS)", font=small, fill=SOFT, anchor="rs")
d.text((W - 50 * u, H - 44 * u), "RENDERED IN R WITH RAYSHADER", font=small, fill=SOFT, anchor="rs")

img.save("japan_population_density_red.png" if RED else "japan_population_density.png", optimize=True)
print("saved", W, H, "crop", box)
