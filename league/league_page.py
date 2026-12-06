"""
League page, built on the guest cookie.

Track other managers and their rosters, and mark players as taken,
one at a time or several at once.
"""
from django.db.models import Q
from django.shortcuts import render

from league.context import DEFAULT_SLOTS, get_context, save_context
from league.roster_rules import (MAX_MANAGERS, clean_name, free_player, name_problem, where_is)
from nba.models import Player

ROSTER_SIZE = len(DEFAULT_SLOTS)   # other managers have 14 player rosters too
SEARCH_LIMIT = 50                  # rows shown in "Find players" at once


def int_or_none(value):
    return int(value) if str(value or "").isdigit() else None


def assign_players(context, player_ids, target):
    """Put players on a manager's team (target "m<index>") or mark them taken (target "taken")."""
    mine = {s["player"] for s in context["roster"] if s["player"] is not None}
    valid = list(Player.objects.filter(id__in=player_ids, is_active=True).values_list("id", flat=True))
    if not valid:
        return "Pick at least one player."

    if target == "taken":
        destination, label = context["taken"], "taken"
    else:
        index = int_or_none(target[1:]) if target.startswith("m") else None
        if index is None or index >= len(context["managers"]):
            return "Pick a manager."
        manager = context["managers"][index]
        destination, label = manager["players"], f"on {manager['name']}'s team"

    moved, skipped = 0, 0
    for player_id in valid:
        if player_id in mine or player_id in destination:
            skipped += 1
            continue
        if target != "taken" and len(destination) >= ROSTER_SIZE:
            return f"{manager['name']}'s roster is full ({ROSTER_SIZE} players)."
        free_player(context, player_id)   # a player can only be in one place
        destination.append(player_id)
        moved += 1

    message = f"Marked {moved} player{'s' if moved != 1 else ''} as {label}."
    if skipped:
        message += f" Skipped {skipped} already there or on your roster."
    return message


def page_context(context, query, message=None, error=None):
    places = where_is(context)
    ids = [pid for m in context["managers"] for pid in m["players"]] + list(context["taken"])
    names = Player.objects.select_related("team").in_bulk(ids)

    managers = [{"index": i, "name": m["name"], "players": [names[p] for p in m["players"] if p in names]}
                for i, m in enumerate(context["managers"])]
    taken = [names[p] for p in context["taken"] if p in names]

    results = (Player.objects.filter(is_active=True)
               .filter(Q(full_name__icontains=query) | Q(team__name__icontains=query))
               .select_related("team").order_by("full_name"))
    total = results.count()
    rows = [{"player": p, "place": places.get(p.id)} for p in results[:SEARCH_LIMIT]]

    return {"managers": managers, "taken": taken, "rows": rows, "total": total,
            "search_limit": SEARCH_LIMIT, "query": query, "can_add_manager": len(managers) < MAX_MANAGERS,
            "max_managers": MAX_MANAGERS, "message": message, "error": error}


def league_page(request):
    context = get_context(request)
    data = request.POST if request.method == "POST" else request.GET
    message = error = None
    changed = False

    if request.method == "POST":
        action = data.get("action")
        index = int_or_none(data.get("manager"))
        managers = context["managers"]

        if action == "add_manager":
            name = clean_name(data.get("name"))
            error = name_problem(context, name)
            if not error and len(managers) >= MAX_MANAGERS:
                error = f"You can track up to {MAX_MANAGERS} other managers."
            if not error:
                managers.append({"name": name, "players": []})
                message, changed = f"Added {name}.", True

        elif action == "rename_manager" and index is not None and index < len(managers):
            name = clean_name(data.get("name"))
            error = name_problem(context, name, skip_index=index)
            if not error:
                message = f"Renamed {managers[index]['name']} to {name}."
                managers[index]["name"] = name
                changed = True

        elif action == "remove_manager" and index is not None and index < len(managers):
            removed = managers.pop(index)
            message, changed = f"Removed {removed['name']}. Their players are available again.", True

        elif action == "assign":
            ids = [int(x) for x in data.getlist("players") if x.isdigit()]
            result = assign_players(context, ids, data.get("target", ""))
            if result.startswith("Marked"):
                message, changed = result, True
            else:
                error = result

        elif action == "free":
            player_id = int_or_none(data.get("player"))
            if player_id is not None:
                free_player(context, player_id)
                message, changed = "Marked as available.", True

    page = page_context(context, data.get("q", "").strip(), message, error)
    page["active_roster_name"] = context.get("_roster_name")
    template = "partials/league_area.html" if request.htmx else "league.html"
    response = render(request, template, page)
    if changed:
        save_context(response, context)
    return response