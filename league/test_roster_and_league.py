"""Tests for the roster rules, the My Roster page, and the League page."""
from django.core import signing
from django.test import TestCase

from league.context import COOKIE_NAME, DEFAULT_SLOTS, SALT, default_context
from league.roster_rules import (can_fill, is_full, missing_positions, open_slots_for, slot_label,
                                 where_is)
from nba.models import Player, Team


class RosterRuleTests(TestCase):
    """The rules on their own, with no pages involved."""

    def test_slot_eligibility_matches_appendix_a5(self):
        self.assertTrue(can_fill("G", ["PG"]))
        self.assertTrue(can_fill("F", ["PF"]))
        self.assertFalse(can_fill("G", ["C"]))
        self.assertFalse(can_fill("C", ["PF"]))
        for slot in ("UTIL", "BN", "IR"):
            self.assertTrue(can_fill(slot, ["C"]))

    def test_best_slot_comes_first_and_ir_last(self):
        roster = default_context()["roster"]
        slots = [roster[i]["slot"] for i in open_slots_for(roster, ["PG", "SG"])]
        self.assertEqual(slots[:3], ["PG", "SG", "G"])
        self.assertEqual(slots[-1], "IR")

    def test_repeated_slots_get_numbers(self):
        roster = default_context()["roster"]
        labels = [slot_label(roster, i) for i in range(len(roster))]
        self.assertIn("UTIL 3", labels)
        self.assertIn("BN 2", labels)
        self.assertIn("PG", labels)

    def test_missing_positions_only_when_no_room_left(self):
        roster = default_context()["roster"]
        positions = {}
        # Fill every active slot except one with guards
        for i, slot in enumerate(roster[:-2]):        # leave the last BN and IR empty
            slot["player"] = i + 1
            positions[i + 1] = ["PG"]
        self.assertEqual(missing_positions(roster, positions), ["SG", "SF", "PF", "C"])

        roster = default_context()["roster"]
        roster[0]["player"] = 1
        self.assertEqual(missing_positions(roster, {1: ["PG"]}), [])   # plenty of room still

    def test_player_is_only_in_one_place(self):
        context = default_context()
        context["roster"][0]["player"] = 1
        context["managers"] = [{"name": "Mike", "players": [2]}]
        context["taken"] = [3]
        self.assertEqual(where_is(context), {1: ("mine", "PG"), 2: ("manager", "Mike"), 3: ("taken", None)})


class PageTestCase(TestCase):
    """Shared setup: a few real looking players and helpers to read the cookie."""

    def setUp(self):
        team = Team.objects.create(id=1610612752, abbreviation="NYK", name="New York Knicks")
        self.brunson = Player.objects.create(id=1, full_name="Jalen Brunson", team=team, positions=["PG", "SG"])
        self.towns = Player.objects.create(id=2, full_name="Karl-Anthony Towns", team=team, positions=["PF", "C"])
        self.bridges = Player.objects.create(id=3, full_name="Mikal Bridges", team=team, positions=["SG", "SF"])

    def cookie(self):
        return signing.loads(self.client.cookies[COOKIE_NAME].value, salt=SALT)

    def set_cookie(self, context):
        self.client.cookies[COOKIE_NAME] = signing.dumps(context, salt=SALT, compress=True)

    def roster_post(self, data):
        return self.client.post("/my-roster", data, headers={"HX-Request": "true"}).content.decode()

    def league_post(self, data):
        return self.client.post("/league", data, headers={"HX-Request": "true"}).content.decode()


class MyRosterPageTests(PageTestCase):

    def test_page_shows_14_slots(self):
        page = self.client.get("/my-roster").content.decode()
        self.assertIn(f"Roster ({len(DEFAULT_SLOTS)} spots)", page)
        self.assertEqual(len(DEFAULT_SLOTS), 14)

    def test_add_to_best_slot(self):
        page = self.roster_post({"action": "add", "player": 1, "slot": "auto"})
        self.assertIn("Added Jalen Brunson at PG", page)
        self.assertEqual(self.cookie()["roster"][0]["player"], 1)

    def test_add_to_chosen_slot_and_reject_wrong_slot(self):
        self.roster_post({"action": "add", "player": 2, "slot": "4"})          # index 4 = C
        self.assertEqual(self.cookie()["roster"][4]["player"], 2)
        page = self.roster_post({"action": "add", "player": 1, "slot": "4"})   # C is taken, and he's a guard
        self.assertIn("can&#x27;t go in that slot", page)

    def test_player_on_my_roster_is_grayed_with_message(self):
        self.roster_post({"action": "add", "player": 1, "slot": "auto"})
        page = self.client.get("/my-roster").content.decode()
        self.assertIn('id="player-1" class="unavailable"', page)
        self.assertIn("On your roster (PG)", page)

    def test_other_managers_player_is_grayed_and_can_be_freed(self):
        context = default_context()
        context["managers"] = [{"name": "Mike", "players": [2]}]
        self.set_cookie(context)
        page = self.client.get("/my-roster").content.decode()
        self.assertIn("On Mike's team", page)
        self.assertIn('id="player-2" class="unavailable"', page)

        self.roster_post({"action": "free", "player": 2})
        self.assertEqual(self.cookie()["managers"][0]["players"], [])

    def test_cant_add_someone_elses_player(self):
        context = default_context()
        context["taken"] = [2]
        self.set_cookie(context)
        page = self.roster_post({"action": "add", "player": 2, "slot": "auto"})
        self.assertIn("isn&#x27;t available", page)

    def test_full_roster_blocks_adding(self):
        context = default_context()
        for i, slot in enumerate(context["roster"]):
            slot["player"] = 1000 + i              # ids that aren't in the player list
        self.set_cookie(context)
        page = self.client.get("/my-roster").content.decode()
        self.assertIn("Your roster is full", page)
        self.assertIn("<button disabled>Add</button>", page)
        page = self.roster_post({"action": "add", "player": 1, "slot": "auto"})
        self.assertIn("Your roster is full", page)

    def test_remove_asks_first_and_works(self):
        self.roster_post({"action": "add", "player": 1, "slot": "auto"})
        page = self.client.get("/my-roster").content.decode()
        self.assertIn('hx-confirm="Remove Jalen Brunson from your roster?"', page)
        self.roster_post({"action": "remove", "slot": "0"})
        self.assertIsNone(self.cookie()["roster"][0]["player"])

    def test_missing_position_warning_then_add_anyway(self):
        # 12 of the 13 non IR slots hold guards, so adding one more guard leaves no SF/PF/C
        context = default_context()
        guards = []
        for i in range(12):
            guards.append(Player.objects.create(id=100 + i, full_name=f"Guard {i}",
                                                team=self.brunson.team, positions=["PG", "SG"]))
        for slot, guard in zip([s for s in context["roster"] if s["slot"] != "IR"], guards):
            slot["player"] = guard.id
        self.set_cookie(context)

        page = self.roster_post({"action": "add", "player": 1, "slot": "auto"})
        self.assertIn("Add anyway", page)
        self.assertIn("SF, PF, C", page)
        self.assertNotIn(1, [s["player"] for s in self.cookie()["roster"]])   # not added yet

        page = self.roster_post({"action": "add", "player": 1, "slot": "auto", "confirm": "1"})
        self.assertIn("Added Jalen Brunson", page)

    def test_hide_toggle_hides_unavailable_players(self):
        self.roster_post({"action": "add", "player": 1, "slot": "auto"})
        page = self.client.get("/my-roster", {"hide_unavailable": "1"}, headers={"HX-Request": "true"}).content.decode()
        self.assertNotIn("Jalen Brunson</td>", page)
        self.assertIn("Mikal Bridges", page)


class LeaguePageTests(PageTestCase):

    def test_add_rename_and_remove_manager(self):
        self.league_post({"action": "add_manager", "name": "  Mike  "})
        self.assertEqual(self.cookie()["managers"], [{"name": "Mike", "players": []}])

        self.league_post({"action": "rename_manager", "manager": "0", "name": "Mike T"})
        self.assertEqual(self.cookie()["managers"][0]["name"], "Mike T")

        self.league_post({"action": "remove_manager", "manager": "0"})
        self.assertEqual(self.cookie()["managers"], [])

    def test_blank_and_duplicate_names_are_refused(self):
        page = self.league_post({"action": "add_manager", "name": "   "})
        self.assertIn("Enter a name.", page)
        self.league_post({"action": "add_manager", "name": "Mike"})
        page = self.league_post({"action": "add_manager", "name": "mike"})
        self.assertIn("already a manager named", page)

    def test_enter_a_managers_roster(self):
        self.league_post({"action": "add_manager", "name": "Mike"})
        self.league_post({"action": "assign", "players": ["2", "3"], "target": "m0"})
        self.assertEqual(self.cookie()["managers"][0]["players"], [2, 3])
        page = self.client.get("/league").content.decode()
        self.assertIn("On Mike's team", page)

    def test_mark_one_taken_and_batch(self):
        self.league_post({"action": "assign", "players": "1", "target": "taken"})     # one at a time
        self.league_post({"action": "assign", "players": ["2", "3"], "target": "taken"})  # batch
        self.assertEqual(self.cookie()["taken"], [1, 2, 3])

    def test_moving_a_player_takes_him_off_the_old_team(self):
        self.league_post({"action": "add_manager", "name": "Mike"})
        self.league_post({"action": "assign", "players": "2", "target": "m0"})
        self.league_post({"action": "assign", "players": "2", "target": "taken"})
        context = self.cookie()
        self.assertEqual(context["managers"][0]["players"], [])
        self.assertEqual(context["taken"], [2])

    def test_my_own_players_cant_be_given_away(self):
        self.roster_post({"action": "add", "player": 1, "slot": "auto"})
        self.league_post({"action": "assign", "players": "1", "target": "taken"})
        self.assertEqual(self.cookie()["taken"], [])

    def test_removing_a_manager_frees_his_players(self):
        self.league_post({"action": "add_manager", "name": "Mike"})
        self.league_post({"action": "assign", "players": "2", "target": "m0"})
        self.league_post({"action": "remove_manager", "manager": "0"})
        page = self.roster_post({"action": "add", "player": 2, "slot": "auto"})
        self.assertIn("Added Karl-Anthony Towns", page)

    def test_manager_roster_limit(self):
        self.league_post({"action": "add_manager", "name": "Mike"})
        team = self.brunson.team
        ids = [str(Player.objects.create(id=200 + i, full_name=f"P{i}", team=team, positions=["C"]).id)
               for i in range(15)]
        page = self.league_post({"action": "assign", "players": ids, "target": "m0"})
        self.assertIn("roster is full (14 players)", page)

    def test_nav_has_league_and_my_roster(self):
        page = self.client.get("/").content.decode()
        self.assertIn('href="/league"', page)
        self.assertIn('href="/my-roster"', page)