"""
Fills Eugene's PlayerList table with one row per NBA player,
so the roster page has players to add.

Run after refresh_data:  python manage.py fill_player_list
Safe to run again: players already in PlayerList are skipped.
"""
from django.core.management.base import BaseCommand

from league.models import PlayerList
from nba.models import Player


class Command(BaseCommand):
    help = "Create a PlayerList row for every Player that doesn't have one yet."

    def handle(self, *args, **options):
        # Players that already have a PlayerList row
        existing = set(PlayerList.objects.values_list("id_id", flat=True))

        # One new row for every player missing from PlayerList
        new_rows = [PlayerList(id=p) for p in Player.objects.exclude(id__in=existing)]
        PlayerList.objects.bulk_create(new_rows)

        self.stdout.write(self.style.SUCCESS(
            f"Added {len(new_rows)} players. PlayerList now has {PlayerList.objects.count()}."
        ))