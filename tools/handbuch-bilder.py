"""Screenshots for the handbook (dmtool/backend/app/handbuch_static/{de,en}/img), from a demo campaign.

For each language it starts an empty Kampagnenbuch and an empty Charaktererstellung in a temporary
folder, fills them through their APIs with the demo campaign ("Die Glut von Ascheberg" / "Embers of
Ashford": places, NPCs, quest, handout, sessions, four characters made in the Charaktererstellung and
imported, two encounters, a dungeon map with walls, doors, fog and tokens), and takes every picture
with Microsoft Edge (headless, DevTools protocol) at 1280 x 800 as WebP. The website shows the same
pictures (sync-handbuch.sh in the website repo), so after a change of style: run this, look at the
pictures, commit them, sync the website.

Needs the Python environment of the native app (websockets, uvicorn, the Kampagnenbuch's packages),
Edge (or Chromium: EDGE=/usr/bin/chromium, in a container also EDGE_ARGS=--no-sandbox), and the internet: the library and the content of the Charaktererstellung come from the
Wyrmdesk-Inhalte on wyrmdesk.ch (WYRMDESK_CONTENT_URL for another address).

    dmtool/desktop/.venv/Scripts/python.exe tools/handbuch-bilder.py            # both languages
    dmtool/desktop/.venv/Scripts/python.exe tools/handbuch-bilder.py --lang de --only kb-pc,map-tools
    ... --keep        leaves the instances running at the end (to look around), Ctrl+C stops them
    ... --attach DIR  only the pictures, from instances still running with --keep (DIR as printed)
"""
import argparse
import asyncio
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import websockets

ROOT = Path(__file__).resolve().parent.parent
KB_DIR = ROOT / "dmtool" / "backend"
CC_DIR = ROOT / "charcreator" / "backend"
OUT = ROOT / "dmtool" / "backend" / "app" / "handbuch_static"
EDGE = Path(os.environ.get("EDGE", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"))
PORTS = {"de": (8570, 8571, 8580, 9330), "en": (8574, 8575, 8584, 9334)}  # kb, kb public, cc, edge
W, H = 1280, 800

# ---------- demo content ----------

DEMO = {
    "de": {
        "campaign": "Die Glut von Ascheberg",
        "places": [  # key, name, kind (stored German), parent key, summary
            ("village", "Ascheberg", "Dorf", None, "Ein Bergdorf an der alten Handelsstrasse, bekannt für seine Köhler."),
            ("tavern", "Zur Glühenden Esse", "Taverne", "village", "Die einzige Taverne im Dorf. Hier treffen sich Fuhrleute und Wachen."),
            ("tower", "Alter Wachturm", "Ruine", None, "Ein verlassener Wachturm über dem Pass, seit Jahren dem Verfall überlassen."),
        ],
        "npcs": [  # key, name, role, attitude, status, place key, body
            ("stein", "Hauptmann Stein", "Hauptmann der Dorfwache", "freundlich", "lebt", "village",
             "Ein grauhaariger Veteran, der die Wache von Ascheberg mit ruhiger Hand führt. Seit die Fuhrwerke "
             "verschwinden, schläft er schlecht.\n\nEr vermutet die Goblins von [[Grisk]] im [[Alter Wachturm]] "
             "und bezahlt jeden, der die Ladung zurückbringt."),
            ("hedda", "Hedda Kohlbrand", "Wirtin der Glühenden Esse", "freundlich", "lebt", "tavern",
             "Weiss alles, was im Dorf geredet wird, und erzählt es gegen ein gutes Trinkgeld."),
            ("grisk", "Grisk", "Anführer der Goblins", "feindlich", "lebt", "tower",
             "Ein gerissener Goblin-Boss mit einem Hang zu glänzenden Dingen. Trägt den [[Versiegelter Brief]] bei sich."),
        ],
        "faction": ("Die Aschenwacht", "aktiv", "wohlgesinnt", "village", "Die Dorfwache von Ascheberg unter [[Hauptmann Stein]]."),
        "item": ("Versiegelter Brief", "Brief", "grisk", "Ein Brief mit dem Wachssiegel des Grafen, noch ungeöffnet."),
        "quest": ("Die verschwundenen Fuhrwerke", "stein",
                  "Drei Fuhrwerke mit Erz sind auf dem Weg über den Pass verschwunden. [[Hauptmann Stein]] zahlt "
                  "50 GM für die Ladung und Nachricht über die Fuhrleute.",
                  "Grisk arbeitet nicht allein: Der Brief zeigt, dass jemand im Dorf den Goblins die Wege der "
                  "Fuhrwerke verrät. Die Spur führt zur [[Zur Glühenden Esse]]."),
        "handout": ("Der Brief des Grafen",
                    "## An die Helden von Ascheberg\n\nDas Erz der Fuhrwerke war für meine Schmiede bestimmt. Wer es "
                    "zurückbringt, wird es nicht bereuen.\n\n**Eilt euch.** Die Wintermonate kommen früh in den Bergen.\n\n"
                    "*Graf Aldwin von Ascheberg*"),
        "sessions": [
            ("Ankunft in Ascheberg", "2026-11-07", "played",
             "", "Die Gruppe erreicht Ascheberg und hört in der [[Zur Glühenden Esse]] von den verschwundenen "
             "Fuhrwerken. [[Hauptmann Stein]] bietet eine Belohnung an."),
            ("Der alte Wachturm", "2026-11-21", "planned",
             "## Vorbereitung\n\n- Spuren der Fuhrwerke führen zum [[Alter Wachturm]]\n- Wachraum: drei Goblins am "
             "Feuer, [[Grisk]] hinten bei den Fässern\n- In der Krypta: Ladung der Fuhrwerke, Skelette als Wächter\n\n"
             "## Belohnung\n\n- 50 GM von Hauptmann Stein\n- [[Versiegelter Brief]]", ""),
        ],
        "quest_note": "Radspuren hinter dem Turm entdeckt, zwei Fuhrwerke stehen noch im Hof.",
        # name, task, solution, hints, consequences
        "riddle": ("Die Runentür der Krypta", "ᚠ ᛖ ᚢ ᛖ ᚱ\n\nIch fresse alles und werde doch nie satt.\nGib mir zu trinken, und ich sterbe.",
                   "Feuer", ["In jeder Schmiede halte ich Hof.", "Ohne Luft verlösche ich."],
                   "Die Tür schwingt auf. Bei einer falschen Antwort glühen die Runen rot, und die Skelette erwachen."),
        "encounters": ("Wachraum im alten Turm", "Krypta"),
        "scene": "Alter Wachturm – Keller",
        "areas": ("Speisesaal", "Wachraum", "Krypta"),
        "sounds": {  # key: (name, kind); generated tones, the pictures only need the names
            "tavern": ("Ruhige Taverne", "music"), "fight": ("Kampf im Keller", "music"),
            "drip": ("Tropfender Keller", "ambience"), "fire": ("Kaminfeuer", "ambience"),
            "rain": ("Regen", "ambience"), "wind": ("Wind", "ambience"),
            "door": ("Tür knarrt", "effect"), "thunder": ("Donner", "effect"), "shriek": ("Goblin-Kreischen", "effect")},
        "note": "Unter dem Kamin: lose Steinplatte, darunter Grisks Beute (Wahrnehmung SG 13)",
        "place_text": {
            "village": "Rauch aus den Meilern liegt über den Dächern. Die Leute sind freundlich, aber seit dem Verschwinden der Fuhrwerke misstrauisch gegenüber Fremden.",
            "tavern": "Ein niedriger Schankraum mit einer riesigen Feuerstelle. [[Hedda Kohlbrand]] hört alles, was die Fuhrleute erzählen.\n\nIm Obergeschoss gibt es drei Zimmer, eines davon für die Gruppe.",
            "tower": "Der Turm selbst ist eingestürzt, doch der Keller ist trocken und gross genug für ein Goblin-Lager.",
        },
        "pc_line": {"Borin Eisenfaust": "Hügelzwerg, Kämpfer 1", "Mira Lindgrün": "Halbling, Schurkin 1",
                    "Liora Funkenschlag": "Hochelfe, Magierin 1", "Bruder Aldric": "Mensch, Kleriker 1"},
        "chars": [  # name, player, class id key, race key, background key
            ("Borin Eisenfaust", "Jonas", "fighter", "dwarf", "soldier"),
            ("Mira Lindgrün", "Lea", "rogue", "halfling", "criminal"),
            ("Liora Funkenschlag", "Sara", "wizard", "elf", "sage"),
            ("Bruder Aldric", "Tim", "cleric", "human", "acolyte"),
        ],
        "languages": {"dwarf": "Gemeinsprache, Zwergisch", "halfling": "Gemeinsprache, Halblingisch",
                      "elf": "Gemeinsprache, Elfisch, Drakonisch", "human": "Gemeinsprache, Celestisch"},
        "cc_campaigns": ("Die Glut von Ascheberg", "Einzelabenteuer: Der Schwarze Pfad"),
        "dates": ("Session 3", "Session 4"),
        "new_char": ("Elara Mondlicht", "Nina", "Hochelf"),
        # The register "Beschreibung" of the wizard (pub-describe); kinds of relations stay German (stored values).
        "describe": {
            "age": "112 Jahre", "height": "1,70 m", "weight": "55 kg", "eyes": "bernsteinfarben", "hair": "silberblond, geflochten",
            "skin": "hell, Tintenflecken an den Fingern",
            "appearance": "Schlank und aufrecht, in einem abgewetzten blauen Reisemantel. Am Gürtel hängt ein Zauberbuch mit Messingbeschlägen.",
            "personality": "Stellt zu jeder Antwort drei neue Fragen.", "ideals": "Wissen gehört allen, nicht nur den Mächtigen.",
            "bonds": "Das Zauberbuch ihrer Lehrmeisterin, das sie zu Ende schreiben will.", "flaws": "Liest lieber, als zuzuhören.",
            "backstory": "Liora wuchs in der Bibliothek von Silberhain auf und lernte bei Meisterin Ilsa die Feuermagie. Als Ilsa "
                         "auf einer Reise über den Pass verschwand, brach Liora auf, um ihre Spur zu finden.",
            "motivation": "Herausfinden, was mit Meisterin Ilsa geschah, und ihr Zauberbuch vollenden.",
            "factions": [{"name": "Bibliothek von Silberhain", "rank": "Schülerin", "note": "darf ins Archiv"}],
            "relationships": [{"name": "Meisterin Ilsa", "kind": "Mentor", "note": "verschollen"},
                              {"name": "Hedda Kohlbrand", "kind": "Freund", "note": "Wirtin in Ascheberg"}],
        },
    },
    "en": {
        "campaign": "Embers of Ashford",
        "places": [
            ("village", "Ashford", "Dorf", None, "A mountain village on the old trade road, known for its charcoal burners."),
            ("tavern", "The Glowing Forge", "Taverne", "village", "The only tavern in the village. Carters and guards meet here."),
            ("tower", "Old Watchtower", "Ruine", None, "An abandoned watchtower above the pass, left to decay for years."),
        ],
        "npcs": [
            ("stein", "Captain Stone", "Captain of the village guard", "freundlich", "lebt", "village",
             "A grey-haired veteran who leads the Ashford guard with a calm hand. Since the wagons started to "
             "vanish, he sleeps badly.\n\nHe suspects [[Grisk]]'s goblins in the [[Old Watchtower]] and pays "
             "anyone who brings the cargo back."),
            ("hedda", "Hedda Coalbrand", "Innkeeper of the Glowing Forge", "freundlich", "lebt", "tavern",
             "Knows everything that is said in the village, and tells it for a good tip."),
            ("grisk", "Grisk", "Leader of the goblins", "feindlich", "lebt", "tower",
             "A cunning goblin boss with a weakness for shiny things. Carries the [[Sealed Letter]]."),
        ],
        "faction": ("The Ash Watch", "aktiv", "wohlgesinnt", "village", "The village guard of Ashford under [[Captain Stone]]."),
        "item": ("Sealed Letter", "Letter", "grisk", "A letter with the count's wax seal, still unopened."),
        "quest": ("The Missing Wagons", "stein",
                  "Three wagons of ore have vanished on the way over the pass. [[Captain Stone]] pays 50 gp for the "
                  "cargo and news of the carters.",
                  "Grisk does not work alone: the letter shows that someone in the village tells the goblins the "
                  "routes of the wagons. The trail leads to [[The Glowing Forge]]."),
        "handout": ("The Count's Letter",
                    "## To the heroes of Ashford\n\nThe ore of those wagons was meant for my forge. Whoever brings it "
                    "back will not regret it.\n\n**Make haste.** Winter comes early in the mountains.\n\n"
                    "*Count Aldwin of Ashford*"),
        "sessions": [
            ("Arrival in Ashford", "2026-11-07", "played",
             "", "The party reaches Ashford and hears of the missing wagons in [[The Glowing Forge]]. "
             "[[Captain Stone]] offers a reward."),
            ("The Old Watchtower", "2026-11-21", "planned",
             "## Preparation\n\n- The wagon tracks lead to the [[Old Watchtower]]\n- Guard room: three goblins at the "
             "fire, [[Grisk]] at the back by the barrels\n- In the crypt: the wagons' cargo, skeletons on guard\n\n"
             "## Reward\n\n- 50 gp from Captain Stone\n- [[Sealed Letter]]", ""),
        ],
        "quest_note": "Found wheel tracks behind the tower, two wagons are still in the yard.",
        "riddle": ("The Rune Door of the Crypt", "ᚠ ᛁ ᚱ ᛖ\n\nI devour everything and am never full.\nGive me a drink, and I die.",
                   "Fire", ["I hold court in every forge.", "Without air I fade."],
                   "The door swings open. On a wrong answer the runes glow red and the skeletons awake."),
        "encounters": ("Guard Room in the Old Tower", "Crypt"),
        "scene": "Old Watchtower – Cellar",
        "areas": ("Dining Hall", "Guard Room", "Crypt"),
        "sounds": {
            "tavern": ("Quiet tavern", "music"), "fight": ("Cellar fight", "music"),
            "drip": ("Dripping cellar", "ambience"), "fire": ("Fireplace", "ambience"),
            "rain": ("Rain", "ambience"), "wind": ("Wind", "ambience"),
            "door": ("Creaking door", "effect"), "thunder": ("Thunder", "effect"), "shriek": ("Goblin shriek", "effect")},
        "note": "Under the hearth: a loose flagstone hides Grisk's loot (Perception DC 13)",
        "place_text": {
            "village": "Smoke from the kilns hangs over the roofs. The people are friendly, but since the wagons vanished they distrust strangers.",
            "tavern": "A low taproom with a huge fireplace. [[Hedda Coalbrand]] hears everything the carters tell.\n\nUpstairs there are three rooms, one of them for the party.",
            "tower": "The tower itself has collapsed, but the cellar is dry and large enough for a goblin camp.",
        },
        "pc_line": {"Borin Ironfist": "Hill dwarf, fighter 1", "Mira Greenleaf": "Halfling, rogue 1",
                    "Liora Sparkstrike": "High elf, wizard 1", "Brother Aldric": "Human, cleric 1"},
        "chars": [
            ("Borin Ironfist", "Jonas", "fighter", "dwarf", "soldier"),
            ("Mira Greenleaf", "Lea", "rogue", "halfling", "criminal"),
            ("Liora Sparkstrike", "Sara", "wizard", "elf", "sage"),
            ("Brother Aldric", "Tim", "cleric", "human", "acolyte"),
        ],
        "languages": {"dwarf": "Common, Dwarvish", "halfling": "Common, Halfling",
                      "elf": "Common, Elvish, Draconic", "human": "Common, Celestial"},
        "cc_campaigns": ("Embers of Ashford", "One-shot: The Black Path"),
        "dates": ("Session 3", "Session 4"),
        "new_char": ("Elara Moonlight", "Nina", "High Elf"),
        "describe": {
            "age": "112 years", "height": "5 ft 7 in", "weight": "120 lb", "eyes": "amber", "hair": "silver blonde, braided",
            "skin": "pale, ink stains on the fingers",
            "appearance": "Slim and upright, in a worn blue travelling cloak. A spellbook with brass fittings hangs from her belt.",
            "personality": "Answers every answer with three new questions.", "ideals": "Knowledge belongs to everyone, not just the powerful.",
            "bonds": "Her teacher's spellbook, which she means to finish.", "flaws": "Would rather read than listen.",
            "backstory": "Liora grew up in the library of Silverwood and learned fire magic from Master Ilsa. When Ilsa "
                         "vanished on a journey over the pass, Liora set out to find her trail.",
            "motivation": "Find out what happened to Master Ilsa and complete her spellbook.",
            "factions": [{"name": "Library of Silverwood", "rank": "Student", "note": "may enter the archive"}],
            "relationships": [{"name": "Master Ilsa", "kind": "Mentor", "note": "missing"},
                              {"name": "Hedda Coalbrand", "kind": "Freund", "note": "innkeeper in Ashford"}],
        },
    },
}

# The four characters, level 1 (2014 rules of the SRD): class, race and background by English name.
CHARS = {
    "fighter": {"class": "Fighter", "abilities": {"str": 15, "dex": 12, "con": 14, "int": 8, "wis": 13, "cha": 10},
                "skills": ["athletics", "perception"], "weapons": ["Longsword", "Handaxe"], "armor": "Chain mail",
                "shield": True, "spells": []},
    "rogue": {"class": "Rogue", "abilities": {"str": 8, "dex": 15, "con": 13, "int": 12, "wis": 14, "cha": 10},
              "skills": ["acrobatics", "perception", "investigation", "deception"], "weapons": ["Shortsword", "Shortbow"],
              "armor": "Leather", "shield": False, "spells": []},
    "wizard": {"class": "Wizard", "abilities": {"str": 8, "dex": 14, "con": 14, "int": 15, "wis": 12, "cha": 10},
               "skills": ["investigation", "insight"], "weapons": ["Quarterstaff"], "armor": None, "shield": False,
               "spells": [("Fire Bolt", False), ("Mage Hand", False), ("Light", False), ("Magic Missile", True),
                          ("Shield", True), ("Sleep", True), ("Mage Armor", True), ("Burning Hands", False)]},
    "cleric": {"class": "Cleric", "abilities": {"str": 14, "dex": 8, "con": 13, "int": 10, "wis": 15, "cha": 12},
               "skills": ["medicine", "persuasion"], "weapons": ["Mace"], "armor": "Scale mail", "shield": True,
               "spells": [("Sacred Flame", False), ("Guidance", False), ("Thaumaturgy", False), ("Bless", True),
                          ("Cure Wounds", True), ("Healing Word", True)]},
}
RACES = {"dwarf": "Hill Dwarf", "halfling": "Lightfoot", "elf": "High Elf", "human": "Human"}
BACKGROUNDS = {"soldier": "Soldier", "criminal": "Criminal", "sage": "Sage", "acolyte": "Acolyte"}
HIT_DIE = {"fighter": 10, "rogue": 8, "wizard": 6, "cleric": 8}

# ---------- the dungeon map (grid units, 50 px per cell) ----------

PPG = 50
MAP_W, MAP_H = 28, 24
ROOMS = {  # x0, y0, x1, y1
    "hall": (1, 6, 10, 17), "alcove": (4, 2, 7, 6), "corridor": (10, 10, 15, 12),
    "guard": (15, 4, 24, 13), "passage": (18, 13, 21, 15), "crypt": (15, 15, 26, 23),
}
WALLS = [  # polylines
    [(1, 6), (4, 6), (4, 2), (7, 2), (7, 6), (10, 6), (10, 10)], [(10, 12), (10, 17), (1, 17), (1, 6)],
    [(10, 10), (15, 10)], [(10, 12), (15, 12)],
    [(15, 10), (15, 4), (24, 4), (24, 13), (21, 13)], [(18, 13), (15, 13), (15, 12)],
    [(18, 13), (18, 15)], [(21, 13), (21, 15)],
    [(18, 15), (15, 15), (15, 23), (26, 23), (26, 15), (21, 15)],
]
DOORS = [((10, 10), (10, 12), False), ((15, 10), (15, 12), False), ((18, 15), (21, 15), True)]  # a, b, closed

MAP_JS = """
const P = %(ppg)d, rooms = %(rooms)s, walls = %(walls)s, doors = %(doors)s;
const c = document.createElement("canvas"); c.width = %(w)d * P; c.height = %(h)d * P;
document.body.style.margin = 0; document.body.append(c);
const g = c.getContext("2d");
let seed = 7; const rnd = () => (seed = (seed * 16807) %% 2147483647) / 2147483647;
g.fillStyle = "#15110e"; g.fillRect(0, 0, c.width, c.height);
for (const [name, [x0, y0, x1, y1]] of Object.entries(rooms)) {
  const crypt = name === "crypt";
  for (let x = x0; x < x1; x++) for (let y = y0; y < y1; y++) {
    const v = (crypt ? 88 : 128) + Math.round(rnd() * 26);
    g.fillStyle = `rgb(${v},${v - 6},${v - 14})`;
    g.fillRect(x * P, y * P, P, P);
    g.fillStyle = `rgba(0,0,0,${0.08 + rnd() * 0.08})`;  // worn stone
    g.fillRect(x * P + rnd() * P * 0.6, y * P + rnd() * P * 0.6, P * 0.35, P * 0.25);
    g.strokeStyle = "rgba(40,32,26,0.55)"; g.lineWidth = 2; g.strokeRect(x * P + 1, y * P + 1, P - 2, P - 2);
  }
}
const disc = (x, y, r, fill, line) => { g.beginPath(); g.arc(x * P, y * P, r * P, 0, 7); g.fillStyle = fill; g.fill();
  if (line) { g.strokeStyle = line; g.lineWidth = 4; g.stroke(); } };
const box = (x0, y0, x1, y1, fill, line) => { g.fillStyle = fill; g.fillRect(x0 * P, y0 * P, (x1 - x0) * P, (y1 - y0) * P);
  if (line) { g.strokeStyle = line; g.lineWidth = 4; g.strokeRect(x0 * P, y0 * P, (x1 - x0) * P, (y1 - y0) * P); } };
// dining hall: long table with benches, a hearth
box(3, 9.5, 8, 12.5, "#7a4a2a", "#3d2414");
for (const x of [3.6, 4.8, 6, 7.2]) for (const y of [9, 13]) disc(x, y, 0.32, "#5a361f", "#2e1b0f");
box(1, 14.6, 2.4, 16.6, "#3a2f28", "#221a14"); disc(1.7, 15.6, 0.45, "#e07a2e", "#7a2e10");
// stairs in the alcove
for (let i = 0; i < 6; i++) box(4.1, 2.1 + i * 0.6, 6.9, 2.6 + i * 0.6, i %% 2 ? "#6f6559" : "#7d7366", "#3a332c");
// guard room: fire pit, barrels, bedrolls, a table
disc(19.5, 8.5, 0.75, "#3a302a", "#1e1813"); disc(19.5, 8.5, 0.45, "#f08a2c", "#a03a12"); disc(19.5, 8.5, 0.2, "#ffd27a");
for (const [x, y] of [[22.6, 5.2], [23.4, 5.2], [23, 6]]) disc(x, y, 0.42, "#7a4a24", "#3a2210");
for (const [x, y] of [[16, 5], [16, 7]]) box(15.4, y, 17.6, y + 1, "#6b5a3a", "#3a3020");
box(21.5, 10.5, 23.5, 12, "#7a4a2a", "#3d2414");
// crypt: sarcophagus, pillars
box(18.5, 17.6, 22.5, 20.4, "#6e6a64", "#2c2a27"); box(19, 18.1, 22, 19.9, "#85807a", "#4a4640");
for (const [x, y] of [[16.5, 16.5], [24.5, 16.5], [16.5, 21.5], [24.5, 21.5]]) disc(x, y, 0.5, "#4a4641", "#26231f");
// walls and doors
g.lineCap = "square"; g.strokeStyle = "#2a231d"; g.lineWidth = 12;
for (const line of walls) { g.beginPath(); line.forEach(([x, y], i) => i ? g.lineTo(x * P, y * P) : g.moveTo(x * P, y * P)); g.stroke(); }
for (const [[ax, ay], [bx, by], closed] of doors) {
  g.lineWidth = 12; g.strokeStyle = "#15110e"; g.beginPath(); g.moveTo(ax * P, ay * P); g.lineTo(bx * P, by * P); g.stroke();
  g.lineWidth = 8; g.strokeStyle = "#8a5a2e"; g.beginPath(); g.moveTo(ax * P, ay * P); g.lineTo(bx * P, by * P); g.stroke();
}
"""


def map_js() -> str:
    return MAP_JS % {"ppg": PPG, "w": MAP_W, "h": MAP_H, "rooms": json.dumps(ROOMS), "walls": json.dumps(WALLS),
                     "doors": json.dumps([[list(a), list(b), c] for a, b, c in DOORS])}


def room_poly(*names) -> list[list[float]]:
    """A rectangle's corners in map pixels (one room), for fog and areas."""
    x0, y0, x1, y1 = ROOMS[names[0]]
    return [[x0 * PPG, y0 * PPG], [x1 * PPG, y0 * PPG], [x1 * PPG, y1 * PPG], [x0 * PPG, y1 * PPG]]


def cell(x: float, y: float) -> tuple[float, float]:
    return (x + 0.5) * PPG, (y + 0.5) * PPG


# ---------- HTTP ----------

class Api:
    def __init__(self, base: str, auth: str | None = None):
        self.base = base.rstrip("/")
        self.auth = auth

    def __call__(self, method: str, path: str, body=None, raw: bytes | None = None, ctype="application/json"):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        headers = {"Content-Type": ctype} if data is not None else {}
        if self.auth:
            headers["Authorization"] = self.auth
        req = urllib.request.Request(self.base + path, data, headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=600) as resp:
                text = resp.read()
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"{method} {path}: {e.code} {e.read()[:300]!r}") from None
        return json.loads(text) if text else None


def wait_for(url: str, seconds: float = 60) -> None:
    end = time.time() + seconds
    while time.time() < end:
        try:
            urllib.request.urlopen(url, timeout=2)
            return
        except Exception:
            time.sleep(0.4)
    raise RuntimeError(f"{url} antwortet nicht")


# ---------- the instances ----------

def start_instances(lang: str, data: Path) -> list[subprocess.Popen]:
    kb, kb_pub, cc, _ = PORTS[lang]
    py = sys.executable
    env = dict(os.environ, UI_LANG=lang, PYTHONIOENCODING="utf-8")
    kb_env = dict(env, DB_PATH=str(data / "kb" / "dmtool.db"), BACKUP_DIR=str(data / "kb" / "backups"),
                  COMBAT_DB_PATH=str(data / "kb" / "combat" / "combattracker.db"),
                  MAP_DB_PATH=str(data / "kb" / "battlemap" / "battlemap.db"),
                  GM_HOST="127.0.0.1", GM_PORT=str(kb), PUBLIC_LISTEN_PORT=str(kb_pub))
    cc_env = dict(env, DB_PATH=str(data / "cc" / "charcreator.db"))
    (data / "cc").mkdir(parents=True, exist_ok=True)
    log = open(data / "server.log", "ab")
    procs = [
        subprocess.Popen([py, "-m", "app.run"], cwd=KB_DIR, env=kb_env, stdout=log, stderr=log),
        subprocess.Popen([py, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(cc)],
                         cwd=CC_DIR, env=cc_env, stdout=log, stderr=log),
    ]
    wait_for(f"http://127.0.0.1:{kb}/api/settings")
    wait_for(f"http://127.0.0.1:{cc}/")
    return procs


def admin_auth(data: Path) -> str:
    # The Charaktererstellung makes up its admin password on the first start and keeps it next to its data.
    pw = (data / "cc" / "admin-password").read_text(encoding="utf-8").strip()
    return "Basic " + base64.b64encode(f"admin:{pw}".encode()).decode()


# ---------- Edge over the DevTools protocol ----------

class Page:
    def __init__(self, ws):
        self.ws = ws
        self.n = 0
        self.events: list[dict] = []

    async def send(self, method: str, **params):
        self.n += 1
        my = self.n
        await self.ws.send(json.dumps({"id": my, "method": method, "params": params}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("id") == my:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})
            self.events.append(msg)

    async def js(self, code: str):
        r = await self.send("Runtime.evaluate", expression=f"(async () => {{ {code} }})()", awaitPromise=True,
                            returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(f"JS: {r['exceptionDetails'].get('exception', {}).get('description') or r['exceptionDetails']}")
        return r.get("result", {}).get("value")

    async def goto(self, url: str, settle: float = 1.5):
        await self.send("Page.navigate", url=url)
        await self.js("""await new Promise(r => { if (document.readyState === "complete") r(); else addEventListener("load", r); });
                         if (document.fonts) await document.fonts.ready;""")
        await asyncio.sleep(settle)

    async def shot(self, path: Path, fmt: str = "webp"):
        # Fonts used only by what the last step opened (the wizard's headings) load late.
        await self.js("if (document.fonts) await document.fonts.ready;")
        await asyncio.sleep(0.3)
        r = await self.send("Page.captureScreenshot", format=fmt, quality=88,
                            clip={"x": 0, "y": 0, "width": W, "height": H, "scale": 1})
        path.write_bytes(base64.b64decode(r["data"]))


class Edge:
    def __init__(self, port: int, profile: Path, lang: str):
        self.port = port
        self.proc = subprocess.Popen([str(EDGE), "--headless=new", f"--remote-debugging-port={port}",
                                      f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
                                      "--disable-extensions", "--hide-scrollbars", f"--lang={lang}", "--force-color-profile=srgb",
                                      "--autoplay-policy=no-user-gesture-required", "--mute-audio",
                                      *os.environ.get("EDGE_ARGS", "").split(),
                                      f"--window-size={W},{H}", "about:blank"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        wait_for(f"http://127.0.0.1:{port}/json/version", 30)

    async def page(self, width: int = W, height: int = H, auth: str | None = None) -> tuple[Page, object]:
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/json/new?about:blank", method="PUT")
        target = json.loads(urllib.request.urlopen(req).read())
        ws = await websockets.connect(target["webSocketDebuggerUrl"], max_size=64 * 1024 * 1024)
        p = Page(ws)
        await p.send("Page.enable")
        await p.send("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=False)
        if auth:
            await p.send("Network.enable")
            await p.send("Network.setExtraHTTPHeaders", headers={"Authorization": auth})
        return p, ws

    def close(self):
        self.proc.terminate()


async def render_map(edge: Edge) -> bytes:
    w, h = MAP_W * PPG, MAP_H * PPG
    page, ws = await edge.page(w, h)
    await page.goto("about:blank", 0.2)
    await page.js(map_js())
    r = await page.send("Page.captureScreenshot", format="png", clip={"x": 0, "y": 0, "width": w, "height": h, "scale": 1})
    await ws.close()
    return base64.b64decode(r["data"])


# ---------- filling the instances ----------

def by_en(rows: list[dict], name: str, **match) -> dict:
    for r in rows:
        if name in (r.get("name_en"), r.get("name")) and all(r.get(k) == v for k, v in match.items()):
            return r
    raise KeyError(name)


def make_sheet(key: str, race: dict, bg: dict, cls: dict, items: list[dict], spells: list[dict], lang: str,
               languages: str) -> tuple[dict, int, int, int]:
    spec = CHARS[key]
    base = spec["abilities"]
    ab = dict(base)
    for k, v in ((race.get("data") or {}).get("asi") or {}).get("fixed", {}).items():
        ab[k] += v
    mod = {k: (v - 10) // 2 for k, v in ab.items()}
    hp = HIT_DIE[key] + mod["con"] + (1 if race["name_en"] == "Hill Dwarf" else 0)
    armor = by_en(items, spec["armor"]) if spec["armor"] else None
    shield = by_en(items, "Shield") if spec["shield"] else None
    if armor:
        a = armor["stat_block"]["armor"]
        ac = a["base_ac"] + (min(mod["dex"], a["max_dex"]) if a.get("max_dex") is not None else mod["dex"])
    else:
        ac = 10 + mod["dex"]
    ac += 2 if shield else 0

    def gear(name):
        it = by_en(items, name)
        w = dict(it["stat_block"]["weapon"], bonus=0, base=it["name"])
        return {"item_id": it["id"], "name": it["name"], "weapon": w,
                "two_handed": any("two-handed" in p for p in w.get("properties", []))}

    def ref(o, **extra):
        return {"id": o["id"], "name": o["name"], "name_en": o["name_en"], "is_2024": bool(o["is_2024"]), **extra}

    sheet = {
        "abilities": ab, "ability_base": base, "ability_choice": {},
        "class_key": key, "class_ref": ref(cls), "char_class": cls["name"] if lang == "de" else cls["name_en"],
        "subclass": "", "subclass_ref": None, "level": 1,
        "race": race["name"] if lang == "de" else race["name_en"],
        "race_ref": ref(race, asi=race["data"].get("asi"), speed=race["data"].get("speed")),
        "background": bg["name"] if lang == "de" else bg["name_en"],
        "background_ref": ref(bg, asi=bg["data"].get("asi"), skills=bg["data"].get("skills")),
        "feats": [], "alignment": None, "xp": None, "inspiration": False,
        "save_prof": cls["data"]["saves"], "skill_prof": sorted(set(spec["skills"]) | set(bg["data"].get("skills") or [])),
        "skill_expertise": [], "speed_adjust": 0, "initiative_adjust": 0, "languages": languages,
        "proficiencies": None, "attacks": [], "equipment": None, "coins": {"gp": 15},
        "personality": "", "ideals": "", "bonds": "", "flaws": "", "features": None, "spells": None,
        "equipped": {"armor": {"item_id": armor["id"], "name": armor["name"]} if armor else None,
                     "shield": {"item_id": shield["id"], "name": shield["name"]} if shield else None,
                     "weapons": [gear(n) for n in spec["weapons"]], "worn": []},
        "mage_armor": False, "ac_adjust": 0,
        "spell_list": [{"id": by_en(spells, n)["id"], "name": by_en(spells, n)["name"],
                        "level": by_en(spells, n)["level_int"], "prepared": p} for n, p in spec["spells"]],
        "passive_perception": 10 + mod["wis"] + (2 if "perception" in spec["skills"] else 0),
        "speed_ft": race["data"]["speed"]["walk"],
    }
    sheet["speed"] = f"{round(sheet['speed_ft'] * 0.3, 1):g} m" if lang == "de" else f"{sheet['speed_ft']} ft"
    return sheet, hp, ac, mod["dex"]


async def render_picture(edge: Edge) -> bytes:
    """The large picture of the wizard's "Beschreibung" register: the class picture widened to a landscape
    picture (its background stretched to both sides), as PNG."""
    svg = (CC_DIR / "app" / "shared_static" / "class-portraits" / "wizard.svg").read_text(encoding="utf-8")
    svg = svg.replace('viewBox="0 0 512 512"', 'viewBox="-200 0 912 512"').replace(
        '<rect width="512" height="512"', '<rect x="-200" width="912" height="512"')
    w, h = 1140, 640
    page, ws = await edge.page(w, h)
    await page.goto("about:blank", 0.2)
    await page.js(f"document.body.style.margin = '0'; const i = new Image({w}, {h});"
                  f"i.src = 'data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}';"
                  "document.body.append(i); await i.decode();")
    r = await page.send("Page.captureScreenshot", format="png", clip={"x": 0, "y": 0, "width": w, "height": h, "scale": 1})
    await ws.close()
    return base64.b64decode(r["data"])


def seed(lang: str, data: Path, map_png: bytes, picture: bytes) -> dict:
    d = DEMO[lang]
    kb_port, kb_pub, cc_port, _ = PORTS[lang]
    kb = Api(f"http://127.0.0.1:{kb_port}")
    cc = Api(f"http://127.0.0.1:{cc_port}", admin_auth(data))
    ids: dict = {}

    print("  Bibliothek (Wyrmdesk-Inhalte) …", flush=True)
    preview = kb("POST", "/api/library/import/preview", {"source": "wyrmdesk", "kinds": [
        "classes", "subclasses", "races", "backgrounds", "feats", "spells", "items", "monsters"]})
    kb("POST", "/api/library/import/run", {
        "token": preview["token"], "picks": [{"i": r["i"]} for r in preview["rows"] if not r["twin"] and not r["blocked"]]})
    cc("POST", "/api/admin/content/wyrmdesk")

    print("  Kampagne …", flush=True)
    camp = kb("POST", "/api/campaigns", {"name": d["campaign"], "calendar": {"type": "none"}})
    cid = ids["campaign"] = camp["id"]
    kb("PATCH", "/api/settings", {"campaign_id": cid})

    def entry(type_, name, summary="", body="", status="", parent=None, fields=None, **patch):
        e = kb("POST", "/api/entries", {"campaign_id": cid, "type": type_, "name": name, "summary": summary,
                                         "body": body, "status": status, "parent_id": parent, "fields": fields or {}})
        if patch:
            kb("PATCH", f"/api/entries/{e['id']}", patch)
        return e["id"]

    for key, name, kind, parent, summary in d["places"]:
        ids[key] = entry("place", name, summary, d["place_text"][key], parent=ids.get(parent), fields={"kind": kind}, known=True)
    for key, name, role, attitude, status, place, body in d["npcs"]:
        ids[key] = entry("npc", name, role, body, status, ids[place], {"role": role, "attitude": attitude}, known=True)
    fname, fstatus, standing, seat, fbody = d["faction"]
    ids["faction"] = entry("faction", fname, "", fbody, fstatus, ids[seat], {"standing": standing})
    iname, ikind, owner, ibody = d["item"]
    ids["item"] = entry("item", iname, ibody, ibody, "", ids[owner], {"kind": ikind})
    qname, giver, qbody, qsecret = d["quest"]
    ids["quest"] = entry("quest", qname, qbody.split(".")[0] + ".", qbody, "offen", ids[giver], secrets=qsecret, known=True)
    kb("POST", f"/map/api/lookup-quests/{ids['quest']}/notes", {"text": d["quest_note"]})
    rname, rtask, solution, hints, after = d["riddle"]
    ids["riddle"] = entry("riddle", rname, "", rtask, "offen", ids["tower"],
                          {"solution": solution, "hints": hints, "answer": "feld", "material": "stein"}, secrets=after)
    kb("PATCH", f"/api/riddles/{ids['riddle']}/play", {"hints": 1})
    hname, htext = d["handout"]
    ids["handout"] = entry("handout", hname, "", htext)

    print("  Charaktere (Charaktererstellung → Kampagnenbuch) …", flush=True)
    c1, c2 = d["cc_campaigns"]
    ccamp = cc("POST", "/api/admin/campaigns", {"name": c1})
    cc("POST", "/api/admin/campaigns", {"name": c2})
    token = ids["cc_token"] = ccamp["token"]
    opts = cc("GET", f"/api/k/{token}/options")
    items = cc("GET", f"/api/k/{token}/items")
    spells = cc("GET", f"/api/k/{token}/spells")
    for name, player, key, race_key, bg_key in d["chars"]:
        race = by_en([o for o in opts if o["kind"] == "races"], RACES[race_key], is_2024=0)
        bg = by_en([o for o in opts if o["kind"] == "backgrounds"], BACKGROUNDS[bg_key],
                   is_2024=0 if bg_key == "acolyte" else 1)
        cls = by_en([o for o in opts if o["kind"] == "classes"], CHARS[key]["class"], is_2024=0)
        sheet, hp, ac, init = make_sheet(key, race, bg, cls, items, spells, lang, d["languages"][race_key])
        if key == "wizard":
            sheet.update(d["describe"])
        ch = cc("POST", f"/api/k/{token}/characters", {"player_name": player, "name": name, "max_hp": hp, "ac": ac,
                                                         "initiative_bonus": init, "stat_block": sheet})
        if key == "wizard":  # the large picture travels with the export into the Kampagnenbuch
            cc("POST", f"/api/k/{token}/characters/{ch['id']}/image?filename=liora.png", raw=picture)
        cc("PUT", f"/api/k/{token}/characters/{ch['id']}/status", {"status": "fertig"})
    for i, title in enumerate(d["dates"]):
        cc("POST", f"/api/admin/campaigns/{ccamp['id']}/dates", {"date": f"2026-12-{5 + 7 * i:02d}", "note": title})
    export = cc("GET", f"/api/admin/characters/export?campaign_id={ccamp['id']}")
    kb("POST", f"/api/characters/import?campaign_id={cid}", export)
    chars = {c["name"]: c for c in kb("GET", f"/api/characters?campaign_id={cid}")}
    ids["chars"] = {c["name"]: c["id"] for c in chars.values()}
    index = kb("GET", f"/api/campaigns/{cid}/index")
    ids["pc_entries"] = {e["name"]: e["id"] for e in index["entries"] if e["type"] == "pc"}
    for name, player, key, race_key, _ in d["chars"]:
        kb("PATCH", f"/api/entries/{ids['pc_entries'][name]}", {"fields": {"player": player, "class": d["pc_line"][name]}})

    print("  Charakter-Abgleich …", flush=True)
    cc_camp = next(c for c in cc("GET", "/api/admin/campaigns") if c["token"] == ids["cc_token"])
    key = cc("POST", f"/api/admin/campaigns/{cc_camp['id']}/sync-key")["sync_key"]
    kb("PATCH", f"/api/campaigns/{cid}", {"sync_url": f"http://127.0.0.1:{cc_port}",
                                          "sync_campaign_token": ids["cc_token"], "sync_key": key})
    kb("POST", f"/api/campaigns/{cid}/sync")
    wizard = ids["chars"][d["chars"][2][0]]
    kb("POST", f"/api/characters/{wizard}/sync-snapshot",
       {"label": {"de": "Vor dem Abstieg in den Keller", "en": "Before going down to the cellar"}[lang]})
    hp = kb("GET", f"/api/characters/{wizard}")["current_hp"]
    kb("PUT", f"/api/characters/{wizard}/hp", {"current_hp": hp - 2})
    kb("POST", f"/api/campaigns/{cid}/sync")

    print("  Encounter …", flush=True)
    tr = Api(f"http://127.0.0.1:{kb_port}/tracker")
    monsters = kb("GET", "/api/monsters/custom")

    def monster(name):
        return next(m for m in monsters if m["name"] in (name,) or m.get("name_en") == name)

    enc1 = tr("POST", "/api/encounters", {"campaign_id": cid, "name": d["encounters"][0]})
    enc2 = tr("POST", "/api/encounters", {"campaign_id": cid, "name": d["encounters"][1]})
    ids["encounters"] = [enc1["id"], enc2["id"]]
    # A new encounter starts with the whole party: only their initiative is set.
    combatants = {c["name"]: c for c in enc1["combatants"] if c["kind"] == "pc"}
    for (name, *_), ini in zip(d["chars"], [17, 15, 12, 9]):
        tr("PATCH", f"/api/encounters/{enc1['id']}/combatants/{combatants[name]['id']}", {"initiative": ini})
    goblin = monster("Goblin")
    for ini in (14, 11, 6):
        combatants.setdefault("goblins", []).append(tr("POST", f"/api/encounters/{enc1['id']}/combatants",
                                                       {"kind": "monster", "source": "custom", "ref": str(goblin["id"]), "initiative": ini}))
    boss = tr("POST", f"/api/encounters/{enc1['id']}/combatants",
              {"kind": "monster", "source": "custom", "ref": str(monster("Goblin Boss")["id"]), "initiative": 13})
    tr("PATCH", f"/api/encounters/{enc1['id']}/combatants/{boss['id']}", {"name": "Grisk", "is_boss": True})
    combatants["grisk"] = boss
    first_goblin = combatants["goblins"][0]
    tr("PATCH", f"/api/encounters/{enc1['id']}/combatants/{first_goblin['id']}", {"current_hp": 0})
    tr("PATCH", f"/api/encounters/{enc1['id']}/combatants/{combatants['goblins'][1]['id']}", {"hp_delta": -3})
    tr("PATCH", f"/api/encounters/{enc1['id']}/combatants/{combatants[d['chars'][0][0]]['id']}",
       {"hp_delta": -4, "status_effects": ["poisoned"]})
    skeleton = monster("Skeleton")
    for ini in (10, 7):
        tr("POST", f"/api/encounters/{enc2['id']}/combatants", {"kind": "monster", "source": "custom", "ref": str(skeleton["id"]), "initiative": ini})
    tr("POST", f"/api/encounters/{enc1['id']}/next-turn")  # Borin has acted: Mira's turn
    tr("PUT", "/api/display/encounter", {"encounter_id": enc1["id"]})
    ids["combatants"] = combatants

    print("  Sessions, Timeline …", flush=True)
    for i, (title, date, status, prep, recap) in enumerate(d["sessions"], start=1):
        s = kb("POST", "/api/sessions", {"campaign_id": cid, "title": title, "played_on": date, "number": i, "status": status})
        patch = {"prep": prep, "recap": recap}
        if status == "planned":
            patch["encounter_ids"] = ids["encounters"]
            ids["session"] = s["id"]
        kb("PATCH", f"/api/sessions/{s['id']}", patch)

    print("  Karte …", flush=True)
    m = Api(f"http://127.0.0.1:{kb_port}/map")
    uvtt = {"format": 0.3, "resolution": {"map_origin": {"x": 0, "y": 0}, "map_size": {"x": MAP_W, "y": MAP_H},
                                          "pixels_per_grid": PPG},
            "line_of_sight": [[{"x": x, "y": y} for x, y in line] for line in WALLS],
            "portals": [{"position": {"x": (a[0] + b[0]) / 2, "y": (a[1] + b[1]) / 2},
                         "bounds": [{"x": a[0], "y": a[1]}, {"x": b[0], "y": b[1]}], "rotation": 0,
                         "closed": closed, "freestanding": False} for a, b, closed in DOORS],
            "image": base64.b64encode(map_png).decode()}
    sc = m("POST", "/api/scenes/import-uvtt?filename=keller.dd2vtt", raw=json.dumps(uvtt).encode())
    sid = ids["scene"] = sc["id"]
    gx, gy = cell(13, 11)
    m("PATCH", f"/api/scenes/{sid}", {"name": d["scene"], "campaign_id": cid, "view_x": gx, "view_y": gy, "show_grid": True})
    for name, room in zip(d["areas"], ("hall", "guard", "crypt")):
        m("POST", f"/api/scenes/{sid}/areas", {"name": name, "points": room_poly(room)})
    for room in ("hall", "corridor", "guard", "alcove"):
        m("POST", f"/api/scenes/{sid}/fog", {"mode": "reveal", "shape": "poly", "points": room_poly(room), "radius": 0})
    m("PUT", "/api/tracker/encounter", {"encounter_id": enc1["id"]})
    time.sleep(1.5)  # the map picks up the tracker on its next poll
    m("POST", f"/api/scenes/{sid}/tokens/from-tracker")
    scene = m("GET", f"/api/scenes/{sid}")
    spots = {d["chars"][0][0]: (13, 10), d["chars"][1][0]: (14, 11), d["chars"][2][0]: (12, 10), d["chars"][3][0]: (13, 11),
             "Grisk": (21, 6)}
    goblin_spots = iter([(18, 9), (21, 9), (20, 6)])
    for t in scene["tokens"]:
        x, y = spots.get(t["name"]) or next(goblin_spots)
        px, py = cell(x, y)
        patch = {"x": px, "y": py}
        if t["name"] in [c[0] for c in d["chars"]]:
            patch["on_player"] = True
        if t["name"] == d["chars"][1][0]:
            patch["vision"] = True
        m("PATCH", f"/api/tokens/{t['id']}", patch)
    m("PATCH", f"/api/scenes/{sid}", {"vision_enabled": True})
    nx, ny = cell(1, 14)
    m("POST", f"/api/scenes/{sid}/notes", {"x": nx, "y": ny, "text": d["note"], "open": True})
    m("PATCH", "/api/settings", {"active_scene_id": sid, "title_screen": False, "tracker_strip": True})
    seed_audio(m, d, ids, scene)
    return ids


def tone(seconds: float, freq: float) -> bytes:
    """A short WAV (a soft tone), standing in for the sounds of the demo."""
    import io
    import math
    import struct
    import wave
    rate = 8000
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        n = int(seconds * rate)
        w.writeframes(b"".join(struct.pack("<h", int(3000 * math.sin(2 * math.pi * freq * i / rate)
                                                     * min(1, i / 400, (n - i) / 400))) for i in range(n)))
    return buf.getvalue()


def seed_audio(m: "Api", d: dict, ids: dict, scene: dict) -> None:
    """Sounds, a mood for the cellar and the tavern, fight music, a door and a monster's turn (Audio pictures)."""
    print("  Audio …", flush=True)
    a = {}
    for i, (key, (name, kind)) in enumerate(d["sounds"].items()):
        seconds = {"music": 90, "ambience": 30, "effect": 2}[kind]
        a[key] = m("POST", f"/api/audio?filename={key}.wav&kind={kind}&name={urllib.parse.quote(name)}",
                   raw=tone(seconds, 220 + 40 * i), ctype="audio/wav")["id"]
    sid = ids["scene"]
    m("PATCH", f"/api/scenes/{sid}/audio", {"music": a["tavern"], "ambience": [a["drip"]], "auto": False})
    m("PATCH", "/api/audio-weather", {"rain": a["rain"], "wind": a["wind"], "thunder": a["thunder"]})
    m("PATCH", "/api/audio-duck", {"duck": 0.5})
    m("PATCH", f"/api/lookup-story/{ids['tavern']}/audio", {"music": a["tavern"], "ambience": [a["fire"]]})
    m("PATCH", "/api/tracker/audio", {"music": a["fight"]})
    m("PATCH", "/api/audio-monsters", {"name": "Grisk", "audio_id": a["shriek"]})
    m("PATCH", f"/api/scenes/{sid}/areas/{scene['areas'][1]['id']}", {"sound": a["door"]})


# ---------- the pictures ----------

WAIT = "await new Promise(r => setTimeout(r, 800));"


def until(cond: str, seconds: int = 15) -> str:
    """Waits until the JS expression cond is true (a page still loading), at most seconds."""
    return f"for (let i = 0; i < {seconds * 5} && !({cond}); i++) await new Promise(r => setTimeout(r, 200));"


def click(sel: str) -> str:
    return f"{{ {until(f'document.querySelector({json.dumps(sel)})')} document.querySelector({json.dumps(sel)}).click(); {WAIT} }}"


def typed(sel: str, text: str) -> str:
    return (f"{{ {until(f'document.querySelector({json.dumps(sel)})')} const el = document.querySelector({json.dumps(sel)}); el.value = {json.dumps(text)};"
            f"el.dispatchEvent(new Event('input', {{bubbles: true}})); {WAIT} }}")


def pick(sel: str, text: str) -> str:
    """Clicks the first element matching sel whose text contains text."""
    return (f"{{ [...document.querySelectorAll({json.dumps(sel)})].find(e => e.textContent.includes({json.dumps(text)})).click();"
            f" {WAIT} }}")


def map_panel(name: str) -> str:
    # The rail opens and closes its panel, and the map remembers the last one: open it unless it is.
    return (f"{{ const b = document.querySelector('#rail [data-panel={json.dumps(name)}]');"
            f"if (!b.classList.contains('open')) b.click(); {WAIT} }}")


def shots(lang: str, ids: dict) -> list[tuple]:
    """(part, path, [(file, js before the picture), …]): one page, one or more pictures in a row.
    part: kb (DM side of the Kampagnenbuch), pub (its public port), cc, cc-admin (with the admin login)."""
    d = DEMO[lang]
    pc = d["chars"][2][0]  # the wizard
    kb_rail = lambda topic: (f"const b = document.querySelector('#rail button[data-topic={json.dumps(topic)}]');"
                             f"if (!b.classList.contains('open')) b.click(); {WAIT}")
    new_char = d["new_char"]
    return [
        ("kb", "/#", [("kb-home", "")]),
        ("kb", f"/#session/{ids['session']}", [("kb-session", "")]),
        ("kb", f"/#entry/{ids['stein']}", [("kb-npc", kb_rail("npc"))]),
        ("kb", f"/#entry/{ids['tavern']}", [("kb-places", kb_rail("place"))]),
        ("kb", f"/#entry/{ids['quest']}", [("kb-quest", kb_rail("quest"))]),
        ("kb", f"/#entry/{ids['handout']}", [("kb-handout", kb_rail("handout"))]),
        ("kb", f"/#entry/{ids['pc_entries'][pc]}", [("kb-pc", kb_rail("pc") + until("document.querySelector('.pc-sheet')") + WAIT),
                                                          ("kb-history", pick(".sync-bar button", "🕓") + until("document.querySelector('.history-summary')") + WAIT)]),
        ("kb", "/#library/bestiary", [("kb-bestiary", typed("#bestiary-search", "Goblin")),
                                      ("kb-import", click("#lib-bestiary .lib-import-btn") + "document.querySelector('.imp-ask form').requestSubmit();"
                                       + until("document.querySelector('.imp-run')") + typed(".imp-search", "Goblin"))]),
        ("kb", "/#", [("kb-setup", click("#btn-setup"))]),
        ("pub", "/spieler/", [("pub-player", until(f"document.querySelector('#char-select option[value=\"{ids['chars'][pc]}\"]')")
                                             + f"const s = document.getElementById('char-select'); s.value = '{ids['chars'][pc]}';"
                                             f"s.dispatchEvent(new Event('change', {{bubbles: true}})); {until('document.querySelector(\'.pc-sheet\')')} {WAIT} {WAIT}"
                                             + click('[data-sheet-tab="stats"]')),  # the page remembers the last register
                              ("pub-describe", click('[data-sheet-tab="describe"]') + "window.scrollTo(0, 0);")]),
        ("kb", "/tracker/", [("tracker", "")]),
        ("pub", "/anzeige/tracker/", [("tracker-display", WAIT)]),
        ("kb", "/map/", [("map-tools", map_panel("tools")), ("map-sight", map_panel("sight") + "{ const w = document.getElementById('show-walls'); if (!w.checked) w.click(); }" + WAIT),
                         ("map-tokens", "{ const w = document.getElementById('show-walls'); if (w.checked) w.click(); }" + map_panel("tokens") + pick("#token-list li", d["chars"][1][0])),
                         ("map-tracker", map_panel("tracker") + pick("#tracker-list li .c-head", d["chars"][0][0]))]),
        ("kb", "/map/", [("map-lookup", click("#btn-lookup") + click('#lookup [data-tab="rules"]') + typed("#lookup-search", "Fireball")
                          + "[...document.querySelectorAll('#lookup-results li')].find(li => /^\\W*Fireball\\s/.test(li.textContent)).click();"
                          + WAIT * 2),
                         ("map-riddle", click('#lookup [data-tab="riddles"]') + typed("#lookup-search", "")
                          + pick("#lookup-results li", d["riddle"][0]) + WAIT)]),
        ("kb", "/map/", [("map-audio", f"await fetch('api/scenes/{ids['scene']}/mood', {{method: 'POST'}});" + map_panel("audio")
                          + "document.getElementById('audio-weather').open = true;" + WAIT * 2),
                         ("map-areas", "await fetch('api/audio-stop-all', {method: 'POST'});" + map_panel("areas")),
                         ("map-fight-music", map_panel("tracker") + pick("#tracker-list li .c-head", "Grisk")),
                         ("map-place-mood", click("#btn-lookup") + click('#lookup [data-tab="story"]') + typed("#lookup-search", "")
                          + pick("#lookup-results li", d["places"][1][1]) + WAIT
                          + "document.querySelector('.lookup-mood')?.scrollIntoView({block: 'end'});" + WAIT)]),
        ("pub", "/beamer/", [("beamer", WAIT + WAIT)]),
        ("pub", "/beamer/", [("beamer-riddle", WAIT * 6)]),  # until the hint has appeared
        ("cc-admin", "/admin/", [("cc-admin", WAIT)]),
        ("cc", f"/k/{ids['cc_token']}/", [
            ("cc-list", ""),
            ("cc-wizard-species", typed("#new-char [name=name]", new_char[0]) + typed("#new-char [name=player_name]", new_char[1])
             + "document.querySelector('#new-char button[type=submit]').click(); await new Promise(r => setTimeout(r, 1500));"
             + click('[data-wiz-tile="races"][data-name="Elf"]')
             + f"[...document.querySelectorAll('[data-wiz-pick=races]')].find(b => b.textContent.includes({json.dumps(new_char[2])})).click(); {WAIT}"),
            ("cc-wizard-class", click("[data-next]") + click('[data-wiz-class="ranger"]')),
        ]),
        ("cc", f"/k/{ids['cc_token']}/", [
            ("cc-sheet", until(f"[...document.querySelectorAll('[data-open]')].some(li => li.textContent.includes({json.dumps(pc)}))")
                         + f"[...document.querySelectorAll('[data-open]')].find(li => li.textContent.includes({json.dumps(pc)})).click();"
                         "await new Promise(r => setTimeout(r, 1500));" + WAIT + WAIT),  # the medal's icon file
        ]),
    ]


def drop_drafts(lang: str, data: Path) -> None:
    """Characters the wizard pictures left half made (status draft), so the list stays the same."""
    cc = Api(f"http://127.0.0.1:{PORTS[lang][2]}", admin_auth(data))
    for c in cc("GET", "/api/admin/characters"):
        if c["status"] != "fertig":
            cc("DELETE", f"/api/admin/characters/{c['id']}")


async def take(lang: str, data: Path, ids: dict, edge: Edge, only: set[str] | None) -> None:
    kb, kb_pub, cc, _ = PORTS[lang]
    base = {"kb": f"http://127.0.0.1:{kb}", "pub": f"http://127.0.0.1:{kb_pub}", "cc": f"http://127.0.0.1:{cc}",
            "cc-admin": f"http://127.0.0.1:{cc}"}
    out = OUT / lang / "img"
    for part, path, pictures in shots(lang, ids):
        if only and not any(name in only for name, _ in pictures):
            continue
        if part == "cc":
            drop_drafts(lang, data)
        riddle = any(name == "beamer-riddle" for name, _ in pictures)
        if riddle:
            Api(base["kb"])("POST", f"/api/riddles/{ids['riddle']}/display", {"on": True})
        page, ws = await edge.page()
        try:
            await page.goto(base[part] + path)
            if part == "cc-admin":
                # The admin page keeps its login in sessionStorage (admin_static/app.js).
                await page.js(f"sessionStorage.setItem('authHeader', {json.dumps(admin_auth(data))});")
                await page.goto(base[part] + path)
            for name, code in pictures:
                if code:
                    await page.js(code)
                await asyncio.sleep(0.6)
                if only and name not in only:
                    continue
                await page.shot(out / f"{name}.webp")
                print(f"  {lang}/img/{name}.webp", flush=True)
        except Exception as e:
            print(f"  FEHLER {path}: {e}", flush=True)
        finally:
            await ws.close()
            if riddle:
                Api(base["kb"])("POST", f"/api/riddles/{ids['riddle']}/display", {"on": False})
    drop_drafts(lang, data)


# ---------- main ----------

async def attach(lang: str, data: Path, only: set[str] | None) -> None:
    ids = json.loads((data / "ids.json").read_text(encoding="utf-8"))
    edge = Edge(PORTS[lang][3] + 1, Path(tempfile.mkdtemp(prefix="wyrmdesk-edge-")), lang)
    try:
        await take(lang, data, ids, edge, only)
    finally:
        edge.close()


async def run(lang: str, only: set[str] | None, keep: bool) -> None:
    data = Path(tempfile.mkdtemp(prefix=f"wyrmdesk-bilder-{lang}-"))
    procs = start_instances(lang, data)
    edge = Edge(PORTS[lang][3], data / "edge", lang)
    try:
        print(f"{lang}: Demo-Kampagne anlegen ({data})", flush=True)
        ids = seed(lang, data, await render_map(edge), await render_picture(edge))
        (data / "ids.json").write_text(json.dumps(ids, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{lang}: Bilder", flush=True)
        await take(lang, data, ids, edge, only)
        if keep:
            kb, kb_pub, cc, _ = PORTS[lang]
            print(f"Läuft weiter: http://127.0.0.1:{kb}/  http://127.0.0.1:{kb_pub}/beamer/  http://127.0.0.1:{cc}/  (Strg+C beendet)")
            while True:
                await asyncio.sleep(3600)
    finally:
        edge.close()
        for p in procs:
            p.terminate()
        for p in procs:
            p.wait(10)
        if not keep:
            shutil.rmtree(data, ignore_errors=True)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # the Windows console would choke on arrows and umlauts
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--lang", choices=["de", "en"], action="append")
    ap.add_argument("--only", help="nur diese Bilder, mit Komma getrennt (z. B. kb-pc,map-tools)")
    ap.add_argument("--keep", action="store_true", help="Instanzen am Ende laufen lassen")
    ap.add_argument("--attach", type=Path, help="nur Bilder, von laufenden Instanzen (Ordner aus --keep)")
    a = ap.parse_args()
    if not EDGE.exists():
        sys.exit(f"Edge nicht gefunden: {EDGE} (EDGE setzen)")
    only = set(a.only.split(",")) if a.only else None
    for lang in a.lang or ["de", "en"]:
        asyncio.run(attach(lang, a.attach, only) if a.attach else run(lang, only, a.keep))


if __name__ == "__main__":
    main()
