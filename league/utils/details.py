from django.shortcuts import get_object_or_404
from nba.models import Player, BoxScore

import pandas as pd
import plotly.express as px
from plotly.offline import plot

def convert_box_scores_to_df(box_scores, columns):
    box_score_df = pd.DataFrame(columns=columns)
    if box_scores:
        box_score_df = pd.DataFrame.from_records(box_scores).sort_values(by="game__game_date")
        box_score_df.columns = columns # Renames columns
        box_score_df['minutes'] = box_score_df["minutes"].astype(float) # Converts Decimal to float
    return box_score_df

def calc_stats(box_score_df, columns):
    
    score_df = pd.DataFrame(
        { 
            "Total": box_score_df[columns].sum(axis=0),
            "Median": box_score_df[columns].median(axis=0),
            "Mean": box_score_df[columns].mean(axis=0).round(2),
            "Min": box_score_df[columns].min(axis=0),
            "Max": box_score_df[columns].max(axis=0),
        }
    )
    return score_df

def get_player_details(p_id: int):
    columns = ['date', 'minutes', 'pts', 'reb', 'ast', 'stl', 'blk']
    
    p = get_object_or_404(Player, id=p_id)    
    box_scores = BoxScore.objects.filter(player=p).filter(game__game_date__gte="2026-10-01").values(
        'game__game_date', 'minutes', 'pts', 'reb', 'ast', 'stl', 'blk'
    )#.filter(game__game_date__lt="2025-01-01")
    
    # Exits early if he has not played yet
    if not box_scores.exists():
        context = {"player": p, "scores": None, "plot_div": None}
        return context
    
    # Convert to Dataframe for easier calculations
    box_score_df = convert_box_scores_to_df(box_scores, columns)

    # Creates plotly chart of the player's scores
    fig = px.line(box_score_df, x='date', y=columns[1:], markers=True)
    plot_div = plot(fig, output_type='div', include_plotlyjs='cdn')

    # Gets the player's Totals, Median, Mean, Min, and Max scores for the season
    score_df = calc_stats(box_score_df, columns[1:])
    print(score_df)
    
    # Basic table of the player's scores
    # TODO Convert to dictionary, create custom partial
    df_html = score_df.to_html(
        classes=[""]
    )
    
    context = { "player": p, 
                "scores": df_html, 
                "plot_div": plot_div
                }
    
    return context