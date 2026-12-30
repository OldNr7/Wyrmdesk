# Wyrmdesk für Windows bauen

Anleitung für den Windows-Rechner, für Menschen und für Claude. Die Linux-Pakete entstehen auf Linux
(`build-linux-packages.sh`); PyInstaller baut nicht über Kreuz, daher wird die Windows-Fassung hier
gebaut. Ergebnis: `dist\packages\Wyrmdesk-Setup-<Version>.exe`, ein Installer ohne Adminrechte.

## Stand (bitte nachführen)

**21.12.2026, Version 0.8.0** (Python 3.12.10, PyInstaller 6.22.3, Inno Setup 6). venv aufgefrischt und `build\wyrmdesk\`
gelöscht, weil sich Requirements geändert haben; neu in `datas`: `app/import_examples`:

1. ✅ `build-windows.bat` baut `dist\packages\Wyrmdesk-Setup-0.8.0.exe` (28 MB), ProductVersion „0.8.0“.
2. ✅ Gebaute App mit einer Datenbank aus 0.7.0 (Kampagne, Charakter, Monster, Einträge, Encounter): alles noch da, alle
   Seiten antworten, Rätsel anlegen, alle Dokument-Beispiele (DE/EN, .docx/.txt) herunterladen und einlesen, Sicherung
   und Wiederherstellen.
3. ✅ Downloads in der App aus dem Quellcode (`launcher.py`): Vorlagen und Sicherung, je ein Speichern-Dialog. (Unter Linux
   kam er doppelt und die App stürzte ab, behoben in `launcher.py`, `_linux_downloads`.)
4. ⏳ Installer von Hand testen (Installation über 0.7.0, Daten bleiben; Importfenster: Vorlage und Bibliotheksdatei über
   den Speichern-Dialog; grosses Bild hochladen), dann Tag `v0.8.0`.

**15.12.2026, Gitea-Runner** (Python 3.12.10, PyInstaller 6.22.3, Inno Setup 6, beides für alle
Benutzer installiert; der Runner läuft als lokales Konto `runner` ohne Adminrechte). Ohne Änderungen an `wyrmdesk.spec` und den Requirements:

1. ✅ Von Hand nach dieser Anleitung gebaut: `dist\packages\Wyrmdesk-Setup-0.7.0.exe` (27 MB), ProductVersion „0.7.0“.
2. Neu: `.gitea/workflows/windows-installer.yml` baut denselben Installer auf dem Runner `windows-host`
   (ein eigener Windows-Rechner) bei jedem Tag `v*` und von Hand, frisches venv pro Lauf; Ergebnis als Artefakt
   `wyrmdesk-windows-<Version>` am Lauf. Lokales Bauen ist damit nur noch für Tests nötig.

**08.12.2026, Version 0.7.0** (gleiche Werkzeuge wie 0.1.0). Ohne Änderungen an `wyrmdesk.spec` und den
Requirements:

1. ✅ `build-windows.bat` baut `dist\packages\Wyrmdesk-Setup-0.7.0.exe` (28 MB), ProductVersion „0.7.0“.
2. ✅ Gebaute App mit leerer Test-Datenbank: Prüfungen wie beim zweiten Prüfbuild unten (Seiten, Kampf,
   Karte, gzip, Sicherung, Live-Updates auf 8440/8441, nur zwei Server); Einrichtung und Sicherungen melden 0.7.0.
3. ⏳ Installer von Hand testen (Installation über 0.6.0, Daten bleiben), dann Tag `v0.7.0`.

**08.12.2026, nach 0.6.0, zweiter Prüfbuild** (dazu: alte Ports abgeschaltet, Live-Updates über
`/ws/changes`). Ohne Änderungen an `wyrmdesk.spec` und den Requirements; `shared_static/live-changes.js`
und `app.changes` kommen über die bestehenden Einträge mit:

1. ✅ `pyinstaller wyrmdesk.spec` und Inno Setup bauen (Prüf-Installer wieder außerhalb von `dist\`).
2. ✅ Gebaute App mit leerer Test-Datenbank: dieselben Prüfungen wie unten, dazu eine Änderung kommt über
   `/ws/changes` auf 8440 und 8441 an (rund 65 ms); nur noch zwei Server.
3. ✅ Dasselbe im Docker-Image (eigener Testcontainer und -volume): nur noch 8000/8001, Live-Updates auf
   beiden Ports.
4. Installer nicht von Hand getestet; das gehört zum nächsten Release.

**08.12.2026, nach 0.6.0, Prüfbuild des Umbaus** (gzip, WAL-Modus, direkte Aufrufe statt HTTP zwischen den
Teilen, Datenbankzugriffe in Worker-Threads). Ohne Änderungen an `wyrmdesk.spec` und den Requirements:

1. ✅ `pyinstaller wyrmdesk.spec` und Inno Setup bauen (Prüf-Installer in einen Ordner außerhalb von `dist\`,
   damit `Wyrmdesk-Setup-0.6.0.exe` bleibt, wie es veröffentlicht wurde).
2. ✅ Gebaute App mit leerer Test-Datenbank: alle Seiten, Kampagne/Charakter/Monster/Encounter anlegen,
   Encounter auf die Anzeige (Karte folgt sofort), Antworten gzip-komprimiert, Sicherung herunterladen und
   wieder einspielen, Kampagne mit Encountern löschen, automatische Sicherung; Datenbank im WAL-Modus.
3. ✅ Dasselbe im Docker-Image (eigener Testcontainer und -volume), dort auch ein alter Port.
4. Installer nicht von Hand getestet; das gehört zum nächsten Release.

**07.12.2026, Version 0.6.0** (Tag `v0.6.0`, gleiche Werkzeuge wie 0.1.0). Ohne Änderungen an
`wyrmdesk.spec`:

1. ✅ `build-windows.bat` baut `dist\packages\Wyrmdesk-Setup-0.6.0.exe` (27 MB), ProductVersion „0.6.0“.
   Das Anschlagbrett (`player_static/board.js`, `wood.js`) und `battlemap/monster_spells.py` sind im Build.
2. ⚠️ Der erste Build startete nicht (`ModuleNotFoundError: segno`): Das venv war älter als die neue
   Abhängigkeit `segno` (QR-Code). Nach `pip install -r …` (siehe „Einmalig einrichten“) baute PyInstaller
   trotzdem wieder ohne `segno`, weil es seine Analyse aus `build\wyrmdesk\` wiederverwendet. Darum: nach
   neuen Abhängigkeiten das venv auffrischen **und** `build\wyrmdesk\` löschen, dann bauen.
3. ✅ Gebaute App (`dist\wyrmdesk\wyrmdesk.exe`) mit leerer Test-Datenbank gestartet: alle Teile antworten
   (`/`, `/tracker/`, `/map/`, `/handbuch/`, `/beamer/`, `/spieler/`, `board.js`, `wood.js`).
4. ✅ Installer von Hand getestet (Windows und Linux), alles in Ordnung.

**30.11.2026, Version 0.5.0** (Tag `v0.5.0`, gleiche Werkzeuge wie 0.1.0). Ohne Änderungen an
`wyrmdesk.spec` und den Requirements:

1. ✅ `build-windows.bat` baut `dist\packages\Wyrmdesk-Setup-0.5.0.exe` (27 MB), ProductVersion „0.5.0“.
   Die neuen Dateien `battlemap/shared_static/light.js` und `weather.js` (Kopien aus Wyrmforge) sind im
   Build; der Ordner stand schon in `datas`.
2. ✅ Die Neuerungen vorher mit dem Quellcode in einer Testinstanz geprüft (Import aus Wyrmforge, Licht,
   Dunkelsicht, Wetter, Blitz, Stockwerke, Aufdecken von Fallen), nicht in der App.
3. ✅ Installer von Hand getestet: Installation über 0.4.0, alles in Ordnung.

Release 0.5.0 erschienen (auf GitHub mit den Linux-Paketen aus dem CI-Lauf zum Tag).

**29.11.2026, Version 0.4.0** (Tag `v0.4.0`, gleiche Werkzeuge wie 0.1.0). Ohne Änderungen an
`wyrmdesk.spec` und den Requirements:

1. ✅ `build-windows.bat` baut `dist\packages\Wyrmdesk-Setup-0.4.0.exe` (27 MB), ProductVersion „0.4.0“.
   Das neue Modul `battlemap/links.py` ist im Build (normaler Import, kein `hiddenimports` nötig).
2. ✅ Die Neuerungen vorher in der App aus dem Quellcode (`launcher.py`) mit echten Daten getestet:
   Spielertokens bleiben beim Encounter-Wechsel stehen, vorbereitete Kämpfe, „Tokens dieses Kampfes entfernen“.
3. ✅ Installer von Hand getestet: Installation über 0.3.0, alles in Ordnung.

Aus PowerShell heraus `build-windows.bat` mit vollem Pfad aufrufen
(`cmd /c "cd /d …\dmtool\desktop && call .venv\Scripts\activate.bat && call …\build-windows.bat"`),
sonst findet `cmd` die Datei nicht.

**28.11.2026, Version 0.3.0** (Tag `v0.3.0`, gleiche Werkzeuge wie 0.1.0). Ohne Änderungen an
`wyrmdesk.spec` und den Requirements:

1. ✅ `build-windows.bat` baut `dist\packages\Wyrmdesk-Setup-0.3.0.exe` (26 MB), ProductVersion „0.3.0“.
   Titelbild (`battlemap/player_static/embers.js`), Kopfzeilen-Anpassung (`nav.js`) und Notizen sind im Build.
2. ✅ Die Neuerungen vorher in der App aus dem Quellcode (`launcher.py`) getestet: Titelbild hochkant auf
   dem Beamer, Rückkehr an die letzte Stelle, Kopfzeile in schmalen Fenstern, Notizen, Auswahl nach dem
   Zauberbereich.
3. ✅ Installer von Hand getestet: Installation über 0.2.0, Start über das Startmenü, alles in Ordnung.

**28.11.2026, Version 0.2.0** (Tag `v0.2.0`, gleiche Werkzeuge wie 0.1.0). Ohne Änderungen an
`wyrmdesk.spec` und den Requirements:

1. ✅ `build-windows.bat` baut `dist\packages\Wyrmdesk-Setup-0.2.0.exe` (26 MB), ProductVersion „0.2.0“.
   Der neue Look (`shared_static/wyrmdesk.css` mit Schriften) und `app.campaign_file` sind im Build.
2. ✅ Installer von Hand getestet: läuft, darunter der neue Look in allen Teilen, die Kampagnen-Datei
   (Export einer Vorlage als Datei im App-Fenster, Einspielen über „Vorlage aus Datei…“).

Die Linux-Pakete zu 0.2.0 baut der CI-Runner beim Push des Tags.

**22.11.2026, Version 0.1.0, erster Build auf Windows 11** (Python 3.12, PyInstaller 6.22.3,
Inno Setup 6.7.3). Ohne Änderungen am Code:

1. ✅ Bauen klappt: `dist\wyrmdesk\` (67 MB), keine zusätzlichen `hiddenimports` nötig (Warnungen zu
   `pycparser.lextab`/`yacctab` und `tzdata` sind harmlos). Alle Teile antworten (`/`, `/tracker/`, `/map/`,
   `/handbuch/`, `/beamer/`, `/spieler/`), beide Fenster öffnen sich.
2. ✅ Ohne Konsole: per Doppelklick kein Konsolenfenster, Ausgabe in `%LOCALAPPDATA%\Wyrmdesk\wyrmdesk.log`.
   Aus einer Shell gestartet bleibt die Ausgabe in der Shell, das ist gewollt.
3. ✅ Datei-Eigenschaften: ProductName „Wyrmdesk“, FileVersion/ProductVersion „0.1.0“.
4. ✅ Inno Setup baut `dist\packages\Wyrmdesk-Setup-0.1.0.exe` (26 MB) ohne Warnungen. Stumm
   installiert (`/VERYSILENT /CURRENTUSER`) startet die App, Deinstallation entfernt Programm,
   Startmenü-Eintrag und Registry-Eintrag.
5. ✅ `.bat` und `.iss` mit CRLF.

6. ✅ Die ganze Liste unter „Testen“ mit dem Installer von Hand durchgegangen, alles in Ordnung
   (Installation, SmartScreen, Startmenü, Firewall, Sicherung, Handbuch, Vollbild, Update, Deinstallation).

Release 0.1.0 erschienen, mit den Linux-Paketen aus demselben Commit.

Was hier erledigt oder geändert wurde, in diesem Abschnitt festhalten und committen.

## Einmalig einrichten

Windows 10/11, 64 Bit. In PowerShell:

```powershell
winget install Git.Git
winget install Python.Python.3.12
winget install JRSoftware.InnoSetup
```

Python **3.12**, wie im Docker-Image und im Linux-Build (numpy 2.5 braucht ≥ 3.12; pythonnet, das
pywebview unter Windows nutzt, gibt es nicht für jede neuere Version). WebView2 bringt Windows 10/11
praktisch immer mit (über Edge); fehlt es, startet die App nicht: https://developer.microsoft.com/microsoft-edge/webview2/

Repo holen (oder `git pull`, wenn schon da), dann im Ordner `dmtool\desktop`:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r ..\backend\requirements.txt -r requirements.txt -r requirements-build.txt
```

Unter Windows **ohne** `--system-site-packages` (das braucht nur Linux für GTK). `requirements.txt`
zieht über pywebview automatisch `pythonnet` nach.

## Bauen

1. Erst ohne Build testen: `python launcher.py`. Zwei Fenster (Spielleiter, Beamer) müssen kommen.
   Daten landen in `%LOCALAPPDATA%\Wyrmdesk\`.
2. `build-windows.bat` (im aktivierten venv). Baut `dist\wyrmdesk\` und daraus den Installer
   `dist\packages\Wyrmdesk-Setup-<Version>.exe`. Die Version kommt aus `..\backend\app\VERSION`.
   **Welche Datei?** Nach dem Bauen gibt es drei ähnlich heißende `.exe`:

   | Datei | Was sie ist |
   |---|---|
   | `build\wyrmdesk\wyrmdesk.exe` | ❌ Zwischenstand von PyInstaller ohne Python-Laufzeit, meldet „Failed to load Python DLL“. Nie starten. |
   | `dist\wyrmdesk\wyrmdesk.exe` | Fertige App als loser Ordner, läuft ohne Installation (schneller Test nach dem Bauen). |
   | `dist\packages\Wyrmdesk-Setup-<Version>.exe` | ✅ **Der Installer**: zum Testen und Verteilen. Danach Wyrmdesk über das Startmenü starten (installiert nach `%LOCALAPPDATA%\Programs\Wyrmdesk\`). |
3. Startet die gebaute App nicht, mit sichtbarer Konsole neu bauen, damit der Fehler zu sehen ist:
   `set WYRMDESK_CONSOLE=1` und nochmals `build-windows.bat`. Sonst steht die Ausgabe in
   `%LOCALAPPDATA%\Wyrmdesk\wyrmdesk.log` (der Lauf davor in `wyrmdesk.log.1`).
4. Fehlt ein Modul (`ModuleNotFoundError` im Log/der Konsole): den Namen in `wyrmdesk.spec` unter
   `hiddenimports` ergänzen und neu bauen (bei pywebview unter Windows typisch: `clr`, `webview.platforms.edgechromium`,
   `webview.platforms.winforms`).

## Testen (mit dem Installer, nicht nur mit dist\wyrmdesk)

- Installer starten: kommt die SmartScreen-Warnung „Unbekannter Herausgeber“, ist das erwartet (die
  `.exe` ist nicht signiert): „Weitere Informationen“ → „Trotzdem ausführen“.
- Installation ohne Adminrechte, Startmenü-Eintrag „Wyrmdesk“ mit Icon.
- Start: Spielleiter- und Beamer-Fenster, kein Konsolenfenster.
- Windows-Firewall fragt beim ersten Start nach (Port 8441 für Beamer und Spieler im Netz):
  „Zugriff zulassen“ für private Netzwerke. Ohne das erreichen Handys/Tablets die Spieleransicht nicht.
- Einrichtung (⚙): unten „Wyrmdesk Version …“ mit der richtigen Nummer.
- Sicherung herunterladen (Speichern-Dialog) und wieder einspielen.
- Handbuch über „?“: öffnet im Browser beim passenden Kapitel.
- Beamer-Fenster: Klick/F11 Vollbild, Esc zurück.
- Dateieigenschaften von `wyrmdesk.exe` (Rechtsklick → Eigenschaften → Details): Version.
- Update: denselben Installer nochmals ausführen; Daten bleiben.
- Deinstallieren (Einstellungen → Apps): Programm weg, `%LOCALAPPDATA%\Wyrmdesk\` (Daten) bleibt.

## Danach

- Korrekturen committen (Deutsch, `Native App: …`), `dist\` und `build\` nie (stehen in `.gitignore`), pushen.
- Den Abschnitt „Stand“ oben nachführen.
- Den Installer nicht ins Repo: Beim Release holt `tools/release.py prepare` den vom Runner gebauten,
  siehe `LIESMICH.md` → „Versionen und Releases“. Den Tag `v<Version>` erst setzen, wenn die Pakete aus dem
  aktuellen Stand getestet sind; nach dem Tag den Installer des Runners aus `dist\release-<Version>\`
  noch einmal über die Vorversion installieren (Punkt 2 der Checkliste dort).
