# Tester report — Tip/Favorite/Notification models, demo club seed data, and the restored login-page demo credentials

- **Scope:** `main` at commit `d65bc72` ("Add demo club seed data"), covering
  the three commits since the last adversarial pass
  (`06-phase4-6-pwa-bug-report.md`, at `82825e7`): `9599c65` (restore demo
  credentials on the public login page), `be24649` (add `Tip`, `Favorite`,
  `Notification` models), `d65bc72` (seed 5 demo clubs through real
  `register_club`/`approve_club`/`add_member`). Tested against the project's
  local Postgres (`.env`'s `DATABASE_URL`) for all read-path checks, and
  against a genuinely fresh, disposable Postgres database
  (`campus_compass_freshtest`, created and dropped this session, never the
  shared dev DB's data) for the fresh-DB seed and rate-limiter boundary
  checks, per the brief's instruction not to wipe the shared dev DB.
- **Acceptance-criteria source:** `docs/pipeline/shared/01-plan.md` Phase 5
  (Tasks 2, 4, 7, 8 — the `Tip`/`Favorite`/`Notification` models and the
  combined rate limit) and Phase 6 (the club registration/approval/roles/
  membership criteria, now exercised against real seeded clubs instead of
  only synthetic fixtures). Group B's README documents ranking.py (including
  the Tip-availability wiring) as Group B's by the 2026-09-29 owner decision,
  which is why BUG-9 below is in scope rather than Group A's. Build context:
  this session's own instructions (no dedicated `p<P>-r<N>-build.md` exists
  for this round; the three commits' messages and docstrings serve as the
  build notes).
- **Prior rounds' findings, carried forward:** BUG-1, BUG-2, BUG-3 (race
  condition, missing decline path, demo password exposure) were fixed and
  reconfirmed fixed in `06-phase4-6-pwa-bug-report.md` — not re-tested in
  depth here, no evidence of regression (full suite green, and this round's
  own club-lifecycle checks against real seeded clubs exercised the same
  join/approve/leave/decline code paths without incident). BUG-3 is
  **intentionally reverted** by `9599c65` as a documented product decision —
  confirmed below, not re-filed. BUG-4 (no login throttle) and BUG-5
  (username enumeration via `AddMemberForm`) are unchanged, still open,
  still minor, not re-tested in depth. BUG-6 (confusing double-leave
  message) is unchanged, still open, still minor. BUG-7 (resource detail
  page's "Recent reports" section said "No tips yet.") and BUG-8 (`near_me`'s
  generic 404 for malformed vs. missing building ids) are unchanged, still
  open, still minor.

## Verdict

**Go, with one new major finding to fix before Phase 5 is called complete.**
All three of this round's commits hold up well under direct adversarial
testing: the demo-club seed data is idempotent across three runs against a
genuinely fresh database with zero duplicates and zero errors, the pending
clubs correctly end up with only their president as a member (not a silent
failure), `Club.objects.visible()` correctly includes the 3 approved demo
clubs and excludes the 2 pending ones everywhere I checked (list page, detail
page, direct queryset), and a full student join → approve → leave → re-join
→ decline lifecycle against the real seeded "Charlotte Hiking Society" club
works cleanly at both the function layer and the HTTP layer. The `Tip` model's
`resource.tip_set` wiring works exactly as documented (no collision, `seed_demo`
creates real tip rows rather than skipping them), the `Favorite` unique
constraint is enforced at the real Postgres level under five genuinely
concurrent racing inserts (only 1 of 5 succeeds), the combined 25-per-7-days
cap is enforced exactly at the boundary across a mix of Report+Tip+Club
submissions (25th succeeds, 26th of any type is rejected with a clear
retry-after message), and all three new admin list/add pages render 200 for
a real staff user and 302 (redirect to login) for a non-staff/anonymous one.
The restored demo-credentials login page renders exactly as documented, with
no additional secrets leaked.

However, two things need attention. **BUG-9 (major):** now that real `Tip`
data exists and is seeded, `ranking.py`'s `latest_availability()` is still a
hardcoded stub that always returns `None` — the Phase 5 acceptance criterion
"a resource with a recent full report ranks lower in Near Me than the same
resource with a recent empty report" is demonstrably unmet today (confirmed:
Belk Plaza has a seeded `full` tip and still scores as neutral availability
in `rank_resources`). This was correctly documented as "not yet" when Tip
didn't exist; the precondition the code's own comment names ("until the
Phase 5 Tip model exists") is now satisfied, so the gap is live. **BUG-11
(major):** a Django admin staff user adding a `Tip` (and, pre-existing and
confirmed during this round, a `Report` too — same `.save()` pattern) for a
user already at the 25-submission cap crashes with an unhandled
`SubmissionLimitExceeded` / 500, instead of the admin's normal "please
correct the error below" flow — because the rate-limit check lives in
`.save()`, not in model `clean()`/form validation. One minor new finding
(BUG-10, stale copy) and one minor doc-staleness note round out this round.

**Bug count this round: 0 critical, 2 major (both newly found this round),
2 minor (1 new, 1 doc-staleness note not formally filed), plus 4 minor
carried forward unchanged from prior rounds (BUG-4, 5, 6, 7, 8 —8 is also
carried forward).** Full regression suite is green (272/272), as are `ruff`,
`black`, `manage.py check`, `makemigrations --check --dry-run`, and
`check_seed_drift` (against the shared dev DB, left in its normal seeded
state, confirmed clean before and after).

---

## Environment and regression baseline

```
$ set -a; source .env; set +a   # real local Postgres (shared dev DB)
$ export SECRET_KEY=ci-only-not-a-real-secret DEBUG=True

$ ./venv/bin/python manage.py check
System check identified no issues (0 silenced).

$ ./venv/bin/python manage.py makemigrations --check --dry-run
No changes detected

$ ./venv/bin/python -m pytest -q
272 passed, 193 warnings in ~14s

$ ./venv/bin/python -m ruff check .
All checks passed!
$ ./venv/bin/python -m black --check .
All done! 35 files would be left unchanged.

$ ./venv/bin/python manage.py seed_demo   # then:
$ ./venv/bin/python manage.py check_seed_drift
No drift found.
```

For the fresh-database tests, a disposable Postgres database
(`campus_compass_freshtest`, owned by the same `campus_compass_user` role)
was created with `CREATE DATABASE`, migrated with `manage.py migrate` (clean
apply of all 13 migrations including `0008_notification_tip_favorite`), used
for the fresh-seed/idempotency/rate-limiter tests below, and dropped at the
end of the session. The shared dev database's existing data was never wiped;
all throwaway users/clubs created there during adversarial probing (e.g.
`lifecycle-probe`, `http-lifecycle-probe`, `admin-rl-check`, `capped-user2`)
were deleted at the end of each probe and verified absent in a final cleanup
pass. `git status --porcelain` was clean before and after every pass
(confirmed by re-running it after the final cleanup).

---

## New findings this round

### BUG-9: `ranking.py`'s `latest_availability()` is still a hardcoded stub — the Phase 5 "tip availability affects ranking" acceptance criterion is unmet now that real Tip data exists

**Severity:** major
**Category:** integration / unit behavior
**Location:** `resources/ranking.py:87-93` (`latest_availability`)
**Cross-group:** no (ranking.py is Group B's per the 2026-09-29 owner
decision recorded in `docs/pipeline/group-b/README.md`)

**What broke**

`resources/ranking.py`'s `latest_availability()` is:

```python
def latest_availability(resource: Resource) -> str | None:
    """The most recent tip's availability_signal for this resource.

    Tips are Phase 5 (Group A, Task 3 wires them in here). Until then there
    are no reports, which scores as neutral.
    """
    return None
```

This was correct-by-design when Tip didn't exist (confirmed correct and
explicitly documented as such in the prior round's report,
`06-phase4-6-pwa-bug-report.md`: "0 for every resource until the Phase 5
`Tip` model exists"). Commit `be24649` added the `Tip` model and seeded
real tip data via `seed_demo`'s `_seed_tips` (e.g. Belk Plaza has a seeded
`full` tip, Woodward Hall's 2nd floor lounge has an `empty` tip), but
`ranking.py` was not updated to read it — `latest_availability` still
unconditionally returns `None`, so every resource's `availability` in
`rank_resources`'s output is neutral regardless of real tip data.

**Steps to reproduce**

```
$ ./venv/bin/python manage.py seed_demo
$ ./venv/bin/python manage.py shell
>>> from resources.models import Resource
>>> r = Resource.objects.get(name="Belk Plaza")
>>> r.tip_set.first().availability_signal
'full'
>>> from resources.ranking import latest_availability
>>> latest_availability(r)
None    # should be "full"
```

Or via the live ranking: `rank_resources(lat, lng)`'s result for Belk Plaza
carries `availability=None` and no `-8` penalty, identical to a resource
with zero tips.

**Expected behavior**

Per the plan's Phase 5 acceptance criteria: "A resource with a recent `full`
report ranks lower in Near Me than the same resource with a recent `empty`
report, all else equal." `latest_availability` should query
`resource.tip_set.first().availability_signal` (ordering is already
`-created_at`, so `.first()` is the latest tip with no extra query logic
needed) and fall back to `None` only when there are no tips at all.

**Actual behavior**

As shown — `latest_availability` always returns `None`, so the Near Me
formula's `AVAILABILITY_BONUS` term is always 0, and a resource with a
fresh `full` tip ranks identically to one with no tips or a fresh `empty`
tip, contradicting the plan's own worked criterion.

**Notes**

Not a regression caused by these three commits — the stub predates them
(`git log -- resources/ranking.py` shows no changes since `4883c6f`) and was
explicitly documented as pending a specific future task ("Group A, Task 3").
Filing it now because the precondition that comment names ("Until then
there are no reports") is the first time it's actually been false: Tip rows
now exist with real seeded data, so the gap is concretely demonstrable
today rather than theoretical. Since `ranking.py` is Group B's file by the
owner's 2026-09-29 decision, this falls in this group's lap rather than
Group A's regardless of the plan's original task tag. Suggested fix is a
one-line change: `latest = resource.tip_set.first(); return latest.availability_signal if latest else None`.

---

### BUG-10: Profile page's rate-limit explainer text omits Tips, which do count toward the same cap

**Severity:** minor
**Category:** UX (status visibility / match to the real world)
**Location:** `resources/templates/resources/profile.html:28`
**Cross-group:** no

**What broke**

The profile page shows `Submissions this week: {{ submissions_used }} of
{{ submission_cap }}`, backed by `collect_submission_times(user)`
(`resources/rate_limit.py`), which — since `be24649` — sums Report + Club +
**Tip** timestamps. The very next line of copy, unchanged since before Tip
existed, says:

```html
<p class="cc-muted">Reports and club registrations count toward a limit of {{ submission_cap }} every 7 days.</p>
```

This no longer lists everything that counts. Confirmed live: `test-0001`
(seeded with 4 tips and 2 club presidencies, 0 reports) shows
`Submissions this week: 6 of 25` on `/profile/`, but the explainer text
only mentions two of the three contributing sources, so a student would have
no way to reconcile "6" against "0 reports, 2 clubs."

**Steps to reproduce**

1. `python manage.py seed_demo`, sign in as `test-0001` / `CampusCompass9!`.
2. `GET /profile/`.
3. Read "Submissions this week: 6 of 25" next to "Reports and club
   registrations count toward a limit of 25 every 7 days."

**Expected behavior**

Per this project's own UX convention ("if displayed data can be stale, the
interface makes its freshness knowable" / accurate status visibility), the
explainer text should list everything that actually consumes the quota —
tips, reports, and club registrations — so the displayed number is always
explainable from the copy next to it.

**Actual behavior**

As shown — the number includes tips, the copy doesn't mention them.

**Notes**

Low urgency today since the tip form is still a disabled placeholder (a
student can't yet generate tips themselves through the UI — only seed data
does), but it will mislead real users the moment the tip form is wired up in
a future round, and it already misleads anyone reading today's seeded demo
account's profile page. One-line template fix:
`"Tips, reports and club registrations count toward..."`.

**Doc-staleness note, not filed as its own bug:** `resources/student_views.py`'s
module docstring (lines 17-20) still says "Group A's `Tip`, `Favorite` and
`Notification` models don't exist yet" — they do, as of `be24649`; only the
views/forms that would write to them are still deliberately absent. Low
priority (comment-only), but worth a pass before the next person reads it
and gets confused about what's actually missing. `docs/pipeline/group-b/README.md`'s
"Waiting on other groups" section has the identical staleness.

---

### BUG-11: Admin "Add" forms for Tip and Report crash with an unhandled 500 when the selected user is already at the 25-submission cap, instead of a normal admin validation error

**Severity:** major
**Category:** failure state
**Location:** `resources/models.py` — `Report.save()` (line ~299-304),
`Club.save()` (line ~362-367), `Tip.save()` (line ~503-510); reached via
`django.contrib.admin.options.ModelAdmin.save_model` → `obj.save()`
**Cross-group:** no (discovered via this round's new `TipAdmin`, but the
same crash is reproducible through the pre-existing `ReportAdmin`, and by
inspection would reproduce through `ClubAdmin` too — all three models share
the identical "rate-limit check lives only in `.save()`" pattern)

**What broke**

`Report`, `Club`, and `Tip` all enforce the 25-per-7-days cap by calling
`assert_can_submit(...)` inside their own `save()` method, which raises
`SubmissionLimitExceeded` (a `ValidationError` subclass) when the target
user is already at the cap. This works correctly for the application's own
code paths (`register_club`, which lets `ValidationError` propagate to a
form's `.clean()`-style handling before anything touches the database — see
`resources/clubs.py`'s `register_club`, which calls `assert_can_submit`
explicitly *before* `club.save()` specifically so the friendly error can be
shown). But Django's admin `_changeform_view` calls `form.is_valid()` (which
passes, since none of these models' admin forms call `assert_can_submit` in
`clean()`) and then `self.save_model(request, new_object, form, not add)`,
which calls `obj.save()` directly with no `try/except`. The
`SubmissionLimitExceeded` raised inside `.save()` is therefore never caught
anywhere in the admin's request-handling, and surfaces as a completely
unhandled exception — a raw 500 (with `DEBUG=True`, a full stack trace to
the staff user; with `DEBUG=False`, Django's generic unstyled 500 page) —
instead of the normal "Please correct the error below" admin form
re-render.

**Steps to reproduce**

1. Seed a user with 25 existing submissions in the current 7-day window
   (any mix of Report/Tip/Club rows for that user totaling 25).
2. Sign in to `/admin/` as a staff user.
3. Go to `/admin/resources/tip/add/` (or `/admin/resources/report/add/`),
   select that user, fill in the rest of the form, and submit.

Confirmed reproduction (Django test client, real Postgres):

```
POST /admin/resources/tip/add/ {user: <capped user>, resource: ..., text: "overflow via admin", availability_signal: "empty"}
->
resources.rate_limit.SubmissionLimitExceeded:
['Submission limit of 25 per 7 days reached. You can submit again on October 08, 2026 at 01:21 PM EDT.']
(unhandled, propagates out of ModelAdmin.save_model as a 500)
```

and identically for `/admin/resources/report/add/` with the same user/cap
setup.

**Expected behavior**

An admin exceeding a user's submission cap from the admin UI should see a
normal Django admin validation error on the form ("Submission limit of 25
per 7 days reached...") and the row should not be created — not a server
crash. (Per this project's own convention: "Fail loudly in development,
degrade gracefully in production — never the reverse," a raw 500 in
production for a routine admin action is the wrong failure mode.)

**Actual behavior**

As shown — an unhandled exception, not a form error. No data corruption
was observed (the row is never actually inserted in any of my repro runs —
Postgres's row count for the target user stayed exactly at 25 after the
crash in every case I ran), so this is a clean crash rather than a partial
write, but it is still a crash reachable through a routine, legitimate admin
workflow (an officer/moderator manually logging a report or tip on a
student's behalf, or testing/demoing the cap).

**Notes**

Not introduced by this round's commits for `Report`/`Club` (same pattern
already existed for both before `be24649`/`d65bc72`, confirmed by reading
`models.py`'s `Report.save` and `Club.save`, both unchanged by this round's
diff) — but it is newly and more easily reachable now that `TipAdmin` exists
and tips are a faster way to run a demo account near the cap, and as far as
I can tell from reading the three prior test reports in this folder, this
exact gap was never previously caught or filed. Scoped as "major" rather
than "critical" because it requires staff/admin credentials (not reachable
by a public, unauthenticated user), fails safe (no corrupt or duplicate
row), and has a workaround (check the user's existing submission count via
`collect_submission_times` before adding one more in the admin). Suggested
fix: either call `assert_can_submit` inside a `clean()` override on each
model (so Django's form validation surfaces it as a normal field/form
error before `save()` is ever called) or wrap `ModelAdmin.save_model` for
these three admins in a `try/except ValidationError` that calls
`form.add_error(None, e)` and re-renders instead of re-raising.

---

## Confirmed working (checked, not just trusted)

**Demo club seed data (`d65bc72`)**
- **Fresh-database run is clean.** On a genuinely fresh, disposable Postgres
  database (`campus_compass_freshtest`, migrated from zero, never the shared
  dev DB), `python manage.py seed_demo` created all 5 clubs, all memberships,
  and all 12 tips with zero errors and zero warnings on the first run.
- **Idempotent across 3 runs.** Ran `seed_demo` three times against the same
  fresh database: `Club.objects.count()` stayed at 5, `ClubMembership.objects.count()`
  stayed at 10, `Tip.objects.count()` stayed at 12 — no duplicates, no
  errors, every row after run 1 logged `[exists ]`.
- **Pending clubs correctly end up with only their president as a member —
  not a silent failure.** `_seed_clubs`'s member-adding loop is gated on
  `if club.status == Club.Status.APPROVED`, so for "Culinary Creators Club"
  and "Sustainability Action Group" (both seeded `pending`) the loop body
  that calls `add_member` is never entered at all — confirmed by reading the
  code and by direct query: both pending clubs have exactly 1
  `ClubMembership` row (their president, created by `register_club` →
  `ensure_president`), matching the seed data's intent exactly (Culinary
  Creators Club's seed row only lists one member anyway — the president — so
  this doesn't even exercise the "other members silently dropped" failure
  mode the brief worried about, but confirms it isn't happening).
- **`Club.objects.visible()` correctly includes the 3 approved demo clubs and
  excludes the 2 pending ones**, confirmed three ways: direct queryset
  (`{'Charlotte Hiking Society', 'Charlotte Robotics Club', 'Debate & Discourse Society'}`),
  `GET /clubs/` (all 3 approved names present in the rendered HTML, both
  pending names absent), and `GET /clubs/<pending id>/` → `404` (students
  cannot reach a pending club's detail page directly by guessing its id).
- **Combined submission count never approaches the cap in a fresh seed run.**
  Tallied by hand and confirmed by direct query: `test-0001` ends the run at
  6 total submissions (4 tips + 2 club presidencies), `test-0002` at 6 (4
  tips + 2 club presidencies), `test-0003` at 5 (4 tips + 1 club presidency)
  — all well under half the 25 cap, not "closer than it looks."
- **Full student lifecycle against real seeded club data, both at the
  function layer and the HTTP layer.** Against the real seeded "Charlotte
  Robotics Club"/"Charlotte Hiking Society" (not synthetic fixtures): a new
  user can request to join → get approved by the seeded president → leave
  voluntarily → re-request → get declined by the seeded president → request
  again (not a one-way door) — confirmed via `resources.clubs`'s functions
  directly and via real `POST`s through the Django test client against
  `/clubs/<id>/join/`, `/clubs/<id>/members/<user_id>/approve/`,
  `/clubs/<id>/leave/`, and `/clubs/<id>/members/<user_id>/decline/`, every
  step returning `302` and landing in the correct `ClubMembership.status`.
  Requesting to join a pending club (`Culinary Creators Club`) is correctly
  refused with `"This club is not accepting members yet."`

**Tip/Favorite/Notification models (`be24649`)**
- **`Resource.tip_set` works end-to-end with no collision.** `hasattr(Resource, "tip_set")`
  is `True`, `seed_demo`'s `_seed_tips` creates real rows (not skipped) —
  confirmed 12/12 `SAMPLE_TIPS` rows created on a fresh DB — and
  `resource.tip_set.all()`/`.first()` return the expected tips in
  `-created_at` order with no extra query logic needed. No other model or
  view in the codebase uses `tip_set` as a name for anything else.
- **The combined 25-per-7-days cap is enforced exactly at the boundary,
  summed across types.** Created exactly 25 submissions for one user as a
  deliberate mix (10 Reports, 10 Tips, 5 Clubs) — all 25 succeed. The 26th
  submission of *any* of the three types (another Report, another Tip,
  another Club registration) is rejected with the same clear
  `"Submission limit of 25 per 7 days reached. You can submit again on
  <date>."` message, and the database count for that user stays at exactly
  25 after every rejected attempt (no partial/corrupt state). This confirms
  the cap is genuinely combined, not per-type.
- **`Favorite`'s unique constraint on `(user, target_type, target_id)` is
  enforced at the real Postgres level under genuine concurrency**, not just
  the ORM pre-check: 5 real threads, synchronized on a `threading.Barrier(5)`,
  racing `Favorite.objects.create()` for the identical `(user, "resource", 999)`
  tuple against the real Postgres connection — exactly 1 succeeds, the other
  4 get a real `IntegrityError` from the database's unique index, and the
  final row count for that tuple is 1, never more.
- **All three new admin pages (Tip, Favorite, Notification) render for a
  real admin user**, not just resolve: list pages and "add" pages all return
  `200` with real seeded/created rows visible in the list for a logged-in
  staff superuser, and all six of those same URLs correctly `302`-redirect
  (to login) for a non-staff authenticated user and for an anonymous one —
  no IDOR, no accidental public exposure.
- **Model-level edge cases behave as expected and consistently with the
  existing `Report` model's design**: unicode/emoji/RTL-adjacent text and an
  XSS-shaped string in `Tip.text` save and round-trip correctly (no
  encoding corruption); blank `Tip.text` is allowed (`blank=True`, as
  specified); `full_clean()` correctly rejects an invalid
  `availability_signal` choice, an invalid `Favorite.target_type` choice,
  and a malformed `Notification.link_url`, in each case with the same
  "doesn't validate at raw `.save()`, does at `full_clean()`" behavior the
  existing `Report` model already has (not a new gap); a negative
  `Favorite.target_id` is correctly rejected at the database level by the
  `PositiveBigIntegerField`'s check constraint; a 10,000-character
  `Notification.message` saves without truncation or error (`TextField`,
  unbounded).
- **Placeholder views remain genuinely inert — confirmed no hidden write
  path exists anywhere for Tip, Favorite, or Notification.** `resources/student_forms.py`
  is still empty (docstring only). No `<form>` element wraps the disabled
  tip form or the favourite star
  (`resources/templates/resources/_star_shell.html`,
  `resource_detail.html`). `resources/urls.py` has no route for creating a
  tip, toggling a favourite, or marking a notification read. Threw eight
  guessed plausible endpoints (`/resources/<id>/tip/`, `/tips/new/`,
  `/favorites/toggle/`, `/favorites/add/`, `/notifications/mark-read/`,
  etc.) as both `GET` and `POST` from a signed-in student — all `404`.
  Posting directly to `/resources/<id>/` (the one real, existing route near
  this surface) returns `200` (a normal read) and creates nothing. `Tip`,
  `Favorite`, and `Notification` row counts were identical before and after
  every one of these probes.

**Restored demo credentials on the public login page (`9599c65`)**
- Renders exactly as the commit documents: `/accounts/login/` shows
  `TEST_ACCOUNT_PASSWORD` and all three `test-000N` usernames in plain text,
  confirmed via direct fetch. No other secret leaks alongside it — the
  real `SECRET_KEY` env value does not appear anywhere in the rendered page.
  This matches the project's own documented, deliberate tradeoff (view
  docstring + `05-phase6-join-leave-and-login-bug-report.md` BUG-3); not
  re-filed as a new bug per this round's explicit instruction.

**Regression**
- Full suite: **272/272 passed** (up from 262 in the prior round, the
  10 new tests being this round's `test_phase5_models.py` and the new
  `seed_demo` club tests in `tests.py`), `ruff`, `black`, `manage.py check`,
  `makemigrations --check --dry-run`, and `check_seed_drift` all clean
  against `main` both before and after every adversarial pass.
- `git status --porcelain` clean before and after every pass. The
  disposable `campus_compass_freshtest` database was dropped at the end of
  the session; the shared dev database was left in its normal seeded state
  (re-ran `seed_demo` + `check_seed_drift` against it as the final step,
  both clean) with every throwaway probe user/club created during testing
  confirmed deleted in a final verification query.
- Phase 4/6/PWA surface (re-verified in `06-phase4-6-pwa-bug-report.md`,
  unmodified by any of this round's three commits) shows no regression —
  confirmed by the unchanged, still-green test files covering it
  (`test_pwa.py`, the Near Me sections of `tests.py`,
  `test_club_membership.py`) and by re-running the full suite.

---

## Acceptance criteria — pass/fail

**Phase 5 (plan `01-plan.md` §Phase 5):**

| Criterion | Result |
|---|---|
| A signed-in user can submit a tip with an availability signal, and it appears on that resource immediately | **Partial pass, model-level only.** The `Tip` model and `resource.tip_set` work correctly and `seed_demo` populates real data, but there is still no UI path for a student to submit one (deliberately out of scope per the owner decision — `create_tip` doesn't exist yet). Not filed as a bug per the brief's explicit instruction to treat the shells as correctly inert. |
| A resource with a recent `full` report ranks lower in Near Me than the same resource with a recent `empty` report, all else equal | **Fail — BUG-9.** `latest_availability()` is still a hardcoded stub; real seeded tip data does not affect ranking today. |
| A 26th submission within a rolling 7-day window is rejected with a clear message naming when the user can submit again | **Pass** — verified at the exact boundary (25th succeeds, 26th of any of the three types fails) with the retry-after date/time in the message, through the application's own code paths. **Caveat — BUG-11:** through the Django admin's "Add" form specifically, the same rejection crashes with a 500 instead of a clean form error. |
| Favouriting a building, a resource and a parking facility each work and all three appear in the favourites view | **Not yet buildable — correctly out of scope.** The `Favorite` model supports all three target types (confirmed at the model level) and its uniqueness constraint is correctly enforced under real concurrency, but the Saved view and the favourite-toggle UI are still deliberately disabled placeholders. Not filed as a bug per the brief. |
| Two contradictory reports on one resource both remain visible in the admin queue as separate rows | **Pass**, unchanged from prior rounds (not re-tested in depth this round; `Report` model and `ReportAdmin` untouched by this round's commits). |
| The notification bell lists notifications newest first and loads older ones on scroll | **Not yet buildable — correctly out of scope.** `Notification` model exists and orders `-created_at` correctly at the model level; the bell UI remains a disabled placeholder. Not filed as a bug per the brief. |

**Phase 6 (plan `01-plan.md` §Phase 6), re-verified against real seeded data:**

| Criterion | Result |
|---|---|
| Registering a club creates it as `pending`, invisible to students, with a rank-1 president role for the submitter | **Pass** — confirmed both via the two seeded pending clubs (each has exactly one membership, the rank-1 president) and via `register_club` called directly. |
| Registering a second club whose name differs only in capitalisation is rejected and creates no row | **Pass**, unchanged (not re-tested this round; `register_club`'s case-insensitive check untouched by this round's commits). |
| Approval makes the club visible; rejection keeps it hidden and stores a reason | **Pass** — the 3 seeded `approved` clubs are visible on `/clubs/` and at their detail URLs; the 2 `pending` clubs are 404 at their detail URLs and absent from `/clubs/`. |
| A member without `can_post_events` cannot reach the event creation form | **Out of scope** — Phase 7 (events) not yet built. |
| A voluntary transfer leaves the outgoing president as a plain member; a departing president's role is removed | **Out of scope** — Phase 6 Task 8 (succession), not yet built, blocked on `Notification` (which now exists as a model but whose succession-specific wiring is a separate, still-pending task). |
| Officers may add members directly; students may also request to join; any member holding `can_approve_members` may approve a request | **Pass**, re-confirmed this round against real seeded clubs (not just synthetic fixtures) at both the function layer and the HTTP layer, for both the direct `add_member` path (exercised live by `seed_demo` itself) and the `request_to_join`/`approve_join_request` path. |
| A request nobody wants can be cleared (decline/withdraw) | **Pass**, re-confirmed this round against a real seeded club via `POST /clubs/<id>/members/<user_id>/decline/` and `POST /clubs/<id>/leave/`. |

---

## What I could not test

- **Live Render deployment** — tested against the local branch/DB only, per
  the brief's documented environment.
- **Whether `DEBUG=False` changes BUG-11's blast radius in production** — I
  tested with `DEBUG=True` (per the brief's setup instructions), where the
  crash surfaces a full traceback to the staff user making the admin
  request. I did not re-run the repro with `DEBUG=False` to confirm exactly
  what a production admin would see (Django's generic 500 page vs.
  something more specific); either way it is still an unhandled crash
  rather than a form error, which is the core of the finding.
- **Phase 7/8 integration** (events, parking occupancy) — not yet built,
  correctly out of scope for this round's three commits.
- **Browser/visual verification of the login page's new credential banner
  or the admin list pages' actual rendered layout** — verified via the
  Django test client (HTTP status, response body content) rather than a
  real browser this session; no indication from the HTML or CSS of any
  rendering problem, but not pixel-verified.
- **Whether a second, truly concurrent client against `seed_demo` itself
  (two `seed_demo` processes racing on the very first fresh-DB run) is
  safe** — only tested sequential re-runs (1st/2nd/3rd), not two genuinely
  concurrent invocations of the management command itself. Given
  `register_club`'s own documented IntegrityError-savepoint handling, I'd
  expect this to degrade gracefully (at worst, a `[skipped]`/retry-style
  log line) rather than crash, but did not verify it directly since
  `seed_demo` is an operator-run command, not a concurrent user-facing path.

## What held up well

- The demo club seed data is genuinely idempotent and race-safe in the
  sense that matters for an operator re-running it: three runs against a
  fresh database, zero duplicates, zero errors, every expected invariant
  (pending clubs have only their president, approved clubs are the only
  ones visible, member roles match the seed file) held exactly.
- The combined rate limiter is correct and precise at the exact 25/26
  boundary when exercised through the application's own code paths, across
  a genuine mix of all three contributing types in one test, not just a
  single type pushed to the cap.
- The `Favorite` uniqueness constraint survives real concurrent database
  contention, not just a single-threaded ORM check — the strongest possible
  version of that specific acceptance criterion.
- Every new admin surface (Tip, Favorite, Notification) renders correctly
  for a real admin and is correctly inaccessible to anyone else.
- The Phase 5/6 placeholder discipline continues to hold: despite three new
  real, working models now existing in the database, no public write path
  to any of them was findable anywhere in the app.
- The full club join/approve/leave/re-request/decline lifecycle works
  identically whether exercised against synthetic test fixtures (prior
  rounds) or against real, named, seeded demo clubs with real seeded
  officers (this round) — no special-casing or hidden assumption about test
  data was found.
