import json,math,base64,numpy as np
from PIL import Image,ImageDraw
from scipy.ndimage import gaussian_filter
from shapely.geometry import shape
from shapely.ops import unary_union
from shapely.strtree import STRtree
raw=json.load(open("data/raw.json"))
tr=json.load(open("data/tracts_cb.geojson"))["features"]
nta=json.load(open("data/nta.geojson"))["features"]
# name, ACS variable, neon color
G=[("Dominicans","B03001_E007","#3a5a8c"),("Chinese","B02018_E002","#b23a3a"),
("Puerto Ricans","B03001_E005","#b8801a"),("Italians","B04006_E051","#8a4f7d"),
("Irish","B04006_E049","#3f7d5a"),("Mexicans","B03001_E004","#c4622d"),
("Germans","B04006_E042","#3e8190"),("Indians","B02018_E021","#6b5aa6"),
("Jamaicans","B04006_E102","#7a8f24"),("Ecuadorians","B03001_E021","#2f8f86")]
CELL=200
lon0,lon1,lat0,lat1=-74.27,-73.68,40.48,40.93
dlat=CELL/110574; dlon=CELL/(111320*math.cos(math.radians(40.7)))
W=int((lon1-lon0)/dlon)+1; H=int((lat1-lat0)/dlat)+1
gx=lambda x:(x-lon0)/dlon; gy=lambda y:(lat1-y)/dlat
def polys(geom):
    return list(geom.geoms) if geom.geom_type=="MultiPolygon" else [geom]
def draw(im,geom,v):
    d=ImageDraw.Draw(im)
    for p in polys(geom): d.polygon([(gx(x),gy(y)) for x,y in p.exterior.coords],fill=v)
ntapoly=[shape(f["geometry"]) for f in nta]; tree=STRtree(ntapoly)
land=Image.new("F",(W,H),0); geoms=[]
for f in tr:
    g=shape(f["geometry"]); geoms.append((f["properties"]["g"],g)); draw(land,g,1)
L=(np.asarray(land)>0).astype(float)
imgs=[Image.new("F",(W,H),0) for _ in G]; info=[]
for gid,g in geoms:
    d=raw.get(gid)
    if not d: continue
    pop=d["B04006_E001"]; c=g.representative_point()
    ni=next((int(i) for i in tree.query(c) if ntapoly[i].contains(c)),None)
    sh=[100*d[v]/pop if pop>=300 else 0 for _,v,_ in G]
    for i,s in enumerate(sh):
        if s>0: draw(imgs[i],g,s)
    info.append((ni,pop,[d[v] for _,v,_ in G],(c.x,c.y),[round(s,1) for s in sh]))
SIG=1.4
den=gaussian_filter(L,SIG)
groups=[]
for i,(name,v,col) in enumerate(G):
    B=gaussian_filter(np.asarray(imgs[i])*L,SIG)/np.maximum(den,1e-6)*(L>0)
    cap=float(np.percentile(B[L>0],99.2)); cap=max(1,round(cap)) if cap>=2 else round(cap*2)/2
    q=np.where(L>0,1+np.round(254*np.minimum(1,B/cap)),0).astype(np.uint8)
    tot=sum(r[2][i] for r in info)
    by={}
    for ni,pop,cnt,c,sh in info:
        if ni is None: continue
        b=by.setdefault(ni,[0,0,None,-1]); b[0]+=cnt[i]; b[1]+=pop
        if sh[i]>b[3]: b[3]=sh[i]; b[2]=c
    cand=sorted(((b[0]/b[1],ni,b[2]) for ni,b in by.items() if b[1]>=4000 and nta[ni]["properties"]["ntatype"]=="0"),reverse=True)
    labs=[]
    for s,ni,c in cand:
        if all(((c[0]-l["c"][0])*84)**2+((c[1]-l["c"][1])*111)**2>16 for l in labs):
            labs.append({"n":nta[ni]["properties"]["ntaname"],"s":round(100*s),"c":[round(c[0],5),round(c[1],5)]})
        if len(labs)==3: break
    groups.append({"name":name,"color":col,"total":tot,"cap":cap,"labels":labs,"a":base64.b64encode(q.tobytes()).decode()})
    print(i,name,tot,cap,[(l["n"],l["s"]) for l in labs])
u=unary_union([g.buffer(0.00015) for _,g in geoms]).buffer(-0.00015).simplify(0.00025)
rings=[]
for p in polys(u):
    if p.area<2e-6: continue
    rings.append([round(((gx(x))-W/2)*CELL) if k==0 else round((H/2-gy(y))*CELL) for x,y in p.exterior.coords for k in (0,1)])
grid={"W":W,"H":H,"CELL":CELL,"lon0":lon0,"lat1":lat1,"dlon":dlon,"dlat":dlat}
open("data.js","w").write("const GRID="+json.dumps(grid)+";\nconst GROUPS="+json.dumps(groups,separators=(",",":"))+";\nconst OUTLINE="+json.dumps(rings,separators=(",",":"))+";\n")
h=open("template.html",encoding="utf-8").read()
open("index.html","w",encoding="utf-8").write(h.replace("/*DATA*/",open("data.js",encoding="utf-8").read()))
print(W,H,len(rings))
