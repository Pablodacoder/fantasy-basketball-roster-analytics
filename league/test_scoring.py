"""Tests for the Scoring page."""
from unittest import skip

from django.test import TestCase


@skip("The Scoring page is turned off for now")
class ScoringPageTests(TestCase):

    def post(self, data):
        return self.client.post("/scoring", data).content.decode()

    def point_values(self, **changes):
        """Every point box with Standard Points values, plus any changes."""
        values = {"action": "points", "pts": "1", "reb": "1.2", "ast": "1.5", "stl": "3", "blk": "3",
                  "tov": "-1", "fg3m": "0", "fgm": "0", "fga": "0", "ftm": "0", "fta": "0"}
        values.update(changes)
        return values

    def test_new_guest_starts_on_standard_points(self):
        page = self.client.get("/scoring").content.decode()
        self.assertIn('value="standard_points" selected', page)

    def test_picking_a_preset(self):
        self.post({"action": "preset", "preset": "expanded_points"})
        page = self.client.get("/scoring").content.decode()
        self.assertIn('value="expanded_points" selected', page)

    def test_switching_to_categories_turns_on_9(self):
        page = self.post({"action": "type", "type": "categories"})
        self.assertIn('value="categories" checked', page)
        self.assertNotIn("Most category leagues use 9 categories", page)   # no warning, so 9 are on

    def test_edit_a_point_value_then_reset(self):
        page = self.post(self.point_values(pts="2.5"))
        self.assertIn('value="2.5"', page)
        self.assertIn("Reset to preset", page)
        page = self.post({"action": "reset"})
        self.assertNotIn("Reset to preset", page)

    def test_number_out_of_range_is_not_saved(self):
        page = self.post(self.point_values(pts="11"))
        self.assertIn("Enter a number from -10 to +10.", page)
        page = self.client.get("/scoring").content.decode()
        self.assertNotIn('value="11"', page)

    def test_warning_when_not_9_categories(self):
        self.post({"action": "type", "type": "categories"})
        page = self.post({"action": "categories", "categories": ["pts", "reb", "ast"]})
        self.assertIn("You have 3", page)