"""The values of an entry as a document writes them ("Vielseitig (1W10)", "3 Punkte auf INT, WEI", "0,5 kg")
in the form the library stores, for document_import.py. The dicts passed in hold the written values by the
field names of document_import.LABELS."""
import re

from .rule_terms import (ABILITIES, ABILITY_WORDS, ARMOR_CATEGORY_WORDS, CLASS_WORDS, COIN_WORDS, DAMAGE_WORDS, ITEM_TYPE_WORDS,
                         PROPERTY_WORDS, RARITY_WORDS, SCHOOL_WORDS, WEAPON_CATEGORY_WORDS, dice, first_int, fold, is_yes)


def _list(text: str) -> list[str]:
    """The parts between commas; those in brackets don't count."""
    return [p.strip() for p in re.split(r"[,;](?![^(]*\))", text) if p.strip()]


# ---------- abilities ----------

def abilities_in(text: str) -> list[str]:
    found = {ABILITY_WORDS[w] for w in re.findall(r"[a-zäöü]+", fold(text)) if w in ABILITY_WORDS}
    return [ab for ab in ABILITIES if ab in found]


_BONUS = re.compile(r"([a-zäöü]+)\s*:?\s*([+\-−–]\s*\d)|([+\-−–]\s*\d)\s*(?:auf |to )?([a-zäöü]+)")


def _fixed(text: str) -> dict[str, int]:
    out = {}
    for before, n, m, after in _BONUS.findall(fold(text)):
        ab = ABILITY_WORDS.get(before or after)
        if ab:
            out[ab] = int(re.sub(r"\D", "", n or m)) * (-1 if re.search(r"[\-−–]", n or m) else 1)
    return out


def asi(f: dict) -> dict | None:
    """The ability score bonuses, from the form's four fields or one line ("KON +2, WEI +1",
    "3 Punkte auf INT, WEI, CHA, höchstens +2")."""
    text = f.get("asi", "")
    fixed = _fixed(f.get("asi_fixed", ""))
    points, most, among = first_int(f.get("asi_points")), first_int(f.get("asi_max")), abilities_in(f.get("asi_from", ""))
    if text:
        m = re.search(r"(\d)\s*(?:punkte?|points?)", fold(text))
        limit = re.search(r"(?:höchstens|maximal|max\.?|at most|up to)\s*\+?\s*(\d)", fold(text))
        if m:
            points, most, among = int(m.group(1)), int(limit.group(1)) if limit else 1, abilities_in(text)
        else:
            fixed = fixed or _fixed(text)
            listed = abilities_in(text)
            if not fixed and len(listed) == 3:  # 2024 backgrounds: +2/+1 or +1/+1/+1 among the three
                points, most, among = 3, 2, listed
    choices = [{"points": points, "max": most or 1, "from": among or list(ABILITIES)}] if points else []
    return {"fixed": fixed, "choices": choices} if fixed or choices else None


# ---------- numbers with a unit ----------

def feet(text: str) -> int | None:
    """"30 ft.", "9 m", "30" → 30"""
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(m\b|meter)?", fold(text))
    if not m:
        return None
    n = float(m.group(1).replace(",", "."))
    return round(n / 1.5) * 5 if m.group(2) else round(n)


def _pounds(text: str) -> str | None:
    """The stored weight ("3 lb."): the German books halve pounds to kilograms."""
    m = re.search(r"(\d+)\s*/\s*([1-9]\d*)|\d+(?:[.,]\d+)?", text)
    if not m:
        return None
    n = int(m.group(1)) / int(m.group(2)) if m.group(1) else float(m.group().replace(",", "."))
    if re.search(r"\d\s*kg", fold(text)):
        n *= 2
    elif re.search(r"\d\s*g\b", fold(text)):
        n *= 0.002
    return f"{round(n, 3):g} lb."


def _cost(text: str) -> str:
    """"15 GM" → "15 gp" """
    return re.sub(r"(\d)\s*([A-Za-zäöü]+)", lambda m: f"{m.group(1)} {COIN_WORDS.get(fold(m.group(2)), m.group(2))}", text)


# ---------- items ----------

def _property(text: str) -> str:
    """"Vielseitig (1W10)" → "versatile (1d10)", "Wurfwaffe (6/18 m)" → "thrown (range 20/60)" """
    m = re.match(r"^([^(]+?)\s*(?:\((.*)\))?$", text)
    key = PROPERTY_WORDS.get(fold(m.group(1))) if m else None
    if not key:
        return text
    arg = (m.group(2) or "").strip()
    if key == "versatile" and arg:
        return f"{key} ({dice(arg)})"
    if reach := re.search(r"(\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?)", arg):
        unit = " m" if re.search(r"\d\s*m\b", fold(arg)) else ""
        return f"{key} (range {feet(reach.group(1) + unit)}/{feet(reach.group(2) + unit)})"
    return f"{key} ({arg})" if arg else key


def _item_type(text: str) -> str | None:
    """"Rüstung (Kettenhemd)" → "Armor (Kettenhemd)": the pages go by the English word."""
    for word in sorted(ITEM_TYPE_WORDS, key=len, reverse=True):
        if m := re.match(rf"{re.escape(word)}\b", fold(text)):
            return ITEM_TYPE_WORDS[word] + (text[m.end():] if "ß" not in text[:m.end()] else "")
    return text or None


def _weapon(f: dict, bonus: int) -> dict:
    damage = dice(f["damage"])
    m = re.search(r"\d*d\d+(?:\s*[+-]\s*\d+)?|\d+", damage)
    kind = fold(f.get("damage_type") or (damage[m.end():] if m else damage)).strip(" ()")
    return {"category": WEAPON_CATEGORY_WORDS.get(fold(f.get("category"))) or f.get("category") or "Simple Melee",
            "damage_dice": m.group() if m else None, "damage_type": DAMAGE_WORDS.get(kind, kind or None),
            "properties": [_property(p) for p in _list(f.get("properties", "")) if p not in ("-", "–")], "bonus": bonus}


def _armor(f: dict, bonus: int) -> dict:
    category = ARMOR_CATEGORY_WORDS.get(fold(f.get("category")), "light")
    dex = f.get("dex", "")
    cap = first_int(dex)  # "höchstens +2"
    if cap is None:
        if dex:
            cap = 0 if re.match(r"(?:keiner|kein|none|nein|no)\b", fold(dex)) else None
        else:
            cap = {"medium": 2, "heavy": 0, "shield": 0}.get(category)
    stealth = f.get("stealth", "")
    return {"category": category, "base_ac": first_int(f.get("base_ac")) or (2 if category == "shield" else 10), "max_dex": cap,
            "bonus": bonus, "str_req": first_int(f.get("str_req")),
            "stealth_disadvantage": is_yes(stealth) or fold(stealth) in ("nachteil", "disadvantage")}


def item_values(f: dict, name: str) -> dict:
    sb: dict = {}
    if f.get("cost"):
        sb["cost"] = _cost(f["cost"])
    if weight := _pounds(f.get("weight", "")):
        sb["weight"] = weight
    m = re.search(r"(?<!\S)\+([123])(?!\S)", name)
    bonus = first_int(f.get("bonus")) or (int(m.group(1)) if m else 0)
    kind = _item_type(f.get("item_type", ""))
    if fold(f.get("category")) in ARMOR_CATEGORY_WORDS or f.get("base_ac"):
        sb["armor"] = _armor(f, bonus)
        kind = kind or ("Shield" if sb["armor"]["category"] == "shield" else f"Armor ({sb['armor']['category']})")
    elif f.get("damage"):
        sb["weapon"] = _weapon(f, bonus)
        kind = kind or f"Weapon ({sb['weapon']['category'].lower()})"
    attunement = fold(f.get("attunement"))
    return {"item_type": kind, "rarity": RARITY_WORDS.get(fold(f.get("rarity")), f.get("rarity")),
            "requires_attunement": bool(attunement) and not re.match(r"(?:nein|no|nicht|keine|none|-|–)", attunement),
            "stat_block": sb or None}


# ---------- spells ----------

def spell_values(f: dict) -> dict:
    level = fold(f.get("level"))
    components, material = f.get("components") or "", f.get("material")
    if m := re.search(r"\((.*)\)", components):
        material = material or m.group(1)
        components = components.replace(m.group(), "")
    # G(estik) is the German S(omatic)
    letters = ["S" if c == "g" else c.upper() for c in re.findall(r"\b[vsgm]\b", fold(components))]
    duration, concentration = f.get("duration"), is_yes(f.get("concentration", ""))
    if m := re.match(r"(?:konzentration|concentration)\s*[,:]?\s*(?:bis zu|up to)?\s*", duration or "", re.I):
        concentration, duration = True, duration[m.end():] or None
    casting, ritual = f.get("casting_time"), is_yes(f.get("ritual", ""))
    if casting and (m := re.search(r"\s*(?:oder|or)\s+ritual\b|\s*\(ritual\)", casting, re.I)):
        ritual, casting = True, casting.replace(m.group(), "").strip()
    return {"level_int": 0 if re.search(r"zaubertrick|cantrip", level) else first_int(level),
            "school": SCHOOL_WORDS.get(fold(f.get("school")), f.get("school")),
            "dnd_class": ", ".join(CLASS_WORDS.get(fold(c), c) for c in _list(f.get("dnd_class", ""))) or None,
            "casting_time": casting, "range": f.get("range"), "components": ", ".join(letters) or components.strip() or None,
            "material": material, "duration": duration, "concentration": concentration, "ritual": ritual,
            "higher_level": f.get("higher_level") or None}


# ---------- class features ----------

_STAGE = r"\d{1,2}(?:\s*(?:,|und|and|/|&)\s*\d{1,2})*"
_LEVEL_BEFORE = re.compile(rf"^(?:ab )?(?:(?:stufe|level|lvl\.?)\s*({_STAGE})|({_STAGE})(?:\.\s*stufe|(?:st|nd|rd|th)[- ]level))\s*[:.–-]\s*(.+)$", re.I)
_LEVEL_AFTER = re.compile(rf"^(.+?)\s*\((?:ab |from )?(?:(?:stufe|level)\s*({_STAGE})|({_STAGE})(?:\.\s*stufe|(?:st|nd|rd|th)[- ]level))\)$", re.I)


def option_levels(feature: dict) -> dict:
    """The level(s) out of a class feature's name: "Stufe 3: Name", "3. Stufe: Name", "Name (Level 3)"."""
    name = feature["name"]
    levels = ""
    if m := _LEVEL_BEFORE.match(name):
        levels, name = m.group(1) or m.group(2), m.group(3)
    elif m := _LEVEL_AFTER.match(name):
        name, levels = m.group(1), m.group(2) or m.group(3)
    return {"name": name.strip(), "levels": [n for n in map(int, re.findall(r"\d+", levels)) if 1 <= n <= 20], "desc": feature["desc"]}
