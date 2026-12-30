import json
import sqlite3
from pathlib import Path

# The Kampagnenbuch's database; merge.py copied the old battlemap.db over once.
# Settings live in the shared app_settings table under "map.<key>"; maps and tokens next to it.
from ..db import DB_PATH, get_conn as _get_conn  # noqa: E402

SETTING_PREFIX = "map."
SCHEMA_PATH = Path(__file__).parent / "schema.sql"

MAP_DIR = DB_PATH.parent / "maps"
TOKEN_DIR = DB_PATH.parent / "tokens"
BEAMER_IMG_DIR = DB_PATH.parent / "beamer_images"
# Sounds the beamer plays (audio.py).
AUDIO_DIR = DB_PATH.parent / "audio"
MAP_DIR.mkdir(parents=True, exist_ok=True)
TOKEN_DIR.mkdir(parents=True, exist_ok=True)
BEAMER_IMG_DIR.mkdir(parents=True, exist_ok=True)
AUDIO_DIR.mkdir(parents=True, exist_ok=True)
IMAGE_EXTS = {"png", "jpg", "jpeg", "webp", "gif"}

# Table setup, shared by all scenes. Values are stored JSON-encoded in app_settings.
DEFAULT_SETTINGS = {
    "active_scene_id": None,
    # A beamer_images.id to show on the beamer instead of the battlemap; None shows the battlemap.
    "active_beamer_image_id": None,
    "blackout": False,
    "calibrate": False,
    # Beamer pixels per inch on the table; one grid cell is drawn this big.
    "ppi": 40.0,
    # Rotation of the player view in degrees, so the map faces the right side of the table.
    "rotation": 0,
    # Colour of the fog of war on the beamer (soft-edged there); the DM's map keeps its own.
    "fog_color": "#34363a",
    # Keystone correction: where the four screen corners (tl, tr, br, bl) should land,
    # as fractions of the screen. None means no correction.
    "keystone": None,
    # Screen size the player view last reported, so the DM can see the beamer frame.
    "player_screen": None,
    # The combat tracker's player display, embedded as a strip along the left beamer edge.
    "tracker_strip": True,
    "tracker_strip_px": 200,
    # Corner of the beamer screen the compass sits in (scenes with compass on): tl, tr, bl, br.
    "compass_corner": "tr",
    # Handouts shown in the Kampagnenbuch appear over the blurred map.
    "handout_overlay": True,
    # The Wyrmdesk title screen on the beamer: on at every start, off once a scene or a beamer image
    # is put up (set_setting), and on and off by hand (button, Stream Deck).
    "title_screen": True,
    # A rules-lookup card (Schnellzugriff) the DM pushed to the beamer: {kind, id} or None.
    "lookup": None,
    # Font size of that card on the beamer, relative to the size set by the beamer calibration
    # (A−/A+ in the lookup panel).
    "lookup_scale": 1.0,
    # Volume of the three kinds of sound on the beamer (audio.py), 0..1, on top of each file's own volume.
    "audio_levels": {"music": 0.8, "ambience": 0.8, "effect": 1.0},
    # Sounds that go with the weather of the scene on the beamer (audio_files.id or None): rain and wind loop
    # while the scene has them, as loud as they are strong; thunder plays with each flash of lightning.
    "audio_weather": {"rain": None, "wind": None, "thunder": None},
    # Music and ambience go down to this while an effect plays (1: they stay as they are).
    "audio_duck": 1.0,
    # A monster's sound when its turn comes (audio_files.id), by its name without the number ("Goblin 2": "goblin").
    "audio_monsters": {},
}

# Putting one of these up ends the title screen.
# Overlays (handouts, the quest board, a rules-lookup card) only lie on top of what is shown and blur it;
# they never end it, the title screen included.
STARTS_SHOW = {"active_scene_id", "active_beamer_image_id"}


# Columns added after the initial release. CREATE TABLE IF NOT EXISTS won't
# retrofit these onto an existing database file, so they're added on startup.
MIGRATIONS = {
    "scenes": [
        ("walls", "TEXT NOT NULL DEFAULT '[]'"),
        ("vision_enabled", "INTEGER NOT NULL DEFAULT 0"),
        ("vision_polys", "TEXT NOT NULL DEFAULT '[]'"),
        ("templates", "TEXT NOT NULL DEFAULT '[]'"),
        ("fog_base", "TEXT"),
        ("campaign_id", "INTEGER"),
        # The DM's notes on the map {id, x, y, text, open}; never sent to the beamer (live.player_state).
        ("notes", "TEXT NOT NULL DEFAULT '[]'"),
        # Battlemaps from Wyrmforge, see schema.sql.
        ("lights", "TEXT NOT NULL DEFAULT '[]'"),
        ("lighting", "TEXT NOT NULL DEFAULT '{}'"),
        ("weather", "TEXT NOT NULL DEFAULT '{}'"),
        ("hidden_objects", "TEXT NOT NULL DEFAULT '[]'"),
        ("links", "TEXT NOT NULL DEFAULT '[]'"),
        ("casters", "TEXT NOT NULL DEFAULT '[]'"),
        ("building", "TEXT"),
        ("floor_index", "INTEGER"),
        ("floor_name", "TEXT"),
        # The grid of an imported Universal VTT file {size, ox, oy}, to go back to; grid_locked keeps the grid
        # as it is (measuring and the fields are off), set on import.
        ("grid_import", "TEXT"),
        ("grid_locked", "INTEGER NOT NULL DEFAULT 0"),
        ("compass", "INTEGER NOT NULL DEFAULT 0"),
        ("north", "INTEGER NOT NULL DEFAULT 0"),
        ("audio", "TEXT NOT NULL DEFAULT '{}'"),
    ],
    "tokens": [
        ("vision", "INTEGER NOT NULL DEFAULT 0"),
        ("character_id", "INTEGER"),
        ("encounter_id", "INTEGER"),
        ("darkvision", "INTEGER"),
    ],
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
        # Sight used to come from separate DM-only viewpoint tokens (vision = 1, no tracker link); now
        # player tokens see themselves, so those leftovers go, and their sight with them.
        scenes = [r["scene_id"] for r in conn.execute(
            "SELECT DISTINCT scene_id FROM tokens WHERE vision = 1 AND combatant_id IS NULL")]
        if scenes:
            conn.execute("DELETE FROM tokens WHERE vision = 1 AND combatant_id IS NULL")
            conn.executemany("UPDATE scenes SET vision_polys = '[]' WHERE id = ?", [(s,) for s in scenes])
        # Every start begins with the title screen, until a map is started.
        set_setting(conn, "title_screen", True)


def get_conn():
    """The Kampagnenbuch's connection (db.py); map changes go out over the battlemap's own WebSockets."""
    return _get_conn(report=False)


def row_to_dict(row: sqlite3.Row) -> dict:
    return dict(row) if row is not None else None


def current_campaign(conn) -> int | None:
    """The campaign open in the Kampagnenbuch (its own setting, shared by all three parts)."""
    row = conn.execute("SELECT value FROM app_settings WHERE key = 'campaign_id'").fetchone()
    return json.loads(row["value"]) if row and row["value"] else None


def get_settings(conn) -> dict:
    settings = dict(DEFAULT_SETTINGS)
    for row in conn.execute("SELECT key, value FROM app_settings WHERE key LIKE ?", (SETTING_PREFIX + "%",)):
        key = row["key"][len(SETTING_PREFIX):]
        if key in settings and row["value"] is not None:
            settings[key] = json.loads(row["value"])
    return settings


def set_setting(conn, key: str, value) -> None:
    conn.execute(
        "INSERT INTO app_settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (SETTING_PREFIX + key, json.dumps(value)),
    )
    if key in STARTS_SHOW and value is not None:
        set_setting(conn, "title_screen", False)
