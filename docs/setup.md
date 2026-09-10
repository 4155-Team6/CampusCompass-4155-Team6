# Campus Compass — local setup & deployment

## Prerequisites

- Python 3.9+ (Render runs 3.12; the project also runs on 3.9)
- PostgreSQL 14+ running locally (recommended). A SQLite fallback exists for a
  zero-config quick start — see "Database options" below.

## From a fresh clone

```bash
# 1. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Create your local env file
cp .env.example .env
#    Then edit .env:
#      - SECRET_KEY: any non-empty string is fine locally
#      - DEBUG: set to True for local development
#      - DATABASE_URL: stays commented out for a zero-config SQLite start;
#        uncomment and point it at your local Postgres to use Postgres (see below)

# 4. Apply migrations
python manage.py migrate

# 5. Run the dev server
python manage.py runserver
#    Open http://127.0.0.1:8000/  -> placeholder landing page
#    Open http://127.0.0.1:8000/admin/  -> admin login
```

Create an admin account with `python manage.py createsuperuser` if you need to
log into `/admin/`.

## Database options

The database is configured entirely by the `DATABASE_URL` environment variable
(parsed by `dj-database-url`).

### Local PostgreSQL (recommended — matches production)

Create a database and matching role once:

```bash
# Using a superuser psql session:
CREATE ROLE campus_compass WITH LOGIN PASSWORD 'campus_compass';
CREATE DATABASE campus_compass OWNER campus_compass;
```

Then in `.env`:

```
DATABASE_URL=postgres://campus_compass:campus_compass@localhost:5432/campus_compass
```

### SQLite fallback (quick start only)

`.env.example` ships with `DATABASE_URL` commented out, so a bare
`cp .env.example .env` (plus `DEBUG=True`) uses a local `db.sqlite3` file. This
is only for convenience and CI smoke tests — all real work targets Postgres.
When `DEBUG=False`, a missing `DATABASE_URL` is a hard startup error (no silent
downgrade in a deployed environment).

## Environment variables

| Variable | Required | Purpose |
|---|---|---|
| `SECRET_KEY` | yes | Django secret key. No default — startup fails without it. |
| `DEBUG` | no (default `False`) | `True` enables debug pages and the SQLite fallback. |
| `ALLOWED_HOSTS` | yes in deploys | Comma-separated hostnames. Defaults to `localhost,127.0.0.1` when unset **and** `DEBUG=True`; unset with `DEBUG=False` is a hard startup error. |
| `CSRF_TRUSTED_ORIGINS` | no | Comma-separated full origins (`https://host`). Needed for the Render deploy. |
| `DATABASE_URL` | yes in deploys | PostgreSQL connection string. |

## Deploying to Render

**Status: not yet deployed — needs a team member with a Render account.**

Everything required is in the repo:

- `render.yaml` — blueprint defining one free web service + one free managed
  Postgres database. It is the source of truth for the build and start
  commands (`buildCommand: ./build.sh`, `startCommand: gunicorn
  campus_compass.wsgi:application`).
- `build.sh` — install deps, `collectstatic`, `migrate`. Migrations run in the
  build step because Render's free tier has no `preDeployCommand`.
- WhiteNoise serves static files from the app process, so no separate static
  host is needed.

Steps for the deployer:

1. Push this repo to GitHub.
2. In Render: **New > Blueprint**, point it at the repo. Render reads
   `render.yaml` and provisions the web service and database.
3. `DATABASE_URL` is wired automatically from the database. `SECRET_KEY` is
   generated. `DEBUG` is `False`. `ALLOWED_HOSTS` is left unset — settings fall
   back to Render's `RENDER_EXTERNAL_HOSTNAME`, so the first deploy comes up
   without manual host config.
4. After the first deploy, for a stable value (and once you add a custom
   domain) set `ALLOWED_HOSTS` to the assigned hostname (e.g.
   `campus-compass.onrender.com`) and `CSRF_TRUSTED_ORIGINS` to
   `https://campus-compass.onrender.com`, then trigger a redeploy.
5. Confirm the landing page loads at the Render URL. This satisfies the Phase 1
   acceptance criterion "the deployed Render URL loads a page without error",
   which cannot be verified until this deploy happens.

## Uploaded media note

`Resource.photo` uploads land in `MEDIA_ROOT` (`media/`). Render's default disk
is ephemeral, so uploaded photos do not survive a redeploy. A persistent disk
or object storage is out of scope for Phase 1.
