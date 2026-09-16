# Group A — Backend & Core Logic

## State
- Current phase: 2
- Current round: 1
- Status: Phase 1 (models, Django/Postgres/Render setup) complete and closed.
  Render deployed and verified live at
  https://campus-compass-hz5d.onrender.com. Phase 1 tasks 3–5 from the original
  plan (auth, admin registration, click-to-place-pin) were folded into Phase 2
  of the revised plan rather than run as a separate round — see
  `docs/pipeline/shared/01-plan.md`.
- Phase 2 Tasks 1–4 (`Building` model, nullable `Resource.building` FK +
  `Resource` time fields, `Category.icon_key`/`rank_tier`, `ParkingFacility`
  model) are **built, tested (0 bugs — see `02-task1-4-bug-report.md`), and
  merged to `main`** via PR #27 (`484b639`). This unblocks Group C's
  seed-data tasks (5–8), which can run via the ORM/shell/fixtures — the new
  models are not yet registered in the admin (that's Task 9, still
  outstanding).
- Phase 2 Task 9 (admin registration + map-click widget) is Group A's but was
  explicitly out of scope for this round — still not started.
- Awaiting: manager sign-off on Tasks 1–4, and assignment of Task 9.

## Files
- `01-task1-2-build-notes.md` — Phase 1 build notes (Tasks 1–2, both rounds),
  including the verbatim fresh-clone transcript and the real-PostgreSQL
  verification.
- `01-task1-2-bug-report.md` — Phase 1 tester report.
- `01-task1-2-manager-review.md` — Phase 1 manager sign-off, 2026-09-10.
- `02-task1-4-build-notes.md` — Phase 2, Round 1 build notes (Tasks 1–4):
  `Building`/`ParkingFacility` models, `Resource.building` FK, `Category`
  fields, migration and real-Postgres verification transcripts.

Phase 1's history stays in these files as a record. New Phase 2 work will get
its own numbered files (`02-task<n>-*.md`) per the coder agent's convention.
