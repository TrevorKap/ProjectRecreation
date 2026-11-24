import json
from shapely.geometry import shape,mapping
from shapely.strtree import STRtree
raw=json.load(open("data/raw.json"))
tr=json.load(open("data/tracts_cb.geojson"))["features"]
nta=json.load(open("data/nta.geojson"))["features"]
polys=[shape(f["geometry"]) for f in nta]; tree=STRtree(polys)
agg={}
for f in tr:
    d=raw.get(f["properties"]["g"])
    if not d: continue
    c=shape(f["geometry"]).representative_point()
    ni=next((int(i) for i in tree.query(c) if polys[i].contains(c)),None)
    if ni is None: ni=int(tree.nearest(c))
    a=agg.setdefault(ni,[0,0,0])
    a[0]+=d["B05002_E001"];a[1]+=d["B05002_E004"];a[2]+=d["B05002_E013"]
feats=[];rows=[]
for i,f in enumerate(nta):
    p=f["properties"];a=agg.get(i,[0,0,0])
    g=polys[i].simplify(0.00012)
    if g.is_empty: continue
    m=mapping(g)
    r=lambda ring:[[round(x,4),round(y,4)] for x,y in ring]
    m["coordinates"]=[[r(rg) for rg in pl] for pl in m["coordinates"]] if m["type"]=="MultiPolygon" else [[r(rg) for rg in m["coordinates"]]]
    m["type"]="MultiPolygon"
    feats.append({"type":"Feature","geometry":m,"properties":{"n":p["ntaname"],"b":p["boroname"],"t":p["ntatype"],"p":a[0],"s":a[1],"f":a[2]}})
    if a[0]>=4000 and p["ntatype"]=="0": rows.append((a[1]/a[0],p["ntaname"],p["boroname"],a[0]))
rows.sort(reverse=True)
print(rows[:8]);print(rows[-8:])
sh=sorted(r[0] for r in rows);print([round(sh[int(len(sh)*q)],3) for q in (.1,.25,.5,.75,.9,.97)])
T=[sum(a[k] for a in agg.values()) for k in range(3)];print(T)
open("data.js","w").write("const NTA="+json.dumps({"type":"FeatureCollection","features":feats},separators=(",",":"))+";")

h=open("template.html",encoding="utf-8").read()
open("index.html","w",encoding="utf-8").write(h.replace("/*DATA*/",open("data.js").read()))
open("video.html","w",encoding="utf-8").write(open("video_template.html",encoding="utf-8").read().replace("/*DATA*/",open("data.js").read()))
