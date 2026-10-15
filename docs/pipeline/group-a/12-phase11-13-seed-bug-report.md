# Phase 11-13 Group A - seed (T12 + T16) tester bug report (round 1)

Branch `group-a/phase11-13`, commits ee82648 (T12) and dfbad81 (T16). Tested on a throwaway
Postgres database (`seedtest_tmp`, dropped at the end; the real dev database was never touched),
fake loader modules injected from the scratchpad, and 8 mutations on a scratch copy.

**Verdict:** the seed behaves correctly on every runtime path tested: fill-blank never overwrote
an admin value, `--full` is idempotent, the `_access` step is guarded correctly. The defects are
in test strength and one forward-compat test that will break when Group C merges.

**Count by severity:** critical 0, major 1, minor 3. (Carried over: none.)

### BUG-1: `test_access_step_logs_a_skip_when_the_loader_is_absent` fails as soon as Group C's loader exists

**Severity:** major (suite goes red on the Group C merge; not a runtime defect)
**Category:** unit / regression
**Location:** resources/test_seed_expansion.py, `test_access_step_logs_a_skip_when_the_loader_is_absent`
**Cross-group:** yes (Group C, `resources/access_loader.py`)

**What broke:** the test only does `monkeypatch.delitem(sys.modules, "resources.access_loader")`.
`importlib.import_module` then finds the real file on disk, so "absent" is not simulated.

**Steps to reproduce:** in a scratch copy add `resources/access_loader.py` containing a
`load_access_schedule(**kw)`; run `pytest resources/test_seed_expansion.py`.

**Expected:** the test passes whether or not the loader file exists.
**Actual:** `1 failed, 26 passed`: that test fails (output has no "skipped (loader not built yet)").

**Notes:** make absence explicit: `monkeypatch.setitem(sys.modules, "resources.access_loader", None)`
(import then raises ModuleNotFoundError with the right `.name`) or patch `importlib.import_module`.

### BUG-2: nothing tests that an ImportError inside an existing loader propagates

**Severity:** minor
**Category:** unit (test gap)
**Location:** resources/seed_demo_expansion.py `_access` (the `error.name != ...: raise` branch)

Mutation `if error.name != "resources.access_loader": raise` -> `if False: raise` leaves
27 passed. A loader that does `import missing_dep` would then be silently reported as
"skipped (loader not built yet)" and the deploy would ship without access windows and exit 0.
Real behaviour is correct (verified: a scratch loader with `import definitely_not_a_module_xyz`
gives CommandError naming `_access`; `from resources.models import NoSuchThing` likewise).
Add a test with a fake module on `resources.__path__` or a finder.

### BUG-3: partial contact rows are filled field by field, mixing real and demo values

**Severity:** minor
**Category:** edge case
**Location:** resources/seed_demo_expansion.py `_fill_blank_fields`

Building with `('N1', '', '')` becomes `('N1', 'facilities-demo@example.edu', '704-555-0100')`
(same for email-only and phone-only rows, and ParkingFacility). A real office name is shown with
a fictional mailto. Matches the plan's wording ("fill only blank contact fields"), so this is a
product decision to confirm; docs do not mention it. Suggest: skip a row where any contact field
is set.

### BUG-4: deliberate clearing is undone on the next deploy, and the docs do not say so

**Severity:** minor
**Category:** UX / docs
**Location:** docs/demo-data-expansion.md (contacts bullet)

Cleared contact (all three blank) on Building 6 is refilled by the next `seed_demo --full`.
Plan criterion says "a contact left blank is filled", so behaviour is by design, but the docs say
only "your edit survives every deploy". An admin who has no real email will see the demo address
return. Add a sentence. Also: a whitespace-only value (`"  "`) counts as set and is never filled
(ORM/shell only; admin forms strip); not mutation-tested (see below).

## Mutation results (scratch copy, `test_seed_expansion.py`)

| Mutation | Caught by |
|---|---|
| overwrite instead of fill blank | `test_a_contact_edited_in_admin_survives_a_reseed` |
| skip parking | `test_every_parking_facility_has_a_contact` |
| treat whitespace as blank | NOT caught (27 passed) |
| `_access` swallows exceptions | `test_a_loader_error_fails_the_command_and_names_the_step` |
| ImportError treated as absent | NOT caught (BUG-2) |
| loader called twice | `test_access_step_calls_the_loader_once_...` |
| retrieved_on passed as ISO str | same test (type is pinned to `date`) |
| `_access` before `_contacts` | not caught; harmless, no ordering requirement |

## Verified passing

- Fill-blank per field, Building and ParkingFacility: full edit, name-only, email-only, phone-only
  rows keep set values; blanks filled; second run fills 0.
- `seed_demo --full` x2 on clean DB: exit 0, 0 created; full dump of all tables identical except
  the 3 NotificationState rows. Edit contacts -> plain `seed_demo` (exit 0, contacts untouched)
  -> `--full` (exit 0): edits intact, only blanks filled, same diff profile.
- Fresh DB: plain `seed_demo` leaves all 54 buildings and 29 parking contacts blank, exit 0;
  `--full` afterwards fills all (0 blank).
- All 54 buildings and 29 facilities pass `full_clean()` after seeding; all defaults pass
  `contact_email_problem`, length limits OK; no BUILDING_CONTACTS key is an unknown building;
  44 buildings use the default contact. Every non-None `seed_name` in ACCESS_SCHEDULES matches a
  seeded Building name (4 are None).
- `_access`: absent loader logs skip, exit 0; fake loader called exactly once per `--full` run
  with `schedules(40 rows), periods(10), source_url, retrieved_on=date(2026,10,9), stdout`
  (status/replace left default); not run under plain `seed_demo`; loader RuntimeError, plain
  ImportError and ModuleNotFoundError inside the loader all give CommandError naming `_access`
  with later steps (clubs, events) still run and stderr line printed.
- Full pytest on Postgres: 658 passed, 2 skipped. black, ruff check and ruff format clean on the
  two seed files; `makemigrations --check` no changes; `check_seed_drift` no drift;
  test_migration_graph is part of the full suite (passed).

## Notes / not tested

- `retrieved_on` type: the plan's interface (09 plan T16) does not state a type; `date` matches
  `Building.access_retrieved_on`. No mismatch, but Group C must accept `date`. Also the window
  `days` are ints 0-6 and `start`/`end` are "HH:MM" strings; the plan says only "days: [...]".
  Group C should confirm.
- The loader's `buildings_missing` result is only printed as part of the dict, not warned about.
- Not run: a real Group C loader (does not exist anywhere), loader idempotency with real rows,
  `--full` against the prod-like dev DB (forbidden).
- Observation outside scope: plain `seed_demo` rewrote NotificationState timestamps ~90 minutes
  ahead of `--full`'s value; pre-existing, not investigated.
