# Group C — Data & Seeding

## State
- Phase 2: seed counts are met — 44 buildings, 29 parking facilities,
  47 resources (8 standalone), and 5 categories.
- Phase 2 personal observation: **BLOCKED** — the repository contains no
  evidence that vending/charging locations were personally observed by the team.
- Status: Phase 2 tasks 5–8 (buildings, parking, categories, resources seed)
  are on `main` via PR #28 and follow-up seed commits. Admin registration
  (Group A Task 9) is also on `main`, so `/admin/` is usable for hand edits.
- `python manage.py seed_demo` is idempotent and **updates existing rows**
  (categories, resource M2M, building/parking fields) rather than only
  inserting. `python manage.py check_seed_drift` is the read-only comparison.
- Phase 3 Task 8 (Haversine distance helper): **COMPLETED** on `main`.
- Phases 1, 4, 5, and 6: **COMPLETED — no Group C task assigned in this phase.**

## Files
- `resources/seed_demo_data.py` — the dataset.
- `resources/management/commands/seed_demo.py` — load/update command.
- `resources/management/commands/check_seed_drift.py` — drift report.
- `resources/utils.py` — Haversine distance helper.
