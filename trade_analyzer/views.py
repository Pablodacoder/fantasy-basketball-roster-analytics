from django.http import JsonResponse
from django.shortcuts import render

from .engine import (
    calculate_advanced_metrics,
    calculate_per_game_averages,
    calculate_per_36_rates,
    calculate_rate_of_change,
    get_blended_baseline,
    get_opponent_tier_split,
    get_rolling_window_baseline,
    project_next_games,
)
from .ratings import (
    evaluate_trade_differential,
    evaluate_trend_ratings,
)

# Replace with your actual model imports from `nba.models` / `league.models`
# from nba.models import Player, BoxScore


def _attach_advanced(baseline):
    """Ensures `advanced` metrics are present on a baseline dict."""
    if baseline and "per_game" in baseline and "advanced" not in baseline:
        baseline["advanced"] = calculate_advanced_metrics(baseline["per_game"])
    return baseline


def _parse_window_size(request):
    """
    Reads the user's chosen previous-game count from POST or GET.
    Checks common parameter names (`window_size`, `rolling_window`, `num_games`, `games`).
    Returns an int if a valid positive number was selected, or None if not set.
    """
    for key in ("window_size", "rolling_window", "num_games", "games"):
        raw = (request.POST.get(key) or request.GET.get(key) or "").strip()
        if raw.isdigit() and int(raw) > 0:
            return int(raw)
    return None


def trade_analyzer_view(request):
    context = {
        "result": None,
        "error": None,
    }

    if request.method == "POST":
        player_a_id = request.POST.get("player_a") or request.POST.get("player_a_id")
        player_b_id = request.POST.get("player_b") or request.POST.get("player_b_id")
        season_mode = request.POST.get("season_mode", "both")
        opponent_tier = request.POST.get("opponent_tier", "all")
        selected_window = _parse_window_size(request)

        if not player_a_id or not player_b_id:
            context["error"] = "Please select both Player A and Player B."
            return render(request, "trade/trade_evaluator.html", context)

        # Replace with your actual queries for Player A and Player B box scores
        a_curr, a_last = [], []
        b_curr, b_last = [], []

        if opponent_tier in ("top_15", "bottom_15"):
            split_a = get_opponent_tier_split(a_curr, a_last, season_mode=season_mode)
            split_b = get_opponent_tier_split(b_curr, b_last, season_mode=season_mode)
            base_a = split_a[opponent_tier]
            base_b = split_b[opponent_tier]
        elif selected_window is not None:
            base_a = get_rolling_window_baseline(
                a_curr,
                a_last,
                selected_window,
                allow_cross_season_fallback=(season_mode == "both"),
            )
            base_b = get_rolling_window_baseline(
                b_curr,
                b_last,
                selected_window,
                allow_cross_season_fallback=(season_mode == "both"),
            )
            if "error" in base_a:
                context["error"] = base_a["message"]
                return render(request, "trade/trade_evaluator.html", context)
            if "error" in base_b:
                context["error"] = base_b["message"]
                return render(request, "trade/trade_evaluator.html", context)
        else:
            base_a = _attach_advanced(
                get_blended_baseline(a_last, a_curr, season_mode=season_mode)
            )
            base_b = _attach_advanced(
                get_blended_baseline(b_last, b_curr, season_mode=season_mode)
            )

        comparison = evaluate_trade_differential(base_a, base_b)

        trend_filter = selected_window if selected_window is not None else season_mode
        trend_a = calculate_rate_of_change(
            a_curr,
            a_last,
            filter_mode=trend_filter,
            allow_cross_season_fallback=(season_mode == "both"),
        )
        trend_b = calculate_rate_of_change(
            b_curr,
            b_last,
            filter_mode=trend_filter,
            allow_cross_season_fallback=(season_mode == "both"),
        )
        trend_ratings_a = (
            evaluate_trend_ratings(trend_a["rate_per_game"])
            if "error" not in trend_a
            else {}
        )
        trend_ratings_b = (
            evaluate_trend_ratings(trend_b["rate_per_game"])
            if "error" not in trend_b
            else {}
        )

        # Pass whatever horizon/window the user picked into projections if provided
        proj_horizon = selected_window if selected_window is not None else 1
        proj_a = project_next_games(
            a_curr,
            a_last,
            num_games=proj_horizon,
            season_mode=season_mode,
            trend_window=trend_filter,
        )
        proj_b = project_next_games(
            b_curr,
            b_last,
            num_games=proj_horizon,
            season_mode=season_mode,
            trend_window=trend_filter,
        )

        payload = {
            "selected_window": selected_window,
            "baseline_a": base_a,
            "baseline_b": base_b,
            "comparison": comparison,
            "trend_a": {**(trend_a if "error" not in trend_a else {}), **trend_ratings_a},
            "trend_b": {**(trend_b if "error" not in trend_b else {}), **trend_ratings_b},
            "proj_a": proj_a,
            "proj_b": proj_b,
        }

        if request.headers.get("x-requested-with") == "XMLHttpRequest":
            return JsonResponse(payload)

        context["result"] = payload

    return render(request, "trade/trade_evaluator.html", context)
