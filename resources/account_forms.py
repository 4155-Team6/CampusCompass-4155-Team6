"""The sign-up form (Phase 19h-1, Group B).

Server-side validation for ``/signup/`` per P19 19h: a 3-30 character
username of letters, numbers and underscores, unique ignoring case; a
UNCC email (``accounts.allowed_email_domains``), unique ignoring case; and
Django's password validators with a 10-character minimum. The minimum is
applied here only, so the shared ``AUTH_PASSWORD_VALIDATORS`` in settings.py
(Group E's) stays as it is (plan J-30). The username rule is for new
sign-ups only: seeded names such as ``test-0001`` keep working (plan J-35).
"""

from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.core.validators import RegexValidator

from .accounts import USERNAME_TAKEN, allowed_email_domains

SIGNUP_PASSWORD_VALIDATORS = password_validation.get_password_validators(
    [
        {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
        {
            "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
            "OPTIONS": {"min_length": 10},
        },
        {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
        {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
    ]
)

USERNAME_RULE = "Use 3 to 30 letters, numbers or underscores."
EMAIL_TAKEN = "An account already uses that email."
PASSWORDS_DIFFER = "The two passwords don't match."


def email_domain_error() -> str:
    """ "Use your @charlotte.edu or @uncc.edu email.", from the setting."""
    domains = [f"@{domain}" for domain in allowed_email_domains()]
    if len(domains) == 1:
        joined = domains[0]
    else:
        joined = ", ".join(domains[:-1]) + " or " + domains[-1]
    return f"Use your {joined} email."


class SignupForm(forms.Form):
    first_name = forms.CharField(label="First name", max_length=150)
    last_name = forms.CharField(label="Last name", max_length=150)
    middle_name = forms.CharField(label="Middle name", max_length=150, required=False)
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
        help_text="Use your @charlotte.edu or @uncc.edu address.",
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )
    password1 = forms.CharField(
        label="Password",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    password2 = forms.CharField(
        label="Confirm password",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        domains = " or ".join(f"@{domain}" for domain in allowed_email_domains())
        self.fields["email"].help_text = f"Use your {domains} address."

    def clean_username(self):
        username = self.cleaned_data["username"]
        if get_user_model().objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(USERNAME_TAKEN)
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        domain = email.rpartition("@")[2]
        if domain not in allowed_email_domains():
            raise forms.ValidationError(email_domain_error())
        if get_user_model().objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(EMAIL_TAKEN)
        return email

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
                password_validation.validate_password(
                    password1, user=candidate, password_validators=SIGNUP_PASSWORD_VALIDATORS
                )
            except forms.ValidationError as error:
                self.add_error("password1", error)
        return cleaned
