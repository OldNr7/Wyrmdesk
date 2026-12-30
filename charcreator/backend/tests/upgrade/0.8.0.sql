BEGIN TRANSACTION;
CREATE TABLE app_settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE campaigns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    token TEXT NOT NULL UNIQUE,
    -- Optional extra password (salted hash, see security.py), checked in addition to the token.
    password_hash TEXT,
    -- Open mode (open_mode.py): a player's own collection, deleted after OPEN_DAYS days without use.
    is_open INTEGER NOT NULL DEFAULT 0,
    last_active TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
, sync_key_hash TEXT);
INSERT INTO "campaigns" VALUES(1,'Altkampagne','M7j1StfJajR7WfEJxgED8w',NULL,0,NULL,'2026-12-21 20:40:33',NULL);
CREATE TABLE char_options (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,              -- classes | subclasses | races | backgrounds
    name TEXT NOT NULL,
    name_en TEXT,
    parent TEXT,
    is_2024 INTEGER NOT NULL DEFAULT 0,
    data TEXT NOT NULL DEFAULT '{}',
    desc TEXT,
    source TEXT NOT NULL DEFAULT 'import',
    notes TEXT
, desc_de TEXT);
CREATE TABLE character_revisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sync_uid TEXT NOT NULL,
    rev INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    author TEXT NOT NULL,  -- spieler | kampagnenbuch
    snapshot TEXT NOT NULL
, restored_from INTEGER, label TEXT, label_by TEXT);
INSERT INTO "character_revisions" VALUES(1,'1701ed3e-77fa-4149-88b1-8bdc5e77b8b7',1,'2026-12-21T21:40:33.397986','spieler','{"name": "Aria", "max_hp": 24, "ac": 15, "initiative_bonus": 2, "current_hp": 24, "temp_hp": 0, "avatar_hash": null, "image_hash": null, "stat_block.class_name": "Fighter", "stat_block.level": 3}',NULL,NULL,NULL);
CREATE TABLE characters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
    player_name TEXT,
    name TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'draft',  -- draft | fertig
    max_hp INTEGER NOT NULL DEFAULT 1,
    ac INTEGER NOT NULL DEFAULT 10,
    initiative_bonus INTEGER NOT NULL DEFAULT 0,
    notes TEXT,
    stat_block TEXT NOT NULL DEFAULT '{}',
    avatar_path TEXT,
    -- The large picture of the "Beschreibung" register (beside the portrait), "/uploads/â€¦".
    image_path TEXT,
    -- Share link (share.py): download of this one character, NULL while there is none.
    share_token TEXT,
    -- Equipping gear (and HP, once play starts) changes these outside the sheet editor, same
    -- split as the Kampagnenbuch's characters table.
    current_hp INTEGER,
    temp_hp INTEGER NOT NULL DEFAULT 0,
    play_state TEXT NOT NULL DEFAULT '{}',
    state_updated_at TEXT,
    exported_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
, sync_uid TEXT, rev INTEGER NOT NULL DEFAULT 0);
INSERT INTO "characters" VALUES(1,1,NULL,'Aria','draft',24,15,2,'Alte Notiz','{"class_name": "Fighter", "level": 3}',NULL,NULL,NULL,24,0,'{}',NULL,NULL,'2026-12-21 20:40:33','2026-12-21T21:40:33.397986','1701ed3e-77fa-4149-88b1-8bdc5e77b8b7',1);
CREATE TABLE items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    item_type TEXT,
    rarity TEXT,
    requires_attunement INTEGER NOT NULL DEFAULT 0,
    desc TEXT,
    stat_block TEXT,
    notes TEXT
, desc_de TEXT);
CREATE TABLE session_dates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
    date TEXT NOT NULL,  -- YYYY-MM-DD
    note TEXT,           -- e.g. "ab 19 Uhr", "Oneshot"
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE session_votes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date_id INTEGER NOT NULL REFERENCES session_dates(id) ON DELETE CASCADE,
    player_name TEXT NOT NULL,
    answer TEXT NOT NULL,  -- yes | maybe | no
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (date_id, player_name)
);
CREATE TABLE spells (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    school TEXT,
    level_int INTEGER,
    dnd_class TEXT,
    casting_time TEXT,
    range TEXT,
    components TEXT,
    material TEXT,
    duration TEXT,
    concentration INTEGER NOT NULL DEFAULT 0,
    ritual INTEGER NOT NULL DEFAULT 0,
    higher_level TEXT,
    desc TEXT,
    notes TEXT
, desc_de TEXT, higher_level_de TEXT, material_de TEXT);
CREATE INDEX idx_char_options_kind ON char_options(kind);
CREATE INDEX idx_characters_campaign ON characters(campaign_id);
CREATE UNIQUE INDEX idx_character_revisions_uid_rev ON character_revisions(sync_uid, rev);
CREATE INDEX idx_session_dates_campaign ON session_dates(campaign_id);
CREATE INDEX idx_session_votes_date ON session_votes(date_id);
CREATE UNIQUE INDEX idx_characters_share ON characters(share_token);
CREATE UNIQUE INDEX idx_characters_sync_uid ON characters(sync_uid);
CREATE INDEX idx_campaigns_open ON campaigns(is_open, last_active);
DELETE FROM "sqlite_sequence";
INSERT INTO "sqlite_sequence" VALUES('campaigns',1);
INSERT INTO "sqlite_sequence" VALUES('characters',1);
INSERT INTO "sqlite_sequence" VALUES('character_revisions',1);
COMMIT;
