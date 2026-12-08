"""Core data models for campus places and clubs: buildings, resources,
categories, parking, reports, and club registration.


`Category` groups resources by type (rest, food, parking, quiet study, ...).
`Resource` is a single physical spot on campus. A resource can belong to more
than one category, so `Resource.categories` is a ManyToManyField from the first
migration on purpose: Phase 2 seeding and the Phase 3 "Near Me" ranking tiers
both assume a resource can sit in several categories at once, and changing this
later would mean re-seeding every resource.

`Building` and `ParkingFacility` are Phase 2 additions. A `Resource` may
optionally sit inside a `Building` (see `Resource.building`) — most do not,
and that is by design, not a gap.

`Tip`, `Favorite`, and `Notification` are Phase 5 additions.
- `Tip` lets a signed-in student report the current availability of a resource.
- `Favorite` lets a student bookmark any building, resource, or parking facility.
- `Notification` is a rolling in-app message list for a user (no read state,
  no expiry — the plan's Phase 5 Task 8 spec).
"""

from datetime import datetime, timedelta

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeOperators
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.migrations.recorder import MigrationRecorder
from django.db.models import Q, Subquery
from django.db.models.functions import Greatest, Least, Lower
from django.utils import timezone


class Category(models.Model):
    """A resource type shown as a filter and a map icon group.

    Uniqueness is enforced case-insensitively (the ``Lower("name")`` constraint)
    so "Food" and "food" cannot both exist — the category name is the canonical
    key for Phase 2 seed data and filter chips. ``unique=True`` is kept as well:
    it is a cheap exact-match index and a clearer error for the common
    exact-duplicate case.

    ``icon_key`` and ``rank_tier`` are Phase 2 additions consumed by later
    phases (Group B's map icons, the Phase 4 "Near Me" ranking formula). Both
    are blank/nullable here rather than required: the model must allow a
    category to exist before every seeded row has been assigned a tier and an
    icon — Phase 2's acceptance criteria check that the *seeded* categories
    carry both, not that the schema forbids a category without them.
    """

    name = models.CharField(max_length=100, unique=True)

    # Short string naming a Leaflet marker / icon asset, e.g. "bench",
    # "vending". Group B (Phase 3) owns the actual icon set; this just stores
    # the key that selects one.
    icon_key = models.CharField(max_length=50, blank=True)

    # Priority tier used by the Phase 4 "Near Me" ranking formula
    # (`score = (4 - rank_tier) * 10 - ...`): lower is higher priority. Not
    # restricted to a fixed range in the schema — the ranking formula and the
    # seed data (Phase 2 Task 7) are what currently define tiers 1-3, and nothing
    # here should stop a later tier being added without a migration.
    rank_tier = models.IntegerField(null=True, blank=True)

    class Meta:
        verbose_name_plural = "categories"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(Lower("name"), name="category_name_ci_unique"),
        ]

    def __str__(self) -> str:
        return self.name


CONTACT_EMAIL_UNSAFE = "Enter a plain email address: no spaces, no ?, &, # or %, and exactly one @."


def contact_email_problem(value: str) -> str | None:
    """Why ``value`` is unsafe to put after ``mailto:``, or None when fine.

    Django's EmailValidator accepts characters such as ``?`` and ``=``, which
    would let a stored address smuggle a second query string (a bcc header)
    into the report mailto: link. Checked in clean() rather than as a field
    validator so it needs no migration. Blank is fine.
    """
    if not value:
        return None
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in value):
        return CONTACT_EMAIL_UNSAFE
    if any(ch in value for ch in "?&#%") or value.count("@") != 1:
        return CONTACT_EMAIL_UNSAFE
    return None


# Longest recruiting note on a club, and the one scheme a club website may use. A "javascript:" or
# "data:" link in an href would run on the club page, so only https is accepted (checked in
# Club.clean and in the Manage form, which share this function).
RECRUITING_NOTE_MAX = 120
CLUB_WEBSITE_NOT_HTTPS = "Start the website with https:// (for example https://example.org)."


def club_website_problem(value: str) -> str | None:
    """Why ``value`` may not be a club website link, or None when fine. Blank is fine."""
    if not value:
        return None
    from urllib.parse import urlsplit

    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in value):
        return CLUB_WEBSITE_NOT_HTTPS
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname:
        return CLUB_WEBSITE_NOT_HTTPS
    return None


# Longest facility_hours_note, checked in Building.clean (a TextField has no length limit).
FACILITY_HOURS_NOTE_MAX = 500


class Building(models.Model):
    """A physical campus building that can contain resources.

    ``arcgis_objectid``, ``cafm_num`` and ``last_synced_at`` are external
    identifiers/metadata for the campus map and facilities-management systems
    this data is hand-curated from (see the plan's decisions log: the ArcGIS
    endpoints themselves are not scraped automatically). They are optional
    because a hand-entered building will not always have them at creation
    time.
    """

    name = models.CharField(max_length=200)
    campus_number = models.CharField(max_length=20)

    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )

    # Free text, e.g. "academic", "administrative", "athletics" — deliberately
    # not a choices field: the range of building types across campus is wide
    # and open-ended, unlike ParkingFacility.facility_type below.
    building_type = models.CharField(max_length=100)

    # Free-form, e.g. "M-F 7am-11pm" — matches Resource.hours below.
    hours = models.TextField(blank=True)

    # Structured open/close times, used by the Phase 4 ranking's closed-hours
    # penalty. Optional per the plan: many buildings' hours vary too much
    # (holidays, event bookings) to reduce to one daily open/close pair, and a
    # blank pair simply skips the penalty rather than being treated as "always
    # closed".
    typical_open_time = models.TimeField(null=True, blank=True)
    typical_close_time = models.TimeField(null=True, blank=True)

    description = models.TextField(blank=True)
    photo = models.ImageField(upload_to="building_photos/", blank=True)

    arcgis_objectid = models.IntegerField(null=True, blank=True)
    cafm_num = models.CharField(max_length=50, blank=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)

    # Where this building's BuildingAccessWindow rows came from (Phase 13).
    # "not_published" is an explicit statement that the access page lists no
    # schedule for this building; "unknown" is the default for a building
    # nobody has looked up yet. Neither is a closed building: access_now
    # reports an unknown level rather than inventing "restricted".
    class AccessScheduleStatus(models.TextChoices):
        UNKNOWN = "unknown", "Unknown"
        PUBLISHED = "published", "Published on the access page"
        OWN_PAGE = "own_page", "Published on the facility's own page"
        NOT_PUBLISHED = "not_published", "Access schedule not published"

    access_schedule_status = models.CharField(
        max_length=20, choices=AccessScheduleStatus.choices, default=AccessScheduleStatus.UNKNOWN
    )
    access_source_url = models.URLField(blank=True)
    access_retrieved_on = models.DateField(null=True, blank=True)

    # What the facility itself publishes about when it is open, as the facility words it
    # (for example "Mon-Thu 7 AM-2 AM; Fri 7 AM-9 PM"). Text only, kept apart from door
    # access: it is never turned into BuildingAccessWindow rows or structured times, and it
    # is not in any public JSON or page yet. The source is access_source_url (the facility's
    # own page when access_schedule_status is own_page). `hours` above is the older free
    # text that the pages and map payload already show.
    facility_hours_note = models.TextField(null=True, blank=True)

    # Who an admin forwards a problem report to (Phase 11 task 9). Never shown
    # to students and never in any public JSON. The app sends no email; the
    # admin report queue only builds a mailto: link from contact_email.
    contact_name = models.CharField(max_length=200, blank=True)
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=30, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def clean(self):
        super().clean()
        problem = contact_email_problem(self.contact_email)
        if problem:
            raise ValidationError({"contact_email": problem})
        if self.facility_hours_note and len(self.facility_hours_note) > FACILITY_HOURS_NOTE_MAX:
            raise ValidationError(
                {
                    "facility_hours_note": (
                        f"Keep this to {FACILITY_HOURS_NOTE_MAX} characters or fewer "
                        f"(it is {len(self.facility_hours_note)})."
                    )
                }
            )


class Resource(models.Model):
    """A single campus resource at a fixed location.

    Coordinates use ``DecimalField`` rather than ``FloatField`` so stored values
    are exact (no binary-float drift) and compare predictably. six decimal
    places is roughly 0.11 m of precision, far finer than campus navigation
    needs.

    ``building`` is nullable **on purpose** and must stay that way: null means
    the resource stands alone (an outdoor bench, a standalone lot) and keeps
    its own map pin and its own section in search results, rather than being
    an error state or something that needs a fake parent building invented for
    it. ``on_delete=SET_NULL`` means deleting a building demotes its resources
    to standalone rather than deleting them.
    """

    name = models.CharField(max_length=200)

    # ManyToMany from day one — see module docstring. blank=True so partially
    # entered resources and staged seed data are allowed; downstream code
    # (Phase 3 ranking) treats an uncategorised resource as "other" tier.
    categories = models.ManyToManyField(Category, related_name="resources", blank=True)

    # Nullable — see the class docstring. related_name="resources" mirrors
    # Category.resources above; the two do not collide because they are
    # reverse accessors on two different models (Building vs Category).
    building = models.ForeignKey(
        Building,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resources",
    )

    # Structured open/close times for the Phase 4 ranking's closed-hours
    # penalty — see Building.typical_open_time/typical_close_time above for
    # why these are optional rather than required.
    typical_open_time = models.TimeField(null=True, blank=True)
    typical_close_time = models.TimeField(null=True, blank=True)

    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )

    # Free-form because campus floors are not all numbers: "G", "M", "2", "LL".
    floor = models.CharField(max_length=10, blank=True)

    hours = models.TextField(blank=True)
    description = models.TextField(blank=True)

    # Optional; ImageField pulls in Pillow. Stored under MEDIA_ROOT.
    photo = models.ImageField(upload_to="resource_photos/", blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class ParkingFacility(models.Model):
    """A parking deck or surface lot.

    ``total_spaces`` is nullable **on purpose** and must stay that way: the
    plan's decisions log records that exact space counts are not published for
    every facility, so null means "availability is not tracked" and views
    should show that in plain language rather than fabricating a number —
    it is not a placeholder for a default of 0 or any other count.
    ``occupied_spaces`` defaults to 0 and is only meaningful once Phase 8's
    occupancy simulation starts stepping it for tracked facilities.
    """

    class FacilityType(models.TextChoices):
        DECK = "deck", "Deck"
        LOT = "lot", "Lot"

    name = models.CharField(max_length=200)
    facility_type = models.CharField(max_length=10, choices=FacilityType.choices)

    # Free text (e.g. "Faculty/Staff", "Visitor, Resident") — permit
    # combinations vary per facility and are not a fixed enum like
    # facility_type above.
    permit_type = models.CharField(max_length=200, blank=True)

    total_spaces = models.PositiveIntegerField(null=True, blank=True)
    occupied_spaces = models.PositiveIntegerField(default=0)

    rate_details = models.TextField(blank=True)

    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )

    arcgis_objectid = models.IntegerField(null=True, blank=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)

    # Who an admin forwards a problem report to (Phase 11 task 9). Never shown
    # to students and never in any public JSON. The app sends no email; the
    # admin report queue only builds a mailto: link from contact_email.
    contact_name = models.CharField(max_length=200, blank=True)
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=30, blank=True)

    class Meta:
        verbose_name_plural = "parking facilities"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def clean(self):
        super().clean()
        problem = contact_email_problem(self.contact_email)
        if problem:
            raise ValidationError({"contact_email": problem})


# Its recorded apply time is when public titles were deployed here.
_PUBLIC_REPORTS_MIGRATION = "0041_reports_public_from_marker"


class ReportQuerySet(models.QuerySet):
    def shown_to(self, viewer):
        """The reports whose title and counts ``viewer`` (None or anonymous is fine) may be shown.
        Every student-facing surface goes through this.

        Staff see all. Others see reports filed from ``REPORTS_PUBLIC_FROM`` on, plus their own:
        earlier ones were written for staff only.
        """
        if viewer is not None and viewer.is_staff:
            return self
        public_from = settings.REPORTS_PUBLIC_FROM
        if public_from is None:
            # A subquery, so it costs no extra query. With no record it matches nothing.
            public_from = Subquery(
                MigrationRecorder.Migration.objects.filter(
                    app="resources", name=_PUBLIC_REPORTS_MIGRATION
                ).values("applied")[:1]
            )
        shown = Q(created_at__gte=public_from)
        if viewer is not None and viewer.is_authenticated:
            shown |= Q(user=viewer)
        return self.filter(shown)

    def visible_for(self, target_type, target_id, *, viewer=None, now=None):
        """The reports on one building, resource or parking facility that students may be shown:
        open, in progress, or fixed within ``REPORT_FIXED_VISIBLE_DAYS``. Reports on that target
        itself only (a building's does not include its resources'), as far as ``shown_to(viewer)``
        allows. Raises ``ValueError`` for any
        other target type, so reports about club announcements never reach a student list."""
        if target_type not in Report.PLACE_TYPES:
            raise ValueError(f"{target_type!r} is not a place that reports are listed for.")
        now = now or timezone.now()
        fixed_since = now - timedelta(days=settings.REPORT_FIXED_VISIBLE_DAYS)
        return self.shown_to(viewer).filter(
            Q(status__in=[Report.Status.OPEN, Report.Status.IN_PROGRESS])
            | Q(status=Report.Status.RESOLVED, fixed_at__gte=fixed_since),
            target_type=target_type,
            target_id=target_id,
        )

    def possible_duplicates(self, target_type, target_id, issue_type, *, viewer=None, now=None):
        """The ``visible_for`` reports with the same issue type. None when the issue type is
        blank: two reports of unknown type are not known to be about the same thing."""
        if not issue_type:
            return self.none()
        reports = self.visible_for(target_type, target_id, viewer=viewer, now=now)
        return reports.filter(issue_type=issue_type)


class Report(models.Model):
    """A student's report that campus information needs correction.

    Reports intentionally use a target type plus ID instead of three optional
    foreign keys. This keeps one administrative queue for buildings, resources,
    and parking facilities, while preserving every conflicting report as its
    own record.

    ``user`` is SET_NULL (FINDING-1): deleting a student clears the reporter
    but leaves the report in the queue. Open campus-info corrections must not
    vanish because the submitter's account was removed. New submissions still
    attach a user; null only happens after that user is deleted.

    Change ``status`` only through ``reports.change_status``, which keeps ``status_changed_at``,
    ``fixed_at``, ``reopened_count`` and ``resolved_by`` in step with it.
    """

    class IssueType(models.TextChoices):
        CLOSED_OR_BROKEN = "closed_or_broken", "Closed or broken"
        WRONG_INFORMATION = "wrong_information", "Wrong information"
        SAFETY_OR_ACCESS = "safety_or_access", "Safety or access"

    class TargetType(models.TextChoices):
        BUILDING = "building", "Building"
        RESOURCE = "resource", "Resource"
        PARKING = "parking", "Parking facility"
        ANNOUNCEMENT = "announcement", "Club announcement"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        IN_PROGRESS = "in_progress", "In progress"
        RESOLVED = "resolved", "Resolved"
        DISMISSED = "dismissed", "Dismissed"

    PLACE_TYPES = (TargetType.BUILDING, TargetType.RESOURCE, TargetType.PARKING)
    TITLE_MAX = 80
    # What students read; staff see the Status labels.
    STUDENT_STATUS_LABELS = {
        Status.OPEN: "Reported",
        Status.IN_PROGRESS: "In progress",
        Status.RESOLVED: "Fixed",
        Status.DISMISSED: "Closed",
    }

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="submitted_reports",
    )
    target_type = models.CharField(max_length=20, choices=TargetType.choices)
    target_id = models.PositiveBigIntegerField()
    # The short summary shown in lists. save() fills it in when a report arrives without one.
    title = models.CharField(max_length=TITLE_MAX)
    issue_type = models.CharField(max_length=20, choices=IssueType.choices, blank=True)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    status_note = models.CharField(max_length=200, blank=True)  # shown to students
    status_changed_at = models.DateTimeField(null=True, blank=True)
    fixed_at = models.DateTimeField(null=True, blank=True)
    reopened_count = models.PositiveSmallIntegerField(default=0)
    previous_report = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="followups"
    )
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resolved_reports",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    objects = ReportQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["target_type", "target_id"])]
        constraints = [
            models.CheckConstraint(condition=~Q(title=""), name="report_title_not_blank")
        ]

    def __str__(self) -> str:
        return f"{self.get_target_type_display()} report #{self.target_id} ({self.status})"

    @property
    def student_status(self) -> str:
        return self.STUDENT_STATUS_LABELS[self.status]

    def voice_count(self) -> int:
        """How many students have this report, its author included."""
        return self.voices.count()

    def clean(self):
        # Mirrors save()'s check so Django admin's "Add" form surfaces the
        # cap as a normal validation error (full_clean runs before save())
        # instead of an unhandled SubmissionLimitExceeded escaping save().
        super().clean()
        if self._state.adding and self.user_id:
            from resources.rate_limit import assert_can_submit

            assert_can_submit(self.user)

    def save(self, *args, **kwargs):
        # New submissions share the 25-per-7-days cap with tips and club
        # registrations (Phase 5 Task 7). Updates (status changes in admin)
        # do not consume a slot. Also enforced in clean() (see above) so the
        # admin's "Add" form rejects this before save() is ever called.
        adding = self._state.adding
        if adding and self.user_id:
            from resources.rate_limit import assert_can_submit

            assert_can_submit(self.user)
        if adding and not self.title.strip():
            from resources.reports import default_title

            self.title = default_title(self.target_type, self.target_id, self.issue_type)
        with transaction.atomic():
            super().save(*args, **kwargs)
            if adding and self.user_id:
                ReportVoice.objects.get_or_create(report=self, user_id=self.user_id)


class ReportVoice(models.Model):
    """One student standing behind a report. The author is the first."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="report_voices"
    )
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="voices")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "report"], name="reportvoice_user_report_unique"
            )
        ]

    def __str__(self) -> str:
        return f"{self.user} on report {self.report_id}"


class ClubQuerySet(models.QuerySet):
    def visible(self):
        """Clubs students can see: approved only. Pending and rejected stay hidden."""
        return self.filter(status=Club.Status.APPROVED)


class Club(models.Model):
    """A student organization. Invisible until a site admin approves it.

    Uniqueness on ``name`` is case-insensitive (same ``Lower("name")`` pattern
    as Category) so "Chess Club" and "chess club" cannot both exist, in any
    status. ``submitted_by`` is who filed the registration — needed to assign
    the rank-1 president on approval. ``approved_by`` is the admin who
    approved; rejection stores ``rejection_reason`` and keeps the club hidden.
    ``awaiting_president_confirmation`` and ``nominated_president`` flag
    automatic succession after a president leaves without transferring.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    class Category(models.TextChoices):
        """The interest a club is browsed under (Phase 18 task 1). A club that
        fits none, or predates the field, is ``other``."""

        ACADEMIC = "academic", "Academic"
        ARTS = "arts", "Arts"
        CULTURAL = "cultural", "Cultural"
        FAITH = "faith", "Faith"
        GAMING = "gaming", "Gaming"
        OUTDOORS = "outdoors", "Outdoors"
        PROFESSIONAL = "professional", "Professional"
        SERVICE = "service", "Service"
        SOCIAL = "social", "Social"
        SPORTS = "sports", "Sports"
        OTHER = "other", "Other"

    name = models.CharField(max_length=200)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER)
    description = models.TextField(blank=True)
    contact_email = models.EmailField(blank=True)
    meeting_info = models.CharField(max_length=200, blank=True)
    website = models.URLField(max_length=200, blank=True)
    recruiting = models.BooleanField(default=False)
    recruiting_note = models.CharField(max_length=RECRUITING_NOTE_MAX, blank=True)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="submitted_clubs",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_clubs",
    )
    rejection_reason = models.TextField(blank=True)
    awaiting_president_confirmation = models.BooleanField(default=False)
    nominated_president = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="nominated_clubs",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    objects = ClubQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(Lower("name"), name="club_name_ci_unique"),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def is_visible(self) -> bool:
        return self.status == self.Status.APPROVED

    def clean(self):
        # Mirrors save()'s check so Django admin's "Add" form surfaces the
        # cap as a normal validation error instead of an unhandled
        # SubmissionLimitExceeded escaping save().
        super().clean()
        # Club contacts are typed in by club leaders and may end up in mailto:
        # links, so they get the same check as building contacts.
        problem = contact_email_problem(self.contact_email)
        if problem:
            raise ValidationError({"contact_email": problem})
        problem = club_website_problem(self.website)
        if problem:
            raise ValidationError({"website": problem})
        if self._state.adding and self.submitted_by_id:
            from resources.rate_limit import assert_can_submit

            assert_can_submit(self.submitted_by)

    def save(self, *args, **kwargs):
        if self._state.adding and self.submitted_by_id:
            from resources.rate_limit import assert_can_submit

            assert_can_submit(self.submitted_by)
        super().save(*args, **kwargs)


class ClubRole(models.Model):
    """A ranked role on one club. Titles come from a fixed seeded set.

    Rank 1 is president, 2 vice president, 3 officer, 4 treasurer; higher
    numbers are plain members. Clubs do not invent their own titles.
    """

    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name="roles")
    title = models.CharField(max_length=100)
    rank = models.PositiveSmallIntegerField()
    can_post_events = models.BooleanField(default=False)
    can_post_announcements = models.BooleanField(default=False)
    can_edit_club_info = models.BooleanField(default=False)
    can_manage_members = models.BooleanField(default=False)
    can_approve_members = models.BooleanField(default=False)

    class Meta:
        ordering = ["club", "rank"]
        constraints = [
            models.UniqueConstraint(fields=["club", "rank"], name="clubrole_club_rank_unique"),
            models.UniqueConstraint(fields=["club", "title"], name="clubrole_club_title_unique"),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.club.name})"


class ClubMembership(models.Model):
    """A user's relationship to a club. One row per user per club.

    ``role`` is nullable so a join request can exist before a role is assigned.
    Status is requested / active / removed. One user may belong to many clubs.
    """

    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        ACTIVE = "active", "Active"
        REMOVED = "removed", "Removed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="club_memberships",
    )
    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name="memberships")
    role = models.ForeignKey(
        ClubRole,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="memberships",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED)

    class Meta:
        ordering = ["club", "user"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "club"], name="clubmembership_user_club_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user} @ {self.club} ({self.status})"


class ClubInvite(models.Model):
    """An officer's invitation for one student to join a club (task: club invites).

    Pending until the student answers or an officer cancels it; a pending invite older than
    ``club_invites.INVITE_DAYS`` counts as expired without any row changing (see
    ``is_expired``), and is closed as cancelled the next time someone invites that student. At most
    one pending invite per student per club (the partial unique constraint); answered and cancelled
    rows stay as history. Accepting makes the membership through ``clubs.add_member``.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        CANCELLED = "cancelled", "Cancelled"

    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name="invites")
    invited_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="club_invites"
    )
    # SET_NULL: the history survives an officer's account going away.
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
        related_name="club_invites_sent",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["club", "invited_user"],
                condition=models.Q(status="pending"),
                name="clubinvite_one_pending_per_user_club",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.invited_user} invited to {self.club} ({self.status})"


class ClubAnnouncement(models.Model):
    """One-way officer post to a club. Group chat is deferred (Phase 17).

    ``audience=members`` is visible only to active members; ``public`` is
    visible to anyone on the club page. Pinned rows sort above newer
    unpinned ones. Creating a row counts toward the shared submission cap.
    """

    class Audience(models.TextChoices):
        MEMBERS = "members", "Members"
        PUBLIC = "public", "Public"

    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name="announcements")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="club_announcements",
    )
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    pinned = models.BooleanField(default=False)
    audience = models.CharField(max_length=20, choices=Audience.choices, default=Audience.MEMBERS)
    created_at = models.DateTimeField(auto_now_add=True)
    # Set when an officer changes the title or text after posting; shown as "edited".
    edited_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-pinned", "-created_at"]

    def __str__(self) -> str:
        return f"{self.title} ({self.club.name})"

    def clean(self):
        super().clean()
        if self._state.adding and self.author_id:
            from resources.rate_limit import assert_can_submit

            assert_can_submit(self.author)

    def save(self, *args, **kwargs):
        if self._state.adding and self.author_id:
            from resources.rate_limit import assert_can_submit

            assert_can_submit(self.author)
        super().save(*args, **kwargs)


class Friendship(models.Model):
    """A pair of students. One row per pair, either direction.

    Status is pending / accepted / declined. Accepted is mutual: either
    person is a friend of the other. The unique constraint on
    Least/Greatest(requester, addressee) stops ``(A, B)`` and ``(B, A)``
    from both existing. Group A reads this through ``are_friends`` and
    ``friend_ids_of`` in ``resources.friends``.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"

    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="friendships_sent",
    )
    addressee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="friendships_received",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                Least("requester", "addressee"),
                Greatest("requester", "addressee"),
                name="friendship_pair_unique",
            ),
            models.CheckConstraint(
                condition=~models.Q(requester=models.F("addressee")),
                name="friendship_not_self",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.requester} → {self.addressee} ({self.status})"


class StudentProfile(models.Model):
    """Extra, UNCC-specific fields attached to a User account.

    Only ever populated with fictional test data — see the plan's decision
    that real student ID verification is out of scope. student_id values
    here are fabricated to match the "test-000N" usernames, never real
    student data.
    """

    user = models.OneToOneField("auth.User", on_delete=models.CASCADE, related_name="profile")
    student_id = models.CharField(max_length=20, unique=True)

    def __str__(self) -> str:
        return f"{self.user.username} ({self.student_id})"


# Longest profile bio, shown on the profile card (enforced by the model and its form).
PROFILE_BIO_MAX = 160


class ProfileDetails(models.Model):
    """A student's optional intro and initials-avatar color (Phase 19f).

    Its own model keyed by user, like ``NotificationState`` and for the same reason:
    ``StudentProfile.student_id`` is required and unique and only exists for the seeded test
    accounts, so a row cannot be created on demand for an arbitrary user (a staff account, or one
    that signed up itself). The row is created lazily, when the user first saves an intro or color;
    no row reads as "no intro, default color". ``avatar_color`` is the name of a color token
    (``--accent``, ``--quiet``...), never a free color, so dark mode and contrast follow the theme.
    There is no photo.
    """

    class AvatarColor(models.TextChoices):
        ACCENT = "accent", "Campus green"
        QUIET = "quiet", "Blue"
        FOOD = "food", "Amber"
        PARK = "park", "Gray"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile_details"
    )
    bio = models.CharField(max_length=PROFILE_BIO_MAX, blank=True)
    avatar_color = models.CharField(
        max_length=10, choices=AvatarColor.choices, default=AvatarColor.ACCENT
    )
    # Phase 19h. The number shown as "Campus Compass ID" on the profile; handed out in order
    # starting at CAMPUS_ID_START by ``accounts.next_campus_id``. Null only for the instant between
    # a row being built and its number being allocated.
    campus_id = models.PositiveIntegerField(unique=True, null=True, blank=True, editable=False)
    middle_name = models.CharField(max_length=60, blank=True)
    # Kept for a future email-verification phase (master plan section 7). Nothing is gated on it.
    email_verified = models.BooleanField(default=False)
    # The secret in the student's calendar-subscription address (/cal/<token>.ics). Calendar apps
    # cannot sign in, so knowing the address is the only credential; it is made on first use and
    # replaced by "Make a new link", which stops the old address working. Null until first use.
    calendar_token = models.CharField(
        max_length=64, unique=True, null=True, blank=True, editable=False
    )

    def __str__(self) -> str:
        return f"{self.user.username} — profile details"


# First Campus Compass ID handed out (Phase 19h).
CAMPUS_ID_START = 100001


class CampusIdCounter(models.Model):
    """One row holding the next Campus Compass ID to hand out (Phase 19h).

    Sign-up locks this row with ``select_for_update`` inside its transaction, so concurrent
    sign-ups queue up and each reads a different value; ``ProfileDetails.campus_id`` being unique
    is the final guard. A counter row rather than ``max(campus_id) + 1`` because two transactions
    can read the same maximum.
    """

    next_value = models.PositiveIntegerField(default=CAMPUS_ID_START)

    def __str__(self) -> str:
        return f"next Campus Compass ID: {self.next_value}"


class NotificationState(models.Model):
    """One user's notification-bell read state (feature/notification-badge).

    Deliberately its own model, not a field on ``StudentProfile``:
    ``StudentProfile.student_id`` is required and unique, fabricated only
    for seeded test accounts, so a row can't be created on demand for an
    arbitrary user (a staff account made with ``createsuperuser``, say).
    ``notifications_seen_at`` has no row at all, not every user — read it
    as "never visited the bell page" (same as every notification counting
    as unread), and create the row lazily, only when the bell page is
    actually opened (see ``student_views.notifications_view``).
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_state"
    )
    notifications_seen_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"{self.user.username} — notifications seen at {self.notifications_seen_at}"


# ---------------------------------------------------------------------------
# Phase 5 models
# ---------------------------------------------------------------------------


# Tip.clean()/save() message constants (Phase 10). Defined here, not in
# tips.py, so resources.tips can import them (it already imports Tip from
# here) without models.py importing back from tips.py, which would be
# circular.
TIP_REQUIRES_RESOURCE_OR_BUILDING = "A tip must be about a resource, a building, or both."
TIP_AVAILABILITY_SIGNAL_REQUIRED = "An availability tip needs an availability signal."


class TipQuerySet(models.QuerySet):
    def not_expired(self, *, now=None):
        now = now or timezone.now()
        return self.filter(models.Q(expires_at__isnull=True) | models.Q(expires_at__gt=now))

    def active(self, *, now=None):
        """Status active *and* not expired — "active views" per the plan.
        Always recomputed from ``expires_at`` vs. "now"; ``status`` is never
        flipped to ``"expired"`` by any code in this phase (see ``Tip``'s
        and ``resources/tips.py``'s docstrings) — there is deliberately no
        job that does that.
        """
        return self.filter(status=Tip.Status.ACTIVE).not_expired(now=now)


class Tip(models.Model):
    """A student's report about a resource, a building, or both (Phase 10
    overhaul — previously resources only, availability only).

    A tip now has a ``tip_type``: an availability signal, an issue report, a
    heads-up, a recommendation, or an accessibility note. Only an
    ``availability`` tip requires ``availability_signal``; every tip type
    requires at least one of ``resource``/``building``. Both invariants are
    enforced twice, in ``Meta.constraints`` (so no path, including the ORM
    or the admin shell, can ever write an invalid row) and in ``clean()``/
    ``save()`` (so a form shows a normal validation error instead of an
    ``IntegrityError`` traceback) — see ``resources/tips.py``'s module
    docstring for why a tip's business rules live there, not here.

    A tip expires on its own: ``expires_at`` is compared against "now" at
    read time (``Tip.objects.active()``), never flipped by a scheduled job.
    ``status="expired"`` exists in the choices for schema completeness but
    nothing in this phase's code ever writes it — see ``tips.py``.

    ``resource``/``building`` both ``CASCADE``: a tip attached to both
    disappears if either parent is deleted, rather than risk a null/null row
    that violates the "at least one" invariant through a delete that
    bypasses ``create_tip`` entirely. ``resource`` keeps Django's default
    reverse accessor (``resource.tip_set``), not a custom ``related_name``:
    ``seed_demo``'s ``_seed_tips`` already checks ``hasattr(Resource,
    "tip_set")`` to detect whether this model exists, written ahead of this
    model landing. ``building`` gets ``related_name="tips"`` — a separate
    accessor on a different model, not a collision with ``user.tips``.

    Ordering by ``-created_at`` means ``resource.tip_set.first()`` always
    gives the latest tip without an extra query.
    """

    class TipType(models.TextChoices):
        ISSUE = "issue", "Issue"
        HEADS_UP = "heads_up", "Heads up"
        AVAILABILITY = "availability", "Availability"
        RECOMMENDATION = "recommendation", "Recommendation"
        ACCESSIBILITY = "accessibility", "Accessibility"

    class AvailabilitySignal(models.TextChoices):
        EMPTY = "empty", "Empty — plenty of space"
        MODERATE = "moderate", "Moderate — some space"
        FULL = "full", "Full — no space available"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        RESOLVED = "resolved", "Resolved"
        EXPIRED = "expired", "Expired"  # reserved; never written — see docstring

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="tips",
    )
    tip_type = models.CharField(
        max_length=20,
        choices=TipType.choices,
        default=TipType.AVAILABILITY,
    )
    resource = models.ForeignKey(
        Resource,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
    )
    building = models.ForeignKey(
        Building,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="tips",
    )
    floor_room = models.CharField(max_length=100, blank=True)
    text = models.TextField(blank=True)
    availability_signal = models.CharField(
        max_length=10,
        choices=AvailabilitySignal.choices,
        null=True,
        blank=True,
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = TipQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(resource__isnull=False) | models.Q(building__isnull=False),
                name="tip_requires_resource_or_building",
            ),
            models.CheckConstraint(
                condition=models.Q(tip_type="availability", availability_signal__isnull=False)
                | ~models.Q(tip_type="availability"),
                name="tip_availability_signal_required_for_availability_type",
            ),
        ]

    def __str__(self) -> str:
        place = self.resource.name if self.resource_id else self.building.name
        return f"{self.user.username} on {place}: {self.get_tip_type_display()}"

    def clean(self):
        # Mirrors save()'s checks so Django admin's "Add" form surfaces each
        # as a normal validation error instead of an unhandled exception —
        # the submission-cap check only applies on creation
        # (self._state.adding), but the two structural checks below hold on
        # every save, add or edit: they describe what a tip *is*, not
        # something that only matters once.
        super().clean()
        if not self.resource_id and not self.building_id:
            raise ValidationError(TIP_REQUIRES_RESOURCE_OR_BUILDING)
        if self.tip_type == self.TipType.AVAILABILITY and not self.availability_signal:
            raise ValidationError(TIP_AVAILABILITY_SIGNAL_REQUIRED)
        if self._state.adding and self.user_id:
            from resources.rate_limit import assert_can_submit

            assert_can_submit(self.user)

    def save(self, *args, **kwargs):
        if not self.resource_id and not self.building_id:
            raise ValidationError(TIP_REQUIRES_RESOURCE_OR_BUILDING)
        if self.tip_type == self.TipType.AVAILABILITY and not self.availability_signal:
            raise ValidationError(TIP_AVAILABILITY_SIGNAL_REQUIRED)
        # New tips share the 25-per-7-days cap with reports and club
        # registrations (Phase 5 Task 7), the same way Report.save does.
        # Also enforced in clean() (see above) for the admin's "Add" form.
        if self._state.adding and self.user_id:
            from resources.rate_limit import assert_can_submit

            assert_can_submit(self.user)
        super().save(*args, **kwargs)


class TipVote(models.Model):
    """One user's confirm/resolved vote on a ``Tip`` (Phase 10 Task 2).

    ``(user, tip)`` is unique at the database level: a second vote from the
    same user on the same tip replaces the row (see
    ``resources.tips.cast_vote``) rather than creating a second one — there
    is no way, through this model, to have two rows for the same pair.
    """

    class Kind(models.TextChoices):
        CONFIRM = "confirm", "Confirm"
        RESOLVED = "resolved", "Resolved"
        # A vote its owner removed (Phase 20g). It is kept, not deleted, only when it had already
        # extended the tip, so the extension cannot be earned a second time; it counts as no vote.
        CLEARED = "cleared", "Cleared"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="tip_votes",
    )
    tip = models.ForeignKey(Tip, on_delete=models.CASCADE, related_name="votes")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    # True once this user's confirm has extended the tip's expiry. It never goes back to False, so
    # switching to resolved, clearing and confirming again cannot extend the tip a second time.
    extended_expiry = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "tip"], name="tipvote_user_tip_unique"),
        ]

    def __str__(self) -> str:
        return f"{self.user.username} {self.kind} on tip #{self.tip_id}"


class Favorite(models.Model):
    """A student's saved bookmark for a building, resource, or parking facility.

    Uses a target_type + target_id pattern (same as Report) so one table
    serves all three target kinds without three nullable FKs. The combination
    of (user, target_type, target_id) is unique — a student can only favourite
    the same thing once.
    """

    class TargetType(models.TextChoices):
        BUILDING = "building", "Building"
        RESOURCE = "resource", "Resource"
        PARKING = "parking", "Parking facility"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="favorites",
    )
    target_type = models.CharField(max_length=20, choices=TargetType.choices)
    target_id = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "target_type", "target_id"],
                name="favorite_unique_per_user",
            )
        ]
        indexes = [models.Index(fields=["target_type", "target_id"])]

    def __str__(self) -> str:
        return f"{self.user.username} → {self.target_type} #{self.target_id}"


class Notification(models.Model):
    """An in-app notification delivered to one user.

    Rolling list with no read state and no expiry — the notification bell
    renders these newest first, loading older entries on scroll. ``link_url``
    is optional: some notifications point somewhere actionable (a club
    approval, a waitlist promotion), others are informational.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    # Short label for the bell icon, e.g. "tip", "waitlist", "club", "report".
    # The notification bell UI uses this to pick the right icon per type.
    type = models.CharField(max_length=50)
    message = models.TextField()
    link_url = models.URLField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.user.username} — {self.type}: {self.message[:60]}"


# ---------------------------------------------------------------------------
# Phase 7 models
# ---------------------------------------------------------------------------

# Event.clean() message constants (Phase 14). Defined here, not in events.py,
# for the same reason Tip's equivalents are defined here rather than in
# tips.py: events.py already imports Event from this module, so the reverse
# import would be circular.
EXTERNAL_LINK_MUST_BE_HTTPS = "The link must start with https://."
MEMBERS_ONLY_REQUIRES_CLUB = "Only a club event can be members-only."


def _calendar_value(value):
    """A calendar field as the calendar sees it: a time to the second (a form widget drops the
    microseconds, which is not a move), anything else as it is."""
    return value.replace(microsecond=0) if isinstance(value, datetime) else value


class Event(models.Model):
    """A club-hosted event, or a club-less study session, students can find
    and register for.

    ``building`` is nullable: an off-campus or outdoor event uses free-text
    ``location_detail`` instead, the same standalone-vs-building split
    ``Resource`` already uses. ``created_by`` is SET_NULL, matching
    ``Report``'s FINDING-1 pattern: the plan says a departed creator's
    events archive with their data intact rather than disappearing, so the
    event must outlive the FK.

    ``event_type`` (feature/event-type-filter) is a flat category — Food,
    Study, Social, Outdoors, Career, Other, or Study group — not the same
    thing as a ``Resource`` ``Category``: resources are rated by
    ``rank_tier`` for Near Me scoring, events aren't ranked at all, they're
    just filtered on the Events tab and the map.

    ``club`` (Phase 14 Task 2, Group A) is nullable: a study session has no
    club — any signed-in student may host one, managed via
    ``events.user_can_manage_event`` rather than ``clubs.user_can_post_events``.
    A club event's ``club`` is never null and never becomes null; a
    session's is always null from creation. ``meeting_mode``,
    ``visibility``, ``course_tag`` and ``external_link`` only mean
    something for a session — see ``resources/events.py``'s module
    docstring for the visibility/registration rules built on top of them.
    """

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        ARCHIVED = "archived", "Archived"
        CANCELLED = "cancelled", "Cancelled"

    class EventType(models.TextChoices):
        FOOD = "food", "Food"
        STUDY = "study", "Study"
        SOCIAL = "social", "Social"
        OUTDOORS = "outdoors", "Outdoors"
        CAREER = "career", "Career"
        OTHER = "other", "Other"
        STUDY_GROUP = "study_group", "Study group"

    class MeetingMode(models.TextChoices):
        IN_PERSON = "in_person", "In person"
        ONLINE = "online", "Online"
        HYBRID = "hybrid", "Hybrid"

    class Visibility(models.TextChoices):
        OPEN = "open", "Open"
        FRIENDS_ONLY = "friends_only", "Friends only"

    club = models.ForeignKey(
        Club, on_delete=models.CASCADE, null=True, blank=True, related_name="events"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_events",
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    event_type = models.CharField(max_length=20, choices=EventType.choices, default=EventType.OTHER)
    building = models.ForeignKey(
        Building,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="events",
    )
    # The specific place within a building (a study room, the theater) when there
    # is one (Phase 18 task 4). Deleting the resource keeps the event.
    resource = models.ForeignKey(
        Resource,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="events",
    )
    location_detail = models.CharField(max_length=200, blank=True)
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    capacity = models.PositiveIntegerField(null=True, blank=True)
    waitlist_cap = models.PositiveIntegerField(default=0)
    members_only = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    meeting_mode = models.CharField(
        max_length=10, choices=MeetingMode.choices, default=MeetingMode.IN_PERSON
    )
    visibility = models.CharField(
        max_length=20, choices=Visibility.choices, default=Visibility.OPEN
    )
    course_tag = models.CharField(max_length=50, blank=True)
    external_link = models.URLField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # Made by ``seed_study_demo``: a study session that is not real. Nobody is emailed or notified
    # about one, and the command deletes it after it ends.
    is_demo = models.BooleanField(default=False, db_index=True, editable=False)
    # When the time, place or status last changed after creation; null means never. Set in
    # ``save()`` (and by ``Event.modified_bump()`` in the bulk updates that touch those fields), and
    # used by the calendar feed as the event's SEQUENCE and LAST-MODIFIED so calendar apps notice a
    # move or a cancel. A title or description edit does not change it.
    modified_at = models.DateTimeField(null=True, blank=True, editable=False)

    # The fields whose change makes a calendar entry out of date.
    CALENDAR_FIELDS = (
        "start_time",
        "end_time",
        "building_id",
        "resource_id",
        "location_detail",
        "status",
    )

    class Meta:
        ordering = ["start_time"]

    def __str__(self) -> str:
        place = self.club.name if self.club_id else "study session"
        return f"{self.title} ({place})"

    def clean(self):
        # Mirrors save()'s checks so a form (the admin's "Add Event" form
        # included) shows a normal validation error instead of an
        # unhandled exception — same reasoning Tip.clean()/save() already
        # use for this project's other "permanent invariant" checks.
        super().clean()
        self._check_invariants()

    @classmethod
    def from_db(cls, db, field_names, values):
        # Remember the calendar fields as they were read, so save() can tell what changed without
        # another query. A deferred field is left out: it is not compared.
        instance = super().from_db(db, field_names, values)
        instance._calendar_when_loaded = {
            name: instance.__dict__[name]
            for name in cls.CALENDAR_FIELDS
            if name in instance.__dict__
        }
        return instance

    @classmethod
    def modified_bump(cls):
        """The ``modified_at`` value for a queryset ``update()`` that changes a calendar field:
        now, but always at least a second after the row's previous modified_at (or created_at), so
        the feed's whole-second SEQUENCE goes up every time."""
        from datetime import timedelta

        from django.db.models import DateTimeField, F, Value
        from django.db.models.functions import Coalesce, Greatest

        return Greatest(
            Value(timezone.now(), output_field=DateTimeField()),
            Coalesce(F("modified_at"), F("created_at")) + timedelta(seconds=1),
        )

    def _next_modified_at(self):
        from datetime import timedelta

        now = timezone.now()
        previous = self.modified_at or self.created_at
        return max(now, previous + timedelta(seconds=1)) if previous else now

    def save(self, *args, **kwargs):
        self._check_invariants()
        before = getattr(self, "_calendar_when_loaded", None)
        if (
            self.pk is not None
            and before
            and any(
                name in before
                and _calendar_value(before[name]) != _calendar_value(getattr(self, name))
                for name in self.CALENDAR_FIELDS
            )
        ):
            # The one place modified_at is set for a normal save: every path that saves an Event
            # (host edit, room move, cancel, admin edit, handover) goes through here.
            self.modified_at = self._next_modified_at()
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = {*kwargs["update_fields"], "modified_at"}
        super().save(*args, **kwargs)
        moved = (before or {}).get("start_time")
        if moved is not None and moved != self.start_time:
            # A rescheduled event is reminded again for its new time: the "already reminded" marks
            # on its registrations (reminder_sent for the in-app one, hour_reminder_emailed_at and
            # day_reminder_emailed_at for the emails) belong to the old time.
            EventRegistration.objects.filter(event=self).update(
                reminder_sent=False, hour_reminder_emailed_at=None, day_reminder_emailed_at=None
            )
        self._calendar_when_loaded = {name: getattr(self, name) for name in self.CALENDAR_FIELDS}

    def _check_invariants(self):
        if self.external_link and not self.external_link.startswith("https://"):
            raise ValidationError(EXTERNAL_LINK_MUST_BE_HTTPS)
        if self.members_only and self.club_id is None:
            raise ValidationError(MEMBERS_ONLY_REQUIRES_CLUB)


class EventRegistration(models.Model):
    """One student's registration for one event.

    ``(user, event)`` is unique — the registration/waitlist/attendance
    logic that reads this table (Phase 7 Task 3+, not built yet) needs
    exactly one row per student per event to update, the same reasoning
    ``ClubMembership`` is unique on ``(user, club)``. A student holding
    registrations for two events whose times overlap is fine and expected
    (the plan only warns about it at registration time, doesn't forbid
    it) — this constraint is per-event, not across events.

    ``user`` is CASCADE: unlike ``Report``/``Event.created_by``, a
    registration is the student's own record of attending, not something
    the plan says must survive their account going away. ``waitlist_position``
    is only meaningful while ``status`` is ``waitlisted``.
    """

    class Status(models.TextChoices):
        REGISTERED = "registered", "Registered"
        WAITLISTED = "waitlisted", "Waitlisted"
        INVITED = "invited", "Invited"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        REMOVED_BY_OFFICER = "removed_by_officer", "Removed by officer"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="event_registrations",
    )
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="registrations")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REGISTERED)
    waitlist_position = models.PositiveIntegerField(null=True, blank=True)
    # Phase 14 Task 9 (Group A): set by events.send_session_reminders() once
    # this registrant has gotten their "starts soon" notification, so a
    # repeat run of that command never double-notifies. Meaningless for a
    # club event — nothing sends club-event reminders — but living on every
    # registration row rather than a second model keeps "have we reminded
    # this person yet" a single boolean lookup, not a join.
    reminder_sent = models.BooleanField(default=False)
    # Task 14: when the "starts in an hour" and "tomorrow" reminder emails were handled for this
    # registration. Set before the email goes out (resources/event_emails.py), so a retry or a second
    # run of the job never sends one twice, even if the person had that reminder turned off.
    hour_reminder_emailed_at = models.DateTimeField(null=True, blank=True)
    day_reminder_emailed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "event"], name="eventregistration_user_event_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user.username} @ {self.event.title} ({self.status})"


# --- Phase 13: building door access (Group A) --------------------------------

ACCESS_WINDOW_END_BEFORE_START = "The end time must be after the start time."
ACCESS_WINDOW_OVERLAP = "This window overlaps another {schedule} window for the same day."
CALENDAR_PERIOD_END_BEFORE_START = "The end date cannot be before the start date."


class BuildingAccessWindow(models.Model):
    """One span of door access for a building: open to all, 49er ID needed,
    or locked (``restricted``).

    This is door access, not staffed service hours. Only ``open`` and
    ``id_required`` windows are normally stored: time that no window covers is
    ``restricted``, which is how the Safety and Security access page defines
    it. ``schedule_type`` says whether the window applies in a regular term or
    during a break (see ``CalendarPeriod``). A window cannot cross midnight; a
    facility open overnight needs two rows.

    ``day_type`` is a group (``weekday`` / ``weekend``) or one specific day. A
    specific day outranks the group for that day, so one Friday row can shorten
    an otherwise Monday-Friday schedule.
    """

    class ScheduleType(models.TextChoices):
        TERM = "term", "Regular term"
        BREAK = "break", "Break"

    class DayType(models.TextChoices):
        WEEKDAY = "weekday", "Monday to Friday"
        WEEKEND = "weekend", "Saturday and Sunday"
        MONDAY = "monday", "Monday"
        TUESDAY = "tuesday", "Tuesday"
        WEDNESDAY = "wednesday", "Wednesday"
        THURSDAY = "thursday", "Thursday"
        FRIDAY = "friday", "Friday"
        SATURDAY = "saturday", "Saturday"
        SUNDAY = "sunday", "Sunday"

    class AccessLevel(models.TextChoices):
        OPEN = "open", "Open to all"
        ID_REQUIRED = "id_required", "49er ID required"
        RESTRICTED = "restricted", "Restricted"

    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name="access_windows")
    schedule_type = models.CharField(max_length=10, choices=ScheduleType.choices)
    day_type = models.CharField(max_length=10, choices=DayType.choices)
    start_time = models.TimeField()
    end_time = models.TimeField()
    access_level = models.CharField(max_length=15, choices=AccessLevel.choices)
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["building", "schedule_type", "day_type", "start_time"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_time__gt=models.F("start_time")),
                name="accesswindow_end_after_start",
            ),
            models.UniqueConstraint(
                fields=["building", "schedule_type", "day_type", "start_time"],
                name="accesswindow_unique_start",
            ),
        ]

    def __str__(self) -> str:
        return (
            f"{self.building} {self.schedule_type} {self.day_type} "
            f"{self.start_time:%H:%M}-{self.end_time:%H:%M} {self.access_level}"
        )

    def clean(self):
        """Reject an end at or before the start, and an overlap with another
        window of the same building, schedule type and day type (half-open
        intervals, so back-to-back windows are fine)."""
        super().clean()
        if self.start_time is None or self.end_time is None:
            return
        if self.end_time <= self.start_time:
            raise ValidationError({"end_time": ACCESS_WINDOW_END_BEFORE_START})
        if self.building_id is None:
            return
        overlapping = BuildingAccessWindow.objects.filter(
            building_id=self.building_id,
            schedule_type=self.schedule_type,
            day_type=self.day_type,
            start_time__lt=self.end_time,
            end_time__gt=self.start_time,
        ).exclude(pk=self.pk)
        if overlapping.exists():
            raise ValidationError(
                ACCESS_WINDOW_OVERLAP.format(schedule=self.get_schedule_type_display().lower())
            )


class CalendarPeriod(models.Model):
    """A date range that changes door access for every building: a ``holiday``
    (all buildings restricted) or a ``break`` (use each building's break
    windows). Dates are inclusive. Overlapping periods are allowed; the
    precedence holiday, then break, then term resolves them.

    ``unconfirmed`` marks a break the registrar's calendar names but the access
    page does not confirm applies (for example a no-classes day), so the UI can
    say so.
    """

    class Kind(models.TextChoices):
        BREAK = "break", "Break"
        HOLIDAY = "holiday", "Holiday (university closed)"

    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    start_date = models.DateField()
    end_date = models.DateField()
    source = models.CharField(max_length=300, blank=True)
    unconfirmed = models.BooleanField(default=False)

    class Meta:
        ordering = ["start_date", "name"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_date__gte=models.F("start_date")),
                name="calendarperiod_end_not_before_start",
            ),
            models.UniqueConstraint(
                fields=["name", "start_date", "end_date"], name="calendarperiod_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.start_date} to {self.end_date})"

    def clean(self):
        super().clean()
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": CALENDAR_PERIOD_END_BEFORE_START})


class Screening(models.Model):
    """One showtime at a resource, such as a film at the Student Union Theater
    (Phase 18 task 5). A separate model rather than events, so 40-plus showtimes
    do not flood the Events tab (plan, Revision 3.1 open decisions).

    ``(resource, title, start_time)`` is unique: loading the schedule twice must
    not double a showtime. Deleting the resource deletes its showtimes.
    """

    resource = models.ForeignKey(Resource, on_delete=models.CASCADE, related_name="screenings")
    title = models.CharField(max_length=200)
    rating = models.CharField(max_length=10, blank=True)
    runtime_minutes = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1)]
    )
    synopsis = models.TextField(blank=True)
    start_time = models.DateTimeField()

    class Meta:
        ordering = ["start_time", "title"]
        constraints = [
            models.UniqueConstraint(
                fields=["resource", "title", "start_time"], name="screening_showtime_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.title} at {self.resource.name}, {self.start_time:%Y-%m-%d %H:%M}"


class EmailLog(models.Model):
    """One email the app tried to send (task 10), kept so the admin Outbox can show it even when the
    provider is down or not configured. ``status`` is ``sent`` (the provider took it, or the console
    backend printed it), ``failed`` (``error`` says why) or ``skipped`` (the student turned that kind
    off, or the daily cap was reached; ``error`` says which). ``body`` is the plain-text version.
    ``to`` is the address, so a row survives its account being deleted.
    """

    class Status(models.TextChoices):
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        SKIPPED = "skipped", "Skipped"

    kind = models.CharField(max_length=40, db_index=True)
    to = models.CharField(max_length=254, db_index=True)
    subject = models.CharField(max_length=300)
    body = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, db_index=True)
    error = models.TextField(blank=True)
    provider = models.CharField(max_length=20, blank=True)
    # Sent as the provider's idempotency key where it has one (Resend); kept so a retry can reuse it.
    idempotency_key = models.CharField(max_length=64, blank=True)
    created = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created", "-id"]
        verbose_name = "outbox email"
        verbose_name_plural = "outbox"

    def __str__(self) -> str:
        return f"{self.kind} to {self.to} ({self.status})"


class EmailPreference(models.Model):
    """A student's choice for one optional email kind (task 10). Only choices that differ from the
    kind's default are stored (``email_kinds.KINDS``): no row means "use the default"."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="email_preferences"
    )
    kind = models.CharField(max_length=40)
    enabled = models.BooleanField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "kind"], name="emailpreference_user_kind_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user} {self.kind}: {'on' if self.enabled else 'off'}"


class AccountBan(models.Model):
    """An administrator's suspension of an account (task 12): who, why and when, kept as history.

    A ban is **active** while ``lifted_at`` is empty; lifting it sets ``lifted_at`` and ``lifted_by``
    and sign-in works again at once. At most one ban per account is active at a time. The account itself
    is untouched (``is_active`` stays true) so a correct password reaches the "suspended" page rather
    than Django's generic refusal, which a stranger could not tell from a wrong password.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bans"
    )
    reason = models.TextField(
        blank=True,
        help_text="Shown to the student on the suspended page and in the email. Optional.",
    )
    banned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="bans_made",
    )
    banned_at = models.DateTimeField(default=timezone.now)
    lifted_at = models.DateTimeField(null=True, blank=True)
    lifted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="bans_lifted",
    )

    class Meta:
        ordering = ["-banned_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=models.Q(lifted_at__isnull=True),
                name="accountban_one_active_per_user",
            ),
        ]
        verbose_name = "account suspension"

    @property
    def is_active(self) -> bool:
        return self.lifted_at is None

    def __str__(self) -> str:
        return f"{self.user} suspended {self.banned_at:%Y-%m-%d}" + (
            "" if self.is_active else " (lifted)"
        )


class EventActivity(models.Model):
    """One join, leave or waitlist sign-up on an event, kept so hosts and officers see it grouped
    per event instead of as a notification per person (task 13). Written by ``resources.activity.record``
    next to the registration change itself. It is a log, not a state: who is registered now is
    ``EventRegistration``."""

    class Kind(models.TextChoices):
        JOINED = "joined", "Joined"
        LEFT = "left", "Left"
        WAITLISTED = "waitlisted", "Joined the waitlist"

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="activity")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="event_activity"
    )
    kind = models.CharField(max_length=12, choices=Kind.choices)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["event", "-created_at"], name="eventactivity_event_time")]

    def __str__(self) -> str:
        return f"{self.user} {self.kind} {self.event}"


class ActivityGroupState(models.Model):
    """When a host or officer last opened one event's activity group (task 13): what is newer than
    ``last_read_at`` is "new" for them. One row per (person, event), so each group has its own read
    state and opening one never marks another."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="activity_group_states"
    )
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="activity_group_states")
    last_read_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "event"], name="activitygroupstate_user_event"),
        ]

    def __str__(self) -> str:
        return f"{self.user} read {self.event} at {self.last_read_at:%Y-%m-%d %H:%M}"


# --- Phase 16: bookable study rooms ------------------------------------------------------------


class TsTzRange(models.Func):
    """``tstzrange(start, end)``, half-open ``[start, end)`` by default, so a booking that ends at
    10:00 and one that starts at 10:00 do not overlap."""

    function = "TSTZRANGE"
    output_field = DateTimeRangeField()


class StudyRoom(models.Model):
    """A room students can book in fixed slots. Created and edited only in the admin by staff:
    no student-facing page creates or changes one. ``is_demo`` marks a placeholder room from the
    seed, which every page labels as a demo."""

    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name="study_rooms")
    name = models.CharField(max_length=100)
    floor = models.CharField(max_length=20, blank=True)
    capacity = models.PositiveIntegerField()
    amenities = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    is_demo = models.BooleanField(default=False)

    class Meta:
        ordering = ["building", "floor", "name"]
        constraints = [
            models.UniqueConstraint(fields=["building", "name"], name="studyroom_unique_name"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.building})"


class RoomBooking(models.Model):
    """One student's reservation of one room for one or two consecutive slots.

    Two confirmed bookings of the same room can never overlap: the exclusion constraint below
    makes the database refuse the second, so two requests arriving together cannot both succeed.
    ``event`` is the study session the owner attached, whose location is then the room.
    """

    class Status(models.TextChoices):
        CONFIRMED = "confirmed", "Confirmed"
        CANCELLED = "cancelled", "Cancelled"

    room = models.ForeignKey(StudyRoom, on_delete=models.PROTECT, related_name="bookings")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="room_bookings"
    )
    event = models.ForeignKey(
        Event, on_delete=models.SET_NULL, null=True, blank=True, related_name="room_bookings"
    )
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.CONFIRMED)
    created_at = models.DateTimeField(auto_now_add=True)
    is_demo = models.BooleanField(default=False)
    # Why staff cancelled it, shown to the student. Blank when the owner cancelled.
    cancel_reason = models.CharField(max_length=300, blank=True)
    # When the "starts soon" reminder was sent; set before sending so a repeat run never repeats it.
    reminder_sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["start_time"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_time__gt=models.F("start_time")),
                name="roombooking_end_after_start",
            ),
            ExclusionConstraint(
                name="roombooking_no_overlap",
                expressions=[
                    (models.F("room"), RangeOperators.EQUAL),
                    (TsTzRange("start_time", "end_time"), RangeOperators.OVERLAPS),
                ],
                condition=models.Q(status="confirmed"),
            ),
        ]
        indexes = [
            models.Index(fields=["user", "status", "end_time"], name="roombooking_user_active")
        ]

    def __str__(self) -> str:
        return f"{self.room} {self.start_time:%Y-%m-%d %H:%M} ({self.status})"


class RoomBlock(models.Model):
    """A range staff mark unavailable for a room (maintenance, a closure). Nothing can be
    booked inside it; an existing booking is not touched, staff cancel it themselves."""

    room = models.ForeignKey(StudyRoom, on_delete=models.CASCADE, related_name="blocks")
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    reason = models.CharField(max_length=200)

    class Meta:
        ordering = ["start_time"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_time__gt=models.F("start_time")),
                name="roomblock_end_after_start",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.room} blocked {self.start_time:%Y-%m-%d %H:%M}: {self.reason}"
