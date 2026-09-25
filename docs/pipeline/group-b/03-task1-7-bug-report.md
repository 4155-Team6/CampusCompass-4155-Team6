# Group B — Phase 3, Tasks 1-7 — Tester report

- **Group:** B (Frontend, Map & Events)
- **Phase / Round:** 3 / 1 (prototype)
- **Branch:** `group-b/phase3-map` (not yet merged to `main`), commit `251eaad`
- **Scope tested:** Phase 3 tasks 1-7 (Leaflet map, pins, icons, badge, tap-to-panel,
  chips + search, grouped/expandable results). Task 8 (Haversine, Group C) and
  task 9 (PWA, Group B but explicitly not started) are out of scope for this
  round and are noted, not scored.
- **Build notes used:** no `p3-r1-build.md` exists in `docs/pipeline/group-b/` —
  confirmed by listing the directory (only `README.md` is present). I used
  `docs/pipeline/group-b/README.md` as the coder's self-report in its place,
  since that is where the phase-3 claims and the file map actually live. Not a
  bug, just recording which document I treated as "build notes" since the
  naming convention used by group-a/group-d wasn't followed here.

## Verdict

**Pass, no critical or major bugs.** The prototype does what tasks 1-7 and the
plan's Phase 3 acceptance criteria ask for, and I could confirm every claim in
the README against the real code and real seeded data (44 buildings / 47
resources, well over the 30/25 minimums), not just by reading the
self-report. `python manage.py check`, `migrate`, `makemigrations --check
--dry-run`, `check_seed_drift`, the full `pytest` suite (30/30), `black
--check .`, and `ruff check .` are all clean — this branch would pass CI as
configured and introduces no regression to any earlier phase. I found **3
minor issues** (one UX/empty-state gap that's real but edge-case, one stale
doc-comment, one process/documentation misunderstanding about task ownership
that is not a code bug at all but needs correcting before Phase 7). I wrote
and ran adversarial tests beyond the existing suite (XSS payload variety,
totally empty database, real-seed round trips) and found no gaps in the
existing escaping/query-count tests. Two things remain genuinely unverified
because I have no browser: literal mobile-viewport rendering, and driving the
page by mouse/touch rather than through the Django test client plus code
reading.

**Bug count:** 0 critical, 0 major, 3 minor. Plus 1 named process/documentation
finding (not a code bug) and 2 explicit "working as intended" determinations
requested by the brief, below.

---

## What I tested and how

1. **Environment**: local Postgres via the project's `venv`, `.env` present.
   Confirmed `check_seed_drift` reported clean before touching anything:
   ```
   $ python manage.py check_seed_drift
   Checking buildings...
   Checking categories...
   Checking parking facilities...
   Checking resources...
   Checking test users...

   No drift found.
   ```
   Proceeded on this clean baseline as instructed.
2. `python manage.py check` → `System check identified no issues (0 silenced).`
3. `python manage.py migrate` → `No migrations to apply.`
4. `python manage.py makemigrations --check --dry-run` → `No changes detected`
   (exit 0).
5. `python -m pytest -v` → **30 passed**, 13 warnings (all the pre-existing
   "no `staticfiles/` directory" warning, unrelated to this branch). No test
   from any earlier phase (Report model, StudentProfile, admin widgets) broke.
6. `black --check .` → `All done! 17 files would be left unchanged.`
   `ruff check .` → `All checks passed!`
7. Queried the real, seeded dev database directly (not a test DB) via
   `manage.py shell` and via the actual `Client().get("/map/")` payload to
   cross-check counts against the acceptance criteria rather than trusting the
   README's numbers (which cite an older 8-building/33-resource dataset):
   ```
   Buildings: 44
   Resources: 47
   Standalone resources (building null): 8
   Categories: [('Charging','plug',3), ('Food','tools-kitchen-2',2),
                ('Parking','parking',3), ('Quiet Study','books',3),
                ('Rest','armchair',1)]
   ```
   Live `/map/` payload matched exactly: `buildings: 44`, `resources: 47`.
8. Wrote and ran three ad hoc pytest files (not committed, deleted after the
   session) against the real Django test client:
   - Real-seed round trip for **Atkins** (a building with 7 resources, all
     sharing the building's own coordinates) — confirmed the payload includes
     all 7 with correct `building_id` and `category_ids`, and that the count
     in the payload equals `Resource.objects.filter(building__name="Atkins").count()`.
   - A totally empty database (`Category`, `Building`, `Resource` all empty) —
     confirmed the view returns 200 and the payload is exactly
     `{"categories": [], "buildings": [], "resources": []}`, not a 500 or a
     malformed script tag.
   - An adversarial-XSS test beyond the existing
     `test_map_payload_escapes_script_breaking_names`: case-varied closing
     tags (`</SCRIPT>`), a name with an `onerror` payload, quotes + backslashes,
     a right-to-left override character, emoji, embedded newlines/tabs, a
     closing-tag variant with a space before `>`, and an already-HTML-encoded
     string. All seven round-tripped byte-identical through the payload and
     none of their literal breakout sequences appeared unescaped in the
     rendered HTML.
   - A direct query-count capture (`CaptureQueriesContext`) against the same
     scenario the existing `test_map_page_query_count_does_not_grow_with_resources`
     uses, to see the *actual* number, not just that it's under the ceiling.
9. Read `resources/views.py`, `resources/templates/resources/map.html`,
   `static/resources/map.js` (full 600 lines), `static/css/map.css` (full
   480 lines), `campus_compass/urls.py`, `templates/base.html`, and the diff
   of both against `main`.

---

## Confirmed non-issues (checked and found fine, not just trusted)

- **Pin counts far exceed the acceptance floor.** Live payload has 44
  buildings and 47 resources (>= 30 and >= 25 respectively), and I confirmed
  by comparing `len(payload["buildings"])`/`len(payload["resources"])`
  against `Building.objects.count()`/`Resource.objects.count()` that
  `map_payload()` serializes the *entire* table each time — there is no
  filtering, pagination, or hardcoded subset silently dropping rows.
- **Category filter is real client-side filtering, not cosmetic.** Read
  `matchesFilter()`, `refreshPins()`, and `onFilterChange()` in `map.js`:
  selecting a chip adds its category id to `selectedCategoryIds`; every pin
  (building and resource) is re-evaluated against that set on every filter
  change and on every `zoomend`, and pins are actually added/removed from the
  Leaflet layer group (`setVisible`), not just hidden with CSS. Clearing the
  filter (`selectedCategoryIds = {}`) makes `hasFilter()` false, and
  `matchesFilter` then returns `true` unconditionally for everything,
  restoring all pins. This matches the acceptance criterion exactly.
- **Search is substring, case-insensitive, and not fragile.** `includes()`
  lowercases both sides and uses plain substring `indexOf` — not a regex, not
  an exact match, not case-sensitive, and works on partial words (e.g. "atk"
  would match "Atkins"). Building matches also check `campus_number`. This
  directly addresses the "read the search implementation to confirm it's not
  doing something fragile" instruction — it isn't.
- **Building-name search brings all of that building's resources, not just
  text-matching ones.** Traced the logic in `renderResults()`:
  `hits = b.resources.filter(r => matchesFilter(r) && (nameHit || resourceMatchesQuery(r, q)))`.
  When `nameHit` is true, the second clause short-circuits to true, so every
  one of the building's resources is included (still subject to the active
  category chips, correctly). Verified against real data: searching "Atkins"
  would surface all 7 real seeded resources under it, not a filtered subset.
- **Tapping a building with real resources renders correctly, traced
  end-to-end without a browser.** Used the Django test client against the
  real seeded DB to fetch `/map/`, confirmed Atkins (7 resources, all
  category-tagged) appears in the payload with correct `building_id` linkage,
  then traced `openBuildingPanel()`'s rendering path by hand: `inside =
  b.resources.filter(matchesFilter)` = all 7 with no filter active,
  `inside.length` (7) drives the "Inside (7)" heading and a real `<ul>` of 7
  `resourceItem()` rows. This is the acceptance criterion's "building WITH
  resources" case the tester's own manual browser pass didn't happen to hit
  (they tested Bioinformatics, which has 0).
- **Badge math checks out, including the multi-resource case.** Verified by
  hand-computing OSM Web Mercator resolution at the seeded latitude (~35.3°N):
  at `CAMPUS_ZOOM` (16) the fan-out ring radius (14 m) is ~7 px on screen —
  under the `overlapPx` threshold (30 px) — so a building's resources are
  correctly hidden and counted at the default zoom. At `BUILDING_ZOOM` (19)
  the same 14 m is ~57 px — over the threshold — so pins separate and the
  badge clears, exactly as the README describes. I checked this against a
  **real building with 7 co-located resources (Atkins)**, not just a
  hypothetical single-resource case: the ring fan-out (`(2π × i) / colocated.length`)
  has no division-by-zero risk for `colocated.length === 0` because `forEach`
  never executes its callback on an empty array, and I confirmed a building
  with exactly one resource (**King**, "Waiting area") produces a single,
  well-defined angle (`-π/2`) with no error. I also found a **real,
  non-synthetic edge case already present in the seed data**: two resources in
  Cone University Center ("Subway", "Wild Blue") sit at genuinely distinct
  coordinates ~33-37 m from the building, not the building's own coordinates —
  these correctly skip the ring fan-out (`colocated` filters on <5 m) and use
  their real position directly, which is still close enough to register as
  "hidden under the building" at zoom 16 and separate at zoom 19. This is the
  correct, intended behavior for the badge (which is about visual overlap at
  the current zoom, not literal identical coordinates), and it means this code
  path is genuinely exercised by real data, not just by the common
  same-coordinates case.
- **No server-side crash on a totally empty database.** `Category`,
  `Building`, and `Resource` all empty → `/map/` still returns 200 with
  `{"categories": [], "buildings": [], "resources": []}`. I could not drive
  the client-side result (no browser), but reading `map.js` shows this is
  safe: `allPoints.length > 1` guards `fitBounds` (so it isn't called with an
  empty array), and `renderIdle()` would print "0 buildings and 0 resources on
  the map" — an explicit zero, not a blank void.
- **No XSS gap beyond what the existing test already covers.** The existing
  `test_map_payload_escapes_script_breaking_names` is well-targeted (it uses
  Django's `json_script` filter, which HTML-escapes `<`, `>`, and `&`
  regardless of case or context — this is the actual Django-level mechanism at
  work, not incidental). My adversarial suite (case-varied tags, an `onerror`
  payload, quotes/backslashes, an RTL override character, emoji, embedded
  newlines, an already-HTML-encoded string) found no gap: all seven round-trip
  correctly and none of their breakout sequences appear unescaped. I also
  confirmed `map.js` never inserts database text via `innerHTML` — the only
  `html:` property use in `el()` calls is for the three static, hardcoded SVG
  icon strings (`ICONS` constants), never for a name/description/hours value.
- **The query-count test is real and would catch a regression.** I captured
  the actual queries for the same 20-resource scenario the existing test uses:
  4 queries total (categories, buildings, resources, one M2M prefetch query
  for categories). The test's ceiling of 6 leaves a margin of exactly 2 — not
  so tight it's flaky, not so loose it would hide a real N+1. If someone
  removed `prefetch_related("categories")`, 20 resources would cost roughly
  20 additional per-row queries, which would obviously blow past 6 and fail
  the test. This is a meaningful regression guard, not a rubber-stamp
  assertion.
- **Routing is coherent.** `campus_compass/urls.py` adds `path("map/",
  campus_map, name="map")` without touching the existing `""` (landing) or
  `admin/` routes. `templates/landing.html` gained one link to the map; `git
  diff main` confirms `base.html`'s new `extra_head`/`body_class`/`extra_body`
  blocks default to empty content when unused, so `test_landing_page_loads`
  (which passed in the full suite run) is unaffected — the landing page's
  rendered `<body class="">` is cosmetically different but not functionally
  different from `<body>`.
- **Task 9 (PWA) is genuinely not started**, confirmed by `grep`: no
  `manifest.json`, no service worker file, no registration script anywhere in
  `static/`, `templates/`, or the map view/template. Correctly out of scope
  for this round, not a defect.
- **Icon fallback works as documented.** `ICONS[key] || ICONS.default` — an
  unknown `icon_key` renders a plain dot rather than breaking.

---

## Bug reports

### BUG-1: No empty-state feedback on the map canvas when a category filter matches zero pins

**Severity:** minor
**Category:** UX (empty/partial states)
**Location:** `static/resources/map.js:273-313` (`refreshPins`), interacting
with the seeded `Category` "Parking"
**Cross-group:** no

**What broke**

Selecting a category chip whose category currently has zero matching
resources makes every pin on the map — building pins included — disappear,
with no message anywhere telling the user why the map is empty. This is
reproducible **today** with the real seed data: I confirmed via both a direct
ORM query and the live `/map/` payload that the "Parking" category (seeded at
`rank_tier 3`, `icon_key "parking"`, per the plan's Phase 2 task 7) has
**zero** resources tagged with it:
```
>>> Resource.objects.filter(categories__name="Parking").count()
0
```
Tracing `refreshPins()`: with the Parking chip selected, `hasFilter()` is
true, and for every building `matching = b.resources.filter(matchesFilter)`
is empty, so `showBuilding = !hasFilter() || matching.length > 0 ||
b === openBuilding` evaluates false for all 44 buildings (none is the open
one), and no resource anywhere matches either, since none carries that
category. The result is a fully blank map with no overlay, no toast, and no
sidebar update (the idle hint text is not re-rendered on a filter change at
all — see BUG-2). This is a structural gap, not a one-off: it will recur for
any category that currently has no seeded members, not just Parking.

**Steps to reproduce**

1. From a clean seeded database (`python manage.py seed_demo` on empty DB, or
   the current dev DB as-is), load `/map/`.
2. Click the "Parking" filter chip (or, at the code level: set
   `selectedCategoryIds = {19: true}` where 19 is the live "Parking" category
   id, and call `onFilterChange()`).

**Expected behavior**

Per this project's own UX conventions (status visibility / empty states: "a
blank screen and a legitimate zero must not look alike... nothing leaves the
user guessing whether something worked"), a filter producing zero matches
should say so somewhere the user can see — e.g. a "No Parking spots on the map
yet" message, matching the existing "No places match ... " pattern already
used for zero search results in `renderResults()`.

**Actual behavior**

The map canvas goes completely blank with zero pins and no message. The
acceptance criterion's literal text ("Selecting a category chip hides every
pin not in that category; clearing it restores them") is technically
satisfied — clearing the filter does restore everything, I verified — but the
zero-match case has no feedback, which is the exact failure mode the
project's own UI conventions call out.

**Notes**

Rated minor rather than major because the underlying acceptance criterion
still passes, there is a trivial workaround (clear the filter), and it only
manifests for a category with literally no matching resources — which is
itself as much a seed-data completeness question (Group C's territory: no
Resource in the current seed set is tagged "Parking" even though the category
exists) as a map.js gap. Suggested fix: reuse the existing `renderResults()`
"No places match…" pattern, triggered from `onFilterChange()` when
`hasFilter()` is true and zero buildings/resources currently match, regardless
of whether a search query or building panel is open.

---

### BUG-2: Sidebar's "N buildings and M resources" hint is a static dataset-size label, not reactive to the active filter — determination requested by the review brief

**Severity:** minor
**Category:** UX (consistency / status visibility)
**Location:** `static/resources/map.js:369-379` (`renderIdle`), `:546-554`
(`onFilterChange`)
**Cross-group:** no

**What broke / determination**

Read the code specifically to answer whether this is a bug or intentional
fixed-total text, as instructed. It is a **fixed dataset-size label that is
never intended to reflect the active filter, and it is never recomputed when
a chip is toggled** — not merely "happens to look static because filtering
didn't change the count." `renderIdle()` interpolates
`data.buildings.length + " buildings and " + data.resources.length +
" resources on the map"` from the raw, unfiltered arrays. Critically,
`onFilterChange()` only re-renders the sheet when a building panel is open or
a search query is active (`if (openBuilding) openBuildingPanel(openBuilding);
else if (query) renderResults();`) — there is no `else` branch that touches
the idle hint, so toggling a chip with neither a building open nor a search
in progress leaves the idle text completely untouched, whether or not the
undelying totals would have changed under a hypothetical "filtered count"
interpretation. This confirms the behavior observed in the reviewer's manual
browser pass (count stayed at "44 buildings and 47 resources" before and
after applying "Charging") is not a fluke — it is the only possible outcome
of this code path today, by construction.

Given the acceptance criteria never mention this hint text at all (it's a
Group-B-authored affordance, not a plan requirement), I am **not** filing this
as a criterion failure. But it is a real, if minor, UX inconsistency: the map
canvas visibly changes (pins hide/show) while an adjacent piece of text
implies nothing did, on the same screen, at the same time. That mismatch is
exactly the "does the interface say what state it's in" class of defect.

**Steps to reproduce**

1. Load `/map/` with no search and no building open (idle state).
2. Note the hint text: "Tap a building to see what's inside, or search for a
   place. 44 buildings and 47 resources on the map."
3. Click any chip with real matches, e.g. "Charging".
4. Observe: pins visibly change on the map; the hint text is byte-identical.

**Expected behavior**

Not prescribed by the plan. If the intent is "total dataset size," it's
working as designed and only needs a wording tweak (e.g. "44 buildings and 47
resources total") to stop implying it's live. If the intent was ever "how much
is currently shown," it would need `onFilterChange()` to re-render the idle
hint using post-filter counts.

**Actual behavior**

As described above — confirmed via code, not just observation.

**Notes**

Recommend the team pick one of the two readings explicitly (this is listed as
one of Group B's own "open questions," though not phrased this way) and, if
keeping it as a fixed total, reword it so it doesn't read as filter-reactive.

---

### BUG-3: Stale comment claims `map.js`'s `CAMPUS_CENTER` matches `resources/widgets.py`'s default center, but the coordinates differ

**Severity:** minor
**Category:** unit (docstring/comment accuracy — "where the name and the
behavior disagree, the name is a bug too" extended to comments making a false
claim)
**Location:** `static/resources/map.js:20-22`
**Cross-group:** no

**What broke**

```js
// UNC Charlotte main campus. Matches resources/widgets.py.
var CAMPUS_CENTER = [35.3071, -80.7338];
```
`resources/widgets.py:16` defines `_DEFAULT_CAMPUS_CENTER = (35.30580786,
-80.73218387)` — the admin map widget's default center for a fresh add form.
These are two different points on campus, roughly 140-150 m apart, not the
same value the comment claims.

**Steps to reproduce**

1. `grep -n "CAMPUS_CENTER" static/resources/map.js`
2. `grep -n "_DEFAULT_CAMPUS_CENTER" resources/widgets.py`
3. Compare the two coordinate pairs.

**Expected behavior**

A comment asserting two values "match" should mean they're the same value, or
should be removed/reworded if they're only "roughly the same place."

**Actual behavior**

The values differ. Functionally this is harmless today: `map.js` only uses
`CAMPUS_CENTER` as the initial `setView` target before `map.fitBounds(...)`
immediately re-centers on the real data whenever there are 2+ points on the
map (true for every seeded scenario I checked — 44 buildings + 47 resources).
It would only matter on a database with 0 or exactly 1 total pin, where
`fitBounds` is skipped by the `allPoints.length > 1` guard and the map would
render centered on `map.js`'s value, not the widget's.

**Notes**

Cosmetic; no observed functional impact given current and realistic seed
sizes. Trivial fix: update one of the two constants to match the other, or
drop the "Matches resources/widgets.py" claim from the comment.

---

## Requested determinations

### "Parking" chip vs. the `ParkingFacility` model

**Determination: working as intended, no conflation found in code or in what
reaches the user — but see BUG-1 for a real consequence of it.**

Read `map_payload()` (`resources/views.py`) end to end: it imports and
serializes only `Category`, `Building`, and `Resource` — `ParkingFacility` is
never imported, queried, or referenced anywhere in `views.py`, `map.html`, or
`map.js`. The "Parking" chip in `map.js` is built purely from
`data.categories`, i.e. the `Category` row named "Parking" (seeded at
`rank_tier 3` per the Phase 2 plan, `icon_key "parking"`) — an entirely
different, unrelated database concept from the `ParkingFacility` model (which
holds real parking decks/lots with `total_spaces`/`occupied_spaces`/permit
types, seeded 29 rows in the current dev DB, and is explicitly Phase 8 scope
per the plan). Nothing in the code merges or confuses the two: there is no
`ParkingFacility` pin, no `ParkingFacility` query, and no label in the UI that
claims to show deck/lot data. The chip's label is simply the literal
`Category.name`, "Parking," same as any other chip.

The one real consequence, which I did verify against the live payload rather
than assume, is that **zero resources in the current seed data actually carry
the "Parking" category** — so the chip exists, is correctly wired, and does
nothing visible today (see BUG-1). That's a seed-data completion gap, not a
conflation bug, and not Group B's code defect. I'm flagging the *naming*
overlap itself only as a forward-looking risk: once Phase 8 adds real
`ParkingFacility` pins to the map, having a `Category` also named "Parking"
with its own separate chip could read as duplicated/confusing UI unless the
two are visually or textually distinguished at that point. Not an action item
for this round.

### Sidebar count text vs. active filter

**Determination: see BUG-2 above — confirmed by code to be a static,
non-reactive total, not a bug against any stated acceptance criterion, but a
real (minor) status-visibility inconsistency worth a team decision.**

---

## Process/documentation finding (not a code bug)

### Group B's README incorrectly claims ownership of the event backend

`docs/pipeline/group-b/README.md` states:

> Owns both the map/UI and the event backend + UI, per the plan revision.
> Event logic that was originally split to Group D now lives here entirely.
> (Note: `shared/01-plan.md` §3 still says event backend sits with Group A —
> one of the two needs correcting.)

I read `docs/pipeline/shared/01-plan.md` in full, specifically to check which
document is actually wrong, since the README frames this as an open
discrepancy. The plan is internally consistent and unambiguous on this point
in every place it comes up:

- Section 3 (task-groups table): `"A: Models, business logic, ranking
  algorithm, event backend, occupancy simulation"`; `"B: Leaflet map, all UI
  templates, Events tab, notification bell"`; and, immediately below the
  table: `"Event backend logic sits with Group A; the Events tab and UI sit
  with Group B. Group D owns clubs and membership only."`
- Phase 7 (Events and registration): tasks 1-8 (the `Event` model,
  `EventRegistration`, registration/capacity/waitlist logic, overlap warnings,
  member visibility rules, cancellation/archival, the `completed` status
  transition) are **all** tagged `[Group A]`. Tasks 9-12 (Events tab UI, event
  pins on the map, event creation/editing forms gated by `can_post_events`,
  and a student's own registrations view) are **all** tagged `[Group B]`.

There is no version of the plan anywhere in this file that gives Group B the
event backend — the README's claim that "the plan revision" moved it, and
that Group D was the "original" backend owner (the plan gives Group D "clubs
and membership only," never events), don't match the document I read. This
reads as a genuine misunderstanding on Group B's side, not an ambiguity in the
plan the README correctly noticed. If uncorrected, this risks Group B
building event backend logic (registration/waitlist/capacity/visibility
rules) at Phase 7 that duplicates or conflicts with Group A's Task 1-8 work,
exactly the kind of cross-group collision the plan's own "Risks" section
(Group B carries the most UI, mitigated by moving event backend logic to
Group A) is trying to prevent. Flagging this now, before Phase 7 starts, so
the team can correct Group B's README rather than let the misunderstanding
carry forward into actual duplicated code.

---

## What I could not test (and why)

- **No browser tool available in this environment.** Everything reported as
  "confirmed" above was checked via the Django test client, direct ORM
  queries against the real seeded dev database, and careful reading of
  `map.js`/`map.css`, not by clicking. Specifically unverified by me:
  - The literal on-screen result of clicking a pin, dragging the map, or
    tapping a chip (I traced the JS logic and, where possible, verified the
    server-side data it operates on, but did not drive a pointer).
  - Whether the badge actually *renders visually* correctly (font size fitting
    the circle, badge position, z-index stacking against tiles) — only the
    underlying show/hide and count math was verified.
  - Any transient/animation behavior (`flyTo` duration, popup open timing).
- **Mobile/phone-width responsive layout is genuinely unverified, stated
  plainly rather than assumed fine.** The reviewer who briefed me could not
  get a resize tool to work either, so no one has driven this at an actual
  narrow viewport this round. What I can offer as partial evidence, not
  verification: `static/css/map.css` has a real `@media (max-width: 720px)`
  block (lines 421-480) that meaningfully restructures the layout — it
  switches `.cc-app` from a CSS grid with a fixed `--side-width: 22rem`
  sidebar to floating, `position: absolute` controls over a full-bleed map,
  turns the results sheet into a bottom sheet capped at `55%` height with
  `env(safe-area-inset-bottom)` padding, and hides the idle hint entirely on
  mobile (`.cc-sheet--idle { display: none; }` inside that same media query).
  This shows real responsive-design *intent* consistent with the README's
  claim, but I have not seen it render at any width and cannot confirm things
  like actual touch-target sizes, whether the 55%-height sheet leaves enough
  map visible to tap a pin underneath it, or whether `env(safe-area-inset-*)`
  behaves as expected on a real device.
- **Group C's Task 8 (Haversine walk-time)** — not yet integrated, per the
  README, and not present in `map.js` or the payload (no "N min walk" figures
  anywhere in the reviewed code). Correctly out of scope for tasks 1-7; not
  evaluated as a defect.
- **Task 9 (PWA)** — confirmed not started (see "Confirmed non-issues"), not
  scored against the Phase 3 PWA acceptance criterion since that criterion
  belongs to task 9, not tasks 1-7.
- **Live Render deployment (Phase 3 task 10, Group E's job)** — this review
  was against the local branch only; I did not check the live URL.
- **Accessibility beyond what's visible in markup** (screen reader behavior,
  focus order, actual contrast ratios) — no assistive-tech tooling available;
  I only confirmed structural affordances exist (`aria-live="polite"` on the
  results sheet, `aria-pressed` state on chips, `aria-label`s on the search
  input and map container, real `<button>` elements for every interactive
  chip/item rather than clickable `<div>`s).

## What held up well

- The entire data path from Postgres to the rendered payload: correct row
  counts (44/47, both well over the acceptance floor), correct standalone
  (`building_id: null`) handling, correct `category_ids` linkage, verified
  against real seeded rows (Atkins, King, Cone University Center), not just
  synthetic test fixtures.
- The escaping story is genuinely solid — `json_script` plus never using
  `innerHTML` for database content is the right pattern, and it held up
  against a wider adversarial set than the existing single-case test covers.
- The badge/ring-fanout math is correct and was checked against a real
  multi-resource building (Atkins, 7 resources) and a real non-colocated case
  already present in the seed data (Cone University Center), not just the
  simple single-resource scenario.
- Search is genuinely substring/case-insensitive and genuinely brings a whole
  building's resources along on a name match — not the fragile
  exact-match-only implementation the review brief asked me to rule out.
- Category filtering is real client-side state, correctly re-applied on both
  filter change and zoom change, and correctly restored on clear.
- No regressions anywhere: full suite (30/30), lint, migrations, and
  `check_seed_drift` are all clean, and the diff to `base.html`/`urls.py` is
  minimal and backward-compatible.

---

## Acceptance criteria — pass/fail (Phase 3, tasks 1-7 only; task 9 out of scope)

| Criterion | Result |
|---|---|
| The live URL shows a map with at least 30 building pins and 25 resource pins | **Pass** (tested locally, not the live Render URL — that's Group E's task 10, not evaluated here). 44 buildings / 47 resources confirmed in both the DB and the live payload. |
| Selecting a category chip hides every pin not in that category; clearing it restores them | **Pass.** Verified in `map.js` logic; also confirmed the specific zero-match case (Parking) still technically satisfies this criterion even though it has no user feedback (BUG-1). |
| Typing a building name into search returns that building with its resources nested beneath it | **Pass.** Confirmed both by the reviewer's manual browser test (Atkins) and by tracing `renderResults()`'s `nameHit` logic against real multi-resource data. |
| Tapping a building pin opens the panel and the panel lists that building's resources | **Pass.** Reviewer confirmed visually for a 0-resource building (Bioinformatics); I confirmed the code path and real payload for a 7-resource building (Atkins) that wasn't hit in the manual pass. |
| At least one building pin shows a numeric badge when zoomed out far enough to overlap its resources | **Pass.** Verified the underlying pixel-distance math by hand for real seeded coordinates at both `CAMPUS_ZOOM` (16, badge shows) and `BUILDING_ZOOM` (19, badge clears), matching the README's description exactly, and checked the zero-resource, one-resource, and multi-resource cases for edge-case correctness (no divide-by-zero, no crash). |
| The site can be installed to an iOS or Android home screen and opens full-screen | **N/A for this round** — this is task 9, confirmed not started, correctly out of scope for tasks 1-7. |

## Bug summary

| # | Title | Severity |
|---|---|---|
| BUG-1 | No empty-state feedback when a category filter matches zero pins | Minor |
| BUG-2 | Sidebar count text is a static total, not filter-reactive (by design, but inconsistent) | Minor |
| BUG-3 | Stale comment: `map.js` `CAMPUS_CENTER` doesn't actually match `widgets.py`'s default | Minor |

Plus one named process/documentation finding (event-backend ownership
misunderstanding in Group B's README) and two explicit working-as-intended
determinations (Parking chip vs. `ParkingFacility`; sidebar count text),
both above.
