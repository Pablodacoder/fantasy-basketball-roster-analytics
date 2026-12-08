"""
trade_analyzer/engine.py
Pure statistical calculation engine for multi-season baselines,
Per-36 normalizations, rolling game window analytics, rate of change,
next-game projections, top-15 vs. bottom-15 opponent tier splits,
multi-player package aggregation, and home vs. away splits.
"""

STAT_FIELDS = ["pts", "reb", "ast", "stl", "blk", "tov", "fg3m", "fgm", "fga", "ftm", "fta"]


def _sanitize_boxes(box_scores):
    """
    Safely normalizes a box-score collection into a list, guarding against
    None or unexpected container types.
    """
    try:
        if not box_scores:
            return []
        return list(box_scores)
    except Exception:
        return []


def _safe_get_stat(box, field, default=0.0):
    """
    Safely extracts a numeric stat from a dictionary or model object.
    """
    try:
        if box is None:
            return float(default)
        raw = box.get(field, default) if isinstance(box, dict) else getattr(box, field, default)
        if raw is None:
            return float(default)
        return float(raw)
    except (TypeError, ValueError, AttributeError):
        return float(default)


def _safe_take_last_games(
    current_boxes,
    last_season_boxes,
    window_size,
    allow_cross_season_fallback=True,
    strict_window=False,
):
    """
    Safely selects up to `window_size` most recent games actually played by a player.
    If the player has fewer games than `window_size` (e.g. a rookie or injury-shortened
    history), uses all games they actually played rather than failing or padding zeros.
    """
    try:
        target_n = int(window_size)
        if target_n <= 0:
            target_n = 1
    except (TypeError, ValueError):
        target_n = 5

    curr_list = _sanitize_boxes(current_boxes)
    last_list = _sanitize_boxes(last_season_boxes)

    try:
        curr_count = len(curr_list)
        if curr_count >= target_n:
            selected = curr_list[-target_n:]
            return {
                "boxes": selected,
                "games_requested": target_n,
                "games_used": len(selected),
                "status": "current_season_only",
            }

        if allow_cross_season_fallback:
            needed = target_n - curr_count
            backfill = last_list[-needed:] if (needed > 0 and len(last_list) > 0) else []
            combined = backfill + curr_list
            selected = combined[-target_n:] if len(combined) > target_n else combined

            if len(selected) < target_n:
                status = (
                    f"partial_available_games (Requested {target_n}, "
                    f"only {len(selected)} played games available across selected seasons)"
                )
            elif backfill:
                status = (
                    f"cross_season_fallback (Used {len(curr_list)} current + "
                    f"{len(backfill)} last season games)"
                )
            else:
                status = f"current_season_partial (Used {len(selected)} games)"

            return {
                "boxes": selected,
                "games_requested": target_n,
                "games_used": len(selected),
                "status": status,
            }

        if strict_window and curr_count < target_n:
            return {
                "error": "insufficient_games",
                "message": (
                    f"Not enough games this season ({curr_count}/{target_n}). "
                    "Please select a smaller sample size or choose the 'Both' option."
                ),
            }

        return {
            "boxes": curr_list,
            "games_requested": target_n,
            "games_used": curr_count,
            "status": f"current_season_available ({curr_count}/{target_n} games played)",
        }

    except Exception as exc:
        fallback_boxes = curr_list or last_list
        return {
            "boxes": fallback_boxes,
            "games_requested": target_n,
            "games_used": len(fallback_boxes),
            "status": f"recovered_from_error ({exc})",
        }


def calculate_per_game_averages(box_scores):
    """
    Computes standard per-game averages from a list of box score dictionaries or model objects.
    """
    boxes = _sanitize_boxes(box_scores)
    if not boxes:
        return {field: 0.0 for field in STAT_FIELDS}, 0

    totals = {field: 0.0 for field in STAT_FIELDS}
    games_played = len(boxes)

    for box in boxes:
        for field in STAT_FIELDS:
            totals[field] += _safe_get_stat(box, field, 0.0)

    averages = {field: round(totals[field] / games_played, 2) for field in STAT_FIELDS}
    return averages, games_played


def calculate_per_36_rates(box_scores):
    """
    Normalizes box score metrics to a Per-36 minute baseline.
    Formula: (Stat Total / Total Minutes Played) * 36
    """
    boxes = _sanitize_boxes(box_scores)
    if not boxes:
        return {field: 0.0 for field in STAT_FIELDS}

    totals = {field: 0.0 for field in STAT_FIELDS}
    total_minutes = 0.0

    for box in boxes:
        mins = _safe_get_stat(box, "minutes", 0.0)
        if mins <= 0:
            continue
        total_minutes += mins
        for field in STAT_FIELDS:
            totals[field] += _safe_get_stat(box, field, 0.0)

    if total_minutes <= 0:
        return {field: 0.0 for field in STAT_FIELDS}

    per_36 = {field: round((totals[field] / total_minutes) * 36.0, 2) for field in STAT_FIELDS}
    return per_36


def get_blended_baseline(last_season_boxes, current_season_boxes, season_mode="both"):
    """
    Computes player baselines based on user filter selection:
      - 'last': Strictly last season's stats
      - 'current': Strictly current season's stats
      - 'both': Dynamic sample-size weighting (games / games + 15)
    """
    curr_boxes = _sanitize_boxes(current_season_boxes)
    last_boxes = _sanitize_boxes(last_season_boxes)

    last_avg, last_gp = calculate_per_game_averages(last_boxes)
    curr_avg, curr_gp = calculate_per_game_averages(curr_boxes)

    last_p36 = calculate_per_36_rates(last_boxes)
    curr_p36 = calculate_per_36_rates(curr_boxes)

    if season_mode == "last":
        if last_gp == 0 and curr_gp > 0:
            return {"per_game": curr_avg, "per_36": curr_p36, "games_played": curr_gp, "mode": "current_fallback"}
        return {"per_game": last_avg, "per_36": last_p36, "games_played": last_gp, "mode": "last"}
    elif season_mode == "current":
        if curr_gp == 0 and last_gp > 0:
            return {"per_game": last_avg, "per_36": last_p36, "games_played": last_gp, "mode": "last_fallback"}
        return {"per_game": curr_avg, "per_36": curr_p36, "games_played": curr_gp, "mode": "current"}

    # Default 'both' (Dynamic Weighting Blending)
    if curr_gp == 0:
        return {"per_game": last_avg, "per_36": last_p36, "games_played": last_gp, "mode": "last_fallback"}
    if last_gp == 0:
        return {"per_game": curr_avg, "per_36": curr_p36, "games_played": curr_gp, "mode": "current_fallback"}

    curr_weight = curr_gp / (curr_gp + 15.0)
    last_weight = 1.0 - curr_weight

    blended_pg = {}
    blended_p36 = {}

    for field in STAT_FIELDS:
        blended_pg[field] = round((curr_avg[field] * curr_weight) + (last_avg[field] * last_weight), 2)
        blended_p36[field] = round((curr_p36[field] * curr_weight) + (last_p36[field] * last_weight), 2)

    return {
        "per_game": blended_pg,
        "per_36": blended_p36,
        "games_played": curr_gp + last_gp,
        "mode": "both",
        "weights": {"current": round(curr_weight, 2), "last": round(last_weight, 2)},
    }


def calculate_advanced_metrics(averages):
    """
    Computes True Shooting Percentage (TS%) and Points Responsible For (PRF)
    from a per-game averages dictionary.
    """
    pts = _safe_get_stat(averages, "pts", 0.0)
    ast = _safe_get_stat(averages, "ast", 0.0)
    fga = _safe_get_stat(averages, "fga", 0.0)
    fta = _safe_get_stat(averages, "fta", 0.0)

    # True Shooting Percentage: PTS / (2 * (FGA + 0.44 * FTA))
    ts_denom = 2.0 * (fga + (0.44 * fta))
    ts_pct = round((pts / ts_denom) * 100.0, 1) if ts_denom > 0 else 0.0

    # Points Responsible For: PTS + (2.2 * AST)
    prf = round(pts + (2.2 * ast), 1)

    return {
        "ts_pct": ts_pct,
        "prf": prf,
    }


def get_rolling_window_baseline(
    current_boxes,
    last_season_boxes,
    window_size,
    allow_cross_season_fallback=True,
    strict_window=False,
):
    """
    Computes rolling game window averages (e.g. past 5, 10, 15, 20, 25, 40, 65 games).
    Uses the games actually played up to `window_size`, backfilling from last season
    when enabled and available without dragging down stats with unplayed games.
    """
    selection = _safe_take_last_games(
        current_boxes=current_boxes,
        last_season_boxes=last_season_boxes,
        window_size=window_size,
        allow_cross_season_fallback=allow_cross_season_fallback,
        strict_window=strict_window,
    )
    if "error" in selection:
        return selection

    target_boxes = selection["boxes"]
    averages, gp = calculate_per_game_averages(target_boxes)
    p36 = calculate_per_36_rates(target_boxes)
    advanced = calculate_advanced_metrics(averages)

    return {
        "per_game": averages,
        "per_36": p36,
        "advanced": advanced,
        "games_played": gp,
        "games_requested": selection["games_requested"],
        "status": selection["status"],
    }


# --- Rate of Change (Momentum / Trend) Analytics ---

def _extract_stat_series(box_scores):
    """
    Extracts chronological series for core stats plus derived advanced metrics
    ('ts_pct' and 'prf') from ordered box scores.
    """
    series = {field: [] for field in STAT_FIELDS}
    series["ts_pct"] = []
    series["prf"] = []

    for box in _sanitize_boxes(box_scores):
        row = {field: _safe_get_stat(box, field, 0.0) for field in STAT_FIELDS}
        adv = calculate_advanced_metrics(row)

        for field in STAT_FIELDS:
            series[field].append(row[field])
        series["ts_pct"].append(adv["ts_pct"])
        series["prf"].append(adv["prf"])

    return series


def _linear_slope_per_game(values):
    """
    Computes least-squares slope (average change per game step) over a series.
    Returns (slope_per_game, net_change).
    """
    n = len(values)
    if n < 2:
        return 0.0, 0.0

    net_change = round(float(values[-1] - values[0]), 2)
    mean_x = (n - 1) / 2.0
    mean_y = sum(values) / n

    numerator = sum((i - mean_x) * (y - mean_y) for i, y in enumerate(values))
    denominator = sum((i - mean_x) ** 2 for i in range(n))

    slope = (numerator / denominator) if denominator > 0 else 0.0
    return round(slope, 3), net_change


def _select_boxes_for_filter(
    current_boxes,
    last_season_boxes,
    filter_mode="last_5",
    allow_cross_season_fallback=True,
    strict_window=False,
):
    """
    Selects chronological box scores for:
      - 'current': whole current season (falls back to last season if current is empty)
      - 'last': whole last season (falls back to current season if last is empty)
      - 'both': full combined history (last season -> current season)
      - 'last_N' / 'past_N' / int N: rolling N games actually played
    """
    curr_list = _sanitize_boxes(current_boxes)
    last_list = _sanitize_boxes(last_season_boxes)

    if filter_mode == "current":
        if not curr_list and last_list:
            return {"boxes": last_list, "status": "last_season_fallback"}
        return {"boxes": curr_list, "status": "current_season"}
    if filter_mode == "last":
        if not last_list and curr_list:
            return {"boxes": curr_list, "status": "current_season_fallback"}
        return {"boxes": last_list, "status": "last_season"}
    if filter_mode == "both":
        return {"boxes": last_list + curr_list, "status": "both_seasons"}

    if isinstance(filter_mode, int):
        window_size = filter_mode
    else:
        digits = "".join(ch for ch in str(filter_mode) if ch.isdigit())
        window_size = int(digits) if digits else 5

    return _safe_take_last_games(
        current_boxes=curr_list,
        last_season_boxes=last_list,
        window_size=window_size,
        allow_cross_season_fallback=allow_cross_season_fallback,
        strict_window=strict_window,
    )


def calculate_rate_of_change(
    current_boxes,
    last_season_boxes,
    filter_mode="last_5",
    allow_cross_season_fallback=True,
    strict_window=False,
):
    """
    Calculates per-game rate of change (slope) and net change for each stat
    under the selected season or rolling game window filter.
    """
    selection = _select_boxes_for_filter(
        current_boxes=current_boxes,
        last_season_boxes=last_season_boxes,
        filter_mode=filter_mode,
        allow_cross_season_fallback=allow_cross_season_fallback,
        strict_window=strict_window,
    )
    if "error" in selection:
        return selection

    boxes = selection["boxes"]
    series_map = _extract_stat_series(boxes)

    rates_per_game = {}
    net_changes = {}

    for stat, values in series_map.items():
        slope, net_delta = _linear_slope_per_game(values)
        rates_per_game[stat] = slope
        net_changes[stat] = net_delta

    return {
        "filter_mode": filter_mode,
        "status": selection["status"],
        "games_analyzed": len(boxes),
        "rate_per_game": rates_per_game,
        "net_change": net_changes,
    }


# --- Next-N-Game Projections ---

def project_next_games(
    current_boxes,
    last_season_boxes,
    num_games=5,
    season_mode="both",
    trend_window=5,
    trend_weight=0.25,
    game_contexts=None,
):
    """
    Projects per-game averages and N-game totals (default: next 5 games)
    for core stats and advanced metrics ('ts_pct', 'prf').
    """
    try:
        horizon = max(1, int(num_games))
    except (TypeError, ValueError):
        horizon = 5

    baseline = get_blended_baseline(
        last_season_boxes=last_season_boxes,
        current_season_boxes=current_season_boxes,
        season_mode=season_mode,
    )
    base_pg = baseline.get("per_game", {})

    trend = calculate_rate_of_change(
        current_boxes=current_boxes,
        last_season_boxes=last_season_boxes,
        filter_mode=trend_window,
        allow_cross_season_fallback=True,
    )
    rates = trend.get("rate_per_game", {}) if "error" not in trend else {}

    half_horizon = horizon / 2.0
    blended_per_game = {}

    for field in STAT_FIELDS:
        base_val = _safe_get_stat(base_pg, field, 0.0)
        slope = _safe_get_stat(rates, field, 0.0)
        trend_adjustment = slope * half_horizon * trend_weight
        blended_per_game[field] = max(0.0, base_val + trend_adjustment)

    per_game_projections = []
    contexts = list(game_contexts or []) if game_contexts else []

    for idx in range(horizon):
        ctx = contexts[idx] if idx < len(contexts) and isinstance(contexts[idx], dict) else {}
        min_factor = _safe_get_stat(ctx, "minutes_factor", 1.0)
        opp_factor = _safe_get_stat(ctx, "opp_def_factor", 1.0)
        b2b_factor = 0.93 if ctx.get("is_b2b") else 1.0

        context_mult = max(0.75, min(1.25, min_factor * opp_factor * b2b_factor))

        game_row = {}
        for field in STAT_FIELDS:
            val = blended_per_game[field]
            if field in {"pts", "reb", "ast", "stl", "blk", "tov", "fg3m", "fgm", "fga", "ftm", "fta"}:
                val = max(0.0, val * context_mult)
            game_row[field] = val

        adv = calculate_advanced_metrics(game_row)
        game_row.update(adv)
        per_game_projections.append(game_row)

    totals = {}
    averages = {}
    all_keys = list(STAT_FIELDS) + ["ts_pct", "prf"]

    for key in all_keys:
        vals = [row[key] for row in per_game_projections]
        if key == "ts_pct":
            tot_pts = sum(r["pts"] for r in per_game_projections)
            tot_fga = sum(r["fga"] for r in per_game_projections)
            tot_fta = sum(r["fta"] for r in per_game_projections)
            denom = 2.0 * (tot_fga + 0.44 * tot_fta)
            avg_ts = round((tot_pts / denom) * 100.0, 1) if denom > 0 else 0.0
            averages[key] = avg_ts
            totals[key] = avg_ts
        else:
            total_val = sum(vals)
            totals[key] = round(total_val, 1)
            averages[key] = round(total_val / horizon, 2)

    return {
        "games": horizon,
        "season_mode": baseline.get("mode", season_mode),
        "per_game_projected": averages,
        "window_totals": totals,
        "game_by_game": [
            {k: round(v, 2) for k, v in row.items()} for row in per_game_projections
        ],
    }


# --- Top 15 vs. Bottom 15 Opponent Tier Filter ---

def _is_top_15_opponent(box, top_15_teams=None):
    """
    Determines whether a box score came against a Top-15 team (ranks 1..15)
    or Bottom-15 team (ranks 16..30). Supports:
      1. `top_15_teams`: collection/set of team IDs or abbreviations (e.g. {"BOS", "OKC", ...})
      2. `opp_rank` attribute/key: integer 1..30 (1-15 = Top 15, 16-30 = Bottom 15)
      3. `is_top_15_opp` boolean attribute/key
    Returns True for Top 15, False for Bottom 15, or None if tier cannot be determined.
    """
    get_val = box.get if isinstance(box, dict) else lambda f: getattr(box, f, None)

    if top_15_teams is not None:
        top_set = set(top_15_teams)
        for key in ("opponent", "opp_team", "opp_abbr", "opp_team_id", "opponent_id"):
            val = get_val(key)
            if val is not None:
                return val in top_set

    opp_rank = get_val("opp_rank")
    if opp_rank is not None:
        try:
            return int(opp_rank) <= 15
        except (TypeError, ValueError):
            pass

    flag = get_val("is_top_15_opp")
    if flag is not None:
        return bool(flag)

    return None


def filter_boxes_by_opponent_tier(box_scores, tier="all", top_15_teams=None):
    """
    Filters box scores by opponent strength tier:
      - 'top_15': games played against Top-15 teams
      - 'bottom_15': games played against Bottom-15 teams
      - 'all': all games
    """
    boxes = _sanitize_boxes(box_scores)
    if tier == "all":
        return boxes

    filtered = []
    for box in boxes:
        try:
            is_top = _is_top_15_opponent(box, top_15_teams=top_15_teams)
            if is_top is None:
                continue
            if tier == "top_15" and is_top:
                filtered.append(box)
            elif tier == "bottom_15" and not is_top:
                filtered.append(box)
        except Exception:
            continue

    return filtered


def get_opponent_tier_split(current_boxes, last_season_boxes=None, season_mode="current", top_15_teams=None):
    """
    Computes separate per-game, per-36, and advanced stats against Top-15 teams
    vs. Bottom-15 teams (plus the differential between Top-15 and Bottom-15).
    """
    curr_boxes = _sanitize_boxes(current_boxes)
    last_boxes = _sanitize_boxes(last_season_boxes)

    if season_mode == "last":
        source_boxes = last_boxes if last_boxes else curr_boxes
    elif season_mode == "both":
        source_boxes = last_boxes + curr_boxes
    else:
        source_boxes = curr_boxes if curr_boxes else last_boxes

    top_boxes = filter_boxes_by_opponent_tier(source_boxes, tier="top_15", top_15_teams=top_15_teams)
    bottom_boxes = filter_boxes_by_opponent_tier(source_boxes, tier="bottom_15", top_15_teams=top_15_teams)

    top_avg, top_gp = calculate_per_game_averages(top_boxes)
    top_p36 = calculate_per_36_rates(top_boxes)
    top_adv = calculate_advanced_metrics(top_avg)

    bot_avg, bot_gp = calculate_per_game_averages(bottom_boxes)
    bot_p36 = calculate_per_36_rates(bottom_boxes)
    bot_adv = calculate_advanced_metrics(bot_avg)

    top_all = {**top_avg, **top_adv}
    bot_all = {**bot_avg, **bot_adv}
    top_vs_bottom_diff = {
        stat: round(_safe_get_stat(top_all, stat, 0.0) - _safe_get_stat(bot_all, stat, 0.0), 2)
        for stat in top_all.keys()
    }

    return {
        "season_mode": season_mode,
        "top_15": {
            "per_game": top_avg,
            "per_36": top_p36,
            "advanced": top_adv,
            "games_played": top_gp,
        },
        "bottom_15": {
            "per_game": bot_avg,
            "per_36": bot_p36,
            "advanced": bot_adv,
            "games_played": bot_gp,
        },
        "top_vs_bottom_diff": top_vs_bottom_diff,
    }


# --- Multi-Player Package Aggregation ---

SUMMED_PACKAGE_KEYS = list(STAT_FIELDS) + ["prf"]


def aggregate_player_package(player_baselines, use_per_36=False):
    """
    Aggregates stats across a list of player baseline dicts (e.g. 1-for-1, 2-for-2,
    up to 4+ players per side) to compare full trade packages.
    """
    players = _sanitize_boxes(player_baselines)
    if not players:
        empty_stats = {k: 0.0 for k in SUMMED_PACKAGE_KEYS}
        return {
            "player_count": 0,
            "total_games_played": 0,
            "package_stats": empty_stats,
            "advanced": {
                "fg_pct": 0.0,
                "ft_pct": 0.0,
                "ts_pct": 0.0,
                "prf": 0.0,
            },
        }

    totals = {k: 0.0 for k in SUMMED_PACKAGE_KEYS}
    total_gp = 0

    for p in players:
        if not isinstance(p, dict):
            continue
        base_stats = p.get("per_36", {}) if use_per_36 else p.get("per_game", {})
        adv_stats = p.get("advanced") or calculate_advanced_metrics(p.get("per_game", {}))
        total_gp += int(_safe_get_stat(p, "games_played", 0))

        for field in STAT_FIELDS:
            totals[field] += _safe_get_stat(base_stats, field, 0.0)

        prf_val = adv_stats.get("prf")
        if prf_val is None:
            prf_val = calculate_advanced_metrics(base_stats)["prf"]
        totals["prf"] += float(prf_val or 0.0)

    package_stats = {k: round(v, 2) for k, v in totals.items()}
    fgm = package_stats.get("fgm", 0.0)
    fga = package_stats.get("fga", 0.0)
    ftm = package_stats.get("ftm", 0.0)
    fta = package_stats.get("fta", 0.0)
    pts = package_stats.get("pts", 0.0)

    fg_pct = round((fgm / fga) * 100.0, 1) if fga > 0 else 0.0
    ft_pct = round((ftm / fta) * 100.0, 1) if fta > 0 else 0.0
    ts_denom = 2.0 * (fga + (0.44 * fta))
    ts_pct = round((pts / ts_denom) * 100.0, 1) if ts_denom > 0 else 0.0

    advanced = {
        "fg_pct": fg_pct,
        "ft_pct": ft_pct,
        "ts_pct": ts_pct,
        "prf": round(package_stats["prf"], 1),
    }

    return {
        "player_count": len(players),
        "total_games_played": total_gp,
        "package_stats": package_stats,
        "advanced": advanced,
    }


def evaluate_trade_package_differential(package_a_baselines, package_b_baselines, use_per_36=False):
    """
    Aggregates Side A and Side B player packages and returns raw differentials
    (Side A minus Side B) across summed stats and shooting/efficiency metrics.
    """
    pkg_a = aggregate_player_package(package_a_baselines, use_per_36=use_per_36)
    pkg_b = aggregate_player_package(package_b_baselines, use_per_36=use_per_36)

    combined_a = {**pkg_a["package_stats"], **pkg_a["advanced"]}
    combined_b = {**pkg_b["package_stats"], **pkg_b["advanced"]}

    differentials = {
        stat: round(_safe_get_stat(combined_a, stat, 0.0) - _safe_get_stat(combined_b, stat, 0.0), 2)
        for stat in combined_a.keys()
    }

    return {
        "package_a": pkg_a,
        "package_b": pkg_b,
        "differentials": differentials,
    }


# --- Home vs. Away Splits ---

def _is_home_game(box):
    """
    Determines whether a box score was a home game (True) or away/road game (False).
    Returns None if home/away status cannot be determined from the box score.
    """
    get_val = box.get if isinstance(box, dict) else lambda f: getattr(box, f, None)

    is_home = get_val("is_home")
    if is_home is not None:
        return bool(is_home)

    for key in ("home_away", "location", "site", "venue_type"):
        val = get_val(key)
        if isinstance(val, str):
            norm = val.strip().lower()
            if norm in {"home", "h", "vs"}:
                return True
            if norm in {"away", "road", "a", "@"}:
                return False

    team = get_val("team") or get_val("player_team") or get_val("team_abbr")
    home_team = get_val("home_team") or get_val("home_team_abbr")
    if team is not None and home_team is not None:
        return team == home_team

    return None


def filter_boxes_by_home_away(box_scores, location="all"):
    """
    Filters box scores by game location:
      - 'home': home games only
      - 'away': away/road games only
      - 'all': all games
    """
    boxes = _sanitize_boxes(box_scores)
    if location == "all":
        return boxes

    filtered = []
    for box in boxes:
        try:
            home_flag = _is_home_game(box)
            if home_flag is None:
                continue
            if location == "home" and home_flag:
                filtered.append(box)
            elif location == "away" and not home_flag:
                filtered.append(box)
        except Exception:
            continue

    return filtered


def get_home_away_split(current_boxes, last_season_boxes=None, season_mode="current"):
    """
    Computes separate per-game, per-36, and advanced stats for Home games
    vs. Away games (plus the differential between Home and Away).
    """
    curr_boxes = _sanitize_boxes(current_boxes)
    last_boxes = _sanitize_boxes(last_season_boxes)

    if season_mode == "last":
        source_boxes = last_boxes if last_boxes else curr_boxes
    elif season_mode == "both":
        source_boxes = last_boxes + curr_boxes
    else:
        source_boxes = curr_boxes if curr_boxes else last_boxes

    home_boxes = filter_boxes_by_home_away(source_boxes, location="home")
    away_boxes = filter_boxes_by_home_away(source_boxes, location="away")

    home_avg, home_gp = calculate_per_game_averages(home_boxes)
    home_p36 = calculate_per_36_rates(home_boxes)
    home_adv = calculate_advanced_metrics(home_avg)

    away_avg, away_gp = calculate_per_game_averages(away_boxes)
    away_p36 = calculate_per_36_rates(away_boxes)
    away_adv = calculate_advanced_metrics(away_avg)

    home_all = {**home_avg, **home_adv}
    away_all = {**away_avg, **away_adv}
    home_vs_away_diff = {
        stat: round(_safe_get_stat(home_all, stat, 0.0) - _safe_get_stat(away_all, stat, 0.0), 2)
        for stat in home_all.keys()
    }

    return {
        "season_mode": season_mode,
        "home": {
            "per_game": home_avg,
            "per_36": home_p36,
            "advanced": home_adv,
            "games_played": home_gp,
        },
        "away": {
            "per_game": away_avg,
            "per_36": away_p36,
            "advanced": away_adv,
            "games_played": away_gp,
        },
        "home_vs_away_diff": home_vs_away_diff,
    }
