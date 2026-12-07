"""The spells a monster casts, read from the spell lists in its stat block, each with its library entry.

For the stats window over the map: hovering a spell's name shows what it does. The lists are lines like
"* 1st level (4 slots): detect magic, mage armor" or "At will: light, mage hand" in a feature or action
named Spellcasting. A monster translated by DeepL has German names there ("Magischer Pfeil", sometimes
left English), while the library keeps the English ones; the English original (stat_block_en) has the
same lines in the same order, so a German name is looked up by its place in the English list.
"""
import json
import re

SECTIONS = ("special_abilities", "actions", "bonus_actions", "reactions", "legendary_actions")
_SPELLCASTING = re.compile(r"spell|zauber", re.I)
# "Cantrips (at will)", "1st level (4 slots)", "1/day each", "Zaubertrick (nach Belieben)", "2. Stufe (3 Plätze)"
_LIST_LINE = re.compile(r"^[\s*•\-]*([^:\n]{2,60}):\s*(\S.*)$")
_LABEL = re.compile(r"\d|will|belieben|cantrip|zaubertrick|day|tag|level|stufe|grad|slot|plätze|platz", re.I)
_QUOTES = "„“”\"'‚‘’«»"


def _clean(item: str) -> str:
    """The name as it stands in the text: without quotes, the asterisk of "cast before the fight" and dots."""
    return item.strip().strip(_QUOTES + "*. ").strip(_QUOTES + "*. ")


def _key(name: str) -> str:
    """For the lookup: lower case, without a note in brackets ("mage armor (self only)")."""
    return re.sub(r"\s*\(.*?\)\s*", " ", name).strip().lower()


def _lists(stat_block: dict | None) -> list[list[list[str]]]:
    """Per spellcasting entry (in order): its list lines, each a list of names."""
    out = []
    for section in SECTIONS:
        for entry in (stat_block or {}).get(section) or []:
            if not isinstance(entry, dict) or not _SPELLCASTING.search(entry.get("name") or ""):
                continue
            lines = []
            for line in (entry.get("desc") or "").splitlines():
                m = _LIST_LINE.match(line)
                if not m or not _LABEL.search(m.group(1)):
                    continue
                names = [_clean(x) for x in re.split(r"[,;]", m.group(2))]
                lines.append([n for n in names if n])
            # Only entries with lists: "Zauberresistenz" matches here, its English "Magic Resistance" doesn't.
            if lines:
                out.append(lines)
    return out


def find(stat_block: dict | None, stat_block_en, library: list[dict]) -> list[dict]:
    """[{"text": name as shown, "spell": library entry}] for every listed spell found in the library."""
    if isinstance(stat_block_en, str):
        try:
            stat_block_en = json.loads(stat_block_en)
        except ValueError:
            stat_block_en = None
    by_name = {_key(s.get("name") or ""): s for s in library}
    shown, en = _lists(stat_block), _lists(stat_block_en) if stat_block_en else []
    found: dict[str, dict] = {}
    for i, entry in enumerate(shown):
        en_entry = en[i] if i < len(en) and len(en[i]) == len(entry) else []
        for j, names in enumerate(entry):
            en_names = en_entry[j] if en_entry and len(en_entry[j]) == len(names) else []
            for k, name in enumerate(names):
                if name in found:
                    continue
                spell = by_name.get(_key(en_names[k])) if en_names else None
                spell = spell or by_name.get(_key(name))
                if spell:
                    found[name] = spell
    return [{"text": text, "spell": spell} for text, spell in found.items()]
