# Group A — Phases 11, 12 and 13 build plan (Group A's slice)

> Sub-plan. Elaborates `docs/pipeline/shared/01-plan.md` (Revision 3 and 3.1
> addenda) for every task tagged `[Group A]` in:
> Phase 11 tasks 3, 4, 7 and 9; Phase 12 task 2; Phase 13 tasks 2, 3 and 4.
> Nothing tagged for another group is planned here. Group B's templates and
> pages (Phase 11 tasks 1, 2, 5, 6, 8; Phase 12 task 1; Phase 13 task 5), Group C's
> loader and seeding (Phase 13 task 1; Phase 11 task 10) and Group D's report
> queue ownership are not built here; this plan defines the Python and JSON
> contracts they consume. In-app routes are Phase 9 stretch and are not planned.

## A note on how this plan was produced

`AskUserQuestion` was not available in this session, so every open call below
was **decided** and marked "owner decision" in section 4 with a one-line way to
overturn it, the same pattern `07-phase14-group-a-plan.md` used. None of the
decisions changes a model another group owns. Two of them (D9, D10) go beyond
the master plan's literal task text for models Group A owns, and are called out
because a data-model change must be flagged before it is built.

No git shell was available when this was written. The migration leaf was read
from the working tree, not from `origin/main` (see risk R1; the coder must
re-check before generating a migration).

Tech stack: per `docs/pipeline/shared/01-plan.md` — no changes. No new Python
dependency is introduced (the `.ics` writer is hand-written; see decision D6).

---

## 1. Project summary

This is Group A's backend for three groups of student-facing features. Students
get an "Add to calendar" file and link for any club event or study session, and
can look back at events that already happened, on the list and on the map. The
notification bell becomes a list of "Updates" only, and tips get their own feed
that never mixes with it. Admins get a contact on every building and parking
facility, shown with a ready-to-send email link next to each report so they can
pass the problem on; the app itself sends no email. Finally, buildings gain a
proper door-access schedule (open to all, 49er ID needed, or locked) that
follows term, break and holiday dates and that the admin can edit without a
deploy, and Near Me ranking uses it instead of a single typical open and close
time. A small "directions" helper that Group B's Directions button needs ships
first because it blocks them.

---

## 2. What already exists, read in full before this was written

Facts that shape the tasks, and every place a settled doc no longer matches the
code (the **Conflicts** table below). None of the conflicts is silently
resolved: each has a decision in section 4.

- `resources/models.py`
  - `NotificationState` (OneToOne to User, `notifications_seen_at`) is the only
    read state. `Notification` has `user`, free-text `type`, `message`,
    `link_url`, `created_at`. No channel or category column.
  - `Event.Status` is `active` / `archived` / `cancelled`. `archived` is only ever
    written by `events.archive_events_created_by` (a creator left the club); no
    code sets it when an event ends. `complete_past_events` flips
    *registrations*, never the event.
  - `Building` and `ParkingFacility` have no contact fields. `Building` has
    `typical_open_time` / `typical_close_time`; `ParkingFacility` has neither.
  - There is no `BuildingAccessWindow`, `CalendarPeriod`, directions helper or
    `.ics` code anywhere (grepped).
- `resources/events.py` — `visible_events_for(user)` is the single visibility
  rule; everything else filters on top of it. `register_for_event` treats an
  event as over when `end_time <= now`; `complete_past_events` uses
  `end_time < now`.
- `resources/event_views.py` (Group B) — `events_list` already has a `?past=1`
  toggle and **excludes `archived` events outright** (`.exclude(status=ARCHIVED)`)
  before anything else, so an archived event is unreachable from the Events tab
  whether past or not. Past/not-past is filtered inline with
  `end_time__gte=now`.
- `resources/views.py` — `map_payload()` shows only `ACTIVE` events with a
  building starting in the next 7 days. `near_me` returns `is_closed` per row.
  `campus_map` and `near_me` are Group B's views; `map_payload` has been edited by
  Group A before (Phase 14), so additive keys here follow that precedent.
- `resources/student_views.py:notifications_view` (Group B) lists *every*
  `Notification` for the user and resets `notifications_seen_at` on GET.
  `resources/templatetags/notification_extras.py:unread_notification_count`
  counts every `Notification` newer than `notifications_seen_at`.
- Notification `type` values in use: `waitlist` (waitlist promotion and
  officer admit), `event_cancelled`, `event_removed`, `session_reminder`,
  `club_removed`, `club` (used for **two different meanings**: "nominated as
  president" in `clubs.py` and "awaiting admin approval" in seed data),
  `club_approved`, `president_nominated`, `report`, and `tip`. `tip` exists only
  as seeded rows ("Your tip on Belk Plaza was added.") in `seed_demo_data.py` and
  `seed_demo_expansion_data.py`; no application code writes it.
- `resources/ranking.py` — `is_closed(resource, now_time)` uses only the
  **resource's** `typical_open_time` / `typical_close_time`; the building is never
  consulted. `closed_penalty` = `CLOSED_PENALTY` (20). Hours that run past
  midnight (close earlier than open) and equal times (24 h) are handled.
- `resources/access_schedule_data.py` (Group C data) — windows are given as lists
  of Python weekday numbers (`[0,1,2,3]`, `[4]`, ...), only `open` and
  `id_required` are listed (anything not covered is `restricted`), 36 seeded
  buildings have a page row, 18 do not (`SEEDED_NOT_ON_ACCESS_PAGE`). Calendar
  periods carry a `confirmed_for_access` boolean. `CALENDAR_SOURCE_URL` has a
  TODO naming the 2025-26 page.
- `resources/seed_demo_expansion.py` — `_contacts` already fills
  `contact_name` / `contact_email` / `contact_phone` once the fields exist, using
  `_apply_fields`, which **overwrites** any differing value on every run.
  `test_seed_expansion.py::test_every_building_has_a_contact` is skipped until
  `Building.contact_email` exists; `test_every_category_has_a_club` needs
  `Club.category` (Phase 18, not this plan) and stays skipped.
- Migrations: the working tree's highest is `0014_study_sessions` (depends on
  `0013_tip_overhaul`, the fix from PR #63). `test_migration_graph.py` fails if a
  second leaf appears.
- CI: `black --check`, `ruff check` (line length 100, py312), `pytest` on Postgres.

### Conflicts between settled docs and the code

| # | Settled text | What the code says | Handled in |
|---|---|---|---|
| C1 | Phase 11 task 8: `notifications_seen_at` "on the user profile" | It lives on `NotificationState`, deliberately not on `StudentProfile` (whose `student_id` is required and unique, so a row cannot exist for a staff account). | Treated as `NotificationState`. No change. |
| C2 | Phase 11 task 7: Updates = "admissions, promotions, cancellations" | Nine live `type` values, one of which (`club`) has two meanings, plus legacy `tip` rows. "Admissions/promotions/cancellations" names three of them at most. | D1, T7 |
| C3 | Phase 11 task 3: "Past **and archived** events are a query (`end_time` earlier than now)" | `archived` is a status set when a creator leaves, unrelated to time; an ended event is still `active`. Group B's Events tab already hides `archived` entirely and already has a `?past=1` toggle rather than a separate tab. | D2, T3 |
| C4 | Phase 13 task 2: `day_type` = weekday, weekend, or "a specific day" | The data needs per-weekday granularity within one schedule (Price Counseling: Mon-Thu 9-5, Fri 9-4; Waddell: Thursday opens at 9). | D8, T13 |
| C5 | Phase 13 task 1 asks Group C to record "the source URL and the date retrieved"; acceptance asks for "windows with a source URL, or an explicit 'access schedule not published' value" | `BuildingAccessWindow` as specified in task 2 has no field for either, and nothing marks a building as "not published". | D9, T13 |
| C6 | Phase 13 task 4: `access_now` returns `open` / `id_required` / `restricted` | 18 of 54 seeded buildings have no published schedule, and some also have no typical times. Returning `restricted` would fabricate a closed building and wrongly apply the penalty; returning `open` fabricates access. | D10, T14 |
| C7 | Phase 13 task 3: `CalendarPeriod` "Seeded from the Registrar's calendar" (Group A) vs task 1 loader (Group C) | Two owners for one seed. | D11, T13/T16 |
| C8 | Phase 13 acceptance: "on a holiday every building reads restricted" | `service_hours_data.py` gives some facilities (Rec Center, Atkins) their own break/holiday periods, which may be open on a university holiday. | R5; master rule kept (D12) |
| C9 | Phase 11 task 10 / Rev 3.1: "replace with real office contacts in the admin" | `_apply_fields` re-writes demo contacts on every `seed_demo --full` (every deploy runs the seed), undoing the admin's edit. | D13, T12 |
| C10 | Master "task groups" table gives ranking to Group A; `ranking.py`'s own header says "Group B" | Header is stale. | Edited here under Group A; header corrected in T15. |

---

## 3. Phased breakdown

Five phases, each one pull request, each independently deployable and testable.
Task numbers are continuous across phases so the coder and tester can cite `T7`.
Phase 1 goes first (it blocks Group B's Directions button). Phases 2, 3, 4 and 5
are independent of each other and can run in parallel branches, except that
Phases 4 and 5 each add a migration (see R1) and must be numbered in merge
order.

### Phase 1 — Directions helper (Phase 12 task 2)

**Deliverable:** a unit-tested `directions_url(lat, lng)`, and the map and Near
Me JSON carry ready-made Google and Apple URLs per place. Group B's Directions
button (Phase 12 task 1) can be built straight from the payload with no key and
no routing service.

**Tasks**

1. `[Group A]` New module `resources/directions.py`:
   ```python
   class DirectionsUrls(NamedTuple):
       google: str
       apple: str

   def directions_url(lat, lng) -> DirectionsUrls:
       """Walking-directions URLs to a destination. Origin is omitted on
       purpose: both apps then start from the user's current location.
       Raises ValueError for a non-finite, out-of-range or non-numeric
       coordinate."""
   ```
   - Google: `https://www.google.com/maps/dir/?api=1&destination=<lat>,<lng>&travelmode=walking`
   - Apple: `https://maps.apple.com/?daddr=<lat>,<lng>&dirflg=w`
   - Accepts `Decimal`, `float`, `int` or numeric `str`. Rejects `bool`, `None`,
     NaN, infinity, latitude outside -90..90, longitude outside -180..180.
   - Coordinates are rendered with exactly 6 decimal places in plain notation
     (never scientific, e.g. `0.000010` not `1e-05`), matching the models'
     `decimal_places=6`. The comma between them is literal, not encoded.
2. `[Group A]` Additive payload keys (no existing key changes):
   - every entry of `map_payload()["buildings" | "resources" | "parking"]` gains
     `"directions": {"google": str, "apple": str}`;
   - every row of the `near_me` JSON `results` gains the same `"directions"` key,
     computed from the resource's coordinates.
   `map_payload` and `near_me` are Group B's views; this is a two-line additive
   change in each, following the Phase 14 precedent for `map_payload`.

**Acceptance criteria**
- `directions_url(35.307100, -80.735200).google` equals exactly
  `https://www.google.com/maps/dir/?api=1&destination=35.307100,-80.735200&travelmode=walking`
  and `.apple` equals
  `https://maps.apple.com/?daddr=35.307100,-80.735200&dirflg=w`.
- `Decimal("35.3071")`, `35.3071`, and `"35.3071"` for latitude produce the same URL.
- A longitude of `-0.00001` renders as `-0.000010`; the character `e` never
  appears in the coordinate part of either URL for any input in the unit tests.
- Each of these raises `ValueError`: lat `91`, lat `-90.000001`, lng `180.5`,
  `float("nan")`, `float("inf")`, `None`, `True`, `"abc"`.
- Boundary values `(90, 180)` and `(-90, -180)` succeed.
- No URL contains `key=`, `apikey` or a user id (asserted in test).
- `map_payload()` building, resource and parking entries each carry a
  `directions` dict whose `google` URL contains that entry's own `lat` and `lng`
  values.
- Every `near_me` result has `directions`; the existing keys and values of the
  response (`score`, `tier`, `is_closed`, ...) are unchanged (existing tests pass
  unmodified).

---

### Phase 2 — Past events and Add to calendar (Phase 11 tasks 3 and 4)

**Deliverable:** one shared definition of "past event", a map payload that can
include recent past events, and a download and Google link that work for any
visible club event or study session.

**Tasks**

3. `[Group A]` In `resources/events.py` add:
   ```python
   def past_events_for(user, *, now=None, include_cancelled=False):
       """visible_events_for(user), narrowed to events whose end_time is
       earlier than `now`. A query, not a data move: no status is changed.
       Excludes cancelled events unless include_cancelled. Both active and
       archived events qualify (an event that already happened stays
       viewable even if its creator later left)."""

   def upcoming_events_for(user, *, now=None):
       """visible_events_for(user), status active (never archived or
       cancelled), end_time >= now."""
   ```
   - `end_time < now` is the only time test (strict), matching
     `complete_past_events`. An event with `end_time == now` is *not* past.
   - Add a module constant `PAST_EVENT_MAP_WINDOW_DAYS = 7`.
   - The existing `status != ARCHIVED` exclusion on the Events tab is **not**
     changed by this task (an archived event that has not ended stays hidden,
     reachable only by URL and by reactivation). Group B's `events_list` should
     call these two helpers instead of its inline `end_time__gte` /
     `.exclude(ARCHIVED)`; that edit is Group B's (Phase 11 task 2).
4. `[Group A]` `map_payload(..., include_past=False)`:
   - default behaviour is what it is today, plus the additive keys below;
   - with `include_past=True`, `events` additionally contains events from
     `past_events_for(viewer)` that have a building and whose `end_time` is within
     the last `PAST_EVENT_MAP_WINDOW_DAYS` days;
   - **every** event entry (past or upcoming) gains `"end_time"` (ISO 8601) and
     `"is_past"` (bool); the payload gains a top-level `"include_past"` echo;
   - ordering: upcoming first by `start_time`, then past newest first.
   How the user turns it on (query param versus a client-side fetch) is Group B's
   decision; the function parameter is the contract. The viewer-visibility rule is
   inherited from `visible_events_for`, not re-implemented (members-only and
   friends-only past events stay hidden from non-members).
5. `[Group A]` New pure module `resources/calendar_links.py` (no request
   dependency except an absolute event URL passed in):
   ```python
   def event_ics(event, *, event_url: str, now=None) -> str: ...
   def google_calendar_url(event, *, event_url: str) -> str: ...
   def add_to_calendar_links(event, *, request) -> dict:
       """{"ics_url": <absolute>, "google_url": <absolute>} for templates and JSON.
       Performs no queries."""
   ```
   `.ics` rules (RFC 5545), all testable:
   - CRLF line endings, lines folded at 75 octets with a leading space, text
     escaped (`\\`, `;`, `,` and newline as `\n`);
   - `BEGIN:VCALENDAR`, `VERSION:2.0`, `PRODID:-//Campus Compass//Events//EN`,
     `CALSCALE:GREGORIAN`, one `VEVENT`, `END:VCALENDAR`; no `METHOD`;
   - `UID:event-<pk>@campus-compass` (stable, so re-importing updates rather than
     duplicates), `DTSTAMP` = now in UTC;
   - `DTSTART` / `DTEND` in UTC (`YYYYMMDDTHHMMSSZ`), so no `VTIMEZONE` block is
     needed and DST is correct by construction;
   - `SUMMARY` = title; `LOCATION` = building name, then `location_detail`, joined
     with ", " (either may be missing; for an online session with an
     `external_link` and no place, `LOCATION` is the link);
   - `DESCRIPTION` = description, then host line ("Hosted by <club name>" or
     "Study session"), then the `external_link` when present;
   - `URL` = the absolute `event_detail` URL;
   - `STATUS:CANCELLED` when `event.status == cancelled`, else `STATUS:CONFIRMED`;
   - **no `ORGANIZER`, no attendee, no email address of any user** (privacy).
   Google link: `https://calendar.google.com/calendar/render?action=TEMPLATE`
   with `text`, `dates=<start>/<end>` (UTC form), `details` (description plus the
   absolute event URL, truncated to 1,000 characters), and `location`, all
   percent-encoded.
   Club may be null (study session): the host line and everything above must not
   raise when `event.club_id is None`.
6. `[Group A]` Download endpoint, new module `resources/calendar_views.py`
   (Group A, because the response format is the feature; Group B only links to it):
   `GET /events/<int:pk>/calendar.ics`, URL name `event_ics`.
   - uses `visible_events_for(request.user)`; a hidden event returns 404 (same as
     `event_detail`, no existence leak);
   - a club-less session requires sign-in: anonymous visitors get a redirect to
     the login page with `next` set (mirrors Phase 14's "share link: login
     required"); club events stay downloadable anonymously;
   - `Content-Type: text/calendar; charset=utf-8`;
     `Content-Disposition: attachment; filename="<ascii-slug>.ics"` (slug of the
     title, max 60 characters, `campus-compass-event` when the slug is empty);
   - `@require_safe`; cancelled and past events are still served (the file says
     `STATUS:CANCELLED`); hiding the button is Group B's call.

**Acceptance criteria**
- Given an active event ending yesterday, `past_events_for(anon)` contains it,
  `upcoming_events_for(anon)` does not, and its `status` is still `active` after
  the call (no write).
- An event with `end_time` exactly equal to `now` is in `upcoming_events_for`
  and not in `past_events_for`.
- A cancelled event that ended yesterday is absent from `past_events_for(user)`
  and present with `include_cancelled=True`.
- An `archived` event that ended yesterday is present in `past_events_for`; an
  `archived` event that ends tomorrow is in neither helper.
- A members-only past event of a club the viewer is not in is absent from
  `past_events_for(viewer)` and present for an active member.
- A friends-only study session ended yesterday is present for its host only.
- `map_payload(viewer=None)` equals today's output apart from the new
  `end_time` / `is_past` keys and `include_past: false`; no past event is in it.
- `map_payload(include_past=True)` includes a past event ended 3 days ago with
  `is_past: true` and excludes one ended 8 days ago and a cancelled one.
- `event_ics` for a club event starting 2026-10-20 14:00 America/New_York
  contains `DTSTART:20261020T180000Z` and `DTEND` computed from `end_time` in UTC;
  for an event on 2026-11-02 14:00 local (after the DST change) it contains
  `T190000Z`.
- A title of `Chess, "Open" Night; bring boards` followed by a newline and
  `second line` is escaped: the `SUMMARY` line contains `\,` and `\;` and no raw
  newline, and every physical line is at most 75 octets and ends with CRLF.
- For a study session (`club=None`) with `building=None`, `location_detail=""`
  and an `external_link`, `event_ics` does not raise, has `LOCATION:` equal to the
  link and no `ORGANIZER`.
- `UID` is identical across two calls; `DTSTAMP` follows the `now` argument.
- `STATUS:CANCELLED` appears for a cancelled event and `STATUS:CONFIRMED` for an
  active one.
- `google_calendar_url` parses (via `urllib.parse`) to host `calendar.google.com`,
  `action=TEMPLATE`, `dates` of the form `20261020T180000Z/20261020T190000Z`, and a
  `details` value of at most 1,000 characters even for a 5,000-character
  description.
- `GET /events/<pk>/calendar.ics` for a visible club event returns 200, the
  `text/calendar` type, an attachment disposition ending `.ics`, and a body
  that begins `BEGIN:VCALENDAR\r\n`.
- The same URL for a members-only event as a non-member returns 404; for a
  club-less session as an anonymous visitor returns 302 to the login URL; for a
  nonexistent pk returns 404.
- `add_to_calendar_links` runs zero database queries (so a 20-event page does not
  gain queries).

---

### Phase 3 — Updates versus tips (Phase 11 task 7)

**Deliverable:** the bell's list and badge count only Updates, and tips are
available as their own newest-first feed as JSON, with no read state of its own.
No tip row, and no notification of type `tip`, can reach the Updates list.

**Tasks**

7. `[Group A]` In `resources/notifications.py` (Group A's module) add:
   ```python
   # Types that belong to the tips feed, never to Updates. A Tip is a row in
   # resources.Tip, not a Notification; "tip" survives only as legacy/seed rows.
   TIP_NOTIFICATION_TYPES = frozenset({"tip"})

   def updates_for(user) -> "QuerySet[Notification]":
       """The user's Updates, newest first: every Notification whose type is not
       in TIP_NOTIFICATION_TYPES. Ordered (-created_at, -id) like the bell page."""

   def unread_updates_count(user) -> int:
       """Updates newer than NotificationState.notifications_seen_at (all of
       them when the user has no state row). Anonymous users get 0."""
   ```
   - `notify()` raises `ValueError` (message names the tips feed) if called with a
     type in `TIP_NOTIFICATION_TYPES`, so a future caller cannot silently write a
     row that no list will ever show.
   - There is **one** read state. `unread_updates_count` reads the existing
     `NotificationState.notifications_seen_at`; nothing new is stored. The tips
     feed has no unread count (see D3).
   - Two one-line wiring edits in Group B files, made in this PR so there is no
     window where the badge counts tips:
     `notification_extras.unread_notification_count` delegates to
     `unread_updates_count`, and `student_views.notifications_view` builds its
     queryset from `updates_for(request.user)`. Everything else in those files is
     untouched (D4).
   - Seed and test follow-through:
     `test_bell_shows_a_small_unread_badge_for_the_first_three_accounts` must count
     via `unread_updates_count`, and each of the three demo accounts must still show
     1 to 3 Updates after the change (adjust `EXTRA_NOTIFICATIONS` `hours_ago` if a
     demo account's only recent row is a `tip`).
8. `[Group A]` Tips feed. In `resources/tips.py`:
   ```python
   TIPS_FEED_DEFAULT_LIMIT = 20
   TIPS_FEED_MAX_LIMIT = 50

   def tips_feed(*, viewer=None, tip_types=None, building_id=None,
                 resource_id=None, before=None, limit=TIPS_FEED_DEFAULT_LIMIT,
                 now=None) -> dict:
       """Active, unexpired tips (Tip.objects.active) newest first, with a
       (created_at, id) cursor like the bell page. Plain JSON-serialisable."""
   ```
   Returned shape (the JSON contract, also the HTTP body):
   ```json
   {
     "as_of": "2026-10-20T14:02:11-04:00",
     "items": [
       {
         "id": 41,
         "tip_type": "issue",
         "tip_type_label": "Issue",
         "text": "Left elevator out of service",
         "floor_room": "2nd floor",
         "availability_signal": null,
         "resource": {"id": 7, "name": "Atkins - Quiet Floor"},
         "building": {"id": 3, "name": "Atkins"},
         "author": "test-0004",
         "created_at": "2026-10-20T13:10:00-04:00",
         "expires_at": "2026-10-24T13:10:00-04:00",
         "confirm_count": 3,
         "resolved_count": 0,
         "my_vote": "confirm"
       }
     ],
     "has_more": true,
     "next_before": 41
   }
   ```
   - `resource` / `building` are `null` when the tip has none; `my_vote` is
     `null` for anonymous viewers or no vote; `expires_at` is `null` for tips that
     never expire; `availability_signal` is `null` unless `tip_type` is
     `availability`.
   - `author` prints exactly what the resource detail page already prints for a
     tip author (the coder must read `resource_detail.html` and mirror it); it never
     contains an email or full name.
   - Filters: `tip_types` (iterable of `Tip.TipType` values), `building_id`,
     `resource_id`. An unknown tip type raises `ValidationError` (message lists
     the valid types), not an empty result.
   - Counts come from one annotated query (no per-row queries); `my_vote` from one
     extra query for the page's tip ids.
   - A tip with `status="resolved"` or past `expires_at` is never returned
     (reuse `Tip.objects.active()`; do not re-derive).
9. `[Group A]` HTTP exposure, in a new `resources/feed_views.py`:
   `GET /api/tips/feed/`, URL name `tips_feed`, `@require_safe`, anonymous
   allowed (tips are already publicly readable on resource pages). Query
   parameters: `type` (repeatable), `building`, `resource`, `before`, `limit`.
   Bad input returns 400 `{"error": "<plain-language message>"}`; never a 500 or
   a stack trace. Response body is the shape above.

**For Group B (written down now so it is not rediscovered)**
- Updates page: `updates_for(user)`; bell badge: `unread_updates_count(user)`.
  Opening the Updates page still sets `notifications_seen_at` to now (unchanged).
- Tips feed on Explore: `fetch('/api/tips/feed/?type=issue&type=heads_up')`.
  Empty state is `items: []` with HTTP 200 and must read differently from an
  error (non-200). Show `as_of` so staleness is knowable. Load older with
  `before=<next_before>`.
- The only source of "Updates" content is `updates_for`; do not filter by type in
  a template.

**Acceptance criteria**
- A user with 3 notifications of types `waitlist`, `event_cancelled`,
  `club_approved` and 2 of type `tip`: `updates_for(user)` returns exactly the
  first three, newest first; the `Notification` count is still 5 (nothing deleted).
- `unread_updates_count`: with no `NotificationState` row it is 3; after setting
  `notifications_seen_at` to just after the newest of the three it is 0; a `tip`
  row created later does not raise it.
- `unread_updates_count(AnonymousUser())` is 0.
- `notify(user=u, type="tip", message="x")` raises `ValueError` and creates no row.
- `notifications_view` for that user renders 3 rows, none containing a `tip`
  message, and still resets `notifications_seen_at`.
- No model or migration is added for this phase (`makemigrations --check` clean);
  grep shows no second `*_seen_at` field.
- `tips_feed()` returns only tips with `status="active"` and `expires_at` null or in
  the future: a seeded set containing an expired, a resolved and 2 active tips
  returns exactly the 2 active ones, newest first.
- `tips_feed(tip_types=["issue"])` returns only issue tips; `["bogus"]` raises
  `ValidationError`.
- Pagination: with 45 active tips, `limit=20` returns 20 and `has_more` true;
  calling with the returned `next_before` returns the next 20 with no overlap and
  no gap; a third call returns 5, `has_more` false.
- Query count for a page of 20 is constant (asserted with
  `django_assert_max_num_queries(4)`) regardless of how many tips exist.
- `GET /api/tips/feed/?limit=1000` clamps to 50; `?limit=abc` and
  `?before=abc` return 400 with a plain-language `error`; `?type=bogus` returns 400.
- Anonymous GET returns 200 with `my_vote: null` on every item; signed in with a
  `confirm` vote on tip 41, item 41 has `my_vote: "confirm"`.
- The feed JSON contains no key named `email`, and `author` is never an email
  address.
- `tips_feed` never returns a `Notification`: creating 5 `type="tip"` notification
  rows does not change `items`.

---

### Phase 4 — Contacts and the report queue (Phase 11 task 9)

**Deliverable:** every building and parking facility can carry a contact, and the
admin report queue shows the target's contact and a prefilled `mailto:` link. No
email is sent by the app.

**Tasks**

10. `[Group A]` Migration (the next free number after the live leaf; expected
    `0015`, see R1) adding to **both** `Building` and `ParkingFacility`, with
    exactly these names (the demo seeder already writes them):
    - `contact_name = CharField(max_length=200, blank=True)`
    - `contact_email = EmailField(blank=True)`
    - `contact_phone = CharField(max_length=30, blank=True)`
    No default other than empty string, no backfill, no `RunPython`. Both admin
    forms already use all fields; add only `contact_email` to each `list_display`.
    A resource has no contact fields of its own and uses its building's.
11. `[Group A]` New `resources/contacts.py`:
    ```python
    class TargetContact(NamedTuple):
        target_label: str        # "Atkins", "Lot 5", "Student Union Theater"
        name: str
        email: str
        phone: str
        source: str              # "building" | "parking" | "resource_building" | "none"

    def contact_for_target(target_type: str, target_id: int) -> TargetContact | None:
        """The contact for a Report-style (target_type, target_id).
        building -> that Building; parking -> that ParkingFacility; resource ->
        its building's contact (source "resource_building"), or an empty
        contact (source "none") for a standalone resource. None when the target
        row no longer exists."""

    def report_mailto(contact: TargetContact, description: str, *, reported_on) -> str:
        """mailto: link, '' when contact.email is blank."""
    ```
    `mailto:` rules: `mailto:<email>?subject=<q>&body=<q>`; subject
    `Campus Compass report: <target_label>`; body = the report description, a blank
    line, `Reported through Campus Compass on <YYYY-MM-DD>.`; both values
    percent-encoded with `urllib.parse.quote(..., safe="")` so a CR, LF, `&` or `?`
    in a report cannot inject a header or a second parameter; description truncated
    to 1,500 characters (with an ellipsis) before encoding; the reporter's username
    and email are **never** included.
    Admin: `ReportAdmin` gains read-only columns `target_contact` (name, email,
    phone; or "No contact on file"; or "Target no longer exists") and
    `contact_email_link` (an HTML `mailto:` anchor built with `format_html`, or
    "-"). Both also appear on the report change form. Queries stay constant:
    resolve targets for the page's rows with at most 3 bulk lookups (one per target
    type), never one per row.
12. `[Group A]` Seed (same PR, per Phase 15): change `ExpansionSeeder._contacts`
    to **fill a contact only when all three fields are blank** (a value an admin
    set is never overwritten; changed from per-field fill on owner decision, see
    D13); confirm `test_every_building_has_a_contact` now runs (it
    un-skips itself once the field exists) and passes; add
    `test_every_parking_facility_has_a_contact` and
    `test_a_contact_edited_in_admin_survives_a_reseed`. `test_every_category_has_a_club`
    stays skipped (needs `Club.category`, not this plan).

**Acceptance criteria**
- `Building` and `ParkingFacility` have `contact_name`, `contact_email`,
  `contact_phone`; a freshly created row has all three `""`; `full_clean()` rejects
  `contact_email="not-an-email"`.
- After `seed_demo --full` on an empty database, `Building.objects.filter(contact_email="")`
  and the same for `ParkingFacility` are both empty; a second run changes no row.
- A contact edited in the admin to `real@uncc.example` is still that value after
  re-running `seed_demo --full`, and a contact left blank is filled.
- Plain `seed_demo` (no `--full`) is unchanged: contacts blank, no error.
- `contact_for_target("resource", id)` for a resource in Atkins returns Atkins'
  contact with `source == "resource_building"`; for a standalone resource returns
  `source == "none"` and `report_mailto` returns `""`; for a deleted target returns
  `None`.
- For a report whose description contains `&`, `"`, a newline and `?x=1`, the
  mailto link contains `%26`, `%22`, `%0A`, `%3F`; `urllib.parse.parse_qs` of the
  link's query yields exactly the keys `subject` and `body`, and `body` starts with
  the original description text.
- A 5,000-character description yields a link under 2,000 characters.
- The admin report list for 25 reports across 3 target types renders with a
  constant number of queries (asserted; not 25 contact lookups) and shows each
  target's contact; a report on a building with a blank contact shows "No contact
  on file" and no link, not an error.
- A report whose target was deleted renders "Target no longer exists" and the page
  returns 200.
- Submitting a report and resolving it sends no email: `django.core.mail.outbox`
  is empty throughout the tests; no `send_mail` / `EmailMessage` import exists in
  the diff.
- Neither `map_payload()` nor any student-facing JSON gains a `contact_*` key
  (asserted by test).

---

### Phase 5 — Building access and open-now (Phase 13 tasks 2, 3, 4)

**Deliverable:** buildings have admin-editable access windows and calendar
periods, `access_now` answers "can I get in right now, and does that change
soon", and Near Me uses it. Group C loads the real data afterwards through the
interface defined here; this phase is fully testable with in-test fixtures.

**Tasks**

13. `[Group A]` Models and migration (next free number after Phase 4's; expected
    `0016`, see R1), in `resources/models.py`:

    `BuildingAccessWindow`
    - `building` FK(Building, CASCADE, `related_name="access_windows"`)
    - `schedule_type`: `term` / `break`
    - `day_type`: `weekday`, `weekend`, or one of `monday` ... `sunday` (a specific
      day, per D8). A specific day outranks `weekday` / `weekend` for that day.
    - `start_time`, `end_time` (`TimeField`); `end_time > start_time` enforced by a
      `CheckConstraint` and `clean()`. A window cannot cross midnight; a facility
      open overnight needs two rows, and no current data needs one.
    - `access_level`: `open` / `id_required` / `restricted`
    - `note = CharField(max_length=200, blank=True)` (e.g. "closed noon to 1pm")
    - `UniqueConstraint(building, schedule_type, day_type, start_time)`; `clean()`
      rejects overlap within one (building, schedule_type, effective day).
    - `ordering = ["building", "schedule_type", "day_type", "start_time"]`

    `CalendarPeriod`
    - `name`, `kind` (`break` / `holiday`), `start_date`, `end_date` (inclusive,
      `end_date >= start_date` by `CheckConstraint`), `source` (`CharField(300,
      blank=True)`), `unconfirmed` (`BooleanField(default=False)`)
    - `UniqueConstraint(name, start_date, end_date)`
    - Overlapping periods are allowed (precedence resolves them).

    `Building` gains (D9; additive, defaults keep every existing row valid):
    - `access_schedule_status`: `unknown` (default) / `published` /
      `own_page` / `not_published`
    - `access_source_url = URLField(blank=True)`
    - `access_retrieved_on = DateField(null=True, blank=True)`

    Admin: `BuildingAccessWindow` as a tabular inline (extra=0) on `BuildingAdmin`;
    `CalendarPeriodAdmin` with `list_display` (name, kind, start_date, end_date,
    unconfirmed), `list_filter` (kind, unconfirmed), `date_hierarchy =
    "start_date"`, ordering by `start_date`. No caching anywhere: an admin edit
    takes effect on the next request with no deploy.

14. `[Group A]` New module `resources/access.py` (domain logic, no request or
    template imports):
    ```python
    ACCESS_CHANGE_SOON_MINUTES = 30        # master plan: "within 30 minutes"
    ACCESS_LOOKAHEAD_DAYS = 7              # how far to search for next_change_at
    APPLY_UNCONFIRMED_PERIODS = True       # D5

    class AccessSpan(NamedTuple):
        start: time
        end: time
        level: str
        note: str

    class AccessStatus(NamedTuple):
        level: str | None            # "open" | "id_required" | "restricted" | None (unknown)
        changes_soon: bool
        next_change_at: datetime | None   # aware; first instant the level differs
        next_level: str | None
        basis: str                   # "holiday" | "break" | "term" | "typical_hours" | "unknown"
        unconfirmed: bool            # the break basis came from an unconfirmed period
        period_name: str             # CalendarPeriod.name when basis is holiday/break, else ""
        note: str                    # note of the active window, else ""
        today_windows: list[AccessSpan]   # the day's effective windows after precedence

    def access_snapshot(at=None, building_ids=None) -> AccessSnapshot: ...
    def access_now(building, at=None, *, snapshot=None) -> AccessStatus: ...
    def access_status_payload(status: AccessStatus) -> dict: ...
    ```
    Rules:
    1. `at` is an aware datetime (default now); it is converted to
       `America/New_York` local time before any comparison. A naive datetime
       raises `ValueError`.
    2. **Precedence on the local date**: any `holiday` period covering the date
       wins; else any `break` period; else `term`. Period dates are inclusive.
    3. **Holiday**: `level = "restricted"` for every building, all day, whether or
       not the building has windows (master rule; see R5).
    4. **Break**: use the building's `break` windows. If the building has windows
       but none of schedule_type `break`, use its `term` windows and set
       `basis = "term"` (D6-equivalent safe default, listed under D5). If the period
       is `unconfirmed` and `APPLY_UNCONFIRMED_PERIODS` is true, the break windows
       apply and `unconfirmed = True`; if false, the date is treated as `term`.
    5. **Matching a window**: the weekday number 0-6 of the local date picks the
       specific-day rows first; if none exist for that day, the `weekday` /
       `weekend` rows. Intervals are half-open `[start, end)`. Time not covered by
       any window is `restricted` (that is how the source page defines it).
    6. **No windows at all** for the building (neither type): fall back to
       `typical_open_time` / `typical_close_time` with the same semantics as
       today's `ranking.is_closed`: inside is `open`, outside is `restricted`,
       close earlier than open means past midnight, equal times mean always
       open; `basis = "typical_hours"`. If either time is blank: `level = None`,
       `basis = "unknown"`, `changes_soon = False` (D10).
    7. `changes_soon` is true when the level differs at any window boundary in
       `(at, at + 30 minutes]` (exactly 30 minutes counts). A boundary between two
       adjacent windows with the same level is not a change.
       `next_change_at` / `next_level` search up to `ACCESS_LOOKAHEAD_DAYS`,
       including date changes (a holiday or break starting tomorrow counts).
    8. Efficiency: `access_snapshot` loads, in at most two queries, the calendar
       periods overlapping the lookahead range and the windows for the given
       `building_ids` (all buildings when `None`). `access_now(building, at)` with
       no snapshot builds one for that building alone (2 queries).
    `ranking.is_closed`'s interval logic moves to a shared helper in `access.py`
    (`inside_typical_hours(opens, closes, t)`) and `ranking.is_closed` calls it, so
    there is one implementation. Its signature and results do not change.

15. `[Group A]` Wire into `resources/ranking.py`:
    - `rank_resources` builds one `access_snapshot(now, building_ids)` for all
      candidate resources' buildings.
    - A resource **with a building**: `closed` is true when the building's
      `AccessStatus.level == "restricted"`, **or** the resource's own typical hours
      (if set) say closed (D7). `id_required` and `None` (unknown) never penalise.
    - A **standalone** resource: unchanged; only its own typical hours.
    - `closed_penalty` is `CLOSED_PENALTY` and is applied only for those `closed`
      cases. The `score()` formula and weights are untouched.
    - `RankedResource` gains `access_level: str | None` and
      `access_changes_soon: bool`; `is_closed` stays and now means "penalised".
    - `near_me` JSON rows gain `"access_level"` and `"access_changes_soon"`
      (additive; `is_closed` kept).
    - Correct the stale "Group B" header to Group A (C10).
16. `[Group A]` Map payload and loader contract:
    - `map_payload()` building entries gain `"access": access_status_payload(...)`
      (times as ISO strings, `today_windows` as `[{"start","end","level","note"}]`)
      and the payload gains `"access_as_of"` (ISO now) so staleness is knowable.
      Existing keys unchanged; the free-text `hours` is untouched.
    - **Loader interface only (Group C implements it, in `resources/access_loader.py`;
      not written here):**
      ```python
      def load_access_schedule(*, schedules, periods, source_url, retrieved_on,
                               status="published", replace=False, stdout=None) -> dict:
          """schedules: ACCESS_SCHEDULES-shaped rows (seed_name, term, break;
          windows given as {"days": [...], "start", "end", "level", "note"}).
          periods: CALENDAR_PERIODS-shaped rows (confirmed_for_access False
          becomes unconfirmed=True). Returns {"windows_created": n,
          "windows_skipped": n, "periods_created": n, "periods_skipped": n,
          "buildings_missing": [seed_name, ...]}."""
      ```
      Contract: buildings are matched by exact `Building.name` equal to `seed_name`;
      a row with `seed_name` of `None` is skipped; a day list equal to Mon-Fri
      becomes one `weekday` row, Sat-Sun one `weekend` row, any other set one row per
      day (specific-day). The loader sets `Building.access_schedule_status`,
      `access_source_url`, `access_retrieved_on`. It is **create-if-absent** by
      default (a building that already has windows of that schedule type is left
      alone, so admin edits survive a reseed); `replace=True` is the explicit
      override. A `CalendarPeriod` is matched on (name, start_date, end_date) and an
      existing one is never modified. Buildings with no page schedule are marked
      `own_page` (windows from the facility's page) or `not_published` explicitly by
      Group C. Everything runs in one transaction.
    - Seed (same PR, per Phase 15): `ExpansionSeeder` gets an `_access` step that
      calls `access_loader.load_access_schedule` **if that module exists**
      (guarded like the other optional sections: logged "skipped (loader not built
      yet)" otherwise), so this PR merges before or after Group C's.

**Acceptance criteria** (all dates are 2026, `America/New_York`; a "term
building" has weekday `open` 07:00-19:30 and `id_required` 19:30-22:00, no weekend
windows, and break weekday `id_required` 07:00-18:00)
- Tue 20 Oct 12:00: `open`, `basis == "term"`, `changes_soon` false.
- Tue 20 Oct 20:00: `id_required` (not `restricted`).
- Tue 20 Oct 22:00: `restricted` (upper bound exclusive); 21:59 `id_required`.
- Tue 20 Oct 19:29 is `open` and 19:30 is `id_required`; at 19:10 `changes_soon`
  is true, `next_level == "id_required"` and `next_change_at` is 19:30; at 18:59
  `changes_soon` is false; at 19:00 (exactly 30 minutes) it is true.
- `at = 2026-10-20T23:30:00Z` (UTC) is evaluated as 19:30 local and returns
  `id_required`.
- Naive datetime input raises `ValueError`.
- Sat 17 Oct 12:00: `restricted` for the term building (no weekend window).
- Wed 25 Nov 12:00 (break, not holiday): `id_required`, `basis == "break"`,
  `period_name` equals the period's name; Sat 28 Nov: `restricted`.
- Thu 26 Nov 12:00 is inside both the break (25-28 Nov) and the holiday
  (26-27 Nov): `restricted`, `basis == "holiday"`.
- Mon 7 Sep (Labor Day, holiday): every building, including one with windows
  and one with only typical times, is `restricted`.
- Tue 13 Oct 12:00 inside the unconfirmed Student Recess: break windows apply,
  `unconfirmed` true; with `APPLY_UNCONFIRMED_PERIODS = False` the term windows
  apply and `unconfirmed` is false.
- A building with term windows and no break windows, during a break: term windows
  apply, `basis == "term"`.
- Specific-day override: a building with weekday 09:00-17:00 `open` plus a Friday
  row 09:00-16:00 is `open` at 16:30 Thursday and `restricted` at 16:30 Friday.
- Adding a `CalendarPeriod(kind="holiday")` for today in the test makes
  `access_now` return `restricted` on the very next call (no cache, no deploy).
- A building with no windows and typical 08:00-17:00: 12:00 `open`,
  `basis == "typical_hours"`; 18:00 `restricted`. Typical 22:00-02:00: 23:00 and
  01:00 `open`, 12:00 `restricted`. Typical blank: `level is None`,
  `basis == "unknown"`.
- Overlapping windows in one (building, schedule, day group) fail `full_clean()`;
  `end_time <= start_time` fails at `full_clean()` and, via `bulk_create`, at the
  database; a duplicate (building, schedule_type, day_type, start_time) raises
  `IntegrityError`.
- `CalendarPeriod` with `end_date < start_date` fails at `full_clean()` and at the
  database.
- Ranking (resource in a building, tier and distance equal): at 22:30 (building
  `restricted`) its score is exactly `CLOSED_PENALTY` lower than the same resource
  at 20:00 (`id_required`); at 20:00 its score equals its score at 12:00. A
  building of unknown access applies no penalty.
- A resource with its own typical hours closed and a building `open` is still
  penalised; a standalone resource behaves exactly as before (existing
  `is_closed` and `rank_resources` tests pass unmodified).
- Ranking 100 resources across 54 buildings issues a number of queries that does
  not grow with the building count (asserted), and completes in under one second
  on the seeded dataset.
- `near_me` rows have `access_level` and `access_changes_soon`, `is_closed` still
  present.
- `map_payload()` building entries carry `access` with the keys `level`,
  `changes_soon`, `next_change_at`, `next_level`, `basis`, `unconfirmed`,
  `period_name`, `note`, `today_windows`, and the payload has `access_as_of`.
- `makemigrations --check --dry-run` is clean and `test_migration_graph.py` passes.
- After `seed_demo --full` with Group C's loader present, a second run creates no
  `BuildingAccessWindow` or `CalendarPeriod` and does not modify an admin-edited
  window (the test edits one and reseeds); with the loader absent the run succeeds
  and logs the skip.

---

## 4. Risks, unknowns and decisions

**Risks**

- **R1 Migration collision (already broke one Render deploy).** Likelihood high:
  Phases 4 and 5 each add a migration, and `origin/group-b/phase11` and
  `origin/group-b/phase10-tips-ui` exist and may add one. Impact: `migrate` refuses
  to run on Render. Mitigation: before generating *each* migration run
  `git fetch origin`, list `resources/migrations/` on `origin/main`
  (`git ls-tree origin/main resources/migrations/`) and on those two Group B
  branches; name the new file after the next free number, set its single
  dependency to the actual current leaf, and run
  `pytest resources/test_migration_graph.py` before pushing. The working tree's
  leaf at the time of writing is `0014_study_sessions`, so Phase 4's migration is
  expected to be `0015` and Phase 5's `0016`, but merge order decides, never this
  document. Whichever PR merges second renumbers and re-points its dependency.
- **R2 Group B's files are touched.** T2, T4 and T7 each make a one- or two-line
  additive edit in `views.py`, `student_views.py` and `notification_extras.py`.
  Real chance of a merge conflict with `group-b/phase11`. Mitigation: those edits
  are separate small commits; Group B can take the contract and drop the edit.
- **R3 Unconfirmed breaks.** The 12-13 Oct recess, the Thanksgiving no-classes
  dates and Spring Recess are applied as breaks without the access page
  confirming it. Impact: students may be shown "49er ID required" where a building
  is in fact term-open. Mitigation: the `unconfirmed` flag is in every
  `AccessStatus` so Group B can label it; the admin can edit it;
  `APPLY_UNCONFIRMED_PERIODS` turns the behaviour off in one line.
- **R4 Access is not service hours.** A restricted or `id_required` building can
  still contain an open food place by its own rules, and Price Counseling's
  "closed noon to 1pm" is a note, not a gap (the level reads open at noon).
  Mitigation: the "Access" wording is Group B's; `note` is exposed; a resource's
  own typical hours still penalise independently (D7).
- **R5 Holiday rule vs facility pages.** The Rec Center and Atkins publish their
  own periods and may be open on a university-closed day; the master rule shows
  them `restricted`. Impact: a wrong penalty on a few days a year. Mitigation: rule
  kept as written (D12); facility-specific overrides would need a new `holiday`
  schedule type, not built.
- **R6 Hand-written `.ics`.** Calendar apps differ in strictness. Mitigation:
  UTC-only times, CRLF, folding and escaping have unit tests; the coder opens the
  file in Apple Calendar and Google Calendar and records the result in the build
  notes, and the tester repeats it.
- **R7 Archived-but-future events are still hard to find** (reachable by URL only,
  and reactivation is officer-only). Out of this plan's scope; flagged so it is not
  mistaken for a bug in `past_events_for`.

**Unknowns**

- The exact Fall 2026 - Summer 2027 Registrar page URL (`CALENDAR_SOURCE_URL` is a
  TODO). Group C answers it before the loader's `source` strings are final; does
  not block this plan (the field is free text).
- Whether the 12-13 Oct recess actually applied the break table. Facilities could
  say; until then it is unconfirmed (D5). That date range is already past.
- Whether the owner wants an unread badge for the tips feed (D3). Blocks nothing.

**Decisions made in this planning round (owner decision; each can be overturned in
one line)**

- **D1 Updates is "every notification except tip-typed ones", not an allow-list of
  three categories.** Why: the code has nine live types (waitlist, cancellation,
  removal, reminder, club approvals, nominations, reports) that students would
  expect in the bell, and an allow-list would silently drop every type a future
  phase adds (friend requests, booking confirmations, announcements). The
  acceptance criterion ("no tip in Updates") is exactly a deny-list. Overturn:
  replace the body of `updates_for` with a `filter(type__in=...)`.
- **D2 "Past" means `end_time < now`, independent of status; `archived` stays a
  separate, time-independent status.** Past events include `active` and `archived`
  rows and exclude `cancelled` by default; an archived event that has not ended is
  not "past" and stays hidden as today. No data is moved and no status is written.
  Past events on the map are limited to the last 7 days
  (`PAST_EVENT_MAP_WINDOW_DAYS`) so the map does not fill with history. The
  existing `?past=1` toggle in Group B's Events tab is the "separate tab"; whether
  it becomes a tab is Group B's. Overturn: change `PAST_EVENT_MAP_WINDOW_DAYS`, or
  pass `include_cancelled=True` at the one call site.
- **D3 The tips feed is a query over `Tip`, exposed as a Python function plus a
  JSON endpoint `GET /api/tips/feed/`, and has no read state of its own.** Tips are
  never copied into `Notification` (that would fan out a row per student per tip).
  The single read state stays `NotificationState.notifications_seen_at` and governs
  Updates only; opening Updates does not mark tips seen, because that would need a
  second timestamp (the thing the owner ruled out). Overturn (embed in the page
  instead of an endpoint): have `map_payload` call `tips_feed()` and drop
  `feed_views.py`.
- **D4 Group A includes the two one-line wiring edits** (`notification_extras`,
  `notifications_view`) so the badge never counts tips between merges. Overturn:
  drop those two edits and make Group B's PR a required companion.
- **D5 Unconfirmed breaks are applied and flagged; a break with no break windows
  falls back to the term windows (not `restricted`).** Why: guessing "locked" for a
  library that is probably open is worse than showing term hours with
  `basis`/`unconfirmed` attached. Overturn: set `APPLY_UNCONFIRMED_PERIODS = False`
  in `access.py` (for the first part).
- **D6 `.ics` is hand-written; no `icalendar` dependency.** One `VEVENT` is all
  that is needed, and a new dependency must be flagged first. Overturn: say "use
  `icalendar`" and the coder swaps `event_ics` internals; the tests do not change.
- **D7 A resource inside a building is penalised if the building is `restricted`
  OR its own typical hours say closed; `id_required` and unknown never penalise.**
  Why: door access and a vendor's own hours are different facts (a coffee stand can
  close at 3pm inside a building open until 10pm). Overturn: building access only,
  by deleting the OR clause in `rank_resources`.
- **D8 `day_type` has nine values** (`weekday`, `weekend`, `monday`..`sunday`),
  specific days outranking groups. Why: the real data needs per-day rows (C4).
  Overturn: not recommended; the loader would otherwise have to collapse Price
  Counseling's Friday.
- **D9 Three additive `Building` fields** (`access_schedule_status`,
  `access_source_url`, `access_retrieved_on`), because the master acceptance needs
  "a source URL or an explicit not-published value" and nothing in the specified
  models can hold it. This is a data-model change beyond the master task text.
  Overturn: delete the three fields, put `source_url` / `retrieved_on` on
  `BuildingAccessWindow`, and represent "not published" as no windows plus a note
  in `Building.hours`; the master acceptance wording must then change.
- **D10 `access_now` may return `level=None` ("unknown")**, a fourth state beyond
  the master plan's three, when a building has neither windows nor complete typical
  times. Why: returning `restricted` would penalise 18 buildings for being
  unpublished, and `open` would assert access nobody published. Group B should
  render it as "Access schedule not published" (the master acceptance wording).
  Overturn: map `None` to `"open"` in `access_now`'s last branch.
- **D11 Group C's loader owns both windows and calendar periods** (task 1), not a
  separate Group A seed of `CalendarPeriod`; Group A supplies the models and the
  loader contract. Overturn: Group A writes the calendar-period half of the loader.
- **D12 The master holiday rule stands** (every building `restricted` on a
  `holiday` period), despite R5.
- **D13 The contacts seed fills all-blank contacts only**, so an admin's real
  contact survives every deploy. *Changed on owner decision (was "fills blank
  fields"): a contact is filled only when contact_name, contact_email and
  contact_phone are all blank; if any has a value, all three are left alone.*
  Overturn: revert to per-field filling in `_fill_contact_if_all_blank`, or revert
  T12's `_contacts` change (the demo values then re-assert themselves on each
  deploy).

**Decisions needed from the owner that block approval**

- None are blocking: every item above has a default. The two that go beyond the
  master text for a model Group A owns are **D9** (three `Building` fields) and
  **D10** (a fourth `unknown` access state); if either is wrong, say so before
  Phase 5 starts, because Group B and Group C code against them.

---

## 5. Out of scope

- Every template, page, button, label and visual: Updates page, tips-feed page and
  bell, Directions button, past tab, Add-to-calendar buttons, access status text
  ("Open to all until 7:30pm, 49er ID until 10pm"), the "Access" (never "Hours")
  wording, the changes-soon label, the dark theme (Group B).
- The access-schedule loader and real data verification (Group C, Phase 13 task 1),
  and the content of the "(demo)" contacts (Phase 11 task 10, already merged).
- In-app routes, a routing provider or any API key (Phase 9 stretch).
- Any email: no sending, no SMTP setting, no templates; the `mailto:` link is the
  whole feature.
- Showing contacts to students, or putting them in any public JSON.
- A read state for tips, a tips unread badge, push notifications, or deleting
  legacy `type="tip"` notification rows.
- Moving or archiving events when they end, a scheduler for any command, and any
  change to `complete_past_events`, `archive_events_created_by` or
  `reactivate_event`.
- `Club.category` and every other Phase 18 field; `test_every_category_has_a_club`
  stays skipped.
- Bookable study rooms (Phase 16), which depend on these windows later.
- Facility-specific holiday overrides (R5), service hours for food places
  (`service_hours_data.py` is Group C's), and extending `check_seed_drift`
  (Group E, Phase 18 task 11).
- Reformatting or restructuring any file beyond the edits named above.

---

## 6. Handoff to the coder

Start with Phase 1 (T1-T2): it is the smallest, blocks Group B's Directions
button, and exercises the full lint/test/CI path. Then Phases 2 and 3 in either
order; Phases 4 and 5 last (they carry migrations).

Read first, in this order: `docs/pipeline/shared/01-plan.md` Phases 11-13 and the
Revision 3.1 addendum; this plan's section 2 (what exists, and the conflicts
table); `resources/events.py` (`visible_events_for`); `resources/ranking.py`;
`resources/access_schedule_data.py` (the real window shapes the model has to hold);
`07-phase14-group-a-plan.md` and `08-phase14-group-a-build-notes.md` for the house
style (message constants in `models.py` when `clean()` needs them, a
`clean()`/`save()` mirror for permanent invariants, one new test file per phase,
for example `test_phase11_group_a.py` and `test_phase13_access.py`, so the end of
`tests.py` does not conflict).

For every PR run the full CI trio locally (`black --check`, `ruff check`, `pytest`
on Postgres), plus `manage.py check`, `makemigrations --check --dry-run`,
`seed_demo --full` twice (idempotent) and `check_seed_drift`. Do not report a
criterion as done without a test that names it.

The single most important thing not to get wrong: **a tip, or any notification of
a tip type, must be impossible to see in Updates by construction, and `access_now`
must never invent a closed or open building it has no data for.** Both fail toward
saying less: Updates filters at the one query everything uses (`updates_for`), and
an unpublished building reports `level=None` instead of `restricted`, so ranking
applies no penalty. If a test for either is awkward to write, that is a sign the
code path has two sources of truth; fix the code, not the test.
