"""The sign-up form (Phase 19h).

Server-side validation for ``/signup/``: a 3-30 character username of letters, numbers and
underscores, unique ignoring case; an email on an allowed campus domain (exact domain, not a
subdomain), unique ignoring case; and Django's password validators, which require 10 characters
(``AUTH_PASSWORD_VALIDATORS``, the same list every other password change uses). The username rule
is for new sign-ups only: seeded names such as ``test-0001`` keep working. The form's checks are
for friendly messages; the database's lower() unique indexes decide a race (``create_student``).
"""

from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.core.validators import RegexValidator

from .accounts import EMAIL_TAKEN, USERNAME_TAKEN, allowed_email_domains, email_domain_allowed

USERNAME_RULE = "Use 3 to 30 letters, numbers or underscores."
PASSWORDS_DIFFER = "The two passwords don't match."


def _domains_phrase() -> str:
    if "*" in allowed_email_domains():
        return "valid"  # any domain is allowed (testing only), so there is none to name
    domains = [f"@{domain}" for domain in allowed_email_domains()]
    if len(domains) == 1:
        return domains[0]
    return ", ".join(domains[:-1]) + " or " + domains[-1]


def validate_campus_email(address, *, exclude_user=None) -> str:
    """``address`` lowercased, if it is on an allowed campus domain (the exact domain, so
    ``a@mail.charlotte.edu`` and ``a@x.com@charlotte.edu`` tricks both fail) and no other account
    has it (ignoring case). Raises ``forms.ValidationError`` with the message to show."""
    email = address.strip().lower()
    if "@" not in email or not email_domain_allowed(email.rpartition("@")[2]):
        raise forms.ValidationError(f"Use your {_domains_phrase()} email.")
    others = get_user_model().objects.filter(email__iexact=email)
    if exclude_user is not None:
        others = others.exclude(pk=exclude_user.pk)
    if others.exists():
        raise forms.ValidationError(EMAIL_TAKEN)
    return email


class SignupForm(forms.Form):
    first_name = forms.CharField(label="First name", max_length=150)
    last_name = forms.CharField(label="Last name", max_length=150)
    middle_name = forms.CharField(label="Middle name", max_length=60, required=False)
    username = forms.CharField(
        label="Username",
        max_length=30,
        validators=[RegexValidator(r"^[A-Za-z0-9_]{3,30}$", USERNAME_RULE)],
        error_messages={"max_length": USERNAME_RULE},
        help_text="This is what you log in with. Letters, numbers and underscores.",
        widget=forms.TextInput(attrs={"autocomplete": "username"}),
    )
    email = forms.EmailField(
        label="UNCC email",
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )
    password1 = forms.CharField(
        label="Password",
        strip=False,
        help_text="At least 10 characters.",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    password2 = forms.CharField(
        label="Confirm password",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].help_text = f"Use your {_domains_phrase()} address."

    def clean_username(self):
        username = self.cleaned_data["username"]
        if get_user_model().objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(USERNAME_TAKEN)
        return username

    def clean_email(self):
        return validate_campus_email(self.cleaned_data["email"])

    def clean(self):
        cleaned = super().clean()
        password1 = cleaned.get("password1")
        password2 = cleaned.get("password2")
        if password1 and password2 and password1 != password2:
            self.add_error("password2", PASSWORDS_DIFFER)
            return cleaned
        if password1:
            candidate = get_user_model()(
                username=cleaned.get("username", ""),
                first_name=cleaned.get("first_name", ""),
                last_name=cleaned.get("last_name", ""),
                email=cleaned.get("email", ""),
            )
            try:
                password_validation.validate_password(password1, user=candidate)
            except forms.ValidationError as error:
                self.add_error("password1", error)
        return cleaned
