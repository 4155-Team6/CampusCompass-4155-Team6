# Group B — Frontend, Map & Events

## State
- Current phase: 3
- Status: Phase 3 map work exists on `origin/group-b/phase3-map` and is **not
  merged**. There is no open pull request for that branch. `main` still
  serves only the Django admin and a placeholder landing page.
- Group C's Phase 2 seed data is on `main` (PRs #28 and later seed
  extensions). Distance helper (Phase 3 Task 8) is Group C's open PR #31,
  not on `main` yet.
- Owns the map/UI, the Events **tab**, and event **forms**. Event **backend**
  (models, registration logic, waitlists) is Group A, per
  `docs/pipeline/shared/01-plan.md`. Do not start event models here.

## Awaiting
- Open a PR for `group-b/phase3-map` against `main` so the midterm map can
  land. Phase 3 Task 10 (deploy/verify seeded pins on Render) also needs
  that merge plus `seed_demo` in the Render build (now in `build.sh`).

## Files
Map templates/JS live on `group-b/phase3-map`, not on `main`.
