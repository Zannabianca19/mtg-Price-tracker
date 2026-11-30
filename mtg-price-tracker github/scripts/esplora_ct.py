"""Esplora CardTrader per un gioco nuovo: giochi, categorie, proprietà delle carte e delle offerte.
Non scrive niente: stampa solo un riassunto nel log. Il token resta nel segreto e non viene stampato."""
import json, os, sys, collections, urllib.request

TOKEN = os.environ.get("CARDTRADER_TOKEN", "")
API = "https://api.cardtrader.com/api/v2"


def get(path):
    req = urllib.request.Request(API + path, headers={"Authorization": "Bearer " + TOKEN, "User-Agent": "mtg-price-tracker"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


games = get("/games")
games = games.get("array", games) if isinstance(games, dict) else games
print("GIOCHI:", [(g.get("id"), g.get("name"), g.get("display_name")) for g in games])
cats = get("/categories")
cats = cats.get("array", cats) if isinstance(cats, dict) else cats
exps = get("/expansions")
for want in sys.argv[1:]:
    g = next((g for g in games if want.lower() in (g.get("name", "") + " " + (g.get("display_name") or "")).lower()), None)
    if not g:
        print("non trovato:", want); continue
    gid = g["id"]
    print(f"\n=== {g.get('display_name')} (id {gid}) ===")
    print("CATEGORIE:", [(c.get("id"), c.get("name")) for c in cats if c.get("game_id") == gid][:40])
    ge = sorted((e for e in exps if e.get("game_id") == gid), key=lambda e: -e["id"])
    print("ESPANSIONI:", len(ge), [(e.get("id"), e.get("code"), e.get("name")) for e in ge[:5]])
    for e in ge[3:5]:
        bps = get(f"/blueprints/export?expansion_id={e['id']}")
        print(f"-- {e.get('code')}: {len(bps)} blueprint; categorie {collections.Counter(b.get('category_id') for b in bps)}")
        for b in bps[:2]:
            print("   BLUEPRINT:", json.dumps({k: b.get(k) for k in ("id", "name", "version", "category_id", "card_market_ids", "fixed_properties", "editable_properties")}, ensure_ascii=False)[:900])
        prods = get(f"/marketplace/products?expansion_id={e['id']}")
        props = collections.defaultdict(collections.Counter)
        n = 0
        for lst in prods.values():
            for p in lst:
                n += 1
                for k, v in (p.get("properties_hash") or {}).items():
                    props[k][str(v)] += 1
                props["graded"][str(p.get("graded"))] += 1
        print(f"   OFFERTE: {n}")
        sample = next((p for lst in prods.values() for p in lst), None)
        if sample:
            print("   CAMPI OFFERTA:", sorted(sample.keys()))
            print("   UTENTE:", json.dumps(sample.get("user"), ensure_ascii=False)[:600])
            hub = collections.Counter(str((p.get("user") or {}).get("can_sell_via_hub")) for lst in prods.values() for p in lst)
            print("   can_sell_via_hub:", hub.most_common())
            zero = collections.Counter(str(p.get(k)) for lst in prods.values() for p in lst for k in ("zero",) if k in p)
            print("   zero:", zero.most_common())
        for k, c in props.items():
            print(f"   proprietà {k}: {c.most_common(8)}")
