"""
Saved rosters for logged in users.

A logged in user's roster, other managers, and taken players live in the
database instead of the guest cookie, so they show up on any device.
The pages don't need to know the difference: get_context and save_context
(league/context.py) call the functions here for logged in users.

Every lookup filters by the user, so nobody can read, change, or delete
someone else's roster.
"""
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from league.context import DEFAULT_SLOTS, default_context
from league.models import LeagueManager, Roster, RosterSlot, TakenPlayer
from league.scoring_profiles import load_profile
from nba.models import Player

MAX_SAVED_ROSTERS = 3
MAX_ROSTER_NAME = 50           # the Roster.name column holds 50 characters
SESSION_KEY = "active_roster_id"


# Reading and writing one roster

def read_roster(roster):
    """Turn a saved Roster into the roster, managers, and taken lists the pages use."""
    saved = {s.slot_index: s.player_id for s in roster.slots.all()}
    slots = [{"slot": slot, "player": saved.get(i)} for i, slot in enumerate(DEFAULT_SLOTS)]

    through = LeagueManager.players.through
    managers = []
    for manager in roster.managers.order_by("id"):
        ids = through.objects.filter(leaguemanager=manager).order_by("id").values_list("player_id", flat=True)
        managers.append({"name": manager.name, "players": list(ids)})

    taken = list(roster.taken.order_by("id").values_list("player_id", flat=True))
    return slots, managers, taken


@transaction.atomic
def write_roster(roster, context):
    """Save the roster, managers, and taken lists from a context into this Roster."""
    every_id = ([s["player"] for s in context["roster"] if s["player"] is not None]
                + [p for m in context["managers"] for p in m["players"]] + list(context["taken"]))
    real = set(Player.objects.filter(id__in=every_id).values_list("id", flat=True))   # skip unknown ids

    roster.slots.all().delete()
    RosterSlot.objects.bulk_create([
        RosterSlot(roster=roster, slot_index=i, slot_type=s["slot"],
                   player_id=s["player"] if s["player"] in real else None)
        for i, s in enumerate(context["roster"])
    ])

    roster.managers.all().delete()
    through = LeagueManager.players.through
    for m in context["managers"]:
        manager = LeagueManager.objects.create(roster=roster, name=m["name"])
        through.objects.bulk_create([through(leaguemanager=manager, player_id=p) for p in m["players"] if p in real])

    roster.taken.all().delete()
    TakenPlayer.objects.bulk_create([TakenPlayer(roster=roster, player_id=p) for p in context["taken"] if p in real])

    roster.save(update_fields=["updated_at"])   # marks it as the most recently used


def create_roster(user, name, context=None):
    roster = Roster.objects.create(user=user, name=name)
    write_roster(roster, context or default_context())
    return roster


def active_roster(request):
    """The saved roster this user is editing right now. Makes one if they have none."""
    rosters = Roster.objects.filter(user=request.user)
    roster = rosters.filter(id=request.session.get(SESSION_KEY)).first()
    if roster is None:
        roster = rosters.order_by("-updated_at").first()   # last one used, on any device
    if roster is None:
        roster = create_roster(request.user, "My Roster")
    request.session[SESSION_KEY] = roster.id
    return roster


def load_into_context(request, context):
    """Swap the cookie's roster for the logged in user's saved one."""
    roster = active_roster(request)
    context["roster"], context["managers"], context["taken"] = read_roster(roster)
    context["_roster_id"] = roster.id
    context["_roster_name"] = roster.name
    load_profile(roster, context)   # the roster's linked scoring profile, if it has one


# The Saved rosters page

def name_problem(user, name, skip_id=None):
    if not name:
        return "Enter a name."
    if len(name) > MAX_ROSTER_NAME:
        return f"Names can be up to {MAX_ROSTER_NAME} characters."
    if Roster.objects.filter(user=user, name__iexact=name).exclude(id=skip_id).exists():
        return f'You already have a roster named "{name}".'
    return None


def saved_rosters_page(request):
    if not request.user.is_authenticated:
        return render(request, "saved_rosters.html", {"guest": True})

    message = error = None
    if request.method == "POST":
        action = request.POST.get("action")
        name = " ".join(request.POST.get("name", "").split())
        rosters = Roster.objects.filter(user=request.user)

        if action == "create":
            error = name_problem(request.user, name)
            if not error and rosters.count() >= MAX_SAVED_ROSTERS:
                error = f"You can save up to {MAX_SAVED_ROSTERS} rosters. Delete one to make room."
            if not error:
                roster = create_roster(request.user, name)
                request.session[SESSION_KEY] = roster.id   # start editing the new one
                message = f'Created "{name}". You are now editing it.'

        else:
            # Only ever look up rosters that belong to this user
            roster = get_object_or_404(Roster, id=request.POST.get("roster") or 0, user=request.user)
            if action == "rename":
                error = name_problem(request.user, name, skip_id=roster.id)
                if not error:
                    message = f'Renamed "{roster.name}" to "{name}".'
                    roster.name = name
                    roster.save(update_fields=["name"])
            elif action == "delete":
                message = f'Deleted "{roster.name}".'
                roster.delete()
                if request.session.get(SESSION_KEY) == roster.id:
                    request.session.pop(SESSION_KEY)
            elif action == "switch":
                request.session[SESSION_KEY] = roster.id
                if not request.htmx:
                    return redirect("my_roster")
                message = f'You are now editing "{roster.name}".'

    rosters = list(Roster.objects.filter(user=request.user).order_by("created_at"))
    active_id = request.session.get(SESSION_KEY)
    for roster in rosters:
        roster.player_count = roster.slots.exclude(player=None).count()
        roster.is_active = roster.id == active_id
    page = {"rosters": rosters, "can_create": len(rosters) < MAX_SAVED_ROSTERS,
            "max_rosters": MAX_SAVED_ROSTERS, "message": message, "error": error}
    template = "partials/saved_rosters_area.html" if request.htmx else "saved_rosters.html"
    return render(request, template, page)