# Datenbanken von Wyrmdesk

Seit der Zusammenlegung der Tools teilen sich
Kampagnenbuch, Combat Tracker und Battlemap **eine** SQLite-Datei. Die Charaktererstellung hat ihre
eigene und tauscht nur per manuellem JSON-Export/Import aus.

| Tool | DB-Datei | Rolle |
|---|---|---|
| Kampagnenbuch (`dmtool`) mit Tracker (`app/combat`) und Battlemap (`app/battlemap`) | `/data/dmtool.db` | Kampagnen, Spielercharaktere, Bestiarium, Items, Zauber, Klassen/Völker/Hintergründe, **und** Encounter/Kämpfer, Szenen/Tokens |
| Charaktererstellung (`charcreator`) | `/data/charcreator.db` | Eigenständig, öffentlich erreichbar; Inhalte sind eine hochgeladene Kopie, Charaktere sind eigene Entwürfe |

Die früheren Dateien `combattracker.db` und `battlemap.db` (mit ihren Bildordnern, in den alten
Volumes unter `/data/combat` und `/data/battlemap`) hat `merge.py` beim ersten Start einmal kopiert;
sie werden seither nicht mehr geöffnet, aber auch nicht gelöscht. Vor dem Kopieren legt `merge.py`
`/data/before-merge.db` an.

## Gemeinsames Muster aller vier Schemas

- `app_settings` (`key`/`value`, Werte JSON-codiert) für Einstellungen, die nicht zu einer Kampagne/einem
  Datensatz gehören.
- `created_at`/`updated_at` als `TEXT` (`datetime('now')`); mehrere Tabellen tragen zusätzlich ein
  optimistisches `updated_at`-Versionsfeld, das ein Speichern mit veraltetem Stand ablehnt (409).
- Verschachtelte/variable Daten liegen als JSON in `TEXT`-Spalten (`stat_block`, `play_state`, `fields`,
  `calendar`, `data`, …), nicht in eigenen Tabellen.
- `schema.sql` wird bei jedem Start per `conn.executescript(...)` angewendet (`CREATE TABLE IF NOT
  EXISTS`, daher ungefährlich bei bereits existierender DB). Nachträglich hinzugekommene Spalten laufen
  über ein `MIGRATIONS`-Dict pro Tabelle, das fehlende Spalten per `ALTER TABLE ... ADD COLUMN` ergänzt
  (nur `dmtool`, `combattracker`, `battlemap` haben solche Migrationen; `charcreator` ist neu genug, dass
  es noch keine braucht).
- Die `characters`-Tabelle hat in `dmtool`, `combattracker` (Altlast, s. u.) und `charcreator` fast
  identische Spalten (`name`, `max_hp`, `ac`, `initiative_bonus`, `notes`, `stat_block`,
  `current_hp`/`temp_hp`/`play_state`/`state_updated_at`). Das ist bewusst so: Export/Import und die
  Sync-Aufrufe zwischen den Services verschieben diese Felder 1:1, ohne sie umzuformen.
- Die Trennung **Charakterblatt vs. Spielzustand** zieht sich durch: `max_hp`/`ac`/`notes`/`stat_block`
  ändern sich nur beim Bearbeiten des Blatts (mit Versionsprüfung über `updated_at`); `current_hp`,
  `temp_hp` und `play_state` (verbrauchte Zauberplätze, Munition, Ausrüstung, Rast-Verbrauch) ändern sich
  während des Spiels unabhängig davon und werden nie vom Sheet-Save überschrieben. Auch der
  Spielzustand ist gegen gleichzeitige Änderungen geschützt: die Spielerseite schickt bei
  `PUT …/play-state` den Stand mit, von dem sie ausging (`base`); weicht der gespeicherte inzwischen ab
  (zweites Gerät, Spielleiter), kommt 409 und die Seite lädt neu, statt zu überschreiben.

## Kampagnenbuch (dmtool)

| Tabelle | Zweck |
|---|---|
| `campaigns` | Eine Zeile pro Kampagne, inkl. Kalender (`calendar`) und aktuellem Spieldatum (`today`). |
| `entries` | Journal/Index: NPCs, Orte (`type='place'`, Art in `fields.kind`), Kapitel-Abschnitte aus dem Buchimport (`type='location'`, in der Oberfläche „Kapitel“), Fraktionen, Items, Quests, Handouts **und** `type='pc'`-Einträge, die nur Notizen/Verlinkung zu einem Charakter sind (`characters.entry_id`). Aus einem Abenteuer importierte tragen in `fields` ihre Stelle im Buch: `ddb_ref` (Überschrift), `ddb_chapter` (Kapiteltitel), `ddb_order` (Position im Kapitel). Quests: `focus` (in der Battlemap im Fokus) und `dm_log` (Spielnotizen des DM als JSON-Liste `{id, d, t, text}`, `quests.py`) sind eigene Spalten, keine `fields`, weil das Kampagnenbuch `fields` als Ganzes speichert. Rätsel (`type='riddle'`, `riddles.py`): Lösung, Hinweise, Material und Art der Lösung in `fields` (`solution`, `hints`, `material`: `pergament`, `stein`, `magisch`, `holz` oder `nebel`, `answer`: `zettel` oder `feld`), was am Tisch geschah in `play` (`hints`: Zahl der freigegebenen Hinweise; Lösungsfeld, wenn `fields.answer` = `feld`: `revealed` aufgedeckte Stellen der Lösung, `guesses` Antworten der Spieler `{t, text, ok}`, `last` die letzte für den Beamer), Notizen ebenfalls in `dm_log`. |
| `sessions` | Sitzungsprotokolle; `encounter_ids` verweist auf `encounters.id`. `ddb_ref`: aus welchem Kapitel eines D&D-Beyond-Abenteuers die Session stammt (Buchimport, `book_import.py`). `tracker_session_id` stammt aus dem einmaligen Import der alten Tracker-Sessions. |
| `events` | Zeitstrahl-Ereignisse im Kampagnendatum. |
| `documents` | Diverse Dokumente einer Kampagne: PDFs und Bilder (Datei unter `/uploads/`), Texte, Tabellen. |
| `characters` | Die eigentlichen, kampffähigen Charakterblätter: `max_hp`, `ac`, `initiative_bonus`, `notes`, `stat_block` (JSON), plus Spielzustand `current_hp`/`temp_hp`/`play_state`/`state_updated_at`. `avatar_path` zeigt auf `uploads/…`. |
| `custom_monsters`, `custom_items`, `custom_spells` | Bestiarium, Gegenstände, Zauber — kampagnenübergreifend. Jedes Monster hat im `stat_block` die Grösse (`size`: `Tiny` … `Gargantuan`, `null` wenn unbekannt; ältere Einträge einmal von Open5e ergänzt, `library.fill_monster_sizes`). Monster aus dem D&D-Beyond-Buchimport (`source='ddb'`) tragen im `stat_block` zusätzlich `saving_throws`, `skills`, `alignment` und `description` (Buchtext als Markdown). Gegenstände tragen ihre Werte im `stat_block` (JSON): Waffen `weapon`, Rüstungen `armor`, dazu `cost` und `weight` (Pfund pro Stück, Zahl oder Text wie `"3 lb."`). Die Ausrüstung aus den Wyrmdesk-Inhalten (5e-bits, `tools/srd_export.py`) hat zusätzlich `name_de` (deutscher Name), `ruleset` (`2014`/`2024`), bei Munition `bundle` (Stück pro Preis), bei Paketen `contents` (`[{name, qty}]`, englische Namen der Liste) und, wo die Regeln 2024 anderes einpacken, `contents_2024`; ein Paket wiegt, was darin ist. Das Charakterblatt liest Gewicht, deutschen Namen und Paketinhalt nur von hier. |
| `campaign_templates` | Kampagnenvorlagen (`templates.py`): Schnappschuss einer Kampagne als JSON in `data` (Einträge, Sessions, Ereignisse, Charaktere, Encounter mit Kämpfern, Szenen mit Tokens, mit den alten Ids). Kartenbilder und Nebelmasken als eigene Kopien `tpl-…` im Ordner `maps`, gelöscht mit der Vorlage. Eine Kampagne daraus bekommt neue Ids, Verweise werden umgeschrieben. |
| `char_options` | Klassen, Unterklassen, Völker, Hintergründe, Talente für das Charakterblatt (`kind`, `name`/`name_en`, `parent`, `is_2024`, `data` JSON, `desc`). |
| `library_imports` | Die letzten Importe in die Bibliothek (`library_import.py`), damit sich ein ganzer Import rückgängig machen lässt: was dazukam und wie ersetzte Einträge vorher aussahen. |
| `encounters` | Kämpfe (Tracker): `campaign_id`, Runde, aktueller Zug (`current_combatant_id`). |
| `combatants` | Die Kämpfer eines Encounters (`source`: `roster` mit `ref_id` = `characters.id`, `custom` mit `ref_id` = `custom_monsters.id`, `open5e`, `manual`). Monster sind **Kopien** mit eigenen TP. |
| `combatant_view` (View) | Was der Tracker liest: Für `source='roster'` kommen TP, temporäre TP, RK, Initiativebonus, Werte und Bild **aus `characters`**; ein Kämpfer der Gruppe ist also der Charakter selbst. Die eigenen Spalten gelten nur, wenn der Charakter fehlt (gelöscht: dann wird der Kämpfer `manual` mit dessen letzten Werten). |
| *Übersetzt (DeepL)* | Kampagnentexte werden ersetzt, das Original bleibt: `entries.fields.body_en`/`summary_en`, `sessions.prep_en`, `custom_monsters.stat_block_en` (`content_translate.py`). |
| `scenes`, `tokens` | Battlemap: Karte, Raster, Nebel, Wände, Sicht, Zauberflächen; `scenes.campaign_id` ordnet eine Szene einer Kampagne zu (NULL: noch keiner, erscheint in jeder). Tokens mit optionalem `combatant_id`. |
| `app_settings` | Einstellungen; Tracker unter `tracker.<key>` (angezeigter Encounter, Stream-Deck-Zähler), Battlemap unter `map.<key>` (PPI, Rotation, Keystone, Blackout, …), Kampagnenbuch ohne Präfix, `merge.done` als Marker der Zusammenführung. |

Dateien liegen daneben: `uploads/` (Kampagnenbuch), `avatars/` (ältere Tracker-Porträts), `maps/`,
`tokens/` und `beamer_images/` (Battlemap, „Bild statt Battlemap“). Das Backup (`/api/backup`) enthält die
Datenbank und alle fünf Ordner.

## Charaktererstellung (charcreator)

| Tabelle | Zweck |
|---|---|
| `campaigns` | Eine Zeile pro Einladungslink (`token`, zufällig, Teil der URL `/k/<token>/`). |
| `char_options`, `items`, `spells` | **Kopie** von `dmtool.char_options`/`custom_items`/`custom_spells`, per Admin-Upload (`POST /api/admin/content`) komplett ersetzt — kein Live-Abgleich. |
| `characters` | Charakterentwürfe der Spieler, gleiche Spaltenform wie `dmtool.characters` plus `player_name`, `status` (`draft`/`fertig`) und `exported_at`. |
| `character_revisions` | Versionen jedes Charakters (`sync_uid`, `rev` fortlaufend, `author`, `snapshot` als JSON). `label`/`label_by`: Schnappschuss, ein Name an einer Version. `restored_from`: entstand durch Wiederherstellen. Beim Speichern ausgedünnt: älter als 90 Tage bleibt die letzte pro Tag, dazu die erste, Schnappschüsse und Bezugsversionen. |

## Wie die Teile zusammenspielen

Kampagnenbuch, Tracker und Battlemap laufen in einem Prozess (`dmtool/backend/app/run.py`) auf einer
Datenbank:

- **Ein Kämpfer der Gruppe ist der Charakter.** Schaden oder Heilung im Tracker schreibt
  `characters.current_hp`/`temp_hp` (`set_character_hp`), das Spielerblatt ebenso; beide sehen dieselbe
  Zeile. Es gibt nichts mehr abzugleichen (früher: Sync per HTTP, Differenzrechnung, Prune).
- **Charakter gelöscht:** `tracker.unlink_character` schreibt seine letzten Werte in die Kämpfer und
  macht sie zu `manual` — in derselben Transaktion wie das Löschen.
- **Benachrichtigung:** Ändert sich ein Charakter, setzt das Kampagnenbuch `tracker.roster_rev`; die
  Spielleiteransicht des Trackers lädt dann neu. Jede Änderung in einem Kampf weckt über
  `internal.changed()` den Beobachter der Battlemap, der Beamer folgt sofort.
- **Live-Updates:** Schreibt eine Verbindung aus `get_conn()` etwas, meldet `changes.py` das über den
  WebSocket `/ws/changes` (beide Ports) an Tracker, Kampfanzeige und Spielerseiten; die laden dann neu.
  Ohne Meldung fragen sie nur alle 30 s nach. Die Verbindungen der Battlemap melden nichts (eigene
  WebSockets), wecken aber wie alle Schreibzugriffe deren Beobachter.
- **Direkte Aufrufe:** Die Teile rufen einander als Funktionen auf, ohne HTTP dazwischen: Kampagnenbuch →
  Tracker über `tracker.py`, Tracker → Kampagnenbuch über `combat/kb.py` (Bestiarium, Open5e), Battlemap →
  Tracker über `battlemap/tracker.py` (`act()` für Zug/TP/Zustände, danach folgen Tracker-Ansicht, Karte
  und Beamer), Battlemap → Kampagnenbuch über `battlemap/kb.py` (Zauber, Bestiarium). Die Seiten des
  Trackers erreichen das Kampagnenbuch unter `/tracker/kb/…`: `run.py` hängt es dort ein.
- **Adressen:** Spielleiter `:8440` (`/tracker/`, `/map/`), Beamer `:8441` (`/anzeige/tracker/`,
  `/beamer/`, Handouts an der Wurzel). Die alten Ports 8420/8421/8430/8431 gibt es nicht mehr.

### Charakter-Abgleich

Optional gleicht das Kampagnenbuch die Charaktere einer Kampagne laufend mit der Charaktererstellung ab
(`char_sync_flow.py`, Gegenstelle `charcreator/backend/app/sync.py`). Die Verbindung geht immer vom
Kampagnenbuch aus. `characters.sync_uid` ist die gemeinsame Kennung, `sync_base` der letzte gemeinsame Stand
für die Drei-Wege-Zusammenführung, `sync_rev` dessen Version dort (`character_revisions`).

- **Bilder** stehen im Stand nur als Prüfsumme; übertragen wird die Datei, wenn sich diese ändert. Die
  Klassen-Platzhalter (SVG) gelten als „kein Bild“. `sync_pictures` = 0: noch nie verglichen, dann löscht der
  erste Abgleich keine Bilder.
- **Nur hier vorhanden:** `campaigns.sync_last_missing` nennt Charaktere, die der Gegenstelle fehlen. Angelegt
  (`POST …/create`) oder zugeordnet wird erst auf Anweisung des Spielleiters (`match_missing`).
- **Löschen** wird nie übertragen. Hier gelöschte Charaktere merkt sich `sync_deleted` (per Trigger), dort
  gelöschte markiert `characters.sync_missing`; der Spielleiter entscheidet. `sync_off` nimmt einen Charakter aus.
- **Schnappschüsse:** Beim Wechsel einer Session auf „gespielt“ (oder von Hand) kommt der Stand in
  `sync_snapshots`; der nächste Abgleich übergibt ihn (`POST …/snapshot`). Die Charaktererstellung benennt die
  passende Version oder fügt den Stand als eigene Version ein, gefolgt vom aktuellen, damit dieser der neuste
  bleibt. Verlauf und Vergleich liest das Kampagnenbuch immer von dort, eine Kopie hat es nicht.
- **Inhaltspaket:** Der Export trägt einen `fingerprint` der Bibliothek. Weicht er ab, setzt der Abgleich
  `campaigns.sync_content_outdated` (nur ein Hinweis, hochgeladen wird nichts).

### Charaktererstellung: läuft für sich allein

`charcreator` hat keine `TRACKER_URL`/`DMTOOL_URL`-Umgebungsvariable und läuft als eigener Stack,
weil kein Service auf den anderen zur Laufzeit angewiesen ist. Ohne Abgleich läuft der Datenaustausch manuell
über den Spielleiter, in beide Richtungen als JSON-Datei:

1. **Inhalte hinein:** Kampagnenbuch → `GET /api/library/export` bündelt `char_options`, `custom_items`,
   `custom_spells` als Download. Der Spielleiter lädt diese Datei im Charaktererstellung-Admin
   (`POST /api/admin/content`) hoch; dort werden `char_options`/`items`/`spells` komplett ersetzt.
2. **Charaktere heraus:** fertige Entwürfe (`status='fertig'`) exportiert der Spielleiter über
   `GET /api/admin/characters/export`; der Import im Kampagnenbuch (`POST
   /api/characters/import?campaign_id=…`) legt für jeden neuen Namen eine `entries`-Zeile
   (`type='pc'`) plus die passende `characters`-Zeile an. Mit kommt auch der `play_state`
   (Startausrüstung: Inventar, Munition). Bei Namen, die die Kampagne schon hat, fragt die Oberfläche
   nach (`{"characters": […], "on_conflict": {"Name": "skip"|"replace"|"copy"}}`): überspringen
   (Standard, auch für die blosse Liste), **Charakterblatt ersetzen** (nur `max_hp`/`ac`/
   `initiative_bonus`/`notes`/`stat_block` mit neuem `updated_at`; TP und `play_state` aus dem Spiel
   bleiben, der Tracker zieht nach) oder als Kopie „Name (2)“ anlegen.

Die `characters`-Spalten sind in beiden Datenbanken absichtlich gleich, die Felder werden 1:1 kopiert.
Einzige Ausnahme sind die Verweise im `stat_block` (`char_import.py`): Klasse, Unterklasse, Volk,
Hintergrund und Talente (`*_ref.id`, `feats[].id`), Zauber (`spell_list[].id`) und Gegenstände
(`play_state.inventory[].item_id`, `equipped`) tragen die IDs des Kampagnenbuchs, aus dem das
Inhaltspaket stammt. Lokales und Server-Kampagnenbuch haben verschiedene IDs; deshalb prüft der
Import jede ID gegen den Namen (Bibliothekseinträge zusätzlich gegen englischen Namen und Regelwerk)
und stellt sie sonst über den Namen um. Was hier fehlt, verliert die ID und erscheint auf dem Blatt
als „nicht in der Bibliothek“; die Importmeldung nennt diese Namen.

## Dateispeicher neben der Datenbank

Bilder/Karten liegen nicht in SQLite, sondern als Dateien neben der DB (`uploads/` beim Kampagnenbuch,
`avatars/` beim Tracker, `maps/`+`tokens/` bei Battlemap), referenziert über Pfadspalten
(`avatar_path`, `image`, `map_file`, …). Zeigt ein Teil ein Bild eines anderen, liefert eine Route unter
`/kb/…` bzw. `/tracker/…` die Datei direkt aus dessen Ordner (`common.file_in`).
