"""Struttura delle pagine ufficiali di ban/restrizioni (solo lettura): stampa i pezzi di HTML/testo che servono ai parser."""
import re, urllib.request, html

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def get(u):
    req = urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode("utf-8", "replace")


def text(t):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " | ", re.sub(r"(?s)<(script|style)[^>]*>.*?</\1>", " ", t))))


def show(k, u, start=None, n=2500, raw=False):
    try:
        t = get(u)
    except Exception as e:
        print(f"== {k}: ERRORE {e}"); return
    s = t if raw else text(t)
    i = s.find(start) if start else 0
    print(f"== {k} ({len(t)} byte), da «{start}» a {i}:")
    print(s[max(0, i): i + n])
    print()


show("yg-db-html", "https://www.db.yugioh-card.com/yugiohdb/forbidden_limited.action?request_locale=en", 'id="list_forbidden"', 3000, raw=True)
show("yg-db-txt", "https://www.db.yugioh-card.com/yugiohdb/forbidden_limited.action?request_locale=en", "Forbidden List", 1500)
show("op-rule", "https://en.onepiece-cardgame.com/rules/restriction.html", "Banned/Restricted Cards effective", 3000)
show("op-rule-html", "https://en.onepiece-cardgame.com/rules/restriction.html", "Banned Cards", 2500, raw=True)
show("dg", "https://en.digimoncard.com/rule/restriction_card", "Full List", 3500)
show("lo-news-html", "https://www.disneylorcana.com/en-GB/news", "Bans a Card", 1500, raw=True)
show("lo-news", "https://www.disneylorcana.com/en-GB/news", "News", 2500)
show("rb-art", "https://riftbound.leagueoflegends.com/en-us/news/announcements/radiance-ban-list-updates-effective-november-23-2026", "Eight cards", 2500)
show("pk", "https://www.pokemon.com/us/play-pokemon/about/pokemon-tcg-banned-card-list", "Pokémon TCG Banned Card List", 4000)
for u in ("https://fabtcg.com/feed/", "https://legacy.fabtcg.com/en/resources/rules-and-policy-center/banned-restricted-list/",
          "https://fabtcg.com/en/resources/rules-and-policy-center/", "https://fabrary.net/", "https://www.fabtcg.com/"):
    show("fb " + u, u, "Banned", 600)
