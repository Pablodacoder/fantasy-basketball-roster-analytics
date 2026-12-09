"""Tests for the Trade Evaluator page."""
from datetime import date, timedelta

from django.core import signing
from django.test import TestCase

from league.context import COOKIE_NAME, SALT, default_context
from league.utils.trade_stats import CURRENT_SEASON
from nba.models import BoxScore, Game, Player, Team


class TradePageTests(TestCase):

    def setUp(self):
        knicks = Team.objects.create(id=1610612752, abbreviation="NYK", name="New York Knicks")
        celtics = Team.objects.create(id=1610612738, abbreviation="BOS", name="Boston Celtics")
        Player.objects.create(id=1, full_name="Jalen Brunson", team=knicks, positions=["PG"])
        Player.objects.create(id=2, full_name="Josh Hart", team=knicks, positions=["SG"])
        Player.objects.create(id=3, full_name="Jayson Tatum", team=celtics, positions=["SF"])
        # 10 games this season: Brunson scores 30 a game, Hart scores 10
        for n in range(10):
            game = Game.objects.create(id=f"G{n:011d}", season=CURRENT_SEASON,
                                       game_date=date(2026, 10, 25) + timedelta(days=n),
                                       home_team=knicks, away_team=celtics, status="final")
            BoxScore.objects.create(player_id=1, game=game, minutes=35, pts=30)
            BoxScore.objects.create(player_id=2, game=game, minutes=30, pts=10)

    def test_results_show_star_ratings(self):
        page = self.client.post("/trade", {"give": "Josh Hart", "get": "Jalen Brunson", "categories": ["pts"]}).content.decode()
        self.assertIn("Overall impact", page)
        self.assertIn('class="star-on"', page)    # yellow stars are on the page
        self.assertIn("/ 5", page)

    def test_helps_hurts_and_even_follow_the_stars(self):
        # Hart for Brunson: way more points (Helps), and the same steals (Even)
        page = self.client.post("/trade", {"give": "Josh Hart", "get": "Jalen Brunson", "categories": ["pts", "stl"]}).content.decode()
        self.assertIn("<td>Helps</td>", page)
        self.assertIn("<td>Even</td>", page)
        # The other way around: way fewer points (Hurts)
        page = self.client.post("/trade", {"give": "Jalen Brunson", "get": "Josh Hart", "categories": ["pts"]}).content.decode()
        self.assertIn("<td>Hurts</td>", page)
        self.assertIn("Hurts your team", page)

    def test_player_names_can_be_typed_in_any_capitals(self):
        page = self.client.post("/trade", {"give": "josh hart", "get": "JALEN BRUNSON"}).content.decode()
        self.assertIn("Overall impact", page)

    def test_name_that_isnt_a_player_shows_an_error(self):
        page = self.client.post("/trade", {"give": "Josh Hart", "get": "Michael Jordan"}).content.decode()
        self.assertIn("We couldn&#x27;t find a player named Michael Jordan", page)

    def test_page_has_the_list_of_names_to_search(self):
        page = self.client.get("/trade").content.decode()
        self.assertIn('list="give-names"', page)
        self.assertIn('<option value="Jalen Brunson">NYK</option>', page)

    # Using the My Roster and League pages

    def set_league(self, my_players, managers):
        """Give this guest a roster and a league, the same way the cookie stores them."""
        league = default_context()
        for i, player_id in enumerate(my_players):
            league["roster"][i]["player"] = player_id
        league["managers"] = managers
        self.client.cookies[COOKIE_NAME] = signing.dumps(league, salt=SALT, compress=True)

    def names_in(self, page, list_id):
        """The part of the page inside one datalist."""
        return page.split(f'id="{list_id}"')[1].split("</datalist>")[0]

    def test_both_sides_show_everyone_by_default(self):
        self.set_league([2], [{"name": "Mike", "players": [1]}])
        page = self.client.get("/trade").content.decode()
        self.assertIn("Jalen Brunson", self.names_in(page, "give-names"))
        self.assertIn("Josh Hart", self.names_in(page, "give-names"))
        self.assertIn("Jayson Tatum", self.names_in(page, "get-names"))

    def test_give_from_my_roster(self):
        self.set_league([2], [])
        page = self.client.get("/trade?give_from=roster").content.decode()
        self.assertIn("Josh Hart", self.names_in(page, "give-names"))
        self.assertNotIn("Jalen Brunson", self.names_in(page, "give-names"))
        self.assertIn('<option value="roster" selected>My Roster</option>', page)

    def test_no_roster_means_no_roster_choice(self):
        page = self.client.get("/trade?give_from=roster").content.decode()
        self.assertNotIn('name="give_from" form="pick-lists"', page)
        self.assertIn("Jalen Brunson", self.names_in(page, "give-names"))

    def test_trade_with_shows_that_managers_players(self):
        self.set_league([2], [{"name": "Mike", "players": [1]}, {"name": "Sam", "players": [3]}])
        page = self.client.get("/trade?trade_with=1").content.decode()
        self.assertIn("Jayson Tatum", self.names_in(page, "get-names"))
        self.assertNotIn("Jalen Brunson", self.names_in(page, "get-names"))
        self.assertIn('<option value="1" selected>Sam</option>', page)

    def test_bad_trade_with_shows_anyone(self):
        self.set_league([2], [{"name": "Mike", "players": [1]}])
        page = self.client.get("/trade?trade_with=7").content.decode()
        self.assertIn("Jalen Brunson", self.names_in(page, "get-names"))
        self.assertIn("Jayson Tatum", self.names_in(page, "get-names"))

    def test_choices_are_kept_after_evaluating(self):
        self.set_league([2], [{"name": "Mike", "players": [1]}, {"name": "Sam", "players": [3]}])
        page = self.client.post("/trade", {"give": "Josh Hart", "get": "Jalen Brunson", "categories": ["pts"],
                                           "give_from": "roster", "trade_with": "0"}).content.decode()
        self.assertIn("Overall impact", page)
        self.assertIn('<option value="roster" selected>My Roster</option>', page)
        self.assertIn('<option value="0" selected>Mike</option>', page)