# Group D — Clubs, Membership, Reports & Rate Limiting

## State
- Current phase: 5
- Status:
  - Task 5 (`Report` model) merged via PR #30.
  - Task 6 (admin report queue) merged via PR #32 (`bug-fixes`).
  - Task 7 (rate limiting) and FINDING-1 (`Report.user` is `SET_NULL`) are
    on `group-d/phase5`.
- Phase 6 (clubs, roles, membership) is not started. See `00-branch-plan.md`.
- Events (posting, registration, waitlists) are Group A backend / Group B
  UI — do not build event logic here.

## Decisions
- FINDING-1: deleting a student **leaves their reports** in the queue and
  clears `user` (`SET_NULL`). Open campus-info corrections must not vanish
  with the account. New submissions still require a user; null only happens
  after deletion.

## Still unassigned
- Phase 5's deliverable mentions students reporting bad information, but no
  plan task assigns the student-facing submission form. Rate limiting is
  enforced on `Report.save` so a future form is covered automatically.

## Files
- `00-branch-plan.md` — branch layout and checkboxes.
- `05-task5-bug-report.md` — tester report for the Report model.
- `resources/rate_limit.py` — shared 25-per-7-days quota.
