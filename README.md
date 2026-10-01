# Campus Compass

ITSC 4155 Group Project — UNC Charlotte

Live: https://campus-compass-hz5d.onrender.com

## Project overview

Campus Compass helps UNC Charlotte students find places on campus worth going to
right now — somewhere to sit out of the weather, food, a quiet spot to study,
parking, a vending machine, or a club event. Campus buildings and the resources
inside them both appear as icons on a map; tapping a building opens a panel
listing everything it contains.

Its distinguishing feature is **Near Me**, a weighted ranking function that
scores nearby resources against category priority, walking distance, and
availability reported by other students. That ranking, not the map, is the
project's computational component.

Registered clubs can post events tied to a location, with registration,
capacity limits and waitlists.

## Problem statement

Students often need a place to go with only a few minutes to find it — between
classes, before a shift, waiting out weather. That information is scattered
across university pages that are organised by department rather than by "where
can I go right now", and none of it reflects whether a place is actually
available at this moment.

Campus Compass puts it in one place, ranks it by what a student in a hurry
actually wants, and lets students keep it accurate for each other.

## Features

Implemented:

- Campus resources with categories, coordinates and photos, editable in the
  Django admin
- Buildings and parking facilities, with click-on-a-map coordinate entry in
  admin
- Hand-curated campus seed data (buildings, parking, resources, test accounts)
- Student reports of incorrect information, queued in Django admin, submitted
  from `/reports/new/` or from "Report incorrect information" on the map
- Student sign-in at `/accounts/login/` (seeded demo accounts after `seed_demo`)
- Campus map with building, resource, and parking-facility pins

Planned, in roughly build order:

- **Map, search and category filtering** — buildings, resources, and parking
  facility pins, with search grouped under buildings
- **Near Me ranked recommendations** — weighted by category tier, distance and
  recent availability reports, with a manual building selector when GPS is
  unavailable
- **Tips and availability reports** — students report whether a spot is empty,
  moderate or full, which feeds the ranking
- **Favourites** — save resources, buildings and parking facilities
- **Club registration and approval** — unique club names, admin review before a
  club becomes visible
- **Club roles and membership** — ranked roles with four permissions; officers
  can add members and students can request to join
- **Ownership transfer and succession** — presidents hand off voluntarily, and
  departures nominate the next-ranked member automatically
- **Events** — posted by approved clubs, tied to a location, with capacity,
  waitlists and members-only visibility
- **Notifications** — in-app bell for waitlist promotions, cancellations and
  club changes
- **Simulated parking occupancy** — availability that changes over the day,
  clearly labelled as simulated

Later, if time allows: walking ETA from a routing service, offline caching,
installable PWA, Center City campus.

## Technology stack

| Layer | Choice |
| --- | --- |
| Language | Python 3.12+ |
| Backend | Django 5.2 |
| Database | PostgreSQL 15+ |
| Frontend | Django templates + Leaflet.js |
| Map tiles | OpenStreetMap via Leaflet |
| Off-campus search | Google Places API |
| Hosting | Render, single deployment |
| Code quality | Black, Ruff, pre-commit, GitHub Actions |
| Testing | pytest, pytest-django |

Python and Django because the whole team already knows Python, and Django's
admin and auth cover the approval queues and accounts without custom work.
PostgreSQL because it pairs natively with Django and is what Render provides.
Leaflet rather than Google Maps for the base map because it needs no API key or
billing account, which keeps the one external key we do use narrow in scope.

## Local development

Requires **Python 3.12 or newer** — Django 5.2 will not install on older
versions.

```bash
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements-dev.txt
pre-commit install
cp .env.example .env          # SECRET_KEY and DEBUG=True are already set for local
python manage.py migrate
pytest                        # all tests should pass
python manage.py runserver
```

Leaving `DATABASE_URL` commented out in `.env` gives a zero-config SQLite start.
Local PostgreSQL is recommended for backend work and needs two easily-missed
grants — see [`docs/setup.md`](docs/setup.md), which also covers every
environment variable, the development tooling and deployment.

## Design reference

[`docs/pipeline/shared/mockups/design-reference.html`](docs/pipeline/shared/mockups/design-reference.html)
— open it in a browser. It shows every agreed screen with the reasoning behind
each decision, and works offline. Read it before building anything with a user
interface.

## Scrum team

| Role | Team member |
| --- | --- |
| Product Owner | Monkpeh |
| Scrum Master | Smriti Bhemireddy |
| Developer | Aditi Lakshminarayanan |
| Developer | Duyen Bachu |
| Developer | Joseph Watson |
| Developer | Marcus Conlon |

## How we work

Work is organised into sprints with planning, stand-ups, reviews and
retrospectives. Product Backlog Items are tracked as GitHub Issues.

The project board runs five lanes: **To Do → In Progress → Review → Test →
Done**. An issue is reassigned to a different developer at each handoff between
In Progress, Review and Test, so review is real rather than self-approval.

### Task groups

| Group | Owns |
| --- | --- |
| **A** | Models, business logic, ranking algorithm, event backend, occupancy simulation |
| **B** | Leaflet map, all UI templates, Events tab, notification bell |
| **C** | Seed data, import scripts, admin data-entry tooling, distance calculation |
| **D** | Club registration, membership, roles, reports, rate limiting |
| **E** | Lint, CI, tests, agent pipeline, deployment, releases, onboarding docs |

Event *backend* logic sits with Group A; the Events *tab and UI* sit with Group
B. Group D owns clubs and membership only.

### Branching

Feature branches off `main`, named `group-<letter>/phase<n>`, merged by pull
request. Pre-commit hooks format and lint before every commit; the same checks
run in CI on every pull request.

### AI-assisted development

A four-stage agent pipeline (architect → coder → tester → manager) in Claude
Code structures AI-assisted work, defined in `.claude/agents/`. Each task group
works from its own folder under `docs/pipeline/<group>/`, against the shared
build plan at [`docs/pipeline/shared/01-plan.md`](docs/pipeline/shared/01-plan.md).

Every team member is expected to understand any code produced on their behalf,
per the course's academic integrity policy.

## Project status

**Phase 1 complete.** The Django project is deployed on Render with PostgreSQL,
the `Category` and `Resource` models are in place, and lint, tests and CI are
running. Phase 2 — buildings, parking and real seed data — is next.

The full phase breakdown is in
[`docs/pipeline/shared/01-plan.md`](docs/pipeline/shared/01-plan.md).
