"""Builds the LinkedIn assets for the Bolivia 3D land cover map.

Outputs (1080x1350, 4:5) next to this script:
  bolivia_hero.png       single-image post
  slide_1..N.png         carousel slides
  bolivia_carousel.pdf   same slides as a PDF document post
Run: python make_linkedin.py
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
RAW = HERE.parent / "3d_land_cover_bolivia-dark.png"
W, H = 1080, 1350

INK = "#1b1b1b"
MUTED = "#5d5d5d"
BG = "#ffffff"

# Esri class colors (same hexes as the legend on the map)
CLASS = {
    "Water": "#419bdf", "Trees": "#397d49", "Marsh": "#7a87c6", "Crops": "#e49635",
    "Built Area": "#c4281b", "Bare Ground": "#a59b8f", "Snow & Ice": "#a8ebff",
    "Rangeland": "#e3e2c3",
}

# Measured from the data (see notes in the chat): elevation bands of the clipped DEM
BELOW_500, ABOVE_3000, ABOVE_4000 = 60.6, 22.2, 7.7

G = (1811, 2000)             # frame the annotation coordinates were read in
CROP_G = (20, 20, 1800, 1980)


def font(size, weight=700, width=100):
    f = ImageFont.truetype("C:/Windows/Fonts/bahnschrift.ttf", size)
    f.set_variation_by_axes([weight, width])
    return f


def text_w(d, s, f):
    return d.textlength(s, font=f)


def load_map(box_g, out_w):
    """Crop the raw render using coordinates in the 1811x2000 frame, scale to out_w wide."""
    raw = Image.open(RAW).convert("RGB")
    sx, sy = raw.width / G[0], raw.height / G[1]
    box = tuple(int(v) for v in (box_g[0] * sx, box_g[1] * sy, box_g[2] * sx, box_g[3] * sy))
    im = raw.crop(box)
    k = out_w / im.width
    # k_g converts G-frame units to output pixels (annotation coordinates are in the G frame)
    return im.resize((out_w, round(im.height * k)), Image.LANCZOS), out_w / (box_g[2] - box_g[0])


def tag(d, xy, name, target, anchor="left"):
    """Flat white tag with a dark border, leader line and square target marker."""
    x, y = xy
    fn = font(34, 700)
    w = text_w(d, name, fn) + 36
    h = 60
    ax = x if anchor == "left" else x + w
    d.line([(ax, y + h / 2), target], fill=INK, width=3)
    tx, ty = target
    d.rectangle((tx - 11, ty - 11, tx + 11, ty + 11), fill=INK, outline=BG, width=4)
    d.rectangle((x, y, x + w, y + h), fill=BG, outline=INK, width=4)
    d.text((x + 18, y + 8), name, font=fn, fill=INK)


def legend(d, x, y, cols=2, row=44, colw=200):
    f = font(24, 600)
    for i, (name, c) in enumerate(CLASS.items()):
        cx = x + (i // 4) * colw
        cy = y + (i % 4) * row
        d.rectangle((cx, cy, cx + 24, cy + 24), fill=c, outline=INK, width=2)
        d.text((cx + 38, cy - 3), name, font=f, fill=INK)


def hero():
    im = Image.new("RGB", (W, H), BG)
    mp, k = load_map(CROP_G, 1010)
    X0, Y0 = 35, 215
    im.paste(mp, (X0, Y0))
    d = ImageDraw.Draw(im)

    def P(gx, gy):
        return (X0 + (gx - CROP_G[0]) * k, Y0 + (gy - CROP_G[1]) * k)

    # title block, right aligned
    r = W - 35
    f1, f2 = font(40, 600, 100), font(132, 700, 100)
    d.text((r - text_w(d, "LAND COVER", f1), 34), "LAND COVER", font=f1, fill=MUTED)
    d.text((r - text_w(d, "Bolivia", f2), 70), "Bolivia", font=f2, fill=INK)

    tag(d, (560, 320), "Amazon", P(540, 200))
    tag(d, (520, 600), "Andes", P(400, 945))
    tag(d, (330, 1150), "Salar de Uyuni", P(360, 1590))
    tag(d, (700, 945), "Santa Cruz", P(1050, 1150))

    legend(d, 660, 1130)
    return im


N_SLIDES = 6


def frame(n):
    """Blank carousel slide with the running header and footer."""
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    f = font(24, 600)
    d.text((35, 30), "BOLIVIA LAND COVER", font=f, fill=MUTED)
    c = f"{n} / {N_SLIDES}"
    d.text((W - 35 - text_w(d, c, f), 30), c, font=f, fill=MUTED)
    d.text((35, H - 52), "Trevor Kapuvari", font=f, fill=MUTED)
    return im, d


def wrap(d, text, f, max_w):
    out, line = [], ""
    for w_ in text.split():
        t = (line + " " + w_).strip()
        if text_w(d, t, f) > max_w:
            out.append(line)
            line = w_
        else:
            line = t
    return out + [line]


def caption(d, y, headline, lines):
    d.text((35, y), headline, font=font(60, 700), fill=INK)
    y += 90
    f = font(36, 500)
    for ln in lines:
        for part in wrap(d, ln, f, W - 70):
            d.text((35, y), part, font=f, fill=INK)
            y += 46
        y += 12


def map_slide(n, box_g, headline, lines):
    im, d = frame(n)
    mp, _ = load_map(box_g, 1010)
    im.paste(mp, (35, 80))
    caption(d, 80 + mp.height + 22, headline, lines)
    return im


def shares_slide(n, shares):
    """Ranked flat bars of land cover share, in the class colors."""
    im, d = frame(n)
    d.text((35, 90), "What covers Bolivia", font=font(72, 700), fill=INK)
    d.text((35, 180), "Share of land area, 2022", font=font(36, 500), fill=MUTED)
    y, bar_x, bar_max = 290, 330, 640
    top = max(v for _, v in shares)
    for name, v in shares:
        d.text((35, y + 8), name, font=font(36, 600), fill=INK)
        w = max(6, bar_max * v / top)
        d.rectangle((bar_x, y, bar_x + w, y + 64), fill=CLASS[name], outline=INK, width=3)
        d.text((bar_x + w + 14, y + 6), "<1%" if v < 1 else f"{v:.0f}%",
               font=font(40, 700), fill=INK)
        y += 92
    d.text((35, y + 30), "Trees cover about half the country and rangeland about a third.",
           font=font(36, 600), fill=INK)
    d.text((35, y + 82), "Percentages are approximate, rounded to whole numbers.",
           font=font(28, 500), fill=MUTED)
    return im


def method_slide(n):
    im, d = frame(n)
    d.text((35, 90), "How it was made", font=font(72, 700), fill=INK)
    steps = [
        ("Land cover", "Esri / Impact Observatory 10 m annual land cover, 2022. Six UTM tiles."),
        ("Resampling", "Most common class in each 5 x 5 block, then clipped to the border."),
        ("Terrain", "Elevation from the elevatr package, vertical relief exaggerated."),
        ("Render", "R with rayshader: colors draped on terrain, path traced with an HDRI sky."),
    ]
    y = 240
    for head, body in steps:
        d.rectangle((35, y, 47, y + 150), fill=INK)
        d.text((75, y - 4), head, font=font(44, 700), fill=INK)
        words, line, ty = body.split(), "", y + 56
        fb = font(32, 500)
        for w_ in words:
            t = (line + " " + w_).strip()
            if text_w(d, t, fb) > W - 75 - 40:
                d.text((75, ty), line, font=fb, fill=MUTED)
                line, ty = w_, ty + 40
            else:
                line = t
        d.text((75, ty), line, font=fb, fill=MUTED)
        y += 215
    d.text((35, 1130), "Elevation shares come from a 729 m grid, so treat them as approximate.",
           font=font(26, 500), fill=MUTED)
    d.text((35, 1170), "Tools: R, terra, giscoR, elevatr, rayshader, magick, Python (PIL).",
           font=font(26, 500), fill=MUTED)
    return im


def build(shares):
    slides = [
        hero(),
        shares_slide(2, shares),
        map_slide(3, (60, 60, 1000, 900), "The lowlands",
                  [f"{BELOW_500:.0f}% of Bolivia sits below 500 m.",
                   "Dark green is tree cover. The pale Beni plains are mostly rangeland, with lakes and marsh."]),
        map_slide(4, (40, 560, 1000, 1360), "The Andes",
                  [f"{ABOVE_3000:.0f}% of the country is above 3,000 m, {ABOVE_4000:.0f}% above 4,000 m.",
                   "Nevado Sajama reaches 6,542 m."]),
        map_slide(5, (120, 1280, 720, 1700), "Salar de Uyuni",
                  ["The largest salt flat on Earth: about 10,582 km² at 3,656 m.",
                   "Mapped as bare ground. The cyan patch inside it is likely bright salt crust "
                   "read as snow. There are no glaciers here."]),
        method_slide(6),
    ]
    slides[0].save(HERE / "bolivia_hero.png")
    for i, s in enumerate(slides, 1):
        s.save(HERE / f"slide_{i}.png")
    slides[0].save(HERE / "bolivia_carousel.pdf", save_all=True, append_images=slides[1:],
                   resolution=150)
    print("ok", len(slides))


if __name__ == "__main__":
    # name -> share of land area (%), from the 50 m land cover tiles (5 of 6 hold Bolivia).
    SHARES = [("Trees", 51.49), ("Rangeland", 35.2), ("Crops", 4.2), ("Bare Ground", 3.8),
              ("Water", 1.4), ("Marsh", 0.8), ("Snow & Ice", 0.7), ("Built Area", 0.7)]
    build(SHARES)
