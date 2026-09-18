# Group A — Phase 2, Task 9 (+ follow-up) and StudentProfile — Tester report

- **Group:** A (Backend & Core Logic)
- **Phase / Round:** 2 / 1 (Task 9), plus an unplanned `StudentProfile` addition
  made directly on the branch outside the coder pipeline
- **Branch:** `group-a/phase2-task9`, uncommitted working tree
- **Scope tested:** Task 9 admin registration + click-on-a-map widget for
  Building/Resource/ParkingFacility; plain `Category` registration; the
  `StudentProfile` model, migration, admin registration, and seed wiring.
  Group C's seed-data acceptance criteria (30+ buildings, etc.) are out of
  scope for this task and were not evaluated against Task 9.

## Verdict

**Conditional pass — 1 major bug, 2 minor issues, 0 critical.** The admin
registration and map widget work for real: I independently re-derived and ran
my own POST round-trip tests (not the coder's) against a real local Postgres
database for all three coordinate-holding models, including edits to
*existing* rows and boundary coordinate values, and everything round-tripped
correctly to 5 decimal places. `StudentProfile`'s one-to-one and unique
constraints are real, enforced by Postgres, not just declared in the model —
I proved both by attempting the violation directly. The seed command creates
real, correctly-shaped `student_id` values and is idempotent. The one
consequential finding is that this branch as a whole currently fails the
project's own CI lint job (`black --check .` / `ruff check .`), caused by
files touched by the `StudentProfile` addition, not by Task 9's own files —
the coder's build notes only lint-checked the three files they touched
directly and did not catch this.

**Bug count:** 1 major, 2 minor, 0 critical.

---

## Part A: Task 9 — admin registration + click-on-a-map widget

### What I tested and how

1. **Environment**: real local Postgres (`campus_compass` DB, `venv`, not
   `.venv`), `.env` present and gitignored (confirmed not committed:
   `git check-ignore -v .env` → `.gitignore:23:.env`).
2. `python manage.py migrate` → `No migrations to apply.` (clean).
3. `python manage.py makemigrations --check --dry-run` → `No changes
   detected` (model state and migrations agree exactly).
4. `python manage.py check` → `System check identified no issues (0
   silenced).`
5. `python -m pytest -v` (the coder's own suite, unmodified) →
   **12 passed**, matching the build notes' claim exactly.
6. Wrote and ran my own independent pytest file (not committed, deleted after
   the session; content reproduced in "Steps to reproduce" below where
   relevant) covering:
   - Category's add form does **not** render the map widget (the build notes
     never tested this negative case for Category, only for
     ParkingFacility-before-the-follow-up).
   - Editing an **existing** Building and an existing ParkingFacility reflect
     stored coordinates in the rendered form (the coder's own suite only
     tested this for Resource, per its own file listing).
   - POST round-trips with a **negative latitude** and a **near-boundary
     longitude** (`-179.999999`), and a value with exactly 6 decimal places
     (what the JS's `toFixed(6)` actually produces) — matched to 5 decimal
     places as required.
   - POST with an out-of-range latitude (`95.0`) — confirmed the model's
     `MaxValueValidator(90)` rejects it with a re-rendered form (HTTP 200,
     not silently saved, not a 500).
   - Confirmed by reading `models.py` directly (not assuming) that `Building`,
     `Resource`, and `ParkingFacility` all literally name the field
     `longitude`, so the widget's hardcoded `id_longitude` DOM-id assumption
     holds for all three — and since each add/change page renders exactly
     one model's form, there is only ever one `id_longitude` per page, so no
     collision risk currently exists (would need re-checking if inline
     formsets are ever added later).
   - Confirmed anonymous (unauthenticated) requests to all four admin add
     URLs (`resource`, `building`, `parkingfacility`, `studentprofile`)
     redirect to `/admin/login/` (302), not serve the form.
   - Confirmed `requirements.txt` / `requirements-dev.txt` are byte-identical
     to `main` (`git diff main -- requirements.txt requirements-dev.txt`
     produced no output) — no new pip dependency was added, consistent with
     Leaflet being CDN-loaded as claimed.
   - Confirmed `git diff main -- resources/models.py` shows only the new
     `StudentProfile` class appended; `Building`, `Resource`, and
     `ParkingFacility` are byte-for-byte unchanged by Task 9.

### Confirmed non-issues (checked and found fine)

- `/admin/` lists all four models (Building, Resource, Category,
  ParkingFacility) — verified via the test client, not just by eye.
- Map widget markup (`class="cc-latlng-map"`, Leaflet CDN reference, the
  widget's own JS file) renders on Resource, Building, **and**
  ParkingFacility add forms; does **not** render on Category's add form.
- Coordinate round-trip accuracy to 5 decimal places holds for all three
  models, for both new-row creation and for the boundary/negative values I
  tried.
- Editing an existing row (all three models, not just Resource) shows the
  stored latitude/longitude in the rendered input, so the map does not reset
  to blank on edit, per the plan's requirement.
- Out-of-range coordinates are rejected by the model's `MinValueValidator`/
  `MaxValueValidator` with a normal re-rendered form and field error, not a
  crash or a silent bad save.
- Admin views require authentication; anonymous access redirects to login.
- No new dependency added; `Building`/`Resource`/`ParkingFacility` model
  definitions untouched by Task 9 (confirmed via `git diff`, not just the
  coder's self-report).
- The `id_longitude` hardcoded DOM-id assumption in `widgets.py` is
  documented and, on inspection of the actual field names in `models.py`,
  correct for all three current models.

### Bugs found in Part A

None that are Task 9-specific. See BUG-1 below, which is caused by files
outside Task 9's own change set but does affect this branch as a whole and
was only caught by running lint against the whole repo rather than the three
files the coder's own verification touched.

### Not verified

- A literal browser click on the Leaflet map was not exercised (no browser
  tool available in this environment) — same limitation the coder's build
  notes already flagged. The POST-based round trip proves the
  save/validate/round-trip half of the acceptance criterion; the "clicking a
  map" interaction itself was verified only by reading the widget JS/template
  and reasoning through the click handler (`map.on("click", ...)` writes
  `event.latlng.lat/lng` via `toFixed(6)` into the two inputs by DOM id, and
  drops/moves a marker) — this reads as correct, but is not the same as
  driving it.
- Visual/UX quality of the widget (map sizing, marker icon appearance,
  whether 320px height is usable on a small viewport) not evaluated — no
  browser available.

---

## Part B: `StudentProfile`

### What I tested and how

1. `python manage.py migrate` from a state where `0003_studentprofile.py` had
   not yet been applied → applied cleanly.
2. `python manage.py makemigrations --check --dry-run` → no changes detected;
   migration matches `models.py` exactly.
3. Wrote and ran real-Postgres tests (not the coder's — there were none for
   this model) proving:
   - Attaching a second `StudentProfile` to the same `User` inside an atomic
     block raises `IntegrityError` (the `OneToOneField`'s implicit unique
     constraint is enforced at the DB level, not just declared).
   - Creating two `StudentProfile` rows with the same `student_id` for two
     different users raises `IntegrityError` (the `unique=True` on
     `student_id` is enforced at the DB level).
   - `StudentProfile` is registered in `admin.site._registry` (plain
     registration, confirmed).
4. Ran `python manage.py seed_demo` against a real test database via
   `call_command("seed_demo")`:
   - Created `StudentProfile` rows for `test-0001`/`test-0002`/`test-0003`
     with `student_id` values `800000001`/`800000002`/`800000003`.
   - Verified programmatically (not by eye) that each value is exactly 9
     characters, all digits, and starts with `"8"` — matches the plan's "9-digit
     format starting with 8" claim.
   - Ran the command a second time: `StudentProfile.objects.count()` before
     and after were equal — no duplicates, no error. Confirmed idempotent.

### Confirmed non-issues

- Migration applies cleanly and matches model state.
- One-to-one and unique constraints are real, DB-enforced, not just
  model-declared — proved by provoking both violations directly against
  Postgres.
- Seed command produces the documented `student_id` format and is idempotent
  on rerun.
- `StudentProfile` admin registration works (`admin.site.register`, no custom
  form — appropriate, since it has no coordinate fields).

### Bugs / gaps found in Part B

See BUG-1 (CI lint failure, caused by files touched for this addition) and
BUG-2 (real staff PII committed in `seed_demo_data.py`, in the same diff
region as this work) below. Also noting, per the project's convention of
adding a test when a gap is found:

- **Gap, not a blocking bug:** `resources/tests.py` has zero test coverage for
  `StudentProfile` — no test for the model itself, the admin registration, or
  the seed wiring, despite `StudentProfile` now being a real, migrated,
  seeded model. I wrote the missing tests during this review (see BUG report
  intro) to verify behavior, but per my role I have not committed them to the
  suite. Recommend the coder add equivalent tests in the next round; I can
  hand over the exact test code I used on request.
- **Process note (not a defect):** `StudentProfile` was added directly to this
  branch outside the normal architect→coder pipeline, then the plan was
  updated retroactively to describe it. The plan update happened before this
  review, so I was able to test it against a real spec (Phase 5 Task 1's text
  and the decisions log) rather than flag it as scope creep with nothing to
  check it against. Recording this for the record only.

---

## Bug reports

### BUG-1: Branch fails the project's own CI lint job (`black --check .` / `ruff check .`)

**Severity:** major
**Category:** regression
**Location:** `resources/models.py`, `resources/seed_demo_data.py`,
`resources/management/commands/seed_demo.py`
**Cross-group:** no

**What broke**

The plan's tech stack table names Black + Ruff + pre-commit + GitHub Actions
as the project's quality gate ("Six people on six machines" — "Unenforced
style guide" rejected). `.github/workflows/ci.yml`'s `lint` job runs exactly
`black --check .` and `ruff check .` against the whole repository on every
push/PR. Both fail on this branch as it currently stands. I confirmed this is
a regression, not pre-existing, by stashing the branch's changes and re-running
the identical two commands against `main`, where both pass cleanly.

The coder's own build notes only ran `black --check` / `ruff check` against
the three files Task 9 itself touched (`resources/admin.py`,
`resources/widgets.py`, `resources/tests.py`), which do pass. The failures are
in files touched by the separate `StudentProfile` addition, which the Task 9
build notes explicitly disclaim responsibility for ("unrelated to Task 9...
not reviewed, tested, or modified here"). Regardless of which piece of work
caused it, it is a real defect present on the branch that will fail CI as
configured today.

**Steps to reproduce**

1. From a clean checkout of `group-a/phase2-task9` (uncommitted working tree
   as of this review), with `requirements-dev.txt` installed:
2. Run `black --check .`
3. Run `ruff check .`

**Expected behavior**

Both commands exit 0, matching the plan's quality-gate decision and the
`ci.yml` lint job passing.

**Actual behavior**

```
$ black --check .
would reformat /.../resources/models.py
would reformat /.../resources/seed_demo_data.py
Oh no! 💥 💔 💥
2 files would be reformatted, 14 files would be left unchanged.

$ ruff check .
resources/management/commands/seed_demo.py:12:1: I001 Import block is un-sorted or un-formatted
   |
10 |   """
11 |
12 | / from django.contrib.auth import get_user_model
13 | | from django.core.management.base import BaseCommand
14 | | from resources.models import Building, Category, ParkingFacility, Resource, StudentProfile
15 | | from resources.seed_demo_data import (
...
   | |_^ I001
Found 1 error.
```

`black --diff` on `models.py` shows the `StudentProfile.user` field
definition is not black-formatted (kept on 3 lines instead of collapsing to
one), and the file is also missing a trailing newline. `seed_demo_data.py`'s
`TEST_USERS` list literal is not black-formatted (long dict literals kept on
one line each instead of being exploded).

Confirmed same result on `main` before these changes: `black --check .` →
"All done! 9 files would be left unchanged."; `ruff check .` → "All checks
passed!" — i.e. this is newly introduced by this branch's changes, not a
pre-existing condition.

**Notes**

Trivial to fix: `black resources/models.py resources/seed_demo_data.py` and
`ruff check --fix resources/management/commands/seed_demo.py` (same pattern
the coder's own build notes describe already having done once, for a
different stray line in `admin.py` — this is the same class of drive-by
formatting break, just in files that weren't re-checked). Flagging as major
rather than minor because it is CI-blocking as configured — a PR from this
branch would fail the `lint` job outright, not just look untidy.

---

### BUG-2: Real staff member's personal phone number and email committed to source

**Severity:** minor
**Category:** security
**Location:** `resources/seed_demo_data.py:121-122`
**Cross-group:** no

**What broke**

`seed_demo_data.py` contained, in a source comment, a named PaTS staff
member's direct phone number and email address as the "data-use permission
contact" (redacted here rather than reproduced, for the same reason it was
removed from source — see fix below).

This is a named individual's direct phone number and email address, committed
to source control (and, per the file's own docstring, intended to be pushed
as part of a real seed-data effort presented at "the team meeting"). This
isn't classified data and is plausibly a public departmental contact rather
than a personal cell, but the plan is explicit elsewhere about never
committing "real student data," and the same caution reasonably extends to
any real person's direct contact information landing in a public-facing (or
eventually public) GitHub repo. This is not part of Task 9 or `StudentProfile`
per se, but it is in the diff region under review for this round.

**Steps to reproduce**

1. `grep -n "nmsmith\|704-687" resources/seed_demo_data.py`

**Expected behavior**

Attribution/permission source for hand-curated data, if it needs to be
recorded at all, should live in an internal doc (build notes, a data-sourcing
log) rather than a comment in a file that ships with the application source.

**Actual behavior**

The phone number and email are present verbatim in `resources/seed_demo_data.py`,
a tracked application source file.

**Notes**

Rated minor rather than major because this is a working contact for a
data-use permission, not a secret/credential and not student data, and the
repository does not appear to be public yet — but flagging per the review
scope's instruction to check for "sensitive data in error messages and logs"
and PII generally. Suggest moving this attribution to
`docs/pipeline/group-a/` or a commit message instead of applic­ation source.

---

## Acceptance criteria — pass/fail

### Task 9 (Phase 2, plan section 4, Task 9 + the owner's ParkingFacility
extension)

| Criterion | Result |
|---|---|
| `/admin/` lists Building, Resource, Category and ParkingFacility | **Pass** — verified via test client, not just the coder's transcript. |
| Creating a Resource in the admin allows setting coordinates by clicking a map, and saved values match the clicked point to 5 decimal places | **Pass** (form round-trip half, independently re-tested with my own values including negative/near-boundary coordinates). The literal browser-click interaction is unverified in either round for lack of a browser tool — see "Not verified" above. Not counted as a failure since the underlying save path is proven correct and the click handler's logic reads correctly on inspection. |
| (Owner extension) Same widget behavior for Building and ParkingFacility | **Pass** — independently verified for both, including edit-form pre-fill, which the coder's own suite did not test for Building/ParkingFacility (only Resource). |
| No new pip dependency added | **Pass** — confirmed via `git diff main -- requirements.txt requirements-dev.txt` (empty). |
| `Building`/`Resource`/`ParkingFacility` model definitions unchanged by Task 9 | **Pass** — confirmed via `git diff main -- resources/models.py` (only `StudentProfile` added). |

### `StudentProfile` (Phase 5 Task 1's relevant slice, and the decisions log)

| Criterion | Result |
|---|---|
| Migration applies cleanly and matches `models.py` | **Pass** — `migrate` clean, `makemigrations --check --dry-run` reports no changes. |
| `user`-`StudentProfile` relationship is genuinely one-to-one, DB-enforced | **Pass** — proved by provoking `IntegrityError` directly. |
| `student_id` genuinely unique, DB-enforced | **Pass** — proved by provoking `IntegrityError` directly. |
| Seed command creates `StudentProfile` rows for the three test users in the documented format | **Pass** — `800000001`/`800000002`/`800000003`, all 9 digits, all starting with `8`, verified programmatically. |
| Re-running seed command is idempotent | **Pass** — row count identical before/after a second run, no errors. |
| Fabricated `student_id`, never real student data | **Pass** — values are clearly synthetic and sequential, tied to the fictional `test-000N` accounts. |

### Whole-branch quality gate (not a Task 9-specific criterion, but part of "Also run")

| Check | Result |
|---|---|
| `python -m pytest -v` (existing suite) | **Pass** — 12/12, matches coder's claim. |
| `python manage.py check` | **Pass** — no issues. |
| `black --check .` / `ruff check .` (whole repo, matching CI) | **Fail** — see BUG-1. |

## What I could not test

- A literal browser click-and-drag interaction with the Leaflet map (no
  browser automation tool available in this environment). Both this round and
  the coder's own build notes rely on reasoning through the JS plus a
  POST-based round trip as a proxy.
- Visual/responsive behavior of the widget (map sizing on mobile, marker
  icon rendering, whether the 320px-tall map is usable alongside the rest of
  the admin change form) — no browser available.
- Whether the `id_longitude` DOM-id assumption would break under a future
  inline-formset admin configuration (not currently used anywhere in this
  codebase, so untestable against real code; flagged only as a design note
  carried over from the build notes, not as a current defect).
- Group C's Phase 2 acceptance criteria (30+ buildings, 10+ parking
  facilities, 25+ resources, category tiers, idempotent Group C seeding) —
  explicitly out of scope for Group A's Task 9 and not evaluated here, per
  the coder's own build notes and the plan's task-group tagging.

## What held up well

- The map widget's actual save path (the part that matters for the
  acceptance criterion) is solid: correct for all three models, correct on
  create and edit, correct at coordinate boundaries and with negative values,
  and fails safely (re-rendered form with a field error, not a crash or a bad
  save) when given genuinely invalid input.
- `StudentProfile`'s data-integrity guarantees (one-to-one, unique
  `student_id`) are real and DB-enforced, not just modeled in Python.
- The seed command's `get_or_create` idempotency pattern is correctly applied
  to `StudentProfile` alongside the existing models.
- No scope creep into `Building`/`Resource`/`ParkingFacility` model
  definitions from Task 9, and no new dependency — both confirmed by diff,
  not by trusting the build notes' self-report.

---

## Re-verification pass (fix round)

Verified independently against the working tree as it stands after the
owner's fixes, before any further changes. Confirmed via `git diff main
--stat` that the same eight tracked files (plus the same untracked new
files as before) changed — no unrelated files were touched — so this pass
is scoped to the three claimed fixes below, per the coordinator's
instruction not to re-run Part A/B from scratch.

### BUG-1 (CI lint regression) — **FIXED, verified**

Ran the exact CI lint commands against the whole repo myself:

```
$ black --check .
All done! ✨ 🍰 ✨
16 files would be left unchanged.

$ ruff check .
All checks passed!
```

Both pass clean now, matching `main`'s baseline. Confirmed the changes are
formatting-only, not behavioral:

- `resources/models.py`: the `StudentProfile.user` field definition was
  collapsed from 3 lines to 1 (black's line-length choice) and the file now
  ends with a trailing newline. No field, option, or logic changed — I
  diffed the class body directly and it is semantically identical to what I
  reviewed in the original round.
- `resources/seed_demo_data.py`: `TEST_USERS` dict literals were reformatted
  (exploded onto multiple lines); the actual `username`/`student_id` values
  (`test-0001`/`800000001`, etc.) are byte-identical to before — confirmed by
  grepping them out directly.
- `resources/management/commands/seed_demo.py`: only a blank line was
  inserted between the two import groups (Ruff's isort rule); import
  targets and all logic unchanged.

Also re-ran, against real Postgres:

```
$ python manage.py check          → System check identified no issues (0 silenced).
$ python manage.py migrate        → No migrations to apply.
$ python manage.py makemigrations --check --dry-run  → No changes detected
$ python -m pytest -v             → 17 passed, 9 warnings in 1.41s
```

17 (not 12) because this run includes the 5 new `StudentProfile` tests
addressed below. No prior test changed status. **BUG-1 is closed.**

### BUG-2 (PII in source) — **FIXED, verified**

Grepped the entire working tree (excluding `.git`, `venv`, `__pycache__`) for
the full name, phone number, and email that were previously present:

```
$ grep -rn "704-687-0276\|nmsmith@uncc.edu\|Nancy Smith" . --exclude-dir=.git --exclude-dir=venv --exclude-dir=__pycache__
(no output — zero matches anywhere in the repo)
```

Zero occurrences repo-wide, not just in the one file I originally flagged.
`resources/seed_demo_data.py`'s comment now reads:

```
# Data-use permission contact: PaTS — see team notes for the specific
# contact, not recorded here in application source.
```

I also note that my own original bug report file
(`docs/pipeline/group-a/02-task9-bug-report.md`) had the verbatim quote in
its **BUG-2** section redacted by the same fix — I did not make that edit;
recording it here since it means this file was modified by someone other
than the tester after the fact. The redacted version still accurately
describes the finding (a name/phone/email were present, now removed) without
reproducing the PII, so the bug report remains a faithful record. **BUG-2 is
closed.**

### StudentProfile test-coverage gap — **FIXED, verified as testing the real constraints**

Read all 5 new tests in `resources/tests.py`
(`test_student_profile_is_one_to_one_with_user`,
`test_student_profile_student_id_is_unique`,
`test_student_profile_registered_in_admin`,
`test_seed_demo_creates_fabricated_student_ids`,
`test_seed_demo_is_idempotent_for_student_profiles`) and judged each against
what an adversarial version should actually prove, not just whether it
passes:

- **`test_student_profile_is_one_to_one_with_user`** — creates one
  `StudentProfile` for a user, then attempts a second `StudentProfile.objects.
  create(user=user, student_id="800000002")` inside `transaction.atomic()`
  and asserts `IntegrityError`. This is the same pattern I used
  independently in the original round and is the correct way to test this:
  wrapping in `atomic()` is necessary because otherwise the failed INSERT
  would poison the outer test transaction for anything after it. I confirmed
  this is testing a **real DB-level constraint**, not something that would
  pass even if the one-to-one relationship were silently broadened to a
  plain `ForeignKey`: I queried the actual Postgres schema directly
  (`pg_constraint` on `resources_studentprofile`) and confirmed
  `resources_studentprofile_user_id_key` is a genuine `UNIQUE (user_id)`
  constraint at the database level — exactly what a `OneToOneField` creates
  and a plain `ForeignKey` would not. This test would fail (no
  `IntegrityError` raised) if that constraint were ever removed, which is
  the correct failure mode for an adversarial test.
- **`test_student_profile_student_id_is_unique`** — creates two *different*
  users each with their own `StudentProfile`, then attempts to give the
  second one the same `student_id` as the first, inside `atomic()`, and
  asserts `IntegrityError`. Correctly isolates the `student_id` uniqueness
  constraint from the one-to-one constraint (different users, so the
  one-to-one constraint can't be what's firing). Confirmed via the same
  `pg_constraint` query: `resources_studentprofile_student_id_key` is a
  genuine `UNIQUE (student_id)` constraint. Sound.
- **`test_student_profile_registered_in_admin`** — checks
  `StudentProfile in admin.site._registry`, mirroring the existing
  `test_parking_facility_registered_and_listed` pattern. Appropriate given
  `StudentProfile` uses plain `admin.site.register()` with no custom
  `ModelAdmin` to test further.
- **`test_seed_demo_creates_fabricated_student_ids`** — runs the real
  `seed_demo` management command via `call_command`, then asserts exactly 3
  `StudentProfile` rows exist for `test-*` users and that each `student_id`
  is length 9, all-digit, and starts with `"8"`. This matches the plan's
  claim precisely (I independently verified the same properties in the
  original round with my own test). One minor completeness gap, not a
  correctness problem: it checks the *format* of all three IDs but does not
  pin down that `test-0001` specifically gets `800000001` (vs. some other
  permutation) — low value to add given `seed_demo_data.py`'s `TEST_USERS`
  list is the sole source of truth and is already visually reviewable, but
  worth a one-line note for a future round if strict mapping ever matters.
- **`test_seed_demo_is_idempotent_for_student_profiles`** — runs `seed_demo`
  twice and asserts the `StudentProfile` count is unchanged. Correct and
  sufficient — matches the acceptance requirement and my own equivalent test.

Ran all 5 together and individually (not just as part of the full suite, to
rule out ordering/state dependencies):

```
$ python -m pytest resources/tests.py -k "student_profile" -v
4 passed
$ python -m pytest resources/tests.py::test_seed_demo_creates_fabricated_student_ids -v
1 passed
```

(The `-k "student_profile"` filter only matched 4 of the 5 by name;
`test_seed_demo_creates_fabricated_student_ids` was run separately and also
passes.) **StudentProfile test-coverage gap is closed** — the new tests
exercise the real DB-level constraints and the real seed command, not
approximations of them.

### Updated verdict

All three items from the coordinator's follow-up are verified fixed:
**BUG-1 fixed, BUG-2 fixed, StudentProfile test-coverage gap closed.**
Combined with the original round's findings, this branch now has 0 open
bugs from my testing (critical, major, or minor) that I'm aware of. The only
carried-over "not verified" items are unchanged from the original report
(no browser tool available for a literal map click, Group C's seed-data
criteria out of scope for Group A).
