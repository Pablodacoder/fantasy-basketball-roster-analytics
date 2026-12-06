"""
My Roster page, built on the guest cookie.

GET  /my-roster   the page (or, for HTMX, just the roster area when filters change)
POST /my-roster   add, remove, or free a player, then send back the roster area
"""
from django.db.models import Q
from django.shortcuts import render

from league.context import get_context, save_context
from league.roster_rules import (free_player, is_full, missing_positions, open_slots_for,
                                 slot_label, where_is)
from league.utils.filters import filter_by_injury
from nba.models import Player


def filtered_players(data):
    """Active players matching the filter boxes (name/team, position, injury)."""
    name = data.get("name_filter", "")
    players = (Player.objects.filter(is_active=True)
               .filter(Q(full_name__icontains=name) | Q(team__name__icontains=name))
               .filter(positions__icontains=data.get("position_filter", "")))
    return filter_by_injury(players, data.get("injury_filter", "")).select_related("team").order_by("full_name")


def area_context(context, data, message=None, warning=None):
    """Everything the roster area template needs."""
    roster = context["roster"]
    places = where_is(context)
    full = is_full(roster)
    hide = data.get("hide_unavailable") == "1"

    on_roster = Player.objects.select_related("team").in_bulk([s["player"] for s in roster if s["player"]])
    slots = [{"index": i, "label": slot_label(roster, i), "player": on_roster.get(s["player"])}
             for i, s in enumerate(roster)]

    rows = []
    for player in filtered_players(data):
        place = places.get(player.id)
        can_add = place is None and not full
        if hide and not can_add:
            continue
        choices = ([(i, slot_label(roster, i)) for i in open_slots_for(roster, player.positions)]
                   if can_add else [])
        rows.append({"player": player, "place": place, "can_add": can_add and bool(choices),
                     "slot_choices": choices})

    return {"slots": slots, "rows": rows, "full": full, "hide": hide,
            "message": message, "warning": warning}


def add_player(context, data):
    """Try to add a player. Returns (message, warning); warning means "ask first"."""
    roster = context["roster"]
    player = Player.objects.filter(id=data.get("player") or 0, is_active=True).first()
    if player is None:
        return "That player couldn't be found.", None
    if player.id in where_is(context):
        return f"{player.full_name} isn't available.", None
    if is_full(roster):
        return "Your roster is full. Remove a player first.", None

    choices = open_slots_for(roster, player.positions)
    wanted = data.get("slot", "auto")
    if wanted != "auto":
        wanted = int(wanted) if wanted.isdigit() else -1
        if wanted not in choices:
            return f"{player.full_name} can't go in that slot.", None
        index = wanted
    elif choices:
        index = choices[0]
    else:
        return f"There's no open slot {player.full_name} can play in.", None

    # warn if this add would leave a position nobody can fill
    trial = [dict(s) for s in roster]
    trial[index]["player"] = player.id
    positions = {p.id: p.positions for p in Player.objects.filter(id__in=[s["player"] for s in trial if s["player"]])}
    missing = missing_positions(trial, positions)
    if missing and data.get("confirm") != "1":
        return None, {"player": player, "slot": index, "label": slot_label(roster, index), "missing": missing}

    roster[index]["player"] = player.id
    return f"Added {player.full_name} at {slot_label(roster, index)}.", None


def my_roster(request):
    context = get_context(request)
    data = request.POST if request.method == "POST" else request.GET
    message = warning = None
    changed = False

    if request.method == "POST":
        action = data.get("action")
        if action == "add":
            message, warning = add_player(context, data)
            changed = warning is None and (message or "").startswith("Added")
        elif action == "remove":
            index = int(data["slot"]) if data.get("slot", "").isdigit() else -1
            if 0 <= index < len(context["roster"]) and context["roster"][index]["player"] is not None:
                player = Player.objects.filter(id=context["roster"][index]["player"]).first()
                context["roster"][index]["player"] = None
                message = f"Removed {player.full_name if player else 'player'}."
                changed = True
        elif action == "free":
            player_id = int(data["player"]) if data.get("player", "").isdigit() else None
            if player_id is not None:
                free_player(context, player_id)
                message = "Marked as available."
                changed = True

    page = area_context(context, data, message, warning)
    page["active_roster_name"] = context.get("_roster_name")
    template = "partials/my_roster_area.html" if request.htmx else "my_roster.html"
    response = render(request, template, page)
    if changed:
        save_context(response, context)
    return response