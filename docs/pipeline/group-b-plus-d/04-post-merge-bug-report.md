# Post-merge tester report — Group B Phase 3 map + Group D Phase 6 club models + `register_club_view` fix

- **Scope:** `main` at commit `6856d45` (merge of PR #35, Group B's Phase 3 map
  prototype, plus `ef0a169`, the coder's fix adding the previously-missing
  `resources/views.py::register_club_view`). Tested against Postgres (the
  project's local instance via `.env`'s `DATABASE_URL`), not SQLite, per the
  brief's preference for catching Postgres-specific behavior (the
  `Lower("name")` case-insensitive unique constraint on `Club.name` is exactly
  this kind of thing, and I verified it at the DB level under a race, not just
  by reading the migration).
- **Priorities tested, per the brief:** (1) `register_club_view`, zero test
  coverage, adversarial pass; (2) anything broken by the Group B + Group D +
  rest-of-main merge; (3) rate limiter × club registration, seed data /
  `check_seed_drift`, admin registrations.
- **Build notes used:** no `p*-r*-build.md` exists for either group's current
  work in this exact combination; I used `docs/pipeline/group-d/README.md`,
  `docs/pipeline/group-d/00-branch-plan.md`, and `docs/pipeline/shared/01-plan.md`
  (Phase 6, tasks 1-5, and Phase 5 task 7) as the acceptance criteria source,
  plus the task's own description of `ef0a169` as the thing under fresh
  scrutiny. `docs/pipeline/group-b/03-task1-7-bug-report.md` was read first and
  not re-litigated except to confirm carry-forward status (see below).

## Verdict

**No-go for treating `register_club_view` as done.** The merge itself is
clean — full regression suite (31/31), `black`, `ruff`, `manage.py check`,
migrations, and `check_seed_drift` are all green, and Group B's map at `/map/`
is unaffected by the club-model migration or the new view/URL. But the freshly
written `register_club_view` has two bugs I'm rating **critical** and one
**major**, all newly introduced by `ef0a169` (not present before this fix,
since the view didn't exist before): unauthenticated visitors can register an
unlimited number of clubs with **zero rate limiting** (the 25/7-day cap is a
named Phase 5 acceptance criterion and a security requirement called out
explicitly in this review's brief), and every club an anonymous visitor
registers is **permanently unmanageable** even after an admin approves it
(no president is ever assigned, so nobody can ever add members, approve
requests, or post events for it) — this is a direct violation of the Phase 6
acceptance criterion "Registering a club creates it as pending... with a
rank-1 president role for the submitter." Separately, a same-name
double-submission race (two near-simultaneous requests for one club name —
plausible from a double-clicked submit button, not just a contrived attack)
crashes with an unhandled `IntegrityError`, producing a bare, unexplained
"Server Error (500)" page in a production-like (`DEBUG=False`) configuration.

**Bug count: 2 critical, 1 major, 2 minor**, plus 3 open items carried forward
from the prior Group B report (still present, still minor, not blocking, per
that report's own "GO" recommendation) and one forward-looking design note
(not filed as a bug).

---

## Environment and regression baseline

```
$ export SECRET_KEY=ci-only-not-a-real-secret DEBUG=True   # DATABASE_URL from .env (local Postgres)
$ ./venv/bin/python manage.py migrate
Applying resources.0005_report_user_set_null... OK
Applying resources.0006_club_role_membership... OK

$ ./venv/bin/python manage.py check
System check identified no issues (0 silenced).

$ ./venv/bin/python manage.py makemigrations --check --dry-run
No changes detected

$ ./venv/bin/python -m pytest resources/tests.py -q
31 passed, 13 warnings in 1.64s

$ ./venv/bin/python manage.py seed_demo   # then:
$ ./venv/bin/python manage.py check_seed_drift
No drift found.

$ ./venv/bin/python -m ruff check .
All checks passed!
$ ./venv/bin/python -m black --check .
All done! 22 files would be left unchanged.
```

Live-served smoke test (`manage.py runserver`, `DEBUG=True`) confirmed
`/map/` (200), `/` (200), `/admin/` (302 to login), `/clubs/register/` (200)
all respond, and the map's building/resource counts (44 / 49) are unchanged
from the prior round's final pass — the club migration and new view did not
disturb the map data path.

All adversarial tests below were written as throwaway pytest files at repo
root (not committed — see "Recommended for commit" at the end) and deleted
after each run; `git status --porcelain` was clean before and after every
pass.

---

## Bug reports

### BUG-1: Anonymous club registration completely bypasses the 25/7-day rate limit

**Severity:** critical
**Category:** security / failure state
**Location:** `resources/rate_limit.py:72-80` (`assert_can_submit`), interacting
with `resources/views.py:87-89` (`register_club_view` allowing
`user = None` when `request.user.is_authenticated` is false)
**Cross-group:** no (both the view and the rate limiter are Group D's, though
the view itself was written by the coder outside a normal group round)

**What broke**

`assert_can_submit(user, now=None)` opens with `if user is None: return` —
an unconditional early exit with no counting, no cap, nothing. `register_club_view`
explicitly permits anonymous submission (`user = request.user if
request.user.is_authenticated else None`), so every anonymous POST to
`/clubs/register/` calls `register_club(user=None, name=...)`, which calls
`assert_can_submit(None)`, which always passes. There is no session-based, IP-based,
or any other fallback throttle for the anonymous path. The result: an
unauthenticated visitor can submit an unbounded number of pending club
registrations with zero throttling, as long as each uses a unique name.

This directly contradicts the Phase 5 acceptance criterion this review's
brief specifically asked me to check: "A 26th submission within a rolling
7-day window is rejected with a clear message." That guarantee holds for
authenticated users (verified — see "Confirmed working" below) and does not
exist at all for anonymous ones.

**Steps to reproduce**

1. From a clean DB, do **not** log in.
2. POST to `/clubs/register/` with `{"name": "Anon Spam Club 0"}`. Repeat with
   `"Anon Spam Club 1"` … `"Anon Spam Club 39"` (or more) — 40 distinct POSTs,
   no session/cookie reuse required beyond the default anonymous session.
3. Observe every single one succeeds (`302` redirect + `Club` row created).

Real transcript (pytest, Django test client, real Postgres):
```python
created = 0
for i in range(40):
    resp = client.post("/clubs/register/", {"name": f"Anon Spam Club {i}"})
    assert resp.status_code == 302, f"submission {i} unexpectedly blocked"
    created += 1
assert created == 40
assert Club.objects.filter(name__startswith="Anon Spam Club").count() == 40
```
Result: **passed** — all 40 succeeded, none throttled, confirming zero rate
limiting on the anonymous path (versus 25 max for an authenticated user, and
the 26th correctly blocked for them — verified separately, see below).

**Expected behavior**

Per the plan's Phase 5 Task 7 / acceptance criterion, a combined 25-per-7-day
cap must apply. If anonymous submission is meant to stay allowed at all, it
needs its own throttle (session key or IP-based) since it has no `user` to key
on. If anonymous submission was never meant to be allowed, the view should
require authentication and this whole bypass disappears.

**Actual behavior**

As shown above — unlimited anonymous submissions, no message, no block, ever.

**Notes**

This is also a straightforward moderation/availability problem independent of
the rate-limit criterion: nothing stops a script from filling the admin
approval queue with thousands of junk pending clubs. Suggested fix: require
login for `/clubs/register/` (simplest, and resolves BUG-2 below too, since it
guarantees every club has a `submitted_by`), or, if anonymous submission is a
deliberate product decision, add a session- or IP-keyed `SUBMISSION_SOURCES`
entry so `assert_can_submit` has something to count for anonymous callers.

---

### BUG-2: Anonymous-submitted clubs get no president, even after admin approval — permanently unmanageable, violating the Phase 6 acceptance criterion

**Severity:** critical
**Category:** unit / integration (acceptance-criterion violation)
**Location:** `resources/clubs.py:82-100` (`ensure_president`, no-ops when
`club.submitted_by_id is None`), called from both `register_club` (line 113)
and `approve_club` (line 123)
**Cross-group:** no

**What broke**

The Phase 6 acceptance criterion is explicit: "Registering a club creates it
as `pending`, invisible to students, with a rank-1 president role for the
submitter." `ensure_president()` is the only code path that ever creates that
president `ClubMembership`, and it unconditionally no-ops when there is no
`submitted_by` — which is exactly the state every anonymous registration (see
BUG-1) is in. This isn't just a "pending, no president yet" gap that a later
task closes: I traced it through the **entire** lifecycle, including admin
approval, and confirmed it is permanent. `approve_club()` also calls
`ensure_president(club)`, which also no-ops for the same reason. There is no
task anywhere in Phase 6 (tasks 6-8, unbuilt) that would ever backfill a
president onto a club that has no `submitted_by` — succession (Task 8) only
handles a president who *already exists* departing, not a club that never had
one.

Concretely: an approved, publicly visible club can now exist on `main` with
**zero members, zero president, and zero way for anyone (short of a superuser
manually creating a `ClubMembership` row through the raw admin inline) to ever
manage it, add members, approve join requests, or post an event for it** —
`user_can_post_events` returns `False` for literally every user against such a
club, forever.

**Steps to reproduce**

1. From a clean DB, anonymously POST `{"name": "Orphan Club"}` to
   `/clubs/register/` (no login). Club is created, `status=pending`,
   `submitted_by_id=None`.
2. As a site admin, approve it (via `resources.clubs.approve_club(club,
   approved_by=admin_user)`, or the admin change form with `status=Approved`).
3. Inspect `ClubMembership.objects.filter(club=club)` and
   `user_can_post_events(admin_user, club)`.

Real transcript (pytest, real Postgres):
```python
club = register_club(user=None, name="Orphan Club")
assert club.submitted_by_id is None
approved = approve_club(club, approved_by=admin_user)
assert approved.status == Club.Status.APPROVED
assert ClubMembership.objects.filter(club=approved).count() == 0
assert ClubRole.objects.filter(club=approved, rank=1).exists()   # role exists...
assert user_can_post_events(admin_user, approved) is False        # ...but nobody holds it
```
Result: **passed** (i.e., the broken state is confirmed real, not a false
alarm) — the role table has a President row, but no `ClubMembership` ever
claims it, for either the submitter (there is none) or the approving admin
(approval doesn't assign the approver as president, by design, matching the
criterion's wording — the gap is specifically the *submitter* case).

**Expected behavior**

Every approved club should have a rank-1 president per the plan's explicit
acceptance criterion. Either anonymous registration should be disallowed
(closing this off at the source, same fix as BUG-1), or `approve_club`
should refuse to approve / should require an admin to assign a president when
`submitted_by` is null, rather than silently producing a permanently
leaderless "approved" club.

**Actual behavior**

As shown — the club is approved and publicly visible with no president and no
recoverable path to getting one short of manual admin-inline surgery.

**Notes**

This and BUG-1 share one root cause (the view permits `user=None`) and very
plausibly share one fix. I'm filing them separately because they are two
independently-verifiable defects against two separate acceptance criteria
(the rate-limit criterion and the president-assignment criterion), and a fix
for one (e.g., a session-keyed anonymous rate limit) would not by itself fix
the other.

---

### BUG-3: Two near-simultaneous identical-name club registrations crash with an unhandled `IntegrityError` — a bare, unexplained 500 in production

**Severity:** major
**Category:** failure state / UX (error recovery)
**Location:** `resources/clubs.py:103-114` (`register_club`) and
`resources/forms.py:14-18` (`ClubRegistrationForm.clean_name`) — both do a
`SELECT ... WHERE name ILIKE` existence check strictly before the `INSERT`,
inside `@transaction.atomic`, but nothing catches the `IntegrityError` the
real `club_name_ci_unique` constraint raises if a second, concurrent request
wins the race between that check and its own insert.
**Cross-group:** no

**What broke**

The duplicate-name protection is entirely check-then-insert, not
insert-then-catch. Two requests for the same club name arriving close enough
together (a double-clicked submit button on a slow connection is a completely
ordinary way to trigger this — no adversarial timing needed) can both pass
the `Club.objects.filter(name__iexact=name).exists()` check before either has
inserted. The database-level `UniqueConstraint(Lower("name"),
name="club_name_ci_unique")` correctly stops the second `INSERT` — **no
duplicate row is ever created, data integrity is preserved** — but the
resulting `django.db.utils.IntegrityError` is never caught anywhere between
`Club.save()` and Django's own exception-handling middleware. The losing
request gets a raw, unhandled crash instead of the friendly "A club with this
name already exists." message the non-racing path produces.

**Steps to reproduce**

1. From a clean DB, fire two POSTs to `/clubs/register/` with the identical
   body `{"name": "Race Club"}` at (as close to) the same instant as possible
   — I used two threads hitting the real Django test client against the real
   Postgres connection, synchronized with a `threading.Barrier`.
2. Inspect both responses' status codes.

Real transcript (pytest, `transaction=True`, real Postgres, two threads via a
`threading.Barrier`):
```
VIEW RACE STATUS CODES: [302, 500]
```
With `DEBUG=False` (the production-like config) and `raise_request_exception=False`,
the losing request's actual response body was:
```html
<!doctype html>
<html lang="en">
<head>
  <title>Server Error (500)</title>
</head>
<body>
  <h1>Server Error (500)</h1><p></p>
</body>
</html>
```
With `DEBUG=True` the same request instead raises with a full traceback
ending in:
```
django.db.utils.IntegrityError: duplicate key value violates unique constraint "club_name_ci_unique"
DETAIL:  Key (lower(name::text))=(view race club) already exists.
```

**Expected behavior**

Per this project's own error-handling conventions (no bare status codes, no
raw stack traces, plain-language errors the user can act on), the losing
request should render the same "A club with this name already exists."
message the non-racing duplicate path already produces — the user just tried
to register a name that, as of a few milliseconds ago, now exists.

**Actual behavior**

A raw crash: full Python traceback in `DEBUG=True`, a content-free "Server
Error (500)" page in `DEBUG=False`. Neither tells the user what happened or
what to do next.

**Notes**

Data integrity is not at risk (confirmed no duplicate row survives either
path), so this is major rather than critical. Straightforward fix:
`register_club` should catch `django.db.utils.IntegrityError` around
`club.save()` and re-raise as the same `ValidationError` the pre-check path
raises, the same way a form would; this also protects the "second" no-op path
in the admin (`ClubAdmin.save_model`) if it's ever exercised concurrently.
This is a general pattern worth checking against `ClubRegistrationForm.clean_name`
too, which has the identical race window independently of `register_club`'s.

---

### BUG-4: `/clubs/register/` has no link from anywhere in the site — reachable only by typing the URL

**Severity:** minor
**Category:** UX (help and affordance / recognition over recall)
**Location:** `templates/landing.html`, `resources/templates/resources/map.html`,
`templates/base.html` — none of the three link to `club_register`
**Cross-group:** possibly (navigation/site chrome is closer to Group B/E
territory, but flagging here since it's the only place this feature is
currently reachable from)

**What broke**

`grep -rn "href" templates resources/templates` turns up exactly two real
links in the whole rendered site: the stylesheet link, and one link from
`landing.html` to `/map/`. Nothing links to `/clubs/register/` — not the
landing page, not the map page's sidebar, not the base template's (nonexistent)
nav bar. A real user has no way to discover this page short of being told the
literal URL.

**Steps to reproduce**

1. `grep -rn "href" templates resources/templates`
2. Note the only two matches are the CSS link and the one `map` link.

**Expected behavior**

Per this project's own UX conventions ("non-obvious [things are] explained at
the point... needed"), a working, merged feature should be reachable through
normal navigation, not only by URL guessing.

**Actual behavior**

As shown — no link exists anywhere in `main` today.

**Notes**

Low severity because the feature works correctly once reached (modulo BUG-1/2/3
above) and this is very plausibly just sequencing — whoever owns the nav
chrome hasn't wired it in yet. Flagging so it doesn't get lost; not blocking.

---

### BUG-5: Duplicate-name check strips whitespace inconsistently with the model's own stored value in one edge case — not a functional bug, a documentation-accuracy note

**Severity:** minor
**Category:** unit
**Location:** `resources/clubs.py:106` vs `resources/forms.py:15`
**Cross-group:** no

**What broke**

Both `register_club()` (`name = name.strip()`) and
`ClubRegistrationForm.clean_name()` (`name = self.cleaned_data["name"].strip()`)
independently strip whitespace, and Django's `forms.CharField` already strips
by default (`strip=True`) before `clean_name` even runs — so the `.strip()`
calls are fully redundant, not wrong. I checked this doesn't produce a
double-processing bug (confirmed `"  Robotics Club  "` correctly matches an
existing `"Robotics Club"` and is rejected as a duplicate, and a round-tripped
unicode/emoji/RTL name saves and reads back byte-for-byte). Filing only
because three independent strip sites (`CharField`'s default, the form's
`clean_name`, and `register_club`'s own `.strip()`) for one field is the kind
of duplication that tends to drift out of sync later if only one of the three
is ever updated.

**Steps to reproduce / evidence**

```python
Club.objects.create(name="Robotics Club")
resp = client.post("/clubs/register/", {"name": "  Robotics Club  "})
assert resp.status_code == 200
assert b"already exists" in resp.content
```
Passed — no bug today, purely a maintainability note.

**Expected / Actual behavior**

No behavioral defect. Not scored against any acceptance criterion.

**Notes**

Suggested (optional): drop the two redundant `.strip()` calls in
`resources/clubs.py`/`resources/forms.py` since `CharField(strip=True)`
already guarantees this, or keep them but add a one-line comment noting
they're defensive/redundant so a future reader doesn't wonder why the same
normalization happens three times.

---

## Confirmed working (checked, not just trusted)

- **Authenticated users are correctly rate-limited, combined across `Report`
  and `Club`, at exactly 25/7-days, no off-by-one.** Created a user with 20
  `Report` rows and registered 5 clubs (25 total) — all 5 succeeded; the 26th
  club submission was rejected with a `200` (form re-rendered, not redirected)
  and the response body contained the `SubmissionLimitExceeded` message
  naming when the user can submit again; no 26th `Club` row was created.
- **Duplicate names (non-racing path) are correctly rejected, case-insensitively,
  with no row created**, both via the form's `clean_name` and via
  `register_club`'s own check (redundant, both fire, first one wins) —
  confirmed with a straight case variation (`"CHESS club"` vs `"Chess Club"`)
  and with a rejected-status club's name being blocked too, matching "an
  existing name, in any status."
- **Empty name, whitespace-only name, and a 500-character name are all
  correctly rejected** with no `Club` row created (Django's default
  `CharField(strip=True)` plus `blank=False`/`max_length=200` doing exactly
  what's expected).
- **CSRF is enforced.** A POST without a CSRF token, via
  `Client(enforce_csrf_checks=True)`, is rejected `403` with no row created.
- **No XSS.** A name of `<script>alert(1)</script>` round-trips and, on a
  forced re-render (submitting it twice to trigger the duplicate-name error
  path so the value re-populates the `<input>`), appears HTML-escaped
  (`&lt;script&gt;`) in the response, never as live markup.
- **Unicode, emoji, and an RTL override character in a club name round-trip
  correctly** through registration and storage.
- **Authenticated registration correctly assigns the submitter as an active
  rank-1 president**, confirmed via a real `ClubMembership` row with
  `role.rank == 1` and `status == ACTIVE`.
- **Rejection requires a non-blank reason** (`reject_club` raises
  `ValidationError` on a whitespace-only reason; the club's status is left
  `PENDING`, not silently marked rejected).
- **Rejected clubs stay out of `Club.objects.visible()`**, confirmed directly
  against the queryset, not just the admin's `list_filter`.
- **The Django admin approval flow works end-to-end**: `admin_client` POSTing
  a change form with `status=Approved` on a pending club correctly flips it to
  `approved` via `ClubAdmin.save_model` → `approve_club`.
- **Club.submitted_by is `SET_NULL` on user deletion** (matches the `Report`
  model's FINDING-1 pattern) — the `Club` row survives a submitter's account
  deletion. Note (not filed as a bug, forward-looking only): the *president's*
  `ClubMembership` row is `CASCADE` on `user`, so a club whose only member
  (its president) deletes their account is left with zero active members —
  this is very likely fine as-is, since automatic succession is explicitly
  Phase 6 Task 8, unbuilt and out of scope for this round's tasks 1-5.
- **GET, and non-GET/POST methods (tested PUT), both safely render an empty
  form and create no rows** — no method-confusion crash.
- **No regression to Group B's map.** `/map/` still serves 44 buildings / 49
  resources, the full pytest suite (31/31, up from the prior round's 30 —
  the extra test is the FINDING-1/Report follow-up suite already on `main`
  before this round, not new to this round), `black`, `ruff`, `makemigrations
  --check`, and `check_seed_drift` are all clean on the merged tree.
- **Seed data / `check_seed_drift` is unaffected by the club migration.**
  `manage.py seed_demo` followed by `check_seed_drift` reports "No drift
  found." on a tree that already has the Club/ClubRole/ClubMembership tables
  migrated in — the two systems don't collide (no club seeding exists yet,
  correctly, since it's not in the plan's seed scope).
- **No secrets in the repo.** `.env` (with the real local Postgres URL) is
  gitignored and was never committed; `git check-ignore -v .env` confirms it.

---

## Carried forward from `docs/pipeline/group-b/03-task1-7-bug-report.md`

Not re-tested in depth per the brief (already fully documented there); I
confirmed their current status on `main` is unchanged since that report's
final "GO" pass, and none of them are newly introduced or newly severe as a
result of this merge:

| # | Title | Status on current `main` |
|---|---|---|
| BUG-1 (Group B report) | No empty-state feedback when a category filter matches zero pins | Still open, still minor, still non-triggerable via the 5 currently-seeded categories (all 5 have ≥1 resource: Charging 5, Food 13, Parking 2, Quiet Study 9, Rest 22), still trivially reachable via a fresh empty `Category` (confirmed the mechanism, not re-run the rollback probe this round). Non-blocking, as the prior report concluded. |
| BUG-2 (Group B report) | Sidebar "N buildings and M resources" hint is static, not filter-reactive | Still open, still minor, unchanged (`map.js` untouched by this merge for this file). |
| BUG-3 (Group B report) | Stale comment: `CAMPUS_CENTER` doesn't match `widgets.py`'s default | Still open, still minor, unchanged; confirmed the same two coordinate pairs are still present and still different. |

None of these three block this round's go/no-go; they were already correctly
scoped as non-blocking by the prior report and nothing here changes that.

---

## Acceptance criteria — pass/fail

**Phase 6, tasks 1-5 (Group D, `Club`/`ClubRole`/`ClubMembership`/admin queue):**

| Criterion | Result |
|---|---|
| Registering a club creates it as `pending`, invisible to students, with a rank-1 president role for the submitter | **Fail for anonymous submissions (BUG-2)** — no president is ever assigned, permanently, including after approval. **Pass for authenticated submissions** — confirmed real president `ClubMembership` with `rank == 1`, `status == ACTIVE`. |
| Registering a second club whose name differs only in capitalisation is rejected and creates no row | **Pass** on the non-racing path (confirmed). **Fails ungracefully under a same-name race (BUG-3)** — no duplicate row is ever created (data integrity holds), but the losing request crashes with an unhandled 500 instead of the same friendly rejection. |
| Approval makes the club visible; rejection keeps it hidden and stores a reason | **Pass.** Confirmed both directions: `approve_club` flips status and the admin form workflow reaches it; `reject_club` refuses a blank reason and leaves status `PENDING` until a real reason is given; rejected clubs are excluded from `Club.objects.visible()`. |
| A member without `can_post_events` cannot reach the event creation form | **N/A for this round** — the event creation form is Group B's Phase 7 Task 11 (unbuilt); `user_can_post_events(user, club)` itself is correct and unit-verified (returns `False` for an unauthenticated user, `False` for a club with no matching active membership, confirmed via the BUG-2 repro's own final assertion), but there is no form yet to gate. |
| (Tasks 6-8: join/leave/succession criteria) | **N/A** — explicitly unbuilt, on a separate not-yet-merged branch per `docs/pipeline/group-d/00-branch-plan.md`, correctly out of scope. |

**Phase 5, task 7 (rate limiting), as it bears on club registration specifically:**

| Criterion | Result |
|---|---|
| A 26th submission within a rolling 7-day window is rejected with a clear message naming when the user can submit again | **Pass for authenticated users** (confirmed exact boundary: 25 succeed, 26th blocked, combined across `Report` + `Club`). **Fail for anonymous users (BUG-1)** — no cap applies at all. |

---

## What I could not test (and why)

- **Phase 6 tasks 6-8 (join/leave/officer-add/succession)** — not built (on
  `group-d/phase6-membership`, not yet on `main`), correctly out of scope.
- **Group B Phase 7 Task 11 (event creation form gated by
  `user_can_post_events`)** — not built; only the helper function itself was
  testable, and was (see above).
- **Live Render deployment** — this review was against the local branch/DB
  only (real local Postgres, not SQLite), per the brief's preference; I did
  not check the deployed URL.
- **Mobile/touch rendering of `club_register.html`** — no browser tool
  available in this environment; verified via the Django test client and
  direct HTML inspection only. The template is minimal (one `<form>`, no JS,
  no responsive-specific markup) so this is lower-risk than the map's
  interactive UI, but genuinely unverified visually.
- **Anonymous-submission intent** — I could not find any plan text or design
  doc that explicitly decides whether club registration should allow
  anonymous submission at all; I'm treating the acceptance criterion's
  "for the submitter" language and the rate limiter's explicitly "per user"
  design as evidence it wasn't meant to, but this is inference, not a
  documented decision I could point to and confirm either way.

## What held up well

- The core registration→approval→president pipeline is solid and correct
  for the ordinary, authenticated case: duplicate-name rejection (including
  case-insensitivity and "any status"), rate limiting (exact 25/7-day
  boundary, combined correctly across `Report` and `Club`), CSRF, XSS
  escaping, unicode/emoji/RTL handling, and the admin approval workflow all
  did exactly what the plan and the code's own docstrings claim.
- The migration merge (`0005_report_user_set_null` + `0006_club_role_membership`)
  is clean, idempotent, and introduced zero drift against the seed fixtures
  or the existing test suite.
- Group B's map is completely unaffected by this merge — same building/resource
  counts, same query-count profile, same pass/fail status on every criterion
  from the prior round.
- The `Report` model's SET_NULL/CASCADE pattern (FINDING-1) was correctly
  reused for `Club.submitted_by`, keeping the club row alive across a
  submitter's account deletion — consistent, deliberate design, not an
  accident.

---

## Recommended for commit

Per `docs/pipeline/agent-notes.md`'s standing rule (any adversarial script
that exercises a path the committed suite doesn't already cover should be
flagged for commit, not just deleted), and given `resources/tests.py`
currently has **zero** tests for `Club`, `ClubRole`, `ClubMembership`,
`resources/clubs.py`, `resources/rate_limit.py`, or `register_club_view`, I
recommend the coder add real `pytest` equivalents of every scenario in this
report's "Steps to reproduce" / "Confirmed working" sections before the next
round — at minimum: the anonymous-bypasses-rate-limit repro (BUG-1), the
anonymous-club-never-gets-a-president repro (BUG-2), the same-name race
(BUG-3, needs `pytest.mark.django_db(transaction=True)` and two threads
synchronized on a `threading.Barrier`, exactly as reproduced above), the
25/26th-submission boundary combined across `Report` and `Club`, and
duplicate-name-in-any-status rejection. I did not commit these myself (no
script was left in the tree — `git status --porcelain` is clean); this is a
recommendation for whoever picks up the fix, not a claim that tests already
exist.
