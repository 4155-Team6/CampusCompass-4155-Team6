"""Forms for student-facing club registration and admin club approval."""

from django import forms

from resources.clubs import DUPLICATE_CLUB_NAME_MESSAGE
from resources.models import Club


class ClubRegistrationForm(forms.ModelForm):
    class Meta:
        model = Club
        fields = ("name",)

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if Club.objects.filter(name__iexact=name).exists():
            raise forms.ValidationError(DUPLICATE_CLUB_NAME_MESSAGE)
        return name


class ClubAdminForm(forms.ModelForm):
    class Meta:
        model = Club
        fields = "__all__"

    def clean(self):
        cleaned = super().clean()
        status = cleaned.get("status")
        reason = (cleaned.get("rejection_reason") or "").strip()
        if status == Club.Status.REJECTED and not reason:
            raise forms.ValidationError(
                {"rejection_reason": "A reason is required when rejecting a club."}
            )
        return cleaned
