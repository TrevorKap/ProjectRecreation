from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops
import numpy as np
F = lambda n, s: ImageFont.truetype(f"C:/Windows/Fonts/{n}", s)
serif_i, sans = F("timesi.ttf", 54), F("arial.ttf", 44)
W = 2600

def panel(name):
    im = Image.open(f"cache/final_{name}.png").convert("RGBA")
    im = im.crop(im.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox())
    s = (W - 500) / im.width; im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    pad = 160
    canvas = Image.new("RGBA", (W, im.height + 2 * pad), (255, 255, 255, 255))
    a = Image.new("L", canvas.size, 0); a.paste(im.getchannel("A"), (250, pad))
    sh = ImageChops.offset(a, -90, 70).filter(ImageFilter.GaussianBlur(55)).point(lambda v: int(v * .5))
    canvas.paste(Image.new("RGBA", canvas.size, (90, 90, 90, 255)), (0, 0), sh)
    canvas.alpha_composite(im, (250, pad))
    return canvas.convert("RGB")

p1, p2, p3 = panel("sat"), panel("class"), panel("tree")
items = [("#1b6b4f", "Tree cover"), ("#8a6240", "Shrubland"), ("#88b560", "Grassland"), ("#5f9c86", "Alpine meadow"),
         ("#c9ae92", "Bare/sparse"), ("#8d8d93", "Alpine rock and talus"), ("#f4f8fa", "Glaciers and snow"), ("#1b7fc4", "Permanent water")]
LH = 330
leg = Image.new("RGB", (W, LH), "white"); d = ImageDraw.Draw(leg)
cw = (W - 200) // 4
for i, (col, lab) in enumerate(items):
    x, y = 100 + (i % 4) * cw, 70 + (i // 4) * 130
    d.rectangle([x, y, x + 62, y + 62], fill=col, outline="#555" if col == "#f4f8fa" else None, width=2)
    d.text((x + 90, y - 6), lab, font=serif_i, fill="#222")

# colorbar on panel 3
d3 = ImageDraw.Draw(p3); bx, by, bw, bh = W - 320, 150, 60, 560
stops = np.array([[247,252,245],[199,233,192],[116,196,118],[35,139,69],[0,68,27]], "float32")
for k in range(bh):
    v = 1 - k / bh; c = [np.interp(v, np.linspace(0, 1, 5), stops[:, j]) for j in range(3)]
    d3.line([bx, by + k, bx + bw, by + k], fill=tuple(int(x) for x in c))
d3.rectangle([bx, by, bx + bw, by + bh], outline="#444", width=2)
for v in (0, .25, .5, .75, 1):
    y = by + (1 - v) * bh; d3.line([bx + bw, y, bx + bw + 14, y], fill="#444", width=2)
    d3.text((bx + bw + 24, y - 22), f"{v:g}", font=sans, fill="#222")
d3.text((bx - 20, by - 75), "Tree cover", font=sans, fill="#222")

TH = 420
title = Image.new("RGB", (W, TH), "white"); dt = ImageDraw.Draw(title)
dt.text((150, 120), "North Cascades National Park", font=F("times.ttf", 150), fill="#1a1a1a")
dt.text((156, 300), "Satellite view, land cover and tree cover in 3D", font=serif_i, fill="#555")
H = TH + p1.height + p2.height + LH + p3.height
out = Image.new("RGB", (W, H), "white"); y = 0
for im in (title, p1, p2, leg, p3): out.paste(im, (0, y)); y += im.height
out.save("north_cascades_3d.png"); out.resize((W // 2, H // 2), Image.LANCZOS).save("north_cascades_3d_preview.png")
print(out.size)
