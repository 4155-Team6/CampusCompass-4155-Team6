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
- `Resource`:
  - `name` — `CharField(max_length=200)`
  - `category` — **`ManyToManyField(Category, related_name="resources",
    blank=True)`**. Many-to-many in the very first migration
    (`resources/migrations/0001_initial.py`, operation confirmed).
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
| `resources/migrations/0001_initial.py` | Initial migration — Category, Resource, Resource.category M2M. |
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
- **`category` is `blank=True`** — lets partially-entered resources and staged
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
Created two `Category` rows, one `Resource`, `resource.category.add(c1, c2)`:
```
categories for resource: ['Charging', 'Quiet Study']
resources in Quiet Study: ['Atkins Library 3rd Floor']
field type: ManyToManyField
```

---

## 6. NOT done / pending a human

- **Actual Render deployment.** No Render account access from here. All
  artifacts (`render.yaml`, `build.sh`, `Procfile`, `docs/setup.md` deploy
  section) are in place. A team member with Render access must:
  push to GitHub, create the Blueprint, set `ALLOWED_HOSTS` +
  `CSRF_TRUSTED_ORIGINS` to the assigned hostname after first deploy, redeploy.
- **Phase 1 acceptance criterion "the deployed Render URL loads a page without
  error" — UNVERIFIED.** Blocked on the deployment above. The page renders
  correctly locally.
- **`migrate` against real PostgreSQL — not run here.** No local Postgres
  credentials available to the agent. Verified against the SQLite fallback.
  The migration uses only standard field types (CharField, DecimalField,
  TextField, ImageField, M2M) with no backend-specific SQL, so Postgres
  behaviour is expected to match. A reviewer with local Postgres should run
  `DATABASE_URL=postgres://... python manage.py migrate` to close this.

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
4. **Models** — `Resource._meta.get_field("category")` is a `ManyToManyField`.
   A `Resource` can be linked to multiple `Category` rows. `Category.name` is
   unique (creating a duplicate raises `IntegrityError`).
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
- **Seed script (Group C, Phase 2 Task 1).** `Resource.category` is
  `blank=True` and M2M — the seed script must create the `Resource`, then
  `resource.category.set([...])` / `.add(...)`. Categories are keyed by unique
  `name`. Coordinates are `DecimalField` — pass strings or `Decimal`, not bare
  floats, to avoid precision warnings.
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
- No persistent storage for `Resource.photo` on Render (ephemeral disk).
  Documented in `docs/setup.md`; revisit if photo uploads become important.
- No CI, no linter config, no tests — Group E, Phase 1 Tasks 6–7.
- Admin model registration + click-to-place-pin widget — Group A, Task 5.
