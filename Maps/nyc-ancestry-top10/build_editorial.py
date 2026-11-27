import json,numpy as np
from shapely.geometry import shape,mapping
from shapely.strtree import STRtree
raw=json.load(open("data/raw.json"))
tr=json.load(open("data/tracts_cb.geojson"))["features"]
nta=json.load(open("data/nta.geojson"))["features"]
# name, tab var, total var, colour, short noun
G=[("Dominicans","B03001_E007","#3a5a8c"),("Chinese","B02018_E002","#b23a3a"),
("Puerto Ricans","B03001_E005","#b8801a"),("Italians","B04006_E051","#8a4f7d"),
("Irish","B04006_E049","#3f7d5a"),("Mexicans","B03001_E004","#c4622d"),
("Germans","B04006_E042","#3e8190"),("Indians","B02018_E021","#6b5aa6"),
("Jamaicans","B04006_E102","#7a8f24"),("Ecuadorians","B03001_E021","#2f8f86")]
ntapoly=[shape(f["geometry"]) for f in nta]; tree=STRtree(ntapoly)
def r5(c): return [[[round(x,5),round(y,5)] for x,y in ring] for ring in c]
feats=[];spikes=[];info=[]
for f in tr:
    g=f["properties"]["g"]; d=raw.get(g)
    if not d: continue
    pop=d["B04006_E001"]; geom=shape(f["geometry"]).simplify(0.00006)
    if geom.is_empty: continue
    c=geom.representative_point()
    ni=next((int(i) for i in tree.query(c) if ntapoly[i].contains(c)),None)
    sh=[round(100*d[v]/pop,1) if pop>=300 else 0 for _,v,_ in G]
    p={f"s{i}":s for i,s in enumerate(sh)}
    gj=mapping(geom); gj["coordinates"]=[r5(pl) for pl in gj["coordinates"]] if gj["type"]=="MultiPolygon" else r5(gj["coordinates"])
    rad=min(0.0011,max(0.0002,(geom.area/3.14159)**.5*0.28))
    sp=c.buffer(rad,quad_segs=2); spg=mapping(sp); spg["coordinates"]=r5(spg["coordinates"])
    if max(sh)>0: spikes.append({"type":"Feature","properties":p,"geometry":spg})
    feats.append({"type":"Feature","properties":p,"geometry":gj})
    info.append((ni,pop,[d[v] for _,v,_ in G],(c.x,c.y),sh))
groups=[]
for i,(name,v,col) in enumerate(G):
    tot=sum(r[2][i] for r in info)
    vals=sorted(r[4][i] for r in info if r[4][i]>0)
    cap=float(np.percentile(vals,98)); cap=max(1,round(cap)) if cap>=2 else round(cap*2)/2
    by={}
    for ni,pop,cnt,c,sh in info:
        if ni is None: continue
        b=by.setdefault(ni,[0,0,None,-1]); b[0]+=cnt[i]; b[1]+=pop
        if sh[i]>b[3]: b[3]=sh[i]; b[2]=c
    cand=sorted(((b[0]/b[1],ni,b[2],b[3]) for ni,b in by.items() if b[1]>=4000 and nta[ni]["properties"]["ntatype"]=="0"),reverse=True)
    labs=[]
    for s,ni,c,m in cand:
        if all(((c[0]-l["c"][0])*84)**2+((c[1]-l["c"][1])*111)**2>16 for l in labs):
            labs.append({"n":nta[ni]["properties"]["ntaname"],"s":round(100*s),"m":m,"c":[round(c[0],5),round(c[1],5)]})
        if len(labs)==3: break
    groups.append({"name":name,"color":col,"total":tot,"cap":cap,"labels":labs})
    print(i,name,tot,cap,[(l["n"],l["s"]) for l in labs])
tok=open("../mapbox.txt").read().strip()
open("data.js","w").write("const GROUPS="+json.dumps(groups)+";\nconst SPIKES="+json.dumps({"type":"FeatureCollection","features":spikes},separators=(",",":"))+";\nconst TRACTS="+json.dumps({"type":"FeatureCollection","features":feats},separators=(",",":"))+";\n")

h=open("template.html",encoding="utf-8").read()
open("index.html","w",encoding="utf-8").write(h.replace("/*DATA*/",open("data.js",encoding="utf-8").read()))
