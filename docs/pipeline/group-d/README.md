# Group D — Clubs, Membership, Reports & Rate Limiting

## State
- Current phase: 5
- Status: Phase 5 Task 5 (`Report` model) is **built and merged to `main`**
  via PR #30. Tester round: `05-task5-bug-report.md` (0 bugs). Regression
  tests from that round are on `main` (`ce8d15e`).
- Phase 5 Task 6 (admin report queue with filter by target type) is built on
  the `bug-fixes` branch. Phase 5 Task 7 (rate limiting) is **not started**.
- Phase 6 (clubs, roles, membership) is not started. See `00-branch-plan.md`.
- Events (posting, registration, waitlists) are Group A backend / Group B
  UI — do not build event logic here.

## Open decisions
- FINDING-1 from `05-task5-bug-report.md`: deleting a student currently
  deletes their reports (`CASCADE` on `Report.user`). The team has not
  chosen whether that is intentional. Do not change it until they do.
- Phase 5's deliverable mentions students reporting bad information, but no
  plan task assigns the student-facing submission form.

## Files
- `00-branch-plan.md` — branch layout and checkboxes for remaining work.
- `05-task5-bug-report.md` — tester report for the Report model.
