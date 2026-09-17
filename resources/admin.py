"""Django admin registration for the resources app (Phase 2 Task 9).

Registers Category, Building, Resource and ParkingFacility so they can be
viewed and edited at /admin/. All three models with coordinates (Building,
Resource, ParkingFacility) use a custom ModelForm that swaps their `latitude`
field to `LatLngMapWidget` (see `widgets.py`), a small hand-built Leaflet +
OpenStreetMap widget: clicking the map, or dragging the marker afterwards,
sets the latitude/longitude fields that Django actually validates and saves.
"""

from django import forms
from django.contrib import admin

from .models import Building, Category, ParkingFacility, Resource, StudentProfile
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
