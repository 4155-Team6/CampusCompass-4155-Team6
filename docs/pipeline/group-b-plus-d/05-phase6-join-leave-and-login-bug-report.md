# Tester report — Student login, Phase 6 join/leave, student-facing Report form, ParkingFacility map pins

- **Scope:** `main` at commit `1f1490e` (merge of PR #38,
  `complete-issues-6-17-20`: login, report form, parking pins), on top of
  `d352a80` (PR #37, Phase 6 tasks 6–7 join/leave), on top of `8c3779a`
  (the "Parking" → "Parking Amenity" category migration). Tested against the
  project's local Postgres via `.env`'s `DATABASE_URL` (not SQLite), per the
  brief's preference for catching the `Lower()` case-insensitive constraints
  and real concurrency behavior SQLite can mask.
- **Priorities tested, per the brief, in order:** (1) login flow × `register_club_view`
  × `submit_report` (session handling, CSRF, `next` redirect, open-redirect
  risk, demo password exposure); (2) club join/leave/membership management
  (PR #37) and permission edge cases; (3) the Report submission form, rate
  limiting through the new entry point, malicious `target_id` handling;
  (4) ParkingFacility map rendering and `parkingAmenityFilterOn()`;
  (5) cross-cutting regression against the full suite and the prior round's
  bug report.
- **Build notes used:** no `p6-r*-build.md` exists for this exact slice; I
  used `docs/pipeline/group-d/README.md`, `docs/pipeline/group-d/00-branch-plan.md`,
  and the Phase 5/6 sections of `docs/pipeline/shared/01-plan.md` as the
  acceptance-criteria source, plus `docs/pipeline/group-b-plus-d/04-post-merge-bug-report.md`
  (the prior round) for what not to re-litigate.
- **Prior round's findings, re-verified:** `04-post-merge-bug-report.md`'s
  BUG-1 (anonymous club registration bypassing the rate limiter) and BUG-2
  (anonymous-submitted clubs never getting a president) are **confirmed
  fixed** and the fix **holds** under the new login flow — see "Re-verified
  from the prior round" below. BUG-3 (same-name registration race crashing
  with a bare 500) is **also still fixed**. BUG-4 (no nav link to club
  registration) is **fixed** — `base.html` now has a real nav bar linking to
  Map, Register a club, Report, and Sign in/out. BUG-5 (redundant `.strip()`
  calls) is unchanged, still a non-issue, not re-tested in depth.

## Verdict

**Conditional go.** The headline security fixes from the prior round hold up
correctly under the new, real login flow: anonymous visitors cannot register
clubs, cannot bypass the rate limiter, and the `next` redirect parameter is
not an open redirect (Django's built-in `url_has_allowed_host_and_scheme`
protects it, confirmed with both an absolute-URL and a scheme-relative
`//evil.example.com` payload). The Report form's target validation is solid
against garbage, oversized, and malicious `target_type`/`target_id` input —
nothing I threw at it produced anything worse than a clean, re-rendered form
error. The ParkingFacility map pins and `parkingAmenityFilterOn()` behave
exactly as designed on static analysis of `map.js`, and the parking data adds
zero extra queries to the map payload (4 queries total, flat, regardless of
parking facility count). The Phase 6 join/leave/add/remove permission model
(officer flags, the "president is the fallback approver" rule, cross-club
isolation) is correctly enforced everywhere I could reach it.

However, I found one **major** regression and one **major** functional gap
that should be fixed before calling Phase 6 tasks 6–7 done, plus a handful of
minor findings, several specifically about the demo-password/login surface
the brief asked me to scrutinize:

**Bug count: 0 critical, 3 major, 3 minor.** Full regression suite is green
(67/67), as are `ruff`, `black`, `manage.py check`, `makemigrations --check`,
and `check_seed_drift`.

---

## Environment and regression baseline

```
$ set -a; source .env; set +a   # real local Postgres
$ export SECRET_KEY=ci-only-not-a-real-secret DEBUG=True

$ ./venv/bin/python manage.py migrate
  Applying resources.0007_rename_parking_category... OK
  (no other pending migrations)

$ ./venv/bin/python manage.py check
System check identified no issues (0 silenced).

$ ./venv/bin/python manage.py makemigrations --check --dry-run
No changes detected

$ ./venv/bin/python -m pytest -q
67 passed, 34 warnings in ~5-6s

$ ./venv/bin/python -m ruff check .
All checks passed!
$ ./venv/bin/python -m black --check .
All done! 24 files would be left unchanged.

$ ./venv/bin/python manage.py seed_demo   # then:
$ ./venv/bin/python manage.py check_seed_drift
No drift found.
```

All adversarial probes below were written as throwaway pytest files at
`resources/test_adversarial_scratch*.py`, run, and deleted after each pass;
`git status --porcelain` was clean before and after every pass (confirmed by
running it after the final deletion).

---

## Re-verified from the prior round (critical bugs under the new login flow)

The brief specifically asked me to re-check these two since the original fix
(`ba0faa0`) predated a real login page and only required `request.user.is_authenticated`;
now that `/accounts/login/` exists, `register_club_view` redirects anonymous
visitors there via `redirect_to_login` instead of just bouncing to the
landing page. I re-ran both original repro patterns against current `main`:

- **Anonymous POST bypass of the rate limiter (prior BUG-1): still fixed.**
  30 consecutive anonymous `POST /clubs/register/` calls all return `302` to
  `/accounts/login/?next=/clubs/register/` with **zero** `Club` rows created
  (`Club.objects.count() == 0` after all 30). The view's `is_authenticated`
  gate runs before `register_club()` is ever called, so `assert_can_submit`
  is never reached with `user=None` through this path.
- **Anonymous clubs never getting a president (prior BUG-2): still fixed, by
  construction** — since anonymous submission is now impossible, every club
  that reaches `register_club()` has a real `submitted_by`, and `ensure_president`
  correctly assigns them as rank-1 president. Confirmed: a fresh authenticated
  registration produces a `Club` whose `submitted_by_id` matches the logged-in
  user.
- **Same-name registration race (prior BUG-3): still fixed.** Two threads,
  synchronized on a `threading.Barrier`, POSTing the identical name
  `"Still Race Club"` from two different authenticated users against the
  real Postgres connection: result `[302, 200]` — one wins, the other gets a
  clean re-rendered form error, never a `500`.
- **`next` is not an open redirect.** `redirect_to_login` (used by
  `register_club_view`) and Django's own `@login_required` (used by
  `submit_report`) both funnel through `LoginView.get_success_url()`, which
  calls `url_has_allowed_host_and_scheme`. I posted valid credentials with
  `?next=https://evil.example.com/steal` and `?next=//evil.example.com/steal`
  — both times the post-login redirect fell back to `LOGIN_REDIRECT_URL`
  (`/map/`), never to the attacker-controlled host.
- **Full `next` round trip works for both gated views.** Anonymous GET to
  `/clubs/register/` → `302` to `/accounts/login/?next=/clubs/register/` →
  sign in → `302` back to `/clubs/register/` (not `/map/`). Same for
  `/reports/new/`. The login `<form>` has no explicit hidden `next` field,
  but it doesn't need one: `action` is omitted, so the browser (and Django's
  test client) resubmits to the exact current URL including the `?next=...`
  query string, which `LoginView.get_success_url()` reads from `request.GET`
  as well as `request.POST`. Confirmed this isn't fragile by testing it
  directly rather than just reading the template.

---

## Bug reports

### BUG-1: Concurrent club-join / add-member requests crash with an unhandled `IntegrityError` — the exact same race-condition bug class the coder already fixed once for club registration, reintroduced in the new Phase 6 join/leave code

**Severity:** major
**Category:** failure state / regression (same bug class as prior report's BUG-3, in new code)
**Location:** `resources/clubs.py:242-260` (`request_to_join`) and
`resources/clubs.py:263-282` (`add_member`) — both do a
`ClubMembership.objects.filter(user=user, club=club).first()` existence
check strictly before `.create()`, with no `transaction.atomic()` savepoint
and no `try/except IntegrityError` around the insert, unlike `register_club`
(`resources/clubs.py:103-127`), which was fixed for exactly this pattern.
**Cross-group:** no

**What broke**

`ClubMembership` has a `UniqueConstraint(fields=["user", "club"], name="clubmembership_user_club_unique")`.
Both `request_to_join` (a student clicking "Request to join") and `add_member`
(an officer clicking "Add" on the Add Member form) do a plain SELECT-then-INSERT:
check whether a row exists, and if not, create one. Two near-simultaneous
requests for the same (user, club) pair — a double-clicked "Request to join"
button on a slow connection, or two officers both adding the same student at
the same moment — can both pass the existence check before either has
inserted. The database correctly stops the second `INSERT` (no duplicate row
is ever created — data integrity holds), but the resulting
`django.db.utils.IntegrityError` is never caught anywhere in either function
or in the views that call them (`club_join`, `club_add_member` only catch
`ValidationError`). The losing request crashes with an unhandled 500.

This is the identical bug the coder fixed in `register_club` after the prior
tester round (compare `register_club`'s `try: with transaction.atomic(): club.save() except IntegrityError: raise ValidationError(...)`
to `request_to_join`/`add_member`'s bare `.create()`), but the fix was not
applied to the new Phase 6 task 6 code that has the same shape of race.

**Steps to reproduce**

1. From a clean DB, create an approved club with a president, and a student
   who is not yet a member.
2. Fire two POSTs to `/clubs/<id>/join/` from the same logged-in student at
   (as close to) the same instant as possible — two threads against the real
   Django test client and real Postgres connection, synchronized with a
   `threading.Barrier(2)`.
3. Inspect both responses' status codes.

Real transcript (pytest, `transaction=True`, real Postgres, two threads via
`threading.Barrier`):
```
JOIN RACE STATUS CODES: [302, 500]
django.db.utils.IntegrityError: duplicate key value violates unique constraint "clubmembership_user_club_unique"
DETAIL:  Key (user_id, club_id)=(4, 1) already exists.
```
The identical pattern reproduces for `add_member` via `/clubs/<id>/members/add/`
with two officers posting the same `username` at once:
```
ADD MEMBER RACE STATUS CODES: [302, 500]
django.db.utils.IntegrityError: duplicate key value violates unique constraint "clubmembership_user_club_unique"
```

**Expected behavior**

Per this project's own error-handling conventions (no bare status codes, no
raw stack traces) and the precedent already set by `register_club`'s fix, the
losing request should render the same friendly message the non-racing
duplicate path already produces (e.g. "You already have a pending request to
join this club." / "That student is already a member of this club.") instead
of crashing.

**Actual behavior**

A raw, unhandled `IntegrityError` propagates to a bare `500` in a
production-like (`DEBUG=False`) configuration, or a full traceback in
`DEBUG=True`. No duplicate row is created either way — this is a UX/error-handling
defect, not a data-integrity one.

**Notes**

Suggested fix: wrap the `.create()` call in both `request_to_join` and
`add_member` in `transaction.atomic()` + `except IntegrityError`, re-raising
the same `ValidationError` the non-racing path already raises for
`ALREADY_A_MEMBER`/`ALREADY_REQUESTED` — exactly the pattern `register_club`
already demonstrates. Worth checking `approve_join_request` too, though it
only updates an existing row rather than inserting one, so it does not share
this exact race window.

---

### BUG-2: No way to decline or withdraw a pending club join request, from either side — a request that nobody wants sits forever with no in-app recourse

**Severity:** major
**Category:** UX (user control and undo) / unit (the plan's "approve a
request" flow has no mirror-image "decline" or "cancel")
**Location:** `resources/templates/resources/club_detail.html:30-43` (pending
requests list renders only an "Approve" button, no decline/reject control)
and `resources/clubs.py:299-309` (`leave_club` only operates on
`ClubMembership.Status.ACTIVE` via `_active_membership`, so it cannot touch a
`REQUESTED` row)
**Cross-group:** no

**What broke**

Once a student requests to join (`ClubMembership.Status.REQUESTED`), there is
no code path, anywhere, that can move that row anywhere except `ACTIVE` (via
`approve_join_request`). Concretely:
- **The student cannot withdraw their own request.** `club_detail.html`
  shows them only "Your join request is pending." with no cancel button, and
  even if one existed, `leave_club` calls `_active_membership`, which
  filters on `status=ACTIVE` — a `REQUESTED` membership is invisible to it,
  so `leave_club` raises `NOT_A_MEMBER` for a user who very much has an open
  request.
- **An officer cannot decline it either.** The "Pending requests" section of
  `club_detail.html` renders exactly one button per request, "Approve" — no
  "Decline"/"Reject" control exists in the template, the view
  (`club_approve_member` is the only mutation endpoint wired to it), or
  `urls.py` (no `club_decline_member` route). `remove_member` exists and
  could technically be repurposed (it doesn't special-case `REQUESTED` vs.
  `ACTIVE`, just rejects `REMOVED`), but nothing in `views.py`/`urls.py`
  exposes it for a pending request — the UI only ever calls it against
  `active_members`.

The only way to clear an unwanted request today is direct Django admin
access to `ClubMembershipAdmin`, which ordinary club officers do not have.

**Steps to reproduce**

1. Approve a club with a president. Log in as a different student and POST
   to `/clubs/<id>/join/` — membership becomes `requested`.
2. As that student, POST to `/clubs/<id>/leave/` (the only self-service
   action `club_detail.html` would offer them once they're a member, and the
   most natural thing to try to "undo" a request).
3. Inspect the membership status afterward.

Real transcript (pytest, Django test client, real Postgres):
```python
client.force_login(student)
client.post(reverse("club_join", args=[club.pk]))
assert ClubMembership.objects.get(user=student, club=club).status == "requested"

resp = client.post(reverse("club_leave", args=[club.pk]))
# resp.status_code == 302, but nothing changed:
assert ClubMembership.objects.get(user=student, club=club).status == "requested"  # still stuck
```
Separately, confirmed the officer side has no "Decline" control at all:
`club_detail.html` rendered for a president viewing one pending request
contains "Approve" but no "Decline" or "Reject" string anywhere in the page.

**Expected behavior**

Per this project's own UX conventions ("the user can get out of somewhere
they did not mean to be"; "every destructive or hard-to-reverse action needs
a confirmation, an undo, or both"), a student should be able to cancel their
own pending request, and/or an officer with `can_approve_members` should be
able to decline one. The plan's Phase 6 Task 6 only explicitly names
"approve," but leaves no stated mechanism for the symmetric "no" — which in
practice means a club with any unwanted request has no way to clear its
queue short of superuser database access.

**Actual behavior**

A `REQUESTED` row is a one-way door: it can only ever become `ACTIVE`, never
`REMOVED`, through any UI or function currently wired up.

**Notes**

Likely the simplest fix: expose `remove_member` (which already correctly
no-ops nothing special about `REQUESTED` vs `ACTIVE`) via a "Decline" button
next to "Approve" in the pending-requests list, reusing the existing
`club_remove_member` URL/view (it already requires `can_manage_members`,
which is a reasonable bar for declining too — or gate it on
`can_approve_members` to mirror the approve side exactly). For student
self-withdrawal, either broaden `leave_club`/`_active_membership` to also
accept `REQUESTED`, or add a small dedicated `cancel_join_request` function
with its own clear message.

---

### BUG-3: The shared demo-account password is displayed in plaintext on the public, unauthenticated login page — anyone who can reach the site can sign in as `test-0001`/`0002`/`0003`

**Severity:** major
**Category:** security
**Location:** `resources/views.py:112-121` (`StudentLoginView.extra_context`)
and `templates/registration/login.html:8-11`
**Cross-group:** no

**What broke**

`StudentLoginView` sets `extra_context = {"demo_usernames": ..., "demo_password": TEST_ACCOUNT_PASSWORD}`,
and `login.html` renders both directly on the page, unauthenticated, to
anyone who loads `/accounts/login/` — not just the dev team reading
`setup.md`. `TEST_ACCOUNT_PASSWORD` is a single hardcoded literal
(`"CampusCompass9!"` in `resources/seed_demo_data.py`) shared by all three
seeded accounts, and `seed_demo` also prints it to stdout on every run.

I want to be precise about what this is and isn't: the three accounts are
explicitly fictional (per the plan's own decision), carry no real student
data, and the brief notes this was a deliberate choice ("shown on the form
so a midterm demo does not depend on reading setup.md"). This is not a
data-exposure bug in the FINDING-1/PII sense. But the practical effect is
real and worth the team consciously signing off on, which is why I'm filing
it rather than waving it through: **once this is deployed anywhere publicly
reachable** (the plan's Phase 3 Task 10 is "deploy and verify on Render"),
*anyone* — not just the team — can authenticate as `test-0001`, `test-0002`,
or `test-0003` by reading the login page itself. That means an outside
visitor can, under a demo account's identity: consume that account's
25-per-7-days submission quota (reports, club registrations), request to
join or leave clubs, and generally leave the three demo accounts in whatever
state they like, with no signal to the real team that this happened. For an
app whose explicit purpose for these accounts is "a midterm demo," having
them pre-exhausted or mid-club-membership-churn by an uninvited visitor the
night before a demo is a real, foreseeable failure mode, not a hypothetical
one.

**Steps to reproduce**

1. `GET /accounts/login/` while logged out.
2. Read the page.

Real transcript (pytest, Django test client, real Postgres):
```
<p class="login-demo">
  Demo accounts (fictional): test-0001, test-0002, test-0003.
  Password: <code>CampusCompass9!</code>
</p>
```
No authentication, session, or referrer required to see this.

**Expected behavior**

Per this project's own conventions ("never commit secrets... check that
tokens, keys, and credentials cannot reach logs or error responses"), a
credential usable to authenticate as a real (if fictional) account should
not be served to an unauthenticated, arbitrary visitor on the public
internet. Precisely because the accounts are deliberately low-stakes, the
simplest fix (gate the hint behind `DEBUG` / a non-production environment
flag, or behind staff-only context, rather than `extra_context` applying
unconditionally) costs very little.

**Actual behavior**

As shown — the password is unconditionally rendered to every visitor to the
login page, in every environment, including a production (`DEBUG=False`)
deploy.

**Notes**

This is explicitly one of the things the review brief asked me to assess
("password handling/demo password exposure implications since it's a real
shared password printed in seed output and documented"), so I'm filing it
as a named finding rather than a passing mention even though it's a known,
intentional tradeoff — the team should make an active decision here (e.g.
gate the on-page hint with `if settings.DEBUG`), not inherit it by default.
Suggested minimal fix: only populate `extra_context`'s `demo_password` key
when `settings.DEBUG` is `True`, matching the pattern already used elsewhere
in this codebase (`SECURE_SSL_REDIRECT` etc. are also gated on `DEBUG`).

---

### BUG-4: No throttling on login attempts — `/accounts/login/` accepts unlimited password guesses

**Severity:** minor
**Category:** security
**Location:** `campus_compass/urls.py` (`StudentLoginView.as_view()`, plain
`django.contrib.auth.views.LoginView` with no additional throttle)
**Cross-group:** no

**What broke**

`StudentLoginView` is a bare subclass of Django's `LoginView` with no
rate-limiting, lockout, or CAPTCHA layered on top (no `django-axes`,
`django-ratelimit`, or hand-rolled throttle found anywhere in
`INSTALLED_APPS`/`MIDDLEWARE`/`views.py`). Password guessing against
`/accounts/login/` (or `/admin/`, which has the same gap by default) is
unthrottled.

**Steps to reproduce / evidence**

`grep -rn "ratelimit\|axes\|throttle" campus_compass/settings.py resources/views.py`
returns nothing.

**Expected behavior**

Per the brief's security checklist ("missing rate limits on anything
expensive or authentication-related"), repeated failed logins should be
throttled.

**Actual behavior**

No throttle exists.

**Notes**

Rated minor rather than major specifically because of BUG-3 above: the three
demo accounts' password is already public on the login page itself, so
brute-forcing them specifically has zero marginal value to an attacker right
now. The residual risk is `/admin/`'s superuser account(s), which are a
standard Django concern independent of this round's work and not something
the plan calls out as in scope here. Flagging for a specialist look (e.g.
`django-axes` or a simple per-IP throttle) rather than treating it as
blocking this round.

---

### BUG-5: `AddMemberForm` leaks which usernames exist via its error message

**Severity:** minor
**Category:** security (minor information disclosure)
**Location:** `resources/forms.py:47-53` (`AddMemberForm.clean_username`)
**Cross-group:** no

**What broke**

`clean_username` raises `"No student with that username."` only when the
username does not exist; a valid username that already is or isn't a member
produces a different downstream message (`ALREADY_A_MEMBER` or success).
An officer (the only audience who can reach this form) can therefore
enumerate which usernames exist in the system one guess at a time.

**Steps to reproduce / evidence**

```python
client.force_login(president)
client.post(reverse("club_add_member", args=[club.pk]), {"username": "definitely-not-a-user"})
# -> "No student with that username."
client.post(reverse("club_add_member", args=[club.pk]), {"username": "test-0001"})
# -> different message (success or "already a member"), confirming existence
```

**Expected behavior**

Low-severity by nature (usernames are not secret in most systems, and this
project's usernames are already a predictable `test-000N` scheme for the
only seeded accounts), but worth a specialist look if real student usernames
are ever seeded here.

**Actual behavior**

As shown — existence of a username is directly inferable from the form's
response.

**Notes**

Only reachable by an existing club officer (requires `can_manage_members`),
not by the general public, which limits the blast radius considerably.
Not blocking.

---

### BUG-6: Double-clicking "Leave club" shows a technically-true but confusing error on the second click

**Severity:** minor
**Category:** UX (error recovery)
**Location:** `resources/clubs.py:299-309` (`leave_club`), surfaced via
`resources/views.py:247-258` (`club_leave`)
**Cross-group:** no

**What broke**

A double-clicked "Leave club" button (two sequential, non-concurrent POSTs,
e.g. from a slow connection) succeeds on the first click and then raises
`NOT_A_MEMBER` ("You are not an active member of this club.") on the second,
which is surfaced as a `messages.error` on the redirect back to the club
page. The message is accurate but reads like something went wrong, when in
fact the user's original intent (leave the club) was already fully
satisfied by the first click.

**Steps to reproduce**

```python
client.force_login(student)
client.post(reverse("club_leave", args=[club.pk]))  # succeeds, status -> removed
resp = client.post(reverse("club_leave", args=[club.pk]))  # second click
# resp redirects with messages.error("You are not an active member of this club.")
```

**Expected behavior**

Per this project's UX conventions on error messages ("say what went wrong...
and what to do next"), a second "leave" on an already-left club would ideally
either no-op silently/idempotently with a neutral message, or the button
itself would be disabled/removed after the first success (it already is,
server-side rendering means a fresh page load after the first success
wouldn't show the button at all — this only affects a true double-submit
before the page reloads).

**Actual behavior**

A legitimate "you already did this" state is reported as an error.

**Notes**

Very low impact: the user's actual club membership state ends up correct
either way (`removed`), and the confusion is momentary. Fix when convenient.

---

## Confirmed working (checked, not just trusted)

- **Phase 6 join/leave/add/remove permission model is correctly enforced,**
  including cases not in the committed test suite: an officer of Club A with
  `can_manage_members` cannot add or remove members of unrelated Club B by
  POSTing to Club B's URLs directly (`user_has_club_permission` correctly
  scopes `_active_membership` to the specific club in the URL, not just "is
  this user an officer somewhere").
- **Pending clubs correctly reject join requests** (`NOT_ACCEPTING_MEMBERS`),
  confirmed via both the function and the `404` a pending club's detail page
  returns to anyone.
- **The president cannot leave or be removed via the Task 7 endpoints**
  (`PRESIDENT_MUST_TRANSFER` / `CANNOT_REMOVE_PRESIDENT`), confirmed
  including the case where a non-president officer is deliberately given
  `can_manage_members` and still cannot remove the president — this is
  correctly reserved for Task 8 (succession), unbuilt and out of scope.
- **The "president is the fallback approver" rule works correctly** when no
  one else holds `can_approve_members`/`can_manage_members`, and stops
  working the moment someone else is granted the flag (not re-verified
  deeply this round beyond the committed suite, which already covers it
  well).
- **Report form `target` validation is robust against hostile input.** A
  40-digit `target_id` (`"9" * 40`, far beyond even a 64-bit integer) run
  through `building:<huge>` produces a clean "Select a valid choice" form
  error, not an `OverflowError`/`DataError`/500 — because `ReportForm.target`
  is a `ChoiceField` built from the actual DB rows, so a value that was never
  a real choice is rejected before it ever reaches a query with that integer
  as a parameter. Also tried: a nonexistent-but-plausible ID, a SQL-injection-shaped
  `target_type` (`'; DROP TABLE resources_report; --`), an XSS-shaped
  `target_type` (`<script>alert(1)</script>`), a negative ID, and both
  parameters individually missing from the query string — all produced a
  clean `200` with a form re-render, never a crash, and the script-tag
  payload never appeared unescaped in the response.
- **The Report submission rate limiter is correctly wired through the new
  form**, confirmed at the exact 25-submission boundary (already in the
  committed suite, `test_report_form_surfaces_the_submission_cap`) — I did
  not find a path that bypasses it (e.g., no anonymous path exists; the view
  is `@login_required`).
- **ParkingFacility pins add zero extra queries to the map payload.**
  Created 30 `ParkingFacility` rows and captured the exact SQL for a `GET
  /map/`: 4 queries total (categories, buildings, resources, parking), flat
  regardless of parking facility count — no N+1.
- **`parkingAmenityFilterOn()`'s logic is correct on static analysis of
  `static/resources/map.js`** (no browser tool available in this
  environment, same limitation noted in the prior round's report): it
  returns `true` only when a selected category chip's `icon_key` is exactly
  `"parking-amenity"`, which `refreshPins()` and `renderResults()` both
  consult identically for parking pin visibility and parking search results
  — so parking pins correctly stay visible under that one specific chip
  (even combined with other chips, since it's an `Array.some`) and correctly
  hide under any other filter combination that doesn't include it. The
  seeded "Parking Amenity" category's `icon_key` is confirmed to be exactly
  `"parking-amenity"` in `resources/seed_demo_data.py`, so the string match
  is not fragile against the current seed data.
- **Migration `0007_rename_parking_category` is idempotent and correct in
  both scenarios it exists to handle.** Directly re-ran the migration's own
  `rename_or_merge_parking_category` function twice against (a) a DB with
  only the stale "Parking" category (clean rename path) and (b) a DB with
  both "Parking" and "Parking Amenity" already present, including a resource
  attached to the stale one (merge path, confirmed the resource's category
  is correctly reassigned to "Parking Amenity" before "Parking" is deleted).
  Both scenarios: first run performs the fix, second run is a correct silent
  no-op, no error, no duplicate, no data loss.
- **No regression anywhere else.** Full suite 67/67, `black`, `ruff`,
  `manage.py check`, `makemigrations --check --dry-run`, and
  `check_seed_drift` are all clean against the merged tree. `git status
  --porcelain` was clean before and after every adversarial pass (all probe
  files were deleted, none committed).
- **CSRF is enforced everywhere I checked** — no `csrf_exempt` anywhere in
  `resources/views.py` or `resources/clubs.py`, and every POST `<form>` in
  every template I read includes `{% csrf_token %}`.
- **No secrets in the repo.** `.env` (with the real local Postgres URL) is
  gitignored (`git check-ignore -v .env` confirms it); the only credential
  that reaches a client-visible surface by design is the demo password
  (BUG-3 above), which is a deliberate, documented tradeoff, not an
  accidental leak of a real secret.

---

## Acceptance criteria — pass/fail

**Phase 6, tasks 6–7 (Group D, join/leave/add/remove):**

| Criterion (plan text closest match; Phase 6 has no tasks-6–7-specific acceptance criteria of its own beyond the task descriptions) | Result |
|---|---|
| Officers may add members directly | **Pass** for the happy path; **fails ungracefully under a double-click/concurrent race (BUG-1)**. |
| Students may also request to join | **Pass** for the happy path; **same race risk as above (BUG-1)**; **no self-withdrawal exists (BUG-2)**. |
| Any member holding `can_approve_members` may approve a request | **Pass**, including the "president is fallback approver" rule and the negative case (rank-3 Officer without the flag cannot). |
| Members may leave voluntarily | **Pass** for the happy path; confusing (not incorrect) message on an immediate double-submit (BUG-6). |
| Officers holding `can_manage_members` may remove them | **Pass**, including correct cross-club isolation (an officer of one club cannot manage another's members) and correct refusal to remove a president. |

**Phase 5 Task 1 (login) and the Group D rate limiter, as they bear on this round's new entry points:**

| Criterion | Result |
|---|---|
| Student login works with the documented seeded credentials | **Pass** (already in the committed suite; re-verified). |
| Anonymous visitors cannot bypass the 25/7-day cap via club registration (prior round's BUG-1) | **Pass, re-verified under the new login flow.** |
| Every approved club has a rank-1 president (prior round's BUG-2) | **Pass, re-verified** — guaranteed by construction now that anonymous registration is impossible. |
| `next` redirect cannot be abused as an open redirect | **Pass**, confirmed with two payload shapes. |
| Demo credentials are not exposed inappropriately | **Fails this review's judgment call (BUG-3)** — technically "documented" per the task notes, but exposed unconditionally to any unauthenticated visitor, including in a production deploy. Flagged for the team to consciously accept or gate. |
| A 26th submission within 7 days is rejected with a clear message (now exercised via the Report form too) | **Pass**, confirmed at the exact boundary through `/reports/new/`. |

**Report form target handling:**

| Criterion (brief's explicit ask) | Result |
|---|---|
| A malicious or wrong-type `target_id` is handled gracefully | **Pass** — oversized, negative, SQL/XSS-shaped, and missing values all produce a clean form error, never a crash or query error. |

---

## What I could not test (and why)

- **Phase 6 Task 8 (ownership transfer/succession)** — not built (blocked on
  Group A's `Notification` model per `docs/pipeline/group-d/00-branch-plan.md`),
  correctly out of scope.
- **Live Render deployment** — tested against the local branch/DB only (real
  local Postgres), per the brief's preference; did not check the deployed
  URL. BUG-3's "anyone on the internet" framing is based on the plan's stated
  intent to deploy (Phase 3 Task 10), not on having observed the live site
  myself this round.
- **Browser/visual verification of the map's parking pins and `parkingAmenityFilterOn()` interaction** —
  no browser tool available in this environment (same limitation noted in
  the prior round's report). Verified via direct reading of `map.js`'s
  logic and the map payload's query behavior, not a rendered page. The logic
  is simple and self-contained enough that I'm confident in it, but it is
  genuinely unverified pixel-by-pixel.
- **Login brute-force exploitation beyond confirming the throttle's absence**
  (BUG-4) — did not attempt an actual high-volume guessing run; confirmed
  the structural absence of any throttling mechanism instead.
- **`/admin/`'s own login surface** — out of scope for this round's brief,
  which centers on `StudentLoginView`; Django's admin login shares the same
  no-throttle characteristic by default but was not separately exercised.

## What held up well

- The student login flow, its interaction with `register_club_view` and
  `submit_report` via `next`, and the open-redirect protection are all
  solid — this is the area the brief most wanted re-verified, and it holds.
- The Report form's input validation is the strongest piece of new code in
  this round: every adversarial `target_type`/`target_id` payload I tried
  (oversized, negative, SQL-shaped, XSS-shaped, missing) was rejected
  cleanly with no crash and no unescaped output.
- The core join/approve/leave/remove permission logic (officer flags, the
  president-fallback rule, cross-club isolation) is correct everywhere I
  could reach it from the HTTP layer, not just at the function layer the
  committed test suite already covers well.
- ParkingFacility map integration is clean: no extra queries, no data
  over-exposure, consistent icon-key-based filter logic between the pins and
  search results, and the underlying category-rename migration (`0007`) is
  genuinely idempotent under both scenarios it was written to handle.
- The three bugs this review was most asked to re-verify from the prior
  round (anonymous rate-limit bypass, anonymous president gap, same-name
  registration race) are all still correctly fixed under the new login flow,
  and the nav-link gap (prior BUG-4) is resolved too.
