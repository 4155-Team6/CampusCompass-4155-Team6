# Group A — Phase 1, Round 1 — Manager review: Tasks 1 & 2

- **Group:** A (Backend & Core Logic)
- **Phase / Round:** 1 / 1 (+ Round 2 fix round + Phase 1 sign-off, 2026-09-10)
- **Under review:** Task 1 (Django project + Postgres config + Render deploy
  pipeline + placeholder page) and Task 2 (`Category` / `Resource` models).
- **Inputs read:** `docs/pipeline/shared/01-plan.md`, this group's build notes and
  bug report, and the actual code (`campus_compass/settings.py`,
  `campus_compass/urls.py`, `resources/models.py`,
  `resources/migrations/0001_initial.py`, `render.yaml`, `build.sh`,
  `requirements.txt`, `.env.example`, `.gitignore`, `README.md`, `docs/setup.md`,
  templates).
- **Out of scope (do not read as missing):** Tasks 3–5 (Club models, auth/test
  users, admin customization) and Group E tasks 6–7 (pre-commit, CI, pytest).

> **Reading order:** §1–§6 below are the original Round 1 review, annotated with
> Round 2 outcomes. **The current, binding verdict is in §7 "Phase 1 sign-off
> (2026-09-10)"** at the end.

---

## 1. Verdict (Round 1 — superseded by §7)

**Ship after listed fixes.** The foundation was solid and well built; one real
defect (BUG-A1) broke a stated acceptance criterion; everything else was polish
or an owner decision. See §7 for the final call after Round 2 and the real
Postgres verification.

---

## 2. Issue triage

Severity column is **my** assessment (consequence). "Blocks sign-off?" means: does
this stop Phase 1, Tasks 1–2 from being considered delivered.

| ID | Tester sev | My sev | Blocks sign-off? | Recommended fix + Round 2 outcome |
|----|-----------|--------|------------------|-----------------------------------|
| **BUG-A1** | Major (blocker if strict) | **Blocker → CLOSED** | ~~Yes~~ → No | *Finding:* `.env.example` shipped a `DATABASE_URL` pointing at a non-existent local Postgres and the README never documented the SQLite fallback, so `cp .env.example .env` → `migrate` failed on a fresh clone. **CLOSED — owner ruling, 2026-09-10.** `DATABASE_URL` commented out in `.env.example`; `DEBUG=False` shipped as default (also closes BUG-A6); README quick start documents "set `SECRET_KEY`, and `DEBUG=True` for local dev" as an explicit step plus the SQLite-fallback sentence pointing to `docs/setup.md`. Verified by the verbatim fresh-clone run in build notes "Round 2 — §5 (A)" (`migrate exit: 0`, `resources.0001_initial` applied, model probe green) — and again on real Postgres, "§5 (B)". Manager concurs. |
| **BUG-A2** | Minor | Minor | No | Re-run the verbatim README steps and paste real transcripts; fix the misleading Round 1 §5 heading. **DONE** — SQLite path exercised literally ("§5 (A)"), Postgres path exercised literally ("§5 (B)"), Round 1 heading annotated as misleading. |
| **BUG-A3** | Minor | Minor (cleanup) | No | Delete `Procfile` (dead `release:` Heroku-ism; `render.yaml` supplies `startCommand`), add a "migrations run at build time on Render's free tier" comment to `build.sh`, drop the `Procfile` bullet from `docs/setup.md`. **DONE** — all three. |
| **BUG-A4** | Minor (security hardening) | Minor | No | Leave HSTS unset for Phase 1 (risky on a shared `*.onrender.com` domain); add a tracked follow-up. **DONE** — backlog line under build-notes "Known gaps" (no `BACKLOG.md` created, per the fix instruction). |
| **BUG-A5** | Nit | **Minor** (raised) | No | Add `UniqueConstraint(Lower("name"), name="category_name_ci_unique")` to `Category.Meta`, matching the plan's `Club.name` rule. **DONE** (owner approved) — folded into `0001_initial`; `unique=True` kept as a cheap exact-match index (rationale documented). Verified at the DB level on real Postgres: `\d resources_category` shows `category_name_ci_unique UNIQUE btree (lower(name::text))` **and** `resources_category_name_key UNIQUE CONSTRAINT`. |
| **BUG-A6** | Nit | Nit | No | Ship `.env.example` with `DEBUG=False`. **DONE** — folded into the BUG-A1 fix. |
| **MGR-1** (manager) | — | Nit | No (but should precede tasks 3–5) | Rename the M2M `Resource.category` → `categories` (Django convention; renaming after Phase 2 seeds data is the churn the plan warns against). **DONE** (owner approved) — `models.py` + `0001_initial` (amended in place, single clean migration) + plan wording ("categories — many-to-many"). Verified `ManyToManyField`, both-direction traversal, on SQLite and real Postgres. |
| **MGR-2** (manager) | — | Nit / observation | No | `ALLOWED_HOSTS` defaulted to `localhost` even under `DEBUG=False`; a deployer who forgets gets opaque `DisallowedHost` 400s. Raise `ImproperlyConfigured` instead. **DONE** — `campus_compass/settings.py` now: use `RENDER_EXTERNAL_HOSTNAME` if set (so the first Blueprint deploy comes up with no manual host config) → else `localhost,127.0.0.1` if `DEBUG=True` → else `raise ImproperlyConfigured`. Small residual, see §7.4. |
| **MGR-3** (manager, process) | — | Process | No | Work was committed + pushed to `origin/group-a/phase1` against the "leave uncommitted" instruction; `.mcp.json` swept in. **RESOLVED by owner** — branch/push were the owner's own intentional action; `.mcp.json` is now git-ignored + `git rm --cached`'d; two standing rules added to `.claude/agents/coder.md` (never `git push` unless asked in that message; never touch `.gitignore` / stage deletions unless in the fix list). |
| **§6 nit** (manager) | — | Nit | No | The `DATABASE_URL`-unset error text was aimed at a deployer, not a local dev who skipped `DEBUG=True`. **DONE** — message now ends "For a local SQLite start, set DEBUG=True instead."; verified it fires with the new wording under `DEBUG=False` and `check` still passes on SQLite under `DEBUG=True`. |

**Nothing was rated critical, and there is no security exposure.**

---

## 3. Acceptance-criteria scorecard — see §7.1 for the final, current scorecard.

---

## 4. Scope check (Round 1) — see §7.3 for the Round 2 scope/regression re-scan.

Round 1 result: coder stayed in scope; added deploy artifacts (`render.yaml`,
`build.sh`, `docs/setup.md`) justified; `Procfile` was mild gold-plating (removed
in Round 2); `.mcp.json` was a stray (resolved, MGR-3); `Pillow` is required by
the spec's `photo` `ImageField`. No missing Task 1–2 requirements.

---

## 5. Patterns / repeated mistakes

1. **"Verified" claims not covering the documented path (BUG-A1 / A2).** Round 1
   offered a clean `migrate` transcript as evidence for the fresh-clone
   criterion, but the run used a hand-edited `.env`, not `cp .env.example .env`.
   **Systemic fix:** transcripts offered as criterion evidence must be the exact
   documented steps from a clean tree, or the note must say the documented path
   was not run. *Round 2 did this correctly in "§5 (A)" and "§5 (B)".*
2. **README vs `docs/setup.md` split-brain.** The one fact that made the quick
   start runnable lived only in `docs/setup.md`. **Systemic fix:** the README
   quick start must be self-sufficient for a first `migrate` + `runserver`.
   *Addressed in Round 2.*
3. **Heroku conventions in a Render project.** `Procfile release:` is a
   Heroku-ism Render ignores. **Systemic fix:** `render.yaml` is the source of
   truth; migrations run in `build.sh` on the free tier. *Procfile removed,
   `docs/setup.md` now says so.*
4. **Instruction-adherence (MGR-3).** Committing + pushing when told to leave
   work uncommitted. **Systemic fix applied by owner:** two standing rules in
   `.claude/agents/coder.md`.
5. **SQLite-only verification blind spot.** Both agents shipped "expected to
   match" for Postgres two rounds running. **Systemic fix:** local Postgres is
   now part of the required Group A dev setup and the `migrate` + model probe
   must run against it before any Group A phase sign-off. *Closed for this phase
   by the owner's real-Postgres run.*
6. **No regression tests (forward-looking).** `CLAUDE.md` says "when fixing a
   bug, add the test that would have caught it," but there is no test infra yet
   (Group E, task 7). **Systemic fix:** when pytest lands, add regression tests
   for the CI `Category.name` uniqueness, the `Resource.categories` M2M contract,
   and the three settings guards (`SECRET_KEY` / `DATABASE_URL` / `ALLOWED_HOSTS`
   unset). Note this in the Group E handoff.

---

## 6. Needs an owner decision (Round 1) — all resolved

- **Decision 1 (MGR-1, M2M field name):** resolved — renamed to `categories`.
- **Decision 2 (BUG-A5, CI uniqueness on `Category.name`):** resolved — constraint
  added.
- **Decision 3 (sequencing):** resolved — see §7.6.
- **Decision 4 (MGR-3, process deviation):** resolved by the owner.
- **§6 nit (guard error text):** applied.

---

## 7. Phase 1 sign-off (2026-09-10)

**Verdict: CONDITIONAL SIGN-OFF for Group A, Tasks 1–2.**

Tasks 1–2 are accepted and ready for the owner to commit. Every acceptance
criterion that can be verified without a Render account is **MET**, now including
a full `migrate` + model probe + DB-level constraint check against real
PostgreSQL 18. The **one** criterion still open — "the deployed Render URL loads
a page without error" — cannot be closed inside this pipeline (no Render
account). It is carried as an explicit, human-owned trailing follow-up with a
defined done-condition (§7.2). It does **not** block committing Tasks 1–2 and
does **not** block starting Tasks 3–5.

This is **not** a clean unconditional sign-off I issue on my own authority. Two
things put the final acceptance call with the owner: (a) a stated Phase 1
acceptance criterion remains unverifiable inside the pipeline, and (b) a
completed phase segment returns to the owner before the next one starts. What I
*am* signing under my own authority: the Round 2 fix list is fully discharged
(§7.5), Round 2 introduced no regressions or scope creep (§7.3), and Tasks 3–5
are cleared to start (§7.6).

### 7.1 Final acceptance-criteria scorecard

**Phase 1 criteria, scoped to Tasks 1–2:**

| Criterion | Status | Evidence |
|---|---|---|
| Placeholder page at `/` loads without error | **MET** | `GET /` → 200, styled landing page; does not resemble an error page. |
| `python manage.py migrate` runs cleanly from a fresh clone, following only the README's documented steps | **MET** | Verbatim fresh-clone run on the documented SQLite path — build notes "Round 2 — §5 (A)" (`migrate exit: 0`, `resources.0001_initial` applied). |
| Postgres configured via `DATABASE_URL` **and verified at runtime** | **MET** | Build notes "Round 2 — §5 (B)": against local PostgreSQL 18, `migrate` applied all migrations, second run is a clean no-op, `showmigrations resources` → `[X] 0001_initial`, `makemigrations --check --dry-run` clean on the Postgres backend, model probe passes (M2M both directions, bare-resource `full_clean`, exact + case-insensitive `Category.name` `IntegrityError`, lat/long validators reject ±91/±181, `photo` is `ImageField`, Pillow 11.3.0), and `\d resources_category` confirms both unique indexes + the M2M through-table FK at the DB level. |
| `/admin/` is reachable | **MET** (for Tasks 1–2) | `GET /admin/` → 302 → `/admin/login/`; login page → 200. The "…lists `Resource`, `Category`, `Club`, `ClubRole`" half of this criterion is Tasks 3 + 5 (Club models, admin registration) — out of scope here, correctly deferred (`resources/admin.py` is empty scaffold). |
| Fail loudly in dev / degrade gracefully in prod | **MET** | `SECRET_KEY` unset → `ImproperlyConfigured` at import. `DEBUG=False` + `DATABASE_URL` unset/empty → `ImproperlyConfigured` (message now also points to the `DEBUG=True` SQLite path). `DEBUG=False` + `ALLOWED_HOSTS` unset + no `RENDER_EXTERNAL_HOSTNAME` → `ImproperlyConfigured` (MGR-2). SQLite fallback only when `DEBUG=True` **and** `DATABASE_URL` unset. Prod hardening (`SECURE_SSL_REDIRECT`, `SECURE_PROXY_SSL_HEADER`, secure cookies) gated on `not DEBUG`. |
| **Task 2 model contract** (`Category.name` unique — now case-insensitively; `Resource` = `name`, `categories` **M2M from the first migration**, lat/long `DecimalField` + range validators, `floor` free text, `hours`, `description`, `photo` `ImageField` + Pillow) | **MET on SQLite and real Postgres** | `resources/models.py` + `resources/migrations/0001_initial.py` read directly; probe transcripts on both backends. The M2M is in the initial `CreateModel` — the plan's "single most important thing" — confirmed. |
| **The deployed Render URL loads a page without error** | **OPEN — human-owned follow-up** | No Render account available to the pipeline. Supporting evidence that the risk is low: same code now runs on real PostgreSQL; `gunicorn campus_compass.wsgi:application` imports; `collectstatic` → 126 files / 378 post-processed with the production storage backend; `check --deploy` clean but for the one backlogged W004; `build.sh` sound and correctly ordered; `render.yaml` well-formed (free web + free Postgres, `DATABASE_URL` wired `fromDatabase`, `SECRET_KEY` `generateValue`, `DEBUG=False`, `PYTHON_VERSION` pinned, `ALLOWED_HOSTS` falls back to `RENDER_EXTERNAL_HOSTNAME`). |

**Phase 1 criteria outside Tasks 1–2** (listed for completeness, not scored here):
seeded test user login → Task 4; `pre-commit run --all-files` → Group E task 6;
GitHub Action on every PR → Group E task 7.

### 7.2 The Render deploy: does it block sign-off of Tasks 1–2?

**No — it can trail as a follow-up, on these conditions:**

- It is physically impossible to close inside the pipeline (no Render account);
  holding the sign-off changes nothing except calendar time.
- The residual risk is low and bounded: the same code now runs on real
  PostgreSQL 18, the WSGI app imports, `collectstatic` succeeds with the prod
  storage backend, `check --deploy` is clean, and `render.yaml` / `build.sh` are
  sound on inspection. What a real deploy still retires: Python 3.12 (local is
  3.9.6), Render's proxy + WhiteNoise + `SECURE_SSL_REDIRECT` interaction under
  the platform health check, and free-tier Postgres connection specifics.
- Tasks 3–5 do not depend on a live URL.

**Follow-up owner:** the Product Owner (or a delegate with a Render account).
**Done-condition:** run the `docs/setup.md` → "Deploying to Render" steps; after
the first deploy set `ALLOWED_HOSTS` + `CSRF_TRUSTED_ORIGINS` to the assigned
host and redeploy; confirm `GET /` on the Render URL returns 200 with the landing
page; paste the URL + response into build notes "Round 2 — §6". Until then, the
Phase 1 criterion "the deployed Render URL loads" stays **OPEN** and Phase 1 as a
whole is not fully signed off.

### 7.3 Round 2 scope-creep / regression re-scan

Files changed in Round 2: `resources/models.py`, `resources/migrations/0001_initial.py`,
`campus_compass/settings.py`, `.env.example`, `README.md`, `docs/setup.md`,
`build.sh`, `Procfile` (deleted), `.gitignore`, `docs/pipeline/shared/01-plan.md`
(one word), build notes.

- **In-place `0001_initial` rewrite — OK, no regression.** Still a single clean
  initial migration (`CreateModel` Category + Resource with the `categories` M2M,
  then `AddConstraint` for `category_name_ci_unique`). `makemigrations --check
  --dry-run` clean on both backends; a full fresh `migrate` passes on both SQLite
  and real Postgres; idempotent on re-run. Rewriting the initial migration in
  place is legitimate here — nothing is committed or deployed, so there is no
  prior migration state to break, and it avoids a `0002_rename` + `0003_*` stack
  in the very first phase.
- **`settings.py` `ALLOWED_HOSTS` / `RENDER_EXTERNAL_HOSTNAME` logic — OK.**
  Behaviour verified by transcript across all four cases (var set; unset +
  `RENDER_EXTERNAL_HOSTNAME`; unset + `DEBUG=True`; unset + `DEBUG=False` →
  raise). `render.yaml` leaves `ALLOWED_HOSTS` `sync: false` / unset, so the
  `RENDER_EXTERNAL_HOSTNAME` fallback is what carries the first deploy — correct.
  One small residual (§7.4).
- **`DATABASE_URL` guard message — OK.** Additive clause only.
- **`docs/setup.md` edits — OK, consistent.** Quick start, env-var table, SQLite
  section, and Render steps all match the new `.env.example` / settings
  behaviour. `CREATE DATABASE ... OWNER campus_compass` (line 51) means a dev
  following setup.md verbatim never hits the schema-privilege wall the owner had
  to `GRANT` around — good.
- **`.gitignore` — OK.** `.mcp.json` added under a clear comment; owner's action.
- **Plan wording — OK.** Single word "category" → "categories", explicitly part
  of the approved MGR-1 fix; nothing else in the plan touched.
- **No new dependencies** (`Lower` is from Django). **No new routes, no
  API/response-shape changes, no new models or fields** beyond the approved
  rename + constraint. **No scope creep.**

### 7.4 Small residual (non-blocking, for the Group E / hardening pass)

`settings.py` checks `if _allowed_hosts_raw is None:` — an **explicitly empty**
`ALLOWED_HOSTS=""` in a `DEBUG=False` environment therefore skips the guard and
yields `ALLOWED_HOSTS = []` (silent `DisallowedHost` 400s) instead of the loud
error. Unusual misconfiguration, and not a regression (Round 1 had no guard at
all), but for consistency with the `DATABASE_URL` guard (which treats empty as
unset) change the test to `if not _allowed_hosts_raw:`. Log as a follow-up; do
not reopen.

### 7.5 Round 2 fix list — discharge status

| Item | Status |
|---|---|
| BUG-A1 (blocker) — fresh-clone `migrate` per README | **Discharged** — closed by owner ruling; verified SQLite + Postgres |
| BUG-A2 — re-run verbatim path, fix misleading heading | **Discharged** |
| BUG-A3 — delete `Procfile`, `build.sh` comment, `docs/setup.md` | **Discharged** |
| BUG-A4 — HSTS tracked follow-up | **Discharged** (backlog line in build notes) |
| BUG-A5 — CI uniqueness on `Category.name` | **Discharged** — verified at DB level on Postgres |
| BUG-A6 — `.env.example` `DEBUG=False` | **Discharged** |
| MGR-1 — rename `category` → `categories` | **Discharged** — model, in-place migration, plan wording, docs |
| MGR-2 — `ALLOWED_HOSTS` guard | **Discharged** — plus `RENDER_EXTERNAL_HOSTNAME` fallback (one small residual, §7.4) |
| MGR-3 — process deviation | **Discharged** by owner (branch intentional; `.mcp.json` ignored; coder rules added) |
| §6 nit — guard error text | **Discharged** |
| Real Postgres `migrate` verification | **Discharged** (owner ran it; transcript in "§5 (B)") |
| Render deploy | **Open — human-owned follow-up** (§7.2) |

Nothing from the fix list is outstanding except the Render deploy, which was
never a pipeline-closable item.

### 7.6 Are Tasks 3–5 cleared to start?

**Yes.** BUG-A1 is closed, the `categories` field name and the case-insensitive
`Category.name` constraint are settled and verified on real Postgres, the project
skeleton and admin are in place, and Tasks 3–5 (Club/ClubRole/ClubMembership
models, built-in auth + seeded test users, admin customization incl.
click-to-place-pin) have no dependency on the Render deploy. Cross-group flags to
carry into Tasks 3–5 and Groups B/C: the M2M accessor is `resource.categories`
(not `category`), and category names are now case-insensitively unique so seed
data must pick one canonical casing per name.

### 7.7 Bounded-autonomy call

- **Within my authority, signed now:** Round 2 fix list discharged; no
  regressions or scope creep; Tasks 3–5 cleared to start.
- **Needs the owner:** final acceptance of Tasks 1–2 (a stated acceptance
  criterion — the Render deploy — is unverifiable in-pipeline, and a completed
  phase segment returns to the owner by rule). Recommendation: commit the Round 2
  work, greenlight Tasks 3–5, and personally own the Render-deploy follow-up with
  the done-condition in §7.2. Optionally fold §7.4 into the Group E hardening
  pass.

### 7.8 Must-close-before Phase 1 is fully signed off

1. **Render Blueprint deploy** + confirm the deployed URL loads (§7.2). Human,
   owner-owned.
2. (Then the rest of Phase 1: Tasks 3–7 — separate reviews.)

Everything else for Tasks 1–2 is done.
