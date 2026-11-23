import os,subprocess,shutil
from playwright.sync_api import sync_playwright
FPS,DUR,HOLD=30,14,2
n=FPS*DUR;fr="frames";shutil.rmtree(fr,ignore_errors=True);os.makedirs(fr)
with sync_playwright() as p:
    b=p.chromium.launch(channel="chrome");pg=b.new_page(viewport={"width":1280,"height":1010})
    pg.goto("http://localhost:8760/index.html?rec=1");pg.wait_for_function("window.ready===true",timeout=60000)
    for i in range(n+FPS*HOLD):
        pg.evaluate(f"window.frame({min(i,n)/n})");pg.screenshot(path=f"{fr}/f{i:04d}.png")
    b.close()
subprocess.run(["ffmpeg","-y","-v","error","-framerate",str(FPS),"-i",f"{fr}/f%04d.png","-c:v","libx264","-pix_fmt","yuv420p","-crf","18","bioluminescence-north-sea.mp4"],check=True)
shutil.rmtree(fr)
