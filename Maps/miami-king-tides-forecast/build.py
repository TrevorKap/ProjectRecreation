"""Miami (NOAA Virginia Key 8723214): daily highest predicted tide for the next 3 years,
plus an observed-vs-predicted offset (sea level rise + seasonal cycle the harmonics miss)."""
import json, urllib.request, collections, datetime as dt
import numpy as np
S = "8723214"; MHHW = 12.38; MINOR = 14.07 - MHHW  # ft above epoch MHHW (NOAA NOS minor)
API = "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?application=kt&station=%s&units=english&format=json&" % S
def get(q): return json.load(urllib.request.urlopen(API + q))
def daily_max(b, e):
    d = collections.defaultdict(list)
    for r in get(f"product=predictions&datum=MHHW&interval=hilo&time_zone=lst_ldt&begin_date={b}&end_date={e}")["predictions"]:
        if r["type"] == "H": d[r["t"][:10]].append(float(r["v"]))
    return {k: max(v) for k, v in d.items()}
# calibration: observed monthly MHHW vs mean of predicted daily highs, 2012-2026-09
hist = {}
for y in range(2012, 2027): hist.update(daily_max(f"{y}0101", f"{y}{'0930' if y == 2026 else '1231'}"))
mon = collections.defaultdict(list)
for k, v in hist.items(): mon[k[:7]].append(v)
obs = {}
for b, e in (("20120101", "20211231"), ("20220101", "20260930")):
    for r in get(f"product=monthly_mean&datum=STND&time_zone=lst&begin_date={b}&end_date={e}")["data"]:
        obs[f"{r['year']}-{int(r['month']):02d}"] = float(r["MHHW"]) - MHHW
res = {m: obs[m] - np.mean(v) for m, v in mon.items() if m in obs}
ms = sorted(res); t = np.array([int(m[:4]) + (int(m[5:]) - .5) / 12 for m in ms]); y = np.array([res[m] for m in ms])
# trend + month-of-year climatology: fit y = a + b t + c[month]
X = np.column_stack([t - 2020] + [[1.0 if int(m[5:]) == k else 0.0 for m in ms] for k in range(1, 13)])
coef, *_ = np.linalg.lstsq(X, y, rcond=None)
b, c = coef[0], coef[1:]
print("trend ft/yr %.4f (%.1f mm/yr)  month offsets %s  resid sd %.3f" % (b, b * 304.8, np.round(c, 2), np.std(y - X @ coef)))
out, d0 = [], dt.date(2026, 11, 20)
for k, v in sorted(daily_max("20261120", "20291119").items()):
    d = dt.date.fromisoformat(k); tt = d.year + (d.timetuple().tm_yday - .5) / 365.25
    # smooth month climatology: interpolate between month midpoints
    f = d.month - 1 + (d.day - 1) / 30.4 - .5; i = int(np.floor(f)); w = f - i
    sea = c[i % 12] * (1 - w) + c[(i + 1) % 12] * w
    off = b * (tt - 2020) + sea
    out.append([k, round(v * 12, 1), round(off * 12, 1)])  # inches above epoch MHHW
BUMP = 4.0  # in: typical wind/Gulf Stream extra water (1 sd of observed autumn highs minus prediction, 2023-25)
tot = [a + o for _, a, o in out]
# king tide = peak of a perigean-spring cluster: local max over +/-6 days that could reach minor flood with a normal bump
kings = [out[i][0] for i in range(len(out)) if tot[i] == max(tot[max(0, i - 6):i + 7]) and tot[i] + BUMP >= MINOR * 12 and 6 <= i < len(out) - 6]
open("data.js", "w").write("const DATA=" + json.dumps({"minor_in": round(MINOR * 12, 1), "bump_in": BUMP, "kings": kings, "days": out}, separators=(",", ":")) + ";")
tot = np.array([a + o for _, a, o in out]); print(len(out), "days; flood days", int((tot >= MINOR * 12).sum()), "max", tot.max())
