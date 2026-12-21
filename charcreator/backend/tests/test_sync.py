"""Character sync groundwork (Etappe 1): sync_uid, version counting on every save."""
from conftest import make_character

from app.sync import character_snapshot


def test_snapshot_splits_stat_block_and_play_state_per_key():
    ch = {"name": "Aria", "max_hp": 24, "ac": 15, "initiative_bonus": 2, "current_hp": 20, "temp_hp": 3,
         "avatar_path": None, "image_path": None,
         "stat_block": {"level": 4}, "play_state": {"slots_used": {"1": 2}}}
    snap = character_snapshot(ch)
    assert snap["stat_block.level"] == 4
    assert snap["play_state.slots_used"] == {"1": 2}
    assert snap["avatar_hash"] is None


def test_create_character_gets_a_sync_uid(client, campaign):
    char = make_character(client, campaign["token"])
    assert char["sync_uid"]
    assert char["rev"] == 1


def test_sheet_save_raises_the_version(client, campaign):
    char = make_character(client, campaign["token"])
    r = client.put(f"/api/k/{campaign['token']}/characters/{char['id']}",
                   json={"name": "Aria", "max_hp": 30, "ac": 16})
    assert r.status_code == 200, r.text
    assert r.json()["rev"] == char["rev"] + 1
    assert r.json()["sync_uid"] == char["sync_uid"]


def test_play_state_save_raises_the_version(client, campaign):
    char = make_character(client, campaign["token"])
    r = client.put(f"/api/k/{campaign['token']}/characters/{char['id']}/play-state",
                   json={"play_state": {"slots_used": {"1": 1}}})
    assert r.status_code == 200, r.text
    assert r.json()["rev"] == char["rev"] + 1


def test_hp_change_raises_the_version(client, campaign):
    char = make_character(client, campaign["token"])
    r = client.post(f"/api/k/{campaign['token']}/characters/{char['id']}/hp", json={"damage": 5})
    assert r.status_code == 200, r.text
    assert r.json()["rev"] == char["rev"] + 1


def test_export_carries_sync_uid(client, campaign):
    char = make_character(client, campaign["token"])
    r = client.get(f"/api/k/{campaign['token']}/characters/{char['id']}/export")
    assert r.status_code == 200, r.text
    assert r.json()[0]["sync_uid"] == char["sync_uid"]


def test_every_character_has_its_own_sync_uid(client, campaign):
    first = make_character(client, campaign["token"], name="Aria")
    second = make_character(client, campaign["token"], name="Brom")
    assert first["sync_uid"] != second["sync_uid"]
