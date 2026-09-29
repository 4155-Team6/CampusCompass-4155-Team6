"""Forms for student-facing pages (Phase 5A, Group B).

Group D's club forms stay in ``resources/forms.py``; these are the forms for
the pages Group B owns (reports now, tips in Phase 5B). They only validate
the input shape. The rules behind a submission, such as the 25-per-7-days
cap, live in the models and helpers these forms feed, not here.
"""

from django import forms

REPORT_DESCRIPTION_MAX_LENGTH = 2000


class ReportForm(forms.Form):
    """The single text box of the "Report a problem" page.

    ``CharField`` strips surrounding whitespace by default, so a
    whitespace-only description fails the required check like a blank one.
    """

    description = forms.CharField(
        label="What's wrong?",
        max_length=REPORT_DESCRIPTION_MAX_LENGTH,
        widget=forms.Textarea(
            attrs={
                "rows": 6,
                "placeholder": "For example: the hours are out of date, or this spot has moved.",
            }
        ),
    )
