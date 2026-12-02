"""Verifica a campione degli «Affari» e delle «Occasioni di oggi» pubblicati sul sito.

Scarica market.json di ogni gioco dal sito pubblicato, ricalcola affari e occasioni con le stesse regole del sito,
e per i primi N chiede a CardTrader le offerte di adesso (blueprint per blueprint). Per ognuna scrive nel registro:
- se l'offerta EX+ con CardTrader Zero esiste ancora e a che prezzo;
- se nome/espansione del blueprint corrispondono alla carta;
- quante offerte più economiche sono state escluse e perché (condizione, lingua, foil, spedizione diretta, gradate).
Uso: python verifica_offerte.py [N_magic] [N_altri]. Il token non viene mai stampato.
"""
import json, os, sys, time, urllib.request, urllib.error

SITE = "https://zannabianca19.github.io/mtg-Price-tracker/"
CT_API = "https://api.cardtrader.com/api/v2"
GOOD = ("Mint", "Near Mint", "Slightly Played")
LANG = {"mtg": ("mtg_language", ["en", "en"]), "pk": ("pokemon_language", ["en", "it"]),
        "yg": ("yugioh_language", ["en", "it"]), "op": ("onepiece_language", ["en", "jp"]),
        "lo": ("lorcana_language", ["en", "en"]), "rb": ("riftbound_language", ["en", "en"]),
        "fb": ("fab_language", ["en", "en"]), "dg": ("digimon_language", ["en", "jp"])}
# giochi in cui la seconda versione è la foil: proprietà e valori che contano come foil (None = qualsiasi valore "vero")
FOIL = {"mtg": ("mtg_foil", None), "lo": ("lorcana_foil", None), "rb": ("riftbound_foil", None),
        "fb": ("fab_foil_new", ["Rainbow Foil"])}


def foil_mismatch(g, ph, foil, name):
    if g not in FOIL:
        return False
    key, vals = FOIL[g]
    if vals and "foil" in name.lower():      # Flesh and Blood: carta che esiste solo foil (Cold Foil...)
        return False
    v = ph.get(key)
    if not vals:
        return bool(v) != bool(foil)
    return (v not in vals) if foil else (v not in (None, "", False, "Regular"))
TOKEN = os.environ.get("CARDTRADER_TOKEN", "")


def get(url, auth=False, tries=5):
    for k in range(tries):
        h = {"Accept": "application/json", "User-Agent": "mtg-price-tracker (verifica a campione)"}
        if auth:
            h["Authorization"] = "Bearer " + TOKEN
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=90) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code in (429, 503):
                time.sleep(min(60, float(e.headers.get("Retry-After") or 2 * (k + 1))))
                continue
            raise
        except Exception:
            time.sleep(3 * (k + 1))
    raise RuntimeError("non risponde: " + url.split("?")[0])


def eur(c):
    return "—" if c is None else f"{c / 100:.2f} €"


def candidates(mk, g):
    """Affari e occasioni con le regole del sito (index.html, funzione che costruisce mkCur)."""
    deals, finds = [], []
    for r in mk["cards"]:
        for foil in (0, 1):
            if g not in FOIL and foil:
                continue   # negli altri giochi il confronto con Cardmarket si fa solo sulla versione inglese
            lo0, tr = r[35 if foil else 34], r[10 if foil else 6]
            lo = min(lo0, tr) if lo0 and tr else None
            ex, nx = r[26 if foil else 22], r[31 if foil else 30] or 0
            if lo and ex and nx >= 3 and ex >= lo * .35 and ex < lo and lo >= 200:
                deals.append((lo - ex, "affare", r, foil, ex, lo))
            mn, us = (r[39 if foil else 38] if len(r) > 39 else None), (r[41 if foil else 40] if len(r) > 41 else None)
            if mn and us and us >= 300 and mn <= us * .85 and us - mn >= 200 and lo and lo * .35 <= mn < lo:
                finds.append((min(us, lo) - mn, "occasione", r, foil, mn, lo))
    deals.sort(key=lambda x: -x[0])
    finds.sort(key=lambda x: -x[0])
    return deals, finds


def check(g, kind, r, foil, site_price, lo):
    bid = r[32] if len(r) > 32 else None
    name = f"{r[1]} [{r[2]} #{r[3]}]" + (" foil" if foil and g == "mtg" else "")
    head = f"- {kind.upper()} {g}: {name} | sito: CT EX+ {eur(site_price)} vs Cardmarket {eur(lo)} (tend. {eur(r[10 if foil else 6])}, min {eur(r[35 if foil else 34])})"
    if not bid:
        return head + "\n    ESITO: nessun blueprint CardTrader nella riga", "no-bp"
    data = get(f"{CT_API}/marketplace/products?blueprint_id={int(bid)}", auth=True)
    lst = data.get(str(bid)) or next(iter(data.values()), []) if isinstance(data, dict) else []
    langkey, langs = LANG[g]
    lang = langs[foil] if g not in FOIL else langs[0]
    why = {"condizione": 0, "lingua": 0, "foil": 0, "senza Zero": 0, "gradata/firmata/lotto": 0, "altra valuta": 0}
    ok, cheaper_excluded, bp_name = [], [], None
    for p in lst:
        ph = p.get("properties_hash") or {}
        bp_name = bp_name or (p.get("name_en"), (p.get("expansion") or {}).get("code"))
        c = (p.get("price") or {}).get("cents")
        reason = None
        if ph.get("condition") not in GOOD:
            reason = "condizione"
        elif ph.get(langkey, lang) != lang:
            reason = "lingua"
        elif foil_mismatch(g, ph, foil, r[1]):
            reason = "foil"
        elif g == "pk" and ph.get("pokemon_reverse"):
            reason = "foil"
        elif p.get("graded") or ph.get("signed") or ph.get("altered") or (p.get("bundle_size") or 1) != 1:
            reason = "gradata/firmata/lotto"
        elif (p.get("price") or {}).get("currency") != "EUR":
            reason = "altra valuta"
        elif not (p.get("user") or {}).get("can_sell_via_hub", True):
            reason = "senza Zero"
        if reason:
            why[reason] += 1
            if c and c < site_price and reason != "foil":
                cheaper_excluded.append((c, reason, ph.get("condition"), ph.get(langkey)))
        elif c:
            ok.append(c)
    ok.sort()
    top = [v for v in ok[:3] if v <= ok[0] * 2] if ok else []
    now = round(sum(top) / len(top)) if top else None
    ref = now if kind == "affare" else (ok[0] if ok else None)
    lines = [head, f"    blueprint {bid}: {bp_name[0] if bp_name else '?'} ({bp_name[1] if bp_name else '?'}) | offerte totali {len(lst)}, valide {len(ok)}"
             f" | più economiche valide ora: {', '.join(eur(v) for v in ok[:4]) or 'nessuna'}"]
    ex = {k: v for k, v in why.items() if v}
    if ex:
        lines.append("    escluse: " + ", ".join(f"{k} {v}" for k, v in ex.items()))
    if cheaper_excluded:
        cheaper_excluded.sort()
        lines.append("    più economiche ma escluse: " + "; ".join(f"{eur(c)} ({rs}, {cd}, {lg})" for c, rs, cd, lg in cheaper_excluded[:3]))
    base = r[1].split(" // ")[0].split(" (")[0].strip().lower()   # negli altri giochi il nome sul sito ha la versione tra parentesi
    nm_ok = bp_name and bp_name[0] and base[:12] in bp_name[0].lower()
    if not nm_ok:
        verdict = "NOME DIVERSO (abbinamento sbagliato?)"
    elif ref is None:
        verdict = "SPARITA (nessuna offerta valida adesso)"
    elif ref < lo:
        verdict = f"VERA (ora {eur(ref)}, risparmio {eur(lo - ref)} = {(lo - ref) / lo * 100:.0f}%)"
    else:
        verdict = f"NON PIU' CONVENIENTE (ora {eur(ref)} >= Cardmarket {eur(lo)})"
    lines.append("    ESITO: " + verdict)
    return "\n".join(lines), verdict.split(" ")[0]


def main():
    if not TOKEN:
        sys.exit("Manca il token CARDTRADER_TOKEN")
    n_mtg = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    n_oth = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    tally = {}
    for g in ("mtg", "pk", "yg", "op", "lo", "rb", "fb", "dg"):
        mk = get(f"{SITE}data/{g}/market.json?v={int(time.time())}")
        deals, finds = candidates(mk, g)
        n = n_mtg if g == "mtg" else n_oth
        print(f"\n===== {g}: dati del {mk.get('updated')} (costruiti {mk.get('built')}), {len(mk['cards'])} righe, "
              f"{len(deals)} affari, {len(finds)} occasioni =====")
        # campione: i migliori, più alcuni presi a metà classifica (non solo i casi estremi)
        sample = deals[:n // 2] + deals[len(deals) // 2: len(deals) // 2 + max(1, n // 4)] + finds[:max(2, n // 3)]
        for _, kind, r, foil, price, lo in sample:
            try:
                txt, v = check(g, kind, r, foil, price, lo)
            except Exception as e:
                txt, v = f"- {kind} {g}: {r[1]} -> errore {type(e).__name__}", "errore"
            print(txt)
            tally.setdefault(g, {}).setdefault(v, 0)
            tally[g][v] += 1
            time.sleep(0.3)
    print("\n===== RIEPILOGO =====")
    for g, t in tally.items():
        print(g, t)


if __name__ == "__main__":
    main()
