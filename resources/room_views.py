"""Study room pages (Phase 16): booking a slot, cancelling a booking, and "My bookings".

The rooms themselves are listed on the building page's Study rooms tab
(``building_page.rooms_tab_context``). Students cannot create or edit a room: that is the admin's.
Signed-out visitors see the rooms but not a Book button.
"""

from datetime import UTC, datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import rooms
from .email_gate import confirmed_email_required
from .models import Event, RoomBooking, StudyRoom
from .request_ids import positive_int
from .room_rules import DEMO_RESERVATION_LABEL, ROOM_MAX_SLOTS
from .student_forms import TipForm
from .student_views import _render_building

PICK_A_SLOT = "Pick a slot first."
SLOTS_NOT_ADJACENT = "Pick slots that are right next to each other."


def booking_error_message(error: ValidationError) -> str:
    return " ".join(error.messages)


def parse_slot_choice(values: list[str]) -> tuple[datetime, int]:
    """``(first start, number of slots)`` for the slot chips a student ticked.

    Raises ``ValidationError`` for nothing ticked, a value that is not a time, too many, or two
    that are not next to each other. Whether the times are real slots is ``book_room``'s to say.
    """
    if not values:
        raise ValidationError(PICK_A_SLOT)
    try:
        starts = [datetime.fromisoformat(value) for value in values]
    except ValueError:
        raise ValidationError(rooms.NOT_A_SLOT) from None
    if any(start.tzinfo is None for start in starts) or len(set(starts)) != len(starts):
        raise ValidationError(rooms.NOT_A_SLOT)
    if len(starts) > ROOM_MAX_SLOTS:
        raise ValidationError(rooms.BAD_SLOT_COUNT)
    starts.sort()
    if (
        len(starts) == 2
        and starts[1].astimezone(UTC) - starts[0].astimezone(UTC) != rooms.SLOT_LENGTH
    ):
        raise ValidationError(SLOTS_NOT_ADJACENT)
    return starts[0], len(starts)


def _rooms_tab_url(building_id: int, day: str = "") -> str:
    suffix = f"&day={day}" if day else ""
    return f"{reverse('building_detail', args=[building_id])}?tab=rooms{suffix}#tabs"


@login_required
@require_POST
@confirmed_email_required
def room_book(request, pk):
    """Book the slots ticked on one room's form. A refusal shows on that room's row."""
    room = get_object_or_404(StudyRoom.objects.select_related("building"), pk=pk)
    day = request.POST.get("day", "")
    visibility = (
        Event.Visibility.FRIENDS_ONLY if request.POST.get("friends_only") else Event.Visibility.OPEN
    )
    try:
        first, count = parse_slot_choice(request.POST.getlist("slot"))
        booking = rooms.book_room(
            request.user,
            room,
            first,
            count,
            title=request.POST.get("title", ""),
            visibility=visibility,
        )
    except ValidationError as error:
        join_links = {}
        if rooms.SLOT_TAKEN in error.messages:
            # Someone booked it first. If their session is one this student may join, offer it.
            taken = rooms.session_for_slot(room, first, count, request.user)
            if taken is not None:
                join_links[room.pk] = {
                    "url": reverse("event_detail", args=[taken.pk]),
                    "title": taken.title,
                }
        return _render_building(
            request,
            room.building,
            TipForm(building=room.building),
            room_form_state={
                "day": day,
                "errors": {room.pk: booking_error_message(error)},
                "picked": {room.pk: set(request.POST.getlist("slot"))},
                "join_links": join_links,
            },
        )
    messages.success(request, f"Booked: {rooms.describe_booking(booking)}.")
    return redirect(_rooms_tab_url(room.building_id, day))


@login_required
@require_POST
@confirmed_email_required
def room_booking_move(request, pk):
    """Move the student's own booking (and its session) to the slot picked on ``room``'s row. If
    the new slot is gone nothing changes, and the refusal shows on that room's row."""
    booking = get_object_or_404(
        RoomBooking.objects.select_related("room", "room__building"), pk=pk, user=request.user
    )
    room = get_object_or_404(
        StudyRoom.objects.select_related("building"), pk=positive_int(request.POST.get("room")) or 0
    )
    day = request.POST.get("day", "")
    try:
        first, count = parse_slot_choice(request.POST.getlist("slot"))
        if count != 1:
            raise ValidationError("Pick the slot your booking should start at.")
        moved = rooms.move_booking(request.user, booking, room, first)
    except ValidationError as error:
        return _render_building(
            request,
            room.building,
            TipForm(building=room.building),
            room_form_state={
                "day": day,
                "errors": {room.pk: booking_error_message(error)},
                "picked": {},
                "move": booking.pk,
            },
        )
    messages.success(request, f"Moved: {rooms.describe_booking(moved)}.")
    return redirect(_rooms_tab_url(room.building_id, day))


@login_required
@require_POST
def room_booking_cancel(request, pk):
    booking = get_object_or_404(
        RoomBooking.objects.select_related("room", "room__building"), pk=pk, user=request.user
    )
    try:
        rooms.cancel_booking(booking, request.user)
    except ValidationError as error:
        messages.error(request, booking_error_message(error))
    else:
        messages.success(request, f"Cancelled: {rooms.describe_booking(booking)}.")
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        target = reverse("my_room_bookings")
    return redirect(target)


@login_required
def my_room_bookings(request):
    """Everything the student has booked that has not ended, across buildings."""
    return render(
        request,
        "resources/my_room_bookings.html",
        {
            "my_study_rooms": rooms.my_study_rooms(request.user),
            "demo_label": DEMO_RESERVATION_LABEL,
        },
    )
