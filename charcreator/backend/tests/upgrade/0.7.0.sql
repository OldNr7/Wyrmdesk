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
);
INSERT INTO "campaigns" VALUES(1,'Altkampagne','_d8q_HD4TAA1wywGwOwcqg',NULL,0,NULL,'2026-12-21 20:40:27');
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
);
INSERT INTO "characters" VALUES(1,1,NULL,'Aria','draft',24,15,2,'Alte Notiz','{"class_name": "Fighter", "level": 3}',NULL,NULL,24,0,'{}',NULL,NULL,'2026-12-21 20:40:27','2026-12-21T21:40:27.465081');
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
CREATE INDEX idx_session_dates_campaign ON session_dates(campaign_id);
CREATE INDEX idx_session_votes_date ON session_votes(date_id);
CREATE UNIQUE INDEX idx_characters_share ON characters(share_token);
CREATE INDEX idx_campaigns_open ON campaigns(is_open, last_active);
DELETE FROM "sqlite_sequence";
INSERT INTO "sqlite_sequence" VALUES('campaigns',1);
INSERT INTO "sqlite_sequence" VALUES('characters',1);
COMMIT;
