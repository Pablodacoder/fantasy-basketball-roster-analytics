from django.shortcuts import render, redirect, get_object_or_404
from django.db.models import Q
from django.http import HttpResponse
from engine import player
from nba.models import Player, Injury
from league.models import RosterList
from league.context import get_context
from trade_analyzer.fiveStarMap import evaluate_trade_differential
from .utils.trade_stats import CATEGORY_LABELS, NotEnoughGames, side_baseline, build_results
from .utils.filters import player_model_filter, roster_player_model_filter
from .utils.details import get_player_details

MAX_PLAYERS_PER_SIDE = 5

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
    pl = roster_player_model_filter(request.GET, roster.to_id_list()).values("id", "full_name", "team__name", "positions", "recruited")
    
    return render(request, template, {"db_pl": pl, "roster": roster})

def update_player(request):
    if request.method != "POST":
        return redirect("roster_select")   # nothing to update

    post = request.POST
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
        roster.remove_slot(post.get("remove"))

    if not request.htmx:
        return redirect("roster", r_id=r_id)   # Go back to the full page

    # HTMX: send back only the roster area, with the list still filtered
    player_list = roster_player_model_filter(post, roster.to_id_list()).values("id", "full_name", "team__name", "positions", "recruited")
    context = {"player_list": player_list, "roster": roster}
    return render(request, "partials/roster_area.html", context)

def refresh_list(request):
    # The filter form sends a GET, so the filters and the roster id are in request.GET
    roster = get_object_or_404(RosterList, id=request.GET.get("form_roster") or 0)
    player_list = roster_player_model_filter(request.GET, roster.to_id_list()).values("id", "full_name", "team__name", "positions", "recruited")
    return render(request, "partials/player_list.html", {"player_list": player_list, "roster": roster})
        


def league(request):
    template = "placeholder.html"
    return render(request, template)

def search(request):
    template = "player_search.html"
    
    player_list = (player_model_filter()
                    .values("id", "full_name", "team__name", "positions")
                    .order_by("full_name"))
    context = {"player_list": player_list}
    
    return render(request, template, context)

def refresh_search(request):
    if request.method == "GET":
        post = request.GET
        
        player_list = (player_model_filter(post)
                        .values("id", "full_name", "team__name", "positions")
                        .order_by("full_name"))
    
    context = {"player_list": player_list}
    return render(request, "partials/search_list.html", context)

def player_details(request, p_id):
    if request.htmx:
        print(request.GET)
        season_select = request.GET.get("season_select")
        context = get_player_details(p_id, season_select)
        return render(request, "partials/details_partial.html", context)
    
    context = get_player_details(p_id)
    
    return render(request, "player_details.html", context)


def find_players(names):
    """Turn the names typed in the trade boxes into players.
    Returns the players found and any names that didn't match anyone."""
    players, unknown = [], []
    for name in names:
        player = Player.objects.filter(is_active=True, full_name__iexact=name).first()
        if player is None:
            unknown.append(name)
        else:
            players.append(player)
    return players, unknown


def trade_lists(request):
    """The names each side of the trade suggests. By default both sides suggest every player.
    The user can choose to only see their My Roster players, or one league manager's players."""
    league = get_context(request)
    everyone = Player.objects.filter(is_active=True).select_related("team").order_by("full_name")

    # Player ids on my roster 
    my_ids = []
    for slot in league["roster"]:
        if slot["player"]:
            my_ids.append(slot["player"])

    # Number each manager so the dropdown can send back which one was picked
    managers = []
    for i, manager in enumerate(league["managers"]):
        managers.append({"value": str(i), "name": manager["name"], "players": manager["players"]})

    # The choices come from picking a dropdown, or from the trade form after evaluating
    if request.method == "POST":
        give_from = request.POST.get("give_from", "")
        trade_with = request.POST.get("trade_with", "")
    else:
        give_from = request.GET.get("give_from", "")
        trade_with = request.GET.get("trade_with", "")

    # You give: all players, or only My Roster
    if give_from == "roster" and my_ids:
        give_players = everyone.filter(id__in=my_ids)
    else:
        give_from = ""
        give_players = everyone

    # You get: all players, or only the picked manager's players
    get_players = everyone
    picked = None
    for manager in managers:
        if manager["value"] == trade_with:
            picked = manager
    if picked:
        get_players = everyone.filter(id__in=picked["players"])
    else:
        trade_with = ""

    return {
        "give_players": give_players,
        "get_players": get_players,
        "has_roster": len(my_ids) > 0,
        "give_from": give_from,
        "managers": managers,
        "trade_with": trade_with,
    }


def trade(request):
    """Trade evaluator page: type players on each side, then show the star ratings."""
    context = {
        "categories": CATEGORY_LABELS,
        "slots": range(MAX_PLAYERS_PER_SIDE),
        # Form defaults for a first visit.
        "give_slots": [""] * MAX_PLAYERS_PER_SIDE,
        "get_slots": [""] * MAX_PLAYERS_PER_SIDE,
        "selected_cats": list(CATEGORY_LABELS),
        "season_mode": "both",
        "last_n": "",
    }
    context.update(trade_lists(request))

    if request.method == "POST":
        # Read the form. Empty boxes come in as "", so skip them.
        give_names = [x.strip() for x in request.POST.getlist("give") if x.strip()]
        get_names = [x.strip() for x in request.POST.getlist("get") if x.strip()]
        cats = [c for c in request.POST.getlist("categories") if c in CATEGORY_LABELS]
        cats = cats or list(CATEGORY_LABELS)  # no boxes checked means use all
        season_mode = request.POST.get("season_mode", "both")
        last_n = int(request.POST.get("last_n") or 0) or None

        # Remember what the user typed so the form keeps it after submitting.
        context.update({
            "give_slots": request.POST.getlist("give"),
            "get_slots": request.POST.getlist("get"),
            "selected_cats": cats,
            "season_mode": season_mode,
            "last_n": request.POST.get("last_n", ""),
        })

        give, unknown_give = find_players(give_names)
        get, unknown_get = find_players(get_names)
        unknown = unknown_give + unknown_get

        if unknown:
            context["error"] = f"We couldn't find a player named {', '.join(unknown)}. Pick a name from the list as you type."
        elif not give or not get:
            context["error"] = "Pick at least one player on each side."
        elif {p.id for p in give} & {p.id for p in get}:
            context["error"] = "The same player can't be on both sides."
        else:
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