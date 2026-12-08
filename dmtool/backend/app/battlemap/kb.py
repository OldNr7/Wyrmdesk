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
