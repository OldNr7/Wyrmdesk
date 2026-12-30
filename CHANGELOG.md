# Änderungen

Alle nennenswerten Änderungen an Wyrmdesk. Die Versionsnummer folgt
[Semantic Versioning](https://semver.org/lang/de/): `HAUPT.NEBEN.FEHLER`. Solange sie mit `0.` beginnt,
ist Wyrmdesk in Entwicklung, und von einer Version zur nächsten kann sich noch etwas ändern.

- **Fehlerbehebung** → letzte Stelle (0.1.0 → 0.1.1)
- **Neue Funktionen, Umbauten** → mittlere Stelle (0.1.x → 0.2.0)
- **1.0.0**, sobald Wyrmdesk als stabil gilt und Daten und Sicherungen ohne Umwege weiterverwendet werden können.

Neue Einträge kommen laufend unter „Unveröffentlicht“; beim Release bekommt der Abschnitt seine Nummer.

## 0.9.0 – Audio auf dem Beamer, Bilder in voller Grösse, ganze Ausrüstung

Mit 0.9.0 bekommt der Spieltisch Ton: Musik, Atmosphäre und Effekte laufen über den Beamer. Dazu kommen Bilder in
voller Grösse, Vorlagen für laufende Kampagnen und die ganze SRD-Ausrüstung mit Gewicht und Preis.

### Audio auf dem Beamer

- **Soundboard in der Battlemap:** Im neuen Bereich **🔊 Audio** eigene Dateien importieren (MP3, OGG, Opus, WAV, FLAC,
  M4A) und auf dem Beamer abspielen. Musik blendet über, Atmosphäre lässt sich mischen (Wald und Regen zugleich),
  Effekte spielen einmal. Jede Art hat ihren Lautstärkeregler.
- **Läuft weiter:** Szenenwechsel, Handouts, Blackout oder ein Neuladen des Beamers unterbrechen den Ton nicht.
- **Stimmung für Szenen und Orte:** Eine Szene, ein Ort oder ein Kapitel bekommt eigene Musik und Atmosphäre. Bei
  Szenen startet sie auf Wunsch von selbst, sobald die Szene auf den Beamer kommt.
- **Kampfmusik:** Startet mit **▶ Encounter starten**. Nach dem Kampf geht es dort weiter, wo die Musik vorher war.
- **Wetter, Räume, Monster:** Regen und Wind klingen so stark, wie sie eingestellt sind, und zum Blitz kommt der Donner.
  Ein Raum spielt seinen Sound beim Aufdecken, ein Monster zu Beginn seines Zugs.
- **Leiser unter Effekten:** Musik und Atmosphäre gehen auf Wunsch zurück, solange ein Effekt spielt.
- **Vorhören:** 🎧 spielt einen Sound nur beim Spielleiter, nicht auf dem Beamer.
- **Stream Deck:** Eigene Adressen für jeden Sound, für Stimmungen, „Alles stoppen“ und lauter/leiser.
- **Gut zu wissen:** In der App spielt der Beamer ohne Klick. Im Browser braucht er einmal einen Klick auf seine Seite.
  Ein zweites Beamer-Fenster bleibt mit `?audio=0` hinter der Adresse stumm. Die Sounds gehören zur Datensicherung.

### Bilder

- **Klick zeigt das Bild gross:** Portraits, Orte, Gegenstände und Handouts öffnen sich in voller Grösse, auch in der
  Charaktererstellung. Ein weiterer Klick oder Esc schliesst sie.
- **Neues Bild über 📷:** Zum Austauschen dient jetzt der kleine Knopf unten rechts am Bild. Ein leerer Platz nimmt
  weiterhin mit einem Klick ein Bild auf.

### Vorlagen in laufende Kampagnen übernehmen

- **In Kampagne übernehmen:** Eine Vorlage lässt sich jetzt auch in eine Kampagne holen, die schon läuft, mit ihren
  NPCs, Orten, Quests, Gegenständen, Handouts und Rätseln. Ein Fenster zeigt vorher, was neu ist und was es schon gibt.
- **Nichts geht verloren:** Gleich heissende Einträge werden nicht doppelt angelegt. Auf Wunsch übernehmen sie Texte und
  Felder aus der Vorlage; Status, Wissen der Spieler und Spielnotizen bleiben.

### Ganze SRD-Ausrüstung

- **224 Gegenstände:** Die Wyrmdesk-Inhalte bringen neben Waffen und Rüstungen jetzt auch Abenteuerausrüstung, Pakete,
  Werkzeuge, Instrumente, Reittiere und Fahrzeuge mit, jeweils mit Gewicht, Preis und deutschem Namen. Zum Nachholen in
  der Bibliothek **⇩ Importieren → Wyrmdesk-Inhalte** wählen; Vorhandenes bleibt.
- **Pakete werden ausgepackt:** In der Charaktererstellung landet der Inhalt eines Ausrüstungspakets einzeln im
  Inventar, jedes Stück mit seinem Gewicht.
- **Deutsche Namen und Gewichte:** Das Inventar zeigt die deutschen Namen („Rucksack“ statt „Backpack“) und nimmt das
  Gewicht aus der Gegenstandsliste, auch für selbst eingetippte Namen.

### Fehlerbehebungen

- **Titelbild ohne Funken:** Waren in Windows die Animationseffekte ausgeschaltet, stand das Titelbild auf dem Beamer
  still. Jetzt bewegt es sich immer.
- **DeepL-Kontingent aufgebraucht:** „Übersetzen“ meldet das jetzt verständlich, statt mit einem Serverfehler abzubrechen.
- **Linux:** Die App gibt ihre mitgelieferten Bibliotheken nicht mehr an andere Programme weiter, etwa an den Browser.

### Beim Aktualisieren

- Eine Beamer-Seite, die im Browser offen blieb, einmal von Hand neu laden. Ab dieser Version macht sie das nach einem
  Update selbst.
- Daten und Einstellungen bleiben beim Update erhalten. Eine Sicherung vorher schadet trotzdem nie.

## 0.8.0 – Charakter-Abgleich, Rätsel, neue Bibliothek

Wer Kampagnenbuch und Charaktererstellung auf einem Server betreibt, aktualisiert am besten beide zusammen: Der
Charakter-Abgleich braucht auf beiden Seiten diese Version.

### Charakter-Abgleich (Vorschau)

- **Charaktere ausserhalb der Session bearbeiten:** Spieler ändern ihre Charaktere in der Charaktererstellung, das
  Kampagnenbuch gleicht automatisch ab und führt die Änderungen beider Seiten zusammen. Neue, fertig gemeldete
  Charaktere kommen von selbst in die Kampagne, Portrait und grosses Bild werden mit abgeglichen (bis 10 MB). Einrichtung
  in ⚙ Einrichtung → Charakter-Abgleich mit Adresse, Kampagnen-Token und Abgleich-Schlüssel; den Schlüssel erzeugt die
  Verwaltung der Charaktererstellung bei der Kampagne. Die Gruppenliste zeigt den Stand und „Jetzt abgleichen“.
- **Konflikte:** Haben beide Seiten dasselbe geändert, entscheidet der DM in einem Dialog. Was zusammengehört (etwa
  Klasse und Unterklasse), ist eine einzige Entscheidung.
- **Bestehende Charaktere übernehmen:** Kennt die Charaktererstellung einen Charakter der Kampagne noch nicht, steht das in
  der Gruppenliste. Dort legst du ihn mit einem Klick an, ordnest ihn einem vorhandenen zu oder nimmst ihn vom Abgleich
  aus. Von Hand importierte Charaktere gleichen Namens werden verknüpft statt doppelt angelegt.
- **Löschen und Lösen:** Löscht eine Seite einen Charakter, bleibt er auf der anderen, und der DM wird gefragt. Einzelne
  Charaktere lassen sich am Charakterblatt vom Abgleich lösen.
- **🕓 Verlauf:** Auf beiden Seiten lassen sich frühere Stände eines Charakters ansehen und wiederherstellen, ganz oder nur
  einzelne Bereiche (etwa die Zauber); vorher siehst du, was sich ändert. Gehen dabei Änderungen des DM verloren, wird der
  Spieler gewarnt, und der DM kann sie Feld für Feld zurücknehmen. Klicks während des Spiels stehen als ein Eintrag da.
  Von Ständen, die älter als 90 Tage sind, bleibt der letzte pro Tag.
- **Schnappschüsse:** Gilt eine Session als gespielt, hält Wyrmdesk den Stand jedes abgeglichenen Charakters fest. Mit
  „📌 Stand festhalten“ geben Spieler und DM dem jetzigen Stand selbst einen Namen. Schnappschüsse bleiben immer.
- **Inhalte veraltet:** Ein Hinweis erscheint, wenn die Inhalte der Charaktererstellung nicht mehr auf dem Stand der
  Bibliothek sind.

### Bibliothek

- **Ein Importfenster für alles:** Jede Seite der Bibliothek hat oben nur noch „＋ Neu“ und „⇩ Importieren“. Das Fenster
  liest Wyrmdesk-Inhalte (auch alle Bereiche auf einmal), Open5e, D&D Beyond sowie Dateien und eingefügten Text und
  zeigt vor dem Import eine Vorschau: filtern, ansehen und Fehlendes ergänzen, Vorhandenes auslassen, ersetzen oder als
  Kopie dazunehmen. Jeder Import lässt sich als Ganzes rückgängig machen, auch später unter „Letzte Importe“. Monster
  und magische Gegenstände aus den Anhängen von D&D-Beyond-Abenteuern gehen jetzt auch hier.
- **Eigene Dokumente für jeden Bereich:** „Datei oder Text“ liest Monster, Gegenstände, Zauber, Klassen, Unterklassen,
  Völker, Hintergründe und Talente aus .docx, .odt, .txt, .md oder kopiertem Text, auf Deutsch und Englisch, auch mehrere
  Bereiche in einem Dokument. Zu jedem Bereich gibt es im Importfenster ein ausgefülltes Beispiel, auch als Word- oder
  Textdatei zum Überschreiben. Werteblöcke von Monstern werden auch auf Deutsch und in der Form von 2024 erkannt,
  dazu Rettungswürfe, Fertigkeiten, Gesinnung und passive Wahrnehmung.
- **Bibliotheksdatei:** „⇧ Exportieren“ auf jeder Seite der Bibliothek legt ausgewählte Einträge aus beliebigen Bereichen in
  eine JSON-Datei, mit Bildern, Übersetzungen und auf Wunsch den eigenen Notizen. Das Importfenster liest sie in einem
  anderen Kampagnenbuch wieder ein, ohne dass etwas verloren geht.
- **Einheitliche Masken:** Monster, Gegenstände, Zauber, Klassen, Unterklassen, Völker, Hintergründe und Talente werden mit
  derselben Maske angelegt und bearbeitet, mit beschrifteten Feldern. Bei Monstern lassen sich auch Merkmale, Aktionen,
  Reaktionen und legendäre Aktionen eintragen und ändern. Was in einem offenen Eintrag schon getippt ist, bleibt beim
  Filtern stehen.
- **Bestiarium:** Name, Werte und Herkunft stehen in der Liste untereinander und sind auch auf schmalen Bildschirmen lesbar.

### Rätsel

- **🧩 Rätsel im Kampagnenbuch:** Eine neue Eintragsart mit der Aufgabe für die Spieler (Text, auf Wunsch mit Bild) und, nur
  für dich, Lösung, Hinweisen in der Reihenfolge, in der du sie geben willst, und Folgen. Ein Rätsel kann zu einer Quest
  oder einem Ort gehören.
- **Auf dem Beamer:** Das Rätsel liegt für den Tisch gedreht über der Anzeige, in einem von fünf Materialien: Pergament,
  Steintafel, magisch glühende Tafel, massive Holztür oder Nebelwand. Freigegebene Hinweise erscheinen in goldener
  Schrift aus einem Schimmer, nach dem Lösen tritt die Lösung an ihre Stelle.
- **Durchs Rätsel führen:** In der Battlemap gibst du im Nachschlage-Fenster (Reiter **🧩 Rätsel**) Hinweise einzeln frei,
  markierst das Rätsel als gelöst, schreibst Spielnotizen oder setzt es mit **↺ Zurücksetzen** auf den Anfang.
- **Lösungsfeld:** Auf Wunsch steht von Anfang an ein Lösungsfeld auf dem Beamer: eine goldene Linie pro Buchstabe oder,
  besteht die Lösung nur aus Ziffern, ein Zahlenschloss aus leuchtenden Ringen. Du tippst ein, was die Spieler antworten;
  eine falsche Antwort glüht rot und bleibt durchgestrichen stehen, bis die nächste kommt. Gross- und Kleinschreibung,
  Leerzeichen und Satzzeichen zählen nicht, ä gilt wie ae. Einzelne Buchstaben kannst du als Hilfe aufdecken.
- **ᚱ Symbole einfügen:** Runen, alchemistische Zeichen, Sternzeichen, Planeten und Mondphasen für die Aufgabe. Eine Zeile
  nur aus Symbolen zeigt der Beamer gross. Die Zeichen kommen aus freien Schriften (Noto, SIL Open Font License), die
  Wyrmdesk selbst ausliefert.

### Battlemap und Beamer

- **🔎 Nachschlagen (Taste L):** Ein schwebendes Fenster in der Spielleiter-Karte, damit du während des Spiels nicht mehr ins
  Kampagnenbuch wechseln musst. Es lässt sich verschieben und merkt sich Platz und Reiter.
  - **📖 Regeln** sucht in Bestiarium, Gegenständen, Zaubern, Klassen, Unterklassen, Völkern, Hintergründen und Talenten,
    auch nach einzelnen Fähigkeiten und deren deutschem Namen („Odemwaffe“ wie „Breath Weapon“). Die Karte zeigst du mit
    einem Klick auf dem Beamer, in am Tisch lesbarer Grösse (**A−**/**A+**); Titelbild oder Handout darunter bleiben stehen.
  - **📜 Story** zeigt NPCs, Orte, Kapitel und Fraktionen der Kampagne mit Bild, Beschreibung, Geheimnissen und Links
    zum nächsten Eintrag. Nur für dich, ohne Beamer-Knopf.
  - **❗ Quests** gruppiert nach Status. Mit **🎯** nimmst du Quests in den Fokus, stellst den Status um und schreibst
    **Spielnotizen (nur DM)** mit Datum und Uhrzeit, die auch im Kampagnenbuch bei der Quest stehen.
- **Kompass:** Unter Sicht → Kompass blendet eine Karte eine Windrose ein. Pro Karte stellst du ein, wo Norden ist, die Ecke
  auf dem Beamer gilt für alle Karten. Karten aus Wyrmforge bringen mit, wo Norden ist, und der Wind beim Wetter kommt
  dann aus der richtigen Himmelsrichtung.
- **Weniger Last für die Grafikkarte:** Funken, Fackeln und Wetter zeichnen höchstens 30 Bilder pro Sekunde, auch in der
  Charaktererstellung, und stehen still, solange ein Handout, ein Rätsel, eine Regelkarte oder das Titelbild darüber liegt.

### Charaktererstellung und Charakterblatt

- **Assistent als Kette:** Der Erstellungsassistent ist eine eigene Seite statt eines Fensters. Die Schritte hängen als
  Runen an einer Kette: der aktuelle gross, die erledigten darüber mit dem, was du gewählt hast (antippen springt
  zurück). Klassenmerkmale sind nach Stufen gruppiert; beim gewählten Hintergrund stehen Talent, Fertigkeiten und
  Werkzeuge gleich ausgeschrieben.
- **Persönlichkeit im Assistenten:** Ein neuer Schritt fragt Persönlichkeitsmerkmale, Ideale, Bindungen und Makel ab, mit
  Vorschlägen passend zum Hintergrund und einem Würfel für einen zufälligen. Alles ist freiwillig.
- **Register „Beschreibung“:** Aussehen, Persönlichkeit, Hintergrundgeschichte, Motivation & Ziele sowie Fraktionen und
  Beziehungen. Export, Teilen-Link und Import nehmen alles mit; beim Drucken steht die Beschreibung auf einer eigenen Seite.
- **Grosses Bild:** Im Register „Beschreibung“ ist Platz für ein grosses Bild, getrennt vom Porträt; im Kampagnenbuch zeigt
  **📽 Auf Beamer zeigen** es auf dem Beamer. Bilder (auch Porträts) werden vor dem Hochladen im Browser verkleinert,
  damit auch Handyfotos gehen; höchstens 3 MB. Im offenen Modus der Charaktererstellung gibt es keine eigenen Bilder.
- **Klassenlook:** Das Charakterblatt trägt die Farbe der Klasse, mit doppeltem Rahmen ums Porträt und einer Medaille.
  Klassen aus der Bibliothek ohne eigene Farbe bleiben wie bisher.
- **Kampfstil wählen:** Kämpfer, Paladin und Waldläufer wählen ihren Kampfstil im Assistenten und beim Stufenaufstieg
  (2014 als Klassenmerkmal, 2024 als Kampfstil-Talent; der Champion bekommt seinen zusätzlichen). Fehlt er bei einem
  bestehenden Charakter, bietet der nächste Stufenaufstieg an, ihn nachzuholen; er lässt sich auch auf dem Blatt eintragen.
- **Symbole im Stufenaufstieg:** Unterklassen wählst du aus Bildkacheln mit kurzem Text; auch die Schritte, die Kampfstile
  und die Wahl zwischen Attributserhöhung und Talent haben ein Symbol. Icons von game-icons.net (CC BY 3.0).
- **Talente erklärt:** Hat ein Charakter noch keine Talente, sagt das Blatt warum und ab welcher Stufe das nächste kommt.

### Handbuch

- Das Kapitel „Installation“ beschreibt Desktop-App, Docker, Aktualisieren und Umziehen. Alle Bilder zeigen den heutigen
  Stand.

### Behoben

- **Sicherheit:** HTML in der Beschreibung eines importierten Monsters erscheint als Text und wird nicht mehr ausgeführt.
- **Linux-App:** Beim Herunterladen (Sicherung, Vorlagen, Exporte) kam der Speichern-Dialog zweimal, und auf neueren
  Systemen stürzte die App danach ab. Jetzt fragt sie einmal, und vor dem Überschreiben einer Datei nach. Herunterladen
  geht auch, wenn kein Download-Ordner eingerichtet ist.
- **Schild:** Der einfache Schild aus dem SRD gab auf dem Charakterblatt +4 statt +2 auf die Rüstungsklasse.
- **Bibliothek bearbeiten:** Unterklassen und Klassen verlieren beim Bearbeiten nicht mehr die hinterlegten Übungen und
  Tabellenwerte; Blasrohr und Netz lassen sich speichern.
- **Beamer-Ansicht ↗** im Kampagnenbuch öffnete nur die Handout-Anzeige statt der Beamer-Seite unter `/beamer/`, die Karte,
  Titelbild, Handouts und Rätsel zeigt. Auch die Adresse in den Einstellungen nennt jetzt `/beamer/`.
- **Englische Oberfläche:** Status der Sessions, Runden im Combat Tracker sowie TP und RK im Tracker der Karte waren noch
  deutsch.

## 0.7.0 – Live-Updates, schneller und stabiler

Wichtig beim Update: Die alten Adressen 8420, 8421, 8430 und 8431 gibt es nicht mehr (erster Punkt).

- **Alte Adressen abgeschaltet:** Die Ports 8420, 8421, 8430 und 8431 aus der Zeit vor der Zusammenlegung gibt
  es nicht mehr. Lesezeichen und Stream-Deck-Webhooks auf 8440 (Spielleiter) bzw. 8441 (Beamer, Spieler)
  umstellen; die aktuellen Webhook-Adressen stehen im Tracker unter „Anzeige“ und in der Battlemap unter
  „⚙ Einrichtung“. Wer `compose.yaml` angepasst hat: die vier Port-Zeilen fallen weg.
- **Sofort statt alle paar Sekunden:** Tracker, Kampfanzeige (Beamer-Leiste, Kampfreihenfolge auf den
  Tablets) und Spielerseiten erfahren Änderungen direkt vom Server und zeigen sie nach Sekundenbruchteilen,
  statt alle 1,5 bis 3 Sekunden nachzufragen. Das entlastet Server und WLAN, vor allem mit vielen Tablets.
- **Kampf öffnet schneller:** Die Encounter-Liste erscheint sofort; Bestiarium und Bibliothek laden danach im
  Hintergrund. Antworten des Servers werden komprimiert (vor allem über das Internet spürbar), und Aufrufe
  zwischen Kampagnenbuch, Tracker und Karte kosten unter Windows keine rund 130 ms mehr.
- **Kein Stocken mehr bei grossen Aktionen:** Während eine Sicherung wiederhergestellt, eine Kampagne oder
  Karte importiert oder die Open5e-Bibliothek geladen wird, laufen Beamer, Spielerseiten und Tracker weiter.
- **Datenbank im WAL-Modus:** Lesen und Schreiben behindern sich nicht mehr gegenseitig, wenn Beamer,
  Spielerseiten und Tracker gleichzeitig zugreifen.
- **Karten aus Wyrmforge:** Objekte, die in Wyrmforge „Licht blocken“ (Kisten, Säulen), werfen auf dem Beamer
  und in der Licht-Vorschau Schatten, je nach Höhe kurz (Kiste) oder lang wie eine Wand (Säule). Eine Kerze auf
  einer Kiste lässt deren Oberseite hell. Gilt für Karten, die mit Wyrmforge neu exportiert und importiert werden.
- **Fehlerbehebung:** „⚔ Kampfreihenfolge“ auf der Spielerseite blieb in der Desktop-App leer (lud vom alten
  Port 8421).
- **Fehlerbehebung:** Wurde der Encounter auf der Anzeige gelöscht (allein oder mit seiner Kampagne), meldete
  die Karte „Tracker: nicht erreichbar“ statt „kein Encounter“.
- **Fehlerbehebung:** Eine Kampagne mit Encountern liess sich nicht löschen (Serverfehler).
- **Fehlerbehebung:** Zwei Speichervorgänge desselben Charakters kurz hintereinander (zwei Geräte) konnten
  einander überschreiben, statt dass der zweite abgelehnt wird; unter Windows wahrscheinlicher.

## 0.6.0 – Anschlagbrett, Charakterblatt mit Registern

- **Spieleransicht:** Das Charakterblatt hat oben Register: „Stats“ (Attribute, Fertigkeiten, RK, Trefferpunkte,
  Angriffe), „Ausrüstung“ (Rüstung, Munition, Tagesrationen, Münzen, Inventar), „Merkmale & Fähigkeiten“
  (Persönlichkeit, Klassenmerkmale, Talente) und „Zauberwirken“ (nur bei Zauberkundigen). Das offene Register
  bleibt beim Neuladen erhalten. Neu unter Ausrüstung: die Traglast (Gewicht von Inventar, Munition, Rationen und
  Münzen gegen Stärke × 7,5 kg, mit Balken und Warnung bei Überladung; Gegenstände ohne bekanntes Gewicht werden
  genannt) und ein Zähler für Tagesrationen, der sich wie die Munition ohne Bearbeiten ändern lässt.
  Im Inventar steht neben jedem Gegenstand sein Gewicht pro Stück; wo es fehlt (selbst eingetippte Dinge), ist das
  Feld markiert und lässt sich direkt eintragen, auch gleich beim Hinzufügen. Ein eigener Wert ersetzt den aus der
  Liste, leer gilt wieder der aus der Liste. Die Registerleiste bleibt beim Scrollen unter der Kopfzeile stehen;
  ein Wechsel beginnt das neue Register oben. Auf dem Handy stehen die Register mit kurzen Namen in einer Zeile.
  Unter „Stats“ fasst der Kasten „Im Kampf“ zusammen, was ein Zug braucht: Zauber-SG und Zauberangriff,
  Zauberplätze, Konzentration und die Klassenmerkmale mit Ladungen, antippbar wie in den anderen Registern.
- **Charaktererstellung:** Das Charakterblatt hat dieselben Register wie die Spieleransicht des Kampagnenbuchs
  (Stats, Ausrüstung, Merkmale & Fähigkeiten, Zauberwirken), mit Traglast, Tagesrationen, Gewicht pro Gegenstand
  und dem Kasten „Im Kampf“. Das offene Register bleibt gemerkt, die Leiste bleibt beim Scrollen stehen.
- **Charakterblatt:** Konzentration: Der gerade gehaltene Konzentrationszauber wird gewählt und angezeigt. Bei
  Schaden erinnert das Blatt an den Konstitutionsrettungswurf (SG 10 oder halber Schaden) und beendet die
  Konzentration auf Wunsch; bei 0 Trefferpunkten und nach einer langen Rast endet sie von selbst.
- **Bibliothek:** Gegenstände und Monster lassen sich kopieren („Kopieren“), die Kopie öffnet sich gleich zum
  Bearbeiten. So entsteht z.B. eine eigene Version eines Monsters aus dem Bestiarium.
- **Bibliothek:** Beim Anlegen und Bearbeiten von Gegenständen stehen alle Werte als Felder da: Preis, Gewicht,
  bei Waffen Kategorie, Schaden, Schadensart und Eigenschaften (mit Reichweite und zweihändigem Schaden), bei
  Rüstungen Kategorie, Basis-RK, GES-Bonus, Mindest-STÄ und Nachteil auf Heimlichkeit.
- **Bibliothek / Charakterblatt:** Magischer Bonus +1 bis +3 für Waffen, Rüstungen und Schilde als eigenes Feld; ein
  „+1“ im Namen setzt ihn von selbst. Das Charakterblatt rechnet ihn bei Angriff und Schaden bzw. in der RK ein.
- **Bibliothek:** Gegenstände haben ein Feld „Gewicht“ (in kg) beim Anlegen und Bearbeiten. Die Liste und das
  Gegenstandsblatt zeigen es an, das Charakterblatt rechnet damit das Gesamtgewicht.
- **Charakterblatt:** Lange Rast: Hat der Charakter Tagesrationen, fragt das Blatt nach, ob eine verbraucht
  wird. Abgezogen wird sie nur nach „OK“.
- **Charakterblatt:** Münzen lassen sich beim Spielen direkt ändern: die fünf Felder sind bearbeitbar, darunter
  Anzahl, Münzart und „Hinzufügen“ bzw. „Entfernen“ (mehr entfernen als vorhanden geht nicht).
- **Charakterblatt:** Magische Waffen, Rüstungen und Schilde +1, +2 und +3: Im Inventar unter „Magische Waffe
  oder Rüstung“ Bonus und Gegenstand wählen, z.B. „+1 Langschwert“ oder „+2 Schild“. Bei Waffen zählt der Bonus bei
  Angriff und Schaden, bei Rüstungen und Schilden in der Rüstungsklasse. Gewicht und Eigenschaften kommen vom
  Gegenstand.
- **Charakterblatt:** Unter „Angriffe & Zauberwirken“ stehen nach den Waffen die Zauber, die angreifen, einen
  Rettungswurf verlangen, Schaden machen oder heilen: mit Zauberangriff oder SG und Attribut des Rettungswurfs,
  Schaden bzw. Heilung auf dem eigenen Grad (Zaubertricks nach Stufe) und einem Pfeil, wenn ein höherer Grad mehr
  Würfel bringt. Gelesen aus dem Text der Zauberbibliothek; beim Magier nur vorbereitete Zauber.
- **Charakterblatt:** Alle Klassenmerkmale mit Ladungen pro Rast (Kampfrausch, Göttliche Macht fokussieren,
  Zweiter Atem, Bardische Inspiration …) haben jetzt antippbare Punkte wie bisher nur die Ki-Punkte; eine Rast
  bringt sie zurück.
- **Kampagnenbuch:** Anschlagbrett für Quests auf dem Beamer: ein altes, verwittertes Holzbrett (unregelmässige
  Bretter mit Rissen, Astlöchern, Rostnägeln und Resten alter Aushänge) mit den Quests als angenagelte Zettel.
  Auf der Quest: „Am Anschlagbrett“, Art (Auftrag, Gesucht mit Bild, Bekanntmachung mit rotem Wachssiegel und
  eingeprägtem Wyrmdesk-Logo, Notiz), Aushangtext, Lohn und Unterschrift (leer: der Auftraggeber). Erledigte, gescheiterte und aufgegebene Quests
  tragen einen Stempel, neue Zettel leuchten beim ersten Zeigen auf. „📌 Brett“ oben zeigt und blendet aus,
  „📌 Gross zeigen“ holt einen Zettel nach vorn, Änderungen erscheinen sofort. Auch per Stream Deck.
- **Karte:** Im Werte-Fenster eines Monsters sind die Zauber aus seinen Zauberlisten unterstrichen. Mit der Maus
  darüberfahren (am Tablet antippen) zeigt, was der Zauber macht, aus der Zauberbibliothek, auf Deutsch, wo es
  eine Übersetzung gibt. Auch bei übersetzten Monstern, deren Zaubernamen DeepL eingedeutscht hat.
- **Karte:** Der Nebel des Krieges auf dem Beamer ist dunkelgrau statt schwarz und hat weiche Kanten. Der weiche
  Rand liegt ganz auf der offenen Seite: unter dem Nebel scheint nichts durch. Die Farbe lässt sich
  unter Einrichtung → Tisch einrichten → „Nebel auf dem Beamer“ wählen, „Standard“ holt das Grau zurück.
- **Karte:** Monster tauchen mit Sichtlinien früher auf dem Beamer auf: sobald ein guter Teil des Tokens
  (etwa ein Drittel) im Blickfeld ist, nicht erst, wenn seine Mitte es ist.
- **Kampagnenbuch:** „📱 Spieler“ oben zeigt die Adresse der Charakterblätter als QR-Code. Die Spieler scannen ihn
  mit dem Tablet, niemand muss die IP-Adresse heraussuchen. In der nativen App ermittelt Wyrmdesk die Adresse
  des Rechners im WLAN selbst; hat er mehrere (Kabel, WLAN, virtuelle Netze), lässt sich umschalten.
  „📽 Auf Beamer zeigen“ im selben Fenster bringt den Code gross auf den Beamer, ausblenden wie ein Handout.
  Auch per Stream Deck: die Adresse steht unter Einrichtung → Stream Deck, ein zweiter Druck blendet ihn aus.
- **Karte:** „Raster auf der Karte messen“ kehrt nach dem Messrechteck zur „Auswahl“ zurück. Bisher blieb es aktiv,
  und jedes weitere Ziehen (etwa um den Beamer-Rahmen zu verschieben) mass das Raster neu. Esc verlässt jedes
  Werkzeug, wenn gerade nichts gezeichnet wird.
- **Karte:** Raster sperren (Einrichtung → Raster): Feldgrösse und Versatz bleiben, Messen und die Felder sind aus.
  Karten aus einer Universal-VTT-Datei (Wyrmforge, Dungeondraft) bringen ihr Raster mit und sind gesperrt;
  „Raster wie beim Import“ stellt es wieder her.
- **Karte:** Im Tracker der Karte öffnet 📖 neben den Trefferpunkten eines Monsters seine Werte in einem eigenen
  Fenster über der Karte, verschiebbar an der Titelleiste, bis du es schliesst; mehrere gleichzeitig möglich.
- **Karte:** „▶ Encounter starten“ neben „Monster-Initiative“: Monster mit vollen Trefferpunkten, ohne temporäre
  Trefferpunkte und Zustände, Runde 1 beginnt beim Ersten in der Reihenfolge. Die Initiative bleibt.
- **Karte:** Encounter-Marker (Werkzeuge → ⚔, Taste E), nur für dich sichtbar: ein Klick darauf zeigt den
  Encounter im Tracker, ziehen verschiebt, Rechtsklick löscht. Der Marker des laufenden Encounters leuchtet.
- **Karte und Beamer:** Boss-Gegner haben auch am Token einen goldenen Rahmen, rund wie der Token.
- **Beamer:** Zauber und Gegenstände aus der Bibliothek mit „📽 Beamer“ zeigen: der Name oben, die Werte darunter,
  so gross, wie der Beamer es erlaubt. Ausblenden wie ein Handout über „📽 … ✕“ oben.
- **Charakterblatt:** Beim Stufenaufstieg stehen schon bekannte Zauber weiter in der Liste, ausgegraut und als
  „schon bekannt“ markiert, statt erneut zur Wahl. Erkannt auch an ihrem Namen, wenn das Blatt aus einem Import
  andere Kennungen trägt.

## 0.5.0 – Karten aus Wyrmforge: Licht, Wetter, Stockwerke

- **Karte:** In Wyrmforge für die Spieler ausgeblendete Objekte (z. B. Fallen) siehst du in der Karte blass, als
  gestricheltes rotes Feld mit durchgestrichenem Auge und Namen, auch unter dem Nebel; der Beamer zeigt sie
  nicht. Ein Klick mit „Auswahl“ auf das Auge deckt das Objekt für die Spieler auf (grün, offenes Auge), ein
  zweiter verdeckt es wieder. Dafür die Karte mit Wyrmforge ab dieser Version exportieren.
  Das Auge sitzt an der Ecke des Objekts, damit bei einer versteckten Laterne auch ihr Licht anklickbar bleibt.

- **Karte:** Stockwerke am Tisch. Die Stockwerke eines Gebäudes aus Wyrmforge stehen in der Szenenliste
  zusammen unter seinem Namen, das oberste zuoberst. Treppen, Leitern und Falltüren erscheinen in der Karte
  mit „↑“ oder „↓“ und ihrem Ziel; mit „Auswahl“ angeklickt gehen die Tokens an der Treppe aufs andere
  Stockwerk, an dieselbe Stelle der Treppe dort, und der Beamer folgt, wenn er das Stockwerk zeigte. Der
  Nebel des Kriegs bleibt pro Stockwerk erhalten.
  Wechselt der Beamer auf ein anderes Stockwerk desselben Gebäudes (Treppe, Szenenliste, Stream Deck),
  zeigt er dort denselben Ausschnitt.

- **Karte:** Wetter auf dem Beamer, für jede Szene: Nebel (ziehende Schwaden, Farbe wählbar), Regen und Schnee,
  getrieben vom Wind (Stärke und Richtung). Einstellbar unter „Sicht → Wetter“, mit Vorschau wie am Beamer;
  Karten aus Wyrmforge bringen ihr Wetter mit, ihre Räume drinnen bleiben trocken und klar. „⚡ Blitz“ lässt
  den Beamer kurz aufleuchten, auch vom Stream Deck aus (`/map/api/remote/lightning`).

- **Karte:** Licht am Spieltisch für Karten aus Wyrmforge. Fackeln, Kerzen und Laternen leuchten auf dem
  Beamer mit Schatten an den Wänden und flackern; es ist drinnen und draussen unterschiedlich dunkel. Unter
  „Sicht → Licht“ stellst du die Tageszeit (draussen) und die Dunkelheit drinnen ein und siehst auf Wunsch
  eine Vorschau wie am Beamer. Lichter mit „Auswahl“ anklicken löscht und entzündet sie.
  Ist das Licht beim Export aus Wyrmforge ins Bild eingebacken, steht dort ein Hinweis statt der Regler.
- **Karte:** Dunkelsicht: Ein Spieler-Token mit Sicht sieht im Dunkeln in Reichweite grau. Die Reichweite kommt
  aus dem Charakterblatt (Sinne, z. B. „Dunkelsicht 18 m“) oder wird beim Token eingetragen.

- **Karte:** Karten aus Wyrmforge importieren, dem Battlemap-Editor von Wyrmdesk: dieselbe Schaltfläche
  nimmt jetzt auch `.uvtt` aus Wyrmforge und dessen ZIP mit mehreren Stockwerken. Übernommen werden
  Geheimtüren (für die Spieler eine Wand, für dich violett und per Klick zu öffnen), Fenster (Sicht geht
  durch), einseitige Wände wie Klippenkanten (sperren die Sicht nur von einer Seite) und die Räume als
  Bereiche zum Aufdecken. Ein ZIP wird zu einer Szene pro Stockwerk, als ein Gebäude zusammengehörig, die
  Treppen verbunden. Lichter, Dunkelheit, Wetter und versteckte Objekte (Fallen) kommen mit und werden in
  den nächsten Schritten am Tisch sichtbar. Karten aus Dungeondraft laufen wie bisher.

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
