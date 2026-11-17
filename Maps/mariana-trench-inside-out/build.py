"""GEBCO_2020 (NOAA CoastWatch ERDDAP, keyless) -> grid.bin (int16, north-up rows) + grid.json for index.html."""
import json, os, urllib.request
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
N, S, W, E, STRIDE = 14.3, 10.7, 141.3, 146.3, 2  # 2 x 15" = 30" (~0.9 km)
URL = ("https://coastwatch.pfeg.noaa.gov/erddap/griddap/GEBCO_2020.csv?"
       f"elevation%5B({S}):{STRIDE}:({N})%5D%5B({W}):{STRIDE}:({E})%5D")

csv = os.path.join(HERE, "gebco.csv")
if not os.path.exists(csv):
    urllib.request.urlretrieve(URL, csv)
a = np.loadtxt(csv, delimiter=",", skiprows=2)
lats, lons = np.unique(a[:, 0]), np.unique(a[:, 1])
Z = a[:, 2].reshape(len(lats), len(lons))[::-1]  # rows come south-first; flip to north-up
assert Z.shape == (len(lats), len(lons)) and np.isfinite(Z).all()

# GEBCO has a two-cell -7 km pit east of Rota among -2.5 km neighbours (bad sounding); it turns into a needle when flipped.
P = np.pad(Z, 1, mode="edge")
med = np.median([P[i:i + Z.shape[0], j:j + Z.shape[1]] for i in range(3) for j in range(3)], axis=0)
bad = np.abs(Z - med) > 3000
print("despiked cells:", bad.sum())
Z = np.where(bad, med, Z)

k = np.unravel_index(Z.argmin(), Z.shape)
deep = {"z": int(Z[k]), "lat": float(lats[::-1][k[0]]), "lon": float(lons[k[1]])}
assert deep["z"] < -10800, deep  # Challenger Deep must be in frame
Z.astype("<i2").tofile(os.path.join(HERE, "grid.bin"))
json.dump({"rows": Z.shape[0], "cols": Z.shape[1], "n": float(lats[-1]), "s": float(lats[0]),
           "w": float(lons[0]), "e": float(lons[-1]), "deep": deep, "max": int(Z.max())},
          open(os.path.join(HERE, "grid.json"), "w"))
print(Z.shape, deep, Z.max())
