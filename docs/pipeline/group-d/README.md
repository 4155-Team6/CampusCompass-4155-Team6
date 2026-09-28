# Group D — Clubs, Membership, Reports & Rate Limiting

## State
- Current phase: 6
- Status:
  - Phase 5 Tasks 5–7 and FINDING-1 are on `main` (PRs #30, #32, #33).
  - Phase 6 tasks 1–5 (club models, roles, membership, president-on-approval,
    admin approval queue, rate-limit wiring, `user_can_post_events`) are on
    `group-d/phase6-club-models`.
- Phase 6 tasks 6–8 (join/leave/succession) wait for
  `group-d/phase6-membership`.
- Events (posting, registration, waitlists) are Group A backend / Group B
  UI — do not build event logic here.

## Decisions
- FINDING-1: deleting a student **leaves their reports** in the queue and
  clears `user` (`SET_NULL`).
- Club role titles are a fixed seeded set (President, Vice President,
  Officer, Treasurer, Member). Clubs do not invent titles.

## For Group B
Gate the event creation form with:

```python
from resources.clubs import user_can_post_events

if not user_can_post_events(request.user, club):
    # refuse / hide the form
```

## Files
- `00-branch-plan.md` — branch layout and checkboxes.
- `05-task5-bug-report.md` — tester report for the Report model.
- `resources/rate_limit.py` — shared 25-per-7-days quota.
- `resources/clubs.py` — register / approve / reject / `user_can_post_events`.
