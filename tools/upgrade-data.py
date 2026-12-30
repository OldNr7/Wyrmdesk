"""Writes the sample database of a released version, for the upgrade tests (dmtool and charcreator, tests/upgrade/).

  <Python with the backend's packages> tools/upgrade-data.py v0.8.0 dmtool
  <Python with the backend's packages> tools/upgrade-data.py v0.8.0 charcreator

Takes the code of that tag, fills an empty database through its HTTP API and dumps it as SQL to
<part>/backend/tests/upgrade/<version>.sql. Run it once after every release; test_upgrade.py then starts the
current code on every dump in the folder, and the package test (dmtool/desktop/linux/test-packages.sh) opens the
newest older one with the finished app.
"""
import io
import os
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def post(client, url: str, body: dict, **more) -> dict:
    r = client.post(url, json=body, **more)
    assert r.status_code == 200, (url, r.status_code, r.text[:300])
    return r.json()


def fill_dmtool(client) -> None:
    camp = post(client, "/api/campaigns", {"name": "Altkampagne", "calendar": {"type": "none"}})["id"]
    post(client, "/api/characters", {
        "campaign_id": camp, "name": "Aria", "max_hp": 24, "ac": 15, "initiative_bonus": 2, "notes": "Alte Notiz",
        "stat_block": {"class_name": "Fighter", "level": 3, "personality_traits": "mutig"}})
    post(client, "/api/monsters/custom", {"name": "Altork", "max_hp": 15, "ac": 13, "initiative_bonus": 1,
                                          "challenge_rating": "1/2"})
    post(client, "/api/items/custom", {"name": "Altes Schwert", "item_type": "Weapon", "desc": "Rostig."})
    post(client, "/api/spells/custom", {"name": "Alter Funke", "level": 1, "school": "Evocation", "desc": "Es zischt."})
    for kind in ("npc", "location", "quest"):
        post(client, "/api/entries", {"campaign_id": camp, "type": kind, "name": f"Alt {kind}", "summary": "Kurz"})
    post(client, "/api/sessions", {"campaign_id": camp, "title": "Alte Session"})
    post(client, "/tracker/api/encounters", {"name": "Altkampf", "campaign_id": camp})
    post(client, "/map/api/scenes", {"name": "Alter Wald"})


def fill_charcreator(client) -> None:
    camp = post(client, "/api/admin/campaigns", {"name": "Altkampagne"}, auth=("", "test"))
    post(client, f"/api/k/{camp['token']}/characters", {
        "name": "Aria", "max_hp": 24, "ac": 15, "initiative_bonus": 2, "notes": "Alte Notiz",
        "stat_block": {"class_name": "Fighter", "level": 3}})


def main() -> None:
    if len(sys.argv) != 3 or sys.argv[2] not in ("dmtool", "charcreator"):
        sys.exit(__doc__)
    tag, part = sys.argv[1:]
    out = ROOT / part / "backend" / "tests" / "upgrade" / f"{tag.lstrip('v')}.sql"
    code = subprocess.run(["git", "archive", tag, f"{part}/backend"], cwd=ROOT, check=True, capture_output=True).stdout
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tarfile.open(fileobj=io.BytesIO(code)).extractall(tmp, filter="data")
        db = Path(tmp, "data", "app.db")
        os.environ.update(DB_PATH=str(db), COMBAT_DB_PATH=str(db.parent / "c" / "c.db"), UI_LANG="de",
                          MAP_DB_PATH=str(db.parent / "m" / "m.db"), ADMIN_PASSWORD="test")
        sys.path.insert(0, str(Path(tmp, part, "backend")))
        from fastapi.testclient import TestClient
        if part == "dmtool":
            from app import merge, run
            from app.battlemap import db as map_db
            from app.combat import db as combat_db
            from app.db import init_db
            run._mount_parts()
            run._connect_parts()
            init_db()
            combat_db.init_db()
            map_db.init_db()
            merge.run(list(map_db.DEFAULT_SETTINGS))
            app, fill = run.main_app, fill_dmtool
        else:
            from app.main import app
            fill = fill_charcreator
        with TestClient(app) as client:
            fill(client)
        conn = sqlite3.connect(db)
        dump = "\n".join(conn.iterdump()) + "\n"
        conn.close()
    out.parent.mkdir(exist_ok=True)
    out.write_text(dump, encoding="utf-8", newline="\n")
    print(f"{out.relative_to(ROOT)}: {len(dump) // 1024} KB")


if __name__ == "__main__":
    main()
