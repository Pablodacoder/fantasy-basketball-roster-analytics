"""Saved scoring profiles and keeping each user's profiles private."""
from django.contrib.auth import get_user_model
from django.core import signing
from django.test import Client, TestCase

from league.context import COOKIE_NAME, SALT
from league.models import Roster, ScoringProfile
from league.scoring import PRESETS
from league.scoring_profiles import MAX_PROFILES

User = get_user_model()


class ProfileTestCase(TestCase):

    def setUp(self):
        self.isaac = User.objects.create_user("isaac", "isaac@example.com")
        self.mike = User.objects.create_user("mike", "mike@example.com")
        self.client = self.client_for(self.isaac)
        self.client.get("/my-roster")                     # makes "My Roster"
        self.roster = Roster.objects.get(user=self.isaac)

    def client_for(self, user):
        client = Client()
        client.force_login(user)
        return client

    def post(self, data, client=None):
        return (client or self.client).post("/scoring", data, headers={"HX-Request": "true"})

    def save_as(self, name):
        return self.post({"action": "save_profile", "name": name}).content.decode()

    def scoring_now(self):
        """What the Scoring page would use right now."""
        return self.client.get("/scoring").context["scoring"]


class SavingProfilesTests(ProfileTestCase):

    def test_save_current_settings_and_link_it(self):
        self.post({"action": "preset", "preset": "expanded_points"})
        page = self.save_as("Work league")
        self.assertIn('Saved &quot;Work league&quot; and linked it to My Roster.', page)

        profile = ScoringProfile.objects.get(user=self.isaac)
        self.assertEqual(profile.name, "Work league")
        self.assertEqual(profile.preset, "expanded_points")
        self.assertEqual(profile.weights, PRESETS["expanded_points"]["weights"])
        self.roster.refresh_from_db()
        self.assertEqual(self.roster.scoring_profile, profile)

    def test_changes_save_into_the_linked_profile(self):
        self.save_as("Work league")
        self.post({"action": "type", "type": "categories"})
        profile = ScoringProfile.objects.get(user=self.isaac)
        self.assertEqual(profile.type, "categories")
        self.assertEqual(len(profile.categories), 9)

    def test_up_to_3_profiles(self):
        for name in ("One", "Two", "Three"):
            self.save_as(name)
        page = self.save_as("Four")
        self.assertIn(f"You can save up to {MAX_PROFILES} profiles", page)
        self.assertEqual(ScoringProfile.objects.filter(user=self.isaac).count(), 3)

    def test_names_must_be_new_and_not_blank(self):
        self.save_as("Work league")
        self.assertIn("Enter a name.", self.save_as("   "))
        self.assertIn("already have a profile named", self.save_as("work LEAGUE"))

    def test_rename(self):
        self.save_as("Work league")
        profile = ScoringProfile.objects.get(user=self.isaac)
        self.post({"action": "rename_profile", "profile": profile.id, "name": "Office"})
        profile.refresh_from_db()
        self.assertEqual(profile.name, "Office")

    def test_profile_follows_you_to_another_device(self):
        self.post({"action": "type", "type": "categories"})
        self.save_as("Cats")
        phone = self.client_for(self.isaac)                # a second browser, same account
        self.assertEqual(phone.get("/scoring").context["scoring"]["type"], "categories")

    def test_linked_scoring_is_kept_out_of_the_cookie(self):
        self.post({"action": "type", "type": "categories"})
        self.save_as("Cats")
        cookie = signing.loads(self.client.cookies[COOKIE_NAME].value, salt=SALT)
        self.assertEqual(cookie["scoring"]["preset"], "standard_points")   # the default, not Cats
        self.assertNotIn("_profile_id", cookie)

    def test_guest_sees_log_in_message(self):
        page = Client().get("/scoring").content.decode()
        self.assertIn("to save up to 3 scoring profiles", page)
        self.assertNotIn("Saved profiles", page)


class LinkingTests(ProfileTestCase):

    def test_each_roster_uses_its_own_profile(self):
        self.save_as("Points league")                      # linked to My Roster
        Client.post(self.client, "/rosters", {"action": "create", "name": "Dynasty"},
                    headers={"HX-Request": "true"})        # now editing Dynasty
        self.post({"action": "type", "type": "categories"})
        self.save_as("Cats league")                        # linked to Dynasty
        self.assertEqual(self.scoring_now()["type"], "categories")

        self.client.post("/rosters", {"action": "switch", "roster": self.roster.id})
        self.assertEqual(self.scoring_now()["type"], "points")

    def test_use_a_saved_profile_for_this_roster(self):
        self.post({"action": "type", "type": "categories"})
        self.save_as("Cats")
        self.post({"action": "unlink_profile"})
        self.post({"action": "type", "type": "points"})
        self.assertEqual(self.scoring_now()["type"], "points")

        profile = ScoringProfile.objects.get(user=self.isaac)
        self.post({"action": "use_profile", "profile": profile.id})
        self.assertEqual(self.scoring_now()["type"], "categories")
        self.roster.refresh_from_db()
        self.assertEqual(self.roster.scoring_profile, profile)

    def test_stop_using_keeps_the_settings_but_stops_saving_to_the_profile(self):
        self.save_as("Work league")
        self.post({"action": "unlink_profile"})
        self.post({"action": "type", "type": "categories"})
        self.assertEqual(self.scoring_now()["type"], "categories")
        self.assertEqual(ScoringProfile.objects.get(user=self.isaac).type, "points")   # profile unchanged
        self.roster.refresh_from_db()
        self.assertIsNone(self.roster.scoring_profile)

    def test_deleting_a_profile_unlinks_rosters_but_keeps_their_settings(self):
        self.post({"action": "type", "type": "categories"})
        self.save_as("Cats")
        profile = ScoringProfile.objects.get(user=self.isaac)
        self.post({"action": "delete_profile", "profile": profile.id})
        self.assertFalse(ScoringProfile.objects.filter(id=profile.id).exists())
        self.roster.refresh_from_db()
        self.assertIsNone(self.roster.scoring_profile)
        self.assertEqual(self.scoring_now()["type"], "categories")

    def test_page_says_which_profile_the_roster_uses(self):
        self.assertIn("doesn't use a saved profile", self.client.get("/scoring").content.decode())
        self.save_as("Work league")
        page = self.client.get("/scoring").content.decode()
        self.assertIn("uses <strong>Work league</strong>", page)


class ProfilePrivacyTests(ProfileTestCase):
    """One user can't use, rename, or delete another user's profile."""

    def setUp(self):
        super().setUp()
        self.save_as("Isaac's league")
        self.isaacs_profile = ScoringProfile.objects.get(user=self.isaac)
        self.mike_client = self.client_for(self.mike)
        self.mike_client.get("/my-roster")

    def test_cant_see_someone_elses_profiles(self):
        page = self.mike_client.get("/scoring").content.decode()
        self.assertNotIn("Isaac", page)

    def test_cant_use_someone_elses_profile(self):
        response = self.post({"action": "use_profile", "profile": self.isaacs_profile.id}, self.mike_client)
        self.assertEqual(response.status_code, 404)
        self.assertIsNone(Roster.objects.get(user=self.mike).scoring_profile)

    def test_cant_rename_someone_elses_profile(self):
        response = self.post({"action": "rename_profile", "profile": self.isaacs_profile.id,
                              "name": "Hacked"}, self.mike_client)
        self.assertEqual(response.status_code, 404)
        self.isaacs_profile.refresh_from_db()
        self.assertEqual(self.isaacs_profile.name, "Isaac's league")

    def test_cant_delete_someone_elses_profile(self):
        response = self.post({"action": "delete_profile", "profile": self.isaacs_profile.id}, self.mike_client)
        self.assertEqual(response.status_code, 404)
        self.assertTrue(ScoringProfile.objects.filter(id=self.isaacs_profile.id).exists())

    def test_deleting_an_account_deletes_its_profiles(self):
        self.isaac.delete()
        self.assertFalse(ScoringProfile.objects.filter(id=self.isaacs_profile.id).exists())