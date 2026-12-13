"""Build data.js: lower-48 hospitals that report obstetric services.

CMS Provider of Services (Q3 2026) -> Census batch geocoder -> town center fallback (Nominatim).
Run from this folder: python fetch.py
"""
import csv, io, json, time, urllib.parse, urllib.request, uuid
import pandas as pd

POS = ("https://data.cms.gov/sites/default/files/2026-10/e5a8afbb-a1f4-4d3b-bdb9-3968e194da0e/"
       "Hospital_and_other.DATA.Q3_2026.csv")
UA = {"User-Agent": "map-geocode-script"}

def get(url, data=None, headers={}):
    return urllib.request.urlopen(urllib.request.Request(url, data, {**UA, **headers}), timeout=900).read()

d = pd.read_csv(io.BytesIO(get(POS)), dtype=str, encoding="latin-1")
# active (termination code 00) hospitals (category 01); OB codes 1-3 = obstetrics provided
h = d[(d.PRVDR_CTGRY_CD == "01") & (d.PGM_TRMNTN_CD == "00") & d.OB_SRVC_CD.isin(["1", "2", "3"])
      & ~d.STATE_CD.isin(["AK", "HI", "PR", "VI", "GU", "MP", "AS"])]

buf = io.StringIO()
csv.writer(buf).writerows([r.PRVDR_NUM, r.ST_ADR, r.CITY_NAME, r.STATE_CD, r.ZIP_CD[:5]] for r in h.itertuples())
b = uuid.uuid4().hex
body = (f'--{b}\r\nContent-Disposition: form-data; name="benchmark"\r\n\r\nPublic_AR_Current\r\n'
        f'--{b}\r\nContent-Disposition: form-data; name="addressFile"; filename="a.csv"\r\n\r\n'
        f'{buf.getvalue()}\r\n--{b}--\r\n').encode()
res = get("https://geocoding.geo.census.gov/geocoder/locations/addressbatch", body,
          {"Content-Type": f"multipart/form-data; boundary={b}"}).decode("latin-1")
pts = {r[0]: [float(x) for x in r[5].split(",")] for r in csv.reader(io.StringIO(res)) if r[2] == "Match"}

out, towns, cache = [], 0, {}
for r in h.itertuples():
    p = pts.get(r.PRVDR_NUM)
    if not p:
        city = r.CITY_NAME.replace("LEES SUMMIT", "LEE'S SUMMIT")
        k = (city, r.STATE_CD)
        if k not in cache:
            q = urllib.parse.urlencode(dict(city=city, state=r.STATE_CD, countrycodes="us", format="json", limit=1))
            j = json.loads(get("https://nominatim.openstreetmap.org/search?" + q))
            cache[k] = [float(j[0]["lon"]), float(j[0]["lat"])] if j else None
            time.sleep(1.1)
        p, towns = cache[k], towns + 1
    if p:
        out.append([round(p[0], 4), round(p[1], 4), r.FAC_NAME, r.CITY_NAME, r.STATE_CD])

assert len(out) > 2500, "too few hospitals; check the POS columns"
open("data.js", "w").write("const HOSPITALS=" + json.dumps(out, separators=(",", ":")) + ";")
print(len(h), "hospitals,", len(out), "placed,", towns, "at town center")
