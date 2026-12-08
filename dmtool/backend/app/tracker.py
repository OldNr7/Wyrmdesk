"""Link to the combat tracker (app/combat), in this process and on this database.

The Kampagnenbuch calls the tracker's functions directly: it lists encounters and the one on the
display, puts one there, and tells the tracker when characters or monsters change.
"""
from . import internal

from .db import get_conn


def _combat():
    from .combat import main as combat  # late: the tracker part imports from this package
    return combat


def encounters(campaign_id: int) -> list[dict]:
    """The campaign's encounters as the tracker lists them, newest first."""
    return _combat().list_encounters(campaign_id)


def display_encounter_id() -> int | None:
    from .combat.display import get_display_encounter_id
    with get_conn() as conn:
        return get_display_encounter_id(conn)


def show_encounter(encounter_id: int | None) -> None:
    """Put an encounter on the players' display (None: none); the battlemap and the beamer follow."""
    from .combat.display import set_display_encounter_id
    with get_conn() as conn:
        set_display_encounter_id(conn, encounter_id)
    internal.changed()


# A player character in a fight is the character itself, so a changed character needs no copying: the
# tracker only learns to load again, the battlemap and the beamer to look again.

def sync_character(char: dict) -> None:
    with get_conn() as conn:
        _combat().characters_changed(conn)
    internal.changed()


def unlink_character(conn, char_id: int) -> None:
    """Before a character is deleted: its combatants stay, as manual entries with its last values."""
    _combat().unlink_character(conn, char_id)


def prune_roster() -> int:
    """Combatants of characters that are gone (after a restore, or deleted before this existed)."""
    with get_conn() as conn:
        n = _combat().unlink_missing(conn)
    internal.changed()
    return n


def sync_monster(monster: dict) -> None:
    """Combatants made from this bestiary monster take its new picture."""
    with get_conn() as conn:
        _combat().monster_picture(conn, monster["id"], monster.get("avatar_path"))
    internal.changed()
