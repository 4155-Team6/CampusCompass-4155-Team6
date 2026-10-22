# Group B — Phase 13 build notes (task 5: access status on pins and panels)

- **Group:** B
- **Task:** Phase 13 task 5 `[Group B]` "Status on pins and panels, for example
  'Open to all until 7:30pm, 49er ID until 10pm', and a changes-soon label"
  (`docs/pipeline/shared/01-plan.md`, "Phase 13 — Building access and open-now").
- **Branch:** `group-b/phase-13` (main `d1da2b6` + Phase 8 `f1f1eea`). Uncommitted,
  waiting for review. Nothing pushed, no git state changes.
- **Date:** 2026-10-21.

## What was built

Every building's door access, worded from Group A's `access.access_now`, now
shows on:

| Where | What students see |
|---|---|
| Building pin (map) | A small tag at the pin's bottom-right with the level's icon: unlocked padlock (open to all), ID card (49er ID required), locked padlock (restricted). No tag when access is unknown. A clock at the bottom-left when access changes within 30 minutes. The pin's title (tooltip / accessible name) says it in words: "Woodward Hall — Access: 49er ID required until 10pm. Changes soon: restricted from 10pm". |
| Building panel (map) | "Access:" + a level pill (icon + words) + a "Changes soon" pill when relevant; the status line ("Open to all until 7:30pm, 49er ID until 10pm"); the changes-soon line ("Changes soon: 49er ID required from 7:30pm"); the window note (e.g. Price Counseling "closed noon to 1pm"), the break/holiday/typical-hours context, and "As of 9:56 PM." (when the page was drawn). |
| Resource popup (map) | "Building access:" with the same pill(s), status line and changes-soon line (no note/context, to keep the popup short). Standalone resources show none. |
| Near Me row (map) | A fourth "Access" input under Priority / Distance / Availability: "Building: 49er ID required · changes soon". Level only, from the `near_me` row's `access_level` / `access_changes_soon`. |
| Building page `/buildings/<id>/` | An "Access" card: pill(s), status line, changes-soon line, note, context, and "Door access, not service hours. Source" linking `access_source_url` when set. |
| Resource page `/resources/<id>/` | The same card headed "Building access" for a resource inside a building; none for a standalone resource. |

Wording examples (all produced by `access_display`, all tested):

- open at noon: "Open to all until 7:30pm, 49er ID until 10pm"
- 8pm weekday: "49er ID required until 10pm" (never "closed")
- 10:30pm: "Restricted until 7am tomorrow, then open to all"; Friday night: "… until 7am Mon, …"
- break: "49er ID required until 6pm" + "Thanksgiving no classes schedule."; an
  unconfirmed break adds "(assumed: the access page does not confirm this break)"
- holiday: "Restricted" + "Labor Day: every building is restricted."
- typical-hours fallback: "Open to all" / "Restricted" with no clock times, + "From
  typical hours; no published access schedule."; changes soon: "Changes soon:
  restricted within 30 minutes"
- no data: "Access schedule not published" (`access_schedule_status =
  not_published`) or "Access not listed" (`unknown`)

## Files touched

Created:
- `resources/access_display.py` — Group B read-side helper (`access_display`,
  `format_clock`, `format_change`): turns an `AccessStatus` into label / status line /
  changes-soon text / context / note. Never decides access; same split as
  `parking_display.py` in Phase 8.
- `resources/templates/resources/_access_status.html` — the detail pages' Access card.
- `resources/test_phase13_access_ui.py` — 23 tests (wording, payload, map.js wiring,
  non-colour cue, detail pages).
- `docs/pipeline/group-b/16-phase13-build-notes.md` — this file.

Modified:
- `resources/views.py` (`map_payload` only) — one `access_now` per building (same
  snapshot as before), reused for Group A's `access` key and the new additive
  `access_display` key. No extra queries; Group A's keys unchanged.
- `resources/student_views.py` — `_access_context(building, heading)` added to the
  building and resource page contexts; module docstring updated.
- `resources/templates/resources/building_detail.html`, `resource_detail.html` — include
  `_access_status.html`; header comments updated.
- `static/resources/map.js` — access icons, "Building access" section
  (`accessDisplay`, `accessPinTitle`, `accessPinHtml`, `accessAsOfText`, `accessNodes`,
  `nearMeAccessText`), wired into the building marker, building panel, resource popup
  and Near Me inputs.
- `static/css/site.css` — `.cc-access*` pills (shared by detail pages and the map).
- `static/css/map.css` — `.cc-access-pin*` pin tags and the panel/popup block.
- `docs/pipeline/group-b/README.md` — Phase 13 section.

Not touched: `access.py`, `access_loader.py`, `access_schedule_data.py`, `ranking.py`,
models, migrations, seed, settings, other groups' tests and docs.

## How to run

    SECRET_KEY=x DEBUG=True python manage.py migrate
    SECRET_KEY=x DEBUG=True python manage.py seed_demo --full   # runs Group C's access loader
    SECRET_KEY=x DEBUG=True python manage.py runserver

`seed_demo` without `--full` does not load access windows, so every building then
reads "Access not listed" (or its typical-hours level).

## How to test

- `pytest resources/test_phase13_access_ui.py` (Group B) and
  `resources/test_phase13_access.py` (Group A, unchanged).
- `access_display(access_now(building, at), at=at, schedule_status=building.access_schedule_status)`
  with an aware `at` returns the dict described in its docstring.
- `/map/`: click any building pin → panel "Access:" line; open a resource from the
  panel → popup "Building access:"; Near me → From "Woodward Hall" → expand a row →
  "Access". `/buildings/<id>/`, `/resources/<id>/` → Access card.

## Acceptance criteria

Phase 13's criteria are mostly about Group A's rules and Group C's data; the table
says which part task 5 covers.

| Criterion | Status | Evidence |
|---|---|---|
| Task 5: status on pins and panels, "Open to all until 7:30pm, 49er ID until 10pm", and a changes-soon label | **Met** | `test_open_building_reads_like_the_plan_example` (exact string), `test_changes_soon_label_names_the_next_level_and_time`, `test_map_js_draws_access_from_the_payload_not_its_own_rules`; screenshots below. |
| Every seeded building has windows with a source URL, or an explicit "access schedule not published" value | **Not met in the data (Group C)**; UI ready | UI shows "Access schedule not published" for `not_published` (`test_not_published_building_page_says_so`). In a fresh `seed_demo --full` DB, 36 buildings are `published`, **18 are still `unknown`** (none `own_page` / `not_published`), 5 of them on typical hours. See C-1. |
| At 8pm on a weekday a 7:30pm-cutoff building reads "49er ID required", not "closed" | **Met** (UI side) | `test_8pm_weekday_reads_49er_id_required_not_closed`, `test_building_page_shows_access_with_source` (8pm page). Real data at 8pm Wed 21 Oct: 21 buildings "49er ID required until 10pm". |
| Break schedule applies; holiday → every building restricted | **Met** (UI side) | `test_break_schedule_applies_and_is_named`, `test_unconfirmed_break_is_labelled_as_assumed`, `test_holiday_reads_restricted_for_every_building`. Real data, Thu 26 Nov noon: 54/54 restricted. |
| A building with no windows falls back to its typical times | **Met** (UI side) | `test_typical_hours_fallback_shows_the_level_without_clock_times`; level shown, times not (decision 2). |
| Ranking applies the closed penalty only for `restricted` | Group A's; unchanged | Group A tests pass. Near Me rows now show the building's access level, which is what explains a penalty. |
| Cue not colour alone; light/dark; desktop/phone | **Met** | `test_access_cue_is_not_colour_alone` (distinct icon per level; no hex colours in the new CSS block, only theme tokens); screenshots light/dark × desktop/phone. |
| No regression: Phase 8 parking, Phase 12 Directions | **Met** | `test_phase8_parking_ui.py`, `test_phase12_directions_ui.py` pass; `test_map_js_keeps_phase8_parking_and_phase12_directions`; parking panel screenshot text unchanged ("10 of 16 spaces free / Simulated / …", Directions, Report). |
| Students never see typical open/close times or Near Me scores | **Met** | Existing `test_detail_pages_never_show_structured_open_close_times_or_scores` passes; `test_typical_only_building_page_never_shows_its_typical_times` (with changes-soon on). |

## Decisions (with doc source)

1. **Wording lives server-side in `access_display.py`; map.js only draws it.** Source:
   the brief ("never re-implement the access rules"), Group A plan R4 ("the 'Access'
   wording is Group B's"), and the Phase 8 `parking_display.py` precedent. Times are
   formatted in America/New_York on the server, so a visitor's browser time zone
   cannot shift them. map.js never reads `today_windows` / `next_change_at` (tested).
2. **Typical-hours fallback shows the level only, never times.** Source: owner rule
   (README "Students see … never the score or the open/close times";
   `student_views.py` docstring; `test_detail_pages_never_show_structured_open_close_times_or_scores`).
   Phase 13 says only that typical times are kept "as a fallback" (task 2, acceptance,
   Revision 3 log row "with typical times kept as a fallback") — it does not say to
   display them, so the rule stands. The changes-soon label for these buildings says
   "within 30 minutes" instead of a clock time. Published windows (from the access
   page) are a new source and are shown with times, as task 5's example requires.
3. **Labels:** "Open to all" / "49er ID required" / "Restricted" are the model's own
   `AccessLevel` labels; later segments use the plan's short "49er ID". The heading is
   "Access" / "Building access", never "Hours" (plan deliverable). The free-text
   `hours` field is still shown as before (Group A plan T16: "the free-text `hours` is
   untouched").
4. **Unknown is not restricted.** `level None` → "Access not listed" or "Access
   schedule not published", dashed neutral pill, no pin tag. Source: Group A D10 /
   `access.py` header.
5. **Unconfirmed breaks are labelled as assumed.** Source: Group A plan R3 ("the
   `unconfirmed` flag is in every `AccessStatus` so Group B can label it") and the
   `CalendarPeriod` docstring ("so the UI can say so").
6. **Resource popups and the resource page inherit the building's access**; a
   standalone resource shows none. Source: the brief; Group A D7 (a resource's own
   typical hours are a ranking input only, so they are not shown).
7. **Near Me rows get an "Access" input (level only).** Source: Phase 13 deliverable
   "and ranking uses it"; the Near Me row is the panel that explains a rank, and the
   closed penalty now depends on access. Not explicitly listed in task 5 — flagged so
   the manager can drop it (one `inputs.push` line in map.js).
8. **"As of" line in the building panel.** The map payload is computed once at page
   load (`access_as_of`, Group A T16 "so staleness is knowable"); the panel says when.
   No auto-refresh (not in the plan).
9. **Hover card (Phase 19 "open or closed, today's hours") not built.** Visual
   guidance only: the pill + "until 11 PM" style in `Explore-Map-A` / `Resource-Detail`
   mockups informed the pill design.

## Coordination requests

- **C-1 (Group C): 18 seeded buildings have `access_schedule_status = "unknown"`.**
  The acceptance criterion needs each to be `own_page` (with windows and URL) or
  `not_published`. Task 1 names Atkins, the Student Union and Cone as own-page
  buildings; none has windows yet. Visible effect: Atkins' free-text hours say "49er ID
  required after 10pm … until 2am", but its typical-hours fallback reads "Restricted"
  after close. The UI will pick up whatever the loader sets with no change.
- **C-2 (owner / Group A, information):** the map page's embedded JSON carries
  Group A's raw `access` dict, which for a typical-hours building includes
  `today_windows` / `next_change_at` derived from `typical_open_time` /
  `typical_close_time`. Nothing displays them (same as the Near Me `score`, which is
  also in JSON but never shown). If the owner wants them out of the page source too,
  that is a change to Group A's payload contract, so it was not made here.
- **C-3 (Group A, information):** a window `note` (Price Counseling "closed noon to
  1pm") shows whenever that window is active, while the level still reads open at
  noon (Group A R4). Shown as a note under the status line, as designed.

## Manual checks (2026-10-21, ~9:56pm local)

Throwaway DB (`migrate` + `seed_demo --full`, which ran Group C's loader: 135 windows,
10 periods, 36 buildings matched), dev server on 127.0.0.1:8776, headless Chrome via a
scratch CDP script (stopped afterwards). Screenshots were in the session scratchpad,
not committed.

- Map, desktop light + dark, phone light + dark: Woodward Hall panel shows "Access:
  [ID card] 49er ID required  [clock] Changes soon", "49er ID required until 10pm",
  "Changes soon: restricted from 10pm", "As of 9:56 PM."; 41 building pins have a
  level tag, 22 a changes-soon clock. Tags sit clear of the tip and count badges.
- Resource popup (Atkins, 3rd floor silent zone): "Building access: Open to all /
  Changes soon / Changes soon: restricted within 30 minutes"; no times for this
  typical-hours building.
- Near Me from Woodward Hall: row shows "Access — Building: 49er ID required · changes
  soon"; score not shown.
- Parking panel (Alumni Lot): Phase 8 copy and Directions/Report links unchanged.
- Building and resource pages (light desktop, dark phone): Access card renders,
  "Source" link present for published buildings.
- No JS errors after fixing one found during this check (compact popup passed an
  empty array as a child; fixed before handoff).

## Test and lint results

| | Baseline (clean `HEAD` export) | After |
|---|---|---|
| pytest | 911 passed, 1 skipped, 5 failed | 935 passed, 1 skipped, 4 failed |
| ruff check | All checks passed | All checks passed |
| black --check | 95 unchanged | 97 unchanged |
| makemigrations --check | — | No changes detected |

Failures in both runs are the known machine-flaky tests, not modified:
`test_favorites_for_resolves_to_real_objects_newest_first`,
`test_concurrent_presidency_transfers_never_leave_two_presidents`,
`test_concurrent_registrations_for_the_last_seat_never_oversell_capacity`,
`test_concurrent_resolved_votes_resolve_the_tip_exactly_once`; baseline also had
`test_notification_creation_default_ordering_and_str`. +24 passes = 23 new tests plus
that flaky one passing this time. The related files (Phase 13 A + B, Phase 8 UI,
Phase 12 UI, `tests.py`) were re-run after the last map.js fix: 336 passed.

## Known gaps

- No hover card (Phase 19), no auto-refresh of a long-open map, no today's-windows
  table on the detail pages (the status line covers the rest of today).
- Search result rows and the Saved page do not show access (not in task 5).
- Real-phone check not done (headless phone viewport only), as with earlier phases.
