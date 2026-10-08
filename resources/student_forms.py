"""Forms for Group B's student-facing pages.

Group B's own "Report a problem" form was retired when Group D's
``ReportForm`` (``resources/forms.py``) and ``submit_report`` view took over
reports (owner decision, 2026-09-30). ``TipForm`` is Phase 5B's (B-5B task 1
in docs/pipeline/group-b/07-pwa-and-phase6-plan.md §4.2), posted from
``resource_detail.html`` to ``student_views.submit_tip``, which calls
Group A's ``create_tip``.
"""

from django import forms

from .models import Tip


class TipForm(forms.Form):
    availability_signal = forms.ChoiceField(
        choices=Tip.AvailabilitySignal.choices,
        widget=forms.RadioSelect,
        label="How busy is it right now?",
    )
    text = forms.CharField(
        required=False,
        max_length=500,
        widget=forms.Textarea(attrs={"rows": 3}),
        label="Anything else? (optional)",
    )
