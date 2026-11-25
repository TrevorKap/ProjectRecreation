"""Aggregate NRCan kNN 250 m species rasters to 1 km maple share of tree biomass.
usage: python -I aggregate.py RAW_DIR"""
import sys, glob, numpy as np, rasterio
raw = sys.argv[1]; F = 4
P = f"{raw}/NFI_MODIS250m_2011_kNN_"
sp = ["Mac","Neg","Pen","Rub","Sac","Sah","Spi","Spp"]
bio = rasterio.open(P+"Structure_Biomass_TotalLiveAboveGround_v1.tif")
src = {s: rasterio.open(f"{P}Species_Acer_{s}_v1.tif") for s in sp}
H, W = bio.shape; H2, W2 = H//F, W//F
maple = np.zeros((H2, W2), np.float32); tot = np.zeros((H2, W2), np.float32)
per = {s: np.zeros((H2, W2), np.float32) for s in ("Rub","Sah")}
for r0 in range(0, H2, 100):
    n = min(100, H2-r0); win = rasterio.windows.Window(0, r0*F, W2*F, n*F)
    b = bio.read(1, window=win); b = np.where(b > 0, b, 0)
    m = np.zeros_like(b)
    for s in sp:
        a = src[s].read(1, window=win); a = np.where((a > 0) & (a <= 100), a, 0)/100*b
        m += a
        if s in per: per[s][r0:r0+n] = a.reshape(n,F,W2,F).sum((1,3))
    maple[r0:r0+n] = m.reshape(n,F,W2,F).sum((1,3)); tot[r0:r0+n] = b.reshape(n,F,W2,F).sum((1,3))
np.savez_compressed("data/agg.npz", maple=maple, tot=tot, **per)
print(maple.shape, "maple share overall", maple.sum()/tot.sum(), "red/sugar share of maple", per["Rub"].sum()/maple.sum(), per["Sah"].sum()/maple.sum())
