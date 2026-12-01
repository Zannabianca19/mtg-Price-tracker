"""Annunci ufficiali di ban e sblocchi, letti direttamente dalle fonti (prima che Scryfall aggiorni la legalità).

Fonti:
- Duel Commander: archivio degli annunci del comitato (duelcommander.org);
- Wizards of the Coast: annunci «Banned and Restricted» e annunci sul Commander (magic.wizards.com).

Scrive official.json:
  {"updated": "...", "sources": {"duel": {...}, "wotc": {...}},
   "items": [{"k", "src", "d", "title", "summary", "url", "next", "changes": [[tipo, formato, nome carta], ...]}]}
tipo: ban, unban, restrict, cmd (bandita come comandante).

Uso:
  annunci.py --prev URL_DATI --out FILE [--check FILE_PROBLEMI]   aggiorna il file
  annunci.py --prev URL_DATI --changed                            esce con 10 se ci sono annunci nuovi rispetto al sito
Le pagine si scaricano una volta per giro, con un User-Agent che dice chi siamo.
"""
import argparse, datetime as dt, html as H, json, re, sys, time, urllib.request

UA = {"User-Agent": "Mozilla/5.0 (compatible; TCG-Trend/1.0; +https://zannabianca19.github.io/mtg-Price-tracker/)",
      "Accept-Language": "en"}
DC_ARCH = "https://www.duelcommander.org/announcements/archives/"
DC_HOME = "https://www.duelcommander.org/announcements/"
WZ_LIST = "https://magic.wizards.com/en/news/announcements"
WZ_BASE = "https://magic.wizards.com"
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
WZ_FMT = {"Standard": "standard", "Pioneer": "pioneer", "Modern": "modern", "Legacy": "legacy", "Vintage": "vintage",
          "Pauper": "pauper", "Commander": "commander", "Alchemy": "alchemy", "Historic": "historic",
          "Timeless": "timeless", "Brawl": "brawl", "Competitive Brawl": "cbrawl"}
KEEP_DAYS = 120
PAPER = {"standard", "pioneer", "modern", "legacy", "vintage", "pauper", "commander"}   # i formati del sito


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


def text(h):
    h = re.sub(r"(?s)<(script|style|noscript)[^>]*>.*?</\1>", " ", h)
    t = re.sub(r"<[^>]+>", " ", h)
    for _ in range(4):                      # alcune pagine codificano gli apostrofi più volte (&amp;amp;#039;)
        u = H.unescape(t)
        if u == t:
            break
        t = u
    return re.sub(r"\s+", " ", t.replace("’", "'")).strip()


def iso(s):
    return dt.datetime.strptime(s.replace("  ", " "), "%B %d, %Y").date().isoformat()


class Names:
    """Riconosce i nomi delle carte dentro un testo libero (i più lunghi per primi, senza sovrapposizioni)."""

    def __init__(self, names):
        self.full = {}
        for n in names:
            for v in {n, n.split(" // ")[0]}:
                if len(v) >= 4:
                    self.full.setdefault(v.lower(), n)
        self.by_first = {}
        for low in self.full:
            self.by_first.setdefault(low.split(" ")[0].strip(",'"), []).append(low)
        for v in self.by_first.values():
            v.sort(key=len, reverse=True)

    def find(self, s):
        low, out, i = s.lower(), [], 0
        while i < len(low):
            if i == 0 or not low[i - 1].isalnum():
                w = re.match(r"[\w'-]+", low[i:])
                if w:
                    for cand in self.by_first.get(w.group(0).strip(",'"), []):
                        j = i + len(cand)
                        if low.startswith(cand, i) and (j >= len(low) or not low[j].isalnum()):
                            out.append(self.full[cand])
                            i = j
                            break
                    else:
                        i += 1
                    continue
            i += 1
        return list(dict.fromkeys(out))

    def fix(self, name, head=None):
        """Nome scritto dall'annuncio -> nome della carta (anche se il titolo del formato si è «attaccato» davanti)."""
        low = name.lower().strip()
        if low in self.full:
            return self.full[low]
        if head and f"{head.lower()} {low}" in self.full:
            return self.full[f"{head.lower()} {low}"]
        f = self.find(name)
        return f[0] if len(f) == 1 else name.strip()


def kind_of(sentence):
    s = sentence.lower()
    if "as commander" in s or "as a commander" in s:
        return "unban" if re.search(r"unban|no longer|removed from", s) else "cmd"
    if re.search(r"unbanned|returns|return on|legal again|no longer banned|removed from the ban", s):
        return "unban"
    if "restricted" in s:
        return "restrict"
    if "banned" in s or re.search(r"\bbans?\b", s):
        return "ban"
    return None


def duel(names, since):
    """Archivio del comitato: data, riassunto e, dal riassunto, le carte e cosa è successo a ciascuna."""
    t = text(get(DC_ARCH))
    rows = re.findall(rf"((?:{MONTHS}) \d{{1,2}}, \d{{4}}) (?:- )?Announcement/Update (.+?) Read full announcement", t)
    if not rows:
        raise RuntimeError("Duel Commander: la pagina degli annunci è cambiata, non trovo più l'elenco")
    nxt = None
    try:
        m = re.search(rf"Next (?:update|announcement)[^A-Z]*((?:{MONTHS}) \d{{1,2}}, \d{{4}})", get(DC_HOME))
        nxt = iso(m.group(1)) if m else None
    except Exception:
        pass
    items = []
    for d, summary in rows:
        day = iso(d)
        if day < since:
            continue
        summary = re.sub(r"(\s+(?:\d+ (?:Bans?|Unbans?|Restrictions?)|Rule Change))+\s*$", "", summary).strip()
        changes = []
        for sent in re.split(r"(?<=[a-z0-9)])\.\s+", summary):
            k = kind_of(sent)
            if k:
                changes += [[k, "duel", n] for n in names.find(sent)]
        y, mo, dd = day.split("-")
        items.append({"k": f"dc-{day}", "src": "Duel Commander", "f": "duel", "d": day,
                      "title": f"Duel Commander, annuncio del {day}", "summary": summary,
                      "url": f"https://www.duelcommander.org/announcements/{y}/{mo}/{dd}/", "changes": changes})
    if items and nxt:
        items[0]["next"] = nxt
    return items, {"latest": rows[0][0], "next": nxt}


def wotc_page(url, names):
    t = text(get(url))
    title = re.search(r"((?:Banned and Restricted Announcement|[^.]{0,80}Commander[^.]{0,80}) – (?:%s) \d{1,2}, \d{4})" % MONTHS, t)
    day = None
    md = re.search(r"(january|february|march|april|may|june|july|august|september|october|november|december)-(\d{1,2})-(\d{4})", url)
    if md:
        day = dt.date(int(md.group(3)), MONTHS.lower().split("|").index(md.group(1)) + 1, int(md.group(2))).isoformat()
    a = re.search(r"\bStandard (?=No changes|[A-Z0-9])", t)
    b = t.find("Changes effective")
    seg = t[a.start(): b if b > a.start() else a.start() + 6000] if a else t[:8000]
    heads = sorted(WZ_FMT, key=len, reverse=True)
    # il titolo del formato viene sempre dopo la fine di una frase o dopo «No changes» (non dentro un nome: «Minsc & Boo, Timeless Heroes»)
    parts = re.split(r"(?:^|(?<=\. )|(?<=changes ))(%s) (?=No changes|[A-Z0-9\"'])" % "|".join(map(re.escape, heads)), seg)
    changes, head = [], None
    for p in parts:
        if p in WZ_FMT:
            head = p
            continue
        if not head:
            continue
        for name, verb in re.findall(r"([A-Z0-9\"'][^.]*?) (?:is|are) (banned as a commander|banned as commander|unbanned|banned|restricted|unrestricted)\.", p):
            k = {"banned as a commander": "cmd", "banned as commander": "cmd", "unbanned": "unban", "banned": "ban",
                 "restricted": "restrict", "unrestricted": "unban"}[verb]
            for n in re.split(r",\s*(?:and\s+)?|\s+and\s+", name) if " and " in name and name.lower() not in names.full else [name]:
                if WZ_FMT[head] in PAPER:
                    changes.append([k, WZ_FMT[head], names.fix(n, head)])
    nxt = re.search(r"Next announcement ?: ?([A-Z][a-z]+ (?:\d{1,2}, )?\d{4})", t)
    return {"k": "wz-" + url.rstrip("/").rsplit("/", 1)[-1], "src": "Wizards of the Coast", "d": day,
            "title": title.group(1) if title else url.rsplit("/", 1)[-1].replace("-", " ").capitalize(),
            "summary": "", "url": url, "changes": changes, "next": nxt.group(1) if nxt else None}


def wotc(names, since, known):
    h = get(WZ_LIST)
    links = list(dict.fromkeys(re.findall(r'href="(/en/news/announcements/[a-z0-9-]+)"', h)))
    want = [l for l in links if l.split("/")[-1].startswith("banned-and-restricted")
            or ("commander" in l and re.search(r"ban|unban|banned", l))]
    if not want and "banned-and-restricted" not in h:
        raise RuntimeError("Wizards: la pagina degli annunci è cambiata, non trovo più gli annunci sui ban")
    items = []
    for l in want[:4]:
        url = WZ_BASE + l
        key = "wz-" + l.rsplit("/", 1)[-1]
        if key in known:            # già letto in un giro precedente: non lo riscarico
            items.append(known[key])
            continue
        it = wotc_page(url, names)
        if it["d"] and it["d"] < since:
            continue
        items.append(it)
        time.sleep(1)
    return items, {"links": len(want)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prev", required=True)
    ap.add_argument("--out")
    ap.add_argument("--check")
    ap.add_argument("--changed", action="store_true")
    a = ap.parse_args()
    prev = {}
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{a.prev}/mtg/official.json?v={int(time.time())}", headers=UA), timeout=60) as r:
            prev = json.loads(r.read())
    except Exception:
        pass
    known = {i["k"]: i for i in prev.get("items", [])}
    with urllib.request.urlopen(urllib.request.Request(f"{a.prev}/mtg/names.json?v={int(time.time())}", headers=UA), timeout=90) as r:
        names = Names([c[0] for c in json.loads(r.read())["cards"]])
    since = (dt.date.today() - dt.timedelta(days=KEEP_DAYS)).isoformat()
    items, sources, problems = [], {}, []
    for key, fn in (("duel", lambda: duel(names, since)), ("wotc", lambda: wotc(names, since, known))):
        try:
            its, info = fn()
            items += its
            sources[key] = {"ok": True, **info}
        except Exception as e:
            problems.append(f"annunci ufficiali, {key}: {e}")
            sources[key] = {"ok": False, "error": str(e)[:200]}
            items += [i for i in known.values() if (i["src"] == "Duel Commander") == (key == "duel")]   # tiene quelli di prima
    items = sorted({i["k"]: i for i in items}.values(), key=lambda i: i.get("d") or "", reverse=True)
    for i in items:
        i["first"] = (known.get(i["k"]) or {}).get("first") or dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
    out = {"updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "sources": sources, "items": items}
    new = [i for i in items if i["k"] not in known or i["changes"] != known[i["k"]].get("changes")]
    for i in items:
        print(f"{i['d']} {i['src']}: {len(i['changes'])} cambi {'(NUOVO)' if i in new else ''}")
        for c in i["changes"][:12]:
            print("   ", c)
    for p in problems:
        print("::warning::" + p)
    if a.check and problems:
        with open(a.check, "a") as f:
            f.write("\n".join(problems) + "\n")
    if a.out:
        with open(a.out, "w") as f:
            json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    if a.changed:
        print("annunci nuovi:", len(new))
        sys.exit(10 if new else 0)


if __name__ == "__main__":
    main()
