"""Apre il sito in inglese su ogni gioco (vetrina, mercato, news, lista con carte, pagina carta) e cerca parole italiane rimaste."""
import re, sys
from playwright.sync_api import sync_playwright

IT = re.compile(r"\b(della|delle|degli|giorni|giorno|carte|carta|prezzo|prezzi|copie|copia|oggi|ieri|settimana|tendenza|offerte|"
                r"Novità|vendita|vendi|valore|collezione|aggiornat\w+|nessun\w*|Servono|altre|ristamp\w+|bandit\w+|sbloccat\w+|"
                r"ristrett\w+|annuncio|ufficiale|liste|lista|giocatori|più|perché|anche|dalla|dal|nella|nel|sulle|sul|con il)\b")
games = sys.argv[1:] or ["mtg", "pk", "yg", "op", "lo", "rb", "fb", "dg"]
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    for g in games:
        ctx = b.new_context(viewport={"width": 1280, "height": 900}, locale="en-US")
        ctx.add_init_script("try{localStorage.setItem('pc-lang','en');localStorage.setItem('pc-masc-off','1')}catch(e){}")
        pg = ctx.new_page()
        pg.goto(f"http://localhost:8765/index.html?g={g}")
        try:
            pg.wait_for_function("document.querySelectorAll('#fan .pc[aria-label]').length>0", timeout=30000)
        except Exception:
            pass
        pg.wait_for_timeout(3000)
        pg.evaluate("[...document.querySelectorAll('#mkList [data-follow]')].slice(0,4).forEach(b=>b.click())")
        pg.wait_for_timeout(3500)
        for sel in ("#mercato", "#news", "#mk", "#deck", "#mine", "footer"):
            pg.evaluate(f"document.querySelector('{sel}')&&document.querySelector('{sel}').scrollIntoView()")
            pg.wait_for_timeout(700)
        found = {}
        def scan(where):
            txt = pg.evaluate("""()=>{const out=[];const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;
              while(n=w.nextNode()){const e=n.parentElement;if(!e||e.closest('[translate=no],script,style,[hidden],dialog:not([open])'))continue;
                const t=n.textContent.trim();if(t.length>2&&e.offsetParent!==null)out.push(t)}return out}""")
            for t in txt:
                if IT.search(t):
                    found.setdefault(t[:140], where)
        scan("pagina")
        try:
            pg.evaluate("document.querySelector('#mkList td.name a[data-pv]').click()")
            pg.wait_for_timeout(3000)
            scan("scheda carta")
        except Exception:
            pass
        print(f"===== {g}: {len(found)} testi con parole italiane")
        for t, w in list(found.items())[:40]:
            print(f"   [{w}] {t}")
        ctx.close()
