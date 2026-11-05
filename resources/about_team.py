"""The people on the About page (/about/), in one list.

Names and Scrum roles only: no emails or personal links belong here. ``groups`` are letters of the
task groups in ``about_page.TASK_GROUPS``; ``in_charge`` is a short list of what each person owns.
``tests`` fail if an entry has a TODO, no role, no group or nothing in charge of.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Member:
    name: str
    role: str
    groups: tuple[str, ...]
    in_charge: tuple[str, ...]

    @property
    def initials(self) -> str:
        return "".join(part[0] for part in self.name.split()[:2]).upper()


TEAM = (
    Member(
        name="Monkpeh Karr",
        role="Product Owner",
        groups=("A", "E"),
        in_charge=(
            "Data models and business logic",
            "The Near Me ranking",
            "The event backend: registration, waitlists, visibility",
            "The simulated parking occupancy",
            "Bookable study rooms",
            "CI and testing, deployment on Render, releases",
            "The agent pipeline and docs",
            "Later: the full UI redesign, email verification and reminders, account "
            "suspensions, club invites and the calendar feed",
        ),
    ),
    Member(
        name="Duyen Bachu",
        role="Developer",
        groups=("A",),
        in_charge=(
            "The tip and favorite notifications",
            "Bookable study rooms",
            "Homepage",
            "The data models and the Django admin",
        ),
    ),
    Member(
        name="Smriti Bhemireddy",
        role="Scrum Master",
        groups=("D",),
        in_charge=(
            "Club registration and the approval queue",
            "Membership: join, leave, removal",
            "Roles and succession",
            "Reports with rate limiting and stale-report flags",
            "Club announcements",
            "Friendships and study sessions",
            "Student login and the report form",
        ),
    ),
    Member(
        name="Aditi Lakshminarayanan",
        role="Developer",
        groups=("C",),
        in_charge=(
            "Demo and resource seed data",
            "The Haversine distance helper",
            "The requirements audit",
            "The project README and Scrum roles",
        ),
    ),
    Member(
        name="Marcus Conlon",
        role="Developer",
        groups=("B",),
        in_charge=(
            "The PWA and navigation",
            "Ranking and nearby",
            "Profile and report pages",
            "The clubs pages, the club page tabs and the Manage tab",
            "Building access status and simulated parking availability on the map",
        ),
    ),
    Member(
        name="Tre Watson",
        role="Developer",
        groups=("B",),
        in_charge=(
            "The first campus map prototype",
            "The tips interface",
            "The rename of the map tab to Resources, and the event views",
            "The Near Me filter",
            "Theme switching",
        ),
    ),
)
