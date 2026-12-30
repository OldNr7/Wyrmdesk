import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from . import internal
from .i18n import t as _t

DB_PATH = Path(os.environ.get("DB_PATH", "/data/dmtool.db"))
SCHEMA_PATH = Path(__file__).parent / "schema.sql"

UPLOAD_DIR = DB_PATH.parent / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
IMAGE_EXTS = {"png", "jpg", "jpeg", "webp", "gif"}
# Files of the Diverse Dokumente: pictures and PDFs.
DOCUMENT_EXTS = IMAGE_EXTS | {"pdf"}

# Values are stored JSON-encoded in app_settings.
DEFAULT_SETTINGS = {
    "campaign_id": None,
    # "rich" (formatting toolbar) or "markdown" (plain text); texts are stored as Markdown either way.
    "editor": "rich",
    # Rotation of the handout display in degrees, so handouts face the players at the table.
    "rotation": 0,
    # What the handout display shows: {"entry_id", "title", "image", "text"} or None.
    "handout": None,
}

# Columns added after the initial release, added on startup if missing.
MIGRATIONS: dict[str, list[tuple[str, str]]] = {
    # The chapter of a D&D Beyond adventure the session was made from (book_import.py).
    "sessions": [("ddb_ref", "TEXT"),
                 # The English original of a prep translated with DeepL (content_translate.py).
                 ("prep_en", "TEXT")],
    "custom_monsters": [("stat_block_en", "TEXT")],
    # The large picture of the "Beschreibung" register (beside the portrait). sync_uid: identity shared
    # with the Charaktererstellung (char_sync.py); an import takes over the one from there. sync_rev/
    # sync_base/synced_at: the character sync (char_sync_flow.py) - the Charaktererstellung's revision and
    # snapshot last agreed on, and when that happened (compared against updated_at/state_updated_at to
    # tell whether this side has changed since). sync_conflict: a real conflict (same field changed on both
    # sides, differently) waiting for the DM to decide (POST .../sync-resolve); set, the sync leaves this
    # character alone until then. sync_restore: a player went back behind a state of the Kampagnenbuch;
    # what that changed here, until the DM has looked at it (POST .../sync-restore).
    # sync_pictures: sync_base's picture checksums were really agreed on (pictures travel since Etappe 6).
    # sync_off: the DM took this character out of the sync. sync_missing: deleted in the Charaktererstellung.
    "characters": [("image_path", "TEXT"), ("sync_uid", "TEXT"), ("sync_rev", "INTEGER NOT NULL DEFAULT 0"),
                   ("sync_base", "TEXT"), ("synced_at", "TEXT"), ("sync_conflict", "TEXT"),
                   ("sync_restore", "TEXT"), ("sync_pictures", "INTEGER NOT NULL DEFAULT 0"),
                   ("sync_off", "INTEGER NOT NULL DEFAULT 0"), ("sync_missing", "INTEGER NOT NULL DEFAULT 0")],
    # Quests: in focus in the battlemap, and the DM's notes from the table (quests.py).
    "entries": [("focus", "INTEGER NOT NULL DEFAULT 0"), ("dm_log", "TEXT NOT NULL DEFAULT '[]'"),
                ("play", "TEXT NOT NULL DEFAULT '{}'"), ("audio", "TEXT NOT NULL DEFAULT '{}'")],
    # This campaign's Charaktererstellung, for the character sync (char_sync_flow.py): its address, the
    # campaign's token and key there (the key in plain text - it is needed as is, see LIESMICH.md), and
    # the outcome of the last attempt. sync_last_conflicts: names of characters currently awaiting the DM's
    # decision (JSON list, characters.sync_conflict has the detail) - for the status line, recomputed
    # every run, not a log of past runs. sync_last_restores: the same for characters.sync_restore.
    # sync_last_missing: characters on one side the other doesn't have, to create or match (char_sync_flow).
    # sync_last_deletions: characters deleted on one side only, to ask about. sync_content_outdated: the
    # content pack there is not from the current state of the library here.
    "campaigns": [("sync_url", "TEXT"), ("sync_campaign_token", "TEXT"), ("sync_key", "TEXT"),
                  ("sync_last_at", "TEXT"), ("sync_last_error", "TEXT"), ("sync_last_conflicts", "TEXT"),
                  ("sync_last_restores", "TEXT"), ("sync_last_deletions", "TEXT"), ("sync_last_missing", "TEXT"),
                  ("sync_content_outdated", "INTEGER NOT NULL DEFAULT 0")],
}


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_conn() as conn:
        # Write-ahead log: reading (beamer, player pages, tracker polls) no longer waits for a write in
        # progress and the other way round. Stays set in the file; backups use SQLite's backup API, which
        # takes what is still in the log too.
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA_PATH.read_text())
        for table, columns in MIGRATIONS.items():
            existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
            for name, decl in columns:
                if name not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
        # sync_uid can't be a column default (every row needs its own); existing characters get one here.
        for row in conn.execute("SELECT id FROM characters WHERE sync_uid IS NULL"):
            conn.execute("UPDATE characters SET sync_uid = ? WHERE id = ?", (str(uuid4()), row["id"]))
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_characters_sync_uid ON characters(sync_uid)")
        # A synced character deleted here must not come back with the next sync, whichever way it was
        # deleted (sheet, entry): a trigger catches them all.
        conn.execute("CREATE TRIGGER IF NOT EXISTS characters_sync_deleted AFTER DELETE ON characters "
                     "WHEN OLD.sync_rev > 0 BEGIN INSERT OR REPLACE INTO sync_deleted (sync_uid, campaign_id, name) "
                     "VALUES (OLD.sync_uid, OLD.campaign_id, OLD.name); END")
        # Once: every campaign gets the Kapitel "Kapitel 0: Einleitung" (which takes a book's
        # introduction) new campaigns start with. A flag rather than a check for the entry, so one the
        # DM deleted stays deleted.
        if conn.execute("SELECT 1 FROM app_settings WHERE key = 'intro_chapters'").fetchone() is None:
            for row in conn.execute("SELECT id FROM campaigns").fetchall():
                add_intro_chapter(conn, row["id"])
            conn.execute("INSERT INTO app_settings (key, value) VALUES ('intro_chapters', 'true')")


# fields of the intro chapter: marked as such (the import button), and a chapter of its own in the
# Kapitel list (app.js groups by ddb_ref and puts "intro" first). Its name is in the UI language of
# the request that creates it; it is found by fields.intro, not by the name.
def intro_chapter_name() -> str:
    return _t("Kapitel 0: Einleitung")


def add_intro_chapter(conn, campaign_id: int) -> None:
    """The Kapitel entry "Kapitel 0: Einleitung", unless the campaign has its intro chapter already."""
    for row in conn.execute("SELECT fields FROM entries WHERE campaign_id = ? AND type = 'location'", (campaign_id,)):
        if json.loads(row["fields"] or "{}").get("intro"):
            return
    name = intro_chapter_name()
    fields = {"intro": True, "ddb_ref": "intro", "ddb_chapter": name, "ddb_order": 0}
    conn.execute("INSERT INTO entries (campaign_id, type, name, fields) VALUES (?, 'location', ?, ?)",
                 (campaign_id, name, json.dumps(fields)))


@contextmanager
def get_conn(report: bool = True):
    """A connection, committed at the end. One that wrote something tells the open pages (changes.py)
    unless report is off (the battlemap, which has WebSockets of its own)."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
        if report and conn.total_changes:
            internal.data_changed()
    finally:
        conn.close()


def row_to_dict(row: sqlite3.Row) -> dict:
    return dict(row) if row is not None else None


def get_settings(conn) -> dict:
    settings = dict(DEFAULT_SETTINGS)
    for row in conn.execute("SELECT key, value FROM app_settings"):
        if row["key"] in settings and row["value"] is not None:
            settings[row["key"]] = json.loads(row["value"])
    return settings


def set_setting(conn, key: str, value) -> None:
    conn.execute(
        "INSERT INTO app_settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, json.dumps(value)),
    )
