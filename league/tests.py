"""Tests for the guest cookie, the old roster page, and bugs we fixed."""
from django.test import TestCase

from league.models import PlayerList, RosterList
from nba.models import Injury, Player, Team


class GuestCookieTests(TestCase):

    def test_new_guest_gets_an_empty_14_slot_roster(self):
        page = self.client.get("/my-roster").content.decode()
        self.assertIn("Roster (14 spots)", page)
        self.assertEqual(page.count("Empty"), 14)

    def test_edited_cookie_is_thrown_away(self):
        self.client.cookies["fbra_ctx"] = "someone typed this by hand"
        response = self.client.get("/my-roster")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content.decode().count("Empty"), 14)   # back to a fresh roster


class SearchAndDetailsTests(TestCase):

    def setUp(self):
        team = Team.objects.create(id=1610612752, abbreviation="NYK", name="New York Knicks")
        self.healthy = Player.objects.create(id=1, full_name="Healthy Guy", team=team, positions=["PG"])
        hurt = Player.objects.create(id=2, full_name="Hurt Guy", team=team, positions=["C"])
        Injury.objects.create(player=hurt, status="out", source="espn")

    def test_details_page_works_for_a_player_with_no_games(self):
        response = self.client.get("/search/1")
        self.assertEqual(response.status_code, 200)
        self.assertIn("No games played this season", response.content.decode())

    def test_injury_filter(self):
        page = self.client.get("/refresh_search", {"name_filter": "", "injury_filter": "out"}).content.decode()
        self.assertIn("Hurt Guy", page)
        self.assertNotIn("Healthy Guy", page)


class OldRosterPageTests(TestCase):
    """The roster page from Milestone 1 (/roster_select)."""

    def setUp(self):
        team = Team.objects.create(id=1610612752, abbreviation="NYK", name="New York Knicks")
        self.player = Player.objects.create(id=1, full_name="Jalen Brunson", team=team, positions=["PG"])
        Player.objects.create(id=2, full_name="Josh Hart", team=team, positions=["SG"])
        PlayerList.objects.create(id=self.player)
        self.roster = RosterList.objects.create(name="Mine")

    def test_add_and_remove_a_player(self):
        self.client.post("/update", {"action": "add", "form_player": 1, "form_roster": self.roster.id,
                                     "position": "PG"}, headers={"HX-Request": "true"})
        self.roster.refresh_from_db()
        self.assertEqual(self.roster.PG, self.player)

        self.client.post("/update", {"remove": "PG", "form_roster": self.roster.id}, headers={"HX-Request": "true"})
        self.assertFalse(PlayerList.objects.get(id=self.player).recruited)

    def test_normal_post_goes_back_to_the_same_roster(self):
        response = self.client.post("/update", {"remove": "PG", "form_roster": self.roster.id})
        self.assertRedirects(response, f"/roster/{self.roster.id}", fetch_redirect_response=False)

    def test_visiting_update_directly_does_not_crash(self):
        self.assertEqual(self.client.get("/update").status_code, 302)

    def test_filter_works(self):
        page = self.client.get("/refresh_list", {"name_filter": "Jalen", "form_roster": self.roster.id}).content.decode()
        self.assertIn("Jalen Brunson", page)
        self.assertNotIn("Josh Hart", page)