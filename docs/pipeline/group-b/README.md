# Group B — Frontend, Map & Events

## State
- Current phase: 3
- Current round: prototype
- Status: map prototype built on `group-b/phase3-map` (not yet merged). Covers
  Phase 3 tasks 1–7 at prototype quality; task 9 (PWA) not started.
- Owns both the map/UI and the event backend + UI, per the plan revision.
  Event logic that was originally split to Group D now lives here entirely.
  (Note: `shared/01-plan.md` §3 still says event backend sits with Group A —
  one of the two needs correcting.)

## Phase 3 prototype — what exists
Page at `/map/` (linked from the landing page). Verified against the
`seed_demo` dataset (8 buildings, 33 resources) in headless Edge at desktop
and phone widths, light and dark.

| Task | State |
|---|---|
| 1. Leaflet map, OSM tiles | Done. Fits to the seeded pins on load. |
| 2. Building + resource pins | Done. Sizes: building 40px, in-building 28px, standalone 22px. |
| 3. Icons from `Category.icon_key` | Done for the five seeded keys; unknown keys fall back to a dot. |
| 4. Hidden-pin badge | Done. See "How the badge works" below. |
| 5. Tap building → zoom + panel | Done. Events section is a placeholder until Phase 7. |
| 6. Category chips + search bar | Done. Chips are multi-select (OR). |
| 7. Grouped, expandable results | Done. Building-name matches bring all their resources and sort first. |
| 9. PWA | Not started. |

Not yet included: walk-time figures on the map (Haversine exists), favourite
buttons, Phase 8 occupancy stepping. `ParkingFacility` pins and report links
are on the map.

## How the badge works
The seed command gives in-building resources their building's exact
coordinates. `map.js` fans those out on a 14 m ring around the building so they
separate when zoomed in. At every zoom, any of a building's resource pins that
would sit under the building pin is hidden and counted in the badge. At the
default zoom every building shows a badge; at zoom 19 the pins separate and the
badges clear.

## Files
- `resources/views.py` — `campus_map` view; `map_payload()` serialises
  categories/buildings/resources, embedded in the page via `json_script`.
- `resources/templates/resources/map.html` — page shell.
- `static/resources/map.js` — all map behaviour (pins, badge, filters, search,
  panel).
- `static/css/map.css` — layout (sidebar on desktop, floating controls + bottom
  sheet under 720px) and colour tokens from the design reference, with dark mode.
- `templates/base.html` — gained `extra_head`, `body_class`, `extra_body` blocks.
- `resources/tests.py` — four map tests (page loads, payload shape incl.
  standalone resources, script-tag escaping, fixed query count).

## Open questions for the team
- Should `/` become the map (the Phase 3 deliverable says "open the site and
  see the map"), replacing the placeholder landing page?
- Chips are OR-combined multi-select; the mockup doesn't settle single vs multi.
- With a chip active, buildings containing nothing in that category are hidden
  too. Keep, or always show buildings?
