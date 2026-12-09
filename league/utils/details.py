from django.shortcuts import get_object_or_404
from nba.models import Player, BoxScore

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import plotly.express.colors as colors
from sklearn.linear_model import LinearRegression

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

# Set colors to plotly's default
stat_colors = {
    "Minutes": colors.qualitative.Plotly[0],
    "Points": colors.qualitative.Plotly[1],
    "Rebounds": colors.qualitative.Plotly[2],
    "Assists": colors.qualitative.Plotly[3],
    "Steals": colors.qualitative.Plotly[4],
    "Blocks": colors.qualitative.Plotly[5]
}

def convert_box_scores_to_df(box_scores, stats):
    names = [column_names.get(k) for k in stats]
    
    box_score_df = pd.DataFrame(columns=names)
    if box_scores:
        box_score_df = pd.DataFrame.from_records(box_scores).sort_values(by="game__game_date")
        box_score_df['game__game_date'] = pd.to_datetime(box_score_df['game__game_date'])
        box_score_df['minutes'] = box_score_df["minutes"].astype(float) # Converts Decimal to float
        box_score_df.columns = names # Renames columns
    return box_score_df

def calc_stats(box_score_df: pd.DataFrame, stats):
    score_df = pd.DataFrame(
        { 
            "Average": box_score_df[stats].mean(axis=0).round(1),
        }
    )
    return score_df

def predict_score(box_score_df, stats):
    model = LinearRegression()
    x = box_score_df.index.to_numpy().reshape(-1, 1)
    
    predictions = {}
    for stat in stats:
        y = box_score_df[stat]
        model.fit(x, y)
        
        next = len(x) + 1
        prediction = model.predict([[next]])
        
        # Ensures the prediction does not go below 0
        predictions[stat] = np.max([prediction[0], 0]).round(2)
    
    return predictions

def create_plot(box_score_df, stats, predictions=None):
    fig = go.Figure()
    
    dates = box_score_df["Date"]
    
    for stat in stats:
        # Historical data plot
        fig.add_trace(go.Scatter( 
            x=dates,
            y=box_score_df[stat],
            mode='lines+markers',
            name=stat,
            line=dict(color=stat_colors[stat]),
            legendgroup=stat,
            hovertemplate=f'{stat}: %{{y}}<extra></extra>',
        ))
        
        if predictions is not None:
            # Sets the predicted date to tomorrow
            tomorrow = pd.Timestamp.today().normalize() + pd.Timedelta(days=1)
            
            # Prediction line
            fig.add_trace(go.Scatter(
                x=[dates.iloc[-1], tomorrow],
                y=[box_score_df[stat].iloc[-1], predictions[stat]],
                mode='lines',
                line={"color":stat_colors[stat], "dash": "dash"},
                legendgroup=stat,
                hoverinfo='skip',
                showlegend=False,
            ))
            
            # Prediction marker
            fig.add_trace(go.Scatter(
                x=[tomorrow],
                y=[predictions[stat]],
                mode='markers',
                name=f'{stat} Prediction',
                marker={"color":stat_colors[stat]},
                legendgroup=stat,
                hovertemplate=f'{stat}: %{{y}}<extra></extra>',
                showlegend=False,
            ))
    
    # Calculates the earliest Monday
    first_date = pd.to_datetime(box_score_df["Date"]).min()
    monday = first_date.to_period("W-SUN").start_time
    
    # Starts the chart on a Monday
    fig.update_xaxes(
        tick0=monday,
        dtick=(7 * 24 * 60 * 60 * 1000), # One week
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

def create_pie(score_df):
    df = score_df.iloc[1:] # all rows except minutes
    column_names = list(score_df.index)[1:] # all row names except minutes
    fig = px.pie(df, values="Average", names=column_names,
                    title="Stat Breakdown Per Game",
                    color=column_names,
                    color_discrete_map=stat_colors)
    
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
    
    stats = list(column_names.values())[1:]

    # Make a prediction of how the player will perform if viewing the current season
    predictions = predict_score(box_score_df, stats) if season == "2026-2027" or season == None else None
    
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