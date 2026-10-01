# Group B — integration with main, Phase 6 wiring, PWA and Phase 5 shells (build notes)

- **Group:** B
- **Branch:** `group-b/phase-6`, with `git merge --no-commit --no-ff
  origin/main` in progress (started by the orchestrator with the owner's
  permission). Conflicts are resolved; **nothing is committed or pushed**.
- **Plan:** `07-pwa-and-phase6-plan.md` (its 2026-09-30 owner-decision block
  and the R0 appendix win), `05-06-plan.md` for 5B/5C/6-UI detail.
- **Work, in order:** 1. resolve the merge; 2. Phase 6 club pages on Group
  D's views; 3. Phase 3 task 9 (PWA); 4. Phase 4 finish (code side);
  5. Phase 5 shells; 6. docs.

## How to run it

From this working tree, with `.env` or `SECRET_KEY=x DEBUG=True`:

    python manage.py migrate
    python manage.py seed_demo
    python manage.py runserver

No new dependencies (Pillow was already in `requirements.txt`), no settings
change, no migration (`makemigrations --check` says "No changes detected";
no file under `resources/migrations/` differs from `origin/main`).

To sign in on a seeded database, use a `test-000N` account with the password
from Group D's `TEST_ACCOUNT_PASSWORD` (in `resources/seed_demo_data.py`).
The seed creates no clubs: to see the Manage section, sign in as one account,
register a club at `/clubs/register/`, approve it in `/admin/`, then request
to join from a second account.

Regenerate the icons (only if the design changes):
`python manage.py make_pwa_icons` (writes `static/icons/`).

Tests: `pytest`. Group B's are in `resources/tests.py` (sections "Phase 5A",
"Phase 6 club pages on Group D's views", "Phase I integration", "Phase 5
shells") and `resources/test_pwa.py`.

## 1. Merge: conflict resolution per file

"Ours" = Group B (`group-b/phase-6`), "theirs" = `origin/main`.

| File | Resolution |
|---|---|
| `templates/base.html` | Group B's `<body>` (four-tab nav, no Sign in / Register / Report links), the messages block kept. Added the PWA `<head>` lines and the bell (task 3, 5). Group D's `site-nav` header dropped. |
| `templates/landing.html` | Ours. Main's "Sign in" and "Preview the map" links dropped (sign-in is on Profile). |
| `templates/registration/login.html` | Ours (add/add). Renders D's `form`, errors and `next`; does not render `demo_usernames` / `demo_password`. |
| `resources/templates/resources/club_detail.html` | Rewritten (add/add): Group B's design, D's context only. See §2. |
| `resources/templates/resources/report_form.html` | Rewritten (add/add): Group B's layout over D's `ReportForm` (`target` select + `description`). |
| `resources/urls.py` | Hand-merged. All of Group D's routes kept unchanged. Group B's `accounts/login/`, `accounts/logout/`, `report/<type>/<id>/` and `clubs/<int:pk>/` routes removed; Group B's remaining club routes renamed `pk` → `club_id`; old `club_leave` page moved to `clubs/<club_id>/leave/confirm/` (`club_leave_confirm`). Added `notifications/`, `manifest.webmanifest`, `sw.js`. |
| `resources/views.py` | Union. Every Group D function unchanged (`StudentLoginView`, `register_club_view`, `submit_report`, `club_detail`, `club_join`, `club_leave`, `club_add_member`, `club_approve_member`, `club_remove_member`, `campus_map` with `report_new_url`, `map_payload` with `parking`). Group B's `near_me` and its imports added. Only the module docstring changed versus main. |
| `static/resources/map.js` | Union: Group B's Near Me, Details links, empty-filter overlay and filter-aware count, plus D's parking pins, parking panel, parking search and report links. Then: parking panel shows **no space count** (D's `parkingAvailability` removed); opening a parking panel ends Near Me, and Near Me / search clear a parking selection; the empty-filter overlay and count know that parking pins stay up under the Parking Amenity chip; D's link text "Report incorrect information" → "Report a problem" (Group B's copy). Disabled stars added (task 5). |
| `static/css/map.css` | Ours for the map height (`--cc-nav-height`); D's unused `--nav-h` dropped; D's parking-pin and map-messages styles kept (they merged cleanly). Popup action row, report link and star styles added. |
| `static/css/site.css` | Ours. All of D's additions dropped: `.site-nav*`, `.map-page --nav-h`, `.map-link`, `.login-demo` style markup that no longer renders. New Group B rules appended (Manage section, star, bell, notifications card). |
| `docs/pipeline/group-b/README.md` | Rewritten for the new state; D's edit (parking pins and report links are on the map) folded in, in Group B's words. |
| Everything else from main | Theirs, as-is (auto-merged): `clubs.py`, `forms.py`, settings, `campus_compass/urls.py`, seed files, D's tests, `map.html` (D's search placeholder), `tests.py` (D's two edits merged cleanly), other groups' docs. |

Read-back check: `git diff origin/main -- resources/clubs.py resources/models.py
resources/forms.py resources/migrations campus_compass/settings.py
campus_compass/urls.py resources/rate_limit.py resources/management/commands/seed_demo.py
resources/seed_demo_data.py resources/test_club_membership.py
resources/test_student_facing.py` is empty.

## 2. Which Group D code runs where

| Student-facing page | Group D code (runs, unchanged) | Group B (renders / links) |
|---|---|---|
| `/accounts/login/`, `/accounts/logout/` | `StudentLoginView`, Django `LogoutView`, `LOGIN_*` settings | `registration/login.html`; Profile's sign-out form posts to `logout` |
| `/reports/new/` | `submit_report`, `ReportForm`, `Report.save` rate limit | `report_form.html` ("About <target>", fields, D's limit message); links from detail pages, map panels/popups and Profile |
| `/clubs/<id>/` | `club_detail` (context `club`, `membership`, `can_approve`, `can_manage`, `pending_requests`, `active_members`, `add_form`, `member_status`) | `club_detail.html` with the Manage section |
| Request to join | `club_join` → `request_to_join` | form on the club page |
| Leave | `club_leave` → `leave_club` | link to `/clubs/<id>/leave/confirm/`, whose form posts to `club_leave` |
| Approve | `club_approve_member` → `approve_join_request` | form per pending row in Manage |
| Remove | `club_remove_member` → `remove_member` | form per active row in Manage (never president's or own row) |
| Add member | `club_add_member` + `AddMemberForm` → `add_member` | form in Manage rendering `add_form.username` |
| Profile "Manage" link, members gate | `user_has_club_permission(user, club, "can_approve_members" / "can_manage_members")` | `club_pages.can_see_members` (thin wrapper) |
| Club registration | `register_club_view` | Group B's links and restyled template (unchanged) |
| Map parking pins | `map_payload()["parking"]`, `report_new_url` | `map.js` pins and panel, no counts |

Group D's error and success messages reach students through the messages
block in `base.html` (the club page, the map).

## 3. Group B code retired

- `club_pages.club_detail` view and its `clubs/<int:pk>/` route (D's runs).
- `club_pages.is_president_or_staff` (placeholder) → replaced by
  `can_see_members` (D's helper) and, for the transfer shell only,
  `_transfer_shell_allowed` (active rank-1 member; no staff shortcut).
- `club_pages.club_members` page → now a 302 to `/clubs/<id>/#manage`.
  Template `club_members.html` deleted from the working tree (**not staged**;
  see open items).
- Old `club_pages.club_leave` (`clubs/<pk>/leave/`, clashed with D's path and
  name) → `club_leave_confirm` at `clubs/<club_id>/leave/confirm/`, now with
  an enabled form posting to D's `club_leave`.
- `student_views.report_problem`, `REPORT_TARGETS`, `REPORT_THANKS` and the
  `report/<type>/<id>/` route; `student_forms.ReportForm` (the module is now a
  docstring placeholder for 5B's `TipForm`).
- Group B's `accounts/login/` and `accounts/logout/` routes in
  `resources/urls.py` (and the `auth_views` import).
- D's nav markup and its CSS; D's landing-page sign-in link; D's
  `.login-demo` style.

## 4. Files

Created:
- `resources/pwa.py` — manifest and service-worker views.
- `resources/templates/resources/pwa/sw.js` — the service worker.
- `static/pwa/register-sw.js` — registration script.
- `resources/management/commands/make_pwa_icons.py` — icon generator.
- `static/icons/` — `icon-192.png`, `icon-512.png`, `icon-maskable-512.png`,
  `apple-touch-icon.png`, `favicon-32.png` (generated), `favicon.svg` (hand-written).
- `resources/templatetags/__init__.py`, `club_extras.py` — `active_member_count`
  filter (D's view doesn't annotate the count).
- `resources/templates/resources/_star_shell.html`, `notifications.html`.
- `resources/test_pwa.py`.
- `docs/pipeline/group-b/08-integration-build-notes.md` (this file),
  `09-phase4-live-checklist.md`.

Modified (Group B files): `resources/urls.py`, `resources/views.py`
(near_me + imports + docstring), `resources/club_pages.py`,
`resources/student_views.py`, `resources/student_forms.py`,
`resources/tests.py` (Group B sections), templates `base.html`,
`landing.html`, `registration/login.html`, `club_detail.html`,
`club_leave.html`, `club_transfer.html`, `_succession_banner.html`,
`report_form.html`, `building_detail.html`, `resource_detail.html`,
`profile.html`, `saved.html`; `static/css/site.css`, `static/css/map.css`,
`static/resources/map.js`; `docs/pipeline/group-b/README.md`.

Deleted (working tree only): `resources/templates/resources/club_members.html`.

## 5. Phase 5 shells and the interfaces they will call

Nothing writes data. No `Tip`, `Favorite` or `Notification` model was
created.

| Shell | Where | Becomes (07 plan §4.2–4.3, 05-06 plan §4 A1–A3) |
|---|---|---|
| Tip form: disabled radios Empty / Moderate / Full, disabled textarea (max 500), disabled "Send tip", "Coming soon … Tips are anonymous" note; "Recent reports: No tips yet." No `<form>`. Not on building pages. | `resource_detail.html` | `TipForm` in `student_forms.py`; POST `/resources/<id>/tip/` (login required) calling A's `create_tip(*, user, resource, availability_signal, text="") -> Tip`; shows `SubmissionLimitExceeded` / `ValidationError` on the page; lists the 10 newest tips (signal, text, relative time, **no author**). Map subtitle from `latest_signals(resource_ids, *, since) -> dict[int, (signal, created_at)]`. Needs D-6 (tips in `SUBMISSION_SOURCES`). |
| Favourite star (disabled "Save" + "Coming soon") | building and resource detail pages (`_star_shell.html`) | POST form to `/favorites/toggle/` with `target_type`, `target_id`, calling A's `toggle_favorite(user, target_type, target_id) -> bool`; JSON `{"favorited": bool}` for fetch, else 302 to a safe `next`; anonymous → sign-in link. |
| Favourite star (disabled icon) | map: building panel, resource popup, parking panel (`starShell()` in `map.js`) | fetch POST to `/favorites/toggle/` with the CSRF cookie; initial state from `favorite_ids(user) -> dict[str, set[int]]` added to `map_payload()`. Parking favourites are in scope (owner decision). |
| Saved sections Buildings / Resources / Parking, each empty | `saved.html` | `favorites_for(user) -> dict[str, list]`, newest first, each linking to its page with a Remove button. Parking items have no page yet: list name + "Show on map" (to decide when A-3 lands). |
| Bell beside the nav (signed in only) → `/notifications/` "Coming soon" card | `base.html`, `notifications.html`, `student_views.notifications_placeholder` | 20 newest `Notification` rows (`-created_at, -id`), `?before=<id>` for older, infinite scroll with a "Load older" link, icon by type (`waitlist_promoted` up-arrow, `event_cancelled` calendar-x, `club_joined` user-check, `president_nominated` crown, else bell), escaped `message`, `link_url` used only when it starts with `/` and not `//`, no unread count. Group B never calls `notify()`. |

Phase 6 shells still waiting on Group D: **Decline** (disabled, no form) →
D-1 `club_decline_member`; **Transfer presidency** page (disabled radios and
button, president only) → D-2 `transfer_presidency` + view; **succession
banner** (`_succession_banner.html`, flags not in D's context) → D-3.

## 6. Phase 3 task 9 (PWA)

- Manifest: `id` and `start_url` `/map/`, `scope` `/`, `name` and
  `short_name` "Campus Compass", `display` standalone, `background_color`
  `#f7f7f4`, `theme_color` `#005035` (design reference), three PNG icons via
  `static()` (hashed URLs in production). `application/manifest+json`.
- Service worker at `/sw.js` (root scope), `text/javascript`,
  `Cache-Control: no-cache`; `install` → `skipWaiting`; `activate` deletes
  every Cache Storage key then `clients.claim`; `fetch` only handles
  same-origin GET navigations: network, and on failure a built-in 503
  "You're offline" page with a "Try again" link. No `caches.open`,
  `cache.put` or `cache.add`. Kill switch documented in the template comment.
- `<head>` on every page (`base.html`): manifest link, theme colour, SVG and
  32px favicons, apple-touch-icon, `mobile-web-app-capable`,
  `apple-mobile-web-app-capable`, status bar style `default`, app title,
  and the registration script with `data-sw-url`.
- Icons: green square, white ring, gold/white needle; drawn at 4× and
  downsampled; RGB; maskable glyph inside 30% so the 40% safe zone is green.
  Byte-identical on re-run (tested).

## 7. Tests, lint, checks

- `pytest`: **253 passed, 1 failed**. The failure is
  `resources/tests.py::test_reports_are_ordered_newest_first`, the known
  flaky pre-existing test (timestamp ties on SQLite); it failed on every run
  tonight and is untouched.
- Group D's tests (`test_club_membership.py`, `test_student_facing.py`):
  **all pass, unmodified**. No Group D test conflicts with an owner decision.
- `test_pwa.py`: all pass (manifest fields and icons, static files found,
  worker headers/body, POST 405, `<head>` lines on `/`, `/map/`,
  `/accounts/login/`, icon sizes/RGB, deterministic generator, maskable
  safe zone, and every `{% static %}` path in every template exists).
- `ruff check .`: clean. `black --check .`: clean. `manage.py check`: no
  issues. `makemigrations --check --dry-run`: "No changes detected".
- Production static check (by hand): with `DEBUG=False` and a scratch
  SQLite DB, `collectstatic` succeeded (manifest storage) and `/`, `/map/`,
  `/accounts/login/`, `/clubs/`, `/profile/`, `/saved/`, `/events/`,
  `/buildings/1/`, `/resources/1/`, `/manifest.webmanifest`, `/sw.js` all
  returned 200 with hashed static URLs; the hashed apple-touch-icon loaded.
  The `staticfiles/` output was deleted afterwards (it is git-ignored).
- Browser smoke test (headless Chrome against a temporary local server,
  seeded scratch DB): no JS errors; 29 parking pins render; a parking panel
  shows type and permit, a disabled star and "Report a problem", and **no
  space count**; the building panel has Details, a star and a report link
  (`/reports/new/?target_type=building&target_id=1`); the Food chip hides
  parking pins, the Parking Amenity chip shows all 29 and the overlay stays
  hidden; searching "deck" lists the decks under "Parking"; Near Me from
  Atkins (opened while a parking panel was up) returns 20 ranked resources,
  no score text, and re-ranks to food only with the Food chip. Screenshots of
  the club Manage section (desktop and 375px), resource page, report form,
  notifications card and the phone map looked right.

### Group B tests changed to match the new reality

| Test | Change |
|---|---|
| `test_report_form_sends_anonymous_visitors_to_login` | Now `/reports/new/?…` → login with `next=/reports/new/…`. |
| `test_login_page_sends_a_signed_in_user_to_the_map` | **Removed.** D's `StudentLoginView` doesn't set `redirect_authenticated_user`; a signed-in user now sees the login page. |
| `test_logout_is_post_only_and_ends_the_session` | Logout now lands on `/` (D's `LOGOUT_REDIRECT_URL`), was `/map/`. |
| building/resource detail tests | Report link is `/reports/new/?target_type=…&amp;target_id=…`. |
| `test_report_form_shows_the_target_name` | Checks Group B's heading and "About Resource — Vending machine". |
| `test_report_creates_a_row_and_thanks_the_user_on_the_map` (was `…_on_the_detail_page`) | D's view redirects to `/map/` with "Thanks — your report is in the admin queue." |
| `test_parking_reports_are_off_while_parking_is_on_hold` | **Removed.** D's form accepts parking (owner: fine); D's tests cover it. |
| `test_report_to_an_unknown_target_…` | Was 404; D's form now answers 200 with a field error and saves nothing. |
| `test_report_longer_than_2000_characters_is_refused` | **Removed.** D's `ReportForm` has `min_length=10` and no maximum. |
| other report tests | Post D's `target` + `description` to `/reports/new/`. |
| Phase 6 shell section | Replaced by "Phase 6 club pages on Group D's views": join (one row, pending state, idempotent), removed member can re-request, approve from Manage, plain member sees no member data and a direct approve POST changes nothing, VP Remove (not president, not self), Add member with D's error text, leave via confirm, president's leave refused with D's message, Decline disabled outside any form, transfer link president-only, transfer shell 403 for everyone else (staff included), no `<select>`, no succession banner, escaping of `<b>Chess</b>` / `<i>Ann</i>`, Profile Manage links by D's rule, Group B club pages refuse POSTs (405) and change no rows. |

## 8. Manual checks still needed

1. §0.3 of the 07 plan on a running server: C2–C5 with two seeded accounts
   (needs a club approved in `/admin/`).
2. 375px and a notched iPhone: the floating bell on content pages and on the
   map (search box leaves room for it), the Manage rows wrapping.
3. Installability: Chrome DevTools → Application → Manifest (no errors, three
   icons) and Service Workers (`/sw.js`, scope `/`); offline reload of
   `/map/` shows "You're offline". Phones only once it's on HTTPS (live).
4. Phase 4: `09-phase4-live-checklist.md` after the merge is live.

## 9. Deviations, flags and open items for the owner

- **Staging:** the conflicted files are resolved and `git add`ed. Group B's
  other modified and new files are **not staged** (listed in §4), and the
  deletion of `club_members.html` is **not staged** (I don't stage
  deletions without an explicit instruction). Before committing the merge,
  stage them, e.g. `git add -A resources static templates docs/pipeline/group-b`
  after reviewing.
- **Parking report link kept on the map's parking panel.** Group D added it
  and D's form handles parking (owner: fine). The older 07-plan line "no
  parking report links from Group B pages" conflicts; the latest decisions
  don't forbid it, and removing it would leave D's feature unused. Say if it
  should go.
- **Login no longer bounces a signed-in user to the map** (D's view). Fine
  by default; if wanted, it needs a one-line change in D's view
  (coordination, not done).
- **Report form copy:** D's form has `min_length=10` and no maximum; the
  2000-character cap from 5A is gone.
- **Staff no longer see members/transfer pages** by being staff (the old
  placeholder allowed it). Owner decision "no staff shortcuts on student
  pages"; the admin still has everything.
- **Bell visibility:** signed-in only (05-06 plan 5C), so anonymous visitors
  don't see it.
- **Member count on the club page** comes from a small Group B template
  filter (one query) because D's view doesn't annotate it.
- **A stray local server:** a `python manage.py runserver 8765 --noreload`
  started 2026-09-29 7:43 PM (PID 14644) is still listening on port 8765 and
  serves the old code. I left it alone; stop it if it isn't yours.

## 10. Cross-group flags

- **Group D:** D-1 decline, D-2 transfer, D-3 succession (shells waiting);
  D-6 tips in the rate limit once A-1 lands; D-7 please don't re-add space
  counts to the map before Phase 8; D-9 please leave Group B docs to Group B.
  Group D's seed creates parking facilities through
  `seed_demo_data.py` but no clubs; the demo club must be made by hand.
- **Group A:** A-1 `Tip`, A-3 `Favorite`, A-5 `Notification` (interfaces in
  §5). A-4: the seed password is public in the repo.
- **Group E:** the production-static check above passed locally; CI still
  runs only with plain static storage (E-3 suggestion stands).
