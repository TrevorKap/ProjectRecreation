import json, time, urllib.request, urllib.parse
Q = '[out:json][timeout:90];rel["boundary"="national_park"]["name"="North Cascades National Park"];out geom;'
for host in ["https://overpass-api.de/api/interpreter","https://overpass.kumi.systems/api/interpreter","https://overpass.private.coffee/api/interpreter"]:
    try:
        req = urllib.request.Request(host, urllib.parse.urlencode({"data": Q}).encode(), headers={"User-Agent":"mapping-challenge/1.0"})
        d = json.load(urllib.request.urlopen(req, timeout=120)); break
    except Exception as e:
        print(host, e); time.sleep(3)
json.dump(d, open("cache/boundary_osm.json","w"))
for el in d["elements"]:
    print(el["id"], el["tags"].get("name"), len(el["members"]))
