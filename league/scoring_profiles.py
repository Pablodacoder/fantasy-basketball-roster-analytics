"""
Saved scoring profiles for logged in users.

A user can save up to 3 named scoring setups and link one to each saved roster.
While a roster has a linked profile, that profile is the roster's scoring:
the Scoring page shows it, and every change on the page is saved into it.
A roster with no linked profile keeps its scoring in the cookie, like a guest.

Every lookup filters by the user, so nobody can use, rename, or delete
someone else's profile.
"""
from django.shortcuts import get_object_or_404

from league.models import Roster, ScoringProfile

MAX_PROFILES = 3
MAX_PROFILE_NAME = 50     # the ScoringProfile.name column holds 50 characters
PROFILE_ACTIONS = ("save_profile", "use_profile", "unlink_profile", "rename_profile", "delete_profile")


def profile_scoring(profile):
    """Turn a saved profile into the scoring dict the pages use."""
    scoring = {"type": profile.type, "preset": profile.preset}
    if profile.type == "points":
        scoring["weights"] = dict(profile.weights)
    else:
        scoring["categories"] = list(profile.categories)
    return scoring


def write_profile(profile, scoring):
    """Save a scoring dict into a profile."""
    profile.type = scoring["type"]
    profile.preset = scoring.get("preset", "custom")
    profile.weights = scoring.get("weights", {}) if scoring["type"] == "points" else {}
    profile.categories = scoring.get("categories", []) if scoring["type"] == "categories" else []
    profile.save()


def load_profile(roster, context):
    """If this roster has a linked profile, use its scoring."""
    profile = roster.scoring_profile
    if profile is not None:
        context["scoring"] = profile_scoring(profile)
        context["_profile_id"] = profile.id


def name_problem(user, name, skip_id=None):
    if not name:
        return "Enter a name."
    if len(name) > MAX_PROFILE_NAME:
        return f"Names can be up to {MAX_PROFILE_NAME} characters."
    if ScoringProfile.objects.filter(user=user, name__iexact=name).exclude(id=skip_id).exists():
        return f'You already have a profile named "{name}".'
    return None


def link(roster, profile, context):
    roster.scoring_profile = profile
    roster.save(update_fields=["scoring_profile"])
    if profile is None:
        context.pop("_profile_id", None)
    else:
        context["_profile_id"] = profile.id


def profile_action(request, context):
    """Handle one of the saved profile buttons. Returns (message, error)."""
    user = request.user
    action = request.POST.get("action")
    name = " ".join(request.POST.get("name", "").split())
    roster = Roster.objects.get(id=context["_roster_id"], user=user)

    if action == "save_profile":
        error = name_problem(user, name)
        if not error and ScoringProfile.objects.filter(user=user).count() >= MAX_PROFILES:
            error = f"You can save up to {MAX_PROFILES} profiles. Delete one to make room."
        if error:
            return None, error
        profile = ScoringProfile(user=user, name=name)
        write_profile(profile, context["scoring"])
        link(roster, profile, context)
        return f'Saved "{name}" and linked it to {roster.name}.', None

    if action == "unlink_profile":
        link(roster, None, context)
        return f"{roster.name} no longer uses a saved profile. Your settings stay the same.", None

    # Only ever look up profiles that belong to this user
    profile = get_object_or_404(ScoringProfile, id=request.POST.get("profile") or 0, user=user)

    if action == "use_profile":
        link(roster, profile, context)
        context["scoring"] = profile_scoring(profile)
        return f'{roster.name} now uses "{profile.name}".', None

    if action == "rename_profile":
        error = name_problem(user, name, skip_id=profile.id)
        if error:
            return None, error
        message = f'Renamed "{profile.name}" to "{name}".'
        profile.name = name
        profile.save(update_fields=["name"])
        return message, None

    # delete_profile: any roster linked to it goes back to no profile (on_delete=SET_NULL)
    if context.get("_profile_id") == profile.id:
        context.pop("_profile_id")
    message = f'Deleted "{profile.name}".'
    profile.delete()
    return message, None


def profiles_page(request, context):
    """What the Saved profiles section of the Scoring page needs."""
    if not request.user.is_authenticated:
        return {}
    profiles = list(ScoringProfile.objects.filter(user=request.user).order_by("id"))
    active_id = context.get("_profile_id")
    return {
        "profiles": profiles,
        "active_profile_id": active_id,
        "active_profile": next((p for p in profiles if p.id == active_id), None),
        "roster_name": context.get("_roster_name"),
        "can_save_profile": len(profiles) < MAX_PROFILES,
        "max_profiles": MAX_PROFILES,
    }