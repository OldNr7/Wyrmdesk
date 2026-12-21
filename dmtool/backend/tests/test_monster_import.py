"""Stat blocks out of documents and pasted texts (monster_import.py): English and German, 2014 and 2024."""
import pytest

from app.monster_import import parse_monster_text

EN_2014 = """Bog Lurker
Medium Monstrosity (amphibian), unaligned
Armor Class 13 (natural armor)
Hit Points 45 (6d8 + 18)
Speed 30 ft., swim 30 ft.
STR DEX CON INT WIS CHA
16 (+3) 12 (+1) 16 (+3) 3 (−4) 12 (+1) 6 (−2)
Saving Throws Con +5
Skills Stealth +3
Damage Resistances cold; bludgeoning, piercing, and slashing from
nonmagical attacks
Condition Immunities prone
Senses darkvision 60 ft., passive Perception 11
Languages —
Challenge 1/2 (100 XP)
Amphibious. The lurker can breathe air and water.
Actions
Multiattack. The lurker makes two attacks: one with its bite and one
with its claws.
Bite. Melee Weapon Attack: +5 to hit, reach 5 ft., one target. Hit: 7 (1d8 + 3) piercing damage.
Reactions
Snap. When a creature moves, the lurker bites it.
Legendary Actions
The lurker can take 3 legendary actions, choosing from the options below.
Swipe. It swipes."""

DE_2014 = """Sumpflauerer
Mittelgroße Monstrosität (Amphibie), gesinnungslos
Rüstungsklasse 13 (natürliche Rüstung)
Trefferpunkte 45 (6W8 + 18)
Bewegungsrate 9 m, Schwimmen 9 m
STR GES KON INT WEI CHA
16 (+3) 12 (+1) 16 (+3) 3 (−4) 12 (+1) 6 (−2)
Rettungswürfe Kon +5
Fertigkeiten Heimlichkeit +3
Schadensresistenzen Kälte; Hieb, Stich und Wucht durch
nichtmagische Angriffe
Zustandsimmunitäten liegend
Sinne Dunkelsicht 18 m, Passive Wahrnehmung 11
Sprachen —
Herausforderungsgrad 1/2 (100 EP)
Amphibisch. Der Lauerer kann Luft und Wasser atmen.
Aktionen
Mehrfachangriff. Der Lauerer greift zweimal an: einmal mit seinem Biss und einmal
mit seinen Klauen.
Biss. Nahkampf-Waffenangriff: +5 auf Treffer, Reichweite 1,5 m, ein Ziel. Treffer: 7 (1W8 + 3) Stichschaden.
Reaktionen
Zuschnappen. Wenn sich eine Kreatur bewegt, beisst der Lauerer sie.
Legendäre Aktionen
Der Lauerer kann 3 legendäre Aktionen ausführen und wählt aus den folgenden.
Hieb. Er schlägt zu."""

EN_2024 = """Bog Lurker
Medium or Small Monstrosity, Unaligned
AC 13          Initiative +3 (13)
HP 45 (6d8 + 18)
Speed 30 ft., Swim 30 ft.
MOD SAVE MOD SAVE MOD SAVE
STR 16 +3 +3 DEX 12 +1 +1 CON 16 +3 +5
INT 3 −4 −4 WIS 12 +1 +1 CHA 6 −2 −2
Skills Stealth +3
Resistances Cold
Immunities Poison; Exhaustion, Poisoned
Gear Net
Senses Darkvision 60 ft.; Passive Perception 11
Languages None
CR 2 (XP 450; PB +2)
Traits
Amphibious. The lurker can breathe air and water.
Actions
Bite. Melee Attack Roll: +5, reach 5 ft. Hit: 7 (1d8 + 3) Piercing damage.
Bonus Actions
Dive. The lurker takes the Hide action."""

DE_2024 = """Sumpflauerer
Mittelgrosse oder kleine Monstrosität, gesinnungslos
RK 13          Initiative +3 (13)
TP 45 (6W8 + 18)
Bewegungsrate 9 m, Schwimmen 9 m
STR 16 +3 +3 GES 12 +1 +1 KON 16 +3 +5
INT 3 −4 −4 WEI 12 +1 +1 CHA 6 −2 −2
Fertigkeiten Heimlichkeit +3
Resistenzen Kälte
Immunitäten Gift; Erschöpfung, Vergiftet
Ausrüstung Netz
Sinne Dunkelsicht 18 m; Passive Wahrnehmung 11
Sprachen keine
HG 2 (EP 450; ÜB +2)
Merkmale
Amphibisch. Der Lauerer kann Luft und Wasser atmen.
Aktionen
Biss. Nahkampfangriffswurf: +5, Reichweite 1,5 m. Treffer: 7 (1W8 + 3) Stichschaden.
Bonusaktionen
Abtauchen. Der Lauerer führt die Aktion Verstecken aus."""

SCORES = {"str": 16, "dex": 12, "con": 16, "int": 3, "wis": 12, "cha": 6}


def one(text: str) -> dict:
    found = parse_monster_text(text)
    assert len(found) == 1
    return found[0]


def names(features: list[dict]) -> list[str]:
    return [f["name"] for f in features]


@pytest.mark.parametrize("text", [EN_2014, DE_2014])
def test_2014(text):
    m = one(text)
    sb = m["stat_block"]
    assert (m["ac"], m["max_hp"], m["initiative_bonus"], m["challenge_rating"]) == (13, 45, 1, "1/2")
    assert m["creature_type"] in ("monstrosity (amphibian)", "monstrosity (amphibie)")
    assert sb["size"] == "Medium" and sb["abilities"] == SCORES
    assert sb["alignment"] in ("unaligned", "gesinnungslos")
    assert sb["saving_throws"].lower() == "con +5" or sb["saving_throws"] == "Kon +5"
    assert sb["skills"].endswith(" +3")
    assert sb["damage_resistances"].endswith(("nonmagical attacks", "nichtmagische Angriffe"))
    assert sb["condition_immunities"] in ("prone", "liegend")
    assert sb["passive_perception"] == 11 and sb["senses"] in ("darkvision 60 ft.", "Dunkelsicht 18 m")
    assert sb["languages"] is None
    assert len(sb["special_abilities"]) == 1 and len(sb["actions"]) == 2 and len(sb["reactions"]) == 1
    assert sb["actions"][0]["desc"].endswith(("bite and one with its claws.", "Biss und einmal mit seinen Klauen."))
    assert "3 leg" in sb["legendary_desc"] and len(sb["legendary_actions"]) == 1


@pytest.mark.parametrize("text", [EN_2024, DE_2024])
def test_2024(text):
    m = one(text)
    sb = m["stat_block"]
    assert (m["ac"], m["max_hp"], m["initiative_bonus"], m["challenge_rating"]) == (13, 45, 3, "2")
    assert m["creature_type"] == "monstrosity" and sb["abilities"] == SCORES
    assert sb["saving_throws"] == "Con +5"  # the only one that differs from the modifier
    assert sb["damage_immunities"] in ("Poison", "Gift")
    assert sb["condition_immunities"] in ("Exhaustion, Poisoned", "Erschöpfung, Vergiftet")
    assert sb["passive_perception"] == 11
    assert names(sb["special_abilities"])[-1] in ("Gear", "Ausrüstung")
    assert len(sb["actions"]) == 2  # the bonus action is one of them


@pytest.mark.parametrize("table", [
    "STR\nDEX\nCON\nINT\nWIS\nCHA\n16 (+3)\n12 (+1)\n16 (+3)\n3 (-4)\n12 (+1)\n6 (-2)",
    "STR\n16(+3)\nDEX\n12(+1)\nCON\n16(+3)\nINT\n3(-4)\nWIS\n12(+1)\nCHA\n6(-2)",
    "16 (+3) 12 (+1) 16 (+3) 3 (-4) 12 (+1) 6 (-2)",
    "| STÄ | GES | KON | INT | WEI | CHA |\n| --- | --- | --- | --- | --- | --- |\n| 16 (+3) | 12 (+1) | 16 (+3) | 3 (-4) | 12 (+1) | 6 (-2) |",
    "| | | Mod | Save |\n| --- | --- | --- | --- |\n| Str | 16 | +3 | +3 |\n| Dex | 12 | +1 | +1 |\n| Con | 16 | +3 | +3 |\n"
    "| Int | 3 | −4 | −4 |\n| Wis | 12 | +1 | +1 |\n| Cha | 6 | −2 | −2 |",
    "Stärke 16, Geschicklichkeit 12, Konstitution 16, Intelligenz 3, Weisheit 12, Charisma 6",
])
def test_ability_tables(table):
    m = one(f"Lurker\nSmall Beast, unaligned\nArmor Class 13\n{table}\nLanguages -\nBite. It bites.")
    assert m["stat_block"]["abilities"] == SCORES
    assert names(m["stat_block"]["special_abilities"]) == ["Bite"]


def test_markdown_and_several():
    text = """# Kapitel 3

## Wolf

*Mittelgroßes Tier, gesinnungslos*

**Rüstungsklasse** 13

**Trefferpunkte** 11 (2W8+2)

### Aktionen

***Biss.*** Nahkampf-Waffenangriff. Das Ziel stürzt.

Danach heult der Wolf. Alle hören es.

## Das Dorf

Kleine Häuser am Fluss, mehr nicht.

Rattenschwarm
Mittelgroßer Schwarm winziger Tiere, gesinnungslos
Rüstungsklasse 10
Trefferpunkte 24
"""
    wolf, rats = parse_monster_text(text)
    assert (wolf["name"], wolf["ac"], wolf["max_hp"]) == ("Wolf", 13, 11)
    assert wolf["stat_block"]["actions"] == [
        {"name": "Biss", "desc": "Nahkampf-Waffenangriff. Das Ziel stürzt.\n\nDanach heult der Wolf. Alle hören es."}]
    assert rats["name"] == "Rattenschwarm" and rats["creature_type"] == "swarm of Tiny beasts"


def test_prose_is_no_monster():
    assert parse_monster_text("Das Dorf\nKleine Häuser am Fluss, mehr nicht.\nLarge crowds gather here, and they sing.") == []
