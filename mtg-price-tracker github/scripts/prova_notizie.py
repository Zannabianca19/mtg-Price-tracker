"""Prova di notizie.py su tutti i giochi, in una cartella temporanea (non pubblica niente)."""
import os, subprocess, sys, tempfile, json
HERE = os.path.dirname(os.path.abspath(__file__))
d = tempfile.mkdtemp()
for g in ("pk", "yg", "op", "dg", "lo", "rb"):
    p = os.path.join(d, g + ".json")
    r = subprocess.run([sys.executable, os.path.join(HERE, "notizie.py"), "--game", g, "--prev",
                        "https://zannabianca19.github.io/mtg-Price-tracker/data", "--out", p], capture_output=True, text=True)
    print(f"===== {g} (uscita {r.returncode})\n{r.stdout[-2500:]}{r.stderr[-1500:]}")
    if os.path.exists(p):
        o = json.load(open(p))
        for fm, ks in o["current"].items():
            for k, v in ks.items():
                print(f"   attuale {fm}/{k}: {v[:8]}{' …' if len(v) > 8 else ''}")
        for it in o["items"][:4]:
            print("   annuncio", it["d"], it["url"][:90], it["changes"][:10])
