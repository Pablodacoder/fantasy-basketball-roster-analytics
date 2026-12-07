"""Saved rosters for logged in users and keeping each user's rosters private."""
from django.contrib.auth import get_user_model
from django.core import signing
from django.test import Client, TestCase

from league.context import COOKIE_NAME, SALT
from league.models import Roster
from league.saved_rosters import MAX_SAVED_ROSTERS
from nba.models import Player, Team

User = get_user_model()


class SavedRosterTestCase(TestCase):

    def setUp(self):
        team = Team.objects.create(id=1610612752, abbreviation="NYK", name="New York Knicks")
        self.brunson = Player.objects.create(id=1, full_name="Jalen Brunson", team=team, positions=["PG", "SG"])
        self.towns = Player.objects.create(id=2, full_name="Karl-Anthony Towns", team=team, positions=["PF", "C"])
        self.hart = Player.objects.create(id=3, full_name="Josh Hart", team=team, positions=["SG", "SF"])
        # No password needed: force_login skips it, and it keeps the tests fast
        self.isaac = User.objects.create_user("isaac", "isaac@example.com")
        self.mike = User.objects.create_user("mike", "mike@example.com")

    def client_for(self, user):
        client = Client()
        client.force_login(user)
        return client

    def post(self, client, url, data):
        return client.post(url, data, headers={"HX-Request": "true"}).content.decode()

    def add(self, client, player_id):
        return self.post(client, "/my-roster", {"action": "add", "player": player_id, "slot": "auto"})

    def roster_ids(self, roster):
        return [s.player_id for s in roster.slots.exclude(player=None)]


class SavingTests(SavedRosterTestCase):

    def test_guests_still_use_the_cookie_only(self):
        self.add(self.client, 1)
        self.assertEqual(Roster.objects.count(), 0)

    def test_first_visit_makes_a_roster_called_my_roster(self):
        page = self.client_for(self.isaac).get("/my-roster").content.decode()
        self.assertEqual(list(Roster.objects.filter(user=self.isaac).values_list("name", flat=True)), ["My Roster"])
        self.assertIn("Editing <strong>My Roster</strong>", page)

    def test_roster_is_saved_and_shows_on_another_device(self):
        laptop = self.client_for(self.isaac)
        self.add(laptop, 1)
        self.post(laptop, "/league", {"action": "add_manager", "name": "Mike"})
        self.post(laptop, "/league", {"action": "assign", "players": "2", "target": "m0"})
        self.post(laptop, "/league", {"action": "assign", "players": "3", "target": "taken"})

        phone = self.client_for(self.isaac)      # a second browser, same account
        page = phone.get("/my-roster").content.decode()
        self.assertIn("On your roster (PG)", page)
        self.assertIn("On Mike's team", page)
        self.assertIn("Taken", page)

    def test_roster_survives_logging_out_and_back_in(self):
        client = self.client_for(self.isaac)
        self.add(client, 1)
        client.post("/accounts/logout/")
        client.force_login(self.isaac)
        self.assertIn("On your roster (PG)", client.get("/my-roster").content.decode())

    def test_logged_in_roster_is_not_left_in_the_cookie(self):
        client = self.client_for(self.isaac)
        self.add(client, 1)
        cookie = signing.loads(client.cookies[COOKIE_NAME].value, salt=SALT)
        self.assertTrue(all(s["player"] is None for s in cookie["roster"]))
        self.assertNotIn("_roster_id", cookie)


class ManagingRostersTests(SavedRosterTestCase):

    def test_create_up_to_3(self):
        client = self.client_for(self.isaac)
        client.get("/my-roster")                                  # makes "My Roster"
        self.post(client, "/rosters", {"action": "create", "name": "Dynasty"})
        page = self.post(client, "/rosters", {"action": "create", "name": "Work league"})
        self.assertIn("You have the most rosters allowed", page)
        page = self.post(client, "/rosters", {"action": "create", "name": "One too many"})
        self.assertIn(f"You can save up to {MAX_SAVED_ROSTERS} rosters", page)
        self.assertEqual(Roster.objects.filter(user=self.isaac).count(), 3)

    def test_rename_and_names_must_be_new_and_not_blank(self):
        client = self.client_for(self.isaac)
        client.get("/my-roster")
        roster = Roster.objects.get(user=self.isaac)
        self.post(client, "/rosters", {"action": "rename", "roster": roster.id, "name": "Main"})
        roster.refresh_from_db()
        self.assertEqual(roster.name, "Main")

        self.assertIn("Enter a name.", self.post(client, "/rosters", {"action": "create", "name": "  "}))
        self.assertIn("already have a roster named", self.post(client, "/rosters", {"action": "create", "name": "main"}))

    def test_switching_changes_what_my_roster_shows(self):
        client = self.client_for(self.isaac)
        self.add(client, 1)                                       # goes on "My Roster"
        self.post(client, "/rosters", {"action": "create", "name": "Second"})   # now editing Second
        self.add(client, 2)

        first = Roster.objects.get(user=self.isaac, name="My Roster")
        second = Roster.objects.get(user=self.isaac, name="Second")
        self.assertEqual(self.roster_ids(first), [1])
        self.assertEqual(self.roster_ids(second), [2])

        response = client.post("/rosters", {"action": "switch", "roster": first.id})   # the plain button
        self.assertRedirects(response, "/my-roster")
        self.assertIn("Editing <strong>My Roster</strong>", client.get("/my-roster").content.decode())

    def test_delete(self):
        client = self.client_for(self.isaac)
        self.add(client, 1)
        roster = Roster.objects.get(user=self.isaac)
        self.post(client, "/rosters", {"action": "delete", "roster": roster.id})
        self.assertFalse(Roster.objects.filter(id=roster.id).exists())
        self.assertEqual(roster.slots.count(), 0)                 # its slots went with it

    def test_guest_sees_log_in_message(self):
        page = self.client.get("/rosters").content.decode()
        self.assertIn("to save up to 3 rosters", page)


class PrivacyTests(SavedRosterTestCase):
    """One user can't touch another's roster."""

    def setUp(self):
        super().setUp()
        isaac = self.client_for(self.isaac)
        self.add(isaac, 1)
        self.isaacs_roster = Roster.objects.get(user=self.isaac)
        self.mike_client = self.client_for(self.mike)

    def test_cant_see_someone_elses_roster(self):
        page = self.mike_client.get("/my-roster").content.decode()
        self.assertNotIn("On your roster", page)
        rosters_page = self.mike_client.get("/rosters").content.decode()
        self.assertNotIn(f'"roster": "{self.isaacs_roster.id}"', rosters_page)   # only Mike's own are listed
        self.assertEqual(self.mike_client.post("/rosters", {"action": "switch", "roster": self.isaacs_roster.id})
                         .status_code, 404)

    def test_cant_rename_someone_elses_roster(self):
        response = self.mike_client.post("/rosters", {"action": "rename", "roster": self.isaacs_roster.id,
                                                      "name": "Hacked"})
        self.assertEqual(response.status_code, 404)
        self.isaacs_roster.refresh_from_db()
        self.assertEqual(self.isaacs_roster.name, "My Roster")

    def test_cant_delete_someone_elses_roster(self):
        response = self.mike_client.post("/rosters", {"action": "delete", "roster": self.isaacs_roster.id})
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Roster.objects.filter(id=self.isaacs_roster.id).exists())

    def test_cant_edit_someone_elses_roster_through_the_session(self):
        # Even if Mike's session somehow pointed at Isaac's roster, he gets his own instead
        session = self.mike_client.session
        session["active_roster_id"] = self.isaacs_roster.id
        session.save()
        self.add(self.mike_client, 2)
        self.assertEqual(self.roster_ids(self.isaacs_roster), [1])     # Isaac's roster unchanged
        self.assertEqual(self.roster_ids(Roster.objects.get(user=self.mike)), [2])