"""Backup as one zip and restore from it, with the database in WAL mode."""
import io
import json
import sqlite3
import zipfile

from conftest import make_character

from app import backup
from app.db import DB_PATH, UPLOAD_DIR


def download(client) -> bytes:
    r = client.get("/api/backup")
    assert r.status_code == 200, r.text
    return r.content


def test_backup_holds_database_manifest_and_pictures(client, campaign):
    make_character(client, campaign["id"])
    (UPLOAD_DIR / "bild.png").write_bytes(b"\x89PNG test")
    try:
        with zipfile.ZipFile(io.BytesIO(download(client))) as z:
            names = z.namelist()
            assert "dmtool.db" in names
            assert "uploads/bild.png" in names
            assert json.loads(z.read(backup.MANIFEST))["version"] == backup.VERSION
    finally:
        (UPLOAD_DIR / "bild.png").unlink(missing_ok=True)


def test_backup_has_changes_still_in_the_wal(client, campaign, tmp_path):
    """A connection held open keeps the write-ahead log from being folded into the file; the backup
    must have the newest character anyway."""
    holder = sqlite3.connect(DB_PATH)
    holder.execute("SELECT 1 FROM campaigns").fetchall()
    try:
        make_character(client, campaign["id"], "Ganz neu")
        data = download(client)
    finally:
        holder.close()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        (tmp_path / "b.db").write_bytes(z.read("dmtool.db"))
    conn = sqlite3.connect(tmp_path / "b.db")
    try:
        assert [r[0] for r in conn.execute("SELECT name FROM characters")] == ["Ganz neu"]
    finally:
        conn.close()


def test_restore_brings_back_what_was_deleted(client, campaign):
    char = make_character(client, campaign["id"])
    enc = client.post("/tracker/api/encounters", json={"campaign_id": campaign["id"], "name": "Kampf"}).json()
    saved = download(client)

    client.delete(f"/api/characters/{char['id']}")
    client.delete(f"/tracker/api/encounters/{enc['id']}")
    assert client.get(f"/api/characters?campaign_id={campaign['id']}").json() == []

    r = client.post("/api/backup/restore", content=saved)
    assert r.status_code == 200, r.text

    assert [c["name"] for c in client.get(f"/api/characters?campaign_id={campaign['id']}").json()] == ["Aria"]
    assert client.get(f"/tracker/api/encounters/{enc['id']}").status_code == 200
    # The one before the restore is kept next to it.
    assert (DB_PATH.parent / "before-restore.db").exists()
    conn = sqlite3.connect(DB_PATH)
    try:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        conn.close()


def test_restore_refuses_other_files(client, campaign):
    assert client.post("/api/backup/restore", content=b"kein zip").status_code == 400

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("etwas.txt", "hallo")
    assert client.post("/api/backup/restore", content=buf.getvalue()).status_code == 400


def test_restore_refuses_backup_of_newer_version_unless_forced(client, campaign):
    saved = download(client)
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(saved)) as src, zipfile.ZipFile(buf, "w") as dest:
        for name in src.namelist():
            data = src.read(name)
            if name == backup.MANIFEST:
                data = json.dumps({"version": "99.0.0"}).encode()
            dest.writestr(name, data)
    assert client.post("/api/backup/restore", content=buf.getvalue()).status_code == 409
    assert client.post("/api/backup/restore?force=1", content=buf.getvalue()).status_code == 200


def test_restore_ignores_paths_outside_the_folders(client, campaign, tmp_path):
    saved = download(client)
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(saved)) as src, zipfile.ZipFile(buf, "w") as dest:
        for name in src.namelist():
            dest.writestr(name, src.read(name))
        dest.writestr("uploads/../../boese.txt", "nein")
    assert client.post("/api/backup/restore", content=buf.getvalue()).status_code == 200
    assert not (DB_PATH.parent.parent / "boese.txt").exists()
    assert not (DB_PATH.parent / "boese.txt").exists()


def test_auto_backup_only_when_something_changed(client, campaign, tmp_path):
    folders = {"uploads": UPLOAD_DIR}
    first = backup.auto_backup(DB_PATH, "dmtool.db", folders, tmp_path, "test")
    assert first is not None and first.exists()
    # Nothing new, and the newest is younger than AUTO_MIN_HOURS.
    assert backup.auto_backup(DB_PATH, "dmtool.db", folders, tmp_path, "test") is None
