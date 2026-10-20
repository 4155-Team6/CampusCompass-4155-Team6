"""Friendship request, accept, decline, and remove.

Group A's study-session code (Phase 14b) imports these two readers:

    from resources.friends import are_friends, friend_ids_of

``are_friends(a, b)`` is true only for an accepted row, either direction.
``friend_ids_of(user)`` is the other person's id on every accepted row
involving ``user``, suitable for ``created_by__in=friend_ids_of(user)``.
"""

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Case, F, IntegerField, Q, When

from resources.models import Friendship
from resources.notifications import notify

CANNOT_FRIEND_SELF = "You cannot send a friend request to yourself."
ALREADY_FRIENDS = "You are already friends."
NO_PENDING_REQUEST = "There is no pending friend request."
NOT_THE_ADDRESSEE = "Only the person who received the request can respond."
NOT_FRIENDS = "You are not friends."


def _pair(user_a, user_b):
    return Friendship.objects.filter(
        Q(requester=user_a, addressee=user_b) | Q(requester=user_b, addressee=user_a)
    ).first()


def _notify_request(requester, addressee):
    notify(
        user=addressee,
        type="friend",
        message=f"{requester.username} sent you a friend request.",
    )


def _notify_accepted(requester, addressee):
    notify(
        user=requester,
        type="friend",
        message=f"{addressee.username} accepted your friend request.",
    )


def _accept_row(row: Friendship) -> Friendship:
    row.status = Friendship.Status.ACCEPTED
    row.save(update_fields=["status"])
    _notify_accepted(row.requester, row.addressee)
    return row


def request_friendship(*, requester, addressee) -> Friendship:
    """Open a pending request, or accept if the other person already asked.

    Reuses a declined (or removed-via-decline) row instead of inserting a
    second pair. A concurrent insert for the same unordered pair is reported
    the same way as an existing row, not as a 500.
    """
    if requester.pk == addressee.pk:
        raise ValidationError(CANNOT_FRIEND_SELF)

    existing = _pair(requester, addressee)
    if existing is None:
        try:
            with transaction.atomic():
                row = Friendship.objects.create(
                    requester=requester,
                    addressee=addressee,
                    status=Friendship.Status.PENDING,
                )
            _notify_request(requester, addressee)
            return row
        except IntegrityError:
            existing = _pair(requester, addressee)

    if existing.status == Friendship.Status.ACCEPTED:
        raise ValidationError(ALREADY_FRIENDS)
    if existing.status == Friendship.Status.PENDING:
        if existing.requester_id == requester.pk:
            return existing
        return _accept_row(existing)

    existing.requester = requester
    existing.addressee = addressee
    existing.status = Friendship.Status.PENDING
    existing.save(update_fields=["requester", "addressee", "status"])
    _notify_request(requester, addressee)
    return existing


def accept_friendship(*, actor, other) -> Friendship:
    """The addressee accepts a pending request. The friendship is then mutual."""
    existing = _pair(actor, other)
    if existing is None or existing.status != Friendship.Status.PENDING:
        raise ValidationError(NO_PENDING_REQUEST)
    if existing.addressee_id != actor.pk:
        raise ValidationError(NOT_THE_ADDRESSEE)
    return _accept_row(existing)


def decline_friendship(*, actor, other) -> Friendship:
    """The addressee declines a pending request. They can be asked again later."""
    existing = _pair(actor, other)
    if existing is None or existing.status != Friendship.Status.PENDING:
        raise ValidationError(NO_PENDING_REQUEST)
    if existing.addressee_id != actor.pk:
        raise ValidationError(NOT_THE_ADDRESSEE)
    existing.status = Friendship.Status.DECLINED
    existing.save(update_fields=["status"])
    return existing


def remove_friendship(*, actor, other) -> Friendship:
    """Either friend ends an accepted friendship. Either can request again."""
    existing = _pair(actor, other)
    if existing is None or existing.status != Friendship.Status.ACCEPTED:
        raise ValidationError(NOT_FRIENDS)
    existing.status = Friendship.Status.DECLINED
    existing.save(update_fields=["status"])
    return existing


def are_friends(user_a, user_b) -> bool:
    """True once a Friendship between these two is status=accepted, in
    either direction (requester/addressee don't matter once accepted)."""
    if not getattr(user_a, "pk", None) or not getattr(user_b, "pk", None):
        return False
    if user_a.pk == user_b.pk:
        return False
    return Friendship.objects.filter(
        Q(requester=user_a, addressee=user_b) | Q(requester=user_b, addressee=user_a),
        status=Friendship.Status.ACCEPTED,
    ).exists()


def friend_ids_of(user):
    """User ids of every user with an accepted Friendship with ``user``,
    either direction. Used for bulk lookups where calling ``are_friends()``
    in a loop would be one query per candidate.
    """
    if not getattr(user, "pk", None):
        return Friendship.objects.none().values_list("requester_id", flat=True)
    return (
        Friendship.objects.filter(
            Q(requester=user) | Q(addressee=user),
            status=Friendship.Status.ACCEPTED,
        )
        .annotate(
            friend_id=Case(
                When(requester=user, then=F("addressee")),
                default=F("requester"),
                output_field=IntegerField(),
            )
        )
        .values_list("friend_id", flat=True)
    )
