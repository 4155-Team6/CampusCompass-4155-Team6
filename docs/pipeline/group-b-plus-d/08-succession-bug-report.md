# Phase 6 Task 8 (club succession) — adversarial test report

**Scope:** everything new on `main` since commit `82825e7` (last tested in
`07-phase5-models-and-club-seed-bug-report.md`), focused on PR #40
(`group-d/phase6-succession`, merge commit `9358c61`): `resources/clubs.py`'s
`transfer_presidency` / `accept_nomination` / `pass_nomination` /
`force_transfer_presidency`, the new `Club.awaiting_president_confirmation` /
`nominated_president` fields and migration `0009_club_succession`, the new
`resources/notifications.py`, the ~60 new lines in `resources/views.py`, and
the reworked `_succession_banner.html` / `club_transfer.html` /
`club_detail.html`. A lighter regression pass covered everything listed in
section 3 of the brief.

Tested at commit `9358c61` on `main`, against real Postgres (a disposable
`campus_compass_race_test` database for the destructive/concurrency probes,
dropped afterward; the shared dev DB and `.env`'s `campus_compass` DB were
left untouched except for the normal pytest-django ephemeral test DB, which
tears itself down).

## Verdict

**Not ready to ship as-is — one critical defect and four major defects.**
The three literal, single-request happy-path acceptance-criteria bullets for
Task 8 (voluntary transfer demotes the outgoing president; a departing
president's role is removed entirely; a site admin can force-transfer) all
pass under normal sequential use, confirmed with real HTTP requests, the
Django admin, and the real seeded Charlotte Robotics Club data, not just
synthetic fixtures. But the feature does not hold its own core invariant —
"a club has at most one president" — under any concurrency, and the
automatic-nomination chain (the plan's third bullet, "the next-ranked member
receives a notification") has no self-service recovery path once a
nomination goes stale, which is a chain the plan itself anticipates needing
one ("when no ranked member remains, a site admin force-transfers") but this
specific stale-nomination case never reaches that fallback path. Both are
exactly the kind of thing this task's brief asked to probe, and both
reproduce consistently.

**Counts:** 1 critical, 4 major, 1 minor — all newly found this round. Four
older, previously-filed minors remain open and unchanged (carried forward
below); none are new regressions.

---

## New findings

### BUG-12: Two concurrent presidency changes on the same club can both succeed, leaving two simultaneously-active rank-1 "presidents" — the exact race-condition bug class already fixed twice before, reintroduced in the new succession code

**Severity:** critical
**Category:** edge case / failure state (concurrency), regression-adjacent (same bug class as two prior fixes)
**Location:** `resources/clubs.py:433-444` (`transfer_presidency`), and by the same code pattern `accept_nomination` (447-456), `pass_nomination` (459-471), `force_transfer_presidency` (474-494)
**Cross-group:** no

**What broke**

`transfer_presidency` (and its siblings) do a classic check-then-write with
no `transaction.atomic()` wrapper and no row locking
(`select_for_update()`): read the acting president's membership, read the
target's membership, then issue two independent `.save()` calls. Nothing in
the database schema prevents two `ClubMembership` rows for the same club
both holding the rank-1 `ClubRole` simultaneously (`ClubMembership`'s only
uniqueness constraint is `(user, club)`; there is no constraint on
`(club, role)`). Two overlapping requests (e.g. a double-clicked "Transfer
presidency" button submitted against two different targets within the same
tab-session race window, or two officers independently triggering a
transfer) can both read the president as still rank-1 before either write
lands, and both go on to promote their own target to rank 1.

This is precisely the bug class the brief flagged as already fixed twice in
`request_to_join`/`add_member` (both of which *do* use the
try/atomic-savepoint/`IntegrityError` pattern specifically to close this
kind of race) — the succession code does not reuse that pattern anywhere.

**Steps to reproduce**

1. Seed a club with an active president and two other active, non-president
   members (A and B). Minimal repro used directly against `resources.clubs`:
   ```python
   club = register_club(user=president, name="Race Club")
   approve_club(club, approved_by=admin)
   add_member(actor=president, club=club, user=user_a, role=club.roles.get(rank=2))
   add_member(actor=president, club=club, user=user_b, role=club.roles.get(rank=3))
   ```
2. From two threads (two separate DB connections, started at the same time
   via a `threading.Barrier`), call:
   - Thread 1: `transfer_presidency(actor=president, club=club, user=user_a)`
   - Thread 2: `transfer_presidency(actor=president, club=club, user=user_b)`
3. After both threads finish, query
   `ClubMembership.objects.filter(club=club, role__rank=1, status="active")`.

**Expected behavior**

Per the plan's Phase 6 Task 8 spec, a club has exactly one president at a
time. One of the two transfers should succeed and the other should fail
cleanly (e.g. "Someone already transferred the presidency, try again" or
similar), the same way `request_to_join`'s losing request is now reported as
"already a member" instead of crashing.

**Actual behavior**

Both transfers succeeded with no error raised on either thread. Final state:
```
errors: []
rank1 active members after concurrent transfer: ['race_a', 'race_b']
count of rank-1 active members: 2
```
Two users are now both active rank-1 presidents of the same club — both
would pass `user_can_post_events`, both would show the "Transfer presidency"
link, both would be able to independently transfer again, approve/remove
members, etc. This is corrupted governance state with no error ever
surfaced to either actor.

**Notes**

Same root cause also affects the inverse failure mode: if the process
crashes or the DB connection drops between `_assign_rank(actor_membership,
5)` and `_assign_rank(incoming, 1)` inside a single `transfer_presidency`
call (no partial-failure wrapping), the club is left with **zero** active
presidents, silently. Suggested fix: wrap the whole read-modify-write in
`transaction.atomic()` and take `select_for_update()` on the club's current
rank-1 `ClubMembership` row (or on the `Club` row itself) before the
check, mirroring the savepoint/`IntegrityError` pattern already established
in `request_to_join`/`add_member` for the equivalent membership-table race.

---

### BUG-13: A nominee who already left (or was removed from) the club can still "pass on" the presidency nomination to anyone — no active-membership check on the acting nominee

**Severity:** major
**Category:** security (authorization gap)
**Location:** `resources/clubs.py:459-471` (`pass_nomination`)
**Cross-group:** no

**What broke**

`pass_nomination` checks `club.awaiting_president_confirmation` and
`club.nominated_president_id == user.id`, and calls `_require_active_member`
on `to_user` (the new target) — but never calls `_require_active_member` on
`user` (the acting nominee) themselves. If a nominee's own `ClubMembership`
is later set to `removed` — by voluntarily leaving, by an officer
`remove_member`-ing them, or simply by their stale FK pointer surviving
after their row changes — `club.nominated_president_id` still points at
their user id, and they can still call `pass_nomination` successfully,
redirecting the presidency to anyone of their choosing, despite no longer
being a club member at all.

**Steps to reproduce** (direct function calls, reproducible via the real
`/clubs/<id>/nomination/pass/` HTTP endpoint the same way since the view has
no additional check beyond calling `pass_nomination`)

1. Club with president, vice (rank 2), officer (rank 3), all active.
2. `leave_club(user=president, club=club)` — vice is auto-nominated
   (`club.nominated_president_id == vice.id`, confirmed).
3. `leave_club(user=vice, club=club)` — the nominee now quits outright
   instead of accepting or passing. `club.nominated_president_id` is
   unchanged (still `vice.id`); `vice`'s own membership is now
   `status="removed", role=None`.
4. `pass_nomination(user=vice, club=club, to_user=officer)`.

**Expected behavior**

A user with no active membership on the club should not be able to take any
succession action on it — `pass_nomination` should raise the same
`NOT_THE_NOMINEE` (or a dedicated "you're no longer a member" error) it
raises for someone who was never nominated.

**Actual behavior**
```
pass_nomination SUCCEEDED even though vice already left the club!
new nominee: 4 (officer id = 4)
```
No exception raised; the ex-member successfully redirected the nomination.

**Notes**

By inspection, `remove_member` has the identical gap (an officer forcibly
removing the stale nominee does not clear `nominated_president`, and the
removed user could still call `pass_nomination` the same way) — not
separately re-verified end to end, but the code path is the same. Suggested
fix: have `pass_nomination` call `_require_active_member(club, user)` before
anything else, and have `leave_club`/`remove_member` clear
`nominated_president`/`awaiting_president_confirmation` (or trigger a fresh
`_begin_succession`) whenever the departing user *is* the current nominee.
That second part is also BUG-14 below — they should probably be fixed
together.

---

### BUG-14: A pending nomination that the nominee never responds to gets stuck forever — no automatic fallback to the next-ranked member, and (absent BUG-13) no in-app way for anyone to unstick it

**Severity:** major
**Category:** failure state
**Location:** `resources/clubs.py` — `leave_club` (339-361), `remove_member` (364-378), `accept_nomination`/`pass_nomination` (447-471); `Club.nominated_president` (`models.py:359-365`, `on_delete=SET_NULL`)
**Cross-group:** no

**What broke**

Nothing re-triggers `_begin_succession` or otherwise advances the chain when
the *current nominee* stops being eligible before they accept or pass:

- **Nominee voluntarily leaves the club:** confirmed —
  `awaiting_president_confirmation` stays `True` and `nominated_president_id`
  keeps pointing at the user who just left.
- **Nominee's account is deleted outright:** confirmed — the FK's
  `on_delete=SET_NULL` fires, so `nominated_president_id` becomes `None`,
  but `awaiting_president_confirmation` stays `True` with no nominee at all
  and no new nomination is started.
- **Nominee is forcibly removed by an officer (`remove_member`):** same gap
  by inspection — `remove_member` only guards against removing the rank-1
  president; it has no special handling for removing the current nominee.

In every one of these cases, the club is permanently stuck showing "Awaiting
a new president" with nobody who can resolve it in-app — not the remaining
members (none of them is nominated or can self-promote), and not even the
"ghost" ex-nominee (correctly, in isolation — their only in-app route is the
BUG-13 bypass). The only resolution is a site admin noticing the club in the
Django admin's `awaiting_president_confirmation` filter and force-transferring
it manually. The plan's own worked case for "nobody is left to ask" (test
`test_leave_with_no_ranked_member_left_awaits_admin`) assumes site-admin
force-transfer is the correct fallback *when there was never anyone to
nominate* — but this is a different, unhandled case: there *was* a valid
next-ranked member nominated, and the system simply has no path to move on
to the member after them once that nomination goes stale.

**Steps to reproduce** (nominee-leaves variant)

1. Club with president, vice (rank 2), officer (rank 3).
2. `leave_club(user=president, club=club)` → `nominated_president_id ==
   vice.id`, `awaiting_president_confirmation == True`.
3. `vice.delete()` (or `leave_club(user=vice, club=club)`, or have officer
   `remove_member(actor=<someone with can_manage_members>, club=club,
   user=vice)`).
4. Observe `club.awaiting_president_confirmation` and
   `club.nominated_president_id`.

**Expected behavior**

When the current nominee becomes ineligible before responding, the club
should fall through to the next-ranked remaining active member (the same
selection `_begin_succession` already does), the same way the plan's
automatic-nomination chain is described as working in the first place — or,
at minimum, the officer who still holds `can_manage_members` should see an
affordance to re-trigger it rather than the club silently sitting in limbo
indefinitely.

**Actual behavior**
```
after nominee leaves -> awaiting: True nominee id still: 3
...
after nominee account deleted -> awaiting: True nominee: None
```

**Notes**

Fix suggestion: in `leave_club` and `remove_member`, check whether the
departing/removed user is the club's current `nominated_president` and, if
so, call `_begin_succession(club, excluding=<everyone already tried, or at
minimum the departing user>)` again instead of leaving the stale pointer in
place. Should be paired with the fix for BUG-13.

---

### BUG-15: `notify()` now writes real `Notification` rows for succession, but the notification bell and `/notifications/` page still never read them — a nominee has no way to discover a nomination except by happening to open that exact club's page

**Severity:** major
**Category:** UX (status visibility), cross-group
**Location:** `resources/notifications.py` (new); `resources/student_views.py:123-131` (`notifications_placeholder`); `resources/templates/resources/notifications.html`; `templates/base.html:40` (the bell link, no unread indicator)
**Cross-group:** yes — Group B owns `notifications.html`/the bell UI; Group D owns `notify()`/succession

**What broke**

`resources/student_views.py`'s module docstring still reads: *"the `Tip`,
`Favorite` and `Notification` models exist, but Group A hasn't built
`create_tip`, `favorites_for` or `notify` yet, so ... the notifications page
stay[s] disabled or empty placeholder[s]."* That is no longer true — `notify()`
exists (`resources/notifications.py`) and is called for real, in production
code, every time a president departs or passes on a nomination (confirmed:
`Notification.objects.get(user=vice)` returns a real row after
`leave_club(user=president, ...)`). But `notifications_placeholder` still
unconditionally renders a static "Coming soon... Nothing here yet." template
that never queries `Notification`, and the bell icon in `templates/base.html`
has no unread-count badge or any other indicator. A student who is nominated
president has exactly one way to find out: open that specific club's detail
page and see the banner there. If they don't think to do that, the
notification is invisible — defeating the plan's "the next-ranked member
receives a notification" criterion in every practical sense, even though the
literal `Notification` row is correctly created.

**Steps to reproduce**

1. As a club president, leave the club (`POST /clubs/<id>/leave/`).
2. As the newly-nominated member, sign in and look at the bell / visit
   `/notifications/` without first visiting the club's own page.

**Expected behavior**

The bell and/or `/notifications/` surface the real nomination notification —
or, at minimum, some indicator (unread count, "new" badge) tells the
nominee something happened, per this project's own stated convention that
"every async action shows that it is working" / "nothing leaves the user
guessing whether something worked."

**Actual behavior**

`/notifications/` content is the unconditional static placeholder
("Coming soon: club and event updates will show up here... Nothing here
yet.") regardless of how many real `Notification` rows exist for that user.
The bell is a plain icon with no badge.

**Notes**

This isn't a regression introduced by this PR (the placeholder predates
succession), but succession is the first feature to actually give the
placeholder real data to display, which is exactly the trigger condition
the brief asked to check for. Routing: the fix is Group B's page/bell
template plus a small read-only query against `Notification`, now that
Group D's `notify()` exists to depend on.

---

### BUG-16: The "Leave club?" confirm page gives an outgoing president no warning that leaving immediately strips their role and starts succession for someone else — copy (and a stale code comment) still read as if presidents can't leave

**Severity:** major
**Category:** UX (user control / error prevention)
**Location:** `resources/templates/resources/club_leave.html`
**Cross-group:** no (Group B's template, but exercises Group D's `leave_club` consequence)

**What broke**

`club_leave.html`'s own comment says: *"a president can't leave yet, and D's
message says so on the club page"* — stale documentation from before
succession existed; a president absolutely can leave now, and doing so has
a materially different, one-way consequence than leaving as any other
member (their role is wiped entirely, not demoted; someone else is
immediately nominated; the club is publicly flagged "awaiting a new
president"). The page's actual visible copy doesn't distinguish this case
at all — it shows the same generic subtitle for every member regardless of
rank:

```html
<p class="cc-sub">You're {% if membership.role %}{{ membership.role.title }}{% else %}a member{% endif %}. You can ask to join again later.</p>
```

"You can ask to join again later" is actively misleading for a departing
president: rejoining later means re-requesting as a brand-new member with no
role, not resuming the presidency — the presidency is already gone to
whoever gets nominated/transferred to by then.

**Steps to reproduce**

1. Sign in as a club's active rank-1 president (e.g. `test-0001` on
   Charlotte Robotics Club against seeded demo data).
2. Click "Leave club" → `GET /clubs/<id>/leave/confirm/`.
3. Read the confirmation copy before clicking the final "Leave club" button.

**Expected behavior**

Per this project's own convention ("destructive or hard-to-reverse actions
get a confirmation ... that states the real consequence"), a president
hitting this specific confirm page should be told, in plain language, that
leaving removes their presidency immediately and hands it to the next
member in line (or flags the club as needing a new president), not shown
the same boilerplate as a plain member leaving.

**Actual behavior**

Generic copy, no mention of succession, no mention that their role is lost
rather than preserved.

**Notes**

Low-effort fix: branch the subtitle on `membership.role.rank == 1` the same
way `club_detail.html` already branches the "Transfer presidency" link on
that exact condition, and point the president at "Transfer presidency"
first ("Want someone specific to take over? Transfer presidency instead.")
before they confirm the destructive default of leaving via automatic
succession. Also fix the stale comment while in the file.

---

### BUG-17: Force-transfer is reachable only through the raw Django admin Club form — an unfiltered dropdown of every user in the system, with nothing surfacing "this club needs attention" beyond a list-filter column an admin has to think to check

**Severity:** minor
**Category:** UX (status visibility / help and affordance)
**Location:** `resources/admin.py` (`ClubAdmin`), `resources/forms.py` (`ClubAdminForm.force_transfer_to`)
**Cross-group:** no

**What broke**

Verified the admin force-transfer path works correctly end-to-end via a real
HTTP POST through `/admin/resources/club/<id>/change/` (not just by calling
`force_transfer_presidency()` directly) — this satisfies the literal
acceptance criterion. But the only UI for it is a plain `<select>` of every
`User` in the system ordered by username, with no search/autocomplete, no
indication of who is currently an active member of the club vs. a total
stranger, and the admin has to already know to open that specific club's
change form. The `ClubAdmin.list_display`/`list_filter` do include
`awaiting_president_confirmation`, so an admin who thinks to filter for it
will find stuck clubs — but nothing pushes that information to them (no
admin-side notification, no dashboard count).

**Steps to reproduce**

1. Sign in to `/admin/` as a staff user.
2. Open any club's change form, scroll to "Force transfer to."

**Expected behavior**

Not a hard requirement of the plan ("a site admin can force-transfer" is
satisfied as-is), but per this project's own UX conventions, a raw
unfiltered user picker inside the general-purpose admin model form is a weak
affordance for an action with real governance consequences.

**Actual behavior**

Works, but is easy to miss and easy to fat-finger (picking the wrong user
from an alphabetical list of the entire user base, with no confirmation
step beyond the normal admin "Save").

**Notes**

Rated minor because the acceptance criterion only requires the capability to
exist and be exercised by a site admin, which it is. Would recommend (not
blocking) filtering the dropdown to the club's own active members by
default and adding a confirmation step, consistent with how destructive
actions elsewhere in this app behave.

---

## Regression check (section 3 of the brief)

All 288 tests pass (`./venv/bin/python -m pytest -q`), `ruff`/`black`/
`manage.py check`/`makemigrations --check --dry-run` are all clean.
Re-poked by hand, not just trusted from green tests:

- **Join/add/leave/decline/approve race-condition fixes** — re-read
  `request_to_join`/`add_member`/`decline_join_request` in full; untouched by
  this PR's diff. `test_club_membership.py`'s two dedicated race tests
  (`test_request_to_join_race_is_reported_as_already_a_member_not_a_crash`,
  `test_add_member_race_is_reported_as_already_a_member_not_a_crash`) still
  pass. The new succession code does **not** reuse this pattern in its own
  writes — see BUG-12.
- **`remove_member` still correctly refuses to remove a sitting president**
  (`CANNOT_REMOVE_PRESIDENT`) — re-verified via
  `test_officers_still_cannot_remove_the_president`, still passes, and the
  guard clause is untouched.
- **Rate-limit admin crash fix (`Report`/`Club`/`Tip.clean()`)** — untouched
  by this PR; existing regression test
  (`test_admin_...SubmissionLimitExceeded`-style coverage around line 669 of
  `tests.py`) still passes.
- **BUG-7 from the prior round** ("Recent reports" section said "No tips
  yet.") is now fixed — `resource_detail.html` correctly reads "No reports
  yet." This round's commit 9d2ad5b fixed it as a side effect of wiring up
  the latest-tip display.
- **Near Me ranking with real Tip data** (`latest_availability`) — spot-read
  `resources/ranking.py`; it now reads `resource.tip_set` instead of a
  hardcoded stub, with an explicit comment about why it uses the prefetch
  cache rather than `.first()`. Existing ranking tests pass.
- **Map's category-filter-as-text-list and the empty-query false-match fix**
  — `test_map_lists_filtered_pins_as_text_even_with_no_search_query` passes;
  spot-read the relevant `map.js` logic, consistent with the fix described.
- Four previously-filed **minor** items remain open, unchanged by this PR,
  not blocking (carried forward with their original numbers; re-confirmed
  by re-reading the relevant code, which this PR did not touch):
  - **BUG-4** (`05-...md`): no throttle on `/accounts/login/` attempts.
  - **BUG-5** (`05-...md`): `AddMemberForm` leaks which usernames exist.
  - **BUG-6** (`05-...md`): double-clicking "Leave club" shows a confusing
    (if technically true) error on the second click.
  - **BUG-8** (`06-...md`): `near_me`'s "Unknown building." 404 doesn't
    distinguish a malformed id from a genuinely missing one.

No new regressions found in any of the above.

---

## Acceptance criteria — pass/fail

**Phase 6 Task 8 (plan `01-plan.md` §Phase 6), this round's focus:**

| Criterion | Result |
|---|---|
| A voluntary transfer leaves the outgoing president as a plain member | **Pass** — verified via `transfer_presidency` directly and via a real HTTP round-trip (`POST /clubs/<id>/transfer/submit/`) against synthetic fixtures and against the real seeded Charlotte Hiking Society club through the Django admin's own force-transfer path. Outgoing president ends active, rank 5 ("Member"). |
| A departing president's role is removed entirely | **Pass** — verified via `leave_club` against the real seeded Charlotte Robotics Club (`test-0001`): after leaving, their membership is `status="removed", role=None`, not just demoted. |
| When a president departs, the next-ranked member receives a notification and the club shows as awaiting confirmation | **Pass at the data/model level; undermined in practice by BUG-13, BUG-14, and BUG-15.** The correct next-ranked member (by rank, tie-broken sensibly) is nominated, a real `Notification` row is created, and the club's `awaiting_president_confirmation` banner is visible to every viewer of the club page — all confirmed against the real seeded Charlotte Robotics Club (president leaves → Treasurer, not the lower-ranked Member, is correctly nominated and can accept via a real HTTP flow). But there is no UI surfacing of the notification itself (BUG-15), no recovery if the nominee doesn't respond before becoming ineligible (BUG-14), and a stale nominee can still manipulate the chain after leaving (BUG-13). |
| A site admin can force-transfer ownership of any club | **Pass** — verified end-to-end via a real HTTP `POST` through the actual Django admin `Club` change form (not just by calling the function directly), both for a club with an existing president (demotes them to Member, installs the new one) and for a club with no ranked member left at all (installs an outsider who was never a member, per `test_leave_with_no_ranked_member_left_awaits_admin`). |

All four literal bullets pass under single-request, happy-path conditions.
**BUG-12 (concurrency) is the reason the overall feature is not
recommended to ship as-is** despite every individual bullet passing in
isolation — none of the four bullets mention concurrency, so none is
technically "failed" by it, but the invariant they all implicitly depend on
("a club has one president") does not hold under real concurrent use.

---

## What I could not test

- **True production concurrency at scale / with a real load balancer** —
  the race in BUG-12 was demonstrated with two Python threads against a
  disposable local Postgres database (`campus_compass_race_test`, created
  and dropped for this session only), which is sufficient to prove the race
  exists at the database level, but I did not attempt to reproduce it
  through two real simultaneous browser sessions over HTTP.
- **Phase 7 event-posting permission gating** (`user_can_post_events`) —
  out of scope; `Event` model still does not exist (confirmed: the `EVENTS`
  fixture in `seed_demo_data.py` is inert data only, not wired to any
  model), so "a member without `can_post_events` cannot reach the event
  creation form" remains untestable.
- **Live Render deployment** — tested against the local branch and a local
  Postgres only, per the brief's documented environment.
- **Visual/pixel verification of the succession banner and transfer page**
  — verified via the Django test client (status codes, rendered HTML
  content, context values) rather than a real browser this session; no
  browser automation was used. Nothing in the HTML/CSS suggests a rendering
  problem, but this wasn't pixel-checked.

## What held up well

- The three single-request, happy-path succession flows (voluntary
  transfer, automatic nomination + accept, admin force-transfer) all work
  correctly and match the plan's acceptance criteria exactly, re-verified
  against the real seeded Charlotte Robotics Club and Charlotte Hiking
  Society data (not just synthetic fixtures), through real HTTP requests
  including the actual Django admin form POST — not just direct function
  calls.
- The next-ranked-member selection logic (`_next_ranked_membership`) is
  correct: against the real seeded Charlotte Robotics Club, which has a
  Treasurer (rank 4) and a Member (rank 5) but no VP or Officer, the
  Treasurer — not the Member — was correctly nominated when the president
  left.
- `remove_member`'s refusal to let anyone but `leave_club` remove a sitting
  president is untouched and still solid.
- The permission checks that *are* present are correctly strict: only the
  actual sitting rank-1 president can call `transfer_presidency`; only the
  exact nominee can `accept_nomination`; only a `is_staff` user can
  `force_transfer_presidency`. No way was found to escalate privilege by
  guessing/forging a different club id, user id, or role.
- CSRF protection is intact on every new succession form (all use
  `{% csrf_token %}`; none of the new views are `csrf_exempt`).
- `ruff`, `black`, `manage.py check`, and `makemigrations --check
  --dry-run` are all clean; the new migration is a straightforward,
  reversible two-field `AddField` migration with no data migration risk.
