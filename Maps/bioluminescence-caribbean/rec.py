"""Render frames in parallel (2x supersampled, 60 fps) then encode with ffmpeg. Needs a static server on :8763 serving this folder."""
import os,shutil,subprocess,sys
from concurrent.futures import ProcessPoolExecutor
from playwright.sync_api import sync_playwright
FPS,DUR,HOLD,K=60,10,1,6
n=FPS*DUR;total=n+FPS*HOLD;fr="frames"
def work(k):
    with sync_playwright() as p:
        b=p.chromium.launch(channel="chrome");pg=b.new_page(viewport={"width":1280,"height":1010},device_scale_factor=2)
        pg.goto("http://localhost:8763/index.html?rec=1&s=2");pg.wait_for_function("window.ready===true",timeout=60000)
        for i in range(k,total,K):
            pg.evaluate(f"window.frame({min(i,n)/n})");pg.screenshot(path=f"{fr}/f{i:04d}.jpg",type="jpeg",quality=95)
        b.close()
if __name__=="__main__":
    shutil.rmtree(fr,ignore_errors=True);os.makedirs(fr)
    with ProcessPoolExecutor(K) as ex:list(ex.map(work,range(K)))
    subprocess.run(["ffmpeg","-y","-v","error","-framerate",str(FPS),"-i",f"{fr}/f%04d.jpg","-c:v","libx264","-pix_fmt","yuv420p","-crf","16","-preset","slow","bioluminescence-caribbean.mp4"],check=True)
    shutil.rmtree(fr)
