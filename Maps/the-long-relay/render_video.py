"""Render The Long Relay video (1080x1350, 30 fps) by stepping window.renderFrame(t). Needs playwright + ffmpeg.
Usage: python render_video.py [out.mp4]   |   python render_video.py --audit   |   python render_video.py --still 40.5 out.png"""
import subprocess, sys, os, threading, http.server, functools, json
from playwright.sync_api import sync_playwright

FPS = 30
here = os.path.dirname(os.path.abspath(__file__))
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=here))
threading.Thread(target=srv.serve_forever, daemon=True).start()
args = sys.argv[1:]

def open_page(p):
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1080, "height": 1350})
    pg.on("console", lambda m: print("console:", m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: print("pageerror:", e))
    pg.goto(f"http://127.0.0.1:{srv.server_port}/video.html")
    pg.wait_for_function("window.READY === true", timeout=60000)
    pg.wait_for_timeout(500)
    return b, pg

with sync_playwright() as p:
    b, pg = open_page(p)
    if args[:1] == ["--audit"]:
        print(json.dumps(pg.evaluate("audit()"), indent=1))
    elif args[:1] == ["--still"]:
        pg.evaluate(f"renderFrame({float(args[1])})"); pg.screenshot(path=args[2]); print("wrote", args[2])
    else:
        out = args[0] if args else "TheLongRelay.mp4"
        total = int(pg.evaluate("T_END") * FPS)
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
                               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
        for i in range(total):
            pg.evaluate(f"renderFrame({i / FPS})")
            ff.stdin.write(pg.screenshot())
            if i % 300 == 0: print(i, "/", total, flush=True)
        ff.stdin.close(); ff.wait(); print("wrote", out, total, "frames")
    b.close()
