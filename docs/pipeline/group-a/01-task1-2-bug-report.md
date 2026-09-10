# Group A — Phase 1, Round 1 — Test report: Tasks 1 & 2

- **Group:** A (Backend & Core Logic)
- **Phase / Round:** 1 / 1
- **Tasks under test:** Phase 1 Task 1 (Django project + Postgres config + Render
  deploy artifacts + placeholder page) and Task 2 (`Category` / `Resource`
  models). Tasks 3–5 and Group E tasks 6–7 are explicitly out of scope.

## Summary

**Verdict: pass-with-issues.**

The build is fundamentally sound. The Django project starts, the placeholder
page renders, `/admin/` is reachable, the SQLite-fallback `migrate` path is
clean, and every field of the `Category` / `Resource` contract — including the
critical `ManyToManyField` from the first migration — checks out. All adversarial
settings checks (missing `SECRET_KEY`, `DEBUG=False` with no `DATABASE_URL`,
empty/garbage `DATABASE_URL`, `DEBUG` default) fail loudly and correctly.

The one real problem is documentation/first-run: following the **README's**
quick-start verbatim (`cp .env.example .env` then `python manage.py migrate`)
does **not** run cleanly, because the shipped `.env.example` hard-codes a
`DATABASE_URL` pointing at a local Postgres role/database that does not exist on
a fresh machine, and the README never mentions the SQLite fallback or that the
line must be removed/edited. The acceptance criterion is worded "following only
the README's documented steps", so on a strict reading it is not met.

**Count by severity:** Blocker 0 · Major 1 · Minor 3 · Nit 2

| ID | Sev | Title |
|----|-----|-------|
| BUG-A1 | Major | Fresh-clone `migrate` per README fails: `.env.example` points at a non-existent local Postgres; README never documents the SQLite fallback |
| BUG-A2 | Minor | Build notes §5 overstates verification — the documented `cp .env.example .env` path was never actually run |
| BUG-A3 | Minor | `Procfile` `release:` phase is a Heroku-ism Render ignores; `render.yaml` has no `preDeployCommand`; migrate on Render depends solely on `build.sh` |
| BUG-A4 | Minor | `SECURE_HSTS_SECONDS` unset → `check --deploy` W004 (coder deferred deliberately; logged for completeness) |
| BUG-A5 | Nit | `Category.name` uniqueness is case-sensitive — "Food" and "food" can coexist |
| BUG-A6 | Nit | `.env.example` ships `DEBUG=True`; a deployer who copies it instead of using `render.yaml` gets debug mode |

---

## BUG-A1: Fresh-clone `migrate` per README fails against the shipped `.env.example`

**Severity:** Major (Blocker if the acceptance criterion is read strictly)
**Category:** integration / failure state / UX (first-run)
**Location:** `README.md` lines 57–66 ("Local Development" quick start), `.env.example` line 22, `campus_compass/settings.py` lines 123–130
**Cross-group:** no

**Expected vs. observed**

- *Expected* (Phase 1 acceptance criterion, plan §3): "`python manage.py migrate`
  runs cleanly from a fresh clone, following only the README's documented steps."
- *Observed*: the README quick start is:
  ```
  cp .env.example .env          # then set SECRET_KEY and DATABASE_URL
  python manage.py migrate
  ```
  `.env.example` ships `DATABASE_URL=postgres://campus_compass:campus_compass@localhost:5432/campus_compass`.
  A fresh clone has no such Postgres role/database (the README never tells the
  reader to create one — that lives only in `docs/setup.md`), so `migrate`
  crashes. The README also never mentions that removing the `DATABASE_URL` line
  gives a working zero-config SQLite database; that too is only in
  `docs/setup.md`. So there is no value a first-time contributor can put in
  `.env`, using README instructions alone, that makes `migrate` succeed without
  extra Postgres setup the README does not cover.

**Steps to reproduce (from a clean tree, no local `.env`)**

```
$ rsync -a --exclude .git --exclude .venv --exclude .env <repo> /tmp/cc-clone
$ cd /tmp/cc-clone
$ python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
$ cp .env.example .env          # verbatim README step, file left unedited
$ python manage.py migrate
```

**Actual output**

```
django.db.utils.OperationalError: connection to server at "localhost" (::1), port 5432 failed: FATAL:  password authentication failed for user "campus_compass"
```

(On a machine with no Postgres at all this is `connection refused` instead — same
outcome: `migrate` does not run.)

For contrast, the SQLite path **does** work, but only if you already know to do
it — remove the `DATABASE_URL` line:

```
$ printf 'SECRET_KEY=x\nDEBUG=True\n' > .env
$ python manage.py migrate
... Applying resources.0001_initial... OK      # clean
```

**Suggested area to fix**

Pick one and make the README self-sufficient:
- Comment out / remove the `DATABASE_URL=` line in `.env.example` (leave it as a
  commented example) so a bare `cp` yields the SQLite fallback and `migrate`
  just works; or
- Add the SQLite-fallback sentence and the "remove this line for a zero-config
  start" note to the README quick start itself, not only `docs/setup.md`; or
- Add the local-Postgres `CREATE ROLE` / `CREATE DATABASE` steps to the README.

---

## BUG-A2: Build notes claim the documented fresh-clone `migrate` was verified — it was not

**Severity:** Minor
**Category:** process / accuracy
**Location:** `docs/pipeline/group-a/01-task1-2-build-notes.md` §5 ("`python manage.py migrate` (against a fresh empty database)") and §7.1
**Cross-group:** no

**Expected vs. observed**

- *Expected*: §5 presents a clean `migrate` run as evidence the fresh-clone
  acceptance criterion is met.
- *Observed*: §4 ("Local DB approach") and §9 admit local verification ran
  against a hand-made `.env` with the `DATABASE_URL` line **removed**. That is
  not the path the README documents (`cp .env.example .env`). The documented
  path was never executed, so the §5 evidence does not actually cover the
  criterion it is offered against. BUG-A1 is the defect this masks.

**Steps to reproduce**

Read §5 vs §4/§9 of the build notes; then run the documented path (BUG-A1
repro) and observe it fails.

**Suggested area to fix**

After BUG-A1 is fixed, re-run the *literal* README steps and paste that output
into the build notes.

---

## BUG-A3: `Procfile` `release:` is ignored by Render; no `preDeployCommand` in `render.yaml`

**Severity:** Minor
**Category:** integration (deploy pipeline)
**Location:** `Procfile` line 2, `render.yaml` (services block), `build.sh` line 9
**Cross-group:** no (Group E owns the actual Render deploy, but this artifact is Group A's)

**Expected vs. observed**

- *Expected*: a deploy pipeline where migrations run on release, as the
  `Procfile release:` line implies.
- *Observed*: Render does not execute Procfile `release:` process types (that is
  a Heroku convention). On Render, DB migration must be a `preDeployCommand` (or
  baked into the build). Here migrations run only because `build.sh` line 9 calls
  `python manage.py migrate` during the **build** phase. That works, but:
  running migrations in the build step (rather than pre-deploy) means schema
  changes are applied before the new release is health-checked, and the
  `Procfile release:` line is dead, misleading config that a reader will assume
  is doing the work.

**Steps to reproduce**

Static inspection: `Procfile` declares `release: python manage.py migrate`;
`render.yaml` `services[0]` has `buildCommand`, `startCommand`, `envVars` but no
`preDeployCommand`; `build.sh` is the only place `migrate` actually runs in the
deploy path.

**Suggested area to fix**

Either add `preDeployCommand: "python manage.py migrate"` to the `render.yaml`
web service and drop `migrate` from `build.sh`, or delete the `release:` line
from `Procfile` and add a one-line comment in `build.sh` / `docs/setup.md`
stating that build-time `migrate` is the intended mechanism on Render. Also
consider deleting `Procfile` entirely since `render.yaml` supplies
`startCommand`.

---

## BUG-A4: `SECURE_HSTS_SECONDS` unset — `check --deploy` reports W004

**Severity:** Minor
**Category:** security (hardening)
**Location:** `campus_compass/settings.py` lines 182–189 (production hardening block)
**Cross-group:** no

**Expected vs. observed**

- *Expected*: `python manage.py check --deploy` clean (or every remaining
  warning explicitly justified).
- *Observed*: with a real 50+char `SECRET_KEY` and `DEBUG=False`, the only
  remaining warning is:
  ```
  ?: (security.W004) You have not set a value for the SECURE_HSTS_SECONDS setting...
  ```
  The coder documented this as a deliberate deferral (Known gaps §10 — HSTS on a
  shared `*.onrender.com` domain can have irreversible effects). Reasonable, and
  it is **not** a Phase 1 acceptance criterion. Logged so the manager has the
  full `check --deploy` picture and so it is not silently forgotten when the
  project gets its own domain.

**Actual output**

```
$ SECRET_KEY="<50+ chars>" DEBUG=False ALLOWED_HOSTS=example.com \
  DATABASE_URL="sqlite:////tmp/db.sqlite3" python manage.py check --deploy
System check identified some issues:
WARNINGS:
?: (security.W004) ...
System check identified 1 issue (0 silenced).
```

**Suggested area to fix**

Leave as-is for Phase 1; add a tracked follow-up to set
`SECURE_HSTS_SECONDS` / `SECURE_HSTS_INCLUDE_SUBDOMAINS` /
`SECURE_HSTS_PRELOAD` once the app has a dedicated domain.

---

## BUG-A5: `Category.name` uniqueness is case-sensitive

**Severity:** Nit
**Category:** edge case / cross-group
**Location:** `resources/models.py` line 23 (`name = models.CharField(max_length=100, unique=True)`)
**Cross-group:** yes — affects Group C (Phase 2 seed script) and Group B (Phase 2 category filter chips)

**Expected vs. observed**

- *Expected (plan Task 2)*: "`Category` model (`name` unique)". Plan does not
  require case-insensitivity for `Category` (only `Club.name` in Phase 5), so
  strictly this is compliant.
- *Observed*: `Category.objects.create(name="Food")` and
  `Category.objects.create(name="food")` both succeed — two distinct categories.
  A seed script or admin that isn't careful about casing will silently create
  duplicate-looking categories, and the Phase 2 filter chips would then show
  both.

**Steps to reproduce**

```
>>> from resources.models import Category
>>> Category.objects.create(name="Food"); Category.objects.create(name="food")
# no IntegrityError
```

**Suggested area to fix**

Optional for Phase 1. If desired, add a
`UniqueConstraint(Lower("name"), name="category_name_ci_unique")` in `Meta`, or
document for Group C that category names are the canonical key and must be
spelled/cased consistently in the seed data.

---

## BUG-A6: `.env.example` ships `DEBUG=True`

**Severity:** Nit
**Category:** security (config hygiene)
**Location:** `.env.example` line 10
**Cross-group:** no

**Expected vs. observed**

- *Observed*: `.env.example` contains `DEBUG=True`. This is correct and
  convenient for the local-dev use it is labelled for, and `render.yaml`
  explicitly sets `DEBUG=False` so the documented Render path is unaffected. The
  only risk is an out-of-band deployer who copies `.env.example` onto a server
  by hand — they would get debug mode plus (because `DATABASE_URL` is also
  pre-filled) a confusing DB target. Low likelihood given the documented flow.

**Suggested area to fix**

Optional: ship `.env.example` with `DEBUG=False` and a comment "set to True for
local development", so the unsafe value is never the default one copied.

---

## Acceptance criteria — Phase 1, Group A Tasks 1 & 2

### Task 1

| Criterion | Result | Notes |
|---|---|---|
| `python manage.py migrate` runs cleanly from a fresh clone, following only the README's steps | **NOT MET** | BUG-A1 — README-literal path (`cp .env.example .env`) crashes on Postgres auth/connection. SQLite-fallback path (`DATABASE_URL` line removed) **is** clean, as is a hand-set `.env`. |
| Placeholder page at `/` loads without error | **MET** | `GET /` → HTTP 200, styled "Campus Compass" landing page (`templates/landing.html` + `static/css/site.css`), no traceback. Does not resemble an error page. |
| `/admin/` reachable (redirect to login fine, empty model list expected) | **MET** | `GET /admin/` → 302 → `/admin/login/?next=/admin/`; `GET /admin/login/` → 200. No models registered (correct — Task 5). |
| Deployed Render URL loads without error | **BLOCKED** | No Render account access. `render.yaml`, `build.sh`, `Procfile`, `docs/setup.md` deploy section all present. `build.sh` syntax OK; `gunicorn campus_compass.wsgi:application` imports OK; `collectstatic` succeeds (126 files, 378 post-processed). See BUG-A3 re: the migrate mechanism. |
| Postgres configured via `DATABASE_URL` | **MET (code) / UNVERIFIED (runtime)** | `dj_database_url.parse` wired; `psycopg2-binary` installs; empty and malformed `DATABASE_URL` both fail loudly. Actual `migrate` against Postgres not run — no local credentials (see "What I could not test"). |
| Fail loudly in dev / degrade gracefully in prod | **MET** | Missing `SECRET_KEY` → `ImproperlyConfigured` at import with a clear pointer to `.env.example`. `DEBUG=False` + missing/empty `DATABASE_URL` → `ImproperlyConfigured` about the database (no silent SQLite in "prod"). `DEBUG` defaults to `False` when unset or set to a non-truthy value. SQLite fallback only when `DEBUG=True` **and** `DATABASE_URL` unset. |

### Task 2

| Criterion | Result | Notes |
|---|---|---|
| `Category` model with `name` unique | **MET** | Duplicate `create(name="Quiet Study")` → `IntegrityError: UNIQUE constraint failed: resources_category.name`. (Case-sensitive — BUG-A5, not required by plan.) |
| `Resource.category` is a `ManyToManyField` **from the first migration** | **MET** | `Resource._meta.get_field("category").__class__.__name__ == "ManyToManyField"`; `resources/migrations/0001_initial.py` creates it as `models.ManyToManyField(... to='resources.category')` inside the initial `CreateModel`. This is the plan's "single most important thing not to get wrong" — it is right. |
| Link one `Resource` to multiple `Category` rows, both directions | **MET** | `r.category.add(c1, c2)` → `r.category.all()` = both; `c1.resources.all()` and `c2.resources.all()` each contain the resource. Resource with **no** category also validates (`blank=True`). |
| `latitude` / `longitude` present | **MET** | `DecimalField(max_digits=9, decimal_places=6)`. Boundary `lat=90, lon=180` accepted. |
| lat/long reject out-of-range values | **MET** | `full_clean()` rejects `lat=91`, `lat=-91`, `lon=181`, `lon=-181` with clear messages; `lon=1000` also caught by both the validator and `max_digits`. |
| `floor` as free text/number | **MET** | `CharField(max_length=10, blank=True)`; `"LL"` stored and read back verbatim. |
| `hours` | **MET** | `TextField(blank=True)`. |
| `description` | **MET** | `TextField(blank=True)`. |
| `photo` is an `ImageField`; Pillow installed | **MET** | `Resource._meta.get_field("photo").__class__.__name__ == "ImageField"`; `import PIL` → 11.3.0. `upload_to="resource_photos/"`, `blank=True`. |
| `makemigrations --check --dry-run` clean (models ↔ migration in sync) | **MET** | "No changes detected" against both the fresh clone and the real repo tree. |

---

## What I could not test (and why)

- **`migrate` / model behaviour against real PostgreSQL.** Local PostgreSQL 18
  is running on this machine but requires a password not available to the tester
  (same blocker the coder hit). All model probes ran on the SQLite fallback. The
  migration uses only standard field types (`CharField`, `DecimalField`,
  `TextField`, `ImageField`, M2M) with no backend-specific SQL, so Postgres is
  *expected* to match — but this is unverified. A reviewer with local Postgres
  should run `DATABASE_URL=postgres://... python manage.py migrate` plus the
  model probe script to close this.
- **The deployed Render URL.** No Render account. Deploy artifacts inspected
  statically only (see BUG-A3). Acceptance criterion "deployed Render URL loads"
  is blocked, not failed.
- **`photo` upload round-trip through a real request.** `ImageField` type and
  Pillow availability confirmed; no admin/form exists yet to exercise an actual
  upload (Task 5).
- **`pre-commit` / CI / pytest.** Out of scope (Group E, Tasks 6–7).

---

## Verified working (solid — manager can rely on these)

- Fresh venv from `requirements.txt` installs cleanly on macOS / Python 3.9.6;
  all seven pinned versions resolve and download, no dependency conflicts.
- `python manage.py check` → "System check identified no issues".
- `python manage.py migrate` on a fresh empty SQLite DB applies all app
  migrations including `resources.0001_initial`; second run is a clean no-op
  (idempotent).
- `makemigrations --check --dry-run` → "No changes detected".
- `GET /` → 200, styled placeholder landing page, no traceback; extends
  `base.html`, which correctly uses `{% static %}`.
- `GET /admin/` → 302 → login; `GET /admin/login/` → 200; `GET /nonexistent` →
  404.
- `GET /static/css/site.css` → 200, `content-type: text/css` (WhiteNoise).
- `collectstatic --no-input` with `DEBUG=False` → 126 files copied, 378
  post-processed by `CompressedManifestStaticFilesStorage`, no errors.
- `gunicorn campus_compass.wsgi:application` — WSGI callable imports without
  error.
- `check --deploy` with a proper `SECRET_KEY` and `DEBUG=False`: only W004
  (HSTS) remains — `SECURE_SSL_REDIRECT`, `SECURE_PROXY_SSL_HEADER`,
  `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` all set correctly and gated on
  `not DEBUG`.
- Adversarial config handling, all correct and loud:
  - missing `SECRET_KEY` → `ImproperlyConfigured` at settings import, message
    points to `.env.example` / `docs/setup.md`.
  - `DEBUG=False` + missing `DATABASE_URL` → `ImproperlyConfigured` about the
    database (no silent SQLite downgrade).
  - `DATABASE_URL=""` (empty) → treated as unset (same loud failure under
    `DEBUG=False`).
  - `DATABASE_URL="not-a-url"` → `dj_database_url.UnknownSchemeError` (loud).
  - `DEBUG` unset → `False`; `DEBUG=maybe` → `False` (safe default).
- Model contract (SQLite): M2M both directions, `Category.name` uniqueness
  enforced, lat/long range validators enforced via `full_clean`, `floor` free
  text, `photo` is `ImageField`, Pillow importable, blank category allowed.
- Secret hygiene: `.env` is git-ignored (`.gitignore:23`), never committed, and
  absent from full git history (`git log --all --full-history -- .env` → empty).
  `.env.example` contains only a labelled throwaway dev key. `git status` clean;
  the coder's work is committed on branch `group-a/phase1`.
- `.gitignore` correctly ignores `.env`, `.env.local`, `db.sqlite3`,
  `staticfiles/`, `media/`, `__pycache__/`, `.venv/`, `.pytest_cache/`.

---

## Environment notes

- **OS:** macOS (Darwin 25.6.0), Apple Silicon.
- **Python:** 3.9.6 (system), matching the coder's env and the `docs/setup.md`
  "3.9+" floor. Render targets 3.12.6 (`render.yaml`) — not exercised here.
- **Test venv:** fresh `/tmp/cc-fresh-venv`, `pip install -r requirements.txt`
  from scratch (not the repo's pre-existing `.venv`).
- **Fresh-clone simulation:** `rsync` of the working tree (coder's committed
  Phase 1 work) into `/tmp/cc-clone`, excluding `.git`, `.venv`, `.env`,
  `staticfiles/`, `media/`, `db.sqlite3`.
- **Database:** SQLite fallback only. Local PostgreSQL 18 is installed and
  accepting connections on `localhost:5432` but no usable credentials were
  available — Postgres path **not** verified.
- **Render:** no account access — deploy artifacts inspected statically only.
