"""
Roster rules

These functions only work on the guest context dictionary (league/context.py).
They never touch the database or the request, so they are easy to test.

A player can be in only one place at a time:
    on my roster, on another manager's team, or marked taken.
"""
BASE_POSITIONS = ["PG", "SG", "SF", "PF", "C"]

# Which positions can fill each slot. UTIL, BN and IR take anyone.
SLOT_POSITIONS = {
    "PG": {"PG"}, "SG": {"SG"}, "SF": {"SF"}, "PF": {"PF"}, "C": {"C"},
    "G": {"PG", "SG"}, "F": {"SF", "PF"},
}
ANY_POSITION_SLOTS = {"UTIL", "BN", "IR"}

# When the user picks "Auto", try the most specific slots first and IR last
AUTO_ORDER = ["PG", "SG", "SF", "PF", "C", "G", "F", "UTIL", "BN", "IR"]

MAX_MANAGERS = 15      # a 16-team league at most
MAX_NAME_LENGTH = 30


def can_fill(slot, positions):
    """True if a player with these positions can go in this slot."""
    if slot in ANY_POSITION_SLOTS:
        return True
    return bool(SLOT_POSITIONS.get(slot, set()) & set(positions or []))


def open_slots_for(roster, positions):
    """Indexes of the empty slots this player can fill, best slot first."""
    empty = [i for i, s in enumerate(roster) if s["player"] is None and can_fill(s["slot"], positions)]
    return sorted(empty, key=lambda i: AUTO_ORDER.index(roster[i]["slot"]))


def slot_label(roster, index):
    """'PG', or 'BN 2' when a slot name is used more than once."""
    name = roster[index]["slot"]
    same = [i for i, s in enumerate(roster) if s["slot"] == name]
    return name if len(same) == 1 else f"{name} {same.index(index) + 1}"


def is_full(roster):
    return all(s["player"] is not None for s in roster)


def missing_positions(roster, positions_by_player):
    """
    Base positions the roster would have no way to fill.

    A position counts as covered if someone on the roster (not on IR) can play it.
    The roster is only "missing" positions when there are more uncovered
    positions than empty slots left to fix them with.
    """
    active = [s for s in roster if s["slot"] != "IR"]
    covered = set()
    for s in active:
        if s["player"] is not None:
            covered |= set(positions_by_player.get(s["player"], []))
    uncovered = [p for p in BASE_POSITIONS if p not in covered]
    empty = sum(1 for s in active if s["player"] is None)
    return uncovered if len(uncovered) > empty else []


def where_is(context):
    """{player_id: ("mine", slot label) or ("manager", name) or ("taken", None)}."""
    places = {}
    for i, s in enumerate(context["roster"]):
        if s["player"] is not None:
            places[s["player"]] = ("mine", slot_label(context["roster"], i))
    for manager in context["managers"]:
        for player_id in manager["players"]:
            places.setdefault(player_id, ("manager", manager["name"]))
    for player_id in context["taken"]:
        places.setdefault(player_id, ("taken", None))
    return places


def free_player(context, player_id):
    """Take a player off other managers' teams and the taken list (not off my roster)."""
    for manager in context["managers"]:
        if player_id in manager["players"]:
            manager["players"].remove(player_id)
    if player_id in context["taken"]:
        context["taken"].remove(player_id)


def clean_name(name):
    return " ".join((name or "").split())[:MAX_NAME_LENGTH]


def name_problem(context, name, skip_index=None):
    """Why this manager name can't be used, or None if it's fine."""
    if not name:
        return "Enter a name."
    for i, manager in enumerate(context["managers"]):
        if i != skip_index and manager["name"].casefold() == name.casefold():
            return f'There is already a manager named "{name}".'
    return None