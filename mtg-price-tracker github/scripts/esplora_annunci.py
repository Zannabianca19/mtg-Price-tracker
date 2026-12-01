"""Esplorazione: com'è fatto l'HTML delle pagine ufficiali di annunci (solo per capire come leggerle)."""
import re, urllib.request, html as H
UA = {"User-Agent": "Mozilla/5.0 (compatible; tcg-trend-news/1.0; +https://zannabianca19.github.io/mtg-Price-tracker/)", "Accept-Language": "en"}
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except Exception as e:
        return getattr(e, "code", "ERR"), str(e)
def text(h):
    h = re.sub(r"(?s)<(script|style)[^>]*>.*?</\1>", " ", h)
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", h))).strip()
for u in ["https://www.duelcommander.org/announcements/", "https://www.duelcommander.org/announcements/archives/",
          "https://magic.wizards.com/en/news/announcements", "https://magic.wizards.com/en/news/announcements/banned-and-restricted-november-30-2026"]:
    st, h = get(u)
    print("\n=====", u, st, len(h))
    links = sorted(set(re.findall(r'href="([^"]+)"', h)))
    print("LINK annunci:", [l for l in links if re.search(r"announce|banned|ban-|commander", l, re.I)][:40])
    t = text(h)
    for kw in ["November 30", "Next", "banned", "unban", "experimental", "Commander"]:
        i = t.find(kw)
        if i >= 0:
            print(f"--[{kw}]", t[max(0, i - 200): i + 600])
    m = re.search(r'<script[^>]+id="__NEXT_DATA__"[^>]*>(.{0,1500})', h, re.S)
    if m: print("NEXT_DATA:", m.group(1)[:1500])
    print("JSON-LD:", re.findall(r'application/ld\+json[^>]*>(.{0,600})', h, re.S)[:2])
