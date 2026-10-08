# Group B — Frontend, Map & Events

## State (2026-10-05)
- Working branch: `group-b/phase-7`, cut from `origin/main` `9358c61` (PR #40).
  Everything below from this round is **uncommitted**, waiting for the
  owner's review. Nothing is pushed.
- This round (build notes: `11-phase5-7-build-notes.md`, plan:
  `10-phase7-plan.md`): the real notification bell list, the 2-hour "recent"
  tip window in Near Me and on resource pages, "Awaiting a new president"
  on `/clubs/`, and the Phase 7A event shells (display helpers, Events tab
  layout, the gated event form, "Post an event" links, dormant map event
  pins).
- **Pages are Group B's; logic is other groups'.** Group B renders and reads;
  Group D's views and functions run the club rules, Group A's models and
  `notify()` hold tips, favourites and notifications, and Group A will own
  the event backend (master plan §3). The old line here saying Group B owns
  the event backend was wrong.
- Owns the Phase 4 ranking as well as the Near Me UI, by owner decision
  (2026-09-29). `shared/01-plan.md` still lists ranking tasks 1, 2 and 5
  under Group A.
- Plans: `05-06-plan.md`, `07-pwa-and-phase6-plan.md`, `10-phase7-plan.md`
  (each one's owner-decision block overrides the rest of it). Earlier build
  notes: `05a-build-notes.md`, `06-shell-build-notes.md`,
  `08-integration-build-notes.md`.
- Phase 4 live and phone checks: `09-phase4-live-checklist.md` (not run yet).
- Please leave Group B docs to Group B (coordination item D-9).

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
type, permit and rates, but **no space counts** until Phase 8 (owner
decision; the payload still carries `total_spaces`). Every panel and resource
popup has a "Report a problem" link to Group D's report form and a disabled
favourite star. Near Me as in Phase 4. Dark mode only here.

**Sign in** (`/accounts/login/`): Group D's `StudentLoginView` with Group B's
page. The demo usernames and password are shown, as on `main` (owner
decision C1, 2026-10-05). Sign-in goes to `/map/`; sign-out (a POST from Profile) goes to the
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
disabled tip form, the latest tip from the last 2 hours if there is one
(`ranking.RECENT_TIP_WINDOW`), and an empty "Recent reports" (no author,
ever).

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
sections; signed out, a Sign in prompt (waits on Group A's favourite
helpers).

**Events** (`/events/`): Phase 7A shell. Chips All / My clubs / This week,
a search box (`?q=`), a sort (Newest first by default, master plan "newest
day first"; Soonest first) and an empty state, because Group A's `Event`
model doesn't exist yet. **Post an event** (`/clubs/<id>/events/new/`): the
full form layout with a disabled submit and no `<form method="post">`,
reachable only by members Group D's `user_can_post_events` allows (403
otherwise, 404 for a club that isn't approved). The club page and Profile
link to it only for those members. The map has dormant event-pin and
cluster code that does nothing until the payload carries events.

**Notifications** (`/notifications/`, signed in): the user's own Group A
`Notification` rows, newest first, 20 at a time, older ones loading on
scroll (`?before=<id>`, plus a plain "Load older" link), icon by type,
relative times, links only to site paths. No unread count.

**Clubs list**: clubs in Group D's succession state show "Awaiting a new
president".

**Installable app**: `/manifest.webmanifest` ("Campus Compass", starts at
`/map/`, standalone, UNCC green) and `/sw.js` (no caching; an offline page
when a page load fails), plus iOS home-screen tags on every page. Icons are
drawn by `python manage.py make_pwa_icons` into `static/icons/`.

## Waiting on other groups
- Group A: tip and favourite helper functions (owner: wait for them; Group B
  writes no `Tip` or `Favorite` rows). Until then the tip form, stars and
  Saved are shells.
- Group A: `Event`, `EventRegistration` and the event functions in
  `10-phase7-plan.md` §3.1 (A-E1 to A-E14). Until then Phase 7 is shells.
  The exact calls each shell will make: `11-phase5-7-build-notes.md` §4.
- Group D: `link_url` on the nomination notification (D-E3), and the
  event hook in `leave_club` / `remove_member` (D-E2, with Group A).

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
- **Availability bonus:** +5 `empty`, 0 `moderate`, −8 `full`, from the
  latest tip in the last 2 hours (`RECENT_TIP_WINDOW`, owner decision
  2026-10-05); 0 when there is no recent tip.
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
| 5. Tap building → zoom + panel | Done. "This week" stays a placeholder until the map payload carries events (Phase 7B). |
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
- `resources/student_views.py` — tabs (Events tab shell), profile, detail
  pages, the notification bell list.
- `resources/event_display.py`, `resources/event_forms.py`,
  `resources/event_pages.py` — Phase 7 display rules, the event form, and
  the event form page (7A shell).
- `resources/club_pages.py` — clubs list, members redirect, transfer shell,
  leave confirm, `can_see_members` (wraps D's `user_has_club_permission`).
- `resources/student_forms.py` — empty until Phase 5B's `TipForm`.
- `resources/pwa.py`, `resources/templates/resources/pwa/sw.js`,
  `static/pwa/register-sw.js`, `static/icons/`,
  `resources/management/commands/make_pwa_icons.py` — the PWA.
- `resources/templatetags/club_extras.py` — member count for the club page,
  and `{% can_post_events club as can_post %}` (Group D's rule).
- `resources/ranking.py`, `resources/management/commands/rank_nearby.py`.
- Templates: `templates/base.html`, `templates/landing.html`,
  `templates/registration/login.html`, and Group B's pages in
  `resources/templates/resources/`.
- `static/css/site.css`, `static/css/map.css`, `static/resources/map.js`,
  `static/resources/notifications.js`.
- Tests: Group B's sections of `resources/tests.py`,
  `resources/test_pwa.py`, `resources/test_phase5_ui.py` and
  `resources/test_events_ui.py`.

## Open questions for the team
- Chips are OR-combined multi-select; the mockup doesn't settle single vs multi.
- With a chip active, buildings containing nothing in that category are
  hidden. The owner decided they should stay visible but faded; that change
  is parked.
