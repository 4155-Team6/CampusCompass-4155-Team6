# Campus Compass — Build Plan

## 1. Project summary

Campus Compass is a web app (installed as a Progressive Web App) that helps
UNC Charlotte students quickly find campus resources — places to rest, food
and vending, quiet study spots, parking, charging spots, and club events — on
an interactive, icon-based map. Its standout feature is a "Near Me" ranking
engine that recommends nearby resources based on distance, category priority,
and student-reported availability, rather than just listing everything nearby.
Students can leave tips, favorite spots, and report bad info; clubs can
register (pending admin approval) and post events tied to a map location. The
team of six is building it as a single-deployment Django + PostgreSQL + Leaflet
application, hosted on Render.

## 2. Recommended tech stack

| Choice | Decision | Rationale | Rejected alternative | Reversible? |
|---|---|---|---|---|
| Language | Python | Entire team already knows it; avoids a Python-to-Java conversion-tool approach that was considered and rejected as unreliable | Java (Spring Boot) | One-way door once Phase 1 models exist |
| Backend framework | Django | Built-in admin panel covers club approval and resource editing for free; built-in auth covers test-user accounts; ORM pairs cleanly with Postgres | Flask/FastAPI (more manual setup for the same features) | One-way door |
| Database | PostgreSQL | Native Django support; PostGIS extension available for real geospatial "Near Me" queries; Render's free tier is Postgres-native | MariaDB (weaker geospatial support) | One-way door |
| Frontend | Django server-rendered templates + Leaflet.js (via CDN) | Team's JS comfort is mixed; no build tooling or npm required; Leaflet is approachable even with minimal JS | React SPA (steeper learning curve for less JS-comfortable members) | Reversible — a React layer could be added later without a full rewrite |
| Hosting | Render, single deployment (Django serves everything) | No DevOps specialist on the team; free tier; one service to manage instead of two | AWS (EC2/ECS/RDS) — too much infra overhead for a one-semester team | Reversible |
| Auth | Django built-in auth, fake/test student accounts | Avoids FERPA exposure and IT/registrar coordination delay | Real student ID verification against UNCC's database | Deferred as future stretch, not built now |
| Code quality | Black (formatter) + Ruff (linter) + pre-commit + GitHub Actions CI | Six people on personal machines need enforced, automatic consistency | Manual style guide only (unenforced, drifts) | Reversible |
| Testing | pytest + pytest-django | Less boilerplate than Django's default test runner; integrates cleanly with CI | Django's built-in `unittest`-based runner | Reversible |
| AI-assisted build process | architect/coder/tester/manager Claude Code agent pipeline, namespaced per task group in `docs/pipeline/<group>/` | Structures AI-assisted development with a documented, reviewable trail per group | Ad hoc AI use with no shared process | Reversible |

## 3. Phased breakdown

### Phase 1: Foundation & Data Models
**Deliverable:** Django project deployed to Render (even as a placeholder page),
core data models migrated, admin panel reachable, test-user auth working, and
the team's quality tooling (lint, format, CI, tests) enforced from day one.

**Tasks:**
1. `[Group A]` Initialize the Django project, connect it to a Postgres database
   on Render, and confirm the deploy pipeline works end to end with a
   placeholder page.
2. `[Group A]` Define the `Resource` model (name, categories — many-to-many, not
   a single field — latitude/longitude, floor as a plain text/number
   attribute, hours, description, photo) and the `Category` model.
3. `[Group A]` Define `Club`, `ClubRole` (title, fixed permission flags:
   `can_post_events`, `can_edit_club_info`, `can_manage_members`,
   `can_approve_members`), and `ClubMembership` models. On club approval
   (Phase 5), a non-deletable "President" `ClubRole` with all permissions is
   auto-created for the submitter — model that constraint now even though it's
   used later.
4. `[Group A]` Set up auth using Django's built-in system; seed clearly-labeled
   fake test-student accounts (e.g. username `test-0001`, name "Jordan
   Testuser") — never real student data.
5. `[Group A]` Customize the Django admin: register all models, and for
   `Resource`, add click-to-place-pin lat/long entry instead of manual
   coordinate typing.
6. `[Group E]` Set up pre-commit hooks (Black, Ruff) and a GitHub Action that
   re-runs them on every PR.
7. `[Group E]` Set up the pytest + pytest-django scaffold and one smoke test to
   prove CI is wired correctly.

**Acceptance criteria:**
- The deployed Render URL loads a page without error.
- `python manage.py migrate` runs cleanly from a fresh clone, following only
  the README's documented steps.
- `/admin/` is reachable and lists `Resource`, `Category`, `Club`, and
  `ClubRole` entries.
- A seeded test user can log in through the admin or a basic login view.
- `pre-commit run --all-files` passes with zero errors on a clean checkout.
- A GitHub Action runs on every PR and reports pass/fail for lint and tests.

---

### Phase 2: Map & Core Browsing (MVP)
**Deliverable:** A student can open the app, see a Leaflet map with icon pins
for real seeded resources, and search/filter by category.

**Tasks:**
1. `[Group C]` Write a seed script loading initial resources (rest, food,
   parking, quiet study) from real UNCC locations the team has personally
   verified.
2. `[Group B]` Integrate Leaflet on the map template; render pins from the
   `Resource` queryset with a distinct icon per category.
3. `[Group B]` Build the category filter chips and search bar (client-side
   filter, or a simple query param with server re-render — coder's choice,
   document which).
4. `[Group B]` Build the resource detail view (clicking a pin shows name,
   category icon, hours, description, floor if set).

**Acceptance criteria:**
- Loading the map view shows at least 15 seeded pins across 4 categories.
- Clicking a pin opens a detail panel with name, icon, hours, and description.
- Selecting a category chip filters visible pins to only that category; an
  "all" option resets the filter.
- Typing a resource name into search narrows the pin list to matching names
  (case-insensitive substring match).

---

### Phase 3: Near Me Ranking Engine (MVP — computational component)
**Deliverable:** The map-only "Near Me" button returns a ranked list of nearby
resources — this is the project's required computational/data-driven component.

**Tasks:**
1. `[Group A]` Implement the ranking function: resources are sorted into tiers
   (rest/shelter first, food second, everything else after), each tier
   internally sorted by distance; leave a placeholder hook for the
   availability signal that Phase 4's tips will feed in.
2. `[Group C]` Build the manual building-selector fallback UI for when GPS is
   denied.
3. `[Group B]` Add the map-only "Near Me" button (not a bottom-nav tab) that
   requests browser geolocation, falls back to the manual selector on denial,
   and displays the ranked results.

**Acceptance criteria:**
- With GPS granted, tapping "Near Me" returns results ordered rest-tier first,
  then food-tier, then other, each tier sorted by ascending distance.
- With GPS denied, the building selector appears; after a building is chosen,
  the same ranked list is computed from that building's coordinates.
- Ranking computation over the seeded dataset completes in under 1 second
  (documented in the build notes; does not need an automated perf test).

---

### Phase 4: Student Contributions (should-have)
**Deliverable:** Tips, favorites, issue reporting, and abuse-prevention rate
limiting.

**Tasks:**
1. `[Group D]` Build the tip/availability-report model and submission form,
   tied to an authenticated user and a resource.
2. `[Group D]` Add rate limiting: a combined cap of 25 submissions per user per
   rolling 7-day window, counted across tips, issue reports, and club-creation
   requests together (see Decisions section — this was an open question,
   resolved here).
3. `[Group B]` Build the favorite toggle and the favorites view.
4. `[Group D]` Build the report-an-issue form and the admin-only review queue.
   Conflicting/duplicate reports on the same resource are both kept visible —
   never auto-merged or overwritten.
5. `[Group A]` Wire the tip/availability signal into the Phase 3 ranking
   function, replacing the placeholder.

**Acceptance criteria:**
- A logged-in user can submit a tip on a resource; it appears on that
  resource's detail view immediately.
- A 26th submission (tip, report, or club-creation, combined) from one user
  within a rolling 7-day window is rejected with a clear inline message.
- Favoriting a resource adds it to `/favorites`; unfavoriting removes it.
- Submitting a report creates an entry visible in an admin-only queue.
- Two conflicting reports on the same resource both remain visible in the
  queue as separate entries.

---

### Phase 5: Clubs & Events (should-have)
**Deliverable:** Club registration with admin approval, custom officer roles,
ownership transfer, and event posting.

**Tasks:**
1. `[Group D]` Build the club registration form; on submit, creates a `Club`
   with `status=pending` and auto-creates the "President" `ClubRole` (all
   permissions, non-deletable) assigned to the submitter. `Club.name` has a
   case-insensitive unique constraint at the database level — a registration
   attempt using a name that already exists (in any status, not just approved)
   is rejected before it is created, with a clear inline form error.
2. `[Group D]` Build the admin approval queue for pending clubs (approve
   makes it visible; reject records a reason and keeps it hidden).
3. `[Group D]` Build club officer role management: the president can create a
   custom `ClubRole` with any title and any subset of the four fixed
   permissions, and assign members to it.
4. `[Group D]` Build ownership transfer: the president can transfer the
   President role to another current member; an admin can force-transfer
   regardless of the current president's status (for graduated/inactive
   presidents).
5. `[Group B]` Build event posting (title, description, date/time, map
   location) tied to an approved club, and the Events tab showing approved
   clubs' events.

**Acceptance criteria:**
- Submitting registration creates a `Club` with `status=pending` and a
  President `ClubRole` for the submitter; it is not visible to students yet.
- Submitting registration with a name that matches an existing club
  (case-insensitive, regardless of that club's status) is rejected with a
  clear inline error and does not create a second `Club` record.
- Admin approval flips the club to visible; rejection keeps it hidden and
  stores a reason.
- The president can create a custom-titled `ClubRole` with any subset of the
  four permissions and assign a member to it.
- A member without `can_post_events` cannot access the event-posting form.
- The president can transfer ownership to another member; the previous
  president's role reverts to a non-owner role.
- An admin can force-transfer ownership on any club.

---

### Phase 6: Should-have Extras
**Deliverable:** Walking ETA and basic admin analytics.

**Tasks:**
1. `[Group C]` Add walking ETA (derived from the existing distance
   calculation) to the resource detail view and the Near Me results.
2. `[Group A]` Build an admin analytics view listing the 10 most-favorited and
   10 most-viewed resources, with counts.

**Acceptance criteria:**
- Walking ETA in minutes appears on resource detail views and Near Me results.
- The admin analytics page lists top-10 favorited and top-10 viewed resources
  with accurate counts.

---

### Phase 7: Stretch (only if Phases 1–6 are complete and stable ahead of schedule)
Offline caching via PWA service worker; edit history on resources. Not
required for grading; do not start this phase while any acceptance criterion
above Phase 6 is unmet.

## 4. Risks, unknowns and decisions

**Risks**
- Mixed JS comfort across the team could slow Group B specifically. *Mitigation:* pair a less-JS-comfortable member with a more comfortable one on Group B tasks; keep Leaflet usage minimal and avoid introducing a build step.
- Vending/charging-spot data coverage will start sparse (team-sourced only). *Mitigation:* explicitly scoped as "starts small, grows over time" — no acceptance criterion depends on exhaustive coverage.

**Unknowns**
- Whether UNCC publishes any public parking-lot occupancy data. *Resolve by:* Group C researches during Phase 6; if none exists, ship static lot info only, no live availability.
- Whether the Google Places API free tier covers demo-day traffic. *Resolve by:* verify during Phase 2 when it's first integrated.

**Decisions needed from the owner (resolved here, included for the record)**
- *Rate limit scope:* combined cap of 25/week across tips, reports, and club-creation, rather than 25 each independently — simpler to implement and explain, and all three are the same class of abuse vector. **Decided: combined.**
- *Duplicate club names:* `Club.name` is enforced unique (case-insensitive) at the database level — only one club may hold a given name at a time, checked at registration, not left for admin review to catch. **Decided: unique, system-enforced.**

## 5. Out of scope

- Real student ID verification against UNCC's actual database (fake/test accounts only for this project)
- Native iOS/Android apps (PWA only)
- Automated profanity/content filtering on tips (explicitly declined by the team; the report-an-issue flow is the mitigation)
- Push notifications
- Multi-language support
- Payment processing
- Offline caching and edit history are Phase 7 stretch only — not guaranteed, not required

## Handoff to the coder

Start with **Phase 1, Group A, tasks 1–5** — they block every other group's
work. Group E's tasks 6–7 can run in parallel once Group A's task 1 (Django
project + Render deploy) lands. Read this whole plan before starting, not just
your group's section, since your tasks depend on models other groups own.

**The single most important thing not to get wrong:** the `Resource`↔`Category`
relationship must be many-to-many from the very first migration, not a single
category field. Retrofitting this after Phase 2's pins are seeded means
re-seeding all data and reworking the ranking tiers in Phase 3. Get this right
in task 2 of Phase 1 and everything downstream is straightforward.
