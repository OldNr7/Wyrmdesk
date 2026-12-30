"""The Kampagnenbuch with tracker and battlemap, as run.py puts them together, on a database of its own.

The app reads DB_PATH (and makes its picture folders) when it is imported, so the environment is set
here first. Every test starts with an empty database; the apps are put together once.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

DATA = Path(tempfile.mkdtemp(prefix="wyrmdesk-tests-"))
os.environ["DB_PATH"] = str(DATA / "dmtool.db")
# The old databases merge.py would copy in; there are none here.
os.environ["COMBAT_DB_PATH"] = str(DATA / "combat" / "combattracker.db")
os.environ["MAP_DB_PATH"] = str(DATA / "battlemap" / "battlemap.db")
os.environ.pop("BACKUP_DIR", None)
os.environ.setdefault("UI_LANG", "de")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import merge, run  # noqa: E402
from app.battlemap import audio as map_audio, db as map_db, spells as map_spells, tracker as map_tracker  # noqa: E402
from app.combat import db as combat_db  # noqa: E402
from app.db import DB_PATH, init_db  # noqa: E402

run._mount_parts()
run._connect_parts()


def _reset_db() -> None:
    for suffix in ("", "-wal", "-shm"):
        Path(f"{DB_PATH}{suffix}").unlink(missing_ok=True)
    init_db()
    combat_db.init_db()
    map_db.init_db()
    merge.run(list(map_db.DEFAULT_SETTINGS))
    # What the battlemap keeps between requests: its spell list and the tracker's shown encounter.
    map_spells._cache.update(at=0.0, spells=[])
    map_audio.reset()  # what plays on the beamer is kept in memory
    map_tracker.state.update(encounter_id=None, encounter=None, round=None, current_combatant_id=None,
                             combatants=[])


@pytest.fixture
def client():
    """Spielleiter app (port 8440): Kampagnenbuch at /, tracker at /tracker/, battlemap at /map/."""
    _reset_db()
    with TestClient(run.main_app) as c:
        yield c


@pytest.fixture
def public(client):
    """Beamer and player app (port 8441), on the same database as client."""
    with TestClient(run.public_app) as c:
        yield c


@pytest.fixture
def campaign(client) -> dict:
    r = client.post("/api/campaigns", json={"name": "Testkampagne", "calendar": {"type": "none"}})
    assert r.status_code == 200, r.text
    return r.json()


def make_character(client, campaign_id: int, name: str = "Aria", max_hp: int = 24, ac: int = 15,
                   **extra) -> dict:
    body = {"campaign_id": campaign_id, "name": name, "max_hp": max_hp, "ac": ac, "initiative_bonus": 2, **extra}
    r = client.post("/api/characters", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def make_monster(client, name: str = "Orc", max_hp: int = 15, ac: int = 13, cr: str = "1/2") -> dict:
    r = client.post("/api/monsters/custom", json={"name": name, "max_hp": max_hp, "ac": ac,
                                                    "initiative_bonus": 1, "challenge_rating": cr})
    assert r.status_code == 200, r.text
    return r.json()


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(DATA, ignore_errors=True)
