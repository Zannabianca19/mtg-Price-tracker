"""Elenca tutti i giochi con listino Cardmarket e tutti i giochi su CardTrader (solo lettura)."""
import json, os, urllib.request
CM = "https://downloads.s3.cardmarket.com/productCatalog/"
CT = "https://api.cardtrader.com/api/v2"
TOKEN = os.environ.get("CARDTRADER_TOKEN", "").strip()
def get(url, auth=False):
    h = {"User-Agent": "tcgfork (esplorazione)"}
    if auth: h["Authorization"] = "Bearer " + TOKEN
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=120) as r:
        return json.loads(r.read())
print("== Cardmarket ==")
for i in range(1, 41):
    try: pg = get(f"{CM}priceGuide/price_guide_{i}.json")
    except Exception: continue
    g = pg.get("priceGuides") or []
    t1 = sum(1 for x in g if (x.get("trend") or 0) >= 1); t5 = sum(1 for x in g if (x.get("trend") or 0) >= 5)
    try:
        prods = get(f"{CM}productList/products_singles_{i}.json").get("products") or []
        ex = [p.get("name") for p in prods[-3:]]; ne = len({p.get("idExpansion") for p in prods})
    except Exception: prods, ex, ne = [], [], "?"
    print(f"CM {i}: prezzi {len(g)}, >=1€ {t1}, >=5€ {t5}, singole {len(prods)}, espansioni {ne}, esempi {ex}")
print("\n== CardTrader ==")
games = get(CT + "/games", True); games = games.get("array", games) if isinstance(games, dict) else games
exps = get(CT + "/expansions", True)
for g in games:
    n = sum(1 for e in exps if e.get("game_id") == g["id"])
    last = [e.get("name") for e in sorted((e for e in exps if e.get("game_id") == g["id"]), key=lambda e: -e["id"])[:2]]
    print(f"CT {g['id']}: {g.get('display_name') or g.get('name')} - espansioni {n} - ultime {last}")
