# Group A — Phase 7 Tasks 3-8 build notes (event registration logic)

Branch: `group-a/phase7-registration-logic`, off `main` (Phase 7 Tasks 1-2
— the `Event`/`EventRegistration` models — already on `main`).

## Task

`docs/pipeline/shared/01-plan.md`, "Phase 7 — Events and registration",
tasks 3-8: registration/waitlist logic, the overlap warning, non-member
registration and officer removal, members-only visibility and
cancel-on-leave, cancellation notifications and archive-on-departure, and
the end-of-event `registered` → `completed` flip. Tasks 9-12 (the UI) are
Group B's, on a separate branch stacked on top of this one — see below.

## Decisions made before writing any code

- **Event-management permission reuses `ClubRole.can_post_events`** (owner
  decision during planning) rather than adding a new field. Whoever can
  create an event can also cancel it, manage its attendees, and reactivate
  it. No migration, matches the plan's own wording for task 11 ("gated by
  `can_post_events`").
- **No scheduler exists in this project** for task 8's end-of-event status
  flip (checked: no cron/periodic-task pattern anywhere in the codebase).
  `events.complete_past_events()` is exposed two ways: the
  `complete_past_events` management command (for a real deploy's
  scheduler) and a call from Group B's "my events" view before it renders,
  so a student's status is always correct without one actually running.

## What was built

**`resources/events.py`** (new) — the registration logic, one function per
plan task, mirroring `resources/clubs.py`'s style (`ValidationError`
messages, `transaction.atomic()` + `select_for_update()` on `Event` for
every capacity-sensitive write — same race-prevention pattern as the
club-succession fix, BUG-12):

| Function | Task | Notes |
|---|---|---|
| `register_for_event` | 3, 5, 6 | capacity → waitlist → `REGISTRATION_FULL`; blocks members-only for non-members, a past officer-removal, an inactive/ended event, or an already-open registration. Re-registering after a voluntary cancel reuses the same row — the unique `(user, event)` constraint allows no other way. |
| `unregister_from_event` | 3 | frees a seat, promotes the first waitlisted registrant, notifies them, renumbers the rest. |
| `overlapping_registrations` | 4 | read-only; never raises. The view (Group B) decides what to do with a non-empty result — the plan says this is a warning, not a block. |
| `officer_remove_attendee` | 5 | `can_post_events`-gated; same promotion-on-vacancy as unregistering. |
| `admit_past_capacity` | 3 | `can_post_events`-gated; forces a registration over capacity. |
| `cancel_event` | 7 | `can_post_events`-gated; notifies every open (registered/waitlisted) registrant, not already-cancelled/completed ones. |
| `reactivate_event` | 7 | `can_post_events`-gated; any current officer, not necessarily the original creator (they may have left). |
| `complete_past_events` | 8 | bulk, no row lock needed — a one-way time transition, never racing a capacity decision. |
| `visible_events_for` | 6 | excludes `members_only` events for a non-member/anonymous viewer; shared by whatever Group B's list/map/search end up calling. |
| `cancel_members_only_registrations_on_departure` | 6 | called from `clubs.py`, not a view. |
| `archive_events_created_by` | 7 | called from `clubs.py`, not a view. |

**`resources/clubs.py`** — `leave_club` and `remove_member` each gained a
guarded `if was_active:` block (captured before the membership status is
overwritten) calling the two departure hooks above, with a *local* import
of `resources.events` inside the function. `events.py` imports
`user_can_post_events` from `clubs.py` at the top of the file; importing
`resources.events` back at the top of `clubs.py` would be circular, so
only one side defers. A withdrawn `REQUESTED` join request does **not**
trigger either hook — it never carried members-only access or
event-creation rights to begin with (covered by
`test_withdrawing_a_pending_request_does_not_archive_or_cancel_anything`).

**`resources/management/commands/complete_past_events.py`** (new) — thin
wrapper, same shape as `check_seed_drift.py`.

**`resources/seed_demo_data.py` / `seed_demo.py`** — `SAMPLE_EVENT_REGISTRATIONS`
(one registration per demo account, each on a real, currently-future
seeded event) + `_seed_event_registrations`, run through
`events.register_for_event` itself (not a raw `.create()`) the same way
`_seed_clubs` goes through the real club functions, so seed data obeys the
same capacity/waitlist rules a real registration would.

**Tests**: `resources/test_events.py` (new, 35 tests) — every function
above, every acceptance criterion in the plan, plus a real
`threading.Barrier` concurrency test
(`test_concurrent_registrations_for_the_last_seat_never_oversell_capacity`)
proving the row lock actually serializes two students racing for the last
seat, the same pattern as `test_club_succession.py`'s BUG-12 regression
test. `test_phase7_models.py`'s docstring updated — it no longer claims
registration logic is unbuilt.

## How to run it

Same as always: `python manage.py migrate` (no new migration — this branch
is logic only, no model change), `python manage.py seed_demo`,
`python manage.py runserver`. No new dependency.

Verified: `black --check`, `ruff check`, `manage.py check`,
`makemigrations --check --dry-run`, full `pytest` (365 passing),
`seed_demo` run twice (idempotent), `check_seed_drift` clean. No live
browser pass for this branch — there's no UI yet; `test_events.py` plus a
`manage.py shell` session against the seeded data is the verification.

## For Group B (next branch, stacked on this one)

`events.py`'s public functions and `ValidationError` message constants are
the surface to build the UI against — see the table above for which plan
task each one covers. `visible_events_for(user)` is the one to reuse for
the events list, the map payload, and search, so the members-only
visibility rule isn't re-implemented three times.
