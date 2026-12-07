"""
Scoring page.

Everything about scoring lives in this one file: the presets from
requirements Appendix A.4, the form that checks point values, and the view.
The user's choice is saved in the guest cookie (league/context.py), or in a
saved scoring profile for logged in users (league/scoring_profiles.py).
"""
from django import forms
from django.shortcuts import render

from league.context import get_context, save_context
from league.scoring_profiles import PROFILE_ACTIONS, profile_action, profiles_page

# Stats a points league can score, in the order the page shows them
POINT_STATS = [
    ("pts", "PTS"), ("reb", "REB"), ("ast", "AST"), ("stl", "STL"), ("blk", "BLK"),
    ("tov", "TO"), ("fg3m", "3PM"), ("fgm", "FGM"), ("fga", "FGA"), ("ftm", "FTM"), ("fta", "FTA"),
]

# Stats a category league can turn on or off: the standard 9 first, then the rest
CATEGORY_STATS = [
    ("pts", "PTS"), ("reb", "REB"), ("ast", "AST"), ("stl", "STL"), ("blk", "BLK"),
    ("fg3m", "3PM"), ("fg_pct", "FG%"), ("ft_pct", "FT%"), ("tov", "TO"),
    ("fgm", "FGM"), ("fga", "FGA"), ("ftm", "FTM"), ("fta", "FTA"),
]
CATEGORY_KEYS = [key for key, _ in CATEGORY_STATS]
STANDARD_CATEGORY_COUNT = 9

# Presets from requirements Appendix A.4
STANDARD_POINTS = {"pts": 1.0, "reb": 1.2, "ast": 1.5, "stl": 3.0, "blk": 3.0, "tov": -1.0}
PRESETS = {
    "standard_points": {
        "label": "Standard Points",
        "type": "points",
        "weights": STANDARD_POINTS,
    },
    "expanded_points": {
        "label": "Expanded Points",
        "type": "points",
        # Standard, plus 3PM +1.0 and each missed field goal -0.5.
        # A miss is an attempt that wasn't made, so -0.5 per miss = FGA -0.5 and FGM +0.5.
        "weights": {**STANDARD_POINTS, "fg3m": 1.0, "fgm": 0.5, "fga": -0.5},
    },
    "standard_9cat": {
        "label": "Standard 9-Category",
        "type": "categories",
        "categories": CATEGORY_KEYS[:STANDARD_CATEGORY_COUNT],
    },
}
# What switching the league type loads 
DEFAULT_PRESET_FOR_TYPE = {"points": "standard_points", "categories": "standard_9cat"}


def preset_scoring(name):
    """The scoring settings for a preset, in the shape the cookie stores."""
    preset = PRESETS[name]
    scoring = {"type": preset["type"], "preset": name}
    if preset["type"] == "points":
        scoring["weights"] = dict(preset["weights"])
    else:
        scoring["categories"] = list(preset["categories"])
    return scoring


class PointsForm(forms.Form):
    """One box per stat. Each must be a number from -10 to +10."""

    ERROR = "Enter a number from -10 to +10."

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for key, label in POINT_STATS:
            self.fields[key] = forms.DecimalField(
                label=label,
                min_value=-10,
                max_value=10,
                error_messages={"required": self.ERROR, "invalid": self.ERROR,
                                "min_value": self.ERROR, "max_value": self.ERROR},
                widget=forms.NumberInput(attrs={"step": "any"}),
            )

    def weights(self):
        """The cleaned values, leaving out stats worth 0 so the cookie stays small."""
        return {key: float(value) for key, value in self.cleaned_data.items() if value != 0}


def scoring_view(request):
    context = get_context(request)
    scoring = context["scoring"]
    points_form = None
    changed = False
    profile_message = profile_error = None

    if request.method == "POST":
        action = request.POST.get("action")
        if action in PROFILE_ACTIONS and request.user.is_authenticated:
            profile_message, profile_error = profile_action(request, context)
            scoring = context["scoring"]
            changed = True
        elif action == "preset" and request.POST.get("preset") in PRESETS:
            scoring = preset_scoring(request.POST["preset"])
            changed = True
        elif action == "type" and request.POST.get("type") in DEFAULT_PRESET_FOR_TYPE:
            if request.POST["type"] != scoring["type"]:
                scoring = preset_scoring(DEFAULT_PRESET_FOR_TYPE[request.POST["type"]])
                changed = True
        elif action == "reset" and scoring.get("preset") in PRESETS:
            scoring = preset_scoring(scoring["preset"])  # "Reset to preset"
            changed = True
        elif action == "points" and scoring["type"] == "points":
            points_form = PointsForm(request.POST)
            if points_form.is_valid():
                scoring = {**scoring, "weights": points_form.weights()}
                changed = True
                points_form = None  # show the saved values below
            # If it's not valid, nothing is saved and the form shows its errors
        elif action == "categories" and scoring["type"] == "categories":
            chosen = request.POST.getlist("categories")
            scoring = {**scoring, "categories": [key for key in CATEGORY_KEYS if key in chosen]}
            changed = True

    if points_form is None and scoring["type"] == "points":
        current = scoring.get("weights", {})
        points_form = PointsForm(initial={key: current.get(key, 0) for key, _ in POINT_STATS})

    category_count = len(scoring.get("categories", []))
    page = {
        "scoring": scoring,
        "presets": PRESETS,
        "edited": scoring.get("preset") in PRESETS and scoring != preset_scoring(scoring["preset"]),
        "points_form": points_form,
        "category_stats": CATEGORY_STATS,
        "category_count": category_count,
        "category_warning": scoring["type"] == "categories" and category_count != STANDARD_CATEGORY_COUNT,
        "profile_message": profile_message,
        "profile_error": profile_error,
        **profiles_page(request, context),
    }

    # HTMX pattern: an HTMX request gets just the panel back, a normal visit gets the whole page
    template = "partials/scoring_panel.html" if request.htmx else "scoring.html"
    response = render(request, template, page)
    if changed:
        context["scoring"] = scoring
        save_context(response, context)
    return response