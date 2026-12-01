"""Le variazioni di un giorno sono credibili? Statistiche e storia delle carte che si sono mosse di più."""
import json, urllib.request, collections
B = "https://zannabianca19.github.io/mtg-Price-tracker/data/"
def get(u):
    with urllib.request.urlopen(u, timeout=120) as r: return json.loads(r.read())
for g in ("mtg", "pk"):
    meta = get(B + g + "/meta.json"); mk = get(B + g + "/market.json")
    rows = [r for r in mk["cards"] if r[6] and r[7] and r[6] >= 500 and not str(r[0]).startswith("cm-")]
    ch = [(r[6] - r[7]) / r[7] * 100 for r in rows]
    big = sum(1 for c in ch if abs(c) >= 50); mid = sum(1 for c in ch if 20 <= abs(c) < 50); zero = sum(1 for c in ch if c == 0)
    print(f"\n== {g}: giorni {meta.get('days', [])[-6:]} | carte da 5 € {len(rows)} | ferme {zero} | ±20-50% {mid} | ±50%+ {big}")
    top = sorted(rows, key=lambda r: -abs((r[6] - r[7]) / r[7]))[:12]
    shards = {}
    for r in top:
        sid = r[0]; sh = sid[:2] if "-" in sid else format(int(''.join(c for c in sid if c.isdigit()) or 0) % 256, "02x")
        if sh not in shards:
            try: shards[sh] = get(B + g + f"/h/{sh}.json")
            except Exception: shards[sh] = {}
        h = shards[sh].get(sid, {})
        e = (h.get("e") or "").split(",")[-8:]; d = (h.get("d") or "").split(",")[-8:]
        print(f"  {r[1][:34]:34} {r[2]:5} tend {r[6]/100:9.2f} ieri {r[7]/100:9.2f} min {(r[34] or 0)/100:8.2f} avg1med7 {(r[36] or 0)/100 if len(r)>36 and r[36] else 0:8.2f} | tendenza ultimi giorni {e} | media giorno {d}")
