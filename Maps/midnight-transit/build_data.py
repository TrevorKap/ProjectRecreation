"""Fetch real OSM data for Midnight Transit: night-bus/24hr-subway stops + 24/7 venues per city.
Overpass API, no key needed. Run once, caches to data/cities.json.
"""
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

ENDPOINT = "https://overpass-api.de/api/interpreter"
DATA_DIR = Path(__file__).parent / "data"

# bbox = (south, west, north, east). mode: "night_bus" uses route_ref~N pattern
# bus stops (real Noctilien/Night Bus/Nachtbus/night-bus networks); "subway_all"
# uses all-night subway/metro stations (systems that never fully close).
CITIES = {
    "paris":    dict(name="Paris", country="France", bbox=(48.75, 2.20, 48.95, 2.45),
                      mode="night_bus", hub=("Gare du Nord", 2.3553, 48.8809),
                      lon=2.3522, lat=48.8566),
    "london":   dict(name="London", country="UK", bbox=(51.28, -0.35, 51.55, 0.15),
                      mode="night_bus", hub=("King's Cross St Pancras", -0.1233, 51.5320),
                      lon=-0.1276, lat=51.5074),
    "berlin":   dict(name="Berlin", country="Germany", bbox=(52.40, 13.15, 52.62, 13.60),
                      mode="night_bus", hub=("Alexanderplatz", 13.4132, 52.5219),
                      lon=13.4050, lat=52.5200),
    "hongkong": dict(name="Hong Kong", country="China", bbox=(22.20, 114.05, 22.35, 114.30),
                      mode="night_bus", hub=("Central Station", 114.1578, 22.2819),
                      lon=114.1694, lat=22.3193),
    "barcelona": dict(name="Barcelona", country="Spain", bbox=(41.30, 2.00, 41.50, 2.25),
                      mode="night_bus", hub=("Barcelona Sants", 2.1403, 41.3792),
                      lon=2.1734, lat=41.3851),
    "newyork":  dict(name="New York City", country="USA", bbox=(40.55, -74.05, 40.90, -73.75),
                      mode="subway_all", hub=("Times Sq-42 St", -73.9863, 40.7557),
                      lon=-74.0060, lat=40.7128),
    "chicago":  dict(name="Chicago", country="USA", bbox=(41.60, -87.95, 42.05, -87.50),
                      mode="subway_all", hub=("Clark/Lake", -87.6295, 41.8858),
                      lon=-87.6298, lat=41.8781),
}


def overpass(query, retries=4):
    data = urllib.parse.urlencode({"data": query}).encode()
    for attempt in range(retries):
        try:
            req = urllib.request.Request(ENDPOINT, data=data, headers={"User-Agent": "30DayMapChallenge/1.0"})
            with urllib.request.urlopen(req, timeout=150) as r:
                return json.load(r)
        except Exception as e:
            wait = 15 * (attempt + 1)
            print(f"  retry {attempt+1}/{retries} after {e} (waiting {wait}s)")
            time.sleep(wait)
    return {"elements": []}


def night_points(bbox, mode):
    s, w, n, e = bbox
    if mode == "night_bus":
        q = f"""[out:json][timeout:120];
        (
          node["highway"="bus_stop"]["route_ref"~"N[0-9]"]({s},{w},{n},{e});
          node["public_transport"="stop_position"]["route_ref"~"N[0-9]"]({s},{w},{n},{e});
        );
        out;"""
    else:
        q = f"""[out:json][timeout:120];
        node["railway"="station"]["station"="subway"]({s},{w},{n},{e});
        out;"""
    res = overpass(q)
    return [[el["lon"], el["lat"]] for el in res["elements"] if "lon" in el]


def venue_points(bbox):
    s, w, n, e = bbox
    q = f"""[out:json][timeout:120];
    (
      node["amenity"]["opening_hours"="24/7"]({s},{w},{n},{e});
      node["shop"]["opening_hours"="24/7"]({s},{w},{n},{e});
    );
    out 300;"""
    res = overpass(q)
    return [[el["lon"], el["lat"]] for el in res["elements"] if "lon" in el]


def main():
    DATA_DIR.mkdir(exist_ok=True)
    out = {}
    for slug, c in CITIES.items():
        print(f"{c['name']}...")
        night = night_points(c["bbox"], c["mode"])
        print(f"  night stops: {len(night)}")
        time.sleep(8)
        venues = venue_points(c["bbox"])
        print(f"  24/7 venues: {len(venues)}")
        time.sleep(8)
        out[slug] = {
            "name": c["name"], "country": c["country"],
            "lon": c["lon"], "lat": c["lat"],
            "mode": c["mode"],
            "hub": {"name": c["hub"][0], "lon": c["hub"][1], "lat": c["hub"][2]},
            "bbox": list(c["bbox"]),
            "night": night,
            "venues": venues,
        }
        (DATA_DIR / "cities.json").write_text(json.dumps(out), encoding="utf-8")
    print("done ->", DATA_DIR / "cities.json")


if __name__ == "__main__":
    main()
