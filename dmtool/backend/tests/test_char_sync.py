"""The synced snapshot (char_sync.py): columns plus the top-level keys of stat_block/play_state as their
own fields, pictures as a checksum instead of a path."""
import re
from pathlib import Path

from app.char_sync import GROUPS, character_snapshot, merge

CHAR = {
    "name": "Aria", "max_hp": 24, "ac": 15, "initiative_bonus": 2, "current_hp": 20, "temp_hp": 3,
    "notes": "Geheimnis des DM",
    "avatar_path": None, "image_path": None,
    "stat_block": {"level": 4, "class_key": "wizard"},
    "play_state": {"slots_used": {"1": 2}},
}


def test_snapshot_has_the_plain_columns():
    snap = character_snapshot(CHAR)
    assert snap["name"] == "Aria"
    assert snap["current_hp"] == 20
    assert snap["temp_hp"] == 3


def test_snapshot_splits_stat_block_and_play_state_per_key():
    snap = character_snapshot(CHAR)
    assert snap["stat_block.level"] == 4
    assert snap["stat_block.class_key"] == "wizard"
    assert snap["play_state.slots_used"] == {"1": 2}


def test_snapshot_drops_dm_only_notes():
    assert "notes" not in character_snapshot(CHAR)


def test_snapshot_without_pictures_has_no_hash():
    snap = character_snapshot(CHAR)
    assert snap["avatar_hash"] is None
    assert snap["image_hash"] is None


# ---------- merge: three-way merge of two snapshots against their common base ----------

def test_merge_only_local_changed():
    result, conflicts = merge({"ac": 15}, {"ac": 16}, {"ac": 15})
    assert result == {"ac": 16}
    assert conflicts == []


def test_merge_only_remote_changed():
    result, conflicts = merge({"ac": 15}, {"ac": 15}, {"ac": 17})
    assert result == {"ac": 17}
    assert conflicts == []


def test_merge_different_fields_changed_on_each_side():
    base = {"ac": 15, "max_hp": 20}
    local = {"ac": 16, "max_hp": 20}
    remote = {"ac": 15, "max_hp": 24}
    result, conflicts = merge(base, local, remote)
    assert result == {"ac": 16, "max_hp": 24}
    assert conflicts == []


def test_merge_same_field_same_new_value_is_not_a_conflict():
    result, conflicts = merge({"ac": 15}, {"ac": 18}, {"ac": 18})
    assert result == {"ac": 18}
    assert conflicts == []


def test_merge_same_field_different_new_values_is_a_conflict():
    result, conflicts = merge({"ac": 15}, {"ac": 16}, {"ac": 17})
    assert conflicts == ["ac"]
    assert result["ac"] == 16  # the Kampagnenbuch (local) wins for now, see the module docstring


def test_merge_list_changed_the_same_way_on_both_sides_is_not_a_conflict():
    # Same feat, but the two libraries gave it a different id - comparing by name avoids a false conflict.
    base = {"stat_block.feats": []}
    local = {"stat_block.feats": [{"id": 1, "name": "Tough"}]}
    remote = {"stat_block.feats": [{"id": 9, "name": "Tough"}]}
    result, conflicts = merge(base, local, remote)
    assert conflicts == []
    assert result["stat_block.feats"] == [{"id": 1, "name": "Tough"}]  # local's own id is kept


def test_merge_list_changed_differently_on_both_sides_is_a_conflict():
    base = {"play_state.inventory": []}
    local = {"play_state.inventory": [{"item_id": 1, "name": "Seil"}]}
    remote = {"play_state.inventory": [{"item_id": 2, "name": "Fackel"}]}
    result, conflicts = merge(base, local, remote)
    assert conflicts == ["play_state.inventory"]


def test_merge_ref_with_different_id_but_same_name_is_not_a_change():
    base = {"stat_block.class_ref": {"id": 5, "name": "Fighter"}}
    local = {"stat_block.class_ref": {"id": 5, "name": "Fighter"}}
    remote = {"stat_block.class_ref": {"id": 12, "name": "Fighter"}}  # remote's own library id
    result, conflicts = merge(base, local, remote)
    assert conflicts == []
    assert result["stat_block.class_ref"] == {"id": 5, "name": "Fighter"}


def test_merge_field_added_only_remotely():
    result, conflicts = merge({}, {}, {"stat_block.new_field": "x"})
    assert result == {"stat_block.new_field": "x"}
    assert conflicts == []


def test_merge_field_removed_only_locally():
    base = {"stat_block.old_field": "x"}
    result, conflicts = merge(base, {}, base)
    assert "stat_block.old_field" not in result
    assert conflicts == []


def test_merge_field_removed_on_both_sides():
    result, conflicts = merge({"stat_block.old_field": "x"}, {}, {})
    assert "stat_block.old_field" not in result
    assert conflicts == []


def test_merge_keeps_sheet_and_play_state_fields_independent():
    base = {"ac": 15, "play_state.slots_used": {"1": 0}}
    local = {"ac": 16, "play_state.slots_used": {"1": 0}}  # sheet edited locally
    remote = {"ac": 15, "play_state.slots_used": {"1": 2}}  # play state changed remotely
    result, conflicts = merge(base, local, remote)
    assert result == {"ac": 16, "play_state.slots_used": {"1": 2}}
    assert conflicts == []


# ---------- fields that belong together ----------

ELF, DWARF, HUMAN = ({"id": i, "name": n} for i, n in enumerate(("Elf", "Zwerg", "Mensch")))


def _race(name, ref):
    return {"stat_block.race": name, "stat_block.race_ref": ref}


def test_merge_does_not_tear_apart_fields_that_belong_together():
    """Here only the reference changed, there only the text: field by field both would win."""
    result, conflicts = merge(_race("Mensch", HUMAN), _race("Mensch", ELF), _race("Zwerg", HUMAN))
    assert conflicts == ["stat_block.race", "stat_block.race_ref"]
    assert result == _race("Mensch", ELF)


def test_merge_group_changed_on_one_side_is_not_a_conflict():
    result, conflicts = merge(_race("Mensch", HUMAN), _race("Mensch", HUMAN), _race("Zwerg", DWARF))
    assert (result, conflicts) == (_race("Zwerg", DWARF), [])


def test_merge_empty_field_added_to_a_group_is_not_a_change():
    """Saving a sheet writes every field, also the empty ones an older sheet didn't have yet."""
    base = {"stat_block.abilities": {"str": 10}}
    remote = {**base, "stat_block.ability_choice": {}}
    result, conflicts = merge(base, {"stat_block.abilities": {"str": 12}}, remote)
    assert conflicts == []
    assert result["stat_block.abilities"] == {"str": 12}


def test_every_field_of_the_dialog_groups_matches_the_page():
    """The groups exist twice, here and in the page that shows them."""
    source = (Path(__file__).parents[1] / "app" / "static" / "app.js").read_text(encoding="utf-8")
    block = source.split("const SYNC_GROUPS = [", 1)[1].split("];", 1)[0]
    page = {frozenset(re.findall(r'"([^"]+)"', line)) for line in block.splitlines() if '"' in line}
    assert page == {frozenset(g) for g in GROUPS}
