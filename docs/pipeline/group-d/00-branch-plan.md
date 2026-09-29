# Group D — Branch plan

One branch per phase, named to match the convention the other groups already
use (`group-a/phase2`, `group-c/phase2`). Group D has tasks in exactly two
phases of `docs/pipeline/shared/01-plan.md`: Phase 5 tasks 5–7 and Phase 6
tasks 1–8. Phases 1–4 carry no Group D tasks, and Phases 7–8 are entirely
Group A and Group B.

Events (posting, registration, waitlists) are not Group D's — the plan
revision moved event backend logic to Group A and event UI to Group B. Do not
build event logic on any of these branches.

## Status at the time of writing

Phase 5 Task 5 (the `Report` model) is **built and merged to `main`** via
PR #30. It has been through a tester round — see `05-task5-bug-report.md` —
which returned zero bugs, recommended six regression tests for commit, and
raised one design question for the team (FINDING-1, the CASCADE/SET_NULL
asymmetry between `Report.user` and `Report.resolved_by`).

Everything else below is unbuilt.

Tick each box as the task lands on its branch. A task counts as done when its
acceptance criteria in `01-plan.md` are met, not when the code is written.

- [x] Phase 5 Task 5 — `Report` model (merged, PR #30)
- [x] Phase 5 Task 5 follow-up — regression tests (merged, `ce8d15e`)
- [x] Phase 5 Task 6 — admin report queue
- [x] Phase 5 Task 7 — rate limiting
- [x] FINDING-1 — reports survive submitter deletion (`SET_NULL`)
- [x] Phase 6 Task 1 — `Club` model
- [x] Phase 6 Task 2 — `ClubRole` with permission flags
- [x] Phase 6 Task 3 — `ClubMembership`
- [x] Phase 6 Task 4 — president role created on approval
- [x] Phase 6 Task 5 — admin approval queue
- [ ] Phase 6 Task 6 — officer-add and student-request join flows
- [ ] Phase 6 Task 7 — voluntary leave and officer removal
- [ ] Phase 6 Task 8 — ownership transfer and succession

## Branches

| Branch | Base | Covers |
|---|---|---|
| `group-d/phase5` | `main` | Phase 5 tasks 6–7, plus Task 5 test follow-up |
| `group-d/phase6-club-models` | `main`, after `group-d/phase5` merges | Phase 6 tasks 1–5 |
| `group-d/phase6-membership` | `group-d/phase6-club-models` | Phase 6 tasks 6–8 |

Phase 6 is split across two branches because eight tasks spanning three
models, an admin queue, membership views and succession logic is too much for
one review. Group A hit the same problem in Phase 2 and split off
`group-a/phase2-task9`. The seam is chosen so the `Notification` dependency
(see below) falls entirely on the second branch.

---

## `group-d/phase5`

Base: `main`.

Work the items in order. The tests were meant to go first so there is a
safety net under the model before Tasks 6 and 7 build on it; they turned out
to already be on `main`, so this branch starts at Task 6.

- [x] **Task 5 follow-up — commit the regression tests.** Already done on
  `main` in commit `ce8d15e`, before this branch was cut. All six pytest
  functions the tester recommended are in `resources/tests.py`:
  resolver-deletion clearing `resolved_by` without touching the report,
  submitter-deletion cascading the report away, contradictory reports on one
  target both persisting, newest-first ordering, the DB-level
  `CHECK (target_id >= 0)`, and `.save()` accepting an invalid choice that
  `full_clean()` rejects. Verified by running the suite: 26 passed.

- [x] **Task 6 — admin report queue.** `Report` is registered in
  `resources/admin.py` with `list_filter` on `target_type` and `status`.
  Conflicting reports on one target render as separate rows; description is
  in `list_display` so they are distinguishable.

- [x] **Task 7 — rate limiting.** Combined cap of 25 submissions per user
  per rolling 7-day window, counted from existing rows. Implemented as
  `resources/rate_limit.py`: `SUBMISSION_SOURCES` is a list of
  `(user, since) -> timestamps` callables, currently
  `report_submission_times` only. `Report.save` calls `assert_can_submit`
  on create. Tips and club registrations append themselves to
  `SUBMISSION_SOURCES` later. A 26th submission raises
  `SubmissionLimitExceeded` naming when the user can submit again.

- [x] **FINDING-1 — reports survive account deletion.** Decision: keep the
  report, clear the reporter (`Report.user` is `SET_NULL`, nullable). Open
  campus-info corrections must not vanish because a student deleted their
  account. Matches `resolved_by` and the plan's rule that reports are never
  silently discarded. Migration `0005_report_user_set_null`.

---

## `group-d/phase6-club-models`

Base: `main` (after `group-d/phase5` merged). Club registration calls the
Phase 5 rate limiter rather than duplicating it.

Covers Phase 6 tasks 1–5:

- [x] **Task 1 — `Club` model.** Case-insensitive unique constraint on
  `name` (`club_name_ci_unique`, same `Lower("name")` pattern as Category),
  `status` (`pending` / `approved` / `rejected`), `approved_by`, plus
  `submitted_by` (needed to assign the president) and `rejection_reason`.
  Duplicate names are rejected on `ClubRegistrationForm` with "A club with
  this name already exists." and `register_club` creates no extra row.
- [x] **Task 2 — `ClubRole`.** Fixed seeded set per club: President (1),
  Vice President (2), Officer (3), Treasurer (4), Member (5), with the four
  permission flags. `seed_default_roles` in `resources/clubs.py`.
- [x] **Task 3 — `ClubMembership`.** `user`, `club`, nullable `role`,
  `status` (`requested` / `active` / `removed`). Unique per user+club; one
  user may belong to many clubs.
- [x] **Task 4 — president role on approval.** `approve_club` / 
  `ensure_president` create the rank-1 president role if needed and assign
  the submitter as an active president. Registration also assigns this so a
  pending club already has a president (plan acceptance criterion).
- [x] **Task 5 — admin approval queue.** `ClubAdmin` is filtered by status;
  `ClubAdminForm` requires `rejection_reason` when status is rejected;
  rejected clubs stay out of `Club.objects.visible()`.
- [x] **Wire club registration into the Phase 5 rate limiter.**
  `club_registration_times` is in `SUBMISSION_SOURCES`. `Club.save` checks
  the cap on create.
- [x] **Expose `user_can_post_events(user, club)`** in `resources/clubs.py`
  for Group B Phase 7 Task 11.

---

## `group-d/phase6-membership`

Base: `group-d/phase6`.

Covers Phase 6 tasks 6–8:

- [ ] **Task 6 — joining.** Officers may add members directly; students may
  request to join. Anyone holding `can_approve_members` may approve. Until a
  club has someone else with that permission, the president approves.
- [ ] **Task 7 — leaving and removal.** Members may leave voluntarily;
  officers holding `can_manage_members` may remove them.
- [ ] **Task 8 — ownership transfer and succession.** A voluntary hand-off
  drops the outgoing president to plain member. A president who leaves has
  their role removed entirely. A president departing without transferring
  triggers automatic nomination of the next-lowest rank, notified in-app to
  confirm or pass it on, with the club flagged as awaiting confirmation. When
  no ranked member remains, a site admin force-transfers.

### Dependency to resolve before starting

Task 8 requires notifying the nominated member, and the `Notification` model
is Group A's Phase 5 Task 8, which does not exist yet. Confirm a timeline with
Group A before this branch starts. This is the reason the Phase 6 split falls
where it does — tasks 1–5 can proceed regardless.

---

## Out of scope for every branch here

Event models, event registration, waitlists, and the Events tab. Tips,
favourites and the notification bell (Group A and Group B). Any student-facing
report submission form — the plan assigns Group D the `Report` model, the
admin queue and rate limiting only, and no plan entry currently covers the
submission UI even though Phase 5's deliverable implies one. Raise that gap
with the team rather than absorbing it silently.
