"""Compact a raw dump into data.json rows:
[lon, lat, name, character, group, period_s, range_nm, colours, tier]
tier 0 shows from orbit, 4 only at the closest zoom.
Usage: build.py wd.json (Wikidata lighthouses) or build.py lights_raw.json (Overpass seamark nodes)
"""
import json, re, sys

src = json.load(open(sys.argv[1], encoding="utf-8"))
best = {}
if isinstance(src, list):  # Wikidata: no light character, notability (sitelinks) sets the tier
    for w in src:
        tier = 0 if w["sl"] >= 4 else 1 if w["sl"] >= 3 else 2 if w["sl"] >= 2 else 3 if w["sl"] >= 1 else 4
        key = (round(w["lon"], 3), round(w["lat"], 3))
        if key not in best or w["sl"] > best[key][0]:
            best[key] = (w["sl"], [round(w["lon"], 4), round(w["lat"], 4), w["name"][:48], "", 1, 0, 0, "", tier, "", 0])
    src = {"elements": []}
raw = src["elements"]
for e in raw:
    t = e.get("tags", {})
    lat, lon = e.get("lat"), e.get("lon")
    if lat is None:
        continue
    # light tags may sit on the main light (seamark:light:*) or on a numbered sub-light (:1:)
    def g(k):
        return t.get("seamark:light:" + k) or t.get("seamark:light:1:" + k)
    ch = g("character") or ""
    col = g("colour") or ""
    per = g("period") or ""
    rng = g("range") or ""
    grp = g("group") or ""
    hgt = g("height") or t.get("height") or ""
    has_light = bool(ch or col or per or rng or t.get("seamark:type", "").startswith("light"))
    if not has_light and t.get("man_made") != "lighthouse":
        continue
    try: per = float(re.findall(r"[\d.]+", per)[0])
    except Exception: per = 0
    try: rng = float(re.findall(r"[\d.]+", rng)[0])
    except Exception: rng = 0
    try: hgt = round(float(re.findall(r"[\d.]+", hgt)[0]))
    except Exception: hgt = 0
    if rng > 40: rng = 0  # mis-tagged, longest real lights are about 30 nm
    n = 1
    m = re.search(r"\((\d+)", ch or "") or re.search(r"(\d+)", grp)
    if m: n = max(1, min(int(m.group(1)), 5))
    ch_base = re.match(r"[A-Za-z+]+", ch or "")
    ch_base = ch_base.group(0) if ch_base else ""
    name = t.get("seamark:name") or t.get("name") or ""
    tier = 0 if rng >= 18 else 1 if rng >= 12 else 2 if rng >= 8 else 3 if rng >= 5 else 4
    row = [round(lon, 4), round(lat, 4), name[:48], ch_base, n, per, rng, col.replace(";", ","), tier, "", hgt]
    score = (bool(ch_base)) + (per > 0) + (rng > 0) + bool(name)
    key = (round(lon, 3), round(lat, 3))  # ~100 m: one lighthouse mapped as several nodes
    if key not in best or score > best[key][0]:
        best[key] = (score, row)

rows = [r for _, r in best.values()]
rows.sort(key=lambda r: r[8])
json.dump(rows, open("data.json", "w", encoding="utf-8"), separators=(",", ":"), ensure_ascii=False)
print(len(rows), "lights;",
      sum(1 for r in rows if r[5] > 0), "with period;",
      sum(1 for r in rows if r[6] > 0), "with range;",
      sum(1 for r in rows if r[3]), "with character")
