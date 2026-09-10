# Campus Compass

ITSC 4155 Group Project — UNC Charlotte

## Project Overview

Campus Compass is a campus resource web application that helps UNC Charlotte students quickly find useful resources around campus. Students will be able to use an interactive, icon-based map to locate resources such as quiet study areas, places to rest, food and vending locations, parking, charging spots, and club events.

A major planned feature is a **Near Me** recommendation system — the project's core computational component. Near Me will recommend and rank nearby resources based on factors such as the student's location, distance, resource category priority (rest/shelter spots first, then food, then everything else), and recent crowd-reported availability. If GPS permission is unavailable, students will be able to manually select a campus building as their location.

Campus Compass is delivered as a Progressive Web App (PWA) — installable to a phone's home screen without requiring native iOS/Android development or app store review.

## Problem Statement

UNC Charlotte students often need to find campus resources quickly, such as a quiet place to study, nearby food, parking, or a charging spot. That information is currently spread across multiple sources, and it can be difficult to know which options are closest, currently available, or relevant to a student's location.

Campus Compass aims to address this problem by providing a single web application where students can discover, filter, and rank campus resources. The application is intended to reduce the time spent searching for resources and to support more informed decisions through location-based recommendations and student-reported availability.

## Planned Features

The following features are planned for Campus Compass. These items describe intended functionality and are not yet implemented.

- **Interactive campus resource map:** Display campus resources on a map, with a distinct icon per category, so students can visually locate study areas, rest spots, food and vending locations, parking, charging spots, and club events.
- **Search and category filtering:** Allow students to search for resources and filter results by category.
- **Near Me ranked recommendations:** Recommend and rank nearby resources based on student location, distance, resource category priority, and recent crowd-reported availability. If GPS permission is unavailable, students will be able to manually select a campus building.
- **Student tips and availability reports:** Allow students to share tips and report current availability for campus resources, with rate limiting to prevent abuse.
- **Favorites:** Allow students to save resources they want to find again later.
- **Reporting incorrect resource information:** Allow students to flag resource details that appear inaccurate so the information can be reviewed by an admin. Conflicting reports on the same resource are all retained, not auto-merged.
- **Vending machine and charging spot locations:** Include vending machines and charging spots as discoverable campus resources, including which floor they're on where applicable. Starts as a team-sourced list and grows over time.
- **Club registration:** Allow clubs to register through the application, with a unique (case-insensitive) club name enforced at registration. Registration creates a President role for the submitter automatically.
- **Club officer roles:** Allow a club president to create custom titled roles (e.g. "Treasurer") and assign members to them with a chosen subset of a fixed set of permissions (post events, edit club info, manage members, approve members).
- **Club ownership transfer:** Allow a club president to transfer leadership to another current member — for example, when they graduate — with an admin override available if a president becomes inactive.
- **Admin approval for club registrations:** Require administrator review and approval before a club registration becomes visible to students.
- **Club event posting:** Allow approved clubs to post events tied to a map location, discoverable on the map and in an Events view.
- **Admin issue review:** Give admins a queue of flagged resource reports to review and resolve.

Planned for later phases, should time allow:
- **Walking ETA:** Show estimated walking time to a resource, alongside distance.
- **Admin analytics:** A basic view showing the most-favorited and most-viewed resources.

## Technology Stack

| Layer | Choice |
| --- | --- |
| Language | Python |
| Backend framework | Django |
| Database | PostgreSQL |
| Frontend | Django server-rendered templates + Leaflet.js |
| Hosting | Render (single deployment) |
| Code quality | Black (formatter), Ruff (linter), pre-commit, GitHub Actions CI |
| Testing | pytest, pytest-django |

Python and Django were chosen because the whole team already knows Python, and Django's built-in admin panel and auth system cover much of the project's account and approval-flow needs without custom-building them. PostgreSQL pairs natively with Django and supports geospatial queries for the Near Me ranking engine. Leaflet.js was chosen over a React frontend to keep the learning curve low given mixed JavaScript experience across the team. Render was chosen for hosting since it requires no dedicated DevOps experience and offers a free tier suitable for this project.

## Local Development

Quick start from a fresh clone:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then edit .env: set SECRET_KEY, and DEBUG=True for local dev
python manage.py migrate
python manage.py runserver
```

Leaving `DATABASE_URL` commented out in `.env` gives a zero-config SQLite start,
which is all you need to run the app locally. To use local PostgreSQL instead
(recommended before signing off backend work), see [`docs/setup.md`](docs/setup.md).

Open http://127.0.0.1:8000/ for the placeholder landing page and
http://127.0.0.1:8000/admin/ for the Django admin.

Full instructions — local PostgreSQL setup, the SQLite fallback, every
environment variable, and Render deployment steps — are in
[`docs/setup.md`](docs/setup.md).

## Scrum Team Roles

| Role | Team Member |
| --- | --- |
| Product Owner | Monkpeh |
| Scrum Master | Smriti Bhemireddy |
| Developer | Aditi Lakshminarayanan |
| Developer | Duyen Bachu |
| Developer | Joseph Watson |
| Developer | Marcus Conlon |

## Agile/Scrum Development Approach

The team will use Scrum throughout development. Work will be organized into sprints, with regular planning, stand-ups, reviews, and retrospectives to keep progress visible and aligned with course and product goals.

Product Backlog Items will be tracked through **GitHub Issues**. Issues will represent planned work such as features, user stories, and tasks, and they will be used to manage the product backlog as the project moves from planning into implementation.

The GitHub Project board follows five lanes: **To Do → In Progress → Review → Test → Done**. An issue is reassigned to a different developer at each handoff between In Progress, Review, and Test, to ensure real review rather than self-approval.

### Task Groups

Work is organized into five task groups, so contributors can pick up related work consistently:

- **Group A — Backend & Core Logic:** data models, auth, the Near Me ranking algorithm, club role/permission logic
- **Group B — Frontend & Map:** Leaflet integration, icon rendering, search/filter UI, favorites and events views
- **Group C — Data & Seeding:** initial resource data, admin data-entry tooling, vending machine data, walking ETA
- **Group D — Club & Admin Workflows:** club registration/approval, event posting, issue review, rate limiting
- **Group E — Quality, Process & Deployment:** linting/CI setup, testing, the AI-assisted build pipeline, Render deployment

### AI-Assisted Development

The team uses a four-stage agent pipeline (architect → coder → tester → manager) in Claude Code to structure AI-assisted development, defined in `.claude/agents/`. Each task group works from its own namespaced folder under `docs/pipeline/<group>/`, referencing the shared build plan at `docs/pipeline/shared/01-plan.md`. Every team member is expected to understand any code an AI agent produces on their behalf, per the course's academic integrity policy.

## Current Project Status

Campus Compass is currently in the **planning and initial setup** stage. The product vision, feature set, tech stack, and development process are defined, and the initial GitHub Issues backlog and Scrum board are in place. Implementation of the features listed above has not yet begun.
