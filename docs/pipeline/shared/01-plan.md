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
| Off-campus search | Google Places API | Only external key in the project; narrow blast radius | — |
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
