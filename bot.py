"""Legge i feed RSS elencati in feeds.txt e pubblica le novità su un canale Telegram.

Uso:  python bot.py           invia le novità
      python bot.py --prova   mostra cosa invierebbe (senza token, non salva nulla)
"""
import html
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import feedparser
import requests
from dotenv import load_dotenv

CARTELLA = Path(__file__).parent
FILE_FEEDS = CARTELLA / "feeds.txt"
FILE_STORICO = CARTELLA / "storico.json"

# Vuoto = tutta la provincia. Esempio: {"ravenna", "cervia"}
# Il filtro usa le categorie del feed: controlla che ogni fonte le abbia.
CATEGORIE = set()

# per questi siti tieni solo gli articoli che stanno in questa sezione
PERCORSI = {"www.ilrestodelcarlino.it": "/ravenna/"}

# un rhash per ogni sito con un template Instant View
RHASH = {
    "www.ilrestodelcarlino.it": "022b596e8c1af0",
    "www.ravennanotizie.it": "e2fabc19914147",
    "risveglioduemila.it": "fab25c7127709e",
    "www.ravenna24ore.it": "9c704d8cef2cc8",
}

PRIMO_AVVIO = 3    # notizie inviate la prima volta, per ogni feed
MAX_INVII = 15     # tetto per esecuzione; il resto parte al giro successivo
GIORNI = 30        # dopo quanto dimenticare una notizia sparita dal feed
PAUSA = 3          # secondi tra due messaggi (limiti di Telegram)
AGENTE = {"User-Agent": "NotizieRavennaBot/1.0 (lettore RSS)"}


def identificativo(voce):
    """ID stabile: toglie SOLO i parametri di tracciamento (?p=123 deve restare)."""
    grezzo = voce.get("id") or voce.get("link", "")
    if not grezzo.startswith("http"):
        return grezzo
    parti = urlsplit(grezzo)
    query = [(k, v) for k, v in parse_qsl(parti.query, keep_blank_values=True)
             if not k.startswith("utm_") and k != "fbclid"]
    return urlunsplit(parti._replace(query=urlencode(query), fragment=""))


def leggi_feed(url):
    risposta = requests.get(url, headers=AGENTE, timeout=20)
    risposta.raise_for_status()
    feed = feedparser.parse(risposta.content)
    if not feed.entries:
        raise ValueError("nessun articolo: l'indirizzo non è un feed RSS/Atom?")
    return feed


def interessa(voce):
    parti = urlsplit(voce["link"])
    prefisso = PERCORSI.get(parti.netloc)
    if prefisso and not parti.path.startswith(prefisso):
        return False
    if not CATEGORIE:
        return True
    return any(t.get("term", "").lower() in CATEGORIE for t in voce.get("tags", []))


def anteprima_iv(link):
    """Link Instant View per i siti con un template, altrimenti None."""
    parti = urlsplit(link)
    host = parti.netloc
    if host == "cdn.ravennanotizie.it":   # il template vale per www
        host = "www.ravennanotizie.it"
    rhash = RHASH.get(host)
    if not rhash:
        return None
    originale = urlunsplit(parti._replace(netloc=host))
    return "https://t.me/iv?" + urlencode({"url": originale, "rhash": rhash})


def invia(token, chat, fonte, voce):
    link = voce["link"]
    testo = (f"📰 <b>{html.escape(fonte)}</b>\n"
             f"{html.escape(voce.get('title', 'Senza titolo'))}\n\n"
             f'<a href="{html.escape(link)}">Leggi l’articolo</a>')
    messaggio = {"chat_id": chat, "text": testo, "parse_mode": "HTML"}
    iv = anteprima_iv(link)
    if iv:
        messaggio["link_preview_options"] = {"url": iv}

    for _ in range(3):
        try:
            r = requests.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json=messaggio,
                timeout=20,
            )
        except requests.RequestException as errore:
            # Niente str(errore): conterrebbe l'URL con il token
            print(f"Errore di rete verso Telegram: {type(errore).__name__}")
            return False
        if r.status_code == 200:
            return True
        if r.status_code != 429:
            print(f"Errore Telegram {r.status_code}: {r.text}")
            return False
        time.sleep(r.json().get("parameters", {}).get("retry_after", 30))
    return False


def salva(storico):
    temporaneo = FILE_STORICO.with_suffix(".tmp")
    temporaneo.write_text(json.dumps(storico, indent=1, sort_keys=True), encoding="utf-8")
    temporaneo.replace(FILE_STORICO)


def main():
    prova = "--prova" in sys.argv
    load_dotenv(CARTELLA / ".env")
    token = os.getenv("TELEGRAM_TOKEN")
    chat = os.getenv("TELEGRAM_CHAT_ID")
    if not prova and not (token and chat):
        sys.exit("Mancano TELEGRAM_TOKEN o TELEGRAM_CHAT_ID")

    storico = {}
    if FILE_STORICO.exists():
        storico = json.loads(FILE_STORICO.read_text(encoding="utf-8"))

    urls = [r.strip() for r in FILE_FEEDS.read_text(encoding="utf-8").splitlines()
            if r.strip() and not r.strip().startswith("#")]
    adesso = datetime.now(timezone.utc)
    limite = (adesso - timedelta(days=GIORNI)).isoformat()
    inviati = errori = letti = 0

    for url in urls:
        try:
            feed = leggi_feed(url)
        except Exception as errore:
            print(f"SALTATO {url}: {errore}")
            continue
        letti += 1
        fonte = feed.feed.get("title", urlsplit(url).netloc)
        voci = [v for v in feed.entries if v.get("link")]
        print(f"{fonte}: {len(voci)} articoli nel feed")

        nuovo_feed = url not in storico
        visti = storico.setdefault(url, {})
        presenti = {identificativo(v) for v in voci}
        for chiave in [k for k, data in visti.items() if data < limite and k not in presenti]:
            del visti[chiave]

        da_inviare = [v for v in voci if identificativo(v) not in visti and interessa(v)]
        if nuovo_feed:
            for v in voci:
                if v not in da_inviare[:PRIMO_AVVIO]:
                    visti[identificativo(v)] = adesso.isoformat()
            da_inviare = da_inviare[:PRIMO_AVVIO]

        for voce in reversed(da_inviare):  # dalla più vecchia alla più recente
            if inviati >= MAX_INVII:
                break
            if prova:
                print(f"  invierei: {voce.get('title')}")
            elif invia(token, chat, fonte, voce):
                visti[identificativo(voce)] = adesso.isoformat()
                salva(storico)
                time.sleep(PAUSA)
            else:
                errori += 1
                continue
            inviati += 1

        if not prova:
            salva(storico)

    print(f"Fine: {inviati} notizie, {errori} errori di invio.")
    if errori or not letti:
        sys.exit(1)  # l'esecuzione risulta fallita e GitHub può avvisarti


if __name__ == "__main__":
    main()
