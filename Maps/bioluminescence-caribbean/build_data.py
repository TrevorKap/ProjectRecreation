"""Fetch VIIRS monthly chlorophyll (ERDDAP) for the North Sea region + bioluminescent-species OBIS grid -> compact files."""
import csv,io,json,math,urllib.request,collections
from PIL import Image
S=3
T=["2025-11-01","2025-12-01","2026-01-01","2026-02-01","2026-03-01","2026-04-01","2026-05-01","2026-06-01","2026-07-01","2026-08-01","2026-09-01","2026-10-01"]
N,S_,W,E_=45,-5,-115,-30
def get(u):
    for i in range(3):
        try: return urllib.request.urlopen(u,timeout=300).read().decode()
        except Exception as e: err=e
    raise err
W0=None
for t in T:
    u=f"https://coastwatch.pfeg.noaa.gov/erddap/griddap/nesdisVHNSQchlaMonthly.csv?chlor_a[({t}T12:00:00Z)][(0.0)][({N}):{S}:({S_})][({W}):{S}:({E_})]"
    rows=list(csv.reader(io.StringIO(get(u))))[2:]
    lats=sorted({float(r[2]) for r in rows},reverse=True);lons=sorted({float(r[3]) for r in rows})
    la={v:i for i,v in enumerate(lats)};lo={v:i for i,v in enumerate(lons)}
    im=Image.new("L",(len(lons),len(lats)),0)  # 0 = no data
    px=im.load()
    for r in rows:
        try:v=float(r[4])
        except:continue
        if v!=v or v<=0:continue
        # log10 chl 0.03..30 -> 1..255
        q=int(max(1,min(255,(math.log10(v)+1.5)/3*254+1)))
        px[lo[float(r[3])],la[float(r[2])]]=q
    im.save(f"data/chl_{t[:7]}.png");print(t,im.size)
meta=dict(lat=[lats[0],lats[-1]],lon=[lons[0],lons[-1]],w=len(lons),h=len(lats),dates=T)
json.dump(meta,open("data/meta.json","w"))
# OBIS bioluminescent dinoflagellate records, geohash-3 grid cells
sp=["Noctiluca scintillans","Lingulodinium polyedra","Pyrodinium bahamense","Gonyaulax spinifera","Tripos fusus","Protoperidinium depressum","Pyrocystis lunula","Pyrocystis fusiformis","Alexandrium tamarense","Pyrophacus horologium","Tripos furca","Alexandrium catenella"]
import urllib.parse
cells=collections.defaultdict(int)
for s in sp:
    d=json.loads(get("https://api.obis.org/v3/occurrence/grid/3?scientificname="+urllib.parse.quote(s)))
    for f in d.get("features",[]):
        c=f["geometry"]["coordinates"][0];cells[(round((c[0][0]+c[2][0])/2,2),round((c[0][1]+c[2][1])/2,2))]+=f["properties"]["n"]
json.dump([[k[0],k[1],v] for k,v in cells.items()],open("data/records.json","w"))
print(len(cells),sum(cells.values()))
