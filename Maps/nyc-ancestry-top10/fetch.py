import json,urllib.request,io
U="https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-%s.dat"
P=("1400000US36005","1400000US36047","1400000US36061","1400000US36081","1400000US36085")
out={}
for g in ["b04006","b02018","b03001"]:
    G=g.upper()
    lab=json.load(urllib.request.urlopen(f"https://api.census.gov/data/2024/acs/acs5/groups/{G}.json"))["variables"]
    labels={k.replace("E","_E",1) if False else f"{G}_E{k[-4:-1]}":v["label"] for k,v in lab.items() if k.endswith("E") and k.startswith(G+"_") and "Annotation" not in v["label"]}
    json.dump(labels,open(f"data/labels_{G}.json","w"))
    f=io.TextIOWrapper(urllib.request.urlopen(U%g),encoding="utf-8")
    h=f.readline().rstrip("\n").split("|")
    ei=[i for i,c in enumerate(h) if "_E" in c]
    for line in f:
        if not line.startswith(P): continue
        r=line.rstrip("\n").split("|")
        d=out.setdefault(r[0][-11:],{})
        for i in ei:
            try: d[h[i]]=int(r[i])
            except: d[h[i]]=0
    print(g,len(out),flush=True)
json.dump(out,open("data/raw.json","w"))
