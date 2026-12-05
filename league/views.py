from django.shortcuts import render, redirect, get_object_or_404
from django.db.models import Q
from django.http import HttpResponse
from engine import player
from nba.models import Player, Injury, BoxScore
from league.models import RosterList
from trade_analyzer.fiveStarMap import evaluate_trade_differential
from .scripts.trade_stats import CATEGORY_LABELS, NotEnoughGames, side_baseline, build_results
from .scripts.filters import player_model_filter, roster_player_model_filter

import pandas as pd
import plotly.express as px
from plotly.offline import plot

MAX_PLAYERS_PER_SIDE = 4  # change to 5 if the group decides to

# Create your views here.
def home(request):
    return render(request, 'index.html')

def roster_select(request):
    context = {"roster_list": RosterList.objects.all()}
    
    if request.method == "POST":
        print(request.POST)
        roster_name = request.POST['roster_name']
        if roster_name != "":
            print(f"Creating: {roster_name}")
            RosterList.objects.create(name=roster_name)
            context = {"roster_list": list(RosterList.objects.all())}
    
    return render(request, "roster_select.html", context)

def roster(request, r_id):
    template = 'roster.html'
    roster = get_object_or_404(RosterList, id=r_id)
    pl = roster_player_model_filter(request.POST, roster.to_id_list()).values("id", "full_name", "team__name", "positions", "recruited")
    
    return render(request, template, {"db_pl": pl, "roster": roster})

def update_player(request):
    if request.method == "POST":
        post = request.POST
        print(post)

        r_id = int(post.get("form_roster"))
        roster = get_object_or_404(RosterList, id=r_id)
        
        pos = post.get("position")
        
        # Remove player from roster
        if post.get("action") == "remove":
            p_id = int(post.get("form_player"))
            
            roster.remove_from_roster(p_id)
        # Add player to roster
        elif post.get("action") == "add":
            p_id = int(post.get("form_player"))
            p = get_object_or_404(Player, id=p_id)
            
            result = roster.add_to_roster(p.id, pos)
            if result == 0:
                print("Successfully added to roster")
        # Remove player from roster slot
        elif post.get("remove"):
            slot = post.get("remove")
            
            roster.remove_slot(slot)
            
    # Update player list
    player_list = roster_player_model_filter(post, roster.to_id_list()).values("id", "full_name", "team__name", "positions", "recruited")
        
    context = {"player_list": player_list, "roster": roster}
    return render(request, "partials/roster_area.html", context)

def refresh_list(request):
    pl, roster = [], None
    if request.method == "GET":
        player_list = roster_player_model_filter(request.POST, roster.to_id_list())
        roster = RosterList.objects.filter(id=request.POST.get("form_roster") or 0).first()
    return render(request, "partials/player_list.html", {"player_list": pl, "roster": roster})
        


def league(request):
    template = "placeholder.html"
    return render(request, template)

def search(request):
    template = "player_search.html"
    
    player_list = (Player.objects.filter(is_active=True)
                    .values("id", "full_name", "team__name", "positions")
                    .order_by("id"))
    context = {"player_list": player_list}
    
    return render(request, template, context)

def refresh_search(request):
    if request.method == "GET":
        post = request.GET
        
        player_list = player_model_filter(post)
    
    context = {"player_list": player_list}
    return render(request, "partials/search_list.html", context)

def player_details(request, p_id):
    p = get_object_or_404(Player, id=p_id)
    
    box_scores = BoxScore.objects.filter(player=p).filter(game__game_date__gte="2026-10-01").values(
        'game__game_date', 'minutes', 'pts', 'reb', 'ast', 'stl', 'blk'
    )
    
    columns = ['date', 'minutes', 'pts', 'reb', 'ast', 'stl', 'blk']
    
    plot_div = None  # stays None if he hasn't played yet, and the page says so
    if box_scores:
        box_score_df = pd.DataFrame.from_records(box_scores).sort_values(by="game__game_date")
        box_score_df.columns = columns # Renames columns
        box_score_df['minutes'] = box_score_df["minutes"].astype(float) # Converts Decimal to float
        
        fig = px.line(box_score_df, x='date', y=columns[1:])
        plot_div = plot(fig, output_type='div', include_plotlyjs='cdn')

    score_df = pd.DataFrame(
        { 
            "total": box_score_df[columns[1:]].sum(axis=0),
            "median": box_score_df[columns[1:]].median(axis=0),
            "mean": box_score_df[columns[1:]].mean(axis=0).round(2),
            "min": box_score_df[columns[1:]].min(axis=0),
            "max": box_score_df[columns[1:]].max(axis=0),
        }
    )

    print(score_df)
    
    df_html = score_df.to_html(
        classes=[""]
    )
    
    fig = px.line(box_score_df, x='date', y=columns[1:])
    plot_div = plot(fig, output_type='div', include_plotlyjs='cdn')
    
    context = { "player": p, 
                "scores": df_html, 
                "plot_div": plot_div
                }
    
    return render(request, "player_details.html", context)


def trade(request):
    """Trade evaluator page: pick players on each side, then show the star ratings."""
    context = {
        "players": Player.objects.filter(is_active=True).order_by("full_name"),
        "categories": CATEGORY_LABELS,
        "slots": range(MAX_PLAYERS_PER_SIDE),
        # Form defaults for a first visit (nothing picked yet).
        "give_slots": [""] * MAX_PLAYERS_PER_SIDE,
        "get_slots": [""] * MAX_PLAYERS_PER_SIDE,
        "selected_cats": list(CATEGORY_LABELS),
        "season_mode": "both",
        "last_n": "",
    }

    if request.method == "POST":
        # Read the form. Empty dropdowns come in as "", so skip them.
        give_ids = [x for x in request.POST.getlist("give") if x]
        get_ids = [x for x in request.POST.getlist("get") if x]
        cats = [c for c in request.POST.getlist("categories") if c in CATEGORY_LABELS]
        cats = cats or list(CATEGORY_LABELS)  # no boxes checked means use all
        season_mode = request.POST.get("season_mode", "both")
        last_n = int(request.POST.get("last_n") or 0) or None

        # Remember what the user picked so the form keeps it after submitting.
        context.update({
            "give_slots": request.POST.getlist("give"),
            "get_slots": request.POST.getlist("get"),
            "selected_cats": cats,
            "season_mode": season_mode,
            "last_n": request.POST.get("last_n", ""),
        })

        if not give_ids or not get_ids:
            context["error"] = "Pick at least one player on each side."
        elif set(give_ids) & set(get_ids):
            context["error"] = "The same player can't be on both sides."
        else:
            give = list(Player.objects.filter(id__in=give_ids))
            get = list(Player.objects.filter(id__in=get_ids))
            try:
                # "You get" goes first, so a positive difference means the user gains.
                result = evaluate_trade_differential(
                    side_baseline(get, season_mode, last_n, cats),
                    side_baseline(give, season_mode, last_n, cats),
                )
            except NotEnoughGames as e:
                context["error"] = str(e)
            else:
                context.update(build_results(result, cats))
                context["give_names"] = [p.full_name for p in give]
                context["get_names"] = [p.full_name for p in get]
                # Show an injury note for anyone not fully available.
                context["injuries"] = (Injury.objects
                                       .filter(player__in=give + get)
                                       .exclude(status=Injury.Status.AVAILABLE))

    return render(request, "trade.html", context)