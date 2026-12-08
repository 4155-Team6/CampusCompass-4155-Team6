"""Django admin registration for the resources app.

Registers Category, Building, Resource, ParkingFacility, StudentProfile,
Report, the club models, the Phase 5 models (Tip, Favorite, Notification),
the Phase 7 models (Event, EventRegistration — models only, no
registration-logic admin actions yet), and NotificationState
(feature/notification-badge). Coordinate-holding models use
`LatLngMapWidget` (see `widgets.py`). Reports get a shared queue filtered
by target type; conflicting reports remain separate rows.

Also adds one non-ModelAdmin page: /admin/analytics/favorites/ (Phase 8
Task 4, Group A) — see the bottom of this file.
"""

from django import forms
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count
from django.shortcuts import render
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html

from . import bans, rooms
from .accounts import email_flag_confirmed, mark_email_confirmed
from .clubs import approve_club, ensure_president, force_transfer_presidency, seed_default_roles
from .contacts import contact_for_target, contacts_for_reports, report_mailto
from .favorites import most_favorited
from .forms import ClubAdminForm
from .models import (
    AccountBan,
    Building,
    BuildingAccessWindow,
    CalendarPeriod,
    Category,
    Club,
    ClubAnnouncement,
    ClubMembership,
    ClubRole,
    EmailLog,
    Event,
    EventRegistration,
    Favorite,
    Friendship,
    Notification,
    NotificationState,
    ParkingFacility,
    Report,
    ReportVoice,
    Resource,
    RoomBlock,
    RoomBooking,
    Screening,
    StudentProfile,
    StudyRoom,
    Tip,
    TipVote,
)
from .reports import TRANSITIONS, change_status, check_transition, is_stale, participants
from .room_rules import DEMO_RESERVATION_LABEL
from .widgets import LatLngMapWidget

admin.site.register(StudentProfile)
admin.site.register(NotificationState)


class BuildingAdminForm(forms.ModelForm):
    class Meta:
        model = Building
        fields = "__all__"
        widgets = {"latitude": LatLngMapWidget()}


class ResourceAdminForm(forms.ModelForm):
    class Meta:
        model = Resource
        fields = "__all__"
        widgets = {"latitude": LatLngMapWidget()}


class ParkingFacilityAdminForm(forms.ModelForm):
    class Meta:
        model = ParkingFacility
        fields = "__all__"
        widgets = {"latitude": LatLngMapWidget()}


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "icon_key", "rank_tier")
    list_filter = ("rank_tier",)
    search_fields = ("name",)


class BuildingAccessWindowInline(admin.TabularInline):
    """Edit a building's door-access windows on its own page; takes effect on
    the next request (access_now caches nothing)."""

    model = BuildingAccessWindow
    extra = 0


@admin.register(CalendarPeriod)
class CalendarPeriodAdmin(admin.ModelAdmin):
    """Breaks and holidays that switch every building's access schedule."""

    list_display = ("name", "kind", "start_date", "end_date", "unconfirmed")
    list_filter = ("kind", "unconfirmed")
    search_fields = ("name",)
    date_hierarchy = "start_date"
    ordering = ("start_date",)


@admin.register(Building)
class BuildingAdmin(admin.ModelAdmin):
    form = BuildingAdminForm
    inlines = [BuildingAccessWindowInline]
    list_display = (
        "name",
        "campus_number",
        "building_type",
        "latitude",
        "longitude",
        "contact_email",
    )
    list_filter = ("building_type",)
    search_fields = ("name", "campus_number")
    actions = ["add_placeholder_study_rooms"]

    @admin.action(description="Add 6 placeholder study rooms")
    def add_placeholder_study_rooms(self, request, queryset):
        """For a deployment with no shell: six labelled demo rooms per selected building."""
        if not request.user.has_perm("resources.add_studyroom"):
            self.message_user(
                request, "You do not have permission to add study rooms.", level=messages.ERROR
            )
            return
        for building in queryset:
            created, existing = rooms.add_placeholder_rooms(building)
            self.message_user(
                request,
                f"{building.name}: added {created} placeholder room(s); {existing} already there. "
                "They are labelled as demos.",
            )


@admin.register(Resource)
class ResourceAdmin(admin.ModelAdmin):
    form = ResourceAdminForm
    list_display = ("name", "building", "floor", "latitude", "longitude")
    list_filter = ("categories", "building")
    search_fields = ("name", "description")
    filter_horizontal = ("categories",)


@admin.register(ParkingFacility)
class ParkingFacilityAdmin(admin.ModelAdmin):
    form = ParkingFacilityAdminForm
    list_display = (
        "name",
        "facility_type",
        "total_spaces",
        "occupied_spaces",
        "latitude",
        "longitude",
        "contact_email",
    )
    list_filter = ("facility_type",)
    search_fields = ("name",)


class ReportVoiceInline(admin.TabularInline):
    """Who is behind a report. Read-only: a voice is a student's own act."""

    model = ReportVoice
    fields = readonly_fields = ("user", "created_at")
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class ReportAdminForm(forms.ModelForm):
    """Holds a status change to the same rules as ``reports.change_status``. On the change page the
    status moves only by its buttons (``_transition``, with ``transition_note``); the add page keeps
    the status and note fields."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # A new row starts open, whatever status the add form asks for.
        self.stored_status = (
            Report.Status.OPEN if self.instance._state.adding else (self.instance.status)
        )

    def requested_change(self):
        """``(new status, note)`` asked for, or None."""
        if self.instance._state.adding:
            new = self.cleaned_data.get("status")
            note = self.cleaned_data.get("status_note", "")
        else:
            new = self.data.get("_transition")
            note = self.data.get("transition_note", "").strip()
        if not new or (self.instance._state.adding and new == self.stored_status):
            return None
        return new, note

    def clean(self):
        cleaned = super().clean()
        change = self.requested_change()
        if change:
            new, note = change
            if new not in Report.Status.values:
                raise ValidationError("That is not a report status.")
            try:
                check_transition(
                    self.stored_status,
                    new,
                    actor=self.current_user,
                    fixed_at=self.instance.fixed_at,
                    now=timezone.now(),
                    note=note,
                )
            except ValidationError as error:
                self.add_error(None, error)
        return cleaned


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    """Shared queue for campus-information reports. Conflicting reports stay
    as separate rows — nothing is merged or overwritten."""

    form = ReportAdminForm
    inlines = (ReportVoiceInline,)
    raw_id_fields = ("previous_report",)
    list_display = (
        "id",
        "title",
        "status",
        "history",
        "place",
        "voice_total",
        "target_type",
        "issue_type",
        "stale",
        "description",
        "target_contact",
        "contact_email_link",
        "user",
        "resolved_by",
        "created_at",
    )
    list_filter = ("target_type", "status", "issue_type")
    search_fields = ("title", "description")
    # reports.change_status sets these.
    readonly_fields = (
        "status_changed_at",
        "fixed_at",
        "reopened_count",
        "resolved_by",
        "created_at",
        "stale",
        "target_contact",
        "contact_email_link",
    )
    ordering = ("-created_at",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(voice_total=Count("voices"))

    def get_form(self, request, obj=None, change=False, **kwargs):
        form = super().get_form(request, obj, change=change, **kwargs)
        form.current_user = request.user
        return form

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        # On the change page these move only by the status buttons.
        return (*fields, "status", "status_note", "history") if obj else fields

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        """Lock the report before it is read, so two staff saving at once take turns and the
        second is checked against what the first one did."""
        if request.method != "POST" or not (object_id or "").isdigit():
            return super().changeform_view(request, object_id, form_url, extra_context)
        with transaction.atomic():
            Report.objects.select_for_update().filter(pk=object_id).first()
            return super().changeform_view(request, object_id, form_url, extra_context)

    def render_change_form(self, request, context, add=False, change=False, form_url="", obj=None):
        if obj is not None:
            context["transitions"] = [
                (new, Report.STUDENT_STATUS_LABELS[new]) for new in TRANSITIONS[obj.status]
            ]
            context["students_behind"] = participants(obj).count()
            context["transition_note"] = request.POST.get("transition_note", "")
            context["history_hint"] = self.history(obj)
        return super().render_change_form(request, context, add, change, form_url, obj)

    def save_model(self, request, obj, form, change):
        """Save the edited fields, then make any status change through ``change_status``."""
        requested = form.requested_change()
        if change:
            # Only what was edited: writing the whole row could undo someone else's change.
            edited = {f.name for f in obj._meta.concrete_fields} & set(form.changed_data)
            obj.save(update_fields=edited)
        else:
            obj.status, obj.status_note = form.stored_status, ""
            super().save_model(request, obj, form, change)
        if requested:
            new, note = requested
            change_status(obj, new, actor=request.user, note=note)

    @admin.display(description="History")
    def history(self, obj):
        hints = []
        if obj.reopened_count:
            times = "time" if obj.reopened_count == 1 else "times"
            hints.append(f"Reopened {obj.reopened_count} {times}")
        if obj.previous_report_id:
            hints.append("Follow-up to an earlier report")
        return ", ".join(hints) or "-"

    @admin.display(description="Voices", ordering="voice_total")
    def voice_total(self, obj):
        return obj.voice_total

    @admin.display(description="Place")
    def place(self, obj):
        contact = self._contact(obj)
        return contact.target_label if contact else "Target no longer exists"

    @admin.display(description="Stale", boolean=True)
    def stale(self, obj):
        """True when the report is still open and older than REPORT_STALE_DAYS.
        Display only — status is not changed.
        """
        return is_stale(obj)

    def get_changelist_instance(self, request):
        """Resolve every listed report's contact in at most 3 queries (one per
        target type) and hang it on the row, so the two contact columns do not
        each issue a lookup per row."""
        changelist = super().get_changelist_instance(request)
        reports = list(changelist.result_list)
        contacts = contacts_for_reports(reports)
        for report in reports:
            report._target_contact = contacts[(report.target_type, report.target_id)]
        return changelist

    def _contact(self, obj):
        """The report's TargetContact (None if the target is gone). Falls back
        to a single lookup on the change form, where no list preload ran."""
        if hasattr(obj, "_target_contact"):
            return obj._target_contact
        return contact_for_target(obj.target_type, obj.target_id)

    @admin.display(description="Target contact")
    def target_contact(self, obj):
        if obj.pk is None:
            return "-"
        contact = self._contact(obj)
        if contact is None:
            return "Target no longer exists"
        if not contact.has_contact:
            return "No contact on file"
        return ", ".join(part for part in (contact.name, contact.email, contact.phone) if part)

    @admin.display(description="Email the contact")
    def contact_email_link(self, obj):
        if obj.pk is None:
            return "-"
        contact = self._contact(obj)
        if contact is None:
            return "-"
        link = report_mailto(
            contact, obj.description, reported_on=timezone.localtime(obj.created_at).date()
        )
        if not link:
            return "-"
        return format_html('<a href="{}">Email {}</a>', link, contact.email)


class ClubRoleInline(admin.TabularInline):
    model = ClubRole
    extra = 0


class ClubMembershipInline(admin.TabularInline):
    model = ClubMembership
    extra = 0


@admin.register(Club)
class ClubAdmin(admin.ModelAdmin):
    """Approval queue: filter by status to see pending clubs. Rejection
    requires a reason; the club stays hidden. Approval assigns the submitter
    as rank-1 president."""

    form = ClubAdminForm
    list_display = (
        "name",
        "status",
        "category",
        "submitted_by",
        "approved_by",
        "awaiting_president_confirmation",
        "created_at",
    )
    list_filter = ("status", "category", "awaiting_president_confirmation")
    search_fields = ("name", "rejection_reason", "description")
    inlines = (ClubRoleInline, ClubMembershipInline)
    readonly_fields = ("created_at",)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        seed_default_roles(obj)
        if obj.status == Club.Status.APPROVED:
            if not obj.approved_by_id:
                approve_club(obj, approved_by=request.user)
            else:
                ensure_president(obj)
        force_to = form.cleaned_data.get("force_transfer_to")
        if force_to:
            force_transfer_presidency(club=obj, user=force_to, actor=request.user)


@admin.register(ClubRole)
class ClubRoleAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "club",
        "rank",
        "can_post_events",
        "can_post_announcements",
        "can_edit_club_info",
        "can_manage_members",
        "can_approve_members",
    )
    list_filter = ("club", "rank")


@admin.register(ClubAnnouncement)
class ClubAnnouncementAdmin(admin.ModelAdmin):
    list_display = ("title", "club", "author", "audience", "pinned", "created_at")
    list_filter = ("audience", "pinned", "club")
    search_fields = ("title", "body")


@admin.register(ClubMembership)
class ClubMembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "club", "role", "status")
    list_filter = ("status", "club")


@admin.register(Friendship)
class FriendshipAdmin(admin.ModelAdmin):
    list_display = ("requester", "addressee", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("requester__username", "addressee__username")


@admin.register(Tip)
class TipAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "resource",
        "building",
        "tip_type",
        "status",
        "availability_signal",
        "expires_at",
        "created_at",
    )
    list_filter = ("tip_type", "status", "availability_signal")
    search_fields = ("user__username", "resource__name", "building__name", "text")
    readonly_fields = ("created_at",)


@admin.register(TipVote)
class TipVoteAdmin(admin.ModelAdmin):
    list_display = ("user", "tip", "kind", "created_at")
    list_filter = ("kind",)
    search_fields = ("user__username",)
    readonly_fields = ("created_at",)


@admin.register(Favorite)
class FavoriteAdmin(admin.ModelAdmin):
    list_display = ("user", "target_type", "target_id", "created_at")
    list_filter = ("target_type",)
    search_fields = ("user__username",)
    readonly_fields = ("created_at",)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "type", "message", "link_url", "created_at")
    list_filter = ("type",)
    search_fields = ("user__username", "message")
    readonly_fields = ("created_at",)


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "club",
        "event_type",
        "start_time",
        "end_time",
        "status",
        "members_only",
        "capacity",
        "meeting_mode",
        "visibility",
    )
    list_filter = ("event_type", "status", "members_only", "club", "meeting_mode", "visibility")
    search_fields = ("title", "description", "club__name", "course_tag")
    readonly_fields = ("created_at", "modified_at")

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if "status" in form.changed_data and obj.status == Event.Status.CANCELLED:
            # A session held in a study room takes its booking with it: the slot is free at once.
            rooms.release_bookings_of(obj)


@admin.register(EventRegistration)
class EventRegistrationAdmin(admin.ModelAdmin):
    list_display = ("user", "event", "status", "waitlist_position", "created_at")
    list_filter = ("status", "event__club")
    search_fields = ("user__username", "event__title")
    readonly_fields = ("created_at",)


# --- Favourites analytics (Phase 8 Task 4, Group A) --------------------------
#
# Not a ModelAdmin — there's no one model backing "the ten most-favourited
# resources and buildings," it's an aggregate across Favorite. Django's
# documented way to add a page like that to the admin is to extend
# AdminSite.get_urls() (docs: "Adding views to admin sites"); this project
# never subclasses AdminSite, so rather than introduce one just for a single
# page, this wraps the existing admin.site.get_urls in place. admin.site.
# admin_view() below is what gives the page the same staff-login gate as
# every other admin page.


def favorites_analytics_view(request):
    context = {
        **admin.site.each_context(request),
        "title": "Most favourited",
        "top_resources": most_favorited(Favorite.TargetType.RESOURCE, limit=10),
        "top_buildings": most_favorited(Favorite.TargetType.BUILDING, limit=10),
    }
    return render(request, "admin/favorites_analytics.html", context)


_default_get_urls = admin.site.get_urls


def _get_urls_with_analytics():
    custom = [
        path(
            "analytics/favorites/",
            admin.site.admin_view(favorites_analytics_view),
            name="favorites_analytics",
        ),
    ]
    return custom + _default_get_urls()


admin.site.get_urls = _get_urls_with_analytics


@admin.register(Screening)
class ScreeningAdmin(admin.ModelAdmin):
    list_display = ("title", "resource", "start_time", "rating", "runtime_minutes")
    list_filter = ("resource", "rating")
    search_fields = ("title", "synopsis", "resource__name")
    date_hierarchy = "start_time"


@admin.register(EmailLog)
class EmailLogAdmin(admin.ModelAdmin):
    """The Outbox (task 10): every email the app tried to send, with what it said and why a send
    failed or was skipped. Read-only: it is a record, not something to edit."""

    list_display = ("created", "kind", "to", "subject", "status", "provider")
    list_filter = ("status", "kind", "provider")
    search_fields = ("to", "subject", "kind", "body", "error")
    date_hierarchy = "created"
    readonly_fields = [field.name for field in EmailLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


admin.site.unregister(get_user_model())


@admin.register(get_user_model())
class CampusUserAdmin(UserAdmin):
    """The usual user admin plus a safety net for email confirmation (task 11): if mail delivery
    fails, an administrator can mark students as verified by hand so they are not held back."""

    actions = ["mark_email_verified"]

    def get_deleted_objects(self, objs, request):
        """Deleting a user also deletes their room bookings, which the booking admin refuses to
        delete on its own (bookings are cancelled so the student is told). That refusal counted as
        "you have no permission" for the whole cascade, so nobody could delete a user who had ever
        booked a room. The user's bookings are not a separate decision: their sessions are handed
        over or freed before the delete (``account_signals.hand_over_hosted_rooms``)."""
        deleted, model_count, perms_needed, protected = super().get_deleted_objects(objs, request)
        perms_needed.discard(RoomBooking._meta.verbose_name)
        return deleted, model_count, perms_needed, protected

    @admin.action(
        description="Mark selected users as email-verified",
        permissions=["change"],
    )
    def mark_email_verified(self, request, queryset):
        count = 0
        for user in queryset:
            if not email_flag_confirmed(user):  # works on the stored flag, not the on/off switch
                mark_email_confirmed(user)
                count += 1
        self.message_user(
            request, f"Marked {count} user{'s' if count != 1 else ''} as email-verified."
        )


class AccountBanForm(forms.ModelForm):
    """The "Suspend an account" form: pick the student and write an optional reason."""

    class Meta:
        model = AccountBan
        fields = ["user", "reason"]

    def clean_user(self):
        user = self.cleaned_data["user"]
        if user.is_superuser or user.is_staff:
            raise forms.ValidationError(
                "Staff accounts can't be suspended here: they could still sign in to the admin. "
                "Remove their staff access first."
            )
        if bans.active_ban(user) is not None:
            raise forms.ValidationError("This account is already suspended.")
        return user


@admin.register(AccountBan)
class AccountBanAdmin(admin.ModelAdmin):
    """Suspensions (task 12). Add one to suspend an account: the student is signed out of every open
    session and emailed a notice. The record (who, when, why) is kept; use the "Lift" action to restore
    sign-in. Existing rows are read-only history."""

    form = AccountBanForm
    list_display = (
        "user",
        "banned_at",
        "banned_by",
        "reason_short",
        "status",
        "lifted_at",
        "lifted_by",
    )
    list_filter = ("lifted_at",)
    search_fields = ("user__username", "user__email", "reason")
    date_hierarchy = "banned_at"
    autocomplete_fields = ("user",)
    actions = ["lift_selected"]

    @admin.display(description="Reason")
    def reason_short(self, ban):
        return (ban.reason[:60] + "…") if len(ban.reason) > 60 else ban.reason

    @admin.display(description="Status")
    def status(self, ban):
        return "Suspended" if ban.is_active else "Lifted"

    def get_readonly_fields(self, request, obj=None):
        if obj is None:
            return ()
        return ("user", "reason", "banned_by", "banned_at", "lifted_at", "lifted_by")

    def get_fields(self, request, obj=None):
        if obj is None:
            return ("user", "reason")
        return ("user", "reason", "banned_by", "banned_at", "lifted_at", "lifted_by")

    def save_model(self, request, obj, form, change):
        if change:
            return  # history is read-only; lifting is the action below
        obj.banned_by = request.user
        super().save_model(request, obj, form, change)
        bans.after_ban(obj)

    def has_change_permission(self, request, obj=None):
        return obj is None and super().has_change_permission(request, obj)

    @admin.action(description="Lift the selected suspensions (restore sign-in)")
    def lift_selected(self, request, queryset):
        lifted = 0
        for ban in queryset.filter(lifted_at__isnull=True).select_related("user"):
            bans.lift_ban(ban, by=request.user)
            lifted += 1
        self.message_user(request, f"Lifted {lifted} suspension{'s' if lifted != 1 else ''}.")


# --- Phase 16: study rooms ---------------------------------------------------------------------
# Staff create and edit rooms and blocks here and nowhere else; students have no page that does.


@admin.register(StudyRoom)
class StudyRoomAdmin(admin.ModelAdmin):
    list_display = ("name", "building", "floor", "capacity", "is_active", "reservation_label")
    list_filter = ("building", "is_active", "is_demo")
    search_fields = ("name", "building__name", "amenities")
    list_select_related = ("building",)

    @admin.display(description="Demo", ordering="is_demo")
    def reservation_label(self, room):
        return DEMO_RESERVATION_LABEL if room.is_demo else ""


@admin.register(RoomBlock)
class RoomBlockAdmin(admin.ModelAdmin):
    """Saving a block cancels the bookings it covers (and their sessions), telling everyone why."""

    list_display = ("room", "start_time", "end_time", "reason")
    list_filter = ("room__building", "room__is_active")
    search_fields = ("room__name", "reason")
    list_select_related = ("room", "room__building")
    date_hierarchy = "start_time"

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        cancelled = rooms.apply_block(obj, request.user)
        if cancelled:
            self.message_user(
                request,
                f"{cancelled} booking(s) in this range were cancelled, and the students and the "
                "people in their sessions were told the reason.",
                level=messages.WARNING,
            )


class RoomBookingCancelForm(forms.ModelForm):
    """What staff change on a booking: cancel it with the reason the student is told, or hand the
    session to another student (``host``). Everything else is read-only."""

    host = forms.ModelChoiceField(
        queryset=get_user_model().objects.filter(is_active=True),
        required=False,
        help_text="Change to hand the room session to someone else. Both people are told.",
    )

    class Meta:
        model = RoomBooking
        fields = ("status", "cancel_reason")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["host"].initial = self.instance.user_id

    def clean(self):
        cleaned = super().clean()
        was_confirmed = self.instance.status == RoomBooking.Status.CONFIRMED
        wants_cancel = cleaned.get("status") == RoomBooking.Status.CANCELLED
        if not was_confirmed and cleaned.get("status") == RoomBooking.Status.CONFIRMED:
            # The slot may have been taken since, so a cancellation cannot be undone here.
            raise forms.ValidationError("A cancelled booking cannot be confirmed again.")
        if was_confirmed and wants_cancel and not (cleaned.get("cancel_reason") or "").strip():
            self.add_error("cancel_reason", rooms.STAFF_CANCEL_NEEDS_REASON)
        if was_confirmed and wants_cancel and self.instance.end_time <= timezone.now():
            raise forms.ValidationError(rooms.BOOKING_ALREADY_ENDED)
        host = cleaned.get("host")
        if host and host.pk != self.instance.user_id and not wants_cancel:
            if not self.instance.event_id:
                self.add_error("host", "This booking has no study session to hand over.")
            elif bans.active_ban(host) is not None:
                self.add_error("host", "That student is suspended and cannot host.")
        return cleaned


@admin.register(RoomBooking)
class RoomBookingAdmin(admin.ModelAdmin):
    """Bookings are made by students on the building page. Staff read them here and can cancel
    one, which tells the student why."""

    form = RoomBookingCancelForm
    list_display = (
        "room",
        "host",
        "start_time",
        "end_time",
        "status",
        "session_link",
        "registered",
        "reservation_label",
    )
    list_filter = ("room__building", "status", "is_demo")
    search_fields = ("room__name", "user__username", "event__title")
    list_select_related = ("room", "room__building", "user", "event")
    date_hierarchy = "start_time"
    readonly_fields = ("room", "user", "event", "start_time", "end_time", "is_demo", "created_at")
    # "host" is an editable form field, not a model field, so it is not in readonly_fields.
    fields = (
        "room",
        "user",
        "host",
        "event",
        "start_time",
        "end_time",
        "is_demo",
        "created_at",
        "status",
        "cancel_reason",
    )

    @admin.display(description="Demo", ordering="is_demo")
    def reservation_label(self, booking):
        return DEMO_RESERVATION_LABEL if booking.is_demo else ""

    @admin.display(description="Host", ordering="user__username")
    def host(self, booking):
        return booking.user

    @admin.display(description="Session")
    def session_link(self, booking):
        if booking.event_id is None:
            return "No session"
        url = reverse("admin:resources_event_change", args=[booking.event_id])
        return format_html('<a href="{}">{}</a>', url, booking.event.title)

    @admin.display(description="Registered")
    def registered(self, booking):
        if booking.event_id is None:
            return "-"
        return EventRegistration.objects.filter(
            event_id=booking.event_id, status=EventRegistration.Status.REGISTERED
        ).count()

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        try:
            if "status" in form.changed_data:
                rooms.cancel_booking(obj, request.user, obj.cancel_reason)
            elif (
                form.cleaned_data.get("host")
                and form.cleaned_data["host"].pk != RoomBooking.objects.get(pk=obj.pk).user_id
            ):
                rooms.reassign_host(obj, form.cleaned_data["host"], request.user)
            else:
                obj.save()
        except ValidationError as error:
            self.message_user(request, " ".join(error.messages), level=messages.ERROR)
