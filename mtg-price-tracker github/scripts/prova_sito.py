"""Apre il sito (servito in locale con i dati pubblicati) in Chrome e racconta cosa vede: vetrina, errori, scheda confronto."""
import sys, json
from playwright.sync_api import sync_playwright

games = sys.argv[1:] or ["mtg"]
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    for g in games:
        for view in ["", "oc", "dl", "mv"]:
            ctx = b.new_context(viewport={"width": 1280, "height": 900})
            pg = ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.on("console", lambda m: errs.append(m.text) if m.type == "error" and "ERR_" not in m.text else None)
            if view:
                pg.add_init_script(f"try{{localStorage.setItem('pc-hero','{view}')}}catch(e){{}}")
            pg.goto(f"http://localhost:8765/index.html?g={g}")
            try:
                pg.wait_for_function("document.querySelectorAll('#fan .pc[aria-label]').length>0", timeout=30000)
            except Exception:
                pass
            pg.wait_for_timeout(1500)
            info = pg.evaluate("""()=>({game:document.documentElement.dataset.game,
              pressed:document.querySelector('.htabs [aria-pressed=true]')?.dataset.hv,
              tabs:[...document.querySelectorAll('.htabs button')].map(b=>b.dataset.hv+(b.hidden?'(nascosto)':'')),
              cap:document.querySelector('#fanCap')?.innerText,
              cards:[...document.querySelectorAll('#fan .pc')].map(a=>(a.hidden?'NASCOSTA ':'')+(a.getAttribute('aria-label')||'-')+' | img '+((a.querySelector('img')||{}).src||'nessuna').slice(0,70))})""")
            print(f"== {g} vista salvata «{view or 'nessuna'}»:", json.dumps(info, ensure_ascii=False, indent=1))
            if errs:
                print("   ERRORI:", errs[:5])
            ctx.close()
    # foto: telefono (in alto e all'elenco) e computer, stampate nel registro per poterle guardare senza scaricare nulla
    import base64
    shots = []
    import os
    SHOTS = [("telefono-alto", {"width": 390, "height": 844}, None), ("holo-telefono", {"width": 390, "height": 844}, None), ("holo-computer", {"width": 1280, "height": 860}, None), ("telefono-scuro", {"width": 390, "height": 844}, "#mk"), ("grafico", {"width": 1100, "height": 760}, "chart"), ("computer", {"width": 1280, "height": 860}, None), ("carta-computer", {"width": 1280, "height": 900}, "card"), ("carta-telefono", {"width": 390, "height": 844}, "card"), ("carta-vendi", {"width": 390, "height": 844}, "sell"), ("mercato", {"width": 1280, "height": 900}, "#mercato"), ("mercato-telefono", {"width": 390, "height": 844}, "#mercato"),
             ("notizie", {"width": 1280, "height": 900}, "#news"), ("notizie-telefono", {"width": 390, "height": 844}, "#news"), ("mazzo", {"width": 1280, "height": 900}, "deck"), ("mazzo-telefono", {"width": 390, "height": 844}, "deck"), ("lista", {"width": 1280, "height": 900}, "list"), ("novita-telefono", {"width": 390, "height": 844}, "brief"), ("lista-telefono", {"width": 390, "height": 844}, "list"), ("conviene", {"width": 1280, "height": 860}, None), ("conviene-telefono", {"width": 390, "height": 844}, "fan")]
    only = os.environ.get("FOTO", "")
    if only:
        SHOTS = [x for x in SHOTS if x[0] in only.split(",")]
    for name, vp, scroll in SHOTS:
        ctx = b.new_context(viewport=vp, device_scale_factor=1, color_scheme="dark" if "scuro" in name else "light")
        ctx.add_init_script("try{if(!%s)localStorage.setItem('pc-masc-off','1')}catch(e){}" % ("true" if "holo" in name else "false"))
        if "conviene" in name:
            ctx.add_init_script("try{localStorage.setItem('pc-hero','dl')}catch(e){}")
        if os.environ.get("LINGUA"):
            ctx.add_init_script("try{localStorage.setItem('pc-lang','%s')}catch(e){}" % os.environ["LINGUA"])
        pg = ctx.new_page()
        pg.goto(f"http://localhost:8765/index.html?g={games[0]}")
        try:
            pg.wait_for_function("document.querySelectorAll('#fan .pc[aria-label]').length>0", timeout=30000)
        except Exception:
            pass
        pg.wait_for_timeout(2500)
        if "conviene" in name:
            print("FAN", pg.evaluate("JSON.stringify([...document.querySelectorAll('#fan .pc')].map(a=>a.getAttribute('aria-label')+' | '+a.textContent))"))
            pg.evaluate("document.querySelector('#fan .pc[data-cmp]').click()");pg.wait_for_timeout(800)
            print("DIALOGO APERTO", pg.evaluate("document.querySelector('dialog#cmp').open"), pg.evaluate("(document.querySelector('#cmpT')||{}).textContent"))
        if scroll == "fan":
            pg.evaluate("document.querySelector('#fan').scrollIntoView({block:'center'})")
        if scroll == "deck":
            pg.evaluate("document.querySelector('#dkList').value='1 Sol Ring\\n1 Mana Crypt\\n4 Lightning Bolt\\n1 Barrowgoyf\\n1 Ragavan, Nimble Pilferer\\n1 The One Ring';document.querySelector('#bDeck').click()")
            pg.wait_for_timeout(4000)
            pg.wait_for_timeout(1500)
            pg.evaluate("document.querySelector('#dkOut').scrollIntoView({block:'start'});scrollBy(0,-120)")
            pg.wait_for_timeout(800)
        elif scroll == "brief":
            pg.evaluate("[...document.querySelectorAll('#mkList [data-follow]')].slice(0,5).forEach(b=>b.click())")
            pg.wait_for_timeout(4500)
            print("BRIEF", pg.evaluate("JSON.stringify({hid:document.querySelector('#brief').hidden,count:document.querySelector('#count').textContent,fol:document.querySelectorAll('#mkList [data-follow]').length,txt:document.querySelector('#brief').innerText.slice(0,300),ls:(localStorage.getItem('pc-brief')||'').slice(0,200)})"))
            pg.evaluate("(document.querySelector('#brief:not([hidden])')||document.querySelector('#mine')).scrollIntoView({block:'start'});scrollBy(0,-70)")
            pg.wait_for_timeout(800)
        elif scroll == "list":
            pg.evaluate("[...document.querySelectorAll('#mkList [data-follow]')].slice(0,4).forEach(b=>b.click())")
            pg.wait_for_timeout(3000)
            pg.wait_for_timeout(1500)
            pg.evaluate("document.querySelector('#mine').scrollIntoView({block:'start'})")
            pg.wait_for_timeout(800)
        elif scroll == "sell":
            pg.evaluate("document.querySelector('#mkList td.name a[data-pv]').click()")
            pg.wait_for_timeout(3000)
            pg.evaluate("(document.querySelector('.cpsell')||document.body).scrollIntoView({block:'start'})")
            pg.wait_for_timeout(800)
        elif scroll == "card":
            pg.evaluate("document.querySelector('#mkList td.name a[data-pv]').click()")
            pg.wait_for_timeout(3000)
        elif scroll == "chart":
            pg.evaluate("document.querySelector('#mkList .spb').click()")
            pg.wait_for_timeout(2500)
            pg.evaluate("document.querySelector('#mkList svg.big').scrollIntoView({block:'center'})")
            box = pg.evaluate("(()=>{const r=document.querySelector('#mkList svg.big').getBoundingClientRect();return [r.left+r.width*0.6,r.top+r.height*0.5]})()")
            pg.mouse.move(box[0], box[1])
            pg.wait_for_timeout(800)
        elif scroll:
            pg.evaluate(f"document.querySelector('{scroll}').scrollIntoView()")
            pg.wait_for_timeout(2500)
        data = pg.screenshot(type="jpeg", quality=55)
        enc = base64.b64encode(data).decode()
        for i in range(0, len(enc), 20000):   # righe corte: il registro di GitHub taglia quelle troppo lunghe
            print(f"FOTO {name} {i // 20000} " + enc[i:i + 20000])
        ctx.close()
    b.close()
