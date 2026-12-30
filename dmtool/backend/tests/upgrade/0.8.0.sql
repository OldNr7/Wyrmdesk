BEGIN TRANSACTION;
CREATE TABLE app_settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
INSERT INTO "app_settings" VALUES('intro_chapters','true');
INSERT INTO "app_settings" VALUES('map.title_screen','true');
INSERT INTO "app_settings" VALUES('campaign_id','1');
CREATE TABLE beamer_images (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    file TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE campaign_templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    source_campaign_id INTEGER,
    source_name TEXT,
    data TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE campaigns (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL DEFAULT '',
    -- {"type": "harptos" | "custom" | "none", "months": [{"name", "days", "festival"}], "era": ".."}
    calendar TEXT,
    -- Current date in the game world, {"y", "m", "d"} or {"text"}.
    today TEXT
, sync_url TEXT, sync_campaign_token TEXT, sync_key TEXT, sync_last_at TEXT, sync_last_error TEXT, sync_last_conflicts TEXT, sync_last_restores TEXT, sync_last_deletions TEXT, sync_last_missing TEXT, sync_content_outdated INTEGER NOT NULL DEFAULT 0);
INSERT INTO "campaigns" VALUES(1,'Altkampagne','{"type": "none"}',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0);
CREATE TABLE char_options (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,              -- classes | subclasses | races | backgrounds
    name TEXT NOT NULL,
    name_en TEXT,                    -- Open5e name; a class's name_en matches the spells' class list
    parent TEXT,                     -- subclass: English class name; subrace: its people
    is_2024 INTEGER NOT NULL DEFAULT 0,
    data TEXT NOT NULL DEFAULT '{}',
    desc TEXT,
    source TEXT NOT NULL DEFAULT 'custom',
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE characters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL,
    entry_id INTEGER REFERENCES entries(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    max_hp INTEGER NOT NULL,
    ac INTEGER NOT NULL,
    initiative_bonus INTEGER NOT NULL DEFAULT 0,
    notes TEXT,
    avatar_path TEXT,
    -- The large picture of the "Beschreibung" register, "/uploads/â€¦" (shown on the beamer too).
    image_path TEXT,
    stat_block TEXT,
    -- Changes with every save; a save that names an older value is refused (DM and player editing at once).
    updated_at TEXT,
    -- Play state, changed outside the sheet editor (players, DM, tracker, battlemap) and never touched by a
    -- sheet save. current_hp/temp_hp follow the character's combatants in every encounter of the tracker;
    -- play_state is JSON ({"slots_used": {"1": 2}, "pact_used": 1, "res_used": {"short:ki": 2}, "hd_used": 1,
    --   "ammo": [{"name": "Pfeile", "count": 20}], "inventory": [{"name": "Seil", "qty": 1, "item_id": null}]}).
    current_hp INTEGER,
    temp_hp INTEGER NOT NULL DEFAULT 0,
    play_state TEXT,
    state_updated_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
, sync_uid TEXT, sync_rev INTEGER NOT NULL DEFAULT 0, sync_base TEXT, synced_at TEXT, sync_conflict TEXT, sync_restore TEXT, sync_pictures INTEGER NOT NULL DEFAULT 0, sync_off INTEGER NOT NULL DEFAULT 0, sync_missing INTEGER NOT NULL DEFAULT 0);
INSERT INTO "characters" VALUES(1,1,2,'Aria',24,15,2,'Alte Notiz',NULL,NULL,'{"class_name": "Fighter", "level": 3, "personality_traits": "mutig"}','2026-12-21T21:40:31.124299',24,0,NULL,NULL,'2026-12-21 20:40:31','56417004-9331-4602-a683-ccde160ef6b2',0,NULL,NULL,NULL,NULL,0,0,0);
CREATE TABLE combatants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    encounter_id INTEGER NOT NULL REFERENCES encounters(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('pc','monster')),
    source TEXT NOT NULL DEFAULT 'manual',
    max_hp INTEGER NOT NULL,
    current_hp INTEGER NOT NULL,
    ac INTEGER NOT NULL,
    initiative INTEGER,
    initiative_bonus INTEGER NOT NULL DEFAULT 0,
    status_effects TEXT NOT NULL DEFAULT '[]',
    sort_order INTEGER NOT NULL DEFAULT 0,
    notes TEXT,
    avatar_path TEXT,
    stat_block TEXT,
    ref_id INTEGER,
    creature_type TEXT,
    is_boss INTEGER NOT NULL DEFAULT 0,
    is_hidden INTEGER NOT NULL DEFAULT 0,
    temp_hp INTEGER NOT NULL DEFAULT 0
);
INSERT INTO "combatants" VALUES(1,1,'Aria','pc','roster',24,24,15,NULL,2,'[]',0,NULL,NULL,'{"class_name": "Fighter", "level": 3, "personality_traits": "mutig"}',1,NULL,0,0,0);
CREATE TABLE custom_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    item_type TEXT,
    rarity TEXT,
    requires_attunement INTEGER NOT NULL DEFAULT 0,
    desc TEXT,
    source TEXT NOT NULL DEFAULT 'custom',
    avatar_path TEXT,
    stat_block TEXT,
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
INSERT INTO "custom_items" VALUES(1,'Altes Schwert','Weapon',NULL,0,'Rostig.','custom',NULL,NULL,NULL,'2026-12-21 20:40:31');
CREATE TABLE custom_monsters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    max_hp INTEGER NOT NULL,
    ac INTEGER NOT NULL,
    initiative_bonus INTEGER NOT NULL DEFAULT 0,
    challenge_rating TEXT,
    notes TEXT,
    stat_block TEXT,
    avatar_path TEXT,
    creature_type TEXT,
    source TEXT NOT NULL DEFAULT 'custom',
    verified INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
, stat_block_en TEXT);
INSERT INTO "custom_monsters" VALUES(1,'Altork',15,13,1,'1/2',NULL,NULL,NULL,NULL,'custom',1,'2026-12-21 20:40:31',NULL);
CREATE TABLE custom_spells (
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
    source TEXT NOT NULL DEFAULT 'custom',
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
INSERT INTO "custom_spells" VALUES(1,'Alter Funke','Evocation',NULL,NULL,NULL,NULL,NULL,NULL,NULL,0,0,NULL,'Es zischt.','custom',NULL,'2026-12-21 20:40:31');
CREATE TABLE documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL,
    -- "pdf", "image", "text" or "table"
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    file TEXT,
    body TEXT NOT NULL DEFAULT '',
    data TEXT NOT NULL DEFAULT '{}',
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE encounters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER REFERENCES campaigns(id),
    name TEXT NOT NULL,
    round INTEGER NOT NULL DEFAULT 1,
    current_turn_index INTEGER NOT NULL DEFAULT 0,
    current_combatant_id INTEGER,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
INSERT INTO "encounters" VALUES(1,1,'Altkampf',1,0,NULL,'active','2026-12-21 20:40:31');
CREATE TABLE entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL,
    type TEXT NOT NULL,
    name TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    secrets TEXT NOT NULL DEFAULT '',
    image TEXT,
    status TEXT NOT NULL DEFAULT '',
    parent_id INTEGER REFERENCES entries(id) ON DELETE SET NULL,
    fields TEXT NOT NULL DEFAULT '{}',
    known INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    -- Quests: in focus in the battlemap's Quests tab, and the DM's notes from the table (quests.py).
    focus INTEGER NOT NULL DEFAULT 0,
    dm_log TEXT NOT NULL DEFAULT '[]',
    -- Riddles: what happened at the table, e.g. {"hints": 2} hints given so far (riddles.py).
    play TEXT NOT NULL DEFAULT '{}'
);
INSERT INTO "entries" VALUES(1,1,'location','Kapitel 0: Einleitung','','','',NULL,'',NULL,'{"intro": true, "ddb_ref": "intro", "ddb_chapter": "Kapitel 0: Einleitung", "ddb_order": 0}',0,'2026-12-21 20:40:31','2026-12-21 20:40:31',0,'[]','{}');
INSERT INTO "entries" VALUES(2,1,'pc','Aria','','','',NULL,'',NULL,'{}',1,'2026-12-21 20:40:31','2026-12-21 20:40:31',0,'[]','{}');
INSERT INTO "entries" VALUES(3,1,'npc','Alt npc','Kurz','','',NULL,'',NULL,'{}',0,'2026-12-21 20:40:31','2026-12-21 20:40:31',0,'[]','{}');
INSERT INTO "entries" VALUES(4,1,'location','Alt location','Kurz','','',NULL,'',NULL,'{}',0,'2026-12-21 20:40:31','2026-12-21 20:40:31',0,'[]','{}');
INSERT INTO "entries" VALUES(5,1,'quest','Alt quest','Kurz','','',NULL,'',NULL,'{}',0,'2026-12-21 20:40:31','2026-12-21 20:40:31',0,'[]','{}');
CREATE TABLE events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    date TEXT,
    sort_key REAL NOT NULL DEFAULT 0,
    session_id INTEGER REFERENCES sessions(id) ON DELETE SET NULL,
    body TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE library_imports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,            -- wyrmdesk | open5e | ddb | file
    label TEXT NOT NULL,
    added INTEGER NOT NULL DEFAULT 0,
    replaced INTEGER NOT NULL DEFAULT 0,
    data TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE scenes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    map_file TEXT,
    map_w INTEGER NOT NULL DEFAULT 0,
    map_h INTEGER NOT NULL DEFAULT 0,
    -- Grid in map image pixels: size of one cell and where the first line sits.
    grid_size REAL NOT NULL DEFAULT 70,
    grid_ox REAL NOT NULL DEFAULT 0,
    grid_oy REAL NOT NULL DEFAULT 0,
    show_grid INTEGER NOT NULL DEFAULT 0,
    -- Compass on the beamer (compass 1) and where north is on the map, degrees clockwise from up.
    compass INTEGER NOT NULL DEFAULT 0,
    north INTEGER NOT NULL DEFAULT 0,
    fog_enabled INTEGER NOT NULL DEFAULT 1,
    -- Fog is an append-only list of reveal/hide shapes, replayed on a mask canvas.
    fog_ops TEXT NOT NULL DEFAULT '[]',
    -- Older fog ops flattened into a mask image in the maps folder; fog_ops apply on top of it.
    fog_base TEXT,
    -- Named polygons (rooms) that can be revealed with one click or Stream Deck button; from Wyrmforge
    -- also with outdoor (weather and daylight reach in) and darkness (the room's own, or null).
    areas TEXT NOT NULL DEFAULT '[]',
    -- Player viewport: centre in map pixels plus zoom on top of the 1-inch-per-cell scale.
    view_x REAL NOT NULL DEFAULT 0,
    view_y REAL NOT NULL DEFAULT 0,
    view_zoom REAL NOT NULL DEFAULT 1,
    -- Wall segments {id, a, b, kind: wall|door|secret|window, open, side}; walls and closed doors (also
    -- secret ones, drawn as wall) block sight, windows don't; side Â±1: blocks from one side only (vision.py).
    walls TEXT NOT NULL DEFAULT '[]',
    vision_enabled INTEGER NOT NULL DEFAULT 0,
    -- Current visibility polygons, one per vision token, recomputed whenever they can change.
    vision_polys TEXT NOT NULL DEFAULT '[]',
    -- Spell areas {id, shape: cone|circle|square|line, x, y, size, width, angle, on_player}.
    -- Sizes in feet; (x, y) is the cone tip, the line start or the circle/square centre.
    templates TEXT NOT NULL DEFAULT '[]',
    -- Battlemaps from Wyrmforge (wyrmforge field of the .uvtt): lights {id, x, y, bright, dim (feet),
    -- color, intensity, effect, on, obj}; lighting {darkness, indoorDarkness, tint, baked};
    -- weather {fog, fogColor, rain, snow, windFrom, wind, baked}; hidden_objects {id, name, x, y, w, h, rotation,
    -- image (file in the maps folder), iw, ih (its size), revealed}: left out of the map picture (traps), shown
    -- to the DM, on the beamer only once revealed; links {id, kind, x, y, to_floor, to_scene, tx, ty} stairs to another
    -- floor. building groups the floors of one map (floor_index 0 = lowest). casters {id, points, height
    -- (low|mid|high)}: objects in the map picture that throw shadows (light.js); a light's obj is its caster's id.
    lights TEXT NOT NULL DEFAULT '[]',
    lighting TEXT NOT NULL DEFAULT '{}',
    weather TEXT NOT NULL DEFAULT '{}',
    hidden_objects TEXT NOT NULL DEFAULT '[]',
    links TEXT NOT NULL DEFAULT '[]',
    casters TEXT NOT NULL DEFAULT '[]',
    building TEXT,
    floor_index INTEGER,
    floor_name TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0,
    -- The campaign the scene belongs to (campaigns.id); NULL: not assigned yet, shown in every one.
    campaign_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
, notes TEXT NOT NULL DEFAULT '[]', grid_import TEXT, grid_locked INTEGER NOT NULL DEFAULT 0);
INSERT INTO "scenes" VALUES(1,'Alter Wald',NULL,0,0,70.0,0.0,0.0,0,0,0,1,'[]',NULL,'[]',0.0,0.0,1.0,'[]',0,'[]','[]','[]','{}','{}','[]','[]','[]',NULL,NULL,NULL,1,1,'2026-12-21 20:40:31','[]',NULL,0);
CREATE TABLE sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL,
    number INTEGER NOT NULL DEFAULT 0,
    title TEXT NOT NULL,
    played_on TEXT,
    status TEXT NOT NULL DEFAULT 'planned',
    game_start TEXT,
    game_end TEXT,
    prep TEXT NOT NULL DEFAULT '',
    recap TEXT NOT NULL DEFAULT '',
    -- Notes taken at the table: [{"t": "20:15", "text": ".."}]
    log TEXT NOT NULL DEFAULT '[]',
    encounter_ids TEXT NOT NULL DEFAULT '[]',
    tracker_session_id INTEGER,
    -- Made from a chapter of a D&D Beyond adventure ("lmop/goblin-arrows#Part1GoblinArrows").
    ddb_ref TEXT,
    -- The English original, once the prep was translated (content_translate.py).
    prep_en TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
INSERT INTO "sessions" VALUES(1,1,1,'Alte Session',NULL,'planned',NULL,NULL,'','','[]','[]',NULL,NULL,NULL,'2026-12-21 20:40:31','2026-12-21 20:40:31');
CREATE TABLE sync_deleted (
    sync_uid TEXT PRIMARY KEY,
    campaign_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    present INTEGER NOT NULL DEFAULT 0,
    decided INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE sync_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL,
    character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
    label TEXT NOT NULL,
    snapshot TEXT NOT NULL
);
CREATE TABLE tokens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scene_id INTEGER NOT NULL REFERENCES scenes(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    size REAL NOT NULL DEFAULT 1,
    color TEXT NOT NULL DEFAULT '#c0392b',
    image TEXT,
    -- Link to a combatant in the combat tracker (turn highlight, dead, hidden).
    combatant_id INTEGER,
    -- Off for creatures standing on the table as a miniature.
    on_player INTEGER NOT NULL DEFAULT 1,
    -- Player token that sees: line of sight is computed from here (switched on per token, off by default).
    vision INTEGER NOT NULL DEFAULT 0,
    -- Party member: the Kampagnenbuch's character, so the token follows it from encounter to encounter.
    character_id INTEGER,
    -- Monster: the encounter it belongs to. Prepared on the map, it stays off the beamer until the
    -- tracker shows that encounter.
    encounter_id INTEGER,
    -- Darkvision in feet; NULL: as the character sheet says (senses, e.g. "Dunkelsicht 18 m").
    darkvision INTEGER
);
CREATE TABLE translations (
    source_hash TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    text_de TEXT NOT NULL,
    manual INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT
);
CREATE INDEX idx_entries_campaign ON entries(campaign_id, type);
CREATE INDEX idx_sessions_campaign ON sessions(campaign_id);
CREATE INDEX idx_events_campaign ON events(campaign_id);
CREATE INDEX idx_documents_campaign ON documents(campaign_id, sort_order);
CREATE INDEX idx_characters_campaign ON characters(campaign_id);
CREATE INDEX idx_char_options_kind ON char_options(kind);
CREATE UNIQUE INDEX idx_characters_sync_uid ON characters(sync_uid);
CREATE TRIGGER characters_sync_deleted AFTER DELETE ON characters WHEN OLD.sync_rev > 0 BEGIN INSERT OR REPLACE INTO sync_deleted (sync_uid, campaign_id, name) VALUES (OLD.sync_uid, OLD.campaign_id, OLD.name); END;
CREATE INDEX idx_combatants_encounter ON combatants(encounter_id);
CREATE INDEX idx_encounters_campaign ON encounters(campaign_id);
CREATE VIEW combatant_view AS
SELECT c.id, c.encounter_id, c.name, c.kind, c.source,
       CASE WHEN ch.id IS NULL THEN c.max_hp ELSE ch.max_hp END AS max_hp,
       CASE WHEN ch.id IS NULL THEN c.current_hp ELSE MIN(ch.max_hp, COALESCE(ch.current_hp, ch.max_hp)) END AS current_hp,
       CASE WHEN ch.id IS NULL THEN c.ac ELSE ch.ac END AS ac,
       c.initiative,
       CASE WHEN ch.id IS NULL THEN c.initiative_bonus ELSE ch.initiative_bonus END AS initiative_bonus,
       c.status_effects, c.sort_order, c.notes,
       CASE WHEN ch.id IS NULL THEN c.avatar_path
            WHEN ch.avatar_path LIKE '/uploads/%' THEN '/kb' || ch.avatar_path
            ELSE ch.avatar_path END AS avatar_path,
       CASE WHEN ch.id IS NULL THEN c.stat_block ELSE ch.stat_block END AS stat_block,
       c.ref_id, c.creature_type, c.is_boss, c.is_hidden,
       CASE WHEN ch.id IS NULL THEN c.temp_hp ELSE ch.temp_hp END AS temp_hp
FROM combatants c
LEFT JOIN characters ch ON c.source = 'roster' AND ch.id = c.ref_id;
CREATE INDEX idx_tokens_scene ON tokens(scene_id);
DELETE FROM "sqlite_sequence";
INSERT INTO "sqlite_sequence" VALUES('entries',5);
INSERT INTO "sqlite_sequence" VALUES('characters',1);
INSERT INTO "sqlite_sequence" VALUES('custom_monsters',1);
INSERT INTO "sqlite_sequence" VALUES('custom_items',1);
INSERT INTO "sqlite_sequence" VALUES('custom_spells',1);
INSERT INTO "sqlite_sequence" VALUES('sessions',1);
INSERT INTO "sqlite_sequence" VALUES('encounters',1);
INSERT INTO "sqlite_sequence" VALUES('combatants',1);
INSERT INTO "sqlite_sequence" VALUES('scenes',1);
COMMIT;
