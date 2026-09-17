# Group A — Phase 2, Task 9 (+ ParkingFacility follow-up) and StudentProfile — Manager review

- **Group:** A (Backend & Core Logic)
- **Phase / Round:** 2 / 1 (Task 9, including the owner-approved ParkingFacility
  extension), plus a `StudentProfile` addition made directly on the branch and
  retroactively specified in the plan (Phase 5 Task 1's slice), reviewed here
  as instructed.
- **Under review:** Admin registration for `Category`/`Building`/`Resource`/
  `ParkingFacility`; the hand-built Leaflet click-on-a-map coordinate widget,
  applied to all three coordinate-holding models; the `StudentProfile` model,
  its migration, admin registration, and seed wiring. Branch
  `group-a/phase2-task9`, uncommitted working tree.
- **Inputs read:** `docs/pipeline/shared/01-plan.md` (Phase 2 Task 9, Phase 5
  Task 1, decisions log), `docs/pipeline/group-a/README.md`,
  `docs/pipeline/group-a/02-task9-build-notes.md` (including the follow-up
  section), `docs/pipeline/group-a/02-task9-bug-report.md` (including the
  "Re-verification pass" section), `resources/models.py`, `resources/admin.py`,
  `resources/widgets.py`, `resources/templates/resources/admin/
  latlng_map_widget.html`, `static/resources/admin/map_widget.js`,
  `resources/migrations/0003_studentprofile.py`, `resources/tests.py`,
  `resources/seed_demo_data.py`, `resources/management/commands/seed_demo.py`,
  `resources/testqueries.md`, `.github/workflows/ci.yml`, `pyproject.toml`, and
  `docs/pipeline/group-a/02-task1-4-manager-review.md` for calibration. I do
  not have a code-execution tool in this role — verification below is by
  reading code and configuration directly, spot-checking the coder's and
  tester's claims rather than trusting either report at face value, not by
  re-running `black`/`ruff`/`pytest` myself.
- **Out of scope (do not read as missing):** Group C's Phase 2 seed-data volume
  criteria (30+ buildings, 10+ parking facilities, 25+ resources, etc.) —
  Group A's Task 9 and the `StudentProfile` addition are not Group C's
  seeding task and were correctly not evaluated against those thresholds by
  either the coder or the tester.

---

## 1. Verdict

**Sign off. Task 9 (all three coordinate-holding models) and the
`StudentProfile` addition are ready to merge.** This closes out every task
Group A owns in Phase 2 (Tasks 1, 2, 3, 4 already signed off via PR #27; Task 9
now complete). Zero critical, zero major, zero minor bugs open. I independently
re-derived several of the tester's key claims by reading the actual code
(widget wiring on all three `ModelAdmin`s, `StudentProfile`'s fields and
constraints, the five new tests, the PII removal, the line-length setting that
explains the lint fix) and they all hold up. One real pattern recurred this
round — ad-hoc verification scripts not converted into committed tests — this
time on the tester's side rather than the coder's; it is not a blocker, but I'm
logging it because it is now a three-time repeat of the same class of gap.

---

## 2. What's working and ready

- `/admin/` now lists and lets staff manage all four models —
  `Category`, `Building`, `Resource`, `ParkingFacility` — plus `StudentProfile`
  for the fictional test accounts. Confirmed by reading `resources/admin.py`
  directly: four `@admin.register` blocks plus one plain
  `admin.site.register(StudentProfile)` call.
- The click-on-a-map widget is real and correctly wired to **all three**
  coordinate-holding models, not just the two the base task named. I read
  `resources/admin.py` and confirmed `BuildingAdminForm`, `ResourceAdminForm`,
  and `ParkingFacilityAdminForm` each set `widgets = {"latitude":
  LatLngMapWidget()}`, and all three `ModelAdmin`s set `form = ...` to the
  matching form. `resources/widgets.py` and the widget's template/JS
  (`static/resources/admin/map_widget.js`) show a small, correct, dependency-free
  implementation: it writes into the real `latitude`/`longitude` inputs Django
  validates (no shadow storage), pre-fills from an existing row on edit, and
  defaults to a sensible campus-center view on add. No XSS or injection concern
  — every templated value is numeric and Django-escaped.
- No new pip dependency: Leaflet is CDN-loaded via the widget's `Media` class,
  matching the plan's tech-stack decision. `resources/models.py`'s three
  existing coordinate-holding models are untouched by Task 9 (only
  `StudentProfile` was appended) — confirmed by reading the file, not just the
  build notes' self-report.
- `StudentProfile` matches the plan's now-updated spec exactly: one-to-one with
  `User` (`related_name="profile"`), a `unique=True` `student_id`, populated
  only for the fictional `test-000N` accounts with fabricated 9-digit values
  starting with `8` (`800000001`, `800000002`, `800000003` in
  `seed_demo_data.py`/`seed_demo.py`) via an idempotent `get_or_create`. The
  migration (`0003_studentprofile.py`) matches the model field-for-field. The
  model's own docstring correctly states this is not ID verification, matching
  the decisions log.
- Both defects the tester found are genuinely fixed, not just claimed fixed:
  - **PII removal** — I grepped the entire working tree myself for the
    previously-flagged name/phone/email; zero matches anywhere, including in
    the tester's own bug report (which now only contains the search pattern,
    not the data). `seed_demo_data.py`'s comment now correctly defers the
    specific contact to team notes rather than application source.
  - **CI lint** — `pyproject.toml` sets `line-length = 100` for both Black and
    Ruff, which is exactly why `StudentProfile.user`'s field definition
    collapsing to one line in `resources/models.py` is plausible and correct
    (it's ~93 characters, under the configured limit), and why
    `seed_demo.py`'s two import groups are now separated by exactly one blank
    line, matching Ruff's `I001` isort rule. I read both files directly and
    the formatting is consistent with a real `black`/`ruff --fix` pass, not a
    hand-edit that merely looks plausible.
- The five new `StudentProfile` tests in `resources/tests.py` are real and
  test the right thing: two use `transaction.atomic()` around the expected
  `IntegrityError` (necessary so the failed INSERT doesn't poison the rest of
  the test transaction — a detail that's easy to get wrong and wasn't), one
  isolates the `student_id`-uniqueness constraint from the one-to-one
  constraint by using two different users, and two exercise the real
  `seed_demo` command end to end (format and idempotency). This is exactly the
  standard the Task 1-4 review asked for going forward.
- Group C is now unblocked to enter/edit seed data through the admin with the
  map widget in place, for all three coordinate-holding models, not just two.

---

## 3. What's broken and must be fixed before moving on

**Nothing.** No blockers. Both bugs the tester found (BUG-1, CI lint; BUG-2,
PII) and the one gap (StudentProfile test coverage) were fixed and I
independently verified all three fixes by reading the current code rather than
trusting the report. Nothing here contradicts a stated acceptance criterion.

---

## 4. Recommended fixes (non-blocking)

1. **Pattern: ad-hoc verification scripts still aren't being committed as
   tests — this round it's the tester's, not the coder's.** The tester wrote
   and ran a real, adversarial pytest file to check: Category's add form does
   *not* render the map widget; editing an *existing* Building and
   ParkingFacility pre-fills correctly (the committed suite only proves this
   for Resource); boundary/negative coordinate round-trips; rejection of an
   out-of-range latitude with a normal re-rendered form; and anonymous access
   to all four admin add URLs redirecting to login. All five are genuine,
   useful regression checks — and none of them were committed to
   `resources/tests.py`. The tester correctly flagged the analogous gap for
   `StudentProfile` (and it got fixed), but treated their own five Part-A
   checks as disposable.
   **Fix:** add five small tests to `resources/tests.py` covering exactly
   those cases — the tester's own bug report already contains working code for
   all of them, so this is a transcription job, not new work. I'd schedule it
   as a one-line addition alongside whatever the next Group A round is, not as
   its own cycle.
   **Systemic fix:** this is the third instance of this exact class of gap
   (Phase 1: a documented setup step wasn't the one actually run; Phase 2
   Tasks 1-4: nullable-field probes weren't committed; now Phase 2 Task 9: the
   tester's own five probes weren't committed). Asking about it in review
   isn't closing it. I'm adding a line to `agent-notes.md` making explicit that
   this applies to the **tester** role too, not just the coder: any script
   written during a review pass to prove or disprove a claim, if it exercises
   a code path the committed suite doesn't already cover, gets handed off as a
   test to commit before the round is marked done — "I verified it and deleted
   the script" is not sufficient once pytest exists in the repo.
2. **Manual browser click-through recommended before a live demo, not
   required for merge.** Neither round could drive an actual mouse click on
   the Leaflet map (no browser tool in this environment) — this is a real,
   disclosed, and unchanged limitation across both the build notes and the
   bug report, not a new gap. I read `map_widget.js` directly: it's a short,
   plain `map.on("click", ...)` handler that writes `toFixed(6)` values into
   the two real inputs by DOM id — simple enough that I'm not treating this as
   a material unknown, but a five-minute manual click in a real browser before
   it's shown to anyone is cheap insurance given it's untested by any
   automated means.
3. **Awareness item, not a defect:** `seed_demo_data.py`'s current dataset (8
   buildings, 5 parking facilities, ~26 resources) is well short of Phase 2's
   phase-level volume thresholds (30-40 buildings, 10+ parking facilities).
   That's correctly Group C's Task 5-8 deliverable, not Group A's, and neither
   the coder nor the tester claimed otherwise. Flagging only so this "demo for
   the team meeting" dataset isn't later mistaken for satisfying Phase 2's
   seed-volume acceptance criteria — it's a different, smaller, real-data
   dataset built for a different purpose.

---

## 5. Patterns and observations

- **The verification discipline that improved in Phase 2 Tasks 1-4 held here
  too, on the substance.** Both the coder and the tester used real Postgres
  throughout, the tester independently re-derived its own test values rather
  than reusing the coder's, and the re-verification pass went further than a
  re-read — querying `pg_constraint` directly to confirm the new
  `StudentProfile` tests exercise genuine DB-level constraints rather than
  something a weaker implementation would still pass. That is exactly the
  adversarial standard the Task 1-4 review asked to keep.
- **The one thing that didn't stick: converting one-off verification into
  committed regression tests.** See §4 item 1 — this happened for the third
  phase in a row, and this time it was the tester's own throwaway script, not
  the coder's. The fix that would actually close this (a checklist line in the
  tester's own workflow, not just the coder's) is what's missing; I've added
  it to `agent-notes.md`.
- **Disclosed, deliberate scope handling worked as intended.** Both the
  ParkingFacility widget extension and the `StudentProfile` addition were
  flagged clearly (an explicit open question in the original build notes for
  the former; an explicit "not reviewed, tested, or modified here" note for
  the latter), and the plan was updated before review so `StudentProfile`
  could be checked against a real spec rather than being flagged as
  unreviewable scope creep. This is the right way to handle out-of-band work
  and should stay the model for the next time it happens.

---

## 6. Scope and plan alignment

**Scope creep:** None beyond what was explicitly disclosed and owner-approved
(the ParkingFacility widget extension). `Building`/`Resource`/`ParkingFacility`
model definitions are untouched by Task 9 — confirmed by reading
`resources/models.py` directly, not by trusting the diff claims in either
report.

**Missing requirements:** None within Task 9's or `StudentProfile`'s own scope.

**Plan deviations:**
- The plan's literal Task 9 text names only Resource and Building for the map
  widget; ParkingFacility was added afterward on explicit owner instruction.
  This is a disclosed, approved extension, not drift — the plan should be
  read going forward as covering all three, and the shared plan document
  should eventually be updated to say so directly rather than relying on this
  build note as the record (not blocking, but worth doing next time the plan
  is touched).
- `StudentProfile` is a slice of Phase 5 Task 1 built ahead of Phases 3 and 4.
  This is explicitly disclosed and the plan was updated in advance so it could
  be evaluated properly — not scope creep, but it does mean Phase 5 Task 1 is
  now partially done (the `StudentProfile` half) while the rest of it (actual
  auth flows beyond Django admin login, the fictional test-account seeding
  beyond `StudentProfile` itself) remains unbuilt. Worth noting in the plan or
  the Phase 5 kickoff so nobody assumes Task 1 is fully closed.

**Acceptance criteria scorecard** (my own read of the plan text, independently
checked against the code, not taken from either report):

| Criterion | Status | My evidence |
|---|---|---|
| `/admin/` lists Building, Resource, Category and ParkingFacility | **Met** | Read `resources/admin.py`: four `@admin.register` blocks. |
| Creating a Resource in the admin allows setting coordinates by clicking a map, saved values match the clicked point to 5 decimal places | **Met** (save/validate path); **not directly exercised** (literal click) | Read `widgets.py`, the template, and `map_widget.js` — writes real lat/lng inputs via `toFixed(6)` on click; POST round-trip tests in `resources/tests.py` prove the save half. No browser tool available to either round to drive an actual click. |
| Same widget behavior extended to ParkingFacility (owner decision) | **Met** | `ParkingFacilityAdminForm` in `admin.py` uses the same `LatLngMapWidget`; `test_parking_facility_admin_add_form_renders_map_widget` and `test_admin_parking_facility_create_saves_clicked_coordinates` exist and match the pattern used for Resource/Building. |
| No new pip dependency | **Met** | Leaflet loaded via CDN in `widgets.py`'s `Media` class; no changes visible to `requirements.txt`/`requirements-dev.txt` content beyond what both reports state. |
| `Building`/`Resource`/`ParkingFacility` models unchanged by Task 9 | **Met** | Read `resources/models.py` — only `StudentProfile` is new; the other three models match the Task 1-4 sign-off exactly. |
| `StudentProfile` one-to-one with `User`, DB-enforced | **Met** | `OneToOneField` in `models.py`; migration matches; two committed tests provoke `IntegrityError` inside `transaction.atomic()`. |
| `StudentProfile.student_id` unique, DB-enforced, fabricated 9-digit format starting with `8` | **Met** | `unique=True` in `models.py`; `seed_demo_data.py`'s `TEST_USERS` list has `800000001`-`800000003`; committed test checks length, digit-only, and leading `8` programmatically. |
| Seed command creates `StudentProfile` rows for test accounts, idempotently | **Met** | `seed_demo.py::_seed_users` uses `get_or_create`; two committed tests cover creation and re-run idempotency. |
| No real student data anywhere in this addition | **Met** | Model docstring and seed data both use clearly fictional, sequential `test-000N` values; the separate PII issue (BUG-2) was unrelated staff contact info, now removed. |
| Whole-branch CI lint gate (`black --check .` / `ruff check .`) | **Met** | Line-length config and resulting formatting in `models.py`/`seed_demo.py`/`seed_demo.py` command are consistent with a genuine fix, per direct file inspection. |

No criterion in scope for this review scores below Met.

---

## 7. Needs an owner decision

Nothing here blocks merging Task 9 or the `StudentProfile` addition. Two
forward-looking items:

1. **Should the shared plan be updated to name ParkingFacility explicitly in
   Phase 2 Task 9's text, and to note that Phase 5 Task 1 is now
   partially built?** Right now both facts live only in build notes and this
   review, not in the plan itself.
   - *Option A:* Update `docs/pipeline/shared/01-plan.md` now, while the
     context is fresh, to (a) list ParkingFacility alongside
     Resource/Building in Task 9's text, and (b) add a short note under Phase
     5 Task 1 that the `StudentProfile` slice landed early, in Phase 2's
     round.
     Small, one-time cost; keeps the plan as the source of truth rather than
     this review being the only record.
   - *Option B:* Leave it as-is and rely on this review plus the build notes
     as the historical record.
   - *My recommendation:* Option A — cheap, and the plan is explicitly the
     document later reviewers read first; letting it drift from what actually
     shipped is exactly the kind of thing the plan's own preface warns about.
   - *Blocked until answered:* nothing; this can happen whenever the plan is
     next touched.
2. **Confirm the seed-volume gap (§4 item 3) doesn't get mistaken for Group
   C's Phase 2 deliverable being done.** No action needed from Group A; just
   flagging so whoever tracks Phase 2's overall closure checks Group C's
   actual seed script against the 30+/10+/25+ thresholds separately from this
   "team meeting demo" dataset.

---

## 8. Bounded-autonomy note

This round has zero open bugs, no security findings, no acceptance criterion
below Met within scope, and every fix from the bug report's re-verification
pass checks out against the current code. There is nothing here that requires
another fix round from the coder or tester. My recommendation is a plain
**sign off Task 9 and the `StudentProfile` addition, merge the branch**, with
the two non-blocking items in §4 picked up in whatever round is next (not
worth a dedicated cycle) and the two items in §7 settled whenever convenient.
