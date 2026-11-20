"""Render index.html?rec frame by frame and encode tern.mp4 (1080x1080, 30 fps).
Needs the root static server (python serve.py) on :8731, Playwright, Chrome, ffmpeg.
Usage: python record.py [seconds=40] [out=tern.mp4]
"""
import subprocess, sys
from playwright.sync_api import sync_playwright

SECS = float(sys.argv[1]) if len(sys.argv) > 1 else 40
OUT = sys.argv[2] if len(sys.argv) > 2 else "tern.mp4"
FPS, DAYS, HOLD = 30, 366, 30  # HOLD: frames held on the last day

n = int(SECS * FPS)
ff = subprocess.Popen(
    ["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
     "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", "-preset", "slow", "-movflags", "+faststart", OUT],
    stdin=subprocess.PIPE)

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    pg = b.new_page(viewport={"width": 540, "height": 540}, device_scale_factor=2)
    pg.goto("http://localhost:8731/arctic-tern-migration/index.html?rec")
    pg.wait_for_function("window.ready === true")
    pg.evaluate("document.fonts.ready")
    pg.wait_for_timeout(800)
    for i in range(n + HOLD):
        pg.evaluate(f"renderAt({min(i, n - 1) / (n - 1) * (DAYS - 1)})")
        ff.stdin.write(pg.screenshot(type="jpeg", quality=95))
        if i % 100 == 0:
            print(i, "/", n + HOLD, flush=True)
    b.close()
ff.stdin.close(); ff.wait()
print("wrote", OUT)
