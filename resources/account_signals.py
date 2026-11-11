"""Every user gets a ``ProfileDetails`` row (with a Campus Compass ID) when first saved (19h), and a
session learns at sign-in whether it needs the "Confirm your email" banner (task 11)."""

from django.conf import settings
from django.contrib.auth.signals import user_logged_in
from django.db.models.signals import post_save, pre_delete
from django.dispatch import receiver

from .accounts import create_profile_for, remember_email_state


@receiver(post_save, sender=settings.AUTH_USER_MODEL, dispatch_uid="resources_user_profile_details")
def ensure_profile_details(sender, instance, created, raw, **kwargs):
    """Create the row for a newly created user. ``raw`` (``loaddata``) is skipped: a fixture brings
    its own rows, and creating one here would collide with them."""
    if created and not raw:
        create_profile_for(instance)


@receiver(user_logged_in, dispatch_uid="resources_remember_email_state")
def remember_email_state_at_login(sender, request, user, **kwargs):
    """Note at sign-in whether the "Confirm your email" banner is needed (``request`` is None for a
    login made without one, such as ``force_login`` in some tools)."""
    if request is not None and hasattr(request, "session"):
        remember_email_state(request, user)


@receiver(
    pre_delete, sender=settings.AUTH_USER_MODEL, dispatch_uid="resources_hosted_rooms_handover"
)
def hand_over_hosted_rooms(sender, instance, **kwargs):
    """Before an account is deleted (the admin, a bulk delete, a shell): a room session it hosts
    passes to the next member, or the room is freed, so the session is never left without a room; and
    its other open registrations are cancelled the normal way, so a waitlist moves up. The imports
    wait until they are needed (rooms and events use accounts)."""
    from . import events, rooms

    rooms.release_hosted_rooms(instance)
    events.leave_all_open_events(instance)
