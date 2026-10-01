# Group B — Phase 5A build notes (for the tester)

- **Group:** B
- **Phase:** 5A of `docs/pipeline/group-b/05-06-plan.md` (accounts shell,
  places, reports, clubs browse). Built on local branch `group-b/phase-5a`,
  cut from `group-b/phase-4` at `4883c6f`. Not committed; the owner commits.
- **Owner decisions applied** (2026-09-29): parking is on hold (no parking
  pages, `/report/parking/<id>/` is a 404, no parking links on the map);
  passwords come from Group A's seed later (tests make their own users); the
  Saved tab is a placeholder; students never see Near Me scores or
  `typical_open_time` / `typical_close_time`.

## How to run it

From a clean checkout, with the usual `.env` (or `SECRET_KEY=x DEBUG=True`):

    python manage.py migrate
    python manage.py seed_demo
    python manage.py runserver

No new migrations, settings or dependencies. `makemigrations --check` is
clean.

To sign in before Group A's seed sets passwords (request A0), make your own
local user, e.g. `python manage.py createsuperuser`, or in `manage.py shell`
set a password on a local test user. Don't do that on the shared database.

Tests: `pytest` (the new ones are at the end of `resources/tests.py`, under
"Phase 5A (Group B)").

## What was built, per task

**1. Nav shell.** `templates/base.html` has a `<nav class="cc-nav">` on every
page: brand link, then Map `/map/`, Events `/events/`, Saved `/saved/`,
Profile `/profile/`, and nothing else. The current tab gets
`aria-current="page"` (matched on the URL name). **Revised after owner
review:** there's no Sign in / Sign out in the nav; both live on the Profile
page (see task 3).
- Above 720px it is a sticky top bar. Under 720px it is a fixed bottom tab
  bar of four tabs with icons over labels.
- `--cc-nav-height` (in `site.css` `:root`) is the one height custom
  property. `map.css` sets `.cc-app` to `100dvh − --cc-nav-height` (minus
  the safe-area inset on phones), so the map, bottom sheet, Near me button
  and zoom control all end above the tab bar. The sheet's bottom padding no
  longer adds the safe-area inset, because the tab bar takes it.
- `/events/`: "Club events are coming soon." with Browse clubs and Register a
  club links.
- `/saved/` (owner decision): anonymous visitors get a sign-in prompt (no
  redirect, since it's a tab). Signed-in users see "Nothing saved yet.
  Favourites are coming soon…".
- Landing page: the "coming soon" copy is gone. It links to the map, Browse
  clubs and Register a club.

**2. Sign in / sign out.** Added to `resources/urls.py`:
`accounts/login/` → `LoginView(template_name="registration/login.html",
next_page="map", redirect_authenticated_user=True)`, and `accounts/logout/`
→ `LogoutView(next_page="map")`. The login page says "Campus Compass is a
class project. Sign in with a test account provided by the team." There are no
signup or reset links. Django's `next` safety check is left on.

**3. Profile** (`student_views.profile`, `profile.html`). **Revised after
owner review:** not login-protected. A signed-out visitor sees a Sign in
button (to `/accounts/login/?next=/profile/`) instead of a redirect, like
Saved. Signed in, it shows: full name, username and "Test account"; "Submissions this week: N of 25" with
N = `len(collect_submission_times(user))` and 25 = `SUBMISSION_CAP`; My clubs
(club name, role title and status; `requested` reads "Request pending");
Clubs I registered (pending → "Waiting for approval", rejected → "Not
approved: <reason>", approved → a link to its club page); Register a club,
Browse clubs and Sign out (a POST form with a CSRF token).

**4. Place detail pages** (`building_detail.html`, `resource_detail.html`):
- `/buildings/<id>/`: name, "Building <campus_number> · <building_type>",
  hours text, description, the resources inside (each linking to its page),
  and Report a problem.
- `/resources/<id>/`: name, category names, a building link or "Not inside a
  building", floor, hours text, description, and Report a problem.
- An unknown id is a 404. Only the free-text `hours` field is shown.
- `map.html` passes `data-building-url="/buildings/0/"` and
  `data-resource-url="/resources/0/"` (from `{% url %}`). `map.js` swaps the
  `/0/` for the real id and adds a **Details** link to the building panel
  header and to each resource popup.

**5. Report a problem** (`/report/<target_type>/<id>/`, login required;
`ReportForm` in `student_forms.py`, `report_form.html`). `target_type` must be
`building` or `resource`. Anything else, including `parking`, or a missing
id, is a 404 before the form is read. GET shows the target's name and a
textarea (required, stripped, at most 2000 characters). A valid POST saves
`Report(user, target_type, target_id, description)` and redirects to the
detail page with "Thanks, your report was sent to the site team."
`SubmissionLimitExceeded` from `Report.save` is caught and its message
("…You can submit again on <date>.") is shown on the form. The view does
**no** counting of its own.

**6. Clubs browse** (`club_pages.py`, `club_list.html`, `club_detail.html`):
- `/clubs/`: `Club.objects.visible()` by name, each with its count of
  `active` members. Empty state: "No clubs have been approved yet." The
  "Register a club" button goes to `/clubs/register/` when signed in, or
  `/accounts/login/?next=/clubs/register/` when anonymous (BUG-4).
- `/clubs/<id>/`: a 404 unless approved (looked up through `visible()`).
  Shows the name, the active member count, and "You're <role title>" /
  "Join request pending" / nothing. There is no member list.
- `club_register.html` is restyled only, and the view is untouched.
  Registration links are on the landing page, `/events/`, `/profile/` and
  `/clubs/`, through one include (`_register_club_link.html`).

**7. Tests.** 56 new test cases (counting parametrize cases) at the end of
`resources/tests.py`.

## Acceptance criteria

| Criterion | Status | Covered by |
|---|---|---|
| `/`, `/map/`, `/events/`, `/clubs/` 200 anonymous, with nav links to all four tabs | Met | `test_public_pages_load_with_all_four_nav_tabs` (also `/saved/`) |
| `/report/resource/<id>/` → 302 to `/accounts/login/?next=…` | Met | `test_report_form_sends_anonymous_visitors_to_login` |
| *(Revised)* `/profile/` anonymous → 200 with a Sign in button, no redirect; nav has only the four tabs | Met | `test_profile_tab_prompts_anonymous_visitors_to_sign_in_without_redirecting`, `test_nav_has_no_sign_in_or_sign_out_they_live_on_profile` |
| Login → `/map/`; `next=/profile/` → `/profile/`; `next=https://evil.example/` → `/map/` | Met | `test_login_redirects_to_map_or_a_safe_next` |
| Wrong password → 200, error shown, not authenticated | Met | `test_login_with_a_wrong_password_shows_an_error_and_stays_signed_out` |
| POST logout → 302 `/map/` and the session ends; GET logout doesn't sign out | Met | `test_logout_is_post_only_and_ends_the_session` (GET is a 405) |
| Profile: 3 reports → "Submissions this week: 3 of 25"; pending club → "Waiting for approval"; rejected shows its reason | Met | `test_profile_shows_account_and_submissions_this_week`, `test_profile_lists_registered_clubs_with_their_approval_state` |
| Detail pages 200 / 404 for 999999; standalone → "Not inside a building"; no open/close times or score | Met | `test_building_detail_…`, `test_resource_detail_…`, `test_detail_pages_404_for_an_unknown_id`, `test_standalone_resource_page_…`, `test_detail_pages_never_show_structured_open_close_times_or_scores` |
| `/report/parking/<id>/` → 404 | Met | `test_parking_reports_are_off_while_parking_is_on_hold` |
| 20 reports + 5 clubs → 200 "You can submit again on", no new row; 24 prior → redirect | Met | `test_report_at_the_combined_limit_is_refused_with_the_retry_date`, `test_report_just_under_the_limit_succeeds` |
| Two users' contradictory reports both kept; `/admin/resources/report/?target_type=resource` lists both | Met | `test_contradictory_reports_from_the_form_stay_separate_in_the_admin_queue` |
| `/report/resource/999999/` and `/report/banana/1/` → 404, no row; blank/whitespace → form error, no row; no CSRF → 403 | Met | `test_report_to_an_unknown_target_is_404_and_saves_nothing`, `test_blank_report_shows_a_form_error_and_saves_nothing`, `test_report_without_a_csrf_token_is_forbidden` |
| `<script>alert(1)</script>` stored, rendered escaped | Met | `test_script_in_a_report_is_stored_as_is_and_rendered_escaped` (admin queue and the form echo) |
| `/clubs/` lists approved, omits pending and rejected; `/clubs/<pending>/` → 404 | Met | `test_club_list_shows_only_approved_clubs_with_active_member_counts`, `test_club_detail_is_404_unless_approved` |
| `/clubs/` links to `/clubs/register/` (signed in) or `/accounts/login/?next=/clubs/register/` (anonymous); BUG-4 closed | Met | `test_register_a_club_link_goes_through_sign_in_when_anonymous`, `…_straight_to_the_form_when_signed_in` |
| 375px: tab bar covers neither the bottom sheet nor Near me | Met in headless Chrome; **repeat by hand** | Checked at 375×812 in a 375px iframe: map idle (Near me, zoom and attribution sit above the tab bar), building panel open (sheet ends at the tab bar), profile and building pages. Please repeat in devtools and on a real phone, including a notched iPhone for the safe-area inset. |

Extra tests beyond the list: nav `aria-current`, Profile's POST sign-out
form, Events and Saved placeholders, landing copy, login
page copy, the login page redirecting a signed-in user, 7-day window on the
profile count, My clubs role and "Request pending", profile links, map
`data-*` URL patterns, report success message, the 2000-character cap, club
detail viewer status and no member list.

## Manual checks still needed

1. The 375px check in devtools (map idle, building panel open, Near me list
   open) and on a real phone, including the safe-area inset on a notched
   iPhone.
2. On `/map/`: the building panel's "Details" link and a resource popup's
   "Details" link open the right pages. Near Me, the chips, search and the
   empty-filter overlay behave as before.
3. Dark mode (OS setting): only the map page follows it, as before. Content
   pages stay light.
4. Signing in with a seeded account works only after Group A's A0 lands.

## Deviations and decisions to confirm

- **Dark mode: reverted after owner review.** The build first made every
  page follow the OS dark setting. The owner decided not to extend dark mode,
  so `site.css` tokens are light only, and only the map page (`map.css`) goes
  dark, as in Phase 3. On the map page the nav picks up the map's dark tokens.
- **Sign in / Sign out: moved to Profile after owner review.** The build first
  put them in the nav (a fifth tab on phones). The design reference shows only
  four nav slots, so the nav now has just the four tabs, and signing in and out
  is on the Profile page.
- **"My clubs" lists approved clubs only.** Group D's `register_club` makes
  the submitter an active President at once, even while the club is pending.
  Without the filter, a pending or rejected club would appear twice, once as
  "President · Active" under My clubs. Its state is shown under "Clubs I
  registered" instead. Removed memberships of approved clubs still show,
  with status "Removed". Confirmed by the owner, 2026-09-29.
- **Only one existing line in `resources/urls.py` changed:** the import line
  now also imports `club_pages` and `student_views`. Ruff's import sorting
  merges same-package imports into one line, so a separate line would fail
  CI. All route lines were appended.
- **Group D's `register_club_view` still redirects anonymous visitors to the
  landing page** (request D1 not landed). Group B's links send anonymous
  users to `/accounts/login/?next=/clubs/register/`, so that path isn't hit
  from the UI. A successful registration still lands on `/` rather than
  `/profile/` until D1.
- **Logout by GET returns 405** (Django 5's `LogoutView`), not a page. The
  plan only requires that it doesn't sign the user out.

## Cross-group flags

- **Group A (A0):** seeded accounts still have unusable passwords, so nobody
  can sign in on a seeded database yet.
- **Group D (D1):** the anonymous redirect and the redirect after
  registration in `register_club_view`. Their existing test
  `test_register_club_view_rejects_anonymous_get` expects the landing-page
  redirect, so D needs to update it when D1 lands.
- Known flaky Group D test `test_reports_are_ordered_newest_first` (timestamp
  ties on SQLite) still fails on some runs. It isn't touched here.

## Known gaps (later phases)

Tips, the latest signal on the map, favourites, stars and the real Saved view
(5B); the notification bell (5C); join, leave, approve and transfer (6-UI);
parking pages and reports (on hold); Phase 4-wrap (on hold).
