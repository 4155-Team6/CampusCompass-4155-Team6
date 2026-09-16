# Group C — Data & Seeding

## State
- Current phase: 2
- Current round: —
- Status: unblocked. Group A Phase 2 tasks 1–4 landed on `main` (PR #27,
  `484b639`) — `Building`, `Resource.building`, `Category.icon_key`/
  `rank_tier` and `ParkingFacility` all exist and are seedable via the
  ORM/shell/fixtures. They are not yet registered in Django admin (that's
  Group A's Task 9, still outstanding), so seed via management command/
  fixtures rather than hand-entry through `/admin/` for now.
- Hand-curate building and parking coordinates from the public campus map
  rather than scripting against UNCC's internal endpoints (see
  `docs/pipeline/shared/01-plan.md`, risks section).
- Awaiting: assignment of Phase 2 tasks 5–8.

## Files
(none yet)
