# Wyrmdesk

Kampagnenbuch, Combat Tracker und Battlemap laufen in **einem** Container, die Charaktererstellung in
einem eigenen. Voraussetzung: Docker (z. B. Docker Desktop) läuft.

| Tool | Spielleiter | Anzeige |
|---|---|---|
| Kampagnenbuch | http://localhost:8440 | http://localhost:8441 (Handouts), http://localhost:8441/spieler/ |
| Combat Tracker | http://localhost:8440/tracker/ | http://localhost:8441/anzeige/tracker/ |
| Battlemap | http://localhost:8440/map/ | http://localhost:8441/beamer/ (Beamer) |

Die alten Adressen (:8420, :8421, :8430, :8431) gibt es nicht mehr. Lesezeichen und Stream-Deck-Webhooks
zeigen auf :8440 bzw. :8441; die aktuellen Webhook-Adressen nennen der Reiter „Anzeige“ im Tracker und
„⚙ Einrichtung“ in der Battlemap. Alles liegt in
**einer** Datenbank (`/data/dmtool.db`) mit **einem** Backup (⚙ Einrichtung im Kampagnenbuch); die
„Sicherung“-Knöpfe in Tracker und Battlemap führen dorthin. Die alten Datenbanken in `/data/combat`
und `/data/battlemap` wurden beim ersten Start einmal übernommen und bleiben unverändert liegen.
Oben in jeder Kopfleiste wechselt „📖 Kampagnenbuch | ⚔ Kampf | 🗺 Karte“ zwischen den drei Teilen;
die Kampagne wählt man im Kampagnenbuch, im Tracker oder in der Karte, alle drei zeigen dieselbe.
Die Karte listet nur die Szenen dieser Kampagne; neue Szenen gehören automatisch zu ihr. Szenen von
vor der Zuordnung stehen unter „Ohne Kampagne“ und kommen mit „→“ in die gewählte Kampagne;
„Nächste/vorherige Szene“ (Stream Deck) blättert nur innerhalb der Kampagne.

## Wo welche Daten liegen

Das Kampagnenbuch ist die Quelle für Kampagnen, Spielercharaktere (Menü „Gruppe“, mit vollem
Charakterblatt), Bestiarium, Items und Zauber. Combat Tracker und Battlemap holen diese Daten von dort.
Der Tracker hält nur noch die Encounter mit ihren Kämpfern; ändert sich ein Charakter oder ein
Monsterbild im Kampagnenbuch, ziehen die Kämpfer in allen Encountern nach.

## Charakterblätter für Spieler

Unter http://localhost:8441/spieler/ wählen Spieler ihren Charakter aus einer Liste und sehen und
bearbeiten das volle Charakterblatt. „⚔ Kampfreihenfolge“ blendet die Anzeige des Trackers
(:8441/anzeige/tracker/) darüber ein. Die Liste zeigt die Charaktere der Kampagne, die
zuletzt im Tracker oder im Kampagnenbuch geöffnet wurde.
Vom Handy aus statt `localhost` die IP-Adresse des Laptops verwenden (am einfachsten: „📱 Spieler“ oben im
Kampagnenbuch zeigt die Adresse als QR-Code); die Adresse steht im Tracker
unter „Anzeige“. Es gibt keine Anmeldung, jeder im Netz kann jedes Blatt öffnen.

Speichern DM und Spieler dasselbe Blatt kurz nacheinander, fragt das zweite Speichern nach, ob die
andere Fassung überschrieben werden soll. Nur lesend geöffnete Blätter aktualisieren sich selbst.

Ohne „Bearbeiten“ ändern Spieler direkt: momentane und temporäre TP (Schaden nimmt zuerst die
temporären), verbrauchte Zauberplätze, Munition sowie kurze und lange Rast. Die TP gehören zum
Charakter und laufen mit seinen Kämpfern in allen Encountern gleich, egal ob sie im Tracker, auf der
Battlemap oder auf dem Blatt geändert werden. Neue Encounter starten mit den aktuellen TP.
Rüstung, Schild, Waffen, Ringe und wundersame Gegenstände werden im Inventar mit dem Punkt links
ausgerüstet. RK, Angriffe und Schaden rechnet das Blatt daraus nach den Regeln: Zweihandwaffe ohne
Schild, vielseitige Waffe (Häkchen „2H“) zweihändig nur ohne Schild, zwei Waffen nur wenn beide leicht
(die zweite als Bonusaktion ohne Attributsbonus auf den Schaden), höchstens zwei Ringe und drei
eingestimmte Gegenstände. Bekannte magische Gegenstände wirken mit (Ring/Umhang des Schutzes,
Armschienen der Verteidigung, Ogerkraft-Handschuhe usw.). Der Magier bereitet Zauber aus dem Zauberbuch
mit dem ★ vor. Zauber kommen aus der Zauberliste des Kampagnenbuchs (nur die der Klasse, bis zum
höchsten Grad, den die Stufe erlaubt). Unterstrichene Begriffe zeigen beim Antippen eine Erklärung.
Die Bewegungsrate rechnet das Blatt aus Volk, Klasse und Rüstung (in m, ft und Feldern à 1,5 m);
Talente oder Gegenstände kommen über die Anpassung dazu.

Klassen, Unterklassen, Völker und Hintergründe importiert das Kampagnenbuch aus den Wyrmdesk-Inhalten oder
von Open5e („⇩ Importieren“ auf jeder Seite der Bibliothek; SRD-Einträge mit deutschen Namen, 2014 und 2024 getrennt). Auf dem
Blatt werden sie per Dropdown gewählt; die Unterklassen passen sich der Klasse an. Bei den Attributen
trägt man die Grundwerte ein, die Boni von Volk und Hintergrund rechnet das Blatt dazu. Frei
verteilbare Punkte (z.B. Halbelf, Hintergründe 2024) wählt man unter „Attributserhöhungen“. Kein
Attribut steigt über 20, auch nicht durch Boni („+2 → 20 (max.)“). Ältere
Blätter behalten ihre Werte: Wird das Volk erkannt, gilt der Bonus als schon enthalten.

Talente (Feats) kommen ebenso von Open5e (Menüpunkt „Talente“; das SRD hat nur 18, darunter die
Herkunftstalente der 2024-Hintergründe) oder von D&D Beyond. Auf dem Blatt stehen sie unter „Merkmale
& Fähigkeiten → Talente“: aus der Liste wählen, Herkunft dazuschreiben („Stufe 4“). Das
Herkunftstalent des Hintergrunds übernimmt ein Klick („übernehmen“). Erhöht ein Talent ein Attribut
(„+1 Stärke oder Geschicklichkeit“), kommt der Punkt zu den „Attributserhöhungen“; alles andere,
was ein Talent bewirkt (Initiative, Zauber …), trägt man selbst ein. Der Stufenaufstieg bietet statt
der Attributserhöhung die Talente der Bibliothek an, die Charaktererstellung hat einen Schritt
„Talente“ (Herkunftstalent des Hintergrunds, Talentwahl beim Menschen 2024).

Gekaufte Unterklassen, Völker, Hintergründe und Talente von D&D Beyond kommen über „⇩ Importieren → D&D Beyond“
auf jeder Seite der Bibliothek dazu, ebenso Monster und magische Gegenstände aus den Anhängen von Abenteuern. Einmalig das Lesezeichen „📋 DDB kopieren“ von dort in
die Lesezeichenleiste ziehen (ein älteres „📋 DDB-Unterklassen kopieren“ kann gelöscht werden). Dann
im eigenen Browser bei D&D Beyond angemeldet eine Klassenseite (für deren Unterklassen, z.B.
`dndbeyond.com/classes/2-cleric`) oder die Seite eines Volks (`dndbeyond.com/species/13-dwarf`),
Hintergrunds oder Talents öffnen, das Lesezeichen anklicken, im Kampagnenbuch einfügen und „Vorschau zeigen“.
Völker, Hintergründe und Talente haben je eine eigene Seite; mehrere
kann man nacheinander kopieren und untereinander einfügen. Alternativ die Seiten speichern (Strg+S)
und die Dateien wählen. Das Kampagnenbuch ruft D&D Beyond nie selbst ab. Es zeigt, was es gefunden
hat; schon vorhandene Einträge (z.B. die SRD-Fassung von Open5e) werden ausgelassen, bis man
in der Vorschau „ersetzen“ oder „als Kopie dazu“ wählt. Die Stufen der Unterklassen-Merkmale liest es aus dem Text („Starting
at 6th level“). Ob 2014 oder 2024 gilt, schätzt es bei Unterklassen aus den „Legacy“-Markierungen,
bei Hintergründen daraus, ob sie Attributswerte und ein Talent geben, bei Talenten aus der Zeile
„General Feat (Prerequisite: …)“, die nur 2024-Talente haben, bei Völkern aus der „Legacy“-Markierung
der Seite; vor dem Import prüfen. Untervölker (2014, z.B. Hügelzwerg) werden eigene Einträge mit
allen Merkmalen ihres Volks, wie beim Open5e-Import; ersetzt ein Untervolk laut Text ein Merkmal
(„Variant Human … replace the human's Ability Score Increase trait“), fällt dieses weg. 2024-Völker
haben statt Untervölkern eine Abstammung zur Wahl (Elf: Drow, High Elf, Wood Elf; Gnom: Forest, Rock;
Tiefling: Abyssal, Chthonic, Infernal); jede davon wird zusätzlich ein eigener Eintrag unter dem Volk,
mit nur ihrer Zeile der Abstammungstabelle, damit man z.B. den Wood Elf direkt wählen kann. Das
Lesezeichen erkennt Volksseiten von selbst; ein schon in die Leiste gezogenes muss dafür einmal
neu gezogen werden.

Gekaufte Abenteuer von D&D Beyond (z.B. Lost Mine of Phandelver) kommen kapitelweise in die offene
Kampagne: ⚙ Einrichtung → „Abenteuer von D&D Beyond“ → „📖 Kapitel in diese Kampagne importieren“.
Auf D&D Beyond angemeldet eine Kapitelseite öffnen (`dndbeyond.com/sources/dnd/lmop/goblin-arrows`),
dasselbe Lesezeichen „📋 DDB kopieren“ anklicken und einfügen. Karten gibt es nur mit der gespeicherten
Seite: Strg+S „Webseite, komplett“, dann die .html-Datei und die Kartenbilder aus dem Ordner „…_files“
zusammen wählen. Die Vorschau zeigt jede Überschrift mit einem Vorschlag, der sich pro Zeile ändern
lässt: das Kapitel wird eine geplante Session (Vorbereitung: Einstiegstext und allgemeine Texte des
Kapitels, darunter Verweise auf alle seine Abschnitte, NPCs, Quests und Karten), Abschnitte (Goblin Ambush,
Cragmaw Hideout) kommen unter „Kapitel“, nummerierte Bereiche („1. Cave Mouth“) darunter, „Roleplaying Sildar“
ein NPC; Zwischentitel wie Developments und Treasure bleiben Text im Eintrag darüber. Vorlesetexte
und Kästen stehen als hervorgehobene Zitate im Text, Verweise zwischen Abschnitten werden
`[[Verweise]]`, Karten Handouts (und Bild ihres Orts). Statt neu anzulegen kann jede Zeile in einen
vorhandenen Eintrag gehen (z.B. den eigenen „Phandalin“): der Buchtext kommt dann unter den eigenen,
Bild und „Liegt in“ nur, wenn er noch keine hat. Alles bleibt „den Spielern unbekannt“, bis man es
freigibt; ein zweiter Import desselben Kapitels erkennt die Einträge wieder und verdoppelt nichts.
Gespeicherte Seiten im Hauptordner des Repos ignoriert Git.

Die Anhänge gehen genauso (`…/lmop/appendix-a-magic-items`, `…/lmop/appendix-b-monsters`): jeder
Werteblock wird ein Monster im Bestiarium (RK, TP, HG, Gesinnung, Attribute, Rettungswürfe, Fertigkeiten,
Merkmale, Aktionen, Reaktionen, legendäre Aktionen; die Beschreibung aus dem Buch mit Varianten, Lair und
Madness zugeklappt auf dem Werteblatt, das Bild mit der gespeicherten Seite; die Notizen bleiben frei),
jeder magische Gegenstand einer in der Bibliothek (Typ aus dem Namen geraten, Einstimmung aus dem
Text; die Seltenheit nennt das Buch nicht). Bestiarium und Bibliothek gelten für alle Kampagnen. Was
dort schon so heisst (etwa von Open5e), wird vorgeschlagen wegzulassen und lässt sich in der Vorschau
„ersetzen“; was schon einmal von D&D Beyond kam, wird ersetzt, eigene Notizen bleiben. Die Regeltexte
der Anhänge sind „weglassen“. Werteblöcke mitten in einem Kapitel erscheinen als eigene Zeile.

Die Liste „📑 Kapitel“ zeigt die importierten Abschnitte nach Kapitel getrennt (feine Überschrift,
z.B. „Part 1: Goblin Arrows“, in der Reihenfolge der Sessions), eigene darüber unter „Ohne Kapitel“.
Innerhalb eines Kapitels stehen sie in der Reihenfolge des Buchs, sonst nach Namen mit Zahlen in
natürlicher Folge (2 vor 10). Abschnitte mit Unterabschnitten lassen sich mit ▸/▾ auf- und zuklappen,
Kapitel mit einem Klick auf ihre Überschrift; das merkt sich der Browser, der Weg zum offenen Eintrag
bleibt immer offen. (In der Datenbank heissen sie weiter `type='location'`.)

„🏰 Orte“ sind die wirklichen Orte der Welt, von Hand angelegt: jeder mit einer Art, die sein Icon
bestimmt (🗺 Land, 🏞 Region, ⛰ Gebirge, 🌲 Wald, 🌊 Gewässer, 🌾 Wildnis, 🏙 Stadt, 🏘 Dorf, 🧱 Viertel,
🏰 Burg, 🏠 Gebäude, 🍺 Taverne, ⛪ Tempel, 🛒 Laden, 🗼 Turm, 🏚 Ruine, 🪨 Höhle, 🕳 Dungeon; ohne Art 📍),
und „Liegt in“ für die Ordnung Land → Stadt → Gebäude. NPCs (Aufenthaltsort), Fraktionen (Sitz) und
Gegenstände (Im Besitz von) können auf Orte wie auf Kapitel-Abschnitte zeigen.
Kapitel, die vor dieser Änderung als Quest importiert wurden: einmal neu importieren, dann entsteht
die Session (die Quest kann man danach löschen).

„⬆ Stufenaufstieg“ (Spielerseite und Kampagnenbuch) führt Schritt für Schritt zur nächsten Stufe:
Übersicht der neuen Merkmale, Unterklasse (wenn fällig), Attributserhöhung oder Talent (auf den
Stufen dafür), Trefferpunkte (Durchschnitt oder Würfeln), neue Zauber, Abschluss. „Weiter“ geht erst,
wenn der Schritt erledigt ist; erst „Abschliessen“ speichert.

## Starten und stoppen

In diesem Ordner:

```
docker compose up -d --build
docker compose down
```

`down` stoppt nur. Die Daten liegen in den Docker-Volumes `dnd-local_combattracker_data`,
`dnd-local_battlemap_data` und `dnd-local_dmtool_data` und bleiben erhalten.
Nie `docker compose down -v` ausführen: das löscht die Volumes und damit alle Daten.

## Native App statt Docker (Kampagnenbuch)

Für Windows und Linux gibt es das Kampagnenbuch (mit Tracker und Battlemap) auch als native
App ohne Docker: `dmtool/desktop` baut mit PyInstaller aus demselben,
unveränderten Code (`dmtool/backend/app`) eine eigenständige `.exe` bzw. ein Linux-Programm. Zwei
Fenster statt Browser-Tabs: „Wyrmdesk – Spielleiter“ (Kampagnenbuch, Tracker, Battlemap in einem
Fenster) und „Wyrmdesk – Beamer“ (zieht man von Hand auf den Projektor/zweiten Bildschirm, dort
per Klick ins Bild oder F11 randloses Vollbild, Esc beendet es). Die Spieleransicht bleibt eine normale Webseite im LAN
(`http://<Rechner-IP>:8441/spieler/`), von jedem Gerät im Netzwerk aus im eigenen Browser erreichbar.
Die Adresse muss niemand heraussuchen: „📱 Spieler“ oben im Kampagnenbuch zeigt sie als QR-Code zum Scannen (auf Wunsch auch auf dem Beamer, per Stream Deck ein- und ausblendbar).
Die App nutzt dieselben Ports wie der Docker-Stack (8440 Spielleiter, 8441 Beamer/Spieler), beide
zugleich laufen also nicht; die App meldet das beim Start. Den Spielleiter-Teil (8440) erreicht nur
der eigene Rechner.

Die Daten liegen dabei nicht in einem Docker-Volume, sondern unter `~/.local/share/Wyrmdesk/`
(Linux) bzw. `%LOCALAPPDATA%\Wyrmdesk\` (Windows). Build-Anleitung: `dmtool/desktop/README.md`.
Voraussetzung ist die System-eigene Web-Engine (Windows: WebView2, meist über Edge vorhanden;
Linux: WebKitGTK, meist Teil des Desktop-Unterbaus) - `pywebview` bringt anders als Electron keine
eigene mit. Fertige Pakete (Windows-Installer, `.deb` und AppImage) liegen auf
[wyrmdesk.ch](https://www.wyrmdesk.ch/de/download) und bei den
[Releases](https://github.com/OldNr7/Wyrmdesk/releases). Sie sind nicht digital signiert, Windows warnt
deshalb beim ersten Start. Schritt für Schritt steht die Installation im Handbuch, Kapitel 2.

## Daten übernehmen

In jedem Tool unter „⚙ Einrichtung → Datensicherung“ eine Sicherung herunterladen und im anderen
Tool über „Sicherung wiederherstellen“ einspielen. Reihenfolge: zuerst das Kampagnenbuch (Kampagnen,
Charaktere, Bibliothek), dann den Combat Tracker (Encounter), zuletzt die Battlemap.

Stände von vor dem Umzug der Charaktere und der Bibliothek: Tracker-Sicherung einspielen, dann im
Kampagnenbuch unter „⚙ Einrichtung → Combat Tracker“ einmalig „Charaktere und Bibliothek aus dem
Tracker übernehmen“. Das geht nur, solange Charaktere, Bestiarium, Items und Zauber dort noch leer sind.

## Kampagnenvorlagen (dieselbe Kampagne mit einer anderen Gruppe)

„⚙ Einrichtung → Vorlagen → Kampagne als Vorlage sichern…“ legt einen Schnappschuss der offenen
Kampagne an: Einträge, Sessions, Zeitleiste, Charaktere, Encounter des Trackers und Szenen der
Battlemap (mit eigenen Kopien der Kartenbilder). Die Kampagne selbst bleibt unverändert, die Vorlage
auch, wenn man an der Kampagne weiterarbeitet oder sie löscht. Aus einer Vorlage entsteht beliebig oft
eine neue Kampagne: „Neue Kampagne daraus…“ in der Liste, oder „+ Neue Kampagne…“ und dort „Aus
Vorlage“ wählen. Dabei wählbar:

- **Spielstand zurücksetzen** (vorgewählt): nichts den Spielern bekannt, alle Sessions wieder geplant
  ohne Rückblick und Notizen, Zeitleisten-Ereignisse gespielter Sessions weg, Nebel wieder zu,
  Encounter in Runde 1 mit vollen TP und ohne Initiative. Vorbereitungen, Texte, Bilder bleiben.
- **Spielercharaktere übernehmen** (nicht vorgewählt): sonst bleiben die Charaktere der anderen Gruppe
  weg, mit ihren Gruppe-Einträgen, ihren Plätzen in den Encountern und ihren Spielfiguren auf den Karten.

Bestiarium, Gegenstände und Zauber gelten ohnehin für alle Kampagnen und werden nicht kopiert.
Vorlagen stecken in der Datenbank und damit in jeder Sicherung.

## Automatische Sicherungen

Jedes Tool legt selbst Sicherungen in `backups\auto` ab (`combattracker-auto-…zip`,
`battlemap-auto-…zip`, `dmtool-auto-…zip`), im selben Format wie „Sicherung herunterladen“:
beim Start und danach stündlich geprüft, aber nur wenn sich seit der letzten Sicherung etwas
geändert hat und diese mindestens 12 Stunden alt ist. Pro Tool bleiben die neuesten 14 erhalten.
Wiederherstellen wie oben über „Sicherung wiederherstellen“. Den Ordner ab und zu auf ein anderes
Laufwerk kopieren, dann übersteht er auch einen Defekt des Rechners.

## Versionen und Releases

Wyrmdesk hat eine Versionsnummer für alles (Kampagnenbuch, Charaktererstellung, native App), nach
[Semantic Versioning](https://semver.org/lang/de/); was sich geändert hat, steht in
[CHANGELOG.md](CHANGELOG.md). Die laufende Version zeigt das Kampagnenbuch unten in der Einrichtung,
die Charaktererstellung unten in der Verwaltung.

Jede Sicherung merkt sich die Version, die sie erstellt hat (`wyrmdesk.json` in der ZIP-Datei).
Stammt eine Sicherung aus einer neueren Version als der laufenden, fragt das Wiederherstellen
vorher nach: Besser zuerst Wyrmdesk aktualisieren.

Ein Release:

1. Beide Testsammlungen grün (`python -m pytest` in `dmtool/backend` und `charcreator/backend`, darunter
   `test_upgrade.py` mit den Datenbanken aller früheren Versionen), `python tools/check-i18n.py` ohne
   Lücken, `sh tools/check-shared.sh` ohne Abweichung.
2. Vor dem Tag die Pakete aus dem aktuellen Stand testen: Linux mit `sh dmtool/desktop/build-linux-packages.sh`
   und `sh dmtool/desktop/test-linux-packages.sh` (beides braucht nur Docker), Windows nach
   `dmtool/desktop/WINDOWS.md`. Was hier noch auffällt, kostet keine neue Nummer.
3. In `CHANGELOG.md` den Abschnitt „Unveröffentlicht“ zur neuen Nummer machen. Er wird wörtlich der Text
   der Release-Seite.
4. Die Nummer in `VERSION` (Repo-Root) eintragen, dann `sh tools/check-shared.sh --copy` (kopiert sie
   in beide Services).
5. Committen, Tag setzen und pushen: `git tag -a v0.1.1 -m "Wyrmdesk 0.1.1"`, `git push origin main v0.1.1`.
   Ein Runner baut daraus die Linux-Pakete und testet sie auf mehreren Distributionen
   (`.gitea/workflows/linux-pakete.yml`), ein anderer den Windows-Installer.
6. `python tools/release.py prepare`: prüft Version, Tag und Bauläufe, holt die drei Pakete, schreibt den
   Text der Release-Seite, baut den Commit für GitHub (ein Commit pro Version, ohne die internen Dateien,
   durchsucht nach privaten Angaben) und legt alles mit einer Checkliste für die restlichen Schritte in
   `dmtool/desktop/dist/release-<version>/` ab. Danach `push` (öffentlich, fragt vorher) und, wenn die
   Release-Seite auf [GitHub](https://github.com/OldNr7/Wyrmdesk/releases) und die Website stehen, `check`.
   Einmal pro Rechner einrichten: siehe Kopf von `tools/release.py`.
7. Die Datenbanken dieser Version für die Update-Tests festhalten (`tools/upgrade-data.py`, steht in der
   Checkliste) und committen.

## Wyrmdesk-Inhalte (SRD mit deutschen Texten)

Statt direkt von Open5e lässt sich die Bibliothek aus den **Wyrmdesk-Inhalten** füllen: dasselbe SRD
(5.1 und 5.2), als Dateien auf wyrmdesk.ch, mit deutschen Texten für den Übersetzungsspeicher. In
jeder Bibliotheksseite „⇩ Importieren → Wyrmdesk-Inhalte“ wählen, auf Wunsch alle Bereiche auf einmal. Ein
DeepL-Schlüssel ist dafür nicht nötig; Monster bekommen bei deutscher Oberfläche gleich den deutschen
Wertekasten. Ein erneuter Import überspringt Vorhandenes und bringt neue Übersetzungen mit.

Die Adresse ist `https://www.wyrmdesk.ch/inhalte/srd/`; zum Testen gegen eine andere Website
`WYRMDESK_CONTENT_URL` setzen (z. B. in der `.env`).

Erzeugt werden die Dateien mit `tools/srd_export.py` (Python-Umgebung des Kampagnenbuchs, z. B.
`dmtool/desktop/.venv`), Ziel ist der Ordner `inhalte/srd` im Website-Repo. Das Skript holt die
Einträge mit dem Open5e-Import des Kampagnenbuchs, nimmt vorhandene deutsche Zeilen aus früheren
Läufen und auf Wunsch aus der Datenbank eines Kampagnenbuchs (`--memory`, nur lesend, nur Zeilen, die
im SRD vorkommen) und übersetzt den Rest mit DeepL (`DEEPL_API_KEY`, höchstens `--max-chars` Zeichen
pro Lauf). Waffen und natürliche Angriffe haben feste deutsche Namen (`FIXED_TERMS` in
`translate.py`); sie gehen als Korrekturen mit und ersetzen beim Import auch ältere Fehlübersetzungen
(„Club“ → „Verein“).

```
dmtool/desktop/.venv/bin/python tools/srd_export.py --out ../wyrmdesk-webseite/inhalte/srd \
    --memory ~/.local/share/Wyrmdesk/dmtool.db --max-chars 450000
```

Dabei entsteht auch `charaktererstellung.json`, das Inhaltspaket für die offene Charaktererstellung
(Klassen, Völker, Hintergründe, Talente, Gegenstände und Zauber mit deutschen Texten, nur SRD). Das
Skript baut es in einer frischen, temporären Kampagnenbuch-Datenbank mit dem Code des Kampagnenbuchs.

## Bibliotheksdatei (Einträge weitergeben)

„⇧ Exportieren“ auf jeder Seite der Bibliothek schreibt ausgewählte Einträge in eine JSON-Datei
(`….wyrmdesk.json`), „⇩ Importieren → Datei oder Text“ liest sie wieder. Bilder und die deutschen Texte der
Einträge stecken in der Datei. Man kann sie auch von Hand oder mit einem Skript schreiben; nötig ist nur der Name, bei
Monstern dazu `max_hp` und `ac`, bei Unterklassen die Klasse (`parent`, englisch):

```json
{
  "format": "wyrmdesk-bibliothek",
  "name": "Mein Sumpf",
  "entries": {
    "monsters": [{
      "name": "Moorlauerer", "max_hp": 45, "ac": 13, "initiative_bonus": 1, "challenge_rating": "2",
      "creature_type": "monstrosity",
      "stat_block": {
        "size": "Medium", "speed": "30 ft., swim 30 ft.",
        "abilities": {"str": 16, "dex": 12, "con": 16, "int": 3, "wis": 12, "cha": 6},
        "special_abilities": [{"name": "Amphibisch", "desc": "Atmet Luft und Wasser."}],
        "actions": [{"name": "Biss", "desc": "+5 auf den Treffer, 7 (1W8 + 3) Stichschaden."}]
      }
    }],
    "items": [{"name": "Schilflampe", "item_type": "Wondrous item", "rarity": "rare", "requires_attunement": true,
               "desc": "Sie leuchtet unter Wasser."}],
    "feats": [{"name": "Sumpfläufer", "desc": "Du ignorierst schwieriges Gelände im Moor."}]
  }
}
```

Bereiche: `monsters`, `items`, `spells`, `classes`, `subclasses`, `races`, `backgrounds`, `feats`. Wie die übrigen
Felder heissen, zeigt am einfachsten ein Export. Beschädigte Einträge lässt der Import weg und nennt sie.

## Deutsche Übersetzung der Bibliothek (DeepL)

Die Texte von Klassen, Unterklassen, Völkern, Hintergründen, Zaubern und Gegenständen sind
englisch (Open5e). Das Kampagnenbuch kann sie mit DeepL übersetzen; die Originale bleiben dabei
erhalten, die deutschen Texte kommen als zusätzliche Felder dazu.

1. Bei [DeepL](https://www.deepl.com/pro-api) ein Konto für „DeepL API Free“ anlegen (gratis,
   500 000 Zeichen pro Monat; DeepL verlangt zur Prüfung eine Kreditkarte, belastet aber nichts).
   Den API-Schlüssel kopieren (endet auf `:fx`).
2. Schlüssel als Umgebungsvariable `DEEPL_API_KEY` setzen:
   in einer Datei `.env` neben der `compose.yaml` (`DEEPL_API_KEY=…`, Vorlage `.env.example`),
   nicht einchecken; auf einem Server alternativ in der Umgebung des Stacks.
   Danach den Stack neu starten.
3. Im Kampagnenbuch ⚙ Einrichtung → „Deutsche Übersetzung“ → „Grundregeln, Zauber und
   Gegenstände übersetzen“. Das sind rund 500 000 Zeichen, also etwa ein Monatskontingent; ist es
   aufgebraucht, hält die Übersetzung an und macht nächsten Monat mit dem Rest weiter.
   „Alles übersetzen“ nimmt auch die Zusatzbücher dazu (insgesamt rund 950 000 Zeichen).
4. Falsche Übersetzungen in der Bibliothek mit ✎ korrigieren. Korrekturen werden nie mehr
   automatisch überschrieben; leer speichern bzw. „Maschinelle Übersetzung“ stellt die
   automatische wieder her.
5. Für die Charaktererstellung die Charakterinhalte neu exportieren und dort hochladen.

Die Übersetzungen liegen in der Datenbank des Kampagnenbuchs (Tabelle `translations`) und sind
damit in der normalen Sicherung enthalten.

**Kampagnentexte und Bestiarium.** Auch NPCs, Orte, Fraktionen, Gegenstände, Quests, Handouts, die
Vorbereitung von Sessions und die Monster lassen sich übersetzen, z.B. nach einem Kapitel-Import
von D&D Beyond. Anders als bei der Bibliothek **ersetzt** die Übersetzung hier den Text, weil man ihn
selbst weiterbearbeitet; das englische Original bleibt bei jedem Eintrag als „🇬🇧 Englisches
Original“ aufklappbar und lässt sich mit „Original wiederherstellen“ zurückholen. Auslösen:
„🌐 Auf Deutsch übersetzen“ unter dem Text eines Eintrags oder einer Session, das Häkchen „danach auf
Deutsch übersetzen“ im Kapitel-Import, oder in der Einrichtung „Diese Kampagne übersetzen“ bzw.
„Bestiarium übersetzen“. Vorher zeigt jede Variante die Zeichenzahl (ein Kapitel wie „Goblin Arrows“
hat rund 35 000). Geheimnisse und Notizen werden nie übersetzt, Namen von Einträgen bleiben, wie
sie sind ([[Verweise]] funktionieren weiter), Schon-Übersetztes wird übersprungen, und ein erneuter
Kapitel-Import hängt den englischen Text nicht wieder an. Bei Monstern bleiben die Sinne englisch
(„passive Perception“ wird dort ausgelesen), Werte und Würfel unverändert.

## Sprache der Oberfläche

Oben rechts in jeder Kopfzeile wählt man die Sprache (Deutsch/English). Die Wahl gilt für diesen
Browser (Cookie, für alle Teile auf demselben Rechner) und auch für die Meldungen des Servers.
Beamer und Anzeigen ohne Kopfzeile folgen dem Browser, in dem sie laufen.

Ohne Wahl gilt die Grundeinstellung: Deutsch, oder `UI_LANG=en` in der `.env` neben der
`compose.yaml` (danach `docker compose up -d`); für die Charaktererstellung in `charcreator/`, für
Kampagnenbuch, Tracker und Battlemap im Root bzw. `dmtool/`. Übersetzt ist alles: Charaktererstellung,
Kampagnenbuch mit Bibliothek und Einrichtung, Combat Tracker, Battlemap, Beamer- und Spieleransichten,
Charakterblatt und Stufenaufstieg, dazu die Fehlermeldungen des Servers.

Auf Englisch zeigen Bibliothekseinträge ihren englischen Namen und Text (die deutsche Übersetzung
nur, wo es kein Original gibt), Würfel heissen d6 statt W6. Was gespeichert wird, bleibt gleich:
eine Gesinnung etwa steht weiter deutsch in der Datenbank. Frei eingetippte Texte und neu
eingetragene Namen (Munition, Übungen der Klasse) kommen in der Sprache, die gerade eingestellt ist.
Die deutsche Übersetzung der Bibliothek mit DeepL gibt es nur auf Deutsch; auf Englisch ist sie
ausgeblendet, und SRD-Einträge aus Open5e behalten ihre englischen Namen.

Fehlende englische Texte zeigt `python tools/check-i18n.py` (mit `--add` werden sie leer in die
Wörterbücher `lang/en.json` eingetragen; leere Einträge zeigen weiter den deutschen Text).

## Charaktererstellung: Datei, Druck und Teilen-Link

Auf jedem Charakterblatt der Charaktererstellung gibt es oben:
- **🖨 Drucken / PDF**: das Blatt auf einer A4-Seite (ohne die Knöpfe fürs Spiel), dahinter die Zauber
  des Charakters mit Beschreibung. Im Druckdialog des Browsers „Als PDF speichern“ wählen.
- **⇩ Datei**: der Charakter als `.wyrmdesk.json`, im selben Format wie der Export der Spielleitung.
- **🔗 Teilen**: ein Link nur für diesen Charakter (…/teilen/…), zum Herunterladen, ohne etwas ändern
  zu können. Der Spieler kann ihn zurückziehen.

Im Kampagnenbuch unter ⚙ Einrichtung → Charaktererstellung nimmt „⬆ Charaktere importieren“ die Datei,
das Feld darunter den Teilen-Link. Den Link ruft die Seite des Kampagnenbuchs selbst ab (der Browser,
nicht der Server), er funktioniert also auch in der nativen App, solange der Rechner ins Internet kommt.

## Charaktere laufend mit der Charaktererstellung abgleichen

Spieler bearbeiten ihre Charaktere auch zwischen den Sessions in der Charaktererstellung, das Kampagnenbuch
gleicht automatisch ab: beim Öffnen der Gruppenliste oder eines Charakters, kurz nach einer Änderung, bei
Beginn und Ende einer Session und beim Start. Haben beide Seiten dasselbe Feld geändert, entscheidet der DM.

Portrait und grosses Bild gehen mit, bis 10 MB (grössere bleiben im Kampagnenbuch). Wird ein Charakter auf einer
Seite gelöscht, bleibt er auf der anderen, und die Gruppenliste fragt, was geschehen soll. „Vom Abgleich lösen“
am Charakterblatt nimmt einen einzelnen Charakter aus. Wird eine Session auf „gespielt“
gesetzt, bekommt der Stand aller abgeglichenen Charaktere einen Namen im Verlauf (Schnappschuss). Der Verlauf liegt
nur in der Datenbank der Charaktererstellung: Ihre Sicherung gehört dazu. Hat sich die Bibliothek seit dem letzten Hochladen der
Charakterinhalte geändert, steht dort ebenfalls ein Hinweis; hochgeladen wird weiterhin von Hand.

Einrichten: in der Verwaltung der Charaktererstellung bei der Kampagne „Abgleich-Schlüssel erzeugen“ und die
drei angezeigten Werte (Adresse, Kampagnen-Token, Schlüssel) im Kampagnenbuch unter ⚙ Einrichtung →
Charakter-Abgleich eintragen. Die Verbindung baut immer der Server des Kampagnenbuchs auf (höchstens 3 s Wartezeit); eine Firewall
muss also nur den Weg vom Kampagnenbuch zur Charaktererstellung erlauben, nie umgekehrt. Der Schlüssel liegt im Klartext in `dmtool.db`, weil er für jeden Abgleich gebraucht wird - und
damit auch in jeder Sicherung dieser Datei. Beim Zurückziehen eines Schlüssels (in der Charaktererstellung)
alte Sicherungen des Kampagnenbuchs entsprechend behandeln. Läuft die Charaktererstellung unter HTTPS mit
einer eigenen CA (selbstsigniertes Zertifikat im Homelab), deren Datei über `SYNC_CA_BUNDLE` angeben; ohne
die Variable gilt die übliche Zertifikatsprüfung des Systems.

### Offener Modus (für alle, ohne Spielleitung)

Mit `OPEN_MODE=1` ist die Charaktererstellung für alle offen, z. B. als `charakter.wyrmdesk.ch`. Auf der
Startseite legt „Neuen Charakter erstellen“ eine eigene Sammlung an, deren Adresse der persönliche Link
des Spielers ist (Lesezeichen; bis zu 5 Charaktere). Termine und eigene Bilder gibt es dort nicht. Eine
Sammlung, die 30 Tage niemand geöffnet hat, wird samt Charakteren gelöscht.

Als Inhalte lädt die Instanz die Wyrmdesk-Inhalte (`charaktererstellung.json`, nur SRD) beim ersten Start
selbst und prüft sie täglich auf eine neue Fassung. In der Verwaltung lädt sie „Wyrmdesk-Inhalte laden“
auch von Hand. **Nicht** den Export der eigenen Bibliothek hochladen: der kann gekaufte Inhalte (D&D
Beyond) enthalten, und die wären dann öffentlich.

Betrieb als eigener Stack neben der normalen Charaktererstellung, mit eigener Datenbank:

```
cd charcreator
cp open.env.example open.env    # Passwort, Port, Fristen, Links zu Impressum/Datenschutz
docker compose -f compose.open.yaml --env-file open.env up -d --build
```

Davor ein Reverse Proxy mit HTTPS. Er muss die Adresse des Besuchers in `X-Forwarded-For` anhängen
(Nginx Proxy Manager tut das): Daran hängt die Begrenzung neuer Sammlungen pro Adresse und Stunde
(`OPEN_MAX_NEW_PER_HOUR`). Weitere Grenzen: `OPEN_MAX_COLLECTIONS` (alle zusammen), `OPEN_MAX_CHARACTERS`
(pro Sammlung), `OPEN_DAYS` (Frist). Die Datenschutzerklärung der Website muss die gespeicherten
Charaktere erwähnen.

## Betrieb auf einem Server

- Der Root-`compose.yaml` ist für den lokalen Betrieb gedacht. Auf einem Server läuft das Kampagnenbuch
  (mit Tracker und Battlemap) aus `dmtool/compose.yaml`, die Charaktererstellung als eigener Stack aus
  `charcreator/compose.yaml`. Einstellungen kommen aus einer `.env` neben der jeweiligen `compose.yaml`
  (Vorlage: `.env.example`).
- **Das Kampagnenbuch, der Tracker und die Battlemap haben keine Anmeldung.** Sie gehören ins eigene
  Netz (oder hinter einen Reverse Proxy mit Anmeldung), nie ungeschützt ins Internet.
- Die Charaktererstellung ist für Spieler gedacht und kann öffentlich erreichbar sein: Spieler kommen
  über einen persönlichen Link, die Verwaltung ist durch das Admin-Passwort geschützt (`ADMIN_PASSWORD`
  oder `ADMIN_PASSWORD_FILE`; ohne beides erzeugt sie beim ersten Start eines und schreibt es nach
  `/data/admin-password` und einmal ins Log). Davor gehört ein Reverse Proxy mit HTTPS.
