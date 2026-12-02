"""Notizie ufficiali di ban e restrizioni per i giochi diversi da Magic, lette dai siti ufficiali.

Fonti (una per gioco):
- Pokémon: lista delle carte bandite (pokemon.com);
- Yu-Gi-Oh!: Forbidden & Limited List del database ufficiale Konami;
- One Piece: lista Banned/Restricted di Bandai (en.onepiece-cardgame.com);
- Digimon: annunci Banned/Restricted di Bandai (en.digimoncard.com);
- Lorcana: notizie ufficiali di Ravensburger (disneylorcana.com), solo quelle sui ban;
- Riftbound: annunci ufficiali di Riot (riftbound.leagueoflegends.com), solo quelli sui ban.
Flesh and Blood non c'è: il sito ufficiale blocca la lettura automatica.

Scrive data/<gioco>/official.json, con lo stesso formato di Magic:
  {"updated", "game", "sources": [{"name", "url"}], "current": {formato: {tipo: [carte]}},
   "items": [{"k", "src", "d", "title", "summary", "url", "changes": [[tipo, formato, carta], ...]}]}
tipo: ban, unban, restrict (1 copia), semi (2 copie, Yu-Gi-Oh!), pair (coppia vietata).
Le novità vengono dall'annuncio ufficiale quando la pagina lo descrive; altrimenti dal confronto tra la lista di oggi
e quella pubblicata l'ultima volta.

Uso:
  notizie.py --game GIOCO --prev URL_DATI --out FILE     aggiorna il file di un gioco
  notizie.py --prev URL_DATI --changed                   esce con 10 se un gioco ha novità rispetto al sito
"""
import argparse, datetime as dt, html as H, json, re, sys, time, urllib.request

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36 "
                    "TCG-Trend/1.0 (+https://zannabianca19.github.io/mtg-Price-tracker/)", "Accept-Language": "en"}
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
GAMES = ("pk", "yg", "op", "dg", "lo", "rb")
KEEP = 25


def get(url, tries=3):
    err = None
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            err = e
            time.sleep(3 * (k + 1))
    raise RuntimeError(f"{url.split('?')[0]} non risponde ({err})")


def tokens(h):
    """Il testo della pagina diviso nei suoi pezzi (un elemento HTML = un pezzo), senza i vuoti."""
    h = re.sub(r"(?s)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", h)
    t = re.sub(r"<[^>]+>", "\n", h)
    for _ in range(3):
        u = H.unescape(t)
        if u == t:
            break
        t = u
    return [x for x in (re.sub(r"\s+", " ", s).strip() for s in t.replace("’", "'").split("\n")) if x]


def iso(s):
    s = re.sub(r"\s+", " ", s.strip())
    for f in ("%B %d, %Y", "%b %d, %Y", "%m/%d/%Y"):
        try:
            return dt.datetime.strptime(s, f).date().isoformat()
        except ValueError:
            pass
    return None


def today():
    return dt.datetime.now(dt.timezone.utc).date().isoformat()


CODE = re.compile(r"^([A-Z]{1,4}\d{0,2}-\d{3}[A-Za-z]?)\s+(.+)$")


# ---------------------------------------------------------------- Pokémon
def pokemon():
    url = "https://www.pokemon.com/us/play-pokemon/about/pokemon-tcg-banned-card-list"
    tk = tokens(get(url))
    cur, fmt = {}, None
    for i, x in enumerate(tk):
        if x in ("Standard", "Expanded", "Unlimited") and fmt != "end":
            fmt = x
            cur.setdefault(fmt, {"ban": []})
            continue
        if x.startswith("Back to Top"):
            fmt = "end"
        if fmt in ("Standard", "Expanded", "Unlimited") and i + 1 < len(tk) and tk[i + 1] == "(" and not x.startswith(","):
            name = x
            if i > 0 and tk[i - 1] in ("EX", "GX", "V") and False:
                name = x
            if name not in cur[fmt]["ban"]:
                cur[fmt]["ban"].append(name)
    cur = {f: v for f, v in cur.items() if v["ban"]}
    if not cur:
        raise RuntimeError("Pokémon: nessuna carta letta dalla lista (pagina cambiata?)")
    return {"sources": [{"name": "Pokémon TCG Banned Card List", "url": url}], "current": cur, "items": [],
            "url": url, "src": "The Pokémon Company"}


# ---------------------------------------------------------------- Yu-Gi-Oh!
YG_KIND = {"Forbidden": "ban", "Limited": "restrict", "Semi-Limited": "semi", "Unlimited": "unban"}


def yugioh():
    url = "https://www.db.yugioh-card.com/yugiohdb/forbidden_limited.action?request_locale=en"
    h = get(url)
    secs = [(m.group(1), m.start()) for m in re.finditer(r'id="(list_[a-z_]+)"', h)]
    cur = {"Advanced": {"ban": [], "restrict": [], "semi": []}}
    changes = []
    when = None
    m = re.search(r"Status Updated\s*(\d{1,2}/\d{1,2}/\d{4})", h)
    if m:
        when = iso(m.group(1))
    for n, (sid, pos) in enumerate(secs):
        end = secs[n + 1][1] if n + 1 < len(secs) else len(h)
        body = h[pos:end]
        rows = re.split(r'class="t_row', body)[1:]
        for r in rows:
            nm = re.search(r'<span class="name">(.*?)</span>', r, re.S)
            if not nm:
                continue
            name = H.unescape(re.sub(r"\s+", " ", nm.group(1))).strip()
            st = re.search(r'class="lr_icon[^"]*">\s*<p>(.*?)</p>', r, re.S)
            st = H.unescape(st.group(1)).strip() if st else ""
            key = {"list_forbidden": "ban", "list_limited": "restrict", "list_semi_limited": "semi"}.get(sid)
            if key and name not in cur["Advanced"][key]:
                cur["Advanced"][key].append(name)
            if sid not in ("list_forbidden", "list_limited", "list_semi_limited") and st:
                # "Newly Forbidden", "Limited -> Forbidden", "No Longer on the List"...
                to = st.split("->")[-1].strip().replace("Newly ", "")
                kind = YG_KIND.get(to, "unban" if "No Longer" in st or "Unlimited" in st else None)
                if kind and [kind, "Advanced", name] not in changes:
                    changes.append([kind, "Advanced", name])
    if not any(cur["Advanced"].values()):
        raise RuntimeError("Yu-Gi-Oh!: lista vuota (pagina cambiata?)")
    items = []
    if changes and when:
        items.append({"k": "yg-" + when, "src": "Konami", "d": when, "title": "Forbidden & Limited List",
                      "summary": "", "url": "https://www.yugioh-card.com/eu/play/forbidden-and-limited-list/", "changes": changes})
    return {"sources": [{"name": "Konami · Forbidden & Limited List", "url": "https://www.yugioh-card.com/eu/play/forbidden-and-limited-list/"}],
            "current": cur, "items": items, "url": url, "src": "Konami"}


# ---------------------------------------------------------------- One Piece
OP_HEAD = {"Banned Cards": "ban", "Restricted Cards": "restrict", "Banned Pair Cards": "pair",
           "Unbanned": "unban", "Unrestricted": "unban", "Removed": "unban"}


def op_parse(tk):
    out, kind = [], None
    for x in tk:
        for hd, k in OP_HEAD.items():
            if x.startswith(hd):
                kind = k
        if re.match(r"(?i)^cards? (to be )?removed", x) or "no longer" in x.lower():
            kind = "unban"
        m = CODE.match(x.lstrip("・ "))
        if m and kind:
            nm = f"{m.group(2)} ({m.group(1)})"
            if [kind, nm] not in out:
                out.append([kind, nm])
    return out


def onepiece():
    url = "https://en.onepiece-cardgame.com/rules/restriction.html"
    h = get(url)
    tk = tokens(h)
    j = next((i for i, x in enumerate(tk) if x.startswith("Cards with Active Restrictions")), None)
    if j is None:
        raise RuntimeError("One Piece: sezione «Cards with Active Restrictions» non trovata")
    k = next((i for i in range(j + 1, len(tk)) if tk[i].startswith("Banned/Restricted Cards effective")), len(tk))
    cur = {"Standard": {"ban": [], "restrict": [], "pair": []}}
    for kind, nm in op_parse(tk[j:k]):
        if kind in cur["Standard"] and nm not in cur["Standard"][kind]:
            cur["Standard"][kind].append(nm)
    items = []
    a = next((i for i, x in enumerate(tk) if x.startswith("Banned/Restricted Cards effective from")), None)
    if a is not None and a < j:
        when = iso(re.sub(r".*effective from\s*", "", tk[a]))
        ann = next((iso(x.split("Announced at")[-1]) for x in tk[a:a + 6] if "Announced at" in x), None)
        ch = [[kind, "Standard", nm] for kind, nm in op_parse(tk[a:j])]
        link = re.search(r'href="([^"]*news/restriction-[0-9]+\.html)"', h)
        if ch and (ann or when):
            items.append({"k": "op-" + (when or ann), "src": "Bandai", "d": ann or when,
                          "title": f"Banned/Restricted Cards effective from {tk[a].split('from')[-1].strip()}",
                          "summary": "", "url": H.unescape(link.group(1)) if link else url, "changes": ch, "next": None,
                          "eff": when})
    return {"sources": [{"name": "Bandai · Banned/Restricted Card List", "url": url}], "current": cur, "items": items,
            "url": url, "src": "Bandai"}


# ---------------------------------------------------------------- Digimon
def digimon():
    url = "https://en.digimoncard.com/rule/restriction_card"
    tk = tokens(get(url))
    items = []
    starts = [i for i, x in enumerate(tk) if x.startswith("Cards that will become banned or restricted cards from")]
    for n, a in enumerate(starts[:3]):
        b = starts[n + 1] if n + 1 < len(starts) else len(tk)
        when = iso(re.sub(r".*cards from\s*", "", tk[a]).rstrip("."))
        if not when:
            continue
        kind, ch = None, []
        for i in range(a, b):
            x = tk[i]
            if x.startswith("Banned cards") or x.startswith("Banned Cards"):
                kind = "ban"
            elif x.startswith("Restricted Cards") or x.startswith("Restricted cards"):
                kind = "restrict"
            elif x.startswith("Banned Pair"):
                kind = "pair"
            elif len(x) < 120 and re.search(r"(?i)removed from the (banned|restricted)|unrestricted|unbanned|no longer", x) and not x.endswith("."):
                kind = "unban"
            if re.match(r"^[A-Z]{1,4}\d{0,2}-\d{3}$", x) and i + 1 < b and kind:
                nm = f"{tk[i + 1]} ({x})"
                if [kind, "Standard", nm] not in ch:
                    ch.append([kind, "Standard", nm])
        if ch:
            items.append({"k": "dg-" + when, "src": "Bandai", "d": when, "eff": when,
                          "title": f"Banned and Restricted from {tk[a].split('from')[-1].strip().rstrip('.')}",
                          "summary": "", "url": url, "changes": ch})
    if not items:
        raise RuntimeError("Digimon: nessun annuncio letto (pagina cambiata?)")
    return {"sources": [{"name": "Bandai · Banned and Restricted Cards", "url": url}], "current": {}, "items": items,
            "url": url, "src": "Bandai"}


# ---------------------------------------------------------------- Lorcana e Riftbound: articoli sui ban + catalogo
def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[–—\-,:!'’.]", " ", s.lower())).strip()


def catalog_names(prev, g):
    try:
        c = json.loads(get(f"{prev}/{g}/catalog.json?v={int(time.time())}"))
        rows = c.get("cards") or c.get("rows") or []
        names = {re.sub(r"\s*\(.*\)$", "", r[1]).strip() for r in rows if len(r) > 1}
        return sorted((n for n in names if len(n) >= 6), key=len, reverse=True)
    except Exception as e:
        print("catalogo non letto:", e)
        return []


def find_names(text, names):
    t = " " + norm(text) + " "
    out = []
    for n in names:
        k = " " + norm(n) + " "
        if k in t and not any(k.strip() in norm(o) for o in out):
            out.append(n)
    return out


def lorcana(prev):
    idx = "https://www.disneylorcana.com/en-GB/news"
    h = get(idx)
    arts = []
    for m in re.finditer(r'<a class="link" href="([^"]+)"[^>]*>(.*?)</a>', h, re.S):
        title = " ".join(tokens(m.group(2)))
        if re.search(r"\b(ban|bans|banned|unban)\b", title, re.I) and m.group(1) not in [a[0] for a in arts]:
            arts.append((m.group(1), title))
    names = catalog_names(prev, "lo")
    items = []
    for u, title in arts[:4]:
        d = re.search(r"/news/(\d{4})/(\d{2})/", u)
        try:
            tk = tokens(get(u))
        except Exception as e:
            print("Lorcana, articolo non letto:", u, e)
            continue
        # solo il testo dell'articolo: dal titolo in poi (prima c'è il menu, con i nomi dei set)
        t0 = title[:40]
        pos = [i for i, x in enumerate(tk) if t0 and x.startswith(t0)]
        body = " ".join(tk[pos[-1] if pos else 0:])
        dm = re.search(rf"((?:{MONTHS}) \d{{1,2}}, \d{{4}})", body)
        when = iso(dm.group(1)) if dm else (f"{d.group(1)}-{d.group(2)}-01" if d else today())
        fmt = "Infinity" if "Infinity Constructed" in body and "Core Constructed" not in body[:3000] else "Core"
        kind = "unban" if re.search(r"(?i)unban", title) else "ban"
        # le carte nominate nelle frasi che parlano di ban, esclusi i nomi dei set
        sets = {norm(x) for x in ("Attack of the Vine", "Winterspell", "Fabled", "Archazia's Island", "Hyperia City",
                                   "Wilds Unknown", "Into the Inkdark", "Cosmic Quest", "Reign of Jafar", "Shimmering Skies")}
        sent = " ".join(x for x in re.split(r"(?<=[.!?])\s+", body[:8000]) if re.search(r"(?i)\bban", x))
        found = [n for n in find_names(sent, names) if norm(n) not in sets][:8]
        items.append({"k": "lo-" + re.sub(r"\W+", "-", u.rstrip("/").split("/")[-1])[:60], "src": "Ravensburger", "d": when,
                      "title": title[:140], "summary": "", "url": u, "changes": [[kind, fmt, n] for n in found]})
    return {"sources": [{"name": "Disney Lorcana · News", "url": idx}], "current": {}, "items": items, "url": idx,
            "src": "Ravensburger"}


def riftbound(prev):
    base = "https://riftbound.leagueoflegends.com"
    idx = base + "/en-us/news/"
    h = get(idx)
    links = []
    for m in re.finditer(r'href="(/en-us/news/[^"]*ban[^"]*)"', h, re.I):
        if m.group(1) not in links:
            links.append(m.group(1))
    items = []
    for path in links[:4]:
        u = base + path
        try:
            raw = get(u)
        except Exception as e:
            print("Riftbound, articolo non letto:", u, e)
            continue
        tk = tokens(raw)
        tm = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"', raw) or re.search(r"<title>(.*?)</title>", raw, re.S)
        title = H.unescape(re.sub(r"\s*\|.*$", "", tm.group(1))).strip() if tm else path.rstrip("/").split("/")[-1].replace("-", " ")
        body = " ".join(tk)
        em = re.search(rf"(?i)effective:?\s*((?:{MONTHS}) \d{{1,2}},? \d{{4}})", body)
        pm = re.search(r'"(?:datePublished|publishedAt|date)"\s*:\s*"(\d{4}-\d{2}-\d{2})', raw)
        when = pm.group(1) if pm else (iso(em.group(1).replace(",", "").replace(" 20", ", 20")) if em else today())
        # elenco: i pezzi brevi dopo «Cards» / «Battlefields» fino al primo paragrafo lungo
        ch, kind = [], ("unban" if re.search(r"(?i)unban", title) else "ban")
        for i, x in enumerate(tk):
            if x in ("Cards", "Battlefields"):
                for y in tk[i + 1:i + 30]:
                    if len(y) > 60 or y in ("Cards", "Battlefields"):
                        break
                    if [kind, "Standard", y] not in ch:
                        ch.append([kind, "Standard", y])
                if x == "Battlefields":
                    break
        if not ch:
            ch = [[kind, "Standard", n] for n in find_names(body[:5000], catalog_names(prev, "rb"))[:10]]
        items.append({"k": "rb-" + path.rstrip("/").split("/")[-1][:60], "src": "Riot Games", "d": when, "title": title[:140],
                      "summary": "", "url": u, "changes": ch})
    return {"sources": [{"name": "Riftbound · Announcements", "url": idx}], "current": {}, "items": items, "url": idx,
            "src": "Riot Games"}


# ---------------------------------------------------------------- unione con lo storico
def diff_current(old, new, src, url):
    """Novità ricavate confrontando la lista di oggi con quella pubblicata (per le fonti senza annuncio descritto)."""
    ch = []
    for fmt, kinds in new.items():
        o = old.get(fmt) or {}
        before = {n: k for k, l in o.items() for n in l}
        after = {n: k for k, l in kinds.items() for n in l}
        for n, k in after.items():
            if before.get(n) != k:
                ch.append([k, fmt, n])
        for n in before:
            if n not in after:
                ch.append(["unban", fmt, n])
    return ch


def build(g, prev):
    fn = {"pk": pokemon, "yg": yugioh, "op": onepiece, "dg": digimon}.get(g)
    res = fn() if fn else (lorcana(prev) if g == "lo" else riftbound(prev))
    old = {}
    try:
        old = json.loads(get(f"{prev}/{g}/official.json?v={int(time.time())}", tries=1))
    except Exception:
        pass
    items = {it["k"]: it for it in old.get("items", [])}
    for it in res["items"]:
        if it["k"] not in items:
            it["first"] = today()
            items[it["k"]] = it
        else:
            items[it["k"]].update({k: v for k, v in it.items() if k != "first"})
    # lista cambiata senza un annuncio già letto: novità ricavata dal confronto
    if old.get("current") and res["current"]:
        known = {(c[1], c[2], c[0]) for it in res["items"] for c in it["changes"]}
        ch = [c for c in diff_current(old["current"], res["current"], res["src"], res["url"]) if (c[1], c[2], c[0]) not in known]
        if ch:
            k = f"{g}-lista-{today()}"
            items[k] = {"k": k, "src": res["src"], "d": today(), "title": "Lista aggiornata", "summary": "",
                        "url": res["url"], "changes": ch, "first": today()}
    out = {"updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "game": g,
           "sources": res["sources"], "current": res["current"],
           "items": sorted(items.values(), key=lambda x: x.get("d") or "", reverse=True)[:KEEP]}
    return out, old


def sig(o):
    return json.dumps([sorted((it["k"], len(it.get("changes") or [])) for it in o.get("items", [])), o.get("current")], sort_keys=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prev", required=True)
    ap.add_argument("--game")
    ap.add_argument("--out")
    ap.add_argument("--changed", action="store_true")
    a = ap.parse_args()
    prev = a.prev.rstrip("/")
    if a.changed:
        new = False
        for g in GAMES:
            try:
                out, old = build(g, prev)
            except Exception as e:
                print(f"{g}: {e}")
                continue
            if sig(out) != sig(old):
                print(f"{g}: novità ({len(out['items'])} annunci)")
                new = True
        sys.exit(10 if new else 0)
    out, old = build(a.game, prev)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{a.game}: {len(out['items'])} annunci, lista attuale: "
          f"{ {fm: {k: len(v) for k, v in ks.items()} for fm, ks in out['current'].items()} }")
    for it in out["items"][:3]:
        print("  ", it["d"], it["title"][:70], "|", len(it["changes"]), "carte:", ", ".join(c[2] for c in it["changes"][:6]))


if __name__ == "__main__":
    main()
