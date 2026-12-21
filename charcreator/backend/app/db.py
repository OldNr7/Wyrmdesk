import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

DB_PATH = Path(os.environ.get("DB_PATH", "/data/charcreator.db"))
SCHEMA_PATH = Path(__file__).parent / "schema.sql"

UPLOAD_DIR = DB_PATH.parent / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
IMAGE_EXTS = {"png", "jpg", "jpeg", "webp", "gif"}

# Columns added after the initial schema; CREATE TABLE IF NOT EXISTS doesn't add them to a
# table that already exists, so a running instance needs these applied by hand.
MIGRATIONS: dict[str, list[tuple[str, str]]] = {
    # sync_uid/rev: character sync with the Kampagnenbuch (app/sync.py). rev counts up per character,
    # each one of them sits as a version in character_revisions.
    "characters": [("avatar_path", "TEXT"), ("share_token", "TEXT"), ("image_path", "TEXT"),
                   ("sync_uid", "TEXT"), ("rev", "INTEGER NOT NULL DEFAULT 0")],
    # sync_key_hash: the sync key for the Kampagnenbuch (app/sync.py), hashed like password_hash.
    "campaigns": [("password_hash", "TEXT"), ("is_open", "INTEGER NOT NULL DEFAULT 0"), ("last_active", "TEXT"),
                  ("sync_key_hash", "TEXT")],
    # restored_from: this version was made by restoring that older one (player.py), else empty.
    # label: a snapshot is a name on a version, given by label_by (spieler | kampagnenbuch).
    "character_revisions": [("restored_from", "INTEGER"), ("label", "TEXT"), ("label_by", "TEXT")],
    # German texts from the Kampagnenbuch's translation (content pack fields *_de).
    "char_options": [("desc_de", "TEXT")],
    "items": [("desc_de", "TEXT")],
    "spells": [("desc_de", "TEXT"), ("higher_level_de", "TEXT"), ("material_de", "TEXT")],
}


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_conn() as conn:
        conn.executescript(SCHEMA_PATH.read_text())
        for table, columns in MIGRATIONS.items():
            existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
            for name, decl in columns:
                if name not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
        # sync_uid can't be a column default (every row needs its own); existing characters get one here.
        for row in conn.execute("SELECT id FROM characters WHERE sync_uid IS NULL"):
            conn.execute("UPDATE characters SET sync_uid = ? WHERE id = ?", (str(uuid4()), row["id"]))
        # Characters saved last before the sync existed have no version yet, and the Kampagnenbuch works
        # with versions only: their current state becomes the first one.
        from . import sync
        for row in conn.execute("SELECT * FROM characters WHERE rev = 0").fetchall():
            ch = row_to_dict(row)
            for col in ("stat_block", "play_state"):
                ch[col] = json.loads(ch[col]) if ch[col] else {}
            sync.record_revision(conn, ch, "spieler")
        # Indexes on migrated columns: only once the columns exist.
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_characters_share ON characters(share_token)")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_characters_sync_uid ON characters(sync_uid)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_campaigns_open ON campaigns(is_open, last_active)")


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def row_to_dict(row: sqlite3.Row) -> dict:
    return dict(row) if row is not None else None
