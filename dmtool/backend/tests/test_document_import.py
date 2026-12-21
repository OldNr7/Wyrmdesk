"""Documents and pasted texts of every area (document_import.py), and the examples the import window offers."""
import io
import re
import zipfile

import pytest

from app import document_text, i18n
from app.document_import import LABELS, read_text
from app.library_file import KINDS
from app.rule_terms import fold


def one(text: str, page: str | None = None) -> tuple[str, dict]:
    found, unknown = read_text(text, page)
    assert len(found) == 1 and not unknown, (found, unknown)
    return found[0]


# ---------- the examples ----------

@pytest.mark.parametrize("lang", ["de", "en"])
@pytest.mark.parametrize("kind", KINDS)
def test_examples_come_in_complete(client, kind, lang):
    """Each example, as text and as a Word document, gives complete entries that can be imported."""
    url = f"/api/library/import/example/{kind}"
    shown = client.get(url, params={"lang": lang}).text
    previews = []
    for fmt in ("docx", "txt"):
        r = client.get(url, params={"lang": lang, "format": fmt})
        assert r.status_code == 200 and f".{fmt}" in r.headers["content-disposition"]
        p = client.post(f"/api/library/import/read?filename=a.{fmt}", content=r.content).json()
        assert len(p["rows"]) == len(re.findall(r"(?m)^## ", shown)) and not p["unreadable"]
        for row in p["rows"]:
            assert row["kind"] == kind and not row["missing"] and row["review"], row
        previews.append([client.get(f"/api/library/import/preview/{p['token']}/{row['i']}").json() for row in p["rows"]])
    for docx, txt in zip(*previews):
        docx.pop("notes"), txt.pop("notes")
        assert docx == txt
    r = client.post("/api/library/import/run", json={"token": p["token"], "picks": [{"i": row["i"], "mode": "skip"} for row in p["rows"]]})
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("kind", KINDS)
def test_examples_say_the_same_in_both_languages(client, kind):
    """What isn't text is stored alike, whichever language it was written in."""
    def numbers(value):
        if isinstance(value, dict):
            return {k: numbers(v) for k, v in value.items()}
        if isinstance(value, list):
            return [numbers(v) for v in value]
        return value if isinstance(value, (int, bool)) or value is None else "text"
    de, en = (read_text(client.get(f"/api/library/import/example/{kind}", params={"lang": lang}).text)[0] for lang in ("de", "en"))
    assert numbers([body for _, body in de]) == numbers([body for _, body in en])
    for key in ("school", "level_int", "dnd_class", "components", "parent", "rarity", "creature_type", "challenge_rating"):
        assert [b.get(key) for _, b in de] == [b.get(key) for _, b in en]


FORM = {  # the entry form's labels (static/entryform.js), which a document may use as they stand
    "items": ["Typ", "Seltenheit", "Preis", "Gewicht", "Einstimmung nötig", "Kategorie", "Schaden", "Schadensart", "Eigenschaften",
              "Magischer Bonus", "Basis-RK", "GES-Bonus", "Mindest-STÄ", "Nachteil auf Heimlichkeit", "Beschreibung"],
    "spells": ["Schule", "Grad", "Klassen", "Zauberdauer", "Wirkungsdauer", "Komponenten", "Material", "Konzentration", "Ritual",
               "Beschreibung", "Bei höherem Grad"],
    "classes": ["Englischer Name", "2024-Regeln", "Trefferwürfel", "Rettungswürfe", "Übungen (Rüstungen, Waffen, Werkzeuge)", "Beschreibung"],
    "subclasses": ["Klasse", "Beschreibung"],
    "races": ["Bewegungsrate (ft)", "Feste Boni", "Frei verteilbare Punkte", "Höchstens pro Attribut", "Verteilbar auf"],
    "backgrounds": ["Fertigkeiten", "Feste Boni", "Frei verteilbare Punkte", "Höchstens pro Attribut", "Verteilbar auf"],
    "feats": ["Art", "Voraussetzung", "mehrfach wählbar", "Feste Boni", "Verteilbar auf"],
}


@pytest.mark.parametrize("kind", FORM)
def test_the_forms_labels_are_known(kind):
    for label in FORM[kind]:
        for word in (label, i18n.DICTS["en"][label]):
            assert re.sub(r"\s*\(.*\)", "", fold(word)) in LABELS[kind], word


# ---------- the way books print it ----------

def test_spells_of_a_book():
    text = """Feuerball
Hervorrufung des 3. Grades
Zeitaufwand: 1 Aktion
Reichweite: 45 m
Komponenten: V, G, M (eine winzige Kugel aus Guano)
Wirkungsdauer: Unmittelbar
Ein heller Streifen schiesst aus deinem Finger und erblüht mit einem tiefen Grollen zu
einer Explosion.
Auf höheren Graden. Der Schaden steigt.

Shield of Faith
Level 1 Abjuration (Cleric, Paladin)
Casting Time: Bonus Action or Ritual
Range: 60 feet
Components: V, S
Duration: Concentration, up to 10 minutes
A shimmering field surrounds a creature.

Mage Hand
Conjuration cantrip
Casting Time: 1 action
A spectral hand appears."""
    (a, fireball), (b, shield), (c, hand) = read_text(text)[0]
    assert a == b == c == "spells"
    assert (fireball["name"], fireball["level_int"], fireball["school"]) == ("Feuerball", 3, "Evocation")
    assert (fireball["components"], fireball["material"]) == ("V, S, M", "eine winzige Kugel aus Guano")
    assert fireball["desc"] == "Ein heller Streifen schiesst aus deinem Finger und erblüht mit einem tiefen Grollen zu einer Explosion."
    assert (shield["level_int"], shield["dnd_class"], shield["ritual"]) == (1, "Cleric, Paladin", True)
    assert (shield["concentration"], shield["duration"]) == (True, "10 minutes")
    assert (hand["level_int"], hand["school"], hand["desc"]) == (0, "Conjuration", "A spectral hand appears.")


def test_items_and_feats_of_a_book():
    found, _ = read_text("""Flammenzunge
Waffe (Langschwert), selten (erfordert Einstimmung)
Du kannst das Befehlswort sprechen.

Cloak of Mist
Wondrous item, very rare
Fog surrounds you.

Alert
Origin Feat
You are always ready.

Grappler
General Feat (Prerequisite: Level 4+, Strength or Dexterity 13+)
Increase your Strength or Dexterity score by 1, to a maximum of 20.""")
    (_, tongue), (_, cloak), (kind, alert), (_, grappler) = found
    assert (tongue["item_type"], tongue["rarity"], tongue["requires_attunement"]) == ("Weapon (Langschwert)", "rare", True)
    assert (cloak["item_type"], cloak["rarity"], cloak["requires_attunement"]) == ("Wondrous Item", "very rare", False)
    assert kind == "feats" and alert["data"]["feat_type"] == "Origin"
    assert grappler["data"]["prerequisite"] == "Level 4+, Strength or Dexterity 13+"
    assert grappler["data"]["asi"]["choices"] == [{"points": 1, "max": 1, "from": ["str", "dex"]}]


def test_levels_and_headings_as_features():
    kind, sub = one("""# Unterklassen
## Domäne der Asche
Klasse: Kleriker
Die Asche ruft.
### 1. Stufe: Aschegewand
Du bist geschützt.

Danach schwindet es. Es kehrt wieder.
### Glutherz (ab Stufe 3 und 7)
Dein Herz brennt.""")
    assert kind == "subclasses" and sub["parent"] == "Cleric" and sub["desc"] == "Die Asche ruft."
    assert [(f["name"], f["levels"]) for f in sub["data"]["features"]] == [("Aschegewand", [1]), ("Glutherz", [3, 7])]
    assert sub["data"]["features"][0]["desc"] == "Du bist geschützt.\n\nDanach schwindet es. Es kehrt wieder."


# ---------- what is what ----------

def test_areas_without_headings_are_told_by_their_labels():
    found, unknown = read_text("""Name: Funken
Grad: 1
Schule: Hervorrufung
Es funkt.

Name: Ring des Regens
Seltenheit: selten
Es regnet.

Name: Fischer
Fertigkeiten: Naturkunde
Du fischst.

Moorlauerer
Mittelgrosse Monstrosität, gesinnungslos
Rüstungsklasse: 13
Trefferpunkte: 45
Bewegungsrate: 9 m
Fertigkeiten: Heimlichkeit +3
Aktionen
Biss. Er beisst.

Name: Zäh
Voraussetzung: keine
Mehrfach wählbar: ja
Du bist zäh.""")
    assert not unknown
    assert {kind: body["name"] for kind, body in found} == {
        "spells": "Funken", "items": "Ring des Regens", "backgrounds": "Fischer", "monsters": "Moorlauerer", "feats": "Zäh"}
    feat = next(body for kind, body in found if kind == "feats")
    assert feat["data"]["repeatable"] and feat["data"]["prerequisite"] is None
    monster = next(body for kind, body in found if kind == "monsters")
    assert monster["stat_block"]["actions"] == [{"name": "Biss", "desc": "Er beisst."}]


def test_a_spell_list_in_a_class_is_no_new_area():
    found, _ = read_text("""# Klassen
## Hexer
Trefferwürfel: W8
### Merkmale
#### Stufe 1: Hexerei
Du zauberst.
### Zauber
Du kennst zwei Zauber.
# Zauber
## Licht
Grad: 0
Es wird hell.""")
    assert [(kind, body["name"]) for kind, body in found] == [("classes", "Hexer"), ("spells", "Licht")]


def test_names_without_headings_and_values_in_a_table():
    found, _ = read_text("""Zauber

Funken
Grad: 1
Schule: Hervorrufung
Es funkt.

Licht
Grad: 0
Es wird hell.""")
    assert [(b["name"], b["level_int"], b["desc"]) for _, b in found] == [("Funken", 1, "Es funkt."), ("Licht", 0, "Es wird hell.")]
    kind, spell = one("## Funken\n\n| Grad | 1 |\n| --- | --- |\n| Schule | Hervorrufung |\n\nEs funkt.")
    assert kind == "spells" and (spell["level_int"], spell["school"], spell["desc"]) == (1, "Evocation", "Es funkt.")


def test_monsters_in_the_forms_words():
    kind, m = one("# Monster\n## Wolf\nGrösse: Mittelgross\nTyp: Tier\nGesinnung: neutral\nRK: 13\nTP: 11\n### Aktionen\nBiss. Er beisst.")
    assert kind == "monsters" and (m["ac"], m["max_hp"], m["creature_type"]) == (13, 11, "beast")
    assert m["stat_block"]["size"] == "Medium" and m["stat_block"]["actions"][0]["name"] == "Biss"


def test_item_values():
    item = one("""## Wurfaxt +2
Kategorie: Einfache Nahkampfwaffe
Schaden: 1W6 Hiebschaden
Eigenschaften: Leicht, Wurfwaffe (6/18 m), Eigenart (sehr, sehr alt)
Preis: 5 GM
Gewicht: 1/4 lb.""")[1]
    weapon = item["stat_block"]["weapon"]
    assert weapon["properties"] == ["light", "thrown (range 20/60)", "Eigenart (sehr, sehr alt)"]
    assert (weapon["damage_dice"], weapon["damage_type"], weapon["bonus"]) == ("1d6", "slashing", 2)
    assert item["stat_block"]["cost"] == "5 gp" and item["stat_block"]["weight"] == "0.25 lb."
    assert item["item_type"] == "Weapon (simple melee)"


def test_nothing_found(client):
    r = client.post("/api/library/import/read?filename=brief.txt", content="Lieber Freund,\n\nmir geht es gut.\nGruss".encode())
    assert r.status_code == 400 and "Beispiel" in r.json()["detail"]
    assert client.get("/api/library/import/example/quests").status_code == 404


# ---------- .docx and .odt ----------

def zipped(**files: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, text in files.items():
            z.writestr(name.replace("__", "/").replace("_xml", ".xml"), text)
    return out.getvalue()


W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def test_docx_with_a_german_word_styles_tables_and_a_box():
    styles = f"""<w:styles {W}><w:style w:styleId="berschrift2"><w:name w:val="heading 2"/></w:style>
      <w:style w:styleId="Eigene"><w:name w:val="Eigene"/><w:basedOn w:val="berschrift2"/></w:style>
      <w:style w:styleId="Fett"><w:name w:val="Strong"/><w:rPr><w:b/></w:rPr></w:style></w:styles>"""
    cell = "<w:tc><w:p><w:r><w:t>{}</w:t></w:r></w:p></w:tc>"
    doc = f"""<w:document {W} xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"><w:body>
      <w:p><w:pPr><w:pStyle w:val="Eigene"/></w:pPr><w:r><w:t>Funken &amp; Rauch</w:t></w:r></w:p>
      <w:p><w:r><w:rPr><w:b/></w:rPr><w:t xml:space="preserve">Grad: </w:t></w:r><w:r><w:t>1</w:t></w:r><w:r><w:br/><w:t>Zeile</w:t></w:r></w:p>
      <w:p><w:r><w:rPr><w:rStyle w:val="Fett"/></w:rPr><w:t>Fu</w:t></w:r><w:r><w:rPr><w:b/></w:rPr><w:t>nke.</w:t></w:r><w:r><w:t xml:space="preserve"> Text</w:t></w:r></w:p>
      <w:tbl><w:tr>{cell.format("W4")}{cell.format("Farbe")}</w:tr><w:tr>{cell.format("1")}{cell.format("rot")}</w:tr></w:tbl>
      <w:tbl><w:tr><w:tc><w:p><w:r><w:t>Im Kasten</w:t></w:r></w:p><w:p><w:r><w:t>Zwei</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
      <w:p><w:r><mc:AlternateContent><mc:Choice><w:txbxContent><w:p><w:r><w:t>Textfeld</w:t></w:r></w:p></w:txbxContent></mc:Choice>
        <mc:Fallback><w:txbxContent><w:p><w:r><w:t>Textfeld</w:t></w:r></w:p></w:txbxContent></mc:Fallback></mc:AlternateContent></w:r></w:p>
      </w:body></w:document>"""
    assert document_text.read(zipped(word__document_xml=doc, word__styles_xml=styles), "a.docx") == """## Funken & Rauch

**Grad:** 1
Zeile

**Funke.** Text

| W4 | Farbe |
| --- | --- |
| 1 | rot |

Im Kasten

Zwei

Textfeld"""


def test_odt():
    ns = " ".join(f'xmlns:{p}="urn:oasis:names:tc:opendocument:xmlns:{n}:1.0"' for p, n in
                  (("office", "office"), ("text", "text"), ("table", "table"), ("style", "style"), ("fo", "xsl-fo-compatible")))
    content = f"""<office:document-content {ns}><office:automatic-styles>
      <style:style style:name="T1"><style:text-properties fo:font-weight="bold"/></style:style></office:automatic-styles>
      <office:body><office:text><text:h text:outline-level="2">Funken</text:h>
      <text:p><text:span text:style-name="T1">Grad:</text:span><text:s/>1<text:line-break/>Schule:<text:tab/>Illusion</text:p>
      <text:list><text:list-item><text:p>eins</text:p></text:list-item><text:list-item><text:p>zwei</text:p></text:list-item></text:list>
      </office:text></office:body></office:document-content>"""
    text = document_text.read(zipped(content_xml=content), "a.ODT")
    assert text == "## Funken\n\n**Grad:** 1\nSchule: Illusion\n\n- eins\n- zwei"
    kind, spell = one(text)
    assert kind == "spells" and (spell["school"], spell["desc"]) == ("Illusion", "- eins\n- zwei")


def test_broken_documents(client):
    for content in (b"nothing", zipped(a_xml="x"), zipped(word__document_xml="<broken")):
        r = client.post("/api/library/import/read?filename=a.docx", content=content)
        assert r.status_code == 400 and "a.docx" in r.json()["detail"]
