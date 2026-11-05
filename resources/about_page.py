"""The public About page (/about/): the team, how we worked and a timeline.

Static content, no database access: the page adds no queries beyond what the base template already
does. The people are in ``about_team.TEAM``. Milestone dates come from the merge history of the
repository (pull request merge dates) and from ``docs/pipeline/shared/01-plan.md``; none are invented.
"""

from django.shortcuts import render

from .about_team import TEAM

TASK_GROUPS = (
    ("A", "Models and business logic"),
    ("B", "Map and UI"),
    ("C", "Data and seeding"),
    ("D", "Clubs and moderation"),
    ("E", "CI, testing and deployment"),
)

BOARD_LANES = ("To Do", "In Progress", "Review", "Test", "Done")
PIPELINE_STAGES = ("Architect", "Coder", "Tester", "Manager")

# (when, title, what happened). Only finished work; dates are pull request merge dates.
MILESTONES = (
    (
        "3 Sep 2026",
        "Project set up",
        "The README and the Scrum team roles were committed, and the team agreed how to work.",
    ),
    (
        "10 Sep 2026",
        "Foundation",
        "Django, PostgreSQL and Render were set up, with the first models, the shared plan and "
        "the agent pipeline.",
    ),
    (
        "29 Sep 2026",
        "Campus map and Near Me",
        "The map of real campus buildings and resources was merged (the plan's midterm "
        "deliverable), together with the Near Me ranking.",
    ),
    (
        "30 Sep to 8 Oct 2026",
        "Clubs and events",
        "Club registration, membership, roles and succession, then events with registration, "
        "capacity and waitlists.",
    ),
    (
        "15 Oct 2026",
        "Tips, parking and study sessions",
        "Student tips that feed the ranking, the simulated parking occupancy, friends and "
        "study sessions.",
    ),
    (
        "22 to 23 Oct 2026",
        "UI redesign",
        "A new navigation, light and dark themes, and redesigned resource, building, events, "
        "study, clubs and profile pages.",
    ),
    (
        "25 to 28 Oct 2026",
        "Email and accounts",
        "Email confirmation and password reset, account suspensions, the calendar feed and "
        "club invites.",
    ),
    (
        "5 Nov 2026",
        "Bookable study rooms",
        "Students book study rooms in 30-minute slots; a booked slot is a study session its "
        "booker hosts.",
    ),
)

STILL_AHEAD = (
    "Feature freeze on 9 Nov 2026, then final submission and presentations on 16 Nov 2026."
)

SUMMARY = (
    "Campus Compass is a campus resource finder for UNC Charlotte, built as an installable web app "
    "(a PWA) by Team 6 for ITSC 4155 Software Development Projects. It helps students find a "
    "place to eat, study or rest, check parking, and discover clubs, events and study groups."
)


def about(request):
    return render(
        request,
        "resources/about.html",
        {
            "team": TEAM,
            "task_groups": TASK_GROUPS,
            "board_lanes": BOARD_LANES,
            "pipeline_stages": PIPELINE_STAGES,
            "milestones": MILESTONES,
            "still_ahead": STILL_AHEAD,
            "summary": SUMMARY,
        },
    )
