"""Every user gets a ``ProfileDetails`` row (with a Campus Compass ID) when first saved (19h)."""

from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .accounts import create_profile_for


@receiver(post_save, sender=settings.AUTH_USER_MODEL, dispatch_uid="resources_user_profile_details")
def ensure_profile_details(sender, instance, created, raw, **kwargs):
    """Create the row for a newly created user. ``raw`` (``loaddata``) is skipped: a fixture brings
    its own rows, and creating one here would collide with them."""
    if created and not raw:
        create_profile_for(instance)
