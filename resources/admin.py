"""Django admin registration for the resources app.

Registers Category, Building, Resource, ParkingFacility, StudentProfile and
Report. Coordinate-holding models use `LatLngMapWidget` (see `widgets.py`).
Reports get a shared queue filtered by target type; conflicting reports remain
separate rows.
"""

from django import forms
from django.contrib import admin

from .models import Building, Category, ParkingFacility, Report, Resource, StudentProfile
from .widgets import LatLngMapWidget

admin.site.register(StudentProfile)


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
