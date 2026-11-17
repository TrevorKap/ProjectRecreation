"""Render mariana-inside-out.mp4 (1080x1350, 30 fps, 15 s) from index.html. Needs playwright + ffmpeg.
   python render.py                 -> full video
   python render.py still 0 6 14    -> PNG stills at those seconds (extra query string via QS env var)"""
import functools, http.server, os, subprocess, sys, threading
from playwright.sync_api import sync_playwright

FPS, SECS = 30, 15
here = os.path.dirname(os.path.abspath(__file__))
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=here))
threading.Thread(target=srv.serve_forever, daemon=True).start()
still = sys.argv[1:2] == ["still"]

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", args=["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist"])
    pg = b.new_page(viewport={"width": 1080, "height": 1350})
    pg.goto(f"http://127.0.0.1:{srv.server_port}/index.html?{os.environ.get('QS', '')}")
    pg.wait_for_function("window.ready === true", timeout=120000)
    if still:
        for s in sys.argv[2:]:
            pg.evaluate(f"cap({s})")
            pg.screenshot(path=os.path.join(here, f"still_{s}.png"))
    else:
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
                               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", "-movflags", "+faststart",
                               os.path.join(here, "mariana-inside-out.mp4")], stdin=subprocess.PIPE)
        for i in range(FPS * SECS):
            pg.evaluate(f"cap({i / FPS})")
            ff.stdin.write(pg.screenshot())
        ff.stdin.close(); ff.wait()
    b.close()
