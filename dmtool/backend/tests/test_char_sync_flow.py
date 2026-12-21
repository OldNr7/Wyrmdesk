"""The sync Ablauf (char_sync_flow.py) against the real Charaktererstellung app, in the same process -
its own TestClient stands in for the network (sync_client.set_transport), so there is no real socket and
no subprocess. Both apps are a package named "app"; charcreator's is loaded under its own name
("charcreator_app") via importlib so it doesn't collide with dmtool's "app", already in sys.modules by the
time this module is imported (see conftest.py).
"""
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from conftest import make_character

from app import sync_client
from app.db import get_conn
from app.sync_client import SyncError

CHARCREATOR_APP_DIR = Path(__file__).resolve().parents[3] / "charcreator" / "backend" / "app"
BASE_URL = "http://charcreator.test"
ADMIN_AUTH = ("", "test")


def _load_charcreator_app():
    if "charcreator_app" in sys.modules:
        return sys.modules["charcreator_app"]
    data = Path(tempfile.mkdtemp(prefix="wyrmdesk-charcreator-sync-tests-"))
    # charcreator's db.py/admin.py read these at import time, like dmtool's own conftest does for dmtool.
    previous = os.environ.get("DB_PATH")
    os.environ["DB_PATH"] = str(data / "charcreator.db")
    os.environ["ADMIN_PASSWORD"] = "test"
    os.environ.setdefault("UI_LANG", "de")
    spec = importlib.util.spec_from_file_location(
        "charcreator_app", CHARCREATOR_APP_DIR / "__init__.py",
        submodule_search_locations=[str(CHARCREATOR_APP_DIR)],
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["charcreator_app"] = module
    spec.loader.exec_module(module)
    importlib.import_module("charcreator_app.main")
    if previous is not None:
        os.environ["DB_PATH"] = previous
    return module


charcreator_app = _load_charcreator_app()
charcreator_db = importlib.import_module("charcreator_app.db")
charcreator_main = importlib.import_module("charcreator_app.main")


def _reset_charcreator_db() -> None:
    for suffix in ("", "-wal", "-shm"):
        Path(f"{charcreator_db.DB_PATH}{suffix}").unlink(missing_ok=True)
    charcreator_db.init_db()


def _forward(remote: TestClient, method: str, url: str, headers: dict, body) -> tuple[int, bytes]:
    assert url.startswith(BASE_URL)
    resp = remote.request(method, url[len(BASE_URL):], headers=headers, content=body)
    return resp.status_code, resp.content


@pytest.fixture
def remote(client):
    """The Charaktererstellung, same process, own database - client resets dmtool's at the same time."""
    _reset_charcreator_db()
    with TestClient(charcreator_main.app) as c:
        sync_client.set_transport(lambda method, url, headers, body: _forward(c, method, url, headers, body))
        yield c
        sync_client.set_transport(None)


def _link_campaign(client, campaign_id: int, remote: TestClient) -> str:
    """A fresh campaign+sync key there, wired into this dmtool campaign's settings. Returns its token."""
    rc = remote.post("/api/admin/campaigns", json={"name": "Remote"}, auth=ADMIN_AUTH).json()
    key = remote.post(f"/api/admin/campaigns/{rc['id']}/sync-key", auth=ADMIN_AUTH).json()["sync_key"]
    r = client.patch(f"/api/campaigns/{campaign_id}",
                     json={"sync_url": BASE_URL, "sync_campaign_token": rc["token"], "sync_key": key})
    assert r.status_code == 200, r.text
    return rc["token"]


def _remote_character(remote: TestClient, token: str, name: str = "Aria", **extra) -> dict:
    # initiative_bonus matches conftest.make_character's default: a baseline sync should start from two
    # sides that already agree, not report a conflict on a field this helper forgot to set.
    body = {"name": name, "max_hp": 24, "ac": 15, "initiative_bonus": 2, **extra}
    r = remote.post(f"/api/k/{token}/characters", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _link_character(char_id: int, sync_uid: str) -> None:
    """Makes a dmtool character and a Charaktererstellung one the same synced identity (skips the import
    dance - the sync flow doesn't care how the link came to be, only tests for it do)."""
    with get_conn() as conn:
        conn.execute("UPDATE characters SET sync_uid = ? WHERE id = ?", (sync_uid, char_id))


# ---------- round trip ----------

def test_sync_pulls_a_remote_change(client, campaign, remote):
    char = make_character(client, campaign["id"], max_hp=24, ac=15)
    token = _link_campaign(client, campaign["id"], remote)
    rchar = _remote_character(remote, token, name=char["name"], max_hp=24, ac=15)
    _link_character(char["id"], rchar["sync_uid"])
    assert client.post(f"/api/campaigns/{campaign['id']}/sync").status_code == 200  # establishes the baseline

    remote.put(f"/api/k/{token}/characters/{rchar['id']}",
              json={"name": char["name"], "max_hp": 24, "ac": 18, "updated_at": rchar["updated_at"]})

    r = client.post(f"/api/campaigns/{campaign['id']}/sync")
    assert r.status_code == 200, r.text
    assert r.json()["new_conflicts"] == []
    assert client.get(f"/api/characters/{char['id']}").json()["ac"] == 18


def test_sync_pushes_a_local_change(client, campaign, remote):
    char = make_character(client, campaign["id"], max_hp=24, ac=15)
    token = _link_campaign(client, campaign["id"], remote)
    rchar = _remote_character(remote, token, name=char["name"], max_hp=24, ac=15)
    _link_character(char["id"], rchar["sync_uid"])
    assert client.post(f"/api/campaigns/{campaign['id']}/sync").status_code == 200

    client.put(f"/api/characters/{char['id']}", json={"campaign_id": campaign["id"], "name": char["name"],
                                                       "max_hp": 24, "ac": 19})

    r = client.post(f"/api/campaigns/{campaign['id']}/sync")
    assert r.status_code == 200, r.text
    assert r.json()["new_conflicts"] == []
    pushed = remote.get(f"/api/k/{token}/characters/{rchar['id']}").json()
    assert pushed["ac"] == 19
    assert pushed["rev"] == rchar["rev"] + 1


# ---------- three-way merge ----------

def test_sync_merges_different_fields_without_conflict(client, campaign, remote):
    char = make_character(client, campaign["id"], max_hp=24, ac=15)
    token = _link_campaign(client, campaign["id"], remote)
    rchar = _remote_character(remote, token, name=char["name"], max_hp=24, ac=15)
    _link_character(char["id"], rchar["sync_uid"])
    assert client.post(f"/api/campaigns/{campaign['id']}/sync").status_code == 200

    client.put(f"/api/characters/{char['id']}", json={"campaign_id": campaign["id"], "name": char["name"],
                                                       "max_hp": 30, "ac": 15})
    remote.put(f"/api/k/{token}/characters/{rchar['id']}",
              json={"name": char["name"], "max_hp": 24, "ac": 20, "updated_at": rchar["updated_at"]})

    r = client.post(f"/api/campaigns/{campaign['id']}/sync")
    assert r.status_code == 200, r.text
    assert r.json()["new_conflicts"] == []
    local = client.get(f"/api/characters/{char['id']}").json()
    assert (local["max_hp"], local["ac"]) == (30, 20)
    pushed = remote.get(f"/api/k/{token}/characters/{rchar['id']}").json()
    assert (pushed["max_hp"], pushed["ac"]) == (30, 20)


def test_sync_conflict_is_parked_for_the_dm(client, campaign, remote):
    char = make_character(client, campaign["id"], max_hp=24, ac=15)
    token = _link_campaign(client, campaign["id"], remote)
    rchar = _remote_character(remote, token, name=char["name"], max_hp=24, ac=15)
    _link_character(char["id"], rchar["sync_uid"])
    assert client.post(f"/api/campaigns/{campaign['id']}/sync").status_code == 200

    client.put(f"/api/characters/{char['id']}", json={"campaign_id": campaign["id"], "name": char["name"],
                                                       "max_hp": 30, "ac": 19})
    remote.put(f"/api/k/{token}/characters/{rchar['id']}",
              json={"name": char["name"], "max_hp": 24, "ac": 20, "updated_at": rchar["updated_at"]})

    r = client.post(f"/api/campaigns/{campaign['id']}/sync")
    assert r.status_code == 200, r.text
    assert r.json()["new_conflicts"] == [char["name"]]

    local = client.get(f"/api/characters/{char['id']}").json()
    assert local["ac"] == 19  # the disputed field: kept as is here, not decided yet
    assert local["max_hp"] == 30  # the undisputed field: applied right away
    assert remote.get(f"/api/k/{token}/characters/{rchar['id']}").json()["ac"] == 20  # untouched there too

    index = client.get(f"/api/campaigns/{campaign['id']}/index").json()["campaign"]
    assert index["sync_last_conflicts"] == [char["name"]]

    # Left alone on the next sync - no flip-flopping while the dialog is open.
    r = client.post(f"/api/campaigns/{campaign['id']}/sync")
    assert r.json()["new_conflicts"] == []
    assert client.get(f"/api/characters/{char['id']}").json()["ac"] == 19


def test_sync_resolve_local_pushes_the_dms_value(client, campaign, remote):
    char = make_character(client, campaign["id"], max_hp=24, ac=15)
    token = _link_campaign(client, campaign["id"], remote)
    rchar = _remote_character(remote, token, name=char["name"], max_hp=24, ac=15)
    _link_character(char["id"], rchar["sync_uid"])
    assert client.post(f"/api/campaigns/{campaign['id']}/sync").status_code == 200

    client.put(f"/api/characters/{char['id']}", json={"campaign_id": campaign["id"], "name": char["name"],
                                                       "max_hp": 24, "ac": 19})
    remote.put(f"/api/k/{token}/characters/{rchar['id']}",
              json={"name": char["name"], "max_hp": 24, "ac": 20, "updated_at": rchar["updated_at"]})
    client.post(f"/api/campaigns/{campaign['id']}/sync")

    r = client.post(f"/api/characters/{char['id']}/sync-resolve", json={"choices": {"ac": "local"}})
    assert r.status_code == 200, r.text

    assert client.get(f"/api/characters/{char['id']}").json()["ac"] == 19
    assert remote.get(f"/api/k/{token}/characters/{rchar['id']}").json()["ac"] == 19
    index = client.get(f"/api/campaigns/{campaign['id']}/index").json()["campaign"]
    assert index["sync_last_conflicts"] is None or index["sync_last_conflicts"] == []

    # The sync no longer skips it (the conflict is gone) and has nothing left to do.
    r = client.post(f"/api/campaigns/{campaign['id']}/sync")
    assert r.json()["new_conflicts"] == []


def test_sync_resolve_remote_pushes_the_players_value(client, campaign, remote):
    char = make_character(client, campaign["id"], max_hp=24, ac=15)
    token = _link_campaign(client, campaign["id"], remote)
    rchar = _remote_character(remote, token, name=char["name"], max_hp=24, ac=15)
    _link_character(char["id"], rchar["sync_uid"])
    assert client.post(f"/api/campaigns/{campaign['id']}/sync").status_code == 200

    client.put(f"/api/characters/{char['id']}", json={"campaign_id": campaign["id"], "name": char["name"],
                                                       "max_hp": 24, "ac": 19})
    remote.put(f"/api/k/{token}/characters/{rchar['id']}",
              json={"name": char["name"], "max_hp": 24, "ac": 20, "updated_at": rchar["updated_at"]})
    client.post(f"/api/campaigns/{campaign['id']}/sync")

    r = client.post(f"/api/characters/{char['id']}/sync-resolve", json={"choices": {"ac": "remote"}})
    assert r.status_code == 200, r.text
    assert client.get(f"/api/characters/{char['id']}").json()["ac"] == 20
    assert remote.get(f"/api/k/{token}/characters/{rchar['id']}").json()["ac"] == 20


def test_sync_resolve_without_a_pending_conflict_is_refused(client, campaign):
    char = make_character(client, campaign["id"])
    r = client.post(f"/api/characters/{char['id']}/sync-resolve", json={"choices": {}})
    assert r.status_code == 400


def test_sync_resolve_missing_a_choice_is_refused(client, campaign, remote):
    char = make_character(client, campaign["id"], max_hp=24, ac=15)
    token = _link_campaign(client, campaign["id"], remote)
    rchar = _remote_character(remote, token, name=char["name"], max_hp=24, ac=15)
    _link_character(char["id"], rchar["sync_uid"])
    assert client.post(f"/api/campaigns/{campaign['id']}/sync").status_code == 200
    client.put(f"/api/characters/{char['id']}", json={"campaign_id": campaign["id"], "name": char["name"],
                                                       "max_hp": 24, "ac": 19})
    remote.put(f"/api/k/{token}/characters/{rchar['id']}",
              json={"name": char["name"], "max_hp": 24, "ac": 20, "updated_at": rchar["updated_at"]})
    client.post(f"/api/campaigns/{campaign['id']}/sync")

    r = client.post(f"/api/characters/{char['id']}/sync-resolve", json={"choices": {}})
    assert r.status_code == 400
    assert client.get(f"/api/characters/{char['id']}").json()["ac"] == 19  # untouched by the refused attempt


# ---------- 409: pushed again there while this ran ----------

def test_push_retries_after_a_409(client, campaign, remote):
    char = make_character(client, campaign["id"], max_hp=24, ac=15)
    token = _link_campaign(client, campaign["id"], remote)
    rchar = _remote_character(remote, token, name=char["name"], max_hp=24, ac=15)
    _link_character(char["id"], rchar["sync_uid"])
    assert client.post(f"/api/campaigns/{campaign['id']}/sync").status_code == 200

    client.put(f"/api/characters/{char['id']}", json={"campaign_id": campaign["id"], "name": char["name"],
                                                       "max_hp": 24, "ac": 19})

    # A race: between this sync reading "nothing changed there" and its push, a player saves there too.
    raced = {"done": False}
    base_transport = sync_client._transport

    def racy_transport(method, url, headers, body):
        if method == "POST" and url.endswith("/push") and not raced["done"]:
            raced["done"] = True
            fresh = remote.get(f"/api/k/{token}/characters/{rchar['id']}").json()
            remote.put(f"/api/k/{token}/characters/{rchar['id']}",
                      json={"name": char["name"], "max_hp": 30, "ac": 15, "updated_at": fresh["updated_at"]})
        return base_transport(method, url, headers, body)

    sync_client.set_transport(racy_transport)
    r = client.post(f"/api/campaigns/{campaign['id']}/sync")
    assert r.status_code == 200, r.text
    assert raced["done"]
    assert r.json()["new_conflicts"] == []  # different fields (ac here, max_hp there): merges cleanly

    local = client.get(f"/api/characters/{char['id']}").json()
    assert (local["max_hp"], local["ac"]) == (30, 19)
    pushed = remote.get(f"/api/k/{token}/characters/{rchar['id']}").json()
    assert (pushed["max_hp"], pushed["ac"]) == (30, 19)


# ---------- not reachable ----------

def test_sync_unreachable_blocks_nothing(client, campaign, remote):
    char = make_character(client, campaign["id"])
    token = _link_campaign(client, campaign["id"], remote)
    rchar = _remote_character(remote, token, name=char["name"])
    _link_character(char["id"], rchar["sync_uid"])

    def unreachable(method, url, headers, body):
        raise SyncError(None, "connection refused")

    sync_client.set_transport(unreachable)
    r = client.post(f"/api/campaigns/{campaign['id']}/sync")
    assert r.status_code == 200, r.text
    assert "error" in r.json()

    index = client.get(f"/api/campaigns/{campaign['id']}/index").json()
    assert index["campaign"]["sync_last_error"]
    # Nothing crashed and the character is untouched; the next sync (with a working transport) picks it up.
    assert client.get(f"/api/characters/{char['id']}").json()["ac"] == char["ac"]


# ---------- new finished characters ----------

def test_sync_imports_a_new_finished_character(client, campaign, remote):
    token = _link_campaign(client, campaign["id"], remote)
    rchar = _remote_character(remote, token, name="Brom", max_hp=12, ac=16)
    remote.put(f"/api/k/{token}/characters/{rchar['id']}/status", json={"status": "fertig"})

    r = client.post(f"/api/campaigns/{campaign['id']}/sync")
    assert r.status_code == 200, r.text
    assert r.json()["imported"] == 1

    [brom] = client.get(f"/api/characters?campaign_id={campaign['id']}").json()
    assert brom["name"] == "Brom" and brom["max_hp"] == 12 and brom["ac"] == 16
    assert brom["sync_uid"] == rchar["sync_uid"]


def test_sync_does_not_import_a_draft(client, campaign, remote):
    token = _link_campaign(client, campaign["id"], remote)
    _remote_character(remote, token, name="Entwurf")

    r = client.post(f"/api/campaigns/{campaign['id']}/sync")
    assert r.status_code == 200, r.text
    assert r.json()["imported"] == 0
    assert client.get(f"/api/characters?campaign_id={campaign['id']}").json() == []


# ---------- nothing the DM edits meanwhile gets lost ----------

def _linked(client, campaign, remote):
    """A character that both sides agree on, plus save helpers for either side."""
    char = make_character(client, campaign["id"], max_hp=24, ac=15)
    token = _link_campaign(client, campaign["id"], remote)
    rchar = _remote_character(remote, token, name=char["name"], max_hp=24, ac=15)
    _link_character(char["id"], rchar["sync_uid"])
    assert client.post(f"/api/campaigns/{campaign['id']}/sync").status_code == 200

    class Pair:
        url = f"/api/characters/{char['id']}"
        remote_url = f"/api/k/{token}/characters/{rchar['id']}"
        name = char["name"]

        def dm(self, max_hp, ac):
            r = client.put(self.url, json={"campaign_id": campaign["id"], "name": self.name,
                                           "max_hp": max_hp, "ac": ac})
            assert r.status_code == 200, r.text

        def player(self, max_hp, ac):
            r = remote.put(self.remote_url, json={"name": self.name, "max_hp": max_hp, "ac": ac})
            assert r.status_code == 200, r.text

        def sync(self):
            r = client.post(f"/api/campaigns/{campaign['id']}/sync")
            assert r.status_code == 200, r.text
            return r.json()

        def here(self):
            return client.get(self.url).json()

        def there(self):
            return remote.get(self.remote_url).json()

    return Pair()


def _values(char: dict) -> tuple:
    return char["max_hp"], char["ac"]


def test_resolve_keeps_what_the_dm_edited_while_the_conflict_was_open(client, campaign, remote):
    p = _linked(client, campaign, remote)
    p.dm(24, 19)
    p.player(24, 20)
    assert p.sync()["new_conflicts"]
    p.dm(31, 19)  # another field, before deciding
    client.put(f"{p.url}/hp", json={"current_hp": 7, "temp_hp": 0})

    r = client.post(f"{p.url}/sync-resolve", json={"choices": {"ac": "remote"}})
    assert r.status_code == 200, r.text
    assert _values(p.here()) == _values(p.there()) == (31, 20)
    assert p.here()["current_hp"] == p.there()["current_hp"] == 7


def test_resolve_is_not_asked_again_when_the_player_saved_meanwhile(client, campaign, remote):
    p = _linked(client, campaign, remote)
    p.dm(24, 19)
    p.player(24, 20)
    assert p.sync()["new_conflicts"]
    p.player(30, 20)  # another field, while the DM decides

    r = client.post(f"{p.url}/sync-resolve", json={"choices": {"ac": "local"}})
    assert r.status_code == 200, r.text
    assert p.here()["sync_conflict"] is None
    assert _values(p.here()) == _values(p.there()) == (30, 19)


def test_resolve_while_unreachable_goes_out_later(client, campaign, remote):
    p = _linked(client, campaign, remote)
    p.dm(24, 19)
    p.player(24, 20)
    p.sync()
    works = sync_client._transport

    def down(*args):
        raise SyncError(None, "unreachable")

    sync_client.set_transport(down)
    r = client.post(f"{p.url}/sync-resolve", json={"choices": {"ac": "local"}})
    assert r.status_code == 200, r.text
    assert p.here()["ac"] == 19
    sync_client.set_transport(works)
    assert p.sync()["new_conflicts"] == []
    assert _values(p.there()) == (24, 19)


@pytest.mark.parametrize("call", ["/characters", "/push"])
def test_an_edit_during_a_sync_survives_it(client, campaign, remote, call):
    """The DM saves while the sync waits for the network: neither overwritten nor taken for sent."""
    p = _linked(client, campaign, remote)
    if call == "/push":
        p.dm(24, 19)
    else:
        p.player(24, 19)
    works, done = sync_client._transport, []

    def slow(method, url, headers, body):
        answer = works(method, url, headers, body)
        if call in url and not done:
            done.append(True)
            p.dm(33, 19 if call == "/push" else 15)
        return answer

    sync_client.set_transport(slow)
    p.sync()
    assert done
    p.sync()
    assert _values(p.here()) == _values(p.there()) == (33, 19)


def test_sync_reports_what_it_updated(client, campaign, remote):
    p = _linked(client, campaign, remote)
    assert p.sync()["updated"] == []
    p.player(24, 18)
    assert p.sync()["updated"] == [p.name]


# ---------- a player went back behind a state of the Kampagnenbuch ----------

def _player_goes_back(p, remote):
    """The DM's 30 max HP reach the player, who restores the version before and then edits the AC."""
    p.dm(30, 15)
    p.sync()
    before = p.there()["rev"] - 1
    assert remote.post(f"{p.remote_url}/restore", json={"rev": before}).status_code == 200


def test_restore_behind_the_dms_state_leaves_a_notice(client, campaign, remote):
    p = _linked(client, campaign, remote)
    _player_goes_back(p, remote)
    p.player(24, 17)  # saved again before the sync: the notice comes all the same
    p.sync()

    char = p.here()
    assert _values(char) == (24, 17)  # allowed, taken over
    notice = json.loads(char["sync_restore"])
    assert notice["at"] and notice["restored_at"]
    assert notice["fields"]["max_hp"] == {"before": 30, "after": 24}
    index = client.get(f"/api/campaigns/{campaign['id']}/index").json()["campaign"]
    assert index["sync_last_restores"] == [p.name]


def test_restore_notice_taken_back_for_chosen_fields(client, campaign, remote):
    p = _linked(client, campaign, remote)
    _player_goes_back(p, remote)
    p.player(24, 17)
    p.sync()

    r = client.post(f"{p.url}/sync-restore", json={"take_back": ["max_hp"]})
    assert r.status_code == 200, r.text
    assert _values(p.here()) == _values(p.there()) == (30, 17)
    assert p.here()["sync_restore"] is None
    index = client.get(f"/api/campaigns/{campaign['id']}/index").json()["campaign"]
    assert not index["sync_last_restores"]


def test_restore_notice_accepted(client, campaign, remote):
    p = _linked(client, campaign, remote)
    _player_goes_back(p, remote)
    p.sync()
    assert client.post(f"{p.url}/sync-restore", json={"take_back": []}).status_code == 200
    assert _values(p.here()) == _values(p.there()) == (24, 15)
    assert p.here()["sync_restore"] is None
    p.sync()
    assert p.here()["sync_restore"] is None  # not raised again
    assert client.post(f"{p.url}/sync-restore", json={"take_back": []}).status_code == 400


def test_take_back_leaves_a_field_changed_since_alone(client, campaign, remote):
    p = _linked(client, campaign, remote)
    _player_goes_back(p, remote)
    p.sync()
    p.dm(28, 15)
    r = client.post(f"{p.url}/sync-restore", json={"take_back": ["max_hp"]})
    assert r.json()["skipped"] == ["max_hp"]
    assert p.here()["max_hp"] == 28


def test_take_back_keeps_fields_that_belong_together(client, campaign, remote):
    """The people's name was changed since the notice: its library entry is not taken back alone either."""
    from app.db import get_conn
    p = _linked(client, campaign, remote)
    fields = {"stat_block.race": {"before": "Elf", "after": "Zwerg"},
              "stat_block.race_ref": {"before": {"id": 1, "name": "Elf"}, "after": {"id": 2, "name": "Zwerg"}}}
    sheet = {**p.here()["stat_block"], "race": "Mensch", "race_ref": {"id": 2, "name": "Zwerg"}}
    with get_conn() as conn:
        conn.execute("UPDATE characters SET stat_block = ?, sync_restore = ? WHERE id = ?",
                     (json.dumps(sheet), json.dumps({"at": "", "restored_at": "", "fields": fields}), p.here()["id"]))
    r = client.post(f"{p.url}/sync-restore", json={"take_back": list(fields)})
    assert r.json()["skipped"] == list(fields)
    assert p.here()["stat_block"]["race_ref"]["name"] == "Zwerg"


def test_undoing_ones_own_change_leaves_no_notice(client, campaign, remote):
    p = _linked(client, campaign, remote)
    p.player(24, 18)
    p.sync()
    remote.post(f"{p.remote_url}/restore", json={"rev": p.there()["rev"] - 1})
    p.sync()
    assert p.here()["ac"] == 15
    assert p.here()["sync_restore"] is None


# ---------- edges: characters from before the sync, deletions ----------

PNG = b"\x89PNG\r\n\x1a\n" + b"player's portrait"
JPG = b"\xff\xd8\xff" + b"the DM's portrait"


def _finish(remote, p):
    assert remote.put(f"{p.remote_url}/status", json={"status": "fertig"}).status_code == 200


def test_deleted_here_is_not_imported_again(client, campaign, remote):
    p = _linked(client, campaign, remote)
    _finish(remote, p)
    p.sync()
    assert client.delete(p.url).status_code == 200
    assert p.sync()["imported"] == 0
    index = client.get(f"/api/campaigns/{campaign['id']}/index").json()["campaign"]
    uid = p.there()["sync_uid"]
    assert index["sync_last_deletions"] == [{"side": "here", "sync_uid": uid, "name": p.name}]

    url = f"/api/campaigns/{campaign['id']}/sync-deleted"
    assert client.post(url, json={"sync_uid": uid, "again": False}).status_code == 200  # stays away for good
    p.sync()
    index = client.get(f"/api/campaigns/{campaign['id']}/index").json()["campaign"]
    assert not index["sync_last_deletions"]
    assert client.post(url, json={"sync_uid": uid, "again": True}).status_code == 200
    assert [c["name"] for c in client.get(f"/api/characters?campaign_id={campaign['id']}").json()] == [p.name]


def test_deleted_entry_counts_as_deleted_character(client, campaign, remote):
    p = _linked(client, campaign, remote)
    _finish(remote, p)
    entry = p.here()["entry_id"]
    assert entry
    assert client.delete(f"/api/entries/{entry}").status_code == 200
    assert p.sync()["imported"] == 0


def test_deleted_there_asks_the_dm(client, campaign, remote):
    p = _linked(client, campaign, remote)
    assert remote.delete(p.remote_url).status_code == 200
    p.sync()
    char = p.here()  # never deleted on its own
    index = client.get(f"/api/campaigns/{campaign['id']}/index").json()["campaign"]
    assert index["sync_last_deletions"] == [{"side": "there", "id": char["id"], "name": p.name}]
    assert client.post(f"{p.url}/sync-off", json={"off": True}).status_code == 200  # keep it, without sync
    p.sync()
    index = client.get(f"/api/campaigns/{campaign['id']}/index").json()["campaign"]
    assert not index["sync_last_deletions"]


def test_sync_switched_off_for_one_character(client, campaign, remote):
    p = _linked(client, campaign, remote)
    _finish(remote, p)
    client.post(f"{p.url}/sync-off", json={"off": True})
    p.player(24, 18)
    p.dm(30, 15)
    report = p.sync()
    assert report["imported"] == 0
    assert (_values(p.here()), _values(p.there())) == ((30, 15), (24, 18))
    client.post(f"{p.url}/sync-off", json={"off": False})  # syncs right away
    assert _values(p.here()) == _values(p.there()) == (30, 18)


def test_character_imported_before_the_sync_is_linked_by_name(client, campaign, remote):
    char = make_character(client, campaign["id"], max_hp=24, ac=15)
    token = _link_campaign(client, campaign["id"], remote)
    rchar = _remote_character(remote, token, name=char["name"], max_hp=24, ac=18)
    remote.put(f"/api/k/{token}/characters/{rchar['id']}/status", json={"status": "fertig"})
    r = client.post(f"/api/campaigns/{campaign['id']}/sync").json()
    assert r["new_conflicts"] == [char["name"]]  # no common state yet: the DM decides, nothing is lost
    [only] = client.get(f"/api/characters?campaign_id={campaign['id']}").json()
    assert only["sync_uid"] == rchar["sync_uid"]


# ---------- pictures ----------

def _bytes(client, path):
    r = client.get(path)
    assert r.status_code == 200, path
    return r.content


def test_new_character_brings_its_pictures(client, campaign, remote):
    token = _link_campaign(client, campaign["id"], remote)
    rchar = _remote_character(remote, token, name="Mira")
    url = f"/api/k/{token}/characters/{rchar['id']}"
    remote.post(f"{url}/avatar?filename=a.png", content=PNG)
    remote.post(f"{url}/image?filename=b.jpg", content=JPG)
    remote.put(f"{url}/status", json={"status": "fertig"})
    assert client.post(f"/api/campaigns/{campaign['id']}/sync").json()["imported"] == 1
    [char] = client.get(f"/api/characters?campaign_id={campaign['id']}").json()
    assert _bytes(client, char["avatar_path"]) == PNG
    assert _bytes(client, char["image_path"]) == JPG
    assert client.get(f"/api/entries/{char['entry_id']}").json()["image"] == char["avatar_path"]


def test_new_character_without_a_picture_gets_its_class_portrait(client, campaign, remote):
    token = _link_campaign(client, campaign["id"], remote)
    rchar = _remote_character(remote, token, name="Mira", stat_block={"class_key": "wizard"})
    remote.put(f"/api/k/{token}/characters/{rchar['id']}/status", json={"status": "fertig"})
    client.post(f"/api/campaigns/{campaign['id']}/sync")
    [char] = client.get(f"/api/characters?campaign_id={campaign['id']}").json()
    assert char["avatar_path"].endswith(".svg")
    # A placeholder is no picture: it never goes out.
    client.put(f"/api/characters/{char['id']}/hp", json={"current_hp": 3})
    client.post(f"/api/campaigns/{campaign['id']}/sync")
    there = remote.get(f"/api/k/{token}/characters/{rchar['id']}").json()
    assert (there["current_hp"], there["avatar_path"]) == (3, None)


def test_pictures_travel_both_ways_and_only_once(client, campaign, remote):
    p = _linked(client, campaign, remote)
    works, calls = sync_client._transport, []

    def counting(method, url, headers, body):
        if "/image" in url:
            calls.append(method)
        return works(method, url, headers, body)

    sync_client.set_transport(counting)
    fresh = PNG + os.urandom(8)  # not among the uploads of another test
    remote.post(f"{p.remote_url}/avatar?filename=a.png", content=fresh)
    p.sync()
    assert _bytes(client, p.here()["avatar_path"]) == fresh
    client.post(f"{p.url}/avatar?filename=b.jpg", content=JPG)
    p.sync()
    assert _bytes(remote, p.there()["avatar_path"]) == JPG
    assert calls == ["GET", "POST"]
    p.dm(30, 16)
    p.player(30, 16)
    p.sync()
    assert calls == ["GET", "POST"]


def test_removed_picture_is_removed_on_the_other_side(client, campaign, remote):
    p = _linked(client, campaign, remote)
    remote.post(f"{p.remote_url}/avatar?filename=a.png", content=PNG)
    remote.post(f"{p.remote_url}/image?filename=a.png", content=PNG)
    p.sync()
    client.delete(f"{p.url}/image")
    p.sync()
    assert p.there()["image_path"] is None
    assert _bytes(remote, p.there()["avatar_path"]) == PNG  # the same bytes, still in use
    remote.delete(f"{p.remote_url}/avatar")
    p.sync()
    assert p.here()["avatar_path"] is None


def test_picture_conflict_shows_both_and_takes_the_chosen_one(client, campaign, remote):
    p = _linked(client, campaign, remote)
    remote.post(f"{p.remote_url}/avatar?filename=a.png", content=PNG)
    client.post(f"{p.url}/avatar?filename=b.jpg", content=JPG)
    assert p.sync()["new_conflicts"]
    pending = json.loads(p.here()["sync_conflict"])
    field = pending["fields"]["avatar_hash"]
    assert _bytes(client, pending["pictures"][field["local"]]) == JPG
    assert _bytes(client, pending["pictures"][field["remote"]]) == PNG
    client.post(f"{p.url}/sync-resolve", json={"choices": {"avatar_hash": "remote"}})
    assert _bytes(client, p.here()["avatar_path"]) == PNG
    assert _bytes(remote, p.there()["avatar_path"]) == PNG


def test_picture_too_large_to_send_leaves_the_players_alone(client, campaign, remote):
    p = _linked(client, campaign, remote)
    remote.post(f"{p.remote_url}/avatar?filename=a.png", content=PNG)
    p.sync()
    big = JPG + b"x" * (11 * 1024 * 1024)
    client.post(f"{p.url}/avatar?filename=b.jpg", content=big)
    p.dm(31, 15)
    assert p.sync()["errors"] == []
    assert p.there()["max_hp"] == 31
    assert _bytes(remote, p.there()["avatar_path"]) == PNG
    assert len(_bytes(client, p.here()["avatar_path"])) == len(big)


def test_first_sync_with_pictures_deletes_nothing(client, campaign, remote):
    """Synced before pictures travelled: "none here" was never the DM's decision."""
    p = _linked(client, campaign, remote)
    remote.post(f"{p.remote_url}/avatar?filename=a.png", content=PNG)
    with get_conn() as conn:
        base = json.loads(conn.execute("SELECT sync_base FROM characters").fetchone()[0])
        base["avatar_hash"] = p_hash = hashlib.sha256(PNG).hexdigest()
        conn.execute("UPDATE characters SET sync_base = ?, sync_rev = ?, sync_pictures = 0",
                     (json.dumps(base), p.there()["rev"]))
    assert p_hash
    p.dm(30, 15)
    p.sync()
    assert _bytes(client, p.here()["avatar_path"]) == PNG
    assert _bytes(remote, p.there()["avatar_path"]) == PNG
    assert p.there()["max_hp"] == 30


# ---------- content pack ----------

def _upload_pack(client, remote):
    pack = client.get("/api/library/export").json()
    assert remote.post("/api/admin/content", json=pack, auth=ADMIN_AUTH).status_code == 200


def test_outdated_content_pack_is_reported(client, campaign, remote):
    p = _linked(client, campaign, remote)
    note = lambda: (p.sync(), client.get(f"/api/campaigns/{campaign['id']}/index").json()["campaign"]["sync_content_outdated"])[1]
    _upload_pack(client, remote)
    assert note() == 0
    with get_conn() as conn:
        conn.execute("INSERT INTO custom_spells (name) VALUES ('Neuer Zauber')")
    assert note() == 1
    _upload_pack(client, remote)
    assert note() == 0


# ---------- snapshots and the Verlauf in the Kampagnenbuch (Etappe 7) ----------

def _end_session(client, campaign, **values):
    s = client.post("/api/sessions", json={"campaign_id": campaign["id"], "title": "Der Turm", "number": 5}).json()
    r = client.patch(f"/api/sessions/{s['id']}", json={"status": "played", "played_on": "2026-12-19", **values})
    assert r.status_code == 200, r.text
    return s


def _history(client, p):
    r = client.get(f"{p.url}/sync-history")
    assert r.status_code == 200, r.text
    return r.json()


def _offline(method, url, headers, body):
    raise sync_client.SyncError(None, "offline")


def test_a_request_from_a_worker_thread_schedules_a_sync(monkeypatch):
    """The routes are plain def, so they run outside the event loop: starting or ending a session must
    still sync right away."""
    import asyncio

    from app import char_sync_flow, internal
    ran = []
    monkeypatch.setattr(char_sync_flow, "sync_campaign", ran.append)

    async def main():
        monkeypatch.setattr(internal, "_loop", asyncio.get_running_loop())
        await asyncio.to_thread(char_sync_flow.schedule_sync, 7, 0)
        await asyncio.sleep(0.2)

    asyncio.run(main())
    assert ran == [7]


def test_end_of_a_session_is_kept_as_a_snapshot(client, campaign, remote):
    p = _linked(client, campaign, remote)
    p.dm(31, 15)
    _end_session(client, campaign)
    p.sync()
    [newest, *_] = _history(client, p)
    assert (newest["label"], newest["label_by"]) == ("Nach Session 5 vom 19.12.2026", "kampagnenbuch")
    rev = newest["rev"]
    p.sync()
    assert _history(client, p)[0]["rev"] == rev  # handed over once


def test_snapshot_of_a_session_that_ended_offline_shows_its_end(client, campaign, remote):
    p = _linked(client, campaign, remote)
    works = sync_client._transport
    sync_client.set_transport(_offline)
    p.dm(31, 15)
    _end_session(client, campaign)
    p.sync()
    p.dm(40, 15)  # went on before the connection was back
    sync_client.set_transport(works)
    p.sync()
    [snap] = [h for h in _history(client, p) if h["label"]]
    old = client.get(f"{p.url}/sync-history/{snap['rev']}").json()
    assert old["character"]["max_hp"] == 31
    assert _values(p.here()) == _values(p.there()) == (40, 15)
    before = p.there()["rev"]
    p.sync()
    assert p.there()["rev"] == before


def test_dm_keeps_a_state_by_hand(client, campaign, remote):
    p = _linked(client, campaign, remote)
    r = client.post(f"{p.url}/sync-snapshot", json={"label": "Vor dem Drachen"})
    assert r.json() == {"delivered": True}
    assert _history(client, p)[0]["label"] == "Vor dem Drachen"
    works = sync_client._transport
    sync_client.set_transport(_offline)
    assert client.post(f"{p.url}/sync-snapshot", json={"label": "Später"}).json() == {"delivered": False}
    assert client.get(f"{p.url}/sync-history").status_code == 502
    sync_client.set_transport(works)
    p.sync()
    assert "Später" in _history(client, p)[0]["label"]
    assert client.post(f"{p.url}/sync-snapshot", json={"label": " "}).status_code == 400


def test_dm_restores_a_version_or_parts_of_it(client, campaign, remote):
    p = _linked(client, campaign, remote)
    start = _values(p.here())
    rev = _history(client, p)[0]["rev"]
    p.dm(31, 18)
    p.sync()
    old = client.get(f"{p.url}/sync-history/{rev}").json()
    assert [a["key"] for a in old["areas"]][0] == "sheet"
    assert client.post(f"{p.url}/sync-rollback", json={"rev": rev, "fields": ["ac"]}).status_code == 200
    assert _values(p.here()) == _values(p.there()) == (31, start[1])
    assert client.post(f"{p.url}/sync-rollback", json={"rev": rev}).status_code == 200
    assert _values(p.here()) == _values(p.there()) == start
    assert not p.here()["sync_restore"]  # the DM's own doing needs no notice
    assert _history(client, p)[0]["author"] == "kampagnenbuch"
    assert client.post(f"{p.url}/sync-rollback", json={"rev": 999}).status_code == 404


def test_history_needs_a_synced_character(client, campaign):
    char = make_character(client, campaign["id"])
    assert client.get(f"/api/characters/{char['id']}/sync-history").status_code == 400


# ---------- characters that exist only here ----------

def _missing(client, campaign):
    return client.get(f"/api/campaigns/{campaign['id']}/index").json()["campaign"]["sync_last_missing"]


def _match(client, campaign, choices):
    return client.post(f"/api/campaigns/{campaign['id']}/sync-missing", json={"choices": choices})


def test_character_missing_there_is_reported_and_created(client, campaign, remote):
    char = make_character(client, campaign["id"], max_hp=24, ac=15, notes="nur für den DM")
    client.patch(f"/api/entries/{char['entry_id']}", json={"fields": {"player": "Testspieler"}})
    client.post(f"/api/characters/{char['id']}/avatar?filename=a.png", content=PNG)
    token = _link_campaign(client, campaign["id"], remote)
    client.post(f"/api/campaigns/{campaign['id']}/sync")
    assert _missing(client, campaign) == {"here": [{"id": char["id"], "name": char["name"]}], "there": []}
    assert remote.get(f"/api/k/{token}/characters").json() == []  # nothing goes out without the DM

    r = _match(client, campaign, {char["id"]: "new"})
    assert (r.status_code, r.json()) == (200, {"errors": []}), r.text
    [there] = remote.get(f"/api/k/{token}/characters").json()
    full = remote.get(f"/api/k/{token}/characters/{there['id']}").json()
    here = client.get(f"/api/characters/{char['id']}").json()
    assert (full["name"], full["max_hp"], full["ac"], full["status"]) == (char["name"], 24, 15, "fertig")
    assert (full["player_name"], full["notes"], full["sync_uid"]) == ("Testspieler", None, here["sync_uid"])
    assert _bytes(remote, full["avatar_path"]) == PNG
    assert _missing(client, campaign) == {"here": [], "there": []}
    report = client.post(f"/api/campaigns/{campaign['id']}/sync").json()  # in step, no double here
    assert (report["imported"], report["new_conflicts"]) == (0, [])
    assert remote.get(f"/api/k/{token}/characters/{there['id']}").json()["rev"] == 1


def test_missing_character_is_matched_to_one_there(client, campaign, remote):
    """A draft, or one under another name, is not recognised on its own: the DM says who it is."""
    char = make_character(client, campaign["id"], max_hp=24, ac=15)
    token = _link_campaign(client, campaign["id"], remote)
    rchar = _remote_character(remote, token, name="Aria vom Berg", max_hp=24, ac=15)
    client.post(f"/api/campaigns/{campaign['id']}/sync")
    assert _missing(client, campaign)["there"] == [{"sync_uid": rchar["sync_uid"], "name": "Aria vom Berg"}]
    assert _match(client, campaign, {char["id"]: rchar["sync_uid"]}).json() == {"errors": []}
    here = client.get(f"/api/characters/{char['id']}").json()
    assert here["sync_uid"] == rchar["sync_uid"]
    assert list(json.loads(here["sync_conflict"])["fields"]) == ["name"]  # the names differ: the DM decides
    assert len(remote.get(f"/api/k/{token}/characters").json()) == 1
    assert _missing(client, campaign) == {"here": [], "there": []}


def test_two_characters_cannot_be_the_same_one_there(client, campaign, remote):
    a = make_character(client, campaign["id"], name="Eins")
    b = make_character(client, campaign["id"], name="Zwei")
    token = _link_campaign(client, campaign["id"], remote)
    uid = _remote_character(remote, token, name="Drei")["sync_uid"]
    assert _match(client, campaign, {a["id"]: uid, b["id"]: uid}).status_code == 400
    assert _match(client, campaign, {a["id"]: "unknown"}).status_code == 400


def test_missing_character_left_out_of_the_sync_is_not_reported(client, campaign, remote):
    char = make_character(client, campaign["id"])
    _link_campaign(client, campaign["id"], remote)
    client.post(f"/api/campaigns/{campaign['id']}/sync")
    client.post(f"/api/characters/{char['id']}/sync-off", json={"off": True})
    assert _missing(client, campaign)["here"] == []
    client.post(f"/api/campaigns/{campaign['id']}/sync")
    assert _missing(client, campaign)["here"] == []
