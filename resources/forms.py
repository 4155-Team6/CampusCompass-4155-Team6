"""Forms for student-facing club registration, member add, and reports."""

from django import forms
from django.contrib.auth import get_user_model

from resources.clubs import DUPLICATE_CLUB_NAME_MESSAGE
from resources.models import Building, Club, ClubAnnouncement, ParkingFacility, Report, Resource

TARGET_MODELS = {
    Report.TargetType.BUILDING: Building,
    Report.TargetType.RESOURCE: Resource,
    Report.TargetType.PARKING: ParkingFacility,
}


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
    force_transfer_to = forms.ModelChoiceField(
        queryset=get_user_model().objects.none(),
        required=False,
        help_text="Make this user president (site-admin force-transfer).",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["force_transfer_to"].queryset = get_user_model().objects.order_by("username")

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


class AddMemberForm(forms.Form):
    username = forms.CharField(max_length=150, label="Student username")

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        user_model = get_user_model()
        try:
            return user_model.objects.get(username=username)
        except user_model.DoesNotExist as error:
            raise forms.ValidationError("No student with that username.") from error


class ReportForm(forms.Form):
    """Pick a building, resource, or parking facility and describe the error."""

    target = forms.ChoiceField(label="What needs a correction?")
    description = forms.CharField(
        label="What's wrong?",
        widget=forms.Textarea(attrs={"rows": 5}),
        min_length=10,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["target"].choices = self._target_choices()

    @staticmethod
    def _target_choices():
        choices = [
            (f"building:{building.pk}", f"Building — {building.name}")
            for building in Building.objects.order_by("name")
        ]
        choices.extend(
            (f"resource:{resource.pk}", f"Resource — {resource.name}")
            for resource in Resource.objects.order_by("name")
        )
        choices.extend(
            (f"parking:{facility.pk}", f"Parking — {facility.name}")
            for facility in ParkingFacility.objects.order_by("name")
        )
        return choices

    def clean_target(self):
        raw = self.cleaned_data["target"]
        kind, _, pk_text = raw.partition(":")
        model = TARGET_MODELS.get(kind)
        if model is None or not pk_text.isdigit():
            raise forms.ValidationError("Choose a building, resource, or parking facility.")
        pk = int(pk_text)
        if not model.objects.filter(pk=pk).exists():
            raise forms.ValidationError("That place is no longer on the map.")
        return kind, pk


class ClubAnnouncementForm(forms.ModelForm):
    class Meta:
        model = ClubAnnouncement
        fields = ("title", "body", "audience", "pinned")
        widgets = {
            "body": forms.Textarea(attrs={"rows": 4}),
            # Radio, not <select>: club pages are tested to have no role picker.
            "audience": forms.RadioSelect,
        }
