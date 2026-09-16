# Group A — Phase 2, Round 1 — Build notes: Tasks 1-4

- **Group:** A (Backend & Core Logic)
- **Phase / Round:** 2 / 1
- **Tasks covered:** Phase 2 Tasks 1-4 — `Building` model, nullable `Resource.building`
  FK + `Resource.typical_open_time`/`typical_close_time`, `Category.icon_key` +
  `rank_tier`, `ParkingFacility` model.
- **Tasks explicitly NOT covered here (left untouched):** Phase 2 Tasks 5-8
  (Group C's seed data) and Task 9 (admin registration + map-click widget,
  Group A but out of scope for this round per instructions). `resources/admin.py`
  is unchanged (still the empty scaffold from Phase 1).

---

## 1. What was built

### Task 1 — `Building` model

New model in `resources/models.py`: `name`, `campus_number` (`CharField`,
free-form since building numbers can carry letter suffixes), `latitude`/
`longitude` (`DecimalField(max_digits=9, decimal_places=6)` with the same
±90/±180 range validators as `Resource`), `building_type` (free `CharField`,
deliberately *not* a choices field — the range of building types is open-ended,
unlike parking's deck/lot), `hours` (free text, `blank=True`), optional
`typical_open_time`/`typical_close_time` (`TimeField(null=True, blank=True)`),
`description` (`TextField(blank=True)`), `photo` (`ImageField(upload_to=
"building_photos/", blank=True)`), `arcgis_objectid` (`IntegerField(null=True,
blank=True)`), `cafm_num` (`CharField(blank=True)`), `last_synced_at`
(`DateTimeField(null=True, blank=True)`).

### Task 2 — nullable `Resource.building` FK + `Resource` time fields

Added to `Resource`:
- `building = models.ForeignKey(Building, on_delete=models.SET_NULL, null=True,
  blank=True, related_name="resources")` — **nullable**, per the plan's single
  most important Phase 2 constraint. Deleting a building sets its resources'
  `building` to `NULL` rather than deleting them (verified below).
- `typical_open_time` / `typical_close_time` — same `TimeField(null=True,
  blank=True)` pattern as `Building`.

`related_name="resources"` was chosen to match the existing convention
(`Category.resources`) for symmetry (`building.resources.all()` reads the same
way as `category.resources.all()`). This does **not** collide with
`Category`'s `related_name="resources"` — Django's reverse-accessor clash check
(E304/E305) is scoped per *target* model, and `Building` and `Category` are
different target models. Confirmed with `python manage.py check` (no issues)
and the live probe below (both reverse accessors work side by side).

### Task 3 — `Category.icon_key` and `Category.rank_tier`

- `icon_key = models.CharField(max_length=50, blank=True)` — short string
  naming a Leaflet marker/icon asset; Group B owns the actual icon set.
- `rank_tier = models.IntegerField(null=True, blank=True)` — consumed by the
  Phase 4 ranking formula. Left nullable/unranged in the schema on purpose:
  Phase 2's acceptance criterion ("every *seeded* category has a rank_tier and
  an icon_key") is a data-quality check for Group C's seed script, not a
  NOT NULL constraint — a category must be able to exist before it has been
  classified.

### Task 4 — `ParkingFacility` model

New model: `name`, `facility_type` (`CharField` with a `TextChoices` inner
class, `deck`/`lot` — the plan explicitly called for a choices field here,
unlike `Building.building_type`), `permit_type` (free `CharField(blank=True)`
— permit combinations vary per facility and aren't a fixed enum),
`total_spaces` (`PositiveIntegerField(null=True, blank=True)` — **nullable**,
null means availability is not tracked, no default), `occupied_spaces`
(`PositiveIntegerField(default=0)` — the plan only called out `total_spaces`
as nullable; `occupied_spaces` defaults to 0 until Phase 8's simulation steps
it for tracked facilities), `rate_details` (free `TextField(blank=True)`),
`latitude`/`longitude` (same `DecimalField` + validator pattern),
`arcgis_objectid` / `last_synced_at` (same nullable pattern as `Building`).

---

## 2. Files touched

### Created
| File | Purpose |
|---|---|
| `resources/migrations/0002_building_parkingfacility_category_icon_key_and_more.py` | New migration: creates `Building` and `ParkingFacility`; adds `icon_key`/`rank_tier` to `Category`; adds `building`, `typical_open_time`, `typical_close_time` to `Resource`. |
| `docs/pipeline/group-a/02-task1-4-build-notes.md` | This file. |

### Modified
| File | Change |
|---|---|
| `resources/models.py` | Added `Building` and `ParkingFacility` models; added `building`, `typical_open_time`, `typical_close_time` fields to `Resource`; added `icon_key`, `rank_tier` fields to `Category`; updated module and `Resource`/`Category` docstrings to document the new nullable-FK and nullable-`total_spaces` decisions. |

No other files were touched. `resources/admin.py`, `resources/views.py`,
seed-data files, and anything under Group B/C/D/E's ownership are untouched.

---

## 3. How to run it

From a clean checkout, per `docs/setup.md`:

```bash
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
# edit .env: SECRET_KEY, DEBUG=True, DATABASE_URL pointed at local Postgres
python manage.py migrate
python manage.py runserver
```

This build was verified against the repo's existing local Postgres instance
using the `.env` already present at the repo root
(`DATABASE_URL=postgres://campus_compass_user:***@localhost:5432/campus_compass`).

---

## 4. How to test it

Entry points for the tester:

- `resources.models.Building` — plain model, no admin registration yet
  (Task 9, out of scope). Exercise via `manage.py shell` or a test:
  `Building.objects.create(name="X", campus_number="001", latitude="35.3",
  longitude="-80.7", building_type="academic")`.
- `resources.models.Resource.building` — nullable FK.
  `Resource.objects.create(name="Y", latitude="35.3", longitude="-80.7")`
  (no `building` kwarg) must save with `building=None`.
  `Resource.objects.create(name="Z", latitude="35.3", longitude="-80.7",
  building=some_building)` then `some_building.resources.all()` returns it.
- `resources.models.Category.icon_key` / `rank_tier` — plain optional fields;
  `Category.objects.create(name="X", icon_key="bench", rank_tier=1)`.
- `resources.models.ParkingFacility` —
  `ParkingFacility.objects.create(name="Lot A",
  facility_type=ParkingFacility.FacilityType.LOT, latitude="35.3",
  longitude="-80.7", total_spaces=None)` must save with `total_spaces=None`.
- Sample verification script used in this round: see §5 below — it can be
  re-run with `python manage.py shell < <script>`.

---

## 5. Verification — exact commands and real output

Environment: macOS, `venv` (Python 3.12.14, Django 5.2.16 — matches
`docs/setup.md`; the repo also has a stale `.venv` from the Phase 1 Django 4.2
build, not used here). `.env` present at repo root with `DATABASE_URL` pointed
at the local Postgres role/database created in Phase 1
(`campus_compass_user` / `campus_compass`).

### `python manage.py check`
```
System check identified no issues (0 silenced).
```
(No E304/E305 reverse-accessor clash from `Building.resources` /
`Category.resources` sharing a related_name string — confirmed empty output.)

### `python manage.py makemigrations`
```
Migrations for 'resources':
  resources/migrations/0002_building_parkingfacility_category_icon_key_and_more.py
    + Create model Building
    + Create model ParkingFacility
    + Add field icon_key to category
    + Add field rank_tier to category
    + Add field typical_close_time to resource
    + Add field typical_open_time to resource
    + Add field building to resource
```

### `python manage.py makemigrations --check --dry-run`
```
No changes detected
```
exit code 0.

### `python manage.py showmigrations resources` (before migrate)
```
resources
 [X] 0001_initial
 [ ] 0002_building_parkingfacility_category_icon_key_and_more
```

### `python manage.py migrate` (real local Postgres, `campus_compass` DB)
```
Operations to perform:
  Apply all migrations: admin, auth, contenttypes, resources, sessions
Running migrations:
  Applying resources.0002_building_parkingfacility_category_icon_key_and_more... OK
```

### `python manage.py migrate` again (idempotency)
```
Operations to perform:
  Apply all migrations: admin, auth, contenttypes, resources, sessions
Running migrations:
  No migrations to apply.
```

### `python manage.py dbshell` — `\d resources_resource` (real Postgres)
```
       Column       |          Type          | Collation | Nullable |             Default
--------------------+------------------------+-----------+----------+----------------------------------
 id                 | bigint                 |           | not null | generated by default as identity
 name               | character varying(200) |           | not null |
 latitude           | numeric(9,6)           |           | not null |
 longitude          | numeric(9,6)           |           | not null |
 floor              | character varying(10)  |           | not null |
 hours              | text                   |           | not null |
 description        | text                   |           | not null |
 photo              | character varying(100) |           | not null |
 typical_close_time | time without time zone |           |          |
 typical_open_time  | time without time zone |           |          |
 building_id        | bigint                 |           |          |
Indexes:
    "resources_resource_pkey" PRIMARY KEY, btree (id)
    "resources_resource_building_id_7be03737" btree (building_id)
Foreign-key constraints:
    "resources_resource_building_id_7be03737_fk_resources" FOREIGN KEY (building_id) REFERENCES resources_building(id) DEFERRABLE INITIALLY DEFERRED
```
`building_id` has no "not null" in its Nullable column — confirmed nullable at
the real-Postgres schema level, matching the model's `null=True`.

### `\d resources_parkingfacility` (real Postgres)
```
     Column      |           Type           | Collation | Nullable |             Default
-----------------+--------------------------+-----------+----------+----------------------------------
 id              | bigint                   |           | not null | generated by default as identity
 name            | character varying(200)   |           | not null |
 facility_type   | character varying(10)    |           | not null |
 permit_type     | character varying(200)   |           | not null |
 total_spaces    | integer                  |           |          |
 occupied_spaces | integer                  |           | not null |
 rate_details    | text                     |           | not null |
 latitude        | numeric(9,6)             |           | not null |
 longitude       | numeric(9,6)             |           | not null |
 arcgis_objectid | integer                  |           |          |
 last_synced_at  | timestamp with time zone |           |          |
Check constraints:
    "resources_parkingfacility_occupied_spaces_check" CHECK (occupied_spaces >= 0)
    "resources_parkingfacility_total_spaces_check" CHECK (total_spaces >= 0)
```
`total_spaces` nullable, confirmed at the real-Postgres schema level.

### `\d resources_category` (real Postgres)
```
  Column   |          Type          | Collation | Nullable |             Default
-----------+------------------------+-----------+----------+----------------------------------
 id        | bigint                 |           | not null | generated by default as identity
 name      | character varying(100) |           | not null |
 icon_key  | character varying(50)  |           | not null |
 rank_tier | integer                |           |          |
```
`icon_key` present (`NOT NULL` because `blank=True` sets the default `""`, not
`null=True` — matches how `hours`/`description` were already handled on
`Resource` in Phase 1). `rank_tier` nullable.

### ORM verification script (real Postgres, `python manage.py shell < probe_phase2.py`)

Full script content is in this round's build notes for reference (also left
in the session scratchpad, not committed to the repo). Real output:

```
10 objects imported automatically (use -v 2 for details).

DB engine: django.db.backends.postgresql
DB name  : campus_compass
OK  Resource saved with building=None: None
OK  building.resources.all() -> ['PROBE Vending Machine', 'PROBE Water Fountain']
OK  deleting a building sets its resources' building to NULL (SET_NULL), rows survive
OK  Resource.categories M2M add/remove + category.resources reverse query both work
OK  Category.icon_key / rank_tier saved: food 2
OK  ParkingFacility saved with total_spaces=None: None
OK  ParkingFacility saved with total_spaces=500, occupied_spaces=120

ALL PROBE ASSERTIONS PASSED
cleanup: removed 4 resources, 2 categories, 1 buildings (already deleted mid-script), 2 parking facilities
```

This confirms, against the real database (not SQLite):
1. `Resource(building=None)` saves.
2. `Building` → multiple `Resource` rows via the FK, and the reverse relation
   (`building.resources.all()`) returns them.
3. Deleting a `Building` sets its resources' `building` to `NULL`
   (`on_delete=SET_NULL`) rather than deleting the resources.
4. Pre-existing `Resource.categories` M2M (add/remove, both directions) still
   works after the migration.
5. `ParkingFacility.total_spaces=None` saves.

### Test suite — `python -m pytest -v`
```
============================= test session starts ==============================
platform darwin -- Python 3.12.14, pytest-9.0.3, pluggy-1.6.0
django: version: 5.2.16, settings: campus_compass.settings (from option)
plugins: django-4.9.0
collected 3 items

resources/tests.py::test_landing_page_loads PASSED                       [ 33%]
resources/tests.py::test_resource_can_have_multiple_categories PASSED    [ 66%]
resources/tests.py::test_category_name_is_case_insensitively_unique PASSED [100%]

========================= 3 passed, 1 warning in 0.64s =========================
```
(pytest-django creates/destroys its own `test_campus_compass` Postgres DB per
`docs/setup.md`'s `ALTER USER ... CREATEDB` note — this is a separate
Postgres run from the manual verification above, not SQLite.) One pre-existing
warning (`No directory at: .../staticfiles/`) is unrelated to this change —
it fires because `collectstatic` has not been run in this working tree; not
introduced by this round.

---

## 6. Acceptance criteria status

Phase 2's acceptance criteria are stated at the phase level and mostly depend
on Group C's seed data (Tasks 5-8) and Group A's Task 9 (admin + map widget),
neither of which is in this round's scope. Status against what Tasks 1-4
alone can satisfy:

- "`/admin/` lists Building, Resource, Category and ParkingFacility" —
  **not met, out of scope for this round** (Task 9, explicitly excluded from
  this build).
- "At least 30 buildings, 10 parking facilities and 25 resources..." /
  "At least 3 seeded resources have a null building" / "Every seeded category
  has a rank_tier and an icon_key" / "Re-running the seed command does not
  create duplicate rows" — **not applicable to this round**; these depend on
  Group C's seed script (Tasks 5-8), which is not built here. The schema
  changes needed to satisfy them (nullable FK, nullable total_spaces, the two
  new Category fields) are in place and verified above.
- "Creating a Resource in the admin allows setting coordinates by clicking a
  map..." — **not applicable**, Task 9 (map widget), out of scope.

Task-level acceptance (my read of what Tasks 1-4 themselves required):
- `Building` model with all listed fields — **met**.
- `Resource.building` nullable FK, `on_delete` does not cascade-delete
  resources — **met**, verified against real Postgres.
- `Resource.typical_open_time`/`typical_close_time` added — **met**.
- `Category.icon_key`/`rank_tier` added — **met**.
- `ParkingFacility` model with all listed fields, `total_spaces` nullable with
  no default — **met**, verified against real Postgres.
- Existing `Resource`/`Category` behaviour (M2M, CI-unique name) unaffected —
  **met**, verified via the probe script and the full pytest suite.

---

## 7. Cross-group flags

- **Group C (seed data, Tasks 5-8) can now start.** `Building`, `Resource.
  building`, `Category.icon_key`/`rank_tier`, and `ParkingFacility` all exist
  and migrate cleanly. Notes for their seed script:
  - `Building.campus_number` is a required `CharField` (no `blank=True`) —
    every seeded building needs a value, even a placeholder, if the real
    number is unknown for a given entry.
  - `Building.building_type` is free text, not a choices field — pick
    consistent spellings/casing across the seed file since nothing in the
    schema enforces a fixed vocabulary.
  - `ParkingFacility.facility_type` **is** a choices field:
    `ParkingFacility.FacilityType.DECK` / `.LOT` (string values `"deck"` /
    `"lot"`). Passing any other string raises a validation error on
    `full_clean()` (though not at the raw `.save()` level, since Django does
    not enforce `choices` at the DB layer — worth having the seed script call
    `full_clean()` or validate its own input against the enum).
  - `Category.rank_tier` and `icon_key` are both nullable/blank at the schema
    level — the "every seeded category has both" acceptance criterion is
    enforced by the seed script's own data, not by the database.
  - Reminder from Phase 1: `Category.name` is case-insensitively unique — pick
    one canonical casing per category.
- **Group A Task 9 (admin registration + map-click widget)** is the next
  Group A Phase 2 task and depends on nothing from this round beyond the
  models existing, which they now do. Left entirely untouched as instructed.
- **Group B (Phase 3 map icons)** will read `Category.icon_key` — it exists
  now but is not populated until Group C seeds it.
- **Group A Phase 4 (Near Me ranking)** will read `Category.rank_tier`,
  `Resource.typical_open_time`/`typical_close_time`, and must exclude
  `Building` entirely from ranking (per the plan) — no code for that exists
  yet, this round is schema only.

---

## 8. Flags / deviations / assumptions

- **`related_name="resources"` reused on `Resource.building`.** The task
  instructions suggested this might collide with `Category`'s
  `related_name="resources"` and asked me to pick something distinct if so.
  I checked: it does not collide (Django scopes reverse-accessor names per
  target model, not globally), confirmed by `manage.py check` reporting no
  issues and by the live probe exercising both `building.resources.all()` and
  `category.resources.all()` successfully in the same script. I kept
  `"resources"` for naming consistency with the established convention
  (`category.resources`) rather than using Django's default `resource_set`
  or an arbitrary distinct name. Flagging this choice explicitly since the
  task description anticipated a conflict that isn't actually there — happy
  to rename if the manager prefers a different name for clarity anyway.
- **Field requiredness for fields not explicitly marked "optional" in the
  plan** (`Building.campus_number`, `building_type`; `ParkingFacility.
  permit_type`, `rate_details`) — I matched the existing Phase 1 convention:
  free-text/descriptive fields (`hours`, `description`, `rate_details`,
  `permit_type`) got `blank=True` like `Resource.hours`/`description`;
  identifying/classifying fields (`campus_number`, `building_type`,
  `facility_type`) did not, matching `Resource.name`/`latitude`/`longitude`.
  This is an interpretation, not stated verbatim in the plan — flagging in
  case the manager wants `campus_number` or `building_type` to be optional
  too (e.g. if Group C's hand-curated data can't always source a campus
  number for every entry).
- **No new dependencies.** Only used `django.db.models`, already-imported
  validators, and `django.db.models.functions.Lower` (unchanged import).
- **No data-model changes beyond what was asked.** `Resource`'s existing
  fields, `Category`'s existing `name` field/constraint, and the M2M were not
  touched beyond adding the two new fields listed in the plan.

---

## 9. Known gaps (deliberately left for later)

- No admin registration for `Building`, `Resource` (updated), `Category`
  (updated) or `ParkingFacility` — Task 9, a separate Group A task, out of
  scope for this round.
- No seed data — Group C, Tasks 5-8.
- No ranking logic consuming `rank_tier`/`typical_open_time`/
  `typical_close_time` yet — Phase 4, Group A, future round.
- Photo storage on Render's ephemeral disk remains a known Phase 1 gap,
  unchanged by adding `Building.photo` (same caveat documented in Phase 1's
  build notes).

---

## 10. Confirmation

- Tasks 5-9 were **not** touched. `resources/admin.py` is unchanged (still the
  empty Phase 1 scaffold). No seed data, fixtures, or admin registrations were
  added.
- Nothing was committed. `git status` at the end of this round shows only
  `resources/models.py` modified and the new migration file untracked.
- Nothing was pushed.
