# Wyrmdesk

Web-Tools für Tischrollenspiel-Sessions (5e), öffentlich als **Wyrmdesk**. Interne Namen
(Ordner `dmtool`/`charcreator`, Container, Volumes `dnd-tools_*`/`dnd-local_*`) bleiben bewusst, damit
bestehende Installationen ihre Daten behalten. Tracker und Battlemap sind Pakete im Kampagnenbuch und laufen in
dessen Container.

| Ordner | Tool | Rolle |
|---|---|---|
| `dmtool` | Kampagnenbuch | **Quelle der Wahrheit** für Kampagnen, Charaktere, Bestiarium, Items, Zauber |
| `dmtool/backend/app/combat` | Combat Tracker | Encounter/Initiative-Reihenfolge, unter `/tracker/` |
| `dmtool/backend/app/battlemap` | Battlemap | Karten, Tokens, Nebel/Sicht, unter `/map/`, Beamer `/beamer/` |
| `dmtool/desktop` | Native App (Windows/Linux) | Dünner `pywebview`/PyInstaller-Wrapper um `dmtool/backend/app`, unverändert; kein eigener Code-Pfad, berührt den Docker-Build nicht |
| `charcreator` | Charaktererstellung | Eigenständig, öffentlich erreichbar, Austausch per JSON-Export/Import (Datei oder Teilen-Link) oder laufendem Abgleich, den immer das Kampagnenbuch anstösst (`char_sync_flow.py`, dort `sync.py`); mit `OPEN_MODE=1` für alle offen (`open_mode.py`) |

Die drei Teile des Kampagnenbuchs teilen sich eine Datenbank (`dmtool.db`); ein Kämpfer der Gruppe liest
den Charakter direkt (View `combatant_view`, s. `DATENBANKEN.md`).

Server-Stack: `dmtool/compose.yaml`, lokal: `compose.yaml` im Root. Start, Ports und wie die Teile
zusammenhängen: `dmtool/backend/app/run.py`.

Architektur/Datenbanken im Detail: [DATENBANKEN.md](DATENBANKEN.md).
Betrieb (URLs, Start/Stop, Backups, lokale vs. Server-Instanz): [LIESMICH.md](LIESMICH.md).

## Tech-Stack

- Backend: Python 3.12, **FastAPI** + `uvicorn`, async. Jeder Service läuft zwei FastAPI-Apps im selben
  Prozess (Haupt-API + öffentliche/Display-API, s. `backend/app/run.py`).
- Datenhaltung: **SQLite**, eine Datei pro Service, Schema in `backend/app/schema.sql`, angewendet per
  `executescript` beim Start; nachträgliche Spalten über ein `MIGRATIONS`-Dict (`db.py`). Keine
  gemeinsame DB, keine Foreign Keys über Service-Grenzen.
- Frontend: **Vanilla JS/HTML/CSS** unter `backend/app/*_static/`, kein Build-Step, kein Bundler,
  kein Framework.
- Deploy: Docker Compose, ein `compose.yaml` pro Service plus ein zusammenfassendes `compose.yaml` im
  Root für den lokalen Stack. Auf einem Server laufen `dmtool/compose.yaml` und
  `charcreator/compose.yaml` als eigene Stacks, siehe "Betrieb auf einem Server" in `LIESMICH.md`.
- Tests (pytest) für das Kampagnenbuch mit Tracker und Battlemap unter `dmtool/backend/tests`, siehe
  „Tests“ unten. Keine Linter/Formatter-Config — an vorhandenem Stil orientieren.

## Konventionen

- Commit-Messages und UI-Texte sind **Deutsch**. Commit-Stil: `Bereich: kurze Beschreibung`
  (z. B. `Combat Tracker: Encounter-Schwierigkeit live anzeigen`).
- Kampagnenbuch, Tracker und Battlemap laufen in einem Prozess auf einer Datenbank und rufen einander als
  Funktionen auf, ohne HTTP: über die Verbindungsmodule `tracker.py`, `combat/kb.py`, `battlemap/kb.py`,
  `battlemap/tracker.py` (dort `act()` für Änderungen am Kampf), oder sie lesen die Tabellen der anderen
  direkt (`combatant_view`). Nach einer Änderung an einem Kampf `internal.changed()` aufrufen, damit Karte
  und Beamer folgen. Was Tabellen mehrerer Teile ändert (z. B. Kampagne samt Encountern löschen), gehört
  in **eine** Transaktion.
  `charcreator` ruft das Kampagnenbuch nie auf: JSON-Export/Import (Datei oder Teilen-Link, den der Browser des Kampagnenbuchs abruft), und den Charakter-Abgleich stösst der Server des Kampagnenbuchs an (`sync_client.py`).
- Datenbankzugriff blockiert: Routen, die nur lesen/schreiben, sind normales `def` (laufen in einem
  Worker-Thread). In `async def`-Routen (Upload streamen, `await live.notify()`) den schweren Teil mit
  `await run_in_threadpool(...)` auslagern, damit Beamer und Spielerseiten weiterlaufen.
  `internal.changed()` darf aus jedem Thread kommen, es reicht die Meldung an die Event-Loop weiter.
- Live-Updates statt Nachfragen: Jede Verbindung aus `get_conn()`, die etwas geschrieben hat, meldet das
  (`changes.py`, WebSocket `/ws/changes` auf beiden Ports). Tracker, Kampfanzeige und Spielerseite laden
  daraufhin neu (`shared_static/live-changes.js`, `onServerChange(load)`). Was eine Seite dabei lädt
  (GET), darf nichts schreiben, sonst löst jede Änderung die nächste aus (`tests/test_changes.py` prüft
  das). Die Battlemap meldet hier nichts, sie hat eigene WebSockets (`battlemap/live.py`).
- Innerhalb eines Service: `main.py` (Haupt-API-Routen), `public.py`/`display.py` (öffentliche/Anzeige-
  Routen ohne Auth), `db.py` (Schema + Migrationen), weitere Module nach Fachbereich (`tracker.py`,
  `kb.py`, `library.py`, …). Statische Frontends liegen als `*_static/`-Ordner daneben und werden von
  FastAPI direkt ausgeliefert.
- `characters`-Tabellen in `dmtool`/`combattracker`/`charcreator` haben bewusst (fast) identische
  Spalten, damit Sync/Export/Import ohne Transformation läuft — das beim Ändern von Charakter-Feldern
  im Hinterkopf behalten.
- Das Charakterblatt (`charsheet.js`, `charsheet.css`, `charsheet-rules.js` unter `shared_static/`) gibt
  es in `charcreator` und `dmtool` als identische Kopie. Geändert wird die Fassung in `charcreator`,
  danach `sh tools/check-shared.sh --copy`; `sh tools/check-shared.sh` meldet Abweichungen. Dasselbe gilt
  für die Platzhalter-Portraits pro Klasse (`shared_static/class-portraits`, beim Charakter-Import gesetzt)
  und das Logo (`shared_static/brand`, erzeugt von `logo/build.py` im Website-Repo; `wyrmdesk.ico` der
  Desktop-App liegt in `dmtool/desktop`).
- `battlemap/shared_static/light.js` und `weather.js` (Licht und Wetter auf dem Beamer) sind Kopien aus dem
  Battlemap-Editor Wyrmforge (eigenes Repo, `backend/app/static/`). Geändert wird dort, dann hierher kopiert,
  damit Editor und Spieltisch gleich aussehen.
- Einträge der Bibliothek (Monster, Items, Zauber, Klassen …) werden überall mit derselben Maske angelegt und
  bearbeitet: `dmtool/backend/app/static/entryform.js` (`entryFormNode(kind, entry, …)`), auch für importierte
  Kandidaten. Unveränderte Einträge müssen unverändert wieder herauskommen; Felder, die die Maske nicht zeigt, bleiben.
- Importiert wird die Bibliothek nur über das Importfenster (`static/importer.js`, Server `library_import.py`): Jede Quelle
  liefert Kandidaten `{kind, body, source, origin, is_2024, verified}`, Vorschau, Ersetzen/Kopie und Rückgängig sind
  für alle gleich. Eine neue Quelle bekommt also keinen eigenen Weg in die Tabellen. Der Herkunftstext in `notes`
  („Importiert von …“) wird deutsch gespeichert und mit `originText()` (`monstersheet.js`) angezeigt.
- Bibliotheksdatei (`library_file.py`, Fenster `static/exporter.js`): Export und Import müssen verlustfrei bleiben
  (`tests/test_library_file.py`). Eine neue Spalte in `custom_*`/`char_options` gehört dort in `FIELDS`/`OPTION_FIELDS`.
  Die Datei kann von Fremden kommen: Texte daraus nur maskiert ausgeben.
- Dokumentimport (.docx, .odt, .txt, .md, Text): `document_text.py` macht daraus Markdown-Zeilen, `document_import.py` erkennt
  Bereiche und Einträge, `document_values.py` rechnet Werte um, `monster_import.py` liest Werteblöcke, die Begriffe
  (DE/EN) stehen in `rule_terms.py`. Kommt in der Maske ein Feld dazu oder heisst es anders, gehört es in `LABELS` und
  in die Beispiele `import_examples/*.md` (`tests/test_document_import.py` prüft beides).
- UI-Texte: Deutsch steht im Code und ist selbst der Schlüssel, `t("Gespeichert.")` bzw.
  `t("Stufe {n} erreicht.", { n })`, gezählte Wörter mit `tn(n, "{n} Fertigkeit", "{n} Fertigkeiten")`
  (`shared_static/i18n.js`, Python `i18n.py`). Statisches HTML braucht kein Markup. Englisch in
  `lang/en.json` (Texte der geteilten Dateien in `shared_static/lang/en.json`). Grundsprache `UI_LANG`,
  pro Browser umschaltbar (Cookie `ui_lang`, Auswahl in der Kopfzeile); der Server übersetzt pro Anfrage
  (`i18n.lang()`), also in Python nichts beim Import übersetzen.
  Nach neuen Texten `python tools/check-i18n.py` und die fehlenden übersetzen. Gespeicherte Werte
  (z. B. `source: "Hintergrund"`, Gesinnung) bleiben Deutsch, markiert mit `tk("…")` und erst bei der
  Anzeige mit `t(wert)` übersetzt. Bibliotheksinhalte: `optName(o)`, `localized(en, de)`, Würfel
  über `diceDe()`. In Funktionen, die `t()` aufrufen, keine lokale Variable `t` (z. B. `e.target`).
  Python importiert `from .i18n import t as _t` (eine Schleifenvariable `t` würde es verdecken). Ein
  Wort mit zwei Bedeutungen bekommt einen Kontext: `tc("Ort", "Laden")`, Eintrag `"Ort|Laden"`. Was nur
  auf Deutsch Sinn ergibt (DeepL-Übersetzung), trägt `data-only-de` und ist auf Englisch ausgeblendet.
- Version: eine Nummer für alles in `VERSION` (Repo-Root, Semantic Versioning, `0.x` = Vorabversion),
  Kopien in `*/backend/app/VERSION` per `sh tools/check-shared.sh --copy`, gelesen von `version.py`.
  Neues für Nutzer Sichtbares unter „Unveröffentlicht“ in `CHANGELOG.md` eintragen. Release-Ablauf:
  `LIESMICH.md` → „Versionen und Releases“.
- Das Handbuch (DE/EN mit Screenshots) liegt in `dmtool/backend/app/handbuch_static`, in der App unter
  `/handbuch/` (Knopf „?“ aus `shared_static/nav.js`, springt zum Kapitel des aktuellen Teils). Die
  Website (Repo `wyrmdesk-webseite`) holt es per `sh tools/sync-handbuch.sh` und liefert es unter
  `/handbuch/` aus. Die Screenshots (DE/EN, auch auf der Website) baut `tools/handbuch-bilder.py`
  neu: Demo-Kampagne in leeren Testinstanzen, Aufnahme mit Edge; nach Stiländerungen laufen lassen und
  die Bilder ansehen. Kapitel-Anker (`kampagnenbuch`/`campaign-book`, `tracker`, `karte`/`map`) nicht
  umbenennen, ohne `nav.js` anzupassen.
- Trennung Charakterblatt (`max_hp`/`ac`/`notes`/`stat_block`, mit `updated_at`-Versionsprüfung) vs.
  Spielzustand (`current_hp`/`temp_hp`/`play_state`, ändert sich während des Spiels) ist Absicht, nicht
  Zufall — nicht vermischen.

## Native App mitdenken (`dmtool/desktop`)

Jede Änderung an `dmtool/backend/app` landet auch in der nativen App (gleicher Code, kein eigener
Pfad). Was dort anders ist und bei Umbauten beachtet werden muss:

- **Nicht-Python-Dateien** (neuer `*_static`-Ordner, weitere `schema.sql`, Daten-/Sprachdateien an
  neuer Stelle) in `dmtool/desktop/wyrmdesk.spec` unter `datas` eintragen; nur dynamisch importierte
  Module unter `hiddenimports`. Sonst fehlen sie nur in der gebauten `.exe`, Docker und Dev-Start laufen.
- **Datenpfade** nur relativ zu `DB_PATH` (wie `uploads`, `maps`, `avatars`) oder über eine
  Umgebungsvariable, nie fest `/data` oder neben dem Code (in der `.exe` nicht beschreibbar). Neue
  Variable mit Container-Standardwert → passenden Wert in `dmtool/desktop/appdata.py` setzen.
- **Ports/Netzwerk**: In der App lauscht 8440 (Spielleiter) nur auf `127.0.0.1`, nur 8441
  (`public.py`, Beamer/Spieler) ist im LAN (wie im Container; die alten Ports 8420–8431 gibt es nirgends mehr). Alles, was andere
  Geräte brauchen, gehört auf die öffentliche App. Feste Ports im JS bleiben 8440/8441. Neue
  Bind-/Port-Einstellungen in `run.py` per Umgebungsvariable, Standard = Container-Verhalten.
- **Fenster statt Browser** (pywebview): Downloads, Datei-Uploads, neue Tabs/`target="_blank"`
  (öffnen ggf. im System-Browser), Zwischenablage, Vollbild, Drucken verhalten sich anders als im Browser.
  Neue Funktionen dieser Art in der App testen. Engines: Windows WebView2 (Chromium), Linux WebKitGTK
  (Safari-artig), neuere CSS/JS-Features also auch dort prüfen.
- Neue Python-Abhängigkeiten in `backend/requirements.txt` müssen PyInstaller-tauglich sein; die
  `.exe` bekommt Updates nur durch neuen Build (DB-Migrationen laufen wie gewohnt beim Start).

- **Änderungen an `launcher.py` oder am Paketbau unter Linux** mit den fertigen Paketen prüfen:
  `sh dmtool/desktop/test-linux-packages.sh` (Docker, mehrere Distributionen mit GTK 4, echte Klicks auf Downloads).
  `Gtk` nie vor `webview.platforms.gtk` importieren, sonst startet die App nicht.
- **Pakete bauen:** Linux (`.deb`, AppImage) per `sh dmtool/desktop/build-linux-packages.sh` (Docker);
  Windows-Installer nur auf Windows: **an einem Windows-Rechner zuerst `dmtool/desktop/WINDOWS.md`
  lesen** und dort den Abschnitt „Stand“ nachführen.

## Tests

`dmtool/backend/tests` prüft die Kernpfade über die HTTP-APIs, so wie `run.py` die Teile zusammensetzt
(Spielleiter-App und öffentliche App, jede Testfunktion auf einer leeren Datenbank im Temp-Ordner):
Start/Schema, Kampagnen, Charakterblatt mit Versionsprüfung, Spielzustand, Import aus der
Charaktererstellung, Charakter-Abgleich mit ihr (`test_char_sync_flow.py`, ihre echte App im selben
Prozess - andere Tests brauchen das nicht), Tracker (Züge, TP, ein Charakter in mehreren Kämpfen),
Battlemap-Anbindung, Sicherung/Wiederherstellung. Einmal einrichten, dann vor jedem Commit laufen lassen:

```
cd dmtool/backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt   # Linux: .venv/bin/python
.venv/Scripts/python -m pytest
```

`test_upgrade.py` (in beiden Backends) startet den aktuellen Code auf den Datenbanken früherer Versionen
(`tests/upgrade/<version>.sql`, nach jedem Release mit `tools/upgrade-data.py` ergänzt) und meldet eine fehlende
Migration. Diese Dateien nie von Hand ändern.

Ein gefundener Fehler bekommt zuerst einen Test, der ihn zeigt. Hilfen in `tests/conftest.py`
(`client`, `public`, `campaign`, `make_character`, `make_monster`).

`charcreator/backend/tests` prüft dieselbe App über ihre eigene HTTP-API, nach demselben Muster (leere
Datenbank pro Test, `python -m pytest` im eigenen `charcreator/backend`). Hilfen in `tests/conftest.py`
(`client`, `campaign`, `make_character`, `ADMIN_AUTH`). Noch schmal (Charakter-Abgleich).

## Lokal starten

```
docker compose up -d --build   # im Repo-Root
docker compose down            # stoppt nur, Daten bleiben in den Volumes
```
Niemals `docker compose down -v` (löscht alle Daten). Details zu Backups/Restore: `LIESMICH.md`.

## Git

Branch `main`. Vor dem Start einer Änderung `git status`/`git pull` prüfen. Private Betriebsnotizen
(eigener Server, Remote) liegen, falls vorhanden, im nicht eingecheckten Ordner `privat/`.

Das Repo ist öffentlich. In eingecheckte Dateien kommen **keine persönlichen Daten**: keine Namen,
E-Mail-Adressen, eigenen Server, IP-Adressen, Hostnamen oder Pfade aus dem eigenen Benutzerordner,
auch nicht als Beispiel (dafür `example.org`, `localhost`). Veröffentlicht wird auf GitHub nur mit
`tools/release.py` (Ablauf in `LIESMICH.md` → „Versionen und Releases“); es baut den öffentlichen Commit und
sucht darin nach privaten Angaben. `push` erst, wenn der Nutzer es ausdrücklich will. Ergänzende eigene
Notizen, falls vorhanden, in `privat/SERVER.md`.

## Geräteübergreifender Kontext (claude-kontext)

Das Repo `~/projects/claude-kontext` (Gitea) enthält Notizen, die zwischen allen Claude-Sessions und Geräten geteilt werden. Bei Arbeit an diesem Projekt gilt:

- Zu Beginn dort `git pull` ausführen, `CLAUDE.md` im Wurzelverzeichnis lesen und danach `projekte/wyrmdesk/CLAUDE.md` und `projekte/wyrmdesk/STATUS.md` (falls vorhanden; sonst anlegen nach `vorlagen/projekt-vorlage.md`).
- Am Ende Stand in `STATUS.md` und Entscheidungen in `entscheidungen.md` nachführen, dann committen und pushen.
- Keine Zugangsdaten und keine Binärdateien in `claude-kontext` ablegen.
