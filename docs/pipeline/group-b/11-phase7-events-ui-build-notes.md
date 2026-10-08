# Group B — Phase 7 Tasks 9-12 build notes (events UI)

Branch: `group-b/phase7-events-ui`, **stacked on top of**
`group-a/phase7-registration-logic` (not `main`) — this branch calls
`resources/events.py`'s functions, which only exist on that branch until
it merges. Opening this branch's PR: target the Group A branch's PR (or
rebase onto `main` once Group A merges first).

## Task

`docs/pipeline/shared/01-plan.md`, "Phase 7 — Events and registration",
tasks 9-12: the Events tab, event pins on the map, the creation/editing
form, and a student's own registered/waitlisted/completed view.

## Decisions made

- **"Newest day first" (task 9) read as "soonest upcoming first" by
  default**, with a `?sort=newest` option (by `created_at`) for "what did
  I miss" use. The plan's phrase is ambiguous for a forward-looking
  schedule; soonest-first is the standard convention for an events list
  and matches `Event.Meta.ordering`.
- **The "Post an event" entry point lives on the club page's Manage
  section**, gated by a new `can_post_events` filter in
  `resources/templatetags/club_extras.py` (same pattern that file's
  `active_member_count` already uses: Group D's `club_detail` view
  doesn't carry this flag in its context, so the template asks for it
  directly rather than Group B changing Group D's view). This also
  widened the Manage section's own visibility: previously only
  `can_approve`/`can_manage` showed it; an Officer (who can post events
  but can't approve/manage members) now sees a Manage section too, with
  only the "Post an event" link in it.
- **A members-only event 404s (not 403s)** for a non-member who reaches
  its URL directly — same "hidden means 404" rule pending/rejected clubs
  already use, via `get_object_or_404(events.visible_events_for(user), ...)`
  reusing Group A's one visibility function rather than re-deriving the
  check.
- **The overlap warning (task 4) is surfaced two ways**: a quiet note on
  the event page itself (so a student sees a conflict before clicking
  Register, using `events.overlapping_registrations` ambiently) and a
  flashed message after a successful registration — never a block,
  matching the plan.
- **Officer actions (cancel/reactivate/remove/admit) don't gate on
  `PermissionDenied` in the view.** `events.py`'s functions already raise
  `ValidationError` for the wrong actor; the view just flashes it, the
  same pattern `resources/views.py`'s `submit_report` already uses for
  Group D's functions. Only `event_create`/`event_edit` (GET pages, not
  POST actions) use `PermissionDenied` → 403, matching
  `club_pages.club_transfer`'s precedent.
- **Map event pins**: one marker per building with an upcoming event
  (not one per event) — several events share one pin and a count badge,
  reusing the existing `.cc-badge` class. An event with no `building`
  (location-detail-only / off-campus) never reaches the map at all —
  still on the Events tab, just no pin, since it has no coordinates.
  **Found and fixed during manual verification**: the first version
  placed the pin at the building's exact coordinates, which put it
  directly underneath the building pin (same z-order region, fully
  occluded) — fixed by offsetting it `RING_METRES` away, the same
  distance the existing co-located-resource fan-out already uses.

## What was built

- `resources/event_forms.py` — `EventForm` (title/description/building/
  location_detail/start_time/end_time/capacity/waitlist_cap/members_only;
  `datetime-local` widgets with explicit `input_formats`; rejects an end
  time at or before the start time).
- `resources/event_views.py` (new, separate from `student_views.py` —
  one responsibility per module) — `events_list`, `event_detail`,
  `event_register`/`event_unregister`, `event_create`/`event_edit`,
  `event_cancel`/`event_reactivate`, `event_attendee_remove`/
  `event_attendee_admit`, `my_events`.
- `resources/urls.py` — `events_placeholder` retired; the real routes
  added (list, detail, register/unregister, create/edit, cancel/
  reactivate, attendee remove/admit, `/events/mine/`).
- `resources/views.py` — `map_payload()` gets an `events` key: active
  events in the coming week with a building, via
  `events.visible_events_for(viewer)` so a members-only event's pin is
  genuinely absent for a non-member, not just unclickable.
- `static/resources/map.js` — a `calendar` icon, one pin per building
  with upcoming events (badge shows the count), popup listing each one
  with a Details link; `static/css/map.css` gets `--event` (light + dark)
  and `.cc-pin--event`.
- Templates: `events.html` (list, rewritten), `event_detail.html`,
  `event_form.html` (create and edit share it), `my_events.html`
  (new); `club_detail.html` gets the "Post an event" link.
- `resources/student_views.py` — dead `events_placeholder` view removed
  (nothing referenced it after the URL swap).
- Tests: `resources/test_phase7_events_ui.py` (new, 20 tests) for the
  views/forms/club-page wiring; `resources/tests.py` gains a map-payload
  test for the new `events` key and the two query-count tests bump by
  one (the new `visible_events_for` query map_payload now always runs).

## How to run it

`python manage.py migrate` (no new migration), `python manage.py
seed_demo`, `python manage.py runserver`. Sign in as `test-0001` (see
`resources/seed_demo_data.py` for the password), open `/events/`, pick a
seeded event, register; fill a test event to capacity (post one from a
club's Manage section with `capacity=1`) and confirm the next
registration waitlists; unregister the first and confirm the waitlisted
student is promoted and notified; open `/map/` and search a building with
an upcoming event to see its pin.

Verified: `black --check`, `ruff check`, `manage.py check`,
`makemigrations --check --dry-run`, full `pytest` (386 passing),
`seed_demo` run twice (idempotent), `check_seed_drift` clean, and a full
live-browser pass covering: posting an event, filling it to capacity,
confirming the waitlist, unregistering to trigger promotion (confirmed
both in the UI and via the actual `Notification` row), and the map pin's
popup (where the mis-positioned-pin bug above was caught and fixed).
