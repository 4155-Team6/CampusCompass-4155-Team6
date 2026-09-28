# Group C — Data & Seeding

## State
- Current phase: 2 closed on `main`; Phase 3 Task 8 in review.
- Status: Phase 2 tasks 5–8 (buildings, parking, categories, resources seed)
  are on `main` via PR #28 and follow-up seed commits. Admin registration
  (Group A Task 9) is also on `main`, so `/admin/` is usable for hand edits.
- `python manage.py seed_demo` is idempotent and **updates existing rows**
  (categories, resource M2M, building/parking fields) rather than only
  inserting. `python manage.py check_seed_drift` is the read-only comparison.
- Phase 3 Task 8 (Haversine distance helper) is **open PR #31**
  (`group-c/haversine-distance`) and is not on `main`.

## Files
- `resources/seed_demo_data.py` — the dataset.
- `resources/management/commands/seed_demo.py` — load/update command.
- `resources/management/commands/check_seed_drift.py` — drift report.
