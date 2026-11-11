"""Signals for study rooms.

Deleting an ``Event`` (the admin's Delete button, its bulk "delete selected" action, a queryset
delete, or the club that owns it) used to leave the room booking that held it confirmed: the
booking's ``event`` just became empty (SET_NULL), so the slot stayed taken with no session in it.
A session held in a room goes with its slot, so the booking is cancelled and the slot is free at
once. Anyone who deleted the session on purpose is not asked about the booking; the students
involved are told only if staff cancel the session or the booking the normal way (see ``rooms``).
"""

from django.db.models.signals import pre_delete
from django.dispatch import receiver

from .models import Event, RoomBooking


@receiver(pre_delete, sender=Event, dispatch_uid="resources_free_room_when_session_deleted")
def free_room_when_session_deleted(sender, instance, **kwargs):
    RoomBooking.objects.filter(event=instance, status=RoomBooking.Status.CONFIRMED).update(
        status=RoomBooking.Status.CANCELLED
    )
