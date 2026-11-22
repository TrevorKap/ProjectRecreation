"""Render index.html?rec frame by frame and encode lighthouses.mp4 (1920x1080, 30 fps).
Needs the root static server (python serve.py) on :8731, Playwright, Chrome, ffmpeg.
Usage: python record.py [seconds=30] [out=lighthouses.mp4]
"""
import subprocess, sys
from playwright.sync_api import sync_playwright

SECS = float(sys.argv[1]) if len(sys.argv) > 1 else 30
OUT = sys.argv[2] if len(sys.argv) > 2 else "lighthouses.mp4"
FPS = 30

n = int(SECS * FPS)
ff = subprocess.Popen(
    ["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
     "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "medium", "-movflags", "+faststart", OUT],
    stdin=subprocess.PIPE)

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    pg = b.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1.5)
    pg.goto("http://localhost:8731/lighthouse-spin-map/index.html?rec")
    pg.wait_for_function("window.ready === true", timeout=60000)
    pg.evaluate("document.fonts.ready")
    pg.wait_for_timeout(800)
    for i in range(n):
        pg.evaluate(f"renderAt({i / FPS})")
        ff.stdin.write(pg.screenshot(type="jpeg", quality=92))
        if i % 60 == 0:
            print(i, "/", n, flush=True)
    b.close()
ff.stdin.close(); ff.wait()
print("wrote", OUT)
