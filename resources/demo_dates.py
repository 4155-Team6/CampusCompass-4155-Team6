"""Keep the demo's dates current between deploys (Phase 20i).

``seed_demo`` re-anchors the demo events and the theater's showtimes to the day it runs, and
``build.sh`` runs it on every deploy, but nothing moves them in between, so a demo that sits for a
week fills up with past events. ``roll_dates`` moves the seed's own rows forward in whole weeks
(so the weekday and the time of day, in campus time, stay the same).

How the seed's rows are told from everyone else's: there is no marker column. The seed finds an
event by ``(club, title)`` (a study session has no club) and creates it as a given user, so a row
is seed-owned when its club and title match one of the seed data files' rows *and* it was created by
that row's user. A showtime is seed-owned when it is at the Student Union Theater, has one of the
seed's film titles and starts at one of the seed's showtime slots. Anything else (an event a student
made, even one with the same title in another club) is never touched.

Rolling rules, so the schedule keeps reaching five to six weeks ahead instead of piling up in the
next few days:
- only a row that started more than a day ago moves;
- an event the seed deliberately made past (a negative ``start_offset_days``) stays past;
- it moves forward by the fewest whole weeks that put it in the last week of the horizon,
  ``HORIZON_DAYS`` ahead, keeping its length. A showtime that would land on a slot another showing
  of that film already has is bumped a further week, so a film never doubles up;
- registrations and notifications point at the event row and are untouched.

Idempotent: a row that has been rolled is no longer a day in the past, so a second run moves nothing.
"""

import math
from dataclasses import dataclass
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from resources import seed_demo_expansion_data as expansion
from resources.models import Event, Resource, Screening
from resources.seed_demo_data import CLUBS, EVENTS, STUDY_SESSIONS

HORIZON_DAYS = 42  # six weeks
STALE_AFTER = timedelta(days=1)
THEATER = "Student Union Theater"
WEEK = timedelta(days=7)


@dataclass
class Move:
    kind: str  # "event" or "screening"
    label: str
    old: object
    new: object
    weeks: int


def _president(club_name):
    return next(
        member["user"]
        for club in CLUBS
        if club["name"] == club_name
        for member in club["members"]
        if member["role"] == "President"
    )


def seed_event_rows():
    """``{(club name lowercased or None, title): creator username}`` for every event the seed data
    files create and means to be current (not a deliberately past one)."""
    rows = {}

    def add(club, title, creator, offset_days):
        if offset_days is not None and offset_days < 0:
            return  # a past event on purpose: it stays past
        rows[(club.lower() if club else None, title)] = creator

    for row in EVENTS:
        add(row["club"], row["title"], _president(row["club"]), row.get("start_offset_days"))
    for row in STUDY_SESSIONS:
        add(None, row["title"], row["created_by"], None)
    for row in expansion.EXTRA_EVENTS + expansion.EXTRA_SESSIONS + expansion.REPEAT_EVENTS:
        add(row["club"], row["title"], row["created_by"], row.get("start_offset_days"))
    return rows


def seed_events():
    """The seed-owned ``Event`` rows currently in the database."""
    keys = seed_event_rows()
    titles = {title for _club, title in keys}
    owned = []
    for event in Event.objects.filter(title__in=titles).select_related("club", "created_by"):
        key = (event.club.name.lower() if event.club_id else None, event.title)
        creator = event.created_by.username if event.created_by_id else None
        if key in keys and keys[key] == creator:
            owned.append(event)
    return owned


def showtime_slots():
    """The local ``(hour, minute)`` of each of the seed's showtime slots."""
    return {(int(hour), round(hour % 1 * 60)) for hour in expansion.SCREENING_HOURS}


def seed_screenings():
    """The seed-owned ``Screening`` rows: the theater's showings of the seed's films at its slots."""
    theater = Resource.objects.filter(name=THEATER).first()
    if theater is None:
        return []
    titles = {film["title"] for film in expansion.FILMS}
    slots = showtime_slots()
    owned = []
    for screening in Screening.objects.filter(resource=theater, title__in=titles):
        local = timezone.localtime(screening.start_time)
        if (local.hour, local.minute) in slots:
            owned.append(screening)
    return owned


def _weeks_to_landing(start, now):
    """The fewest whole weeks that bring ``start`` to at least a week before the horizon's end."""
    landing = now + timedelta(days=HORIZON_DAYS - 7)
    return max(1, math.ceil((landing - start) / WEEK))


def _shift(moment, weeks):
    """``moment`` plus whole weeks of campus wall-clock time, so a daylight-saving change does not
    move the time of day."""
    return timezone.localtime(moment) + timedelta(days=7 * weeks)


def roll_dates(*, now=None, dry_run=False):
    """Roll the seed-owned events and showtimes that are more than a day in the past forward in
    whole weeks. Returns the list of ``Move``s (applied unless ``dry_run``)."""
    now = now or timezone.now()
    cutoff = now - STALE_AFTER
    moves = []

    with transaction.atomic():
        for event in seed_events():
            if event.start_time >= cutoff:
                continue
            weeks = _weeks_to_landing(event.start_time, now)
            new_start = _shift(event.start_time, weeks)
            new_end = _shift(event.end_time, weeks)
            moves.append(
                Move(
                    "event",
                    f"{event.title} ({event.club.name if event.club_id else 'session'})",
                    timezone.localtime(event.start_time),
                    new_start,
                    weeks,
                )
            )
            if not dry_run:
                Event.objects.filter(pk=event.pk).update(
                    start_time=new_start, end_time=new_end, modified_at=Event.modified_bump()
                )

        screenings = seed_screenings()
        taken = {(s.resource_id, s.title, s.start_time) for s in screenings}
        for screening in sorted(screenings, key=lambda s: s.start_time):
            if screening.start_time >= cutoff:
                continue
            weeks = _weeks_to_landing(screening.start_time, now)
            new_start = _shift(screening.start_time, weeks)
            # One film at a slot once: if another showing already has it, wait another week.
            while (screening.resource_id, screening.title, new_start) in taken:
                weeks += 1
                new_start = _shift(screening.start_time, weeks)
            taken.add((screening.resource_id, screening.title, new_start))
            moves.append(
                Move(
                    "screening",
                    screening.title,
                    timezone.localtime(screening.start_time),
                    new_start,
                    weeks,
                )
            )
            if not dry_run:
                Screening.objects.filter(pk=screening.pk).update(start_time=new_start)
    return moves
