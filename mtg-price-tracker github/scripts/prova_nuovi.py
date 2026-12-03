"""Prova dei giochi in raccolta: legge Cardmarket e CardTrader e stampa quanto combaciano (non pubblica niente)."""
import json, os, sys, time, statistics
sys.path.insert(0, os.path.dirname(__file__))
import build
tok = os.environ.get("CARDTRADER_TOKEN", "").strip()
for g in (sys.argv[1:] or ["sw", "db", "vg", "so", "gd"]):
    build.GAME = dict(build.GAMES[g], id=g)
    t = time.time()
    items = json.loads(build.http(build.PRICE_GUIDE.format(cm=build.GAME["cm"])))["priceGuides"]
    z = lambda v: v or None
    guide = {it["idProduct"]: (z(build.cents(it.get("trend"))), z(build.cents(it.get("avg7"))), z(build.cents(it.get("low"))), build.pos(it.get("avg1")),
                               z(build.cents(it.get("trend-foil"))), z(build.cents(it.get("avg7-foil"))), z(build.cents(it.get("low-foil"))),
                               build.pos(it.get("avg1-foil"))) for it in items}
    cur, info = build.read_generic(tok, guide)
    def st(a, b):
        r = [c[b] / c[a] for c in cur.values() if c[a] and c[b] and c[a] >= 100]
        return f"{len(r)} coppie, rapporto mediano {statistics.median(r):.2f}, entro ±40%: {sum(1 for x in r if .6 <= x <= 1.4) / len(r):.0%}" if r else "nessuna coppia"
    n1 = sum(1 for c in cur.values() if (c["e"] or 0) >= 100 or (c["f"] or 0) >= 100)
    print(f"### {g}: {len(cur)} carte in {time.time() - t:.0f} s; da almeno 1 € su Cardmarket: {n1}")
    print("    versione 1 (x/e):", st("e", "x"))
    print("    versione 2 (y/f):", st("f", "y"))
    top = sorted((c for c in cur.values() if c["e"] and c["x"]), key=lambda c: -c["e"])[:6]
    for c in top:
        k = next(k for k, v in cur.items() if v is c)
        print(f"    {info[k][0][:45]:45} [{info[k][1]}] CM {c['e']/100:.2f}  CT {c['x']/100:.2f}  foil CM {(c['f'] or 0)/100:.2f} CT {(c['y'] or 0)/100:.2f}")
    print("    problemi:", getattr(build, "PROBLEMS", None))
