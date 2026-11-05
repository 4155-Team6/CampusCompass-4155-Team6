# Campus Compass

ITSC 4155 Group Project — UNC Charlotte (Team 6)

Live: https://campus-compass-hz5d.onrender.com

## What it is

Campus Compass helps UNC Charlotte students find a place on campus worth going to
right now: somewhere to sit out of the weather, food, a quiet spot to study,
parking, a vending machine, a club event or a study group. Buildings, resources,
parking and events appear on one map; tapping a pin opens a panel with what is
there, whether it is open, and how busy it is.

Its computational component is **Near Me**, a weighted ranking that scores nearby
resources by category priority, walking distance, whether the building is open
and the availability other students have reported. Every weight sits in one block
in `resources/ranking.py`.

## The problem

Students often have a few minutes to find somewhere to go: between classes,
before a shift, waiting out weather. That information is spread across university
pages organised by department rather than by "where can I go right now", and none
of it says whether a place is free at this moment. Campus Compass puts it in one
place, ranks it by what a student in a hurry wants, and lets students keep it
accurate for each other.

## Features

**Map and places**
- Leaflet map of buildings, resources, parking facilities and the coming week's
  events, with category chips, search grouped under buildings and a page of its
  own for every building and resource
- **Near Me**: ranked recommendations from your location, or from a building you
  pick when GPS is unavailable; Google/Apple Maps directions hand-off
- Building access: open-now status from door-access windows and the academic
  calendar (breaks, holidays, "changes soon")
- Simulated parking occupancy that moves over the day, always labelled "simulated"
- Showtimes for the Student Union Theater
- Works without JavaScript (a plain place list replaces the map) and installs as a
  PWA with an offline page

**Tips and reports**
- Students post tips on a place; the availability tip (Quiet, Moderate or Busy)
  feeds Near Me, a crowd dot on pins and pages, and the "Not full" filter
- Tips expire (three hours, extended by confirmations) and can be marked resolved
  by votes
- Reports of incorrect information go to a filterable admin queue with a stale flag

**Clubs and events**
- Club registration with admin approval, ranked roles with permissions, join
  requests, member management, voluntary ownership transfer and automatic
  succession when a president leaves
- Events posted by clubs, tied to a building or resource, with capacity, waitlists,
  invitations, friends-only visibility, cancel/reactivate and a calendar file
  (`.ics`) download
- Study groups hosted by students, with course tags, seats, a waitlist and
  reminders
- Bookable study rooms: staff publish rooms in a building, students book one or two
  30-minute slots in a row from the building's hours (up to 14 days ahead, 3 at a time).
  A booked slot is a study session: the first booker hosts it, others join from the
  slot grid, and it passes to the next member if the host leaves. The seeded rooms are
  labelled demos, not the library's real inventory
- Friends, a Saved page (favourite buildings, resources and parking), a profile and
  an in-app notification bell with live toasts

**For admins**: all models in the Django admin, a click-on-a-map coordinate picker,
and analytics.

Everything above is in the app now. What was left out is under
[Known limitations](#known-limitations).

## Technology stack

| Layer | Choice |
| --- | --- |
| Language | Python 3.12+ |
| Backend | Django 5.2 |
| Database | PostgreSQL 15+ (CI runs 18); SQLite for a zero-config local start |
| Frontend | Django templates, plain JavaScript, Leaflet.js |
| Map tiles | OpenStreetMap via Leaflet (no API key) |
| Hosting | Render: one web service, one Postgres database |
| Code quality | Black, Ruff, pre-commit, GitHub Actions |
| Testing | pytest, pytest-django |

Python and Django because the whole team already knows Python, and Django's admin
and auth cover the approval queues and accounts without custom work. PostgreSQL
because it pairs natively with Django and is what Render provides. Leaflet with
OpenStreetMap because it needs no API key or billing account, so the project has
no external key to leak or run out mid-demo.

## Run it locally

Requires **Python 3.12 or newer**; Django 5.2 will not install on older versions.

```bash
python3.12 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements-dev.txt
pre-commit install                # optional: format and lint on every commit
cp .env.example .env              # a bare copy works: DEBUG=True and SQLite
python manage.py migrate
python manage.py seed_demo --full # demo data; omit --full for a small seed
python manage.py runserver
```

Open http://127.0.0.1:8000/ and http://127.0.0.1:8000/map/.

**Sign in** at `/accounts/login/` as `test-0001` to `test-0010` with the password
`CampusCompass9!`. These are fictional accounts created by the seed. For
`/admin/`, create your own account:

```bash
python manage.py createsuperuser
```

**Run the checks** (what CI runs):

```bash
pytest                                  # the whole suite; takes several minutes
black --check . && ruff check .
python manage.py check
python manage.py makemigrations --check
```

Local PostgreSQL is recommended for backend work and needs two easily missed
grants. [`docs/setup.md`](docs/setup.md) covers that, every environment variable,
the demo-date commands and deployment.

## Useful commands

```bash
python manage.py seed_demo --full           # idempotent; build.sh runs it on every deploy
python manage.py check_seed_drift           # fails if the database no longer matches the seed
python manage.py roll_demo_dates --dry-run  # show which seed events would move forward
python manage.py rank_nearby Atkins --category Food --limit 5   # Near Me scores and inputs
python manage.py step_parking_occupancy     # move simulated parking numbers one step
python manage.py send_session_reminders     # notify people before a study session
python manage.py send_room_reminders        # notify students before a booked study room starts
python manage.py complete_past_events       # mark ended registrations as completed
```

## Known limitations

- **Study rooms are not the library's.** Campus Compass does not connect to the
  library's reservation system; the seeded rooms are labelled "Demo reservation (not
  an official booking)". Walk-in "studying here now" check-in is not built.

- **Parking numbers are simulated.** Every figure says so. They only move while
  `step_parking_occupancy` runs on a schedule (see `docs/setup.md`).
- **No email.** The app collects an address at sign-up but sends nothing, so there
  is no password reset or email verification. Sign-up checks the text of the
  address (`charlotte.edu` or `uncc.edu`) and does not verify it.
- **The demo password is shown on the login page**, on purpose, so anyone can try
  the app. Do not reuse it anywhere.
- **Uploaded photos do not survive a redeploy.** Render's disk is ephemeral;
  commit seed photos to the repo instead.
- **Sign-in and sign-up rate limits are per process.** They reset on every deploy
  and whenever the free service sleeps. The weekly limit on tips and reports counts
  database rows and is exact.
- **Free hosting.** The Render web service sleeps when idle, so the first request
  after a quiet spell is slow, and a free database can expire after a fixed period.
- **Not built:** bookable study rooms and walk-in presence, in-app walking routes
  or walking time, offline map caching, push notifications, resource edit history
  and the Center City campus. Directions open Google or Apple Maps instead.
- **Browser testing is manual.** The map script is checked by string-contract
  tests and hand-run browser passes; CI runs no browser.

## Design reference

[`docs/pipeline/shared/mockups/design-reference.html`](docs/pipeline/shared/mockups/design-reference.html)
shows the agreed screens with the reasoning behind each decision, and works
offline. The newer page designs are in [`docs/redesign/`](docs/redesign/).

## Documentation

| File | Contents |
| --- | --- |
| [`docs/setup.md`](docs/setup.md) | Local setup, databases, environment variables, deployment, demo dates |
| [`docs/demo-data-expansion.md`](docs/demo-data-expansion.md) | What `seed_demo --full` creates |
| [`docs/FEATURE_SWEEP.md`](docs/FEATURE_SWEEP.md) | Page-by-page inventory of what is built, by who can use it |
| [`docs/pipeline/shared/01-plan.md`](docs/pipeline/shared/01-plan.md) | The master build plan |

## Scrum team

| Role | Team member |
| --- | --- |
| Product Owner | Monkpeh Karr |
| Scrum Master | Smriti Bhemireddy |
| Developer | Aditi Lakshminarayanan |
| Developer | Duyen Bachu |
| Developer | Joseph Watson |
| Developer | Marcus Conlon |

## How we work

Work is organised into sprints with planning, stand-ups, reviews and
retrospectives. Product Backlog Items are tracked as GitHub Issues on a five-lane
board: **To Do → In Progress → Review → Test → Done**. An issue changes hands at
each step between In Progress, Review and Test, so review is never
self-approval.

Feature branches come off `main` and are merged by pull request. Pre-commit hooks
format and lint before every commit, and the same checks run in CI on every pull
request.

A four-stage agent pipeline (architect → coder → tester → manager) in Claude Code
structures AI-assisted work; the agents are defined in `.claude/agents/` and each
task group works from its folder under `docs/pipeline/<group>/`. Every team member
is expected to understand any code produced on their behalf, per the course's
academic integrity policy.
