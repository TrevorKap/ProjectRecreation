"""Paris transit reach: Transitous one-to-all stop times + OSM street walk, bucketed by minute.
Needs raw/idf.osm.pbf (Geofabrik) and pip install osmium scipy numpy."""
import json, subprocess, sys
import numpy as np, osmium
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

ORIGIN = (48.8610, 2.3470)  # Chatelet-Les Halles
URL = ("https://api.transitous.org/api/v1/one-to-all?one=%f,%f&time=2026-11-24T07:00:00Z"
       "&maxTravelTime=40&arriveBy=false" % ORIGIN)  # 07:00Z = 08:00 CET
LIMIT, WALK = 40.0, 1.3 * 60  # minutes, meters per minute
BBOX = (48.60, 1.95, 49.05, 2.70)
HW = {"primary", "secondary", "tertiary", "residential", "unclassified", "living_street", "pedestrian",
      "primary_link", "secondary_link", "tertiary_link", "road"}

subprocess.run(["curl", "-s", "-m", "120", URL, "-o", "data/o2a.json"], check=True)
stops = json.load(open("data/o2a.json"))["all"]
S = np.array([(s["place"]["lat"], s["place"]["lon"], s["duration"]) for s in stops])
print(len(S), "stops")


class H(osmium.SimpleHandler):
    def __init__(s):
        super().__init__(); s.ways = []
    def way(s, w):
        t = w.tags
        if t.get("highway") in HW and t.get("foot") != "no" and t.get("access") not in ("private", "no"):
            try:
                s.ways.append([(n.ref, n.lon, n.lat) for n in w.nodes if BBOX[1] < n.lon < BBOX[3] and BBOX[0] < n.lat < BBOX[2]])
            except osmium.InvalidLocationError:
                pass


h = H()
h.apply_file("raw/idf.osm.pbf", locations=True, idx="flex_mem")
print(len(h.ways), "ways")

ids = {}; xy = []
def nid(r, lon, lat):
    i = ids.get(r)
    if i is None:
        i = ids[r] = len(xy); xy.append((lon, lat))
    return i
paths = [[nid(*p) for p in w] for w in h.ways if len(w) > 1]
xy = np.array(xy); N = len(xy)
k = np.cos(np.radians(48.85))
m = np.c_[xy[:, 0] * 111320 * k, xy[:, 1] * 110574]
a = np.concatenate([p[:-1] for p in paths]); b = np.concatenate([p[1:] for p in paths])
w = np.hypot(*(m[a] - m[b]).T) / WALK
g = coo_matrix((np.r_[w, w], (np.r_[a, b], np.r_[b, a])), shape=(N + 1, N + 1)).tocsr()

# virtual source N -> snapped stops with arrival minutes (+ origin at 0)
st = np.r_[S, [[*ORIGIN, 0]]]
sm = np.c_[st[:, 1] * 111320 * k, st[:, 0] * 110574]
d, near = cKDTree(m).query(sm)
keep = (d < 250) & (st[:, 2] < LIMIT)
src = coo_matrix((np.maximum(st[keep, 2], 1e-3), (np.full(keep.sum(), N), near[keep])), shape=(N + 1, N + 1))
g = (g + src).tocsr()
t = dijkstra(g, indices=N, limit=LIMIT)[:N]
print((t < LIMIT).sum(), "nodes reached")

# merge consecutive edges in the same minute bucket into lines
bk = np.where(t < LIMIT, np.ceil(t).astype(int), 0)
out = {i: [] for i in range(1, 41)}
for p in paths:
    cur, cb = [], 0
    for u, v in zip(p[:-1], p[1:]):
        e = max(t[u], t[v])
        eb = int(np.ceil(e)) if e < LIMIT else 0
        if eb != cb and cur:
            if cb and len(cur) > 1: out[cb].append(cur)
            cur = [u]
        if not cur: cur = [u]
        cb = eb; cur.append(v)
    if cb and len(cur) > 1: out[cb].append(cur)
res = {str(i): [[[round(float(xy[n][0]), 5), round(float(xy[n][1]), 5)] for n in l] for l in ls] for i, ls in out.items() if ls}
json.dump({"origin": [ORIGIN[1], ORIGIN[0]], "mins": res}, open("data/reach.json", "w"), separators=(",", ":"))
print("lines per minute", {i: len(v) for i, v in out.items() if i % 10 == 0})
