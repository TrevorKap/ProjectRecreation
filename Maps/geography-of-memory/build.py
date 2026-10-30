"""Geography of Memory: score journal moments on four emotional axes, interpolate to
continuous fields, render as stained-canvas abstraction. No basemap, no scale bar.
x = day of the period, y = hour of day (dawn at top). Moments are illustrative:
swap make_moments() for your own journal (day, hour, nostalgia, anxiety, focus, awe)."""
import json
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from PIL import Image

rng = np.random.default_rng(7)
DAYS, H0, H1 = 184, 5.0, 24.0  # 1 Mar - 31 Aug, dawn to midnight
EMO = ["nostalgia", "anxiety", "focus", "awe"]

# hand-written landmark entries (day, hour, [nostalgia, anxiety, focus, awe], text)
LANDMARKS = [
    (0, 22.5, [.9, .6, .1, .1], "First night. Boxes, a mattress on the floor, the radiator ticking like the old house."),
    (6, 8.5, [.3, .9, .4, 0], "First day at the new job. Forgot the name of the person I sat next to, twice."),
    (19, 21.5, [1, .4, 0, .1], "Called home. Mom held the phone to the dog. I cried in the stairwell."),
    (34, 11.0, [.1, .3, .9, .2], "Four hours of work with no phone. Realised the city had gone quiet around me."),
    (47, 19.0, [.5, .2, .1, .6], "Found the bakery that smells like Grandma's kitchen. Stayed until closing."),
    (61, 15.0, [.1, 1, .3, 0], "The lease problem. Three emails, no reply, a tight chest all afternoon."),
    (75, 23.0, [.2, .7, .2, 0], "Could not sleep. Counted the months until I could say I belonged here."),
    (97, 5.8, [.2, .1, .1, 1], "Drove to the coast before dawn. The whole sky turned a colour I have no word for."),
    (112, 13.0, [.1, .1, .6, .9], "Summit. Two strangers shared their oranges. Everything below looked small and kind."),
    (128, 18.5, [.6, .1, .2, .5], "Dinner with the first friends I made here. Old songs, new jokes."),
    (150, 10.0, [.1, .2, .95, .3], "Shipped the project. The kind of focus that feels like standing in a river."),
    (176, 20.5, [.7, .15, .1, .7], "Walked home the long way. Realised I had stopped thinking of the old place as home."),
]

def bump(d, mu, w):  # smooth phase curve over days
    return np.exp(-((d - mu) / w) ** 2)

def make_moments():
    P = []
    for d in range(DAYS):
        wk = d % 7  # 5,6 = weekend
        homesick = 0.9 * np.exp(-d / 45) + 0.15
        newjob = bump(d, 12, 22) + 0.9 * bump(d, 61, 6)
        skill = 1 / (1 + np.exp(-(d - 40) / 14))
        # morning commute / work start
        P.append((d, 8.5, [.15 * homesick, .3 + .5 * newjob, .3 + .5 * skill, .05]))
        # deep-work block
        P.append((d, 11 + rng.normal(0, .7), [.05, .25 * newjob, .35 + .6 * skill, .05]))
        # afternoon slump / meetings
        P.append((d, 15 + rng.normal(0, .8), [.1, .25 + .4 * newjob, .3 + .35 * skill, .05]))
        # evening
        P.append((d, 19 + rng.normal(0, .8), [.35 * homesick + .1, .2 + .2 * (wk == 6), .15, .15 + .35 * skill]))
        # night: nostalgia lives here
        P.append((d, 22.7 + rng.normal(0, .5), [.45 + .5 * homesick, .25 + .45 * (wk == 6), .05, .1]))
        if wk == 5:  # weekend outing: awe grows once I started exploring
            P.append((d, 12.5 + rng.normal(0, 1.2), [.1, .05, .1, .15 + .6 * skill + .25 * bump(d, 112, 18)]))
    for d, h, v, _ in LANDMARKS:
        P.append((d, h, v))
    A = np.array([[p[0], p[1], *p[2]] for p in P], float)
    A[:, 2:] = np.clip(A[:, 2:] + rng.normal(0, .06, A[:, 2:].shape), 0, 1)
    return A

M = make_moments()
W, Hh = 1800, 1125
gx, gy = W // 2, Hh // 2  # field resolution, upscaled later

def field(vals):
    num = np.zeros((gy, gx)); den = np.zeros((gy, gx))
    ix = np.clip((M[:, 0] / (DAYS - 1) * (gx - 1)).astype(int), 0, gx - 1)
    iy = np.clip(((M[:, 1] - H0) / (H1 - H0) * (gy - 1)).astype(int), 0, gy - 1)
    np.add.at(num, (iy, ix), vals); np.add.at(den, (iy, ix), 1)
    # wide in x, narrow in y: horizontal bands, Rothko-like
    s = (gx * .035, gy * .022)
    f = gaussian_filter(num, s) / (gaussian_filter(den, s) + 4e-4 * 1.0)
    d = gaussian_filter(den, s)
    return f * (1 - np.exp(-d * 90))  # fade where journal is silent

F = np.stack([field(M[:, 2 + i]) for i in range(4)])
F = np.clip((F / np.percentile(F, 99.7, axis=(1, 2))[:, None, None] - .2) / .85, 0, 1)  # threshold: quiet hours stay dark

def noise(sig, seed):
    r = np.random.default_rng(seed).normal(size=(gy, gx))
    n = gaussian_filter(r, sig); return n / n.std()

# domain warp: bleed edges like pigment soaking into raw canvas
yy, xx = np.mgrid[0:gy, 0:gx].astype(float)
wx = xx + 18 * noise(34, 1) + 3 * noise(12, 2)
wy = yy + 18 * noise(34, 3) + 3 * noise(12, 4)
F = np.stack([map_coordinates(f, [wy, wx], order=1, mode="reflect") for f in F])

def up(a): return np.array(Image.fromarray(a.astype(np.float32)).resize((W, Hh), Image.BICUBIC))
F = np.stack([up(f) for f in F])

# pigments (linear-ish rgb 0-1), screened over a dark aubergine ground
pig = np.array([[.93, .52, .13],   # nostalgia, amber
                [.78, .08, .17],   # anxiety, crimson
                [.10, .55, .60],   # focus, teal
                [.42, .33, .92]])  # awe, ultramarine
col = np.ones((Hh, W, 3)) * np.array([.075, .035, .06])
rg = np.random.default_rng(11)
grain = gaussian_filter(rg.normal(size=(Hh, W)), 0.8); grain /= grain.std()
fib = gaussian_filter(rg.normal(size=(Hh, W)), (1.5, 9)); fib /= fib.std()
for i in np.argsort(-F.mean((1, 2))):  # biggest wash first
    f = F[i]
    a = f * f * (3 - 2 * f)                       # soft shoulder
    rim = 4 * a * (1 - a)                         # pigment pools at wash edges
    a = np.clip(a * (.82 + .1 * grain * .3) + .22 * rim * (.7 + .3 * fib), 0, 1) * .88
    col = 1 - (1 - col) * (1 - pig[i] * a[..., None])
tex = 1 + .02 * grain[..., None] + .008 * fib[..., None]
col *= tex
v = np.hypot((xx_ := (np.arange(W) / W - .5)[None, :]), (np.arange(Hh) / Hh - .5)[:, None])
col *= (1 - .35 * v ** 2 * 2)[..., None]
Image.fromarray((np.clip(col, 0, 1) ** (1 / 1.12) * 255).astype(np.uint8)).save("map.jpg", quality=90)

# coarse grid for hover readout
cw, ch = 92, 38
small = np.stack([np.array(Image.fromarray(f.astype(np.float32)).resize((cw, ch), Image.BILINEAR)) for f in F])
grid = np.round(small * 100).astype(int).tolist()
data = dict(days=DAYS, h0=H0, h1=H1, emo=EMO, grid=grid,
            marks=[dict(d=d, h=h, v=v, t=t) for d, h, v, t in LANDMARKS])
html = open("template.html", encoding="utf-8").read().replace("/*DATA*/null", json.dumps(data))
open("index.html", "w", encoding="utf-8").write(html)
print("ok", M.shape, F.max((1, 2)).round(2))
