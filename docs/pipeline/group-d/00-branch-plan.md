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
- [ ] Phase 5 Task 7 — rate limiting
- [ ] Phase 6 Task 1 — `Club` model
- [ ] Phase 6 Task 2 — `ClubRole` with permission flags
- [ ] Phase 6 Task 3 — `ClubMembership`
- [ ] Phase 6 Task 4 — president role created on approval
- [ ] Phase 6 Task 5 — admin approval queue
- [ ] Phase 6 Task 6 — officer-add and student-request join flows
- [ ] Phase 6 Task 7 — voluntary leave and officer removal
- [ ] Phase 6 Task 8 — ownership transfer and succession

## Branches

| Branch | Base | Covers |
|---|---|---|
| `group-d/phase5` | `main` | Phase 5 tasks 6–7, plus Task 5 test follow-up |
| `group-d/phase6` | `main`, after `group-d/phase5` merges | Phase 6 tasks 1–5 |
| `group-d/phase6-membership` | `group-d/phase6` | Phase 6 tasks 6–8 |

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

- [ ] **Task 7 — rate limiting.** A combined cap of 25 submissions per user
  per rolling 7-day window across tips, reports and club registrations,
  computed by counting existing rows rather than from a stored counter table.
  Only one of the three sources exists today: `Tip` is Group A's Phase 5
  Task 2 and is unbuilt, and club registrations are Group D's own Phase 6
  Task 1. Build the limiter as a helper that sums across a registered list of
  submission sources and ship it counting `Report` alone, so Phase 6 can add
  itself as a source rather than forcing a rewrite. Acceptance criterion: a
  26th submission inside the window is rejected with a clear message naming
  when the user can submit again.

- [ ] **Before opening the PR — resolve FINDING-1.** Get a team decision on
  FINDING-1 from the tester report — whether deleting a
  student's account should take their open reports with it (current CASCADE
  behavior) or leave them with the reporter cleared. Either answer is
  defensible; the point is to decide it deliberately. If the answer is "leave
  them," the field change belongs on this branch, not a later one.

---

## `group-d/phase6`

Base: `main`, cut after `group-d/phase5` merges — the club registration form
needs to call the Phase 5 rate limiter rather than duplicate it.

Covers Phase 6 tasks 1–5:

- [ ] **Task 1 — `Club` model.** Case-insensitive unique constraint on
  `name`, `status` (`pending` / `approved` / `rejected`), `approved_by`. A
  registration using an existing name in any status is rejected at the form
  with a clear error and creates no row. Follow the `Lower("name")`
  constraint pattern already used by `Category`.
- [ ] **Task 2 — `ClubRole`.** `club`, `title`, `rank` (1 president,
  2 vice president, 3 officer, 4 treasurer, higher for plain members) and the
  four permission flags `can_post_events`, `can_edit_club_info`,
  `can_manage_members`, `can_approve_members`. Roles come from a fixed seeded
  set per club; clubs do not invent titles.
- [ ] **Task 3 — `ClubMembership`.** `user`, `club`, nullable `role`,
  `status` (`requested` / `active` / `removed`). One user may belong to many
  clubs.
- [ ] **Task 4 — president role on approval.** Create a rank-1 president role
  and assign it to whoever submitted the registration.
- [ ] **Task 5 — admin approval queue** for pending clubs. Rejection records
  a reason and the club stays hidden.
- [ ] **Wire club registration into the Phase 5 rate limiter** as a
  submission source.
- [ ] **Expose a `can_post_events` permission helper** for Group B to call.
  Their Phase 7 Task 11 gates the event creation form on it, so hand them the
  function signature once it exists — the Phase 6 acceptance criterion "a
  member without `can_post_events` cannot reach the event creation form" is
  only satisfiable jointly.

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
