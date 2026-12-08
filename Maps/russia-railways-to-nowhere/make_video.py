"""Render the draw-in animation to a 4:5 MP4, frame by frame (no screen-recording jitter)."""
import functools, http.server, os, subprocess, threading
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "ContentDrafts", "russia-railways-video", "railways-to-nowhere.mp4")
FPS, GROW, HOLD = 30, 9, 3  # seconds

os.makedirs(os.path.dirname(OUT), exist_ok=True)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=HERE))
threading.Thread(target=srv.serve_forever, daemon=True).start()
ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
                       "-vf", "scale=1080:1350:flags=lanczos", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", OUT],
                      stdin=subprocess.PIPE)
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1080, "height": 1350}, device_scale_factor=2)
    pg.add_init_script("window.VIDEO = true")
    pg.goto(f"http://127.0.0.1:{srv.server_port}/index.html")
    pg.wait_for_function("!!window.seek")  # bare name would be called as a function
    pg.add_style_tag(content="#replay{display:none}")
    pg.evaluate("document.fonts.ready.then(() => 1)")
    n = FPS * GROW
    for i in range(n + 1):
        pg.evaluate(f"seek({i / n})")
        shot = pg.screenshot(type="jpeg", quality=95)
        ff.stdin.write(shot)
    for _ in range(FPS * HOLD):
        ff.stdin.write(shot)
    b.close()
ff.stdin.close()
assert ff.wait() == 0
srv.shutdown()
print(os.path.abspath(OUT), os.path.getsize(OUT) // 1024, "KB")
