"""Tests for saved rosters, and keeping each user's rosters private."""
from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from league.models import Roster
from nba.models import Player, Team

User = get_user_model()


class SavedRosterTests(TestCase):

    def setUp(self):
        team = Team.objects.create(id=1610612752, abbreviation="NYK", name="New York Knicks")
        Player.objects.create(id=1, full_name="Jalen Brunson", team=team, positions=["PG", "SG"])
        Player.objects.create(id=2, full_name="Karl-Anthony Towns", team=team, positions=["PF", "C"])
        self.isaac = User.objects.create_user("isaac", "isaac@example.com")
        # force_login logs a user in without needing a password
        self.client.force_login(self.isaac)

    def add_player(self, player_id):
        self.client.post("/my-roster", {"action": "add", "player": player_id, "slot": "auto"})

    def test_guests_dont_save_anything_in_the_database(self):
        guest = Client()
        guest.post("/my-roster", {"action": "add", "player": 1, "slot": "auto"})
        self.assertEqual(Roster.objects.count(), 0)

    def test_roster_is_saved_and_shows_on_another_device(self):
        self.add_player(1)
        phone = Client()
        phone.force_login(self.isaac)
        page = phone.get("/my-roster").content.decode()
        self.assertIn("On your roster (PG)", page)

    def test_up_to_3_rosters(self):
        self.client.get("/my-roster")    # makes the first one, "My Roster"
        self.client.post("/rosters", {"action": "create", "name": "Second"})
        self.client.post("/rosters", {"action": "create", "name": "Third"})
        page = self.client.post("/rosters", {"action": "create", "name": "Fourth"}).content.decode()
        self.assertIn("You can save up to 3 rosters", page)
        self.assertEqual(Roster.objects.filter(user=self.isaac).count(), 3)

    def test_switching_rosters(self):
        self.add_player(1)                                                  # on "My Roster"
        self.client.post("/rosters", {"action": "create", "name": "Second"})   # now editing Second
        self.add_player(2)
        first = Roster.objects.get(name="My Roster")
        self.client.post("/rosters", {"action": "switch", "roster": first.id})
        page = self.client.get("/my-roster").content.decode()
        self.assertIn("Editing <strong>My Roster</strong>", page)
        self.assertIn("On your roster (PG)", page)

    def test_delete_a_roster(self):
        self.add_player(1)
        roster = Roster.objects.get(user=self.isaac)
        self.client.post("/rosters", {"action": "delete", "roster": roster.id})
        self.assertFalse(Roster.objects.filter(id=roster.id).exists())

    def test_cant_touch_someone_elses_roster(self):
        self.add_player(1)
        isaacs_roster = Roster.objects.get(user=self.isaac)
        mike = User.objects.create_user("mike", "mike@example.com")
        mike_client = Client()
        mike_client.force_login(mike)

        for action in ("switch", "rename", "delete"):
            response = mike_client.post("/rosters", {"action": action, "roster": isaacs_roster.id, "name": "Hacked"})
            self.assertEqual(response.status_code, 404)
        isaacs_roster.refresh_from_db()
        self.assertEqual(isaacs_roster.name, "My Roster")
        self.assertNotIn("On your roster", mike_client.get("/my-roster").content.decode())