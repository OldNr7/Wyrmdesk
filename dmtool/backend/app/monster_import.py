"""D&D stat blocks out of a text, as a rule book prints them: English or German, in the layout of 2014
("Armor Class 13", "Rüstungsklasse 13") or 2024 ("AC 13", "RK 13").

Formatting varies between publishers, so this is a heuristic parser, not a guaranteed-correct one: every
monster it produces is meant to be reviewed (and corrected if needed) by the DM before it's trusted,
which is why callers save the result with verified=0. The text comes as Markdown lines (document_text.py)
or plain (pasted, .txt)."""
import re

from .rule_terms import (ABILITIES, ABILITY_WORDS, CREATURE_WORDS, SIZE_WORDS, first_int, fold, heading_level, join_text, plain,
                         split_features)
from .statblock import build_stat_block

# ---------- the line under the name: "Medium Monstrosity, unaligned", "Mittelgrosse Monstrosität, gesinnungslos" ----------

_SIZE = "|".join(sorted(map(re.escape, SIZE_WORDS), key=len, reverse=True))
# On the folded line. German adjectives are inflected (kleiner, mittelgrosse, riesiges).
_META = re.compile(
    rf"^(?P<size>{_SIZE})(?:e[rsnm]?)?(?:\s+(?:or|oder)\s+(?:{_SIZE})(?:e[rsnm]?)?)?\s+(?P<type>[^,(]+?)\s*(?:\((?P<sub>[^)]*)\))?\s*,\s*\S")
_SWARM = re.compile(rf"^(?:swarm of|schwarm(?: aus| von)?)\s+(?:({_SIZE})(?:e[rsnm]?)?\s+)?(.+)$")


def _meta(line: str) -> dict | None:
    """{size, creature_type, alignment} of such a line."""
    text = plain(line)
    m = _META.match(fold(text))
    if not m or len(text) > 160:
        return None
    size = SIZE_WORDS[m.group("size")]
    kind = m.group("type").strip()
    swarm = _SWARM.match(kind)
    if swarm:
        beasts = CREATURE_WORDS.get(swarm.group(2), swarm.group(2))
        kind = "swarm of " + (f"{SIZE_WORDS[swarm.group(1)]} " if swarm.group(1) else "") + beasts + ("" if beasts.endswith("s") else "s")
    elif kind in CREATURE_WORDS:
        kind = CREATURE_WORDS[kind]
    elif not re.fullmatch(r"[a-z /]+", kind) or len(kind.split()) > 3 or line.rstrip().endswith("."):
        return None  # a sentence: "Kleine Dörfer am Fluss, …"
    sub = m.group("sub")
    # The alignment is what follows the type; its own comma stays ("chaotic evil, or neutral").
    rest = re.sub(r"^[^,(]*(?:\([^)]*\))?\s*,\s*", "", text)
    return {"size": size, "creature_type": f"{kind} ({sub})" if sub else kind, "alignment": rest.strip()}


# ---------- the values ----------

# On the plain line, in this order: "Damage Immunities" before the 2024 "Immunities". A colon may follow.
_FIELDS = [
    ("ac", r"armou?r class|rüstungsklasse|ac|rk", r"\d"),
    ("hp", r"hit points|trefferpunkte(?:-max\.?)?|hp|tp", r"\d"),
    ("initiative", r"initiative(?:-bonus)?", r"[+\-−–]?\s*\d"),
    ("speed", r"speed|bewegungsrate|bewegung|geschwindigkeit", r""),
    ("saving_throws", r"saving throws|rettungswürfe", r""),
    ("skills", r"skills|fertigkeiten", r""),
    ("damage_vulnerabilities", r"damage vulnerabilities|schadens(?:anfälligkeiten|empfindlichkeiten|verwundbarkeiten)|vulnerabilities|anfälligkeiten|empfindlichkeiten|verwundbarkeiten|verwundbar", r""),
    ("damage_resistances", r"damage resistances|schadensresistenzen|resistances|resistenzen|resistent", r""),
    ("damage_immunities", r"damage immunities|schadensimmunitäten", r""),
    ("condition_immunities", r"condition immunities|zustandsimmunitäten|zustandsimmun", r""),
    ("immunities", r"immunities|immunitäten|immun", r""),
    ("gear", r"gear|ausrüstung", r""),
    ("passive_perception", r"passive perception|passive wahrnehmung", r"\d"),
    ("senses", r"senses|sinne", r""),
    ("languages", r"languages|sprachen", r""),
    ("challenge", r"challenge(?: rating)?|herausforderungsgrad|herausforderung|cr|hg", r"[\d½¼⅛]"),
    # Only written by hand, in the words of the entry form.
    ("size", r"size|grösse|größe", r""),
    ("type", r"type|creature type|typ|art", r""),
    ("alignment", r"alignment|gesinnung", r""),
]
_BY_HAND = ("size", "type", "alignment")
_FIELDS = [(key, re.compile(rf"^(?:{names})" + (r"\s*:\s*" if key in _BY_HAND else rf"\s*:?\s*(?={value})" if value else r"(?:\s*:\s*|\s+)")
                            + r"(\S.*)$", re.I)) for key, names, value in _FIELDS]
_NO_VALUE = {"", "-", "–", "—", "―"}

_SECTIONS = {
    "traits": "special_abilities", "merkmale": "special_abilities", "eigenschaften": "special_abilities", "features": "special_abilities",
    "actions": "actions", "aktionen": "actions", "bonus actions": "actions", "bonusaktionen": "actions",
    "reactions": "reactions", "reaktionen": "reactions",
    "legendary actions": "legendary_actions", "legendäre aktionen": "legendary_actions",
    "description": "description", "beschreibung": "description",
}


def _section(line: str) -> str | None:
    return _SECTIONS.get(fold(plain(line)).rstrip(": "))


# ---------- the ability scores ----------

_TOKEN = re.compile(r"[A-Za-zÄÖÜäöüß]+|\(\s*[+\-−–]?\s*\d+\s*\)|[+\-−–]\s*\d+|\d+")
_TABLE_WORDS = {"mod", "save", "saves", "sv", "score", "wert", "rw", "rett", "rettung", "rettungswurf", "modifier", "modifikator",
                "ability", "attribut", "attribute", "abilities"}
_SIX = re.compile(r"(\d+)\s*\(\s*[+\-−–]?\s*\d+\s*\)")


def _tokens(line: str) -> list[str] | None:
    """The line's words and numbers, if it is (a part of) the table of abilities; [] for a table's rule."""
    text = line.replace("*", " ").replace("#", " ")
    if _TOKEN.sub("", text).strip(" \t|,:;/.-–— "):
        return None
    tokens = _TOKEN.findall(text)
    if any(tok[0].isalpha() and fold(tok) not in ABILITY_WORDS and fold(tok) not in _TABLE_WORDS for tok in tokens):
        return None
    return tokens


def _signed(token: str) -> int:
    n = int(re.sub(r"\D", "", token))
    return -n if re.search(r"[\-−–]", token) else n


def _abilities(lines: list[str]) -> tuple[dict, str | None, list[str]]:
    """({str: 16, …}, saving throws of a 2024 table, the lines without the table). The scores stand in one
    line, in one per ability, or as a table read row by row or cell by cell; in 2024 with modifier and
    save beside each."""
    none = {ab: None for ab in ABILITIES}
    labelled = [i for i, ln in enumerate(lines) if any(fold(tok) in ABILITY_WORDS for tok in _tokens(ln) or [])]
    if labelled:
        first = last = labelled[0]
        while first and _tokens(lines[first - 1]) is not None:
            first -= 1
        while last + 1 < len(lines) and _tokens(lines[last + 1]) is not None:
            last += 1
        rows = [_tokens(ln) or [] for ln in lines[first:last + 1]]
        flat = [tok for row in rows for tok in row]
        # Every ability with what follows it, up to the next one; a row of labels leaves its values to the end.
        groups: list[tuple[str, list[str]]] = []
        for tok in flat:
            if fold(tok) in ABILITY_WORDS:
                groups.append((ABILITY_WORDS[fold(tok)], []))
            elif groups and not tok[0].isalpha():
                groups[-1][1].append(tok)
        scores = dict(none)
        saves = []
        if all(any(v.isdigit() for v in values) for _, values in groups):
            for ab, values in groups:
                scores[ab] = int(next(v for v in values if v.isdigit()))
                signed = [_signed(v) for v in values if not v.isdigit()]
                if len(signed) > 1 and signed[1] != signed[0]:
                    saves.append(f"{ab.capitalize()} {signed[1]:+d}")
        else:
            order: list[str] = []
            for tok in flat:
                if fold(tok) in ABILITY_WORDS:
                    order.append(ABILITY_WORDS[fold(tok)])
                elif tok.isdigit() and order:
                    scores[order.pop(0)] = int(tok)
        if any(v is not None for v in scores.values()):
            return scores, ", ".join(saves) or None, lines[:first] + lines[last + 1:]
    for i, ln in enumerate(lines):
        found = _SIX.findall(ln)
        if len(found) >= 6:
            return dict(zip(ABILITIES, map(int, found))), None, lines[:i] + lines[i + 1:]
    return none, None, lines


# ---------- one stat block ----------

_FRACTIONS = {"½": "1/2", "¼": "1/4", "⅛": "1/8"}
_PASSIVE = re.compile(r"[,;]?\s*passive (?:perception|wahrnehmung)\s*:?\s*(\d+)", re.I)
_INLINE_INITIATIVE = re.compile(r"\binitiative(?:-bonus)?\s*:?\s*([+\-−–]?\s*\d+)", re.I)
_CONDITIONS = re.compile(r"blinded|charmed|deafened|exhaustion|frightened|grappled|incapacitated|paralyzed|petrified|poisoned|prone|restrained"
                         r"|stunned|unconscious|blind|bezaubert|taub|erschöpf|verängstigt|gepackt|kampfunfähig|gelähmt|versteinert|vergiftet"
                         r"|liegend|festgesetzt|betäubt|bewusstlos", re.I)


def _read_fields(lines: list[str]) -> tuple[dict[str, str], dict[str, list[str]]]:
    """The values, and the lines of each section. Values stand above the first section; one that is still
    missing is also taken further down (two columns, read one after the other)."""
    values: dict[str, str] = {}
    sections: dict[str, list[str]] = {"special_abilities": []}
    current, headed, open_field = "special_abilities", False, None
    for raw in lines:
        line = plain(raw)
        name = _section(raw)
        if name:
            current, headed, open_field = name, True, None
            sections.setdefault(current, [])
            continue
        hit = next(((key, m.group(1).strip()) for key, pattern in _FIELDS if key not in values and (m := pattern.match(line))), None)
        if hit and headed and (hit[0] in _BY_HAND or re.search(r"\.\s+\S", line) or line.rstrip().endswith((".", "!"))):
            hit = None  # a sentence of a section that begins with such a word
        if hit:
            values[hit[0]] = hit[1]
            open_field = hit[0] if not headed else None
        elif not line:
            open_field = None
            sections[current].append("")
        elif open_field and not sections["special_abilities"] and re.match(r"[a-zäöü(]", line):
            values[open_field] += f" {line}"  # a long value, broken by the page
        else:
            sections[current].append(raw)
    return values, sections


def _bare(value: str | None) -> str | None:
    value = (value or "").strip()
    return None if value in _NO_VALUE else value


def _parse_block(name: str, meta: dict | None, lines: list[str]) -> dict | None:
    abilities, table_saves, lines = _abilities(lines)
    values, sections = _read_fields(lines)
    if meta is None:
        size = fold(values.get("size"))
        kind = values.get("type", "")
        meta = {"size": SIZE_WORDS.get(size) or _bare(values.get("size")),
                "creature_type": CREATURE_WORDS.get(fold(kind)) or _bare(kind.lower()), "alignment": _bare(values.get("alignment"))}

    if "initiative" not in values:  # 2024: "AC 13   Initiative +1 (11)"
        m = _INLINE_INITIATIVE.search(values.get("ac", ""))
        if m:
            values["initiative"] = m.group(1)
    dex = abilities["dex"]
    initiative = re.match(r"[+\-−–]?\s*\d+", values.get("initiative", ""))
    m = re.match(r"\d+(?:/\d+)?|[½¼⅛]", values.get("challenge", ""))
    challenge = _FRACTIONS.get(m.group(), m.group()) if m else None

    senses = values.get("senses", "")
    passive = first_int(values.get("passive_perception"))
    m = _PASSIVE.search(senses)
    if m:
        passive = int(m.group(1))
        senses = _PASSIVE.sub("", senses).strip(" ,;")

    # 2024 lists both kinds in one line: "Poison; Exhaustion, Poisoned"
    damage, conditions = _bare(values.get("damage_immunities")), _bare(values.get("condition_immunities"))
    if both := _bare(values.get("immunities")):
        for part in both.split(";"):
            if _CONDITIONS.search(part):
                conditions = ", ".join(x for x in (conditions, part.strip()) if x)
            else:
                damage = ", ".join(x for x in (damage, part.strip()) if x)

    lists = {}
    legendary_desc = None
    for key in ("special_abilities", "actions", "reactions", "legendary_actions"):
        intro, features = split_features(sections.get(key, []))
        text = join_text(intro)
        if text and key == "legendary_actions":
            legendary_desc = text
        elif text:
            features.insert(0, {"name": "", "desc": text})  # not lost, for the DM to sort out
        lists[key] = features
    if gear := _bare(values.get("gear")):
        lists["special_abilities"].append({"name": "Ausrüstung" if re.search(r"(?mi)^\W*ausrüstung", "\n".join(lines)) else "Gear", "desc": gear})

    return {
        "name": name,
        "max_hp": first_int(values.get("hp")),
        "ac": first_int(values.get("ac")),
        "initiative_bonus": _signed(initiative.group()) if initiative else (dex - 10) // 2 if dex is not None else 0,
        "challenge_rating": challenge,
        "creature_type": meta["creature_type"],
        "stat_block": {
            **build_stat_block(
                abilities=abilities,
                challenge_rating=challenge,
                size=meta["size"],
                speed=_bare(values.get("speed")),
                senses=_bare(senses),
                passive_perception=passive,
                languages=_bare(values.get("languages")),
                damage_vulnerabilities=_bare(values.get("damage_vulnerabilities")),
                damage_resistances=_bare(values.get("damage_resistances")),
                damage_immunities=damage,
                condition_immunities=conditions,
                legendary_desc=legendary_desc,
                **lists,
            ),
            "saving_throws": _bare(values.get("saving_throws")) or table_saves,
            "skills": _bare(values.get("skills")),
            "alignment": meta["alignment"],
            "description": join_text(sections.get("description", [])) or None,
        },
    }


# ---------- a whole text ----------

def _starts(lines: list[str]) -> list[tuple[int, int]]:
    """(line of the name, line of size and type) of every stat block."""
    out = []
    before = None  # the last line that isn't empty
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        if before is not None and _meta(line) and not _meta(lines[before]):
            out.append((before, i))
        before = i
    return out


def find_blocks(lines: list[str], ends: set[int] = frozenset()) -> list[tuple[int, int, dict]]:
    """(first line, line after the last, monster). A block goes on to the next one, to a heading that isn't
    below its name's, or to one of ends (lines where something else begins)."""
    starts = _starts(lines)
    out = []
    for n, (at, meta_at) in enumerate(starts):
        limit = starts[n + 1][0] if n + 1 < len(starts) else len(lines)
        level = heading_level(lines[at])
        end = next((i for i in range(meta_at + 1, limit)
                    if i in ends or (level and 0 < heading_level(lines[i]) <= level and not _section(lines[i]))), limit)
        out.append((at, end, _parse_block(plain(lines[at]), _meta(lines[meta_at]), lines[meta_at + 1:end])))
    return out


def parse_by_hand(name: str, lines: list[str]) -> dict | None:
    """A monster written with the labels of the entry form (Grösse, Typ, Gesinnung …), if it has any value."""
    m = _parse_block(name, None, lines)
    return m if m["ac"] is not None or m["max_hp"] is not None else None


def parse_monster_text(text: str) -> list[dict]:
    return [m for _, _, m in find_blocks(text.splitlines())]
