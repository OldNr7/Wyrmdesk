"""Battlemap: sounds on the beamer (battlemap/audio.py): library, what plays, Stream Deck, files."""

from app import main as kb_main
from app.battlemap import audio, live
from app.battlemap.db import AUDIO_DIR, get_conn

# An MP3 frame header and some bytes of "sound"; enough for the server, which never decodes anything.
FRAMES = b"\xff\xfb\x90\x64" + bytes(range(256)) * 4


def id3v2(payload: bytes = b"TIT2\x00\x00\x00\x05\x00\x00\x03Wald") -> bytes:
    size = len(payload)
    syncsafe = bytes([(size >> 21) & 0x7F, (size >> 14) & 0x7F, (size >> 7) & 0x7F, size & 0x7F])
    return b"ID3\x03\x00\x00" + syncsafe + payload


def id3v1() -> bytes:
    return (b"TAG" + b"Wald".ljust(30, b"\x00")).ljust(128, b"\x00")


def upload(client, name="Wald", kind="ambience", filename="Wald_Tag.mp3", body=None, **params):
    r = client.post("/map/api/audio", params={"filename": filename, "name": name, "kind": kind, **params},
                    content=FRAMES if body is None else body)
    assert r.status_code == 200, r.text
    return r.json()


def playing(client) -> list[dict]:
    return client.get("/map/api/audio").json()["state"]["playing"]


def test_strip_id3_keeps_the_sound():
    assert audio.strip_id3(id3v2() + FRAMES + id3v1()) == FRAMES
    # Two tags in a row, and one with a footer.
    footer = bytearray(id3v2())
    footer[5] |= 0x10
    assert audio.strip_id3(id3v2() + bytes(footer) + b"3DI" + b"\x00" * 7 + FRAMES) == FRAMES
    # Nothing to strip, or a broken size: left as it is.
    assert audio.strip_id3(FRAMES) == FRAMES
    broken = b"ID3\x03\x00\x00\x00\x00\x00\xff" + FRAMES
    assert audio.strip_id3(broken) == broken


def test_upload_strips_tags_and_lists_the_library(client):
    item = upload(client, body=id3v2() + FRAMES + id3v1(), duration=600)
    assert item["name"] == "Wald" and item["kind"] == "ambience" and item["loop"] is True
    assert item["duration"] == 600 and item["url"] == f"/audio/{item['file']}"
    assert (AUDIO_DIR / item["file"]).read_bytes() == FRAMES

    effect = upload(client, name="", kind="effect", filename="Donner_laut.ogg", body=b"OggS" + FRAMES)
    assert effect["name"] == "Donner laut" and effect["loop"] is False
    # Only MP3 loses its tags; other formats stay as they came.
    assert (AUDIO_DIR / effect["file"]).read_bytes() == b"OggS" + FRAMES

    files = client.get("/map/api/audio").json()["files"]
    assert [f["name"] for f in files] == ["Wald", "Donner laut"]

    assert client.post("/map/api/audio", params={"filename": "x.exe"}, content=FRAMES).status_code == 400
    assert client.post("/map/api/audio", params={"filename": "x.mp3"}, content=b"").status_code == 400
    assert client.post("/map/api/audio", params={"filename": "x.mp3", "kind": "laut"}, content=FRAMES).status_code == 422


def test_music_takes_over_ambience_adds_up_effects_are_sent_once(client):
    forest = upload(client, "Wald", "ambience")
    rain = upload(client, "Regen", "ambience")
    calm = upload(client, "Ruhe", "music")
    fight = upload(client, "Kampf", "music")
    thunder = upload(client, "Donner", "effect")

    for item in (forest, rain, calm):
        assert client.post(f"/map/api/audio/{item['id']}/play").json()["playing"] is True
    # The same ambience twice is still one loop.
    client.post(f"/map/api/audio/{forest['id']}/play")
    assert sorted(p["name"] for p in playing(client)) == ["Regen", "Ruhe", "Wald"]

    client.post(f"/map/api/audio/{fight['id']}/play")
    assert sorted(p["name"] for p in playing(client)) == ["Kampf", "Regen", "Wald"]

    client.post(f"/map/api/audio/{thunder['id']}/play")
    assert "Donner" not in [p["name"] for p in playing(client)]

    # toggle: stops what plays, starts what doesn't; an effect always plays.
    assert client.post(f"/map/api/audio/{rain['id']}/toggle").json()["playing"] is False
    assert client.post(f"/map/api/audio/{rain['id']}/toggle").json()["playing"] is True
    assert client.post(f"/map/api/audio/{thunder['id']}/toggle").json()["playing"] is True

    client.post(f"/map/api/audio/{fight['id']}/stop")
    assert sorted(p["name"] for p in playing(client)) == ["Regen", "Wald"]
    client.post("/map/api/audio-stop-all")
    assert playing(client) == []
    assert client.post("/map/api/audio/999/play").status_code == 404


def test_beamer_gets_what_plays_and_the_effect_once(client, public):
    forest = upload(client, "Wald", "ambience")
    thunder = upload(client, "Donner", "effect")
    with public.websocket_connect("/beamer/ws") as ws:
        assert ws.receive_json()["type"] == "build"
        first = ws.receive_json()
        assert first["type"] == "state" and first["state"]["audio"]["playing"] == []

        client.post(f"/map/api/audio/{forest['id']}/play")
        msg = ws.receive_json()
        assert msg["type"] == "audio"
        [p] = msg["audio"]["playing"]
        assert p["name"] == "Wald" and p["loop"] is True and p["url"] == forest["url"]
        assert msg["audio"]["now"] >= p["started"]

        client.post(f"/map/api/audio/{thunder['id']}/play")
        assert ws.receive_json()["type"] == "audio"
        msg = ws.receive_json()
        assert msg["type"] == "audio-effect" and msg["effect"]["name"] == "Donner"

    # A beamer that loads later (or reloads) joins what plays, but doesn't repeat the effect.
    state = public.get("/beamer/api/state").json()["audio"]
    assert [p["name"] for p in state["playing"]] == ["Wald"]


def test_pieces_end_after_their_length_loops_never(client, monkeypatch):
    once = upload(client, "Fanfare", "music", duration=30)
    client.patch(f"/map/api/audio/{once['id']}", json={"loop": False})
    forest = upload(client, "Wald", "ambience", duration=30)
    client.post(f"/map/api/audio/{once['id']}/play")
    client.post(f"/map/api/audio/{forest['id']}/play")

    now = audio.time.time()
    monkeypatch.setattr(audio.time, "time", lambda: now + 60)
    assert [p["name"] for p in playing(client)] == ["Wald"]


def test_edit_and_delete(client):
    item = upload(client, "Wald", "ambience")
    client.post(f"/map/api/audio/{item['id']}/play")

    r = client.patch(f"/map/api/audio/{item['id']}", json={"name": "Wald bei Tag", "volume": 0.5})
    assert r.status_code == 200 and r.json()["name"] == "Wald bei Tag"
    [p] = playing(client)
    assert p["name"] == "Wald bei Tag" and p["volume"] == 0.5

    assert client.patch(f"/map/api/audio/{item['id']}", json={"volume": 2}).status_code == 422
    # Another kind plays by other rules: it stops.
    client.patch(f"/map/api/audio/{item['id']}", json={"kind": "music"})
    assert playing(client) == []

    client.post(f"/map/api/audio/{item['id']}/play")
    assert client.delete(f"/map/api/audio/{item['id']}").status_code == 200
    assert playing(client) == []
    assert not (AUDIO_DIR / item["file"]).exists()
    assert client.get("/map/api/audio").json()["files"] == []


def test_levels(client):
    assert client.get("/map/api/settings").json()["audio_levels"] == {"music": 0.8, "ambience": 0.8, "effect": 1.0}
    r = client.patch("/map/api/audio-levels", json={"music": 0.3})
    assert r.json() == {"music": 0.3, "ambience": 0.8, "effect": 1.0}
    assert client.patch("/map/api/audio-levels", json={"music": 1.5}).status_code == 422
    with get_conn() as conn:
        assert live.player_payload(conn)["audio"]["levels"]["music"] == 0.3


def test_stream_deck(client):
    forest = upload(client, "Wald", "ambience")
    r = client.get(f"/map/api/remote/audio/toggle/{forest['id']}")
    assert r.json() == {"ok": True, "name": "Wald", "playing": True}
    assert client.post(f"/map/api/remote/audio/toggle/{forest['id']}").json()["playing"] is False
    assert client.get(f"/map/api/remote/audio/play/{forest['id']}").json()["playing"] is True
    assert client.get(f"/map/api/remote/audio/stop/{forest['id']}").json()["playing"] is False
    client.get(f"/map/api/remote/audio/play/{forest['id']}")
    assert client.get("/map/api/remote/audio/stop-all").json() == {"ok": True}
    assert playing(client) == []

    assert client.get("/map/api/remote/audio/volume/music/down").json() == {"ok": True, "music": 0.7}
    assert client.get("/map/api/remote/audio/volume/effect/up").json() == {"ok": True, "effect": 1.0}
    assert client.get("/map/api/remote/audio/volume/music/up?step=0.05").json()["music"] == 0.75
    assert client.get("/map/api/remote/audio/volume/laut/up").status_code == 404
    assert client.get("/map/api/remote/audio/volume/music/seitwaerts").status_code == 404
    assert client.get("/map/api/remote/audio/toggle/999").status_code == 404


def test_files_served_to_the_beamer_in_pieces(client, public):
    item = upload(client, "Wald", "ambience")
    r = public.get(item["url"], headers={"Range": "bytes=4-9"})
    assert r.status_code == 206 and r.content == FRAMES[4:10]
    assert r.headers["content-type"] == "audio/mpeg"
    assert client.get(item["url"]).content == FRAMES


def test_sounds_go_into_the_backup():
    assert kb_main.BACKUP_FOLDERS["audio"] == AUDIO_DIR


# ---------- Etappe 2: a scene's sound ----------

def scene(client, name="Wald") -> dict:
    return client.post("/map/api/scenes", json={"name": name}).json()


def show(client, scene_id):
    assert client.patch("/map/api/settings", json={"active_scene_id": scene_id}).status_code == 200


def names(client) -> list[tuple]:
    return sorted((p["name"], p["kind"], p.get("source")) for p in playing(client))


def test_mood_starts_when_the_scene_comes_up_and_replaces_ambience(client):
    music = upload(client, "Erkundung", kind="music")
    forest = upload(client, "Wald")
    birds = upload(client, "Vögel")
    cave = upload(client, "Tropfen")
    wald, hoehle, stumm = scene(client, "Wald"), scene(client, "Höhle"), scene(client, "Stumm")
    r = client.patch(f"/map/api/scenes/{wald['id']}/audio",
                     json={"music": music["id"], "ambience": [forest["id"], birds["id"], forest["id"]], "auto": True})
    assert r.json() == {"music": music["id"], "ambience": [forest["id"], birds["id"]], "auto": True}
    client.patch(f"/map/api/scenes/{hoehle['id']}/audio", json={"ambience": [cave["id"]], "auto": True})
    assert client.get(f"/map/api/scenes/{wald['id']}").json()["audio"]["music"] == music["id"]
    # Unknown sounds aren't taken.
    assert client.patch(f"/map/api/scenes/{wald['id']}/audio", json={"music": 999}).status_code == 404

    show(client, wald["id"])
    assert names(client) == [("Erkundung", "music", None), ("Vögel", "ambience", None), ("Wald", "ambience", None)]
    started = {p["name"]: p["started"] for p in playing(client)}
    # The same scene again (another setting changed): nothing starts over.
    client.patch("/map/api/settings", json={"blackout": True})
    assert {p["name"]: p["started"] for p in playing(client)} == started
    # The cave has no music: the music goes on, its ambience replaces the forest.
    show(client, hoehle["id"])
    assert names(client) == [("Erkundung", "music", None), ("Tropfen", "ambience", None)]
    # A scene without a mood leaves the sound alone.
    show(client, stumm["id"])
    assert names(client) == [("Erkundung", "music", None), ("Tropfen", "ambience", None)]


def test_mood_by_hand_and_from_the_stream_deck(client):
    forest = upload(client, "Wald")
    wald = scene(client)
    client.patch(f"/map/api/scenes/{wald['id']}/audio", json={"ambience": [forest["id"]]})
    show(client, wald["id"])
    assert playing(client) == []  # not set to start by itself
    r = client.post(f"/map/api/scenes/{wald['id']}/mood")
    assert r.json()["ambience"] == ["Wald"] and names(client) == [("Wald", "ambience", None)]
    client.get("/map/api/remote/audio/stop-all")
    assert client.get("/map/api/remote/audio/mood/scene").json()["ambience"] == ["Wald"]
    leer = scene(client, "Leer")
    assert client.post(f"/map/api/scenes/{leer['id']}/mood").status_code == 409


def test_weather_plays_rain_and_wind_as_strong_as_they_are(client):
    rain = upload(client, "Regen")
    wind = upload(client, "Wind")
    wald = scene(client)
    show(client, wald["id"])
    assert client.patch("/map/api/audio-weather", json={"rain": rain["id"], "wind": wind["id"]}).status_code == 200
    assert playing(client) == []  # no weather in this scene
    client.patch(f"/map/api/scenes/{wald['id']}/weather", json={"rain": 1.0, "wind": 0})
    assert [(p["name"], p["volume"], p["loop"]) for p in playing(client)] == [("Regen", 1.0, True)]
    client.patch(f"/map/api/scenes/{wald['id']}/weather", json={"rain": 0.2, "wind": 0.6})
    got = {p["name"]: p for p in playing(client)}
    assert got["Regen"]["volume"] == 0.48 and got["Wind"]["volume"] == 0.74
    assert {p["source"] for p in got.values()} == {"weather"}
    # "Stop all" keeps the weather quiet until it changes.
    client.get("/map/api/remote/audio/stop-all")
    client.get("/map/api/remote/fog/undo")
    assert playing(client) == []
    client.patch(f"/map/api/scenes/{wald['id']}/weather", json={"rain": 0.5})
    assert {p["name"] for p in playing(client)} == {"Regen", "Wind"}
    # Another scene, or a picture on the beamer: the weather sounds go.
    trocken = scene(client, "Trocken")
    show(client, trocken["id"])
    assert playing(client) == []
    show(client, wald["id"])
    assert {p["name"] for p in playing(client)} == {"Regen", "Wind"}
    # A mood doesn't stop the weather.
    cave = upload(client, "Tropfen")
    client.patch(f"/map/api/scenes/{wald['id']}/audio", json={"ambience": [cave["id"]]})
    client.post(f"/map/api/scenes/{wald['id']}/mood")
    assert {p["name"] for p in playing(client)} == {"Regen", "Wind", "Tropfen"}


def test_thunder_with_the_lightning(client, public):
    thunder = upload(client, "Donner", kind="ambience")
    client.patch("/map/api/audio-weather", json={"thunder": thunder["id"]})
    with public.websocket_connect("/beamer/ws") as ws:
        assert ws.receive_json()["type"] == "build"
        ws.receive_json()
        client.get("/map/api/remote/lightning")
        seen = [ws.receive_json() for _ in range(3)]
    effects = [m["effect"] for m in seen if m["type"] == "audio-effect"]
    assert len(effects) == 1 and effects[0]["name"] == "Donner" and effects[0]["kind"] == "effect"
    assert effects[0]["loop"] is False
    assert playing(client) == []


def test_deleted_sound_leaves_moods_and_weather(client):
    forest = upload(client, "Wald")
    rain = upload(client, "Regen")
    wald = scene(client)
    client.patch(f"/map/api/scenes/{wald['id']}/audio", json={"music": None, "ambience": [forest["id"], rain["id"]]})
    client.patch("/map/api/audio-weather", json={"rain": rain["id"]})
    client.delete(f"/map/api/audio/{rain['id']}")
    assert client.get(f"/map/api/scenes/{wald['id']}").json()["audio"]["ambience"] == [forest["id"]]
    assert client.get("/map/api/settings").json()["audio_weather"]["rain"] is None


def test_mood_goes_through_templates_by_name(client, campaign):
    forest = upload(client, "Wald")
    music = upload(client, "Erkundung", kind="music")
    wald = scene(client)
    client.patch(f"/map/api/scenes/{wald['id']}", json={"campaign_id": campaign["id"]})
    client.patch(f"/map/api/scenes/{wald['id']}/audio",
                 json={"music": music["id"], "ambience": [forest["id"]], "auto": True})
    tpl = client.post(f"/api/campaigns/{campaign['id']}/templates", json={"name": "Mit Klang"}).json()
    data = client.get(f"/api/templates/{tpl['id']}/export").content
    # Elsewhere the forest has another id, the music isn't there at all.
    client.delete(f"/map/api/audio/{music['id']}")
    client.delete(f"/map/api/audio/{forest['id']}")
    other = upload(client, "Wald")
    imported = client.post("/api/templates/import", content=data).json()
    cid = client.post(f"/api/templates/{imported['id']}/campaigns", json={"name": "Neu"}).json()["id"]
    with get_conn() as conn:
        raw = conn.execute("SELECT audio FROM scenes WHERE campaign_id = ?", (cid,)).fetchone()["audio"]
    import json
    assert json.loads(raw) == {"music": None, "ambience": [other["id"]], "auto": True}


# ---------- Etappe 3: places and fights ----------

def place(client, campaign, name, parent=None) -> dict:
    r = client.post("/api/entries", json={"campaign_id": campaign["id"], "type": "place", "name": name,
                                         **({"parent_id": parent["id"]} if parent else {})})
    assert r.status_code == 200, r.text
    return r.json()


def test_place_mood_and_what_lies_in_it(client, campaign):
    town_music = upload(client, "Marktplatz", kind="music")
    tavern_noise = upload(client, "Gemurmel")
    town = place(client, campaign, "Phandalin")
    inn = place(client, campaign, "Steinhügel-Gasthaus", town)
    cellar = place(client, campaign, "Keller", inn)
    detail = client.get(f"/map/api/lookup-story/{cellar['id']}").json()
    assert detail["audio"] == {"music": None, "ambience": []} and detail["audio_from"] is None
    assert client.post(f"/map/api/lookup-story/{cellar['id']}/mood").status_code == 409

    r = client.patch(f"/map/api/lookup-story/{town['id']}/audio", json={"music": town_music["id"]})
    assert r.json()["audio"] == {"music": town_music["id"], "ambience": []}
    client.patch(f"/map/api/lookup-story/{inn['id']}/audio", json={"ambience": [tavern_noise["id"]]})
    # The cellar takes the inn's, the inn its own.
    detail = client.get(f"/map/api/lookup-story/{cellar['id']}").json()
    assert detail["audio_from"]["name"] == "Steinhügel-Gasthaus"
    r = client.get(f"/map/api/remote/audio/mood/place/{cellar['id']}")
    assert r.json()["from"] == "Steinhügel-Gasthaus" and r.json()["ambience"] == ["Gemurmel"]
    assert names(client) == [("Gemurmel", "ambience", None)]
    client.post(f"/map/api/lookup-story/{town['id']}/mood")
    assert names(client) == [("Marktplatz", "music", None)]  # its ambience (none) replaces the murmur
    # Only places and chapters, only of this campaign.
    npc = client.post("/api/entries", json={"campaign_id": campaign["id"], "type": "npc", "name": "Toblen"}).json()
    assert client.patch(f"/map/api/lookup-story/{npc['id']}/audio", json={"music": None}).status_code == 404
    assert "audio" not in client.get(f"/map/api/lookup-story/{npc['id']}").json()


def _shown_encounter(client, campaign, name="Goblins") -> int:
    from app.battlemap import tracker as map_tracker
    enc = client.post("/tracker/api/encounters", json={"campaign_id": campaign["id"], "name": name}).json()
    client.put("/tracker/api/display/encounter", json={"encounter_id": enc["id"]})
    map_tracker.state["encounter_id"] = enc["id"]
    map_tracker.state["ok"] = True
    return enc["id"]


def test_fight_music_on_top_and_back_where_it_was(client, campaign, monkeypatch):
    from app.battlemap import tracker as map_tracker
    clock = [1000.0]
    monkeypatch.setattr(audio.time, "time", lambda: clock[0])
    explore = upload(client, "Erkundung", kind="music")
    forest = upload(client, "Wald")
    fight = upload(client, "Kampf", kind="music")
    client.post(f"/map/api/audio/{explore['id']}/play")
    client.post(f"/map/api/audio/{forest['id']}/play")
    clock[0] += 30

    enc_id = _shown_encounter(client, campaign)
    assert client.get("/map/api/tracker/audio").json() == {"encounter_id": enc_id, "audio": {"music": None, "ambience": []}}
    # Without fight music, starting the encounter changes nothing; by hand it says so.
    client.post("/map/api/tracker/start")
    assert names(client) == [("Erkundung", "music", None), ("Wald", "ambience", None)]
    assert client.post("/map/api/tracker/audio/start").status_code == 409

    client.patch("/map/api/tracker/audio", json={"music": fight["id"]})
    client.post("/map/api/tracker/start")
    state = client.get("/map/api/audio").json()["state"]
    assert state["combat"] == enc_id
    # Its ambience is none: the forest goes on under the fight.
    assert names(client) == [("Kampf", "music", None), ("Wald", "ambience", None)]
    clock[0] += 100
    # A scene's mood during the fight: what the fight covers (music) comes back after it, the rest
    # (ambience) changes right away.
    cave = upload(client, "Tropfen")
    calm = upload(client, "Ruhe", kind="music")
    wald = scene(client)
    client.patch(f"/map/api/scenes/{wald['id']}/audio", json={"music": calm["id"], "ambience": [cave["id"]]})
    client.post(f"/map/api/scenes/{wald['id']}/mood")
    assert names(client) == [("Kampf", "music", None), ("Tropfen", "ambience", None)]

    # The encounter leaves the display: back to before, the music where it stopped.
    client.put("/tracker/api/display/encounter", json={"encounter_id": None})
    map_tracker.state["encounter_id"] = None
    import asyncio
    asyncio.run(live.notify_tracker())
    back = {p["name"]: p for p in playing(client)}
    assert set(back) == {"Ruhe", "Tropfen"} and client.get("/map/api/audio").json()["state"]["combat"] is None
    # A second fight right after (without the first ending): the first's "before" still comes back.
    client.post(f"/map/api/audio/{explore['id']}/play")
    clock[0] += 20
    enc2 = _shown_encounter(client, campaign, "Wölfe")
    client.patch("/map/api/tracker/audio", json={"music": fight["id"]})
    client.post("/map/api/tracker/start")
    clock[0] += 40
    enc3 = _shown_encounter(client, campaign, "Oger")
    client.patch("/map/api/tracker/audio", json={"music": calm["id"]})
    client.post("/map/api/tracker/start")
    assert client.get("/map/api/audio").json()["state"]["combat"] == enc3 != enc2
    client.post("/map/api/tracker/audio/end")
    back = {p["name"]: p for p in playing(client)}
    # Exploration picks up where it was when the first fight began (20 s in).
    assert set(back) == {"Erkundung", "Tropfen"} and back["Erkundung"]["started"] == clock[0] - 20


def test_fight_music_from_the_stream_deck(client, campaign):
    fight = upload(client, "Kampf", kind="music")
    explore = upload(client, "Erkundung", kind="music")
    client.post(f"/map/api/audio/{explore['id']}/play")
    _shown_encounter(client, campaign)
    client.patch("/map/api/tracker/audio", json={"music": fight["id"]})
    assert client.get("/map/api/remote/audio/combat/start").json()["music"] == "Kampf"
    assert names(client) == [("Kampf", "music", None)]
    client.get("/map/api/remote/audio/combat/end")
    assert names(client) == [("Erkundung", "music", None)]
    # Stop all: nothing comes back after the fight.
    client.get("/map/api/remote/audio/combat/start")
    client.get("/map/api/remote/audio/stop-all")
    client.get("/map/api/remote/audio/combat/end")
    assert playing(client) == []


def test_place_and_fight_moods_through_templates(client, campaign):
    forest = upload(client, "Wald")
    fight = upload(client, "Kampf", kind="music")
    town = place(client, campaign, "Phandalin")
    client.patch(f"/map/api/lookup-story/{town['id']}/audio", json={"ambience": [forest["id"]]})
    enc = client.post("/tracker/api/encounters", json={"campaign_id": campaign["id"], "name": "Goblins"}).json()
    with get_conn() as conn:
        conn.execute("UPDATE encounters SET audio = ? WHERE id = ?", ('{"music": %d, "ambience": []}' % fight["id"], enc["id"]))
    tpl = client.post(f"/api/campaigns/{campaign['id']}/templates", json={"name": "Mit Klang"}).json()
    cid = client.post(f"/api/templates/{tpl['id']}/campaigns", json={"name": "Neu"}).json()["id"]
    import json
    with get_conn() as conn:
        e = conn.execute("SELECT audio FROM entries WHERE campaign_id = ? AND name = 'Phandalin'", (cid,)).fetchone()
        f = conn.execute("SELECT audio FROM encounters WHERE campaign_id = ?", (cid,)).fetchone()
    assert json.loads(e["audio"])["ambience"] == [forest["id"]]
    assert json.loads(f["audio"])["music"] == fight["id"]
    # A deleted sound leaves them.
    client.delete(f"/map/api/audio/{fight['id']}")
    with get_conn() as conn:
        assert all(json.loads(r["audio"]).get("music") is None for r in conn.execute("SELECT audio FROM encounters"))


# ---------- Etappe 4: rooms, monsters, ducking ----------

def test_room_sound_when_revealed_on_the_beamer(client, public):
    door = upload(client, "Tür knarrt", kind="effect")
    drip = upload(client, "Tropfen")
    wald = scene(client)
    for name in ("Gang", "Grotte"):
        client.post(f"/map/api/scenes/{wald['id']}/areas", json={"name": name, "points": [[0, 0], [10, 0], [10, 10]]})
    gang, grotte = client.get(f"/map/api/scenes/{wald['id']}").json()["areas"]
    assert client.patch(f"/map/api/scenes/{wald['id']}/areas/{gang['id']}", json={"sound": door["id"]}).json()["sound"] == door["id"]
    client.patch(f"/map/api/scenes/{wald['id']}/areas/{grotte['id']}", json={"sound": drip["id"]})
    assert client.patch(f"/map/api/scenes/{wald['id']}/areas/{gang['id']}", json={"sound": 999}).status_code == 404
    # Not on the beamer: silent.
    client.post(f"/map/api/scenes/{wald['id']}/areas/{grotte['id']}/reveal")
    assert playing(client) == []
    show(client, wald["id"])
    with public.websocket_connect("/beamer/ws") as ws:
        assert ws.receive_json()["type"] == "build"
        ws.receive_json()
        client.post(f"/map/api/scenes/{wald['id']}/areas/{gang['id']}/reveal")
        seen = [ws.receive_json() for _ in range(3)]
    assert [m["effect"]["name"] for m in seen if m["type"] == "audio-effect"] == ["Tür knarrt"]
    client.get("/map/api/remote/area/2")
    assert names(client) == [("Tropfen", "ambience", None)]
    # Gone with the sound.
    client.delete(f"/map/api/audio/{door['id']}")
    assert client.get(f"/map/api/scenes/{wald['id']}").json()["areas"][0]["sound"] is None


def test_monster_sound_on_its_turn(client, monkeypatch):
    import asyncio
    from app.battlemap import tracker as map_tracker
    roar = upload(client, "Brüllen", kind="effect")
    assert audio.monster_key("Oger #2") == "oger" == audio.monster_key(" Oger 12 ")
    r = client.patch("/map/api/audio-monsters", json={"name": "Oger 1", "audio_id": roar["id"]})
    assert r.json() == {"oger": roar["id"]}

    assert audio.turn(1, 1) is False  # first sight after a restart: nothing
    assert audio.turn(1, 2) is True and audio.turn(1, 2) is False
    assert audio.turn(2, 1) is False  # another fight on the display
    audio.reset()
    map_tracker.state.update(ok=True, encounter_id=1, current_combatant_id=1, combatants=[])
    asyncio.run(live.notify_tracker())
    sent = []

    async def record(effect=None, files=False):
        sent.append(effect and effect["name"])
    monkeypatch.setattr(live, "push_audio", record)
    map_tracker.state.update(current_combatant_id=2, combatants=[
        {"id": 1, "name": "Mira", "kind": "pc", "is_hidden": 0},
        {"id": 2, "name": "Oger 2", "kind": "monster", "is_hidden": 0}])
    asyncio.run(live.notify_tracker())
    map_tracker.state.update(current_combatant_id=1)
    asyncio.run(live.notify_tracker())
    # Still lurking: no sound.
    map_tracker.state.update(current_combatant_id=2, combatants=[
        {"id": 2, "name": "Oger 2", "kind": "monster", "is_hidden": 1}])
    asyncio.run(live.notify_tracker())
    assert sent == ["Brüllen"]
    client.patch("/map/api/audio-monsters", json={"name": "oger", "audio_id": None})
    assert client.get("/map/api/settings").json()["audio_monsters"] == {}


def test_ducking_goes_to_the_beamer(client):
    assert client.get("/map/api/audio").json()["state"]["duck"] == 1.0
    assert client.patch("/map/api/audio-duck", json={"duck": 0.4}).json() == {"duck": 0.4}
    assert client.get("/map/api/audio").json()["state"]["duck"] == 0.4
    assert client.patch("/map/api/audio-duck", json={"duck": 2}).status_code == 422


def test_room_sounds_through_templates(client, campaign):
    door = upload(client, "Tür knarrt", kind="effect")
    wald = scene(client)
    client.patch(f"/map/api/scenes/{wald['id']}", json={"campaign_id": campaign["id"]})
    client.post(f"/map/api/scenes/{wald['id']}/areas", json={"name": "Gang", "points": [[0, 0], [10, 0], [10, 10]]})
    gang = client.get(f"/map/api/scenes/{wald['id']}").json()["areas"][0]
    client.patch(f"/map/api/scenes/{wald['id']}/areas/{gang['id']}", json={"sound": door["id"]})
    tpl = client.post(f"/api/campaigns/{campaign['id']}/templates", json={"name": "Mit Tür"}).json()
    client.delete(f"/map/api/audio/{door['id']}")
    other = upload(client, "Tür knarrt", kind="effect")
    cid = client.post(f"/api/templates/{tpl['id']}/campaigns", json={"name": "Neu"}).json()["id"]
    import json
    with get_conn() as conn:
        areas = json.loads(conn.execute("SELECT areas FROM scenes WHERE campaign_id = ?", (cid,)).fetchone()["areas"])
    assert areas[0]["sound"] == other["id"] and "sound_name" not in areas[0]


def test_beamer_learns_the_page_build_first(client, public):
    """A beamer left open through an update compares this and reloads itself (player_static/app.js)."""
    with public.websocket_connect("/beamer/ws") as ws:
        first = ws.receive_json()
        assert first == {"type": "build", "build": live.PAGE_BUILD}
        assert ws.receive_json()["type"] == "state"
    assert len(live.PAGE_BUILD) == 16 and live.PAGE_BUILD == live._page_build()
