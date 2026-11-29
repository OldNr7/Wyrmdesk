# Änderungen

Alle nennenswerten Änderungen an Wyrmdesk. Die Versionsnummer folgt
[Semantic Versioning](https://semver.org/lang/de/): `HAUPT.NEBEN.FEHLER`. Solange sie mit `0.` beginnt,
ist Wyrmdesk in Entwicklung, und von einer Version zur nächsten kann sich noch etwas ändern.

- **Fehlerbehebung** → letzte Stelle (0.1.0 → 0.1.1)
- **Neue Funktionen, Umbauten** → mittlere Stelle (0.1.x → 0.2.0)
- **1.0.0**, sobald Wyrmdesk als stabil gilt und Daten und Sicherungen ohne Umwege weiterverwendet werden können.

Neue Einträge kommen laufend unter „Unveröffentlicht“; beim Release bekommt der Abschnitt seine Nummer.

## Unveröffentlicht

## 0.4.0 – Mehrere Kämpfe auf einer Karte

- **Karte:** Die Tokens der Gruppe bleiben stehen, wenn im Tracker ein anderer Encounter läuft. Sie gehören
  zum Charakter, nicht mehr zum Kämpfer eines einzelnen Encounters; „Tokens aus Tracker-Encounter“ holt
  danach nur noch die neuen Monster dazu.
- **Karte:** Mehrere Kämpfe auf einer Karte vorbereiten. Monster-Tokens gehören zu ihrem Encounter: Solange
  der Tracker einen anderen zeigt, sind sie auf dem Beamer unsichtbar und für dich blass mit gestricheltem
  Rand (in der Liste mit ⏳ und dem Namen des Encounters). Kommt ihr Encounter dran, erscheinen sie.
  „Tokens dieses Kampfes entfernen“ räumt nach dem Kampf nur dessen Monster weg.
- **Karte, Fehlerbehebung:** Kam man zurück zur Karte, nachdem das Fenster minimiert oder ganz schmal war,
  blieb die Karte schwarz (Ausschnitt mit Zoom 0 gemerkt). Jetzt wird sie in diesem Fall neu eingepasst.

## 0.3.0 – Titelbild, Notizen auf der Karte, Kopfzeile

- **Karte:** Notizen direkt auf der Karte, nur für die Spielleitung: Werkzeug „Notiz“ (K), einklappbar,
  verschiebbar, alle auf einmal ausblendbar (Shift+K), nie auf dem Beamer. Sie gehen mit Vorlagen und
  Kampagnendateien mit.
- **Beamer:** Titelbild mit grossem Wyrmdesk-Logo und Glut im Stil von wyrmdesk.ch. Es läuft nach jedem Start,
  bis eine Szene oder ein Beamer-Bild gezeigt wird; Knopf „Titelbild“ auf der Karte und Stream-Deck-Adresse
  `/title`. Handouts erscheinen darüber, das Titelbild verschwimmt dahinter.
- **Kopfzeile:** In schmalen Fenstern zeigen Knöpfe wie Einrichtung, Beamer, Blackout oder das Datum nur noch
  ihr Symbol (volle Beschriftung als Tooltip), statt aus dem Fenster zu ragen; breit bleibt alles wie bisher.
- **Kampagnenbuch, Tracker und Karte:** Beim Wechsel zurück in einen Teil geht es dort weiter, wo du ihn
  verlassen hast: derselbe Eintrag mit Liste und Bildlaufstelle, derselbe Encounter, dieselbe Szene mit Ausschnitt.
- **Karte:** Nach dem Setzen eines Zauberbereichs ist wieder die Auswahl aktiv, damit ein zweiter Klick nicht
  aus Versehen einen weiteren setzt.

## 0.2.0 – Wyrmdesk-Look und Kampagnen als Datei

- **Kampagnenbuch:** Vorlagen als Datei weitergeben und einspielen (Einrichtung → Vorlagen): eine ZIP-Datei
  mit allen Bildern, Karten und Dokumenten, standardmässig ohne Spielercharaktere und mit zurückgesetztem
  Spielstand. So lassen sich Kampagnen von wyrmdesk.ch übernehmen.
- **Kampagnenbuch:** «Kampagne als Vorlage sichern…» brach mit einem Fehler ab.

- **Kampagnenbuch, Tracker und Karte:** im Stil von wyrmdesk.ch: Kopfzeile, Themenleisten und Listen
  dunkel mit Gold, der Inhalt Pergament, Titel in Cinzel; im Tracker leuchtet der aktive Zug golden.
  Charakterblatt unverändert.
- **Beamer und Spieleransicht:** Handouts mit goldenem Titel und Pergament im Goldrahmen; die
  Spieleransicht dunkel wie die Charaktererstellung, das Blatt im goldenen Rahmen.

- **Charaktererstellung:** im Stil von wyrmdesk.ch, dunkel mit Glut und Gold, neue Startseite im
  offenen Modus, auch die Verwaltung. Charakterblatt und Assistent bleiben Pergament.

## 0.1.0 – erste Vorabversion

Erster veröffentlichter Stand, als Docker-Stack und als native App (Windows, Linux).

- **Kampagnenbuch:** Sessions, Einträge mit Verweisen (NPCs, Orte, Quests …), Handouts für den Beamer,
  Charakterblätter der Gruppe, Bibliothek mit Bestiarium, Gegenständen und Zaubern (SRD, Wyrmdesk-Inhalte,
  Open5e), Spieleransicht, Kampagnenvorlagen, Sicherung und automatische Sicherungen.
- **Combat Tracker:** Encounter, Initiative, Trefferpunkte und Zustände, Anzeige für die Spieler.
- **Battlemap:** Szenen, Nebel des Krieges, Wände und Sichtlinien (Spieler-Tokens als Sichtpunkte),
  Tokens, Kampf auf der Karte, Beamer mit Kalibrierung.
- **Charaktererstellung:** Assistent für Spieler, Verwaltung, Druck/PDF, Datei und Teilen-Link,
  offener Modus.
- **Handbuch** auf Deutsch und Englisch, in der App unter „?“.
- Oberfläche auf Deutsch und Englisch.
- Die Version steht in der Einrichtung und in jeder Sicherung; eine Sicherung aus einer neueren
  Version wird nur nach Rückfrage wiederhergestellt.
