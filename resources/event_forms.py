"""Event creation/editing form (Phase 7 Task 11, Group B).

Posted from event_create/event_edit in resources/event_views.py, both
gated by resources.clubs.user_can_post_events. ``status`` is never a form
field — only events.cancel_event/reactivate_event change it, each its own
explicit action, not something to flip by editing a dropdown.
"""

from django import forms

from resources.models import Event


class EventForm(forms.ModelForm):
    start_time = forms.DateTimeField(
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        input_formats=["%Y-%m-%dT%H:%M"],
    )
    end_time = forms.DateTimeField(
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        input_formats=["%Y-%m-%dT%H:%M"],
    )

    class Meta:
        model = Event
        fields = (
            "title",
            "description",
            "event_type",
            "building",
            "location_detail",
            "start_time",
            "end_time",
            "capacity",
            "waitlist_cap",
            "members_only",
        )
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
        }
        help_texts = {
            "building": "Leave blank for an off-campus or outdoor event, and describe it below.",
            "capacity": "Leave blank for no cap.",
            "waitlist_cap": "How many can wait in line once capacity is reached.",
        }

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start_time"), cleaned.get("end_time")
        if start and end and end <= start:
            raise forms.ValidationError({"end_time": "End time must be after the start time."})
        return cleaned
