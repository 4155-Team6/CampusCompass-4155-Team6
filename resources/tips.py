"""Create tips, cast votes, and read back current signals.

Phase 5 Tasks 2-3 (A-1, A-2) built ``create_tip``/``latest_signals``. Phase
10 overhauls both and adds voting: a tip can now be an issue report, a
heads-up, a recommendation, or an accessibility note, not just an
availability signal; it attaches to a resource, a building, or both; and it
resolves itself (via votes) or expires on its own (via ``expires_at``,
compared to "now" at read time) with no scheduled job anywhere in this
module. ``Tip.status`` only ever moves ``active`` -> ``resolved`` here —
nothing in this module ever writes ``"expired"``; see ``Tip``'s own
docstring for why that's deliberate, not an oversight.

``create_tip`` and ``cast_vote`` are the only ways a ``Tip``/``TipVote`` row
should be created or changed from a view — ``Tip.save()`` already enforces
the structural invariants and the shared submission cap the same way
``register_club`` relies on ``Club.save()`` to, and ``cast_vote`` is the
only place the resolution rule and the confirm-extension rule run.
``latest_signals`` is the bulk read both ``ranking.py`` and ``map_payload()``
need, so scoring or listing N resources costs one query, not N.
"""

from datetime import timedelta
from typing import NamedTuple

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from resources.models import (
    TIP_AVAILABILITY_SIGNAL_REQUIRED,
    TIP_REQUIRES_RESOURCE_OR_BUILDING,
    Tip,
    TipVote,
)

UNKNOWN_TIP_TYPE = "Not a valid tip type."
UNKNOWN_FEED_CURSOR = "That page of tips is no longer available. Reload the feed."
FEED_LIMIT_TOO_SMALL = "limit must be at least 1."
UNKNOWN_AVAILABILITY_SIGNAL = "Not a valid availability signal."
UNKNOWN_VOTE_KIND = "Not a valid vote kind."
UNKNOWN_EXPIRY_PRESET = "Not a valid expiry choice."
TIP_ALREADY_RESOLVED = "This tip has already been marked resolved."
TIP_EXPIRED = "This tip has expired and can no longer be voted on."
ONLY_AUTHOR_OR_ADMIN_CAN_REACTIVATE = "Only the tip's author or a site admin can reactivate it."
TIP_NOT_RESOLVED = "Only a resolved tip can be reactivated."

# Phase 11 task 8: the tips feed's page size.
TIPS_FEED_DEFAULT_LIMIT = 20
TIPS_FEED_MAX_LIMIT = 50

# A resolved vote from someone other than the tip's author needs this many
# distinct voters (not counting the author) before the tip resolves on its
# own. The author's own resolved vote always resolves it immediately.
TIP_RESOLVE_THRESHOLD = 10

# Expiry presets an author can choose at creation time (master task 4);
# "default" resolves per tip_type from TIP_DEFAULT_LIFETIME below.
EXPIRY_PRESET_DEFAULT = "default"
EXPIRY_PRESET_24H = "24h"
EXPIRY_PRESET_1W = "1w"
EXPIRY_PRESET_NEVER = "never"
_VALID_EXPIRY_PRESETS = {
    EXPIRY_PRESET_DEFAULT,
    EXPIRY_PRESET_24H,
    EXPIRY_PRESET_1W,
    EXPIRY_PRESET_NEVER,
}


class TipLifetime(NamedTuple):
    """One tip type's lifetime rules. ``None`` means "does not apply": a recommendation never
    expires, so a confirm on one is a no-op (see ``_extend_expiry``)."""

    default: timedelta | None  # from creation
    extension: timedelta | None  # added by each user's first confirm
    maximum: timedelta | None  # hard cap from created_at that confirms cannot push past


# The one table (Phase 20g). Each user's confirm extends a tip at most once, and never past
# created_at + maximum; after that the tip expires and people can post a new one.
TIP_LIFETIMES = {
    Tip.TipType.AVAILABILITY: TipLifetime(
        timedelta(hours=3), timedelta(minutes=30), timedelta(hours=6)
    ),
    Tip.TipType.HEADS_UP: TipLifetime(timedelta(hours=24), timedelta(hours=24), timedelta(days=3)),
    Tip.TipType.ISSUE: TipLifetime(timedelta(days=4), timedelta(hours=24), timedelta(days=7)),
    Tip.TipType.ACCESSIBILITY: TipLifetime(
        timedelta(days=4), timedelta(hours=24), timedelta(days=7)
    ),
    Tip.TipType.RECOMMENDATION: TipLifetime(None, None, None),
}
# The same table, by column, for the code and tests that read one rule at a time.
TIP_DEFAULT_LIFETIME = {kind: rule.default for kind, rule in TIP_LIFETIMES.items()}
TIP_CONFIRM_EXTENSION = {kind: rule.extension for kind, rule in TIP_LIFETIMES.items()}
TIP_MAX_LIFETIME = {kind: rule.maximum for kind, rule in TIP_LIFETIMES.items()}

_VALID_TIP_TYPES = {choice for choice, _label in Tip.TipType.choices}
_VALID_SIGNALS = {choice for choice, _label in Tip.AvailabilitySignal.choices}
_VALID_VOTE_KINDS = {choice for choice, _label in TipVote.Kind.choices} - {TipVote.Kind.CLEARED}
# The kinds that are a vote; a "cleared" row is not (it only remembers an extension was given).
VOTE_KINDS_COUNTED = (TipVote.Kind.CONFIRM, TipVote.Kind.RESOLVED)


def resolve_expiry(tip_type: str, preset: str, *, now) -> "timezone.datetime | None":
    """``expires_at`` for a new or reactivated tip. ``preset`` is one of the
    four ``EXPIRY_PRESET_*`` values — ``"default"`` resolves per
    ``tip_type`` from ``TIP_DEFAULT_LIFETIME``; the other three are the same
    for every type (the author's explicit override, master task 4).
    """
    if preset not in _VALID_EXPIRY_PRESETS:
        raise ValidationError(UNKNOWN_EXPIRY_PRESET)
    if preset == EXPIRY_PRESET_NEVER:
        return None
    if preset == EXPIRY_PRESET_24H:
        return now + timedelta(hours=24)
    if preset == EXPIRY_PRESET_1W:
        return now + timedelta(weeks=1)
    lifetime = TIP_DEFAULT_LIFETIME.get(tip_type)
    return now + lifetime if lifetime else None


def is_expired(tip: Tip, *, now=None) -> bool:
    now = now or timezone.now()
    return tip.expires_at is not None and tip.expires_at <= now


def create_tip(
    *,
    user,
    tip_type,
    resource=None,
    building=None,
    availability_signal=None,
    text="",
    floor_room="",
    expiry_preset=EXPIRY_PRESET_DEFAULT,
) -> Tip:
    """Record one tip. ``resource``/``building`` are both optional but at
    least one is required; ``availability_signal`` is required only when
    ``tip_type`` is ``"availability"`` (and ignored otherwise — never
    stored for any other type, even if passed).

    Raises ``ValidationError`` for an unknown ``tip_type``, a missing
    resource/building, a missing signal on an availability tip, or an
    unknown ``expiry_preset``; raises ``SubmissionLimitExceeded`` (a
    ``ValidationError`` subclass) at the shared 25-per-7-days cap
    (``Tip.save`` enforces it, the same way ``Report``/``Club`` do).
    """
    if tip_type not in _VALID_TIP_TYPES:
        raise ValidationError(UNKNOWN_TIP_TYPE)
    if resource is None and building is None:
        raise ValidationError(TIP_REQUIRES_RESOURCE_OR_BUILDING)
    if tip_type == Tip.TipType.AVAILABILITY:
        if availability_signal is None:
            raise ValidationError(TIP_AVAILABILITY_SIGNAL_REQUIRED)
        if availability_signal not in _VALID_SIGNALS:
            raise ValidationError(UNKNOWN_AVAILABILITY_SIGNAL)
    else:
        availability_signal = None
    now = timezone.now()
    return Tip.objects.create(
        user=user,
        tip_type=tip_type,
        resource=resource,
        building=building,
        availability_signal=availability_signal,
        text=text.strip(),
        floor_room=floor_room.strip(),
        expires_at=resolve_expiry(tip_type, expiry_preset, now=now),
    )


CLEAR_VOTE = "clear"  # not a stored kind: it removes the user's vote (Phase 20f)


def cast_vote(*, user, tip: Tip, kind: str) -> TipVote | None:
    """Record or replace this user's vote on ``tip``. A second vote from
    the same user replaces the row (the unique ``(user, tip)`` constraint
    allows no other outcome) — never two rows. ``kind="clear"`` removes the user's vote (the
    "click your own highlighted arrow" action) and returns None.

    A user's confirm extends the expiry at most once per tip (``TipVote.extended_expiry``, which
    never resets), however they switch, clear, re-vote or double submit; see ``_extend_expiry``
    for the amount and the hard cap. A cleared vote that had extended the tip is kept as a
    ``cleared`` row so the extension cannot be earned twice; any other cleared vote is deleted.

    Raises ``ValidationError`` for an unknown ``kind``, or for voting
    (confirm or resolved, by anyone including the author) on a tip that's
    already resolved or has expired (checked at query time via
    ``is_expired`` — no stored "is this expired" flag to go stale).

    Locks the ``Tip`` row for the duration of the check-then-write — the
    same race-prevention pattern ``resources/clubs.py`` uses for club
    succession (BUG-12) and ``resources/events.py`` uses for the last seat
    at capacity: two users' ``resolved`` votes landing at the same moment
    must not both read "9 others" and both miss closing the tip at 10.
    """
    if kind not in _VALID_VOTE_KINDS and kind != CLEAR_VOTE:
        raise ValidationError(UNKNOWN_VOTE_KIND)
    with transaction.atomic():
        tip = Tip.objects.select_for_update().get(pk=tip.pk)
        if tip.status == Tip.Status.RESOLVED:
            raise ValidationError(TIP_ALREADY_RESOLVED)
        if is_expired(tip):
            raise ValidationError(TIP_EXPIRED)
        existing = TipVote.objects.filter(user=user, tip=tip).first()
        if kind == CLEAR_VOTE:
            if existing is not None:
                if existing.extended_expiry:
                    existing.kind = TipVote.Kind.CLEARED
                    existing.save(update_fields=["kind"])
                else:
                    existing.delete()
            return None
        if existing is None:
            existing = TipVote(user=user, tip=tip)
        existing.kind = kind
        if kind == TipVote.Kind.CONFIRM and not existing.extended_expiry:
            _extend_expiry(tip)
            existing.extended_expiry = True
        existing.save()
        if kind == TipVote.Kind.RESOLVED:
            _apply_resolution(tip, user)
        return existing


def _apply_resolution(tip: Tip, voter) -> None:
    """A resolved vote from the tip's own author closes it immediately;
    from anyone else, it only closes once TIP_RESOLVE_THRESHOLD distinct
    non-author voters have cast one — recomputed fresh from current
    TipVote rows every time, never a stored counter, so a changed or
    removed vote is reflected immediately, not stale.
    """
    if voter.pk == tip.user_id:
        tip.status = Tip.Status.RESOLVED
        tip.save(update_fields=["status"])
        return
    distinct_others = (
        TipVote.objects.filter(tip=tip, kind=TipVote.Kind.RESOLVED)
        .exclude(user_id=tip.user_id)
        .count()
    )
    if distinct_others >= TIP_RESOLVE_THRESHOLD:
        tip.status = Tip.Status.RESOLVED
        tip.save(update_fields=["status"])


def _extend_expiry(tip: Tip) -> None:
    """One user's first confirm: ``expires_at = min(max(expires_at, now) + extension,
    created_at + maximum)`` for the tip type (``TIP_LIFETIMES``). A tip that never expires, or a
    type with no extension (recommendation), is left alone, and a confirm never shortens an expiry
    the author chose that is already past the cap. Once the cap is reached the tip simply runs out
    and people can post a new one."""
    rule = TIP_LIFETIMES.get(tip.tip_type)
    if rule is None or rule.extension is None or tip.expires_at is None:
        return
    extended = max(tip.expires_at, timezone.now()) + rule.extension
    if rule.maximum is not None:
        extended = min(extended, tip.created_at + rule.maximum)
    if extended > tip.expires_at:
        tip.expires_at = extended
        tip.save(update_fields=["expires_at"])


def reactivate_tip(*, actor, tip: Tip) -> Tip:
    """The author or a site admin reactivates a resolved tip ("a later
    confirm does not reopen a tip; the author or an admin may reactivate
    it"). Resets ``expires_at`` to a fresh default-lifetime window from
    now — the old value may be long past, and reactivating with a stale
    expiry would make the tip vanish from active views again immediately.
    """
    if not (actor.pk == tip.user_id or getattr(actor, "is_staff", False)):
        raise ValidationError(ONLY_AUTHOR_OR_ADMIN_CAN_REACTIVATE)
    with transaction.atomic():
        tip = Tip.objects.select_for_update().get(pk=tip.pk)
        if tip.status != Tip.Status.RESOLVED:
            raise ValidationError(TIP_NOT_RESOLVED)
        tip.status = Tip.Status.ACTIVE
        tip.expires_at = resolve_expiry(tip.tip_type, EXPIRY_PRESET_DEFAULT, now=timezone.now())
        tip.save(update_fields=["status", "expires_at"])
        return tip


def latest_signals(resource_ids, *, now=None) -> dict:
    """``{resource_id: (signal, created_at)}`` for whichever of
    ``resource_ids`` have a current availability tip — ``tip_type ==
    "availability"``, ``status == "active"``, and not expired as of
    ``now``. Always exactly one query, regardless of how many ids are
    passed: ordering by ``(resource_id, -created_at)`` groups each
    resource's tips together with its newest first, so keeping only the
    first row seen per ``resource_id`` while iterating is enough — no
    per-resource query, no window function needed.

    Replaces the old time-boxed ``RECENT_WINDOW`` approach entirely:
    expiry is now the only "how current is this" rule.
    """
    now = now or timezone.now()
    rows = (
        Tip.objects.active(now=now)
        .filter(tip_type=Tip.TipType.AVAILABILITY, resource_id__in=resource_ids)
        .order_by("resource_id", "-created_at")
        .values_list("resource_id", "availability_signal", "created_at")
    )
    result = {}
    for resource_id, signal, created_at in rows:
        if resource_id not in result:
            result[resource_id] = (signal, created_at)
    return result


def _feed_cursor(before):
    """``(created_at, id)`` of the tip a feed page should continue after."""
    row = Tip.objects.filter(pk=before).values_list("created_at", "id").first()
    if row is None:
        raise ValidationError(UNKNOWN_FEED_CURSOR)
    return row


def tips_feed(
    *,
    viewer=None,
    tip_types=None,
    building_id=None,
    resource_id=None,
    before=None,
    limit=TIPS_FEED_DEFAULT_LIMIT,
    now=None,
) -> dict:
    """The tips feed: active, unexpired tips newest first, as plain JSON data.

    Reuses ``Tip.objects.active`` (status active and not past ``expires_at``)
    rather than re-deriving it, and never reads ``Notification``. Pages with a
    ``(created_at, id)`` cursor: pass the previous page's ``next_before`` as
    ``before``. ``limit`` is clamped to TIPS_FEED_MAX_LIMIT.

    Authors are not exposed: tips are anonymous everywhere in the app (owner
    decision), so ``author`` is always None and no user field is read.

    ``my_vote`` is the viewer's vote kind, or None for an anonymous viewer or
    no vote. Raises ValidationError for an unknown tip type, a limit below 1,
    or a ``before`` that is not a tip id. Costs at most three queries (cursor,
    tips with vote counts, the viewer's votes) however many tips exist.
    """
    now = now or timezone.now()
    if limit < 1:
        raise ValidationError(FEED_LIMIT_TOO_SMALL)
    limit = min(limit, TIPS_FEED_MAX_LIMIT)

    tips = (
        Tip.objects.active(now=now)
        .select_related("resource", "building")
        .annotate(
            confirm_count=Count("votes", filter=Q(votes__kind=TipVote.Kind.CONFIRM)),
            resolved_count=Count("votes", filter=Q(votes__kind=TipVote.Kind.RESOLVED)),
        )
        .order_by("-created_at", "-id")
    )
    if tip_types:
        tip_types = list(tip_types)
        unknown = [value for value in tip_types if value not in _VALID_TIP_TYPES]
        if unknown:
            valid = ", ".join(sorted(_VALID_TIP_TYPES))
            raise ValidationError(f"{UNKNOWN_TIP_TYPE} Choose from: {valid}.")
        tips = tips.filter(tip_type__in=tip_types)
    if building_id is not None:
        tips = tips.filter(building_id=building_id)
    if resource_id is not None:
        tips = tips.filter(resource_id=resource_id)
    if before is not None:
        created_at, tip_id = _feed_cursor(before)
        tips = tips.filter(Q(created_at__lt=created_at) | Q(created_at=created_at, id__lt=tip_id))

    page = list(tips[: limit + 1])
    has_more = len(page) > limit
    page = page[:limit]

    my_votes = {}
    if page and getattr(viewer, "is_authenticated", False):
        my_votes = dict(
            TipVote.objects.filter(
                user=viewer, tip_id__in=[tip.id for tip in page], kind__in=VOTE_KINDS_COUNTED
            ).values_list("tip_id", "kind")
        )

    return {
        "as_of": timezone.localtime(now).isoformat(),
        "items": [
            {
                "id": tip.id,
                "tip_type": tip.tip_type,
                "tip_type_label": tip.get_tip_type_display(),
                "text": tip.text,
                "floor_room": tip.floor_room,
                "availability_signal": tip.availability_signal,
                "resource": (
                    {"id": tip.resource_id, "name": tip.resource.name} if tip.resource_id else None
                ),
                "building": (
                    {"id": tip.building_id, "name": tip.building.name} if tip.building_id else None
                ),
                "author": None,
                "created_at": timezone.localtime(tip.created_at).isoformat(),
                "expires_at": (
                    timezone.localtime(tip.expires_at).isoformat() if tip.expires_at else None
                ),
                "confirm_count": tip.confirm_count,
                "resolved_count": tip.resolved_count,
                "my_vote": my_votes.get(tip.id),
            }
            for tip in page
        ],
        "has_more": has_more,
        "next_before": page[-1].id if has_more else None,
    }
