"""The interface for the Kampagnenbuch (Etappe 2): sync key, heads/characters/push, pictures."""
from conftest import ADMIN_AUTH, make_character


def _sync_key(client, campaign_id: int) -> str:
    r = client.post(f"/api/admin/campaigns/{campaign_id}/sync-key", auth=ADMIN_AUTH)
    assert r.status_code == 200, r.text
    return r.json()["sync_key"]


def _headers(key: str) -> dict:
    return {"X-Sync-Key": key}


def test_campaign_hides_the_key_hash_but_shows_has_sync_key(client, campaign):
    assert client.get("/api/admin/campaigns", auth=ADMIN_AUTH).json()[0]["has_sync_key"] is False
    _sync_key(client, campaign["id"])
    assert client.get("/api/admin/campaigns", auth=ADMIN_AUTH).json()[0]["has_sync_key"] is True


def test_heads_without_sync_set_up_is_refused(client, campaign):
    r = client.get(f"/api/sync/{campaign['token']}/heads", headers=_headers("irgendwas"))
    assert r.status_code == 403


def test_wrong_sync_key_is_refused(client, campaign):
    _sync_key(client, campaign["id"])
    r = client.get(f"/api/sync/{campaign['token']}/heads", headers=_headers("falsch"))
    assert r.status_code == 401


def test_too_many_wrong_keys_are_throttled(client, campaign):
    _sync_key(client, campaign["id"])
    for _ in range(10):
        client.get(f"/api/sync/{campaign['token']}/heads", headers=_headers("falsch"))
    r = client.get(f"/api/sync/{campaign['token']}/heads", headers=_headers("falsch"))
    assert r.status_code == 429


def test_unknown_campaign_token_is_refused(client, campaign):
    _sync_key(client, campaign["id"])
    r = client.get("/api/sync/unbekannt/heads", headers=_headers("egal"))
    assert r.status_code == 404


def test_revoked_key_no_longer_works(client, campaign):
    key = _sync_key(client, campaign["id"])
    client.delete(f"/api/admin/campaigns/{campaign['id']}/sync-key", auth=ADMIN_AUTH)
    r = client.get(f"/api/sync/{campaign['token']}/heads", headers=_headers(key))
    assert r.status_code == 403


def test_heads_lists_sync_uid_and_rev(client, campaign):
    key = _sync_key(client, campaign["id"])
    char = make_character(client, campaign["token"])
    [head] = client.get(f"/api/sync/{campaign['token']}/heads", headers=_headers(key)).json()
    assert head == {"sync_uid": char["sync_uid"], "name": char["name"], "rev": char["rev"], "status": "draft",
                    "avatar_hash": None, "image_hash": None}


def test_characters_returns_latest_snapshot(client, campaign):
    key = _sync_key(client, campaign["id"])
    char = make_character(client, campaign["token"], stat_block={"level": 2})
    [rev] = client.get(f"/api/sync/{campaign['token']}/characters?uids={char['sync_uid']}",
                       headers=_headers(key)).json()
    assert rev["rev"] == char["rev"]
    assert rev["author"] == "spieler"
    assert rev["snapshot"]["stat_block.level"] == 2


def test_characters_can_fetch_an_older_revision(client, campaign):
    key = _sync_key(client, campaign["id"])
    char = make_character(client, campaign["token"])  # rev 1
    client.put(f"/api/k/{campaign['token']}/characters/{char['id']}", json={"name": "Aria", "max_hp": 30, "ac": 15})
    r = client.get(f"/api/sync/{campaign['token']}/characters?uids={char['sync_uid']}:1", headers=_headers(key))
    assert r.json()[0]["snapshot"]["max_hp"] == char["max_hp"]


def test_characters_skips_unknown_uid(client, campaign):
    key = _sync_key(client, campaign["id"])
    r = client.get(f"/api/sync/{campaign['token']}/characters?uids=unbekannt", headers=_headers(key))
    assert r.json() == []


def test_push_updates_the_character_and_raises_the_version(client, campaign):
    key = _sync_key(client, campaign["id"])
    char = make_character(client, campaign["token"])
    body = {"sync_uid": char["sync_uid"], "base_rev": char["rev"],
           "snapshot": {"name": "Aria", "max_hp": 30, "ac": 17, "initiative_bonus": 2, "current_hp": 30,
                        "temp_hp": 0, "stat_block.level": 2, "play_state.slots_used": {"1": 1}}}
    r = client.post(f"/api/sync/{campaign['token']}/push", json=body, headers=_headers(key))
    assert r.status_code == 200, r.text
    ch = r.json()
    assert ch["ac"] == 17 and ch["rev"] == char["rev"] + 1
    assert ch["stat_block"]["level"] == 2
    assert ch["play_state"]["slots_used"] == {"1": 1}

    stored = client.get(f"/api/k/{campaign['token']}/characters/{char['id']}").json()
    assert stored["ac"] == 17 and stored["rev"] == char["rev"] + 1


def test_push_with_stale_base_rev_is_refused(client, campaign):
    key = _sync_key(client, campaign["id"])
    char = make_character(client, campaign["token"])
    client.put(f"/api/k/{campaign['token']}/characters/{char['id']}", json={"name": "Aria", "max_hp": 30, "ac": 15})
    body = {"sync_uid": char["sync_uid"], "base_rev": char["rev"],  # stale: the player has since saved
           "snapshot": {"name": "Aria", "max_hp": 24, "ac": 15, "initiative_bonus": 2, "current_hp": 24, "temp_hp": 0}}
    r = client.post(f"/api/sync/{campaign['token']}/push", json=body, headers=_headers(key))
    assert r.status_code == 409


def test_image_round_trip(client, campaign):
    key = _sync_key(client, campaign["id"])
    r = client.post(f"/api/sync/{campaign['token']}/image?filename=portrait.png", content=b"hallo",
                    headers=_headers(key))
    assert r.status_code == 200, r.text
    image_hash = r.json()["hash"]
    got = client.get(f"/api/sync/{campaign['token']}/image/{image_hash}", headers=_headers(key))
    assert got.status_code == 200
    assert got.content == b"hallo"


def test_image_fetches_a_players_own_avatar_by_hash(client, campaign):
    key = _sync_key(client, campaign["id"])
    char = make_character(client, campaign["token"])
    client.post(f"/api/k/{campaign['token']}/characters/{char['id']}/avatar?filename=a.png", content=b"portrait")
    [head] = client.get(f"/api/sync/{campaign['token']}/heads", headers=_headers(key)).json()
    got = client.get(f"/api/sync/{campaign['token']}/image/{head['avatar_hash']}", headers=_headers(key))
    assert got.status_code == 200
    assert got.content == b"portrait"


def test_image_not_found(client, campaign):
    key = _sync_key(client, campaign["id"])
    r = client.get(f"/api/sync/{campaign['token']}/image/unbekannt", headers=_headers(key))
    assert r.status_code == 404
