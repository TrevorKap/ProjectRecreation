"""Render transplants video (1080x1920, 30 fps) frame by frame. Needs playwright + ffmpeg. Usage: python render.py [out.mp4]"""
import subprocess, sys, os
from playwright.sync_api import sync_playwright

FPS, TOTAL = 30, 14
here = os.path.dirname(os.path.abspath(__file__))
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "transplants-9x16.mp4")
ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
                       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", out], stdin=subprocess.PIPE)
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    pg = b.new_page(viewport={"width": 1080, "height": 1920})
    pg.goto("file:///" + os.path.join(here, "video.html").replace("\\", "/"))
    pg.wait_for_function("window.ready===true")
    for i in range(TOTAL * FPS):
        pg.evaluate(f"cap({i / FPS})")
        ff.stdin.write(pg.screenshot(type="jpeg", quality=95))
    b.close()
ff.stdin.close(); ff.wait()
print(out)
