# Group B — Phase 8 build notes (task 3: parking availability on the map)

Branch: `group-b/phase-8` (= `origin/main` `d1da2b6`). Uncommitted, for review.

## Task

`docs/pipeline/shared/01-plan.md`, "Phase 8 — Parking simulation and
analytics", task 3 `[Group B]`: parking availability on the map and in the
detail panel; untracked facilities show "availability not tracked" rather
than a fabricated number. Group A's tasks 1, 2 and 4 (the simulation, the
cron job, the admin analytics page) are on `main` already
(`docs/pipeline/group-a/04-phase8-group-a-build-notes.md`); nothing of
theirs is re-implemented or changed here.

## What was built

- **Parking pin** (map): a small three-bar gauge at the pin's bottom-right,
  1, 2 or 3 bars filled for "Plenty of space", "Filling up" and "Nearly
  full"/"Full". The bar *count* carries the level, and the bar colour
  (`--rest` / `--food` / `--warn`) only repeats it, so the cue doesn't rely on
  colour alone. The pin's `title` (hover tooltip, and the accessible name of
  Leaflet's `role="button"` marker) is e.g. "East Deck 1 — Filling up, 75%
  full (simulated)". An untracked facility has no gauge, and its title says
  "Snyder Deck — availability not tracked".
- **Parking panel**: under "Deck · permit", "**147 of 588 spaces free**"
  with a visible **Simulated** tag, a fullness meter, "Filling up · 75%
  full" (just "Full" when nothing is free), and "Simulated occupancy, not
  live parking data." Untracked: "*Availability not tracked*" and no number.
- **Search results** (Parking group): the subtitle is "Deck · 147 of 588
  spaces free (simulated)" or "Deck · Availability not tracked".
- **`map_payload`**: every parking entry gains an `availability` key. The
  raw `total_spaces` and `occupied_spaces` are kept as before
  (`test_student_facing.py::test_map_payload_includes_parking_facility_pins`
  asserts them).
- **`resources/parking_display.py`** (new, Group B):
  `parking_availability(total_spaces, occupied_spaces)` is the one place for
  the copy and the levels. map.js never reads the raw counts.

Payload shape:

    tracked:   {"tracked": true, "simulated": true, "free": 147, "total": 588,
                "percent_full": 75, "level": "filling",
                "level_label": "Filling up", "text": "147 of 588 spaces free"}
    untracked: {"tracked": false, "text": "Availability not tracked"}

## Decisions (with sources)

1. **Fullness levels and thresholds.** The plan gives none. I used three
   levels to match the design reference's three-step availability vocabulary
   ("empty · moderate · full", also used by the ranking's availability bonus),
   worded for parking: under 60% full is "Plenty of space", 60-89% is
   "Filling up", 90% and up is "Nearly full", and no space free is "Full".
   The thresholds are my call; they sit in one `LEVELS` list in
   `parking_display.py`.
2. **Availability formula.** "(total_spaces − occupied_spaces) ÷
   total_spaces" (design reference, "Derived at query time, never stored").
   Percent full is rounded down, so "100% full" only shows when no space is
   free. `occupied_spaces` is clamped to `[0, total_spaces]`, so an admin
   lowering `total_spaces` never shows a negative count.
3. **Zero `total_spaces` is treated as not tracked** (from the brief). Group
   A's `step_occupancy` also returns 0 for a zero total, and "N of 0 free"
   means nothing. Null is the model's documented "not tracked" state
   (`ParkingFacility` docstring; plan §6 Unknowns: "leaving `total_spaces`
   null where unknown and showing 'not tracked'").
4. **What counts as a "displayed availability figure"** (acceptance: each
   carries a visible "simulated" label). The panel's figures sit beside a
   visible "Simulated" tag and above the "Simulated occupancy" note. The
   search row says "(simulated)" inline. The pin shows **no number** (a
   34px pin has no room for one plus a label), only the bar gauge, and its
   tooltip says "(simulated)".
5. **Computed server-side, not in map.js.** It follows the `tip_display.py`
   pattern (a Group B read-side helper feeding `map_payload`). That keeps the
   copy testable with pytest and keeps map.js off the raw counts. The old
   Group B test that blocked raw counts in map.js (the pre-Phase-8 owner
   hold) is repurposed rather than deleted (see Tests).
6. **Saved page: no change.** `/saved/` lists only buildings and resources.
   Its parking section was never built (`saved.html` header;
   `10-map-favorites-build-notes.md`, Q12 resolution: "The Saved page's
   parking section is still a separate, not-yet-built UI piece"). The brief
   says "Saved page parking rows if they exist", and they don't. Adding the
   section would be unplanned scope, so it is listed under Known gaps.
7. **Freshness.** The map reads whatever Group A's cron job last wrote, when
   the page loads. There is no polling or live refresh: the plan doesn't ask
   for it, and the command only runs every 10 minutes.
8. **Visual language.** Only existing tokens are used (`--surface`,
   `--surface-2`, `--line`, `--line-strong`, `--ink-2`, `--rest`, `--food`,
   `--warn`). They are defined for light, dark and the Profile toggle in
   `map.css`, and the pill tag follows the redesign's "62% full" pill
   (`docs/redesign/Explore-Map-B.dc.html`). No Phase 19 work was done.

## Files

- Created `resources/parking_display.py`: the display helper.
- Created `resources/test_phase8_parking_ui.py`: 17 test cases (helper levels,
  rounding and clamping, untracked null and 0, payload key with the raw
  fields kept, payload following a simulation step, map.js copy and labels).
- Modified `resources/views.py`: `map_payload` adds `availability` to each
  parking entry, and its docstring says so. Nothing else in the file was
  touched.
- Modified `static/resources/map.js`: availability helpers, pin gauge and
  title, panel block, search subtitle, and the panel's header comment.
- Modified `static/css/map.css`: `.cc-park-gauge`, `.cc-park-avail`,
  `.cc-park-figure`, `.cc-sim-tag`, `.cc-park-meter`, `.cc-park-untracked`.
- Modified `resources/tests.py` (Group B section): renamed
  `test_map_popups_never_show_parking_space_counts` to
  `test_map_popups_show_parking_counts_only_from_the_availability_summary`.
  It keeps the "no raw `total_spaces`/`occupied_spaces` in map.js"
  assertions and adds one that map.js reads `p.availability`.

## How to run / test

    python manage.py migrate && python manage.py seed_demo
    python manage.py step_parking_occupancy      # Group A's; moves the numbers
    python manage.py runserver                   # open /map/, tap a parking pin
    pytest resources/test_phase8_parking_ui.py

The seed has no untracked facility (every seeded row has `total_spaces`). To
see "Availability not tracked", clear `total_spaces` on a facility in
`/admin/`.

## Tests and checks

- **Baseline**, a clean `git archive HEAD` export of `d1da2b6`: 4 failed,
  895 passed, 1 skipped. An earlier baseline run that overlapped my first
  edits had 6 failed, 893 passed. Every failure across both runs is a known
  Windows flake. The timestamp-tie ordering tests are
  `test_favorites_for_resolves_to_real_objects_newest_first`,
  `test_notification_creation_default_ordering_and_str` and
  `test_reports_are_ordered_newest_first`. The SQLite concurrency tests are
  `test_concurrent_presidency_transfers_never_leave_two_presidents`,
  `test_concurrent_registrations_for_the_last_seat_never_oversell_capacity`
  and `test_concurrent_resolved_votes_resolve_the_tip_exactly_once`.
- **After the change**: 5 failed, 911 passed, 1 skipped (17 more tests than
  baseline: the 17 new test cases in `test_phase8_parking_ui.py`, counting the
  parametrised level cases).
  - Four failures match the baseline list:
    `test_favorites_for_resolves_to_real_objects_newest_first` and the three
    concurrency tests.
  - The fifth, `tests.py::test_bell_badge_counts_only_notifications_after_notifications_seen_at`,
    is the same timestamp-tie kind (its "After" notification can get the same
    `created_at` as `seen_at`). It passed 5 of 5 times when run alone, and it
    doesn't touch parking.
  - Every Phase 8 and parking test passes.
- `ruff check .`: all checks passed. `black --check .`: 95 files unchanged.
  `makemigrations --check --dry-run`: no changes detected.
- **Manual (headless Chrome via CDP, throwaway SQLite DB, port 8774, server
  stopped after).** Seeded the DB, stepped occupancy, then set Union Deck to
  about 30% full, East Deck 1 to 75%, East Deck 2 to 100% and Snyder Deck to
  `total_spaces=None`. Checked:
  - Desktop 1280px light: Union Deck panel reads "709 of 1012 spaces free
    [Simulated]", with the meter and "Plenty of space · 29% full".
  - Desktop dark: East Deck 1 panel reads "147 of 588 [Simulated]" and
    "Filling up · 75% full"; the pins show 2-bar and 3-bar gauges.
  - Full: East Deck 2 reads "0 of 539 spaces free [Simulated]" and "Full".
  - Phone 390px dark: Snyder Deck bottom sheet reads "Availability not
    tracked", with no gauge on its pin.
  - Phone light: the Union Deck sheet fits above the tab bar.
  - Search "deck": every row shows "(simulated)" or "Availability not
    tracked".
  - All 29 parking pins carry `role="button"` and a level title ending
    "(simulated)".
  - Not checked: a real phone, or a real screen reader.

## Coordination requests

- **Group C (seed):** no seeded facility has a null `total_spaces`, so the
  "Availability not tracked" state can't be demoed from a fresh seed. Group
  A's Phase 8 notes raise the same point. Suggest seeding one real lot whose
  count PaTS doesn't publish with `total_spaces: None`. I didn't touch the
  seed.
- **Group A:** none needed. `parking.py`, the command and the model fields
  are used as they are.

## Known gaps

- Saved page parking section (see decision 6). Not built, as before.
- No live refresh of the numbers while the map stays open.
- The phone and screen-reader checks are still to do on real devices.
