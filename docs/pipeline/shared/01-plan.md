# Campus Compass — Build Plan (revision 2)

> Supersedes revision 1. Phases renumbered. Buildings, parking, club membership,
> and event registration have been folded in; Group A tasks 3–5 from revision 1
> are absorbed into Phases 2 and 6 below.
>
> Visual reference for every feature in this plan:
> `docs/pipeline/shared/mockups/design-reference.html` — open it in a browser.

## 1. Project summary

Campus Compass is an installable web app that helps UNC Charlotte students find
places on campus worth going to right now — somewhere to sit out of the weather,
food, a quiet spot to study, parking, a vending machine, or a club event. Campus
buildings and the resources inside them both appear as icons on a map; tapping a
building opens a panel listing everything it contains.

Its distinguishing feature is **Near Me**, a weighted ranking function that scores
nearby resources against category priority, walking distance, and availability
reported by other students. That ranking, not the map, is the project's
computational component.

Registered clubs can post events tied to a location, with registration,
capacity and waitlists. A small team of six builds it as a single-deployment
Django application on Render.

## 2. Tech stack

| Choice | Decision | Why | Rejected |
|---|---|---|---|
| Language | Python | Whole team already knows it | Java; and writing in Python then machine-translating to Java, which does not survive contact with a framework |
| Backend | Django | Admin panel, auth and ORM cover club approval, test accounts and the report queues without custom work | Flask, FastAPI |
| Database | PostgreSQL 18 | Native Django support; Render's free tier is Postgres | MariaDB |
| Frontend | Django templates + Leaflet.js | Team's JS comfort is mixed; no build step, no npm | React SPA |
| Map tiles | Leaflet + OpenStreetMap | No API key, no billing account, nothing to rate-limit mid-demo | Google Maps JS API |
| Hosting | Render, single service | No DevOps specialist on the team | AWS |
| Time zone | `USE_TZ = True`, `TIME_ZONE = "America/New_York"` | Stored UTC, displayed Charlotte time, DST handled | Naive datetimes |
| Quality | Black, Ruff, pre-commit, GitHub Actions | Six people on six machines | Unenforced style guide |
| Testing | pytest + pytest-django | Less boilerplate, clean CI integration | Django's default runner |

One-way doors: language, framework, database. Everything else is reversible.

## 3. Task groups

| Group | Owns |
|---|---|
| **A** | Models, business logic, ranking algorithm, event backend, occupancy simulation |
| **B** | Leaflet map, all UI templates, Events tab, notification bell |
| **C** | All seed data, import scripts, admin data-entry tooling, distance calculation |
| **D** | Club registration, membership, roles, reports, rate limiting |
| **E** | Lint, CI, tests, agent pipeline, deployment, releases, onboarding docs |

Event **backend** logic sits with Group A; the Events **tab and UI** sit with
Group B. Group D owns clubs and membership only.

---

## 4. Phases

### Phase 1 — Foundation `COMPLETE`
Django project on Render with Postgres, `Category` and `Resource` models,
`categories` as a many-to-many from the first migration, case-insensitive unique
constraint on `Category.name`, lint and CI in place.
Live at `https://campus-compass-hz5d.onrender.com`.

---

### Phase 2 — Places: buildings, parking, and real data
**Deliverable:** the database holds real UNCC buildings, parking facilities and a
starter set of resources, all visible and editable in the Django admin.

**Tasks**
1. `[Group A]` `Building` model — `name`, `campus_number`, `latitude`,
   `longitude`, `building_type`, `hours` (free text), optional
   `typical_open_time` / `typical_close_time`, `description`, `photo`,
   `arcgis_objectid`, `cafm_num`, `last_synced_at`.
2. `[Group A]` Add nullable `building` FK to `Resource`. Null means the resource
   stands alone (an outdoor bench, a standalone lot) and keeps its own pin.
   Add `typical_open_time` / `typical_close_time` to `Resource` as well.
3. `[Group A]` Add `icon_key` and `rank_tier` to `Category`.
4. `[Group A]` `ParkingFacility` model — `name`, `facility_type` (deck or lot),
   `permit_type`, `total_spaces` (nullable: null means availability is not
   tracked), `occupied_spaces`, `rate_details`, `latitude`, `longitude`,
   `arcgis_objectid`, `last_synced_at`.
5. `[Group C]` Hand-curated seed file for buildings. Coordinates read from the
   public campus map. Scope is the buildings students actually navigate by —
   academic, administrative, major student services, athletics — not every shed
   and utility structure. Target 30–40 entries, not the full campus.
6. `[Group C]` Seed parking facilities, including surface lots. Rate text for
   visitor parking: `$5 first hour, $2 each additional hour, $15 max daily,
   $20 lost ticket fee, per visit. Rates subject to change.`
7. `[Group C]` Seed categories with tiers: rest and shelter `rank_tier 1`;
   food and vending `rank_tier 2`; quiet study, charging and parking
   `rank_tier 3`.
8. `[Group C]` Seed an initial set of resources across several buildings,
   including vending and charging spots the team has personally seen, plus at
   least three resources with no building, to exercise the standalone path.
9. `[Group A]` Register everything in the Django admin. Resource, building and
   parking facility creation forms use a click-on-a-map widget to capture
   latitude and longitude rather than typed coordinates (extended to parking
   facilities by owner decision after the initial build, for consistency —
   all three models share the same coordinate-entry problem).

**Acceptance criteria**
- `/admin/` lists Building, Resource, Category and ParkingFacility.
- At least 30 buildings, 10 parking facilities and 25 resources are present
  after the seed command runs on an empty database.
- At least 3 seeded resources have a null `building`.
- Every seeded category has a `rank_tier` and an `icon_key`.
- Re-running the seed command does not create duplicate rows.
- Creating a Resource in the admin allows setting its coordinates by clicking a
  map, and the saved values match the clicked point to 5 decimal places.

---

### Phase 3 — Map and browsing  *(midterm deliverable)*
**Deliverable:** a student can open the site, see the campus map with buildings
and resources as icons, filter by category, search, and tap a building to see
what is inside it. This is what gets demonstrated at the midterm.

**Tasks**
1. `[Group B]` Leaflet map centred on campus, with OpenStreetMap tiles.
2. `[Group B]` Render building pins and resource pins from the database. Building
   pins are visibly larger. Resource pins that sit outside any building render
   smaller than in-building ones.
3. `[Group B]` Icon set, one per category, driven by `Category.icon_key`.
4. `[Group B]` Badge on a building pin showing the count of resource pins hidden
   beneath it at the current zoom.
5. `[Group B]` Tapping a building zooms the map to it and opens a scrollable
   panel listing its resources and its events for the coming week.
6. `[Group B]` Category filter chips and a free-text search bar.
7. `[Group B]` Search results grouped under their building and expandable, with
   resources that have no building in a separate section at the end.
8. `[Group C]` Straight-line distance helper (Haversine), used for the "N min
   walk" figures throughout.
9. `[Group B]` PWA manifest and service worker so the site installs to a phone
   home screen.
10. `[Group E]` Deploy and verify on Render; confirm the seeded data renders on
    the live URL, not just locally.

**Acceptance criteria**
- The live URL shows a map with at least 30 building pins and 25 resource pins.
- Selecting a category chip hides every pin not in that category; clearing it
  restores them.
- Typing a building name into search returns that building with its resources
  nested beneath it.
- Tapping a building pin opens the panel and the panel lists that building's
  resources.
- At least one building pin shows a numeric badge when zoomed out far enough to
  overlap its resources.
- The site can be installed to an iOS or Android home screen and opens
  full-screen.

---

### Phase 4 — Near Me ranking
**Deliverable:** the ranking function, reachable from the map, returning results
ordered by a weighted score rather than raw distance.

**Tasks**
1. `[Group A]` Ranking function:
   `score = (4 − rank_tier) × 10 − walk_minutes × 1.5 + availability_bonus − closed_penalty`.
   `availability_bonus` is +5 for a recent `empty` report, 0 for `moderate`,
   −8 for `full`, 0 when there is no recent report. `closed_penalty` applies when
   the current time falls outside `typical_open_time`–`typical_close_time`, and
   is skipped when those fields are blank. Weights live in one module-level
   constants block so they can be retuned without hunting through logic.
2. `[Group A]` Resources belonging to more than one category rank on their
   best (lowest) `rank_tier`.
3. `[Group B]` "Near me" control on the map — not a nav tab — that requests
   browser geolocation and shows the ranked list.
4. `[Group B]` Manual building selector shown when geolocation is denied or
   unavailable, feeding the same ranking from that building's coordinates.
5. `[Group A]` Buildings are excluded from ranking entirely; only resources rank.

**Acceptance criteria**
- With location granted, Near Me returns a ranked list and each entry displays
  its score inputs (tier, distance, availability) when expanded.
- A tier-2 resource one minute away ranks above a tier-1 resource nine minutes
  away, matching the worked example in the design reference.
- A tier-1 and a tier-2 resource at equal distance rank tier-1 first.
- With location denied, the building selector appears and produces a ranked list.
- No building ever appears in Near Me results.
- Ranking over the full seeded dataset returns in under one second.

---

### Phase 5 — Accounts and student contributions
**Deliverable:** students can sign in, leave availability reports, save
favourites, report bad information, and see notifications.

**Tasks**
1. `[Group A]` Auth using Django's built-in system. Seed clearly fictional test
   accounts — `test-0001`, "Jordan Testuser" — never real student data.
   Each test account also gets a `StudentProfile` (one-to-one with User)
   carrying a fabricated `student_id`, matching UNCC's real 9-digit format
   (starting with 8) without corresponding to any real student. This is
   separate from student ID *verification*, which stays out of scope per
   the decisions log below. (The `StudentProfile` model and seed wiring
   landed early, during Phase 2, ahead of the rest of this task.)
2. `[Group A]` `Tip` model — `user`, `resource`, `text`, `availability_signal`
   (`empty` / `moderate` / `full`), `created_at`. Tips attach to resources only,
   not to buildings.
3. `[Group A]` Wire the most recent tip's `availability_signal` into the Phase 4
   ranking, replacing the neutral default.
4. `[Group A]` `Favorite` model with `target_type` and `target_id`, supporting
   resources, buildings and parking facilities.
5. `[Group D]` `Report` model — one table with `target_type` (`building`,
   `resource`, `parking`), `target_id`, `description`, `status`
   (`open` / `in_progress` / `resolved` / `dismissed`) and `resolved_by`.
6. `[Group D]` Admin report queue with filter tabs by target type. Conflicting
   reports about the same thing are both kept and both shown; nothing is merged
   or overwritten.
7. `[Group D]` Rate limiting: a combined cap of 25 submissions per user per
   rolling 7-day window across tips, reports and club registrations, computed by
   counting existing rows rather than stored in a counter table.
8. `[Group A]` `Notification` model — `user`, `type`, `message`, `link_url`,
   `created_at`. Rolling list, no read state, no expiry.
9. `[Group B]` Notification bell: one chronological list, type indicated by
   icon, older entries loaded on scroll.
10. `[Group B]` Favourites view.

**Acceptance criteria**
- A signed-in user can submit a tip with an availability signal, and it appears
  on that resource immediately.
- A resource with a recent `full` report ranks lower in Near Me than the same
  resource with a recent `empty` report, all else equal.
- A 26th submission within a rolling 7-day window is rejected with a clear
  message naming when the user can submit again.
- Favouriting a building, a resource and a parking facility each work and all
  three appear in the favourites view.
- Two contradictory reports on one resource both remain visible in the admin
  queue as separate rows.
- The notification bell lists notifications newest first and loads older ones on
  scroll.

---

### Phase 6 — Clubs, roles and membership
**Deliverable:** clubs register, get approved, and manage their members with
ranked roles.

**Tasks**
1. `[Group D]` `Club` model with a case-insensitive unique constraint on `name`,
   `status` (`pending` / `approved` / `rejected`) and `approved_by`. A
   registration using an existing name, in any status, is rejected at the form
   with a clear error and creates no row.
2. `[Group D]` `ClubRole` — `club`, `title`, `rank` (1 president, 2 vice
   president, 3 officer, 4 treasurer, higher numbers for plain members), and
   four permission flags: `can_post_events`, `can_edit_club_info`,
   `can_manage_members`, `can_approve_members`. Roles are seeded from a fixed set
   per club; clubs do not invent their own titles.
3. `[Group D]` `ClubMembership` — `user`, `club`, `role` (nullable),
   `status` (`requested` / `active` / `removed`). One user may belong to many
   clubs.
4. `[Group D]` On club approval, a president role at rank 1 is created and
   assigned to whoever submitted the registration.
5. `[Group D]` Admin approval queue for pending clubs. Rejection records a reason
   and the club stays hidden.
6. `[Group D]` Officers may add members directly; students may also request to
   join. Any member holding `can_approve_members` may approve a request. Until a
   club has someone else with that permission, the president approves.
7. `[Group D]` Members may leave voluntarily; officers holding
   `can_manage_members` may remove them.
8. `[Group D]` Ownership transfer. A voluntary hand-off drops the outgoing
   president to plain member. A president who leaves the club has their role
   removed entirely. When a president departs without transferring, the
   next-lowest rank is nominated automatically and notified in-app to confirm or
   pass it on; the club is flagged as awaiting confirmation. When no ranked
   member remains, a site admin force-transfers.

**Acceptance criteria**
- Registering a club creates it as `pending`, invisible to students, with a rank-1
  president role for the submitter.
- Registering a second club whose name differs only in capitalisation is
  rejected and creates no row.
- Approval makes the club visible; rejection keeps it hidden and stores a reason.
- A member without `can_post_events` cannot reach the event creation form.
- A voluntary transfer leaves the outgoing president as a plain member; a
  departing president's role is removed.
- When a president departs, the next-ranked member receives a notification and
  the club shows as awaiting confirmation.
- A site admin can force-transfer ownership of any club.

---

### Phase 7 — Events and registration
**Deliverable:** approved clubs post events; students find them, register, and
join waitlists.

**Tasks**
1. `[Group A]` `Event` model — `club`, `created_by`, `title`, `description`,
   nullable `building`, `location_detail` free text, `start_time`, `end_time`,
   nullable `capacity` (null means no cap), `waitlist_cap`, `members_only`,
   `status` (`active` / `archived` / `cancelled`). All fields remain editable
   after creation.
2. `[Group A]` `EventRegistration` — `user`, `event`, `status`
   (`registered` / `waitlisted` / `completed` / `cancelled` /
   `removed_by_officer`), `waitlist_position`, `created_at`.
3. `[Group A]` Registration logic. When capacity is reached, further sign-ups go
   to the waitlist. When the waitlist is also full, registration closes; there is
   no escalation path. Officers may admit someone past the cap. Un-registering
   frees a place and automatically promotes the first person on the waitlist,
   notifying them in-app.
4. `[Group A]` A student may hold registrations that overlap in time; the
   overlap raises a warning at the point of registering, not a block.
5. `[Group A]` Non-members may register for public events. Officers may remove
   an attendee from an event; a removed attendee cannot register again for it.
6. `[Group A]` Members-only events are hidden entirely from non-members — absent
   from the map, the Events tab and search. When a student leaves a club, their
   registrations for that club's members-only events are cancelled.
7. `[Group A]` Cancelling an event notifies every registrant in-app. When a
   club member who created events departs, those events archive with all their
   data intact until someone with authority reactivates them.
8. `[Group A]` After `end_time` passes, registrations still marked `registered`
   flip to `completed`. This records that someone was signed up at the end, not
   that they physically attended, and the status name says so.
9. `[Group B]` Events tab — grouped by date, newest day first, with filter, sort
   and search. No month grid.
10. `[Group B]` Event pins on the map, limited to the coming week. Where several
    events cluster, a single event icon carries a count.
11. `[Group B]` Event creation and editing forms, gated by `can_post_events`.
12. `[Group B]` A student's own view of what they are registered for, waitlisted
    for, and have completed.

**Acceptance criteria**
- An officer with `can_post_events` can create an event; a member without it
  cannot reach the form.
- Registering for a full event places the student on the waitlist with a
  position; when the waitlist is also full, registration is refused.
- Un-registering promotes the first waitlisted student and sends them a
  notification.
- A members-only event does not appear anywhere for a non-member.
- Leaving a club cancels that member's registrations for its members-only events.
- Cancelling an event produces a notification for every registrant.
- After an event's end time, its `registered` rows read `completed`.
- Registering for an event overlapping an existing registration shows a warning
  and still allows the registration.
- The map shows only events within seven days; the Events tab shows all of them.

---

### Phase 8 — Parking simulation and analytics
**Deliverable:** parking facilities show changing availability, and admins can
see what students actually save.

**Tasks**
1. `[Group A]` Management command that steps `occupied_spaces` for tracked
   facilities along a time-of-day curve with small random variation, so numbers
   rise through class hours and fall in the evening.
2. `[Group A]` The command runs in production against the live site, and every
   view that displays a number labels it plainly as simulated.
3. `[Group B]` Parking availability on the map and in the detail panel. Untracked
   facilities show "availability not tracked" rather than a fabricated number.
4. `[Group A]` Admin view listing the ten most-favourited resources and buildings.

**Acceptance criteria**
- Running the command twice ten minutes apart produces different occupancy for
  at least one facility.
- Every displayed availability figure carries a visible "simulated" label.
- A facility with a null `total_spaces` shows "availability not tracked".
- The admin analytics page lists the ten most-favourited items with accurate
  counts.

---

### Phase 9 — Stretch, only once Phases 2–8 are complete and stable
Offline caching through the service worker; walking ETA from a routing API in
place of straight-line distance; edit history on resources; Web Push
notifications; Center City campus. Do not begin any of this while an acceptance
criterion above is unmet.

**In-app walking routes (moved here from Phase 12, 15 Oct 2026).** Only if time
allows after the feature freeze checks pass:
- `[Group A]` Server-side endpoint that asks a routing service for a walking route
  and returns a polyline, distance and duration. The API key stays server-side;
  results are cached by (origin cell, destination).
- `[Group B]` Draw the route on the Leaflet map with minutes and miles, a "Clear
  route" action, and the Phase 12 "Open in Maps" button kept as fallback.
- `[Group E]` Routing key as an environment variable on Render; fallback if the
  service is unreachable.
- Acceptance: with the routing service unreachable, an error shows and the Open in
  Maps button still works; route distance and time match the service response; no
  API key appears in any page source or browser-visible request.

---

## 5. Milestones

| When | What must be true |
|---|---|
| Midterm | Phase 3 complete. A live URL shows a real map, real seeded data, filters and search. Be ready to show the seed script and an ORM query running against Postgres — the professor asked specifically to see database interaction through Python. |
| Interim release | Phases 4 and 5 complete. Ranking works and students can contribute. |
| Final submission | Phases 6, 7 and 8 complete. Release tagged, README current, clean clone verified. |

Confirm the exact interim release date with the professor; a date of 17 October
was mentioned verbally and does not match the published course schedule.

## 6. Risks, unknowns, decisions

**Risks**
- *maps.charlotte.edu covers similar ground.* UNCC's own map has buildings,
  parking layers, vending and dining. It is a directory: it cannot rank, holds no
  student-reported data, and has no accounts, clubs or events. The differentiator
  is the ranking engine and the contribution loop. Spend effort there, not on
  out-collecting the people with facilities access. Expect the question at the
  midterm and have the answer ready.
- *Group B carries the most UI.* Mitigated by moving event backend logic to
  Group A; revisit if Phase 7 slips.
- *Mixed JavaScript experience.* Leaflet was chosen partly for this. Pair a
  stronger and a weaker JS developer on Phase 3.

**Unknowns**
- Exact space counts per parking facility are not published. Resolve by leaving
  `total_spaces` null where unknown and showing "not tracked".
- Whether the interim release date is 17 October. Resolve before Phase 4 starts.

**Decisions already taken, recorded so they are not relitigated**
- Seed data is hand-curated from the public campus map. The ArcGIS endpoints
  behind that map are undocumented internal infrastructure; automating against
  them would need permission from the mapping group first, and the project does
  not depend on it.
- Parking occupancy is simulated, not scraped, and labelled as such.
- Student ID verification against university records is out of scope.
- Buildings can be favourited and reported but not tipped or rated.
- Notifications are in-app only.
- No profanity filter on tips; the report queue is the mitigation.
- Test accounts carry a fabricated `student_id` via `StudentProfile` for
  realism in demos. This is not verification — no check against a real
  university system exists or is planned.
- The Resource-level "Parking" Category was renamed to "Parking Amenity" to
  avoid confusion with the ParkingFacility model. It's scoped to small
  point-of-interest features within or near a facility (ADA spots, bike
  racks, EV chargers) — never whole decks or lots, which remain
  ParkingFacility's job (Phase 8, pins not yet rendered).

## 7. Out of scope

Real student ID verification. Native iOS and Android apps. Automated content
filtering. Email of any kind. Payment processing. Multi-language support. Center
City campus. Live parking data from PaTS. Walking directions and turn-by-turn
routing. Anything in Phase 9 unless Phases 2–8 are finished and stable.

## 8. Notes for the coder

Start at Phase 2, Group A tasks 1–4 — the models block every other group.
Group C's seeding can begin as soon as task 1 lands, using the plain admin while
task 9's map widget is still being built.

Read `docs/pipeline/shared/mockups/design-reference.html` before building
anything with a user interface. It settles structure and behaviour; it does not
settle colour, spacing or typography, which are Group B's to decide.

The single most important thing not to get wrong in this phase: `Resource.building`
must be **nullable**. A resource with no building is not an error state — it is an
outdoor bench or a standalone lot, it keeps its own map pin, and it appears in its
own section in search results. A non-null constraint here would force every
standalone resource to be invented a fake parent building, and unpicking that
after Group C has seeded data means re-seeding everything.

---
---

# Revision 3 addendum (appended 8 Oct 2026, revised 9 Oct 2026)

> Revision 2 above is unchanged. Everything in this addendum is new work added
> after the Oct 8 team meeting. Where it overrides a revision-2 statement, the
> override is listed in section 11 and nowhere else, so history stays intact.
> Phases 2-8 keep their numbers. Revision 2's "Phase 9 — Stretch" stays as written
> and remains the holding place for anything not scheduled below. New phases
> start at 10.

## 9. New phases

### Phase 10 — Tips overhaul
**Deliverable:** tips are open-ended, typed, expire on their own, and can be marked
resolved by the community. Reports stay admin-only and flag themselves when stale.

**Tasks**
1. `[Group A]` Extend `Tip`: `tip_type` (`issue` / `heads_up` / `availability` /
   `recommendation` / `accessibility`), nullable `availability_signal` (required
   only when `tip_type` is `availability`), nullable `resource`, nullable
   `building`, optional `floor_room`, nullable `expires_at`, and `status`
   (`active` / `resolved` / `expired`). A tip must attach to a resource, a building,
   or both; a tip with neither is rejected.
2. `[Group A]` `TipVote` — `user`, `tip`, `kind` (`confirm` / `resolved`),
   `created_at`, with a unique constraint on (`user`, `tip`): one vote per user per
   tip, enforced by the database. Changing a vote replaces the row.
3. `[Group A]` Resolution rule: a tip becomes `resolved` when either its author casts
   a `resolved` vote (immediate), or distinct `resolved` votes from other users reach
   `TIP_RESOLVE_THRESHOLD` (module-level constant, 10). Resolved tips leave active
   views. A later `confirm` does not reopen a tip; the author or an admin may
   reactivate it.
4. `[Group A]` Expiry is applied at query time (`expires_at` null or in the future),
   so no scheduled job is needed. The form pre-selects a default lifetime by type;
   the author may choose a different preset (24 hours, 1 week, never) or keep the
   default. Defaults and confirm-extensions live in one constants block:

   | Type | Default lifetime | A `confirm` vote extends by |
      |---|---|---|
   | `availability` | 3 hours | 30 minutes |
   | `issue` | 4 days | 3 days |
   | `accessibility` | 4 days | 3 days |
   | `heads_up` | 24 hours | 24 hours |
   | `recommendation` | no expiry | n/a |

5. `[Group A]` Ranking: the availability bonus uses the most recent `availability`
   tip that is active and unexpired. Other tip types do not affect the score.
6. `[Group D]` Reports: any report open longer than `REPORT_STALE_DAYS` is flagged
   `stale` in the admin queue. Nothing is auto-deleted or auto-closed.
7. `[Group B]` Tip form with type picker, optional building/resource, expiry choice;
   badge per type on every tip; Confirm and Resolved buttons showing counts; filter
   tips by type.
8. `[Group B]` Tip count on building and resource pins and panels, and a tip-type
   badge on the pin for the most severe active tip (issue over heads_up over the
   rest).
9. `[Group C]` Seed tips of every type, including expired and resolved examples.

**Acceptance criteria**
- A tip with no availability signal can be created; an `availability` tip without
  one is rejected. A tip with neither a building nor a resource is rejected.
- A user's second vote on the same tip replaces the first; two rows never exist.
- The author's own `resolved` vote closes the tip immediately; for everyone else, 10
  distinct `resolved` votes close it.
- An expired tip is absent from panels and Near Me without any job having run.
- A `confirm` on an availability tip extends its expiry by 30 minutes (changed from 2 hours by the owner, Phase 20c).
- Tip counts on a building or resource match the number of active tips.
- A report older than the stale threshold shows a stale flag and is still present.

---

### Phase 11 — Explore, events views and polish

> **Naming update (Phase 20f, 2026-10-22):** "Explore" is now called **Resources** in the nav, page titles, breadcrumbs and the Saved page's link. The route (`/map/`) and url name `map` are unchanged; this plan keeps its original wording below.
**Deliverable:** the main view is renamed, events have a calendar and a compact
list, past events are viewable, and the app has a dark theme.

**Tasks**
1. `[Group B]` Rename the "Map" navigation item to "Explore" everywhere
   (nav, titles, PWA manifest shortcut, tests).
2. `[Group B]` Events: user-selectable month grid, week view, or compact list.
   The list stays the default on narrow screens. The Events tab also lists study
   sessions (Phase 14), with a type filter (club events, study sessions, all).
3. `[Group A]` Past and archived events are a query (`end_time` earlier than now),
   not a data move. Past events remain viewable in a separate tab and can still
   appear on the map when the user turns on "show past".
4. `[Group A]` "Add to calendar": per-event `.ics` download and a Google Calendar
   link. Applies to club events and study sessions.
5. `[Group B]` Near Me: category filter applied client-side to the results already
   returned.
6. `[Group B]` Dark theme using the existing CSS variables, with a toggle that
   remembers the choice.
7. `[Group A]` Separate the notification bell into "Updates" (admissions,
   promotions, cancellations) so tips never share that list. Tips have their own
   feed on Explore.
8. `[Group B]` Promotion notification shown and an unread badge using a
   `notifications_seen_at` timestamp on the user profile.

**Acceptance criteria**
- No visible "Map" label remains in the nav.
- The same event appears consistently in month, week and list views.
- A past event is hidden by default and appears under the past tab.
- Downloading an event's `.ics` opens correctly in a calendar app.
- No tip appears in the Updates list.

---

### Phase 12 — Walking directions
**Deliverable:** from a building, resource or parking facility, a student can get
walking directions by handing off to a maps app. In-app routes (the former tier 2)
moved to Phase 9 stretch on 15 Oct.

**Tasks**
1. `[Group B]` Tier 1: "Directions" button on building, resource and parking
   panels and on Near Me rows. It opens Google Maps or Apple Maps in walking mode
   with the destination coordinates; the user's current location is the origin.
   No new model, no API key.
2. `[Group A]` `directions_url(lat, lng)` helper returning both URLs, unit-tested.

**Acceptance criteria**
- Tapping Directions on iOS opens Apple Maps and on Android or desktop opens
  Google Maps, destination pre-filled.
- `directions_url` returns both URLs for any valid coordinates, covered by unit tests.
- The Directions button needs no API key and works with no routing service.

---

### Phase 13 — Building access and open-now
**Deliverable:** buildings show when students can get in and whether it is open now,
and ranking uses it. The source is the university's published Building Access
Schedule (safetyandsecurity.charlotte.edu), which lists door access, not staffed
service hours. The app labels it "Access", never "Hours".

**Tasks**
1. `[Group C]` Load the published Building Access Schedule for the regular term,
   for University break periods, and the holiday rule (all buildings restricted),
   recording the source URL and the date retrieved. A hand-transcribed seed already
   exists in `access_schedule_data.py` (36 of the 54 seeded buildings; page URL
   `safetyandsecurity.charlotte.edu/building-access-schedules/`); Group C
   verifies it against the live page. Buildings that are not on that page (for example
   Atkins, the Student Union, Cone) take their hours from that facility's own published
   page, with its URL. `service_hours_data.py` already holds weekly hours for the food
   places (from the dining feed), the Rec Center and Belk (urec.charlotte.edu/hours,
   with its own break periods) and Prospector (team-supplied).
2. `[Group A]` `BuildingAccessWindow` — `building`, `schedule_type` (`term` /
   `break`), `day_type` (weekday, weekend, or a specific day for exceptions such as
   Price Counseling Center), `start_time`, `end_time`, `access_level`
   (`open` / `id_required` / `restricted`), optional `note` (for example "closed
   noon to 1pm"). Existing `typical_open_time` / `typical_close_time` stay as a
   fallback for buildings with no windows.
3. `[Group A]` `CalendarPeriod` — `name`, `kind` (`break` / `holiday`), `start_date`,
   `end_date`, `source`, editable by admins in the Django admin so breaks and
   holidays can be added without a deploy. On a given date the order of precedence
   is holiday, then break, then term. Seeded from the Registrar's Fall 2026 to
   Summer 2027 calendar (`access_schedule_data.py`). Dates the Registrar lists as
   "No Classes" but not "University Closed" (for example the 12-13 Oct student
   recess) are seeded as breaks flagged unconfirmed, since the access page does not
   say whether its break table applies to them.
4. `[Group A]` `access_now(building, at)` returning `open`, `id_required` or
   `restricted`, plus `changes_soon` (within 30 minutes). `closed_penalty` applies
   only when access is `restricted`; `id_required` carries no penalty because
   students carry a 49er ID.
5. `[Group B]` Status on pins and panels, for example "Open to all until 7:30pm,
   49er ID until 10pm", and a changes-soon label.

**Acceptance criteria**
- Every seeded building has windows with a source URL, or an explicit "access
  schedule not published" value.
- At 8pm on a weekday a building with an 7:30pm open-access cutoff reads "49er ID
  required" and not "closed".
- During a break period the break schedule applies; on a holiday every building
  reads restricted.
- A building with no windows falls back to its typical times.
- Ranking applies the closed penalty only for `restricted`.

---

### Phase 14 — Friends and study sessions
**Deliverable:** students add friends, and create or join study sessions tied to a
place and time, as events people register for.

**Design notes (decided 8-9 Oct)**
- A study session is a scheduled event people register for. The host picks the
  time frame.
- Students can create sessions with no building or resource: a session may be fully
  online, or in person at a place not listed in the app. Such sessions have no map
  pin. They live on a dedicated Study page and are also listed in the Events tab, so
  there is one set of rows with two views.
- Sessions in a library room reserved through Phase 16 are a separate case: rooms
  are bookable only in the fixed slots the school publishes. Students can still hold
  a session in the library outside those rooms, or online.
- Registering **is** checking in. A registration lasts until the session starts and
  is what tells everyone how many people are coming.
- A friend's check-in is visible to you only after you have also checked in to the
  same session.
- Open sessions: anyone can join instantly. The host can remove a member; a
  removed member cannot rejoin.
- Friends-only sessions are visible only to friends of the host.
- Group chat is deferred. One-way club announcements are Phase 17.
- The StudyBud tutorial is a reference for rooms, topics and messages, re-implemented
  inside Campus Compass; none of its files are copied.

**Tasks**
1. `[Group D]` `Friendship` — `requester`, `addressee`, `status`
   (`pending` / `accepted` / `declined`), unique on the pair in either direction.
   Request, accept, decline and remove; accepted friendships are mutual.
2. `[Group A]` Study sessions reuse `Event` and `EventRegistration`: nullable
   `club`, nullable `building` and `location_detail` (a session may have no listed
   place), `meeting_mode` (`in_person` / `online` / `hybrid`),
   `event_type = study_group`, `visibility` (`open` / `friends_only`),
   optional `course_tag`, optional `external_link` (Discord, Zoom or similar;
   `https` only, stored and rendered with `rel="noopener noreferrer"`). Capacity,
   waitlist, overlap warnings and notifications come from the existing event logic.
3. `[Group A]` Host removal reuses `removed_by_officer` semantics: the removed user
   cannot register again for that session.
4. `[Group A]` Other ways to join, besides pressing Join: the host invites a friend
   (friend accepts or declines), and a shareable session link (login required,
   honours visibility). An unscheduled "studying here now" walk-in was planned as
   Phase 16 task 9 and was cut (see Phase 16).
5. `[Group A]` Visibility rule for friends' check-ins enforced in one query helper
   used by every view.
6. `[Group A]` Building panel shows "N studying now, M coming up" as aggregate
   counts only; names appear only under the friend rule. "Studying now" counts
   registrations for sessions in progress at that building. The people in a booked room's
   session are registrations like any other, so they are counted; walk-in presence was cut.
7. `[Group B]` Study page (its own tab): browse open sessions and friends' sessions,
   create a session, see who is coming, Copy link, and Add to calendar. Search by
   keyword and filter by course tag, date, meeting mode (in person, online, hybrid),
   building, open spots, and friends' sessions.
   Sessions also appear in the Events tab (Phase 11) with a type filter; only
   sessions with a building get a map pin.
8. `[Group B]` Friends page: search by username, pending requests, friend list.
9. `[Group A]` Notifications: friend request received/accepted, invited to a session,
   session reminder, removed from a session, session cancelled.
10. `[Group A]` Near Me: optional small bonus for a resource where a friend has
    registered for an upcoming session [confirm].

**Acceptance criteria**
- A friend request becomes a mutual friendship only after acceptance.
- A friends-only session is invisible to non-friends everywhere (Explore, Events,
  Study page, search, and by direct link).
- A session with no building appears on the Study page and in the Events tab, and
  not on the map.
- Searching the Study page by keyword or course tag, and filtering by meeting mode,
  returns only matching sessions.
- An open session can be joined instantly; a removed member cannot rejoin.
- A friend's check-in is hidden until the viewer has also registered.
- A registration for a session that has not started counts toward the coming total;
  after the session starts it counts toward "studying now" until it ends.
- The share link opens the session for an allowed viewer and refuses a disallowed one.
- An `external_link` that is not `https` is rejected.

---

### Phase 15 — Demo data generator
**Deliverable:** one command produces a realistic demo dataset that always has
activity "right now". Built incrementally and started in week 9: each phase adds its
own section to the generator in the same pull request that adds its models, so
demo data and test fixtures exist from the start rather than at the end.

**Tasks**
1. `[Group C]` Management command with a fixed random seed: 10-15 clearly fictional
   test users, friendships, tips of every type with spread timestamps and votes,
   clubs, events, study sessions, check-ins, study rooms and bookings. All marked
   demo-only.
2. `[Group C]` Times are stored as offsets from the moment the command runs, with a
   `--refresh` option that re-bases them, so the demo always has sessions in
   progress, sessions coming up, and rooms free and booked.
3. `[Group E]` Extend the drift checker to cover the new tables; tests for the
   generator being repeatable and idempotent.

**Acceptance criteria**
- Running the command twice on an empty database yields identical data.
- Running it on a populated database creates no duplicates.
- Every generated user is visibly fictional.
- After `--refresh`, at least one study session is in progress at Atkins Library.

---

### Phase 16 — Bookable study rooms
**Deliverable:** the school (an admin) publishes study rooms in a building; students
reserve a room in fixed 30-minute slots running from the building's opening time to
its closing time, so several groups can share one room at different times. Students
do not choose their own hours. Depends on Phase 13: slots can only be generated
once a building's hours are known. If a building's hours cannot be found, rooms
there use clearly labelled placeholder hours. Atkins is not on the university's
access-schedule page, so its hours come from the library's own page. Scheduled
only after Phase 14 is stable, and only if tests are green.

**Tasks**
1. `[Group A]` `StudyRoom` — `building`, `name`, `floor`, `capacity`, `amenities`
   (text), `is_active`, created only through the admin by staff.
2. `[Group A]` `RoomBooking` — `room`, `user`, nullable `event` (a study session),
   `start_time`, `end_time`, `status` (`confirmed` / `cancelled`). A Postgres
   exclusion constraint on (`room`, time range) for confirmed bookings makes
   overlapping reservations impossible at the database level.
3. `[Group A]` `RoomBlock` — staff-defined unavailable ranges (maintenance,
   closures).
4. `[Group A]` Booking rules in one constants block: slot length 30 minutes
   (`ROOM_SLOT_MINUTES`), slots generated from the building's structured hours;
   a booking is one or two consecutive slots, `ROOM_MAX_SLOTS` (2, a total of
   1 hour); maximum `ROOM_MAX_ADVANCE_DAYS` (14); maximum
   `ROOM_MAX_ACTIVE_BOOKINGS` per user (3).
5. `[Group B]` Building panel for a building with rooms: "Open rooms" list for a
   chosen day, showing each room's free and taken 30-minute slots, with a slot
   picker and a "my bookings" view with cancel.
6. `[Group A]` A booking **is** a study session (the room host model, below), so the
   session's location is the room.
7. `[Group A]` Notifications: booking confirmed, cancelled by staff, reminder.
8. `[Group C]` Seed about 10 clearly fictional demo rooms in Atkins Library and a
   few elsewhere, with bookings spread across the day. These are placeholders, not
   the library's real inventory.
9. `[Group A]` **CUT, not built.** Unscheduled "studying here now" walk-in (moved from
   Phase 14). A signed-in student could check in at a building without creating a
   session. It was never started because the questions below were never answered, and
   it was cut before the 9 Nov feature freeze. The questions stay here for whoever picks
   it up (README, Future work). It would not reuse a scheduled `Event`.

   Open design questions:
   - **Who can see you?** Anyone at that building, friends only (same rule as
     session check-in names), or only an anonymous count in "N studying now"?
   - **How long does it last?** A Leave button, a timeout (and how long), until
     the building closes, or until the student registers for a real session?
   - **Where does it show?** Folded into the existing "N studying now" total, a
     separate "here now" list, or both?
   - **What is the row?** A new presence / walk-in model, or some other
     short-lived record? Not a zero-length `Event`.
   - **Limits.** One walk-in at a time per student? Can they walk in at a
     building that has no study rooms? Does a walk-in notify anyone?

**Acceptance criteria**
- A staff user can create a room; a student cannot.
- Two groups can book the same room at non-overlapping times; an overlapping
  booking is rejected even if two requests arrive together.
- Only slots inside the building's opening hours can be booked; a booking with
  free-form start or end times is rejected.
- A booking over the maximum number of slots, too far ahead, or past the per-user
  limit is rejected with a clear message.
- Cancelling a booking frees the slot immediately.
- The open-rooms list for a time frame excludes booked and blocked rooms.
- Every demo room and booking is labelled as a demo reservation, not an official
  one.
- Walk-in (task 9): cut. No acceptance criteria were written because the open design
  questions were never answered. Rooms (tasks 1-8) did not depend on it.

**The room host model (as built)**
- Booking a slot creates a study session in the same transaction: no club, held in the
  room, as big as the room, open to everyone unless the booker picks friends-only. The
  booker is the session's **host** and its first member. The first person to book wins
  (the database decides); the loser is offered "Join that session instead".
- Other students see an open session's title and "n of capacity" in the slot grid and
  join it through the normal event registration. A friends-only session is just "Taken"
  to anyone who may not see it.
- The host has what any host of a study session has (edit, invite friends, remove a
  member, share, cancel). Place, time and size are changed together with **Move**.
- **When the host leaves** (Leave, a suspension or deleting the account) the
  earliest-registered member who is still registered, active and not suspended becomes
  host: the session's host and the booking's owner both change, the slot stays taken,
  and they are told. If nobody is left, the booking is cancelled and the slot is free
  at once. Unsuspending does not give the session back. Cancelling the session is
  separate: everyone is told and the slot is freed. Deleting a room session's event
  also frees the slot.
- A member who inherits a session is not held to the per-user booking limits.

---

### Phase 17 — Club announcements
**Deliverable:** officers post one-way announcements to their members, as the
foundation for later messaging. Group chat itself stays deferred.

**Tasks**
1. `[Group D]` `ClubAnnouncement` — `club`, `author`, `title`, `body`, `pinned`,
   `audience` (`members` / `public`), `created_at`.
2. `[Group D]` Permission: a new `can_post_announcements` flag on `ClubRole`.
3. `[Group A]` Posting an announcement notifies the audience in Updates.
4. `[Group B]` Announcements list on the club page, with pinned items first.
5. `[Group D]` Subject to rate limiting and the report queue like tips.

**Acceptance criteria**
- A member without the permission cannot post.
- A members-only announcement is invisible to non-members.
- Posting creates one notification per member and none for the author.
- A pinned announcement sorts above newer unpinned ones.

---

## 10. Suggested sequencing

Dates come from the course schedule and the instructor's "Suggested Project Progress:
Weeks 8-13" announcement (posted 7 Oct). Week 9 video is due 15 Oct, 5:15pm. The
instructor expects: week 9 core feature development; week 10 feature completion and
full integration, with most major or three core features working end to end (UI,
backend, database, result); week 11 testing and bug fixing, with tests and GitHub
issues shown; week 12 refinement and finalization; week 13 final project readiness.

| Week (starts) | Instructor focus | Our work |
|---|---|---|
| 9 (12 Oct) | Core feature development; week 9 video | Video using features that already work; Phase 10 tips; Phase 12 tier 1; Explore rename; start Phase 14 models; **start Phase 15: generator with users, friendships and tips** |
| 10 (19 Oct) | Feature completion, full integration | Phase 14 friends, study sessions, Study page (generator gains sessions and check-ins); Phase 11 calendar views and `.ics`; Phase 13 access schedules |
| 11 (26 Oct) | Testing and bug fixing | Tests for Phases 10-14 against generated data, with GitHub issues; bug fixes |
| 12 (2 Nov) | Refinement and finalization | dark theme; UI polish and error handling; Phases 16 and 17 only if tests are green |
| 13 (9 Nov) | Final readiness | Feature freeze on 9 Nov: bug fixes only, clean-clone check, README, release tag, poster and presentation |

Cut order if time runs short: Phase 17, Phase 16, Near Me friend bonus. In-app
routes are no longer scheduled (Phase 9 stretch). Feature freeze means no new features after 9 Nov, only bug fixes, testing and
release prep.

## 11. Revision log (what this addendum changes)

| Revision 2 statement | Now |
|---|---|
| Buildings "can be favourited and reported but not tipped or rated" | Buildings may receive tips (Phase 10). Rating is still not supported. |
| Tip `availability_signal` is required and attaches to resources only | Optional, and only required for `availability` tips; a tip attaches to a resource, a building, or both. |
| Events tab has "no month grid" | A month/week/list choice is added (Phase 11). |
| "Walking directions and turn-by-turn routing" are out of scope | Walking directions (not turn-by-turn) are in scope (Phase 12). |
| Phase 9 "walking ETA from a routing API" is stretch | Delivered in Phase 12 tier 2. |
| Notifications: one rolling list | Updates list stays; tips get a separate feed. |
| Building `hours` is free text with optional typical open and close times | Structured access windows per building, term and break, with typical times kept as a fallback (Phase 13). |
| Seed has 44 buildings | 54 buildings: 8 access-page buildings plus Hickory and Cedar added from PaTS data; 25 food places with weekly hours (2026-10-09). |
| Clubs are the only source of events | Study sessions are events with no club (Phase 14), shown on a Study page and in the Events tab. |
| Phase 14 task 4 includes a parked walk-in | The walk-in was moved to Phase 16 task 9 and then cut. Phase 14 join paths are invite and share link only. |
| Phase 16 task 9: unscheduled walk-in presence | Cut before the 9 Nov freeze; its design questions stay open (README, Future work). Phase 16 tasks 1 to 8 are built, with the room host model above: a booked slot is a study session, hosted by the first booker and handed to the earliest member when the host leaves. |

Still out of scope: live parking data from PaTS (a request is pending), photos on
tips, crowd heat on pins, class-schedule import, group chat, turn-by-turn routing,
integrating the library's real reservation system.

## 12. Dates that matter

| Date | What |
|---|---|
| 15 Oct, 5:15pm | Week 9: one recorded video, 10 minutes maximum, all members participate |
| 9 Nov | Feature freeze (decided 9 Oct); end of weeks 8-13 design and implementation |
| 16 Nov | Final project submission, project presentations, poster submission |
| 30 Nov | Peer review |
| 8 Dec, 2:00-4:30pm | Poster presentations |

---
---

# Revision 3.1 addendum (appended 15 Oct 2026)

> Revisions 2 and 3 above are unchanged. This addendum adds contacts, a clubs
> discovery phase and an expanded demo dataset. Where it overrides a Revision 3
> statement, the override is listed in section 14 and nowhere else. The design
> reference for Phase 18 is in `docs/design/clubs/`. The expanded demo data is
> already merged behind `seed_demo --full` (see `docs/demo-data-expansion.md`).

## 13. Additions to existing phases

### Phase 11 — add two tasks
9. `[Group A]` Contacts. Add `contact_name`, `contact_email`, `contact_phone` to
   `Building` and `ParkingFacility` (a resource uses its building's contact). The
   admin report queue shows the target's contact and a `mailto:` link prefilled with
   the report text. The app sends no email.
10. `[Group C]` Seed fictional "(demo)" contacts for every building and parking
    facility (done in `seed_demo --full`; replace with real office contacts in the
    admin).

**Added acceptance:** every building and parking facility has a contact; a report in
the admin queue shows its target's contact and a working `mailto:` link; the app
sends no email.

### Phase 15 — changes
- Task 1: replace "10-15 clearly fictional test users" with "40 clearly fictional
  test users, 10 of which can log in".
- Add task 4: `[Group C]` Expanded demo content is loaded by `seed_demo --full`
  (`resources/seed_demo_expansion*.py`, already merged). Each phase extends it in
  the same pull request that adds its models.
- Add acceptance: after `seed_demo --full` there are at least 48 clubs, 70 events,
  100 tips and 18 reports; a second run creates nothing; plain `seed_demo` is
  unchanged.

## 14. New phase

### Phase 18 — Clubs discovery, club page and Manage tab
**Deliverable:** students find clubs by interest, see which are active this week,
and club leaders manage their club from one tab. Design reference:
`docs/design/clubs/` (pictures in `screens/`, rules in `design-spec.md`). Every
`[Group B]` task and the Manage task below are built to it.

**Tasks**
1. `[Group A]` Club fields: `category` (academic, arts, cultural, faith, gaming,
   outdoors, professional, service, social, sports, other), `description`,
   `contact_email`, `meeting_info`. The migration backfills `category = other`.
2. `[Group A]` Role default: Officer gains `can_edit_club_info`. A data migration
   updates existing Officer roles. Treasurer keeps it.
3. `[Group A]` `featured_clubs(now)`: approved clubs with an active event starting in
   the next 7 days, each with its soonest event, ordered by soonest, at most 8.
   Needs no sign-in.
4. `[Group A]` `Event.resource` (nullable FK). Resource detail lists upcoming events
   there; event detail links back.
5. `[Group A]` `Screening` model (`resource`, `title`, `rating`, `runtime_minutes`,
   `synopsis`, `start_time`), an "Entertainment" category and a "Student Union
   Theater" resource.
6. `[Group B]` Navigation: Explore, Clubs, Events, Saved, Profile, with the people
   icon on Clubs.
7. `[Group B]` Clubs home: search, Featured this week carousel, Browse by interest
   tiles, All clubs card grid with category chips and paging.
8. `[Group B]` Club page: green header strip, tabs (Overview, Events, Members,
   Announcements, Manage), persistent left sidebar on desktop, collapsible "Club
   info" row on phone.
9. `[Group D]` Manage tab: club info, events, members, join requests, announcements
   and danger zone, each shown only if the role allows it, each action checked on
   the server, one test per flag.
10. `[Group B]` Showtimes section on the Student Union Theater page.
11. `[Group E]` Extend `check_seed_drift` to cover the expanded seed; tests for the
    featured query and the role matrix.

**Acceptance criteria**
- A signed-out visitor sees up to 8 featured clubs, each with an event in the next
  7 days, and none that are pending.
- Selecting an interest tile shows only that category; All clubs shows every
  approved club, paged.
- An Officer sees Club info and Events in Manage and nothing about members; a Vice
  President also sees Members and Join requests; only the President sees the danger
  zone.
- A direct request to a Manage action without the flag returns 403 and changes
  nothing.
- The screens match the reference images at 390x844 and 1280x800.

## 15. Sequencing and notes for the coder

Week 10 (19 Oct): Phase 18 tasks 1, 2, 3, 6 and 7 (data and Clubs home). Week 11
(26 Oct): tasks 4, 5, 8, 9 and 10 (club page and Manage), alongside testing. Cut
order becomes: Phase 17, Phase 18 tasks 4, 5 and 10 (resource events and showtimes),
Phase 16, Near Me friend bonus. Phase 18 tasks 1 to 3 and 6 to 9 stay. Feature freeze is still 9 Nov.

**Notes for the coder (add to section 8):** UI work is built against the design
reference in `docs/design/<area>/design-spec.md`. Open the listed pictures before
writing templates, use the existing CSS variables and components, and compare
screenshots at 390x844 and 1280x800 against the reference before reporting done.
Group B architect and coder prompts for Phase 18 start with this note plus the exact
image filenames for the task; the tester prompt adds a screenshot comparison. If
the design changes, re-export into `docs/design/clubs/` in the same pull request.

## 16. Revision log (Revision 3.1)

| Revision 3 statement | Now |
|---|---|
| Club has `name`, `status`, roles | Club also has category, description, contact email and meeting info (Phase 18) |
| Officer role posts events only | Officer also edits club info |
| Events attach to a building or free text | Events may also link to a resource (Phase 18) |
| Buildings carry no contact | Buildings and parking facilities carry a contact used by the report queue (Phase 11) |
| Phase 12 tier 2 (in-app routes) is scheduled work | Moved back to Phase 9 stretch; Phase 12 is the Directions button only |
| Demo generator makes 10-15 users | 40 users, 48 clubs, 91 events and more via `seed_demo --full` |

## 17. Decisions still open (Revision 3.1)

| Question | Recommendation |
|---|---|
| Treasurer keeps `can_edit_club_info`? | Yes. It already has it and removing it would be a regression. |
| Campus-wide events | Host them under an official "Student Activities Board" club now. Add `Event.kind` later only if a separate label is wanted. |
| Showtimes | A `Screening` model, not events, so 40+ showtimes do not flood the Events tab. |
| "Entertainment" `rank_tier` | 3 (same as Quiet Study) so it appears in Near Me without outranking Rest or Food. Use null to leave it out of ranking. |
| Building contacts | Fictional "(demo)" now; replace with the offices' published contacts in the admin. |
