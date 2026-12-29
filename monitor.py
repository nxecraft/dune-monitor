"""
Dune: Part Three – Vorstellungs-Monitor für den Traumpalast Leonberg (IMAX).

Läuft per GitHub Actions alle 15 Minuten, vergleicht die Vorstellungen auf der
Filmseite mit dem letzten Stand (state.json) und schickt neue per Telegram.
"""

import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

# ---------------------------------------------------------------- Einstellungen
BASE_URL = "https://leonberg.traumpalast.de"
FILM_URL = f"{BASE_URL}/dune-part-three--film-8783"
FILM_ID = "8783"

# Nur Fassungen, deren Überschrift diesen Text enthält (Groß/klein egal).
# "IMAX" erfasst "IMAX" und "IMAX (Originalversion)". Leer lassen = alle Fassungen.
FORMAT_FILTER = os.getenv("FORMAT_FILTER", "IMAX")

STATE_FILE = Path(__file__).with_name("state.json")
MAX_PAGES = 6  # Filmseite + Folgeseiten ("Termine ab 1. Januar" usw.)
# Erst nach so vielen Läufen in Folge ohne Erreichbarkeit als Fehler melden
MAX_FETCH_ERRORS = 8
HEADERS = {"User-Agent": "Mozilla/5.0 (privater Dune-Vorstellungs-Monitor)"}

# Leerzeichen/Zeilenumbrüche entfernen (passiert leicht beim Kopieren am Handy)
TELEGRAM_TOKEN = re.sub(r"\s", "", os.getenv("TELEGRAM_BOT_TOKEN", ""))
# Mehrere Empfänger mit Komma trennen, z. B. "123456789,987654321"
TELEGRAM_CHAT_IDS = [c for c in re.sub(r"\s", "", os.getenv("TELEGRAM_CHAT_ID", "")).split(",") if c]

DATE_RE = re.compile(r"(\d{1,2})\.(\d{1,2})\.\s*(\d{4})?")
TICKET_RE = re.compile(r"/TICKET/(\d+)")
MORE_RE = re.compile(rf"/FN/{FILM_ID}/.*?/ab/\d{{8}}")


# ---------------------------------------------------------------- Scraping
def fetch(url: str) -> str:
    # Die Kinoseite ist manchmal kurz überlastet -> bis zu 3 Versuche mit Pause
    for attempt in range(3):
        try:
            r = requests.get(url, headers=HEADERS, timeout=30)
            r.raise_for_status()
            return r.text
        except requests.RequestException as e:
            if attempt == 2:
                raise
            print(f"Versuch {attempt + 1} fehlgeschlagen ({e.__class__.__name__}), warte …")
            time.sleep(15 * (attempt + 1))


def clean(text: str) -> str:
    return " ".join(text.split())


def parse_shows(html: str) -> tuple[dict, list[str]]:
    """Liefert {ticket_id: show} und Links zu Folgeseiten.

    Die Seite ist so aufgebaut: <h4> = Fassung, <strong> = Datum,
    <a href=".../TICKET/123.html"><time>19:00</time></a> = Vorstellung.
    Wir gehen alle drei Elementtypen in Reihenfolge durch und merken uns
    jeweils die letzte Fassung und das letzte Datum.
    """
    soup = BeautifulSoup(html, "html.parser")
    shows: dict[str, dict] = {}
    fmt, date = None, None

    for el in soup.find_all(["h4", "strong", "a"]):
        if el.name == "h4":
            fmt, date = clean(el.get_text(" ")), None
        elif el.name == "strong":
            m = DATE_RE.search(el.get_text(" "))
            if m:
                day, month, year = m.groups()
                date = (year or "", f"{int(month):02d}", f"{int(day):02d}")
        else:
            m = TICKET_RE.search(el.get("href", ""))
            if not (m and fmt and date):
                continue
            t = el.find("time")
            time = clean(t.get_text() if t else el.get_text()).replace(" Uhr", "")
            year, month, day = date
            shows[m.group(1)] = {
                "format": fmt,
                "date": f"{day}.{month}.{year}",
                "sort": f"{year}{month}{day} {time}",
                "time": time,
                "url": urljoin(BASE_URL, el["href"]),
            }

    more = [urljoin(BASE_URL, a["href"]) for a in soup.find_all("a", href=MORE_RE)]
    return shows, more


def scrape_all() -> dict:
    shows, queue, seen = {}, [FILM_URL], set()
    while queue and len(seen) < MAX_PAGES:
        url = queue.pop(0).split("#")[0]
        if url in seen:
            continue
        seen.add(url)
        page_shows, more = parse_shows(fetch(url))
        shows.update(page_shows)
        queue.extend(more)
    return shows


# ---------------------------------------------------------------- Telegram
def send_telegram(text: str) -> None:
    if not (TELEGRAM_TOKEN and TELEGRAM_CHAT_IDS):
        print("[Telegram nicht konfiguriert]\n" + text)
        return
    # Telegram erlaubt max. 4096 Zeichen pro Nachricht
    chunks, current = [], ""
    for line in text.split("\n"):
        if len(current) + len(line) + 1 > 4000:
            chunks.append(current)
            current = ""
        current += line + "\n"
    chunks.append(current)
    failed = []
    for chat_id in TELEGRAM_CHAT_IDS:
        try:
            for chunk in chunks:
                r = requests.post(
                    f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
                    json={
                        "chat_id": chat_id,
                        "text": chunk,
                        "parse_mode": "HTML",
                        "disable_web_page_preview": True,
                    },
                    timeout=20,
                )
                r.raise_for_status()
        except requests.RequestException as e:
            # Ein Empfänger mit Fehler soll die anderen nicht blockieren
            print(f"Senden an {chat_id} fehlgeschlagen: {e}")
            failed.append(chat_id)
    if failed and len(failed) == len(TELEGRAM_CHAT_IDS):
        raise RuntimeError("Telegram-Versand an alle Empfänger fehlgeschlagen")


def format_message(title: str, shows: list[dict]) -> str:
    lines = [f"<b>{title}</b>", ""]
    last_date = None
    for s in sorted(shows, key=lambda s: s["sort"]):
        if s["date"] != last_date:
            lines.append(f"\n📅 <b>{s['date']}</b>")
            last_date = s["date"]
        lines.append(f'• <a href="{s["url"]}">{s["time"]} Uhr</a> – {s["format"]}')
    lines.append(f'\n<a href="{FILM_URL}">Zur Filmseite</a>')
    return "\n".join(lines)


# ---------------------------------------------------------------- Ablauf
def main() -> int:
    if os.getenv("GITHUB_ACTIONS") and not (TELEGRAM_TOKEN and TELEGRAM_CHAT_IDS):
        print("FEHLER: Secrets TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID fehlen.")
        return 1

    state = json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}
    try:
        all_shows = scrape_all()
    except requests.RequestException as e:
        # Seite nicht erreichbar: einzelne Aussetzer still übergehen,
        # erst nach mehreren Läufen in Folge als Fehler melden (-> GitHub-Mail)
        errors = state.get("fetch_errors", 0) + 1
        print(f"Kinoseite nicht erreichbar ({errors}x in Folge): {e}")
        if STATE_FILE.exists():
            state["fetch_errors"] = errors
            STATE_FILE.write_text(json.dumps(state, indent=1) + "\n")
        return 1 if errors >= MAX_FETCH_ERRORS else 0

    if not all_shows:
        # Wahrscheinlich hat sich die Seite geändert -> Lauf als Fehler markieren,
        # dann schickt GitHub eine Mail. State bleibt unverändert.
        print("FEHLER: Keine einzige Vorstellung gefunden – Seitenaufbau geändert?")
        return 1

    wanted = {
        tid: s for tid, s in all_shows.items()
        if FORMAT_FILTER.lower() in s["format"].lower()
    }
    print(f"{len(all_shows)} Vorstellungen gesamt, {len(wanted)} passend zu '{FORMAT_FILTER}'.")

    first_run = not STATE_FILE.exists()
    known = set(state.get("seen", []))
    new = [s for tid, s in wanted.items() if tid not in known]

    if first_run:
        send_telegram(
            f"✅ Monitor läuft. Aktuell {len(wanted)} {FORMAT_FILTER or ''}-Vorstellungen "
            f"von Dune: Part Three in Leonberg. Du bekommst ab jetzt nur neue gemeldet."
        )
    elif new:
        send_telegram(format_message(f"🎬 {len(new)} neue Dune-Vorstellung(en) in Leonberg!", new))
    else:
        print("Nichts Neues.")

    # Alle je gesehenen IDs behalten, damit kurz verschwundene Termine nicht doppelt kommen
    STATE_FILE.write_text(
        json.dumps({"seen": sorted(known | set(wanted)), "fetch_errors": 0}, indent=1) + "\n"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
