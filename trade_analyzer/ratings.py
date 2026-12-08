"""
trade_analyzer/ratings.py
Maps statistical differentials and rate-of-change trends into 1-5 star ratings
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
# For turnovers ("tov"), fewer turnovers is better, so we evaluate (-diff).
STAR_THRESHOLDS = {
    # Basic Stats
    "pts":    [-4.0, -0.5, 1.49, 4.99],
    "reb":    [-2.5, -0.3, 0.99, 2.99],
    "ast":    [-2.5, -0.3, 0.99, 2.99],
    "stl":    [-0.8, -0.15, 0.24, 0.69],
    "blk":    [-0.8, -0.15, 0.24, 0.69],
    "3pm":    [-1.2, -0.2, 0.49, 1.39],
    "fg3m":   [-1.2, -0.2, 0.49, 1.39],
    "fg_pct": [-4.5, -1.0, 0.99, 3.49],
    "ft_pct": [-5.0, -1.0, 0.99, 3.99],
    "tov":    [-1.2, -0.4, 0.19, 0.79],

    # Advanced Metrics
    "ts_pct": [-4.0, -1.0, 0.99, 3.49],
    "prf":    [-5.0, -1.0, 1.99, 5.99],
}

# Magnitude thresholds for POSITIVE per-game trend (slope) to earn 2, 3, 4, or 5 stars.
TREND_SIGNIFICANCE_THRESHOLDS = {
    "pts":    [0.4, 1.0, 1.8, 2.5],
    "reb":    [0.25, 0.6, 1.1, 1.6],
    "ast":    [0.25, 0.6, 1.1, 1.6],
    "stl":    [0.08, 0.18, 0.30, 0.45],
    "blk":    [0.08, 0.18, 0.30, 0.45],
    "3pm":    [0.12, 0.28, 0.50, 0.75],
    "fg3m":   [0.12, 0.28, 0.50, 0.75],
    "fgm":    [0.20, 0.45, 0.80, 1.20],
    "fga":    [0.30, 0.70, 1.20, 1.80],
    "ftm":    [0.15, 0.35, 0.60, 0.90],
    "fta":    [0.20, 0.45, 0.80, 1.20],
    "tov":    [0.10, 0.25, 0.45, 0.70],
    "fg_pct": [0.40, 0.90, 1.60, 2.50],
    "ft_pct": [0.50, 1.10, 2.00, 3.00],
    "ts_pct": [0.40, 0.90, 1.60, 2.50],
    "prf":    [0.60, 1.40, 2.50, 3.80],
}


def get_rating_label(stars):
    """Returns the text label paired with a 1-5 star rating."""
    return RATING_LABELS.get(int(stars), "Fair")


def calculate_star_impact(stat_differential):
    """
    Legacy helper mapping absolute differential magnitude to a 1-5 star tier.
    """
    abs_diff = abs(stat_differential)

    if abs_diff >= 5.0:
        return 5
    elif abs_diff >= 3.5:
        return 4
    elif abs_diff >= 2.0:
        return 3
    elif abs_diff >= 1.0:
        return 2
    else:
        return 1


def calculate_category_stars(diff, stat_name):
    """
    Converts a numerical stat difference (Player A minus Player B)
    into a 1-5 star rating based on direction and stat significance.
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
    per_game stats and advanced metrics, returning stars and matching labels.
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

    composite_mean = (
        round(sum(star_ratings.values()) / len(star_ratings), 2)
        if star_ratings
        else 1.0
    )

    return {
        "differentials": differentials,
        "star_ratings": star_ratings,
        "rating_labels": rating_labels,
        "composite_mean": composite_mean,
        "composite_label": get_rating_label(round(composite_mean)),
    }


def rate_trend_significance(rate_per_game, stat_name):
    """
    Rates how significant a stat's per-game rate of change is on a 1-5 scale.
    Returns (stars, direction) where direction is 'up', 'down', or 'flat'.
    """
    effective_rate = -rate_per_game if stat_name == "tov" else rate_per_game

    if abs(effective_rate) < 1e-6:
        direction = "flat"
    elif effective_rate > 0:
        direction = "up"
    else:
        direction = "down"

    if effective_rate <= 0:
        return 1, direction

    t1, t2, t3, t4 = TREND_SIGNIFICANCE_THRESHOLDS.get(
        stat_name, [0.25, 0.60, 1.10, 1.60]
    )

    if effective_rate < t1:
        stars = 1
    elif effective_rate < t2:
        stars = 2
    elif effective_rate < t3:
        stars = 3
    elif effective_rate < t4:
        stars = 4
    else:
        stars = 5

    return stars, direction


def evaluate_trend_ratings(rate_per_game_map):
    """
    Maps {stat: rate_per_game} to star ratings, labels, and trend directions.
    """
    star_ratings = {}
    rating_labels = {}
    directions = {}

    for stat, rate in rate_per_game_map.items():
        stars, direction = rate_trend_significance(rate, stat)
        star_ratings[stat] = stars
        rating_labels[stat] = get_rating_label(stars)
        directions[stat] = direction

    trend_mean = (
        round(sum(star_ratings.values()) / len(star_ratings), 2)
        if star_ratings
        else 1.0
    )

    return {
        "trend_stars": star_ratings,
        "trend_labels": rating_labels,
        "trend_directions": directions,
        "trend_composite_mean": trend_mean,
        "trend_composite_label": get_rating_label(round(trend_mean)),
    }
