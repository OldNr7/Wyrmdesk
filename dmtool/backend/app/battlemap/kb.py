"""Link to the Kampagnenbuch, which keeps campaigns, characters, bestiary, items and spells.

Same process and database: the battlemap reads the spell library and a bestiary monster through the
Kampagnenbuch's own functions, and serves the portraits it keeps (combatants carry them as
/kb/uploads/...) from its upload folder (see common.py).
"""


def custom_monster(monster_id) -> dict:
    """A bestiary monster as /api/monsters/custom/{id} gives it (404 if there is none)."""
    from ..combat import kb
    return kb.custom_monster(monster_id)


def spells() -> list[dict]:
    """The spell library as /api/spells/custom gives it."""
    from .. import library  # late: the Kampagnenbuch's modules import the battlemap's
    return library.list_custom_spells()


def lookup_index() -> list[dict]:
    """The rules-lookup index (bestiary, items, spells, classes/subclasses/races/backgrounds/feats)
    as /api/lookup gives it."""
    from .. import lookup
    return lookup.lookup_index()


def lookup_detail(kind: str, item_id: int, feature: str | None = None) -> dict:
    """One rules-lookup entry's full detail, as /api/lookup/{kind}/{id} gives it."""
    from .. import lookup
    return lookup.lookup_detail(kind, item_id, feature)


def quests():
    """The Kampagnenbuch's quest functions (Quests tab: focus, status, the DM's notes)."""
    from .. import quests as q
    return q


def riddles():
    """The Kampagnenbuch's riddle functions (Riddles tab: show on the beamer, give hints, solve)."""
    from .. import riddles as r
    return r


def story_index(campaign_id) -> list[dict]:
    """The campaign's NPCs, places, chapters and factions, lean (Schnellzugriff, Reiter Story)."""
    from .. import lookup
    return lookup.story_index(campaign_id)


def story_detail(campaign_id, entry_id: int) -> dict:
    """One of them in full, secrets included: for the DM only, never for the beamer."""
    from .. import lookup
    return lookup.story_detail(campaign_id, entry_id)
