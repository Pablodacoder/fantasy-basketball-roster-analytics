"""
The context: what the visitor is working on (their roster, other managers,
taken players, scoring, and window).

Every page that uses it starts with:

    context = get_context(request)

and every page that changes something ends with:

    save_context(response, context)

Guests: the context is kept in a signed cookie in their browser, so nothing
about them is saved on our server.
Logged in users: their roster, managers, and taken players are saved in the
database instead, so they show up on any device.
"""
from copy import deepcopy

from django.core import signing

from league.models import LeagueManager, Roster, RosterSlot, TakenPlayer
from league.scoring_profiles import load_profile, write_profile
from nba.models import Player

COOKIE_NAME = "fbra_ctx"
SALT = "league.context"       # makes this signature different from other signed things on the site
VERSION = 1
SESSION_KEY = "active_roster_id"

# Default lineup from the requirements
DEFAULT_SLOTS = ["PG", "SG", "SF", "PF", "C", "G", "F",
                 "UTIL", "UTIL", "UTIL", "BN", "BN", "BN", "IR"]

# Standard Points preset from the requirements
STANDARD_POINTS = {"pts": 1.0, "reb": 1.2, "ast": 1.5, "stl": 3.0, "blk": 3.0, "tov": -1.0}


def default_context():
    """A brand new guest: empty roster, Standard Points, 1 week window."""
    return {
        "version": VERSION,
        "window": "1w",
        "roster": [{"slot": slot, "player": None} for slot in DEFAULT_SLOTS],
        "scoring": {"type": "points", "preset": "standard_points", "weights": dict(STANDARD_POINTS)},
        "managers": [],
        "taken": [],
    }


# The cookie

def read_cookie(request):
    """The context saved in this browser's cookie, or a fresh one if there isn't a good one."""
    try:
        context = signing.loads(request.COOKIES[COOKIE_NAME], salt=SALT)
        if context["version"] != VERSION:
            return default_context()
        return context
    except (KeyError, TypeError, signing.BadSignature):
        # No cookie yet, an old cookie
        return default_context()


def get_context(request):
    """Return this visitor's context."""
    context = read_cookie(request)
    # Keys starting with _ (like _roster_id) can only come from the database, never the cookie
    for key in list(context):
        if key.startswith("_"):
            del context[key]

    if request.user.is_authenticated:
        load_saved_roster(request, context)
    return context


def save_context(response, context):
    """Save the context: into the database for logged in users, and into the cookie for everyone."""
    cookie_context = deepcopy(context)

    if "_roster_id" in context:
        roster = Roster.objects.get(id=context["_roster_id"])
        write_roster(roster, context)
        # Keep their roster out of the cookie, so it isn't left in the browser after they log out
        cookie_context["roster"] = default_context()["roster"]
        cookie_context["managers"] = []
        cookie_context["taken"] = []

        if "_profile_id" in context:
            # Scoring changes go into the linked scoring profile instead of the cookie
            profile = roster.scoring_profile
            if profile is not None:
                write_profile(profile, context["scoring"])
            cookie_context["scoring"] = default_context()["scoring"]

    for key in list(cookie_context):
        if key.startswith("_"):
            del cookie_context[key]

    # compress=True keeps a big league under the cookie size limit.
    # No max_age on purpose: the browser deletes the cookie when it closes.
    response.set_cookie(COOKIE_NAME, signing.dumps(cookie_context, salt=SALT, compress=True),
                        httponly=True)   # JavaScript on the page can't read it
    return response


# Saved rosters in the database

def read_roster(roster):
    """Turn a saved Roster into the roster, managers, and taken lists the pages use."""
    slots = []
    for i, slot in enumerate(DEFAULT_SLOTS):
        saved = roster.slots.filter(slot_index=i).first()
        slots.append({"slot": slot, "player": saved.player_id if saved else None})

    managers = []
    for manager in roster.managers.order_by("id"):
        player_ids = [p.id for p in manager.players.order_by("full_name")]
        managers.append({"name": manager.name, "players": player_ids})

    taken = [t.player_id for t in roster.taken.order_by("id")]
    return slots, managers, taken


def write_roster(roster, context):
    """Save the roster, managers, and taken lists from a context into this Roster.
    The easy way: delete what was saved before, then save everything again."""
    roster.slots.all().delete()
    for i, slot in enumerate(context["roster"]):
        player = Player.objects.filter(id=slot["player"]).first()
        RosterSlot.objects.create(roster=roster, slot_index=i, slot_type=slot["slot"], player=player)

    roster.managers.all().delete()
    for m in context["managers"]:
        manager = LeagueManager.objects.create(roster=roster, name=m["name"])
        manager.players.add(*Player.objects.filter(id__in=m["players"]))

    roster.taken.all().delete()
    for player in Player.objects.filter(id__in=context["taken"]):
        TakenPlayer.objects.create(roster=roster, player=player)

    roster.save()   # updates updated_at, so this counts as the most recently used roster


def create_roster(user, name, context=None):
    roster = Roster.objects.create(user=user, name=name)
    write_roster(roster, context or default_context())
    return roster


def active_roster(request):
    """The saved roster this user is editing right now. Makes one if they have none."""
    # Only ever look at this user's own rosters
    rosters = Roster.objects.filter(user=request.user)
    roster = rosters.filter(id=request.session.get(SESSION_KEY)).first()
    if roster is None:
        roster = rosters.order_by("-updated_at").first()   # the one they used last, on any device
    if roster is None:
        roster = create_roster(request.user, "My Roster")
    request.session[SESSION_KEY] = roster.id
    return roster


def load_saved_roster(request, context):
    """Swap the cookie's roster for the logged in user's saved one."""
    roster = active_roster(request)
    context["roster"], context["managers"], context["taken"] = read_roster(roster)
    context["_roster_id"] = roster.id
    context["_roster_name"] = roster.name
    load_profile(roster, context)   # scoring from the roster's linked profile, if it has one