"""Starting on the database of an older release (tests/upgrade/*.sql, written by tools/upgrade-data.py)."""
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import DB_PATH, init_db
from app.main import app
from conftest import ADMIN_AUTH

DUMPS = sorted((Path(__file__).parent / "upgrade").glob("*.sql"))


def _columns() -> dict:
    conn = sqlite3.connect(DB_PATH)
    try:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        return {t: {r[1] for r in conn.execute(f'PRAGMA table_info("{t}")')} for t in tables}
    finally:
        conn.close()


@pytest.mark.parametrize("dump", DUMPS, ids=lambda p: p.stem)
def test_old_database(client, dump):
    fresh = _columns()
    for suffix in ("", "-wal", "-shm"):
        Path(f"{DB_PATH}{suffix}").unlink(missing_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(dump.read_text(encoding="utf-8"))
    conn.close()
    init_db()
    old = _columns()
    assert {t: cols - old.get(t, set()) for t, cols in fresh.items() if cols - old.get(t, set())} == {}, "Migration fehlt"

    with TestClient(app) as c:
        [camp] = c.get("/api/admin/campaigns", auth=ADMIN_AUTH).json()
        base = f"/api/k/{camp['token']}/characters"
        [row] = c.get(base).json()
        aria = c.get(f"{base}/{row['id']}").json()
        assert (aria["name"], aria["max_hp"], aria["notes"], aria["stat_block"]["level"]) == ("Aria", 24, "Alte Notiz", 3)
        r = c.put(f"{base}/{row['id']}", json={**aria, "notes": "Neu"})
        assert r.status_code == 200, r.text
