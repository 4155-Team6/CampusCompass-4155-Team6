"""Forms for Group B's student-facing pages.

Group B's own "Report a problem" form was retired when Group D's
``ReportForm`` (``resources/forms.py``) and ``submit_report`` view took over
reports (owner decision, 2026-09-30). ``TipForm`` started as Phase 5B's
availability-only form (B-5B task 1 in
docs/pipeline/group-b/07-pwa-and-phase6-plan.md §4.2) and became the Phase
10 task 7 form: a type picker, an optional building/resource, and an expiry
choice. It is posted from ``resource_detail.html`` and
``building_detail.html`` to ``student_views.submit_tip`` /
``submit_building_tip``, which call Group A's ``create_tip``.

``ProfileIntroForm`` (Phase 19f D) edits the Profile's optional short intro
and initials colour on ``UserAccount``; ``student_views.profile_intro``
posts it.
"""

from django import forms

from .models import TIP_AVAILABILITY_SIGNAL_REQUIRED, Resource, Tip, UserAccount
from .tips import (
    EXPIRY_PRESET_1W,
    EXPIRY_PRESET_24H,
    EXPIRY_PRESET_DEFAULT,
    EXPIRY_PRESET_NEVER,
)

EXPIRY_CHOICES = [
    (EXPIRY_PRESET_DEFAULT, "Default for this type"),
    (EXPIRY_PRESET_24H, "24 hours"),
    (EXPIRY_PRESET_1W, "1 week"),
    (EXPIRY_PRESET_NEVER, "Never"),
]


class TipForm(forms.Form):
    tip_type = forms.ChoiceField(
        choices=Tip.TipType.choices,
        widget=forms.RadioSelect,
        initial=Tip.TipType.AVAILABILITY,
        label="What kind of tip?",
    )
    availability_signal = forms.ChoiceField(
        choices=Tip.AvailabilitySignal.choices,
        widget=forms.RadioSelect,
        required=False,
        label="How busy is it right now?",
    )
    # Only offered on a building's page (see __init__): which resource
    # inside the building the tip is about, if any.
    resource = forms.ModelChoiceField(
        queryset=Resource.objects.none(),
        required=False,
        empty_label="The building in general",
        label="About",
    )
    text = forms.CharField(
        required=False,
        max_length=500,
        widget=forms.Textarea(attrs={"rows": 3}),
        label="Anything else? (optional)",
    )
    expiry = forms.ChoiceField(
        choices=EXPIRY_CHOICES,
        initial=EXPIRY_PRESET_DEFAULT,
        label="Show this tip for",
    )

    def __init__(self, *args, building=None, **kwargs):
        super().__init__(*args, **kwargs)
        if building is None:
            del self.fields["resource"]
        else:
            self.fields["resource"].queryset = building.resources.order_by("name")

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("tip_type") == Tip.TipType.AVAILABILITY:
            if not cleaned.get("availability_signal"):
                self.add_error("availability_signal", TIP_AVAILABILITY_SIGNAL_REQUIRED)
        else:
            cleaned["availability_signal"] = None
        return cleaned


class ProfileIntroForm(forms.ModelForm):
    """The Profile's "Photo and intro" card: an optional intro of at most
    160 characters (also enforced by the column) and one of four initials
    colours. There is no photo upload (P19 19f: "Do NOT add photo upload")."""

    class Meta:
        model = UserAccount
        fields = ("bio", "avatar_color")
        labels = {"bio": "Short intro (optional)", "avatar_color": "Initials color"}
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 3, "maxlength": "160"}),
            "avatar_color": forms.RadioSelect,
        }
