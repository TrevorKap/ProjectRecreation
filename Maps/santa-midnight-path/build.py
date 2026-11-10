"""Order the world's big cities by the moment local clocks hit 04:00 on 25 Dec; write cities.json."""
# Needs pp.json: curl -L -o pp.json https://cdn.jsdelivr.net/gh/nvkelso/natural-earth-vector@master/geojson/ne_10m_populated_places.geojson
import json, math
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

# Pacific island nations and territories get every place over 1,000 people, so the route threads the islands
ISLES = {"Kiribati", "Fiji", "Samoa", "American Samoa", "Tonga", "Tuvalu", "Vanuatu", "Solomon Islands", "Papua New Guinea", "Nauru",
         "Marshall Islands", "Micronesia", "Palau", "Cook Islands", "French Polynesia", "New Caledonia", "Niue", "Tokelau", "Guam",
         "Northern Mariana Islands", "Wallis and Futuna", "Pitcairn Islands", "Norfolk Island"}
d = json.load(open("pp.json", encoding="utf-8"))
rows = []
for f in d["features"]:
    p = f["properties"]
    isle = p["ADM0NAME"] in ISLES
    if (p["POP_MAX"] or 0) < (1000 if isle else 400000) or not p.get("TIMEZONE"):
        continue
    try:
        tz = ZoneInfo(p["TIMEZONE"])
    except Exception:
        continue
    # Christmas Eve night: Santa arrives at local 04:00 on 25 Dec, before kids wake up
    local = datetime(2026, 12, 25, 4, 0, tzinfo=tz)
    t = local.astimezone(timezone.utc).timestamp() / 3600
    # Natural Earth mislabels some zones (Cardiff as Sydney); drop cities whose clock is >4 h off their longitude
    off = local.utcoffset().total_seconds() / 3600
    if abs((off - p["LONGITUDE"] / 15 + 12) % 24 - 12) > 4:  # modulo 24 h so UTC+14 east of the date line passes
        continue
    rows.append(dict(n=p["NAME"], c=p["ADM0NAME"], pop=p["POP_MAX"], lon=round(p["LONGITUDE"], 3), lat=round(p["LATITUDE"], 3), t=t))

# Island places Natural Earth lacks or lists thin; Kiritimati (UTC+14) is the first place on Earth to reach 04:00
for n, c, pop, lon, lat, z in [("Kiritimati", "Kiribati", 6500, -157.4, 1.87, "Pacific/Kiritimati"), ("South Tarawa", "Kiribati", 63000, 173.03, 1.33, "Pacific/Tarawa"),
        ("Funafuti", "Tuvalu", 6000, 179.19, -8.52, "Pacific/Funafuti"), ("Apia", "Samoa", 37000, -171.75, -13.83, "Pacific/Apia"),
        ("Pago Pago", "American Samoa", 3700, -170.7, -14.28, "Pacific/Pago_Pago"), ("Papeete", "French Polynesia", 26000, -149.57, -17.54, "Pacific/Tahiti"),
        ("Majuro", "Marshall Islands", 28000, 171.38, 7.09, "Pacific/Majuro"), ("Hagatna", "Guam", 1000, 144.75, 13.47, "Pacific/Guam")]:
    if not any(r["n"] == n for r in rows):
        local = datetime(2026, 12, 25, 4, 0, tzinfo=ZoneInfo(z))
        rows.append(dict(n=n, c=c, pop=pop, lon=lon, lat=lat, t=local.astimezone(timezone.utc).timestamp() / 3600))

def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((la2-la1)/2)**2 + math.cos(la1)*math.cos(la2)*math.sin((lo2-lo1)/2)**2
    return 12742 * math.asin(math.sqrt(h))

# Infinite speed: order within one-hour slots is free, so use nearest neighbour inside each slot.
rows.sort(key=lambda r: r["t"])
t0 = round(rows[0]["t"] * 4) / 4
slots = {}
for r in rows:
    slots.setdefault(round(r["t"] * 4) / 4, []).append(r)
path = []
for k in sorted(slots):
    g = slots[k]
    n = len(g)
    cur = path[-1] if path else g.pop(0)
    if not path: path.append(cur)
    while g:
        nxt = min(g, key=lambda r: km(cur, r))
        g.remove(nxt); path.append(nxt); cur = nxt
    for i, r in enumerate(path[-n:]):  # spread the slot's visits over its 15 minutes
        r["t"] = k + 0.25 * i / n
home = lambda t: dict(n="North Pole", c="Home", pop=0, lon=0, lat=90, t=t)
path = [home(t0 - 1.5)] + path + [home(path[-1]["t"] + 1.5)]  # leaves home 90 min before the first stop, returns after Honolulu
t0 -= 1.5
dist = 0
for i, r in enumerate(path):
    r["d"] = dist = dist + (km(path[i-1], r) if i else 0)
    r["h"] = round(r["t"] - t0, 3)
    del r["t"]
span = path[-1]["h"]
sp = [(km(path[i-1], path[i]) / ((path[i]["h"] - path[i-1]["h"]) * 3600 or 1e-9)) for i in range(1, len(path))]
print("peak", round(max(sp)), "km/s", "median", round(sorted(sp)[len(sp)//2], 1))
print(len(path), "cities", round(dist), "km", span, "h", round(dist/span/3600, 2), "km/s")
json.dump(dict(t0=t0, cities=path, km=round(dist), hours=span), open("cities.json", "w"), separators=(",", ":"))
