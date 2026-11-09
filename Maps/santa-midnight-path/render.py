"""Render santa-midnight-path.mp4: 28 s globe chase, then 4 s flat-map reveal of the full route. Needs playwright + ffmpeg."""
import subprocess, sys, os, threading, http.server, functools
from playwright.sync_api import sync_playwright

FPS, GLOBE, FLAT = 30, 28, 4
out = sys.argv[1] if len(sys.argv) > 1 else "santa-midnight-path.mp4"
here = os.path.dirname(os.path.abspath(__file__))
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=here))

threading.Thread(target=srv.serve_forever, daemon=True).start()
ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
                       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", out], stdin=subprocess.PIPE)
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    pg = b.new_page(viewport={"width": 1080, "height": 1080})
    pg.goto(f"http://127.0.0.1:{srv.server_port}/index.html")
    pg.wait_for_function("typeof window.cap===\"function\"")
    n = GLOBE * FPS
    for i in range(n):
        pg.evaluate(f"cap({i / (n - 1)}, false)")
        ff.stdin.write(pg.screenshot())
    for i in range(FLAT * FPS):
        pg.evaluate("cap(1, true)")
        ff.stdin.write(pg.screenshot())
    b.close()
ff.stdin.close(); ff.wait()
