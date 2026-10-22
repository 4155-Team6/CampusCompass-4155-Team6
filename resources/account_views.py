"""Self-service sign-up (Phase 19h).

Log in stays ``StudentLoginView`` (wrapped with the per-IP limit in ``campus_compass/urls.py``).
This module adds only ``/signup/``. No email is sent: verification and password reset are out of
scope while the master plan lists email of any kind as out of scope (section 7).
"""

from django.contrib import messages
from django.contrib.auth import login
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render

from .account_forms import SignupForm
from .accounts import EMAIL_TAKEN, SIGNUP_BUSY, USERNAME_TAKEN, create_student
from .auth_rate_limit import limit_signup


@limit_signup
def signup(request):
    """``/signup/``: the "Create your account" form. A valid post creates the account with its
    Campus Compass ID, signs the student in and sends them to their Profile, where the ID is
    shown. A signed-in visitor is sent to their Profile instead. A race the form could not see
    (same username or email submitted at the same moment) comes back as a message on the form."""
    if request.user.is_authenticated:
        return redirect("profile")
    if request.method == "POST":
        form = SignupForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            try:
                user = create_student(
                    first_name=data["first_name"],
                    last_name=data["last_name"],
                    middle_name=data["middle_name"],
                    username=data["username"],
                    email=data["email"],
                    password=data["password1"],
                )
            except ValidationError as error:
                message = error.messages[0]
                field = {USERNAME_TAKEN: "username", EMAIL_TAKEN: "email"}.get(message)
                if message == SIGNUP_BUSY:
                    field = None
                form.add_error(field, message)
            else:
                login(request, user, backend="django.contrib.auth.backends.ModelBackend")
                messages.success(request, "Welcome to Campus Compass.")
                return redirect("profile")
    else:
        form = SignupForm()
    return render(request, "registration/signup.html", {"form": form})
