"""Campaigns and characters: the sheet (with its version check) and the play state, kept apart."""
import base64
import io
import zipfile

from conftest import make_character

from app.db import UPLOAD_DIR


# ---------- campaigns ----------

def test_new_campaign_has_intro_chapter(client, campaign):
    index = client.get(f"/api/campaigns/{campaign['id']}/index").json()
    entries = index["entries"] if isinstance(index, dict) and "entries" in index else index
    assert any(e.get("type") == "location" for e in entries), index


def test_last_campaign_cannot_be_deleted(client, campaign):
    r = client.delete(f"/api/campaigns/{campaign['id']}")
    assert r.status_code == 400


def test_delete_campaign_takes_its_characters_and_encounters(client, campaign):
    other = client.post("/api/campaigns", json={"name": "Zweite", "calendar": {"type": "none"}}).json()
    make_character(client, other["id"])
    enc = client.post("/tracker/api/encounters", json={"campaign_id": other["id"], "name": "Kampf"}).json()

    assert client.delete(f"/api/campaigns/{other['id']}").status_code == 200

    assert client.get(f"/api/characters?campaign_id={other['id']}").json() == []
    assert client.get(f"/tracker/api/encounters/{enc['id']}").status_code == 404
    assert [c["id"] for c in client.get("/api/campaigns").json()["campaigns"]] == [campaign["id"]]


# ---------- the sheet ----------

def test_create_character_starts_at_full_hp_with_notes_entry(client, campaign):
    char = make_character(client, campaign["id"], max_hp=30)
    assert char["current_hp"] == 30
    assert char["entry_id"] is not None
    assert char["updated_at"]


def test_save_with_stale_version_is_refused(client, campaign):
    char = make_character(client, campaign["id"])
    body = {"campaign_id": campaign["id"], "name": "Aria", "max_hp": 24, "ac": 16,
            "updated_at": char["updated_at"]}
    first = client.put(f"/api/characters/{char['id']}", json=body)
    assert first.status_code == 200
    assert first.json()["ac"] == 16

    # A second device still holds the old version.
    second = client.put(f"/api/characters/{char['id']}", json={**body, "ac": 17})
    assert second.status_code == 409
    assert client.get(f"/api/characters/{char['id']}").json()["ac"] == 16


def test_lower_maximum_caps_current_hp(client, campaign):
    char = make_character(client, campaign["id"], max_hp=30)
    r = client.put(f"/api/characters/{char['id']}", json={"campaign_id": campaign["id"], "name": "Aria",
                                                          "max_hp": 20, "ac": 15})
    assert r.json()["current_hp"] == 20


def test_level_up_raises_current_hp(client, campaign):
    char = make_character(client, campaign["id"], max_hp=20)
    client.post(f"/api/characters/{char['id']}/hp", json={"damage": 5})
    r = client.put(f"/api/characters/{char['id']}", json={"campaign_id": campaign["id"], "name": "Aria",
                                                          "max_hp": 27, "ac": 15, "hp_gain": 7})
    assert r.json()["current_hp"] == 22


def test_rename_renames_notes_entry(client, campaign):
    char = make_character(client, campaign["id"])
    client.put(f"/api/characters/{char['id']}", json={"campaign_id": campaign["id"], "name": "Aria die Kühne",
                                                      "max_hp": 24, "ac": 15})
    assert client.get(f"/api/entries/{char['entry_id']}").json()["name"] == "Aria die Kühne"


def test_sheet_save_keeps_play_state(client, campaign):
    """Saving the sheet never overwrites HP or play state (they change during play, apart from it)."""
    char = make_character(client, campaign["id"], max_hp=24)
    client.post(f"/api/characters/{char['id']}/hp", json={"damage": 10})
    client.put(f"/api/characters/{char['id']}/play-state", json={"play_state": {"slots_used": {"1": 2}}})
    fresh = client.get(f"/api/characters/{char['id']}").json()

    r = client.put(f"/api/characters/{char['id']}", json={"campaign_id": campaign["id"], "name": "Aria",
                                                          "max_hp": 24, "ac": 18, "updated_at": fresh["updated_at"]})
    assert r.status_code == 200
    saved = r.json()
    assert saved["current_hp"] == 14
    assert saved["play_state"] == {"slots_used": {"1": 2}}


# ---------- HP and play state ----------

def test_damage_takes_temporary_hp_first(client, campaign):
    char = make_character(client, campaign["id"], max_hp=24)
    client.post(f"/api/characters/{char['id']}/hp", json={"temp_hp": 5})
    r = client.post(f"/api/characters/{char['id']}/hp", json={"damage": 8})
    assert (r.json()["current_hp"], r.json()["temp_hp"]) == (21, 0)


def test_hp_stay_between_zero_and_maximum(client, campaign):
    char = make_character(client, campaign["id"], max_hp=24)
    assert client.post(f"/api/characters/{char['id']}/hp", json={"damage": 100}).json()["current_hp"] == 0
    assert client.post(f"/api/characters/{char['id']}/hp", json={"heal": 100}).json()["current_hp"] == 24


def test_hp_from_tracker_applies_only_the_difference(client, campaign):
    """The tracker sends from_hp; a player's change in between is kept."""
    char = make_character(client, campaign["id"], max_hp=30)
    client.post(f"/api/characters/{char['id']}/hp", json={"damage": 5})  # player: 25
    r = client.put(f"/api/characters/{char['id']}/hp", json={"current_hp": 27, "from_hp": 30})  # tracker: -3
    assert r.json()["current_hp"] == 22


def test_play_state_conflict_is_refused(client, public, campaign):
    char = make_character(client, campaign["id"])
    url = f"/api/player/characters/{char['id']}/play-state"
    assert public.put(url, json={"play_state": {"ki": 1}, "base": {}}).status_code == 200
    # A second device started from the empty state.
    r = public.put(url, json={"play_state": {"ki": 2}, "base": {}})
    assert r.status_code == 409
    assert client.get(f"/api/characters/{char['id']}").json()["play_state"] == {"ki": 1}


def test_play_state_may_only_change_live_sheet_keys(client, public, campaign):
    char = make_character(client, campaign["id"], stat_block={"level": 3})
    r = public.put(f"/api/player/characters/{char['id']}/play-state",
                   json={"play_state": {}, "sheet": {"coins": {"gp": 5}, "level": 20}})
    sheet = r.json()["stat_block"]
    assert sheet["coins"] == {"gp": 5}
    assert sheet["level"] == 3


def test_long_rest_restores_hp_and_slots(client, campaign):
    char = make_character(client, campaign["id"], max_hp=24, stat_block={"level": 4})
    client.post(f"/api/characters/{char['id']}/hp", json={"damage": 20, })
    client.put(f"/api/characters/{char['id']}/play-state",
               json={"play_state": {"slots_used": {"1": 3}, "hd_used": 3, "rations": 2}})
    r = client.post(f"/api/characters/{char['id']}/rest?kind=long&ration=1").json()
    assert r["current_hp"] == 24
    assert r["play_state"]["slots_used"] == {}
    assert r["play_state"]["hd_used"] == 1
    assert r["play_state"]["rations"] == 1


def test_short_rest_keeps_hp(client, campaign):
    char = make_character(client, campaign["id"], max_hp=24)
    client.post(f"/api/characters/{char['id']}/hp", json={"damage": 4})
    client.put(f"/api/characters/{char['id']}/play-state",
               json={"play_state": {"res_used": {"short:ki": 2, "long:rage": 1}, "pact_used": 1}})
    r = client.post(f"/api/characters/{char['id']}/rest?kind=short").json()
    assert r["current_hp"] == 20
    assert r["play_state"]["res_used"] == {"long:rage": 1}
    assert r["play_state"]["pact_used"] == 0


# ---------- import from the Charaktererstellung ----------

EXPORT = [{"name": "Brom", "max_hp": 12, "ac": 16, "initiative_bonus": 0,
           "stat_block": {"level": 1}, "play_state": {"inventory": [{"name": "Seil"}]}}]


def test_import_creates_character_with_starting_gear(client, campaign):
    r = client.post(f"/api/characters/import?campaign_id={campaign['id']}", json=EXPORT)
    assert r.status_code == 200, r.text
    assert r.json()["imported"] == 1
    [brom] = client.get(f"/api/characters?campaign_id={campaign['id']}").json()
    assert brom["name"] == "Brom"
    assert brom["play_state"]["inventory"][0]["name"] == "Seil"


def test_import_carries_sync_uid(client, campaign):
    export = [{**EXPORT[0], "sync_uid": "11111111-1111-1111-1111-111111111111"}]
    client.post(f"/api/characters/import?campaign_id={campaign['id']}", json=export)
    [brom] = client.get(f"/api/characters?campaign_id={campaign['id']}").json()
    assert brom["sync_uid"] == "11111111-1111-1111-1111-111111111111"


def test_created_character_gets_its_own_sync_uid(client, campaign):
    aria = make_character(client, campaign["id"])
    brom = make_character(client, campaign["id"], name="Brom")
    assert aria["sync_uid"] and brom["sync_uid"]
    assert aria["sync_uid"] != brom["sync_uid"]


def test_import_again_skips_by_default(client, campaign):
    url = f"/api/characters/import?campaign_id={campaign['id']}"
    client.post(url, json=EXPORT)
    r = client.post(url, json=EXPORT).json()
    assert (r["imported"], r["skipped"]) == (0, 1)


def test_import_replace_keeps_play(client, campaign):
    url = f"/api/characters/import?campaign_id={campaign['id']}"
    client.post(url, json=EXPORT)
    [brom] = client.get(f"/api/characters?campaign_id={campaign['id']}").json()
    client.post(f"/api/characters/{brom['id']}/hp", json={"damage": 5})

    newer = [{**EXPORT[0], "max_hp": 20, "stat_block": {"level": 2}}]
    r = client.post(url, json={"characters": newer, "on_conflict": {"Brom": "replace"}}).json()
    assert r["replaced"] == 1
    brom = client.get(f"/api/characters/{brom['id']}").json()
    assert brom["max_hp"] == 20
    assert brom["stat_block"]["level"] == 2
    assert brom["current_hp"] == 7


def test_import_copy_gets_free_name(client, campaign):
    url = f"/api/characters/import?campaign_id={campaign['id']}"
    client.post(url, json=EXPORT)
    client.post(url, json={"characters": EXPORT, "on_conflict": {"Brom": "copy"}})
    names = sorted(c["name"] for c in client.get(f"/api/characters?campaign_id={campaign['id']}").json())
    assert names == ["Brom", "Brom (2)"]


def test_import_into_missing_campaign(client, campaign):
    assert client.post("/api/characters/import?campaign_id=999", json=EXPORT).status_code == 404


# ---------- large picture of the "Beschreibung" register ----------

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


def test_import_takes_large_picture(client, campaign):
    export = [{**EXPORT[0], "image_name": "gross.png", "image_data": base64.b64encode(PNG).decode("ascii")}]
    client.post(f"/api/characters/import?campaign_id={campaign['id']}", json=export)
    [brom] = client.get(f"/api/characters?campaign_id={campaign['id']}").json()
    assert brom["image_path"].startswith("/uploads/") and brom["image_path"].endswith(".png")
    assert (UPLOAD_DIR / brom["image_path"].rsplit("/", 1)[-1]).read_bytes() == PNG


def test_import_replace_keeps_own_large_picture(client, campaign):
    url = f"/api/characters/import?campaign_id={campaign['id']}"
    client.post(url, json=EXPORT)
    [brom] = client.get(f"/api/characters?campaign_id={campaign['id']}").json()
    mine = client.post(f"/api/characters/{brom['id']}/image?filename=mein.png", content=PNG).json()["image_path"]
    newer = [{**EXPORT[0], "image_name": "anders.png", "image_data": base64.b64encode(PNG).decode("ascii")}]
    client.post(url, json={"characters": newer, "on_conflict": {"Brom": "replace"}})
    assert client.get(f"/api/characters/{brom['id']}").json()["image_path"] == mine


def test_large_picture_upload_limit_and_removal(client, public, campaign):
    char = make_character(client, campaign["id"])
    big = PNG + b"0" * (3 * 1024 * 1024)
    assert client.post(f"/api/characters/{char['id']}/image?filename=x.png", content=big).status_code == 413
    assert public.post(f"/api/player/characters/{char['id']}/image?filename=x.svg", content=PNG).status_code == 400
    r = public.post(f"/api/player/characters/{char['id']}/image?filename=x.png", content=PNG)
    assert r.status_code == 200 and r.json()["image_path"]
    assert public.delete(f"/api/player/characters/{char['id']}/image").json()["image_path"] is None


def test_large_picture_on_beamer(client, public, campaign):
    char = make_character(client, campaign["id"])
    path = client.post(f"/api/characters/{char['id']}/image?filename=x.png", content=PNG).json()["image_path"]
    r = client.post("/api/display", json={"title": char["name"], "image": path})
    assert r.status_code == 200 and r.json()["image"] == path
    # The beamer's port serves the picture.
    assert public.get(path).content == PNG


def test_campaign_file_carries_large_picture(client, campaign):
    char = make_character(client, campaign["id"])
    client.post(f"/api/characters/{char['id']}/image?filename=x.png", content=PNG)
    tpl = client.post(f"/api/campaigns/{campaign['id']}/templates", json={"name": "Mit Bild"}).json()
    data = client.get(f"/api/templates/{tpl['id']}/export?with_characters=true").content
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert any(n.startswith("dateien/uploads/") and n.endswith(".png") for n in z.namelist())
    imported = client.post("/api/templates/import", content=data).json()
    new = client.post(f"/api/templates/{imported['id']}/campaigns", json={"name": "Neu", "with_characters": True}).json()
    [copy] = client.get(f"/api/characters?campaign_id={new['id']}").json()
    assert copy["image_path"] and (UPLOAD_DIR / copy["image_path"].rsplit("/", 1)[-1]).read_bytes() == PNG
