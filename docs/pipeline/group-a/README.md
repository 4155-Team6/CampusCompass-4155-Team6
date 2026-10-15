# Group A — Backend & Core Logic

## State
- **Phases 11-13 slice built** on `group-a/phase11-13` (off `origin/main`
  `c897fd1`), not pushed. Tester round 1 fixed (see build notes, "Tester round 1"); awaiting re-test:
  `09-phase11-13-group-a-plan.md`, `10-phase11-13-group-a-build-notes.md`.
  Migrations `0015_building_parking_contacts`, `0016_building_access_windows`.
  T12 (contacts seed) and the T16 `_access` seed step are built
  (demo data is on main). Seed tester round 2 fixed; contacts seed is all-blank only (owner decision, D13). Pending: the two wiring edits in `student_views.py` /
  `notification_extras.py` (after Group B merges), Group C's `access_loader`,
  and the manual `.ics` check. Details in the build notes.
- Current phase: Phase 7 Tasks 3-8 (event registration logic) built on
  `group-a/phase7-registration-logic`, off `main`
  (`03-phase7-registration-build-notes.md`). Tasks 1-2 (the models) and
  Phase 5's Tip/Favorite/Notification + their functions were built in
  earlier sessions and are already on `main`; this doc's "Status" line
  below predates all of that and is kept only for the Phase 1/2 history.
- Status: Phase 1 complete. Phase 2 tasks 1–4 merged via PR #27. Phase 2
  Task 9 (admin map widget) and the `StudentProfile` slice of Phase 5 Task 1
  merged via PR #29. All Group A Phase 2 work is on `main`.
- Live: https://campus-compass-hz5d.onrender.com
- Event **backend** (Phase 7 models, registration, waitlists) is Group A's,
  not Group B's. The Events tab and event forms are Group B — stacked on
  top of `group-a/phase7-registration-logic`, since it calls the functions
  that branch adds.

## Open follow-ups
- `test_resource_building_is_nullable` is now in `resources/tests.py` (was
  flagged in `docs/pipeline/agent-notes.md` and missing until the bug-fixes
  branch).
- `SECURE_HSTS_SECONDS` / `check --deploy` W004 remains deferred on the shared
  Render host (BUG-A4).

## Files
- `01-task1-2-build-notes.md`, `01-task1-2-bug-report.md`,
  `01-task1-2-manager-review.md` — Phase 1.
- `02-task1-4-build-notes.md`, `02-task1-4-bug-report.md`,
  `02-task1-4-manager-review.md` — Phase 2 tasks 1–4.
- `02-task9-build-notes.md`, `02-task9-bug-report.md`,
  `02-task9-manager-review.md` — Phase 2 Task 9 + StudentProfile.
- `03-phase7-registration-build-notes.md` — Phase 7 Tasks 3-8, event
  registration/waitlist/visibility/notification logic.
- `07-phase14-group-a-plan.md`, `08-phase14-group-a-build-notes.md` — Phase
  14's club-less study sessions (the slice buildable without Group D's
  `Friendship` model).
- `09-phase11-13-group-a-plan.md`, `10-phase11-13-group-a-build-notes.md` —
  Phases 11-13 (directions, past events and `.ics`, contacts and report queue,
  building access and Near Me ranking, Updates versus tips feed).
