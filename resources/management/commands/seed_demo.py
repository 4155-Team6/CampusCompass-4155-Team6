"""
Seed the database with demo data for the team meeting.

Loads the real-buildings/real-parking/mixed-resources dataset from
seed_demo_data.py. Safe to run more than once: existing rows are updated to
match the file (including resource categories) rather than left drifted, and
re-running does not create duplicates.

Usage:
    python manage.py seed_demo
    python manage.py seed_demo --full   # adds the expanded demo data
"""

from datetime import time as dtime
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from resources.demo_tips import refresh_tips
from resources.events import register_for_event
from resources.models import (
    Building,
    Category,
    Club,
    ClubMembership,
    Event,
    EventRegistration,
    Friendship,
    Notification,
    NotificationState,
    ParkingFacility,
    Resource,
    StudentProfile,
)
from resources.seed_demo_data import (
    BUILDINGS,
    CATEGORIES,
    CLUBS,
    EVENTS,
    PARKING_FACILITIES,
    RESOURCES,
    SAMPLE_EVENT_REGISTRATIONS,
    SAMPLE_FRIENDSHIPS,
    SAMPLE_NOTIFICATIONS,
    SAMPLE_SESSION_REGISTRATIONS,
    SAMPLE_TIPS,
    STUDY_SESSIONS,
    TEST_ACCOUNT_PASSWORD,
    TEST_USERS,
)
from resources.seed_demo_expansion import seed_expansion
from resources.seed_demo_rooms import seed_study_rooms

User = get_user_model()


class Command(BaseCommand):
    help = "Seed the database with real-building demo data for the team meeting."

    def add_arguments(self, parser):
        parser.add_argument(
            "--full",
            action="store_true",
            help=(
                "Also load the expanded demo data (40 users, ~48 clubs, ~90 events, tips, "
                "reports, contacts). Used by build.sh; the default stays small for tests."
            ),
        )

    def handle(self, *args, **options):
        categories = self._seed_categories()
        buildings = self._seed_buildings()
        self._seed_parking()
        self._seed_resources(buildings, categories)
        users = self._seed_users()
        self._seed_friendships(users)
        self._seed_tips(users)
        clubs = self._seed_clubs(users)
        self._seed_events(clubs, buildings, users)
        self._seed_study_sessions(buildings, users)
        self._seed_event_registrations(users)
        self._seed_session_registrations(users)
        seed_study_rooms(self, users)
        self._seed_notifications(users)
        self._seed_notification_state(users)
        if options.get("full"):
            seed_expansion(self, users, buildings)
        # Last, so the expansion's tips are there too: puts every availability tip the seed means to
        # be live back to new (the app's own three hours would have them all gone after a deploy).
        refreshed = refresh_tips(force=True)
        self.stdout.write(f"  [tips] {len(refreshed)} availability tip(s) refreshed")

        self.stdout.write(self.style.SUCCESS("Demo data seeded."))

    def _seed_categories(self):
        result = {}
        for row in CATEGORIES:
            fields = {
                "rank_tier": row["rank_tier"],
                "icon_key": row["icon_key"],
            }
            category, created = Category.objects.get_or_create(
                name=row["name"],
                defaults=fields,
            )
            updated = False if created else self._apply_fields(category, fields)
            result[row["name"]] = category
            self._log(created, "category", category.name, updated=updated)
        return result

    def _seed_buildings(self):
        result = {}
        for row in BUILDINGS:
            fields = {
                "campus_number": row.get("campus_number", ""),
                "latitude": row["latitude"],
                "longitude": row["longitude"],
                "building_type": row.get("building_type", ""),
                "description": row.get("description", ""),
                "arcgis_objectid": row.get("arcgis_objectid"),
                "hours": row.get("hours", ""),
                "typical_open_time": self._parse_time(row.get("typical_open_time")),
                "typical_close_time": self._parse_time(row.get("typical_close_time")),
            }
            building, created = Building.objects.get_or_create(
                name=row["name"],
                defaults=fields,
            )
            updated = False if created else self._apply_fields(building, fields)
            result[row["name"]] = building
            self._log(created, "building", building.name, updated=updated)
        return result

    def _seed_parking(self):
        for row in PARKING_FACILITIES:
            # occupied_spaces is seeded once, as a starting point, then left
            # alone: Phase 8's step_parking_occupancy command owns it from
            # there on, and this command running again on every deploy
            # (build.sh) must never reset its simulated value back to the
            # file's static one. Every other field stays synced as usual.
            fields = {
                "facility_type": row["facility_type"],
                "permit_type": row["permit_type"],
                "total_spaces": row["total_spaces"],
                "rate_details": row["rate_details"],
                "latitude": row["latitude"],
                "longitude": row["longitude"],
            }
            facility, created = ParkingFacility.objects.get_or_create(
                name=row["name"],
                defaults={**fields, "occupied_spaces": row["occupied_spaces"]},
            )
            updated = False if created else self._apply_fields(facility, fields)
            self._log(created, "parking facility", facility.name, updated=updated)

    def _seed_resources(self, buildings, categories):
        for row in RESOURCES:
            building = buildings.get(row["building"]) if row.get("building") else None

            fields = {
                "floor": row.get("floor") or "",
                "description": row.get("description", ""),
                "hours": row.get("hours", ""),
                "building": building,
            }
            # Standalone resources (no building) carry their own coordinates.
            if building is None:
                fields["latitude"] = row["latitude"]
                fields["longitude"] = row["longitude"]
            else:
                # Attached resources default to the building's coordinates
                # unless the row specifies its own.
                fields["latitude"] = row.get("latitude", building.latitude)
                fields["longitude"] = row.get("longitude", building.longitude)

            resource, created = Resource.objects.get_or_create(
                name=row["name"],
                defaults=fields,
            )
            updated = False if created else self._apply_fields(resource, fields)
            wanted = [categories[name] for name in row["categories"]]
            if created or set(resource.categories.all()) != set(wanted):
                resource.categories.set(wanted)
                updated = updated or not created
            self._log(created, "resource", resource.name, updated=updated)

    def _seed_users(self):
        result = {}
        for row in TEST_USERS:
            user, created = User.objects.get_or_create(
                username=row["username"],
                defaults={
                    "first_name": row["first_name"],
                    "last_name": row["last_name"],
                },
            )
            if created or not user.check_password(TEST_ACCOUNT_PASSWORD):
                user.set_password(TEST_ACCOUNT_PASSWORD)
                user.save()

            StudentProfile.objects.get_or_create(
                user=user,
                defaults={"student_id": row["student_id"]},
            )

            result[row["username"]] = user
            self._log(created, "test user", user.username)
        self.stdout.write(
            f"  Demo login password for test-0001 / test-0002 / test-0003: {TEST_ACCOUNT_PASSWORD}"
        )
        return result

    def _seed_friendships(self, users):
        """Accepted and pending pairs among the three demo accounts.

        Written as raw Friendship rows, not through request_friendship /
        accept_friendship, so re-running seed_demo does not append extra
        friend-request notifications (those helpers always notify).
        """
        for row in SAMPLE_FRIENDSHIPS:
            requester, addressee = users[row["requester"]], users[row["addressee"]]
            friendship, created = Friendship.objects.get_or_create(
                requester=requester,
                addressee=addressee,
                defaults={"status": row["status"]},
            )
            if not created and friendship.status != row["status"]:
                friendship.status = row["status"]
                friendship.save(update_fields=["status"])
            self._log(created, "friendship", f"{requester.username} / {addressee.username}")

    def _seed_study_sessions(self, buildings, users):
        now = timezone.now()
        for row in STUDY_SESSIONS:
            host = users[row["created_by"]]
            building = buildings.get(row["building"]) if row.get("building") else None
            start_time = now + timedelta(hours=row["start_offset_hours"])
            end_time = start_time + timedelta(hours=row["duration_hours"])
            fields = {
                "club": None,
                "created_by": host,
                "event_type": Event.EventType.STUDY_GROUP,
                "description": row.get("description", ""),
                "building": building,
                "location_detail": row.get("location_detail", ""),
                "start_time": start_time,
                "end_time": end_time,
                "capacity": row.get("capacity"),
                "waitlist_cap": row.get("waitlist_cap", 0),
                "meeting_mode": row.get("meeting_mode", Event.MeetingMode.IN_PERSON),
                "visibility": row.get("visibility", Event.Visibility.OPEN),
                "course_tag": row.get("course_tag", ""),
                "status": Event.Status.ACTIVE,
            }
            event, created = Event.objects.get_or_create(
                club=None, title=row["title"], defaults=fields
            )
            updated = False if created else self._apply_fields(event, fields)
            self._log(created, "study session", event.title, updated=updated)

    def _seed_session_registrations(self, users):
        for row in SAMPLE_SESSION_REGISTRATIONS:
            user = users.get(row["user"])
            event = Event.objects.filter(club__isnull=True, title=row["title"]).first()
            if user is None or event is None:
                self.stdout.write(
                    self.style.WARNING(f"  skip session registration: {row['title']}")
                )
                continue
            if EventRegistration.objects.filter(user=user, event=event).exists():
                self._log(False, "session registration", f"{user.username} -> {event.title}")
                continue
            register_for_event(user=user, event=event)
            self._log(True, "session registration", f"{user.username} -> {event.title}")

    def _seed_tips(self, users):
        if not hasattr(Resource, "tip_set"):
            for row in SAMPLE_TIPS:
                self.stdout.write(
                    f"  [skipped] tip: Tip model not yet built (Phase 5) " f"— on {row['resource']}"
                )
            return

        for row in SAMPLE_TIPS:
            try:
                resource = Resource.objects.get(name=row["resource"])
            except Resource.DoesNotExist:
                self.stdout.write(
                    self.style.WARNING(f"  skip tip: resource '{row['resource']}' not found")
                )
                continue

            user = users.get(row["user"])
            if user is None:
                self.stdout.write(self.style.WARNING(f"  skip tip: user '{row['user']}' not found"))
                continue

            # Tip has no natural unique key here; guard against duplicates
            # on re-run by checking user+resource+text together.
            exists = resource.tip_set.filter(user=user, text=row["text"]).exists()
            if exists:
                self._log(False, "tip", f"on {resource.name}")
                continue

            resource.tip_set.create(
                user=user,
                text=row["text"],
                availability_signal=row["availability_signal"],
            )
            self._log(True, "tip", f"on {resource.name}")

    def _seed_clubs(self, users):
        """Register, approve and staff the demo clubs via the real business
        logic in resources.clubs (register_club/approve_club/add_member),
        not raw ORM writes — so roles, the rank-1 president and the
        rate limiter all behave exactly as they would for a real submission.
        "description" and "contact" aren't Club model fields yet; see the
        comment above CLUBS in seed_demo_data.py. Returns {name: Club} for
        _seed_events.
        """
        from resources.clubs import add_member, approve_club, register_club

        result = {}
        for row in CLUBS:
            president_username = next(m["user"] for m in row["members"] if m["role"] == "President")
            president = users.get(president_username)
            if president is None:
                self.stdout.write(
                    self.style.WARNING(f"  skip club: president '{president_username}' not found")
                )
                continue

            club = Club.objects.filter(name__iexact=row["name"]).first()
            created = False
            if club is None:
                club = register_club(user=president, name=row["name"])
                created = True

            status_changed = False
            if row["status"] == "approved" and club.status != Club.Status.APPROVED:
                club = approve_club(club, approved_by=None)
                status_changed = True

            members_added = False
            if club.status == Club.Status.APPROVED:
                for member in row["members"]:
                    user = users.get(member["user"])
                    if user is None or user == president:
                        continue
                    existing = ClubMembership.objects.filter(user=user, club=club).first()
                    if existing is not None and existing.status == ClubMembership.Status.ACTIVE:
                        continue
                    role = club.roles.get(title=member["role"])
                    add_member(actor=president, club=club, user=user, role=role)
                    members_added = True

            result[row["name"]] = club
            self._log(created, "club", club.name, updated=status_changed or members_added)
        return result

    def _seed_events(self, clubs, buildings, users):
        """Create/update the demo events, anchored to a fixed hour on the
        day seed_demo runs. start_time/end_time are recomputed from each
        row's offset every run (not just at creation) so the demo always
        has a believable mix of upcoming and past events regardless of
        when it's seeded; everything else follows the usual get_or_create
        + sync pattern, keyed on (club, title).
        """
        anchor = timezone.localtime().replace(hour=12, minute=0, second=0, microsecond=0)

        for row in EVENTS:
            club = clubs.get(row["club"])
            if club is None:
                self.stdout.write(
                    self.style.WARNING(f"  skip event: club '{row['club']}' not found")
                )
                continue
            president_username = next(
                m["user"]
                for c in CLUBS
                if c["name"] == row["club"]
                for m in c["members"]
                if m["role"] == "President"
            )
            created_by = users.get(president_username)

            building = buildings.get(row["building"]) if row.get("building") else None
            start_time = anchor + timedelta(days=row["start_offset_days"])
            end_time = start_time + timedelta(hours=row["duration_hours"])

            fields = {
                "description": row.get("description", ""),
                "event_type": row.get("event_type", Event.EventType.OTHER),
                "building": building,
                "location_detail": row.get("location_detail", ""),
                "start_time": start_time,
                "end_time": end_time,
                "capacity": row.get("capacity"),
                "waitlist_cap": row.get("waitlist_cap", 0),
                "members_only": row.get("members_only", False),
                "status": row.get("status", Event.Status.ACTIVE),
                "created_by": created_by,
            }
            event, created = Event.objects.get_or_create(
                club=club, title=row["title"], defaults=fields
            )
            updated = False if created else self._apply_fields(event, fields)
            self._log(created, "event", f"{event.title} ({club.name})", updated=updated)

    def _seed_event_registrations(self, users):
        """Sample registrations so /events/mine/ shows something for each
        demo account. Goes through events.register_for_event — not a raw
        create — the same way _seed_clubs goes through the real club
        functions, so capacity/waitlist bookkeeping stays correct even for
        seed data.
        """
        for row in SAMPLE_EVENT_REGISTRATIONS:
            user = users.get(row["user"])
            if user is None:
                self.stdout.write(
                    self.style.WARNING(f"  skip event registration: user '{row['user']}' not found")
                )
                continue
            event = Event.objects.filter(club__name=row["club"], title=row["title"]).first()
            if event is None:
                self.stdout.write(
                    self.style.WARNING(
                        f"  skip event registration: event '{row['title']}' not found"
                    )
                )
                continue
            if EventRegistration.objects.filter(user=user, event=event).exists():
                self._log(False, "event registration", f"{user.username} -> {event.title}")
                continue
            register_for_event(user=user, event=event)
            self._log(True, "event registration", f"{user.username} -> {event.title}")

    def _seed_notifications(self, users):
        """Sample bell content (not real notify() calls — these don't
        correspond to an actual approval/removal/tip/report happening).
        Keyed on (user, type, message) for the re-run guard, same
        no-natural-key limitation _seed_tips has: editing a row's message
        text later creates a new one rather than updating the old.
        """
        now = timezone.now()
        for row in SAMPLE_NOTIFICATIONS:
            user = users.get(row["user"])
            if user is None:
                self.stdout.write(
                    self.style.WARNING(f"  skip notification: user '{row['user']}' not found")
                )
                continue

            note, created = Notification.objects.get_or_create(
                user=user,
                type=row["type"],
                message=row["message"],
            )
            if created:
                Notification.objects.filter(pk=note.pk).update(
                    created_at=now - timedelta(hours=row["hours_ago"])
                )
            self._log(created, "notification", f"for {user.username}: {row['message'][:40]}")

    def _seed_notification_state(self, users):
        """Demo accounts start with a clean (zero unread) bell rather than
        a fake unread badge every time someone seeds the database — sets
        notifications_seen_at to now, after every SAMPLE_NOTIFICATIONS row
        above is already in the past relative to it.
        """
        now = timezone.now()
        for user in users.values():
            _state, created = NotificationState.objects.update_or_create(
                user=user, defaults={"notifications_seen_at": now}
            )
            self._log(created, "notification state", user.username, updated=not created)

    @staticmethod
    def _parse_time(value):
        """ "HH:MM" string from the seed file -> datetime.time (None stays None)."""
        return dtime.fromisoformat(value) if value else None

    def _apply_fields(self, obj, fields):
        """Copy seed-file values onto an existing row. Returns True if saved."""
        changed = False
        for key, value in fields.items():
            current = getattr(obj, key)
            if key in ("latitude", "longitude") and current is not None and value is not None:
                if abs(float(current) - float(value)) < 0.00001:
                    continue
            if current != value:
                setattr(obj, key, value)
                changed = True
        if changed:
            obj.save()
        return changed

    def _log(self, created, kind, name, updated=False):
        if created:
            marker = "created"
        elif updated:
            marker = "updated"
        else:
            marker = "exists "
        self.stdout.write(f"  [{marker}] {kind}: {name}")
