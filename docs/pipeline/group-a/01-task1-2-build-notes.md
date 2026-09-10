# Group A — Phase 1, Round 1 — Build notes: Tasks 1 & 2

- **Group:** A (Backend & Core Logic)
- **Phase / Round:** 1 / 1
- **Tasks covered:** Phase 1 Task 1 (Django project + Postgres + Render deploy
  pipeline) and Phase 1 Task 2 (`Resource` and `Category` models).
- **Tasks NOT covered here:** Phase 1 Tasks 3, 4, 5 (Club models, auth/test
  users, admin customization) — a later invocation.

---

## 1. What was built

### Task 1 — Django project + Postgres config + Render deploy pipeline

- Fresh Django 4.2 LTS project `campus_compass` at the repo root (single
  deployment, server-rendered templates, no npm/build step).
- Environment-driven settings: `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`,
  `CSRF_TRUSTED_ORIGINS`, `DATABASE_URL` all read from the environment.
  `python-dotenv` loads a local `.env`; Render injects the vars directly.
- Database via `dj-database-url` parsing `DATABASE_URL`. PostgreSQL is the
  target (per plan §2). Documented SQLite fallback for a zero-config local
  start / CI, active only when `DEBUG=True` and `DATABASE_URL` is unset; when
  `DEBUG=False` a missing `DATABASE_URL` raises `ImproperlyConfigured` (loud
  failure in deploys, no silent downgrade).
- WhiteNoise middleware + `CompressedManifestStaticFilesStorage` so the one
  Render service serves its own static files. `STATIC_ROOT=staticfiles/`,
  project-level `static/` dir on `STATICFILES_DIRS`.
- Production hardening applied only when `DEBUG=False`: `SECURE_SSL_REDIRECT`,
  `SECURE_PROXY_SSL_HEADER`, secure session/CSRF cookies.
- Placeholder landing page at `/` — `TemplateView` rendering
  `templates/landing.html` (extends `templates/base.html`), styled via
  `static/css/site.css` (UNCC green/gold, "Campus Compass — coming soon"
  message). Does not look like an error page.
- Django admin wired at `/admin/` (no model registrations yet — that is Task 5).
- Render deploy artifacts: `requirements.txt`, `build.sh`, `render.yaml`,
  `Procfile`, plus `docs/setup.md` with step-by-step deploy instructions.
- `README.md` gained a "Local Development" section linking `docs/setup.md`.
- `.env.example` added. `.gitignore` already covered `.env`, `__pycache__`,
  `db.sqlite3`, `staticfiles/`, `media/`, `.venv/` — verified with
  `git check-ignore`, no changes needed.

### Task 2 — `Resource` and `Category` models

- New app `resources` (added to `INSTALLED_APPS`).
- `Category`: single field `name = CharField(max_length=100, unique=True)`,
  `__str__`, `Meta.ordering=["name"]`, `verbose_name_plural="categories"`.
  No slug/icon field — kept minimal per instructions (see Decisions).
  (Round 2: also a case-insensitive uniqueness constraint — see the Round 2
  section.)
- `Resource`:
  - `name` — `CharField(max_length=200)`
  - `categories` — **`ManyToManyField(Category, related_name="resources",
    blank=True)`**. Many-to-many in the very first migration
    (`resources/migrations/0001_initial.py`, operation confirmed). (Round 2:
    renamed from `category` to `categories` — see the Round 2 section.)
  - `latitude` / `longitude` — `DecimalField(max_digits=9, decimal_places=6)`
    with range validators (±90 / ±180).
  - `floor` — `CharField(max_length=10, blank=True)` (free-form: "G", "M",
    "2", "LL").
  - `hours` — `TextField(blank=True)`
  - `description` — `TextField(blank=True)`
  - `photo` — `ImageField(upload_to="resource_photos/", blank=True)` (needs
    Pillow).
  - `__str__`, `Meta.ordering=["name"]`.
- Not registered in Django admin (deferred to Task 5).

---

## 2. Files touched

### Created

| File | Purpose |
|---|---|
| `manage.py` | Django management entrypoint (generated). |
| `campus_compass/__init__.py` | Project package (generated). |
| `campus_compass/settings.py` | Env-driven settings: secret/debug/hosts/DB from env, WhiteNoise, media, prod hardening. Hand-written over the generated stub. |
| `campus_compass/urls.py` | Routes: `/admin/`, `/` landing page, media in DEBUG. |
| `campus_compass/wsgi.py` / `asgi.py` | Server entrypoints (generated). |
| `resources/__init__.py`, `apps.py`, `admin.py`, `views.py`, `tests.py` | App scaffold (generated; `admin.py`/`views.py`/`tests.py` left empty for later tasks). |
| `resources/models.py` | `Category` and `Resource` models. |
| `resources/migrations/0001_initial.py` | Initial migration — Category, Resource, Resource.categories M2M (+ Round 2: `category_name_ci_unique` constraint). |
| `templates/base.html` | Base HTML skeleton. |
| `templates/landing.html` | Placeholder landing page content. |
| `static/css/site.css` | Landing page styling. |
| `requirements.txt` | Pinned runtime dependencies. |
| `.env.example` | Template for local `.env`. |
| `.env` | Local dev env file (git-ignored). Created so commands run on this machine; NOT committed. |
| `build.sh` | Render build command: install, collectstatic, migrate. |
| `render.yaml` | Render blueprint: 1 free web service + 1 free Postgres. |
| `Procfile` | `web:` gunicorn start, `release:` migrate. |
| `docs/setup.md` | Full local setup + Render deploy guide. |
| `docs/pipeline/group-a/01-task1-2-build-notes.md` | This file. |

### Modified

| File | Change |
|---|---|
| `README.md` | Added "Local Development" section linking `docs/setup.md`. |
| `docs/pipeline/group-a/README.md` | Files section now links these build notes. |

---

## 3. Dependencies added (all new — flagged here)

| Package | Version | Why |
|---|---|---|
| `Django` | 4.2.30 | Web framework / ORM / admin / auth. 4.2 LTS chosen over 5.x because 5.x needs Python 3.10+ and this machine runs 3.9.6; 4.2 runs on both 3.9 and Render's 3.12. |
| `dj-database-url` | 3.0.1 | Named in the plan. Parses `DATABASE_URL` into `DATABASES`. |
| `psycopg2-binary` | 2.9.12 | PostgreSQL driver. Plan allowed `psycopg[binary]` or `psycopg2-binary`; picked `psycopg2-binary` as the simplest well-trodden option for Django 4.2. |
| `gunicorn` | 23.0.0 | Named in the plan. WSGI server for Render. |
| `whitenoise` | 6.11.0 | Named in the plan. Serves static files from the app process (single deployment). |
| `python-dotenv` | 1.2.1 | Plan said "python-dotenv or similar". Loads `.env` locally. |
| `Pillow` | 11.3.0 | Required by `Resource.photo` (`ImageField`). Called out in the Task 2 spec. |

Transitive (installed automatically, not pinned by us): `asgiref`, `sqlparse`,
`typing_extensions`, `packaging`.

---

## 4. Decisions made

- **Django 4.2 LTS, not 5.x** — local Python is 3.9.6; Django 5 requires 3.10+.
  4.2 is an LTS and runs on Render's Python 3.12 too. `render.yaml` pins
  `PYTHON_VERSION=3.12.6`.
- **`DecimalField` for lat/long, not `FloatField`** — exact stored values (no
  binary-float drift), predictable comparison/ordering for the Phase 3 "Near
  Me" distance sort. `max_digits=9, decimal_places=6` ≈ 0.11 m precision,
  ample for campus navigation. Range validators (±90 / ±180) reject obviously
  bad coordinates cheaply.
- **`categories` is `blank=True`** — lets partially-entered resources and staged
  seed data save without a category. Note this only affects form/admin
  validation; programmatic `.add()` on an M2M is unaffected regardless. Phase 3
  ranking should treat an uncategorised resource as the "other" tier.
- **`floor` is `CharField(blank=True)`, default empty string** (no
  `null=True`) — Django convention for text fields; campus floors are not all
  numeric ("G", "M", "LL").
- **`Category` kept to `name` only** — no slug, no icon. Task instruction said
  minimal. Phase 2 (Group B) owns per-category map icons and can add an `icon`
  field then; that is an additive migration and safe. See cross-group flags.
- **Admin registrations deferred** — `resources/admin.py` left empty. Task 5
  owns admin customization including the click-to-place-pin lat/long widget;
  registering models now then reworking them in Task 5 is churn.
- **Local DB approach** — this build agent has no credentials for the local
  PostgreSQL 18 instance on this machine (it requires a password that was not
  provided). So local verification ran against the documented **SQLite
  fallback**. The project is fully configured for Postgres via `DATABASE_URL`
  and `docs/setup.md` documents the local Postgres role/database creation.
  `dj-database-url` parses a `postgres://` URL identically; nothing in the code
  is SQLite-specific.
- **SQLite fallback is `DEBUG`-gated** — allowed only when `DEBUG=True`. With
  `DEBUG=False` (any deploy) a missing `DATABASE_URL` raises
  `ImproperlyConfigured`. This satisfies "fail loudly in dev, degrade
  gracefully in prod — never the reverse": prod never silently downgrades.
- **`SECRET_KEY` has no default** — a shared fallback key is a security
  footgun. Startup raises `ImproperlyConfigured` with a pointer to
  `.env.example` if it is missing.
- **`TIME_ZONE = "America/New_York"`** — UNC Charlotte is in the Eastern time
  zone; `USE_TZ=True` retained.

---

## 5. Exact commands run and real output

Environment: macOS, Python 3.9.6 in `.venv`, `.env` present with
`SECRET_KEY` + `DEBUG=True`, `DATABASE_URL` unset (SQLite fallback).

### `python manage.py check`
```
System check identified no issues (0 silenced).
```

### `python manage.py makemigrations`
```
Migrations for 'resources':
  resources/migrations/0001_initial.py
    - Create model Category
    - Create model Resource
```

### `python manage.py makemigrations --check --dry-run` (after the above)
```
No changes detected
```

### `python manage.py migrate` (against a fresh empty database)
```
Operations to perform:
  Apply all migrations: admin, auth, contenttypes, resources, sessions
Running migrations:
  Applying contenttypes.0001_initial... OK
  Applying auth.0001_initial... OK
  Applying admin.0001_initial... OK
  Applying admin.0002_logentry_remove_auto_add... OK
  Applying admin.0003_logentry_add_action_flag_choices... OK
  Applying contenttypes.0002_remove_content_type_name... OK
  Applying auth.0002_alter_permission_name_max_length... OK
  Applying auth.0003_alter_user_email_max_length... OK
  Applying auth.0004_alter_user_username_opts... OK
  Applying auth.0005_alter_user_last_login_null... OK
  Applying auth.0006_require_contenttypes_0002... OK
  Applying auth.0007_alter_validators_add_error_messages... OK
  Applying auth.0008_alter_user_username_max_length... OK
  Applying auth.0009_alter_user_last_name_max_length... OK
  Applying auth.0010_alter_group_name_max_length... OK
  Applying auth.0011_update_proxy_permissions... OK
  Applying auth.0012_alter_user_first_name_max_length... OK
  Applying resources.0001_initial... OK
  Applying sessions.0001_initial... OK
```

### HTTP smoke test (`runserver` on 127.0.0.1:8799, `curl`)
```
GET /                    -> 200  (body contains "Campus Compass — coming soon")
GET /admin/              -> 302  -> /admin/login/?next=/admin/
GET /static/css/site.css -> 200
```

### `python manage.py collectstatic --no-input`
```
126 static files copied to '.../staticfiles', 378 post-processed.
```
(the `staticfiles/` dir was deleted afterward — it is a git-ignored build
artifact.)

### `python manage.py check --deploy` (DEBUG=False, dummy ALLOWED_HOSTS)
```
WARNINGS:
?: (security.W004) You have not set a value for the SECURE_HSTS_SECONDS setting...
?: (security.W009) Your SECRET_KEY has less than 50 characters... prefixed with 'django-insecure-'...
System check identified 2 issues (0 silenced).
```
Both are expected: W009 is the throwaway dev `SECRET_KEY` from `.env` (Render
generates a real 50-char value); W004 (HSTS) is deliberately left unset — see
Known gaps.

### Model behaviour check (`manage.py shell`)
Created two `Category` rows, one `Resource`, `resource.categories.add(c1, c2)`
(field was named `category` in Round 1; renamed in Round 2 — see below):
```
categories for resource: ['Charging', 'Quiet Study']
resources in Quiet Study: ['Atkins Library 3rd Floor']
field type: ManyToManyField
```

---

## 6. NOT done / pending a human

> **Round 2 update (2026-09-10):** the real-PostgreSQL item below is now
> **CLOSED** — see "Round 2 — §5 (B)" and the "Round 2 — §6 verification
> status" table. `Procfile` was deleted in Round 2 (BUG-A3). Only the Render
> deployment remains outstanding.

- **Actual Render deployment.** No Render account access from here. All
  artifacts (`render.yaml`, `build.sh`, `docs/setup.md` deploy section) are in
  place. A team member with Render access must:
  push to GitHub, create the Blueprint, set `ALLOWED_HOSTS` +
  `CSRF_TRUSTED_ORIGINS` to the assigned hostname after first deploy, redeploy.
- **Phase 1 acceptance criterion "the deployed Render URL loads a page without
  error" — UNVERIFIED.** Blocked on the deployment above. The page renders
  correctly locally.
- **`migrate` against real PostgreSQL — CLOSED in Round 2.** Originally not run
  (no local Postgres credentials); the owner provisioned a local DB and granted
  schema privileges, and `migrate` + the model probe now pass against real
  Postgres. Transcript in §5 (B).

---

## 7. Notes for the tester

Verify:

1. **Fresh-clone setup** — follow `README.md` "Local Development" /
   `docs/setup.md`. `python manage.py migrate` must run cleanly. Try both:
   with `DATABASE_URL` pointed at a local Postgres, and with the line removed
   (SQLite fallback).
2. **Landing page** — `runserver`, open `/`. Expect a styled "Campus Compass —
   coming soon" page, HTTP 200, no traceback.
3. **Admin reachable** — `/admin/` redirects to the login page (302). Model
   list is intentionally empty until Task 5. `createsuperuser` then log in to
   confirm the admin renders.
4. **Models** — `Resource._meta.get_field("categories")` is a `ManyToManyField`
   (field renamed from `category` in Round 2). A `Resource` can be linked to
   multiple `Category` rows. `Category.name` is unique, case-insensitively
   (Round 2) — `create(name="Food")` then `create(name="food")` raises
   `IntegrityError`.
5. **`makemigrations --check --dry-run`** reports "No changes detected" (models
   and migration are in sync).
6. **Missing `SECRET_KEY`** — unset it and confirm startup raises a clear
   `ImproperlyConfigured` (not a random 500 later).
7. **`DEBUG=False` + no `DATABASE_URL`** — confirm `manage.py check` raises
   `ImproperlyConfigured` about `DATABASE_URL` (no silent SQLite in "prod").

Known gaps / non-issues:

- `admin.py`, `views.py`, `tests.py` in `resources/` are empty scaffold —
  later tasks fill them.
- No automated tests yet — pytest scaffold is Group E, Task 7.
- `check --deploy` W004 (HSTS) is unset on purpose (see Known gaps below).
- `media/` uploads are ephemeral on Render — documented, out of Phase 1 scope.
- `.env` exists in the working tree on the build machine; it is git-ignored
  and must never be committed.

---

## 8. Cross-group flags

- **Category icons (Group B, Phase 2 Task 2).** `Category` has only `name`
  right now. Group B needs "a distinct icon per category". Adding an `icon`
  field (e.g. a short string naming a Leaflet marker / an icon upload) is an
  additive migration and safe to do in Phase 2 — but Group B should be aware
  they own that field, it is not there yet.
- **Seed script (Group C, Phase 2 Task 1).** `Resource.categories` is
  `blank=True` and M2M — the seed script must create the `Resource`, then
  `resource.categories.set([...])` / `.add(...)`. Categories are keyed by
  `name`, which is unique case-insensitively (Round 2) — pick one canonical
  spelling/casing per category in the seed data or the second variant will hit
  an `IntegrityError`. Coordinates are `DecimalField` — pass strings or
  `Decimal`, not bare floats, to avoid precision warnings.
- **Near Me ranking (Group A, Phase 3 Task 1) — future me.** A resource can be
  in multiple categories and can be in none. Tier assignment (rest/shelter,
  food, other) must handle a resource matching more than one tier (take the
  highest-priority tier) and a resource matching none (→ "other").
- **Auth / test users (Group A, Task 4) and admin (Task 5)** are the immediate
  next Group A tasks and depend on this project skeleton; nothing blocks them.
- **Group E (Tasks 6–7)** can now proceed — the Django project + `render.yaml`
  they need for CI/deploy exist. `requirements.txt` currently has runtime deps
  only; Group E will add dev deps (black, ruff, pre-commit, pytest,
  pytest-django) — recommend a separate `requirements-dev.txt` so the Render
  build stays lean.

---

## 9. Deviations / assumptions

- **Assumption:** used the documented SQLite fallback for local verification
  because local Postgres credentials were unavailable to the agent. Flagged
  above; not a code deviation, the plan explicitly permits a documented
  fallback.
- **No new dependency outside the plan's list.** Every package is either named
  in the plan (§1 task 1 list / §2) or explicitly required by a Task 2 field
  (Pillow for `ImageField`).
- **Added files not spelled out in the plan but implied by "everything needed
  for a Render deploy":** `render.yaml`, `Procfile`, `build.sh`,
  `docs/setup.md`. No schema/API/contract changes.

---

## 10. Known gaps (deliberately left for later)

- `SECURE_HSTS_SECONDS` unset (`check --deploy` W004). HSTS on a shared
  `*.onrender.com` domain with `includeSubDomains` can have irreversible
  effects; deferring until the project has its own domain or an explicit
  decision. Not a Phase 1 acceptance criterion.
- **Backlog (BUG-A4 follow-up):** once Campus Compass has its own dedicated
  domain, set `SECURE_HSTS_SECONDS` (start small, e.g. 3600, then raise),
  `SECURE_HSTS_INCLUDE_SUBDOMAINS`, and `SECURE_HSTS_PRELOAD` in the
  `not DEBUG` block of `settings.py`, and re-run `check --deploy` to confirm
  W004 clears. No `BACKLOG.md` exists in the repo, so this line is the tracked
  record.
- No persistent storage for `Resource.photo` on Render (ephemeral disk).
  Documented in `docs/setup.md`; revisit if photo uploads become important.
- No CI, no linter config, no tests — Group E, Phase 1 Tasks 6–7.
- Admin model registration + click-to-place-pin widget — Group A, Task 5.

---

# Round 2 — fix round

Round 2 addresses the owner-approved fix list from the tester's bug report and
the manager review (`01-task1-2-bug-report.md`, `01-task1-2-manager-review.md`).
Nothing was committed — all changes left in the working tree on branch
`group-a/phase1` for review.

## Changes made

### MGR-1 — rename `Resource.category` → `Resource.categories`
- `resources/models.py`: M2M field renamed to `categories`; `related_name`
  ("resources") and `blank=True` unchanged. Module and `Resource` docstrings
  updated to say `Resource.categories`.
- `resources/migrations/0001_initial.py`: **amended in place** — deleted and
  regenerated so it is still a single clean initial migration. The M2M
  operation now reads `('categories', models.ManyToManyField(blank=True,
  related_name='resources', to='resources.category'))`. No `0002_rename`
  stacked. `makemigrations --check --dry-run` → "No changes detected".
- `docs/pipeline/group-a/01-task1-2-build-notes.md`: every `resource.category`
  code reference in the Round 1 write-up (fields list, files table, decisions,
  model-probe transcript, "Notes for the tester" #4, cross-group flags for
  Group C and Group A) updated to `categories`.
- `docs/pipeline/shared/01-plan.md`: Phase 1 Task 2 wording changed from
  "category — many-to-many" to "categories — many-to-many". Single-word edit,
  nothing else in the plan touched.

### BUG-A5 — case-insensitive uniqueness on `Category.name`
- `resources/models.py`: added
  `models.UniqueConstraint(Lower("name"), name="category_name_ci_unique")` to
  `Category.Meta.constraints` (`from django.db.models.functions import Lower`).
- **Decision: kept `unique=True` on the field as well.** It does not conflict
  with the functional constraint (the CI constraint is strictly stronger); it
  is a cheap exact-match index and gives a clearer/faster error for the common
  exact-duplicate case. Both indexes are created by the migration.
- Folded into `0001_initial.py` in place (regenerated with the rename above) as
  a trailing `migrations.AddConstraint`. `makemigrations --check --dry-run`
  clean.
- Verified in `manage.py shell` (SQLite): `Category.objects.create(name="Food")`
  then `Category.objects.create(name="food")` → `IntegrityError` (`UNIQUE
  constraint failed: index 'category_name_ci_unique'`); exact duplicate `"Food"`
  also → `IntegrityError`.

### BUG-A1 (blocker) — fresh-clone `migrate` per the README
- `.env.example`: `DATABASE_URL=postgres://...` line commented out (left
  visible as `# DATABASE_URL=postgres://campus_compass:campus_compass@localhost:5432/campus_compass`).
- `README.md`: quick start `cp .env.example .env` comment now reads "then edit
  .env: set SECRET_KEY, and DEBUG=True for local dev"; added a sentence right
  after the code block: leaving `DATABASE_URL` commented gives a zero-config
  SQLite start, and for local Postgres see `docs/setup.md`.
- `docs/setup.md`: step 3 comments and the "SQLite fallback" section updated to
  match (DATABASE_URL commented by default, set `DEBUG=True`).
- **Verified** by the verbatim fresh-clone run below (§5, Round 2).

### BUG-A6 — `.env.example` ships `DEBUG=False`
- `.env.example`: `DEBUG=True` → `DEBUG=False` with comment "set to True for
  local development. Left False here so a hand-copied .env.example on a server
  never silently enables debug pages." Combined with the commented
  `DATABASE_URL`, a hand-copied `.env.example` on a server now fails loudly
  (`ImproperlyConfigured` for missing `DATABASE_URL`) instead of serving debug
  pages.

### BUG-A3 — drop the Heroku-ism
- `Procfile` **deleted** (`render.yaml` supplies `startCommand`).
- `build.sh`: added comment above the `migrate` line — "# Render free tier has
  no preDeployCommand; migrations run here in the build step".
- `docs/setup.md`: `Procfile` bullet removed from "Deploying to Render";
  `render.yaml` bullet now notes it is the source of truth for build/start
  commands, and the `build.sh` bullet explains why `migrate` runs at build
  time.

### BUG-A4 — tracked follow-up only (no code change)
- Added a backlog line under "Known gaps" (§10 above): set
  `SECURE_HSTS_SECONDS` / `_INCLUDE_SUBDOMAINS` / `_PRELOAD` once the project
  has its own domain. No `BACKLOG.md` in the repo, so that line is the tracked
  record (not creating one per the fix instructions).

### MGR-2 — `ImproperlyConfigured` on missing `ALLOWED_HOSTS` when `DEBUG=False`
- **Done.** `campus_compass/settings.py`: when `ALLOWED_HOSTS` is unset, settings
  now (a) use Render's `RENDER_EXTERNAL_HOSTNAME` if present — so the first
  Blueprint deploy comes up without manual host config; (b) fall back to
  `localhost,127.0.0.1` when `DEBUG=True`; (c) otherwise
  `raise ImproperlyConfigured`, matching the existing `SECRET_KEY` /
  `DATABASE_URL` guards.
- `docs/setup.md`: env-var table row for `ALLOWED_HOSTS` updated; Render deploy
  steps 3–4 note the `RENDER_EXTERNAL_HOSTNAME` fallback.
- `render.yaml` still lists `ALLOWED_HOSTS` as `sync: false` (set it explicitly
  for a stable value / custom domain) — no change needed there.
- Behaviour note: on a misconfigured deploy, `manage.py check` exits non-zero
  but wraps the error in Django's early settings-exception handling
  (`AppRegistryNotReady` shows in that specific traceback). `django.setup()`,
  `runserver`, and `gunicorn` all surface the clean
  `ImproperlyConfigured: ALLOWED_HOSTS is not set...` message. Same pre-existing
  quirk as the other two guards.

## Round 2 — §5 verification (real transcripts)

Environment: macOS, Python 3.9.6. Two runs below: (A) the **verbatim README
fresh-clone path** on SQLite — this is the one the acceptance criterion is
about, and it is now exercised literally (Round 1's §5 "against a fresh empty
database" heading was misleading — that run used a hand-made `.env` with the
`DATABASE_URL` line deleted, not `cp .env.example .env`); (B) the local-Postgres
path, which is **still blocked** — see the TODO at the end.

### (A) Verbatim README fresh-clone — SQLite — PASS

Tree copied with `rsync -a --exclude .git --exclude .venv --exclude .env
--exclude '*.sqlite3' --exclude staticfiles --exclude media` into
`/tmp/cc-freshclone-r2`, then the README "Local Development" steps run literally:

```
$ python3 -m venv .venv
$ ./.venv/bin/pip install -r requirements.txt          # exit 0
$ cp .env.example .env
$ # edit .env: SECRET_KEY=local-dev-key-set-per-readme-step ; DEBUG=True
$ ./.venv/bin/python manage.py migrate
Operations to perform:
  Apply all migrations: admin, auth, contenttypes, resources, sessions
Running migrations:
  Applying contenttypes.0001_initial... OK
  ... (auth/admin/contenttypes migrations) ...
  Applying resources.0001_initial... OK
  Applying sessions.0001_initial... OK
migrate exit: 0
```

`runserver` + curl:

```
GET /                    -> 200   (body contains "Campus Compass — coming soon")
GET /admin/              -> 302 -> /admin/login/?next=/admin/
```

Server log:
```
[10/Sep/2026 03:45:28] "GET / HTTP/1.1" 200 522
[10/Sep/2026 03:45:28] "GET /admin/ HTTP/1.1" 302 0
```

Model probe (same fresh clone, `manage.py shell`, SQLite):
```
OK  IntegrityError on create(name='food') after 'Food': UNIQUE constraint failed: index 'category_name_ci_unique'
OK  IntegrityError on exact duplicate 'Food'
OK  Resource.categories field type: ManyToManyField
OK  r.categories.all(): ['Food', 'Quiet Study']
OK  c_food.resources.all(): ['Atkins Library']
OK  ValidationError on latitude=91
```

### Main-repo checks (SQLite fallback `.env`, DEBUG=True)

```
$ python manage.py check
System check identified no issues (0 silenced).

$ python manage.py makemigrations --check --dry-run
No changes detected

$ python manage.py migrate            # fresh db
... Applying resources.0001_initial... OK
... Applying sessions.0001_initial... OK
```

### `check --deploy` (real 50-char SECRET_KEY, DEBUG=False, ALLOWED_HOSTS + CSRF set)

```
$ SECRET_KEY="<50 chars>" DEBUG=False ALLOWED_HOSTS=campus-compass.onrender.com \
  CSRF_TRUSTED_ORIGINS=https://campus-compass.onrender.com \
  DATABASE_URL="sqlite:///.../deploycheck.sqlite3" python manage.py check --deploy
System check identified some issues:
WARNINGS:
?: (security.W004) You have not set a value for the SECURE_HSTS_SECONDS setting...
System check identified 1 issue (0 silenced).
```

W009 (weak/insecure SECRET_KEY) is **gone** with a real key. W004 (HSTS) is the
one documented, backlogged deferral (BUG-A4).

### MGR-2 guard checks

```
# DEBUG=False, ALLOWED_HOSTS unset, no RENDER var:
$ python -c "import django; django.setup()"
django.core.exceptions.ImproperlyConfigured: ALLOWED_HOSTS is not set. A deployed
environment must list its hostname(s), e.g. ALLOWED_HOSTS=campus-compass.onrender.com ...
$ python manage.py check ; echo $?      # -> 1  (fails loudly)

# DEBUG=False, ALLOWED_HOSTS unset, RENDER_EXTERNAL_HOSTNAME=campus-compass.onrender.com:
ALLOWED_HOSTS = ['campus-compass.onrender.com']          # picked up automatically

# DEBUG=True, ALLOWED_HOSTS unset:
ALLOWED_HOSTS = ['localhost', '127.0.0.1']               # dev default unchanged
```

### (B) Local-Postgres path — PASS (Round 2 follow-up, 2026-09-10)

The owner ran `GRANT ALL ON SCHEMA public TO campus_compass_user;` on the local
PostgreSQL 18 instance (the between-rounds `campus_compass` DB is owned by
`postgres`, and Postgres 15+ grants non-owners only `USAGE` on schema `public`,
which is why Round 2's first attempt hit `InsufficientPrivilege`). With the
grant in place, `migrate` and the full model probe were re-run against real
Postgres. Password redacted as `***` below.

Note: `docs/setup.md` documents creating the DB with `OWNER campus_compass`,
which sidesteps this grant entirely — a dev following setup.md verbatim would
not have hit the privilege wall. The machine-local `campus_compass_user` role
was a between-rounds artifact; the grant reconciled it.

```
$ DATABASE_URL="postgres://campus_compass_user:***@localhost:5432/campus_compass" \
  SECRET_KEY=<50-char> DEBUG=False ALLOWED_HOSTS=localhost python manage.py migrate
Operations to perform:
  Apply all migrations: admin, auth, contenttypes, resources, sessions
Running migrations:
  Applying contenttypes.0001_initial... OK
  Applying auth.0001_initial... OK
  Applying admin.0001_initial... OK
  Applying admin.0002_logentry_remove_auto_add... OK
  Applying admin.0003_logentry_add_action_flag_choices... OK
  Applying contenttypes.0002_remove_content_type_name... OK
  Applying auth.0002_alter_permission_name_max_length... OK
  Applying auth.0003_alter_user_email_max_length... OK
  Applying auth.0004_alter_user_username_opts... OK
  Applying auth.0005_alter_user_last_login_null... OK
  Applying auth.0006_require_contenttypes_0002... OK
  Applying auth.0007_alter_validators_add_error_messages... OK
  Applying auth.0008_alter_user_username_max_length... OK
  Applying auth.0009_alter_user_last_name_max_length... OK
  Applying auth.0010_alter_group_name_max_length... OK
  Applying auth.0011_update_proxy_permissions... OK
  Applying auth.0012_alter_user_first_name_max_length... OK
  Applying resources.0001_initial... OK
  Applying sessions.0001_initial... OK

$ python manage.py migrate          # second run — idempotent
Running migrations:
  No migrations to apply.

$ python manage.py showmigrations resources
resources
 [X] 0001_initial

$ python manage.py makemigrations --check --dry-run   # against the Postgres backend
No changes detected
```

Model probe against Postgres (`tmp/probe.py` — creates rows, asserts, deletes
them):

```
DB engine: django.db.backends.postgresql
DB name  : campus_compass

Resource.categories field class: ManyToManyField
forward  r.categories -> ['Charging', 'Quiet Study']
reverse  c1.resources -> ['Atkins Library 3rd Floor']
bare resource (no categories) full_clean: OK
exact duplicate  -> IntegrityError: duplicate key value violates unique constraint "resources_category_name_key"
ci duplicate     -> IntegrityError: duplicate key value violates unique constraint "category_name_ci_unique"
lat=91    -> ValidationError on ['latitude']
lat=-91   -> ValidationError on ['latitude']
lon=181   -> ValidationError on ['longitude']
lon=-181  -> ValidationError on ['longitude']
Resource.photo field class: ImageField
Pillow version: 11.3.0

ALL PROBE ASSERTIONS PASSED
cleanup: removed 2 resources, 2 categories
```

DB-level constraint check (`manage.py dbshell` → `\d resources_category`):

```
Indexes:
    "resources_category_pkey" PRIMARY KEY, btree (id)
    "category_name_ci_unique" UNIQUE, btree (lower(name::text))
    "resources_category_name_4e4fbce6_like" btree (name varchar_pattern_ops)
    "resources_category_name_key" UNIQUE CONSTRAINT, btree (name)
Referenced by:
    TABLE "resources_resource_categories" CONSTRAINT ... FOREIGN KEY (category_id)
      REFERENCES resources_category(id) DEFERRABLE INITIALLY DEFERRED
```

Both the case-insensitive functional index (`lower(name)`) and the exact-match
`UNIQUE CONSTRAINT` are present on the real backend, and the M2M through-table
`resources_resource_categories` is wired. **Real-Postgres verification: closed.**

## Round 2 — §6 verification status

| Path | Status |
|---|---|
| Verbatim README quick start (SQLite) — venv, install, `cp .env.example .env`, set SECRET_KEY + DEBUG=True, `migrate`, `runserver`, curl `/` | **PASS** — transcript above |
| `manage.py check` / `check --deploy` / `makemigrations --check --dry-run` | **PASS** — only W004 (backlogged) on `--deploy` |
| Model probe: CI `Category.name` uniqueness, `Resource.categories` M2M both directions, lat/long validators | **PASS** on SQLite **and real PostgreSQL** |
| `migrate` + model probe against **real local PostgreSQL** | **PASS** (2026-09-10, after owner's `GRANT ALL ON SCHEMA public`) — transcript in (B) above |
| Render Blueprint deploy + "deployed URL loads" criterion | **TODO — human with a Render account** (unchanged from Round 1) |

## Round 2 — fixes applied checklist

| Item | Status | Note |
|---|---|---|
| MGR-1 rename `category`→`categories` (model, in-place migration, docstrings, build notes, plan wording) | **Done** | single clean `0001_initial`, dry-run clean |
| BUG-A5 CI uniqueness on `Category.name` (in-place migration) | **Done** | `unique=True` kept as well (documented above); shell-verified |
| BUG-A1 fresh-clone `migrate` per README | **Done** | `.env.example` DATABASE_URL commented; README sentence added; verbatim run passes |
| BUG-A6 `.env.example` → `DEBUG=False` | **Done** | with "set to True for local development" comment |
| BUG-A3 delete `Procfile`; `build.sh` comment; `docs/setup.md` | **Done** | |
| BUG-A2 re-run verbatim README path, fix misleading §5 heading | **Done** | SQLite path exercised literally; Postgres path left as explicit TODO, not faked |
| BUG-A4 HSTS backlog line | **Done** | in "Known gaps"; no `BACKLOG.md` created |
| MGR-2 `ImproperlyConfigured` on missing `ALLOWED_HOSTS` when `DEBUG=False` | **Done** | plus `RENDER_EXTERNAL_HOSTNAME` fallback so first deploy still works |
| Manager §6 nit — `DATABASE_URL` guard message mentions the SQLite path | **Done** (2026-09-10) | message now ends "For a local SQLite start, set DEBUG=True instead."; verified it fires with the new wording and `check` still passes on SQLite |
| Real Postgres `migrate` verification | **Done** (2026-09-10) | owner ran `GRANT ALL ON SCHEMA public TO campus_compass_user`; `migrate` + idempotent re-run + model probe + `\d` constraint check all pass — transcript in §5 (B) |
| Render deploy | **Not done — human** | no account access |

## Round 2 — cross-group flags (updates)

- **Field name is now `categories`.** Group B (map pins / filter chips) and
  Group C (seed script) must use `resource.categories` — the plan wording was
  updated to match.
- **`Category.name` is now case-insensitively unique.** Group C's seed data
  must pick one canonical casing per category name; a second-casing duplicate
  (e.g. "Food" then "food") raises `IntegrityError` at seed time.
- No API/route/response-shape changes this round. No new dependencies (the
  `Lower` import is from Django itself).
