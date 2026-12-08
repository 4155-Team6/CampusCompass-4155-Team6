"""Forms for student-facing club registration, member add, and reports."""

from django import forms
from django.contrib.auth import get_user_model
from django.core.validators import URLValidator

from resources.clubs import DUPLICATE_CLUB_NAME_MESSAGE
from resources.models import (
    PROFILE_BIO_MAX,
    RECRUITING_NOTE_MAX,
    Building,
    Club,
    ClubAnnouncement,
    ParkingFacility,
    ProfileDetails,
    Report,
    Resource,
    club_website_problem,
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
    """Find the student to add by username, Campus Compass ID or full name.

    A username or a Campus Compass ID (digits) identifies one student. A full name is accepted
    only when exactly one student has it; otherwise the form says to use the username. The field
    keeps the name ``username`` for the existing routes and tests.
    """

    username = forms.CharField(max_length=150, label="Name, username or Campus Compass ID")

    def clean_username(self):
        text = " ".join(self.cleaned_data["username"].split())
        user_model = get_user_model()
        found = user_model.objects.filter(username__iexact=text).first()
        if found is None and text.isdigit():
            found = user_model.objects.filter(profile_details__campus_id=int(text)).first()
        if found is None:
            named = [
                user
                for user in user_model.objects.filter(is_active=True).exclude(first_name="")
                if f"{user.first_name} {user.last_name}".strip().lower() == text.lower()
            ]
            if len(named) > 1:
                raise forms.ValidationError(
                    "More than one student has that name. Use their username or Campus "
                    "Compass ID."
                )
            found = named[0] if named else None
        if found is None:
            raise forms.ValidationError("No student with that name, username or ID.")
        return found


class ReportForm(forms.Form):
    """Pick a building, resource, or parking facility, say what kind of problem it is, give it a
    short title and, if useful, more detail."""

    target = forms.ChoiceField(label="What needs a correction?")
    issue_type = forms.ChoiceField(
        label="What kind of problem?",
        choices=Report.IssueType.choices,
        widget=forms.RadioSelect,
        error_messages={"required": "Choose what kind of problem it is."},
    )
    title = forms.CharField(
        label="Title",
        max_length=Report.TITLE_MAX,
        widget=forms.TextInput(attrs={"aria-describedby": "report-title-count"}),
        error_messages={"required": "Give the problem a short title."},
    )
    description = forms.CharField(
        label="More detail (optional)",
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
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

    def clean_title(self):
        # One line: it is shown in lists.
        return " ".join(self.cleaned_data["title"].split())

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
    """The Manage tab's club info form (Phase 18 task 9): the fields a leader with
    ``can_edit_club_info`` may change. ``category`` keeps Django's default ``<select>``: the
    reference design shows a dropdown, and the club page's no-select test only rules out a role
    picker. The model's ``clean()`` checks the contact email when the form validates.

    ``website`` must be an https:// address (anything else could not be linked safely);
    ``recruiting`` and its note (up to ``RECRUITING_NOTE_MAX`` characters) say the club is
    accepting members, shown on the club page and on its card in Clubs.
    """

    website = forms.CharField(
        required=False,
        max_length=200,
        label="Club website",
        help_text="Optional. Must start with https://. Shown as a link on the club page.",
    )

    class Meta:
        model = Club
        fields = (
            "description",
            "category",
            "contact_email",
            "meeting_info",
            "website",
            "recruiting",
            "recruiting_note",
        )
        labels = {
            "description": "Description",
            "category": "Category",
            "contact_email": "Contact email",
            "meeting_info": "When and where you meet",
            "recruiting": "Accepting new members",
            "recruiting_note": "Note for people who want to join",
        }
        help_texts = {
            "recruiting_note": (
                f"Optional note, up to {RECRUITING_NOTE_MAX} characters. Shown to everyone on "
                "the club page and on its card in Clubs."
            ),
        }
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "recruiting_note": forms.TextInput(
                attrs={"maxlength": RECRUITING_NOTE_MAX, "aria-describedby": "recruiting-help"}
            ),
        }

    def clean_website(self):
        value = (self.cleaned_data.get("website") or "").strip()
        problem = club_website_problem(value)
        if problem:
            raise forms.ValidationError(problem)
        if value:
            try:
                URLValidator(schemes=["https"])(value)
            except forms.ValidationError as error:
                raise forms.ValidationError(
                    "That does not look like a web address. Use the form https://example.org."
                ) from error
        return value

    def clean_recruiting_note(self):
        return " ".join((self.cleaned_data.get("recruiting_note") or "").split())
