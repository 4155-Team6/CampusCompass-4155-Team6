"""Who to forward a problem report to (Phase 11 task 9, Group A).

A Report points at a building, resource or parking facility by
(target_type, target_id). Buildings and parking facilities carry an admin-set
contact; a resource uses its building's. This module resolves that contact and
builds the ``mailto:`` link the admin report queue shows. The app never sends
email itself, and contacts are admin-only: nothing here feeds a student-facing
page or JSON.
"""

from datetime import date
from typing import NamedTuple
from urllib.parse import quote

from .models import (
    Building,
    ClubAnnouncement,
    ParkingFacility,
    Report,
    Resource,
    contact_email_problem,
)

# Keeps the whole mailto: link, counted after percent-encoding, at or under the
# ~2,000 character limit some mail clients and browsers enforce.
MAX_MAILTO_LENGTH = 1999  # the plan's criterion is "under 2,000"
MAX_SUBJECT_ENCODED_LENGTH = 300
ELLIPSIS = "\u2026"


class TargetContact(NamedTuple):
    """The contact for one report target.

    ``source`` is "building", "parking", "resource_building" (a resource's
    building's contact) or "none" (a standalone resource, which has no
    contact of its own). A building or facility whose contact fields are all
    blank still has a source of "building" / "parking"; use ``has_contact``.
    """

    target_label: str
    name: str
    email: str
    phone: str
    source: str

    @property
    def has_contact(self) -> bool:
        return bool(self.name or self.email or self.phone)


def _from_building(building: Building, *, label: str, source: str) -> TargetContact:
    return TargetContact(
        target_label=label,
        name=building.contact_name,
        email=building.contact_email,
        phone=building.contact_phone,
        source=source,
    )


def _from_resource(resource: Resource) -> TargetContact:
    """Contact for a resource; ``resource.building`` must be loaded."""
    if resource.building is None:
        return TargetContact(resource.name, "", "", "", "none")
    return _from_building(resource.building, label=resource.name, source="resource_building")


def _from_parking(facility: ParkingFacility) -> TargetContact:
    return TargetContact(
        target_label=facility.name,
        name=facility.contact_name,
        email=facility.contact_email,
        phone=facility.contact_phone,
        source="parking",
    )


def contact_for_target(target_type: str, target_id: int) -> TargetContact | None:
    """The contact for a Report-style (target_type, target_id).

    building -> that Building; parking -> that ParkingFacility; resource ->
    its building's contact (source "resource_building"), or an empty contact
    (source "none") for a standalone resource. None when the target row no
    longer exists, or the target type is unknown.
    """
    if target_type == Report.TargetType.BUILDING:
        building = Building.objects.filter(pk=target_id).first()
        return (
            _from_building(building, label=building.name, source="building") if building else None
        )
    if target_type == Report.TargetType.PARKING:
        facility = ParkingFacility.objects.filter(pk=target_id).first()
        return _from_parking(facility) if facility else None
    if target_type == Report.TargetType.RESOURCE:
        resource = Resource.objects.select_related("building").filter(pk=target_id).first()
        return _from_resource(resource) if resource else None
    if target_type == Report.TargetType.ANNOUNCEMENT:
        announcement = ClubAnnouncement.objects.filter(pk=target_id).first()
        if announcement is None:
            return None
        return TargetContact(announcement.title, "", "", "", "none")
    return None


def contacts_for_reports(reports) -> dict[tuple[str, int], TargetContact | None]:
    """Contacts for many reports with one query per target type.

    Returns {(target_type, target_id): TargetContact | None}; None means the
    target no longer exists. Used by the admin report list so it does not
    issue one lookup per row.
    """
    wanted: dict[str, set[int]] = {}
    for report in reports:
        wanted.setdefault(report.target_type, set()).add(report.target_id)

    found: dict[tuple[str, int], TargetContact | None] = {
        (target_type, target_id): None for target_type, ids in wanted.items() for target_id in ids
    }
    if ids := wanted.get(Report.TargetType.BUILDING):
        for building in Building.objects.filter(pk__in=ids):
            found[(Report.TargetType.BUILDING, building.pk)] = _from_building(
                building, label=building.name, source="building"
            )
    if ids := wanted.get(Report.TargetType.PARKING):
        for facility in ParkingFacility.objects.filter(pk__in=ids):
            found[(Report.TargetType.PARKING, facility.pk)] = _from_parking(facility)
    if ids := wanted.get(Report.TargetType.RESOURCE):
        for resource in Resource.objects.select_related("building").filter(pk__in=ids):
            found[(Report.TargetType.RESOURCE, resource.pk)] = _from_resource(resource)
    if ids := wanted.get(Report.TargetType.ANNOUNCEMENT):
        for announcement in ClubAnnouncement.objects.filter(pk__in=ids):
            found[(Report.TargetType.ANNOUNCEMENT, announcement.pk)] = TargetContact(
                announcement.title, "", "", "", "none"
            )
    return found


def _quote(text: str) -> str:
    return quote(text, safe="")


def _truncate_encoded(text: str, budget: int) -> str:
    """``text`` cut on a character boundary so ``_quote`` of the result is at
    most ``budget`` characters, with a trailing ellipsis when anything was cut.
    A character is never split, so an escape is never cut mid-way."""
    if len(_quote(text)) <= budget:
        return text
    room = budget - len(_quote(ELLIPSIS))
    kept, used = [], 0
    for char in text:
        size = len(_quote(char))
        if used + size > room:
            break
        kept.append(char)
        used += size
    return "".join(kept) + ELLIPSIS


def report_mailto(contact: TargetContact, description: str, *, reported_on: date) -> str:
    """A ``mailto:`` link that forwards a report, or "" without a usable email.

    Subject and body are percent-encoded with ``safe=""`` so a newline, ``&``
    or ``?`` in a report cannot inject a mail header or a second parameter.
    The description is cut by its *encoded* length so the whole link stays at
    most MAX_MAILTO_LENGTH characters whatever it contains (emoji and
    newlines encode to 9 to 12 characters each). A stored address that fails
    ``contact_email_problem`` yields no link rather than a malformed one. The
    reporter's username and email are never included.
    """
    if not contact.email or contact_email_problem(contact.email):
        return ""
    subject = _truncate_encoded(
        f"Campus Compass report: {contact.target_label}", MAX_SUBJECT_ENCODED_LENGTH
    )
    footer = f"\n\nReported through Campus Compass on {reported_on.isoformat()}."
    prefix = f"mailto:{contact.email}?subject={_quote(subject)}&body="
    budget = MAX_MAILTO_LENGTH - len(prefix) - len(_quote(footer))
    body = _truncate_encoded(description, max(budget, len(_quote(ELLIPSIS)))) + footer
    return prefix + _quote(body)
