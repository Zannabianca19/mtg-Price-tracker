#!/usr/bin/env python3
"""Ricontrollo delle offerte CardTrader durante il giorno (ogni ora), senza rifare tutto l'archivio.

L'aggiornamento della sera legge tutto CardTrader (lungo). Qui si richiedono a CardTrader, carta per carta, solo:
  - le carte che oggi il sito mostra come «Affare» o «Occasione di oggi», e tutte quelle della pagina personale
    mie-occasioni.html (EX+ di CardTrader sotto Cardmarket, regole in occasioni_ct.py);
  - una riserva di carte «quasi in offerta» (EX+ di CardTrader vicino al prezzo di Cardmarket), così quando
    un'offerta viene venduta spesso ne entra un'altra al suo posto;
  - a rotazione, un gruppo delle carte che valgono almeno 20 € su Cardmarket (vedi SOGLIA e GRUPPI), per vedere
    in poche ore anche i crolli improvvisi su CardTrader. Le carte sotto i 20 € fuori dalle offerte aspettano la sera.
In tutto circa 2.000 carte, chieste a CardTrader con qualche richiesta in parallelo ma al massimo RITMO al secondo
(il limite di CardTrader è 10): un giro dura 5-6 minuti.
Per ognuna si ricalcolano, con le stesse regole di build.py, il prezzo EX+ (media delle 3 offerte più economiche),
l'offerta EX+ più economica e quante offerte ci sono. Le offerte vendute spariscono, i prezzi si correggono.

Lavora sui dati già copiati dal sito (build.py --copy): cambia market.json, market-top.json, h/XX.json
(solo l'ultimo giorno), names.json (Magic) e segna l'ora del controllo in meta.json e market.json («ctAt»).
L'archivio completo (a/, w/) resta quello della sera: lo storico tiene un valore al giorno.

Uso:  python offerte.py --data _site/data [--games mtg,op,...] [--budget 900]
"""
import argparse, datetime, json, os, re, sys, threading, time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402
from occasioni_ct import occ_save  # noqa: E402

MAX_OFFERTE = {"mtg": 800}   # tetto ad affari e occasioni ricontrollati (i più convenienti prima)
MAX_OFFERTE_ALTRI = 200
# riserva «quasi in offerta», solo tra le carte che valgono almeno SOGLIA su Cardmarket: sotto, il guadagno è troppo basso
RISERVA = {"mtg": 150}
RISERVA_ALTRI = 40
QUASI = 1.25                 # «quasi in offerta»: EX+ di CardTrader fino al 25% sopra il prezzo di Cardmarket
# rotazione: tutte le carte da almeno SOGLIA su Cardmarket, divise in GRUPPI; ogni giro ne ricontrolla uno, così un
# crollo improvviso su CardTrader si vede in poche ore anche per le carte lontane dalla soglia (12.000 carte sopra i
# 20 € a dicembre 2026: ~1.400 a giro, ognuna ricontrollata circa ogni 9 ore, più la lettura completa della notte)
SOGLIA = 2000                # centesimi: 20 €
GRUPPI = 9
RITMO = 6                    # richieste al secondo a CardTrader al massimo (il suo limite è 10)
IN_PARALLELO = 6             # richieste in volo insieme


class Ritmo:
    """Fa partire al massimo n richieste al secondo, anche da più thread."""
    def __init__(self, n):
        self.gap, self.next, self.lock = 1.0 / n, time.monotonic(), threading.Lock()

    def wait(self):
        with self.lock:
            now = time.monotonic()
            t = max(now, self.next)
            self.next = t + self.gap
        if t > now:
            time.sleep(t - now)
GAMES_ORDER = ["mtg", "op", "pk", "yg", "lo", "rb", "fb", "dg"]
FOIL_GAMES = ("mtg", "lo", "rb", "fb")   # la seconda versione è la foil (negli altri è la seconda lingua)


def F(mk):
    """Posizione di ogni campo nelle righe di market.json."""
    f = mk["fields"]
    need = ["id", "name", "price", "foil", "exCT", "foilExCT", "exCTOffers", "foilExCTOffers", "ctBlueprint",
            "cmLow", "foilCmLow", "exCTMin", "foilExCTMin", "exCTUsual", "foilExCTUsual"]
    return {k: f.index(k) for k in need}


def get(r, i):
    return r[i] if i < len(r) else None


def deal_save(r, foil, ix):
    """Risparmio dell'affare o dell'occasione di oggi sulla riga (stesse regole del sito, funzione dealOf), o None."""
    lo0, tr_ = get(r, ix["foilCmLow" if foil else "cmLow"]), get(r, ix["foil" if foil else "price"])
    lo = min(lo0, tr_) if lo0 and tr_ else None
    if not lo:
        return None
    d = None
    ex, nx = get(r, ix["foilExCT" if foil else "exCT"]), get(r, ix["foilExCTOffers" if foil else "exCTOffers"]) or 0
    if ex and nx >= 3 and lo * .35 <= ex < lo and lo >= 200:
        d = (lo - ex, lo)
    mn, us = get(r, ix["foilExCTMin" if foil else "exCTMin"]), get(r, ix["foilExCTUsual" if foil else "exCTUsual"])
    if mn and us and us >= 300 and mn <= us * .85 and us - mn >= 200 and lo * .35 <= mn < lo:
        sv = min(us, lo) - mn
        if not d or sv > d[0]:
            d = (sv, lo)
    return d[0] if d and d[0] >= 100 and d[0] >= d[1] * .1 else None


def cm_ref(r, foil, ix):
    """Prezzo di riferimento di Cardmarket (il più basso tra tendenza e prezzo minimo), o 0."""
    vals = [v for v in (get(r, ix["foil" if foil else "price"]), get(r, ix["foilCmLow" if foil else "cmLow"])) if v]
    return min(vals) if vals else 0


def near_ratio(r, foil, ix):
    """Quanto è vicina a diventare un affare: prezzo EX+ di CardTrader diviso il riferimento di Cardmarket."""
    lo0, tr_ = get(r, ix["foilCmLow" if foil else "cmLow"]), get(r, ix["foil" if foil else "price"])
    lo = min(lo0, tr_) if lo0 and tr_ else None
    if not lo or lo < SOGLIA:
        return None
    vals = [v for v in (get(r, ix["foilExCT" if foil else "exCT"]), get(r, ix["foilExCTMin" if foil else "exCTMin"])) if v]
    if not vals:
        return None
    q = min(vals) / lo
    return q if q < QUASI else None


def gruppo_del_giro(now=None):
    """Gruppo della rotazione per questo giro: cambia ogni ora."""
    return int((now or time.time()) // 3600) % GRUPPI


def choose(mk, g, ix, gruppo=None):
    """Righe da ricontrollare: prima affari e occasioni (le più convenienti prima), poi la riserva dei «quasi»
    (solo carte da almeno SOGLIA), poi il gruppo di turno della rotazione delle carte da almeno SOGLIA."""
    versions = (0, 1) if g in FOIL_GAMES else (0,)   # negli altri giochi il sito confronta solo la prima lingua
    gruppo = gruppo_del_giro() if gruppo is None else gruppo
    deals, near, rot = [], [], []
    for r in mk["cards"]:
        if str(r[0]).startswith("cm-") or not get(r, ix["ctBlueprint"]):
            continue
        sv = max((s for s in (deal_save(r, f, ix) for f in versions) if s), default=None)
        if not sv:   # occasione della pagina personale (EX+ di CardTrader sotto Cardmarket)
            sv = max((s for s in (occ_save(get(r, ix["foil" if f else "price"]), get(r, ix["foilCmLow" if f else "cmLow"]),
                                          get(r, ix["foilExCTMin" if f else "exCTMin"]), get(r, ix["foilExCT" if f else "exCT"]))
                                  for f in versions) if s), default=None)
        if sv:
            deals.append((-sv, r))
            continue
        q = min((x for x in (near_ratio(r, f, ix) for f in versions) if x), default=None)
        if q:
            near.append((q, r))
        elif int(get(r, ix["ctBlueprint"])) % GRUPPI == gruppo and max(cm_ref(r, f, ix) for f in versions) >= SOGLIA:
            rot.append(r)
    deals.sort(key=lambda x: x[0])
    near.sort(key=lambda x: x[0])
    d = [r for _, r in deals[:MAX_OFFERTE.get(g, MAX_OFFERTE_ALTRI)]]
    keep = RISERVA.get(g, RISERVA_ALTRI)
    n = [r for _, r in near[:keep]] + [r for _, r in near[keep:] if int(get(r, ix["ctBlueprint"])) % GRUPPI == gruppo]
    return d, n + rot


def is_offer(r, g, ix):
    """La riga è un affare del sito o un'occasione della pagina personale (stessa scelta di choose)."""
    for f in ((0, 1) if g in FOIL_GAMES else (0,)):
        if deal_save(r, f, ix) or occ_save(get(r, ix["foil" if f else "price"]), get(r, ix["foilCmLow" if f else "cmLow"]),
                                           get(r, ix["foilExCTMin" if f else "exCTMin"]), get(r, ix["foilExCT" if f else "exCT"])):
            return True
    return False


def version_of(name):
    m = re.search(r"\(([^()]*)\)\s*$", name or "")
    return m.group(1) if m else ""


def recompute(g, r, ix, lst):
    """Nuovi valori CardTrader della riga: {"x","xn","xm","y","yn","ym"} (None = nessuna offerta valida adesso)."""
    G = build.GAMES[g]
    lo, lof = get(r, ix["cmLow"]), get(r, ix["foilCmLow"])
    tn, tf = get(r, ix["price"]), get(r, ix["foil"])
    out = {}
    if g == "mtg":
        for key, foil, trend, low in (("x", False, tn, lo), ("y", True, tf, lof)):
            v, n, m = build.ct_ex(lst, "mtg_language", "en", foil=foil)
            if v is not None and trend and trend >= 100 and not (0.25 <= v / trend <= 15):
                v, n, m = None, 0, None   # quasi certamente un'altra versione (come nell'aggiornamento della sera)
            ref = max([t for t in (trend, low) if t] or [0])
            if v is not None and ref >= 100 and v > 5 * ref:
                v, m = None, None
            out[key], out[key + "n"], out[key + "m"] = v, n, m
        return out
    l1, l2 = G["langs"]
    langkey, excl = G.get("langkey", "language"), G.get("exclude", ())
    fk = G.get("foilkey")
    if fk:
        fv = G.get("foilvals")
        if fv and "foil" in version_of(r[ix["name"]]).lower():
            x = build.ct_ex(lst, langkey, l1, exclude=excl)
            y = (None, 0, None)
        else:
            x = build.ct_ex(lst, langkey, l1, foil=False, exclude=excl, foilkey=fk, foilvals=fv)
            y = build.ct_ex(lst, langkey, l2, foil=True, exclude=excl, foilkey=fk, foilvals=fv)
    else:
        x = build.ct_ex(lst, langkey, l1, exclude=excl)
        y = build.ct_ex(lst, langkey, l2, exclude=excl)
    # stesso controllo della sera: EX+ oltre 5 volte il prezzo di Cardmarket è quasi sempre un abbinamento sbagliato
    ref, reff = max(tn or 0, lo or 0), max(tf or 0, lof or 0)
    if ref and x[0] and x[0] >= 100 and x[0] > 5 * ref:
        x = (None, 0, None)
    if reff and y[0] and y[0] >= 100 and y[0] > 5 * reff:
        y = (None, 0, None)
    out["x"], out["xn"], out["xm"] = x
    out["y"], out["yn"], out["ym"] = y
    return out


def set_last(rec, k, v):
    """Cambia il valore dell'ultimo giorno di una serie compatta di h/XX.json."""
    s = rec.get(k)
    if not s:
        if v is not None:
            rec[k] = str(v)
        return
    parts = s.split(",")
    parts[-1] = "" if v is None else str(v)
    rec[k] = ",".join(parts)


def refresh_game(g, base, token, deadline, stats, fetch=None):
    """Ricontrolla un gioco. fetch(blueprint) -> lista offerte (per le prove si può passare un finto CardTrader)."""
    out = os.path.join(base, g)
    path = os.path.join(out, "market.json")
    if not os.path.exists(path):
        print(f"{g}: nessun market.json, salto.")
        return
    build.GAME = dict(build.GAMES[g], id=g)
    with open(path, encoding="utf-8") as f:
        mk = json.load(f)
    ix = F(mk)
    deals, near = choose(mk, g, ix)
    # quante carte valgono almeno 15 o 20 € su Cardmarket (normale o foil): per decidere se ricontrollarle tutte ogni ora
    vers = (0, 1) if g in FOIL_GAMES else (0,)
    for soglia in (1500, 2000):
        caro = [r for r in mk["cards"] if not str(r[0]).startswith("cm-") and get(r, ix["ctBlueprint"]) and any(
            min([v for v in (get(r, ix["foil" if f else "price"]), get(r, ix["foilCmLow" if f else "cmLow"])) if v] or [0]) >= soglia
            for f in vers)]
        print(f"{g}: carte da almeno {soglia // 100} € su Cardmarket {len(caro)} "
              f"({len({int(r[ix['ctBlueprint']]) for r in caro})} richieste a CardTrader)")
    real = fetch is None
    if real:
        def fetch(bid):
            q = f"/marketplace/products?blueprint_id={int(bid)}" + ("&language=en" if g == "mtg" else "")
            data = build.ct_get(q, token)
            return (data.get(str(bid)) or []) if isinstance(data, dict) else []
    st = {"controllate": 0, "affari prima": len(deals), "riserva e rotazione": len(near), "sparite": 0, "cambiate": 0,
          "nuove": 0, "errori": 0, "affari dopo": 0}
    was_deal = {id(r) for r in deals}
    changed = {}   # id carta -> nuovi valori
    by_bp = {}
    for r in deals + near:
        by_bp.setdefault(int(r[ix["ctBlueprint"]]), []).append(r)
    ritmo = Ritmo(RITMO)

    def one(bid):
        if time.time() > deadline:
            return bid, "tempo"
        if real:
            ritmo.wait()
        try:
            return bid, fetch(bid)
        except Exception as e:
            return bid, e

    with ThreadPoolExecutor(IN_PARALLELO if real else 1) as pool:
        results = list(pool.map(one, list(by_bp)))   # in ordine: le offerte più convenienti prima
    late = sum(1 for _, x in results if isinstance(x, str))
    if late:
        print(f"{g}: tempo finito, {late} carte non ricontrollate su {len(by_bp)}.")
    for bid, lst in results:
        rows = by_bp[bid]
        if isinstance(lst, str):
            continue
        if isinstance(lst, Exception):
            st["errori"] += 1
            print(f"{g}: blueprint {bid} non letto ({type(lst).__name__}), resta il dato di prima.")
            continue
        for r in rows:
            st["controllate"] += 1
            new = recompute(g, r, ix, lst)
            old = [get(r, ix[k]) for k in ("exCT", "exCTOffers", "exCTMin", "foilExCT", "foilExCTOffers", "foilExCTMin")]
            r[ix["exCT"]], r[ix["exCTOffers"]], r[ix["exCTMin"]] = new["x"], new["xn"] or None, new["xm"]
            r[ix["foilExCT"]], r[ix["foilExCTOffers"]], r[ix["foilExCTMin"]] = new["y"], new["yn"] or None, new["ym"]
            now = [get(r, ix[k]) for k in ("exCT", "exCTOffers", "exCTMin", "foilExCT", "foilExCTOffers", "foilExCTMin")]
            if now != old:
                st["cambiate"] += 1
                changed[str(r[0])] = (new, bid)
            is_deal = is_offer(r, g, ix)
            if id(r) in was_deal and not is_deal:
                st["sparite"] += 1
            if id(r) not in was_deal and is_deal:
                st["nuove"] += 1
    st["affari dopo"] = sum(1 for r in mk["cards"] if not str(r[0]).startswith("cm-") and is_offer(r, g, ix))
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    mk["ctAt"] = now_iso
    with open(path, "w", encoding="utf-8") as f:
        json.dump(mk, f, separators=(",", ":"), ensure_ascii=False)
    build.write_market_top(out)
    # pagina della carta (h/): solo il valore dell'ultimo giorno; l'archivio a/ resta quello della sera
    shards = {}
    for cid in changed:
        shards.setdefault(build.shard_of(cid), []).append(cid)
    for sh, cids in shards.items():
        p = os.path.join(out, "h", f"{sh}.json")
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
        for cid in cids:
            rec = data.get(cid)
            if rec is None:
                continue
            new, bid = changed[cid]
            for k, nk in (("x", "x"), ("y", "y"), ("m", "xm"), ("n", "ym")):
                set_last(rec, k, new[nk])
            rec["ctn"] = [new["xn"] or None, new["yn"] or None, bid]
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f, separators=(",", ":"), ensure_ascii=False)
    # costo dei mazzi (Magic): la copia EX+ più economica per nome, se ora è più bassa o è la stessa carta
    np_ = os.path.join(out, "names.json")
    if g == "mtg" and changed and os.path.exists(np_):
        with open(np_, encoding="utf-8") as f:
            nm = json.load(f)
        names = {}
        for r in mk["cards"]:
            if str(r[0]) in changed:
                new, bid = changed[str(r[0])]
                vals = [x for x in (new["xm"] or new["x"], new["ym"] or new["y"]) if x]
                v = min(vals) if vals else None
                names.setdefault(r[ix["name"]], []).append((v, bid))
        for row in nm.get("cards", []):
            for v, bid in names.get(row[0], []):
                if v is not None and (row[6] is None or v < row[6] or row[7] == bid):
                    row[6], row[7] = v, bid
        with open(np_, "w", encoding="utf-8") as f:
            json.dump(nm, f, separators=(",", ":"), ensure_ascii=False)
    mp = os.path.join(out, "meta.json")
    if os.path.exists(mp):
        with open(mp, encoding="utf-8") as f:
            meta = json.load(f)
        meta["ctAt"] = now_iso
        with open(mp, "w", encoding="utf-8") as f:
            json.dump(meta, f)
    stats[g] = st
    print(f"{g}: " + ", ".join(f"{k} {v}" for k, v in st.items()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="cartella data/ copiata dal sito")
    ap.add_argument("--games", default=",".join(GAMES_ORDER))
    ap.add_argument("--budget", type=int, default=15 * 60, help="secondi massimi in tutto")
    a = ap.parse_args()
    token = os.environ.get("CARDTRADER_TOKEN", "").strip()
    if not token:
        sys.exit("Manca il token CARDTRADER_TOKEN")
    deadline, stats = time.time() + a.budget, {}
    for g in [x for x in a.games.split(",") if x]:
        try:
            refresh_game(g, a.data, token, deadline, stats)
        except Exception as e:   # un gioco che non va non ferma gli altri: restano i suoi dati della sera
            print(f"::warning::{g}: ricontrollo non riuscito ({type(e).__name__}: {e})")
    summ = os.environ.get("GITHUB_STEP_SUMMARY")
    if summ:
        with open(summ, "a", encoding="utf-8") as f:
            f.write("## Ricontrollo offerte CardTrader\n\n| Gioco | Controllate | Affari prima | Sparite | Nuove | Affari dopo | Errori |\n|---|---|---|---|---|---|---|\n")
            for g, s in stats.items():
                f.write(f"| {build.GAMES[g]['name']} | {s['controllate']} | {s['affari prima']} | {s['sparite']} | {s['nuove']} | {s['affari dopo']} | {s['errori']} |\n")
    if not stats:
        sys.exit("Nessun gioco ricontrollato: non pubblico.")


if __name__ == "__main__":
    main()
