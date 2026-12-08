"""Tests for the Trade Evaluator page."""
from datetime import date, timedelta

from django.test import TestCase

from league.utils.trade_stats import CURRENT_SEASON
from nba.models import BoxScore, Game, Player, Team


class TradePageTests(TestCase):

    def setUp(self):
        knicks = Team.objects.create(id=1610612752, abbreviation="NYK", name="New York Knicks")
        celtics = Team.objects.create(id=1610612738, abbreviation="BOS", name="Boston Celtics")
        Player.objects.create(id=1, full_name="Jalen Brunson", team=knicks, positions=["PG"])
        Player.objects.create(id=2, full_name="Josh Hart", team=knicks, positions=["SG"])
        # 10 games this season: Brunson scores 30 a game, Hart scores 10
        for n in range(10):
            game = Game.objects.create(id=f"G{n:011d}", season=CURRENT_SEASON,
                                       game_date=date(2026, 10, 25) + timedelta(days=n),
                                       home_team=knicks, away_team=celtics, status="final")
            BoxScore.objects.create(player_id=1, game=game, minutes=35, pts=30)
            BoxScore.objects.create(player_id=2, game=game, minutes=30, pts=10)

    def test_results_show_star_ratings(self):
        page = self.client.post("/trade", {"give": "2", "get": "1", "categories": ["pts"]}).content.decode()
        self.assertIn("Overall impact", page)
        self.assertIn('class="star-on"', page)    # yellow stars are on the page
        self.assertIn("/ 5", page)

    def test_helps_hurts_and_even_follow_the_stars(self):
        # Hart for Brunson: way more points (Helps), and the same steals (Even)
        page = self.client.post("/trade", {"give": "2", "get": "1", "categories": ["pts", "stl"]}).content.decode()
        self.assertIn("<td>Helps</td>", page)
        self.assertIn("<td>Even</td>", page)
        # The other way around: way fewer points (Hurts)
        page = self.client.post("/trade", {"give": "1", "get": "2", "categories": ["pts"]}).content.decode()
        self.assertIn("<td>Hurts</td>", page)
        self.assertIn("Hurts your team", page)