import sys
from PIL import Image, ImageDraw, ImageFont

src, out = sys.argv[1], sys.argv[2]
W, H = 2160, 2700
BG, INK, MUTE = "#0c1a1d", "#eef0e6", "#8fa3a0"
SEAS = [
    ("North Sea", "75%", "Rhine, Elbe, Weser, Ems", "#1f9bf2"),
    ("Black Sea", "18%", "Danube", "#ffa21f"),
    ("Baltic Sea", "7%", "Oder, Warnow, Trave", "#ff4f7b"),
]
FONT = "C:/Windows/Fonts/bahnschrift.ttf"
f = lambda size: ImageFont.truetype(FONT, size)

canvas = Image.new("RGB", (W, H), BG)
art = Image.open(src).convert("RGBA")
art = art.crop(art.getchannel("A").getbbox())
box_w, box_h = W - 2 * 100, 1800
scale = min(box_w / art.width, box_h / art.height)
art = art.resize((round(art.width * scale), round(art.height * scale)), Image.LANCZOS)
canvas.paste(art, ((W - art.width) // 2, 430 + (box_h - art.height) // 2), art)

d = ImageDraw.Draw(canvas)
d.text((140, 130), "Germany drains to three seas", font=f(118), fill=INK)
d.text((140, 285), "Every river in the country, colored by the sea it finally reaches.", font=f(54), fill=MUTE)

y = H - 330
d.text((140, y - 90), "Share of mapped river length", font=f(38), fill=MUTE)
x = 140
col_w = (W - 280) // 3
for name, share, rivers, color in SEAS:
    d.rectangle((x, y, x + 90, y + 14), fill=color)
    d.text((x, y + 34), f"{share}  {name}", font=f(66), fill=INK)
    d.text((x, y + 124), rivers, font=f(40), fill=MUTE)
    x += col_w

d.text(
    (140, H - 70),
    "Rivers: HydroRIVERS v10. Elevation: AWS Terrain Tiles. Borders: GADM 4.1. Rendered in R with rayshader. Relief exaggerated.",
    font=f(30), fill=MUTE,
)
canvas.save(out)
