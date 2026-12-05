from django.core import signing
from django.http import HttpResponse
from django.test import RequestFactory, TestCase

from league.context import (COOKIE_NAME, DEFAULT_SLOTS, SALT, default_context,
                            get_context, save_context)
from league.models import PlayerList, RosterList
from nba.models import Injury, Player, Team


class GuestContextTests(TestCase):
    """The guest context cookie"""

    def setUp(self):
        self.factory = RequestFactory()

    def request_with_cookie(self, value):
        request = self.factory.get("/")
        request.COOKIES[COOKIE_NAME] = value
        return request

    def save_and_read_back(self, context):
        """Save a context into a response, then read it back like the next request would."""
        response = save_context(HttpResponse(), context)
        return response, get_context(self.request_with_cookie(response.cookies[COOKIE_NAME].value))

    def test_new_guest_gets_empty_14_slot_roster(self):
        context = get_context(self.factory.get("/"))
        self.assertEqual([s["slot"] for s in context["roster"]], DEFAULT_SLOTS)
        self.assertTrue(all(s["player"] is None for s in context["roster"]))
        self.assertEqual(context["scoring"]["preset"], "standard_points")
        self.assertEqual(context["window"], "1w")

    def test_saved_context_comes_back_the_same(self):
        context = default_context()
        context["roster"][0]["player"] = 1630169
        context["window"] = "2w"
        context["managers"].append({"name": "Mike", "players": [203999, 1628983]})
        context["taken"].append(1641705)

        _, loaded = self.save_and_read_back(context)
        self.assertEqual(loaded, context)

    def test_edited_cookie_is_thrown_away(self):
        response = save_context(HttpResponse(), default_context())
        tampered = response.cookies[COOKIE_NAME].value[:-3] + "abc"
        context = get_context(self.request_with_cookie(tampered))
        self.assertEqual(context, default_context())

    def test_wrong_shape_is_thrown_away(self):
        # Correctly signed, but not the shape we expect
        bad = signing.dumps({"version": 99}, salt=SALT, compress=True)
        self.assertEqual(get_context(self.request_with_cookie(bad)), default_context())

    def test_cookie_disappears_when_browser_closes(self):
        response, _ = self.save_and_read_back(default_context())
        cookie = response.cookies[COOKIE_NAME]
        self.assertEqual(cookie["max-age"], "")   # no expiry date
        self.assertEqual(cookie["expires"], "")
        self.assertTrue(cookie["httponly"])

    def test_big_league_still_fits_in_a_cookie(self):
        context = default_context()
        for i, slot in enumerate(context["roster"]):
            slot["player"] = 1630000 + i
        context["managers"] = [{"name": f"Manager {m}", "players": list(range(1640000 + m * 14, 1640014 + m * 14))}
                               for m in range(11)]
        context["taken"] = list(range(1650000, 1650020))

        response, loaded = self.save_and_read_back(context)
        self.assertLess(len(response.cookies[COOKIE_NAME].value), 4000)
        self.assertEqual(loaded, context)

    def test_default_is_a_fresh_copy(self):
        first = default_context()
        first["roster"][0]["player"] = 123
        self.assertIsNone(default_context()["roster"][0]["player"])


class PageBugTests(TestCase):
    """Bugs found while checking Milestone 3."""

    def setUp(self):
        self.team = Team.objects.create(id=1610612752, abbreviation="NYK", name="New York Knicks")
        self.healthy = Player.objects.create(id=1, full_name="Healthy Guy", team=self.team, positions=["PG"])
        self.hurt = Player.objects.create(id=2, full_name="Hurt Guy", team=self.team, positions=["C"])
        Injury.objects.create(player=self.hurt, status="out", source="espn")
        for p in (self.healthy, self.hurt):
            PlayerList.objects.create(id=p)

    def search(self, **params):
        params.setdefault("name_filter", "")
        return self.client.get("/refresh_search", params).content.decode()

    def test_details_page_works_for_player_with_no_games(self):
        response = self.client.get(f"/search/{self.healthy.id}")
        self.assertEqual(response.status_code, 200)
        self.assertIn("No games played this season", response.content.decode())

    def test_injury_filter_out(self):
        page = self.search(injury_filter="out")
        self.assertIn("Hurt Guy", page)
        self.assertNotIn("Healthy Guy", page)

    def test_injury_filter_available_includes_players_with_no_injury_row(self):
        page = self.search(injury_filter="available")
        self.assertIn("Healthy Guy", page)
        self.assertNotIn("Hurt Guy", page)

    def test_search_without_name_filter_does_not_crash(self):
        response = self.client.get("/refresh_search")
        self.assertEqual(response.status_code, 200)

    def test_filter_dropdown_name_matches_view(self):
        page = self.client.get("/search").content.decode()
        self.assertIn('name="injury_filter"', page)

    def test_roster_update_returns_to_same_roster(self):
        RosterList.objects.create(name="First")
        second = RosterList.objects.create(name="Second")
        response = self.client.post("/update", {"form_roster": second.id, "remove": "PG"})
        self.assertRedirects(response, f"/roster/{second.id}", fetch_redirect_response=False)


class RosterHtmxTests(TestCase):
    """Roster page Add/Remove use HTMX: only the roster area is swapped, no full reload."""

    def setUp(self):
        team = Team.objects.create(id=1610612752, abbreviation="NYK", name="New York Knicks")
        self.player = Player.objects.create(id=1, full_name="Jalen Brunson", team=team, positions=["PG"])
        PlayerList.objects.create(id=self.player)
        self.roster = RosterList.objects.create(name="Mine")

    def htmx_post(self, data):
        return self.client.post("/update", data, headers={"HX-Request": "true"})

    def test_add_returns_only_the_roster_area(self):
        response = self.htmx_post({"action": "add", "form_player": 1, "form_roster": self.roster.id,
                                   "position": "PG"})
        page = response.content.decode()
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("<html", page)           # a partial, not the whole page
        self.assertIn("Mine Roster", page)        # the roster panel is in it
        self.roster.refresh_from_db()
        self.assertEqual(self.roster.PG, self.player)

    def test_normal_post_still_redirects(self):
        response = self.client.post("/update", {"remove": "PG", "form_roster": self.roster.id})
        self.assertEqual(response.status_code, 302)

    def test_removing_a_slot_frees_the_player(self):
        self.htmx_post({"action": "add", "form_player": 1, "form_roster": self.roster.id, "position": "PG"})
        self.htmx_post({"remove": "PG", "form_roster": self.roster.id})
        self.assertFalse(PlayerList.objects.get(id=self.player).recruited)

    def test_filtered_list_buttons_know_the_roster(self):
        # The filter form sends a GET (Eugene's Dec 4 change)
        page = self.client.get("/refresh_list", {"name_filter": "Jalen",
                                                 "form_roster": self.roster.id}).content.decode()
        self.assertIn(f'"form_roster": "{self.roster.id}"', page)

    def test_roster_page_uses_htmx_and_confirms_removal(self):
        self.htmx_post({"action": "add", "form_player": 1, "form_roster": self.roster.id, "position": "PG"})
        page = self.client.get(f"/roster/{self.roster.id}").content.decode()
        self.assertIn('hx-post="/update"', page)
        self.assertIn("hx-confirm", page)
        self.assertIn('hx-trigger="input changed delay:300ms from:#roster-filters input', page)


class SearchLayoutTests(TestCase):
    """Search page fits a 375px phone and its links are valid HTML."""

    def test_no_fixed_width_and_links_close(self):
        team = Team.objects.create(id=1610612752, abbreviation="NYK", name="New York Knicks")
        Player.objects.create(id=1, full_name="Jalen Brunson", team=team, positions=["PG", "SG"])
        page = self.client.get("/search").content.decode()
        self.assertNotIn("width: 50%", page)
        self.assertIn('>Jalen Brunson</a>', page)
        self.assertIn("PG, SG", page)


class RosterSelectRegressionTests(TestCase):
    """Crashes found after a refactor."""

    def test_visiting_update_directly_does_not_crash(self):
        self.assertEqual(self.client.get("/update").status_code, 302)

    def test_roster_filter_works(self):
        team = Team.objects.create(id=1610612752, abbreviation="NYK", name="New York Knicks")
        Player.objects.create(id=1, full_name="Jalen Brunson", team=team, positions=["PG"])
        Player.objects.create(id=2, full_name="Josh Hart", team=team, positions=["SG"])
        roster = RosterList.objects.create(name="Mine")
        page = self.client.get("/refresh_list", {"name_filter": "Jalen", "form_roster": roster.id},
                               headers={"HX-Request": "true"}).content.decode()
        self.assertIn("Jalen Brunson", page)
        self.assertNotIn("Josh Hart", page)
        self.assertIn('id="list-1"', page)