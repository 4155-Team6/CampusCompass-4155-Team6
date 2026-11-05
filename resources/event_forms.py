"""Event creation/editing form (Phase 7 Task 11, Group B).

Posted from event_create/event_edit in resources/event_views.py, both
gated by resources.clubs.user_can_post_events. ``status`` is never a form
field — only events.cancel_event/reactivate_event change it, each its own
explicit action, not something to flip by editing a dropdown.
"""

from django import forms

from resources.models import Event
from resources.room_rules import ROOM_SESSION_TITLE_MAX

CLOCK_CHANGE = (
    "That time doesn't exist or happens twice because the clocks change that night. "
    "Pick a different time."
)


class LocalDateTimeField(forms.DateTimeField):
    """A date and time typed in campus time. Django refuses a time that falls in the hour the clocks
    skip (spring) or repeat (fall) with "couldn't be interpreted in time zone America/New_York; it
    may be ambiguous or it may not exist"; this says the same thing in words a student can act on.
    """

    def to_python(self, value):
        try:
            return super().to_python(value)
        except forms.ValidationError as error:
            if error.code == "ambiguous_timezone":
                raise forms.ValidationError(CLOCK_CHANGE, code=error.code) from None
            raise


class EventForm(forms.ModelForm):
    start_time = LocalDateTimeField(
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        input_formats=["%Y-%m-%dT%H:%M"],
    )
    end_time = LocalDateTimeField(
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
            # Phase 20k5: chips and a switch, drawn by event_form.html. Same field names and the same
            # posted values as the select and the checkbox they replace; both work without JavaScript.
            "event_type": forms.RadioSelect,
            "members_only": forms.CheckboxInput(attrs={"role": "switch"}),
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


class StudySessionForm(forms.ModelForm):
    """Club-less session create/edit (Phase 14 Task 7). ``event_type`` and
    ``club`` are forced in the view, not chosen here — a session is always
    ``study_group`` with no club.
    """

    start_time = LocalDateTimeField(
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        input_formats=["%Y-%m-%dT%H:%M"],
    )
    end_time = LocalDateTimeField(
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        input_formats=["%Y-%m-%dT%H:%M"],
    )

    class Meta:
        model = Event
        fields = (
            "title",
            "description",
            "building",
            "location_detail",
            "start_time",
            "end_time",
            "capacity",
            "waitlist_cap",
            "meeting_mode",
            "visibility",
            "course_tag",
            "external_link",
        )
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            # Radios, not selects: session_form.html draws them as segmented controls. They post
            # the same meeting_mode / visibility values as before.
            "meeting_mode": forms.RadioSelect,
            "visibility": forms.RadioSelect,
            # Suggestions from the tags in use (a datalist in session_form.html). Still free text.
            "course_tag": forms.TextInput(attrs={"list": "study-course-tags"}),
        }
        help_texts = {
            "building": "Leave blank for an online session or a place not on the map.",
            "capacity": "Leave blank for no cap.",
            "waitlist_cap": "How many can wait in line once capacity is reached.",
            "external_link": "https only — Discord, Zoom, or similar.",
            "course_tag": "Optional, like ITSC 4155.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The blank choice is the "Not on the map" option (an online session or an unlisted place).
        self.fields["building"].empty_label = "Not on the map"

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start_time"), cleaned.get("end_time")
        if start and end and end <= start:
            raise forms.ValidationError({"end_time": "End time must be after the start time."})
        return cleaned


class RoomSessionForm(StudySessionForm):
    """Edit a study session held in a booked room. The host may rename it, describe it, change who
    can join and add a course tag or link. The place, the times and the size come from the room
    booking, so those fields are shown but locked: moving the session is done by moving the
    booking, which keeps the room, the calendar and everyone's reminders in step."""

    LOCKED = (
        "building",
        "location_detail",
        "start_time",
        "end_time",
        "capacity",
        "waitlist_cap",
        "meeting_mode",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in self.LOCKED:
            self.fields[name].disabled = True
            self.fields[name].help_text = "Set by the room booking. Use Move on your booking."
        self.fields["title"].widget.attrs["maxlength"] = ROOM_SESSION_TITLE_MAX

    def clean_title(self):
        title = self.cleaned_data["title"].strip()
        if len(title) > ROOM_SESSION_TITLE_MAX:
            raise forms.ValidationError(
                f"Keep the title to {ROOM_SESSION_TITLE_MAX} characters or fewer."
            )
        return title
