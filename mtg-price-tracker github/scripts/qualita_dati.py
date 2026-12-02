"""Controllo di qualità dei dati pubblicati (nessun token: legge solo il sito e Scryfall).

Per ogni gioco scarica meta.json e market.json dal sito e stampa le righe sospette:
prezzi altissimi, tendenza molto lontana dalla copia più economica, EX+ CardTrader molto diverso da Cardmarket,
doppioni, sigillati strani. Per Magic confronta i prezzi più alti con Scryfall.
"""
import json, time, urllib.request
from collections import Counter

SITE = "https://zannabianca19.github.io/mtg-Price-tracker/"


def get(url):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "mtg-price-tracker (controllo qualità)"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read())


def e(c):
    return "—" if c is None else f"{c / 100:.2f}"


def line(r, foil):
    i = 1 if foil else 0
    return (f"{r[1]} [{r[2]} #{r[3]}]{' F' if foil else ''} id={r[0]} | tend {e(r[10 if foil else 6])} min {e(r[35 if foil else 34])}"
            f" avg1med7 {e(r[37 if foil else 36]) if len(r) > 37 else '-'} | CT EX+ {e(r[26 if foil else 22])} ({r[31 if foil else 30]} off.) bp={r[32]}")


def main():
    for g in ("mtg", "pk", "yg", "op", "lo", "rb", "fb", "dg"):
        meta = get(f"{SITE}data/{g}/meta.json?v={int(time.time())}")
        mk = get(f"{SITE}data/{g}/market.json?v={int(time.time())}")
        rows = mk["cards"]
        print(f"\n===== {g}: {len(rows)} righe | meta: { {k: meta.get(k) for k in ('updated', 'built', 'marketRows', 'ctCount')} } =====")
        single = [r for r in rows if not str(r[0]).startswith("cm-")]
        sealed = [r for r in rows if str(r[0]).startswith("cm-")]
        print(f"singole {len(single)}, sigillati {len(sealed)}")
        # doppioni
        ids = Counter(r[0] for r in rows)
        dup = [k for k, n in ids.items() if n > 1]
        print("id doppi:", len(dup), dup[:5])
        keys = Counter((r[1], r[2], r[3]) for r in single)
        dk = [k for k, n in keys.items() if n > 1]
        print("stesso nome+set+numero:", len(dk), dk[:6])
        # prezzi altissimi
        top = sorted(((max(r[6] or 0, r[10] or 0), r) for r in single), key=lambda x: -x[0])[:8]
        print("-- prezzi più alti:")
        for _, r in top:
            print("  ", line(r, bool((r[10] or 0) > (r[6] or 0))))
        # tendenza lontana dalla copia più economica (>= 4x, almeno 30 €)
        odd = []
        for r in single:
            for foil in (0, 1):
                tr, lo = r[10 if foil else 6], r[35 if foil else 34]
                if tr and lo and tr >= 3000 and tr >= 4 * lo:
                    odd.append((tr / lo, r, foil))
        odd.sort(key=lambda x: -x[0])
        print(f"-- tendenza >= 4x la copia più economica (>=30 €): {len(odd)}")
        for k, r, foil in odd[:6]:
            print(f"   x{k:.1f}", line(r, foil))
        # EX+ CardTrader molto diverso (>= 3x o <= 1/3) con almeno 3 offerte
        ct = []
        for r in single:
            for foil in (0, 1):
                if g != "mtg" and foil:
                    continue
                ex, n, tr = r[26 if foil else 22], r[31 if foil else 30] or 0, r[10 if foil else 6]
                if ex and tr and n >= 3 and tr >= 500 and (ex >= 3 * tr or ex * 3 <= tr):
                    ct.append((max(ex / tr, tr / ex), r, foil))
        ct.sort(key=lambda x: -x[0])
        print(f"-- EX+ CardTrader >=3x lontano dalla tendenza (>=5 €, >=3 offerte): {len(ct)}")
        for k, r, foil in ct[:8]:
            print(f"   x{k:.1f}", line(r, foil))
        # sigillati
        if sealed:
            ss = sorted(sealed, key=lambda r: -(r[6] or 0))
            print("-- sigillati più cari:", "; ".join(f"{r[1]} {e(r[6])} (min {e(r[34])})" for r in ss[:5]))
            weird = [r for r in sealed if r[6] and r[34] and r[6] >= 4 * r[34] and r[6] >= 3000]
            print(f"   sigillati con tendenza >= 4x il minimo: {len(weird)}", "; ".join(f"{r[1]} {e(r[6])}/{e(r[34])}" for r in weird[:5]))
        # nomi vuoti, set senza nome
        print("nomi vuoti:", sum(1 for r in rows if not r[1]), "| set senza nome:", len({r[2] for r in rows} - set(mk.get("sets", {}))))
        if g == "mtg":
            print("-- confronto con Scryfall dei 6 più cari:")
            for _, r in top[:6]:
                try:
                    c = get(f"https://api.scryfall.com/cards/{r[0]}")
                    p = c.get("prices") or {}
                    print(f"   {r[1]} [{r[2]} #{r[3]}] Scryfall eur {p.get('eur')} eur_foil {p.get('eur_foil')} usd {p.get('usd')} usd_foil {p.get('usd_foil')} | {c.get('name')} {c.get('set')} {c.get('collector_number')}")
                except Exception as err:
                    print("   Scryfall:", r[0], err)
                time.sleep(0.15)
            ch = [r for r in single if "Chocobo" in r[1] and r[2] in ("FIN", "fin")]
            print("-- Chocobo FIN:", *(("   " + line(r, 1)) for r in ch if (r[10] or 0) > 100000), sep="\n")


if __name__ == "__main__":
    main()
