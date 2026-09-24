# Group D — Phase 5, Task 5 (`Report` model) — Tester report

- **Group:** D (Clubs, Membership, Reports, Rate Limiting)
- **Phase / Round:** 5 / 1 (Task 5 only — Tasks 6–7 not started)
- **Branch tested:** `main` (already merged via PR #30, commit `f02f684` merge
  + follow-up `38b0ffb`). This is retroactive review of code that shipped to
  `main` without ever going through a tester round — the build-notes file for
  this round does not exist because none was produced; this report is being
  filed directly against the plan's acceptance criteria and the committed
  code instead.
- **Scope tested:** `Report` model (`resources/models.py`), its migrations
  (`0003_report.py`, `0004_merge_0003_report_0003_studentprofile.py`), and the
  two existing tests in `resources/tests.py`. Task 6 (admin report queue) and
  Task 7 (rate limiting) are not built and are explicitly out of scope — no
  admin UI or rate-limit code exists yet to test.

## Verdict

**Pass — 0 critical, 0 major, 0 minor bugs found.** I ran the model against a
real local Postgres database (not sqlite, not mocked), not just read it. Every
behavior the plan requires of Task 5 is real and verified at the database
level: contradictory reports on the same target both persist as independent
rows (confirmed via raw SQL, not just the ORM), `resolved_by` genuinely goes
to `NULL` on `SET_NULL` when the resolving user is deleted while the report
and its `status` survive (confirmed via raw SQL), ordering is newest-first,
and the DB-level `CHECK (target_id >= 0)` constraint really does reject
negative IDs while zero is allowed. The full pre-existing test suite (20
tests, covering Category/Building/Resource/ParkingFacility/StudentProfile as
well as Report) passes with no regressions, `black --check .` and
`ruff check .` are clean, `makemigrations --check --dry-run` reports no drift,
and `python manage.py check` is clean.

There is one asymmetry worth a team decision (not a bug): deleting the
*submitting* user's account deletes their reports (`CASCADE`), which is a
different failure mode than deleting a *resolving* admin's account (`SET_NULL`,
report survives). See "Design/judgment-call findings" below.

**Bug count:** 0 critical, 0 major, 0 minor.

---

## Environment

- Real local Postgres via `.env`'s `DATABASE_URL`
  (`postgres://campus_compass_user:...@localhost:5432/campus_compass`),
  already migrated.
- `venv` virtualenv (Python 3.12.14, Django 5.2.16) — not `.venv`, per
  instructions.
- All commands below run from repo root with `source venv/bin/activate` first.

## What I tested and how, with real output

### 1. Baseline commands

```
$ python manage.py migrate
Operations to perform:
  Apply all migrations: admin, auth, contenttypes, resources, sessions
Running migrations:
  No migrations to apply.
```
Idempotent — clean.

```
$ python manage.py makemigrations --check --dry-run
No changes detected
$ echo $?
0
```

```
$ python manage.py check
System check identified no issues (0 silenced).
```

```
$ python -m pytest -v
...
resources/tests.py::test_landing_page_loads PASSED
resources/tests.py::test_resource_can_have_multiple_categories PASSED
resources/tests.py::test_category_name_is_case_insensitively_unique PASSED
resources/tests.py::test_report_defaults_to_open_and_keeps_its_target PASSED
resources/tests.py::test_report_can_record_who_resolved_it PASSED
resources/tests.py::test_admin_index_lists_all_four_models PASSED
resources/tests.py::test_resource_admin_add_form_renders_map_widget PASSED
resources/tests.py::test_building_admin_add_form_renders_map_widget PASSED
resources/tests.py::test_parking_facility_admin_add_form_renders_map_widget PASSED
resources/tests.py::test_admin_resource_create_saves_clicked_coordinates PASSED
resources/tests.py::test_admin_building_create_saves_clicked_coordinates PASSED
resources/tests.py::test_admin_parking_facility_create_saves_clicked_coordinates PASSED
resources/tests.py::test_admin_resource_change_form_shows_existing_marker_data PASSED
resources/tests.py::test_student_profile_is_one_to_one_with_user PASSED
resources/tests.py::test_student_profile_student_id_is_unique PASSED
resources/tests.py::test_seed_demo_creates_fabricated_student_ids PASSED
resources/tests.py::test_seed_demo_is_idempotent_for_student_profiles PASSED
resources/tests.py::test_map_widget_marker_is_draggable PASSED
resources/tests.py::test_parking_facility_registered_and_listed PASSED
resources/tests.py::test_student_profile_registered_in_admin PASSED
======================== 20 passed, 9 warnings in 1.71s ========================
```
20/20 passed, no regressions in Category/Building/Resource/ParkingFacility/
StudentProfile tests from earlier phases.

```
$ black --check .
All done! ✨ 🍰 ✨
16 files would be left unchanged.
$ ruff check .
All checks passed!
```
Both clean — the lint fix from the prior round has not regressed.

### 2. Adversarial script against real Postgres

I wrote a standalone script and ran it with
`python manage.py shell -c "exec(open(<path>).read())"` against the real dev
database (cleaning up all rows/users it created afterward — confirmed
`Report.objects.count()` and the `advtest_*` user count are both back to 0).
Full source is below under "Verification code, recommended for commit."
Real output:

```
12 objects imported automatically (use -v 2 for details).

=== RESULTS ===
PASS   test_contradictory_reports_both_persist
PASS   test_resolved_by_set_null_on_user_delete
PASS   test_reporting_user_cascade_deletes_report
PASS   test_invalid_choice_bypasses_save_but_full_clean_rejects
PASS   test_target_id_no_referential_integrity
PASS   test_ordering_newest_first
PASS   test_negative_target_id_rejected_at_db_level
PASS   test_zero_target_id_allowed
PASS   test_report_not_registered_in_admin

9/9 passed
```

I also ran a second, smaller batch of edge-case checks directly in the shell
(empty description, `None` description, unicode/emoji/RTL/quotes/backslash/
newline/5000-char description, and duplicate identical reports by the same
user) — real output:

```
empty description OK, pk= 22 ''
None description correctly rejected: IntegrityError
unicode/long roundtrip OK: True len= 5054
duplicate identical reports both persisted: True
cleanup done
```

### 3. Real schema inspection (`psql` via `manage.py dbshell`)

```
                                   Table "public.resources_report"
     Column     |           Type           | Collation | Nullable |             Default
----------------+--------------------------+-----------+----------+----------------------------------
 id             | bigint                   |           | not null | generated by default as identity
 target_type    | character varying(20)    |           | not null |
 target_id      | bigint                   |           | not null |
 description    | text                     |           | not null |
 status         | character varying(20)    |           | not null |
 created_at     | timestamp with time zone |           | not null |
 resolved_by_id | integer                  |           |          |
 user_id        | integer                  |           | not null |
Indexes:
    "resources_report_pkey" PRIMARY KEY, btree (id)
    "resources_r_target__b818a9_idx" btree (target_type, target_id)
    "resources_report_resolved_by_id_60e09edc" btree (resolved_by_id)
    "resources_report_user_id_de9170d4" btree (user_id)
Check constraints:
    "resources_report_target_id_check" CHECK (target_id >= 0)
Foreign-key constraints:
    "resources_report_resolved_by_id_60e09edc_fk_auth_user_id" FOREIGN KEY (resolved_by_id) REFERENCES auth_user(id) DEFERRABLE INITIALLY DEFERRED
    "resources_report_user_id_de9170d4_fk_auth_user_id" FOREIGN KEY (user_id) REFERENCES auth_user(id) DEFERRABLE INITIALLY DEFERRED
```

This confirms, directly at the database level rather than by reading
`models.py`: the composite index on `(target_type, target_id)` exists exactly
as declared, `target_id` has a real `CHECK (target_id >= 0)` constraint, and
neither `target_type` nor `status` has a `CHECK` restricting them to the
`choices` values (consistent with `ParkingFacility.facility_type`'s existing
pattern in this codebase — same trade-off, not a new defect). Note also that
neither FK carries an `ON DELETE` clause at the Postgres level — Django
enforces `CASCADE`/`SET_NULL` in application code via its deletion collector
when a `.delete()` goes through the ORM, not as a database-native cascade.
This is standard Django/Postgres behavior project-wide, not specific to
`Report`, so I'm not flagging it as a defect — but it does mean a raw SQL
`DELETE FROM auth_user` (bypassing the ORM) would fail on the FK rather than
cascading. Worth knowing if anyone ever writes a raw-SQL admin script against
this table.

### 4. Cross-check against other groups' models

`git diff main -- resources/models.py` history and `grep -rn "Report"` across
the repo (excluding `resources/tests.py`, `resources/models.py`, and
migrations) turned up **zero** other references — no views, forms, URLs, or
admin registrations touch `Report` yet. This is expected: Tasks 6 and 7 are
unbuilt. There is therefore no integration surface to test beyond the model
and its migrations, and no risk that Task 5 has broken Group A's
`Building`/`Resource`/`Category`/`ParkingFacility`/`StudentProfile` models —
confirmed by the full green test run above, which exercises all of them.

---

## Confirmed non-issues (checked and found fine)

- **Contradictory reports both persist.** Two `Report` rows with identical
  `target_type="resource"`, `target_id=42`, and different `description`s both
  exist afterward — verified with a raw `SELECT COUNT(*) FROM
  resources_report WHERE target_type=%s AND target_id=%s` returning `2`, not
  just an ORM `.count()`. Nothing merges or overwrites. This is the
  data-persistence half of the Phase 5 acceptance criterion "Two contradictory
  reports on one resource both remain visible in the admin queue as separate
  rows" — the "visible in the admin queue" half is Task 6, not yet built, and
  is correctly out of scope per the task assignment.
- **`resolved_by` is nullable, defaults unset, and `SET_NULL`s correctly.**
  Created a report with `resolved_by` set to a real user, deleted that user,
  refetched the report **from the database** (`Report.objects.get(pk=...)`,
  a fresh query, not the cached Python object) and confirmed
  `resolved_by_id is None` while `status` remained `"resolved"`. Confirmed a
  second time via a raw SQL `SELECT resolved_by_id, status FROM
  resources_report WHERE id=%s` to rule out any Django-level caching
  artifact. The report itself is never deleted by this path.
- **`user` FK is genuinely `CASCADE`.** Deleting the submitting user deletes
  their report — confirmed via `Report.objects.filter(pk=report_id).exists()
  is False` and a raw SQL count of `0` for that row. This is a real,
  intentional asymmetry with `resolved_by`'s `SET_NULL` — see the judgment
  call below.
- **No DB-level `CHECK` on `target_type`/`status` values; `.save()` accepts
  an invalid choice; `full_clean()` correctly rejects it.** Saved a `Report`
  with `target_type="weird_type"` and `status="weird_status"` (both under the
  20-char column limit) directly via `.save()` — it persisted with those
  exact values on refetch. A second instance with `target_type="bogus"`,
  `status="bogus_status"` raised `ValidationError` from `full_clean()` with
  both `target_type` and `status` present in `e.message_dict`. This matches
  the same pattern as `ParkingFacility.facility_type` elsewhere in the
  codebase and is expected, not a new defect.
- **`target_id` has no FK/referential integrity to the real target row, by
  design.** Created a `Report` with `target_type="resource"`,
  `target_id=999999`, and confirmed no `Resource` with `pk=999999` exists.
  The row persisted anyway. This is the documented trade-off of the
  polymorphic `target_type`+`target_id` pattern chosen over three nullable
  FKs (per the model's own docstring) and is not a new finding.
- **Ordering is newest-first, verified with three real rows.** Created three
  reports in sequence with small sleeps between them and confirmed
  `Report.objects.filter(...).values_list("id", flat=True)` returns them in
  reverse creation order (`[r3.id, r2.id, r1.id]`), matching
  `Meta.ordering = ["-created_at"]`.
- **Negative `target_id` is rejected at the real DB level, not only via
  `full_clean()`.** `Report.objects.create(..., target_id=-1)` inside
  `transaction.atomic()` raised `django.db.utils.IntegrityError` — confirmed
  by `psql` schema inspection to be `CHECK (target_id >= 0)`, a real Postgres
  constraint generated automatically by `PositiveBigIntegerField`, not
  application-level validation.
- **`target_id=0` is accepted**, consistent with `PositiveBigIntegerField`
  meaning "non-negative," not "strictly positive" — matches Django's own
  documented semantics for the field, not a surprise.
- **`Report` is not registered in Django admin.** Confirmed
  `Report not in django.contrib.admin.site._registry`. Correct — Task 6 owns
  admin registration and has not started.
- **Empty-string `description` is accepted by `.save()`** (the field is
  `blank=False` at the Django validation layer only, `NOT NULL` but not
  `CHECK (description <> '')` at the DB layer) while **`description=None`
  correctly raises `IntegrityError`** (`NOT NULL` violation). This mirrors
  the same "form-level required, DB-level merely non-null" pattern already
  present elsewhere in this codebase's models (e.g. `Category.name` has no
  `blank=True` either) and is not a new inconsistency.
- **Unicode, emoji, RTL text, quotes, backslashes, newlines, and a 5000-char
  description all round-trip byte-for-byte** through `TextField` with no
  truncation or mangling.
- **The same user submitting two identical reports on the same target twice
  is allowed** — no accidental uniqueness constraint blocks legitimate
  duplicate/repeat reports.
- **No regressions.** The full 20-test suite, covering every model from
  Phases 1–5 built so far, passes with the `Report` model in place.
- **Lint is clean.** `black --check .` and `ruff check .` both pass on
  current `main`, confirming the earlier-round lint fix (noted in Group A's
  Phase 2 Task 9 report) has not regressed.

---

## Design/judgment-call findings (not bugs — flagging for a team decision)

### FINDING-1: `user` (CASCADE) vs. `resolved_by` (SET_NULL) is a real asymmetry

**What I confirmed:** deleting the *reporting* student's `User` account
deletes every `Report` they ever submitted (`on_delete=models.CASCADE` on
`Report.user`). Deleting the *resolving admin's* account instead leaves the
report intact with `resolved_by` cleared (`on_delete=models.SET_NULL`). Both
are real at the database level, not just declared in the model — verified by
actual deletes and raw SQL re-queries, not assumption.

**Why this might matter:** the plan's Phase 5 acceptance criterion is
explicit that "two contradictory reports on one resource both remain visible
… nothing is merged or overwritten," and the broader theme across this plan
(reports, tips, contribution history) leans toward never silently discarding
student-submitted data. A student who reported a real problem, then later
deletes their account (or is removed for an unrelated reason), currently
takes that report — and the underlying campus-info correction it flagged —
with them, even if the report is still `open` and unresolved. This could be
surprising to whoever relies on the report queue, since the report simply
vanishes rather than being reassigned to nobody the way `resolved_by` is.

**This is not necessarily wrong** — CASCADE-on-owner-delete is also a
defensible, common default (no orphaned "who reported this" record with a
missing reporter), and the plan does not say either way. I'm flagging it as a
decision the team should make deliberately rather than by default: either
confirm CASCADE is intentional, or consider `SET_NULL` (with `user` made
nullable) or a soft-delete/anonymization approach if losing open reports on
account deletion is not acceptable. No action taken on my end — this is a
judgment call for the team, not a bug I'm filing.

---

## What I could not test (and why)

- **Task 6 (admin report queue, filter tabs by target type)** — not built.
  There is no admin registration for `Report` yet, so "conflicting reports
  both shown in the admin queue" could only be verified at the
  data-persistence layer (done, see above), not the actual admin UI, because
  the UI does not exist. This is out of scope for Task 5 per the assignment
  in the prompt, not an oversight.
- **Task 7 (rate limiting — 25 submissions/week combined cap across tips,
  reports, club registrations)** — not built. No rate-limit code exists to
  reference from `Report`, so I could not test that a 26th report within 7
  days is rejected. Flagging only so the manager knows this is untested, not
  passing.
- **End-to-end report submission via a real form/view** — there is no
  student-facing report submission form yet (that would presumably be part
  of Task 6 or a later UI task); all verification here is at the model/ORM/
  raw-SQL layer, which is the correct layer for Task 5's actual scope.
- **Security surface (auth gaps, injection, rate limits)** — largely
  not-yet-applicable: there are no views/endpoints for `Report` yet to probe
  for auth bypass or injection. The one thing I could and did check —
  whether raw invalid `choices` values could be smuggled into the DB via
  `.save()` bypassing `full_clean()` — is covered above and is a known,
  accepted pattern, not a gap.

---

## Acceptance criteria — pass/fail table

Only the phase-5 criterion actually implicated by Task 5's scope; the rest of
Phase 5's criteria belong to Group A's tasks (tips, favorites, notifications)
and are not evaluated here.

| Criterion (from `docs/pipeline/shared/01-plan.md`, Phase 5) | Result | Notes |
|---|---|---|
| "Two contradictory reports on one resource both remain visible in the admin queue as separate rows" | **Pass (data-persistence half only)** | Verified two rows persist independently at the DB level. The "visible in the admin queue" half is Task 6, unbuilt, correctly out of scope per this round's assignment — not counted as a failure. |

Additional Task-5-specific properties requested for this round, all confirmed:

| Item | Result |
|---|---|
| Migrations apply cleanly / idempotent | Pass |
| `makemigrations --check --dry-run` clean | Pass |
| `manage.py check` clean | Pass |
| Full pytest suite green, no regressions | Pass (20/20) |
| Contradictory reports on same target both persist (raw SQL verified) | Pass |
| `resolved_by` nullable, `SET_NULL` on resolver deletion, report+status survive (raw SQL verified) | Pass |
| Reporting `user` FK is `CASCADE` (verified via real delete) | Pass (confirmed true; flagged as FINDING-1, not a bug) |
| Invalid `choices` value bypasses `.save()`, rejected by `full_clean()` | Pass (expected, consistent with `ParkingFacility` pattern) |
| `target_id` has no FK/referential integrity to real target row | Pass (confirmed, by-design trade-off) |
| `Report.objects.all()` ordered newest-first | Pass |
| Negative `target_id` rejected at real DB level (`IntegrityError`) | Pass |
| `target_id=0` accepted | Pass |
| `Report` not registered in Django admin | Pass (correctly not registered — Task 6's job) |
| `black --check .` / `ruff check .` clean on `main` | Pass |

---

## What held up well

The `Report` model is small, well-documented (the class docstring correctly
states and justifies the polymorphic `target_type`+`target_id` design), and
every behavior claimed by the plan for Task 5 is real at the database level,
not just declared in Python. The two existing tests
(`test_report_defaults_to_open_and_keeps_its_target`,
`test_report_can_record_who_resolved_it`) are correct as far as they go; they
just don't cover the deletion-cascade, ordering, DB-constraint, or
adversarial-input paths this round adds. Migration hygiene (the merge
migration `0004` correctly reconciling the parallel `0003_report` /
`0003_studentprofile` branches) is clean and idempotent. Lint and the
project-wide test suite are both green with no regressions introduced by this
model.

---

## Verification code, recommended for commit

The script below is genuinely throwaway (it prints a results table rather
than using `assert`-per-test the way `pytest` does), but every scenario it
proves is a real gap in the committed suite: cascade-vs-set_null deletion
behavior, raw-SQL-level verification of contradictory reports, the real
`CHECK` constraint on `target_id`, ordering with three real rows, and the
`.save()`-vs-`full_clean()` choices-validation gap. Per this repo's own
`agent-notes.md` guidance (a tester writing an adversarial script and then
discarding it instead of recommending it for commit was flagged as a
recurring pattern to stop repeating), I'm recommending the following be
adapted into `resources/tests.py` as real `pytest` tests rather than deleted.
I have not committed this myself — that's a call for whoever owns
`resources/tests.py` next, but I recommend it be added essentially as-is,
converted to `assert`-based pytest functions:

```python
# --- Report model: deletion behavior, ordering, and constraints ------------


@pytest.mark.django_db
def test_report_survives_resolver_deletion_but_clears_resolved_by():
    """Deleting the resolving admin's account must not delete the report or
    change its status -- only resolved_by should clear, per SET_NULL."""
    user_model = get_user_model()
    reporter = user_model.objects.create_user(username="reporter")
    resolver = user_model.objects.create_user(username="resolver")
    report = Report.objects.create(
        user=reporter,
        target_type=Report.TargetType.BUILDING,
        target_id=1,
        description="Wrong hours listed.",
        status=Report.Status.RESOLVED,
        resolved_by=resolver,
    )
    report_id = report.id

    resolver.delete()

    # Refetch from the database rather than trusting the in-memory instance.
    from_db = Report.objects.get(pk=report_id)
    assert from_db.resolved_by_id is None
    assert from_db.status == Report.Status.RESOLVED


@pytest.mark.django_db
def test_report_is_deleted_when_submitting_user_is_deleted():
    """The submitting user's FK is CASCADE, unlike resolved_by's SET_NULL --
    this is a real asymmetry the team should know is enforced, whether or not
    it is the desired behavior long-term."""
    reporter = get_user_model().objects.create_user(username="reporter")
    report = Report.objects.create(
        user=reporter,
        target_type=Report.TargetType.PARKING,
        target_id=5,
        description="This lot is always full by 9am.",
    )
    report_id = report.id

    reporter.delete()

    assert not Report.objects.filter(pk=report_id).exists()


@pytest.mark.django_db
def test_contradictory_reports_on_same_target_both_persist():
    """Two reports on the same target_type+target_id with different
    descriptions must both remain -- nothing merges or overwrites."""
    user_model = get_user_model()
    reporter_1 = user_model.objects.create_user(username="reporter1")
    reporter_2 = user_model.objects.create_user(username="reporter2")

    Report.objects.create(
        user=reporter_1,
        target_type=Report.TargetType.RESOURCE,
        target_id=42,
        description="This vending machine is completely empty.",
    )
    Report.objects.create(
        user=reporter_2,
        target_type=Report.TargetType.RESOURCE,
        target_id=42,
        description="This vending machine is fully stocked.",
    )

    matching = Report.objects.filter(target_type=Report.TargetType.RESOURCE, target_id=42)
    assert matching.count() == 2
    descriptions = set(matching.values_list("description", flat=True))
    assert descriptions == {
        "This vending machine is completely empty.",
        "This vending machine is fully stocked.",
    }


@pytest.mark.django_db
def test_reports_are_ordered_newest_first():
    """Meta.ordering = ['-created_at'] must actually hold across real rows."""
    user = get_user_model().objects.create_user(username="reporter")
    first = Report.objects.create(
        user=user, target_type=Report.TargetType.BUILDING, target_id=1, description="first"
    )
    second = Report.objects.create(
        user=user, target_type=Report.TargetType.BUILDING, target_id=1, description="second"
    )
    third = Report.objects.create(
        user=user, target_type=Report.TargetType.BUILDING, target_id=1, description="third"
    )

    ids_in_order = list(Report.objects.filter(user=user).values_list("id", flat=True))
    assert ids_in_order == [third.id, second.id, first.id]


@pytest.mark.django_db
def test_negative_target_id_rejected_at_database_level():
    """PositiveBigIntegerField must reject negative values with a real
    IntegrityError (a DB CHECK constraint), not only via full_clean()."""
    user = get_user_model().objects.create_user(username="reporter")
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Report.objects.create(
                user=user,
                target_type=Report.TargetType.RESOURCE,
                target_id=-1,
                description="negative id",
            )


@pytest.mark.django_db
def test_invalid_choice_saves_but_full_clean_rejects_it():
    """No DB-level CHECK restricts target_type/status to their choices
    (same pattern as ParkingFacility.facility_type) -- .save() accepts an
    invalid value, but full_clean() must still catch it."""
    user = get_user_model().objects.create_user(username="reporter")
    report = Report(
        user=user,
        target_type="weird_type",
        target_id=1,
        description="junk",
        status="weird_status",
    )
    report.save()  # does not raise -- no DB-level CHECK on choices

    from django.core.exceptions import ValidationError

    with pytest.raises(ValidationError) as excinfo:
        report.full_clean()
    assert "target_type" in excinfo.value.message_dict
    assert "status" in excinfo.value.message_dict
```

These need `IntegrityError`, `transaction`, and `ValidationError` imported
alongside the existing imports at the top of `resources/tests.py` (`from
django.db import IntegrityError, transaction` is already imported for the
`Category` uniqueness test; only `from django.core.exceptions import
ValidationError` would need adding).
