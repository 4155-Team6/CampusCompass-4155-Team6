# Group B — Frontend, Map & Events

## State (2026-09-30)
- Working branch: `group-b/phase-6`, with `origin/main` merged in (Group D's
  PRs #37 and #38, Group C's #36). The merge is **uncommitted**, waiting for
  the owner's review. Nothing is pushed.
- On top of that merge, this branch now holds Phase 4 (Near Me), Phase 5A,
  the Phase 6 club pages wired to Group D's views, the Phase 5 page shells
  and the PWA (Phase 3 task 9). Build notes: `08-integration-build-notes.md`.
- Earlier branches, frozen and superseded by `group-b/phase-6` (not deleted):
  `group-b/phase-4` (`4883c6f`, pushed) and `group-b/phase-5a` (`5227774`).
- **Pages are Group B's; logic is Group D's** (owner decision, 2026-09-30).
  Where both groups built the same thing, Group D's view, route and form run
  and Group B's template renders them: sign-in, the report form and the club
  page with its membership actions.
- Owns the Phase 4 ranking as well as the Near Me UI, by owner decision
  (2026-09-29). `shared/01-plan.md` still lists ranking tasks 1, 2 and 5
  under Group A.
- Owns both the map/UI and the event backend + UI, per the plan revision.
  (Note: `shared/01-plan.md` §3 still says event backend sits with Group A —
  one of the two needs correcting.) **Resolved in practice**: Phase 7 shipped
  with the split `shared/01-plan.md`'s own task list actually specifies —
  Group A built tasks 1-8 (models + registration/waitlist/visibility/
  notification logic, `group-a/phase7-registration-logic`), Group B built
  tasks 9-12 (the events UI, `group-b/phase7-events-ui`,
  `11-phase7-events-ui-build-notes.md`) on top of it.
- Plans: `05-06-plan.md` (Phases 5 and 6), `07-pwa-and-phase6-plan.md` (PWA,
  integration, remaining work; its owner-decision block and R0 appendix
  override the rest of it).
- Phase 4 live and phone checks: `09-phase4-live-checklist.md` (not run yet).
- Group D's PR #38 edited this README; its facts (parking pins and report
  links on the map) are folded in below in Group B's words. Please leave
  Group B docs to Group B (coordination item D-9).

## What students see

**Nav** on every page: the four tabs Map, Events, Saved, Profile, and nothing
else. A top bar above 720px and a bottom tab bar below; `--cc-nav-height` in
`site.css` is the one height the map layout subtracts. Signing in and out
lives on Profile. Signed in, a **notification bell** sits beside the nav
(top-right; floating on phones), not in it.

**Map** (`/map/`): building, resource and Group D's parking deck/lot pins.
Chips filter resources; the Parking Amenity chip keeps the parking pins up.
Search lists matching parking under its own heading. Tapping a building opens
its panel with a "Details" link; tapping a parking pin opens a panel with its
type, permit and rates, and since Phase 8 its **simulated** availability
("N of T spaces free" + a "Simulated" tag + level), or "Availability not
tracked" when `total_spaces` is null or 0. Parking pins carry a 1-3 bar
fullness gauge. See "Phase 8" below. Every panel and resource
popup has a "Report a problem" link to Group D's report form and a disabled
favourite star. Near Me as in Phase 4. Dark mode only here.

**Sign in** (`/accounts/login/`): Group D's `StudentLoginView` with Group B's
page. The demo usernames and password Group D's view passes are **not**
shown. Sign-in goes to `/map/`; sign-out (a POST from Profile) goes to the
landing page. Test-account passwords come from Group D's seed
(`TEST_ACCOUNT_PASSWORD` in `seed_demo_data.py`); never write it in Group B
docs or pages.

**Profile** (`/profile/`): signed out, a Sign in button. Signed in: name,
"Test account", submissions this week, My clubs (with a "Manage" link where
Group D's rule allows), Clubs I registered, Register a club, Browse clubs,
Report a problem, Sign out.

**Detail pages** `/buildings/<id>/` and `/resources/<id>/`: free-text hours
only, a disabled "Save" star, and "Report a problem" →
`/reports/new/?target_type=…&target_id=…`. Resource pages also show a
disabled tip form and an empty "Recent reports" (no author, ever).

**Report a problem** (`/reports/new/`): Group D's `submit_report` and
`ReportForm`, rendered with Group B's `report_form.html`. It names the
preselected target, and shows D's submission-limit message at the cap.
Success returns to the map with D's thank-you message.

**Clubs**: `/clubs/` lists approved clubs (Group B's view). `/clubs/<id>/` is
Group D's `club_detail` rendered with Group B's page: Sign in to join /
Request to join / Join request pending / "You're <role>" with Leave club. A
**Manage** section (`#manage`) shows only to viewers Group D's
`user_has_club_permission` allows: pending requests with Approve (and a
disabled Decline), active members with Remove (never on the president's or
the viewer's own row), Add member (D's `AddMemberForm`), and for the
president a link to the transfer shell. Group B's helper pages:
`/clubs/<id>/members/` redirects to `#manage`; `/clubs/<id>/transfer/` is a
disabled shell; `/clubs/<id>/leave/confirm/` posts to D's `club_leave`.

**Saved** (`/saved/`): signed in, empty Buildings, Resources and Parking
sections; signed out, a Sign in prompt. **Events** (`/events/`): placeholder
until Phase 7. **Notifications** (`/notifications/`, signed in): a "Coming
soon" card laid out like the design reference's.

**Installable app**: `/manifest.webmanifest` ("Campus Compass", starts at
`/map/`, standalone, UNCC green) and `/sw.js` (no caching; an offline page
when a page load fails), plus iOS home-screen tags on every page. Icons are
drawn by `python manage.py make_pwa_icons` into `static/icons/`.

## Waiting on other groups
- Group A: `Tip`, `Favorite`, `Notification` (+ `create_tip`,
  `toggle_favorite`, `notify`). Until then the tip form, stars, Saved and the
  bell are shells. Interfaces: `08-integration-build-notes.md` §5.
- Group D: decline, transfer presidency, succession (D-1 to D-3). Until then
  Decline and Transfer are disabled and the succession banner never shows.

## Phase 8 — parking availability (task 3)
Built on `group-b/phase-8`, uncommitted (2026-10-21). Build notes:
`14-phase8-build-notes.md`. `resources/parking_display.py`
(`parking_availability`) turns Group A's simulated `occupied_spaces` into the
payload's `availability` key. map.js shows it on the pin (a bar gauge, plus a
title ending "(simulated)"), in the panel and in the search rows. The raw
`total_spaces`/`occupied_spaces` stay in the payload. The Saved page still
has no parking section. Coordination: Group C to seed one untracked
facility.

## Phase 12 — Directions button (task 1)
Already built by Monkpeh in `dc7fdba` (on main); verified on
`group-b/phase-13` on 2026-10-21 with no code changes. Building and resource
pages, the map's building panel, resource popup, parking panel (still there
after the Phase 8 parking changes) and Near Me rows show Google Maps and
Apple Maps walking links, iOS getting Apple first. Tier 2 in-app routes are
Phase 9 stretch. Build notes: `15-phase12-build-notes.md`.

## Phase 13 — Building access status (task 5)
Built on `group-b/phase-13`, uncommitted (2026-10-21). Build notes:
`16-phase13-build-notes.md`. `resources/access_display.py` words Group A's
`access_now` result ("Open to all until 7:30pm, 49er ID until 10pm", a
"Changes soon" label, break/holiday context) into the payload's new
`access_display` key and the detail pages' Access card
(`_access_status.html`). Shown on building pins (an icon tag per level plus
a clock for changes soon, and words in the title), the building panel,
resource popups and the resource page (the building's access), Near Me rows
(level only) and the building page (with source link). Labelled "Access",
never "Hours". The typical-hours fallback shows the level without times,
so students still never see `typical_open_time` / `typical_close_time`.
Coordination: Group C to mark the 18 `unknown` buildings `own_page` or
`not_published`.

## Phase 19 — 19f, 19g, 19h-1 (redesigned pages and sign-up)
Built on `group-b/phase-19f`, uncommitted (2026-10-22). Plan:
`17-phase19-remaining-plan.md`; build notes: `18-phase19-build-notes.md`.
- **Saved** (`/saved/`): cards for saved buildings, resources and parking
  (live access / availability pills, "Simulated" on parking, newest active
  tip with no author), type chips, Recently saved / A-Z, a mini map
  (`saved-map.js`). Shaping: `resources/saved_display.py`.
- **Report** (`/reports/new/`): search-first place picker and issue chips
  (`report-picker.js`) over Group D's unchanged form; no-JS unchanged.
- **Notifications**: rail All / Events / Clubs / Study groups / Tips with
  counts, Today / Earlier, unread tint + end dot, Mark all as read
  (`notifications/read/`). A GET still clears the bell; tips never count on
  it. Mapping: `resources/notification_display.py`.
- **Profile**: initials avatar and short intro on the new `UserAccount`
  model (migrations 0024, 0025), stats, settings card, My clubs, My events,
  `profile/intro/`. "Test account" now only for seeded accounts.
- **Study groups**: compact filter bar and session cards
  (`resources/study_display.py`, `_session_card.html`).
- **Sign-up** (`/signup/`) with a Campus Compass ID (100001+, not a 49er
  ID), restyled Log in, per-IP limits on failed log ins (10 / 15 min) and
  sign-ups (5 / hour) in `resources/auth_rate_limit.py`. **No email**:
  19h-2 (verification, reset) is not built while MP §7 keeps email out.
- Styles live in `static/css/redesign.css` (`--rd-*` aliases fall back to
  cc.css values); `base.html`, `site.css`, `theme.js` and
  `_theme_toggle.html` are untouched for Monkpeh's 19a/19b.

## Phase 4 — Near Me ranking
| Task | State |
|---|---|
| 1. Ranking function, weights in one constants block | Done. `resources/ranking.py`. |
| 2. Multi-category resources rank on their best tier | Done. |
| 3. "Near me" control on the map, using browser geolocation | Done. Button above the zoom control. |
| 4. Building selector when location is denied or unavailable | Done. The "From" menu also switches between "My location" and any building. |
| 5. Buildings excluded from ranking | Done. Only `Resource` rows are ranked; parking facilities never are. |

The formula, from the design reference:

    score = (4 − rank_tier) × 10 − walk_minutes × 1.5 + availability_bonus − closed_penalty

- **Walk minutes** use Group C's Haversine helper (`resources/utils.py`
  `distance_miles`, on `main`) at **2.5 mph** (owner decision).
- **Availability bonus:** +5 `empty`, 0 `moderate`, −8 `full`; 0 for every
  resource until the Phase 5 `Tip` model exists (`latest_availability()` is
  the hook).
- **Closed penalty:** 20 (owner confirmed), outside
  `typical_open_time`–`typical_close_time`; skipped when either is blank.
- Ties go to the nearer resource, then by name.
- Students see walk time, tier, distance and availability, never the score
  or the open/close times.
- `/api/near-me/` (`near_me` in `resources/views.py`) and
  `python manage.py rank_nearby` as before; demo script `04-ranking-demo.md`.

Still to do: the live-URL and real-phone checks in
`09-phase4-live-checklist.md`, after the owner merges.

## Phase 3 — map
| Task | State |
|---|---|
| 1. Leaflet map, OSM tiles | Done. |
| 2. Building + resource pins | Done. Sizes: building 40px, parking 34px, in-building 28px, standalone 22px. |
| 3. Icons from `Category.icon_key` | Done; unknown keys fall back to a dot. |
| 4. Hidden-pin badge | Done. See below. |
| 5. Tap building → zoom + panel | Done. Events section is a placeholder until Phase 7. |
| 6. Category chips + search bar | Done. Chips are multi-select (OR). |
| 7. Grouped, expandable results | Done. |
| 9. PWA | Built on this branch (not yet on `main`). Device checks pending. |

Bug fixes BUG-1 to BUG-3 are in `03-task1-7-bug-report.md` ("Resolution").

## How the badge works
The seed command gives in-building resources their building's exact
coordinates. `map.js` fans those out on a 14 m ring around the building so they
separate when zoomed in. At every zoom, any of a building's resource pins that
would sit under the building pin is hidden and counted in the badge. Parking
pins are separate and never counted.

## Files (Group B)
- `resources/views.py` — Group B's `map_payload` / `campus_map` / `near_me`
  (Group D's views live in the same file and are D's).
- `resources/student_views.py` — tabs, profile, detail pages, notifications.
- `resources/club_pages.py` — clubs list, members redirect, transfer shell,
  leave confirm, `can_see_members` (wraps D's `user_has_club_permission`).
- `resources/student_forms.py` — empty until Phase 5B's `TipForm`.
- `resources/pwa.py`, `resources/templates/resources/pwa/sw.js`,
  `static/pwa/register-sw.js`, `static/icons/`,
  `resources/management/commands/make_pwa_icons.py` — the PWA.
- `resources/templatetags/club_extras.py` — member count for the club page.
- `resources/ranking.py`, `resources/management/commands/rank_nearby.py`.
- `resources/parking_display.py` (Phase 8 parking availability copy/levels),
  tests in `resources/test_phase8_parking_ui.py`.
- Phase 19: `resources/saved_display.py`, `notification_display.py`,
  `profile_display.py`, `study_display.py`, `accounts.py`,
  `account_forms.py`, `account_views.py`, `auth_rate_limit.py`;
  `static/css/redesign.css`, `static/resources/saved-map.js`,
  `report-picker.js`, `profile-prefs.js`; tests `test_phase19*.py`.
- Templates: `templates/base.html`, `templates/landing.html`,
  `templates/registration/login.html`, and Group B's pages in
  `resources/templates/resources/`.
- `static/css/site.css`, `static/css/map.css`, `static/resources/map.js`.
- Tests: Group B's sections of `resources/tests.py`, and
  `resources/test_pwa.py`.

## Open questions for the team
- Chips are OR-combined multi-select; the mockup doesn't settle single vs multi.
- With a chip active, buildings containing nothing in that category are
  hidden. The owner decided they should stay visible but faded; that change
  is parked.
