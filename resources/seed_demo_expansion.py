"""Load the expanded demo data (see seed_demo_expansion_data.py).

Called once, at the end of ``seed_demo``'s ``handle``. It is additive and idempotent:
every row is looked up before it is created, and anything that depends on a model or
field that has not landed yet (Club.category, Building contacts, Event.resource,
Tip.tip_type, TipVote, Screening) is skipped with a log line instead of failing, so this
can be merged ahead of those migrations and starts working the day they land.

Each section runs in its own transaction, so a failing section leaves no partial rows.
The remaining sections still run, so one report lists everything that is broken, but the
command then exits non-zero (``CommandError``) instead of printing "Demo data seeded."
``build.sh`` uses ``errexit``, so a broken section stops the deploy rather than shipping a
half-seeded site that nothing flags.

Rows an admin can edit by hand (event ``status``, ``NotificationState``) are written when a
row is created and left alone afterwards, so re-running on every deploy does not undo them.
Building and parking contacts follow the same rule: a contact is filled only when
all three of its fields are blank.
"""

import importlib
from datetime import date, timedelta

from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.exceptions import FieldDoesNotExist, ValidationError
from django.core.management.base import CommandError
from django.db import transaction
from django.utils import timezone

from resources import seed_demo_expansion_data as data
from resources.access_schedule_data import (
    ACCESS_SCHEDULES,
    CALENDAR_PERIODS,
    FACILITY_HOURS,
    SOURCE_RETRIEVED,
    SOURCE_URL,
)
from resources.events import register_for_event
from resources.models import (
    Building,
    Category,
    Club,
    ClubMembership,
    Event,
    EventRegistration,
    Favorite,
    Notification,
    NotificationState,
    ParkingFacility,
    Report,
    Resource,
    StudentProfile,
    Tip,
)
from resources.seed_demo_data import CLUBS, TEST_ACCOUNT_PASSWORD

User = get_user_model()


CONTACT_FIELDS = ("contact_name", "contact_email", "contact_phone")


def has_field(model, name):
    try:
        model._meta.get_field(name)
    except FieldDoesNotExist:
        return False
    return True


def optional_model(name):
    try:
        return apps.get_model("resources", name)
    except LookupError:
        return None


def seed_expansion(command, users, buildings):
    """Entry point. ``users`` is the dict seed_demo already built; it is extended in place."""
    ExpansionSeeder(command, users, buildings).run()


class ExpansionSeeder:
    def __init__(self, command, users, buildings):
        self.cmd = command
        self.users = users
        self.buildings = buildings
        self.started = timezone.now()
        self.now = self.started
        self.anchor = timezone.localtime().replace(hour=12, minute=0, second=0, microsecond=0)
        self.clubs = {}

    # ------------------------------------------------------------------ plumbing
    def run(self):
        steps = (
            self._users,
            self._friendships,
            self._places,
            self._contacts,
            self._access,
            self._clubs,
            self._club_info,
            self._tips,
            self._favorites,
            self._reports,
            self._events,
            self._registrations,
            self._screenings,
            self._quiet_system_notifications,
            self._notifications,
        )
        failures = []
        for step in steps:
            try:
                with transaction.atomic():
                    step()
            except Exception as exc:
                # Handled here so the other sections still report; re-raised below as one
                # CommandError so the command cannot exit 0 with a broken section.
                failures.append(f"{step.__name__}: {exc!r}")
                self.cmd.stderr.write(
                    self.cmd.style.ERROR(f"  expansion step {step.__name__} failed: {exc!r}")
                )
        if failures:
            raise CommandError(
                f"Demo-data expansion failed in {len(failures)} section(s): " + "; ".join(failures)
            )

    def _say(self, message):
        self.cmd.stdout.write(f"  [expansion] {message}")

    def _warn(self, message):
        self.cmd.stdout.write(self.cmd.style.WARNING(f"  [expansion] {message}"))

    def _club(self, name):
        club = self.clubs.get(name)
        if club is None:
            club = Club.objects.filter(name__iexact=name).first()
            if club is not None:
                self.clubs[name] = club
        return club

    # ------------------------------------------------------------------ users
    def _users(self):
        login = set(data.LOGIN_USERNAMES)
        created_count = 0
        for row in data.EXTRA_USERS:
            user, created = User.objects.get_or_create(
                username=row["username"],
                defaults={"first_name": row["first_name"], "last_name": row["last_name"]},
            )
            if created:
                if user.username in login:
                    user.set_password(TEST_ACCOUNT_PASSWORD)
                else:
                    user.set_unusable_password()
                user.save()
                created_count += 1
            elif user.username in login and not user.check_password(TEST_ACCOUNT_PASSWORD):
                user.set_password(TEST_ACCOUNT_PASSWORD)
                user.save()
            StudentProfile.objects.get_or_create(
                user=user, defaults={"student_id": row["student_id"]}
            )
            self.users[row["username"]] = user
        self._say(f"users: {created_count} created, {len(data.EXTRA_USERS)} total")

    def _friendships(self):
        """Accepted/pending pairs among expansion users. Raw rows so
        request_friendship's notifications do not flood the bell.
        """
        Friendship = optional_model("Friendship")
        if Friendship is None:
            self._say("friendships: skipped (Friendship model not built yet)")
            return
        created_count = 0
        for row in data.EXTRA_FRIENDSHIPS:
            requester = self.users.get(row["requester"])
            addressee = self.users.get(row["addressee"])
            if requester is None or addressee is None:
                continue
            _row, created = Friendship.objects.get_or_create(
                requester=requester,
                addressee=addressee,
                defaults={"status": row["status"]},
            )
            created_count += created
        self._say(f"friendships: {created_count} created")

    # ------------------------------------------------------------------ places
    def _places(self):
        """Extra categories and resources (Atkins study areas, the Student Union Theater).
        Seeded here, not appended to seed_demo_data.CATEGORIES / RESOURCES, so the lean seed
        and check_seed_drift keep describing exactly what they always did."""
        categories = {c.name: c for c in Category.objects.all()}
        for row in data.EXTRA_CATEGORIES:
            category, _created = Category.objects.get_or_create(name=row["name"], defaults=row)
            self.cmd._apply_fields(category, row)
            categories[category.name] = category
        created_count = 0
        for row in data.EXTRA_RESOURCES:
            building = self.buildings.get(row["building"])
            if building is None:
                self._warn(f"resource skipped: building {row['building']!r} not found")
                continue
            fields = {
                "floor": row["floor"],
                "description": row["description"],
                "building": building,
                "latitude": building.latitude,
                "longitude": building.longitude,
            }
            resource, created = Resource.objects.get_or_create(name=row["name"], defaults=fields)
            if not created:
                self.cmd._apply_fields(resource, {k: fields[k] for k in ("floor", "description")})
            wanted = [categories[name] for name in row["categories"]]
            if set(resource.categories.all()) != set(wanted):
                resource.categories.set(wanted)
            created_count += created
        self._say(f"places: {created_count} resources created")

    # ------------------------------------------------------------------ contacts
    def _contacts(self):
        """Fill a contact only when it is entirely blank, so a contact an admin set
        (even partly) is never touched by a deploy (every deploy re-runs the seed).
        Deliberately not ``_apply_fields``, which overwrites any differing value."""
        wanted = CONTACT_FIELDS
        if all(has_field(Building, f) for f in wanted):
            filled = 0
            for name, building in self.buildings.items():
                defaults = data.BUILDING_CONTACTS.get(name, data.DEFAULT_BUILDING_CONTACT)
                filled += self._fill_contact_if_all_blank(building, defaults)
            self._say(f"building contacts: {filled} filled (all-blank contacts only)")
        else:
            self._say("building contacts: skipped (Building has no contact fields yet)")
        if all(has_field(ParkingFacility, f) for f in wanted):
            filled = 0
            for facility in ParkingFacility.objects.all():
                filled += self._fill_contact_if_all_blank(facility, data.DEFAULT_PARKING_CONTACT)
            self._say(f"parking contacts: {filled} filled (all-blank contacts only)")
        else:
            self._say("parking contacts: skipped (ParkingFacility has no contact fields yet)")

    @staticmethod
    def _fill_contact_if_all_blank(obj, defaults):
        """Write the seeded contact onto ``obj`` only when contact_name,
        contact_email and contact_phone are ALL blank. If any of the three has a
        value, leave all three alone, so a real name never ends up beside a demo
        email or phone. Returns 1 if the row was saved, else 0."""
        # Whitespace-only counts as blank: it is effectively an empty contact.
        if any(str(getattr(obj, field) or "").strip() for field in CONTACT_FIELDS):
            return 0
        for key, value in defaults.items():
            setattr(obj, key, value)
        obj.save(update_fields=list(defaults))
        return 1

    # ------------------------------------------------------------------ access
    def _access(self):
        """Load building access windows and calendar periods through Group C's
        ``resources.access_loader.load_access_schedule`` (plan T16 interface), if
        that module exists yet. Its absence is logged, not an error; any error
        raised by the loader itself propagates so ``run`` reports this step.
        The loader is create-if-absent, so re-running is a no-op and an
        admin-edited window survives."""
        try:
            loader = importlib.import_module("resources.access_loader")
        except ModuleNotFoundError as error:
            if error.name != "resources.access_loader":
                raise  # the loader exists but one of its own imports is missing
            self._say("access schedule: skipped (loader not built yet)")
            return
        result = loader.load_access_schedule(
            schedules=ACCESS_SCHEDULES,
            periods=CALENDAR_PERIODS,
            source_url=SOURCE_URL,
            retrieved_on=date.fromisoformat(SOURCE_RETRIEVED),
            facility_hours=FACILITY_HOURS,
            stdout=self.cmd.stdout,
        )
        self._say(f"access schedule: {result}")
        for entry in FACILITY_HOURS:
            if entry.get("verify"):
                self._say(f"  to verify before the demo: {entry['seed_name']}: {entry['verify']}")

    # ------------------------------------------------------------------ clubs
    def _clubs(self):
        from resources.clubs import approve_club, register_club, request_to_join

        created_count = 0
        for row in data.EXTRA_CLUBS:
            president = self.users[row["members"][0][0]]
            club = Club.objects.filter(name__iexact=row["name"]).first()
            if club is None:
                club = register_club(user=president, name=row["name"])
                created_count += 1
            if row["status"] == "approved" and club.status != Club.Status.APPROVED:
                club = approve_club(club, approved_by=None)
            self.clubs[row["name"]] = club
            if club.status == Club.Status.APPROVED:
                self._add_members(club, president, row["members"][1:])
        for name, members in data.EXISTING_CLUB_EXTRA_MEMBERS.items():
            club = self._club(name)
            if club is None or club.status != Club.Status.APPROVED:
                continue
            president = self._president_of(club)
            if president is not None:
                self._add_members(club, president, members)
        requested = 0
        for club_name, username in data.JOIN_REQUESTS:
            club = self._club(club_name)
            user = self.users.get(username)
            if club is None or user is None or club.status != Club.Status.APPROVED:
                continue
            if ClubMembership.objects.filter(user=user, club=club).exists():
                continue
            try:
                request_to_join(user=user, club=club)
                requested += 1
            except ValidationError as exc:
                self._warn(f"join request {username} -> {club_name} skipped: {exc}")
        self._say(f"clubs: {created_count} created, {requested} join requests added")

    def _president_of(self, club):
        membership = (
            ClubMembership.objects.filter(
                club=club, role__rank=1, status=ClubMembership.Status.ACTIVE
            )
            .select_related("user")
            .first()
        )
        return membership.user if membership else None

    def _add_members(self, club, actor, rows):
        from resources.clubs import add_member

        roles = {role.title: role for role in club.roles.all()}
        for username, title in rows:
            user = self.users.get(username)
            role = roles.get(title)
            if user is None or role is None:
                continue
            existing = ClubMembership.objects.filter(user=user, club=club).first()
            if existing is not None and existing.status == ClubMembership.Status.ACTIVE:
                continue
            try:
                add_member(actor=actor, club=club, user=user, role=role)
            except ValidationError as exc:
                self._warn(f"member {username} -> {club.name} skipped: {exc}")

    def _club_info(self):
        names = ("category", "description", "contact_email", "meeting_info")
        present = [n for n in names if has_field(Club, n)]
        if not present:
            self._say("club info: skipped (Club has no category/description/contact fields yet)")
            return
        originals = {row["name"]: row for row in CLUBS}
        changed = 0
        for name, info in data.CLUB_INFO.items():
            club = self._club(name)
            if club is None:
                continue
            values = dict(info)
            original = originals.get(name)
            if original is not None:
                values.setdefault("description", original["description"])
                values.setdefault("contact_email", original["contact"])
            fields = {k: v for k, v in values.items() if k in present}
            changed += bool(self.cmd._apply_fields(club, fields))
        self._say(f"club info: {changed} clubs updated ({', '.join(present)})")

    # ------------------------------------------------------------------ tips
    def _tips(self):
        typed = has_field(Tip, "tip_type")
        has_building = has_field(Tip, "building")
        has_expiry = has_field(Tip, "expires_at")
        has_status = has_field(Tip, "status")
        tip_vote = optional_model("TipVote")
        voters = [self.users[k] for k in sorted(self.users)]
        created_count = skipped = 0
        for row in data.EXTRA_TIPS:
            if not typed and row["tip_type"] != "availability":
                skipped += 1
                continue
            if "building" in row and not has_building:
                skipped += 1
                continue
            user = self.users.get(row["user"])
            resource = building = None
            if "resource" in row:
                resource = Resource.objects.filter(name=row["resource"]).first()
                if resource is None:
                    self._warn(f"tip skipped: resource {row['resource']!r} not found")
                    continue
            else:
                building = self.buildings.get(row["building"])
                if building is None:
                    self._warn(f"tip skipped: building {row['building']!r} not found")
                    continue
            lookup = {"user": user, "text": row["text"]}
            if resource is not None:
                lookup["resource"] = resource
            else:
                lookup["building"] = building
            if Tip.objects.filter(**lookup).exists():
                continue
            kwargs = dict(lookup)
            if row["availability_signal"]:
                kwargs["availability_signal"] = row["availability_signal"]
            if typed:
                kwargs["tip_type"] = row["tip_type"]
            tip = Tip(**kwargs)
            tip.save()
            created_at = self.now - timedelta(hours=row["age_hours"])
            updates = {"created_at": created_at}
            if has_expiry:
                lifetime = data.TIP_LIFETIME_HOURS.get(row["tip_type"])
                updates["expires_at"] = created_at + timedelta(hours=lifetime) if lifetime else None
            if has_status:
                updates["status"] = row["state"]
            Tip.objects.filter(pk=tip.pk).update(**updates)
            created_count += 1
            if tip_vote is not None and row["confirms"]:
                others = [v for v in voters if v.pk != user.pk]
                start = tip.pk % len(others)
                for voter in (others[start:] + others[:start])[: row["confirms"]]:
                    tip_vote.objects.get_or_create(
                        user=voter, tip=tip, defaults={"kind": "confirm"}
                    )
        self._say(f"tips: {created_count} created, {skipped} skipped (field not on Tip yet)")

    # ------------------------------------------------------------------ favourites
    def _favorites(self):
        """Saved places for the demo accounts, so Saved and the favourites analytics are not empty.

        A person who unsaves one is not given it back until the row is gone: ``get_or_create``
        recreates a deleted row on the next seed, like any other seed row."""
        models = {
            Favorite.TargetType.BUILDING: Building,
            Favorite.TargetType.RESOURCE: Resource,
            Favorite.TargetType.PARKING: ParkingFacility,
        }
        created_count = 0
        for username, saved in data.FAVORITES.items():
            user = self.users.get(username)
            if user is None:
                self._warn(f"favourites skipped: user {username!r} not found")
                continue
            for target_type, name in saved:
                target = models[target_type].objects.filter(name=name).first()
                if target is None:
                    self._warn(f"favourite skipped: {target_type} {name!r} not found")
                    continue
                _row, created = Favorite.objects.get_or_create(
                    user=user, target_type=target_type, target_id=target.pk
                )
                created_count += created
        self._say(f"favourites: {created_count} created")

    # ------------------------------------------------------------------ reports
    def _reports(self):
        valid = {value for value, _label in Report.TargetType.choices}
        models = {"building": Building, "resource": Resource, "parking": ParkingFacility}
        created_count = 0
        unsupported = set()
        for row in data.EXTRA_REPORTS:
            target_type = row["target_type"]
            if target_type not in valid:
                unsupported.add(target_type)
                continue
            if target_type == "tip":
                target = Tip.objects.filter(text=row["target"]).first()
            else:
                target = models[target_type].objects.filter(name=row["target"]).first()
            if target is None:
                self._warn(f"report skipped: {target_type} {row['target']!r} not found")
                continue
            exists = Report.objects.filter(
                target_type=target_type, target_id=target.pk, description=row["description"]
            ).exists()
            if exists:
                continue
            report = Report(
                user=self.users[row["user"]],
                target_type=target_type,
                target_id=target.pk,
                description=row["description"],
            )
            report.save()
            Report.objects.filter(pk=report.pk).update(
                status=row["status"], created_at=self.now - timedelta(hours=row["age_hours"])
            )
            created_count += 1
        note = ""
        if unsupported:
            note = (
                f", rows for target types Report does not have yet skipped: {sorted(unsupported)}"
            )
        self._say(f"reports: {created_count} created{note}")

    # ------------------------------------------------------------------ events
    def _event_times(self, row):
        if "start_offset_hours" in row:
            base = self.now.replace(minute=0, second=0, microsecond=0)
            start = base + timedelta(hours=row["start_offset_hours"])
        else:
            hour = row.get("start_hour", 12.0)
            start = self.anchor + timedelta(days=row["start_offset_days"])
            start = start.replace(hour=int(hour), minute=round((hour % 1) * 60))
        return start, start + timedelta(hours=row["duration_hours"])

    def _events(self):
        resource_fk = has_field(Event, "resource")
        created_count = 0
        for row in data.EXTRA_EVENTS + data.EXTRA_SESSIONS + data.REPEAT_EVENTS:
            club = None
            if row["club"]:
                club = self._club(row["club"])
                if club is None:
                    self._warn(f"event skipped: club {row['club']!r} not found")
                    continue
            building = self.buildings.get(row["building"]) if row.get("building") else None
            location = row.get("location_detail", "")
            resource = None
            if row.get("resource"):
                resource = (
                    Resource.objects.filter(name=row["resource"]).select_related("building").first()
                )
                if resource is None:
                    self._warn(f"event skipped: resource {row['resource']!r} not found")
                    continue
                building = resource.building
                if not resource_fk:
                    location = resource.name
            start, end = self._event_times(row)
            fields = {
                "description": row.get("description", ""),
                "event_type": row.get("event_type", Event.EventType.OTHER),
                "building": building,
                "location_detail": location,
                "start_time": start,
                "end_time": end,
                "capacity": row.get("capacity"),
                "waitlist_cap": row.get("waitlist_cap", 0),
                "members_only": row.get("members_only", False),
                "status": row.get("status", Event.Status.ACTIVE),
                "created_by": self.users.get(row["created_by"]),
            }
            if resource is not None and resource_fk:
                fields["resource"] = resource
            for extra in ("meeting_mode", "visibility", "course_tag", "external_link"):
                if extra in row and has_field(Event, extra):
                    fields[extra] = row[extra]
            event = Event.objects.filter(club=club, title=row["title"]).first()
            if event is None:
                Event.objects.create(club=club, title=row["title"], **fields)
                created_count += 1
            else:
                # Times re-anchor to today so the demo stays current; status is left to
                # whoever last changed it (an admin may have cancelled a demo event).
                fields.pop("status")
                self.cmd._apply_fields(event, fields)
        self._say(f"events: {created_count} created")

    def _registrations(self):
        created_count = skipped = 0
        for row in data.EXTRA_REGISTRATIONS:
            user = self.users.get(row["user"])
            if row["club"]:
                event = Event.objects.filter(club__name=row["club"], title=row["title"]).first()
            else:
                event = Event.objects.filter(club__isnull=True, title=row["title"]).first()
            if user is None or event is None:
                skipped += 1
                continue
            if EventRegistration.objects.filter(user=user, event=event).exists():
                continue
            try:
                register_for_event(user=user, event=event)
                created_count += 1
            except ValidationError:
                skipped += 1
        self._say(f"event registrations: {created_count} created, {skipped} skipped")

    def _screenings(self):
        screening = optional_model("Screening")
        if screening is None:
            self._say("screenings: skipped (Screening model not built yet)")
            return
        theater = Resource.objects.filter(name="Student Union Theater").first()
        if theater is None:
            self._warn("screenings skipped: Student Union Theater resource not found")
            return
        optional = ("rating", "runtime_minutes", "synopsis")
        slots = data.SCREENING_HOURS
        created_count = 0
        for day in range(data.SCREENING_DAYS):
            for slot, hour in enumerate(slots):
                film = data.FILMS[(day * len(slots) + slot) % len(data.FILMS)]
                start = (self.anchor + timedelta(days=day)).replace(
                    hour=int(hour), minute=round((hour % 1) * 60)
                )
                defaults = {k: film[k] for k in optional if has_field(screening, k)}
                _row, created = screening.objects.get_or_create(
                    resource=theater, title=film["title"], start_time=start, defaults=defaults
                )
                created_count += created
        self._say(f"screenings: {created_count} created")

    # ------------------------------------------------------------------ notifications
    def _quiet_system_notifications(self):
        """add_member and friends notify the person added. Seeding dozens of memberships
        would leave test-0001 with a hundred unread items, so push the ones created during
        this run into the past. Seeded-by-hand notifications are created afterwards."""
        past = self.started - timedelta(days=2)
        Notification.objects.filter(created_at__gte=self.started).update(created_at=past)

    def _notifications(self):
        created_count = 0
        for row in data.EXTRA_NOTIFICATIONS:
            user = self.users.get(row["user"])
            if user is None:
                continue
            note, created = Notification.objects.get_or_create(
                user=user, type=row["type"], message=row["message"]
            )
            if created:
                Notification.objects.filter(pk=note.pk).update(
                    created_at=self.now - timedelta(hours=row["hours_ago"])
                )
                created_count += 1
        unread = set(data.UNREAD_DEMO_USERNAMES)
        for username, user in self.users.items():
            if username in unread:
                # seed_demo's own _seed_notification_state has just reset these accounts to
                # "now" (a clean bell, by design), so put back the small unread badge the
                # demo shows. This is the one deliberate per-run write.
                NotificationState.objects.update_or_create(
                    user=user,
                    defaults={"notifications_seen_at": self.now - timedelta(minutes=90)},
                )
            else:
                # Created once: updating would reset every user's unread badge on each deploy.
                NotificationState.objects.get_or_create(
                    user=user, defaults={"notifications_seen_at": self.now}
                )
        self._say(f"notifications: {created_count} created")
