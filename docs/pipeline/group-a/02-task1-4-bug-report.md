# Group A — Phase 2, Round 1 — Tester report: Tasks 1-4

- **Group:** A (Backend & Core Logic)
- **Phase / Round:** 2 / 1
- **Scope tested:** Phase 2 Tasks 1-4 only — `Building` model, nullable
  `Resource.building` FK + `Resource.typical_open_time`/`typical_close_time`,
  `Category.icon_key`/`rank_tier`, `ParkingFacility` model. Tasks 5-9
  (Group C seed data, Group A admin+map-widget) are explicitly out of scope
  and were not tested; `resources/admin.py` was confirmed still empty.

## Verdict

**Pass, no bugs found.** This round is small, well-scoped, and the coder's
verification transcripts hold up under independent re-testing against the
real local Postgres database, including adversarial cases the build notes
did not cover (raw `.save()` bypassing `full_clean()`, raw SQL after a
cascade, `icon_key=None` explicit, negative values, out-of-range
lat/lon, CI-unique regression, M2M-after-migration, dual `related_name`
collision). Migration 0002 is idempotent and matches model state exactly.
No fields, defaults, or behavior were added beyond what the plan specifies
for tasks 1-4. This is Round 1, so there are no carried-over bugs to
re-verify.

**Bug count: 0 critical, 0 major, 0 minor.**

---

## Environment and setup

- Confirmed `.venv` is the stale Phase 1 environment (Python 3.9,
  **Django 4.2.30**) and `venv` is the current one (Python 3.12.14,
  **Django 5.2.16**) — verified directly, not just trusted from the build
  notes:
  ```
  venv/bin/python -c "import django; print(django.get_version())"   -> 5.2.16
  .venv/bin/python -c "import django; print(django.get_version())"  -> 4.2.30
  ```
  All testing below used `venv`.
- Local Postgres reachable and the `campus_compass` DB already migrated
  through 0002 before I touched anything (`showmigrations` showed both
  `0001_initial` and `0002_...` applied).
- `psql "$DATABASE_URL" -c "select 1;"` succeeded — DB is live, not mocked.

## What I ran

1. `python manage.py migrate` (idempotency) — `No migrations to apply.`
2. `python manage.py makemigrations --check --dry-run` — `No changes
   detected`, exit code 0. Model state matches the migration file exactly.
3. `python manage.py check` — `System check identified no issues.`
4. `python -m pytest -v` — all 3 pre-existing tests pass, no regressions:
   ```
   resources/tests.py::test_landing_page_loads PASSED
   resources/tests.py::test_resource_can_have_multiple_categories PASSED
   resources/tests.py::test_category_name_is_case_insensitively_unique PASSED
   3 passed, 1 warning in 0.83s
   ```
   (The one warning — missing `staticfiles/` directory — is pre-existing and
   unrelated to this change, matches the coder's note.)
5. `git status` / `git diff` reviewed directly (not taken from the coder's
   self-report): only `resources/models.py` and
   `docs/pipeline/group-a/README.md` modified, plus the new migration file
   and build-notes file untracked. `resources/admin.py` has a clean diff
   (empty — still just `# Register your models here.`). No scope creep into
   Group B/C/D/E files, no seed data, no admin registrations.
6. Read `resources/models.py` and the migration file directly against the
   plan's exact field lists for `Building`, `Resource`, `Category`,
   `ParkingFacility` — confirmed via
   `Model._meta.get_fields()` in a live shell session that each model has
   **exactly** the plan's fields, no more, no less:
   - `Building`: `resources, id, name, campus_number, latitude, longitude, building_type, hours, typical_open_time, typical_close_time, description, photo, arcgis_objectid, cafm_num, last_synced_at`
   - `Resource`: `id, name, building, typical_open_time, typical_close_time, latitude, longitude, floor, hours, description, photo, categories` (`floor` predates Phase 2, unaffected)
   - `Category`: `resources, id, name, icon_key, rank_tier`
   - `ParkingFacility`: `id, name, facility_type, permit_type, total_spaces, occupied_spaces, rate_details, latitude, longitude, arcgis_objectid, last_synced_at`
7. Wrote and ran an independent ORM probe script (`manage.py shell < probe1.py`,
   full script kept in my scratchpad, not committed) against the real
   Postgres DB, going beyond the coder's happy-path checks. All test rows
   were prefixed `TESTER_PROBE_` and cleaned up at the end; confirmed zero
   residue afterward with a fresh count query.

## Adversarial probe results (real Postgres, not SQLite, not mocked)

| # | Probe | Result |
|---|---|---|
| 1 | `Resource.objects.create(...)` with **no `building` kwarg at all** (not `building=None`) | Saved fine, `building=None`, `building_id=None`. |
| 2 | Delete a `Building` with two `Resource` rows attached, then check via **raw SQL** (`SELECT ... FROM resources_resource`, bypassing the ORM identity cache) | Both resource rows survive with `building_id = NULL` at the actual DB row level: `[(8, None), (9, None)]`. Confirms `SET_NULL` is real at the storage layer, not just an ORM-side illusion. |
| 3 | `ParkingFacility(total_spaces=None, occupied_spaces=500)` | Saved without error — no guard rail, as the plan expects for now. |
| 3b | `ParkingFacility(total_spaces=50, occupied_spaces=100)` (occupied > total) | Saved without error — no guard rail, as the plan expects for now. Confirmed this is *not* silently rejected. |
| 4 | Negative `total_spaces`/`occupied_spaces` via **raw `.save()`**, bypassing `full_clean()` | Rejected at the **database** level: `IntegrityError: ... violates check constraint "resources_parkingfacility_occupied_spaces_check"`. Confirms Django's auto-generated `PositiveIntegerField` CHECK constraints are live in Postgres, not just a Django-side validator. |
| 4b | Same, via `full_clean()` | `ValidationError: {'total_spaces': ['Ensure this value is greater than or equal to 0.'], 'occupied_spaces': [...]}` — also caught at the validation layer, before ever reaching the DB. |
| 5 | `Category.objects.create(name=...)` with **neither** `icon_key` nor `rank_tier` | Saved: `icon_key=''`, `rank_tier=None`. Both genuinely optional. |
| 5b | `Category.objects.create(name=..., icon_key=None)` **explicit** `None` | `IntegrityError: null value in column "icon_key" ... violates not-null constraint`. Confirms `icon_key` is `CharField(blank=True)` **without** `null=True` exactly as documented — `""` is the correct empty value, explicit `None` is rejected at the DB. This matches the build notes' claim and is *not* a bug, but is worth Group C knowing explicitly: their seed/fixture code must never pass `icon_key=None`. |
| 5c | `Category.objects.create(name=..., icon_key="")` | Saved fine. |
| 6 | Multiple categories on one resource + reverse `category.resources` | `resource.categories.add(cat1, cat2)` then `.categories` returns both; `cat1.resources.all()` returns the resource. M2M unaffected by the migration. |
| 7 | Exercise `Building.resources` and `Category.resources` reverse accessors **in the same session**, plus `Resource._meta.get_field`/`Building._meta.get_field` | No collision. `building.resources.all()` and `cat.resources.all()` both work side by side; a combined query `Resource.objects.filter(building=b, categories=cat)` (joining both reverse relations at once) returns correctly. `_meta.get_field("resources")` on both models resolves without error (`ManyToOneRel` on `Building`, `ManyToManyRel` on `Category` — different relation types, confirming Django scopes reverse names per target model as the coder argued). |
| 8 | `ParkingFacility(facility_type="garage")` via raw `.save()` | Saved — `choices` is **not** enforced at the DB layer, confirming the build notes' claim. This means any code path that writes via `.save()` without calling `full_clean()` (e.g. a future bulk import) can silently insert an invalid `facility_type`. Not a bug against the plan (Django's normal behavior, and Group C was already warned in the build notes), but flagging for Group C: **their seed script must call `full_clean()` or validate against the enum itself**, since nothing enforces it below the application layer. |
| 8b | Same, via `full_clean()` | `ValidationError: {'facility_type': ["Value 'garage' is not a valid choice."]}` — caught correctly at the validation layer. |
| 9 | `Building` missing `campus_number` and `building_type`, via `full_clean()` | `ValidationError` on both fields as required — confirms these are genuinely required (matches the coder's documented interpretation). |
| 10 | `Building(latitude=90.000000, longitude=180.000000)` (exact boundary) | Saved fine — boundary values are inclusive as `MinValueValidator`/`MaxValueValidator` are inclusive by default. |
| 10b | `Building(latitude=90.000001, ...)` (one unit over) | `ValidationError: ['Ensure this value is less than or equal to 90.']` — boundary correctly enforced. |
| 11 | Delete a `Category` that has a resource attached via M2M | Resource survives, only the M2M row is removed (`r.categories.all()` returns empty afterward) — correct M2M delete semantics, no cascade to `Resource`. |
| 12 | Recreate the CI-unique-name regression from Phase 1 after this migration (`TESTER_PROBE_CaseTest` then `TESTER_PROBE_casetest`) | `IntegrityError: duplicate key value violates unique constraint "category_name_ci_unique"` — the Phase 1 case-insensitive uniqueness constraint on `Category.name` still works correctly after the Phase 2 migration added two new columns to the same table. |
| 13 | `Building.hours` with a long string containing emoji, smart quotes, embedded literal backslash-n, real newlines, and an em dash, repeated 5x (360 chars) | Round-trips exactly (`hours == original` after `refresh_from_db()`); confirms `hours` is genuinely free text (`TextField`), not a choices/enum field, matching the plan's "free text" requirement. |
| 14 | Create two `Resource` rows with the identical name (double-submit simulation) | Both save; no unique constraint on `Resource.name` — expected, the plan does not call for one at this phase. |

All of the above ran against the live `campus_compass` Postgres database
(not SQLite, not an in-memory mock) — errors shown are real Postgres/Django
exceptions from actual `INSERT`/`full_clean()` calls, and I verified zero
leftover `TESTER_PROBE_*` rows after cleanup.

## Migration file review

Read `resources/migrations/0002_building_parkingfacility_category_icon_key_and_more.py`
directly:
- `on_delete=django.db.models.deletion.SET_NULL` on `Resource.building`, with
  `null=True, blank=True` — correct, matches the plan's single most
  important constraint.
- No unexpected `default=` on `total_spaces` (it has none, as required — null
  means "not tracked", not a numeric placeholder).
- `occupied_spaces` has `default=0`, which the plan does not prohibit (only
  `total_spaces` is called out as nullable/no-default); this will not break
  Group C's seeding since it is not a required field they need to supply.
- `icon_key`/`rank_tier` added to `Category` as separate `AddField`
  operations with `blank=True` / `null=True, blank=True` respectively —
  matches models.py exactly.
- No stray fields, no renamed columns, no accidental changes to `Resource`'s
  or `Category`'s pre-existing fields.
- `makemigrations --check --dry-run` reporting "No changes detected"
  independently confirms the migration file is a complete and accurate
  reflection of `models.py` as it stands right now — not just the coder's
  claim.

## Confirmed non-issues (checked and found fine, not skipped)

- `Resource.building` is nullable end-to-end: Python default, `.create()`
  without the kwarg, and the real Postgres column (no `NOT NULL`) all agree.
- Deleting a `Building` does not delete or corrupt its resources; verified
  at the raw-SQL level, not just via the Django ORM's possibly-stale
  in-memory objects.
- `ParkingFacility.total_spaces` is nullable end-to-end, with no default and
  no artificial constraint tying it to `occupied_spaces`.
- Negative values on `total_spaces`/`occupied_spaces` are rejected by a real
  Postgres CHECK constraint even when application-level validation
  (`full_clean()`) is bypassed — this is stronger protection than the build
  notes explicitly claimed to have tested, and it holds.
- `Category.rank_tier`/`icon_key` are genuinely optional; `icon_key`'s
  `blank=True` (no `null=True`) behaves exactly as documented — `""` is
  valid, explicit `None` is rejected at the DB, not silently coerced to `""`
  or silently accepted.
- No reverse-accessor collision between `Building.resources` and
  `Category.resources` — exercised both in the same query, no error from
  `_meta.get_field`, and a filter joining both relations at once works.
- Pre-existing M2M (`Resource.categories`) and the Phase 1 CI-unique
  constraint on `Category.name` are unaffected by the migration.
- No fields, defaults, choices, or behavior exist in `models.py` beyond what
  the plan specifies for tasks 1-4 — verified via a direct field-by-field
  listing against the plan text, not just a diff read.
- `resources/admin.py` is untouched (still the empty Phase 1 scaffold) —
  Task 9 genuinely not started, no partial/accidental admin registration.
- Pillow is installed in `venv`, so `Building.photo`/`Resource.photo`
  (`ImageField`) will not blow up on first use even though this round didn't
  exercise file uploads.

## What I could not / did not test

- Task 9 (admin registration, click-to-place-pin map widget) — out of scope
  per the manager's instructions and genuinely not built yet (`admin.py`
  confirmed empty). Nothing to test.
- Phase 2 Tasks 5-8 (Group C's seed data) — out of scope; no seed script
  exists yet, so acceptance criteria that depend on seeded row counts
  (30 buildings, 10 parking facilities, 25 resources, 3+ null-building
  resources, every category having both `rank_tier` and `icon_key`,
  idempotent re-seeding) cannot be checked yet. This matches the coder's own
  "not applicable to this round" framing in the build notes, and I confirmed
  it independently (no seed command exists to run).
- Render/production deployment — not part of this round's task scope; only
  local Postgres was in play, per the coder's documented verification
  environment.
- Migration reversibility (`migrate resources 0001`) was deliberately not
  attempted — not required by the plan or by my instructions, and rolling
  back a live shared dev database's schema was unnecessary risk for a check
  that isn't part of this round's acceptance criteria.

## What held up well

- Model design is a clean, literal match to the plan's field lists for all
  four tasks — no scope creep, no missing fields.
- The nullable-FK and nullable-`total_spaces` guarantees, which the plan
  calls out as the single most important thing not to get wrong this phase,
  hold under adversarial testing at the real Postgres level, not just in the
  ORM.
- The migration is idempotent and exactly matches current model state
  (`makemigrations --check` clean).
- Existing Phase 1 behavior (M2M, CI-unique category names, the 3 existing
  tests) is completely unaffected.
- Build notes are accurate: every specific claim I independently re-tested
  (reverse-accessor non-collision, `SET_NULL` survival, `icon_key` blank vs.
  null behavior, `facility_type` choices enforcement level) matched reality
  exactly, including places where the coder called out an assumption or
  interpretation explicitly rather than burying it.

---

## Acceptance criteria (Phase 2, Group A tasks 1-4 only)

The plan states Phase 2's acceptance criteria at the phase level; most
depend on Group C's seed data (Tasks 5-8) and Group A's own Task 9, neither
of which is in scope this round. Scoring only what tasks 1-4 themselves are
responsible for, matching the coder's own framing (which I independently
verified rather than took on faith):

| # | Criterion | Status |
|---|---|---|
| — | `Building` model with all listed fields | **Pass** — verified field-by-field. |
| — | `Resource.building` nullable FK, non-cascading delete | **Pass** — verified via raw SQL after delete. |
| — | `Resource.typical_open_time`/`typical_close_time` added | **Pass**. |
| — | `Category.icon_key`/`rank_tier` added, genuinely optional | **Pass**. |
| — | `ParkingFacility` model with all listed fields, `total_spaces` nullable, no default | **Pass**. |
| — | Existing `Resource`/`Category` behavior (M2M, CI-unique name) unaffected | **Pass** — regression-tested directly. |
| `/admin/` lists Building, Resource, Category, ParkingFacility | **Not applicable this round** — Task 9, out of scope, confirmed not started. |
| ≥30 buildings, 10 parking, 25 resources after seed | **Not applicable this round** — Tasks 5-8, no seed script exists. |
| ≥3 seeded resources have null building | **Not applicable this round** — same. |
| Every seeded category has rank_tier and icon_key | **Not applicable this round** — same. |
| Re-running seed doesn't duplicate | **Not applicable this round** — same. |
| Admin map-click coordinate widget | **Not applicable this round** — Task 9, out of scope. |

No failures against anything that was actually in scope for this round.

---

## Summary

0 bugs filed. Tasks 1-4 are solid: schema matches the plan exactly, the
nullable-FK and nullable-`total_spaces` guarantees hold under real-Postgres
adversarial testing (not just the coder's own happy-path transcript), the
migration is idempotent and complete, and nothing outside this round's scope
was touched. Recommend the manager clear this round and let Group C proceed
with seeding (Tasks 5-8) against the schema as built.
