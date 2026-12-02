"""Prova dei giochi nuovi (Lorcana, Riftbound): costruisce i dati in una cartella temporanea e stampa un riassunto.
Non pubblica niente. Lanciato da «Analisi dati» con script=prova_giochi."""
import json, os, subprocess, sys, tempfile, collections, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
out = tempfile.mkdtemp()
TOKEN = os.environ.get("CARDTRADER_TOKEN", "")

# lingue presenti su CardTrader per Riftbound (per scegliere quella giusta)
req = urllib.request.Request("https://api.cardtrader.com/api/v2/expansions", headers={"Authorization": "Bearer " + TOKEN})
exps = [e for e in json.load(urllib.request.urlopen(req)) if e.get("game_id") in (18, 22)]
for gid in (18, 22):
    e = max((e for e in exps if e["game_id"] == gid), key=lambda e: len(e.get("code") or "") < 5 and e["id"])
    req = urllib.request.Request(f"https://api.cardtrader.com/api/v2/marketplace/products?expansion_id={e['id']}",
                                 headers={"Authorization": "Bearer " + TOKEN})
    mk = json.load(urllib.request.urlopen(req))
    c = collections.Counter()
    for v in mk.values():
        for o in v:
            ph = o.get("properties_hash") or {}
            c[(next((v for k, v in ph.items() if k.endswith("_language")), None), next((v for k, v in ph.items() if k.endswith("_foil")), None), ph.get("condition"))] += 1
    print(f"gioco {gid}, espansione {e.get('code')} {e.get('name')}: {sum(c.values())} offerte", c.most_common(10))

for g in ("lo", "rb"):
    print(f"\n===== {g} =====", flush=True)
    r = subprocess.run([sys.executable, os.path.join(HERE, "build.py"), "--game", g, "--out", out], capture_output=True, text=True)
    print(r.stdout[-3000:], r.stderr[-3000:])
    d = os.path.join(out, g)
    if not os.path.isdir(d):
        continue
    print(sorted(os.listdir(d)))
    mk = json.load(open(os.path.join(d, "market.json")))
    rows = mk.get("cards") or []
    print("carte nel mercato:", len(rows), "campi game:", mk.get("game"))
    top = sorted(rows, key=lambda r: -max(r[6] or 0, r[10] or 0) if isinstance(r[6], (int, float)) else 0)[:8]
    for r in top:
        print("  ", r[:4], "tendenza n/f", r[6], r[10], "EX+ n/f", r[22], r[26], "cmLow", r[34], r[35])
