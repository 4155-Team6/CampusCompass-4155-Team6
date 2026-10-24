"""Keep the demo's availability tips live (the crowd dot, Not full filter and Near Me bonus).

An availability tip is live for three hours (``Tip.objects.active()``), so tips the seed made are
all gone three hours after a deploy and the demo then shows no crowding at all. Like the events and
showtimes in ``demo_dates.py``, the seed's own availability tips are re-based instead: ``created_at``
goes back to how old the seed says the tip is, and ``expires_at`` is pushed ``DEMO_TIP_HOURS`` ahead.
That is longer than the app's own three hours on purpose: the roll runs on the first request of each
day, and a tip is left alone only while it has more than a day left, so whenever the roll has run
the tips stay live for the rest of that day (and the next roll, or a deploy, puts them back).

A tip is the seed's when its author and text match a row of the seed data and its type is
availability. A row the seed meant to be old (older than the three-hour lifetime when made) stays
expired, a tip a vote resolved stays resolved, and a student's tip with other text is never touched.
"""

from dataclasses import dataclass
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from resources import seed_demo_expansion_data as expansion
from resources.models import Tip
from resources.seed_demo_data import SAMPLE_TIPS

DEMO_TIP_HOURS = 48
# A roll leaves alone a tip that still has this long to run, so a second run on the same day moves
# nothing. It must stay above 24 hours, or a tip could run out before the next day's first request.
REFRESH_BELOW = timedelta(hours=30)


@dataclass
class TipRefresh:
    label: str
    old_expiry: object
    new_expiry: object


def seed_tip_ages():
    """``{(username, text): age in hours}`` for every availability tip the seed means to be live."""
    ages = {(row["user"], row["text"]): 0.0 for row in SAMPLE_TIPS}
    live_for = expansion.TIP_LIFETIME_HOURS["availability"]
    for row in expansion.EXTRA_TIPS:
        if (
            row["tip_type"] == "availability"
            and row["state"] == "active"
            and row["age_hours"] < live_for
        ):
            ages[(row["user"], row["text"])] = row["age_hours"]
    return ages


def refresh_tips(*, now=None, dry_run=False, force=False):
    """Re-base the seed's live-by-design availability tips; returns a ``TipRefresh`` per tip moved.

    Without ``force`` only a tip that is expired or has less than ``REFRESH_BELOW`` left moves, which
    makes the roll idempotent; the seed passes ``force`` to put every one back as new.
    """
    now = now or timezone.now()
    ages = seed_tip_ages()
    texts = {text for _user, text in ages}
    candidates = Tip.objects.filter(
        tip_type=Tip.TipType.AVAILABILITY, status=Tip.Status.ACTIVE, text__in=texts
    ).select_related("user")
    refreshed = []
    with transaction.atomic():
        for tip in candidates:
            age = ages.get((tip.user.username, tip.text))
            if age is None:
                continue
            if not force and tip.expires_at and tip.expires_at >= now + REFRESH_BELOW:
                continue
            new_expiry = now + timedelta(hours=DEMO_TIP_HOURS)
            refreshed.append(TipRefresh(tip.text, tip.expires_at, new_expiry))
            if not dry_run:
                Tip.objects.filter(pk=tip.pk).update(
                    created_at=now - timedelta(hours=age), expires_at=new_expiry
                )
    return refreshed
