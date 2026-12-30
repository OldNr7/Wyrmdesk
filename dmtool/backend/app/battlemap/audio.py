"""Sounds on the beamer: the library (table audio_files, files in AUDIO_DIR) and what is playing.

The server only keeps what plays (which file, since when, looping or not); every beamer page plays it itself
(player_static/audio.js). So the sound goes on through page changes, a blackout, the title screen or the beamer
reloading: the page asks again and joins at the right point. Nothing plays in this process, which may well run
in a container far from the table.

Three kinds of sound:
- music: one piece at a time, a new one takes over (the beamer fades between them);
- ambience: any number of loops together (forest, rain, wind);
- effect: played once, may overlap; not kept, a beamer that loads later doesn't play it again.

What plays is kept in memory only: after a restart everything is quiet, like a stopped player.

Scenes bring their own sound: a mood (scenes.audio, music and ambience, started by hand or when the scene
comes up on the beamer) and the weather (settings.audio_weather: rain and wind loop while the scene shows
them, thunder with each flash). Sounds of the weather carry source "weather" and come and go with it alone.
Places have a mood too (entries.audio), started by hand.

A fight lies on top (encounters.audio): its music starts with the encounter, what played before is put aside
and comes back where it was once the fight is over. A mood put up during the fight goes to what comes back.
"""
import json
import mimetypes
import re
import threading
import time

# What WebView2 (Windows app), WebKitGTK (Linux app) and the browsers all play.
AUDIO_EXTS = {"mp3", "ogg", "oga", "opus", "wav", "flac", "m4a", "webm"}
KINDS = ("music", "ambience", "effect")

# Served as audio, so the gzip middleware leaves the files alone and the browsers know what they get.
for _ext, _type in (("mp3", "audio/mpeg"), ("ogg", "audio/ogg"), ("oga", "audio/ogg"), ("opus", "audio/ogg"),
                    ("wav", "audio/wav"), ("flac", "audio/flac"), ("m4a", "audio/mp4"), ("webm", "audio/webm")):
    mimetypes.add_type(_type, f".{_ext}")

_lock = threading.Lock()
# play id -> {"play_id", "audio_id", "kind", "name", "url", "volume", "loop", "duration", "started",
#             "source" (None or "weather"), "gain" (how strong the weather is, times the file's volume)}
_playing: dict[int, dict] = {}
_next_id = 1
# The scene last seen on the beamer (shown()), to start its mood once when it comes up.
_last_shown: int | None = None
# The weather last put up (weather()): the same again changes nothing, so "stop all" keeps it quiet until
# the weather or the scene changes.
_weather_key = None
# The fight on top (combat_start): {"encounter_id", "saved": what played before, each with "elapsed"}.
_combat: dict | None = None
# Whose turn it was last (turn()): (encounter id, combatant id), to sound a monster once when its turn comes.
_turn = None


def strip_id3(data: bytes) -> bytes:
    """The MP3 without its ID3 tags (title, artist, cover picture); the sound itself stays byte for byte.

    GStreamer, which plays sound in the Linux app (WebKitGTK), crashes on MP3 files with ID3 tags
    (decodebin3: "assertion failed: (collection)", found with GStreamer 1.26). Without the tags they play."""
    # ID3v2 at the start, possibly more than one; the size is "syncsafe" (7 bits per byte), a footer adds 10.
    while len(data) >= 10 and data[:3] == b"ID3" and all(b < 0x80 for b in data[6:10]):
        size = (data[6] << 21) | (data[7] << 14) | (data[8] << 7) | data[9]
        total = 10 + size + (10 if data[5] & 0x10 else 0)
        if total > len(data):
            break
        data = data[total:]
    # ID3v1: the last 128 bytes.
    if len(data) >= 128 and data[-128:-125] == b"TAG":
        data = data[:-128]
    return data


def mood_names(conn, raw: str | None) -> str:
    """A scene's mood (scenes.audio) with the files by name instead of id, for templates and campaign files:
    the sounds themselves don't go along, another installation finds its own of the same name."""
    mood = json.loads(raw or "{}")
    names = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM audio_files")}
    out = {"auto": bool(mood.get("auto"))}
    if names.get(mood.get("music")):
        out["music_name"] = names[mood["music"]]
    out["ambience_names"] = [names[i] for i in mood.get("ambience") or [] if i in names]
    return json.dumps(out)


def mood_ids(conn, raw: str | None) -> str:
    """The other way round (mood_names): files of these names here; those not found are left out."""
    mood = json.loads(raw or "{}")
    ids: dict[str, int] = {}
    for r in conn.execute("SELECT id, name FROM audio_files ORDER BY id"):
        ids.setdefault(r["name"], r["id"])
    return json.dumps({"music": ids.get(mood.get("music_name")),
                       "ambience": [ids[n] for n in mood.get("ambience_names") or [] if n in ids],
                       "auto": bool(mood.get("auto"))})


def areas_names(conn, raw: str | None) -> str:
    """A scene's areas (rooms) with their reveal sound by name (sound_name), for templates (mood_names)."""
    names = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM audio_files")}
    areas = json.loads(raw or "[]")
    for a in areas:
        sound = a.pop("sound", None)
        if names.get(sound):
            a["sound_name"] = names[sound]
    return json.dumps(areas)


def areas_ids(conn, raw: str | None) -> str:
    """The other way round (areas_names): the sound of that name here, or none."""
    ids: dict[str, int] = {}
    for r in conn.execute("SELECT id, name FROM audio_files ORDER BY id"):
        ids.setdefault(r["name"], r["id"])
    areas = json.loads(raw or "[]")
    for a in areas:
        name = a.pop("sound_name", None)
        if name in ids:
            a["sound"] = ids[name]
        elif "sound" in a and not isinstance(a["sound"], int):
            a.pop("sound")
    return json.dumps(areas)


def monster_key(name: str) -> str:
    """A monster's sound goes with its kind, whatever its number: "Goblin 2" and "goblin" are "goblin"."""
    return re.sub(r"\s*#?\d+$", "", (name or "").strip()).strip().lower()


def file_url(file: str) -> str:
    return f"/audio/{file}"


def entry(row) -> dict:
    out = dict(row)
    out["loop"] = bool(out["loop"])
    out["url"] = file_url(out["file"])
    return out


def library(conn) -> list[dict]:
    rows = conn.execute("SELECT * FROM audio_files ORDER BY kind, sort_order, name COLLATE NOCASE, id").fetchall()
    return [entry(r) for r in rows]


def _expire(now: float) -> None:
    """Pieces that don't loop are over once their length has passed."""
    for play_id, p in list(_playing.items()):
        if not p["loop"] and p["duration"] and now > p["started"] + p["duration"] + 1:
            del _playing[play_id]


def is_playing(audio_id: int) -> bool:
    with _lock:
        _expire(time.time())
        return any(p["audio_id"] == audio_id for p in _playing.values())


def _new(item: dict, kind: str, now: float, source: str | None = None, gain: float = 1.0,
         loop: bool | None = None) -> dict:
    global _next_id
    play_id = _next_id
    _next_id += 1
    return {"play_id": play_id, "audio_id": item["id"], "kind": kind, "name": item["name"], "url": item["url"],
            "volume": round(item["volume"] * gain, 3), "loop": item["loop"] if loop is None else loop,
            "duration": item["duration"], "started": now, "source": source, "gain": gain}


def _start(item: dict, now: float) -> dict | None:
    """play() without the lock."""
    p = _new(item, item["kind"], now)
    if item["kind"] == "effect":
        return p
    if item["kind"] == "music":
        if any(v["audio_id"] == item["id"] for v in _playing.values() if v["kind"] == "music"):
            return None  # this piece is on already, it goes on
        for other in [k for k, v in _playing.items() if v["kind"] == "music"]:
            del _playing[other]
    elif any(v["audio_id"] == item["id"] for v in _playing.values()):
        return None  # this ambience is on already
    _playing[p["play_id"]] = p
    return None


def play(item: dict) -> dict | None:
    """Start a sound. Returns the effect to send once (effects aren't kept), else None."""
    now = time.time()
    with _lock:
        _expire(now)
        return _start(item, now)


def effect(item: dict) -> dict:
    """Play a file once as an effect, whatever kind it is (thunder with the lightning)."""
    return _new(item, "effect", time.time(), loop=False)


def _mood(music: dict | None, ambience: list[dict] | None, now: float) -> None:
    """mood() without the lock. ambience None: the ambience playing now stays."""
    if ambience is not None:
        keep = {a["id"] for a in ambience}
        for k in [k for k, v in _playing.items()
                  if v["kind"] == "ambience" and v["source"] is None and v["audio_id"] not in keep]:
            del _playing[k]
    if music is not None:
        _start(music, now)
    for a in ambience or []:
        _start({**a, "kind": "ambience", "loop": True}, now)


def _ours(kinds=("music", "ambience")) -> list[int]:
    """What the DM, scenes and places play of these kinds (not the weather): what a fight puts aside."""
    return [k for k, v in _playing.items() if v["source"] is None and v["kind"] in kinds]


def mood(music: dict | None, ambience: list[dict]) -> None:
    """Put up a mood (scene, place): its music takes over (none: the music plays on), its ambience replaces the
    ambience playing now. What the weather plays stays, it follows the weather alone. During a fight it is
    what comes back after it."""
    now = time.time()
    with _lock:
        _expire(now)
        if _combat is None:
            _mood(music, ambience, now)
            return
        # What the fight covers is put up out of sight, on what it put aside; the rest plays on as it is.
        kinds = _combat["kinds"]
        fight = {k: _playing.pop(k) for k in _ours(kinds)}
        for p in _combat["saved"]:
            p = {**p, "started": now - p["elapsed"]}
            _playing[p["play_id"]] = p
        _mood(music, ambience, now)
        _combat["saved"] = [_aside(k, now) for k in _ours(kinds)]
        _playing.update(fight)


def _aside(play_id: int, now: float) -> dict:
    p = _playing.pop(play_id)
    return {**p, "elapsed": now - p["started"]}


def combat_start(encounter_id: int, music: dict | None, ambience: list[dict]) -> bool:
    """A fight begins: what it brings (music, ambience) goes on top, what played of these kinds before is put
    aside; a kind it brings nothing of plays on (the forest under the fight music). False if this fight is on
    already."""
    global _combat
    now = time.time()
    kinds = tuple(k for k, has in (("music", music), ("ambience", ambience)) if has)
    with _lock:
        _expire(now)
        if _combat is not None:
            if _combat["encounter_id"] == encounter_id:
                return False
            # Another fight follows: what came before the first still comes back after.
            for k in _ours(_combat["kinds"]):
                del _playing[k]
            for p in _combat["saved"]:
                p = {**p, "started": now - p["elapsed"]}
                _playing[p["play_id"]] = p
        _combat = {"encounter_id": encounter_id, "kinds": kinds, "saved": [_aside(k, now) for k in _ours(kinds)]}
        _mood(music, ambience or None, now)
        return True


def combat_end() -> bool:
    """The fight is over: its sound goes, what played before comes back where it was. False if none was on."""
    global _combat
    now = time.time()
    with _lock:
        if _combat is None:
            return False
        for k in _ours(_combat["kinds"]):
            del _playing[k]
        for p in _combat["saved"]:
            p = {k: v for k, v in p.items() if k != "elapsed"} | {"started": now - p["elapsed"]}
            _playing[p["play_id"]] = p
        _combat = None
        return True


def turn(encounter_id: int | None, combatant_id: int | None) -> bool:
    """Whose turn it is now; True if the turn just passed to another in the same fight (not when the fight
    is new on the display, nor the first time after a restart)."""
    global _turn
    with _lock:
        before, _turn = _turn, (encounter_id, combatant_id)
        return (before is not None and combatant_id is not None and before[0] == encounter_id
                and before[1] != combatant_id)


def combat_id() -> int | None:
    with _lock:
        return _combat["encounter_id"] if _combat else None


def weather(sounds: dict[int, tuple[dict, float]]) -> bool:
    """The weather of the scene on the beamer: file id -> (file, strength 0..1) of what should loop now.
    Returns whether anything changed."""
    global _weather_key
    now = time.time()
    changed = False
    key = sorted((audio_id, gain, item["volume"]) for audio_id, (item, gain) in sounds.items())
    with _lock:
        if key == _weather_key:
            return False
        _weather_key = key
        for k, v in list(_playing.items()):
            if v["source"] == "weather" and v["audio_id"] not in sounds:
                del _playing[k]
                changed = True
        for audio_id, (item, gain) in sounds.items():
            ours = [v for v in _playing.values() if v["audio_id"] == audio_id and v["source"] == "weather"]
            if ours:
                p = ours[0]
                if p["gain"] != gain:
                    p.update(gain=gain, volume=round(item["volume"] * gain, 3))
                    changed = True
            elif not any(v["audio_id"] == audio_id for v in _playing.values()):
                # Not when the DM plays the same loop by hand already.
                p = _new(item, "ambience", now, source="weather", gain=gain, loop=True)
                _playing[p["play_id"]] = p
                changed = True
    return changed


def shown(scene_id: int | None) -> bool:
    """The scene on the beamer is scene_id now; True if it just came up (another one, or none, before)."""
    global _last_shown
    with _lock:
        came_up = scene_id is not None and scene_id != _last_shown
        _last_shown = scene_id
        return came_up


def stop(audio_id: int) -> bool:
    with _lock:
        ids = [k for k, v in _playing.items() if v["audio_id"] == audio_id]
        for k in ids:
            del _playing[k]
        return bool(ids)


def stop_all() -> None:
    """Everything quiet, the weather too (it comes back when the weather or the scene changes), and nothing
    comes back after a fight."""
    global _combat
    with _lock:
        _playing.clear()
        _combat = None


def reset() -> None:
    """As after a restart (tests)."""
    global _last_shown, _weather_key, _combat, _turn
    with _lock:
        _playing.clear()
        _last_shown = None
        _weather_key = None
        _combat = None
        _turn = None


def changed(item: dict) -> None:
    """Name, volume or loop of a file changed: what plays of it follows."""
    with _lock:
        for p in _playing.values():
            if p["audio_id"] == item["id"]:
                p.update(name=item["name"], volume=round(item["volume"] * p["gain"], 3),
                         loop=True if p["source"] == "weather" else item["loop"])


def state(levels: dict, duck: float = 1.0) -> dict:
    """What the beamer plays. "now" is the server's clock, so a beamer works out where a piece is without
    relying on its own clock being right."""
    now = time.time()
    with _lock:
        _expire(now)
        playing = sorted(_playing.values(), key=lambda p: p["play_id"])
        return {"levels": levels, "duck": duck, "playing": [dict(p) for p in playing], "now": now,
                "combat": _combat["encounter_id"] if _combat else None}
