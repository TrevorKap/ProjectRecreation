import rasterio, numpy as np
from PIL import Image
r = lambda n: rasterio.open(f"cache/{n}.tif").read()
rgb = r("rgb").transpose(1, 2, 0).astype("float32"); c = r("classes")[0]; t = r("treefrac")[0]
hexs = ["#000000","#1b6b4f","#8a6240","#88b560","#5f9c86","#c9ae92","#8d8d93","#f4f8fa","#1b7fc4","#2aa198","#d64545","#f2bd2a"]
pal = np.array([[int(h[i:i+2], 16) for i in (1, 3, 5)] for h in hexs], "uint8")
Image.fromarray(pal[c]).save("cache/tex_class.png")
# satellite: lift shadows, add saturation
x = (rgb / 255) ** 0.72
g = x.mean(-1, keepdims=True); x = np.clip(g + (x - g) * 1.1, 0, 1)
Image.fromarray((x * 255).astype("uint8")).save("cache/tex_sat.png")
# tree fraction: Greens ramp
stops = np.array([[247,252,245],[199,233,192],[116,196,118],[35,139,69],[0,68,27]], "float32"); xp = np.linspace(0, 1, 5)
tr = np.stack([np.interp(t, xp, stops[:, i]) for i in range(3)], -1)
Image.fromarray(tr.astype("uint8")).save("cache/tex_tree.png")
