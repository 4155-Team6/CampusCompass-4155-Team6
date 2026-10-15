# Group A — Phase 14 build notes (club-less study sessions, "Phase 14a")

Branch: `group-a/phase14-study-sessions`, off `main`.

## Task

Built per `docs/pipeline/group-a/07-phase14-group-a-plan.md`, the architect
sub-plan for this slice — master plan's Phase 14, the parts of Group A's
tasks 2-6, 9 that don't need Group D's `Friendship` model (task 1), which
doesn't exist yet. Task 10 (Near Me friend bonus) is `[confirm]` in the
master plan itself and not attempted. See the plan doc's section 3 ("Phase
14b") for exactly what's deferred and why, and section 4 for six judgment
calls the architect made during planning (permission model, migration
mechanics, the `reminder_sent` field, fail-closed defaults) — all kept
as-is during implementation; none needed overturning.

## What was built

Followed the plan closely; implementation matched it well enough that
there's little to add beyond what's already written there. Differences and
things found while building:

- **Two more unguarded `event.club.name`/`event.club.pk` accesses than the
  plan caught.** The plan flagged `map_payload()`'s `"club_name":
  event.club.name` and `event_detail.html`'s `{% url 'club_detail'
  event.club.pk %}` as certain crashes. Implementing surfaced a third:
  `cancel_event`'s notification message,
  `f"{event.title} ({event.club.name}) was cancelled."`, has the exact same
  bug — fixed the same way (`event.club.name if event.club_id else "study
  session"`). Grepped the rest of `events.py`/`event_views.py`/`views.py`
  for the same pattern afterward; nothing else matched.
- **Fixed `event_detail.html` line 136** (the `club_detail` link,
  `NoReverseMatch`), even though it's Group B's file per its own header
  comment. The plan recommended fixing it in the same merge window rather
  than leaving a confirmed crash live; confirmed it actually crashes (not
  just a theoretical risk) by creating a real club-less session and loading
  the page before writing the one-line `{% if event.club %}` guard. Nothing
  else in that template touched — the subtitle's plain `{{ event.club.name
  }}` (line 25) already degrades to an empty string rather than crashing,
  exactly as the plan said, so left alone as a copy decision for Group B's
  task 7, not a bug.
- **`Event._check_invariants()` is called from both `clean()` and
  `save()`,** not just `clean()` as the plan's code sketch showed. Matches
  this project's own established pattern for a permanent (not
  point-in-time) structural invariant — `Tip.clean()`/`save()` already do
  this for the same class of check (Phase 10) — so a direct
  `Event.objects.create(...)` outside a form (seed data, a shell, a future
  script) can't write an invalid row either, not just the admin/form path
  `clean()` alone would cover.
- **`study_sessions_for`'s `open_only` filter is Python-side**, not a
  queryset annotation: the first draft had a stray, broken intermediate
  queryset filter (a leftover from switching approaches mid-write, caught
  immediately by reading the diff back before running anything) — removed,
  left as the clean per-session count loop the plan's own reasoning already
  called for ("the Study page is expected to list a handful of sessions at
  a time").

## Testing performed

`resources/test_phase14_group_a.py` (new, own file for the usual
end-of-file-conflict reason): every acceptance criterion in the plan's
"Phase 14a" section — club-less creation and `__str__`, both new `clean()`
invariants (via unsaved instances, not `_session()`'s own
`Event.objects.create()`, which would otherwise hit `save()`'s eager check
before the test gets to call `full_clean()` itself), `STUDY_GROUP` vs.
`STUDY` staying distinct, `user_can_manage_event` for a host/non-host/
anonymous/club-event actor, `visible_events_for`'s open/friends-only
split, the friends-only registration guard, host management actions
(remove/admit/cancel/reactivate) succeeding for the host and failing for
everyone else, the removal notification, `send_session_reminders`
(fires once, not twice, not for a session too far out), `session_counts_
for_building` (in-progress vs. upcoming, waitlisted/cancelled excluded),
`map_payload()` not raising, and `study_sessions_for`'s filters. 31 tests,
all passing.

Caught and fixed one test-authoring bug of my own while writing these: the
`_session()` helper defaulted every unlabeled host to the literal username
`"host"`, so any test calling it twice without passing distinct hosts hit
a real `UniqueViolation` on `auth_user.username` — not a product bug, a
test helper needing a counter-based default (`host-{n}`), now fixed.

Also run: `black --check`, `ruff check`, `manage.py check`,
`makemigrations --check --dry-run`, full `pytest` (433 passed, including
every existing Phase 7 test file unchanged — confirms club-event behavior
is untouched), the migration applied against real local Postgres with
pre-existing seeded club events (all survived with sensible defaults —
`meeting_mode=in_person`, `visibility=open` — no backfill needed since
`club` was already non-null on every row), `seed_demo` run twice
(idempotent), `check_seed_drift` (clean), and a live browser pass: created
a real club-less session directly in the database, confirmed it renders
correctly on the Events tab (no club name shown, degrades gracefully),
the event detail page (confirmed the `NoReverseMatch` crash first, then
confirmed the fix), and the map (isolated via the Events toggle, popup
reads "Study session" in place of a club name) — then deleted the test
row so the demo database stays exactly what `seed_demo` itself produces.

## Known, not fixed (someone else's territory)

- **Migration-number collision**: this branch's migration is
  `0013_study_sessions.py`, depending on `0012_notificationstate` — the
  same dependency `group-a/phase10-tips-overhaul`'s
  `0013_tip_overhaul.py` has, since both branches split off `main` at the
  same point. Neither has merged yet. Whichever merges second will need
  renumbering to `0014` and re-pointing its `dependencies` at the other's
  final number — same resolution already done twice before in this
  project's history (the `0011`/`0012` collisions). Not resolved here
  since resolving it now, before either branch is actually merging, would
  just mean doing it again later if more branches land in between.
- Everything in the plan's section 5 ("Out of scope"): the Study/Friends
  page UI and the club-less session creation form (Group B, task 7/8 and
  the view half of task 2), the `Friendship` model itself (Group D, task
  1), and every friend-dependent piece of tasks 4/5/6/9/10 — see the plan
  doc's "Phase 14b" section for exactly what each of those needs from this
  branch once `Friendship` exists.
