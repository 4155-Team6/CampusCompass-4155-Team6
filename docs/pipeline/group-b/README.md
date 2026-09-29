# Group B — Frontend, Map & Events

## State
- Current phases: 5 and 6. Phase 3 map is merged to `main`.
- Branches, each built on the one before:
  - `group-b/phase-4` (commit `4883c6f`, pushed): Near Me ranking and the
    Phase 3 bug fixes. Its PR to `main`, live check and real-phone test are
    on hold (owner).
  - `group-b/phase-5a` (local, not pushed): Phase 5A.
  - `group-b/phase-6` (local, not pushed): Phase 6 page shells.
- Owns the Phase 4 ranking as well as the Near Me UI, by owner decision
  (2026-09-29). `shared/01-plan.md` still lists ranking tasks 1, 2 and 5
  under Group A.
- Owns both the map/UI and the event backend + UI, per the plan revision.
  Event logic that was originally split to Group D now lives here entirely.
  (Note: `shared/01-plan.md` §3 still says event backend sits with Group A —
  one of the two needs correcting.)

## Phase 5A — on `group-b/phase-5a`
Plan: `05-06-plan.md`, "Phase 5A". Tester notes: `05a-build-notes.md`.
Parking is on hold (owner), so only buildings and resources get pages and
reports.

What exists:
- **Nav** on every page: the four tabs Map, Events, Saved, Profile, and
  nothing else. Signing in and out lives on the Profile page, not in the nav
  (owner decision). It is a top bar
  above 720px and a bottom tab bar below. `--cc-nav-height` in `site.css` is
  the one height the map layout subtracts, so the bottom sheet and the Near
  me button sit above the tab bar.
- **Sign in / out** at `/accounts/login/` and `/accounts/logout/` (Django's
  views; both go to `/map/`). No signup or reset. Seeded accounts can't sign
  in until Group A's seed sets passwords (request A0).
- **`/events/`** and **`/saved/`** placeholders (Phase 7 and 5B replace them).
- **`/profile/`**: signed out, a Sign in button. Signed in: name, "Test
  account", submissions this week (Group D's `collect_submission_times`), My
  clubs (approved clubs only, so a pending club isn't listed twice), Clubs I
  registered, and a Sign out button.
- **`/buildings/<id>/`** and **`/resources/<id>/`** detail pages, linked by a
  "Details" link in the map's building panel and resource popups.
- **`/report/<building|resource>/<id>/`**: report a problem. The 25-per-week
  limit comes from `Report.save`; the page shows its message.
- **`/clubs/`** and **`/clubs/<id>/`**: approved clubs only
  (`Club.objects.visible()`), with a "Register a club" link that goes through
  sign-in when anonymous (BUG-4).

375px check: done in headless Chrome at 375×812 (map idle, building panel
open, profile, building page). The tab bar covers nothing. Still to repeat on
a real phone.

Files: `resources/student_views.py`, `resources/student_forms.py`,
`resources/club_pages.py` (new); routes added to `resources/urls.py`;
templates `templates/registration/login.html`, and in
`resources/templates/resources/`: `events.html`, `saved.html`,
`profile.html`, `building_detail.html`, `resource_detail.html`,
`report_form.html`, `club_list.html`, `club_detail.html`,
`_register_club_link.html` (new), `club_register.html` (restyled only),
`map.html` (detail URL patterns); `templates/base.html` (nav),
`templates/landing.html`; `static/css/site.css` (light-only tokens, nav,
page styles), `static/css/map.css` (map height below the nav, Details
links), `static/resources/map.js` (Details links); tests at the end of
`resources/tests.py`.

## Phase 6 shells — on `group-b/phase-6`
Plan: `05-06-plan.md`, "Phase 6-UI", built as **page shells only** (owner
decision, 2026-09-29): Group D's membership functions and permission helpers
(§4 D2–D3) don't exist yet. Tester notes: `06-shell-build-notes.md`.

- `/clubs/<id>/`: disabled "Request to join" (signed-in non-member) or
  "Leave club" (active member), each with a "Coming soon" note; signed-out
  visitors get "Sign in to join". A "Members" link for the president or staff.
- `/clubs/<id>/members/`, `/clubs/<id>/transfer/`: read-only; active
  members, pending requests, and a transfer choice, with every action disabled.
  President-or-staff only (403 otherwise).
- `/clubs/<id>/leave/`: confirm page with a disabled button for an active
  member. Anyone else signed in is redirected to the club page.
- Profile "My clubs": club names link to the club page, plus a "Members"
  link where the check passes.
- The "Awaiting a new president" banner partial exists, but its flag is
  always False until Group D adds `Club.awaiting_president_confirmation`.
- No view accepts POST (405), and nothing writes to the database. No role
  picker (role changes stay admin-only).
- The access check is one placeholder, `club_pages.is_president_or_staff`
  (active rank-1 membership or `is_staff`), to be replaced by D's helpers.

Files: `resources/club_pages.py` (new views + placeholder check),
`resources/student_views.py` (profile Members links), routes appended to
`resources/urls.py`; templates `club_detail.html` (updated), `profile.html`
(updated), `club_members.html`, `club_transfer.html`, `club_leave.html`,
`_succession_banner.html` (new); `static/css/site.css` (disabled-control
styles appended); tests at the end of `resources/tests.py`.

## Added on `group-b/phase-4`

### Phase 4 — Near Me ranking
| Task | State |
|---|---|
| 1. Ranking function, weights in one constants block | Done. `resources/ranking.py`. |
| 2. Multi-category resources rank on their best tier | Done. |
| 3. "Near me" control on the map, using browser geolocation | Done. Button above the zoom control. |
| 4. Building selector when location is denied or unavailable | Done. The "From" menu also switches between "My location" and any building. |
| 5. Buildings excluded from ranking | Done. Only `Resource` rows are ranked. |

The formula, from the design reference:

    score = (4 − rank_tier) × 10 − walk_minutes × 1.5 + availability_bonus − closed_penalty

- **Walk minutes** use Group C's Haversine helper (`resources/utils.py`
  `distance_miles`) at **2.5 mph** (owner decision), so 1 mile = 24 minutes.
- **Availability bonus:** +5 for `empty`, 0 for `moderate`, −8 for `full`. It
  is 0 for every resource until the Phase 5 `Tip` model exists;
  `latest_availability()` is the hook Group A's Phase 5 Task 3 fills in.
- **Closed penalty:** 20 (owner confirmed), applied when the current campus
  time is outside `typical_open_time`–`typical_close_time`. It is skipped
  when either time is blank. Equal times mean open all day, and a close time
  earlier than the open time means the hours run past midnight. No seeded
  resource has hours yet, so the penalty doesn't fire on the demo data.
- Ties go to the nearer resource, then by name.

What the student sees:
- Each result shows its walk time and where it is. Expanding a result shows
  the score inputs (tier, distance, availability) and a "Show on map" link.
  The score itself and the open/close times are never shown to students
  (owner decision, following the design reference); the order of the list is
  what reflects them.
- Near Me follows the category chips, so with Food selected only food ranks.
- If location is denied or unavailable, the panel says so and asks for a
  building. If every result is over 1.5 miles away, it suggests the user is
  off campus and should pick a building.
- A blue dot marks the user's location while Near Me is open.

Other pieces:
- **`/api/near-me/`** (`near_me` in `resources/views.py`): accepts `lat` and
  `lng`, or `building` (an id), plus an optional repeated `category`. It
  returns the top 20 as JSON. Bad input gets a JSON error (400, or 404 for an
  unknown building). GET and HEAD only.
- **`python manage.py rank_nearby <building> [--category NAME] [--limit N]`**
  prints the ranking with its inputs. The midterm demo script is
  `04-ranking-demo.md` in this folder.

Phase 4 acceptance criteria are all covered by tests: the worked example,
tier ties at equal distance, the building fallback, no buildings in the
results, and the full seeded dataset ranking in under a second. Still to do:
try Near Me on a real phone (browsers only share location over HTTPS, which
the live site has), and check it on the live URL after merging.

### Phase 3 bug fixes
The BUG-1 to BUG-3 details are in `03-task1-7-bug-report.md`, under
"Resolution".
- **BUG-1 fixed:** a filter that matches nothing now shows a message over the
  map with a Clear filter button.
- **BUG-2 fixed:** the sidebar count follows the filter ("Showing X of 44
  buildings and Y of 47 resources.").
- **BUG-3 fixed:** `CAMPUS_CENTER` now matches `widgets.py`.
- Also fixed: the "Clear" chip was visible with no filter selected.

## Phase 3 — map (merged)
Page at `/map/` (linked from the landing page); the map stays at `/map/` by
owner decision.

| Task | State |
|---|---|
| 1. Leaflet map, OSM tiles | Done. Fits to the seeded pins on load. |
| 2. Building + resource pins | Done. Sizes: building 40px, in-building 28px, standalone 22px. |
| 3. Icons from `Category.icon_key` | Done for the five seeded keys; unknown keys fall back to a dot. |
| 4. Hidden-pin badge | Done. See "How the badge works" below. |
| 5. Tap building → zoom + panel | Done. Events section is a placeholder until Phase 7. |
| 6. Category chips + search bar | Done. Chips are multi-select (OR). |
| 7. Grouped, expandable results | Done. Building-name matches bring all their resources and sort first. |
| 9. PWA | Not started; set aside for now by owner decision. |

Not yet included: `ParkingFacility` pins (Phase 8), favourite/report buttons
(Phase 5).

## How the badge works
The seed command gives in-building resources their building's exact
coordinates. `map.js` fans those out on a 14 m ring around the building so they
separate when zoomed in. At every zoom, any of a building's resource pins that
would sit under the building pin is hidden and counted in the badge. At the
default zoom every building shows a badge; at zoom 19 the pins separate and the
badges clear.

## Files
- `docs/pipeline/group-b/04-ranking-demo.md` — midterm demo script for the
  ranking and Near Me.
- `resources/ranking.py` — the Near Me formula, its weights, and
  `rank_resources()`.
- `resources/management/commands/rank_nearby.py` — command-line ranking for
  demos and debugging.
- `resources/views.py` — `campus_map` view with `map_payload()`, which
  serialises categories, buildings and resources and embeds them in the page
  via `json_script`; and `near_me`, the ranking endpoint.
- `resources/urls.py` — `api/near-me/` route.
- `resources/templates/resources/map.html` — page shell, the empty-filter
  overlay, and the Near Me endpoint URL (`data-near-me-url`).
- `static/resources/map.js` — all map behaviour: pins, badge, filters,
  search, building panel, empty-filter overlay, and Near Me.
- `static/css/map.css` — layout (sidebar on desktop, floating controls + bottom
  sheet under 720px) and colour tokens from the design reference, with dark mode.
- `templates/base.html` — gained `extra_head`, `body_class`, `extra_body` blocks.
- `resources/tests.py` — map page and payload tests, ranking tests, Near Me
  endpoint tests, and `rank_nearby` tests.

## Open questions for the team
- Chips are OR-combined multi-select; the mockup doesn't settle single vs multi.
- With a chip active, buildings containing nothing in that category are
  hidden. The owner decided they should stay visible but faded; that change
  is parked until after the midterm.
