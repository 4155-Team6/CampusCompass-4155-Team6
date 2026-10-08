# Group B — Phase 7 (Events and registration) plan, plus the Phase 5/6 leftovers that are now unblocked

Written 2026-10-05. Facts about `main` come from a read-only copy of
`origin/main` at `9358c61` (PR #40, Group D succession). That copy is newer
than the working tree on `group-b/phase-6`. If the code and this plan
disagree, follow the code and record the difference in the build notes.

> **Owner decisions in force. These override anything below that disagrees.**
> - **Group B only.** This plan covers master-plan Phase 7 tasks 9–12 (Events
>   tab, event pins on the map, event create/edit forms, a student's own
>   events). Group A's tasks 1–8 (models, registration and waitlist logic,
>   overlap warning, members-only rule, cancellation notifications, archive,
>   the completed flip) appear here only as **dependencies with the interface
>   Group B needs**. They are not Group B work.
> - **Group B's pages are what students see; other groups' back-end logic
>   does the work.** Group B never re-implements another group's rule. It
>   calls their functions and shows their `ValidationError` messages. Where
>   another group has already built UI that duplicates Group B's, Group B's
>   design wins but their view and logic run, as in Phase 6. No other group's
>   code is left unused.
> - **No edits to other groups' files**: models, migrations, `clubs.py`,
>   `forms.py`, `notifications.py`, `rate_limit.py`, settings, seed files,
>   their tests, shared docs, other groups' docs. Changes Group B needs there
>   are coordination requests (§3.1).
> - Nav is four tabs: Map, Events, Saved, Profile. Sign-in and sign-out live
>   on Profile. The bell sits near the header and is not a tab. Dark mode is on
>   the map page only. Students never see Near Me scores or open/close times.
>   Tips are anonymous. Role changes are admin-only. The app is called "Campus
>   Compass". Parking space counts are not shown until Phase 8.
> - **No git step without the owner's permission, each time.** That covers
>   commit, push, pull, merge, rebase, branch and PR. Wherever this plan says
>   "branch", "merge" or "PR", it means "propose it to the owner and wait".

---

## 0. What landed on `main` since Group B's PR #39 (and what it means for Group B)

Commits since PR #39 (`5391cab`): `82825e7`, `28596ec`, `9599c65`,
`be24649`, `d65bc72`, `151c351`, `8a5338e`, `2c23552`, `9d2ad5b`, merged as
PR #40 (`9358c61`).

### 0.1 Facts that change Group B's picture

| Fact on main | Where | Effect on Group B |
|---|---|---|
| `Tip`, `Favorite` and `Notification` models exist (migration `0008`) | `resources/models.py` | The Phase 5 shells can be wired (§2). |
| `Tip.save()` and `Tip.clean()` call `assert_can_submit`, and `tip_submission_times` is in `SUBMISSION_SOURCES` | `models.py`, `rate_limit.py` | Old request D-6 is **done**. A tip created through the model is already rate-limited, so Group B doesn't need a `create_tip` wrapper to stay within the rules. |
| `notify(*, user, type, message, link_url="")` exists | `resources/notifications.py` | Old request A-5 is done in substance. The only caller is Group D's succession code, which uses `type="club"` and **no `link_url`**. |
| `Notification.link_url` is a `URLField` | `models.py` | A site path such as `/events/3/` saves through `objects.create`, but it would fail `full_clean()`, because `URLValidator` wants a scheme. Coordination item A-E12. |
| **No** `create_tip`, `toggle_favorite`, `favorite_ids`, `favorites_for` or `latest_signals` function exists anywhere | grep of `resources/` | Favourites have nothing to call apart from the model itself (owner question Q-L1). |
| `ranking.latest_availability()` now reads the **latest tip of any age** (prefetched `tip_set`) | `resources/ranking.py` (Group B's file, edited by someone else in `2c23552`) | The master plan says "+5 for a **recent** `empty` report … 0 when there is **no recent report**". Right now, a month-old tip still moves the score. Fix in §2 task L3. |
| `resource_detail` passes `latest_tip`, and the template shows a "Latest tip: …" card inside "Leave a tip", while "Recent reports" still says "No reports yet." | `student_views.py`, `resource_detail.html` | The page contradicts itself when a tip exists. Fixed by §2 task L2. |
| Decline, transfer, accept and pass nomination are wired: Group D's views and routes, written into **Group B's templates** by someone else | `club_detail.html`, `club_transfer.html`, `_succession_banner.html`, `club_pages.py`, `urls.py` | Old B-6R tasks 1–3 are mostly done. Remaining: the `/clubs/` row label "Awaiting a new president" (§2 L5) and the `<select>` question (Q-L3). |
| `club_detail.html` gained a **"Withdraw request"** button for a pending requester (posts to D's `club_leave`) | Group B's template | Uses D's logic. Fine by the "their logic runs" rule, but not reviewed by Group B. Listed for the owner (C-4). |
| `map.js`: an active category chip now lists every matching pin as text in the sheet, even with an empty search box | Group B's file, `9d2ad5b` | A behaviour change, not reviewed by Group B. Listed for the owner (C-4). |
| `seed_demo` now seeds **5 clubs** (3 approved, 2 pending) through D's real functions | `seed_demo.py`, `seed_demo_data.py` `CLUBS` | The "make a demo club by hand" staging step in the 07 plan is obsolete. Robotics (test-0001 president), Hiking (test-0002 president) and Debate (test-0001 president) are approved. |
| `EVENTS` fixture (10 events) is in `seed_demo_data.py` but marked "not wired up yet". There is **no `Event` model** | `seed_demo_data.py` ~line 1343 | Phase 7 data is blocked on Group A. The fixture's shape is the contract Group B's display helpers are built and tested against now (§3, Phase 7A). |
| `resources/clubs.py` docstring and Group D's README: "Group B (Phase 7 Task 11) gates the event creation form with `user_can_post_events(user, club)`" | `clubs.py` line 152 | The gate exists and Group B uses it as-is. |
| D's `leave_club` / `remove_member` have **no event hook** | `clubs.py` | The master plan's "leaving a club cancels members-only registrations" and "a departing creator's events archive" need a call into Group A's code from D's functions (coordination A+D, §3.1). |

### 0.2 Changes on main that conflict with owner decisions (owner to decide; Group B does nothing until told)

- **C-1. Demo credentials are back on the public login page.** Commit
  `9599c65` "Restore demo account credentials on the public login page" added
  `<p class="cc-muted">Demo accounts (fictional): {{ demo_usernames }}.
  Password: <code>{{ demo_password }}</code></p>` to **Group B's**
  `templates/registration/login.html`. Group D's `StudentLoginView` docstring
  now says "the team has chosen not to revisit it". This contradicts the
  owner's decision "Login page: no demo usernames or password". The tester
  report `group-b-plus-d/07-…-bug-report.md` calls the reversal "a documented
  product decision". → **Q-C1.**
- **C-2. Another person edited Group B's ranking module** (`ranking.py`,
  `2c23552`) and dropped the "recent" condition. Ranking is Group B's by
  owner decision (2026-09-29). → **Q-C2** (and task L3 if the owner agrees).
- **C-3. Group B's README is wrong on ownership.** It says Group B "owns both
  the map/UI and the event backend + UI". The master plan §3, Group A's README,
  Group D's README and this brief all say the event backend is Group A's. The
  README is Group B's own doc. Correcting it is a one-line doc edit for the
  owner to approve (this plan doesn't touch it). Its "Waiting on Group A: Tip,
  Favorite, Notification" and "Decline … disabled" lines are also stale.
- **C-4. Other people's edits to Group B files** since PR #39, none reviewed
  by Group B: `club_pages.py` (docstrings), `student_views.py` (`latest_tip`),
  `ranking.py` (C-2), `club_detail.html` (Withdraw request, Decline form),
  `club_transfer.html` (live form), `_succession_banner.html` (live forms with
  a `<select>`), `resource_detail.html` ("Latest tip" card), `map.js`
  (filter-only listing), `login.html` (C-1), `urls.py` (D's routes, plus a
  stale comment "transfer is a disabled shell"), and 335 changed lines in
  `resources/tests.py`. The owner's rule "Group B edits only its own files"
  has no counterpart stopping others from editing Group B's. → **Q-C3.**
- **C-5. A `<select>` on the club page.** The succession banner's "Pass it
  on" uses `<select name="to_user">`. Group B's Phase 6 criterion (07 plan,
  Phase I) is "no `<select>` on any club page". That rule was aimed at role
  pickers, and this one picks a member, but Group B's tests assert `"<select"
  not in content` (they pass today only because the banner isn't rendered in
  those tests). → **Q-L3.**

---

## 1. Project summary

This is a **Group B sub-plan** for master-plan **Phase 7 — Events and
registration, tasks 9–12**, plus the Phase 5/6 Group B leftovers that new code
on `main` has unblocked. When it's done, a student opens the Events tab and sees
every club event they're allowed to see, grouped by day. Events in the coming
week also show on the campus map as calendar pins with a count where several
sit together. A student can open an event, register or join its waitlist, and
see their own Going / Waitlisted / Completed lists. Club officers who are
allowed to post events get a create/edit form, a cancel button and the attendee
list. All the rules (capacity, waitlist, overlap warning, members-only hiding,
notifications, archiving, the completed flip) are Group A's code. Group B
builds the pages and the map layer that call it.

Tech stack: per `docs/pipeline/shared/01-plan.md` — no changes. No new
dependency. Event clustering is hand-written in `map.js`, the same way as the
existing hidden-pin badge, not Leaflet.markercluster (Q-7.6).

---

## 2. Phase L — Phase 5/6 leftovers now unblocked (Group B, can start today)

**Goal:** the bell, tips, the availability subtitle and the club list use the
models and functions that now exist on main. Favourites follow the owner's
answer to Q-L1.

**Deliverable:** signed in, the bell lists real notifications (D's nomination
notices today), newest first, with older ones loading on scroll. A student can
leave a tip on a resource page, and it shows straight away under "Recent
reports" with no author. Near Me and the map subtitles count only recent
tips. `/clubs/` marks clubs that are awaiting a president. If Q-L1 = (a), stars
and Saved work for buildings, resources and parking.

**Files (all Group B's):** `resources/student_views.py`,
`resources/student_forms.py`, `resources/ranking.py`, `resources/views.py`
(only Group B's `map_payload` / `campus_map`), `resources/urls.py` (Group B
lines only), templates `notifications.html`, `resource_detail.html`,
`saved.html`, `building_detail.html`, `_star_shell.html`, `club_list.html`,
`static/resources/map.js`, `static/css/*.css`, plus a new
`static/resources/notifications.js` and a new test file
`resources/test_phase5_ui.py`. Tests go in new files, not appended to
`tests.py`, to avoid end-of-file conflicts, as `test_pwa.py` did.

**Tasks.** L1, L2–L3, L4 and L5 are independent of each other. L3 must land
before L2's map subtitle.

**L1. Notification bell list** (master-plan Phase 5 task 9).
- Replace `student_views.notifications_placeholder` with
  `notifications_list`. The URL name stays `notifications`. It is
  `require_safe` and `login_required`.
- Query: `Notification.objects.filter(user=request.user).order_by("-created_at", "-id")`,
  20 per page (`NOTIFICATIONS_PAGE_SIZE = 20`).
- Older rows: `?before=<id>` returns the 20 rows strictly older than row
  `<id>` by `(created_at, id)`. A `<id>` that isn't the viewer's own row
  returns 404. With `?partial=1`, only the `<li>` rows and the next "Load
  older" link are returned (HTML fragment).
- `notifications.js` (new) uses an `IntersectionObserver` on the "Load older"
  link to fetch `?before=…&partial=1` and append the rows. Without JS, the
  link is a normal link to the next page.
- Icon by `type` (design reference `#bell` card):
  `event_waitlist_promoted` → up-arrow; `event_cancelled` → calendar-x;
  `club_joined` → user-check; `club` and `president_nominated` → crown
  (D's nomination notices use `type="club"` today); anything else → bell.
  The mapping lives in one dict in `student_views.py`.
- `message` is auto-escaped. The row links to `link_url` only when it starts
  with `/` and not `//`; otherwise it's plain text. The time is relative
  (`timesince`, "10 minutes ago"). There is no unread count and no
  "mark read", because the model has no read state.
- Empty state: "Nothing here yet. Club and event updates will show up here,
  newest first."

**L2. Tip form and recent tips** (Phase 5 tasks 2 and 9 UI; criterion "submit a
tip … appears on that resource immediately").
- `TipForm` in `student_forms.py`: a `ModelForm` on Group A's `Tip` with
  fields `availability_signal` (`RadioSelect`, required) and `text`
  (optional, `maxlength` 500 as an input constraint only).
- New route `resources/<int:pk>/tip/`, name `resource_tip`. It is
  `require_POST` and `login_required`. It calls `form.save(commit=False)`,
  sets `user` and `resource`, then `save()`. **Group A's `Tip.save()` applies
  the 25-per-7-days cap.** On `SubmissionLimitExceeded` it re-renders the
  resource page (status 200) with the exception's own message. On success it
  redirects (302) to the resource page with the message "Thanks — your tip is
  in." Q-L2 asks whether to wait for a Group A `create_tip` instead.
- `resource_detail.html`: enable the form (with `{% csrf_token %}`). Anonymous
  visitors see "Sign in to leave a tip" with `?next=`. Replace the separate
  "Latest tip" card with **one** "Recent reports" list: the 10 newest tips,
  each showing the short signal label (Empty / Moderate / Full), the text, and
  a relative time. **Never the author.** Empty state: "No reports yet."
- There is no tip form on building pages (master plan: buildings can't be
  tipped).

**L3. "Recent" for availability** (Phase 4/5 formula, Group B's `ranking.py`).
- Add `RECENT_TIP_WINDOW = timedelta(hours=2)` to the constants block (Q-L4
  confirms the number).
- `rank_resources` prefetches `tip_set` through
  `Prefetch("tip_set", queryset=Tip.objects.filter(created_at__gte=now - RECENT_TIP_WINDOW))`,
  so `latest_availability()` sees recent tips only. The existing query-count
  test must still pass.
- `map_payload()` adds `recent_signal` (`"empty"` / `"moderate"` / `"full"` /
  `null`) and `recent_signal_at` (ISO string) per resource, using the same
  window and one extra query. `map.js` shows "<category> · reported
  <signal> <N> min ago" in the building panel list and the resource popup
  (design reference panel: "Rest · reported moderate 20 min ago"). Nothing is
  shown when there is no recent tip.

**L4. Favourites and Saved** (Phase 5 tasks 4 and 10). **Gated on Q-L1.**
- If Q-L1 = (a), Group B writes through the model: route `favorites/toggle/`,
  name `favorite_toggle`, `require_POST` + `login_required` + CSRF. Fields
  `target_type` ∈ `Favorite.TargetType` values and `target_id`. The target must
  exist (`get_object_or_404` on `Building` / `Resource` / `ParkingFacility`).
  Toggling deletes an existing row or creates one inside
  `transaction.atomic()`, catching `IntegrityError` from the unique constraint
  as "already saved". The response is JSON `{"favorited": bool}` when
  `Accept: application/json`, otherwise a 302 to a same-site `next` (checked
  with `url_has_allowed_host_and_scheme`), falling back to `/saved/`.
- If Q-L1 = (b), wait for Group A's `toggle_favorite` / `favorite_ids` /
  `favorites_for` (A-F1) and build the same UI on top of them.
- Stars: `_star_shell.html` becomes a real POST form on the building and
  resource detail pages. `starShell()` in `map.js` becomes a fetch toggle in
  the building panel, resource popup and **parking panel** (parking
  favourites are in scope, 07 plan owner decision Q12). Initial state comes
  from the signed-in user's favourite ids, added to the map payload. Anonymous
  visitors get a star that links to sign-in.
- `/saved/`: Buildings, Resources and Parking sections, newest first. Each
  building and resource links to its page. Parking items show "name · Deck/Lot
  · permit" with **no space counts and no link** (there are no parking pages).
  Every row has a Remove button (a POST to `favorite_toggle`). Targets that
  have been deleted are left out. Empty state: "Nothing saved yet. Tap the star
  on any place to save it."

**L5. Club list "Awaiting a new president"** (old B-6R task 3 remainder).
`club_list.html` shows a muted "Awaiting a new president" after the member
count when `club.awaiting_president_confirmation` is true (Group D's field,
read only).

**Acceptance criteria (Phase L)**
- [ ] Signed-in user U with 25 notifications: `GET /notifications/` has
      exactly 20 `<li>` rows in `-created_at, -id` order, and a "Load older"
      link to `?before=<id of the 20th>`. Following it returns the remaining
      5 and no further link. `?before=<another user's notification id>` → 404.
      Anonymous → 302 to login.
- [ ] A notification with `message="<b>x</b>"` renders escaped. One with
      `link_url="//evil.example"` or `"https://evil.example"` renders no
      `<a>`. One with `link_url="/clubs/1/"` links there.
- [ ] After Group D's `leave_club` makes test-0001 leave as president of
      Robotics, the nominee's `/notifications/` shows the nomination message
      with the crown icon.
- [ ] Signed in, POST `/resources/<id>/tip/` with
      `availability_signal=full&text=Packed` → 302 to `/resources/<id>/`.
      Exactly one new `Tip` exists with that user. The page then shows "Full"
      and "Packed" under "Recent reports" and contains neither the username
      nor the full name.
- [ ] A user with 25 submissions in 7 days POSTs a tip → 200, the page shows
      text containing "You can submit again on", and no `Tip` row is created.
- [ ] POST without `availability_signal` → 200 with a field error and no row.
      Anonymous POST → 302 to login. GET on the tip route → 405.
- [ ] Ranking: resource R with a `full` tip created 10 minutes ago scores 13
      lower than the same R with an `empty` tip 10 minutes ago (+5 vs −8). A
      tip created 3 hours ago scores 0 (assuming Q-L4 = 2 hours). The existing
      ranking query-count test passes unchanged.
- [ ] `/map/` query count is the same with tips on 1 resource and on every
      resource (`django_assert_max_num_queries`).
- [ ] (Q-L1 a) POST `favorite_toggle` for a building, a resource and a parking
      facility → all three appear on `/saved/` in their sections. Toggling the
      same target again removes it. `target_type=parking&target_id=999999`
      → 404. Two concurrent toggles never 500.
- [ ] `/saved/` never shows `total_spaces` or `occupied_spaces` for a parking
      favourite.
- [ ] A club with `awaiting_president_confirmation=True` shows "Awaiting a new
      president" on `/clubs/`. Others don't.
- [ ] Group D's tests and all existing Group B tests pass. `ruff`, `black`,
      `check` and `makemigrations --check --dry-run` are clean ("No changes
      detected").

---

## 3. Phase 7 (Group B tasks 9–12)

### 3.0 What Group B can build now vs what is blocked

| Work | Can start now? | Blocked on |
|---|---|---|
| Pure display helpers (date grouping, day labels, "12 of 30 going" text, location text, 7-day window test), tested on objects shaped like the `EVENTS` fixture | **Yes** | — |
| `/clubs/<club_id>/events/new/` **gate** (403 vs 200) and the form's layout (disabled "Coming soon" submit) | **Yes**: the gate is D's `user_can_post_events`, which exists | — |
| "Post an event" entry points on the club page and Profile, gated by D's function | **Yes** | — |
| Map event layer and cluster code reading `data.events` (an empty list until the server fills it) | **Yes** (dormant) | — |
| Events tab with real rows, event detail page, building panel "This week", map pins with data | No | Group A: A-E1 (models), A-E2 (`visible_to`), A-E3 (counts) |
| Register / unregister / waitlist / overlap warning; "My events" | No | A-E4 to A-E7 |
| Create and edit actually saving, cancel, reactivate, attendee list, remove, admit past cap | No | A-E8 to A-E11 |
| Members-only cancellation on leaving, archiving a departing creator's events | Not Group B work | A + D (A-E13) |
| Seeded events and registrations for the demo | Not Group B work | Seed owner (S-E1) |

### 3.1 Interface requests (Group B builds against these; names are proposals until the owning group agrees)

Group B builds nothing below. Everything raises `ValidationError` with a
student-readable message, in the style of `clubs.py`, and exports the message
constants so Group B's tests import them rather than copying literals.

**Group A — models (A-E1)**
- `Event`: `club` FK → `Club` (`related_name="events"`), `created_by` FK →
  user (`SET_NULL`, null), `title` (≤200), `description` (blank ok),
  `building` FK → `Building` (**nullable**, `SET_NULL`, `related_name="events"`),
  `location_detail` (≤200, blank ok), `start_time`, `end_time` (aware
  datetimes), `capacity` (`PositiveIntegerField`, **null = no cap**),
  `waitlist_cap` (`PositiveIntegerField`, default 0), `members_only` (bool,
  default False), `status` (`Event.Status` TextChoices `active` / `archived` /
  `cancelled`, default `active`), `created_at`, `updated_at`. `clean()`
  enforces `end_time > start_time`. Default ordering `["start_time", "id"]`.
- `EventRegistration`: `user` (`related_name="event_registrations"`), `event`
  (`related_name="registrations"`), `status` (`EventRegistration.Status`:
  `registered` / `waitlisted` / `completed` / `cancelled` /
  `removed_by_officer`), `waitlist_position` (null unless waitlisted, 1 =
  next), `created_at`. Unique `(user, event)`.

**Group A — functions** (proposed module `resources/events.py`)

| # | Interface | Group B uses it for |
|---|---|---|
| A-E2 | `Event.objects.visible_to(user)` → QuerySet. Works for anonymous users. Excludes clubs that aren't approved (the fixture has events for **pending** clubs), excludes `archived`, and excludes `members_only` unless `user` is an active member. **Decides whether `cancelled` is included** (Group B recommends included, so registrants see "Cancelled"; Q-7.3). | **Every** student-facing event query: tab, search, detail (404 otherwise), map payload, building panel, club page list. Group B never filters `members_only` itself. |
| A-E3 | `.with_counts()` QuerySet method annotating `registered_count` and `waitlisted_count` (the statuses Group A counts against capacity), in the same query | "12 of 30 going", "full, 3 on waitlist" |
| A-E4 | `registration_for(user, event)` → `EventRegistration` or None. `overlapping_registrations(user, event)` → QuerySet of the user's `registered`/`waitlisted` rows on other events whose times overlap | Detail page state; the pre-register overlap notice |
| A-E5 | `register_for_event(*, user, event)` → result with `.registration` and `.overlaps` (list of `Event`). Places on the waitlist when full, raises when the waitlist is also full, refuses a `removed_by_officer` user, an ended event, a cancelled event and a non-visible event | Register button; the warning after registering (Phase 7 criterion) |
| A-E6 | `unregister_from_event(*, user, event)` → `EventRegistration`. Works for registered **and** waitlisted, promotes the first waitlisted person and calls `notify(type="event_waitlist_promoted", link_url=<event_detail path>)` | "Cancel my registration" / "Leave waitlist" |
| A-E7 | `registrations_for(user)` → dict with keys `registered`, `waitlisted`, `completed`, `cancelled`, each a list of registrations with `event` selected. **Applies the completed flip first** (A-E14) | "My events" (task 12) |
| A-E8 | `create_event(*, actor, club, **fields)` and `update_event(*, actor, event, **fields)` → `Event`. Both check `user_can_post_events` themselves and run `full_clean()` | Event form submit |
| A-E9 | `cancel_event(*, actor, event)` (notifies every registrant: `type="event_cancelled"`, `link_url=<event_detail path>`) and `reactivate_event(*, actor, event)` | Officer actions |
| A-E10 | `remove_attendee(*, actor, event, user)` and `admit_past_cap(*, actor, event, user)` (Group B proposes: admits a **waitlisted** user as `registered` beyond capacity) | Officer attendee list |
| A-E11 | `user_can_manage_event(user, event)` → bool (Group B expects it to be `user_can_post_events(user, event.club)`), and `attendees(event)` → registered + waitlisted rows, `select_related("user")`, waitlisted ordered by position | Gating the officer section and the attendee list (officers only) |
| A-E12 | `Notification.link_url`: change it to a `CharField(max_length=200)` holding a site path, or confirm that nobody calls `full_clean()` on it. Agree a fixed `type` vocabulary: `event_waitlist_promoted`, `event_cancelled`, `club` (or `president_nominated`) | The bell's icons and links |
| A-E13 | With Group D: a hook called from D's `leave_club` and `remove_member` (for example `on_member_departed(user, club)`) that cancels that user's registrations for the club's members-only events and archives events they created (master-plan tasks 6–7) | Nothing directly. Group B's pages reflect the result. |
| A-E14 | The completed flip (task 8). Render's free plan has no cron jobs (verify in the dashboard), so a scheduled command alone may never run in production. Group B asks for a lazy flip inside the read helpers (A-E7) and the detail state (A-E4), or a function `complete_past_registrations()` that Group B's views may call before reading | "Completed" on My events and the detail page |

Event URLs Group A's notifications should point to: `reverse("event_detail",
args=[event.pk])` = `/events/<id>/` (Group B's route, §3.3).

**Who writes the POST views.** Group A's brief is "backend logic". Group B
assumes Group A ships **functions only**, so Group B writes thin POST views
that call them, as it did for tips (B-5B). If Group A ships views instead,
Group A's views run and Group B supplies the templates and drops its own
handler. **Confirm with Group A before Phase 7C** (U-2).

**Group D**
- D-E1 (optional, nice to have): `clubs_user_can_post_events_for(user)` →
  QuerySet of approved clubs. Without it, Group B loops over the user's
  active memberships and calls `user_can_post_events` per club (≤ a handful
  of queries per page, acceptable).
- D-E2: the A-E13 hook inside `leave_club` and `remove_member` (D's file).
- D-E3: add `link_url=f"/clubs/{club.pk}/"` to `_notify_nomination` so the
  bell row links somewhere.

**Seed owner (Group C per master plan §3; `seed_demo.py` was last changed
by MonkpehK)**
- S-E1: wire `EVENTS` into `seed_demo` once A-E1 lands. Add a time of day to
  each fixture entry (e.g. `"start_hour": 18`), because `start_offset_days`
  alone puts every event at the moment the seed ran. Seed registrations so the
  demo shows each capacity state: one event with some going, one **full with
  a waitlist** (e.g. Weekly Debate Night, capacity 30), one with **no cap**,
  one members-only (Robotics Officer Planning Meeting, already in the fixture),
  one past event with registrations for the completed flip, and the cancelled
  Knife Skills Class. Seeding must stay idempotent.

### 3.2 Shared display rules (Group B's, used by every Phase 7 page and the map)

These are presentation rules, not business rules. They live in one new module,
`resources/event_display.py`, and are unit-tested.

- **Time zone:** every displayed time uses `America/New_York` (settings'
  `TIME_ZONE`), via `timezone.localtime`.
- **Map / "This week" window:** `EVENT_MAP_WINDOW = timedelta(days=7)`. An
  event is "this week" when `end_time > now` **and** `start_time < now + 7
  days` **and** `status == "active"`. Ongoing events count.
- **Day label:** "Today · Wed 14 Oct" for today, "Tomorrow · Thu 15 Oct" for
  tomorrow, otherwise "Fri 16 Oct" (format `D j M`). Past days in the Past
  section include the year when it isn't the current year.
- **Time column:** "6:00" over "PM" (`g:i` / `A`), as in the design reference.
- **Location text:** `"<building name> <location_detail>"` when both are set
  (design: "Woodward Hall 130"), the building name alone, `location_detail`
  alone, or "Location to be announced" when neither is set.
- **Capacity text** (from `capacity`, `waitlist_cap`, `registered_count`,
  `waitlisted_count`, `status`), checked in this order:
  1. status `cancelled` → "Cancelled"
  2. event ended → "<N> went" (registered + completed; owner may prefer to hide it, Q-7.4)
  3. `capacity` null → "no cap"
  4. `registered_count < capacity` → "<registered> of <capacity> going"
  5. full, `waitlist_cap == 0` → "full"
  6. full, `waitlisted_count < waitlist_cap` → "full, <W> on waitlist" ("full, 0 on waitlist" reads as "full, waitlist open")
  7. full, waitlist full → "full, waitlist full"
- **Viewer tag** (signed in, from `registration_for`): "You're going",
  "Waitlist #<position>", "Completed". A "Members only" tag shows on
  members-only events, and only members ever see those.
- **Row** (Events tab): time column · title · "<location text> · <capacity
  text>". **Building panel row** (map, design reference): title, then "Thu
  6:00 PM · <location_detail or building> · <capacity text>".

### 3.3 Routes (Group B lines in `resources/urls.py`; views in a new `resources/event_pages.py`)

| Path | Name | Method | View | Built in |
|---|---|---|---|---|
| `events/` | `events` (unchanged name) | GET | `event_pages.events_list` (replaces `student_views.events_placeholder`) | 7A shell → 7B |
| `events/mine/` | `my_events` | GET, login | `event_pages.my_events` | 7C |
| `events/<int:event_id>/` | `event_detail` | GET | `event_pages.event_detail` | 7B |
| `events/<int:event_id>/register/` | `event_register` | POST, login | → A-E5 | 7C |
| `events/<int:event_id>/unregister/` | `event_unregister` | POST, login | → A-E6 | 7C |
| `clubs/<int:club_id>/events/new/` | `event_create` | GET/POST, login | gate D's `user_can_post_events`; POST → A-E8 | 7A gate → 7D |
| `events/<int:event_id>/edit/` | `event_edit` | GET/POST, login | gate `user_can_post_events(user, event.club)`; POST → A-E8 | 7D |
| `events/<int:event_id>/cancel/` | `event_cancel` | GET confirm / POST, login | → A-E9 | 7D |
| `events/<int:event_id>/reactivate/` | `event_reactivate` | POST, login | → A-E9 | 7D |
| `events/<int:event_id>/attendees/<int:user_id>/remove/` | `event_remove_attendee` | POST, login | → A-E10 | 7D |
| `events/<int:event_id>/attendees/<int:user_id>/admit/` | `event_admit` | POST, login | → A-E10 | 7D |

Every POST view follows Group D's pattern: `_require_signed_in`-style bounce
for anonymous users, `messages.success` or `messages.error(error.messages[0])`
from Group A's `ValidationError`, then a 302 to `event_detail` (or the form
page on form errors). A GET to a POST-only route → 405
(`require_POST`). No route shares a path or name with an existing one (the
existing resolver-walk test must still pass).

---

### Phase 7A — Event shells and the posting gate (buildable now)

**Goal:** everything that doesn't need the `Event` model exists and is
tested, and the Phase 6 criterion "a member without `can_post_events` cannot
reach the event creation form" is met for real.

**Deliverable:** an officer of an approved club sees "Post an event" on the
club page and Profile and opens the event form. The form is laid out in full,
with the submit disabled and the note "Coming soon: posting events opens once
club events launch." A plain member gets 403 at the same URL. `/events/` shows
the design's chips and a "Coming soon" body. The display helpers pass their
tests on `EVENTS`-shaped data.

**Tasks** (1 first; 2–5 in parallel after it)
1. **Display helpers** — `resources/event_display.py`: `in_map_window(start,
   end, status, now)`, `day_label(date, today)`, `time_parts(dt)`,
   `location_text(building_name, location_detail)`, `capacity_text(...)`,
   `group_by_day(events, today, *, newest_first=False)`. They take plain
   attributes, so they work on Group A's `Event` later and on test doubles
   now. Tests (`resources/test_events_ui.py`) build `SimpleNamespace` objects
   from `seed_demo_data.EVENTS`, turning `start_offset_days` and
   `duration_hours` into times relative to a fixed `now`.
2. **Event form layout** — `resources/event_forms.py` (new, Group B):
   `EventForm(forms.Form)` with `title` (CharField ≤200, required),
   `description` (Textarea, optional), `building` (`ModelChoiceField` over
   `Building.objects.order_by("name")`, optional, empty label "No building —
   outdoor or off-site", option label "<name> (<campus_number>)"),
   `location_detail` (≤200, optional, help "Room, floor or meeting point"),
   `start_time` and `end_time` (`DateTimeField`, widget `datetime-local`,
   `input_formats=["%Y-%m-%dT%H:%M"]`, read in Charlotte time), `capacity`
   (`IntegerField(min_value=0, required=False)`, help "Leave blank for no
   cap"), `waitlist_cap` (`IntegerField(min_value=0, initial=0)`),
   `members_only` (`BooleanField`, label "Members only: hidden from students
   who aren't in <club>"). It is a plain `Form`, not a `ModelForm`, so it
   exists before the model. **Rules** (end after start, capacity changes and
   so on) are Group A's and come back as `ValidationError` in 7D. The form
   checks only input types.
3. **Create view gate** — `event_pages.event_create`: anonymous → login with
   `next`; club not approved → 404 (`Club.objects.visible()`);
   `not user_can_post_events(request.user, club)` → 403 (raise
   `PermissionDenied`, so it renders `403.html` if one exists). Allowed → 200
   with `event_form.html`, the submit `disabled`, no `<form method="post">`
   wrapper yet (so nothing can be sent), and the "Coming soon" note. POST →
   405 in 7A.
4. **Entry points** — `templatetags/club_extras.py` (Group B's) gets a simple
   tag `{% can_post_events club as can_post %}` that calls D's
   `user_can_post_events(request.user, club)`. That means no change to D's
   `club_detail` view. `club_detail.html`: a "Post an event" button to
   `event_create` when `can_post`, plus an "Events" heading with "Club events
   are coming soon." Profile: under My clubs, a "Post an event" link next to
   each club where the tag is true.
5. **Events tab shell** — `events.html` gets the final structure: an `<h1>`
   "Events", a "My events" link (signed in; it points to `/events/` until 7C),
   chips **All / My clubs / This week** as GET links (`?show=all|mine|week`,
   `aria-current` on the active one), a search box (`?q=`), a sort control
   (`?order=soonest|latest`, Q-7.2), and a "Coming soon" body. The existing
   "Browse clubs" and "Register a club" buttons stay. The Map JS event layer
   (task 6 below) can be done here or in 7B.
6. **Dormant map layer** — `map.js` reads `data.events || []` and contains the
   pin, cluster and building-panel code from 7B task 4. With an empty list,
   nothing changes on the map, and the building panel's "This week" section
   keeps its current hint.

**Acceptance criteria (7A)**
- [ ] `capacity_text`: (cap None) → "no cap"; (30, 12 reg) → "12 of 30
      going"; (20, 20 reg, waitlist_cap 0) → "full"; (30, 30 reg, wl_cap 10,
      3 wl) → "full, 3 on waitlist"; (30, 30, 10, 10) → "full, waitlist full";
      status cancelled → "Cancelled" whatever the counts.
- [ ] `in_map_window` with `now` fixed: start now+6d23h → True; start
      now+7d+1min → False; started 1h ago, ends in 1h → True; ended 1 min ago
      → False; status cancelled → False. Over the `EVENTS` fixture at offset
      0: the active events with offsets 1, 1, 2, 3, 4 and 6 are True; 12, −5
      and −10 are False; the cancelled offset-7 event is False.
- [ ] `group_by_day` on events at 18:00 and 19:30 today and 12:00 in 2 days
      → two groups, labelled "Today · <D j M>" and "<D j M>", ascending, rows
      within a day by start time. `newest_first=True` reverses the order of
      the groups and of the rows within them.
- [ ] `location_text("Woodward Hall", "130")` → "Woodward Hall 130";
      `(None, "West Main Quad")` → "West Main Quad"; `(None, "")` → "Location
      to be announced".
- [ ] Times: an aware datetime `2026-10-14 22:00 UTC` displays as "6:00" /
      "PM" (EDT). `2026-11-10 23:00 UTC` displays as "6:00 PM" (EST).
- [ ] On seeded data: test-0001 (Robotics President) GET
      `/clubs/<robotics>/events/new/` → 200, the page has the form fields
      listed in task 2 and a disabled submit, and contains no `<form
      method="post"`. test-0002 (Robotics **Treasurer**: `can_post_events`
      False in D's role set) → 403. test-0003 (Robotics Member) → 403.
      Anonymous → 302 to login with `next`. A pending club's URL → 404. POST
      by anyone → 405.
- [ ] The club page shows "Post an event" for test-0001 on Robotics and Debate
      and not for test-0002 on Robotics. Debate's Officer (test-0003, rank 3,
      `can_post_events` True) sees it too. Profile shows the same per-club
      links.
- [ ] `/events/` (anonymous and signed in) → 200 with the chips All / My
      clubs / This week, a search input named `q`, the "Coming soon" body, and
      the four-tab nav with Events marked `aria-current`.
- [ ] `/map/` behaves exactly as before (no JS errors; pins, chips, search,
      Near Me and building panel unchanged).
- [ ] No migration. `git diff origin/main -- resources/models.py
      resources/migrations resources/clubs.py resources/forms.py
      resources/notifications.py resources/rate_limit.py
      resources/seed_demo_data.py resources/management/commands/seed_demo.py
      campus_compass/` is empty.

---

### Phase 7B — Events tab, event page and map pins with real data (task 9, task 10)

**Waits on:** A-E1, A-E2, A-E3, and S-E1 for demo data (tests create their own
events).

**Goal:** students find events in the tab and on the map, and never see one
they aren't allowed to see.

**Deliverable:** `/events/` lists every event visible to the viewer, grouped
by day, with chips, search and sort. `/events/<id>/` shows an event's details
and capacity (read-only; the Register button comes in 7C). The map shows
calendar pins for the coming week with count clusters, and the building panel
lists "This week (N)".

**Tasks**
1. **`events_list`** — start from `Event.objects.visible_to(request.user)
   .with_counts().select_related("club", "building")`. Never any other base
   queryset.
   - `show=all` (default): upcoming events (`end_time > now`), plus a
     **"Past events"** section below (ended, most recent first, at most 20,
     with a "Show older" link `?past_page=2`). Q-7.1 settles how the master
     plan's "newest day first" reads.
   - `show=week`: `in_map_window` events only, so the tab and the map agree.
   - `show=mine`: events whose `club` has the viewer's **active** membership.
     Anonymous users see "Sign in to see your clubs' events" with a sign-in
     link (no redirect).
   - `q` (trimmed, at most 100 characters): case-insensitive match on title,
     club name, building name or `location_detail`. Applied **on top of**
     `visible_to`, so search can never widen visibility (master-plan
     "absent from … search").
   - `order=soonest` (default) or `latest`: reverses the day groups and the
     rows within them.
   - Rows link to `event_detail`. Cancelled events stay listed with
     "Cancelled", if A-E2 includes them (Q-7.3).
   - Empty states: "No upcoming events." / "No events match “<q>”." / "None
     of your clubs have upcoming events."
   - At most 4 queries for any number of events.
2. **`event_detail`** — `get_object_or_404(Event.objects.visible_to(user)
   .with_counts(), pk=event_id)`. Members-only for a non-member, an archived
   event, or a pending club's event → **404**, not 403, so existence isn't
   revealed. Shows: title; club (link to the club page); "Wed 14 Oct, 6:00–8:00
   PM" (or both dates when it spans days); location text, with the building
   name linking to `/buildings/<id>/`; description (`linebreaksbr`,
   escaped); capacity text; "Members only" tag; "Cancelled" or "This event
   has ended" banners. **No attendee names here for anyone in 7B.**
3. **Map payload** — Group B's `campus_map` (in `views.py`; only that function
   changes) adds `payload["events"] = event_pins_payload(request.user, now)`
   from `event_pages.py`. It holds only `in_map_window` events from
   `visible_to(user).with_counts()` **that have a building**. Each item has
   `id`, `title`, `club`, `building_id`, `start` (ISO), `day_time` ("Thu 6:00
   PM"), `place` (location_detail or building name), `capacity_text`, and
   `url`. It takes 2 queries or fewer, and is per-viewer (no caching).
   Events with no building get **no pin** (the model has no coordinates; Q-7.5)
   and stay in the tab.
4. **Map layer** (`map.js`, `map.css`):
   - One **event pin per building** that has ≥1 event in the payload. It is a
     24px calendar icon (`#i-cal` shape), placed 22px up and 22px left of the
     building pin's centre so it never covers the building pin or its
     resource badge (top-right). It carries a count badge when the building
     has more than one event.
   - **Clustering:** on `zoomend` and on load, any event pins whose screen
     positions are within 32px of each other merge into one cluster pin
     showing the summed count (greedy pass in building-id order, the same
     approach as the hidden-pin badge). Tapping a cluster `fitBounds` to its
     buildings. If the zoom is already at the maximum (19), it opens a sheet
     listing those events instead.
   - Tapping a single event pin opens that building's panel. Its "This week
     (N)" section lists the building's events (rows as §3.2), each linking to
     `/events/<id>/`. The empty state is "No events this week."
   - Event pins are **hidden while any category chip is active** (master-plan
     Phase 3 criterion: a chip "hides every pin not in that category") and
     come back when the filter is cleared. They are unaffected by Near Me.
   - Event pins get dark-mode colours in `map.css` (dark mode is map-only).
     All text goes in with `textContent`.
5. **Building detail page** (`building_detail.html` via
   `student_views.building_detail`): a "This week" section with the same rows
   from `visible_to(user)`. The view change is in Group B's file.
6. **Club page events list** — an inclusion tag `{% club_events club %}` in
   `club_extras.py`: the club's upcoming events from `visible_to(user)`, at
   most 10, with a link "All events" to `/events/?q=<club name>`. It replaces
   7A's "coming soon" line.

**Acceptance criteria (7B)** — tests create events through Group A's models
or functions, never with hand-set registration states that A's logic
wouldn't produce.
- [ ] (Master plan: "The map shows only events within seven days; the Events
      tab shows all of them.") With `now` fixed and events at now+1d, now+6d
      and now+12d in buildings, plus one ended yesterday: `/map/`'s
      `cc-map-data` JSON `events` holds exactly the first two ids.
      `/events/?show=all` lists the first three under upcoming and the
      fourth under "Past events". `/events/?show=week` lists exactly the first
      two.
- [ ] (Master plan: "A members-only event does not appear anywhere for a
      non-member.") Members-only event M of club C, title "Secret Planning":
      for an anonymous visitor and for a signed-in non-member, the string
      "Secret Planning" is absent from `/events/` (every `show` value),
      `/events/?q=Secret`, the `/map/` HTML (payload included), the
      building's `/buildings/<id>/` page and C's club page, and
      `/events/<M.id>/` → 404. For an active member of C it appears in all of
      them. For a member whose row is `requested` or `removed`, it's absent.
- [ ] An event of a **pending** club (e.g. the seeded Culinary "Monthly
      Potluck") appears nowhere for anyone, and its detail URL → 404.
- [ ] Capacity on the tab and the detail page matches §3.2 for: no cap; 12 of
      30; full with 3 on the waitlist; full with the waitlist full; cancelled.
      No username, full name or attendee list appears on the detail page for
      a plain member or a non-member.
- [ ] `/events/?show=mine` for test-0003 (member of Robotics and Debate)
      lists only those clubs' events. Anonymous → 200 with the sign-in prompt.
- [ ] `q=<b>x</b>` is echoed escaped. An event titled `<script>x</script>`
      renders escaped on the tab, detail page, building page and club page,
      and the map popup shows it as literal text (manual check: no alert).
- [ ] `/events/` runs at most 4 queries with 3 events and with 30
      (`django_assert_max_num_queries(4)`). `/map/`'s query count goes up by at
      most 2 compared with Phase L.
- [ ] Manual, desktop and 375px phone: two buildings with events next to each
      other show one cluster pin with "2" (or the sum) at zoom 16 and two
      separate pins at zoom 19. Tapping the cluster zooms in. Tapping a
      building's event pin opens the panel with "This week (N)" rows linking
      to the event page. Selecting the Food chip hides every event pin, and
      clearing it brings them back. Dark mode keeps the event pins readable.
      No console errors.
- [ ] A building-less event (seeded "Crowders Mountain Day Hike") is in the
      tab with "Meet at Student Union circle" and has no map pin.

---

### Phase 7C — Registration, waitlist and "My events" (task 12, plus the student side of tasks 3–5)

**Waits on:** A-E4, A-E5, A-E6, A-E7, A-E14, and U-2 (who writes the POST
views).

**Goal:** a student can register, join a waitlist, cancel, see overlap
warnings, and see their own events.

**Deliverable:** the event page has working Register / Join waitlist / Cancel
buttons that show Group A's messages, and `/events/mine/` lists Going,
Waitlisted, Completed and Cancelled.

**Tasks**
1. **Detail page actions** (state from `registration_for` and the counts):
   - anonymous → "Sign in to register" (`?next=`)
   - no registration, open → **Register** (or **Join waitlist** when full and
     the waitlist has room), a POST form to `event_register`
   - `registered` → "You're going" + **Cancel my registration** (POST
     `event_unregister`)
   - `waitlisted` → "You're #<position> on the waitlist" + **Leave waitlist**
   - `removed_by_officer` → "An organiser removed you from this event." and
     no button
   - full with a full waitlist → "Registration is closed: the event and its
     waitlist are full." and no button
   - ended → "This event has ended." plus "Completed" if applicable;
     cancelled → "This event was cancelled." and no button
   - If `overlapping_registrations(user, event)` is non-empty and the viewer
     isn't registered, show the notice "Heads up: this overlaps with <title>
     (<day_time>), which you're registered for." The button stays enabled.
2. **`event_register` / `event_unregister`** (thin POST views, or Group A's
   views if U-2 says so). After A-E5, show `messages.success` "You're
   registered." or "You're on the waitlist (#<n>)."; if `result.overlaps`, add
   a `messages.warning` naming each overlapping event. On `ValidationError`,
   show `messages.error` with A's message. Both redirect to `event_detail`.
3. **`my_events`** (`/events/mine/`, login): sections **Going** (registered,
   upcoming, soonest first), **Waitlisted** (with position), **Completed**
   (most recent first) and **Cancelled** (registrations Group A marks
   cancelled, or registrations on cancelled events, per A-E7), each a list of
   §3.2 rows linking to the event. Empty sections show "Nothing here." The
   data comes only from `registrations_for(user)`. Linked from the Events tab
   header ("My events") and Profile ("My events").
4. **Bell icons** for `event_waitlist_promoted` and `event_cancelled` are
   already mapped in L1. Check that the links reach `event_detail`.

**Acceptance criteria (7C)**
- [ ] (Master plan: "Registering for a full event places the student on the
      waitlist with a position; when the waitlist is also full, registration
      is refused.") Event capacity 1, waitlist_cap 1: user A POSTs register →
      "You're registered." User B → "You're on the waitlist (#1)." and B's
      detail page says "You're #1 on the waitlist". User C's page has no
      Register button and shows "Registration is closed…". C's direct POST
      shows A's refusal message and creates no row.
- [ ] (Master plan: "Un-registering promotes the first waitlisted student and
      sends them a notification.") A POSTs unregister → B's detail page says
      "You're going". B's `/notifications/` top row has the up-arrow icon and
      links to `/events/<id>/`.
- [ ] (Master plan: "Registering for an event overlapping an existing
      registration shows a warning and still allows the registration.") A is
      registered for E1 18:00–20:00. A's page for E2 19:00–21:00 shows the
      "Heads up" notice naming E1. POSTing register for E2 → the redirected
      page shows a warning naming E1, **and** A's row for E2 is `registered`.
- [ ] (Master plan: "After an event's end time, its registered rows read
      completed.") With `now` moved past E1's end, `/events/mine/` lists E1
      under Completed and not under Going. E1's detail page says "This event
      has ended." and "Completed".
- [ ] (Master plan: "Leaving a club cancels that member's registrations for
      its members-only events.") Joint with A and D: member M registered for
      members-only event M1 leaves the club through Group B's leave-confirm
      page. M's `/events/mine/` no longer lists M1 under Going, and
      `/events/<M1>/` → 404 for M.
- [ ] Officer removal (task 5): after an officer removes A (7D, or A's
      function in the test), A's page shows "An organiser removed you…" with
      no Register button, and a direct POST is refused with A's message.
- [ ] GET on register/unregister → 405. Anonymous POST → 302 to login. POST
      for an event not visible to the user → 404 and no row.
- [ ] `/events/mine/` for a user with nothing shows the four headings, each
      with "Nothing here." Anonymous → 302 to login.

---

### Phase 7D — Posting, editing and officer tools (task 11, plus the officer side of tasks 3, 5, 7)

**Waits on:** A-E8, A-E9, A-E10, A-E11.

**Goal:** officers who may post events create and run them from the site.

**Deliverable:** the 7A form saves through Group A's `create_event` /
`update_event`. Officers see an Officer section on the event page with Edit,
Cancel event, the attendee list, Remove, and Admit past cap. Archived events
are listed for officers on the club page with Reactivate.

**Tasks**
1. **Create/edit submit:** wrap the 7A form in `<form method="post">` with
   CSRF and enable the submit. POST → `EventForm` validation → A-E8 with
   `cleaned_data`. A `ValidationError` from A is added to the form (field
   errors by key when A raises a dict, otherwise non-field) and re-rendered
   with status 200. Success → 302 to `event_detail` with "Event posted." /
   "Event updated.". The edit form pre-fills in Charlotte local time
   (`%Y-%m-%dT%H:%M`). The edit gate is the same as create, using
   `event.club`. A cancelled or archived event's edit page still opens
   (master plan: "all fields remain editable").
2. **Officer section on `event_detail`**, shown only when
   `user_can_manage_event` (A-E11): an **Edit** link; **Cancel event** → a
   confirm page `event_cancel` ("Cancel <title>? Everyone registered will be
   notified.") → POST → A-E9; **Attendees**: registered (name, username) and
   waitlisted (position, name), from `attendees(event)`. Each row has
   **Remove** (POST → A-E10, with a confirm via `onclick="return confirm()"`
   and a no-JS fallback page not required). Waitlisted rows also have **Admit
   past cap** (POST → A-E10).
3. **Archived events for officers:** the `club_events` tag also lists the
   club's `archived` events under "Archived (only officers see this)" when
   `user_can_manage_event`, each with **Reactivate** (POST → A-E9). Students
   never see archived events (A-E2).
4. Tests and build notes.

**Acceptance criteria (7D)**
- [ ] (Master plan: "An officer with `can_post_events` can create an event; a
      member without it cannot reach the form.") test-0001 POSTs a valid form
      for Robotics (title "Demo Night", start 2026-10-14T18:00, end
      2026-10-14T20:00, capacity 30, waitlist 5) → 302 to `/events/<new
      id>/`. Exactly one `Event` exists with `start_time == 2026-10-14
      22:00 UTC`, `created_by == test-0001`, `club == Robotics`. test-0002
      (Treasurer) GET and POST → 403, and no row is created.
- [ ] End before start → 200 with Group A's error message on the page and no
      row. Capacity "-1" → 200 with a field error from the form and no call
      to A.
- [ ] Editing capacity from 30 to 40 on an event with 30 registered and 2
      waitlisted → the page shows whatever A's `update_event` does (its
      message or new counts). Group B adds no promotion logic of its own
      (code review: no `EventRegistration` write in Group B files).
- [ ] (Master plan: "Cancelling an event produces a notification for every
      registrant.") With 3 registered and 1 waitlisted, the officer cancels
      via the confirm page → the event page shows "This event was
      cancelled."; each of the 4 users' `/notifications/` has a calendar-x
      row linking to the event (A's notify decides who counts as a
      registrant; the test asserts against A's documented rule). The tab
      shows "Cancelled" (Q-7.3), and the map payload no longer includes it.
- [ ] The attendee list appears for test-0001 (Robotics President) and not for
      test-0002 (Treasurer), test-0003 (Member) or a non-member. The
      non-officers' page HTML contains no attendee username.
- [ ] Remove → the user's row becomes `removed_by_officer` and they drop off
      the list. Admit past cap on waitlisted #1 → they are `registered` and
      the capacity text exceeds the cap ("31 of 30 going"). Group B's §3.2
      text shows counts above capacity truthfully.
- [ ] Archive (A-E13, joint with D): the event's creator leaves the club →
      the event disappears from `/events/` and the map for students, shows
      under "Archived" on the club page for an officer, and **Reactivate**
      brings it back to the tab.
- [ ] Every Group B officer POST from a user without permission changes no
      row (A's function refuses; Group B shows A's message).

---

## 4. Risks, unknowns and decisions

### Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Group A hasn't started Phase 7 (its README still says Phase 4/5 is next), and the final submission needs Phases 6–8 | High | High | Phase 7A and Phase L don't wait. Send §3.1 to Group A now, asking for A-E1–A-E3 first because they unblock the most Group B work (7B). Re-check weekly. |
| Visibility gets re-implemented in a Group B query by mistake, and members-only events leak through one surface (map payload, search, building page) | Medium | High | Every event query starts from `visible_to` (code review rule). The 7B criterion checks **every** surface for the title string, for anonymous, non-member, requested, removed and member viewers. |
| The completed flip never runs in production because there is no free cron on Render | Medium (verify) | Medium | A-E14 asks for a lazy flip in A's read helpers. |
| The per-viewer map payload makes `/map/` slower | Low | Medium | ≤2 extra queries, a 7-day window, and a query-count test. |
| `datetime-local` input and DST: an event entered for 1:30 AM on 2026-11-01 is ambiguous | Low | Low | Django's `make_aware` uses the current zone. Tests cover an EDT date and an EST date. The ambiguous hour is left as Django's default; noted, not engineered. |
| Others keep editing Group B files without review (C-4), which conflicts with Phase 7 edits to `club_detail.html`, `map.js` and `urls.py` | High | Medium | Q-C3. Before each Group B branch (owner's permission), read `git log origin/main -- <Group B files>`. |
| Group A delivers views as well as functions, and Group B's thin POST views duplicate them | Medium | Low | U-2 before 7C. If A ships views, theirs run and Group B drops its own. |
| Hand-rolled clustering misbehaves near the antimeridian or at extreme zooms | Very low | Low | Campus-only map, zoom range 16–19 in practice, manual checks. |

### Unknowns

| Unknown | How to find out | Blocks |
|---|---|---|
| U-1. When Group A delivers A-E1 to A-E14, and in what order | Ask Group A with §3.1 | 7B, 7C, 7D |
| U-2. Whether Group A ships views or functions only | Ask Group A | 7C task 2, 7D tasks 1–3 |
| U-3. Whether `visible_to` includes cancelled events | Group A's answer to A-E2 (Group B's recommendation: include) | 7B task 1, Q-7.3 |
| U-4. Which permission gates officer actions (`can_post_events`?) | Group A's answer to A-E11 | 7D task 2 |
| U-5. Whether Render's plan offers cron jobs for this service | Render dashboard (Group E) | A-E14 approach |
| U-6. The interim release date (17 Oct?) and what must be live then | Owner / professor | Order of Phase L vs 7A |

### Decisions needed from the owner

**About main (C-1 to C-5)**

| # | Question | Options | Recommendation | Consequence |
|---|---|---|---|---|
| Q-C1 | `9599c65` put the demo usernames and password back on the public login page (Group B's template), against your decision. | (a) Group B removes the line again and asks Group D to drop `demo_usernames`/`demo_password` from `StudentLoginView` (coordination). (b) Accept it for the class demo. | **(a)**, with Group D told why, so it isn't reverted again. | (a) Demo users need the password from the team. (b) Anyone can use and rate-limit the demo accounts. |
| Q-C2 | Someone else wired tips into Group B's `ranking.py` with no "recent" window. | (a) Group B adds `RECENT_TIP_WINDOW` (task L3). (b) Leave it: every latest tip counts forever. | **(a)**: the master plan says "recent". | (b) A week-old "full" still sinks a resource. |
| Q-C3 | Group B files were edited by others without review (C-4). | (a) Ask all groups to send Group B changes as requests or PRs that Group B reviews (as D-9 asked for docs). (b) Accept the edits as they are and keep going. | **(a)**, and keep the existing edits that only wire D's logic (Decline, Transfer, nomination forms, Withdraw request). | (b) Phase 7 merges will keep hitting surprise conflicts in `map.js` and templates. |

**Phase 5/6 leftovers**

| # | Question | Options | Recommendation | Consequence |
|---|---|---|---|---|
| Q-L1 | Favourites: no `toggle_favorite`/`favorites_for` exists, only the `Favorite` model. | (a) Group B writes through the model (existence check, unique constraint) now. (b) Ask Group A for A-F1 functions and wait. | **(b)** if Group A can deliver within a week, otherwise **(a)**. (a) contains no business rule beyond "the target exists". | (a) Saved works now, but Group A's later functions must replace Group B's model calls. (b) The Phase 5 criterion stays unmet until A delivers. |
| Q-L2 | Tips: write through `Tip` (its `save()` enforces the cap) or wait for a `create_tip`? | (a) Model now. (b) Wait. | **(a)**: the rule is in Group A's model, so Group B isn't re-implementing it. | (b) The Phase 5 tip criterion waits on Group A. |
| Q-L3 | The succession banner's member `<select>` vs Group B's "no `<select>` on club pages". | (a) Convert it to a radio list (Group B's template; D's view and the `to_user` field unchanged). (b) Keep the `<select>` and narrow Group B's rule to role pickers. | **(a)**: it matches the transfer page. | Either way, D's logic is unchanged. |
| Q-L4 | How long does a tip count as "recent"? | 1 h / 2 h / 4 h | **2 h** (as proposed in the 07 plan) | A shorter window makes the ranking mostly neutral; a longer one makes it stale. |

**Phase 7**

| # | Question | Options | Recommendation | Consequence |
|---|---|---|---|---|
| Q-7.1 | The master plan says "grouped by date, **newest day first**", but the design reference lists Today → Fri 16 → Mon 19, i.e. soonest first. | (a) Upcoming soonest first, then a "Past events" section with the most recent first. (b) Strictly latest date first (furthest future at the top). | **(a)**: it matches the mockup, and the most recent past day comes first in "Past". | (b) Puts next month's events above tonight's. |
| Q-7.2 | "Filter, sort and search": the mockup shows only chips. What sort? | (a) Soonest / Latest toggle that keeps day grouping. (b) No sort control. (c) Sort by club. | **(a)**: it meets "sort" without breaking grouping. | (c) breaks the date grouping. |
| Q-7.3 | Do cancelled events stay visible to students? | (a) In the tab and on the detail page with "Cancelled", off the map. (b) Hidden everywhere. | **(a)**: a registrant tapping the cancellation notice lands somewhere. | Needs A-E2 to include them. |
| Q-7.4 | Past events' capacity text. | (a) "<N> went". (b) Nothing. | **(b)** if attendance numbers feel like the attendee list, which is officers-only; otherwise (a). | — |
| Q-7.5 | Events without a building have no coordinates, so they can't be pinned. | (a) No pin; tab only. (b) Ask Group A for optional `latitude`/`longitude` on `Event` (a model change). | **(a)** for Phase 7. | (b) touches Group A's model; out of scope here. |
| Q-7.6 | Clustering: hand-rolled vs Leaflet.markercluster from unpkg. | (a) Hand-rolled (≈80 lines, the same pattern as the badge). (b) Plugin. | **(a)**: no new dependency, and dark-mode styling stays under Group B's control. | (b) adds a third-party script and CSS. |
| Q-7.7 | Officer tools (attendee list, remove, admit, cancel, reactivate): Group B pages or Django admin only? | (a) Group B pages (7D). (b) Admin only. | **(a)**: officers aren't site admins, and the master plan gives officers these powers. | (b) shrinks 7D to the create/edit form only. |
| Q-7.8 | "Admit past cap" admits whom? | (a) A waitlisted student. (b) Any student by username. | **(a)** | (b) needs a username lookup form (D's `AddMemberForm` pattern). |

---

## 5. Out of scope

- Any Group A work: `Event`/`EventRegistration` models and migrations,
  registration/waitlist/promotion/overlap logic, the members-only rule, the
  completed flip, archive/reactivate rules, notification creation. Group B
  never writes an `EventRegistration`, never sets an event's `status`, and
  never calls `notify()`.
- Any edit to Group D's `clubs.py`, `views.py` club functions, `forms.py`,
  `rate_limit.py` or tests, to models, migrations, settings, the seed files,
  the shared plan, `resources/testqueries.md`, or other groups' docs.
- A month grid or calendar view (design reference: deferred).
- Event photos, recurring events, iCal/Google Calendar export, reminders,
  email, Web Push (in-app only).
- Event pins for events with no building. Events in the map's place search
  (search lives on the Events tab).
- Showing who is attending to anyone other than officers, and showing anyone a
  Near Me score or open/close times.
- Events counting toward the 25-per-week submission cap (the master plan's
  cap covers tips, reports and club registrations only).
- Parking space counts anywhere, including Saved (Phase 8). Parking pages.
- A fifth nav tab. Unread counts on the bell. Site-wide dark mode.
- Pagination of the upcoming events list (campus scale). Only the Past
  section pages.
- Correcting Group B's README (C-3) or any other Group B doc. That is a
  separate edit after the owner approves.
- Any git operation without the owner's explicit OK.

---

## Note to the coder

**Start with Phase L task L1 (the bell) and Phase 7A in parallel.** Neither
waits on anyone, and both are deployable on their own. Before writing code,
read: the owner-decision block at the top of this file; §0 (what changed on
main); `docs/pipeline/shared/01-plan.md` Phase 7; the design reference's
`#events`, `#panel` and `#bell` sections; `resources/clubs.py`
(`user_can_post_events`); `resources/notifications.py`; `resources/models.py`
(`Tip`, `Favorite`, `Notification`); and `seed_demo_data.EVENTS`. Work on a
branch cut from current `origin/main` **only after the owner OKs** the fetch
and the branch. The working tree is behind main. Do Q-L1 to Q-L4 tasks only
as answered. Send the §3.1 requests to Groups A and D (and S-E1 to the seed
owner) through the owner.

**The single most important thing not to get wrong:** every event query on
every surface (tab, search, detail, map payload, building panel, building
page, club page, My events) starts from Group A's
`Event.objects.visible_to(request.user)`. Never filter `members_only`, club
approval or archive status yourself, and never write an `EventRegistration`
row. If you find yourself writing a capacity check, a waitlist position, or an
"is this user a member" test for events, stop: that's Group A's function to
call, or a coordination request to make.
