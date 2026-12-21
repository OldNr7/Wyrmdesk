"""Library entries of every area out of a document or a pasted text (library_import.read_document).

The format, as the examples show it (import_examples/, offered in the import window):

    # Zauber                      the area, as a heading (or "Bereich: Zauber")
    ## Funkenregen                an entry: a heading with its name (or "Name: Funkenregen")
    Grad: 1                       its values, one per line, in the words of the entry form
    Beschreibung:                 what follows is text; so is everything without a label
    Ein Schauer aus Funken …
    ### Merkmale                  its features, each "Name. Text", a bold name or a heading of its own
    Stufe 3: Funkenflug. …

German and English, several areas and entries in one document. The way rule books print spells, magic items
and feats (the name, then "3rd-level evocation" or "Ring, selten (erfordert Einstimmung)") is known as well,
and stat blocks go to monster_import.py. Without an area's heading the labels tell what an entry is.
"""
import re

from .char_options import background_data, feat_data, race_data
from .document_values import abilities_in, asi, feet, item_values, option_levels, spell_values
from .monster_import import find_blocks, parse_by_hand
from .rule_terms import (CLASS_WORDS, FEAT_TYPE_WORDS, ITEM_TYPE_WORDS, OPTION_WORDS, RARITY_WORDS, SCHOOL_WORDS, SKILL_WORDS,
                         first_int, fold, heading_level, is_yes, join_text, plain, split_features)


def _table(entries: dict[str, str]) -> dict[str, str]:
    return {fold(w): key for key, words in entries.items() for w in words.split(",")}


AREAS = _table({
    "monsters": "Monster, Monsters, Bestiarium, Bestiary, Kreaturen, Creatures",
    "items": "Items, Item, Gegenstände, Gegenstand, Magische Gegenstände, Magic Items",
    "spells": "Zauber, Spells, Spell, Zaubersprüche",
    "classes": "Klassen, Klasse, Classes, Class",
    "subclasses": "Unterklassen, Unterklasse, Subclasses, Subclass",
    "races": "Völker, Volk, Spezies, Species, Races, Race, Rassen",
    "backgrounds": "Hintergründe, Hintergrund, Backgrounds, Background",
    "feats": "Talente, Talent, Feats, Feat",
})

_ASI = {"asi": "Attributsboni, Attributserhöhung, Attributswerte, Ability Score Increase, Ability Scores, Ability Bonuses",
        "asi_fixed": "Feste Boni, Fixed bonuses", "asi_points": "Frei verteilbare Punkte, Points to distribute, Free points",
        "asi_max": "Höchstens pro Attribut, At most per ability, Maximum per ability", "asi_from": "Verteilbar auf, Can go to"}
_OPTION = {"name_en": "Englischer Name, English name", "is_2024": "2024-Regeln, 2024 rules, Regelwerk, Ruleset, Rules"}
_DESC = {"desc": "Beschreibung, Description, Text"}
# Label -> field. The entry form's own words come first, then those of the books.
LABELS = {
    "items": _table({**_DESC, "item_type": "Typ, Type", "rarity": "Seltenheit, Rarity",
                     "attunement": "Einstimmung nötig, Einstimmung, Requires attunement, Attunement required, Attunement",
                     "cost": "Preis, Kosten, Cost, Price", "weight": "Gewicht, Weight", "category": "Kategorie, Category, Art, Kind",
                     "damage": "Schaden, Damage", "damage_type": "Schadensart, Damage type", "properties": "Eigenschaften, Properties",
                     "bonus": "Magischer Bonus, Magic bonus", "base_ac": "Basis-RK, Base AC, Rüstungsklasse, Armor Class, RK, AC",
                     "dex": "GES-Bonus, DEX bonus", "str_req": "Mindest-STÄ, Min. STR, Minimum STR, Stärke, Strength",
                     "stealth": "Nachteil auf Heimlichkeit, Disadvantage on Stealth, Stealth disadvantage, Heimlichkeit, Stealth"}),
    "spells": _table({**_DESC, "level": "Grad, Level, Zaubergrad, Spell level", "school": "Schule, School",
                      "dnd_class": "Klassen, Classes, Klasse, Class, Zauberlisten, Spell lists",
                      "casting_time": "Zauberdauer, Casting Time, Zeitaufwand", "range": "Reichweite, Range, Range/Area",
                      "components": "Komponenten, Components", "material": "Material, Materials",
                      "duration": "Wirkungsdauer, Duration, Dauer", "concentration": "Konzentration, Concentration", "ritual": "Ritual",
                      "higher_level": "Bei höherem Grad, Auf höheren Graden, Bei höheren Graden, Mit höherem Zauberplatz, "
                                      "Zauberplatz höheren Grades, At a higher level, At higher level, At Higher Levels, "
                                      "Using a Higher-Level Spell Slot, Cantrip Upgrade, Zaubertrickverbesserung"}),
    "classes": _table({**_DESC, **_OPTION, "hit_die": "Trefferwürfel, Hit die, Hit Dice, Hit Point Die",
                       "saves": "Rettungswürfe, Saving throws, Saving Throw Proficiencies", "profs": "Übungen, Proficiencies"}),
    "subclasses": _table({**_DESC, **_OPTION, "parent": "Klasse, Class"}),
    "races": _table({**_DESC, **_OPTION, **_ASI, "speed": "Bewegungsrate, Speed"}),
    "backgrounds": _table({**_DESC, **_OPTION, **_ASI, "skills": "Fertigkeiten, Skills, Skill Proficiencies, Geübte Fertigkeiten"}),
    "feats": _table({**_DESC, **_OPTION, **_ASI, "feat_type": "Art, Kind, Typ, Type, Kategorie, Category",
                     "prerequisite": "Voraussetzung, Voraussetzungen, Prerequisite, Prerequisites",
                     "repeatable": "Mehrfach wählbar, Wiederholbar, Repeatable, Can be taken more than once"}),
}
_ALL_LABELS = {word: key for labels in LABELS.values() for word, key in labels.items()}
# Fields only this area has: they tell what an entry without an area's heading is.
_TELLING = {
    "items": {"rarity", "attunement", "cost", "weight", "damage", "damage_type", "bonus", "base_ac", "dex", "str_req"},
    "spells": {"level", "school", "casting_time", "components", "duration", "concentration", "ritual", "higher_level"},
    "classes": {"hit_die", "saves", "profs"}, "subclasses": {"parent"}, "races": {"speed"}, "backgrounds": {"skills"},
    "feats": {"prerequisite", "repeatable", "feat_type"},
}
_LISTS = ("classes", "subclasses", "races", "backgrounds")  # the areas whose entries have a list of features
_LIST_HEAD = re.compile(r"^(?:.{0,60}[\s-])?(?:merkmale|eigenschaften|klassenmerkmale|volksmerkmale|vorteile|features|traits|benefits)"
                        r"(?: nach stufe| by level)?$")
_NAME = re.compile(r"^name\s*:\s*(\S.*)$", re.I)
_AREA = re.compile(r"^(?:bereich|area)\s*:\s*(.+)$", re.I)


# ---------- lines ----------

def _label(line: str, labels: dict[str, str]) -> tuple[str, str] | None:
    """(field, value) of "Label: value", of a bold label without a colon and of a table row of two cells."""
    if line.lstrip().startswith("|"):
        cells = [plain(c) for c in line.strip().strip("|").split("|")]
        key = labels.get(fold(cells[0]).rstrip(": ")) if len(cells) == 2 else None
        return (key, cells[1]) if key else None
    m = re.match(r"^([^:(]{2,60}?)\s*(?:\([^)]*\))?\s*:\s*(.*)$", plain(line))
    if m and (key := labels.get(fold(m.group(1)))):
        # What a value has in bold or italics stays: only the label's own marks go.
        return key, re.sub(r"^\*{1,3}(?=\s|$)", "", line.split(":", 1)[1].strip()).strip()
    # "At Higher Levels. The damage …"
    m = re.match(r"^([^.]{2,60})\.\s+(.+)$", plain(line))
    if m and labels.get(fold(m.group(1))) == "higher_level":
        return "higher_level", m.group(2)
    m = re.match(r"^\s*\*{2,3}([^*]+?)[.:]?\*{2,3}[.:]?\s*(.*)$", line)
    if m and (key := labels.get(fold(m.group(1)))):
        return key, m.group(2).strip()
    return None


def _area(line: str, first: bool) -> str | None:
    text = plain(line)
    if m := _AREA.match(text):
        return AREAS.get(fold(m.group(1)))
    return AREAS.get(fold(text).rstrip(":")) if heading_level(line) or first else None


def _is_name(line: str) -> bool:
    text = plain(line)
    return bool(text) and len(text) <= 80 and not text.endswith((".", ":", ",", ";", "!", "?")) and not line.lstrip().startswith(("- ", "|"))


# ---------- the line under a name in a rule book ----------

_SCHOOL = "|".join(sorted(map(re.escape, SCHOOL_WORDS), key=len, reverse=True))


def _spell_meta(line: str) -> dict | None:
    """"3rd-level evocation (ritual)", "Level 3 Evocation (Wizard)", "Hervorrufung des 3. Grades", "Hervorrufungs-Zaubertrick"."""
    text = fold(plain(line))
    parens = re.findall(r"\(([^)]*)\)", text)
    rest = re.sub(r"\([^)]*\)", " ", text)
    school = re.search(rf"\b({_SCHOOL})s?\b", rest)
    if len(text) > 160 or not school:
        return None
    out = {"school": school.group(1)}
    if re.search(r"\b(?:cantrip|zaubertrick)\b", rest):
        out["level"] = "0"
    elif m := re.search(r"\b(?:level|grad)\s+(\d)\b|\b(\d)(?:st|nd|rd|th)?[-. ]*(?:level|grad(?:es)?)\b", rest):
        out["level"] = m.group(1) or m.group(2)
    else:
        return None
    # Nothing else may stand there: it could be a sentence.
    rest = re.sub(rf"\b(?:{_SCHOOL})s?\b|\b(?:cantrip|zaubertrick|level|grad(?:es)?|ritual|zauber|spell|des|der|\d(?:st|nd|rd|th)?)\b|[-.,]", " ", rest)
    if rest.strip():
        return None
    if "ritual" in text:
        out["ritual"] = "ja"
    names = [p for p in parens if p != "ritual"]
    if names:
        out["dnd_class"] = names[0]
    return out


_RARITY = "|".join(sorted(map(re.escape, RARITY_WORDS), key=len, reverse=True))
_ITEM_META = re.compile(rf"^(.{{3,80}}?),\s*({_RARITY})\b(.*)$")


def _item_meta(line: str) -> dict | None:
    """"Wondrous item, rare (requires attunement)", "Rüstung (Kettenhemd), selten (erfordert Einstimmung)"."""
    text = plain(line)
    m = _ITEM_META.match(fold(text))
    if not m or len(text) > 160 or not any(m.group(1).startswith(w) for w in ITEM_TYPE_WORDS):
        return None
    return {"item_type": text.split(",")[0].strip() if "," not in m.group(1) else m.group(1), "rarity": m.group(2),
            "attunement": "ja" if re.search(r"attunement|einstimmung", m.group(3)) else ""}


_FEAT_META = re.compile(rf"^((?:origin|general|fighting style|epic boon) feat|{'|'.join(w for w in FEAT_TYPE_WORDS if 'talent' in w or w == 'epische gabe')})"
                        r"\s*(?:\((?:prerequisites?|voraussetzung(?:en)?)\s*:\s*(.+)\))?$", re.I)


def _feat_meta(line: str) -> dict | None:
    """"General Feat (Prerequisite: Level 4+)", "Herkunftstalent"."""
    m = _FEAT_META.match(plain(line))
    return {"feat_type": m.group(1), "prerequisite": m.group(2) or ""} if m else None


_META = {"spells": _spell_meta, "items": _item_meta, "feats": _feat_meta}


def _meta(line: str, area: str | None) -> tuple[str, dict] | None:
    for kind, read in _META.items():
        if area in (None, kind) and (found := read(line)):
            return kind, found
    return None


# ---------- one entry ----------

def _read(kind: str, lines: list[str], meta: dict) -> tuple[dict, str, list[str]]:
    """(values as written, text, the lines of the feature list)"""
    labels = LABELS[kind]
    values = {k: v for k, v in meta.items() if v}
    texts: dict[str, list[str]] = {"desc": [], "higher_level": [], "list": []}
    section, open_field, row = "desc", None, False
    for line in lines:
        if section == "list":
            texts["list"].append(line)
            continue
        if row and re.fullmatch(r"[|\s:-]+", line) and "-" in line:
            continue  # the rule under the first row of a table of values
        row = line.lstrip().startswith("|") and _label(line, labels) is not None
        text = plain(line)
        head = fold(text).rstrip(": ")
        if kind in _LISTS and _LIST_HEAD.match(head) and (heading_level(line) or line.startswith("**") or len(head) < 30):
            section, open_field = "list", None
            continue
        hit = _label(line, labels)
        if hit is None and heading_level(line) and head in labels:
            hit = (labels[head], "")
        if hit and hit[0] in texts:  # "Beschreibung:", "Bei höherem Grad:" - text from here on
            section, open_field = hit[0], None
            texts[section].append(hit[1])
        elif hit and hit[0] not in values and section == "desc":
            values[hit[0]] = hit[1] if hit[0] == "profs" else plain(hit[1])
            open_field = hit[0] if not hit[1] or hit[0] == "profs" else None
        elif open_field and text and (not values[open_field] or line.lstrip().startswith(("- ", "**"))):
            values[open_field] = "\n".join(x for x in (values[open_field], line.strip()) if x)  # the value on the next lines
            if open_field != "profs":
                open_field = None
        elif kind in _LISTS and heading_level(line):
            section = "list"  # a feature with a heading of its own, without "Merkmale" above
            texts["list"].append(line)
        else:
            texts[section].append(line)
    values["higher_level"] = join_text(texts["higher_level"])
    return values, join_text(texts["desc"]), texts["list"]


# Benefits of a background by name, as Open5e's types (char_options.background_data goes by them).
_BENEFITS = [(r"skill|fertigkeit", "skill_proficiency"), (r"ability|attribut", "ability_score"), (r"tool|werkzeug", "tool_proficiency"),
             (r"language|sprache", "language"), (r"equipment|ausrüstung", "equipment"), (r"feat\b|talent", "feat")]


def _option_data(kind: str, f: dict, desc: str, features: list[dict]) -> dict:
    """The JSON `data` of a character option, see char_options.py."""
    if kind in ("classes", "subclasses"):
        data: dict = {"features": sorted(map(option_levels, features), key=lambda x: (x["levels"] or [0])[0])}
        if kind == "classes":
            data.update(hit_die=first_int(re.sub(r"^.*?\d*\s*[dw](?=\d)", "", fold(f.get("hit_die")))) or 8,
                        saves=abilities_in(f.get("saves", "")), profs=f.get("profs") or None, caster_type=None, equipment=None)
        return data

    def named(pattern: str) -> str:
        """The text of the feature of this name; char_options.py reads the English ones itself."""
        return next((x["desc"] for x in features if re.search(pattern, fold(x["name"]))), "")

    if kind == "races":
        data = race_data([{**x, "type": None} for x in features])
        walk = feet(f.get("speed") or named(r"^bewegungsrate$"))
        if walk:
            data["speed"] = {**(data["speed"] or {}), "walk": walk}
        data["asi"] = asi(f) or data["asi"] or asi({"asi": named("attribut")})
        return data
    if kind == "backgrounds":
        data = background_data([{**x, "type": next((t for p, t in _BENEFITS if re.search(p, fold(x["name"]))), None)} for x in features])
        words = fold(f.get("skills") or named("fertigkeit"))
        if words:
            skills = list(dict.fromkeys(key for word, key in SKILL_WORDS.items() if re.search(rf"\b{word}\b", words)))
            choice = bool(re.search(r"\b(?:oder|or|either|wähle|choose)\b", words))
            data.update(skills=[] if choice else skills, skill_options=skills if choice else [])
        data["asi"] = asi(f) or data["asi"] or asi({"asi": named("attribut")})
        return data
    prerequisite = f.get("prerequisite")
    data = feat_data(desc, FEAT_TYPE_WORDS.get(fold(f.get("feat_type")), f.get("feat_type")),
                     None if fold(prerequisite) in ("-", "–", "keine", "none") else prerequisite)
    data["asi"] = asi(f) or data["asi"]
    data["repeatable"] = data["repeatable"] or is_yes(f.get("repeatable", ""))
    return data


def _entry(kind: str, name: str, lines: list[str], meta: dict) -> dict:
    """The entry as the library stores it (the body of its create route)."""
    values, desc, list_lines = _read(kind, lines, meta)
    if kind == "items":
        return {"name": name, "desc": desc or None, **item_values(values, name)}
    if kind == "spells":
        return {"name": name, "desc": desc or None, **spell_values(values)}
    intro, features = split_features(list_lines)
    desc = "\n\n".join(x for x in (desc, join_text(intro)) if x)
    parent = values.get("parent")
    rules = values.get("is_2024", "")
    return {"name": name, "name_en": values.get("name_en") or OPTION_WORDS[kind].get(fold(name)) or name,
            "parent": CLASS_WORDS.get(fold(parent), parent) if kind == "subclasses" else None,
            "is_2024": is_yes(rules) or "2024" in rules, "desc": desc or None, "data": _option_data(kind, values, desc, features)}


# ---------- a whole text ----------

class _Chunk:
    """The lines of one entry: from its name to the next. level: of its heading, 0 without one."""

    def __init__(self, name: str, level: int, area: str | None, meta: tuple[str, dict] | None = None):
        self.name, self.level, self.area = name, level, area
        self.kind, self.meta = meta or (area, {})
        self.lines: list[str] = []
        self.seen: set[str] = set()
        self.inner = 0  # level of its first heading inside

    def add(self, line: str) -> None:
        self.lines.append(line)
        self.inner = self.inner or heading_level(line)
        if hit := _label(line, LABELS.get(self.area, _ALL_LABELS)):
            self.seen.add(hit[0])

    @property
    def empty(self) -> bool:
        return not any(ln.strip() for ln in self.lines)

    def holds(self, line: str) -> bool:
        """A heading inside this entry, not the next one's. One right below another that has nothing of its
        own ("Kapitel 2", "Funkenregen") is an entry: the first was a chapter's."""
        level, text = heading_level(line), fold(plain(line))
        part = bool(_LIST_HEAD.match(text)) or text in LABELS.get(self.area, _ALL_LABELS)
        if self.level:
            return level > self.level and (part or not self.empty)
        return part or 0 < self.inner <= level

    def guess(self, page: str | None) -> str | None:
        """The area by the labels the entry uses."""
        if self.kind:
            return self.kind
        found = {kind: {hit[0] for ln in self.lines if (hit := _label(ln, labels))} for kind, labels in LABELS.items()}
        score = {kind: len(keys & _TELLING[kind]) * 10 + len(keys) for kind, keys in found.items() if keys & _TELLING[kind]}
        winners = [kind for kind, n in score.items() if n == max(score.values())]
        if len(winners) == 1:
            return winners[0]
        return page if page in winners or found.get(page) else winners[0] if winners else None


def _chunks(lines: list[str], area: str | None) -> list[_Chunk]:
    out: list[_Chunk] = []
    skip = None
    labels = LABELS.get(area, _ALL_LABELS)
    following: list[int | None] = [None] * len(lines)  # the next line that isn't empty
    for i in range(len(lines) - 2, -1, -1):
        following[i] = i + 1 if lines[i + 1].strip() else following[i + 1]
    for i, line in enumerate(lines):
        if i == skip:
            continue
        cur = out[-1] if out else None
        after = following[i]
        named = _NAME.match(plain(line))
        level = heading_level(line)
        if named and cur is not None and cur.level and not cur.seen:
            cur.name = named.group(1)
        elif named:
            out.append(_Chunk(named.group(1), 0, area))
        elif after is not None and _is_name(line) and (meta := _meta(lines[after], area)):
            out.append(_Chunk(plain(line), level, area, meta))
            skip = after
        elif level and not (cur and (cur.holds(line) or (
                # In a text without headings for its entries, one inside belongs to the entry's text.
                not cur.level and not cur.empty and not (after is not None and _label(lines[after], labels))))):
            out.append(_Chunk(plain(line).rstrip(":"), level, area))
        elif (after is not None and not level and _is_name(line) and (i == 0 or not lines[i - 1].strip()) and not _label(line, labels)
              and (hit := _label(lines[after], labels)) and hit[0] not in ("desc", "higher_level") and (cur is None or hit[0] in cur.seen)):
            out.append(_Chunk(plain(line), 0, area))  # a bare name above its first value
        elif cur is not None:
            cur.add(line)
    return out


def _segments(lines: list[str]) -> list[tuple[str | None, list[str]]]:
    """The text cut at the headings of the areas; None: before the first."""
    out: list[tuple[str | None, list[str]]] = [(None, [])]
    level, filled = 0, False  # of the entry's heading, and whether the entry has values by now
    first = True
    for line in lines:
        if line.strip():
            here = heading_level(line)
            # "Zauber" further down in a class is its spell list, not the next area.
            area = None if here > level > 0 and filled else _area(line, first)
            first = False
            if area:
                out.append((area, []))
                level, filled = 0, False
                continue
            if here and (not filled or here <= level):
                level, filled = here, False
            elif _label(line, _ALL_LABELS) or _meta(line, None):
                filled = True
        out[-1][1].append(line)
    return out


def read_text(text: str, page: str | None = None) -> tuple[list[tuple[str, dict]], list[str]]:
    """([(area, entry)], names of what looked like an entry but fits no area). page: the area of the library
    page the import was opened from, for entries that could be of several."""
    found: list[tuple[str, dict]] = []
    unknown: list[str] = []
    for area, part in _segments(text.splitlines()):
        if area in (None, "monsters"):
            filled = [i for i, ln in enumerate(part) if ln.strip()]
            ends = {i for i, j in zip(filled, filled[1:]) if _NAME.match(plain(part[i])) or (_is_name(part[i]) and _meta(part[j], None))}
            blocks = find_blocks(part, ends)
            found += [("monsters", m) for _, _, m in blocks]
            taken = {i for start, end, _ in blocks for i in range(start, end)}
            part = [ln for i, ln in enumerate(part) if i not in taken]
        for c in _chunks(part, area):
            if area == "monsters":
                if m := parse_by_hand(c.name, c.lines):
                    found.append(("monsters", m))
                continue
            kind = c.guess(page)
            if kind and kind != "monsters" and (c.seen or c.meta or (area and not c.empty)):
                found.append((kind, _entry(kind, c.name, c.lines, c.meta)))
            elif c.seen:
                unknown.append(c.name)
    return found, unknown
