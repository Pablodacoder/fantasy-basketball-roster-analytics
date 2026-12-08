"""A guest's roster carries over to their new account when they sign up."""
from unittest import skip

from django.contrib.auth import get_user_model
from django.core import signing
from django.test import TestCase, override_settings

from league.context import COOKIE_NAME, SALT
from league.models import Roster
from nba.models import Player, Team

User = get_user_model()
PASSWORD = "Hoops-and-dreams-42"

# Fast password hashing just for tests
FAST_HASHER = override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])


@FAST_HASHER
class GuestCarryOverTests(TestCase):

    def setUp(self):
        team = Team.objects.create(id=1610612752, abbreviation="NYK", name="New York Knicks")
        Player.objects.create(id=1, full_name="Jalen Brunson", team=team, positions=["PG", "SG"])
        Player.objects.create(id=2, full_name="Karl-Anthony Towns", team=team, positions=["PF", "C"])
        Player.objects.create(id=3, full_name="Josh Hart", team=team, positions=["SG", "SF"])

    def post(self, url, data):
        return self.client.post(url, data, headers={"HX-Request": "true"})

    def sign_up(self):
        return self.client.post("/accounts/signup/", {
            "username": "isaac", "email": "isaac@example.com",
            "password1": PASSWORD, "password2": PASSWORD,
        })

    def cookie(self):
        return signing.loads(self.client.cookies[COOKIE_NAME].value, salt=SALT)

    def build_guest_league(self):
        self.post("/my-roster", {"action": "add", "player": 1, "slot": "auto"})
        self.post("/league", {"action": "add_manager", "name": "Mike"})
        self.post("/league", {"action": "assign", "players": "2", "target": "m0"})
        self.post("/league", {"action": "assign", "players": "3", "target": "taken"})

    def test_guest_roster_becomes_the_first_saved_roster(self):
        self.build_guest_league()
        response = self.sign_up()
        self.assertRedirects(response, "/")

        roster = Roster.objects.get(user__username="isaac")
        self.assertEqual(roster.name, "My Roster")
        self.assertEqual([s.player_id for s in roster.slots.exclude(player=None)], [1])
        self.assertEqual(list(roster.managers.values_list("name", flat=True)), ["Mike"])
        self.assertEqual(list(roster.taken.values_list("player_id", flat=True)), [3])

    def test_my_roster_shows_it_right_after_signing_up(self):
        self.build_guest_league()
        self.sign_up()
        page = self.client.get("/my-roster").content.decode()
        self.assertIn("Editing <strong>My Roster</strong>", page)
        self.assertIn("On your roster (PG)", page)
        self.assertIn("On Mike's team", page)

    def test_roster_is_cleared_out_of_the_cookie(self):
        self.build_guest_league()
        self.sign_up()
        cookie = self.cookie()
        self.assertTrue(all(s["player"] is None for s in cookie["roster"]))
        self.assertEqual(cookie["managers"], [])
        self.assertEqual(cookie["taken"], [])

    @skip("The Scoring page is turned off for now")
    def test_scoring_settings_are_kept(self):
        self.post("/scoring", {"action": "preset", "preset": "expanded_points"})
        self.sign_up()
        self.assertEqual(self.cookie()["scoring"]["preset"], "expanded_points")

    def test_guest_with_nothing_gets_one_empty_roster(self):
        self.sign_up()
        self.client.get("/my-roster")
        rosters = Roster.objects.filter(user__username="isaac")
        self.assertEqual(rosters.count(), 1)                        # not a second "My Roster"
        self.assertEqual(rosters.first().slots.exclude(player=None).count(), 0)

    def test_failed_sign_up_keeps_the_guest_roster(self):
        self.build_guest_league()
        self.client.post("/accounts/signup/", {"username": "isaac"})   # missing fields
        self.assertEqual(Roster.objects.count(), 0)
        self.assertEqual(self.cookie()["roster"][0]["player"], 1)

    def test_logging_in_to_an_old_account_does_not_copy_the_guest_roster(self):
        User.objects.create_user("isaac", "isaac@example.com", PASSWORD)
        self.build_guest_league()
        self.client.post("/accounts/login/", {"username": "isaac@example.com", "password": PASSWORD})
        self.client.get("/my-roster")
        roster = Roster.objects.get(user__username="isaac")
        self.assertEqual(roster.slots.exclude(player=None).count(), 0)

    def test_sign_up_page_says_the_roster_comes_along(self):
        page = self.client.get("/accounts/signup/").content.decode()
        self.assertIn("come with you", page)