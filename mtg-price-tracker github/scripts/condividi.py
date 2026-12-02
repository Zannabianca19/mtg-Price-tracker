"""Pagine leggere per condividere un link con l'anteprima giusta (WhatsApp, Telegram, Facebook...).

Le app leggono solo l'HTML, senza JavaScript, e ignorano la parte dopo il #: per questo ogni carta da condividere ha una
paginetta sua con titolo, prezzo e immagine della carta, che porta subito alla pagina della carta sul sito.
- c/<gioco>/<id>.html per le carte della vetrina (market-top.json: le più mosse, gli affari e le più care);
- g/<gioco>.html per ogni gioco, con l'immagine a tema.
Uso: condividi.py CARTELLA_DEL_SITO
"""
import html, json, os, sys

SITE = "https://zannabianca19.github.io/mtg-Price-tracker/"
GAMES = {"mtg": "Magic: The Gathering", "pk": "Pokémon", "yg": "Yu-Gi-Oh!", "op": "One Piece", "lo": "Lorcana",
         "rb": "Riftbound", "fb": "Flesh and Blood", "dg": "Digimon"}


def page(title, desc, image, target, canon):
    e = lambda s: html.escape(str(s), quote=True)
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>{e(title)}</title><meta name="robots" content="noindex">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="{e(desc)}">
<meta property="og:type" content="website"><meta property="og:site_name" content="TCG Trend">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:image" content="{e(image)}"><meta property="og:url" content="{e(canon)}">
<meta name="twitter:card" content="summary_large_image">
<meta http-equiv="refresh" content="0;url={e(target)}">
<link rel="canonical" href="{e(canon)}">
</head><body style="font-family:system-ui;background:#0f3046;color:#fff;display:grid;place-items:center;height:100vh;margin:0">
<a href="{e(target)}" style="color:#f8cf45">{e(title)}</a>
<script>location.replace({json.dumps(target)})</script></body></html>"""


def eur(c):
    return "€" + f"{c / 100:,.2f}"


def main():
    root = sys.argv[1]
    n = 0
    for g, name in GAMES.items():
        os.makedirs(os.path.join(root, "g"), exist_ok=True)
        with open(os.path.join(root, "g", g + ".html"), "w", encoding="utf-8") as f:
            f.write(page(f"What every {name} card is worth today · TCG Trend",
                         f"Daily {name} card prices from Cardmarket and CardTrader: trends, deals in Excellent condition, "
                         "your collection's value and price alerts. Free, no account.",
                         f"{SITE}img/og/{g}.jpg", f"../?g={g}", f"{SITE}g/{g}.html"))
        p = os.path.join(root, "data", g, "market-top.json")
        if not os.path.exists(p):
            continue
        mk = json.load(open(p, encoding="utf-8"))
        pre = mk.get("imgPrefix") or ""
        os.makedirs(os.path.join(root, "c", g), exist_ok=True)
        for r in mk.get("cards") or []:
            cid = str(r[0])
            if cid.startswith("cm-") or not r[6] and not r[10]:
                continue
            foil = not r[6] and r[10]
            price = r[10] if foil else r[6]
            if len(cid) == 36 and cid.count("-") == 4:
                img = f"https://cards.scryfall.io/large/front/{cid[0]}/{cid[1]}/{cid}.jpg"
            elif len(r) > 33 and r[33] and "/fallbacks/" not in str(r[33]):
                img = r[33] if str(r[33]).startswith("http") else pre + r[33]
            else:
                img = f"{SITE}img/og/{g}.jpg"
            b7 = r[12] if foil else r[8]
            ch = f" ({(price - b7) / b7 * 100:+.1f}% in 7 days)" if b7 else ""
            ex = r[26] if foil else r[22]
            desc = (f"{r[1]} ({r[2]}) · Cardmarket trend {eur(price)}{ch}"
                    + (f" · EX+ on CardTrader from {eur(ex)}" if ex else "") + " · TCG Trend, daily card prices")
            target = f"../../?g={g}#carta={cid}" + ("|f" if foil else "")
            with open(os.path.join(root, "c", g, cid + ".html"), "w", encoding="utf-8") as f:
                f.write(page(f"{r[1]} · {eur(price)} on Cardmarket", desc, img, target, f"{SITE}c/{g}/{cid}.html"))
            n += 1
    print(f"Pagine da condividere: {n} carte e {len(GAMES)} giochi.")


if __name__ == "__main__":
    main()
