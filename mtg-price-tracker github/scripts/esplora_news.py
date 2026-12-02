"""Prova di raggiungibilità delle fonti ufficiali di ban/restrizioni (solo lettura): stato, dimensione, inizio del testo."""
import re, urllib.request, html

URLS = {
    "yg-eu": "https://www.yugioh-card.com/eu/play/forbidden-and-limited-list/",
    "yg-db": "https://www.db.yugioh-card.com/yugiohdb/forbidden_limited.action?request_locale=en",
    "op-rule": "https://en.onepiece-cardgame.com/rules/restriction.html",
    "op-topics": "https://en.onepiece-cardgame.com/topics/",
    "lo-news": "https://www.disneylorcana.com/en-GB/news",
    "fb-wp": "https://fabtcg.com/wp-json/wp/v2/posts?search=banned&per_page=5&_fields=id,date,link,title",
    "fb-site": "https://fabtcg.com/",
    "dg-world": "https://world.digimoncard.com/rule/restriction_card",
    "dg-en": "https://en.digimoncard.com/rule/restriction_card",
    "rb-news": "https://riftbound.leagueoflegends.com/en-us/news/",
    "rb-play": "https://playriftbound.com/en-us/news/",
    "pk-ban": "https://www.pokemon.com/us/play-pokemon/about/pokemon-tcg-banned-card-list",
    "pk-news": "https://www.pokemon.com/us/pokemon-news",
}
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"

for k, u in URLS.items():
    try:
        req = urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "en"})
        with urllib.request.urlopen(req, timeout=40) as r:
            b = r.read()
            t = b.decode("utf-8", "replace")
            txt = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<(script|style)[^>]*>.*?</\1>", " ", t))))
            print(f"== {k}: {r.status} {len(b)} byte")
            for kw in ("ban", "Ban", "Forbidden", "Restricted", "restricted", "Effective", "effective"):
                for m in list(re.finditer(kw, txt))[:2]:
                    print("   …" + txt[max(0, m.start() - 120): m.start() + 200])
                if kw in txt:
                    break
            if "fb-wp" in k:
                print(t[:1500])
            links = sorted(set(re.findall(r'href="([^"]*(?:ban|restrict|forbid|limited)[^"]*)"', t, re.I)))[:15]
            print("   link:", links)
    except Exception as e:
        print(f"== {k}: ERRORE {e}")
