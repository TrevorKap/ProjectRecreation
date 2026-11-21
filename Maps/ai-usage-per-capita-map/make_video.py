"""Record the map as a 4:5 LinkedIn video (MP4) from a captions-added copy of index.html."""
import os, subprocess, time, glob, shutil
from playwright.sync_api import sync_playwright
h = os.path.dirname(os.path.abspath(__file__))
out = os.path.join(h, "..", "ContentDrafts", "ai-usage-video")
os.makedirs(out, exist_ok=True)
src = open(os.path.join(h, "index.html"), encoding="utf-8").read()
css = """
#side,#status,#toggle,#zoomctl,#inspect{display:none!important}
html,body{width:1080px;height:1350px;overflow:hidden}
#app{display:block;height:1350px}
.c{transition:fill .35s!important}
#mapwrap{position:absolute;left:0;top:330px;width:1080px;height:600px}
.cap{position:absolute;left:60px;right:60px}
#vh{top:70px} #vh h1{font-size:76px;line-height:1;margin:0 0 14px;text-transform:none;letter-spacing:-1px}
#vh p{font-size:30px;line-height:1.3;max-width:900px}
#vb{top:960px}
#vper{font-size:104px;font-weight:600;line-height:1;letter-spacing:-2px}
#vstat{margin-top:20px;font-size:30px;line-height:1.3;color:var(--ink-2)}
#vstat b{color:var(--hot);font-size:56px;font-weight:600;margin-right:10px}
#vleg{margin-top:26px;display:flex;gap:26px;font-size:22px;color:var(--ink-2)}
#vleg i{display:inline-block;width:22px;height:14px;margin-right:8px;vertical-align:-1px}
#vsrc{bottom:40px;font-size:19px;color:var(--ink-3)}
"""
html = """
<div class="cap" id="vh"><h1>Who uses AI</h1><p>Share of working-age adults using generative AI tools, by country</p></div>
<div class="cap" id="vb"><div id="vper"></div><div id="vstat"></div>
<div id="vleg"></div></div>
<div class="cap" id="vsrc">Source: Microsoft AI Economy Institute via Our World in Data. Modeled estimates.</div>
"""
js = """
play=function(){};
const _p=paint;
paint=function(){_p();
  document.getElementById('vper').textContent=DATES[t];
  const n=Object.values(DATA).filter(a=>a[t]>=40).length;
  document.getElementById('vstat').innerHTML='<b>'+n+'</b>countries where at least 4 in 10 adults use AI';
  document.getElementById('vleg').innerHTML=BLAB.map((l,i)=>'<span><i style="background:'+COL[i]+'"></i>'+l.replace(' or more','+')+'</span>').join('');
};
paint();
"""
scene = src.replace("</style>", css + "</style>").replace('<div id="app">', html + '<div id="app">').replace("</script>\n</body>", js + "</script>\n</body>")
sp = os.path.join(out, "scene.html"); open(sp, "w", encoding="utf-8").write(scene)
tmp = os.path.join(out, "rec"); shutil.rmtree(tmp, ignore_errors=True)
with sync_playwright() as p:
    b = p.chromium.launch()
    t0 = time.time()
    ctx = b.new_context(viewport={"width": 1080, "height": 1350}, record_video_dir=tmp, record_video_size={"width": 1080, "height": 1350})
    pg = ctx.new_page(); pg.goto("file:///" + sp.replace("\\", "/"))
    pg.wait_for_function("document.querySelectorAll('path.c').length>100"); pg.wait_for_timeout(300)
    pg.evaluate("t=0;paint()"); start = time.time() - t0
    pg.wait_for_timeout(1300)
    pg.evaluate("t=1;paint()"); pg.wait_for_timeout(1400)
    pg.evaluate("t=2;paint()"); pg.wait_for_timeout(2200)
    ctx.close(); b.close()
webm = glob.glob(os.path.join(tmp, "*.webm"))[0]
mp4 = os.path.join(out, "who-uses-ai.mp4")
subprocess.run(["ffmpeg", "-y", "-sseof", "-4.95", "-i", webm, "-r", "30", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-an", mp4], check=True, capture_output=True)
print(mp4, round(start, 2))
