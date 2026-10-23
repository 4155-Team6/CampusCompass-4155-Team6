"""The expanded-seed checks for ``check_seed_drift`` (Phase 18 task 11, Group E).

``seed_demo --full`` loads ``seed_demo_expansion_data.py`` on top of the lean seed. These checks
compare the live database with that file, read-only, in the same ``[MISSING]`` / ``[DRIFT]``
format as the lean checks, and each returns how many differences it printed.

What they cover: expansion users, friendships, extra categories and resources, expansion clubs
with their default roles and members, join requests, club info, whether ``featured_clubs()``
has anything to show, events (including their resource link), registrations, the Student Union
Theater screenings, and the door-access windows and calendar periods.

What they leave out on purpose, because the seed itself leaves it to people: tips, reports,
notifications, contacts (filled only when blank) and an event's ``status``. Registrations for an
event that has already ended are not expected either (the seed cannot create them). Dates are not
compared with today: the seed re-anchors events and screenings to the day it runs and
``roll_demo_dates`` moves them on by whole weeks, so an event is judged by its time of day and by
being on the seed's day or a whole number of weeks from it (the seed's day is read from the events
themselves), and a showtime by its slot and film.
"""

from collections import Counter
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

from resources import access_loader
from resources import seed_demo_expansion_data as data
from resources.access_schedule_data import ACCESS_SCHEDULES, CALENDAR_PERIODS
from resources.club_discovery import featured_clubs
from resources.clubs import DEFAULT_CLUB_ROLES
from resources.models import (
    BuildingAccessWindow,
    CalendarPeriod,
    Category,
    Club,
    ClubMembership,
    Event,
    EventRegistration,
    Resource,
    Screening,
    StudentProfile,
)
from resources.seed_demo_data import CLUBS

User = get_user_model()

ROLE_FLAGS = (
    "can_post_events",
    "can_post_announcements",
    "can_edit_club_info",
    "can_manage_members",
    "can_approve_members",
)


class ExpansionDriftChecks:
    """Mixed into the ``check_seed_drift`` command; uses its ``stdout`` and ``_diff``."""

    def _check_expansion(self):
        """All expansion checks, or a one-line skip when ``seed_demo --full`` was never run."""
        loaded = (
            User.objects.filter(username__in=[row["username"] for row in data.EXTRA_USERS]).exists()
            or Club.objects.filter(name__in=[row["name"] for row in data.EXTRA_CLUBS]).exists()
        )
        if not loaded:
            self.stdout.write("Expanded seed not loaded (seed_demo --full); skipping its checks.")
            return 0
        return sum(
            check()
            for check in (
                self._check_access_sources,
                self._check_expansion_users,
                self._check_expansion_friendships,
                self._check_expansion_places,
                self._check_expansion_clubs,
                self._check_club_info,
                self._check_featured,
                self._check_expansion_events,
                self._check_expansion_registrations,
                self._check_screenings,
                self._check_door_access,
            )
        )

    def _missing(self, what):
        self.stdout.write(f"  [MISSING] {what}")
        return 1

    def _drift(self, what, expected, actual):
        self.stdout.write(f"  [DRIFT] {what}: file says {expected!r}, db has {actual!r}")
        return 1

    # -------------------------------------------------------------- people
    def _check_expansion_users(self):
        self.stdout.write("Checking expansion users...")
        count = 0
        for row in data.EXTRA_USERS:
            user = User.objects.filter(username=row["username"]).first()
            if user is None:
                count += self._missing(f"User not in db: {row['username']}")
                continue
            count += self._diff(f"User '{row['username']}'", user, row, ["first_name", "last_name"])
            profile = StudentProfile.objects.filter(user=user).first()
            actual = profile.student_id if profile else None
            if actual != row["student_id"]:
                count += self._drift(
                    f"User '{row['username']}' — student_id", row["student_id"], actual
                )
        return count

    def _check_expansion_friendships(self):
        from resources.models import Friendship

        self.stdout.write("Checking friendships...")
        count = 0
        for row in data.EXTRA_FRIENDSHIPS:
            # Existence only: the status moves on as people accept or decline in the app.
            exists = Friendship.objects.filter(
                requester__username=row["requester"], addressee__username=row["addressee"]
            ).exists()
            if not exists:
                count += self._missing(f"Friendship {row['requester']} -> {row['addressee']}")
        return count

    # -------------------------------------------------------------- places
    def _check_expansion_places(self):
        self.stdout.write("Checking extra categories and resources...")
        count = 0
        for row in data.EXTRA_CATEGORIES:
            category = Category.objects.filter(name=row["name"]).first()
            if category is None:
                count += self._missing(f"Category not in db: {row['name']}")
                continue
            count += self._diff(
                f"Category '{row['name']}'", category, row, ["rank_tier", "icon_key"]
            )
        for row in data.EXTRA_RESOURCES:
            resource = Resource.objects.filter(name=row["name"]).select_related("building").first()
            if resource is None:
                count += self._missing(f"Resource not in db: {row['name']}")
                continue
            count += self._diff(
                f"Resource '{row['name']}'",
                resource,
                row,
                ["building", "floor", "description"],
            )
            wanted = set(row["categories"])
            actual = set(resource.categories.values_list("name", flat=True))
            if wanted != actual:
                count += self._drift(f"Resource '{row['name']}' — categories", wanted, actual)
        return count

    # -------------------------------------------------------------- clubs
    def _check_expansion_clubs(self):
        self.stdout.write("Checking expansion clubs, roles and members...")
        count = 0
        for row in data.EXTRA_CLUBS:
            club = Club.objects.filter(name__iexact=row["name"]).first()
            if club is None:
                count += self._missing(f"Club not in db: {row['name']}")
                continue
            if club.status != row["status"]:
                count += self._drift(f"Club '{club.name}' — status", row["status"], club.status)
            count += self._check_roles(club)
            if row["status"] == "approved":
                count += self._check_members(club, row["members"])
        for name, members in data.EXISTING_CLUB_EXTRA_MEMBERS.items():
            club = Club.objects.filter(name__iexact=name).first()
            if club is None:
                count += self._missing(f"Club not in db: {name}")
            elif club.status == Club.Status.APPROVED:
                count += self._check_members(club, members)
        for club_name, username in data.JOIN_REQUESTS:
            club = Club.objects.filter(name__iexact=club_name).first()
            if club is None or club.status != Club.Status.APPROVED:
                continue
            # Any status: an approved request is still the seeded person in the club.
            if not ClubMembership.objects.filter(club=club, user__username=username).exists():
                count += self._missing(f"Join request {username} -> {club.name}")
        return count

    def _check_roles(self, club):
        count = 0
        roles = {role.title: role for role in club.roles.all()}
        for spec in DEFAULT_CLUB_ROLES:
            role = roles.get(spec["title"])
            if role is None:
                count += self._missing(f"Role '{spec['title']}' on club '{club.name}'")
                continue
            count += self._diff(
                f"Role '{spec['title']}' on club '{club.name}'", role, spec, ["rank", *ROLE_FLAGS]
            )
        return count

    def _check_members(self, club, members):
        count = 0
        for username, title in members:
            membership = (
                ClubMembership.objects.filter(club=club, user__username=username)
                .select_related("role")
                .first()
            )
            if membership is None:
                count += self._missing(f"Member {username} of club '{club.name}'")
                continue
            actual = (membership.role.title if membership.role else None), membership.status
            if actual != (title, ClubMembership.Status.ACTIVE):
                count += self._drift(
                    f"Member {username} of club '{club.name}'",
                    (title, ClubMembership.Status.ACTIVE),
                    actual,
                )
        return count

    def _check_club_info(self):
        self.stdout.write("Checking club info...")
        count = 0
        originals = {row["name"]: row for row in CLUBS}
        for name, info in data.CLUB_INFO.items():
            club = Club.objects.filter(name__iexact=name).first()
            if club is None:
                continue  # a missing club is reported by the club checks
            values = dict(info)
            if name in originals:
                values.setdefault("description", originals[name]["description"])
                values.setdefault("contact_email", originals[name]["contact"])
            fields = [
                f
                for f in ("category", "description", "contact_email", "meeting_info")
                if f in values
            ]
            count += self._diff(f"Club '{name}'", club, values, fields)
        return count

    def _check_featured(self):
        self.stdout.write("Checking featured clubs...")
        if featured_clubs():
            return 0
        return self._drift("featured_clubs()", "at least one featured club", "none")

    # -------------------------------------------------------------- events
    def _event_rows(self):
        return data.EXTRA_EVENTS + data.EXTRA_SESSIONS + data.REPEAT_EVENTS

    def _seed_day_residue(self):
        """Which day of the week-cycle the seed was anchored to, read from the events themselves:
        an event's local date minus its offset in days, modulo 7, is the same for every event the
        seed placed (``roll_demo_dates`` only ever moves one by whole weeks, which keeps it), so the
        most common value is the seed's. None when no event has a day offset to read it from."""
        seen = Counter()
        for row in self._event_rows():
            if "start_offset_days" not in row:
                continue
            club = Club.objects.filter(name__iexact=row["club"]).first() if row["club"] else None
            event = Event.objects.filter(club=club, title=row["title"]).first()
            if event is not None:
                seen[self._residue(event, row)] += 1
        return seen.most_common(1)[0][0] if seen else None

    @staticmethod
    def _residue(event, row):
        local_date = timezone.localtime(event.start_time).date()
        return (local_date.toordinal() - row["start_offset_days"]) % 7

    def _expected_time_of_day(self, row):
        hour = row.get("start_hour", 12.0)
        return int(hour), round((hour % 1) * 60)

    def _check_expansion_events(self):
        self.stdout.write("Checking expansion events...")
        count = 0
        residue = self._seed_day_residue()
        for row in self._event_rows():
            club = None
            if row["club"]:
                club = Club.objects.filter(name__iexact=row["club"]).first()
                if club is None:
                    continue  # a missing club is reported by the club checks
            label = f"Event '{row['title']}'" + (f" ({row['club']})" if row["club"] else "")
            event = (
                Event.objects.filter(club=club, title=row["title"])
                .select_related("building", "resource")
                .first()
            )
            if event is None:
                count += self._missing(f"{label} not in db")
                continue
            expected = {
                "description": row.get("description", ""),
                "event_type": row.get("event_type", Event.EventType.OTHER),
                "capacity": row.get("capacity"),
                "waitlist_cap": row.get("waitlist_cap", 0),
                "members_only": row.get("members_only", False),
            }
            if row.get("resource"):
                resource = (
                    Resource.objects.filter(name=row["resource"]).select_related("building").first()
                )
                expected["resource"] = row["resource"]
                expected["building"] = (
                    resource.building.name if resource and resource.building else None
                )
            else:
                expected["building"] = row.get("building")
            count += self._diff(label, event, expected, list(expected))
            if "start_offset_days" in row and residue is not None:
                local = timezone.localtime(event.start_time)
                wanted = self._expected_time_of_day(row)
                if (local.hour, local.minute) != wanted:
                    count += self._drift(
                        f"{label} — time of day",
                        f"{wanted[0]:02d}:{wanted[1]:02d}",
                        local.strftime("%H:%M"),
                    )
                if self._residue(event, row) != residue:
                    # Moved by something other than whole weeks from the seed's day.
                    count += self._drift(
                        f"{label} — start_time (the seed keeps events on its day or a whole number of weeks from it)",
                        f"a whole number of weeks from the seed's {row['start_offset_days']:+d} days",
                        local.isoformat(),
                    )
                duration = timedelta(hours=row["duration_hours"])
                if event.end_time - event.start_time != duration:
                    count += self._drift(
                        f"{label} — length", str(duration), str(event.end_time - event.start_time)
                    )
        return count

    def _check_expansion_registrations(self):
        self.stdout.write("Checking event registrations...")
        count = 0
        for row in data.EXTRA_REGISTRATIONS:
            event = Event.objects.filter(
                club__name=row["club"] if row["club"] else None, title=row["title"]
            ).first()
            if row["club"] is None:
                event = Event.objects.filter(club__isnull=True, title=row["title"]).first()
            if event is None:
                continue  # a missing event is reported by the event checks
            if event.end_time <= timezone.now():
                # An event that has already ended cannot be registered for, so the seed skips
                # its registrations (register_for_event refuses): none are expected, and a
                # fresh seed late in the day must not read as drift for an event from this morning.
                continue
            exists = EventRegistration.objects.filter(
                event=event, user__username=row["user"]
            ).exists()
            if not exists:
                count += self._missing(f"Registration {row['user']} for '{row['title']}'")
        return count

    def _check_screenings(self):
        """The theater's showtimes. ``roll_demo_dates`` moves them by whole weeks, so a showing is
        judged by its slot and film, not by its date: it must start at one of the seed's slots with
        a film the seed puts in that slot, and there must be at least as many as the seed makes
        (a deleted showing is a missing one). Older showings left by earlier seeds are not drift."""
        self.stdout.write("Checking Student Union Theater screenings...")
        theater = Resource.objects.filter(name="Student Union Theater").first()
        if theater is None:
            return self._missing("Resource not in db: Student Union Theater")
        films = {film["title"]: film for film in data.FILMS}
        slots = {}
        for slot, hour in enumerate(data.SCREENING_HOURS):
            key = (int(hour), round((hour % 1) * 60))
            slots[key] = {
                data.FILMS[(day * len(data.SCREENING_HOURS) + slot) % len(data.FILMS)]["title"]
                for day in range(data.SCREENING_DAYS)
            }
        count = valid = 0
        for screening in Screening.objects.filter(resource=theater, title__in=films):
            local = timezone.localtime(screening.start_time)
            when = local.strftime("%Y-%m-%d %H:%M")
            allowed = slots.get((local.hour, local.minute))
            if allowed is None:
                self.stdout.write(
                    f"  [EXTRA] Screening '{screening.title}' at {when} is not at one of the "
                    f"seed's showtimes ({', '.join(f'{h:02d}:{m:02d}' for h, m in sorted(slots))})"
                )
                count += 1
                continue
            if screening.title not in allowed:
                self.stdout.write(
                    f"  [EXTRA] Screening '{screening.title}' at {when} is not a film the seed "
                    "puts in that slot"
                )
                count += 1
                continue
            valid += 1
            count += self._diff(
                f"Screening '{screening.title}' at {when}",
                screening,
                films[screening.title],
                ["rating", "runtime_minutes", "synopsis"],
            )
        expected = data.SCREENING_DAYS * len(data.SCREENING_HOURS)
        if valid < expected:
            count += self._missing(
                f"{expected - valid} Student Union Theater showtime(s): found {valid}, the seed makes {expected}"
            )
        return count

    # -------------------------------------------------------------- door access
    def _check_door_access(self):
        """The access windows and calendar periods, through the loader's own row expansion so the
        file has one reading. The loader leaves an admin's edit alone, so an edited or deleted
        window shows up here."""
        self.stdout.write("Checking door-access windows and calendar periods...")
        count = 0
        for row in ACCESS_SCHEDULES:
            building, _reason = access_loader._find_building(row)
            if building is None:
                continue  # not a seeded building; the access-source check reports a real gap
            for schedule_type in ("term", "break"):
                rows = row.get(schedule_type) or []
                if not rows:
                    continue
                wanted = {
                    (day_type, start, end, level, note)
                    for day_type, start, end, level, note in access_loader._schedule_rows(
                        access_loader._validated_windows(rows)
                    )
                }
                actual = set(
                    BuildingAccessWindow.objects.filter(
                        building=building, schedule_type=schedule_type
                    ).values_list("day_type", "start_time", "end_time", "access_level", "note")
                )
                for missing in sorted(wanted - actual, key=str):
                    count += self._missing(
                        f"Access window {schedule_type} {missing[0]} {missing[1]:%H:%M}-"
                        f"{missing[2]:%H:%M} {missing[3]} on '{building.name}'"
                    )
                for extra in sorted(actual - wanted, key=str):
                    self.stdout.write(
                        f"  [EXTRA] Access window {schedule_type} {extra[0]} {extra[1]:%H:%M}-"
                        f"{extra[2]:%H:%M} {extra[3]} on '{building.name}' is not in the file"
                    )
                    count += 1
        for row in CALENDAR_PERIODS:
            checked = access_loader._check_period(row)
            # Looked up by name and dates: a period can be split in two under one name (Winter
            # Break), so the name alone does not identify a row.
            label = f"{checked['name']} {checked['start_date']} to {checked['end_date']}"
            period = CalendarPeriod.objects.filter(
                name=checked["name"],
                start_date=checked["start_date"],
                end_date=checked["end_date"],
            ).first()
            if period is None:
                count += self._missing(f"Calendar period not in db: {label}")
                continue
            count += self._diff(
                f"Calendar period '{label}'", period, checked, ["kind", "unconfirmed"]
            )
        return count
