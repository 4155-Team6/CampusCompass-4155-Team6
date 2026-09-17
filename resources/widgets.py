"""Custom form widgets for the resources app.

`LatLngMapWidget` is the click-on-a-map coordinate picker required by Phase 2
Task 9. It is attached to a model's `latitude` field only (see `admin.py`);
the paired `longitude` field keeps Django's plain `NumberInput` and is located
by the JS at runtime via its standard admin field id. Both fields stay real,
validated `DecimalField` inputs — the map only ever writes into them, it does
not introduce a separate place coordinates are stored.
"""

from django import forms

# Center of UNC Charlotte's main campus, used only as the map's default view
# when a Building/Resource has no coordinates yet (the "add" form). Matches
# the coordinates already used by resources/seed_demo_data.py.
_DEFAULT_CAMPUS_CENTER = (35.30580786, -80.73218387)


class LatLngMapWidget(forms.NumberInput):
    """Latitude number input paired with a click-to-place, drag-to-adjust
    Leaflet map.

    Renders the ordinary latitude `<input>` (still the field Django validates
    and saves) plus a small Leaflet map below it. Clicking the map writes the
    clicked point's latitude and longitude into this field and into the
    sibling longitude input (found by DOM id via `longitude_field_id`), and
    drops a draggable marker there; dragging the marker afterwards writes its
    new position the same way. If the field already has a value (editing an
    existing row), the map opens centered on it with a marker already placed
    instead of the blank campus-wide default.

    Must only be used on a model's `latitude` field, on a form whose
    `longitude` field renders with the default admin id (`id_longitude`)
    unless `longitude_field_id` is overridden.
    """

    template_name = "resources/admin/latlng_map_widget.html"

    class Media:
        css = {
            "all": ("https://unpkg.com/leaflet@1.9.4/dist/leaflet.css",),
        }
        js = (
            "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js",
            "resources/admin/map_widget.js",
        )

    def __init__(
        self, longitude_field_id="id_longitude", default_center=_DEFAULT_CAMPUS_CENTER, attrs=None
    ):
        self.longitude_field_id = longitude_field_id
        self.default_center = default_center
        super().__init__(attrs=attrs)

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        latitude_field_id = context["widget"]["attrs"].get("id", f"id_{name}")
        context["widget"]["map_div_id"] = f"{latitude_field_id}_map"
        context["widget"]["latitude_field_id"] = latitude_field_id
        context["widget"]["longitude_field_id"] = self.longitude_field_id
        context["widget"]["default_lat"] = self.default_center[0]
        context["widget"]["default_lng"] = self.default_center[1]
        return context
