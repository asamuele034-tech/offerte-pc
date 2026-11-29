import json
import os
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from html import unescape

MAX_PREZZO = 550
INTERVALLO = 300
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
FILE_VISTI = "offerte_viste.json"

GN = "https://news.google.com/rss/search?hl=it&gl=IT&ceid=IT:it&q="
FEEDS = [
    GN + "offerta+notebook+when:2d",
    GN + "offerta+pc+portatile+when:2d",
    GN + "offerta+mini+pc+when:2d",
    GN + "notebook+sotto+250+euro+when:2d",
    "https://www.tomshw.it/feed",
]

PAROLE_SI = [
    "pc", "notebook", "laptop", "portatile", "computer", "mini pc",
    "chromebook", "desktop", "all-in-one",
]
PAROLE_NO = [
    "borsa", "zaino", "custodia", "mouse", "tastiera", "monitor", "cavo",
    "alimentatore", "stampante", "controller", "gioco", "joystick", "lettore",
    "videogioco", "sedia", "scrivania", "supporto", "cuffie", "webcam",
]

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "it-IT,it;q=0.9",
}
RE_PREZZO = re.compile(
    r"(?:€\s*(\d{1,4}(?:[.,]\d{1,2})?))|(?:(\d{1,4}(?:[.,]\d{1,2})?)\s*(?:€|euro))",
    re.IGNORECASE,
)


def scarica(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def estrai_prezzi(testo):
    prezzi = []
    for m in RE_PREZZO.finditer(testo):
        valore = (m.group(1) or m.group(2)).replace(".", "").replace(",", ".")
        try:
            prezzi.append(float(valore))
        except ValueError:
            pass
    return prezzi


def parole_in(testo, parole):
    testo = testo.lower()
    return any(re.search(rf"\b{re.escape(p)}\b", testo) for p in parole)


def leggi_feed(url):
    radice = ET.fromstring(scarica(url))
    for item in radice.iter("item"):
        titolo = unescape(item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        descr = unescape(re.sub(r"<[^>]+>", " ", item.findtext("description") or ""))
        yield titolo, link, descr
    ns = "{http://www.w3.org/2005/Atom}"
    for e in radice.iter(ns + "entry"):
        titolo = unescape(e.findtext(ns + "title") or "").strip()
        l = e.find(ns + "link")
        link = l.get("href", "") if l is not None else ""
        testo = e.findtext(ns + "summary") or e.findtext(ns + "content") or ""
        descr = unescape(re.sub(r"<[^>]+>", " ", testo))
        yield titolo, link, descr


def e_interessante(titolo, descr):
    if not parole_in(titolo, PAROLE_SI) or parole_in(titolo, PAROLE_NO):
        return None
    prezzi = estrai_prezzi(titolo) or estrai_prezzi(descr)
    prezzi = [p for p in prezzi if p > 30]
    if prezzi and min(prezzi) <= MAX_PREZZO:
        return min(prezzi)
    return None


def notifica(testo):
    print(testo, "\n")
    if not (TELEGRAM_TOKEN and TELEGRAM_CHAT_ID):
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    dati = json.dumps({"chat_id": TELEGRAM_CHAT_ID, "text": testo}).encode()
    req = urllib.request.Request(url, dati, {"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=20)
    except Exception as e:
        print("Errore Telegram:", e)


def carica_visti():
    try:
        with open(FILE_VISTI) as f:
            return set(json.load(f))
    except Exception:
        return set()


def salva_visti(visti):
    with open(FILE_VISTI, "w") as f:
        json.dump(sorted(visti)[-2000:], f)


def controlla(visti):
    for feed in FEEDS:
        try:
            articoli = list(leggi_feed(feed))
            print(f"[{feed}] OK, {len(articoli)} articoli letti")
            for titolo, link, descr in articoli:
                if link in visti:
                    continue
                prezzo = e_interessante(titolo, descr)
                if prezzo is not None:
                    notifica(f"💻 Offerta sotto {MAX_PREZZO}€ ({prezzo:.0f}€)\n{titolo}\n{link}")
                visti.add(link)
        except Exception as e:
            print(f"[{feed}] errore: {e}")
    salva_visti(visti)


def main():
    if not (TELEGRAM_TOKEN and TELEGRAM_CHAT_ID):
        print("Telegram non configurato: stampo solo a schermo.\n")
    visti = carica_visti()
    primo_giro = not visti
    if primo_giro:
        for feed in FEEDS:
            try:
                visti.update(l for _, l, _ in leggi_feed(feed))
            except Exception as e:
                print(f"[{feed}] errore: {e}")
        salva_visti(visti)
        print("Prima scansione fatta. Da ora ti avviso sulle nuove offerte.")
    if os.getenv("GITHUB_ACTIONS"):
        if not primo_giro:
            controlla(visti)
        return
    while True:
        controlla(visti)
        time.sleep(INTERVALLO)


if __name__ == "__main__":
    main()