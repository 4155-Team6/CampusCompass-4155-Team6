"""Forms for student-facing club registration, member add, and reports."""

from django import forms
from django.contrib.auth import get_user_model

from resources.clubs import DUPLICATE_CLUB_NAME_MESSAGE
from resources.models import (
    PROFILE_BIO_MAX,
    Building,
    Club,
    ClubAnnouncement,
    ParkingFacility,
    ProfileDetails,
    Report,
    Resource,
)

TARGET_MODELS = {
    Report.TargetType.BUILDING: Building,
    Report.TargetType.RESOURCE: Resource,
    Report.TargetType.PARKING: ParkingFacility,
}


class ClubRegistrationForm(forms.ModelForm):
    class Meta:
        model = Club
        fields = ("name",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The page's help line under the field (club_register.html) is read out with it.
        self.fields["name"].widget.attrs["aria-describedby"] = "club-name-help"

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


class ProfileDetailsForm(forms.ModelForm):
    """The optional intro (up to PROFILE_BIO_MAX characters) and the initials-avatar color. The
    color is one of the model's four token names; anything else is a form error. The intro is
    plain text: it is escaped wherever it is shown, never rendered as HTML."""

    class Meta:
        model = ProfileDetails
        fields = ("bio", "avatar_color")
        labels = {"bio": "Short intro", "avatar_color": "Avatar color"}
        help_texts = {"bio": f"Optional. Up to {PROFILE_BIO_MAX} characters."}
        widgets = {
            "bio": forms.Textarea(
                # The help line and the character count under the box (profile_edit.html) are read
                # out with it.
                attrs={"rows": 3, "maxlength": PROFILE_BIO_MAX, "aria-describedby": "id_bio-help"}
            ),
            "avatar_color": forms.RadioSelect,
        }

    def clean_bio(self):
        # One line of text: runs of spaces and line breaks become single spaces.
        return " ".join(self.cleaned_data["bio"].split())


class ClubAnnouncementForm(forms.ModelForm):
    """A new announcement: title, message and whether to pin it. Announcements are for members,
    so there is no audience choice."""

    class Meta:
        model = ClubAnnouncement
        fields = ("title", "body", "pinned")
        labels = {"body": "Message", "pinned": "Pin to top"}
        widgets = {"body": forms.Textarea(attrs={"rows": 4})}


class ClubAnnouncementEditForm(forms.ModelForm):
    """Editing a post changes its title and message only (pinning has its own buttons)."""

    class Meta:
        model = ClubAnnouncement
        fields = ("title", "body")
        labels = {"body": "Message"}
        widgets = {"body": forms.Textarea(attrs={"rows": 4})}


class ClubInfoForm(forms.ModelForm):
    """The Manage tab's club info form (Phase 18 task 9): the four fields a
    leader with ``can_edit_club_info`` may change. ``category`` keeps Django's
    default ``<select>``: the reference design shows a dropdown, and the club
    page's no-select test only rules out a role picker. The model's ``clean()``
    checks the contact email when the form validates."""

    class Meta:
        model = Club
        fields = ("description", "category", "contact_email", "meeting_info")
        labels = {
            "description": "Description",
            "category": "Category",
            "contact_email": "Contact email",
            "meeting_info": "When and where you meet",
        }
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}
