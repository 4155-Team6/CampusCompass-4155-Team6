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
  model) are **built, tested (0 bugs), manager-signed-off (see
  `02-task1-4-manager-review.md`), and merged to `main`** via PR #27
  (`484b639`). This unblocked Group C's seed-data tasks (5–8), which can run
  via the ORM/shell/fixtures.
- Phase 2 Task 9 (admin registration + map-click widget for Building,
  Resource and ParkingFacility) and the early `StudentProfile` slice of Phase
  5 Task 1 are **built, tested (0 open bugs after one fix round — see
  `02-task9-bug-report.md`), and manager-signed-off** (see
  `02-task9-manager-review.md`) on branch `group-a/phase2-task9`.
- **Phase 2 is now fully closed for Group A — all of tasks 1–9 are built,
  tested and manager-signed-off.** Task 9's branch is ready to merge.
- Awaiting: PR + merge of `group-a/phase2-task9` to `main`. Non-blocking
  follow-ups noted by the manager: consider committing the tester's
  adversarial widget-edge-case tests in a future round, and a manual
  browser click-through on the Leaflet widget before any live demo (no
  browser tool was available to verify this automatically).

## Files
- `01-task1-2-build-notes.md` — Phase 1 build notes (Tasks 1–2, both rounds),
  including the verbatim fresh-clone transcript and the real-PostgreSQL
  verification.
- `01-task1-2-bug-report.md` — Phase 1 tester report.
- `01-task1-2-manager-review.md` — Phase 1 manager sign-off, 2026-09-10.
- `02-task1-4-build-notes.md` — Phase 2, Round 1 build notes (Tasks 1–4):
  `Building`/`ParkingFacility` models, `Resource.building` FK, `Category`
  fields, migration and real-Postgres verification transcripts.
- `02-task9-build-notes.md` — Phase 2 Task 9 build notes: admin registration
  for all four models, and the hand-built Leaflet click-on-a-map widget for
  Building/Resource/ParkingFacility latitude/longitude.
- `02-task9-bug-report.md` — Phase 2 Task 9 tester report, including the
  `StudentProfile` addition and a re-verification pass after a fix round.
- `02-task9-manager-review.md` — Phase 2 Task 9 manager sign-off, closing out
  Phase 2 for Group A.

Phase 1's history stays in these files as a record. New Phase 2 work will get
its own numbered files (`02-task<n>-*.md`) per the coder agent's convention.
