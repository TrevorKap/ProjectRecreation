import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
d=np.load('data/grid.npz'); mf,wf,mh,tree=[d[k].astype(np.float32) for k in('mfrac','wfrac','mh','tree')]
W,E,S,N=d['bbox']; H,Wd=mf.shape
tree=np.nan_to_num(tree); wf=np.nan_to_num(wf)
land=np.array([250,244,230.]); wat=np.array([176,230,228.])
base=land*np.ones((H,Wd,1))
base=base-np.clip(tree,0,25)[...,None]*np.array([1.0,1.1,1.5])            # faint canopy texture on land
w=np.clip(wf*1.15,0,1)[...,None]
yy=np.linspace(0,1,H)[:,None,None]
base=base*(1-w)+ (wat+ (np.array([240,246,247.])-wat)*0.0)*w
# mangrove ramp: tall = deep navy, mid teal, short = pale mint
stops=[(4,(214,238,92)),(6.5,(120,204,70)),(9,(24,165,98)),(11.5,(8,112,92)),(14.5,(4,54,52))]
xs=[s[0] for s in stops]; m=np.clip(np.nan_to_num(mh,nan=9),4,14)
col=np.stack([np.interp(m,xs,[s[1][i] for s in stops]) for i in range(3)],-1)
a=np.clip((mf-0.05)/0.5,0,1)[...,None]
img=base*(1-a)+col*a
im=Image.fromarray(img.clip(0,255).astype(np.uint8))
k=np.cos(np.radians((S+N)/2)); outw=round(Wd*k*(N-S)/(E-W)*(E-W)/(N-S)*1.0)
im=im.resize((round(Wd*k),H),Image.LANCZOS)
im.save('data/base.png'); print(im.size)
