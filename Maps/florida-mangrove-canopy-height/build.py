import warnings; warnings.filterwarnings("ignore")
import numpy as np, rasterio
from rasterio.windows import from_bounds
from PIL import Image
W,E,S,N = -81.60,-80.75,25.05,26.00
F = 4  # block-average factor (10 m -> 40 m)
def read(prefix):
    parts=[]
    for tile,(w,e) in {'N24W084':(-84,-81),'N24W081':(-81,-78)}.items():
        lo,hi=max(W,w),min(E,e)
        if lo>=hi: continue
        with rasterio.open(f'data/{prefix}_{tile}.tif') as r:
            parts.append(r.read(1,window=from_bounds(lo,S,hi,N,r.transform),boundless=False))
    h=min(p.shape[0] for p in parts)
    return np.hstack([p[:h] for p in parts])
eth,wc=read('eth'),read('wc')
h,w=min(eth.shape[0],wc.shape[0]),min(eth.shape[1],wc.shape[1])
eth,wc=eth[:h,:w],wc[:h,:w]
h,w=h//F*F,w//F*F; eth,wc=eth[:h,:w],wc[:h,:w]
def blk(a): return a.reshape(h//F,F,w//F,F).transpose(0,2,1,3).reshape(h//F,w//F,F*F)
mg=blk((wc==95)); water=blk((wc==80)|(wc==0)); eb=blk(np.where(eth>100,np.nan,eth).astype(np.float32))
mfrac=mg.mean(2); wfrac=water.mean(2)
mh=np.where(mg,eb,np.nan); mh=np.nanmean(mh,2); eb=np.nan_to_num(eb)   # mean height of mangrove pixels only
tree=np.nanmean(blk(np.where(eth>100,np.nan,eth).astype(np.float32)),2)
np.savez_compressed('data/grid.npz',mfrac=mfrac.astype(np.float16),wfrac=wfrac.astype(np.float16),mh=mh.astype(np.float16),tree=tree.astype(np.float16),bbox=[W,E,S,N])
print(mh.shape, np.nanpercentile(mh,[2,25,50,75,98]), (mfrac>.5).sum())
