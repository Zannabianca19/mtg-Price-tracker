#!/usr/bin/env python3
"""Occasioni CardTrader per la pagina personale (mie-occasioni.html): tutte le carte di tutti i giochi in cui la copia
EX+ più economica di CardTrader costa meno di Cardmarket.

Gira dopo l'aggiornamento della sera (archivio.yml) e dopo ogni ricontrollo delle offerte (offerte.yml) e scrive
data/ct-occasioni.json. Confronta con il file pubblicato prima (--prev) per segnare le occasioni nuove o scese di prezzo,
che il bot Telegram manda subito al proprietario.

Regole (prezzi in centesimi, come in market.json):
  - riferimento Cardmarket = il più basso tra la tendenza e il prezzo più basso in vendita (come «Dove conviene» del sito);
  - CardTrader = la copia EX+ più economica (con CardTrader Zero), o la media delle 3 più economiche se manca;
  - entra se il riferimento è almeno 1 €, il risparmio almeno 30 centesimi e il 5%, e CardTrader non sta sotto il 35%
    di Cardmarket (sotto è quasi sempre un abbinamento sbagliato tra le due versioni).
Magic, Lorcana, Riftbound e Flesh and Blood: normale e foil. Negli altri giochi solo la prima lingua, come sul sito.

Uso:  python occasioni_ct.py --data _site/data [--prev https://.../data]
"""
import argparse, datetime, json, os, urllib.request

GAMES = ["mtg", "op", "pk", "yg", "lo", "rb", "fb", "dg"]
FOIL_GAMES = ("mtg", "lo", "rb", "fb")
MIN_REF, MIN_SAVE, MIN_PCT, MIN_RATIO = 100, 30, 0.05, 0.35
MAX_PER_GAME = 1500
FIELDS = ["g", "id", "name", "set", "cn", "foil", "ct", "ct3", "offers", "cm", "trend", "cmLow", "save", "bp", "cmUrl", "img", "new",
          "dubbio"]


def occ_save(trend, low, mn, avg):
    """Risparmio dell'occasione (centesimi) con le regole della pagina, o None. Riferimento Cardmarket = il più basso
    tra tendenza e prezzo minimo; CardTrader = copia EX+ più economica, o media delle 3 se manca."""
    vals = [v for v in (trend, low) if v]
    ct = mn or avg
    if not vals or not ct:
        return None
    ref = min(vals)
    if ref < MIN_REF or ct < ref * MIN_RATIO:
        return None
    save = ref - ct
    return save if save >= MIN_SAVE and save >= ref * MIN_PCT else None


def foil_product(r, ix, trend, low, ct):
    """La scheda Cardmarket abbinata è la versione foil speciale (Silver Foil, Surge, Galaxy...) e non la normale?
    Succede quando Cardmarket ha una scheda a parte per la foil speciale: il suo prezzo finisce tra quelli «normali»
    e la copia normale di CardTrader sembra un affare enorme (The One Ring LTR 697, dic 2026). Lo si riconosce perché
    la foil di CardTrader costa quasi quanto quel prezzo, mentre la normale sta molto sotto."""
    ref = min(v for v in (trend, low) if v)
    cf = col(r, ix.get("foilExCTMin")) or col(r, ix.get("foilExCT"))
    return bool(cf) and 0.7 <= cf / ref <= 1.4 and ct < ref * 0.6


def col(r, i):
    return r[i] if i is not None and i < len(r) else None


def rows_of(g, mk):
    f = mk.get("fields") or []
    ix = {k: (f.index(k) if k in f else None) for k in f}
    prefix, sets = mk.get("cmPrefix") or "", mk.get("sets") or {}
    out = []
    for r in mk.get("cards") or []:
        if str(r[0]).startswith("cm-") or not col(r, ix.get("ctBlueprint")):
            continue
        for foil in ((0, 1) if g in FOIL_GAMES else (0,)):
            p = "foil" if foil else ""
            trend = col(r, ix.get("foil" if foil else "price"))
            low = col(r, ix.get("foilCmLow" if foil else "cmLow"))
            mn = col(r, ix.get(p + ("ExCTMin" if foil else "exCTMin")))
            avg = col(r, ix.get(p + ("ExCT" if foil else "exCT")))
            save = occ_save(trend, low, mn, avg)
            if not save:
                continue
            # non si toglie niente: si segnala soltanto (può anche essere un affare vero)
            dubbio = 1 if not foil and g in FOIL_GAMES and foil_product(r, ix, trend, low, mn or avg) else 0
            ref, ct = min(v for v in (trend, low) if v), mn or avg
            cm = col(r, ix.get("cm")) or ""
            url = cm if str(cm).startswith("https://") else (prefix + cm if cm else "")
            st = col(r, ix.get("set")) or ""
            out.append([g, str(r[0]), r[1], f"{st} · {sets[st]}" if st in sets and sets[st] else st, col(r, ix.get("cn")) or "",
                        foil, ct, avg, col(r, ix.get(p + ("ExCTOffers" if foil else "exCTOffers"))) or 0, ref, trend, low,
                        save, int(col(r, ix.get("ctBlueprint"))), url, col(r, ix.get("image")) or "", 0, dubbio])
    out.sort(key=lambda x: -x[12])
    return out[:MAX_PER_GAME]


def load_prev(prev):
    if not prev:
        return {}
    try:
        url = prev.rstrip("/") + "/ct-occasioni.json"
        if prev.startswith("http"):
            with urllib.request.urlopen(url, timeout=60) as r:
                j = json.loads(r.read())
        else:
            with open(url, encoding="utf-8") as fh:
                j = json.load(fh)
        return {f"{x[0]}|{x[1]}|{x[5]}": x[6] for x in j.get("cards", [])}
    except Exception as e:
        print(f"Occasioni precedenti non lette ({type(e).__name__}): niente segnate come nuove.")
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--prev", default="")
    ap.add_argument("--sera", action="store_true", help="dopo l'aggiornamento completo della sera (Telegram lo annuncia)")
    a = ap.parse_args()
    cards, at, per = [], [], {}
    for g in GAMES:
        p = os.path.join(a.data, g, "market.json")
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8") as fh:
            mk = json.load(fh)
        rows = rows_of(g, mk)
        per[g] = {"n": len(rows), "updated": mk.get("updated"), "ctAt": mk.get("ctAt") or mk.get("built"), "img": mk.get("imgPrefix") or ""}
        at.append(per[g]["ctAt"] or "")
        cards += rows
    prev = load_prev(a.prev)
    nnew = 0
    for x in cards:
        if prev is None:
            continue
        old = prev.get(f"{x[0]}|{x[1]}|{x[5]}")
        if old is None or x[6] < old * 0.98:      # nuova, o scesa di almeno il 2%
            x[16] = 1
            nnew += 1
    cards.sort(key=lambda x: -x[12])
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = {"at": now, "ctAt": max(at) if at else now, "first": prev is None or not prev, "new": nnew, "games": per,
           "fields": FIELDS, "cards": cards}
    if a.sera:
        out["sera"] = max((v.get("updated") or "" for v in per.values()), default="") or now[:10]
    with open(os.path.join(a.data, "ct-occasioni.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, separators=(",", ":"), ensure_ascii=False)
    print(f"Occasioni CardTrader: {len(cards)} ({nnew} nuove o scese) · " + ", ".join(f"{g} {v['n']}" for g, v in per.items()))


if __name__ == "__main__":
    main()
