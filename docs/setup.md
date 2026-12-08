# Campus Compass — local setup and deployment

## Prerequisites

- **Python 3.12 or newer.** Django 5.2 and Pillow 13 do not run on 3.11 or below.
  Check with `python3.12 --version`. On macOS, `brew install python@3.12` if you
  do not have it. CI and Render pin **3.12**; a newer local interpreter (e.g.
  3.14) may run, but it is not what the pipeline tests.
- **PostgreSQL 15 or newer** running locally. A SQLite fallback exists for a
  zero-config start, but all real work targets Postgres — see "Database options".

## From a fresh clone

```bash
# 1. Create and activate a virtual environment (must be 3.12+)
python3.12 -m venv venv
source venv/bin/activate         # Windows: venv\Scripts\activate

# 2. Install runtime and development dependencies
pip install -r requirements-dev.txt

# 3. Install the git hooks that format and lint on commit
pre-commit install

# 4. Create your local env file
cp .env.example .env
#    A bare copy is enough for a SQLite start (DEBUG=True, DATABASE_URL
#    commented). Optionally edit:
#      - SECRET_KEY: generate one with
#          python -c "import secrets; print(secrets.token_urlsafe(50))"
#      - DATABASE_URL: uncomment and point it at local Postgres
#        (see "Database options"). The role name is campus_compass_user.

# 5. Apply migrations
python manage.py migrate

# 6. Confirm the setup works (needs DATABASE_URL pointing at PostgreSQL; see below)
pytest

# 7. Run the dev server
python manage.py runserver
```

`pytest` passing is the real signal that your environment is correct — it
exercises the database, the models and a rendered page. If all tests pass, you
are set up properly. Run it against PostgreSQL: some tests check PostgreSQL-only
behaviour (the `btree_gist` extension) and send real concurrent requests, so on the
SQLite fallback a number of them fail and a full run can hang.

Open http://127.0.0.1:8000/ for the landing page,
http://127.0.0.1:8000/map/ for the campus map, and
http://127.0.0.1:8000/accounts/login/ to sign in.

After `python manage.py seed_demo` the fictional demo accounts are `test-0001`, `test-0002` and
`test-0003`; with `--full` they are `test-0001` to `test-0010`. They share the password
`CampusCompass9!` (also printed at the end of the seed command). Create a
separate admin account with `python manage.py createsuperuser` for `/admin/`.

## Database options

The database is configured entirely by the `DATABASE_URL` environment variable,
parsed by `dj-database-url`.

### Local PostgreSQL (recommended — matches production)

Run these once in a superuser `psql` session
(`psql -U postgres`, using the password set when Postgres was installed):

```sql
CREATE DATABASE campus_compass;
CREATE USER campus_compass_user WITH PASSWORD 'choose-a-local-password';
GRANT ALL PRIVILEGES ON DATABASE campus_compass TO campus_compass_user;
```

Then connect to that database and grant schema rights:

```bash
psql -U postgres campus_compass
```

```sql
GRANT ALL ON SCHEMA public TO campus_compass_user;
ALTER USER campus_compass_user CREATEDB;
```

Both of those last two are required and easy to miss:

- **`GRANT ALL ON SCHEMA public`** — Postgres 15 changed the default so a new
  role no longer gets rights on the `public` schema automatically. Without it,
  `migrate` fails with `permission denied for schema public`.
- **`ALTER USER ... CREATEDB`** — Django creates a throwaway
  `test_campus_compass` database for each test run. Without this, `pytest`
  fails with `permission denied to create database`.

Then in `.env`:

```
DATABASE_URL=postgres://campus_compass_user:choose-a-local-password@localhost:5432/campus_compass
```

### SQLite fallback (quick start only)

`.env.example` ships with `DATABASE_URL` commented out, so a bare
`cp .env.example .env` plus `DEBUG=True` uses a local `db.sqlite3` file. This is
for convenience only. SQLite does not enforce the same constraints as Postgres —
the case-insensitive unique constraint on `Category.name` behaves differently —
so verify backend work against Postgres before signing it off.

When `DEBUG=False`, a missing `DATABASE_URL` is a hard startup error. There is
no silent downgrade in a deployed environment.

## Development tooling

The project uses Black to format, Ruff to lint, and pre-commit to run both
automatically before each commit.

```bash
pre-commit install          # once, after cloning
pre-commit run --all-files  # check the whole repo by hand
pytest                      # run the test suite
```

When a hook modifies a file, your commit is stopped. Re-stage the fixed files
and commit again — that is the hooks working, not an error.

Configuration lives in `.pre-commit-config.yaml` and `pyproject.toml`. Both
tools are set to a 100-character line length; Django-generated migrations are
excluded from both.

The same checks run in GitHub Actions on every pull request
(`.github/workflows/ci.yml`), so code that skips the local hooks is still caught
before it merges.

## Environment variables

| Variable | Required | Purpose |
|---|---|---|
| `SECRET_KEY` | yes | Django secret key. No default — startup fails without it. Generate a separate one for each environment; never reuse your local key in a deploy. |
| `DEBUG` | no (default `False`) | `True` enables debug pages and the SQLite fallback. |
| `ALLOWED_HOSTS` | yes in deploys | Comma-separated hostnames, no scheme. Defaults to `localhost,127.0.0.1` when unset **and** `DEBUG=True`. Unset with `DEBUG=False` is a hard startup error. |
| `DEMO_MODE` | no | `True` on the site that serves the class demo. Turns on the daily roll of the seed's events, showtimes and availability tips (below). Default `False`. |
| `DEMO_AUTO_ROLL` | no | Overrides the daily roll on its own; defaults to `DEMO_MODE`. |
| `TRUSTED_PROXY_HOPS` | no | How many reverse proxies sit in front of Django and append to `X-Forwarded-For`. It decides whose IP the sign-in and sign-up limits count. `0` = no proxy: use the connection's address and ignore the header (anyone can send any header). `N` = use the Nth entry from the right, the one your own outermost proxy added; anything to its left is what the client claimed and is never trusted. Defaults to `1` on Render (one proxy in front) and `0` elsewhere. Set it only if your hosting puts a different number of proxies in front. |
| `EMAIL_PROVIDER` | no | Which service sends the app's email: `brevo` or `resend` (their HTTPS APIs), or unset / `console` (the default: prints the message in development, sends nothing). Anything else is a startup error. See "Email" below. |
| `BREVO_API_KEY` | with `brevo` | Brevo API key (starts `xkeysib-`). Never commit it. |
| `RESEND_API_KEY` | with `resend` | Resend API key (starts `re_`). Never commit it. |
| `DEFAULT_FROM_EMAIL` | with `brevo` or `resend` | The From address, e.g. `Campus Compass <noreply@yourdomain.example>`. With Brevo it must be a verified sender, with Resend an address on a verified domain. Defaults to `Campus Compass <no-reply@localhost>`. |
| `EMAIL_DAILY_CAP` | no (default `300`) | Optional emails stop after this many are sent in a day, to stay inside a free plan (Brevo's is 300 a day). Account emails (confirm email, password reset, account notices) are not held back. |
| `EMAIL_VERIFICATION_REQUIRED` | no (default `True`) | The safety net for email confirmation. Set to `false` (on Render, in the service's environment) and nobody is held back from posting tips, registering for events or joining clubs, the "Confirm your email" banner is hidden, and event emails go to unconfirmed accounts too. Confirmation emails are still sent and the links still work; the stored "confirmed" flags are not changed. Turn it back on and the gate and banner return with each account's real state. Use it if mail delivery fails. |
| `SIGNUP_EMAIL_ALLOWED_DOMAINS` | no (**testing only**) | Replaces the allowed email domains (`uncc.edu`, `charlotte.edu`) for sign-up and "change email", e.g. `uncc.edu,charlotte.edu,example.edu`. Comma-separated, case-insensitive. `*` allows any domain. Unset or blank keeps the campus list. Read once at start-up, so restart or redeploy after changing it. Accounts made on other domains stay valid after you unset it; only new sign-ups and address changes are checked. Do not leave it set in production. Admin-created users are not checked either way. Only the domain check changes: email confirmation works as before. A value with no domains (e.g. `,`) stops the app starting. |
| `SUPPORT_EMAIL` | no | Where a suspended student is told to write (the suspended page and the notice email). Empty means those say "contact the Campus Compass team" with no address. |
| `EMAIL_IN_BACKGROUND` | no (default `True`) | Send the password-reset email after the response, so the form takes the same time whether or not the address has an account. Tests turn it off. |
| `TUTORIAL_VIDEO_ID` | no | The YouTube video id (the 11 characters after `v=`) of the tutorial shown on the homepage, embedded from `youtube-nocookie.com`. Unset or invalid (anything but exactly 11 letters, digits, `-` or `_`) shows a "Video tutorial coming soon" placeholder, and nothing from the variable is rendered. The app sets no Content-Security-Policy header, so there is no `frame-src` to update; if you add one, allow `https://www.youtube-nocookie.com`. |
| `SITE_URL` | no | The public address used for links inside emails, e.g. `https://campus-compass-hz5d.onrender.com`. Defaults to `https://` plus Render's hostname on Render, and `http://localhost:8000` elsewhere. |
| `CSRF_TRUSTED_ORIGINS` | no | Comma-separated full origins including scheme (`https://host`). Needed for the Render deploy. |
| `DATABASE_URL` | yes in deploys | PostgreSQL connection string. |
| `PYTHON_VERSION` | Render only | Must be `3.12.13` or newer. |

`.env` is gitignored and must never be committed. When a teammate needs a shared
value such as an API key, send it directly — not in the repo, not in a shared
channel log.

## Email

The app sends email through one function, `resources.emailing.send_app_email(kind, to, subject,
template, context, user=...)`. Which service carries it is the `EMAIL_PROVIDER` variable (table
above):

- **`brevo`** or **`resend`**: an HTTPS call to the provider. Render blocks SMTP ports 25, 465 and 587,
  so there is no SMTP option. Set the key and `DEFAULT_FROM_EMAIL`. Resend gets an idempotency key with
  every send; Brevo has no such header, so the key is only recorded.
- **unset or `console`**: Django's console backend. This is the default for development and tests, so
  nothing is ever sent by accident.

Every attempt, including a failure or a skip (the student turned that kind off, or the daily cap was
reached), is saved as an `EmailLog` row and listed in the **Outbox** in the admin
(`/admin/resources/emaillog/`, searchable by address, subject and text). A failed send never breaks the
page that asked for it: the row says `failed` with the provider's answer (API keys are removed from it).
The Outbox keeps the text of each email, including confirm-email and password-reset links, so it is
visible to administrators; those links expire and work once.

To check a deploy, run `python manage.py send_test_email you@example.com` (on Render, in the service's
Shell if your plan has one, otherwise from your own machine with `DATABASE_URL` set to the database's
External Database URL and the same email variables). It prints whether the send worked and exits with an
error if not.

### Confirming an email and resetting a password

Sign-up emails a confirmation link (good for 24 hours) and lands on "Check your email". Until it is used
a student can browse, but cannot post tips, register for events or join clubs, and a banner under the
top bar offers to resend the link. "Wrong address? Change it" sends a link to the new address first; the
account keeps the old one until it is used. **Forgot password?** on the sign-in page emails a reset link
(good for 1 hour, once). The reset form gives the same answer whether or not the address has an
account. A new email goes to an address at most once a minute and five an hour (counted in each
worker's memory, like the sign-in limits), and one network may ask for ten resets an hour.

The emailed link only opens a page with a **Confirm my email** button; pressing it (a POST) does the
confirming, so a mail scanner or link preview that opens the link cannot use it up. (The reset link is
never used up by opening it either: it is spent only when a new password is saved.) If mail delivery
fails, an administrator can select users in the admin and run **Mark selected users as email-verified**,
or switch the whole gate off with `EMAIL_VERIFICATION_REQUIRED=false` (table above).

Accounts made by the seed, the admin or `createsuperuser` count as confirmed, so the demo accounts keep
working. Accounts that signed up before this feature were stored as unconfirmed and are asked on their
next page view. Unconfirmed accounts get no event or club emails; account emails always go.

### Suspending an account

In the admin, open **Account suspensions → Add**, pick the student and write an optional reason. Saving
records who and when, signs the student out of every open session and emails them a notice (an account
email, so it always goes). From then on a correct password shows the "This account has been suspended"
page instead of signing in; a wrong password still says "incorrect", so nobody can learn who is
suspended by guessing. To restore the account, select the suspension in the list and run **Lift the
selected suspensions**; sign-in works again at once and the record stays as history. Staff accounts
cannot be suspended here (they could still sign in to the admin): remove their staff access first. A
suspension does not touch the student's tips, votes, events or club roles.

When the suspended student leads a club (the president, vice president or any other officer title),
the club's other leaders get an in-app notification and an email (kind `club_leader_suspended`, on by
default, switchable in Notifications and email): "<Name>'s account has been suspended, so they can't
act for <Club> right now. A club officer can ask an admin to update the role if needed." A "<Name> is
back" notice goes to the same people, once, when the suspension is lifted. The notices never carry the
reason, the date or who suspended them, and a club where the suspended student is the only leader
tells nobody. Nothing about the role, the club or its events changes: it only notifies. A failure to
notify is logged and never stops the suspension. While a leader is suspended, the club's Manage tab
shows "<Name> (President) is currently suspended." to officers; it disappears when the suspension is
lifted.

Suspension is also checked on every request from a signed-in student (`SignOutSuspendedMiddleware`), so
a session that somehow survived is signed out on its next request and shown the suspended page; it
cannot register, join, accept invites or open officer pages. The check reads a set of suspended ids
from the process's cache (refreshed at least every 30 seconds, and at once in the process that
creates or lifts a suspension), so it adds no database query to a request. Registering for an event,
accepting a club invite and the calendar feed refuse a suspended student on their own as well.

### Event and club emails

Cancelled or changed events (a new time or place; a typo fix in the description stays quiet), being
removed from an event, a seat opening on a waitlist, reminders, club join answers, club approval and
presidency nominations are emailed through the same function, after the change is saved and after the
response, so a page never waits for them. Joining or leaving an event, the registration itself, votes,
tips and friend requests are never emailed. Pinned club announcements are emailed only to members who
turned that kind on (it is off by default).

Reminders come from `python manage.py send_session_reminders`, which now also sends the emails: an hour
before an event starts (on by default, registered people only, for club events and study sessions) and,
for those who opted in, the day before. Run it every 10 to 15 minutes. Each reminder is recorded on the
registration (`hour_reminder_emailed_at`, `day_reminder_emailed_at`) before it is sent, so running the
job twice, or two copies at once, never sends one twice. A reminder the student had turned off is
recorded too and is not sent later if they turn it back on. A registration made less than an hour
before the start still gets the one-hour reminder, worded with the real number of minutes. One reminder
that fails does not stop the run: an exception or a provider refusal is logged, its record is given
back and the next run tries again while the window is open (each try is a row in the Outbox). If an
event's start time is changed, the records on its registrations are cleared, so it is reminded again
for the new time. Registering less than 24 hours before the start sends the "day before" reminder
at the next run, for those who opted in.

Students choose which optional emails they get at **Profile → Notifications and email**
(`/profile/email/`). The kinds and their defaults are in `resources/email_kinds.py`.

## Deployment

**Status: deployed and live at https://campus-compass-hz5d.onrender.com**

The deployment is defined by:

- `render.yaml` — blueprint defining one free web service, one **paid** managed
  Postgres database (`basic-256mb`), and two **paid** Cron Jobs (`campus-compass-scheduled-jobs`
  and `campus-compass-study-demo`, described in the README under "Demo study sessions").
  Source of truth for the build and start commands (`buildCommand: ./build.sh`,
  `startCommand: gunicorn campus_compass.wsgi:application`).
- `build.sh` — installs dependencies, runs `collectstatic`, runs `migrate`.
  Migrations run at build time because Render's free tier has no
  `preDeployCommand`.
- WhiteNoise serves static files from the app process, so no separate static
  host is needed.
- Render has no free tier for Cron Jobs (unlike the web service), so the
  scheduled-jobs service on the `starter` plan costs money. See "Scheduled jobs" below.
- The database is on the paid `basic-256mb` plan because Render's free Postgres
  **expires** after a fixed period, and the live database was upgraded for that
  reason. Render refuses to move a database back down to free ("cannot downgrade
  database from 0.1c-256mb to Free"), so `render.yaml` must keep a paid plan.

Render redeploys automatically on every push to `main`. Watch the Deploys tab
after pushing anything that touches dependencies or settings.

### If the deployment needs recreating

1. In Render: **New > Blueprint**, pointed at this repo on the `main` branch.
2. `DATABASE_URL` wires automatically from the provisioned database.
   `SECRET_KEY` is generated. `DEBUG` is `False`.
3. Set `PYTHON_VERSION` to `3.12.13`. The build fails on older versions.
4. Leave `ALLOWED_HOSTS` unset for the first deploy — settings fall back to
   Render's `RENDER_EXTERNAL_HOSTNAME` so the service comes up without manual
   host config.
5. After the first deploy, set `ALLOWED_HOSTS` to the assigned hostname
   (no scheme) and `CSRF_TRUSTED_ORIGINS` to the full URL (with `https://`),
   then redeploy.

## Scheduled jobs

One Render cron service, `campus-compass-scheduled-jobs`, runs
`python manage.py run_scheduled_jobs` every 10 minutes (`schedule: "*/10 * * * *"`). It runs, in this
order:

1. `step_parking_occupancy` moves the simulated parking numbers one step. Without it they stay frozen.
2. `send_session_reminders` notifies people before a study session starts, and emails the event
   reminders (an hour before, and the day before for those who opted in). Nothing else sends these.
3. `send_room_reminders` notifies a student 30 minutes before a booked study room starts (in the app
   only; it needs no email setup, so it still runs when email is not configured).
4. `complete_past_events` turns registrations for ended events into completed ones. (My events also
   does this when someone opens it.)

Each job is wrapped on its own: if one fails its traceback is printed, the next still runs, and at
the end the command exits non-zero naming what failed, so Render shows the run as failed. The output
of each job is in the run's log. To run them all by hand:

```bash
python manage.py run_scheduled_jobs
```

### The cron service has its own environment variables

A Render cron service does **not** inherit the web service's environment. Open
`campus-compass-scheduled-jobs` → **Environment** in the Render dashboard and set these there, with the
same values as the web service (the blueprint declares them with `sync: false`, so Render asks for them
and never stores them in the repo):

| Variable | Value |
|---|---|
| `EMAIL_PROVIDER` | `brevo` (or `resend`). Left unset it is `console`: nothing is sent. |
| `BREVO_API_KEY` | The Brevo key (`RESEND_API_KEY` instead, with `resend`). Secret. |
| `DEFAULT_FROM_EMAIL` | The same verified sender as the web service. |
| `SITE_URL` | The public address, e.g. `https://campus-compass-hz5d.onrender.com`. A cron job has no hostname to fall back on, so without it every link in a reminder points at `localhost`. |
| `EMAIL_VERIFICATION_REQUIRED` | `true` or `false`, as on the web service. Never leave it blank (blank counts as false). |
| `SUPPORT_EMAIL` | As on the web service (may be empty). |

Already in the blueprint with fixed values: `DATABASE_URL` and `SECRET_KEY` (from the web service and
database), `DEBUG=False`, `ALLOWED_HOSTS=localhost`, `PYTHON_VERSION`, and `EMAIL_IN_BACKGROUND=False`
(the process must not exit while a mail is still being sent from a thread). `EMAIL_DAILY_CAP` is not
needed: the cap counts the Outbox in the shared database, so the web service and the cron share it.

Each run starts by printing the email provider, the site address and whether a confirmed address is
required. If `EMAIL_PROVIDER` is `brevo` or `resend` and its key is empty, or `SITE_URL` is still
unset, the run prints what to set, **skips the reminders** (parking and completion still run) and fails,
so Render shows a red run instead of reminders quietly going to the log.

### Delete the old parking cron by hand

This service replaced `campus-compass-step-parking-occupancy`, which only stepped parking. Render
treats a renamed service as a new one and never deletes the old one, so **after this deploys, delete
`campus-compass-step-parking-occupancy` in the Render dashboard** (Dashboard → that cron job →
Settings → Delete). Until you do, parking is stepped twice every 10 minutes, so the simulated numbers
move twice as fast.

If the paid cron is not wanted, remove it from `render.yaml`; the app works without it, with static
parking numbers and no study session reminders. Adding a job means adding its name to `JOBS` in
`resources/management/commands/run_scheduled_jobs.py`.

## Study rooms

Staff create rooms and block ranges (maintenance, closures) in the Django admin (**Study rooms**,
**Room blocks**); there is no page where a student creates or edits a room. On a deployment with no
shell, select a building in **Buildings** and run the action **Add 6 placeholder study rooms** (six
rooms labelled as demos; running it again adds nothing). Students book from a building's **Study
rooms** tab; their bookings are listed under **My study rooms** (the tab, the profile and
`/profile/rooms/`).

**A booked slot is a study session.** Booking creates the session in the same transaction: no
club, held in the room, as big as the room, open to everyone unless the booker picks friends-only,
with the booker as host and first member. The title defaults to "<room> study session" and the host
can rename it (up to 80 characters). Other students see an open session's title and "n of capacity"
in the slot grid and Join it through the normal registration; a friends-only session is just "Taken"
to anyone who may not see it, with no title and no host name. The first person to book wins (the
database decides); the loser is offered "Join that session instead" when it is open to them.

- **The host** has what any student who created a study session has: edit title, description and
  who can join, invite friends, remove a member (who cannot rejoin), share the link, cancel. The
  place, time and size of a room session are locked on the edit page: **Move** on the booking
  changes them together (atomically; if the new slot is taken, the old booking stays), tells
  everyone in the session, and restarts the reminders.
- **If the host leaves** (Leave, a suspension or deleting the account) the earliest-registered
  member who is still registered, active and not suspended becomes host (the session's host and the
  booking's owner both change, they are told, the slot stays taken). Unsuspending does not give the
  session back. If nobody is left the booking is cancelled and the slot is free at once. **Cancel
  session** is separate: everyone is told and the slot is freed. A member who inherits a session is
  not held to the booking limits below.
- **Friends-only after a host change:** people already in the session keep access; only new joins
  are checked against the new host's friends.
- **Staff** can cancel any booking (with a reason the student is told) or hand a session to another
  student in the booking admin, and cancelling the session in the Event admin frees the slot. Saving
  a **Room block** over existing bookings cancels those bookings and their sessions and tells the
  hosts and members the block's reason.
- **One reminder per session:** a session's own reminder (30 minutes before, to everyone in it) is
  the only one. The room reminder, in `run_scheduled_jobs`, fires only for a booking that has no
  session.

The limits are one block of constants in `resources/room_rules.py`:

| Constant | Value | Meaning |
|---|---|---|
| `ROOM_SLOT_MINUTES` | 30 | Length of one slot. Students pick slots; they never type a time |
| `ROOM_MAX_SLOTS` | 2 | At most two slots **in a row**. Bookings that touch end to start count as one stretch, in any room, so two adjacent two-slot bookings are refused |
| `ROOM_MAX_ADVANCE_DAYS` | 14 | How far ahead a slot can be booked |
| `ROOM_MAX_ACTIVE_BOOKINGS` | 3 | Confirmed bookings a student can hold that have not ended. Joining someone's session does not count |
| `ROOM_REMINDER_LEAD_MINUTES` | 30 | How long before the start the reminder goes out |
| `ROOM_SESSION_TITLE_MAX` | 80 | Longest title for a room's session |

A student also cannot host two bookings that overlap in time (two rooms at once). Joining a session
that overlaps another event follows the existing events rule: the event page warns, nothing forbids.

- **Slots come from the building's hours**: its door-access windows, or its typical open and close
  times. A close after midnight belongs to the day it opened on. A closed day or a holiday has no
  slots. A building with no hours at all gets 9 AM to 5 PM, and the page says "Placeholder hours".
  Slots are counted in real elapsed time, so a daylight-saving day has one slot fewer or more.
- **Atkins.** The library's own hours (Mon-Thu 7 AM-2 AM) exist only as text in
  `FACILITY_HOURS`, by design never as door-access windows. Its structured typical hours are
  7 AM to 10 PM, so Atkins demo rooms offer slots until 10 PM. To offer slots after midnight, give
  Atkins structured hours (a Phase 13 data decision); the slot code already handles it.
- **PostgreSQL enforces no overlap.** Migration `0035_study_rooms` runs `CREATE EXTENSION btree_gist`
  and adds an exclusion constraint on (room, time range) for confirmed bookings. `btree_gist` is a
  trusted extension from PostgreSQL 13, so the database owner can create it without being a
  superuser. Every change to a room session locks the room row first, so a host leaving while
  someone joins cannot strand a session. SQLite (quick start only) has no exclusion constraint:
  there `book_room` checks for an overlap itself, and two truly simultaneous requests could
  double-book. Use PostgreSQL for anything shared.
- **The seeded rooms are demos.** `seed_demo` adds 14 rooms (10 in Atkins), and a demo booking with
  a demo session for each, placed relative to the day it runs, all labelled "Demo reservation (not an
  official booking)". They are placeholders, not the library's inventory: Campus Compass does not
  connect to the library's reservation system. Running it again moves them to the current date and
  adds nothing.
- **Calendar apps** refresh a subscribed feed on their own schedule, so a change can take hours to
  show. Each event's SEQUENCE in the feed (and in the one-event download) is `Event.modified_at` as a
  whole number of seconds, 0 for an event that never changed; `modified_at` is set when its time,
  place or status changes (title and description edits do not), so a moved or cancelled session is
  recognised as newer. DTSTAMP and LAST-MODIFIED are `modified_at` (else the creation time), so
  fetching an unchanged feed twice gives identical entries.
- **Not built**: walk-in "studying here now" presence (Phase 16 task 9, blocked on unanswered
  design questions). Booked rooms are not added to the "studying now" count, which still counts
  registrations. Room notifications are in the app only: there is no room email kind (the session's
  own change and cancel emails still go out).

## Calendar subscription

Each student has a private calendar address, `/cal/<token>.ics`, shown (with `webcal://` and
"Add to Google / Apple / Outlook" links) on **Profile > Notifications and email**, after they press
**Create calendar link** (the page itself never writes). Subscribing once keeps the events they
registered for or host in their calendar app. A suspended student's address, and one that has been
replaced, returns 404; so does a friends-only session once the student can no longer see it.

- **The address is the credential.** Calendar apps cannot sign in, so anyone with the address can
  read that student's event times and places. "Make a new link" replaces the token and the old
  address returns 404. The token is stored on `ProfileDetails.calendar_token` (migration `0033`).
- **Feed contents:** registered (or completed) events and events the student created; not waitlisted,
  cancelled-registration or archived events, and nothing that ended more than 30 days ago. A
  cancelled event stays in with `STATUS:CANCELLED` and a SEQUENCE above any earlier one (at least 1).
- **Times** are written as `America/New_York` with a `VTIMEZONE` block (this must match
  `TIME_ZONE`; a test checks it). UIDs are `event-<id>@campus-compass`, the same as the one-event
  download, so the two never duplicate each other.
- **Logs:** the address is in the request path, so Render's request log contains valid tokens. Treat
  those logs as sensitive, and use "Make a new link" if one leaks.
- Calendar apps refresh on their own schedule (often hours); the response allows caching for 5 minutes.

## Known limitations

These are decisions, not oversights. Change them if the project outgrows them.

- **The Outbox keeps the full text of every email, including live links.** The admin Outbox is the
  fallback for a demo when no mail provider works, so a password-reset or confirmation email is stored
  with its working link in `EmailLog.body`. Those links expire (reset after 1 hour, confirmation after
  24), but anyone who can open the Outbox, or read a database backup, can use a link in that window.
  Limit who has admin access, and do not keep the Outbox open to a wider group than the people who run
  the site.
- **Rate limits and counters live in each process's memory.** The sign-in, sign-up and password-reset
  limits per address, the per-address email limits, the club invite limit (20 an hour per officer), and
  the 30-second suspended-accounts cache all assume **one gunicorn worker**, which is what
  `render.yaml` runs. With more workers each one counts on its own (a limit is multiplied by the number
  of workers) and a counter resets whenever the service restarts or redeploys. Move them to a shared
  cache such as Redis before adding workers.
- **A NUL character in a URL or search box is refused with a 400** (`RefuseNulMiddleware`): PostgreSQL
  cannot store one, and nobody types one.
- **Outbox rows for retried reminders.** A reminder the provider refuses is retried on every run while
  the hour is open, so a long provider outage leaves up to six failed rows per registration.

## Uploaded media

`Resource.photo` uploads land in `MEDIA_ROOT` (`media/`). Render's default disk
is ephemeral, so uploaded photos do not survive a redeploy. Persistent storage
is out of scope for this project — seed photos should be committed to the repo
rather than uploaded through the admin.

## Troubleshooting

| Symptom | Cause |
|---|---|
| `ModuleNotFoundError: No module named 'django'` | Virtual environment not activated. Run `source venv/bin/activate`. |
| `permission denied for schema public` | Missing `GRANT ALL ON SCHEMA public TO campus_compass_user;` |
| `permission denied to create database` (during `pytest`) | Missing `ALTER USER campus_compass_user CREATEDB;` |
| `ImproperlyConfigured: SECRET_KEY` | `.env` missing or `SECRET_KEY` unset. |
| Pip installs fail on Django or Pillow | Virtual environment built with Python 3.11 or older. Delete `venv` and rebuild with `python3.12 -m venv venv`. |
| Commit rejected by a hook | A hook reformatted a file. Re-stage and commit again. |

## Keeping the demo's dates current

`seed_demo --full` anchors the demo's events and the Student Union Theater's showtimes to the day it
runs (six weeks of each), and `build.sh` runs it on every deploy. Between deploys,
`python manage.py roll_demo_dates` moves the seed's own events and showtimes that are more than a day
old forward by whole weeks (same weekday and time of day), never a student's event and never an
event the seed made past on purpose; `--dry-run` prints what would move. With `DEMO_MODE=True` (or
`DEMO_AUTO_ROLL=True`) the first request each day runs it automatically, under a database lock so two
workers cannot both run it. `build.sh` also runs it after seeding. `check_seed_drift` accepts a roll.

**Crowding.** An availability tip is live for three hours, so tips made by the seed would all be gone
three hours after a deploy and the crowd dot, the Not full filter and the Near Me availability bonus
would show nothing. `seed_demo` (and so every deploy) and `roll_demo_dates` therefore re-base the seed's
own availability tips: `created_at` goes back to the age the seed gives each one and `expires_at` is
set 48 hours ahead (`resources/demo_tips.py`). `roll_demo_dates` leaves a tip alone while it still has
more than 30 hours to run, so a second run on the same day moves nothing and `--dry-run` shows what
would move. With the daily roll on (`DEMO_MODE=True` or `DEMO_AUTO_ROLL=True`) the first request of
each day does this too, so the tips are live all day whenever anyone opens the site. **With both off,
tips are refreshed only when a deploy runs `build.sh` or someone runs `roll_demo_dates` by hand, and
crowding on a site that sits for more than two days will be empty.** A student's own tips, a tip the
votes resolved and the few tips the seed made old on purpose are never touched.

**Saved places.** `seed_demo --full` saves a few buildings, resources and parking facilities for
`test-0001` to `test-0008`, so Saved and the admin favourites analytics are not empty in a fresh demo.
