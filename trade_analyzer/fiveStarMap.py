"""
trade_analyzer/ratings.py
Maps raw statistical differentials (Player A minus Player B) into 1-5 star ratings
and matching outcome labels across basic box score stats and advanced metrics.
"""

RATING_LABELS = {
    1: "Loss",
    2: "Little gain",
    3: "Fair",
    4: "Good",
    5: "Great",
}

# Directional cutoffs: [loss_max, little_gain_max, fair_max, good_max]
# For standard stats (higher diff = better for Player A):
#   <= c0 -> 1 ("Loss")
#   <= c1 -> 2 ("Little gain")
#   <= c2 -> 3 ("Fair")
#   <= c3 -> 4 ("Good")
#   >  c3 -> 5 ("Great")
#
# For turnovers ("tov"), fewer turnovers is better, so we evaluate (-diff):
#   e.g. diff = -1.5 (Player A commits 1.5 fewer TOVs) -> -diff = +1.5 -> 5 ("Great")
#   e.g. diff = +2.5 (Player A commits 2.5 more TOVs) -> -diff = -2.5 -> 1 ("Loss")
STAR_THRESHOLDS = {
    # Basic Stats
    "pts":    [-4.0, -0.5, 1.49, 4.99],
    "reb":    [-2.5, -0.3, 0.99, 2.99],
    "ast":    [-2.5, -0.3, 0.99, 2.99],
    "stl":    [-0.8, -0.15, 0.24, 0.69],
    "blk":    [-0.8, -0.15, 0.24, 0.69],
    "3pm":    [-1.2, -0.2, 0.49, 1.39],
    "fg_pct": [-4.5, -1.0, 0.99, 3.49],
    "ft_pct": [-5.0, -1.0, 0.99, 3.99],
    "tov":    [-1.2, -0.4, 0.19, 0.79],  # evaluated against (-diff)

    # Advanced Metrics
    "ts_pct": [-4.0, -1.0, 0.99, 3.49],
    "prf":    [-5.0, -1.0, 1.99, 5.99],
}


def get_rating_label(stars):
    """Returns the text label paired with a 1-5 star rating."""
    return RATING_LABELS.get(int(stars), "Fair")


def calculate_category_stars(diff, stat_name):
    """
    Converts a numerical stat difference (Player A minus Player B)
    into a 1-5 star rating based on direction and magnitude.
    """
    effective_diff = -diff if stat_name == "tov" else diff
    c0, c1, c2, c3 = STAR_THRESHOLDS.get(stat_name, [-2.0, -0.5, 1.0, 3.0])

    if effective_diff <= c0:
        return 1
    elif effective_diff <= c1:
        return 2
    elif effective_diff <= c2:
        return 3
    elif effective_diff <= c3:
        return 4
    else:
        return 5


def evaluate_trade_differential(baseline_a, baseline_b):
    """
    Computes direct stat differentials (Player A minus Player B) across
    both per_game stats and advanced metrics, assigning 1-5 star ratings
    and matching labels for each category.
    """
    stats_a = baseline_a.get("per_game", {})
    stats_b = baseline_b.get("per_game", {})

    advanced_a = baseline_a.get("advanced", {})
    advanced_b = baseline_b.get("advanced", {})

    differentials = {}
    star_ratings = {}
    rating_labels = {}

    combined_a = {**stats_a, **advanced_a}
    combined_b = {**stats_b, **advanced_b}

    for stat in combined_a.keys():
        val_a = combined_a.get(stat, 0.0)
        val_b = combined_b.get(stat, 0.0)

        try:
            diff = round(float(val_a) - float(val_b), 2)
        except (TypeError, ValueError):
            diff = 0.0

        stars = calculate_category_stars(diff, stat)
        differentials[stat] = diff
        star_ratings[stat] = stars
        rating_labels[stat] = get_rating_label(stars)

    if star_ratings:
        composite_mean = round(sum(star_ratings.values()) / len(star_ratings), 2)
    else:
        composite_mean = 1.0

    composite_label = get_rating_label(round(composite_mean))

    return {
        "differentials": differentials,
        "star_ratings": star_ratings,
        "rating_labels": rating_labels,
        "composite_mean": composite_mean,
        "composite_label": composite_label,
    }
