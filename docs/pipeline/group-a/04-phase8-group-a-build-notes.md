# Group A — Phase 8 Tasks 1, 2, 4 build notes (parking simulation and analytics)

Branch: `group-a/phase8-parking-simulation`, off `main`.

## Task

`docs/pipeline/shared/01-plan.md`, "Phase 8 — Parking simulation and
analytics": task 1 (simulated occupancy stepping), task 2 (running it on a
schedule in production), task 4 (admin analytics for most-favourited
resources/buildings). Task 3 (Group B's map/panel display of occupancy) is
not this branch's job.

## Decision made before writing any code: no live parking API is needed

The owner asked to hold any Phase 8 task that needed the school's parking
API/live-tracking access (not yet granted) and note it here as skipped.
Checked the plan text first: Phase 8 as written needs **no external API at
all** — task 1 is an explicit *simulation* (a management command stepping
`occupied_spaces` along a synthetic time-of-day curve), and every view that
shows a figure must label it "simulated" (the plan's own acceptance
criteria). `ParkingFacility`'s model docstring already said as much before
this branch touched anything ("`occupied_spaces` ... only meaningful once
Phase 8's occupancy simulation starts stepping it").

So there's nothing to skip here — confirmed with the owner before starting,
who chose to build Phase 8 as written rather than redesign it around a live
feed. If the team later decides to swap the simulation for the real feed
once API access arrives, that's a separate, not-yet-planned piece of work;
nothing below should be read as that.

## What was built

**`resources/parking.py`** (new) — the simulation itself, independent of
the management command so the curve math is unit-testable without hitting
the database:

- `CURVE_POINTS` / `target_occupancy_fraction(hour)` — a hand-picked,
  linearly-interpolated time-of-day curve (near-empty overnight, ramping up
  7-9am, peak 9am-2pm, ramping down 5-9pm). Not weekend-aware — the plan
  doesn't ask for that and a flat Mon-Sun curve is the simplest thing that
  satisfies "numbers rise through class hours and fall in the evening."
- `step_occupancy(current, total, hour, rng)` — one tick toward a jittered
  (`JITTER = 0.05`) version of that target, moving `STEP_FRACTION = 0.3` of
  the remaining gap rather than jumping straight to it, clamped to
  `[0, total]`. `rng` defaults to the `random` module but accepts a seeded
  `random.Random()` for a deterministic test.
- `step_all_facilities(now)` — steps every `ParkingFacility` with
  `total_spaces` set (untracked facilities, `total_spaces=None`, are never
  touched — task 1's "tracked facilities" wording, and `ParkingFacility`'s
  own null-means-untracked rule).

**`resources/management/commands/step_parking_occupancy.py`** (new) — thin
wrapper calling `step_all_facilities()`, same shape as
`complete_past_events.py`. Meant to run on a schedule in production, not by
hand.

**`render.yaml`** — added a `type: cron` service,
`campus-compass-step-parking-occupancy`, running the command every 10
minutes. Render has no free tier for Cron Jobs (the web service and
database do), so this is on the `starter` plan — a real recurring cost,
flagged in `docs/setup.md`'s deployment section and in a comment in
`render.yaml` itself, with instructions to remove the service from the
blueprint if that cost isn't wanted. The cron service needs its own
`ALLOWED_HOSTS` value even though it never serves HTTP, because
`settings.py`'s `ALLOWED_HOSTS` guard hard-errors on an empty value outside
`DEBUG` regardless of whether anything will ever check it — set to the
literal string `"localhost"`, which is never actually read for host
validation since nothing connects to this service over HTTP.
**Not verified against a real Render deploy** — written to match Render's
documented Blueprint schema (`type: cron`, `schedule`, `startCommand`,
`fromService` for sharing the web service's generated `SECRET_KEY`), but
someone with Render access should confirm on the next deploy.

**`resources/management/commands/seed_demo.py`** — bug fix, found while
manually running the simulation against the real seed data: `_seed_parking`
previously re-synced `occupied_spaces` from the static seed file on every
run, same as every other parking field. Since `build.sh` runs `seed_demo`
on every Render deploy, this would have silently reset every facility's
simulated occupancy back to its static starting value on every push to
`main` — undoing everything `step_parking_occupancy` had done since the
last deploy. Fixed so `occupied_spaces` is only set once, at creation;
every other field keeps syncing as before. Caught by hand (ran the command
against real seeded data, then ran `seed_demo` again and watched the values
get wiped), with a regression test added
(`test_seed_demo_does_not_reset_occupied_spaces_on_a_second_run`) —
`check_seed_drift` already excluded `occupied_spaces` from its own diff, so
it wouldn't have caught this itself; the gap was only in `seed_demo`.

**`resources/favorites.py`** — added `most_favorited(target_type, limit)`,
the admin analytics aggregate (not per-user, unlike every other function in
this file — noted in the module docstring). Resolves every favourited
target rather than just the top `limit` before trimming, so a stale
favourite pointing at a deleted target (the same case `favorites_for`
already handles) never shrinks the result below `limit` when enough real
ones exist.

**`resources/admin.py`** — a non-`ModelAdmin` page,
`/admin/analytics/favorites/`, listing the ten most-favourited resources
and the ten most-favourited buildings (task 4 — parking isn't part of this
one, per the plan's own wording). No model backs "most favourited," so this
follows Django's documented pattern for adding a plain view to the admin
site (extending `AdminSite.get_urls()`) rather than forcing it into a
`ModelAdmin`. This project never subclasses `AdminSite`, so rather than
introduce one for a single page, the existing `admin.site.get_urls` is
wrapped in place; `admin.site.admin_view()` is what gives the page the same
staff-login gate as every other admin page, same as a `ModelAdmin` would
get for free.

**`templates/admin/favorites_analytics.html`** (new) and
**`templates/admin/index.html`** (new, project-level override of Django's
own `admin/index.html`) — the page itself, and a link to it from the admin
home so a staff user can actually find it without knowing the URL.

**`docs/setup.md`** — documented the new paid cron job under the Render
deployment section, including how to opt out of it.

## Testing performed

`resources/test_phase8.py` (new, own file for the same end-of-file-conflict
reason `test_pwa.py` and `test_club_membership.py` are): the curve's shape
(class hours score higher than overnight and evening, stays in `[0, 1]`
everywhere), `step_occupancy`'s clamping and partial-step behaviour,
`step_all_facilities` only touching tracked facilities, the management
command running without error, the `seed_demo` regression above,
`most_favorited`'s ordering/limit/stale-target handling, and the admin
page's staff gate, content, and its link from the admin index. 15 tests,
all passing.

Also run: `black --check`, `ruff check`, `manage.py check`,
`makemigrations --check --dry-run` (no model changes in this branch), full
`pytest` (416 passed), `seed_demo` + `check_seed_drift` against real local
Postgres (clean), a manual run of `step_parking_occupancy` against the real
seeded data (confirmed values moved, in the expected direction for the
time of day), and `render.yaml` parsed with `yaml.safe_load` to confirm
it's syntactically valid (not the same as confirming Render accepts it —
see the caveat above).

## Not done on this branch

- Task 3 (Group B): parking availability on the map and detail panel,
  including the "availability not tracked" copy for a null-`total_spaces`
  facility. Every seeded facility currently has `total_spaces` set, so
  there's no example of the untracked case in the demo data yet — worth
  Group C seeding one if task 3 wants to demo that state.
- Any redesign toward a live parking feed. Nothing here is blocked on API
  access; see the decision note above.
