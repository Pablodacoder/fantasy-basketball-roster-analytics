from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from nba.models import ProjectionRun


def data_status(request):
    # The newest run that finished successfully. Failed or still-running
    # runs don't count, so the site keeps showing the last good data.
    last_good_run = (ProjectionRun.objects
                     .filter(status=ProjectionRun.Status.SUCCESS, finished_at__isnull=False)
                     .order_by("-finished_at")
                     .only("finished_at")
                     .first())

    if last_good_run is None:
        # No successful run yet
        return {"data_last_updated": None, "data_missing": True, "data_stale": False}

    age = timezone.now() - last_good_run.finished_at
    return {
        "data_last_updated": last_good_run.finished_at,
        "data_missing": False,
        "data_stale": age > timedelta(hours=settings.DATA_STALE_HOURS),
    }