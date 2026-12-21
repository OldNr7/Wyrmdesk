"""The words of the rules in German and English, for reading documents (monster_import.py,
document_import.py): each table leads to the value the library stores. Look them up with fold()."""
import re

from .char_options import ABILITIES, NAMES_DE

__all__ = ["ABILITIES"]


def fold(s: str | None) -> str:
    """For comparing: lower case, ß as ss, Swiss and German spelling alike, single spaces."""
    s = (s or "").lower().replace("ß", "ss").replace(" ", " ").replace("’", "'")
    return re.sub(r"\s+", " ", s).strip()


def plain(line: str) -> str:
    """A Markdown line without its marks: heading, bold and italics, the bars of a table row."""
    s = re.sub(r"^\s*#{1,6}\s+", "", line)
    if s.lstrip().startswith("|"):
        s = s.replace("|", " ")
    s = re.sub(r"\*{1,3}(?=\S)(.+?)(?<=\S)\*{1,3}", r"\1", s)
    s = re.sub(r"(?<!\w)_{1,3}(?=\S)(.+?)(?<=\S)_{1,3}(?!\w)", r"\1", s)
    return re.sub(r"[ \t ]+", " ", s).strip()


def _words(table: dict[str, str]) -> dict[str, str]:
    """{"value": "word, other word"} → {folded word: value}"""
    return {fold(w): value for value, words in table.items() for w in words.split(",")}


ABILITY_WORDS = _words({
    "str": "str, stä, sta, strength, stärke", "dex": "dex, ges, dexterity, geschicklichkeit, geschick",
    "con": "con, kon, constitution, konstitution", "int": "int, intelligence, intelligenz",
    "wis": "wis, wei, wisdom, weisheit", "cha": "cha, charisma",
})
SKILL_WORDS = _words({
    "acrobatics": "acrobatics, akrobatik", "arcana": "arcana, arkane kunde, arkanes wissen", "athletics": "athletics, athletik",
    "performance": "performance, auftreten", "intimidation": "intimidation, einschüchtern, einschüchterung",
    "sleight": "sleight of hand, fingerfertigkeit", "history": "history, geschichte", "medicine": "medicine, heilkunde, medizin",
    "stealth": "stealth, heimlichkeit", "animal": "animal handling, mit tieren umgehen, umgang mit tieren",
    "insight": "insight, motiv erkennen", "investigation": "investigation, nachforschungen, nachforschung",
    "nature": "nature, naturkunde", "religion": "religion", "deception": "deception, täuschen, täuschung",
    "survival": "survival, überlebenskunst", "persuasion": "persuasion, überzeugen", "perception": "perception, wahrnehmung",
})
SIZE_WORDS = _words({
    "Tiny": "tiny, winzig", "Small": "small, klein", "Medium": "medium, mittelgross, mittel", "Large": "large, gross",
    "Huge": "huge, riesig", "Gargantuan": "gargantuan, gigantisch, gewaltig",
})
CREATURE_WORDS = _words({
    "aberration": "aberration, aberrationen", "beast": "beast, tier, tiere, bestie, bestien",
    "celestial": "celestial, himmlischer, himmlisches wesen, himmlische, celestisches wesen", "construct": "construct, konstrukt, konstrukte",
    "dragon": "dragon, drache, drachen", "elemental": "elemental, elementar, elementarwesen, elementare, elementargeist",
    "fey": "fey, feenwesen, fee", "fiend": "fiend, unhold, unholde", "giant": "giant, riese, riesen",
    "humanoid": "humanoid, humanoide, humanoider, humanoiden, humanoides wesen", "monstrosity": "monstrosity, monstrosität, monstrositäten",
    "ooze": "ooze, schlick, schlamm, schleim", "plant": "plant, pflanze, pflanzen",
    "undead": "undead, untoter, untote, untoten, untotes wesen",
})
SCHOOL_WORDS = _words({
    "Abjuration": "abjuration, bannmagie, bannzauber", "Conjuration": "conjuration, beschwörung, beschwörungsmagie",
    "Divination": "divination, erkenntnismagie, weissagung, wahrsagerei", "Enchantment": "enchantment, verzauberung, verzauberungsmagie",
    "Evocation": "evocation, hervorrufung, hervorrufungsmagie, evokation", "Illusion": "illusion, illusionsmagie",
    "Necromancy": "necromancy, nekromantie, nekromantik", "Transmutation": "transmutation, verwandlung, verwandlungsmagie",
})
RARITY_WORDS = _words({
    "common": "common, gewöhnlich", "uncommon": "uncommon, ungewöhnlich", "rare": "rare, selten", "very rare": "very rare, sehr selten",
    "legendary": "legendary, legendär", "artifact": "artifact, artefakt",
    "varies": "varies, rarity varies, variiert, seltenheit variiert, unterschiedlich",
})
DAMAGE_WORDS = _words({
    "slashing": "slashing, hieb, hiebschaden", "piercing": "piercing, stich, stichschaden", "bludgeoning": "bludgeoning, wucht, wuchtschaden",
    "fire": "fire, feuer, feuerschaden", "cold": "cold, kälte, kälteschaden", "lightning": "lightning, blitz, blitzschaden",
    "thunder": "thunder, schall, schallschaden, donner", "acid": "acid, säure, säureschaden", "poison": "poison, gift, giftschaden",
    "necrotic": "necrotic, nekrotisch, nekrotischer schaden", "radiant": "radiant, gleissend, gleissender schaden, strahlend",
    "force": "force, energie, energieschaden, kraft", "psychic": "psychic, psychisch, psychischer schaden",
})
PROPERTY_WORDS = _words({
    "ammunition": "ammunition, munition, geschosse", "finesse": "finesse", "heavy": "heavy, schwer", "light": "light, leicht",
    "loading": "loading, laden, nachladen", "reach": "reach, reichweite, weitreichend", "special": "special, speziell, besonders",
    "thrown": "thrown, wurfwaffe, geworfen", "two-handed": "two-handed, zweihändig", "versatile": "versatile, vielseitig",
})
WEAPON_CATEGORY_WORDS = _words({
    "Simple Melee": "simple melee, simple melee weapon, einfache nahkampfwaffe",
    "Simple Ranged": "simple ranged, simple ranged weapon, einfache fernkampfwaffe",
    "Martial Melee": "martial melee, martial melee weapon, kriegswaffe (nahkampf), nahkampf-kriegswaffe, kriegsnahkampfwaffe",
    "Martial Ranged": "martial ranged, martial ranged weapon, kriegswaffe (fernkampf), fernkampf-kriegswaffe, kriegsfernkampfwaffe",
})
ARMOR_CATEGORY_WORDS = _words({
    "light": "light armor, leichte rüstung", "medium": "medium armor, mittelschwere rüstung, mittlere rüstung",
    "heavy": "heavy armor, schwere rüstung", "shield": "shield, schild",
})
# What an item type begins with; the pages go by the English word (icons, what can be equipped).
ITEM_TYPE_WORDS = _words({
    "Wondrous Item": "wondrous item, wundersamer gegenstand, wunderlicher gegenstand", "Potion": "potion, trank, elixier",
    "Ring": "ring", "Scroll": "scroll, schriftrolle", "Wand": "wand, zauberstab", "Staff": "staff, stab, stecken", "Rod": "rod, rute, zepter",
    "Armor": "armor, armour, rüstung", "Shield": "shield, schild", "Weapon": "weapon, waffe", "Ammunition": "ammunition, munition",
    "Adventuring Gear": "adventuring gear, abenteuerausrüstung", "Tool": "tool, tools, werkzeug",
})
FEAT_TYPE_WORDS = _words({
    "Origin": "origin, origin feat, herkunftstalent", "General": "general, general feat, allgemeines talent, allgemein",
    "Fighting Style": "fighting style, fighting style feat, kampfstil, kampfstiltalent, kampfstil-talent",
    "Epic Boon": "epic boon, epic boon feat, epische gabe, epischer segen",
})
COIN_WORDS = _words({"cp": "cp, km, kupfer", "sp": "sp, sm, silber", "ep": "ep, em, elektrum", "gp": "gp, gm, gold", "pp": "pp, pm, platin"})

# {"magier": "Wizard", "wizard": "Wizard", …}, and the same for the other kinds of character options
OPTION_WORDS = {kind: {fold(word): en for en, de in names.items() for word in (en, de)} for kind, names in NAMES_DE.items()}
CLASS_WORDS = {**OPTION_WORDS["classes"], **_words({"Wizard": "zaubermagier", "Artificer": "artificer, magieschmied, konstrukteur"})}

YES = {"ja", "yes", "x", "✓", "true", "wahr", "1"}


def is_yes(value: str) -> bool:
    return fold(value).split(",")[0].split(" ")[0].strip(".") in YES


def first_int(text: str | None) -> int | None:
    m = re.search(r"\d+", text or "")
    return int(m.group()) if m else None


def dice(text: str) -> str:
    """1W8 → 1d8"""
    return re.sub(r"(\d*)\s*[wW]\s*(\d+)", r"\1d\2", text)


# ---------- a list of features ----------

_LEAD = re.compile(r"^\s*(?:\*{2,3}|_{2,3})(?=\S)(.+?)(?:\*{2,3}|_{2,3})\s*[.:]?\s*(.*)$")
# "Name. Text", for texts without any formatting. A name is short and has no full stop of its own;
# "3. Stufe: Name. Text" begins with one.
_NAMED = re.compile(r"^((?:\d{1,2}\. Stufe\s*[:–-]\s*)?[A-ZÄÖÜ0-9„\"'“][^.!?]{1,90}?)[.!]\s+(\S.*)$")
_HEADING = re.compile(r"^(#{1,6})\s+(.+)$")


def heading_level(line: str) -> int:
    m = _HEADING.match(line)
    return len(m.group(1)) if m else 0


def _named(line: str) -> tuple[str, str] | None:
    text = plain(line)
    m = _NAMED.match(text)
    if not m or line.lstrip().startswith(("- ", "|")):
        return None
    words = re.sub(r"\([^)]*\)", "", m.group(1)).split()
    return (m.group(1).strip(), m.group(2)) if len(words) <= 8 else None


def _bold(line: str) -> tuple[str, str] | None:
    m = _LEAD.match(line)
    return (plain(m.group(1)).strip(" .:"), m.group(2).strip()) if m else None


def split_features(lines: list[str]) -> tuple[list[str], list[dict]]:
    """(the lines before the first feature, [{name, desc}]). A feature begins with a heading, else with
    its name in bold, else with "Name. Text": the clearest of the three the text uses counts."""
    levels = [heading_level(ln) for ln in lines if heading_level(ln)]
    top = min(levels, default=0)
    bold = any(_bold(ln) for ln in lines)

    def start(line: str) -> tuple[str, str] | None:
        if top:
            return (plain(line).rstrip(".:"), "") if heading_level(line) == top else None
        return _bold(line) if bold else _named(line)

    intro: list[str] = []
    found: list[tuple[str, list[str]]] = []
    for line in lines:
        hit = start(line) if line.strip() else None
        if hit:
            found.append((hit[0], [hit[1]] if hit[1] else []))
        else:
            (found[-1][1] if found else intro).append(line)
    return intro, [{"name": name, "desc": join_text(text)} for name, text in found]


def join_text(lines: list[str]) -> str:
    """The lines of a text. Those a page broke in the middle of a sentence come together again: a long line
    is followed by its rest; paragraphs, lists, tables and headings stay as they are."""
    out: list[str] = []
    for raw in lines:
        line = raw.strip()
        last = out[-1] if out else ""
        if (line and len(last) >= 50 and not re.match(r"(?:[-*•|#>]|\d+[.)])\s", line) and not _bold(line)
                and not last.startswith(("|", "#"))):
            out[-1] = f"{last} {line}"
        elif line or last:
            out.append(re.sub(r"^•\s*", "- ", line))
    return "\n".join(out).strip()
