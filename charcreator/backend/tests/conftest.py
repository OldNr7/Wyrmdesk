"""The Charaktererstellung on a database of its own, as dmtool/backend/tests/conftest.py does it for
the Kampagnenbuch. The app reads DB_PATH and the admin password when it is imported, so both are set
here first. Every test starts with an empty database.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

DATA = Path(tempfile.mkdtemp(prefix="wyrmdesk-charcreator-tests-"))
os.environ["DB_PATH"] = str(DATA / "charcreator.db")
os.environ.setdefault("UI_LANG", "de")
os.environ["ADMIN_PASSWORD"] = "test"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import DB_PATH, init_db  # noqa: E402
from app.main import app  # noqa: E402

ADMIN_AUTH = ("", "test")


def _reset_db() -> None:
    for suffix in ("", "-wal", "-shm"):
        Path(f"{DB_PATH}{suffix}").unlink(missing_ok=True)
    init_db()


@pytest.fixture
def client():
    _reset_db()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def campaign(client) -> dict:
    r = client.post("/api/admin/campaigns", json={"name": "Testkampagne"}, auth=ADMIN_AUTH)
    assert r.status_code == 200, r.text
    return r.json()


def make_character(client, token: str, name: str = "Aria", max_hp: int = 24, ac: int = 15,
                   **extra) -> dict:
    body = {"name": name, "max_hp": max_hp, "ac": ac, "initiative_bonus": 2, **extra}
    r = client.post(f"/api/k/{token}/characters", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(DATA, ignore_errors=True)
