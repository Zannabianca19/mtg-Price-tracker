"""Bot Telegram di TCGFork: avvisa quando una carta della lista scende sotto il prezzo obiettivo.

Come funziona:
  1. sul sito, «Avvisi su Telegram» copia un messaggio «/lista ...» con le carte che hanno un prezzo obiettivo;
  2. l'utente lo incolla nella chat del bot; questo script (lanciato ogni ora da GitHub Actions) legge i messaggi
     nuovi, si salva la lista e risponde;
  3. a ogni giro confronta le liste con i prezzi pubblicati sul sito e manda un avviso, una volta per carta e per
     giorno di prezzi.

Lo stato (chat e liste) sta in un file cifrato con una chiave ricavata da TELEGRAM_TOKEN, così il repository
pubblico non mostra chi usa il bot né cosa segue.

Uso: python telegram_bot.py --state stato.bin --data https://.../data --site https://.../
Variabili: TELEGRAM_TOKEN (obbligatoria), TG_API (solo per le prove, sostituisce https://api.telegram.org).
"""
import argparse, base64, datetime, hashlib, html, json, os, sys, time, urllib.error, urllib.parse, urllib.request, zlib

from zoneinfo import ZoneInfo

from cryptography.fernet import Fernet, InvalidToken

GAMES = {"mtg": "Magic", "op": "One Piece", "pk": "Pokémon", "yg": "Yu-Gi-Oh!", "lo": "Lorcana", "rb": "Riftbound", "fb": "Flesh and Blood", "dg": "Digimon"}
MAX_CARDS = 300          # carte seguite per chat
MAX_CHATS = 500
UUID_LEN = 36

TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
API = os.environ.get("TG_API", "https://api.telegram.org").rstrip("/")


# ---------- Telegram ----------
def tg(method, **params):
    data = json.dumps(params).encode()
    req = urllib.request.Request(f"{API}/bot{TOKEN}/{method}", data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read())
        except Exception:
            return {"ok": False, "error_code": e.code, "description": str(e)}


def send(chat, text, **kw):
    r = tg("sendMessage", chat_id=chat, text=text, parse_mode="HTML", disable_web_page_preview=True, **kw)
    if not r.get("ok") and r.get("error_code") == 429:     # troppi messaggi: aspetta quanto chiede e riprova una volta
        time.sleep(min(30, (r.get("parameters") or {}).get("retry_after", 5)))
        r = tg("sendMessage", chat_id=chat, text=text, parse_mode="HTML", disable_web_page_preview=True, **kw)
    return r


# ---------- stato cifrato ----------
def fernet():
    key = hashlib.sha256(("tcg-trend-stato|" + TOKEN).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def load_state(path):
    st = {"offset": 0, "chats": {}}
    if os.path.exists(path) and os.path.getsize(path):
        try:
            st.update(json.loads(fernet().decrypt(open(path, "rb").read())))
        except (InvalidToken, ValueError):
            print("::warning::stato del bot illeggibile (token cambiato?): riparto da zero")
    return st


def save_state(path, st):
    with open(path, "wb") as f:
        f.write(fernet().encrypt(json.dumps(st, separators=(",", ":")).encode()))


# ---------- lista mandata dal sito ----------
def decode_list(text):
    """Accetta «/lista XXXX» (pulsante Avvisi su Telegram) o un link «...#lista=XXXX» (pulsante Manda al telefono)."""
    tok = None
    for part in text.replace("\n", " ").split():
        if "#lista=" in part:
            tok = part.split("#lista=", 1)[1]
        elif tok is None and len(part) > 20 and all(c.isalnum() or c in "-_" for c in part):
            tok = part
    if not tok:
        return None
    tok = "".join(c for c in tok if c.isalnum() or c in "-_")
    try:
        raw = base64.urlsafe_b64decode(tok + "=" * (-len(tok) % 4))
        j = json.loads(zlib.decompress(raw, -15))
    except Exception:
        return None
    if not isinstance(j, dict) or not isinstance(j.get("cards"), list):
        return None
    out, seen = [], set()
    for c in j["cards"]:
        if not isinstance(c, dict):
            continue
        try:
            t = float(c.get("target") or 0)
        except (TypeError, ValueError):
            t = 0
        g = c.get("game") or "mtg"
        cid = str(c.get("id") or "")[:80]
        if t <= 0 or g not in GAMES or not cid:
            continue
        k = (g, cid, bool(c.get("foil")))
        if k in seen:
            continue
        seen.add(k)
        out.append({"g": g, "id": cid, "f": 1 if c.get("foil") else 0, "t": round(t, 2), "n": str(c.get("name") or cid)[:80]})
    return out[:MAX_CARDS]


# ---------- prezzi pubblicati dal sito ----------
class Prices:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.meta, self.shards = {}, {}

    def _get(self, path):
        if self.base.startswith("http"):
            # ?v=: niente copia vecchia dalla cache di GitHub Pages (il bot parte subito dopo una pubblicazione)
            with urllib.request.urlopen(f"{self.base}/{path}?v={int(time.time())}", timeout=60) as r:
                return json.loads(r.read())
        with open(os.path.join(self.base, path)) as f:
            return json.load(f)

    def updated(self, g):
        if g not in self.meta:
            try:
                self.meta[g] = self._get(f"{g}/meta.json").get("updated")
            except Exception:
                self.meta[g] = None
        return self.meta[g]

    @staticmethod
    def shard_key(cid):
        if len(cid) == UUID_LEN and cid.count("-") == 4:
            return cid[:2]
        d = ""
        for ch in reversed(cid):
            if not ch.isdigit():
                break
            d = ch + d
        return format(int(d) % 256, "02x") if d else None

    def card(self, g, cid):
        sh = self.shard_key(cid)
        if not sh:
            return None
        k = (g, sh)
        if k not in self.shards:
            try:
                self.shards[k] = self._get(f"{g}/h/{sh}.json")
            except Exception:
                self.shards[k] = {}
        return self.shards[k].get(cid)


def last_of(s):
    if not s:
        return None
    v = s.split(",")[-1]
    return int(v) / 100 if v not in ("", None) else None


def price_of(rec, foil):
    """Stesso criterio del sito: il più alto tra la tendenza Cardmarket e il prezzo più basso in vendita."""
    trend = last_of(rec.get("f" if foil else "e"))
    if trend is None:
        return None, None
    lo = (rec.get("lo") or [None, None])
    lo = lo[1 if foil else 0] if len(lo) > (1 if foil else 0) else None
    ref = max(trend, (lo or 0) / 100)
    ex = last_of(rec.get("y" if foil else "x"))
    return ref, ex


def eur(v):
    return f"{v:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


# ---------- messaggi ----------
def welcome(site):
    return ("Ciao! Sono il bot di <b>TCGFork</b>. Ti scrivo quando una carta della tua lista scende sotto il "
            "prezzo obiettivo che hai scelto.\n\n"
            "<b>Come iniziare</b>\n"
            f"1. Apri {html.escape(site)} e vai in «La tua lista».\n"
            "2. Metti un prezzo obiettivo alle carte che vuoi comprare (colonna Obiettivo).\n"
            "3. Premi «Avvisi su Telegram»: il messaggio da mandarmi viene copiato.\n"
            "4. Incollalo qui e invialo.\n\n"
            "Comandi: /lista mostra cosa seguo · /stop smetto di scriverti.\n"
            "Ti avviso in due casi: quando il prezzo di Cardmarket scende sotto l'obiettivo (lo controllo la sera, dopo "
            "l'aggiornamento dei prezzi) e quando su CardTrader compare una copia EX+ sotto l'obiettivo (lo controllo ogni ora, dalle 6 a mezzanotte).")


def card_link(site, c):
    frag = "#carta=" + urllib.parse.quote(c["id"] + ("|f" if c["f"] else ""), safe="")
    return f"{site}?g={c['g']}{frag}"


def card_label(c):
    return html.escape(c["n"]) + ((" (foil)" if c["g"] in ("mtg", "lo", "rb", "fb") else " (JP)" if c["g"] in ("op", "dg") else " (IT)") if c["f"] else "") + ("" if c["g"] == "mtg" else f" · {GAMES[c['g']]}")


def describe(cards):
    if not cards:
        return "Non seguo nessuna carta. Dal sito premi «Avvisi su Telegram» e incolla qui il messaggio."
    rows = [f"• {card_label(c)}: sotto {eur(c['t'])}" for c in cards[:40]]
    more = f"\n… e altre {len(cards) - 40}" if len(cards) > 40 else ""
    return f"Seguo <b>{len(cards)}</b> carte:\n" + "\n".join(rows) + more


# ---------- giro ----------
def handle_updates(st, site):
    r = tg("getUpdates", offset=st.get("offset", 0), timeout=0, allowed_updates=["message"])
    if not r.get("ok"):
        raise SystemExit(f"Telegram non risponde: {r.get('description')}")
    for u in r.get("result", []):
        st["offset"] = u["update_id"] + 1
        m = u.get("message") or {}
        chat = (m.get("chat") or {}).get("id")
        text = (m.get("text") or "").strip()
        if not chat or not text or (m.get("chat") or {}).get("type") != "private":
            continue
        key = str(chat)
        cmd = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""
        arg = text.split()[1].lower() if len(text.split()) > 1 else ""
        if cmd == "/start" and arg == "occasioni":     # link «Attiva su Telegram» della pagina personale
            cmd, arg = "/occasioni", ""
        if cmd == "/occasioni":
            occasioni_cmd(st, key, chat, arg, site)
        elif cmd == "/stop":
            st["chats"].pop(key, None)
            send(chat, "Fatto: non ti scrivo più e ho dimenticato la tua lista. Per ricominciare, rimandami il messaggio dal sito.")
        elif cmd in ("/start", "/aiuto", "/help"):
            send(chat, welcome(site))
        elif cmd == "/lista" and len(text.split()) == 1:
            send(chat, describe((st["chats"].get(key) or {}).get("cards", [])))
        else:
            cards = decode_list(text)
            if cards is None:
                send(chat, "Non ho capito. Mandami il messaggio copiato dal sito con «Avvisi su Telegram», oppure /aiuto.")
            elif not cards:
                send(chat, "Nella lista che mi hai mandato nessuna carta ha un prezzo obiettivo. Mettilo nella colonna "
                           "Obiettivo della tua lista sul sito, poi premi di nuovo «Avvisi su Telegram».")
            elif key not in st["chats"] and len(st["chats"]) >= MAX_CHATS:
                send(chat, "Mi dispiace, per ora il bot è al completo.")
            else:
                old = st["chats"].get(key) or {}
                keep = {k: v for k, v in (old.get("sent") or {}).items()
                        if any(k == f"{c['g']}|{c['id']}|{c['f']}|{c['t']}" for c in cards)}
                ks = {f"{c['g']}|{c['id']}|{c['f']}|{c['t']}" for c in cards}
                keep_ct = {k: v for k, v in (old.get("ct") or {}).items() if k in ks}
                st["chats"][key] = {"cards": cards, "sent": keep, "ct": keep_ct, "since": time.strftime("%Y-%m-%d")}
                send(chat, "Lista ricevuta. " + describe(cards) +
                     "\n\nTi scrivo quando una scende sotto l'obiettivo. Per cambiarla, rimandami il messaggio dal sito.")


# ---------- occasioni CardTrader (pagina personale mie-occasioni.html, solo per il proprietario) ----------
OCC_PAGE = "mie-occasioni.html"
QUIET = (1, 6)    # ore italiane senza messaggi (dall'1 alle 6): le novità della notte arrivano insieme al mattino


def quiet_now():
    h = datetime.datetime.now(ZoneInfo("Europe/Rome")).hour
    a, b = QUIET
    return a <= h < b if a < b else (h >= a or h < b)


# il riepilogo delle occasioni arriva solo 3 volte al giorno: con il primo aggiornamento CardTrader dopo queste ore
# (ora italiana). I giri di ogni ora continuano ad aggiornare la pagina; le novità tra un messaggio e l'altro si
# accumulano e arrivano tutte insieme nel messaggio successivo.
OCC_ORE = (8, 13, 19)


def occ_slot():
    """Fascia attuale ('AAAA-MM-GG|ora'), o None prima del primo orario del giorno."""
    now = datetime.datetime.now(ZoneInfo("Europe/Rome"))
    ore = [o for o in OCC_ORE if now.hour >= o]
    return f"{now.date().isoformat()}|{ore[-1]}" if ore else None


def occasioni_cmd(st, key, chat, arg, site):
    """/occasioni attiva gli avvisi per la prima chat che lo chiede (il proprietario); /occasioni stop li spegne."""
    occ = st.get("occ") or {}
    owner = occ.get("chat")
    if owner and owner != key:
        send(chat, "Questa funzione è privata.")
        return
    if arg in ("stop", "off", "basta"):
        occ["on"] = False
        st["occ"] = occ
        send(chat, "Fatto: niente più avvisi sulle occasioni CardTrader. Per riattivarli scrivi /occasioni.")
        return
    first = not owner
    occ.update({"chat": key, "on": True})
    st["occ"] = occ
    send(chat, ("Attivato. " if first else "Già attivo. ") +
         "Ti scrivo 3 volte al giorno (verso le 8, le 13 e le 19) con le carte EX+ che lì costano meno che su Cardmarket "
         f"(prima quelle nuove o scese di prezzo).\nPagina: {html.escape(site + OCC_PAGE)}\nPer spegnere: /occasioni stop")


def notify_occasioni(st, base, site):
    """Un messaggio al proprietario per ogni nuovo aggiornamento di data/ct-occasioni.json."""
    occ = st.get("occ") or {}
    if not occ.get("chat") or not occ.get("on"):
        return 0
    try:
        if base.startswith("http"):
            with urllib.request.urlopen(f"{base.rstrip('/')}/ct-occasioni.json?v={int(time.time())}", timeout=60) as r:
                j = json.loads(r.read())
        else:
            with open(os.path.join(base, "ct-occasioni.json")) as f:
                j = json.load(f)
    except Exception as e:
        print(f"Occasioni non lette ({type(e).__name__})")
        return 0
    # un messaggio per ogni lettura nuova di CardTrader (ctAt), non per ogni ripubblicazione del sito: le ripubblicazioni
    # dopo una modifica rifanno il file con gli stessi dati. L'aggiornamento della sera conta come lettura a sé.
    at = (j.get("ctAt") or j.get("at") or "") + ("|sera" if j.get("sera") else "")
    if not at or occ.get("at") == at:
        return 0
    fx = {k: i for i, k in enumerate(j.get("fields") or [])}
    cards = j.get("cards") or []
    if not fx:
        occ["at"] = at
        return 0
    v = lambda x, k: x[fx[k]] if fx.get(k) is not None and fx[k] < len(x) else None
    kof = lambda x: f'{v(x, "g")}|{v(x, "id")}|{v(x, "foil")}'
    try:
        t = datetime.datetime.strptime(j.get("ctAt") or at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
        ora = t.astimezone(ZoneInfo("Europe/Rome")).strftime("%d/%m alle %H:%M")
        ora_sola = datetime.datetime.strptime(j.get("at"), "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=datetime.timezone.utc).astimezone(ZoneInfo("Europe/Rome")).strftime("%H:%M")
    except Exception:
        ora, ora_sola = "", ""
    sera = j.get("sera")
    if sera:   # aggiornamento completo della sera finito: prezzi Cardmarket nuovi e tutto CardTrader riletto
        try:
            giorno = datetime.date.fromisoformat(sera).strftime("%d/%m")
        except Exception:
            giorno = sera
        occ["sera_txt"] = (f"🌙 <b>Aggiornamento della sera finito</b>{' alle ' + ora_sola if ora_sola else ''}: "
                           f"prezzi Cardmarket del {giorno} e tutto CardTrader riletto.")
    slot = occ_slot()
    if quiet_now() or slot is None or occ.get("slot") == slot:
        # di notte e tra un orario e l'altro niente messaggi: mi segno le novità e le mando al prossimo orario
        pend = set(occ.get("pend") or [])
        pend.update(kof(x) for x in cards if v(x, "new"))
        occ["pend"] = sorted(pend)[:3000]
        if sera and quiet_now():
            occ["sera_txt"] = occ["sera_txt"].replace("finito</b> alle", "finito</b> stanotte alle")
        occ["at"] = at
        return 0
    pend = set(occ.get("pend") or [])
    sicure = [x for x in cards if not v(x, "dubbio")]   # nei messaggi solo occasioni senza dubbi sull'abbinamento
    new = [x for x in sicure if v(x, "new") or kof(x) in pend]
    new.sort(key=lambda x: -(v(x, "save") or 0))
    best = new or sorted(sicure, key=lambda x: -(v(x, "save") or 0))
    lines = []
    for x in best[:12]:
        g, foil = v(x, "g"), v(x, "foil")
        lab = html.escape(str(v(x, "name"))) + (" (foil)" if foil else "") + ("" if g == "mtg" else f" · {GAMES.get(g, g)}")
        lines.append(f'• <a href="https://www.cardtrader.com/cards/{int(v(x, "bp"))}">{lab}</a>: <b>{eur(v(x, "ct") / 100)}</b> '
                     f'(Cardmarket {eur(v(x, "cm") / 100)}, −{eur(v(x, "save") / 100)})')
    head = ((occ["sera_txt"] + "\n\n") if occ.get("sera_txt") else "") + (f"🟢 <b>Occasioni CardTrader</b>{' · ' + ora if ora else ''}\n"
            f"{len(cards)} carte EX+ più convenienti che su Cardmarket" +
            (f", <b>{len(new)} nuove o scese</b> dal messaggio precedente." if new else ", nessuna nuova dal messaggio precedente.") +
            ("\n\n" + ("Le migliori nuove:" if new else "Le migliori:") + "\n" + "\n".join(lines) if lines else ""))
    r = send(int(occ["chat"]), head + f'\n\n<a href="{html.escape(site + OCC_PAGE)}">Apri la pagina</a> · /occasioni stop per spegnere')
    if r.get("ok"):
        occ["at"] = at
        occ["slot"] = slot
        occ.pop("pend", None)
        occ.pop("sera_txt", None)
        return 1
    if r.get("error_code") in (400, 403):
        occ["on"] = False
    return 0


def ct_min(rec, foil):
    """Copia EX+ più economica su CardTrader adesso (euro), dall'ultimo ricontrollo delle offerte."""
    return last_of(rec.get("n" if foil else "m"))


def check_prices(st, prices, site):
    """Due avvisi con lo stesso prezzo obiettivo:
    - Cardmarket: una volta per carta e per giorno di prezzi (cambiano solo la sera);
    - CardTrader: quando compare una copia EX+ sotto l'obiettivo. Si ripete solo se ne compare una ancora più
      economica, e si riparte da capo quando il prezzo torna sopra l'obiettivo (le offerte si ricontrollano ogni ora)."""
    sent_n = 0
    for key, ch in list(st["chats"].items()):
        hits, ct_hits = [], []
        sent, ct_sent = ch.setdefault("sent", {}), ch.setdefault("ct", {})
        for c in ch.get("cards", []):
            day = prices.updated(c["g"])
            if not day:
                continue
            k = f"{c['g']}|{c['id']}|{c['f']}|{c['t']}"
            rec = prices.card(c["g"], c["id"])
            if not rec:
                continue
            ref, ex = price_of(rec, c["f"])
            if ref is not None and ref <= c["t"] and sent.get(k) != day:
                hits.append((c, ref, ex, k, day))
            m = ct_min(rec, c["f"])
            if m is None or m > c["t"]:
                ct_sent.pop(k, None)          # tornata sopra (o venduta): il prossimo calo si avvisa di nuovo
            elif ct_sent.get(k) is None or m < ct_sent[k]:
                ct_hits.append((c, m, ref, k))
        if not hits and not ct_hits:
            continue
        parts = []
        if hits:
            lines = []
            for c, ref, ex, _, _ in hits[:25]:
                extra = f" · EX+ su CardTrader {eur(ex)}" if ex is not None else ""
                lines.append(f'• <a href="{html.escape(card_link(site, c))}">{card_label(c)}</a>: <b>{eur(ref)}</b> '
                             f"(obiettivo {eur(c['t'])}){extra}")
            more = f"\n… e altre {len(hits) - 25}" if len(hits) > 25 else ""
            parts.append("🔔 <b>Sotto il tuo prezzo obiettivo su Cardmarket</b>\n" + "\n".join(lines) + more +
                         "\nPrezzo di Cardmarket di oggi. Te lo ridico solo se domani è ancora sotto.")
        if ct_hits:
            lines = []
            for c, m, ref, _ in ct_hits[:25]:
                cm = f" · Cardmarket {eur(ref)}" if ref is not None else ""
                lines.append(f'• <a href="{html.escape(card_link(site, c))}">{card_label(c)}</a>: <b>{eur(m)}</b> '
                             f"(obiettivo {eur(c['t'])}){cm}")
            more = f"\n… e altre {len(ct_hits) - 25}" if len(ct_hits) > 25 else ""
            parts.append("🟢 <b>Copia EX+ sotto il tuo obiettivo su CardTrader</b>\n" + "\n".join(lines) + more +
                         "\nCopia più economica in condizione Excellent o migliore, con CardTrader Zero, all'ultimo controllo: "
                         "può essere venduta in fretta. Te lo ridico solo se ne compare una ancora più economica.")
        r = send(int(key), "\n\n".join(parts))
        if r.get("ok"):
            sent_n += 1
            for _, _, _, k, day in hits:
                sent[k] = day
            for _, m, _, k in ct_hits:
                ct_sent[k] = m
        elif r.get("error_code") in (400, 403):         # bot bloccato o chat sparita: dimentico la lista
            st["chats"].pop(key, None)
    return sent_n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", required=True)
    ap.add_argument("--data", required=True, help="URL (o cartella) dei dati pubblicati, con dentro mtg/, op/, …")
    ap.add_argument("--site", required=True, help="indirizzo del sito, per i link nei messaggi")
    ap.add_argument("--no-check", action="store_true", help="solo leggere i messaggi, senza confrontare i prezzi")
    a = ap.parse_args()
    if not TOKEN:
        print("TELEGRAM_TOKEN non impostato: il bot non è ancora attivo.")
        return
    site = a.site if a.site.endswith("/") else a.site + "/"
    st = load_state(a.state)
    handle_updates(st, site)
    n = 0 if a.no_check else check_prices(st, Prices(a.data), site)
    if not a.no_check:
        n += notify_occasioni(st, a.data, site)
    save_state(a.state, st)
    print(f"Chat con una lista: {len(st['chats'])} · avvisi mandati: {n}")


if __name__ == "__main__":
    main()
