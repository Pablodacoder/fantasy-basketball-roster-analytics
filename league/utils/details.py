from django.shortcuts import get_object_or_404
from nba.models import Player, BoxScore

import pandas as pd
import plotly.express as px

from .seasons import seasons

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

def convert_box_scores_to_df(box_scores, columns):
    names = [column_names.get(k) for k in columns]
    
    box_score_df = pd.DataFrame(columns=names)
    if box_scores:
        box_score_df = pd.DataFrame.from_records(box_scores).sort_values(by="game__game_date")
        box_score_df['game__game_date'] = pd.to_datetime(box_score_df['game__game_date'])
        box_score_df['minutes'] = box_score_df["minutes"].astype(float) # Converts Decimal to float
        box_score_df.columns = names # Renames columns
    return box_score_df

def calc_stats(box_score_df: pd.DataFrame, columns):
    score_df = pd.DataFrame(
        { 
            "Total": box_score_df[columns].sum(axis=0),
            "Min": box_score_df[columns].min(axis=0),
            "Max": box_score_df[columns].max(axis=0),
            "Median": box_score_df[columns].median(axis=0),
            "Average": box_score_df[columns].mean(axis=0).round(1),
        }
    )
    return score_df

def create_plot(box_score_df, columns):
    fig = px.line(box_score_df, 
                    x='Date', 
                    y=columns, 
                    markers=True
                )
    
    fig.update_traces(
        hovertemplate=None,
    )
    
    # Calculates the earliest Monday
    first_date = pd.to_datetime(box_score_df["Date"]).min()
    monday = first_date.to_period("W-SUN").start_time
    
    # Starts the chart on a Monday
    fig.update_xaxes(
        tick0=monday,
        dtick=(7 * 24 * 60 * 60 * 1000) # One week
    )
    
    fig.update_layout(
        xaxis_title="Date",
        yaxis_title="Score",
        legend_title_text="Stats",
        hovermode='x unified',
        #plot_bgcolor="rgba(0, 0, 0, 0)",
        paper_bgcolor="rgba(0, 0, 0, 0)",
    )
    
    plot_div = fig.to_html(full_html=False, 
                            include_plotlyjs='cdn', 
                            config={'displaylogo': False})
    return plot_div

def create_pie(score_df, columns):
    df = score_df.iloc[1:] # all rows except minutes
    column_names = list(score_df.index)[1:] # all row names except minutes
    fig = px.pie(df, values="Total", names=column_names,
                    title="Stat Breakdown Per Game")
    
    fig.update_traces(
        hovertemplate="%{label}: %{value} (%{percent})",
    )
    
    pie_div = fig.to_html(  full_html=False,
                            include_plotlyjs=False,
                            config={'displaylogo': False})
    
    return pie_div

def get_player_details(p_id: int, season: str | None = None):
    p = get_object_or_404(Player, id=p_id)
    
    if season is None:
        season_start, season_end = seasons["2026-2027"]
    else:
        season_start, season_end = seasons[season]
    
    box_scores = BoxScore.objects.filter(player=p).filter(game__game_date__gte=season_start).filter(game__game_date__lte=season_end).values(
        *list(column_names)
    )#.filter(game__game_date__lt="2025-01-01")

    # Exits early if the player has not played yet
    if not box_scores.exists():
        context = {"player": p, "scores": None, "plot_div": None}
        return context
    
    # Convert to Dataframe for easier calculations
    box_score_df = convert_box_scores_to_df(box_scores, list(column_names))

    # Creates plotly chart of the player's scores
    plot_div = create_plot(box_score_df, list(column_names.values())[1:])
    

    # Gets the player's Totals, Median, Mean, Min, and Max scores for the season
    score_df = calc_stats(box_score_df, list(column_names.values())[1:])
    
    pie_div = create_pie((score_df), "Total")
    
    scores = score_df.T.to_html()
    
    context = { "player": p, 
                "scores": scores, 
                "plot_div": plot_div,
                "pie_div": pie_div
                }
    
    return context