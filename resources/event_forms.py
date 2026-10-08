"""The event create/edit form (Phase 7A, Group B).

A plain ``forms.Form``, not a ``ModelForm``: Group A's ``Event`` model
doesn't exist yet, and the form only checks input types. Event rules (end
after start, capacity changes, who may post) are Group A's and Group D's;
in Phase 7D they come back from Group A's ``create_event`` /
``update_event`` as ``ValidationError`` and are shown on this form.
Field names match the ``Event`` fields proposed to Group A
(10-phase7-plan.md §3.1, A-E1).
"""

from django import forms

from .models import Building

DATETIME_INPUT_FORMAT = "%Y-%m-%dT%H:%M"


class BuildingChoiceField(forms.ModelChoiceField):
    """Buildings labelled "<name> (<campus_number>)"."""

    def label_from_instance(self, obj):
        return f"{obj.name} ({obj.campus_number})"


def _datetime_field(label):
    """A ``datetime-local`` input, read in campus time (settings TIME_ZONE)."""
    return forms.DateTimeField(
        label=label,
        input_formats=[DATETIME_INPUT_FORMAT],
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format=DATETIME_INPUT_FORMAT),
    )


class EventForm(forms.Form):
    """Title, description, place, times, capacity, waitlist and members-only.

    Pass ``club`` so the members-only label can name the club.
    """

    title = forms.CharField(max_length=200)
    description = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}), required=False)
    building = BuildingChoiceField(
        queryset=Building.objects.order_by("name"),
        required=False,
        empty_label="No building — outdoor or off-site",
    )
    location_detail = forms.CharField(
        label="Room or meeting point",
        max_length=200,
        required=False,
        help_text="Room, floor or meeting point",
    )
    start_time = _datetime_field("Starts")
    end_time = _datetime_field("Ends")
    capacity = forms.IntegerField(min_value=0, required=False, help_text="Leave blank for no cap")
    waitlist_cap = forms.IntegerField(
        label="Waitlist places", min_value=0, initial=0, help_text="0 means no waitlist"
    )
    members_only = forms.BooleanField(required=False)

    def __init__(self, *args, club=None, **kwargs):
        super().__init__(*args, **kwargs)
        club_name = club.name if club is not None else "the club"
        self.fields["members_only"].label = (
            f"Members only: hidden from students who aren't in {club_name}"
        )
