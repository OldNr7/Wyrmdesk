"""Starting on the database of an older release (tests/upgrade/*.sql, written by tools/upgrade-data.py)."""
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import merge, run
from app.battlemap import db as map_db
from app.combat import db as combat_db
from app.db import DB_PATH, init_db

DUMPS = sorted((Path(__file__).parent / "upgrade").glob("*.sql"))


def _columns() -> dict:
    conn = sqlite3.connect(DB_PATH)
    try:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        return {t: {r[1] for r in conn.execute(f'PRAGMA table_info("{t}")')} for t in tables}
    finally:
        conn.close()


def _start_on(dump: Path) -> None:
    for suffix in ("", "-wal", "-shm"):
        Path(f"{DB_PATH}{suffix}").unlink(missing_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(dump.read_text(encoding="utf-8"))
    conn.close()
    init_db()
    combat_db.init_db()
    map_db.init_db()
    merge.run(list(map_db.DEFAULT_SETTINGS))


@pytest.mark.parametrize("dump", DUMPS, ids=lambda p: p.stem)
def test_old_database(client, dump):
    fresh = _columns()
    _start_on(dump)
    old = _columns()
    assert {t: cols - old.get(t, set()) for t, cols in fresh.items() if cols - old.get(t, set())} == {}, "Migration fehlt"

    with TestClient(run.main_app) as c:
        [camp] = c.get("/api/campaigns").json()["campaigns"]
        [aria] = c.get("/api/characters", params={"campaign_id": camp["id"]}).json()
        assert (aria["name"], aria["max_hp"], aria["ac"], aria["notes"]) == ("Aria", 24, 15, "Alte Notiz")
        assert aria["stat_block"]["personality_traits"] == "mutig"
        for url, name in (("/api/monsters/custom", "Altork"), ("/api/items/custom", "Altes Schwert"),
                          ("/api/spells/custom", "Alter Funke"), (f"/tracker/api/encounters?campaign_id={camp['id']}", "Altkampf"),
                          ("/map/api/scenes", "Alter Wald"), (f"/api/campaigns/{camp['id']}/index", "Alt quest")):
            r = c.get(url)
            assert r.status_code == 200 and name in r.text, url
        # ... and it can be written to
        r = c.put(f"/api/characters/{aria['id']}", json={**aria, "notes": "Neu"})
        assert r.status_code == 200, r.text
        assert c.get("/api/backup").status_code == 200
