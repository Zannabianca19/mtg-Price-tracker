"""Quali giochi hanno il listino pubblico di Cardmarket? Prova gli id da 1 a 30 e stampa qualche nome di prodotto."""
import json, urllib.request

PG = "https://downloads.s3.cardmarket.com/productCatalog/priceGuide/price_guide_{}.json"
PL = "https://downloads.s3.cardmarket.com/productCatalog/productList/products_singles_{}.json"


def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "mtg-price-tracker"}), timeout=120) as r:
        return json.loads(r.read())


for i in range(1, 31):
    try:
        n = len(get(PG.format(i)).get("priceGuides", []))
    except Exception as e:
        print(f"gioco {i}: nessun listino ({str(e)[:40]})")
        continue
    try:
        pl = get(PL.format(i)).get("products", [])
        names = [p.get("name") for p in pl[:4]] + [p.get("name") for p in pl[-3:]]
    except Exception:
        names = []
    print(f"gioco {i}: listino con {n} prezzi; esempi: {names}")
