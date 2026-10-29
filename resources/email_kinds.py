"""The kinds of email the app sends (task 10), as the Email-Preview and Email-Settings-Calendar boards
list them. Each kind has a label and a line of help for the settings page, a group, and whether it is
on by default. Account kinds cannot be turned off.

Routine joins and leaves, votes, tips, reports and friend requests are never emailed: they are in-app
notifications only, so they have no kind here.
"""

from dataclasses import dataclass

ACCOUNT, EVENTS, CLUBS = "Account", "Events", "Clubs"
GROUPS = (ACCOUNT, EVENTS, CLUBS)


@dataclass(frozen=True)
class Kind:
    key: str
    group: str
    label: str
    help: str
    default_on: bool = True
    can_turn_off: bool = True
    listed: bool = True  # shown on the settings page


KINDS = {
    kind.key: kind
    for kind in (
        Kind(
            "verify_email",
            ACCOUNT,
            "Confirm email",
            "Sent only when you ask for it",
            can_turn_off=False,
        ),
        Kind(
            "password_reset",
            ACCOUNT,
            "Password reset",
            "Sent only when you ask for it",
            can_turn_off=False,
        ),
        Kind(
            "account_notice",
            ACCOUNT,
            "Account notices",
            "For example if your account is suspended",
            can_turn_off=False,
        ),
        Kind(
            "test",
            ACCOUNT,
            "Test email",
            "Sent by an administrator to check the setup",
            can_turn_off=False,
            listed=False,
        ),
        Kind(
            "registration",
            EVENTS,
            "Registration confirmation",
            "When you register or join a waitlist",
        ),
        Kind("waitlist_promotion", EVENTS, "Moved off the waitlist", "When a seat opens for you"),
        Kind(
            "reminder_hour",
            EVENTS,
            "Reminder 1 hour before",
            "For events you registered for",
        ),
        Kind(
            "reminder_day",
            EVENTS,
            "Reminder the day before",
            "Off by default",
            default_on=False,
        ),
        Kind(
            "event_changed",
            EVENTS,
            "Cancelled, changed or removed",
            "When an event you joined changes or you're removed",
        ),
        Kind(
            "club_requests",
            CLUBS,
            "Requests and nominations",
            "Join request answered, club approved, presidency nomination",
        ),
        Kind(
            "club_leader_suspended",
            CLUBS,
            "A club leader is suspended",
            "When another leader of your club is suspended, and when they are back",
        ),
        Kind(
            "club_invite",
            CLUBS,
            "Club invitations",
            "When an officer invites you to join a club",
        ),
        Kind(
            "club_announcements",
            CLUBS,
            "Pinned announcements from my clubs",
            "Off by default",
            default_on=False,
        ),
    )
}


def kind_for(key):
    """The ``Kind`` called ``key``; an unknown key is a bug in the caller, so it raises."""
    try:
        return KINDS[key]
    except KeyError:
        raise ValueError(
            f"Unknown email kind {key!r}; add it to resources/email_kinds.py"
        ) from None


def listed_by_group():
    """``[(group, [Kind, ...]), ...]`` for the settings page, in board order."""
    return [
        (group, [kind for kind in KINDS.values() if kind.group == group and kind.listed])
        for group in GROUPS
    ]
