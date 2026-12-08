"""Tests for the roster rules, the My Roster page, and the League page."""
from django.test import TestCase

from league.context import default_context
from league.roster_rules import can_fill, slot_label
from nba.models import Player, Team


class RosterRuleTests(TestCase):

    def test_which_positions_fit_which_slots(self):
        self.assertTrue(can_fill("G", ["PG"]))
        self.assertTrue(can_fill("F", ["PF"]))
        self.assertFalse(can_fill("G", ["C"]))
        self.assertTrue(can_fill("UTIL", ["C"]))

    def test_repeated_slots_get_numbers(self):
        roster = default_context()["roster"]
        labels = [slot_label(roster, i) for i in range(len(roster))]
        self.assertIn("UTIL 3", labels)
        self.assertIn("BN 2", labels)


class PageTestCase(TestCase):

    def setUp(self):
        self.team = Team.objects.create(id=1610612752, abbreviation="NYK", name="New York Knicks")
        Player.objects.create(id=1, full_name="Jalen Brunson", team=self.team, positions=["PG", "SG"])
        Player.objects.create(id=2, full_name="Karl-Anthony Towns", team=self.team, positions=["PF", "C"])
        Player.objects.create(id=3, full_name="Mikal Bridges", team=self.team, positions=["SG", "SF"])

    def roster_post(self, data):
        return self.client.post("/my-roster", data).content.decode()

    def league_post(self, data):
        return self.client.post("/league", data).content.decode()


class MyRosterPageTests(PageTestCase):

    def test_add_to_the_best_slot(self):
        page = self.roster_post({"action": "add", "player": 1, "slot": "auto"})
        self.assertIn("Added Jalen Brunson at PG", page)
        self.assertIn("On your roster (PG)", self.client.get("/my-roster").content.decode())

    def test_player_cant_go_in_a_slot_he_cant_play(self):
        page = self.roster_post({"action": "add", "player": 1, "slot": "4"})
        self.assertIn("can&#x27;t go in that slot", page)

    def test_remove(self):
        self.roster_post({"action": "add", "player": 1, "slot": "auto"})
        page = self.roster_post({"action": "remove", "slot": "0"})
        self.assertIn("Removed Jalen Brunson", page)

    def test_full_roster_blocks_adding(self):
        for i in range(14):
            Player.objects.create(id=100 + i, full_name=f"Player {i}", team=self.team,
                                  positions=["PG", "SG", "SF", "PF", "C"])
            self.roster_post({"action": "add", "player": 100 + i, "slot": "auto", "confirm": "1"})
        page = self.roster_post({"action": "add", "player": 1, "slot": "auto"})
        self.assertIn("Your roster is full", page)


class LeaguePageTests(PageTestCase):

    def test_add_rename_and_remove_a_manager(self):
        self.league_post({"action": "add_manager", "name": "Mike"})
        self.league_post({"action": "rename_manager", "manager": "0", "name": "Mike T"})
        self.assertIn("Mike T", self.client.get("/league").content.decode())
        page = self.league_post({"action": "remove_manager", "manager": "0"})
        self.assertIn("Removed Mike T", page)

    def test_blank_and_repeated_names_are_refused(self):
        self.assertIn("Enter a name.", self.league_post({"action": "add_manager", "name": "   "}))
        self.league_post({"action": "add_manager", "name": "Mike"})
        self.assertIn("already a manager named", self.league_post({"action": "add_manager", "name": "mike"}))

    def test_put_players_on_a_team_or_mark_them_taken(self):
        self.league_post({"action": "add_manager", "name": "Mike"})
        self.league_post({"action": "assign", "players": "2", "target": "m0"})
        self.league_post({"action": "assign", "players": "3", "target": "taken"})
        page = self.client.get("/my-roster").content.decode()
        self.assertIn("On Mike's team", page)
        self.assertIn("Taken", page)

    def test_my_own_players_cant_be_given_away(self):
        self.roster_post({"action": "add", "player": 1, "slot": "auto"})
        page = self.league_post({"action": "assign", "players": "1", "target": "taken"})
        self.assertIn("Skipped 1", page)