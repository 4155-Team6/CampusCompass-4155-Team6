# Group D — Clubs & Membership

## State
- Current phase: 5
- Current round: —
- Status: Phase 5 Task 5 (`Report` model — `target_type`, `target_id`,
  `description`, `status`, `resolved_by`) is **built and merged to `main`**
  via PR #30. Verified: applies cleanly, conflicting reports on the same
  target both persist as separate rows, `resolved_by` clears via `SET_NULL`
  if the resolving admin's account is removed, full test suite green.
- Phase 5 Tasks 6–7 (admin report queue with filter tabs, rate limiting) are
  not started. Phase 6 (clubs, roles, membership) is not started.
- Scope is clubs, registration, roles, membership, reports and rate limiting.
  Events (posting, registration, waitlists) moved to Group B in the plan
  revision — do not build event logic here.
- Awaiting: assignment of Phase 5 Tasks 6–7, or Phase 6.

## Files
- `Report` model, migration and tests live in `resources/models.py` /
  `resources/migrations/` / `resources/tests.py` alongside Group A's models —
  this app doesn't have a separate `docs/pipeline/group-d/*.md` build-notes
  file yet; add one here when a coder/tester/manager round is run for future
  Group D work.
