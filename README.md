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

### The problem

Students often have a few minutes to find somewhere to go: between classes,
before a shift, waiting out weather. That information is spread across university
pages organised by department rather than by "where can I go right now", and none
of it says whether a place is free at this moment. Campus Compass puts it in one
place, ranks it by what a student in a hurry wants, and lets students keep it
accurate for each other.

## Features

**Map and Near Me**
- Leaflet map of buildings, resources, parking facilities and the coming week's
  events, with category chips, search grouped under buildings and a page of its
  own for every building and resource
- **Near Me**: ranked recommendations from your location, or from a building you
  pick when GPS is unavailable; a Google/Apple Maps directions hand-off
- Building access: open-now status from door-access windows and the academic
  calendar (breaks, holidays, "changes soon")
- Showtimes for the Student Union Theater
- Works without JavaScript (a plain place list replaces the map)

**Tips and crowd levels**
- Students post tips on a place; the availability tip (Quiet, Moderate or Busy)
  feeds Near Me, a crowd dot on pins and pages, and the "Not full" filter
- Tips expire (three hours, extended by confirmations) and can be marked resolved
  by votes
- Reports of incorrect information go to a filterable admin queue with a stale flag

**Parking (simulated)**
- Parking decks and lots on the map with an occupancy that moves over the day, and
  always labelled "simulated". There is no live parking feed.

**Clubs**
- Club registration with admin approval, ranked roles with permissions, join
  requests, **club invites** (an officer invites a student, who accepts or
  declines), member management, voluntary ownership transfer and automatic
  succession when a president leaves
- **Members-only announcements**: officers post (up to three pinned), members are
  notified, members can report a post, and nobody else can read them

**Events with waitlists and reminders**
- Events posted by clubs, tied to a building or resource, with capacity, waitlists
  that promote in order, invitations, friends-only visibility, cancel/reactivate
  and an attendee list
- Reminders an hour before an event (and the day before, if you opt in), in the app
  and by email

**Study sessions and bookable study rooms**
- Study sessions hosted by students, with course tags, seats, a waitlist and
  reminders; invite friends or share a link
- Study rooms: staff publish rooms in a building; students book one or two
  30-minute slots in a row from the building's hours (up to 14 days ahead, three
  bookings at a time). **A booked slot is a study session: the first booker hosts
  it, others join from the slot grid, and when the host leaves the earliest member
  takes over.** The seeded rooms are labelled demos, not the library's inventory

**Notifications and email**
- An in-app notification bell with live toasts, plus email (Brevo) for account
  messages, event and club changes and reminders, with a per-kind switch under
  Profile → Notifications and email
- Every email attempt is kept in an admin **Outbox**

**Calendar feed**
- A private calendar address per student to subscribe to from Google, Apple or
  Outlook Calendar, plus a one-event `.ics` download

**PWA**
- Installs to a home screen from the browser, with an offline page

**Accounts, friends and suspension**
- Sign-up with a campus email address, email confirmation, password reset, a Saved
  page (favourite buildings, resources and parking), friends and a profile
- **Account suspension** in the admin: the student is signed out everywhere, sees a
  clear suspended page, and their club's other leaders are told

**For admins**: all models in the Django admin, a click-on-a-map coordinate picker,
the Outbox, suspensions and analytics.

What was left out is under [Known limitations](#known-limitations) and
[Future work](#future-work).

## The Scrum team

The same people and roles as the About page (`/about/`), where each person's areas
are listed.

| Role | Team member |
| --- | --- |
| Product Owner | Monkpeh Karr |
| Developer | Duyen Bachu |
| Scrum Master | Smriti Bhemireddy |
| Developer | Aditi Lakshminarayanan |
| Developer | Marcus Conlon |
| Developer | Tre Watson |

## Technology stack

| Layer | Choice |
| --- | --- |
| Language | Python 3.12 or newer |
| Backend | Django 5.2, served by gunicorn with WhiteNoise for static files |
| Database | PostgreSQL 15+ (CI runs 18); SQLite for a zero-config local start |
| Frontend | Django templates, plain JavaScript, Leaflet.js |
| Map tiles | OpenStreetMap via Leaflet (no API key) |
| Email | Brevo or Resend over HTTPS (the console by default, which sends nothing) |
| Hosting | Render: one web service, one Postgres database, two cron jobs |
| Code quality | Black, Ruff, pre-commit, GitHub Actions |
| Testing | pytest, pytest-django |

Python and Django because the whole team already knows Python, and Django's admin
and auth cover the approval queues and accounts without custom work. PostgreSQL
because it pairs natively with Django and is what Render provides. Leaflet with
OpenStreetMap because it needs no API key or billing account, so the project has
no external key to leak or run out mid-demo.

## Run it locally

You need **Python 3.12 or newer** (Django 5.2 and Pillow 13 will not install on
older versions) and, for real work, **PostgreSQL 15 or newer**. Everything below
runs from a fresh clone.

### 1. Install

```bash
git clone https://github.com/4155-Team6/CampusCompass-4155-Team6.git
cd CampusCompass-4155-Team6
python3.12 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements-dev.txt
pre-commit install                # optional: format and lint on every commit
cp .env.example .env
```

### 2. Database

**PostgreSQL (recommended, and what production runs).** Run these once in a
superuser session (`psql -U postgres`):

```sql
CREATE DATABASE campus_compass;
CREATE USER campus_compass_user WITH PASSWORD 'choose-a-local-password';
GRANT ALL PRIVILEGES ON DATABASE campus_compass TO campus_compass_user;
\c campus_compass
GRANT ALL ON SCHEMA public TO campus_compass_user;
ALTER USER campus_compass_user CREATEDB;
```

The last two lines are the easily missed ones. Without `GRANT ALL ON SCHEMA public`
(PostgreSQL 15 stopped granting it) `migrate` fails with `permission denied for
schema public`; without `CREATEDB`, `pytest` cannot create its test database. Then
uncomment `DATABASE_URL` in `.env` and use the password you chose:

```
DATABASE_URL=postgres://campus_compass_user:choose-a-local-password@localhost:5432/campus_compass
```

**SQLite (quick start only).** Leave `DATABASE_URL` commented out in `.env` and
`DEBUG=True`: Django uses a local `db.sqlite3`. Caveat: SQLite has no
exclusion constraint, so the guarantee that two people cannot book the same study
room at the same time is **only enforced on PostgreSQL** (SQLite checks for an
overlap in code, but two truly simultaneous requests could both get through). Use
PostgreSQL for anything shared and before signing off backend work.

### 3. Build and run

```bash
python manage.py migrate
python manage.py seed_demo --full # demo data; omit --full for a small seed
python manage.py runserver
```

Open http://127.0.0.1:8000/ (home), http://127.0.0.1:8000/map/ (the map) and
http://127.0.0.1:8000/about/.

**Sign in** at `/accounts/login/` as `test-0001` to `test-0010` with the password
`CampusCompass9!`. These are fictional accounts created by the seed; the
password is shown on the login page on purpose, so do not reuse it anywhere.

## Environment variables

Settings read these from the environment, or from `.env` in development
(`.env.example` is the template; `.env` is git-ignored and must never be
committed). Anything not marked required has a safe default.

| Variable | Required | Default | What it does |
| --- | --- | --- | --- |
| `SECRET_KEY` | yes | none (start-up fails without it) | Django secret key. Any non-empty string locally; generate a separate one for each deployment. |
| `DEBUG` | no | `False` | `True` turns on debug pages, the SQLite fallback and localhost host defaults. A deployed site must be `False`. |
| `DATABASE_URL` | yes when `DEBUG=False` | SQLite when `DEBUG=True` | PostgreSQL connection string. |
| `ALLOWED_HOSTS` | yes when `DEBUG=False` | `localhost,127.0.0.1` when `DEBUG=True` | Comma-separated host names, no scheme. On Render the host falls back to `RENDER_EXTERNAL_HOSTNAME` for the first deploy. |
| `CSRF_TRUSTED_ORIGINS` | deploys | empty | Comma-separated full origins with scheme, e.g. `https://campus-compass-hz5d.onrender.com`. |
| `SITE_URL` | cron job; recommended elsewhere | `https://` + Render's host on Render, else `http://localhost:8000` | Public address used for links inside emails. A cron job has no host to fall back on, so set it there. |
| `EMAIL_PROVIDER` | no | `console` (sends nothing) | `brevo` or `resend` to send real email. Anything else is a start-up error. |
| `BREVO_API_KEY` | with `brevo` | empty | Brevo API key. Secret; never commit it. |
| `RESEND_API_KEY` | with `resend` | empty | Resend API key. Secret; never commit it. |
| `DEFAULT_FROM_EMAIL` | with a provider | `Campus Compass <no-reply@localhost>` | The From address; it must be a sender or domain verified with the provider. |
| `SUPPORT_EMAIL` | no | empty | Where a suspended student is told to write. Empty means "contact the Campus Compass team". |
| `EMAIL_VERIFICATION_REQUIRED` | no | `True` | `false` lets unconfirmed accounts post, register and join, and hides the banner. Use it if mail delivery fails. Never leave it blank on a cron job (blank counts as false). |
| `REPORT_REOPEN_DAYS` | no | `7` | How many days after a fix a student may reopen a report. Staff can reopen any time. |
| `REPORTS_PUBLIC_FROM` | no | when the feature was first deployed | ISO date and time (e.g. `2026-12-08T09:00:00-05:00`). Reports filed before it are shown only to staff and the student who filed them. Set it on the web service and redeploy to change it. |
| `REPORT_MAX_PER_HOUR` | no | `5` | New problem reports one student may send in an hour. |
| `REPORT_FIXED_VISIBLE_DAYS` | no | `3` | How many days a fixed report stays visible on its place's page. |
| `EMAIL_DAILY_CAP` | no | `300` | Optional emails stop after this many a day (Brevo's free plan allows 300). Account emails are never held back. |
| `EMAIL_IN_BACKGROUND` | no | `True` | Send the password-reset email after the response. The cron job sets it `False`. |
| `SIGNUP_EMAIL_ALLOWED_DOMAINS` | no | unset (`charlotte.edu` and `uncc.edu`) | **Testing only.** Replaces the allowed sign-up domains, e.g. `uncc.edu,charlotte.edu,example.edu`; `*` allows any. Leave it unset in production. |
| `TUTORIAL_VIDEO_ID` | no | unset | The 11-character YouTube id of the tutorial shown on the home page. Unset shows a "Video tutorial coming soon" placeholder. |
| `DEMO_MODE` | no | `False` | `True` on the site that serves the class demo: moves the seed's events and tips forward once a day. |
| `DEMO_AUTO_ROLL` | no | follows `DEMO_MODE` | Turns the daily roll on or off by itself. |
| `DEMO_SEED_ENABLED` | study demo cron | unset (off) | `seed_study_demo` runs only when this is exactly `true`. See [Demo study sessions](#demo-study-sessions). |
| `TRUSTED_PROXY_HOPS` | no | `1` on Render, else `0` | How many proxies sit in front of Django; decides whose IP the sign-in and sign-up limits count. |
| `RENDER_EXTERNAL_HOSTNAME` | no | set by Render | Read for the host and `SITE_URL` fallbacks. Do not set it yourself. |
| `PYTHON_VERSION` | Render only | none | Must be `3.12.13` or newer on Render (the blueprint sets it). |

The full explanation of each is in [`docs/setup.md`](docs/setup.md).

## Demo data

```bash
python manage.py seed_demo --full           # idempotent; build.sh runs it on every deploy
python manage.py roll_demo_dates            # move the seed's own past events and showtimes forward
python manage.py roll_demo_dates --dry-run  # show what would move, change nothing
python manage.py check_seed_drift           # fails if the database no longer matches the seed
```

`seed_demo --full` creates 54 buildings, 80 resources, 29 parking facilities, 48
clubs, 230 events (including study sessions and 16 room sessions), 14 demo study
rooms, tips, reports, showtimes and the ten sign-in accounts, anchored to the day
it runs. Run **`roll_demo_dates` before a demo** so the events and crowd levels are
current; with `DEMO_MODE=True` the first request each day does it for you. What the
seed creates is listed in [`docs/demo-data-expansion.md`](docs/demo-data-expansion.md).

### Demo study sessions

```bash
DEMO_SEED_ENABLED=true python manage.py seed_study_demo --dry-run  # show it, save nothing
DEMO_SEED_ENABLED=true python manage.py seed_study_demo            # --target 10 --cleanup-days 90
```

Keeps the Study groups page populated: it tops the upcoming demo sessions up to
`--target`, keeps two of them full with a waitlist, and deletes demo sessions that
ended more than `--cleanup-days` days ago. **These sessions are demo data**, hosted by
the accounts `demo_host_1` to `demo_host_6` (no password, no email); each one's
description says so. Nobody is emailed or notified about them. In-person and hybrid
ones are booked into the seeded demo rooms, for an hour; online ones last 60 to 120
minutes. A run late in the evening may find no time left for a session today.

**To turn it off**, suspend `campus-compass-study-demo` in the Render dashboard. Removing
`DEMO_SEED_ENABLED` also stops it from changing anything, but each run is then marked
failed. Existing demo sessions stay until they end; nothing deletes them once the job
is off.

Other commands you may want:

```bash
python manage.py rank_nearby Atkins --category Food --limit 5   # Near Me scores and their inputs
python manage.py run_scheduled_jobs         # parking step, reminders, complete past events
python manage.py send_test_email you@example.com   # check email delivery
```

## Tests and linters

These are what CI runs. Run them from the repo root with the virtualenv active:

```bash
pytest                                  # the whole suite; takes 10 to 20 minutes
black --check .
ruff check .
python manage.py check
python manage.py makemigrations --check # must print "No changes detected"
```

**Run the suite on PostgreSQL.** The tests check PostgreSQL-only behaviour (the
`btree_gist` extension and the room-booking exclusion constraint) and send real
concurrent requests, so on the SQLite quick start a number of them fail and a full run
can stop making progress (it did when I tried it). Set `DATABASE_URL` as in step 2
before running `pytest`; CI does the same.

`black .` fixes formatting. If a pre-commit hook reformats a file, your commit stops:
re-add the file and commit again.

## Admin and the email Outbox

Create an administrator, then open `/admin/`:

```bash
python manage.py createsuperuser
```

On Render, the free web service may not offer a Shell tab (that is a paid-instance
feature), so run it from your own machine against the deployed database: in the
Render dashboard open the database → **Connect** → **External Database URL**, then

```bash
DATABASE_URL="<external database url>" python manage.py createsuperuser
```

(the same trick works for any `manage.py` command in this README). The seeded
accounts are ordinary students and cannot open the admin.

- **Outbox**: `/admin/resources/emaillog/` lists every email the app tried to send
  (sent, failed with the provider's answer, or skipped), searchable by address,
  subject and text. It keeps the full text, including confirmation and reset links,
  so only give admin access to people who run the site.
- **Suspensions**: **Account suspensions**, `/admin/resources/accountban/`. Add one to sign a student
  out and show them the suspended page; select it and run **Lift the selected
  suspensions** to restore the account.
- Reports, club approvals, study rooms and room bookings are in the same admin.

## Deployment on Render

The site is deployed from `render.yaml` (New → Blueprint, pointed at this repo's
`main` branch) and redeploys on every push to `main`. It has four parts:

- **Web service** (free): `./build.sh` installs dependencies, collects static files,
  migrates, runs `seed_demo --full` and `roll_demo_dates`; it starts with
  `gunicorn campus_compass.wsgi:application`.
- **Database** (paid `basic-256mb`): Render's free Postgres expires after a fixed
  period, and Render will not move a database back down to free.
- **Cron job** `campus-compass-scheduled-jobs` (paid `starter`): runs
  `python manage.py run_scheduled_jobs` every 10 minutes. In order it steps the
  simulated parking numbers, sends study session and event reminders, sends the
  in-app reminder for a booked room, and completes ended registrations. One failing
  job does not stop the others, but the run is marked failed.
- **Cron job** `campus-compass-study-demo` (paid `starter`): runs
  `python manage.py seed_study_demo --target 10` every 6 hours. Set
  `DEMO_SEED_ENABLED=true` on it in the dashboard (see
  [Demo study sessions](#demo-study-sessions)).

After the first deploy, set `ALLOWED_HOSTS` (host name only) and
`CSRF_TRUSTED_ORIGINS` (with `https://`) on the web service and redeploy. Set the
email variables above (`EMAIL_PROVIDER`, `BREVO_API_KEY`, `DEFAULT_FROM_EMAIL`,
`SITE_URL`, `SUPPORT_EMAIL`, `EMAIL_VERIFICATION_REQUIRED`) in the Render dashboard.

**The cron job has its own environment.** Render does not copy the web service's
variables to it. Open `campus-compass-scheduled-jobs` → **Environment** and set the
same values there for `EMAIL_PROVIDER`, `BREVO_API_KEY` (or `RESEND_API_KEY`),
`DEFAULT_FROM_EMAIL`, `SITE_URL`, `EMAIL_VERIFICATION_REQUIRED` and `SUPPORT_EMAIL`.
`DATABASE_URL`, `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `EMAIL_IN_BACKGROUND` and
`PYTHON_VERSION` are already in the blueprint. Without `SITE_URL` the links in
reminder emails point at localhost; with a provider but no key, the run skips the
reminders and fails, so Render shows a red run rather than silence.

If an older cron service called `campus-compass-step-parking-occupancy` still
exists, delete it by hand (Render never deletes renamed services), or parking moves
twice as fast. More detail, including how to recreate the deployment, is in
[`docs/setup.md`](docs/setup.md).

## Cutting a release

The release is cut from an up-to-date `main` after the checks above pass. The tag is
`v1.0.0`; the GitHub release notes are the highlights, the team, how to run it and
the known limitations from this README.

```bash
git checkout main
git pull
git tag -a v1.0.0 -m "Campus Compass v1.0.0"
git push origin v1.0.0
gh release create v1.0.0 --title "Campus Compass v1.0.0" --notes-file release-notes-v1.0.0.md
```

(`release-notes-v1.0.0.md` is wherever you saved the notes; keep them outside the repo.)

Without the GitHub CLI, use **Releases → Draft a new release** on GitHub, choose the
`v1.0.0` tag and paste the notes. Render deploys `main`, not the tag, so tagging does
not redeploy anything.

## Demo

- **Tutorial video:** https://youtu.be/dqz2cvgio44 — to show it on the home page, set
  `TUTORIAL_VIDEO_ID` to `dqz2cvgio44` (the video's 11-character YouTube id).
- **Live site:** https://campus-compass-hz5d.onrender.com
- **Demo script:** [`docs/demo-script.md`](docs/demo-script.md) — the order to show
  things in, what to prepare the day before, and how to show suspension and the
  Outbox.

## Known limitations

- **The free Render web service sleeps** when idle, so the first request after a
  quiet spell takes a while. Open the site a few minutes before a demo.
- **Study-room double-booking is only prevented on PostgreSQL.** The SQLite quick
  start has no exclusion constraint.
- **Study rooms are not the library's.** Campus Compass does not connect to the
  library's reservation system; the seeded rooms say "Demo reservation (not an
  official booking)". Atkins' structured hours are 7 AM to 10 PM, so its rooms
  offer no slots after that, although the library's own hours run later (to 2 AM
  Monday to Thursday).
- **Email goes through Brevo with a daily cap of 300.** Past the cap, optional
  emails (reminders, event and club emails) are skipped and logged in the Outbox;
  account emails (confirm, reset, suspension) still go.
- **The suspension check is cached for 30 seconds per process.** Suspending signs the
  student out at once in the process that handled it; another process can take up to
  30 seconds.
- **Login and sign-up attempts are rate-limited only per process.** Sign-in is
  limited to 10 failures per IP address per 15 minutes, sign-up to 5 per hour and
  password reset to 10 per hour, but the counters live in each server process's
  memory, so they reset on every restart and deploy and would not be shared between
  workers. There is no shared store such as Redis.
- **Parking occupancy is simulated**, always labelled so, and moves only while the
  scheduled-jobs cron service runs. There is no live parking feed.
- **No SMS or push notifications.** Updates are in the app and by email.
- **Calendar apps refresh a subscribed calendar only every few hours**, so a changed
  or cancelled session can take that long to show there.
- **Uploaded photos do not survive a redeploy** (Render's disk is ephemeral);
  commit seed photos to the repo instead.
- **Browser testing is manual.** The map script is checked by string-contract tests
  and hand-run browser passes; CI runs no browser.

## Future work

- Parking-full alerts for saved parking
- Web Push notifications
- Offline caching of pages and map data
- In-app walking routes and walking time (today, Directions opens Google or Apple Maps)
- Resource edit history
- Center City campus
- "Add all to calendar" as a one-off download of everything you registered for
- Event reports (a report can target a place or an announcement, not an event)
- Shared rate-limit counters so the sign-in and sign-up limits survive restarts and
  hold across workers
- Walk-in "studying here now" presence — **cut before the feature freeze**, not
  built. Its open design questions: who can see you (anyone at the building,
  friends only, or just a count), how long it lasts (a Leave button, a timeout, until
  closing), where it shows (folded into "studying now" or a separate list), what the
  record is (not a zero-length event), and the limits (one at a time, buildings with
  no rooms, whether it notifies anyone)
- A Monday week start for the calendar views

## Documentation

| File | Contents |
| --- | --- |
| [`docs/setup.md`](docs/setup.md) | Local setup, databases, every environment variable, email, scheduled jobs, study rooms, calendar feed, deployment, demo dates |
| [`docs/demo-script.md`](docs/demo-script.md) | The class demo, step by step |
| [`docs/demo-data-expansion.md`](docs/demo-data-expansion.md) | What `seed_demo --full` creates |
| [`docs/FEATURE_SWEEP.md`](docs/FEATURE_SWEEP.md) | Route-by-route inventory of what is built, who can use it, and what is missing |
| [`docs/pipeline/shared/01-plan.md`](docs/pipeline/shared/01-plan.md) | The master build plan |
| [`docs/pipeline/shared/mockups/design-reference.html`](docs/pipeline/shared/mockups/design-reference.html) | The agreed screens with the reasoning behind each decision (works offline). The newer page designs are in [`docs/redesign/`](docs/redesign/). |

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
