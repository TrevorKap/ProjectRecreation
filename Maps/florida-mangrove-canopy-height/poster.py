from PIL import Image, ImageDraw, ImageFont
im=Image.open('data/base.png').convert('RGB'); W,H=im.size; S=W/575
ft=lambda f,p: ImageFont.truetype('C:/Windows/Fonts/'+f,int(p*S))
d=ImageDraw.Draw(im)
ink=(4,54,52); dim=(40,110,104)
for i,t in enumerate(['Where the','mangroves','grow tallest']): d.text((22*S,(530+i*36)*S),t,font=ft('georgiab.ttf',30),fill=ink)
d.text((22*S,648*S),'Canopy height of the Florida Everglades coast.\nThe tallest stands sit where tidal rivers\nreach the Gulf.',font=ft('georgia.ttf',11.5),fill=dim,spacing=int(4*S))
# legend: gradient bar with meter ticks
x0,x1,y=22*S,200*S,470*S
import numpy as np
exec(open('render.py').read().split('stops=')[1].split('\n')[0].join(['stops=','']))
for i in range(int(x1-x0)):
    v=4+10.5*i/(x1-x0); c=[np.interp(v,[a for a,_ in stops],[b[k] for _,b in stops]) for k in range(3)]
    d.line([(x0+i,y),(x0+i,y+10*S)],fill=tuple(int(t) for t in c))
for m in (4,8,12,14.5):
    x=x0+(m-4)/10.5*(x1-x0); d.line([(x,y+10*S),(x,y+15*S)],fill=dim,width=2)
    d.text((x,y+18*S),f'{m:g} m' if m<14 else '14+ m',font=ft('georgia.ttf',9.5),fill=dim,anchor='ma')
d.text((x0,y-20*S),'Mean mangrove canopy height',font=ft('georgia.ttf',10.5),fill=ink)
for t,xy in [('Gulf of Mexico',(60,300)),('Ten Thousand Islands',(14,170)),('Whitewater Bay',(385,538)),('Florida Bay',(455,688))]:
    d.text((xy[0]*S,xy[1]*S),t,font=ft('georgiai.ttf',10),fill=dim,stroke_width=3,stroke_fill=(176,230,228)) if t!='Whitewater Bay' else d.text((xy[0]*S,xy[1]*S),t,font=ft('georgiai.ttf',10),fill=(4,54,52),stroke_width=3,stroke_fill=(176,230,228))
d.text((565*S,688*S),'Lang et al. 2023 (ETH, 10 m) · ESA WorldCover 2021',font=ft('georgia.ttf',8),fill=dim,anchor='rm') if False else d.text((565*S,8*S),'Canopy height: Lang et al. 2023, ETH, 10 m, 2020\nMangrove extent: ESA WorldCover 2021',font=ft('georgia.ttf',8.5),fill=dim,anchor='ra',align='right')
im.save('florida-mangroves.png'); im.resize((W//3,H//3),Image.LANCZOS).save('data/prev2.png')
