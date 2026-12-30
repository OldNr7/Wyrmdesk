CREATE TABLE IF NOT EXISTS scenes (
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
    -- secret ones, drawn as wall) block sight, windows don't; side ±1: blocks from one side only (vision.py).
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
    -- Sound of the scene (audio.py), its "mood": {music: audio_files.id or null, ambience: [ids], auto: start it
    -- when the scene comes up on the beamer}.
    audio TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS tokens (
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

CREATE INDEX IF NOT EXISTS idx_tokens_scene ON tokens(scene_id);

-- Images the DM can show on the beamer instead of a battlemap, e.g. while nothing is on the table.
CREATE TABLE IF NOT EXISTS beamer_images (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    file TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Sounds the beamer plays (audio.py), shared by all campaigns like the beamer images. kind: music (one piece
-- at a time), ambience (several loops together) or effect (once, may overlap). volume 0..1 of the file itself;
-- duration in seconds as the browser measured it on import, NULL if it couldn't.
CREATE TABLE IF NOT EXISTS audio_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    file TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'music',
    volume REAL NOT NULL DEFAULT 1.0,
    loop INTEGER NOT NULL DEFAULT 0,
    duration REAL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
