# Group A — Phase 10 build notes (tips overhaul, tasks 1-5)

Branch: `group-a/phase10-tips-overhaul`, off `main`.

## Task

Built exactly per `docs/pipeline/group-a/05-phase10-group-a-plan.md`, the
architect sub-plan for this slice (master plan's Phase 10, Group A tasks
1-5). Both decisions the plan flagged as the owner's call were confirmed
before implementation started: `TipVote` does not join the submission-cap
rate limit, and legacy seeded `Tip` rows get no `expires_at` backfill. Both
match the plan's own recommendation, so nothing in the plan's task
breakdown changed as a result.

## What was built

Followed the plan's 8 tasks in order; implementation matched the plan
closely enough that there's little to add beyond what's already written
there. Differences worth recording:

- **`CheckConstraint` uses `condition=`, not `check=`.** The plan's code
  sketch used `check=` (the long-standing kwarg name); running it surfaced
  a `RemovedInDjango60Warning` — Django 5.1 renamed it to `condition=` and
  deprecated the old name. Switched before generating the migration; the
  deconstructed migration state is identical either way
  (`makemigrations --check` confirms no diff), so this was a same-migration
  fix, not a design change.
- **Message constants live in `resources/models.py`, not `tips.py`,** for a
  reason not spelled out in the plan's prose: `Tip.clean()`/`save()` need
  them, and `tips.py` already imports `Tip` from `models.py` — the reverse
  import would be circular. `tips.py` imports the two constants from
  `models.py` instead (same direction it already depends in), and reuses
  them in `create_tip`'s own checks so the model-level and function-level
  error text can never drift apart.
- **Confirmed Django's related-manager descriptor does expose the custom
  `TipQuerySet` methods** (`resource.tip_set.active()`,
  `building.tips.not_expired()`) — the one thing task 4 flagged as "confirm
  during implementation, don't assume." It does, with `objects` left as the
  default manager; no `Meta.base_manager_name` needed.

## Testing performed

- `resources/test_phase5_models.py`: extended with `CheckConstraint`
  coverage (both via `bulk_create`, the one write path that skips
  `Tip.save()` entirely, and via `clean()`/`save()` directly), `tip_type`/
  `status` defaults, building-only creation, and a `TipVote` section
  mirroring `Favorite`'s own unique-constraint tests.
- `resources/test_phase5_backend.py`: every `create_tip` call updated for
  the new required `tip_type`; added coverage for `building`, the expiry
  presets, and every new `ValidationError` path. `latest_signals` tests
  rewritten for expiry/status-based filtering (no more `since=`), plus new
  tests confirming a building-only tip never appears in a resource-keyed
  result and a non-availability tip type is ignored.
- `resources/test_tip_votes.py` (new): `cast_vote`, the resolution rule
  (author-immediate vs. 10-distinct-others, a repeat vote not
  double-counting, switching a vote away removing it from the count),
  `_extend_expiry`, `reactivate_tip`, and a `threading.Barrier` concurrency
  test — 9 resolved votes cast sequentially, then the 10th and 11th race
  for the threshold. Caught two bugs in the test itself while writing it,
  not in the implementation: the "repeat vote" test's original voter count
  accidentally summed to the threshold inside the setup loop, resolving the
  tip before the assertion it was testing for ever ran; and the concurrency
  test's final count assumed both racing votes would be recorded, when
  `cast_vote`'s own "reject voting on an already-resolved tip" rule (an
  explicit plan requirement) means the loser of the race is correctly
  rejected, not silently recorded — exactly the behaviour the lock exists
  to produce. Both fixed in the test; ran the concurrency test 5 times
  after fixing to rule out flakiness.
- `resources/tests.py`: `test_rank_resources_ignores_a_tip_older_than_the_
  recent_window` renamed to `test_rank_resources_ignores_an_expired_tip`
  and rewritten to set `expires_at` directly; added
  `test_rank_resources_ignores_a_resolved_tip`; the two unrelated
  `rank_resources`/`Tip` tests needed no change, confirmed still passing.
- `resources/ranking.py`, `resources/student_views.py`: updated per tasks
  5 and 6; no test changes needed beyond what's already listed (existing
  view-level tip-form tests in `resources/tests.py` pass unchanged, per
  task 6's acceptance criterion).
- `resources/admin.py`: `TipAdmin` and new `TipVoteAdmin`, verified live —
  new columns and filters, a tip submitted through the still-live resource-
  detail form appears correctly with `tip_type="availability"` and the
  right `expires_at`.

Full suite: black, ruff, `manage.py check`, `makemigrations --check --dry-
run`, full `pytest` (445 passed), migration applied against real local
Postgres with pre-existing seeded `Tip` rows (all survived with correct
backfilled defaults, no `RunPython` needed), `seed_demo` run twice
(idempotent), `check_seed_drift` (clean), and a live browser pass: signed
in, submitted the existing tip form end to end, confirmed the resulting row
in the database and in the admin, then removed that one test row so the
demo database stays exactly what `seed_demo` itself produces.

## Not done on this branch

Everything in the plan's §5 "Out of scope": any UI beyond the one-line
task-6 shim (master tasks 7-8, Group B), the stale-report flag (master task
6, Group D), new seed data for the new tip types (master task 9, Group C),
vote/resolution/reactivation notifications, any change to
`resources/rate_limit.py`, and a scheduled job that writes
`status="expired"` — all exactly as the plan said not to build.
