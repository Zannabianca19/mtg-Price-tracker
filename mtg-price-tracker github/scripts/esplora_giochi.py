"""Esplora i dati disponibili per nuovi giochi (Lorcana, Riftbound): Cardmarket e CardTrader.
Solo lettura, stampa un riassunto. Lanciato da «Analisi dati» con script=esplora_giochi."""
import json, os, urllib.request, collections

CM = "https://downloads.s3.cardmarket.com/productCatalog/"
CT = "https://api.cardtrader.com/api/v2"
TOKEN = os.environ.get("CARDTRADER_TOKEN", "").strip()


def get(url, auth=False):
    h = {"User-Agent": "mtg-price-tracker (esplorazione)"}
    if auth:
        h["Authorization"] = "Bearer " + TOKEN
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=120) as r:
        return json.loads(r.read())


print("== Cardmarket: listini per gioco ==")
for i in (16, 17):
    try:
        pg = get(f"{CM}priceGuide/price_guide_{i}.json")
    except Exception as e:
        continue
    g = pg.get("priceGuides") or []
    names = []
    try:
        pl = get(f"{CM}productList/products_singles_{i}.json")
        prods = pl.get("products") or []
        names = [p.get("name") for p in prods[:4]]
        exps = len({p.get("idExpansion") for p in prods})
    except Exception:
        prods, exps = [], "?"
    with_trend = sum(1 for x in g if (x.get("trend") or 0) >= 1)
    print(f"id {i}: creato {pg.get('createdAt')}, prezzi {len(g)}, ≥1€ {with_trend}, carte singole {len(prods)}, "
          f"espansioni {exps}, esempi {names}")
    if g:
        print("   campi:", sorted(g[0].keys()))

if not TOKEN:
    print("Niente CARDTRADER_TOKEN"); raise SystemExit
print("\n== CardTrader: giochi ==")
games = get(CT + "/games", True)
games = games.get("array", games) if isinstance(games, dict) else games
for g in games:
    print(g.get("id"), g.get("name"), g.get("display_name"))
want = [g for g in games if any(k in (g.get("name", "") + (g.get("display_name") or "")).lower()
                                for k in ("flesh", "digimon"))]
exps = get(CT + "/expansions", True)
cats = get(CT + "/categories", True)
for g in want:
    gid = g["id"]
    ge = [e for e in exps if e.get("game_id") == gid]
    gc = [c for c in cats if c.get("game_id") == gid]
    print(f"\n-- {g.get('name')} (id {gid}): espansioni {len(ge)}")
    print("   categorie:", [(c["id"], c["name"]) for c in gc][:12])
    for c in gc[:3]:
        print("   proprietà", c["name"], [p.get("name") for p in c.get("properties", [])])
    for e in sorted(ge, key=lambda e: -e["id"])[3:6]:
        print(f"   ultima: {e.get('code')} {e.get('name')}")
        try:
            mk = get(f"{CT}/marketplace/products?expansion_id={e['id']}", True)
            offers = [o for v in mk.values() for o in v]
            cond = collections.Counter((o.get("properties_hash") or {}).get("condition") for o in offers)
            langs = collections.Counter(next((v for k, v in (o.get("properties_hash") or {}).items()
                                              if k.endswith("_language")), None) for o in offers)
            print(f"   carte con offerte {len(mk)}, offerte {len(offers)}, condizioni {dict(cond.most_common(6))}, "
                  f"lingue {dict(langs.most_common(6))}")
            if offers:
                print("   proprietà offerta:", sorted((offers[0].get("properties_hash") or {}).keys()))
                vals = collections.defaultdict(collections.Counter)
                for o in offers:
                    for k, v in (o.get("properties_hash") or {}).items():
                        if k not in ("collector_number",):
                            vals[k][str(v)] += 1
                for k, c in vals.items():
                    print("     ", k, dict(c.most_common(8)))
        except Exception as ex:
            print("   marketplace errore", ex)
