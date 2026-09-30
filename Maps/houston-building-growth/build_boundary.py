"""Fetch Houston city-limit polygon from Census TIGER/Line places (TX), write data/houston_boundary.geojson."""
import json, zipfile, io, urllib.request
import shapefile  # pyshp

URL = "https://www2.census.gov/geo/tiger/TIGER2023/PLACE/tl_2023_48_place.zip"

with urllib.request.urlopen(URL) as resp:
    zbytes = resp.read()

zf = zipfile.ZipFile(io.BytesIO(zbytes))
shp = io.BytesIO(zf.read("tl_2023_48_place.shp"))
dbf = io.BytesIO(zf.read("tl_2023_48_place.dbf"))
sf = shapefile.Reader(shp=shp, dbf=dbf)
fields = [f[0] for f in sf.fields[1:]]

for sr in sf.shapeRecords():
    rec = dict(zip(fields, sr.record))
    if rec.get("NAME") == "Houston":
        geom = sr.shape.__geo_interface__
        with open("data/houston_boundary.geojson", "w") as f:
            json.dump({"type": "Feature", "properties": rec, "geometry": geom}, f)
        print("wrote Houston boundary, GEOID", rec.get("GEOID"))
        break
else:
    raise SystemExit("Houston not found in TIGER places file")
