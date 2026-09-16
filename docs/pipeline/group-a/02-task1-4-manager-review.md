# Group A — Phase 2, Round 1 — Manager review: Tasks 1-4

- **Group:** A (Backend & Core Logic)
- **Phase / Round:** 2 / 1
- **Under review:** Task 1 (`Building` model), Task 2 (nullable `Resource.building`
  FK + `Resource.typical_open_time`/`typical_close_time`), Task 3
  (`Category.icon_key`/`rank_tier`), Task 4 (`ParkingFacility` model). Already
  merged to `main` via PR #27 (`484b639`) — this is a review of live code, not a
  proposal.
- **Inputs read:** `docs/pipeline/shared/01-plan.md` (Phase 2, §8 "Notes for the
  coder"), `docs/pipeline/group-a/README.md`,
  `docs/pipeline/group-a/02-task1-4-build-notes.md`,
  `docs/pipeline/group-a/02-task1-4-bug-report.md`, `resources/models.py`,
  `resources/migrations/0002_building_parkingfacility_category_icon_key_and_more.py`,
  `resources/admin.py`, and `docs/pipeline/group-a/01-task1-2-manager-review.md`
  for calibration.
- **Out of scope (do not read as missing):** Phase 2 Tasks 5-8 (Group C seed
  data, not started) and Task 9 (Group A admin registration + map-click widget,
  still outstanding, `resources/admin.py` confirmed empty).

---

## 1. Verdict

**Sign off Tasks 1-4. Recommend the owner mark them fully closed**, with Task 9
as the only remaining Group A item in Phase 2. No critical, major, or minor bugs.
No security exposure. The plan's single most important constraint for this
phase — `Resource.building` must be nullable — is implemented correctly and
verified at the real-Postgres storage layer, not just in the ORM. The tester's
pass was genuinely adversarial and independent, not a re-run of the coder's own
script. I have two non-blocking findings below that the owner should see before
Group C starts leaning on this schema at volume, plus one coordination gap
between this round and the plan's own hand-off assumption.

---

## 2. What's working and ready

- The database now has real `Building` and `ParkingFacility` models and a
  nullable `Resource.building` FK, all migrated cleanly onto real PostgreSQL 18.
  This unblocks Group C's seed-data work (Tasks 5-8) for real — the schema they
  need to write against exists and behaves as documented.
- The one guarantee the plan called out by name as the thing not to get wrong —
  a resource with no building must not be forced into a fake parent — works
  end to end: Python default, `.create()` without the kwarg, the live Postgres
  column (`building_id`, no `NOT NULL`), and a delete-then-raw-SQL check (bug
  report probe #2) all agree. `SET_NULL` demotes a building's resources to
  standalone rather than deleting them, confirmed by reading actual rows after
  the delete, not the ORM's in-memory idea of what happened.
- `ParkingFacility.total_spaces` is nullable with no default, exactly matching
  the plan's "unknown space counts stay null, not zero" decision, and this too
  was checked at the database level (`\d resources_parkingfacility`), plus a
  negative-value probe that shows Postgres itself rejects bad data via a CHECK
  constraint even when `full_clean()` is bypassed.
- Existing Phase 1 behavior — the `Resource.categories` M2M and the
  case-insensitive unique constraint on `Category.name` — was re-tested after
  the migration and still works. No regression.
- Schema is a literal, field-by-field match to the plan for all four tasks (the
  tester enumerated `_meta.get_fields()` output for all four models against the
  plan text). No extra fields, no missing fields, no scope creep into
  `admin.py` or any other group's files.

---

## 3. What's broken and must be fixed before moving on

**Nothing.** There are no blockers in Tasks 1-4. The two items below are real
but neither one contradicts a stated acceptance criterion for this round or
puts data at risk, so I am not gating sign-off on them.

---

## 4. Recommended fixes (non-blocking)

1. **No committed regression tests for the two guarantees the plan flags as
   highest-risk.** The nullable `Resource.building` FK and nullable
   `ParkingFacility.total_spaces` were verified thoroughly this round, but only
   via one-off shell probe scripts that were explicitly *not* committed ("kept
   in the session scratchpad," per both the build notes and the bug report).
   `resources/tests.py` still only has the three Phase 1 tests; nothing in the
   automated suite would catch a future migration that accidentally makes
   `building` non-nullable or gives `total_spaces` a default. This is the same
   gap the Phase 1 manager review flagged and asked to be closed once pytest
   landed (`01-task1-2-manager-review.md` §5, item 6) — pytest is now in use,
   but the follow-through didn't happen for the two fields the plan itself
   calls "the single most important thing not to get wrong."
   **Fix:** add two small pytest cases to `resources/tests.py` —
   `test_resource_building_is_nullable` (create without `building`, assert it
   saves and `building_id` is `None`) and
   `test_parking_facility_total_spaces_is_nullable` (same pattern). Cheap,
   directly matches CLAUDE.md's "add the test that would have caught it," and
   turns a manual verification step into a permanent guardrail. I'd schedule
   this alongside Task 9 rather than as its own round — it's a few lines, not
   worth a dedicated cycle.
2. **The plan's own hand-off assumption for Group C isn't actually available
   yet.** Plan §8 says: "Group C's seeding can begin as soon as task 1 lands,
   using the plain admin while task 9's map widget is still being built." But
   `resources/admin.py` is still the empty Phase 1 scaffold — there is no bare
   admin registration at all, only the models. Group C can seed via
   `manage.py shell`, fixtures, or a data migration, but not through the admin
   the plan told them to expect. This isn't a defect in Tasks 1-4 (Task 9 was
   correctly out of scope this round), but it is a real gap between the plan's
   coordination assumption and what's actually on `main` right now, and it's
   worth the owner knowing before Group C picks a seeding approach that then
   has to be redone once Task 9 lands. See §6 for the decision this raises.

---

## 5. Patterns and observations

- **Verification quality has visibly improved since Phase 1** and held this
  round. The Phase 1 review's top pattern finding was "verified" claims that
  didn't actually cover the documented path (BUG-A1/A2) and a SQLite-only blind
  spot. This round, both the coder and — independently — the tester ran real
  PostgreSQL, read actual `\d` output, and the tester went further with raw SQL
  after a delete specifically to rule out an ORM-cache illusion. That systemic
  fix from Phase 1 stuck. No new instance of that pattern here.
- **The tester's pass was genuinely adversarial, not a rubber stamp.** It used
  its own probe script (not the coder's), tried inputs the coder's transcript
  didn't cover (explicit `icon_key=None`, boundary lat/lon at exactly ±90/±180,
  raw `.save()` bypassing `full_clean()` for both negative values and an
  invalid `facility_type` choice, a double-submit-with-duplicate-name case),
  and re-derived the CI-unique-name regression check from the Phase 1 bug
  report rather than assuming it still held. I checked several of these claims
  by reading the model and migration files directly and they hold up. This is
  the standard the pipeline should keep asking for.
- **Recurring gap: ad-hoc verification scripts are not converted into
  committed tests even after pytest exists.** This is the second phase running
  where a thorough manual/shell verification pass substituted for a permanent
  regression test on a plan-flagged critical guarantee (see §4, item 1, and the
  Phase 1 review's own note that this should close "once pytest lands"). The
  systemic fix is the same one already on record and just needs to actually
  happen: when a build note's evidence is a throwaway shell script, the
  build-notes template (or the coder's own checklist) should ask "does this
  belong in `resources/tests.py` too?" before the round is called done. I'm
  logging this in `agent-notes.md` below so the coder agent sees it before the
  next round starts, since asking again in review isn't fixing the pattern.

---

## 6. Scope and plan alignment

**Scope creep:** none. Only `resources/models.py`, the new migration file, and
this round's own docs were touched. `resources/admin.py` and everything owned
by Groups B/C/D/E are untouched, confirmed by direct `git diff` review (both by
the tester and by me reading the current file).

**Missing requirements:** none within Tasks 1-4's own scope. All fields listed
in the plan for `Building`, the `Resource` additions, `Category` additions, and
`ParkingFacility` are present, and only those fields.

**Plan deviations:**
- `related_name="resources"` reused across `Category` (M2M) and `Building`
  (FK) — the plan/task instructions anticipated a possible clash here and
  asked the coder to rename if so. The coder investigated instead of avoiding
  it, and both the coder and the tester independently confirmed (via
  `manage.py check` and a live query joining both reverse relations at once)
  that Django scopes reverse-accessor names per target model, so there is no
  clash. I verified this reasoning is correct by inspecting the model code
  directly. This is a deviation from the letter of the instruction ("pick
  something distinct if so") but the right call given the investigation — I
  would not ask for a rename; a distinct name here would only make
  `building.resources` and `category.resources` read less consistently for no
  functional gain.
- Field-requiredness choices (`Building.campus_number`/`building_type` required;
  `hours`/`description`/`permit_type`/`rate_details` blank) are an
  interpretation, not verbatim in the plan, but consistent with the existing
  Phase 1 convention on `Resource`. Flagged clearly by the coder as an
  assumption. No action needed unless Group C's actual seed data can't
  reliably source a `campus_number` for every hand-curated building — worth a
  quick confirmation before Group C is deep into seeding (see §6 below).
- Plan §8's assumption that Group C could seed "using the plain admin" ahead
  of Task 9's map widget doesn't hold in practice, since no admin registration
  exists at all yet (see §4, item 2). This is a coordination-sequencing
  deviation, not a code defect.

**Acceptance criteria scorecard** (Phase 2's criteria are stated at the phase
level; most depend on Group C's Tasks 5-8 seed data and Group A's Task 9,
neither in scope this round — scored only against what Tasks 1-4 themselves
own, and independently re-derived by me from the code, not taken from either
report):

| Criterion (task-level, my read of the plan) | Status | My evidence |
|---|---|---|
| `Building` model with every listed field | **Met** | Read `resources/models.py` lines 63-116 directly; matches plan §4 Phase 2 Task 1 field-for-field. |
| `Resource.building` nullable FK, non-cascading delete | **Met** | Migration line 80 (`SET_NULL`, `null=True, blank=True`); real-Postgres `\d resources_resource` shows `building_id` nullable; tester's raw-SQL-after-delete probe confirms survival. |
| `Resource.typical_open_time`/`typical_close_time` added | **Met** | `resources/models.py` lines 155-156. |
| `Category.icon_key`/`rank_tier` added, genuinely optional | **Met** | `resources/models.py` lines 43, 50; real-Postgres `\d resources_category` confirms `icon_key` NOT NULL-with-default-empty-string and `rank_tier` nullable, as designed. |
| `ParkingFacility` model with every listed field, `total_spaces` nullable with no default | **Met** | `resources/models.py` lines 185-233; migration lines 44-45 show no `default=` on `total_spaces`. |
| Existing `Resource`/`Category` behavior (M2M, CI-unique name) unaffected | **Met** | Tester's probes #6, #11, #12; full pytest suite still passing (3/3). |
| **Phase-level, not in scope this round:** `/admin/` lists all four models | **Not applicable** | Task 9, confirmed not started (`resources/admin.py` unchanged). |
| **Phase-level, not in scope this round:** seed-data row counts, null-building resources, per-category tier/icon, idempotent re-seed | **Not applicable** | Tasks 5-8, no seed script exists yet. |
| **Phase-level, not in scope this round:** admin map-click coordinate widget | **Not applicable** | Task 9. |

No task-level criterion for Tasks 1-4 scores below Met.

---

## 7. Needs an owner decision

Nothing here blocks signing off Tasks 1-4. These are forward-looking
coordination points the owner should weigh in on before Group C gets deep into
seeding, so they don't have to redo work.

1. **Should Task 9 be split so Group C gets a bare admin registration sooner?**
   The plan told Group C to expect "the plain admin" as their seeding path
   while the map-click widget is still being built (§8), but right now there
   is no admin registration at all — only the ORM/shell/fixtures path is
   available.
   - *Option A:* Ship a minimal, no-frills admin registration for `Building`,
     `Resource`, `Category`, `ParkingFacility` as a small first slice of Task 9
     right away, then add the map-click widget as a second slice. Gets Group C
     onto the tool the plan promised them sooner; small amount of throwaway
     admin-form work if the widget changes the form layout later.
   - *Option B:* Leave Task 9 as one unit and have Group C seed via
     `manage.py shell` / fixtures / a data migration in the meantime, switching
     to the admin once Task 9 ships complete.
   - *My recommendation:* Option B, if Group C is comfortable seeding via the
     ORM — it's less total work and matches how the coder's own build notes
     already told Group C to proceed ("can run via the ORM/shell/fixtures").
     Only pick Option A if Group C's seed script is expected to be iterative
     and hands-on (i.e., someone will be eyeballing and tweaking rows one at a
     time rather than running a script once).
   - *Blocked until answered:* nothing is blocked — Group C can start either
     way — but the choice affects how Group C's Task 5-8 work is scoped, so it
     should be settled before that round starts rather than discovered midway.
2. **Confirm `Building.campus_number` and `building_type` should stay
   required.** The coder made this call by matching Phase 1's convention, not
   from an explicit plan statement. If Group C's hand-curated source can't
   reliably supply a campus number for every one of the ~30-40 buildings
   they'll seed, this becomes a blocker for their round, not this one.
   - *Recommendation:* confirm with whoever is doing the Group C data curation
     before their round starts; if some buildings genuinely lack a published
     campus number, relax `campus_number` to `blank=True` now (cheap,
     unmigrated field addition) rather than after Group C hits it mid-seed.

---

## 8. Bounded-autonomy note

This is a schema-only, already-merged, already-tested round with zero bugs, no
security findings, and every in-scope acceptance criterion met — there is
nothing here that requires a fix round. I am not asking the coder or tester to
do anything further on Tasks 1-4. My recommendation is a plain **close Tasks
1-4, proceed to Task 9 and unblock Group C**, with the two owner decisions in
§7 settled alongside rather than before that (neither one blocks starting).
