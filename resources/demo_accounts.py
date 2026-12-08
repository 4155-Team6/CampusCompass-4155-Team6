"""Which accounts are the study-group demo's own (``seed_study_demo``).

There is no flag on the user model: a demo account is one with a demo username prefix, no email and
no usable password. All three are required, so a student who signs up with such a name (and so has
an email and a password) is never treated as a demo account.
"""

DEMO_HOST_PREFIX = "demo_host_"
DEMO_ATTENDEE_PREFIX = "demo_attendee_"


def is_demo_account(user) -> bool:
    return (
        user.username.startswith((DEMO_HOST_PREFIX, DEMO_ATTENDEE_PREFIX))
        and not user.email
        and not user.has_usable_password()
    )
