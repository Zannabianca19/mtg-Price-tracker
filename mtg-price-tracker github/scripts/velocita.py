"""Quanto ci mette il sito su un telefono medio (CPU rallentata 4 volte): apertura, cambio gioco, scorrimento."""
import sys, time
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    for run in ("prima apertura", "seconda apertura (cache)"):
        pass
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    cdp = ctx.new_cdp_session(pg)
    cdp.send("Emulation.setCPUThrottlingRate", {"rate": 4})
    for label in ("prima apertura", "seconda apertura (con cache)"):
        t = time.time(); pg.goto("http://localhost:8765/index.html?g=mtg")
        pg.wait_for_function("document.querySelectorAll('#fan .pc[aria-label]').length>0", timeout=90000)
        t1 = time.time() - t
        pg.wait_for_function("document.querySelectorAll('#mkList tbody tr').length>0", timeout=90000)
        print(f"{label}: vetrina {t1:.1f} s, elenco {time.time()-t:.1f} s")
    for g in ("pk", "yg", "mtg"):
        t = time.time()
        pg.evaluate(f"(()=>{{const s=document.querySelector('#selGame');s.value='{g}';s.dispatchEvent(new Event('change'))}})()")
        pg.wait_for_function(f"document.documentElement.dataset.game==='{g}' && document.querySelectorAll('#fan .pc[aria-label]').length>0 && (window.__last||'')!==document.querySelector('#fan .pc').getAttribute('aria-label')", timeout=90000)
        print(f"cambio gioco a {g}: {time.time()-t:.1f} s")
        pg.evaluate("window.__last=document.querySelector('#fan .pc').getAttribute('aria-label')")
    t = time.time()
    pg.wait_for_function("!/Carico|Loading/.test((document.querySelector('#mkList .count')||{}).textContent||'x')", timeout=90000)
    print(f"elenco completo pronto dopo altri {time.time()-t:.1f} s")
    pg.wait_for_timeout(1500)
    # fluidità: fotogrammi persi durante uno scorrimento
    fps = pg.evaluate("""async()=>{let n=0,t0=performance.now();const f=()=>{n++;if(performance.now()-t0<3000)requestAnimationFrame(f)};requestAnimationFrame(f);
      for(let i=0;i<30;i++){scrollBy(0,120);await new Promise(r=>setTimeout(r,90))}await new Promise(r=>setTimeout(r,400));return Math.round(n/((performance.now()-t0)/1000))}""")
    print(f"fotogrammi al secondo scorrendo (CPU lenta): {fps}")
    m = pg.evaluate("(performance.memory&&Math.round(performance.memory.usedJSHeapSize/1e6))||0")
    print(f"memoria JavaScript: {m} MB")
    b.close()
