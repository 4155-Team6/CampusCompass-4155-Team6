"""Django admin registration for the resources app.

Registers Category, Building, Resource, ParkingFacility, StudentProfile,
Report, the club models, the Phase 5 models (Tip, Favorite, Notification),
the Phase 7 models (Event, EventRegistration — models only, no
registration-logic admin actions yet), and NotificationState
(feature/notification-badge). Coordinate-holding models use
`LatLngMapWidget` (see `widgets.py`). Reports get a shared queue filtered
by target type; conflicting reports remain separate rows.
"""

from django import forms
from django.contrib import admin

from .clubs import approve_club, ensure_president, force_transfer_presidency, seed_default_roles
from .forms import ClubAdminForm
from .models import (
    Building,
    Category,
    Club,
    ClubMembership,
    ClubRole,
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
    TipVote,
)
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


@admin.register(Building)
class BuildingAdmin(admin.ModelAdmin):
    form = BuildingAdminForm
    list_display = ("name", "campus_number", "building_type", "latitude", "longitude")
    list_filter = ("building_type",)
    search_fields = ("name", "campus_number")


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
    )
    list_filter = ("facility_type",)
    search_fields = ("name",)


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    """Shared queue for campus-information reports. Conflicting reports stay
    as separate rows — nothing is merged or overwritten."""

    list_display = (
        "id",
        "target_type",
        "target_id",
        "status",
        "description",
        "user",
        "resolved_by",
        "created_at",
    )
    list_filter = ("target_type", "status")
    search_fields = ("description",)
    readonly_fields = ("created_at",)
    ordering = ("-created_at",)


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
        "submitted_by",
        "approved_by",
        "awaiting_president_confirmation",
        "created_at",
    )
    list_filter = ("status", "awaiting_president_confirmation")
    search_fields = ("name", "rejection_reason")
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
        "can_edit_club_info",
        "can_manage_members",
        "can_approve_members",
    )
    list_filter = ("club", "rank")


@admin.register(ClubMembership)
class ClubMembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "club", "role", "status")
    list_filter = ("status", "club")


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
    readonly_fields = ("created_at",)


@admin.register(EventRegistration)
class EventRegistrationAdmin(admin.ModelAdmin):
    list_display = ("user", "event", "status", "waitlist_position", "created_at")
    list_filter = ("status", "event__club")
    search_fields = ("user__username", "event__title")
    readonly_fields = ("created_at",)
