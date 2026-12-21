"""The library as a file: export, and back in through the import window (library_file.py)."""
import base64
import json
import re
from pathlib import Path

import pytest

from app import library_file
from app.db import UPLOAD_DIR, get_conn
from app.translate import store_lines

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


def rows(tables=("custom_monsters", "custom_items", "custom_spells", "char_options")) -> dict:
    """The library as stored, without what is new for every entry; a picture as its content."""
    out = {}
    with get_conn() as conn:
        for table in tables:
            out[table] = []
            for r in conn.execute(f"SELECT * FROM {table} ORDER BY name, id"):
                r = {k: v for k, v in dict(r).items() if k not in ("id", "created_at")}
                if r.get("avatar_path"):
                    r["avatar_path"] = (UPLOAD_DIR / r["avatar_path"].rsplit("/", 1)[-1]).read_bytes()
                out[table].append(r)
    return out


def ids(client) -> dict:
    out = {"monsters": client.get("/api/monsters/custom").json(), "items": client.get("/api/items/custom").json(),
           "spells": client.get("/api/spells/custom").json()}
    for o in client.get("/api/options").json():
        out.setdefault(o["kind"], []).append(o)
    return {k: [e["id"] for e in v] for k, v in out.items()}


def export(client, entries: dict | None = None, **more) -> dict:
    r = client.post("/api/library/file", json={"entries": entries or ids(client), **more})
    assert r.status_code == 200, r.text
    r = client.get(r.json()["url"])
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    return r.json()


def read(client, data, filename: str = "x.json"):
    return client.post("/api/library/import/read", params={"filename": filename}, content=data if isinstance(data, str) else json.dumps(data))


def bring_in(client, data, mode: str = "skip") -> dict:
    page = read(client, data).json()
    r = client.post("/api/library/import/run", json={"token": page["token"], "picks": [{"i": x["i"], "mode": mode} for x in page["rows"]]})
    assert r.status_code == 200, r.text
    return r.json()


def empty() -> None:
    with get_conn() as conn:
        for table in ("custom_monsters", "custom_items", "custom_spells", "char_options", "translations"):
            conn.execute(f"DELETE FROM {table}")


@pytest.fixture
def library(client) -> dict:
    """One or two entries of every kind there is, with everything that is easily lost."""
    m = client.post("/api/monsters/custom", json={
        "name": "Moorlauerer", "max_hp": 45, "ac": 13, "initiative_bonus": 1, "challenge_rating": "2", "creature_type": "monstrosity",
        "notes": "Importiert von Open5e (Sumpfbuch)\n\nGehört Mira.",
        "stat_block": {"abilities": {"str": 16}, "actions": [{"name": "Biss", "desc": "Zeile 1\r\nZeile 2"}], "description": "„Ä“"}}).json()
    client.post(f"/api/monsters/custom/{m['id']}/avatar", params={"filename": "m.png"}, content=PNG)
    client.post("/api/monsters/custom", json={"name": "Eigenes", "max_hp": 1, "ac": 10})
    client.post("/api/items/custom", json={"name": "Schilflampe", "rarity": "rare", "requires_attunement": True, "desc": "It glows.",
                                          "stat_block": {"weapon": {"damage": "1d6"}}})
    client.post("/api/spells/custom", json={"name": "Nebel", "level_int": 0, "ritual": True, "desc": "Fog.\nMore fog.", "material": "reed"})
    for kind, data in (("classes", {"features": [{"name": "Rage", "desc": "Angry.", "levels": [1]}]}), ("subclasses", {"features": []}),
                       ("races", {"traits": [{"name": "Gills", "desc": "Swim."}]}), ("backgrounds", {"benefits": []}), ("feats", {})):
        r = client.post(f"/api/options/{kind}", json={"name": f"Test {kind}", "name_en": f"Test {kind} en", "is_2024": kind == "feats",
                                                     "parent": "Cleric" if kind == "subclasses" else None, "data": data, "desc": "Text."})
        assert r.status_code == 200, r.text
    with get_conn() as conn:
        conn.execute("UPDATE custom_monsters SET source = 'import', verified = 0, stat_block_en = ? WHERE id = ?",
                     (json.dumps({"actions": [{"name": "Bite", "desc": "It bites."}]}), m["id"]))
        store_lines(conn, [("Fog.", "Nebel."), ("Rage", "Kampfrausch"), ("Unused line", "Ungenutzt")], [("It glows.", "Sie leuchtet.")])
    return rows()


def test_nothing_is_lost(client, library):
    data = export(client, name="Sumpf")
    assert (data["format"], data["name"], len(data["images"])) == ("wyrmdesk-bibliothek", "Sumpf", 1)
    assert data["translations"] == {"lines": [["Fog.", "Nebel."], ["Rage", "Kampfrausch"]], "fixed": [["It glows.", "Sie leuchtet."]]}
    empty()
    page = read(client, data).json()
    assert (page["source"], page["label"], page["unreadable"]) == ("library", "Sumpf", [])
    lurker = next(r for r in page["rows"] if r["name"] == "Moorlauerer")
    assert lurker["review"] and lurker["origin"] == "Sumpfbuch"
    assert bring_in(client, data)["added"] == 9
    assert rows() == library
    assert client.get("/api/items/custom").json()[0]["desc_de"] == "Sie leuchtet."
    again = export(client, name="Sumpf")
    assert again == data


def test_only_what_was_chosen(client, library):
    some = {"monsters": ids(client)["monsters"][:1]}
    data = export(client, some, images=False, notes=False)
    assert list(data["entries"]) == ["monsters"] and len(data["entries"]["monsters"]) == 1
    lurker = export(client, notes=False, images=False)
    assert lurker["images"] == {} and "Mira" not in json.dumps(lurker)
    assert next(m for m in lurker["entries"]["monsters"] if m["name"] == "Moorlauerer")["notes"] == "Importiert von Open5e (Sumpfbuch)"


def test_replace_and_undo(client, library):
    data = export(client)
    done = bring_in(client, data, "replace")
    assert (done["added"], done["replaced"]) == (0, 9) and rows() == library  # the notes don't pile up either
    data["entries"]["monsters"] = [{**m, "max_hp": 99} for m in data["entries"]["monsters"]]
    data["images"] = {}
    done = bring_in(client, data, "replace")
    now = rows()["custom_monsters"]
    assert {m["max_hp"] for m in now} == {99} and any(m["avatar_path"] == PNG for m in now)  # keeps its picture
    client.post(f"/api/library/imports/{done['id']}/undo")
    assert rows() == library


def test_written_by_hand(client):
    page = read(client, {"format": "wyrmdesk-bibliothek", "entries": {
        "monsters": [{"name": "Ratte", "max_hp": 1, "ac": 10}, {"name": "Ohne Werte"}], "feats": [{"name": "Flink", "desc": "Schnell."}]}}).json()
    assert [(r["name"], r["blocked"]) for r in page["rows"]] == [("Ohne Werte", True), ("Ratte", False), ("Flink", False)]
    client.post("/api/library/import/run", json={"token": page["token"], "picks": [{"i": 1}, {"i": 2}]})
    assert rows()["custom_monsters"][0]["source"] == "custom"


def test_broken_entries_are_left_out(client):
    page = read(client, {"format": "wyrmdesk-bibliothek", "entries": {
        "monsters": [{"name": "Gut", "max_hp": 1, "ac": 10, "image": "1", "source": "<b>"}, {"name": "Text", "max_hp": "viele", "ac": 1},
                     {"name": "Form", "max_hp": 1, "ac": 1, "stat_block": {"actions": "Biss"}}, 7],
        "drachen": [{"name": "Unbekannt"}]}, "images": {"1": {"type": "svg", "data": "PHN2Zz4="}}, "translations": [1]}).json()
    assert [r["name"] for r in page["rows"]] == ["Gut"]
    assert page["unreadable"] == ["Text", "Form", "monsters", "Unbekannt"]
    client.post("/api/library/import/run", json={"token": page["token"], "picks": [{"i": 0}]})
    good = rows()["custom_monsters"][0]
    assert good["avatar_path"] is None and good["source"] == "custom"


@pytest.mark.parametrize("data, words", [
    ("{kaputt", "beschädigt"), ({"format": "wyrmdesk-kampagne"}, "keine Bibliotheksdatei"), ("[]", "keine Bibliotheksdatei"),
    ({"format": "wyrmdesk-bibliothek", "format_version": 2, "wyrmdesk": "9.0", "entries": {}}, "9.0"),
    ({"format": "wyrmdesk-bibliothek", "entries": {}}, "kein lesbarer Eintrag")])
def test_other_files(client, data, words):
    r = read(client, data)
    assert r.status_code == 400 and words in r.json()["detail"]


def test_too_big(client, monkeypatch):
    monkeypatch.setattr(library_file, "MAX_FILE", 10)
    assert read(client, "{" + " " * 20).status_code == 413


def test_a_failed_import_leaves_no_picture(client, library, monkeypatch):
    data = export(client)
    empty()
    before = set(UPLOAD_DIR.iterdir())
    page = read(client, data).json()
    from app import library_import
    monkeypatch.setattr(library_import, "_keys", lambda kind, body, is_2024: 1 / 0 if kind == "feats" else set())
    with pytest.raises(ZeroDivisionError):
        client.post("/api/library/import/run", json={"token": page["token"], "picks": [{"i": r["i"]} for r in page["rows"]]})
    assert set(UPLOAD_DIR.iterdir()) == before and rows()["custom_monsters"] == []


def test_export_needs_a_choice(client):
    assert client.post("/api/library/file", json={"entries": {"monsters": []}}).status_code == 400
    assert client.post("/api/library/file", json={"entries": {"drachen": [1]}}).status_code == 404
    assert client.get("/api/library/file/weg").status_code == 410


def test_example_in_the_readme(client):
    readme = Path(__file__).resolve().parents[3] / "LIESMICH.md"
    example = re.search(r'```json\n(\{\n  "format": "wyrmdesk-bibliothek".*?)```', readme.read_text(encoding="utf-8"), re.S).group(1)
    page = read(client, example).json()
    assert [(r["name"], r["missing"]) for r in page["rows"]] == [("Moorlauerer", []), ("Schilflampe", []), ("Sumpfläufer", [])]
    assert page["unreadable"] == [] and bring_in(client, example)["added"] == 3
