"""The library's import window: preview, import, taking it back (library_import.py)."""
import io
import json
import zipfile

import pytest

from app import library_import, open5e, wyrmdesk_content

LURKER = """Bog Lurker
Medium Monstrosity, unaligned
Armor Class 13 (natural armor)
Hit Points 45 (6d8 + 18)
Speed 30 ft., swim 30 ft.
STR DEX CON INT WIS CHA
16 (+3) 12 (+1) 16 (+3) 3 (-4) 12 (+1) 6 (-2)
Senses darkvision 60 ft., passive Perception 11
Languages -
Challenge 2 (450 XP)
Amphibious. The lurker can breathe air and water.
Actions
Bite. Melee Weapon Attack: +5 to hit.
"""

CLASS_PAGE = """<div class="page-heading"><h1>Cleric</h1></div><div class="subitems-list-details">
<div class="subitems-list-details-item"><hgroup><h2>Tide Domain</h2><p><em>Test Book</em></p></hgroup>
<p>Gods of the sea.</p><h4>Wave Step</h4><p>Starting at 1st level, you walk on water.</p></div></div>"""

FEAT_NOTE = "Importiert von D&D Beyond (Test Book)"


def monster(name: str, hp: int = 10, is_2024: bool = False) -> dict:
    return {"name": name, "hp": hp, "ac": 12, "initiative_bonus": 1, "challenge_rating": "1", "type": "beast",
            "stat_block": {"abilities": {"str": 10}, "size": "Medium", "actions": [{"name": "Bite", "desc": "It bites."}]},
            "source_name": "SRD 5.2" if is_2024 else "SRD 5.1", "is_2024": is_2024}


def option(name: str, is_2024: bool = False, **extra) -> dict:
    return {"kind": "feats", "name": name, "name_en": name, "parent": None, "is_2024": is_2024, "desc": "A feat.",
            "data": {"feat_type": "Origin"}, "source_name": "SRD", **extra}


@pytest.fixture
def content(monkeypatch) -> dict:
    """The Wyrmdesk-Inhalte, without the website: kind -> entries, to be changed by the test."""
    out = {"monsters": [monster("Goblin", 7), monster("Wolf", 11), monster("Goblin", 10, is_2024=True)],
           "feats": [option("Alert"), option("Alert", is_2024=True)]}

    async def fetch_kind(kind):
        return out.get(kind, [])

    async def translations():
        return [("Bite", "Biss"), ("It bites.", "Es beisst.")], []
    monkeypatch.setattr(wyrmdesk_content, "fetch_kind", fetch_kind)
    monkeypatch.setattr(wyrmdesk_content, "translations", translations)
    return out


def preview(client, *kinds: str) -> dict:
    r = client.post("/api/library/import/preview", json={"source": "wyrmdesk", "kinds": list(kinds)})
    assert r.status_code == 200, r.text
    return r.json()


def read(client, text, filename: str = "") -> dict:
    r = client.post("/api/library/import/read", params={"filename": filename}, content=text if isinstance(text, bytes) else text.encode())
    assert r.status_code == 200, r.text
    return r.json()


def run(client, page: dict, picks: list[dict] | None = None, mode: str = "skip") -> dict:
    if picks is None:
        picks = [{"i": r["i"], "mode": mode} for r in page["rows"]]
    r = client.post("/api/library/import/run", json={"token": page["token"], "picks": picks})
    assert r.status_code == 200, r.text
    return r.json()


def monsters(client) -> dict:
    return {m["name"]: m for m in client.get("/api/monsters/custom").json()}


def test_preview_writes_nothing_and_shows_what_is_there(client, content):
    client.post("/api/monsters/custom", json={"name": "wolf", "max_hp": 5, "ac": 10})
    page = preview(client, "feats", "monsters")
    rows = page["rows"]
    assert [(r["kind"], r["name"], r["twin"]) for r in rows] == [
        ("monsters", "Goblin", False), ("monsters", "Goblin", True), ("monsters", "Wolf", False),
        ("feats", "Alert", False), ("feats", "Alert", False)]  # both rulesets of an option are wanted
    assert rows[2]["existing"]["name"] == "wolf" and rows[0]["existing"] is None
    assert list(monsters(client)) == ["wolf"]
    assert client.get("/api/library/imports").json() == []


def test_import_and_undo(client, content):
    page = preview(client, "monsters", "feats")
    done = run(client, page, [{"i": r["i"]} for r in page["rows"] if not r["twin"]])
    assert (done["added"], done["replaced"], done["skipped"]) == (4, 0, 0)
    # The German lines came along: the stat block is German, the English one kept.
    goblin = monsters(client)["Goblin"]
    assert goblin["max_hp"] == 7 and goblin["source"] == "import"
    assert goblin["stat_block"]["actions"][0]["desc"] == "Es beisst."
    again = preview(client, "monsters", "feats")
    assert run(client, again) == {"id": None, "added": 0, "replaced": 0, "skipped": 5}
    undone = client.post(f"/api/library/imports/{done['id']}/undo").json()
    assert undone == {"removed": 4, "restored": 0, "kept": []}
    assert monsters(client) == {}
    assert client.post(f"/api/library/imports/{done['id']}/undo").status_code == 404


def test_second_of_a_name_becomes_a_copy(client, content):
    run(client, preview(client, "monsters"))
    assert sorted(monsters(client)) == ["Goblin", "Goblin (2024)", "Wolf"]
    run(client, preview(client, "monsters"), mode="copy")
    assert {"Goblin (Kopie)", "Wolf (Kopie)"} <= set(monsters(client))
    run(client, preview(client, "monsters"), mode="copy")
    assert "Wolf (Kopie 2)" in monsters(client)


def test_replace_keeps_the_dms_side_and_comes_back(client, content):
    mine = client.post("/api/monsters/custom", json={"name": "WOLF", "max_hp": 5, "ac": 10, "notes": "Gehört Mira."}).json()
    page = preview(client, "monsters")
    wolf = next(r for r in page["rows"] if r["name"] == "Wolf")
    done = run(client, page, [{"i": wolf["i"], "mode": "replace"}])
    assert done["replaced"] == 1 and done["added"] == 0
    now = monsters(client)["WOLF"]
    assert now["id"] == mine["id"] and now["max_hp"] == 11
    assert now["notes"].startswith("Importiert") and now["notes"].endswith("Gehört Mira.")
    # Once more: the note does not pile up.
    page = preview(client, "monsters")
    second = run(client, page, [{"i": wolf["i"], "mode": "replace"}])
    assert monsters(client)["WOLF"]["notes"] == now["notes"]
    client.post(f"/api/library/imports/{second['id']}/undo")
    assert client.post(f"/api/library/imports/{done['id']}/undo").json()["restored"] == 1
    assert monsters(client)["WOLF"] == mine


def test_undo_leaves_what_was_changed_since(client, content):
    done = run(client, preview(client, "monsters"), [{"i": 0}, {"i": 2}])
    m = monsters(client)["Wolf"]
    client.put(f"/api/monsters/custom/{m['id']}", json={**m, "max_hp": 99, "verified": True})
    undone = client.post(f"/api/library/imports/{done['id']}/undo").json()
    assert undone == {"removed": 1, "restored": 0, "kept": ["Wolf"]}
    assert monsters(client)["Wolf"]["max_hp"] == 99


def docx(text: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("word/document.xml",
                   '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
                   + "".join(f"<w:p><w:r><w:t>{ln}</w:t></w:r></w:p>" for ln in text.split("\n")) + "</w:body></w:document>")
    return out.getvalue()


@pytest.mark.parametrize("data, filename", [(LURKER, ""), (LURKER.replace("\n", "\n\n"), "lurker.md"), (docx(LURKER), "lurker.docx")])
def test_stat_block_from_text_and_file(client, data, filename):
    page = read(client, data, filename)
    row = page["rows"][0]
    assert page["source"] == "file" and row["name"] == "Bog Lurker" and row["review"] and not row["blocked"]
    run(client, page)
    m = monsters(client)["Bog Lurker"]
    assert (m["ac"], m["max_hp"], m["challenge_rating"], m["verified"], m["source"]) == (13, 45, "2", 0, "import")


def test_incomplete_entry_is_corrected_first(client):
    page = read(client, LURKER.replace("Armor Class 13 (natural armor)\n", ""))
    row = page["rows"][0]
    assert row["blocked"] and "Rüstungsklasse" in row["missing"]
    url = f"/api/library/import/preview/{page['token']}/{row['i']}"
    assert client.post("/api/library/import/run", json={"token": page["token"], "picks": [{"i": 0}]}).status_code == 400
    body = client.get(url).json()
    assert client.put(url, json=body).status_code == 422
    row = client.put(url, json={**body, "ac": 14}).json()
    assert not row["blocked"] and not row["review"]
    run(client, page)
    assert monsters(client)["Bog Lurker"]["ac"] == 14 and monsters(client)["Bog Lurker"]["verified"] == 1


def test_several_files_in_one_preview(client):
    page = read(client, LURKER, "a.txt")
    r = client.post("/api/library/import/read", params={"filename": "b.html", "token": page["token"]}, content=CLASS_PAGE)
    assert [x["name"] for x in r.json()["rows"]] == ["Bog Lurker", "Tide Domain"]


def test_ddb_class_page(client):
    page = read(client, CLASS_PAGE)
    row = page["rows"][0]
    assert (page["source"], row["kind"], row["name"], row["is_2024"], row["rules"]) == ("ddb", "subclasses", "Tide Domain", True, [None, None])
    run(client, page, [{"i": 0, "is_2024": False}])
    sub = client.get("/api/options/subclasses").json()[0]
    assert (sub["parent"], sub["is_2024"], sub["source"], sub["notes"]) == ("Cleric", 0, "dndbeyond", FEAT_NOTE)
    assert sub["data"]["features"][0]["levels"] == [1]
    # The other ruleset is an entry of its own, this one is there.
    rules = read(client, CLASS_PAGE)["rows"][0]["rules"]
    assert rules[0]["id"] == sub["id"] and rules[1] is None


APPENDIX = """<html><head><title>Appendix B: Monsters - Test Adventure - D&D Beyond</title></head><body>
<div class="p-article-content"><h1 id="AppendixB">Appendix B: Monsters</h1><p>About these.</p>
<h2 id="Lurker">Bog Lurker</h2><p>It waits in the reeds.</p>
<div class="stat-block-background"><p class="Stat-Block-Title">Bog Lurker</p>
<p class="Stat-Block-Metadata">Medium monstrosity, unaligned</p>
<p class="Stat-Block-Data"><strong>Armor Class</strong> 13</p><p class="Stat-Block-Data"><strong>Hit Points</strong> 45 (6d8 + 18)</p>
<div class="stat-block-ability-scores"><span class="stat-block-ability-scores-score">16</span></div>
<p class="Stat-Block-Data"><strong>Skills</strong> Stealth +5</p>
<p class="Stat-Block-Heading">Actions</p><p class="Stat-Block-Body"><strong>Bite.</strong> It bites.</p></div>
<h3 id="Lair">Its Pond</h3><p>Deep and <a href="/sources/dnd/test/other#Cold">cold</a>.</p>
<h2 id="Lamp"><a class="magic-item-tooltip" href="#">Reed Lamp</a></h2><p><em>Wondrous item, rare (requires attunement)</em></p><p>It glows.</p>
</div></body></html>"""


def test_monsters_and_items_of_a_book_appendix(client):
    page = read(client, APPENDIX, "appendix.html")
    assert [(r["kind"], r["name"], r["origin"]) for r in page["rows"]] == [
        ("monsters", "Bog Lurker", "Test Adventure"), ("items", "Reed Lamp", "Test Adventure")]
    run(client, page)
    m = monsters(client)["Bog Lurker"]
    assert (m["max_hp"], m["source"], m["verified"], m["notes"]) == (45, "ddb", 1, "Importiert von D&D Beyond (Test Adventure)")
    assert m["stat_block"]["skills"] == "Stealth +5" and m["stat_block"]["actions"] == [{"name": "Bite", "desc": "It bites."}]
    # The text around the block and its subtitle come along; a reference is plain words here.
    assert "waits in the reeds" in m["stat_block"]["description"] and "Its Pond" in m["stat_block"]["description"]
    assert "cold" in m["stat_block"]["description"] and "⟦" not in m["stat_block"]["description"]
    item = client.get("/api/items/custom").json()[0]
    assert (item["rarity"], item["requires_attunement"], item["desc"]) == ("rare", 1, "It glows.")


@pytest.mark.parametrize("data, filename, words", [
    (b"\x00\x01", "bild.png", "Dateiart"), (b"kein zip", "x.docx", "lässt sich nicht lesen"),
    ("Nur ein Satz.".encode(), "", "kein Eintrag"), (b"<html><body>nichts</body></html>", "x.html", "Nichts gefunden")])
def test_unreadable(client, data, filename, words):
    r = client.post("/api/library/import/read", params={"filename": filename}, content=data)
    assert r.status_code == 400 and words in r.json()["detail"]


def test_open5e_search_and_failure(client, monkeypatch):
    async def search(kind, query, srd):
        return [monster("Owlbear")] if query == "owl" else []
    monkeypatch.setattr(open5e, "search_full", search)
    ask = {"source": "open5e", "kinds": ["monsters"], "query": "owl", "srd": False}
    page = client.post("/api/library/import/preview", json=ask).json()
    assert [r["name"] for r in page["rows"]] == ["Owlbear"]

    async def down(kind, query, srd):
        raise library_import.httpx.ConnectError("offline")
    monkeypatch.setattr(open5e, "search_full", down)
    assert client.post("/api/library/import/preview", json=ask).status_code == 502


def test_old_previews_go(client, content):
    first = preview(client, "monsters")
    for _ in range(library_import.KEEP_PREVIEWS):
        preview(client, "monsters")
    assert client.get(f"/api/library/import/preview/{first['token']}").status_code == 410


def test_only_the_last_imports_are_kept(client, content):
    for _ in range(library_import.KEEP_IMPORTS + 2):
        run(client, preview(client, "feats"), mode="copy")
    assert len(client.get("/api/library/imports", params={"limit": 100}).json()) == library_import.KEEP_IMPORTS
    assert json.dumps(client.get("/api/options/feats").json()).count("Kopie") > 0
