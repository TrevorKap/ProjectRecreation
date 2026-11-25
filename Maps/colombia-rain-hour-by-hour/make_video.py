"""Render the map to an MP4 frame by frame (deterministic, no real-time capture)."""
import os, subprocess, shutil, http.server, threading, functools
from playwright.sync_api import sync_playwright
h = os.path.dirname(os.path.abspath(__file__))
out = os.path.join(h, "..", "ContentDrafts"); tmp = os.path.join(out, "colombia-frames")
shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=h))
srv.RequestHandlerClass.log_message = lambda *a: None
threading.Thread(target=srv.serve_forever, daemon=True).start()
STEP, FPS = 0.5, 20  # forecast hours per frame, frames per second -> 10 h/s
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    pg = b.new_page(viewport={"width": 1280, "height": 720})
    pg.goto(f"http://127.0.0.1:{srv.server_port}/index.html")
    pg.wait_for_function("typeof hr!=='undefined' && document.getElementById('when').textContent!=='Loading'")
    pg.evaluate("playing=false")
    n = int(239 / STEP) + 1
    for i in range(n):
        pg.evaluate(f"hr={i*STEP}")
        pg.evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        pg.screenshot(path=os.path.join(tmp, f"f{i:04d}.png"))
    b.close()
mp4 = os.path.join(out, "colombia-rain.mp4")
subprocess.run(["ffmpeg", "-y", "-framerate", str(FPS), "-i", os.path.join(tmp, "f%04d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", mp4], check=True, capture_output=True)
shutil.rmtree(tmp); print(mp4)
