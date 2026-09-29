# Group B — Frontend, Map & Events

## State
- Current phase: 4 (Near Me ranking). Phase 3 map is merged to `main`.
- Branch: `group-b/phase-4`, cut from `main` at `8c3779a`.
- Status: Phase 4 tasks 1–5 built, and the three Phase 3 map bugs are fixed
  (see "Added on `group-b/phase-4`" below). Not yet committed. Real-phone
  testing of Near Me is still to do.
- Owns the Phase 4 ranking as well as the Near Me UI, by owner decision
  (2026-09-29). `shared/01-plan.md` still lists ranking tasks 1, 2 and 5
  under Group A.
- Owns both the map/UI and the event backend + UI, per the plan revision.
  Event logic that was originally split to Group D now lives here entirely.
  (Note: `shared/01-plan.md` §3 still says event backend sits with Group A —
  one of the two needs correcting.)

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
