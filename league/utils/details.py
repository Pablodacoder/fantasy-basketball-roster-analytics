from django.shortcuts import get_object_or_404
from django.db.models import F
from nba.models import Player, BoxScore

import pandas as pd

from .seasons import seasons, current_season
from .prediction import predict_score
from .plotter import create_plot, create_pie

# BoxScore field name: Human readable name
column_names = {    
                'game__game_date': 'Date', 
                'minutes': "Minutes", 
                'pts': "Points", 
                'reb': "Rebounds", 
                'ast': "Assists", 
                'stl': "Steals", 
                'blk': "Blocks",
                }

def convert_box_scores_to_df(box_scores, stats):
    names = [column_names.get(k) for k in stats]
    
    box_score_df = pd.DataFrame(columns=names)
    if box_scores:
        box_score_df = pd.DataFrame.from_records(box_scores).sort_values(by="Date")
        box_score_df['Date'] = pd.to_datetime(box_score_df['Date'])
        box_score_df['Minutes'] = box_score_df["Minutes"].astype(float) # Converts Decimal to float
    return box_score_df

def calc_stats(box_score_df: pd.DataFrame, stats):
    score_df = pd.DataFrame(
        { 
            "Average": box_score_df[stats].mean(axis=0).round(1),
        }
    )
    return score_df

def get_player_details(p_id: int, season: str | None = None):
    p = get_object_or_404(Player, id=p_id)
    
    if season is None:
        season_start, season_end = seasons["2026-2027"]
    else:
        season_start, season_end = seasons[season]

    stat_names = {
        stat_name: F(model_field_name) for model_field_name, stat_name in column_names.items()
    }
    box_scores = (BoxScore.objects.filter(player=p)
                            .values(
                                **stat_names
                            ).filter(Date__gte=season_start)
                            .filter(Date__lte=season_end))#.filter(game__game_date__lt="2025-01-01")

    # Exits early if the player has not played yet
    if not box_scores.exists():
        context = {"player": p, "scores": None, "plot_div": None}
        return context
    
    # Convert to Dataframe for easier calculations
    box_score_df = convert_box_scores_to_df(box_scores, list(column_names))
    
    stats = list(column_names.values())[1:]

    # Make a prediction of how the player will perform if viewing the current season
    predictions = (predict_score(box_score_df, stats) 
                    if season == current_season() or season == None
                    else None)
    
    # Creates plotly chart of the player's scores
    plot_div = create_plot(box_score_df, stats, predictions=predictions)

    # Gets the player's Totals, Median, Mean, Min, and Max scores for the season
    score_df = calc_stats(box_score_df, stats)
    
    pie_div = create_pie(score_df)
    
    scores = score_df.T.to_html()
    
    context = { "player": p, 
                "scores": scores, 
                "plot_div": plot_div,
                "pie_div": pie_div
                }
    
    return context