"""Scoring page tests"""
from django.core import signing
from django.test import TestCase

from league.context import COOKIE_NAME, SALT
from league.scoring import PRESETS


class ScoringPageTests(TestCase):

    def post(self, data):
        """Send what an HTMX control on the page would send."""
        return self.client.post("/scoring", data, headers={"HX-Request": "true"})

    def saved_scoring(self):
        """Read the scoring settings back out of the guest cookie."""
        return signing.loads(self.client.cookies[COOKIE_NAME].value, salt=SALT)["scoring"]

    def points(self, **changes):
        """Every point box with Standard Points values, plus any changes."""
        values = {"action": "points", "pts": "1", "reb": "1.2", "ast": "1.5", "stl": "3", "blk": "3",
                  "tov": "-1", "fg3m": "0", "fgm": "0", "fga": "0", "ftm": "0", "fta": "0"}
        values.update(changes)
        return values

    def test_presets_match_appendix_a4(self):
        self.assertEqual(PRESETS["standard_points"]["weights"],
                         {"pts": 1.0, "reb": 1.2, "ast": 1.5, "stl": 3.0, "blk": 3.0, "tov": -1.0})
        expanded = PRESETS["expanded_points"]["weights"]
        self.assertEqual(expanded["fg3m"], 1.0)
        # A missed shot (FGA without FGM) costs -0.5 in total
        self.assertEqual(expanded["fga"] + expanded["fgm"], 0.0)
        self.assertEqual(expanded["fga"], -0.5)
        self.assertEqual(PRESETS["standard_9cat"]["categories"],
                         ["pts", "reb", "ast", "stl", "blk", "fg3m", "fg_pct", "ft_pct", "tov"])

    def test_new_guest_starts_on_standard_points(self):
        page = self.client.get("/scoring").content.decode()
        self.assertIn("<html", page)                         # normal visit = full page
        self.assertIn('value="standard_points" selected', page)
        self.assertIn('value="points" checked', page)

    def test_htmx_gets_only_the_panel(self):
        page = self.post({"action": "preset", "preset": "expanded_points"}).content.decode()
        self.assertNotIn("<html", page)

    def test_picking_a_preset_saves_it(self):
        self.post({"action": "preset", "preset": "expanded_points"})
        self.assertEqual(self.saved_scoring()["weights"]["fg3m"], 1.0)

    def test_switching_to_categories_loads_9cat(self):
        page = self.post({"action": "type", "type": "categories"}).content.decode()
        self.assertEqual(len(self.saved_scoring()["categories"]), 9)
        self.assertNotIn("category-warning", page)

    def test_valid_edit_is_saved_and_reset_undoes_it(self):
        page = self.post(self.points(pts="2.5")).content.decode()
        self.assertEqual(self.saved_scoring()["weights"]["pts"], 2.5)
        self.assertIn("Reset to preset", page)

        self.post({"action": "reset"})
        self.assertEqual(self.saved_scoring()["weights"], PRESETS["standard_points"]["weights"])

    def test_out_of_range_shows_error_and_is_not_applied(self):
        self.post(self.points(pts="2"))                      # a good save first
        page = self.post(self.points(pts="11")).content.decode()
        self.assertIn("Enter a number from -10 to +10.", page)
        self.assertIn('value="11"', page)                    # keeps what they typed so they can fix it
        self.assertEqual(self.saved_scoring()["weights"]["pts"], 2.0)   # the 11 wasn't saved

    def test_blank_shows_error(self):
        page = self.post(self.points(reb="")).content.decode()
        self.assertIn("Enter a number from -10 to +10.", page)

    def test_edges_and_decimals_are_allowed(self):
        self.post(self.points(pts="10", tov="-10", fgm="0.25"))
        weights = self.saved_scoring()["weights"]
        self.assertEqual((weights["pts"], weights["tov"], weights["fgm"]), (10.0, -10.0, 0.25))

    def test_warning_when_not_9_categories(self):
        self.post({"action": "type", "type": "categories"})
        page = self.post({"action": "categories",
                          "categories": ["pts", "reb", "ast", "stl", "blk", "fg3m", "fg_pct", "ft_pct"]}
                         ).content.decode()
        self.assertIn("You have 8", page)
        self.assertEqual(len(self.saved_scoring()["categories"]), 8)

    def test_made_up_preset_is_ignored(self):
        self.post({"action": "preset", "preset": "hacked"})
        self.assertNotIn(COOKIE_NAME, self.client.cookies)   # nothing saved

    def test_nav_bar_links_to_scoring(self):
        page = self.client.get("/").content.decode()
        self.assertIn('href="/scoring"', page)