"""Classify LA zoning into six groups, dissolve, simplify, write map.svg + shares."""
import json, pathlib
from shapely.geometry import shape, Polygon, MultiPolygon
from shapely.ops import transform, unary_union
from pyproj import Transformer

D = pathlib.Path(__file__).parent
COLORS = {"one": "#c8743a", "two": "#e8b46c", "apt": "#fbeccb",
          "shop": "#3fb0c4", "ind": "#7d72aa", "park": "#3a4a41"}

def classify(p):
    code = p["ZONE_CLASS"] or p["USE_DISTRICT"] or ""
    cat = p["CATEGORY"] or ""
    base = code.split("(")[0]
    if code in ("FRWY", "FWY", "VARIOUS", ""):
        return None  # freeway right-of-way and unmapped: left blank like streets
    if cat == "Parking":  # R1P, R3P... = base zone with a parking strip; P/PB = parking lots
        if base in ("P", "PB"): return "shop"
        base = base[:-1]
    if base.startswith("USC") or code in ("LAX", "SL") or cat in ("Open Space", "Public Facilities", "Public"):
        return "park"
    if base.startswith(("R1", "RE", "RS", "RU", "RZ", "RA", "A1", "A2")) and base not in ("RAS3", "RAS4") or base == "RW1":
        return "one"
    if base.startswith(("R2", "RD")) or base in ("RW2", "RMP"):
        return "two"
    if base.startswith(("R3", "R4", "R5", "RAS", "RX", "RG")) or code in ("PVSP", "HR(EC)"):
        return "apt"
    if cat in ("Manufacturing", "Industrial", "Industrial-Mixed", "Hybrid Industrial") and code not in ("CCS", "UC(CA)", "UV(CA)"):
        return "ind"
    if cat in ("Commercial", "Commercial-Mixed") or code in ("CCS", "UC(CA)", "UV(CA)"):
        return "shop"
    raise ValueError(f"unclassified {code} / {cat}")

def main():
    t = Transformer.from_crs(4326, 32611, always_xy=True).transform
    feats = json.loads((D / "data" / "zoning.geojson").read_text())["features"]
    groups = {k: [] for k in COLORS}
    for f in feats:
        k = classify(f["properties"])
        if k: groups[k].append(transform(t, shape(f["geometry"]).buffer(0)))

    area = {k: sum(g.area for g in v) for k, v in groups.items()}
    tot = sum(area.values())
    shares = {k: round(100 * a / tot, 1) for k, a in area.items()}
    built = tot - area["park"]
    shares["one_of_nonpark"] = round(100 * area["one"] / built, 1)
    shares["one_two_of_nonpark"] = round(100 * (area["one"] + area["two"]) / built, 1)
    shares["sq_mi"] = round(tot / 2.59e6, 1)
    print(shares)

    merged = {k: unary_union(v) for k, v in groups.items()}
    x0, y0, x1, y1 = unary_union(list(merged.values())).bounds
    W = 1000  # svg width units; height follows aspect
    s = W / (x1 - x0)
    H = (y1 - y0) * s
    tol = 0.25 / s  # quarter of an svg unit

    def ring(cs):
        pts = [f"{(x - x0) * s:.1f},{(y1 - y) * s:.1f}" for x, y in cs]
        return "M" + "L".join(pts) + "Z"

    def path(g):
        polys = g.geoms if isinstance(g, MultiPolygon) else [g] if isinstance(g, Polygon) else [p for p in g.geoms if isinstance(p, Polygon)]
        return "".join(ring(p.exterior.coords) + "".join(ring(r.coords) for r in p.interiors) for p in polys if p.area > tol * tol * 4)

    order = ["park", "one", "two", "apt", "shop", "ind"]
    body = "".join(f'<path fill="{COLORS[k]}" fill-rule="evenodd" d="{path(merged[k].simplify(tol))}"/>' for k in order)
    (D / "map.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H:.0f}">{body}</svg>')
    (D / "data" / "shares.json").write_text(json.dumps(shares, indent=1))
    (D / "data" / "frame.json").write_text(json.dumps({"x0": x0, "y1": y1, "s": s, "W": W, "H": H}))
    print("map.svg", (D / "map.svg").stat().st_size // 1000, "KB", f"{W}x{H:.0f}")

if __name__ == "__main__":
    main()
