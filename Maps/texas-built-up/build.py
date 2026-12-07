"""Texas built-up land (GHSL GHS-BUILT-S R2023A, 30 arcsec): 2025 poster and 1975 vs 2025.
Run: python build.py"""
import glob, io, os, zipfile

# a PostGIS install points PROJ at an old database; let rasterio/pyproj use their own
os.environ.pop("PROJ_LIB", None)
os.environ.pop("PROJ_DATA", None)

import numpy as np
import shapefile
from PIL import Image, ImageDraw, ImageFont
from pyproj import Transformer
from rasterio import open as ropen
from rasterio.merge import merge
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject

os.chdir(os.path.dirname(os.path.abspath(__file__)))
S = 2                      # export scale
W, H = 1080, 1350          # layout units
CRS = "EPSG:3083"          # Texas Centric Albers (equal area)
BG, LAND, INK, MUTED = "#101219", "#1b1e29", "#f1ede6", "#a3a3b1"
BINS = [10, 100, 1_000, 10_000, 100_000]  # m2 built per km2, same classes as the reference
COLORS = ["#40295a", "#74356a", "#b34b5c", "#ea8446", "#ffe29a"]

# --- data: mosaic tiles, convert m2-per-cell to m2-per-km2 (30" cells shrink with latitude)
def load(year):
    srcs = [ropen(f"zip://{os.path.abspath(z)}!{os.path.basename(z)[:-4]}.tif".replace("\\", "/"))
            for z in sorted(glob.glob(f"data/GHS_*_E{year}_*.zip"))]
    assert len(srcs) == 4, f"need 4 tiles for {year}"
    mos, tf = merge(srcs)
    m2 = np.where(mos[0] == srcs[0].nodata, 0, mos[0]).astype("float32")
    lat = np.radians(tf.f + (np.arange(m2.shape[0]) + 0.5) * tf.e)
    cell_km2 = (111.32 * abs(tf.a) * np.cos(lat)) * (110.9 * abs(tf.e))
    return m2, np.minimum(m2 / cell_km2[:, None].astype("float32"), 1e6), tf


DATA = {y: load(y) for y in (1975, 2025)}

# --- state shapes
z = zipfile.ZipFile("data/cb_2023_us_state_500k.zip")
part = lambda ext: io.BytesIO(z.read(f"cb_2023_us_state_500k.{ext}"))
sf = shapefile.Reader(shp=part("shp"), shx=part("shx"), dbf=part("dbf"))
to_m = Transformer.from_crs("EPSG:4269", CRS, always_xy=True)
states = {}
for sr in sf.iterShapeRecords():
    cuts = list(sr.shape.parts) + [len(sr.shape.points)]
    states[sr.record["STUSPS"]] = [np.column_stack(to_m.transform(*np.array(sr.shape.points[a:b]).T))
                                   for a, b in zip(cuts, cuts[1:])]

# --- fit Texas to a 1000-unit-wide box; a panel is placed by the y of the state's north edge
tx = np.vstack(states["TX"])
(x0, y0), (x1, y1) = tx.min(0), tx.max(0)
m = max((x1 - x0) / 1000, (y1 - y0) / 1000)  # metres per unit
left = (x0 + x1) / 2 - 540 * m
ll = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
rgb = lambda h: np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], "float32")


def px(x, y, ytop):
    """projected metres -> layout units"""
    return (x - left) / m, ytop + (y1 - y) / m


def at_ll(lon, la, ytop):
    return px(*ll.transform(lon, la), ytop)


def canvas(H, panels):
    """panels: (year, ytop, (fade-in start, end), (fade-out start, end)) in layout units"""
    size = (H * S, W * S)
    img = np.tile(rgb(BG), size + (1,))
    mk = Image.new("L", (W * S, H * S), 0)
    for _, ytop, *_ in panels:
        d = ImageDraw.Draw(mk)
        for r in states["TX"]:
            x, y = px(r[:, 0], r[:, 1], ytop)
            d.polygon(list(zip(x * S, y * S)), fill=255)
    tex = np.array(mk) > 0
    yy = np.arange(H * S)[:, None] / S
    for year, ytop, (a0, a1), (b0, b1) in panels:
        _, dens, tf = DATA[year]
        out = np.zeros(size, "float32")
        reproject(dens, out, src_transform=tf, src_crs="EPSG:4326",
                  dst_transform=from_origin(left, y1 + ytop * m, m / S, m / S),
                  dst_crs=CRS, resampling=Resampling.nearest)
        alpha = (np.clip((yy - a0) / (a1 - a0), 0, 1) * np.clip((b1 - yy) / (b1 - b0), 0, 1))
        band = alpha[:, 0] > 0
        inside, cls = tex[band], np.digitize(out[band], BINS)
        layer = img[band]
        layer[inside] = rgb(LAND)
        for i, c in enumerate(COLORS, 1):
            layer[(cls == i) & inside] = rgb(c)
            layer[(cls == i) & ~inside] = rgb(BG) * 0.62 + rgb(c) * 0.38  # neighbours held back
        img[band] = rgb(BG) + (layer - rgb(BG)) * alpha[band][:, :, None]
    im = Image.fromarray(img.astype("uint8"))
    d = ImageDraw.Draw(im)
    for _, ytop, *_ in panels:
        for r in states["TX"]:
            x, y = px(r[:, 0], r[:, 1], ytop)
            d.line(list(zip(x * S, y * S)), fill="#8d8a99", width=2)
    return im, d


# --- type
F = lambda name, size: ImageFont.truetype(f"C:/Windows/Fonts/{name}", size * S)
P = lambda x, y: (x * S, y * S)


def text(x, y, s, font, fill=INK, anchor="ls", halo=0):
    d.text(P(x, y), s, font=font, fill=fill, anchor=anchor, stroke_width=halo * S, stroke_fill=BG)


def city(name, lon, la, lx, ly, anchor, ytop):
    cx, cy = at_ll(lon, la, ytop)
    end = lx - 8 if anchor == "ls" else lx + 8
    d.line([P(cx, cy), P(end, ly - 6)], fill=INK, width=S)
    text(lx, ly, name, F("georgiai.ttf", 21), anchor=anchor, halo=3)


def trans_pecos(ytop):
    text(*at_ll(-103.1, 30.45, ytop), "T R A N S - P E C O S", F("segoeui.ttf", 20), MUTED, "mm", 3)


def legend(y0):
    text(56, y0, "Built-up area", F("segoeuib.ttf", 22), halo=3)
    text(56, y0 + 29, "per 1 km² cell", F("segoeuib.ttf", 22), halo=3)
    labels = ["100,000 m² to 1 km²", "10,000 to 99,999 m²", "1,000 to 9,999 m²",
              "100 to 999 m²", "10 to 99 m²", "0 to 9 m²"]
    for i, (c, lab) in enumerate(zip(COLORS[::-1] + [LAND], labels)):
        y = y0 + 50 + i * 44
        d.rectangle([P(56, y), P(88, y + 32)], fill=c, outline="#6c6a78" if i == 5 else None)
        text(102, y + 16, lab, F("segoeui.ttf", 19), anchor="lm", halo=3)


# ===== poster 1: 2025 =====
im, d = canvas(H, [(2025, 262, (215, 290), (1252, 1292))])
text(56, 112, "TEXAS", F("georgia.ttf", 68))
text(56, 196, "Built Out", F("georgiab.ttf", 84))
for i, line in enumerate(["Built-up land in 2025: roofs and", "structures, not pavement or lawns.",
                          "Color shows how much of each", "square kilometer they cover."]):
    text(690, 92 + i * 29, line, F("segoeui.ttf", 20), MUTED)
d.rectangle([P(0, 300), P(176, 358)], fill=COLORS[3])
text(56, 330, "2025", F("georgiab.ttf", 38), BG, "lm")

# city labels: name, lon, lat, label x, label y (layout units), anchor
CITIES = [("Amarillo", -101.83, 35.20, 330, 300, "rs"),
          ("Lubbock", -101.86, 33.58, 300, 462, "rs"),
          ("Dallas–Fort Worth", -97.05, 32.80, 842, 475, "ls"),
          ("El Paso", -106.44, 31.78, 120, 540, "ls"),
          ("Austin", -97.74, 30.27, 905, 700, "ls"),
          ("Houston", -95.37, 29.76, 940, 850, "ls"),
          ("San Antonio", -98.49, 29.42, 880, 985, "ls"),
          ("McAllen", -98.23, 26.20, 800, 1180, "ls")]
for c in CITIES:
    city(*c, ytop=262)
trans_pecos(262)
legend(900)

text(56, 1320, "Source: European Commission, Joint Research Centre, Global Human Settlement Layer, "
     "GHS-BUILT-S R2023A (2025 epoch); U.S. Census Bureau boundaries.", F("segoeui.ttf", 14), MUTED)
im.save("texas-built-up.png")


# ===== poster 2: 1975 over 2025 =====
TOP, BOT = 70, 1240
HC = 2275
im, d = canvas(HC, [(1975, TOP, (10, 80), (TOP + 955, TOP + 1010)),
                    (2025, BOT, (BOT - 40, BOT + 30), (BOT + 955, BOT + 1010))])

# circles: name, lon, lat, radius km, callout x, callout y below the state's north edge
AREAS = [("Dallas–Fort Worth", -97.05, 32.82, 75, 770, 150),
         ("Houston", -95.40, 29.80, 75, 830, 720),
         ("Austin to San Antonio", -98.10, 29.85, 85, 360, 790)]


def built_km2(year, lon, la, radius_km):
    m2, _, tf = DATA[year]
    lons = tf.c + (np.arange(m2.shape[1]) + 0.5) * tf.a
    lats = tf.f + (np.arange(m2.shape[0]) + 0.5) * tf.e
    dx = (lons[None, :] - lon) * 111.32 * np.cos(np.radians(la))
    dy = (lats[:, None] - la) * 110.9
    return float(m2[dx ** 2 + dy ** 2 <= radius_km ** 2].sum(dtype="float64")) / 1e6


growth = {}
for name, lon, la, rad, tx_, ty_ in AREAS:
    a, b = built_km2(1975, lon, la, rad), built_km2(2025, lon, la, rad)
    growth[name] = (a, b)
    for ytop in (TOP, BOT):
        cx, cy = at_ll(lon, la, ytop)
        r = rad * 1000 / m
        d.ellipse([P(cx - r, cy - r), P(cx + r, cy + r)], outline=INK, width=3)
        # leader from the circle edge to the nearer end of the callout
        lx, ly = tx_ + 80, ytop + ty_ + ((12 if ytop == TOP else 66) if ytop + ty_ < cy else -24)
        ux, uy = lx - cx, ly - cy
        n = np.hypot(ux, uy)
        d.line([P(cx + ux / n * r, cy + uy / n * r), P(lx, ly)], fill=INK, width=S)
        if ytop == TOP:
            text(tx_, ytop + ty_, name, F("georgiai.ttf", 23), halo=3)
        else:
            text(tx_, ytop + ty_, name, F("georgiab.ttf", 23), halo=3)
            text(tx_, ytop + ty_ + 28, f"{b / a:.1f}× the built-up", F("georgiai.ttf", 21), halo=3)
            text(tx_, ytop + ty_ + 54, "area of 1975", F("georgiai.ttf", 21), halo=3)

for ytop in (TOP, BOT):
    city("Amarillo", -101.83, 35.20, 330, ytop + 40, "rs", ytop)
    city("Lubbock", -101.86, 33.58, 300, ytop + 200, "rs", ytop)
    city("El Paso", -106.44, 31.78, 120, ytop + 278, "ls", ytop)
    city("McAllen", -98.23, 26.20, 800, ytop + 920, "ls", ytop)
    trans_pecos(ytop)
legend(TOP + 640)

for x, y, year in ((0, 40, "1975"), (904, BOT + 910, "2025")):
    d.rectangle([P(x, y), P(x + 176, y + 58)], fill=COLORS[3])
    text(x + 88, y + 30, year, F("georgiab.ttf", 38), BG, "mm")

text(56, 1140, "Texas, Built Out", F("georgiab.ttf", 96))
text(58, 1192, "Where buildings covered the land in 1975, and where they do in 2025", F("segoeui.ttf", 27), MUTED)
for i, line in enumerate(["Color shows how much of", "each square kilometer is",
                          "covered by buildings."]):
    text(56, BOT + 760 + i * 29, line, F("segoeui.ttf", 20), MUTED, halo=3)
text(56, HC - 36, "2025 is a modeled projection. Circle figures sum building surface within 75 to 85 km. "
     "Source: European Commission, JRC, GHSL", F("segoeui.ttf", 14), MUTED)
text(56, HC - 16, "GHS-BUILT-S R2023A; U.S. Census Bureau boundaries.", F("segoeui.ttf", 14), MUTED)
im.save("texas-built-up-1975-2025.png")


# check: city cores are dense, Big Bend is empty (max over ~3 km), and nothing shrank
def at(lon, la):
    _, dens, tf = DATA[2025]
    r, c = int((la - tf.f) / tf.e), int((lon - tf.c) / tf.a)
    return dens[r - 1:r + 2, c - 1:c + 2].max()


assert at(-95.37, 29.76) >= 1e5 and at(-96.80, 32.78) >= 1e5 and at(-103.25, 29.25) < 1e3
assert all(b > a > 0 for a, b in growth.values())
for k, (a, b) in growth.items():
    print(f"{k}: {a:.0f} -> {b:.0f} km2 built ({b / a:.2f}x)")
