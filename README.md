# Dune IMAX Monitor – Traumpalast Leonberg

Prüft alle 15 Minuten die Filmseite von *Dune: Part Three* im Traumpalast Leonberg
und schickt neue IMAX-Vorstellungen per Telegram.

## Einrichtung

### 1. Telegram-Bot anlegen
1. In Telegram **@BotFather** öffnen → `/newbot` → Namen vergeben.
2. Den **Token** kopieren (sieht aus wie `123456:ABC-xyz…`).
3. Deinem neuen Bot einmal irgendeine Nachricht schreiben (z. B. „hi“).
4. Im Browser öffnen: `https://api.telegram.org/bot<TOKEN>/getUpdates`
   → dort steht `"chat":{"id": 123456789 …}` – das ist deine **Chat-ID**.

### 2. GitHub-Repo
1. Neues Repo anlegen, **öffentlich** (siehe unten, warum).
2. Alle Dateien hochladen, inkl. Ordner `.github/workflows/`.
3. *Settings → Secrets and variables → Actions → New repository secret*:
   - `TELEGRAM_BOT_TOKEN` = Token aus Schritt 1
   - `TELEGRAM_CHAT_ID` = Chat-ID aus Schritt 1
4. *Settings → Actions → General → Workflow permissions* → **Read and write permissions**.
5. Tab *Actions* → „Dune IMAX Monitor“ → **Run workflow** (einmal manuell starten).
   → Du bekommst die Nachricht „✅ Monitor läuft …“.

Ab dann läuft es automatisch.

## Gut zu wissen
- **Öffentliches Repo = kostenlos unbegrenzt.** Privat hast du 2.000 Actions-Minuten/Monat,
  96 Läufe/Tag × 1 Minute ≈ 2.900 Minuten → reicht nicht. Token und Chat-ID sind als
  Secrets geschützt, im Repo steht nur eine Liste von Ticket-IDs.
- **GitHub-Cron ist nicht pünktlich.** Läufe kommen oft 5–20 Minuten zu spät, bei hoher
  Last fallen einzelne auch mal aus.
- **Nur IMAX** (Deutsch + Originalversion). Für alle Fassungen im Workflow
  `FORMAT_FILTER: ""` setzen.
- **Wenn die Seite umgebaut wird** und nichts mehr gefunden wird, schlägt der Lauf fehl
  und GitHub schickt dir eine Mail.
- **Abschalten:** Tab *Actions* → Workflow → „…“ → *Disable workflow*.
