"""Resoconto dell'affidabilità dei dati: ogni giorno, per ogni gioco, conta quante carte hanno il prezzo di Cardmarket
e di CardTrader, quanto i due prezzi combaciano e quanto storico c'è. Lo aggiunge a data/resoconto.json (ultimi 120 giorni),
che la pagina resoconto.html del sito mostra. Non tocca i dati dei prezzi."""
import argparse, json, os, statistics, urllib.request

GAMES = {"mtg": "Magic", "pk": "Pokémon", "yg": "Yu-Gi-Oh!", "op": "One Piece", "lo": "Lorcana", "rb": "Riftbound",
         "fb": "Flesh and Blood", "dg": "Digimon", "sw": "Star Wars Unlimited", "db": "Dragon Ball Super",
         "vg": "Cardfight!! Vanguard", "so": "Sorcery", "gd": "Gundam"}
HIDDEN = {"sw", "db", "vg", "so", "gd"}   # in raccolta, non ancora nel menu


def stats(path):
    with open(os.path.join(path, "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    with open(os.path.join(path, "market.json"), encoding="utf-8") as f:
        m = json.load(f)
    F = {k: i for i, k in enumerate(m["fields"])}
    rows = [r for r in m["cards"] if not str(r[0]).startswith("cm-")]
    g = lambda r, k: r[F[k]] if F.get(k) is not None and F[k] < len(r) else None
    cm = [r for r in rows if g(r, "price")]
    ct = [r for r in rows if g(r, "exCT")]
    pairs = [g(r, "exCT") / g(r, "price") for r in rows if (g(r, "price") or 0) >= 200 and g(r, "exCT")]
    return {
        "updated": meta.get("updated"), "built": meta.get("built"),
        "carte": len(rows), "cm": len(cm), "ct": len(ct),
        "coppie": len(pairs),
        "vicine": sum(1 for x in pairs if .6 <= x <= 1.6),
        "strane": sum(1 for x in pairs if x < .4 or x > 2.5),
        "rapporto": round(statistics.median(pairs), 3) if pairs else None,
        "storico7": sum(1 for r in cm if g(r, "base7")),
        "storico30": sum(1 for r in cm if g(r, "base30")),
    }


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--data", required=True)
    a.add_argument("--prev", default="")
    a = a.parse_args()
    rep = {"days": {}}
    if a.prev:
        try:
            with urllib.request.urlopen(a.prev.rstrip("/") + "/resoconto.json", timeout=60) as r:
                rep = json.loads(r.read())
        except Exception as e:
            print("Resoconto precedente non trovato, si riparte:", e)
    for code in GAMES:
        p = os.path.join(a.data, code)
        if not os.path.exists(os.path.join(p, "market.json")):
            continue
        try:
            s = stats(p)
        except Exception as e:
            print(code, "resoconto non calcolato:", e)
            continue
        day = s.pop("updated") or "?"
        rep["days"].setdefault(day, {})[code] = s
    days = sorted(rep["days"])[-120:]
    rep = {"games": GAMES, "hidden": sorted(HIDDEN), "days": {d: rep["days"][d] for d in days}}
    with open(os.path.join(a.data, "resoconto.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, separators=(",", ":"), ensure_ascii=False)
    last = days[-1] if days else None
    print("Resoconto aggiornato:", len(days), "giorni; ultimo", last, {k: v["carte"] for k, v in rep["days"].get(last, {}).items()})


if __name__ == "__main__":
    main()
