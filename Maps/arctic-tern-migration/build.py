"""Arctic tern geolocator fixes (Egevang et al. 2010, OBIS-SEAMAP dataset 705)
-> one smoothed daily position per bird, 1 Aug 2007 to 31 Jul 2008 -> data.json.

Source: https://ipt.env.duke.edu/archive.do?r=zd_705&v=1.0  (occurrence.txt)
"""
import csv, json, math
from collections import defaultdict
from datetime import date, datetime

import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter

START, N = date(2007, 8, 1), 366  # 2008 is a leap year; 1 Aug -> 31 Jul
RETURN_KMD = 450  # assumed homeward speed after the last fix (terns cruise ~400-600 km/day)


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[1], a[0], b[1], b[0]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


fixes = defaultdict(list)
for r in csv.DictReader(open("occurrence.txt", encoding="utf-8"), delimiter="\t"):
    d = (datetime.fromisoformat(r["eventDate"]).date() - START).days
    fixes[r["organismID"]].append((d, float(r["decimalLongitude"]), float(r["decimalLatitude"])))

birds = []
for bid, f in sorted(fixes.items()):
    by_day = defaultdict(list)
    for d, lo, la in f:
        by_day[d].append((lo, la))
    days = sorted(by_day)
    lon = np.degrees(np.unwrap(np.radians([np.mean([p[0] for p in by_day[d]]) for d in days])))
    lat = np.array([np.mean([p[1] for p in by_day[d]]) for d in days])
    grid = np.arange(days[0], days[-1] + 1)
    lon_g, lat_g = np.interp(grid, days, lon), np.interp(grid, days, lat)
    # equinox latitude noise: median then gaussian
    lat_g = gaussian_filter1d(median_filter(lat_g, 5, mode="nearest"), 2, mode="nearest")
    lon_g = gaussian_filter1d(median_filter(lon_g, 5, mode="nearest"), 2, mode="nearest")
    pts = list(zip(lon_g, lat_g))

    track = [pts[0]] * days[0]  # before first fix: at the colony
    track += pts
    colony = pts[0]
    ended = days[-1] < 200  # tag stopped mid-winter (ARTE_395)
    if ended:
        track += [None] * (N - len(track))
    else:
        # last fix -> home colony, speed-limited, then hold
        last = pts[-1]
        home = (colony[0] + 360 * round((last[0] - colony[0]) / 360), colony[1])
        steps = max(1, math.ceil(km(last, home) / RETURN_KMD))
        for i in range(1, steps + 1):
            t = i / steps
            track.append((last[0] + (home[0] - last[0]) * t, last[1] + (home[1] - last[1]) * t))
        track += [track[-1]] * (N - len(track))
    track = track[:N]
    birds.append({
        "id": bid.replace("ARTE_", ""),
        "lastFix": days[-1],
        "track": [None if p is None else [round(p[0], 2), round(p[1], 2)] for p in track],
    })
    L = sum(km(a, b) for a, b in zip(track, track[1:]) if a and b)
    print(bid, "fixes", len(f), "days", days[0], days[-1], "km", round(L))

json.dump({"start": START.isoformat(), "days": N, "birds": birds}, open("data.json", "w"), separators=(",", ":"))
print("wrote data.json")
