# Group A — Backend & Core Logic

## State
- Current phase: 2 closed; next is Phase 4 (Near Me ranking) and Phase 5
  (auth, tips, favourites, notifications).
- Status: Phase 1 complete. Phase 2 tasks 1–4 merged via PR #27. Phase 2
  Task 9 (admin map widget) and the `StudentProfile` slice of Phase 5 Task 1
  merged via PR #29. All Group A Phase 2 work is on `main`.
- Live: https://campus-compass-hz5d.onrender.com
- Event **backend** (Phase 7 models, registration, waitlists) is Group A's,
  not Group B's. The Events tab and event forms are Group B.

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
