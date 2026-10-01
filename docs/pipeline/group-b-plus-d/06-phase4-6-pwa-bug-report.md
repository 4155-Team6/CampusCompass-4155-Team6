# Tester report — Phase 4 Near Me, PWA, student-facing pages, club_pages, and the 82825e7 race/decline fix

- **Scope:** `main` at commit `82825e7` ("Fix club join/add-member race
  condition; wire up decline a request"), on top of the PR #39 merge
  (`5391cab`, `group-b/phase-6`: Phase 4 Near Me ranking, PWA, student pages,
  club pages, the `club_detail.html` redesign). Tested against the project's
  local Postgres via `.env`'s `DATABASE_URL`, per the brief's preference.
- **Acceptance-criteria source:** `docs/pipeline/shared/01-plan.md` Phase 4
  (Near Me, all tasks now Group B's per the 2026-09-29 owner decision
  recorded in `docs/pipeline/group-b/README.md`) and Phase 6 tasks 6–7
  (Group D, join/leave/add/remove, including the decline gap this round's
  commit closes). Build notes: `docs/pipeline/group-b/README.md`,
  `docs/pipeline/group-b/07-pwa-and-phase6-plan.md` §4.3 (D-1 decline
  contract), `docs/pipeline/group-b/08-integration-build-notes.md`.
- **Prior round's findings, re-verified:** `05-phase6-join-leave-and-login-bug-report.md`'s
  BUG-1 (concurrent join/add-member crashing with an unhandled
  `IntegrityError`) and BUG-2 (no way to decline/withdraw a pending request)
  are **confirmed fixed** — see "Re-verified from the prior round" below.
  BUG-3 (demo password shown in plaintext on the public login page) is
  **also now fixed** — not mentioned in this round's commit message, but
  landed somewhere in the PR #39 merge along with an explicit regression
  test (`resources/tests.py::test_login_page_never_shows_the_demo_usernames_or_password`).
  BUG-4 (no login throttle) and BUG-5 (username enumeration via
  `AddMemberForm`) are unchanged — still open, still minor, not re-litigated
  in depth here. BUG-6 (confusing-but-harmless double-leave message) is
  unchanged, not re-tested in depth, still minor.

## Verdict

**Go.** This round's two targeted fixes hold under direct adversarial
re-attack: the `request_to_join`/`add_member` race no longer crashes (two
real concurrent POSTs against the real Postgres connection now both return
`302`, where the prior round got `[302, 500]`), and the new decline/withdraw
flow is correctly permission-gated, cross-club-isolated, and idempotent
under a double-click. The large Phase 4/PWA/student-pages surface that
landed in the PR #39 merge — never adversarially tested before this round —
held up well: the Near Me ranking formula matches the plan's formula
exactly, the `/api/near-me/` endpoint rejects every malformed/out-of-range/
injection-shaped input I threw at it with a clean JSON error (never a crash,
never a raw stack trace), adds no N+1 queries, and ranks the full seeded
dataset in well under the plan's one-second budget. The PWA manifest and
service worker are well-formed, self-origin-scoped, and leak nothing. The
student-facing placeholder pages (Saved, Events, Notifications, the tip
form, the favourite star) are genuinely inert — no hidden `<form>`, no
silent write path — and `club_pages.py`'s read-only pages correctly refuse
non-GET/HEAD methods and correctly gate the transfer shell.

**Bug count: 0 critical, 0 major, 2 minor** (both newly found this round;
neither blocks the phase). Full regression suite is green (262/262), as are
`ruff`, `black`, `manage.py check`, `makemigrations --check --dry-run`, and
`check_seed_drift`. No regressions found anywhere else I checked.

---

## Environment and regression baseline

```
$ set -a; source .env; set +a   # real local Postgres
$ export SECRET_KEY=ci-only-not-a-real-secret DEBUG=True

$ ./venv/bin/python manage.py migrate
  No migrations to apply.

$ ./venv/bin/python manage.py check
System check identified no issues (0 silenced).

$ ./venv/bin/python manage.py makemigrations --check --dry-run
No changes detected

$ ./venv/bin/python -m pytest -q
262 passed, 193 warnings in ~11s

$ ./venv/bin/python -m ruff check .
All checks passed!
$ ./venv/bin/python -m black --check .
All done! 34 files would be left unchanged.

$ ./venv/bin/python manage.py seed_demo   # then:
$ ./venv/bin/python manage.py check_seed_drift
No drift found.
```

All adversarial probes were written as throwaway pytest files at
`resources/test_adversarial_scratch*.py`, run, and deleted after each pass.
`git status --porcelain` was clean before and after every pass, confirmed by
re-running it after the final deletion (and again just before writing this
report).

---

## Re-verified from the prior round

### Race condition (prior BUG-1): fixed, and the fix holds under direct re-attack

Re-ran the exact repro from the prior report — two real threads, synchronized
on a `threading.Barrier(2)`, POSTing against the real Django test client and
the real Postgres connection:

```
JOIN RACE STATUS CODES: [302, 302]        (was [302, 500])
ADD MEMBER RACE STATUS CODES: [302, 302]  (was [302, 500])
```

`ClubMembership.objects.filter(user=student, club=club).count()` is `1` in
both cases — no duplicate row, and no crash either. `resources/clubs.py`'s
`request_to_join` and `add_member` now wrap their `.create()` in a nested
`transaction.atomic()` + `except IntegrityError`, exactly mirroring
`register_club`'s existing pattern. I also raced `approve_join_request`
against `decline_join_request` on the same pending row (one thread approves,
then the other declines the now-already-moved row): the loser gets a clean
`ValidationError("That student does not have a pending join request.")`,
never a crash, and the membership correctly stays `active` (the decline does
not silently revert an approval).

### Decline / withdraw gap (prior BUG-2): fixed, correctly permission-gated and isolated

Re-tested the full new surface with the student's own pytest, all passing:

- **Student can withdraw their own pending request** via the (reused)
  `club_leave` POST — `leave_club` now matches `status__in=[REQUESTED, ACTIVE]`.
  Confirmed the membership moves to `removed` and the student can
  successfully `request_to_join` again afterward (not stuck as a one-way
  door).
- **Officer with `can_approve_members` can decline** via the new
  `club_decline_member` view/route — confirmed the membership moves to
  `removed`, and the declined student can re-request afterward.
- **Permission gate matches approve exactly.** A plain member (no
  `can_approve_members`/`can_manage_members`) who tries to call
  `decline_join_request` directly gets `CANNOT_APPROVE_MEMBERS`, and an
  outsider with no membership at all who POSTs directly to
  `/clubs/<id>/members/<user_id>/decline/` gets redirected with an error and
  the target row is **unchanged** (`status` stays `requested`) — confirmed
  via the HTTP layer, not just the function layer.
- **Cross-club isolation holds for decline, the same as it does for
  approve/add/remove.** The president of Club A POSTing to Club B's decline
  URL for a student pending on Club B leaves that row untouched
  (`requested`) — no IDOR.
- **Double-decline is a friendly redirect, not a crash.** Two sequential (not
  concurrent) POSTs to decline the same already-declined row both return
  `302`; the second hits `NO_PENDING_REQUEST`'s normal `ValidationError`
  path.

### Demo password exposure (prior BUG-3): fixed

`templates/registration/login.html` no longer references `demo_usernames` or
`demo_password` anywhere — confirmed by fetching `/accounts/login/` directly
and finding no trace of either the shared password or any `test-000N`
username in the rendered HTML, and by the dedicated regression test already
in the suite (`test_login_page_never_shows_the_demo_usernames_or_password`).

**Note, not filed as a bug:** `StudentLoginView.extra_context` in
`resources/views.py:126-129` still computes and sets
`"demo_password": TEST_ACCOUNT_PASSWORD` even though no template consumes it
anymore. It reaches nothing today — confirmed by reading the rendered page —
so there's no live exposure, but it's a landmine: anyone who later adds
`{{ demo_password }}` back to `login.html` (e.g. while iterating on the demo
UX) silently resurrects the prior bug with no test that would catch the
*addition* back (the existing test only checks the string isn't present,
which it correctly still passes either way *unless* someone re-adds it and
forgets to re-run tests). Suggested: delete the two dead `extra_context`
keys and the unused `TEST_ACCOUNT_PASSWORD` import in `views.py` now that
nothing renders them, so the next person has to deliberately re-wire it
rather than just edit the template.

### Still open from the prior round, unchanged, not re-tested in depth

- **BUG-4 (minor):** No throttle on `/accounts/login/` — `grep -rn
  "ratelimit\|axes\|throttle"` across `campus_compass/settings.py` and
  `resources/views.py` still returns nothing. Lower-stakes now that BUG-3 is
  fixed (the demo accounts' password is no longer handed out on the page
  itself), but `/admin/` still shares the same gap. Flagging for a
  specialist look, not blocking.
- **BUG-5 (minor):** `AddMemberForm.clean_username` (`resources/forms.py:47-53`)
  still raises a distinct "No student with that username." only on a
  nonexistent username, letting any club officer enumerate real usernames
  one guess at a time. Unchanged, only reachable by an existing officer, not
  blocking.
- **BUG-6 (minor):** Double-clicking "Leave club" still shows a technically
  accurate but confusing error on the second click. Unchanged, cosmetic.

---

## New findings this round

### BUG-7: "Recent reports" section on the resource detail page always says "No tips yet." — wrong noun, and will stay wrong once reports (not tips) actually populate it

**Severity:** minor
**Category:** UX (match to the real world / consistency)
**Location:** `resources/templates/resources/resource_detail.html:52-53`
**Cross-group:** no

**What broke**

The resource detail page has two separate, intentionally-distinct Phase 5
shells on the same page: a disabled **tip** form ("Leave a tip" / "How busy
is it right now?") and a **"Recent reports"** heading underneath it. Per
`docs/pipeline/group-b/README.md` ("Resource pages also show a disabled tip
form and an empty 'Recent reports' (no author, ever)"), "Recent reports" is
meant to eventually surface Group D's `Report` rows (the "Report a problem"
flow), not tips — tips and reports are two different models with two
different purposes in this plan (tips are anonymous availability signals;
reports are "something here is wrong, please fix it"). But the placeholder
copy under the "Recent reports" heading reads "No tips yet.", conflating the
two:

```html
<h2>Recent reports</h2>
<p class="cc-muted">No tips yet.</p>
```

**Steps to reproduce**

1. `GET /resources/<id>/` for any resource (signed in or not — the page is
   public).
2. Read the "Recent reports" section.

**Expected behavior**

Per this project's own UX convention ("use the words the user uses, not the
words the schema uses" / "the same concept is named the same way
everywhere"), the empty-state copy under a heading about reports should talk
about reports, not tips — e.g. "No reports yet." A student reading this today
has no way to know whether the section is about the tip they just saw a
disabled form for, or something else entirely.

**Actual behavior**

As shown — the heading says "reports," the body says "tips."

**Notes**

Low impact today since the whole section is an inert Phase 5 shell with no
real data either way, but worth fixing before the real `Report` list lands
here (Group D's `Report` model is already built; only the wiring into this
page is pending), since the mismatch would otherwise ship into the real
feature unnoticed. One-line template fix.

---

### BUG-8: `near_me`'s "Unknown building." 404 is indistinguishable from "that id was never a valid integer" — a minor diagnostic-clarity gap, not a functional one

**Severity:** minor
**Category:** edge case / UX (error recovery)
**Location:** `resources/views.py:150-154` (`near_me`)
**Cross-group:** no

**What broke**

`near_me` returns the identical `404 {"error": "Unknown building."}` for
three different inputs: a `building` id that is a syntactically valid
integer but doesn't exist (`?building=999999`), a `building` value that
isn't an integer at all (`?building=abc`, `?building=1;%20DROP%20TABLE...`,
`?building=🏢`), and a negative or absurdly large integer
(`?building=-1`, `?building=99999999999999999999`). None of these crash or
leak anything — confirmed no stack trace, no SQL error, no 500 for any of
them, including a SQL-injection-shaped payload and a 20-digit out-of-range
integer (Python's arbitrary-precision `int()` parses it fine; Postgres's
`bigint` column simply has no matching row) — but a syntactically malformed
id is reported identically to a syntactically valid one that's merely
missing, which makes the error message slightly misleading (a client sending
garbage gets told the building doesn't "exist" rather than that its request
was malformed).

**Steps to reproduce**

```
GET /api/near-me/?building=abc                          -> 404 {"error": "Unknown building."}
GET /api/near-me/?building=999999                       -> 404 {"error": "Unknown building."}
GET /api/near-me/?building=1;%20DROP%20TABLE%20x;--      -> 404 {"error": "Unknown building."}
GET /api/near-me/?building=99999999999999999999          -> 404 {"error": "Unknown building."}
```

**Expected behavior**

Not a hard requirement anywhere in the plan, and genuinely low-stakes since
`map.js` only ever sends a real building id it got from the same payload — a
client would have to be hand-crafting requests to hit this path at all. Worth
a one-line fix only if someone later builds a different Near Me client
against this endpoint and needs to distinguish "retry with a real id" from
"that id is garbage."

**Actual behavior**

As shown. No crash, no data leak — this is a message-clarity nit, not a
correctness defect.

**Notes**

Filed mainly so the distinction is on record; given the only client is
`map.js`, which never sends a malformed id, I'd call this safe to leave as
is unless a second client shows up.

---

## Confirmed working (checked, not just trusted)

**Phase 4 — Near Me ranking**
- **Ranking formula matches the plan exactly**, field for field:
  `score = (4 − tier) × 10 − walk_minutes × 1.5 + availability_bonus − closed_penalty`,
  with `AVAILABILITY_BONUS = {empty: +5, moderate: 0, full: -8}` and a
  `CLOSED_PENALTY` applied only when both `typical_open_time` and
  `typical_close_time` are set (`resources/ranking.py`). Weights live in one
  constants block as the plan requires.
- **Multi-category resources rank on their best (lowest) tier**
  (`best_tier`), and **buildings never appear in results** — `rank_resources`
  only ever iterates `Resource` rows; confirmed via `resourcesById` lookups
  in `map.js` and via direct inspection of `rank_resources`'s queryset.
- **`/api/near-me/` is robust against hostile and malformed input.** Threw:
  missing params, lat-only, non-numeric lat, out-of-range lat (`999`),
  `NaN`, `Infinity`, a SQL-injection-shaped `building` value, a 20-digit
  `building` value, a negative `building` value, an emoji `building` value,
  a non-numeric `category`, an XSS-shaped `category`
  (`<script>alert(1)</script>`), a 300-digit `category` value, 5000 repeated
  `category` params (triggers Django's own `TooManyFieldsSent` protection,
  which the framework itself converts to a clean `400`, not a crash),
  whitespace-only lat/lng, and duplicate `lat` params (Django's QueryDict
  last-value-wins semantics apply, as expected) — every single case
  produced a clean JSON error (`400` or `404`) or a correct result, never an
  unhandled exception or a raw traceback.
- **No N+1 queries.** `GET /api/near-me/?lat=...&lng=...` against 30
  synthetic resources: **2 queries total**, flat. Against the real seeded
  dataset (57 resources): completed in **~0.07s**, well under the plan's
  one-second budget for the full dataset.
- **`NEAR_ME_LIMIT` (20) correctly truncates** a 30-resource result set to 20,
  best-first.
- **`is_closed`'s edge cases are correctly handled** (verified by reading
  `ranking.py` and the already-strong committed coverage in `tests.py`):
  overnight hours (close < open), equal open/close meaning open around the
  clock, and a resource with only one of the two times set never counted as
  closed.
- **`near_me` is read-only** — `@require_safe` returns `405` for POST via
  the Django test client, and a real CSRF-protected `POST` via `curl`
  against a live `runserver` is stopped even earlier, at `403`, by
  `CsrfViewMiddleware` (expected layering, not a bug).
- **`rank_resources` is fast and correct against real seeded Postgres data**:
  57 resources ranked in 3 queries, ~0.07s.

**PWA (Phase 3 task 9)**
- **Manifest is well-formed** `application/manifest+json`, references three
  icons that all resolve `200` (`icon-192.png`, `icon-512.png`,
  `icon-maskable-512.png`), `start_url`/`scope`/`id` all point at `/map/` or
  `/` as documented, and leaks nothing (no internal paths, no secrets, no
  debug info).
- **`/sw.js` is served from the site root** (not under `/static/`, so its
  scope covers the whole site), correct `Content-Type`, and
  `Cache-Control: no-cache` is actually present on the response.
- **The service worker is correctly self-origin-scoped and GET/navigate-only**
  (`if (request.mode !== "navigate" || request.method !== "GET") return;` /
  the origin check) — it never intercepts the Near Me API, POSTs, static
  files, or admin, matching its own documentation.
- **The offline-page HTML the worker builds is escaped against its own input**
  — `offlineResponse`'s `href` escapes `"`, `<`, and `>` from
  `request.url` before string-concatenating it into an `href=""` attribute;
  combined with the same-origin guard above, this isn't attacker-reachable
  with a foreign URL anyway, but the escaping is there and correct.
- **`make_pwa_icons` is deterministic** (same design docstring claim,
  consistent with the already-committed `test_make_pwa_icons_draws_the_same_bytes_every_run`)
  and the five generated files are committed and resolve correctly.
- **POST to `/manifest.webmanifest` and `/sw.js` is rejected** — `403` via a
  real browser-shaped request (CSRF middleware acts first), `405` via the
  Django test client (CSRF checks disabled there, so `@require_safe` is what
  answers) — both are "rejected," just by different layers depending on
  which gate sees the request first. Not a bug, just worth recording why the
  status code differs between the two test methods.

**Student-facing pages**
- **Every Phase 5 placeholder is genuinely inert**, not just visually
  disabled: `_star_shell.html` has no `<form>` at all around its disabled
  button; the tip form's radio inputs, textarea, and submit button are all
  `disabled` with no `<form>` wrapper either, so nothing can be submitted by
  any means (not even by stripping the `disabled` attribute client-side,
  since there's no server endpoint behind it to receive a POST); `saved.html`,
  `events.html`, and `notifications.html` render static copy only.
  `student_forms.py` is confirmed empty (a docstring only).
- **No IDOR on the profile page or anywhere else in `student_views.py`.**
  `profile` only ever queries `ClubMembership.objects.filter(user=user, ...)`
  scoped to `request.user`; `building_detail`/`resource_detail` are public
  reads with no per-user state to leak.
- **`_succession_banner.html` does not error when its context flags are
  absent** — confirmed by loading `/clubs/<id>/` for an approved club with no
  `awaiting_president_confirmation`/`is_nominee` in the view's context: the
  `{% if %}` simply evaluates the missing variable as falsy (standard Django
  template behavior) and the banner renders nothing. No `TemplateSyntaxError`,
  no crash.
- **`club_pages.py`'s read-only pages correctly refuse non-GET/HEAD**
  (`@require_safe` on `club_list`, `club_members`, `club_transfer`,
  `club_leave_confirm`), and `club_transfer` is confirmed display-only — no
  POST handler exists anywhere behind it, so there is no way to actually
  transfer presidency through it (correctly out of scope, Group D's future
  D-2 task; not filed as a bug per the brief's explicit instruction).
- **`club_transfer`'s candidate list correctly excludes the viewer and any
  rank-1 member**, and is gated on `_transfer_shell_allowed` (`403` via
  `PermissionDenied` for anyone who isn't the club's active rank-1 member).

**Regression**
- Full suite: **262/262 passed**, `ruff`, `black`, `manage.py check`,
  `makemigrations --check --dry-run`, and `check_seed_drift` all clean
  against the merged tree, both before and after every adversarial pass.
- `git status --porcelain` clean before and after every pass — all scratch
  test files and the one local `runserver` instance I started for manual
  manifest/sw.js/login-page checks were deleted/killed before finishing.
- Phase 6 tasks 6–7's permission model (officer flags, president-fallback,
  cross-club isolation) re-spot-checked for the new decline path and found
  to match the existing approve/add/remove behavior exactly — no new gaps
  introduced by this round's change.

---

## Acceptance criteria — pass/fail

**Phase 4 — Near Me ranking (plan `01-plan.md` §Phase 4, all tasks now
Group B's per the 2026-09-29 owner decision):**

| Criterion | Result |
|---|---|
| With location granted, Near Me returns a ranked list and each entry displays its score inputs (tier, distance, availability) when expanded | **Pass** — `nearMeItem` renders Priority/Distance/Availability in a `<dl>` inside a `<details>`; the raw score itself is deliberately never shown (design reference decision, documented in `map.js`'s own comment), which the plan's wording ("displays its score inputs") is consistent with. |
| A tier-2 resource one minute away ranks above a tier-1 resource nine minutes away | **Pass** — formula-verified: tier-2/1min = 18.5, tier-1/9min = 16.5. |
| A tier-1 and a tier-2 resource at equal distance rank tier-1 first | **Pass** — formula-verified, and already covered by the committed suite (`test_ranking_score_matches_the_design_reference_worked_example`). |
| With location denied, the building selector appears and produces a ranked list | **Pass** — confirmed via `map.js`'s `PERMISSION_DENIED` branch and `nearMeFromBuilding`; also confirmed server-side (`?building=<id>` produces a correct ranked list). |
| No building ever appears in Near Me results | **Pass** — `rank_resources` only ever queries `Resource`. |
| Ranking over the full seeded dataset returns in under one second | **Pass** — ~0.07s for 57 resources, 3 queries, measured directly against real Postgres. |

**Phase 6 tasks 6–7, the decline/withdraw gap this round's commit closes:**

| Criterion (plan text closest match, since the plan's Phase 6 doesn't name "decline" explicitly — this round implements Group D's own documented contract for it, per `07-pwa-and-phase6-plan.md` §4.3 D-1) | Result |
|---|---|
| Officers may add members directly; students may also request to join | **Pass**, and now **race-safe** (prior BUG-1 fixed, re-verified by direct concurrent re-attack). |
| Any member holding `can_approve_members` may approve a request | **Pass** (unchanged from the prior round). |
| A request nobody wants can be cleared (prior BUG-2) | **Pass** — both self-withdrawal (student, via `club_leave`) and officer-side decline (via the new `club_decline_member`) work, are permission-gated identically to approve, and are cross-club-isolated. |

**Prior round's Phase 5/login criteria, re-verified:**

| Criterion | Result |
|---|---|
| Demo credentials are not exposed inappropriately (prior BUG-3) | **Now passes** — fixed since the prior round; confirmed by direct page fetch and the existing regression test. |

---

## What I could not test (and why)

- **Phase 6 Task 8 (ownership transfer/succession)** — still not built
  (blocked on Group A's `Notification` model); `club_transfer` and
  `_succession_banner.html` are confirmed-correct *shells*, consistent with
  the brief's explicit instruction not to file "transfer doesn't work" as a
  bug.
- **Live Render deployment** — tested against the local branch/DB only.
- **Browser/visual, pixel-level verification of the Near Me control, the
  manifest's installability, or the service worker's actual offline
  behavior in a real browser** — no dedicated browser-automation tool was
  available in this session (despite the brief noting one might be; none was
  present among my available tools this round). Verified via direct reading
  of `map.js`'s logic, `curl` against a locally running `runserver` for the
  manifest/`sw.js`/login-page HTTP responses, and the Django test client for
  every server-side behavior. The client-side JS is simple, defensively
  written (guards against `null` children, stale async responses via a
  request-token counter, missing `navigator.geolocation`), and I'm
  reasonably confident in it, but it is genuinely unverified pixel-by-pixel
  or in an actual installed-PWA context.
- **Actual install-to-home-screen flow and offline page rendering on a real
  device** — same browser-tool limitation; verified the manifest and
  service worker *responses* are correct and well-formed, not the resulting
  on-device experience.
- **Group A's `Favorite`/`Tip`/`Notification` integration** — correctly out
  of scope; confirmed the shells that will eventually wire into them are
  inert today (see BUG-7 for the one copy mismatch I did find in that area).

## What held up well

- Both of this round's targeted fixes (the race condition, the
  decline/withdraw gap) hold under direct, repeated, concurrent re-attack —
  not just a single happy-path click-through.
- The Near Me ranking endpoint is the strongest piece of new surface this
  round: the formula is implemented exactly as specified, every adversarial
  input I could construct (malformed, out-of-range, SQL-shaped, XSS-shaped,
  oversized, emoji, a 5000-parameter DoS-shaped request) produced a clean
  error or a correct result, never a crash, and performance is well within
  budget against real data.
- The PWA surface (manifest, service worker, icon generation) is simple,
  correctly scoped, and leaks nothing.
- Every Phase 5 "coming soon" shell across the student-facing pages is
  genuinely inert — I found no path where a disabled-looking control
  actually accepts a submission.
- Permission logic for the new decline endpoint was built to the same
  standard as the existing approve/add/remove logic (same gate, same
  cross-club isolation), rather than as a one-off special case.
