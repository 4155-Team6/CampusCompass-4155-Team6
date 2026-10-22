# Group B — Phase 12 (walking directions) build notes

- **Group:** B
- **Phase / task:** Phase 12 task 1 `[Group B]`, tier 1 "Directions" button
  (`shared/01-plan.md`, "Phase 12 — Walking directions"). Task 2 (`directions_url`)
  is Group A's; it is checked here only because the button relies on it.
- **Branch:** `group-b/phase-13` (main `d1da2b6` + Group B Phase 8 `f1f1eea`).
  Checked 2026-10-21.
- **Result:** task 1 was already complete (Monkpeh, commit `dc7fdba`, an ancestor
  of this branch). **No code changes were made.** The only edits are this file and
  a Phase 12 section in `README.md`.

## What exists (from `dc7fdba`)

- `resources/templates/resources/_directions.html`: the button partial, included in
  `building_detail.html` and `resource_detail.html`.
- `resources/student_views.py` `_directions_context`: passes `directions`
  (`directions_for(place)`) and `apple_first` (`prefers_apple_maps(user agent)`).
- `resources/directions.py`: Group A's `directions_url` plus `directions_for` and
  `prefers_apple_maps`, both added in `dc7fdba`.
- `resources/views.py`: `map_payload` puts a `directions` key on buildings,
  resources and parking. `near_me` puts one on each result.
- `static/resources/map.js` `directionsLinks(place)`: used in the resource popup,
  the building panel, `openParkingPanel` and Near Me rows.
- Tests: `resources/test_phase12_directions_ui.py` (Group B, 8 tests) and
  `resources/test_phase11_group_a.py` T1 (Group A's `directions_url` tests).

## Checklist

| Item | Status | Evidence |
|---|---|---|
| T1: button on building page | Pass | `curl /buildings/1/`: shows "Directions · Google Maps" and "Apple Maps" links with `target="_blank" rel="noopener"` |
| T1: button on resource page | Pass | `curl /resources/1/`: shows both links |
| T1: button on building panel and resource popup (map) | Pass | `map.js` lines 532 and 861 call `directionsLinks`. Every building and resource in the `/map/` payload has `directions` |
| T1: button on parking panel, after the Phase 8 changes | Pass | `openParkingPanel` still has `directionsLinks(p)` after `parkingAvailabilityNodes(p)`. In the seeded `/map/` payload, parking entries carry `directions` and `availability`. I ran `directionsLinks` from map.js in Node on the first parking entry ("Alumni Lot"): desktop got Google Maps first, iOS got Apple Maps first, both `target=_blank rel=noopener` |
| T1: button on Near Me rows | Pass | `GET /api/near-me/?lat=35.3071&lng=-80.7352`: every result has `directions`, and `map.js` line 1309 renders it |
| T1: walking mode, destination coordinates, current location as origin | Pass | Google `.../maps/dir/?api=1&destination=LAT,LNG&travelmode=walking`, Apple `maps.apple.com/?daddr=LAT,LNG&dirflg=w`. Neither has an origin, so each app starts from the device's location |
| T1: no new model, no API key | Pass | No model or migration (`makemigrations --check`: no changes). No key in the URLs, the payload or the templates |
| AC1: iOS opens Apple Maps; Android or desktop opens Google Maps; destination pre-filled | Pass (server side and JS logic) | The iPhone user-agent `curl` of the resource page puts "Directions · Apple Maps" first, and the default user agent puts Google first. The `map.js` Node run gives the same result. Not yet tried on a real phone (owner decision: device testing later) |
| AC2: `directions_url` returns both URLs, unit-tested (Group A) | Pass | `test_phase11_group_a.py` T1 tests pass |
| AC3: no API key, works with no routing service | Pass | The links are plain `<a href>`s built locally. No network call is made |
| Bad or missing coordinates | Pass | `directions_for` returns None and the partial renders nothing. `directionsLinks` returns null when there is no key or when a URL is not `https://` (checked in Node with a `javascript:` URL) |

## Commands and results

- `pytest -q`: **908 passed, 1 skipped, 8 failed**. All 8 failures are the known
  flaky timestamp-tie and SQLite-locking tests:
  `test_favorites_for_resolves_to_real_objects_newest_first`,
  `test_tip_creation_and_default_ordering`,
  `test_notification_creation_default_ordering_and_str`,
  `test_reports_are_ordered_newest_first`,
  `test_bell_badge_counts_only_notifications_after_notifications_seen_at`, and the
  presidency-transfer, last-seat and tip-vote concurrency tests.
  `test_tip_creation_and_default_ordering` is not on the known list, but it is the
  same timestamp tie: two `Tip.objects.create` calls back to back. It passes when
  run again alone (`test_phase5_models.py` + both directions test files: 69
  passed).
- `ruff check .`: all checks passed. `black --check .`: 95 files unchanged.
  `makemigrations --check --dry-run`: no changes.
- Live check: dev server on port 8775 against the throwaway DB `p12.sqlite3` (after
  `migrate` + `seed_demo`), using `curl` and Node. The server was stopped afterwards.
  No real browser was used: no browser automation is installed on this machine.

## Decisions (with doc source)

- **No code changes.** The brief says to make none if everything is already
  complete, and every task 1 item and acceptance criterion above passes.
- **Tier 2 not built.** `shared/01-plan.md` §16 (Revision 3.1) and Phase 9 "In-app
  walking routes (moved here from Phase 12, 15 Oct 2026)" say Phase 12 is the
  Directions button only.
- **Both apps are offered and only the order depends on the platform.** AC1 says
  iOS opens Apple Maps and other devices open Google Maps. Making the platform's
  app the first, labelled "Directions", button meets this. Keeping the second link
  means a desktop Mac user can still pick Apple Maps. This is `dc7fdba`'s choice
  and I kept it.
- **The parking button lives in the panel.** Parking has no detail page, and the
  plan's "parking panels" wording matches what is there.
- **No `.cc-directions` CSS rule.** The map links reuse `.cc-link`, the same as
  "Report a problem" and "Show on map". `design-reference.html` has no Directions
  styling to match, so I added none.

## Flags / known gaps

- AC1 has not been checked on a real iOS or Android device. That is left for the
  later device pass (Group B pinned decision: device testing later).
- iPadOS 13+ Safari reports a desktop Mac user agent by default, so it gets Google
  Maps first. Apple Maps is still the second link. I noted this but changed
  nothing, because the plan only says "iOS".
- No cross-group flags.
