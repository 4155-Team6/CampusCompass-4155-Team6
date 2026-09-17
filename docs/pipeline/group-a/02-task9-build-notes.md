# Group A — Phase 2, Task 9 build notes

Branch: `group-a/phase2-task9`, off `main` at `701eeb9` (Phase 2 tasks 1-4
already merged via PR #27).

## Task

`[Group A]` Register everything in the Django admin. Resource and building
creation forms use a click-on-a-map widget to capture latitude and longitude
rather than typed coordinates.

## What was built

1. **Admin registration** (`resources/admin.py`) — `Category`, `Building`,
   `Resource` and `ParkingFacility` are all registered with plain, idiomatic
   `ModelAdmin` classes: `list_display` for the fields most useful at a
   glance, `list_filter` on the obvious categorical fields
   (`rank_tier`/`building_type`/`categories`+`building`/`facility_type`), and
   `search_fields` on name-ish text fields. This was the first registration
   in this app's admin, so there was no existing pattern to match — kept it
   deliberately simple.

2. **Click-on-a-map coordinate widget** (`resources/widgets.py`,
   `resources/templates/resources/admin/latlng_map_widget.html`,
   `static/resources/admin/map_widget.js`) — a small hand-built
   `LatLngMapWidget(forms.NumberInput)`, applied only to the `latitude`
   field on `Resource` and `Building` admin forms (via `ResourceAdminForm`
   and `BuildingAdminForm`, each a plain `ModelForm` with
   `widgets = {"latitude": LatLngMapWidget()}`). It renders the ordinary
   latitude number input plus a Leaflet map container underneath. Leaflet's
   JS/CSS are pulled from the unpkg CDN via the widget's `Media` class — no
   new pip/npm dependency, no build step, consistent with the plan's tech
   stack decision. The widget's own JS
   (`static/resources/admin/map_widget.js`) finds the paired `longitude`
   input by its standard admin DOM id (`id_longitude`), and on map click:
   - writes the clicked point's lat/lng (6 decimal places) into the real
     `latitude`/`longitude` `<input>` elements — the same fields Django
     validates and saves, no separate coordinate storage invented.
   - drops a marker on first click, moves it on subsequent clicks.
   - on the change form for an existing row, reads the inputs' existing
     values on load and centers the map there with a marker already placed,
     instead of opening blank.
   - on the add form (no existing value), centers on a UNCC-campus default
     (35.30580786, -80.73218387 — the same point already used in
     `seed_demo_data.py`) with no marker until the first click.

3. `ParkingFacility` is registered with plain typed number inputs for its
   `latitude`/`longitude` — **not** the map widget. The plan names only
   Resource and Building for the widget; see Flags below.

## Files touched

- **Created** `resources/widgets.py` — `LatLngMapWidget` implementation.
- **Created** `resources/templates/resources/admin/latlng_map_widget.html` —
  widget's render template (ordinary number input + the map `<div>`).
- **Created** `static/resources/admin/map_widget.js` — the click-to-place
  Leaflet wiring, under `STATICFILES_DIRS`.
- **Modified** `resources/admin.py` — was the stub
  `# Register your models here.`; now registers all four models plus the two
  custom `ModelForm`s that attach the widget.
- **Modified** `resources/tests.py` — added Phase 2 Task 9 coverage (see
  "How to test it" below). Did not touch the three existing smoke tests.

`resources/models.py`, all migrations, and the demo seed files
(`resources/seed_demo_data.py`, `resources/management/commands/seed_demo.py`,
`resources/testqueries.md`) were **not touched**.

## How to run it

From a clean checkout of this branch:

```bash
python3.12 -m venv venv          # or reuse an existing venv (not .venv)
source venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env             # then set SECRET_KEY, point DATABASE_URL at local Postgres
python manage.py migrate
python manage.py createsuperuser # if you don't already have one
python manage.py runserver
```

Then visit `http://127.0.0.1:8000/admin/`, log in, and open
"Resources > Buildings > Add building" or "Resources > Resources > Add
resource" — the map renders under the latitude field; clicking it fills in
both coordinate fields and drops a marker.

## How to test it

Automated coverage added to `resources/tests.py` (pytest + pytest-django,
matching the existing file's style — no new test file):

- `test_admin_index_lists_all_four_models` — GETs `admin:index` and asserts
  the changelist links for all four models are present.
- `test_resource_admin_add_form_renders_map_widget` /
  `test_building_admin_add_form_renders_map_widget` — GET the add forms and
  assert the rendered HTML contains the map container
  (`class="cc-latlng-map"`), a reference to Leaflet, and the widget's own JS
  file.
- `test_parking_facility_admin_add_form_has_no_map_widget` — asserts the
  ParkingFacility add form does **not** render the map widget.
- `test_admin_resource_create_saves_clicked_coordinates` /
  `test_admin_building_create_saves_clicked_coordinates` — POST the admin add
  view with specific lat/lng values standing in for "what the widget's
  underlying fields would hold after a real map click," then assert the
  saved row's `latitude`/`longitude` match to 5 decimal places (the
  acceptance criterion). A live click can't be simulated without a browser,
  but this proves the full form-validation-and-save round trip for the
  values the widget would produce.
- `test_admin_resource_change_form_shows_existing_marker_data` — creates a
  `Resource` with coordinates, then asserts the change form's rendered HTML
  still contains those exact values in the input, i.e. the map has what it
  needs to center on the existing pin rather than opening blank.
- `test_parking_facility_registered_and_listed` — sanity check that
  `ParkingFacility` is in `admin.site._registry`.

Run: `python manage.py check`, then `pytest` (or `pytest resources/tests.py -v`
for just this app).

## Verification actually run

```
$ python manage.py check
System check identified no issues (0 silenced).

$ python manage.py migrate
Operations to perform:
  Apply all migrations: admin, auth, contenttypes, resources, sessions
Running migrations:
  No migrations to apply.

$ python manage.py runserver 127.0.0.1:8123   (backgrounded, then curled)
$ curl -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8123/admin/login/
200
$ curl -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8123/static/resources/admin/map_widget.js
200

$ pytest resources/tests.py -v
...
resources/tests.py::test_landing_page_loads PASSED
resources/tests.py::test_resource_can_have_multiple_categories PASSED
resources/tests.py::test_category_name_is_case_insensitively_unique PASSED
resources/tests.py::test_admin_index_lists_all_four_models PASSED
resources/tests.py::test_resource_admin_add_form_renders_map_widget PASSED
resources/tests.py::test_building_admin_add_form_renders_map_widget PASSED
resources/tests.py::test_parking_facility_admin_add_form_has_no_map_widget PASSED
resources/tests.py::test_admin_resource_create_saves_clicked_coordinates PASSED
resources/tests.py::test_admin_building_create_saves_clicked_coordinates PASSED
resources/tests.py::test_admin_resource_change_form_shows_existing_marker_data PASSED
resources/tests.py::test_parking_facility_registered_and_listed PASSED
11 passed, 8 warnings in 1.16s

$ pytest   # full repo suite — resources/tests.py is the only test module in the project
11 passed, 8 warnings in 1.20s

$ black --check resources/admin.py resources/widgets.py resources/tests.py
All done (after one `black` run reformatted a line-wrap in widgets.py)

$ ruff check resources/admin.py resources/widgets.py resources/tests.py
All checks passed!
```

Real local Postgres was used throughout (`DATABASE_URL` from repo-root
`.env`, `venv` — not `.venv`), not SQLite.

## Acceptance criteria status (Task 9's slice only)

- `/admin/` lists Building, Resource, Category and ParkingFacility — **met**,
  verified both by eye (server + curl) and by
  `test_admin_index_lists_all_four_models`.
- Creating a Resource in the admin allows setting its coordinates by clicking
  a map, and the saved values match the clicked point to 5 decimal places —
  **met** for the "typed/clicked value round-trips exactly" half, which is
  what an automated test can prove (see `test_admin_resource_create_saves_
  clicked_coordinates`, same for Building). The literal "clicking a map"
  interaction was verified by reading the rendered widget HTML/JS and
  reasoning through the click handler logic, not by driving a real browser —
  no browser tool is available in this environment. Flagging this gap
  explicitly rather than overclaiming it.

The other Phase 2 acceptance criteria (30+ buildings, 10+ parking facilities,
25+ resources, null-building resources, category tiers/icons, idempotent
seeding) are Group C's and out of scope for this task; not evaluated here.

## Cross-group flags

- Group C's seed data (tasks 5-8) can now be entered/edited through the
  admin with the map widget in place, on top of the ORM/fixture path they
  already had.
- Group B (Phase 3 map work) may want to know the campus-center default
  coordinate used here (35.30580786, -80.73218387) in case it's useful to
  reuse as the student-facing map's initial center — purely FYI, not a
  dependency.

## Flags

- **Open question, not built:** the task prompt explicitly scoped the map
  widget to Resource and Building only, and told me to flag rather than
  extend it to `ParkingFacility` even though `ParkingFacility` has the same
  `latitude`/`longitude` `DecimalField` shape. I left `ParkingFacility` with
  plain typed number inputs as instructed. Raising it here as asked: should
  Phase 2 (or a fix round) extend the same widget to `ParkingFacility` for
  consistency, since it has identical coordinate fields and will presumably
  be edited by hand too?
- No new pip dependency was added. Leaflet JS/CSS are loaded from the unpkg
  CDN through the widget's Django `Media` class, matching the plan's Leaflet
  + OSM, no-build-step decision.
- The widget assumes the paired longitude field renders with the default
  Django admin id `id_longitude` (true for both `Resource` and `Building`,
  since both name the field `longitude`); this is documented in
  `widgets.py`'s docstring as a constraint of reuse, not hidden.
- I created a local superuser (`admin`) for manual verification against the
  dev server; this is local-only, not part of any migration or seed data,
  and not committed.

## Known gaps

- No automated test literally drives a browser click on the Leaflet map
  (no browser tool available here) — see acceptance criteria note above.
  If the tester has browser access, worth a manual click-through as a
  final check.
- Admin `ModelAdmin`s are intentionally minimal (no `autocomplete_fields`,
  no custom fieldsets/ordering beyond defaults) — the task asked for
  "reasonable," not elaborate, and nothing in the plan calls for more yet.

## Fixes applied

Not a fix round — this is Task 9's first round. N/A.

---

## Follow-up: extend the map widget to ParkingFacility

The owner reviewed the open question above and decided yes: extend
`LatLngMapWidget` to `ParkingFacility` too, for consistency with
Building/Resource — same coordinate fields, same problem, no reason to leave
the third model with typed inputs.

### What changed

- `resources/admin.py` — added `ParkingFacilityAdminForm` (same pattern as
  `BuildingAdminForm`/`ResourceAdminForm`: `widgets = {"latitude":
  LatLngMapWidget()}`), set `form = ParkingFacilityAdminForm` on
  `ParkingFacilityAdmin`, and corrected the module docstring, which
  previously said ParkingFacility "intentionally" kept plain inputs — that
  reasoning no longer applies, so it now says all three coordinate-holding
  models use the widget.
- `resources/tests.py` — renamed/rewrote
  `test_parking_facility_admin_add_form_has_no_map_widget` to
  `test_parking_facility_admin_add_form_renders_map_widget`, now asserting
  the widget's markup **is** present (mirrors the Resource/Building
  equivalents). Added
  `test_admin_parking_facility_create_saves_clicked_coordinates`, mirroring
  the Resource/Building POST round-trip tests: posts specific lat/lng values
  through the ParkingFacility admin add view and asserts the saved row
  matches to 5 decimal places.
- `resources/widgets.py` — reviewed; its docstring's "only" refers to the
  widget being attached to a model's `latitude` field only (not both
  lat/lng), which was never a model-count restriction, so no change was
  needed there beyond confirming it doesn't overclaim anything now
  incorrect.

### Note on a concurrent, unrelated change in the same working tree

Between the initial Task 9 build and this follow-up, someone else added a
`StudentProfile` model, its migration, an admin registration
(`admin.site.register(StudentProfile)` plus the import in `resources/admin.py`),
and seed-data wiring (`resources/models.py`, `resources/migrations/
0003_studentprofile.py`, `resources/seed_demo_data.py`, `resources/
management/commands/seed_demo.py`, `resources/testqueries.md`) directly to
this branch. That work is unrelated to Task 9 and was not reviewed, tested,
or modified here — `resources/admin.py`'s edits above were made carefully
around the existing `StudentProfile` import/registration lines, which are
confirmed still present and unchanged (`grep StudentProfile resources/
admin.py` still shows both the import and the `admin.site.register(...)`
call). `models.py`, the migration, and the seed files were not touched by
this follow-up.

### Verification actually run

```
$ python manage.py check
System check identified no issues (0 silenced).

$ pytest -q
12 passed, 9 warnings in 1.28s

$ ruff check resources/admin.py resources/widgets.py resources/tests.py
resources/admin.py:11:1: I001 Import block is un-sorted or un-formatted
Found 1 error.
```
That one ruff finding was a stray extra blank line between the two import
blocks in `resources/admin.py`, introduced by the concurrent StudentProfile
edit (not present in this task's original admin.py). Ran `ruff check --fix
resources/admin.py`, which only collapsed that blank line — no import lines,
the `StudentProfile` import, or the `admin.site.register(StudentProfile)`
call were changed. Re-ran to confirm clean:

```
$ ruff check resources/admin.py resources/widgets.py resources/tests.py
All checks passed!

$ black --check resources/admin.py resources/widgets.py resources/tests.py
All done, 3 files would be left unchanged.

$ python manage.py check
System check identified no issues (0 silenced).

$ pytest -q
12 passed, 9 warnings in 1.28s
```

Full test list after this follow-up (all passing):
`test_landing_page_loads`, `test_resource_can_have_multiple_categories`,
`test_category_name_is_case_insensitively_unique`,
`test_admin_index_lists_all_four_models`,
`test_resource_admin_add_form_renders_map_widget`,
`test_building_admin_add_form_renders_map_widget`,
`test_parking_facility_admin_add_form_renders_map_widget`,
`test_admin_resource_create_saves_clicked_coordinates`,
`test_admin_building_create_saves_clicked_coordinates`,
`test_admin_parking_facility_create_saves_clicked_coordinates`,
`test_admin_resource_change_form_shows_existing_marker_data`,
`test_parking_facility_registered_and_listed`.

### Acceptance criteria status (unchanged from the original round, now also true for ParkingFacility)

- `/admin/` lists Building, Resource, Category and ParkingFacility — met.
- Creating a Resource in the admin allows setting its coordinates by
  clicking a map, matching to 5 decimal places — met (form round-trip
  proven by test; literal browser click still not directly exercised, no
  browser tool available). ParkingFacility now has the identical guarantee
  for the same reason, though it isn't named in the original acceptance
  criterion text.

### Flags

- The stray blank line ruff flagged in `resources/admin.py` was someone
  else's formatting from the concurrent `StudentProfile` edit, not mine —
  fixed it as a pure whitespace/import-order normalization since I was
  already touching this file and leaving it lint-broken would fail CI for
  everyone, but flagging that I did not otherwise touch anything related to
  `StudentProfile`.
- No new dependency, no model/migration change, no seed-file change in this
  follow-up.
