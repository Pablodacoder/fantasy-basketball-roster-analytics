"""
The guest context cookie.

Every view that projects or evaluates anything starts with:

    context = get_context(request)

and every view that changes something ends with:

    save_context(response, context)

For a guest, the context lives only in a signed cookie in their browser,
so nothing about them is stored on our server.
"""
from copy import deepcopy

from django.conf import settings
from django.core import signing

COOKIE_NAME = "fbra_ctx"
SALT = "league.context"  # keeps this signature from being reused for anything else
VERSION = 1

WINDOWS = ("1w", "2w", "ros")  # next week, next 2 weeks, rest of season

# Default lineup from requirements(14 slots)
DEFAULT_SLOTS = ["PG", "SG", "SF", "PF", "C", "G", "F",
                 "UTIL", "UTIL", "UTIL", "BN", "BN", "BN", "IR"]

# Standard Points preset from requirements
STANDARD_POINTS = {"pts": 1.0, "reb": 1.2, "ast": 1.5, "stl": 3.0, "blk": 3.0, "tov": -1.0}

_DEFAULT = {
    "version": VERSION,
    "window": "1w",
    "roster": [{"slot": slot, "player": None} for slot in DEFAULT_SLOTS],
    "scoring": {"type": "points", "preset": "standard_points", "weights": STANDARD_POINTS},
    "managers": [],
    "taken": [],
}


def default_context():
    """A brand new guest: empty roster, Standard Points, 1 week window."""
    # so changing one guest's roster can never change the default
    return deepcopy(_DEFAULT)


def get_context(request):
    """Return this visitor's context, or a fresh default one."""
    context = _read_cookie(request)
    # Keys starting with _ (like _roster_id) only ever come from the database, never the cookie
    context = {key: value for key, value in context.items() if not key.startswith("_")}

    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        # Logged in: the roster, managers, and taken players come from their
        # saved roster instead, and scoring from its linked profile if it
        # has one. The window still comes from the cookie.
        from league.saved_rosters import load_into_context
        load_into_context(request, context)
    return context


def _read_cookie(request):
    raw = request.COOKIES.get(COOKIE_NAME)
    if not raw:
        return default_context()

    try:
        context = signing.loads(raw, salt=SALT)
    except signing.BadSignature:
        # Someone edited the cookie by hand, or SECRET_KEY changed. Start over.
        return default_context()

    if not _is_valid(context):
        return default_context()
    return context


def save_context(response, context):
    """Save the context on the way out: the database for logged in users, the cookie for everyone."""
    cookie_context = context
    roster_id = context.get("_roster_id")
    if roster_id is not None:
        # get_context only sets _roster_id to one of this user's own rosters
        from league.models import Roster
        from league.saved_rosters import write_roster
        roster = Roster.objects.filter(id=roster_id).first()
        if roster is not None:
            write_roster(roster, context)
        # Keep their roster out of the cookie, so it isn't left behind after they log out
        empty = default_context()
        cookie_context = {key: value for key, value in context.items() if not key.startswith("_")}
        cookie_context.update(roster=empty["roster"], managers=[], taken=[])

        profile_id = context.get("_profile_id")
        if profile_id is not None:
            # Scoring changes go into the linked profile, and stay out of the cookie too
            from league.models import ScoringProfile
            from league.scoring_profiles import write_profile
            profile = ScoringProfile.objects.filter(id=profile_id).first()
            if profile is not None:
                write_profile(profile, context["scoring"])
            cookie_context["scoring"] = empty["scoring"]

    response.set_cookie(
        COOKIE_NAME,
        signing.dumps(cookie_context, salt=SALT, compress=True),
        # No max_age or expires on purpose: the browser deletes it when it closes.
        httponly=True,                # JavaScript on the page can't read it
        samesite="Lax",               # not sent along with requests from other sites
        secure=not settings.DEBUG,    # HTTPS only once deployed
    )
    return response


def _is_valid(context):
    """True if the cookie has the shape we expect, and the version matches."""
    try:
        return (
            context["version"] == VERSION
            and context["window"] in WINDOWS
            and all(isinstance(s["slot"], str)
                    and (s["player"] is None or isinstance(s["player"], int))
                    for s in context["roster"])
            and context["scoring"]["type"] in ("points", "categories")
            and isinstance(context["managers"], list)
            and isinstance(context["taken"], list)
        )
    except (KeyError, TypeError):
        return False