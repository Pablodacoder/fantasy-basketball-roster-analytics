import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import plotly.express.colors as colors

# Set colors to plotly's default
stat_colors = {
    "Minutes": colors.qualitative.Plotly[0],
    "Points": colors.qualitative.Plotly[1],
    "Rebounds": colors.qualitative.Plotly[2],
    "Assists": colors.qualitative.Plotly[3],
    "Steals": colors.qualitative.Plotly[4],
    "Blocks": colors.qualitative.Plotly[5]
}

def create_plot(box_score_df, stats, predictions=None):
    """ Creates Plotly figure of all the scores provided by box_score_df

    Uses Date column in box_score_df

    stats should be a list of all stats to be plotted

    A prediction line will be added if predictions have been provided.
    """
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
    """Creates a pie chart of a player's average score breakdown

    Returns html with plotlyjs disabled (assumes it has been included from a previous plot)
    """
    df = score_df.iloc[1:] # all rows except minutes
    stats = list(score_df.index)[1:] # all row names except minutes

    fig = px.pie(df, values="Average", names=stats,
                    title="Stat Breakdown Per Game",
                    color=stats,
                    color_discrete_map=stat_colors)
    
    fig.update_traces(
        hovertemplate="%{label}: %{value} (%{percent})",
    )
    
    pie_div = fig.to_html(full_html=False,
                          include_plotlyjs=False,
                          config={'displaylogo': False})
    
    return pie_div