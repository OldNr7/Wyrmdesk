"""Riddles: prepared in the Kampagnenbuch, run from the battlemap's Riddles tab, shown on the beamer with only
what the players may see."""
import json

from app.db import get_conn, get_settings


def _riddle(client, campaign_id, name="Die Inschrift", **extra):
    body = {"campaign_id": campaign_id, "type": "riddle", "name": name, "status": "offen",
            "body": "Ich habe Städte, doch keine Häuser.",
            "secrets": "Falsche Antwort: die Tür sprüht Funken (1W6 Blitz).",
            "fields": {"solution": "Eine Landkarte", "hints": ["Man faltet mich.", "  ", "Kartografen zeichnen mich."]}}
    r = client.post("/api/entries", json={**body, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def _beamer(public):
    return public.get("/api/state").json()["handout"]


def test_riddle_on_the_beamer_shows_only_what_players_may_see(client, public, campaign):
    cid = campaign["id"]
    quest = client.post("/api/entries", json={"campaign_id": cid, "type": "quest", "name": "Das Grab"}).json()
    riddle = _riddle(client, cid, parent_id=quest["id"])
    assert client.put("/map/api/campaign", json={"campaign_id": cid}).status_code == 200

    index = client.get("/map/api/lookup-riddles").json()
    assert [(r["name"], r["status"], r["parent"], r["shown"]) for r in index] == [("Die Inschrift", "offen", "Das Grab", False)]
    detail = client.get(f"/map/api/lookup-riddles/{riddle['id']}").json()
    assert detail["hints"] == ["Man faltet mich.", "Kartografen zeichnen mich."]  # empty ones left out
    assert detail["given"] == 0 and detail["solution"] == "Eine Landkarte" and detail["parent"]["name"] == "Das Grab"

    # On the beamer: the task, no hint yet, no solution, nothing of the DM's.
    r = client.patch(f"/map/api/lookup-riddles/{riddle['id']}", json={"shown": True})
    assert r.status_code == 200 and r.json()["shown"] is True
    shown = _beamer(public)
    assert shown["entry_id"] == riddle["id"]
    assert shown["riddle"]["task"] == "Ich habe Städte, doch keine Häuser."
    assert shown["riddle"]["hints"] == [] and shown["riddle"]["solved"] is False and shown["riddle"]["solution"] == ""
    text = json.dumps(shown, ensure_ascii=False)
    for secret in ("Landkarte", "Funken", "faltet", "Kartografen"):
        assert secret not in text
    assert client.get(f"/api/entries/{riddle['id']}").json()["known"] is True

    # Hints one by one; never more than there are.
    client.patch(f"/map/api/lookup-riddles/{riddle['id']}", json={"hints": 1})
    assert _beamer(public)["riddle"]["hints"] == ["Man faltet mich."]
    assert "Kartografen" not in json.dumps(_beamer(public), ensure_ascii=False)
    assert client.patch(f"/map/api/lookup-riddles/{riddle['id']}", json={"hints": 9}).json()["given"] == 2

    # The Kampagnenbuch saves the fields as a whole: the hints given stay, the beamer follows the new text.
    fields = {"solution": "Eine Landkarte", "hints": ["Man faltet mich.", "Kartografen zeichnen mich."]}
    assert client.patch(f"/api/entries/{riddle['id']}", json={"fields": fields, "body": "Neue Inschrift"}).status_code == 200
    assert _beamer(public)["riddle"]["task"] == "Neue Inschrift"
    assert len(_beamer(public)["riddle"]["hints"]) == 2

    # Solved: now the solution is on the beamer.
    assert client.patch(f"/map/api/lookup-riddles/{riddle['id']}", json={"status": "unsinn"}).status_code == 422
    client.patch(f"/map/api/lookup-riddles/{riddle['id']}", json={"status": "gelöst"})
    assert _beamer(public)["riddle"]["solved"] is True and _beamer(public)["riddle"]["solution"] == "Eine Landkarte"

    # Notes from the table, as on quests.
    log = client.post(f"/map/api/lookup-riddles/{riddle['id']}/notes", json={"text": "Zwerg rät Schatztruhe"}).json()
    assert [n["text"] for n in log] == ["Zwerg rät Schatztruhe"]
    assert client.get(f"/api/entries/{riddle['id']}").json()["dm_log"][0]["text"] == "Zwerg rät Schatztruhe"

    # Taken off; showing another handout replaces the riddle; deleting it takes it off the beamer.
    client.patch(f"/map/api/lookup-riddles/{riddle['id']}", json={"shown": False})
    assert _beamer(public) is None
    assert client.post(f"/api/riddles/{riddle['id']}/display", json={"on": True}).status_code == 200
    assert _beamer(public)["riddle"]["id"] == riddle["id"]
    assert client.delete(f"/api/entries/{riddle['id']}").status_code == 200
    assert _beamer(public) is None

    # DM routes only.
    assert public.get("/beamer/api/lookup-riddles").status_code == 404


def test_riddles_of_other_campaigns_and_other_types_stay_out(client, campaign):
    cid = campaign["id"]
    other = client.post("/api/campaigns", json={"name": "Andere", "calendar": {"type": "none"}}).json()
    stranger = _riddle(client, other["id"], "Fremdes Rätsel")
    npc = client.post("/api/entries", json={"campaign_id": cid, "type": "npc", "name": "Wirt"}).json()
    assert client.put("/map/api/campaign", json={"campaign_id": cid}).status_code == 200
    assert client.get("/map/api/lookup-riddles").json() == []
    assert client.get(f"/map/api/lookup-riddles/{stranger['id']}").status_code == 404
    assert client.patch(f"/map/api/lookup-riddles/{npc['id']}", json={"shown": True}).status_code == 404
    with get_conn() as conn:
        assert get_settings(conn)["handout"] is None


def test_template_reset_starts_riddles_anew(client, campaign):
    cid = campaign["id"]
    riddle = _riddle(client, cid)
    client.patch(f"/api/riddles/{riddle['id']}/play", json={"hints": 2, "status": "gelöst"})
    template = client.post(f"/api/campaigns/{cid}/templates", json={"name": "Vorlage"}).json()
    new = client.post(f"/api/templates/{template['id']}/campaigns", json={"name": "Neu", "reset": True}).json()
    assert client.put("/map/api/campaign", json={"campaign_id": new.get("id") or new.get("campaign_id")}).status_code == 200
    copy = client.get("/map/api/lookup-riddles").json()[0]
    detail = client.get(f"/map/api/lookup-riddles/{copy['id']}").json()
    assert detail["status"] == "offen" and detail["given"] == 0


def test_answer_box_shows_only_uncovered_letters_and_checks_answers(client, public, campaign):
    cid = campaign["id"]
    riddle = _riddle(client, cid)  # solution "Eine Landkarte"
    assert client.put("/map/api/campaign", json={"campaign_id": cid}).status_code == 200
    url = f"/map/api/lookup-riddles/{riddle['id']}"
    client.patch(url, json={"shown": True})
    assert _beamer(public)["riddle"]["box"] is None  # the solution comes as a slip, unless chosen otherwise

    fields = {**riddle["fields"], "answer": "feld"}
    assert client.patch(f"/api/entries/{riddle['id']}", json={"fields": fields}).status_code == 200
    detail = client.get(url).json()
    assert detail["answer"] == "feld" and detail["box_kind"] == "letters"
    assert "".join(c.get("c", " ") for c in detail["cells"]) == "EINE LANDKARTE"
    box = _beamer(public)["riddle"]["box"]
    assert box["kind"] == "letters" and len(box["cells"]) == 14 and box["cells"][4] == {"gap": True}
    assert all(c["c"] is None for c in box["cells"] if "c" in c)
    assert "Landkarte" not in json.dumps(_beamer(public), ensure_ascii=False)

    # Uncover the L as help; again: covered again. A gap is no letter.
    client.patch(url, json={"reveal": 5})
    assert _beamer(public)["riddle"]["box"]["cells"][5] == {"c": "L"}
    assert [c["c"] for c in _beamer(public)["riddle"]["box"]["cells"] if c.get("c")] == ["L"]
    assert client.patch(url, json={"reveal": 4}).status_code == 422

    # A wrong answer: on the beamer to be written into the boxes and crossed out; not solved.
    r = client.patch(url, json={"guess": "Ein Buch"}).json()
    assert r["result"] == {"ok": False} and r["status"] == "offen"
    guess = _beamer(public)["riddle"]["box"]["guess"]
    assert guess == {"chars": list("EINBUCH"), "ok": False, "n": 1}
    assert client.patch(url, json={"guess": " ,. "}).status_code == 422

    # The right one, however written: solved, all boxes filled, both answers in the DM's list.
    r = client.patch(url, json={"guess": "eine landkarte!"}).json()
    assert r["result"] == {"ok": True} and r["status"] == "gelöst"
    assert [(g["text"], g["ok"]) for g in r["guesses"]] == [("Ein Buch", False), ("eine landkarte!", True)]
    shown = _beamer(public)["riddle"]
    assert shown["solved"] and "".join(c.get("c", " ") for c in shown["box"]["cells"]) == "EINE LANDKARTE"
    assert shown["box"]["guess"]["ok"] is True

    # Opened again: the boxes are empty again, but for the uncovered L.
    client.patch(url, json={"status": "offen"})
    box = _beamer(public)["riddle"]["box"]
    assert box["guess"] is None and [c["c"] for c in box["cells"] if c.get("c")] == ["L"]


def test_digits_make_a_combination_lock(client, public, campaign):
    cid = campaign["id"]
    riddle = _riddle(client, cid, fields={"solution": "4 7 1 2", "hints": [], "answer": "feld"})
    assert client.put("/map/api/campaign", json={"campaign_id": cid}).status_code == 200
    url = f"/map/api/lookup-riddles/{riddle['id']}"
    client.patch(url, json={"shown": True})
    box = _beamer(public)["riddle"]["box"]
    assert box["kind"] == "digits" and sum(1 for c in box["cells"] if "c" in c) == 4
    assert client.patch(url, json={"guess": "4712"}).json()["result"] == {"ok": True}


def test_material_reaches_the_beamer_and_unknown_ones_fall_back(client, public, campaign):
    cid = campaign["id"]
    assert client.put("/map/api/campaign", json={"campaign_id": cid}).status_code == 200
    for material, shown in (("stein", "stein"), ("magisch", "magisch"), ("holz", "holz"), ("nebel", "nebel"), ("Lava", "pergament")):
        riddle = _riddle(client, cid, fields={"solution": "X", "hints": [], "material": material})
        client.patch(f"/map/api/lookup-riddles/{riddle['id']}", json={"shown": True})
        assert _beamer(public)["riddle"]["material"] == shown


def test_reset_starts_the_riddle_anew(client, public, campaign):
    cid = campaign["id"]
    riddle = _riddle(client, cid, fields={"solution": "4 7 1", "hints": ["a", "b"], "answer": "feld"})
    assert client.put("/map/api/campaign", json={"campaign_id": cid}).status_code == 200
    url = f"/map/api/lookup-riddles/{riddle['id']}"
    client.patch(url, json={"shown": True, "hints": 2})
    client.patch(url, json={"guess": "925"})
    client.patch(url, json={"reveal": 0})
    assert _beamer(public)["riddle"]["box"]["guess"]["ok"] is False
    detail = client.patch(url, json={"reset": True}).json()
    assert detail["given"] == 0 and detail["guesses"] == [] and detail["revealed"] == [] and detail["status"] == "offen"
    box = _beamer(public)["riddle"]["box"]
    assert not box.get("guess") and all(c.get("c") is None for c in box["cells"] if "c" in c)
