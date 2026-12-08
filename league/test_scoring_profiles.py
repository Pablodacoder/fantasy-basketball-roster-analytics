"""Tests for saved scoring profiles, and keeping each user's profiles private."""
from unittest import skip

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from league.models import Roster, ScoringProfile

User = get_user_model()


@skip("The Scoring page is turned off for now")
class ScoringProfileTests(TestCase):

    def setUp(self):
        self.isaac = User.objects.create_user("isaac", "isaac@example.com")
        self.client.force_login(self.isaac)
        self.client.get("/my-roster")    # makes "My Roster"

    def post(self, data, client=None):
        client = client or self.client
        return client.post("/scoring", data)

    def save_as(self, name):
        return self.post({"action": "save_profile", "name": name}).content.decode()

    def test_save_settings_as_a_profile(self):
        self.post({"action": "preset", "preset": "expanded_points"})
        self.save_as("Work league")
        profile = ScoringProfile.objects.get(user=self.isaac)
        self.assertEqual(profile.preset, "expanded_points")
        self.assertEqual(Roster.objects.get(user=self.isaac).scoring_profile, profile)

    def test_changes_save_into_the_linked_profile(self):
        self.save_as("Work league")
        self.post({"action": "type", "type": "categories"})
        self.assertEqual(ScoringProfile.objects.get(user=self.isaac).type, "categories")

    def test_up_to_3_profiles(self):
        for name in ("One", "Two", "Three"):
            self.save_as(name)
        self.assertIn("You can save up to 3 profiles", self.save_as("Four"))

    def test_each_roster_keeps_its_own_profile(self):
        self.save_as("Points league")
        self.client.post("/rosters", {"action": "create", "name": "Dynasty"})   # now editing Dynasty
        self.post({"action": "type", "type": "categories"})
        self.save_as("Cats league")

        first = Roster.objects.get(name="My Roster")
        self.client.post("/rosters", {"action": "switch", "roster": first.id})
        page = self.client.get("/scoring").content.decode()
        self.assertIn("uses <strong>Points league</strong>", page)

    def test_deleting_a_profile_keeps_the_settings(self):
        self.post({"action": "type", "type": "categories"})
        self.save_as("Cats")
        profile = ScoringProfile.objects.get(user=self.isaac)
        self.post({"action": "delete_profile", "profile": profile.id})
        self.assertFalse(ScoringProfile.objects.filter(id=profile.id).exists())
        page = self.client.get("/scoring").content.decode()
        self.assertIn('value="categories" checked', page)

    def test_cant_touch_someone_elses_profile(self):
        self.save_as("Isaac's league")
        profile = ScoringProfile.objects.get(user=self.isaac)
        mike = User.objects.create_user("mike", "mike@example.com")
        mike_client = Client()
        mike_client.force_login(mike)

        for action in ("use_profile", "rename_profile", "delete_profile"):
            response = self.post({"action": action, "profile": profile.id, "name": "Hacked"}, mike_client)
            self.assertEqual(response.status_code, 404)
        profile.refresh_from_db()
        self.assertEqual(profile.name, "Isaac's league")