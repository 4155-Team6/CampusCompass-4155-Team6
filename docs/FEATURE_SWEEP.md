# Feature sweep of `main` (read-only)

Taken on 2026-10-23 from `main` at `b16451d`, for the 9 Nov feature freeze. Nothing in the app, tests, templates or migrations was changed to produce this; it is one file on a docs-only branch.

**How it was made.** Every URL was walked from the live URL configuration. Each GET route was requested as a visitor, an outsider student, a plain club member, an Officer, the club's President and an admin against a throwaway seeded database, so the "who can use it" column is measured, not assumed. Tests were counted by searching for each URL name. Templates, CSS classes and module-level Python names were checked for references. The plan (`docs/pipeline/shared/01-plan.md`, revisions 2, 3 and 3.1), the README and `docs/setup.md` were read in full. A production-like start (DEBUG off, the `render.yaml` variable names, `PORT` set) was run against throwaway SQLite and Postgres databases.

**What this could not check.**
- The project requirements and the user stories are not in the repo; the build plan is the only requirements document here, so "the plan" below means that. Please compare this against your Project docs and tell me any story that the plan does not cover.
- The Render dashboard and logs, the live site and whether the parking cron job is deployed.
- Anything that needs a real browser beyond the Playwright passes done with each earlier change.

## 1. Summary

| Area | Pages | Done | Partly | Missing |
|---|---|---|---|---|
| Resources and map | 3 (+1 JSON) | 7 | 1 | 3 |
| Parking | 0 (map panel only) | 3 | 1 | 0 |
| Tips and reports | 1 (+3 POST, 1 JSON) | 4 | 1 | 0 |
| Notifications | 1 (+1 POST, 1 JSON) | 3 | 2 | 1 |
| Events and calendar | 7 (+9 POST) | 5 | 1 | 1 |
| Clubs | 5 (+11 POST) | 6 | 0 | 1 |
| Study sessions | 2 (+1 JSON) | 5 | 0 | 2 |
| Friends | 1 (+4 POST) | 1 | 0 | 0 |
| Profile and accounts | 7 (+1 POST) | 3 | 0 | 1 |
| Admin | 23 (22 model lists + analytics) | 2 | 0 | 0 |
| PWA and offline | 0 (manifest, service worker) | 2 | 0 | 1 |
| Error pages | 5 templates + offline page | 1 | 0 | 0 |
| Demo data and deployment | 0 (commands) | 2 | 2 | 1 |
| **Total** | 27 pages, 29 POST actions, 8 JSON/other, 144 admin routes | **44** | **8** | **11** |

Counts come from 63 requirement rows in section 5. "Pages" counts routes that render a page for a person; POST actions and JSON endpoints are in brackets. Tests: 2,236 collected (90 `test_*.py` files plus `tests.py`); 28 migrations.

## 2. Fix before freeze (ranked by risk, then effort)

| # | What | Why it matters | Effort |
|---|---|---|---|
| 1 | **Render deploy of `main` times out at startup** ("no open ports detected") | The demo has to be live. The start command is fine (`gunicorn` binds `0.0.0.0:$PORT` by default), nothing runs at import time, no dependency changed in 16 merges, and a production-like run starts in 0.3 s on SQLite and on Postgres. So the cause is on the Render side. Need the deploy log lines around startup, the dashboard Start Command and the service's `PORT`, `GUNICORN_CMD_ARGS` and `WEB_CONCURRENCY` values | Unknown until the log is read |
| 2 | **Crowding in the demo expires about 3 hours after seeding** | Seeded availability tips are created once and never re-based. After seeding, 60 are live; after 3 hours 12. A redeploy to an existing database does not refresh them. The Near Me availability bonus, the crowd dot and the Not full filter then show almost nothing at demo time. Fix: re-base seeded availability tips on each seed run, or extend `roll_demo_dates` | S |
| 3 | **Nothing schedules `send_session_reminders` or `complete_past_events`** | Study session reminder notifications never fire in production, and ended registrations only flip to completed when someone opens My events. Only the parking job has a cron entry (on a paid plan). Options: run them from the same once-a-day request hook as the demo roll, or document them as manual | S to M |
| 4 | **Parking numbers only move if the paid cron job exists** | `render.yaml` puts `step_parking_occupancy` on a `starter` cron beside a free web service. Confirm it is deployed; if not, parking is static and the "simulated" figures look frozen | XS to check |
| 5 | **README is out of date** | It says "Phase 1 complete", lists most features as Planned and cites Postgres 15 (plan: 18). Freeze week includes a README and a clean-clone check | S |
| 6 | **Six POST views have no view-level test** | `event_invite`, `event_invite_accept`, `event_invite_decline`, `event_reactivate`, `event_attendee_admit`, `club_pass_nomination`. Their logic is tested; the views are not | S |
| 7 | **CI does not run `makemigrations --check`** | A forgotten migration would pass CI. One line in `ci.yml` | XS |
| 8 | **Seed has no favourites** | The Saved page and the admin favourites analytics are empty in a fresh demo. Seed a few for the demo accounts | XS |
| 9 | **Decide `DEMO_MODE` for Render** | Not set in `render.yaml`, so the daily date roll is off; events roll only when a deploy runs `build.sh`. A free service that sleeps for a week serves stale dates | XS |
| 10 | **Housekeeping** | `postable_clubs` is still computed on every Events page (one wasted query) and used nowhere; `ALREADY_REQUESTED`, `CALENDAR_SOURCE_URL` (and its 2025-26 TODO) and `FACILITY_ID_HOURS` are unused; 17 likely-dead and 12 unconfirmed CSS classes; "Explore" in 6 code comments; `TRUSTED_PROXY_HOPS` is not in `docs/setup.md` | S |

## 3. Cut or park

- **Phase 16: walk-in presence (task 9).** Not started, and not built on purpose: its five design questions in the plan (who can see you, how long it lasts, where it shows, what the row is, the limits) are unanswered. Bookable study rooms (tasks 1 to 8) are done; see the inventory below.
- **Off-campus search.** Was in the stack table and README with no code and no task; removed from the docs.
- **Phase 9 stretch:** offline caching, Web Push, in-app routes, walking ETA, edit history, Center City. None started; the plan says not to start them.
- **Board-only features never built:** Club website link (needs a `Club` field), "Add all to calendar", the live Preview and "Good to know" cards on Post event, the "Name is free" check on Club register, "Member since" on My clubs, the "Show 12 more" button, the Rust avatar color (the model has Gray).
- **Password reset and email verification.** Not in the plan (no email). Park, but say so on the poster: sign-up trusts any `@charlotte.edu` address.
- **`seed_demo --refresh`.** Superseded by `roll_demo_dates`; update the plan text instead of building it.
- **Atkins and Cone "49er ID only" state.** The data (`FACILITY_ID_HOURS`) exists but is never read. Either wire it up (M) or delete it.

## 4. Inventory by area

Access was measured by requesting each GET route as: visitor (not signed in), student (no role in the sample club), plain member, Officer, President and admin. "Tests" is files / references that name the route; **none** means no test reaches the route by name. A count of 1 can be a link check rather than a test of the action: the one reference to `event_invite_accept` only checks that its form action appears on My events, which is why it is listed among the six untested POST views in section 2.

### Resources and map

| Route | Who can use it | Main actions | Tests (files / refs) |
|---|---|---|---|
| `/map/` (`map`) | Everyone (no sign-in) | Leaflet map of buildings, resources, parking and event pins; category chips, search, Near me, Not full chip; panels for tips, access, directions; JS-off place list | 19 / 74 |
| `/api/near-me/` (`near_me`) | Everyone; 400 without lat/lng or building | JSON ranked resources (`?lat&lng` or `?building`, `category`, `hide_full`) | 5 / 13 |
| `/buildings/<pk>/` (`building_detail`) | Everyone (no sign-in) | Building page: access status, tabs (overview, hours, events, reports), tips, favourite, directions, report, crowd dot | 18 / 34 |
| `/resources/<pk>/` (`resource_detail`) | Everyone (no sign-in) | Resource page: tips card with votes, availability banner and crowd dot, hours, events here, showtimes, directions, report | 13 / 28 |

### Tips and reports

| Route | Who can use it | Main actions | Tests (files / refs) |
|---|---|---|---|
| `/api/tips/feed/` (`tips_feed`) | Everyone (no sign-in) | JSON feed of active tips (filters by type, building, resource; cursor paging) | 1 / 5 |
| `/resources/<pk>/tip/` (`submit_tip`) | Signed-in students (POST) | Post a tip on a resource (type, availability signal, expiry) | 3 / 9 |
| `/buildings/<pk>/tip/` (`submit_building_tip`) | Signed-in students (POST) | Post a tip on a building | 2 / 5 |
| `/tips/<pk>/vote/` (`tip_vote`) | Signed-in students (POST) | Confirm / resolved vote, clear vote (author's resolve is immediate; 10 votes resolve) | 6 / 24 |
| `/reports/new/` (`report_new`) | Signed-in students | Report incorrect information about a building, resource or parking lot (feeds the admin queue) | 7 / 35 |

### Notifications

| Route | Who can use it | Main actions | Tests (files / refs) |
|---|---|---|---|
| `/notifications/` (`notifications`) | Signed-in students | Updates list (20 per page, Load older), new-since-last-visit tint; opening it marks the bell seen | 6 / 27 |
| `/api/notifications/summary/` (`notifications_summary`) | Signed-in students; 401 JSON for visitors | Unread count and newest updates for the bell and live toasts (polled by notify-live.js) | 1 / 1 |
| `/notifications/read/` (`notifications_mark_read`) | Signed-in students (POST) | Mark the bell seen | 1 / 6 |

### Events and calendar

| Route | Who can use it | Main actions | Tests (files / refs) |
|---|---|---|---|
| `/events/` (`events`) | Everyone (no sign-in) | Filter rail (search, type, clubs multi-select, past, sort), list / week / month views, Post event button, My events link | 13 / 32 |
| `/events/<pk>/` (`event_detail`) | Everyone; members-only, friends-only and unlisted events 404 for others | Event page: register, waitlist, unregister, calendar links, share link, officer manage (cancel, reactivate, remove, admit), session invites | 15 / 23 |
| `/events/<pk>/calendar.ics` (`event_ics`) | Everyone who can see the event | Download .ics | 3 / 8 |
| `/events/<pk>/register/` (`event_register`) | Signed-in students (POST) | Register / join waitlist (overlap warning, members-only and removal rules) | 5 / 11 |
| `/events/<pk>/unregister/` (`event_unregister`) | Signed-in students (POST) | Leave; promotes the first waitlisted person | 4 / 7 |
| `/events/<pk>/invite/` (`event_invite`) | Session host (POST) | Invite a friend to a study session | **none** |
| `/events/<pk>/invite/accept/` (`event_invite_accept`) | Invited student (POST) | Accept a session invite | 1 / 1 |
| `/events/<pk>/invite/decline/` (`event_invite_decline`) | Invited student (POST) | Decline a session invite | **none** |
| `/events/<pk>/edit/` (`event_edit`) | Officers with the event permission, or the session host; 403 for everyone else, admin included | Edit a club event or a session | 6 / 9 |
| `/events/<pk>/cancel/` (`event_cancel`) | Same as edit (POST) | Cancel; notifies every registrant | 3 / 9 |
| `/events/<pk>/reactivate/` (`event_reactivate`) | Event manager (POST) | Reactivate an archived or cancelled event | **none** |
| `/events/<pk>/attendees/<user_id>/remove/` (`event_attendee_remove`) | Event manager (POST) | Remove an attendee (cannot re-register) | 1 / 1 |
| `/events/<pk>/attendees/<user_id>/admit/` (`event_attendee_admit`) | Event manager (POST) | Admit someone past capacity | **none** |
| `/events/new/` (`event_create_pick`) | Signed-in students; explanation if no club role can post | One create-event page with a club picker (`?club=` preselects; one club is fixed); chips and a Members only switch | 6 / 11 |
| `/clubs/<club_id>/events/new/` (`event_create`) | Officers whose role can post for that club; 403 for others | Create a club event for one club (older URL, kept) | 6 / 14 |
| `/events/mine/` (`my_events`) | Signed-in students | Upcoming / Hosting / Past / Waitlist tabs, month, Clubs I can post for; also flips ended registrations to completed | 4 / 10 |

### Clubs

| Route | Who can use it | Main actions | Tests (files / refs) |
|---|---|---|---|
| `/clubs/` (`club_list`) | Everyone (no sign-in) | Clubs home: search, interest chips, Featured this week, All clubs sorted by next event, Join / Joined / Requested | 10 / 25 |
| `/clubs/<club_id>/` (`club_detail`) | Everyone for approved clubs; the submitter sees their pending club | Club page tabs About / Events / Announcements / Members / Manage (Manage only with a role flag), Officer view card | 11 / 42 |
| `/clubs/register/` (`club_register`) | Signed-in students | Register a club (one name field), steps, your pending requests | 4 / 15 |
| `/clubs/<club_id>/join/` (`club_join`) | Signed-in students (POST) | Request to join | 4 / 10 |
| `/clubs/<club_id>/leave/` (`club_leave`) | Members (POST) | Leave, or withdraw a request; a president leaving starts succession | 3 / 8 |
| `/clubs/<club_id>/leave/confirm/` (`club_leave_confirm`) | Active members; others redirect to the club page | Confirm page (president warning and Transfer link) | 3 / 8 |
| `/clubs/<club_id>/members/` (`club_members`) | Redirect | Old members URL, redirects to the Manage tab | 1 / 1 |
| `/clubs/<club_id>/members/add/` (`club_add_member`) | Role flag can_manage_members (POST); 403 otherwise | Add a member directly | 4 / 7 |
| `/clubs/<club_id>/members/<user_id>/approve/` (`club_approve_member`) | Role flag can_approve_members (POST) | Approve a join request | 3 / 6 |
| `/clubs/<club_id>/members/<user_id>/decline/` (`club_decline_member`) | Role flag can_approve_members (POST) | Decline a join request | 3 / 5 |
| `/clubs/<club_id>/members/<user_id>/remove/` (`club_remove_member`) | Role flag can_manage_members (POST) | Remove a member | 2 / 5 |
| `/clubs/<club_id>/announcements/` (`club_post_announcement`) | Role flag can_post_announcements (POST) | Post an announcement (members or public) | 3 / 5 |
| `/clubs/<club_id>/info/` (`club_edit_info`) | Role flag can_edit_club_info (POST) | Edit category, description, contact email, meeting info | 2 / 7 |
| `/clubs/<club_id>/transfer/` (`club_transfer`) | President only; 403 for others | Pick the next president | 5 / 13 |
| `/clubs/<club_id>/transfer/submit/` (`club_transfer_submit`) | President only (POST) | Hand the presidency over (the outgoing president becomes a member) | 4 / 7 |
| `/clubs/<club_id>/nomination/accept/` (`club_accept_nomination`) | The nominated member (POST) | Accept a presidency nomination after succession | 2 / 3 |
| `/clubs/<club_id>/nomination/pass/` (`club_pass_nomination`) | The nominated member (POST) | Pass the nomination to the next member | **none** |

### Study sessions

| Route | Who can use it | Main actions | Tests (files / refs) |
|---|---|---|---|
| `/study/` (`study`) | Everyone (no sign-in) (friends-only sessions only to the host and friends) | Session cards, filters (search, course tag, mode, building, when, open seats, friends), Your sessions panel, Host a session | 9 / 31 |
| `/study/suggest/` (`study_suggest`) | Everyone (no sign-in) | JSON suggestions for the search box (course tags, buildings, titles; max 8) | 2 / 6 |
| `/study/new/` (`session_create`) | Signed-in students | Host a study session (mode, visibility, course tag, link, capacity) | 6 / 20 |

### Friends

| Route | Who can use it | Main actions | Tests (files / refs) |
|---|---|---|---|
| `/friends/` (`friends`) | Signed-in students | Find people, pending requests, friend list | 6 / 17 |
| `/friends/request/` (`friend_request`) | Signed-in students (POST) | Send a request | 2 / 2 |
| `/friends/<user_id>/accept/` (`friend_accept`) | Addressee (POST) | Accept | 2 / 2 |
| `/friends/<user_id>/decline/` (`friend_decline`) | Addressee (POST) | Decline | 1 / 1 |
| `/friends/<user_id>/remove/` (`friend_remove`) | Either friend (POST) | Remove a friend | 2 / 2 |

### Profile and accounts

| Route | Who can use it | Main actions | Tests (files / refs) |
|---|---|---|---|
| `/` (`landing`) | Everyone (no sign-in) | Home page (links into the app) | 4 / 4 |
| `/accounts/login/` (`login`) | Everyone (no sign-in) | Sign in (10 failed tries per address per 15 minutes, then a 429 page); demo accounts shown | 22 / 46 |
| `/signup/` (`signup`) | Visitors (signed-in users redirect to Profile) | Create an account (charlotte.edu or uncc.edu email; 5 per address per hour) | 1 / 17 |
| `/accounts/logout/` (`logout`) | Signed-in students | Sign out | 6 / 11 |
| `/profile/` (`profile`) | Everyone (no sign-in) (visitors see a sign-in prompt) | Profile card, My clubs preview, My events preview, shortcuts, Clubs I registered, theme | 13 / 48 |
| `/profile/edit/` (`profile_edit`) | Signed-in students | Edit intro: avatar color cards and a bio with counter | 2 / 20 |
| `/profile/clubs/` (`my_clubs`) | Signed-in students | My clubs with I lead / Member / Pending filters and paging | 4 / 22 |
| `/saved/` (`saved`) | Everyone (no sign-in) (visitors see a sign-in prompt) | Saved places, tips and parking | 5 / 13 |
| `/favorites/toggle/` (`favorite_toggle`) | Signed-in students (POST) | Save / unsave a building, resource or parking lot | 2 / 8 |

### PWA and offline

| Route | Who can use it | Main actions | Tests (files / refs) |
|---|---|---|---|
| `/manifest.webmanifest` (`pwa_manifest`) | Everyone (no sign-in) | Web app manifest | 1 / 4 |
| `/sw.js` (`service_worker`) | Everyone (no sign-in) | Service worker: network only, shows the offline page when a page load fails; versioned | 2 / 8 |

### Parking

No parking-specific pages: parking lots are pins and panels on `/map/`, can be saved (`favorite_toggle`) and reported (`/reports/new/`), and the Not full filter hides a lot with no space free. Data: `ParkingFacility` (29 seeded, all tracked). Commands: `step_parking_occupancy` (cron). Display rules: `parking_display.py` (plenty / filling up / nearly full, "Full" at zero free, "not tracked" when `total_spaces` is empty).

### Admin

Only staff can reach `/admin/`: a student, a plain member, an Officer and a President (all non-staff) get the login redirect. The 144 admin routes are mostly Django's own, for 22 model lists: Group, User and 20 app models (Category, Building, Resource, ParkingFacility, Report, Club, ClubRole, ClubAnnouncement, ClubMembership, Friendship, Tip, TipVote, Favorite, Notification, NotificationState, StudentProfile, CalendarPeriod, Event, EventRegistration, Screening). `BuildingAccessWindow` is edited inline on a Building; `ProfileDetails` and `CampusIdCounter` have no admin. One custom page: `/admin/analytics/favorites/` (tested in `test_phase8`). Note a superuser is not a club officer: an admin gets 403 on a club's event edit and Manage actions and must use the Django admin instead.

### Error pages

`404.html`, `403.html`, `500.html` (plain HTML, no template tags), `403_csrf.html` (plain HTML), `registration/rate_limited.html` (429), and the offline page inside `sw.js`. All covered by `test_phase20l_error_pages.py`. With `DEBUG` on Django's own technical pages still show.

### Management commands

`seed_demo [--full]`, `check_seed_drift`, `roll_demo_dates [--dry-run]`, `step_parking_occupancy`, `send_session_reminders`, `complete_past_events`, `rank_nearby <building>`, `make_pwa_icons`. Only `seed_demo --full` and `roll_demo_dates` run on deploy (`build.sh`); only `step_parking_occupancy` has a scheduled job.

## 5. Requirements and plan, one row each

D = done, P = partly done, M = missing. Phase references are to `01-plan.md`.

| Area | Plan | Requirement | Status | Evidence or what is missing |
|---|---|---|---|---|
| Resources and map | Ph 3 | Leaflet map with building, resource and parking pins, badge counts, panel, category chips, search grouped under buildings | Done | `/map/`; `map.js`; many tests (`test_phase19e_explore`, `tests.py`). Needs the Leaflet CDN; the JS-off list is the fallback |
| Resources and map | Ph 4 | Near Me ranking (tier, walk minutes, availability, closed penalty; buildings excluded; best tier wins) | Done | `ranking.py`, `/api/near-me/`, `rank_nearby` command; tests incl. the worked example |
| Resources and map | Ph 4 | Near me control and manual building selector when location is denied | Done | `map.js` startNearMe / nearMeFromBuilding |
| Resources and map | Ph 11 | Near Me category filter, saved results | Done | client-side in `map.js`; the new Not full filter also applies |
| Resources and map | Ph 12 | Directions button (Google / Apple, no API key) | Done | `directions.py`; buttons on map panels, detail pages and Near Me rows |
| Resources and map | Ph 13 | Building access and open-now (windows, breaks, holidays, changes-soon, ranking penalty only when restricted) | Partly | Built and tested (`access.py`, 135 windows, 10 periods). Gaps: `FACILITY_ID_HOURS` (Atkins ID-only hours) is defined but never read; `CALENDAR_SOURCE_URL` still names the 2025-26 page (TODO in `access_schedule_data.py`) |
| Resources and map | Ph 7/11 | Event pins limited to the coming week, past events behind a toggle, building and resource pages list their events | Done | `map_payload` (7-day window); `Event.building`, `Event.resource` |
| Resources and map | Ph 18 | Showtimes on the Student Union Theater | Done | `Screening` (126 seeded), rolled by `roll_demo_dates` |
| Resources and map | Plan §2 | Off-campus search | Cut | Had no code and no phase task; removed from the README and the plan's stack table |
| Resources and map | Ph 9 | In-app walking routes / walking ETA from a routing API | Missing | Stretch, not started (Directions hand-off exists) |
| Resources and map | Ph 9 | Edit history on resources; Center City campus | Missing | Stretch / out of scope, not started |
| Parking | Ph 2 | ParkingFacility model, seeded decks and lots, admin with map widget | Done | 29 lots seeded, all tracked; admin registered |
| Parking | Ph 8 | Simulation command, every figure labelled simulated, untracked shows 'not tracked' | Done | `step_parking_occupancy`, `parking_display.py`, tests |
| Parking | Ph 8 | Numbers visibly move in production | Partly | Only if the Render cron job exists: `render.yaml` defines it on the paid `starter` plan next to a free web service. Not verifiable from the repo |
| Parking | Ph 8 | Parking pins and panel, favourite and report a lot, Not full hides a lot with no space free | Done | `map.js`; `parking_availability()['full']` |
| Tips and reports | Ph 5/10 | Tips with types, expiry, confirm / resolved votes, 10-vote resolve, filter by type, counts on pins | Done | `tips.py`, `tip_display.py`, `tip-votes.js`; Phase 10 and 20c-20g tests |
| Tips and reports | Ph 5 | Availability tips feed Near Me; crowd dot and Not full filter read the same live tip | Done | `crowd.py` is the single reader (ranking, payload, filter, detail pages) |
| Tips and reports | Ph 5/10 | Reports with admin queue, filters by target type and status, stale flag, contacts and mailto link | Done | `ReportAdmin` (`list_filter`, `stale`, `contact_email_link`); the app sends no email |
| Tips and reports | Ph 5 | Rate limit of 25 submissions per 7 days; per-IP login and sign-up limits | Done | `rate_limit.py` (DB rows); `auth_rate_limit.py` (cache counters, per process) |
| Tips and reports | Ph 15 | Demo crowding stays current | Partly | Seeded tips are created once and never re-based: 60 availability tips are live right after seeding, 12 after 3 hours. A deploy to an existing database does not refresh them |
| Notifications | Ph 5 | Notification model and Updates list, newest first | Done | `notifications` page, `Notification` (60 seeded) |
| Notifications | Ph 5 | Older notifications load on scroll | Partly | 'Load older' is a plain link (documented decision for no-JS), not an infinite scroll |
| Notifications | Ph 11 | Unread badge, tips never mixed into Updates; live toasts | Done | `notifications_seen_at`, `notify-live.js`, `toasts.js` |
| Notifications | §7 | In-app only, no email | Done | Consistent with plan §7: only `mailto:` links exist; `send_mail` is never called |
| Notifications | Ph 14 | Study session reminders | Partly | `send_session_reminders` exists and is tested, but nothing schedules it (not in `render.yaml`, `build.sh` or any hook) |
| Notifications | Ph 9 | Web Push | Missing | Stretch, not started |
| Events and calendar | Ph 7 | Events, registration, waitlist with promotion, overlap warning, members-only, cancel notifies, removal rules | Done | `events.py`, `event_views.py`, large test suites |
| Events and calendar | Ph 7 | Ended registrations flip to completed | Partly | Done lazily by `complete_past_events()` only when someone opens My events; no scheduler, so rows read 'registered' elsewhere until then |
| Events and calendar | Ph 7/11 | Events tab: list, week and month views, filters, sort, club multi-select with Mine tags | Done | `events_list`, `events-club-filter.js` |
| Events and calendar | Ph 11 | Add to calendar: .ics and Google link | Done | `calendar_links.py`, `event_ics` |
| Events and calendar | Ph 7/20k | Create / edit forms gated by role; one create page with club picker, chips and switch | Done | `event_create_pick`, `event_create`, `event_edit`; server-side 403 |
| Events and calendar | Ph 7/20k | A student's own events: upcoming, hosting, past, waitlist, invites | Done | `my_events` |
| Events and calendar | Board | 'Add all to calendar' on My events | Missing | Board-only; needs a new multi-event .ics endpoint |
| Clubs | Ph 6 | Register, approve (admin), reject with reason, unique names, president role | Done | `register_club`, `ClubAdmin`; tests |
| Clubs | Ph 6 | Roles, join requests, add / approve / remove / leave, voluntary transfer, succession, admin force-transfer | Done | `clubs.py`; `test_club_succession`, `test_club_membership` |
| Clubs | Ph 17 | Announcements with pinning, audience, notifications, permission flag | Done | `announcements.py` |
| Clubs | Ph 18 | Clubs home: search, interests, Featured this week, paging, Join / Joined / Requested | Done | `club_pages.club_list` |
| Clubs | Ph 18 | Club page with tabs and Manage tab gated per role flag (403 without it) | Done | `test_phase18_role_matrix`, `test_phase18_manage_tab` |
| Clubs | Board | Club website link on the club page | Missing | No `website` field on `Club`; needs a model change |
| Clubs | Ph 18 | My clubs with filters; register page steps and pending list | Done | `my_clubs`, `club_register` |
| Study sessions | Ph 14 | Club-less sessions: modes, visibility, course tag, https link, capacity, waitlist | Done | `StudySessionForm`, `session_create` |
| Study sessions | Ph 14 | Study page: search, filters, suggestions, forgiving course match, Your sessions | Done | `study_list`, `study-suggest.js`, Phase 20j and 20n tests |
| Study sessions | Ph 14 | Invite a friend; share link; friends-only invisible to others | Done | `event_invite*`, `Copy link`, `visible_events_for`. The three invite views have no view-level test |
| Study sessions | Ph 14 | 'N studying now, M coming up' on a building; friend check-in rule | Done | `session_counts_for_building`, `visible_checked_in_attendees` |
| Study sessions | Ph 14 | Near Me friend bonus | Done | `FRIEND_REGISTERED_BONUS` |
| Study sessions | Ph 16 | Bookable study rooms (StudyRoom, RoomBooking, RoomBlock) | Done | A booked slot is a study session hosted by the first booker, with host handover, join from the slot grid, Move, My study rooms, staff blocks and host reassignment (`rooms.py`, `room_rules.py`, `room_views.py`, `static/resources/rooms.js`). Two slots in a row at most, three active bookings, no two hosted rooms at once. No-overlap constraint on PostgreSQL. Atkins' hours come from its structured typical hours (7 AM to 10 PM), not the library's 2 AM close, which is only text (see `docs/setup.md`, Study rooms) |
| Study sessions | Ph 16 | Walk-in 'studying here now' presence (task 9) | Missing | Not started on purpose: blocked on five unanswered design questions in the plan. Booked rooms are not added to the 'studying now' count either |
| Friends | Ph 14 | Friend requests, accept, decline, remove, search, friends page, notifications | Done | `friends.py`, `friends_page` |
| Profile and accounts | Ph 5 | Sign in, sign up, seeded fictional test accounts | Done | `login`, `signup` (charlotte.edu / uncc.edu emails); 11 of 41 seeded users can sign in |
| Profile and accounts | Ph 5/20 | Profile, edit intro, My clubs and My events previews, theme toggle | Done | `profile`, `profile_edit`, `theme.js` |
| Profile and accounts | Ph 5 | Favourites (resources, buildings, parking) and a saved view | Done | `saved`, `favorite_toggle`. The seed creates no favourites, so the page and the admin analytics start empty |
| Profile and accounts | Plan | Password reset, email verification | Missing | Not built and not in the plan (no email). Signing up with any @charlotte.edu address is unverified |
| Admin | Ph 2-8 | Every model in the Django admin; click-a-map coordinates; approvals; report queue | Done | 22 model lists in the Django admin, `CalendarPeriod` editable by staff |
| Admin | Ph 8 | Most-favourited analytics page | Done | `/admin/analytics/favorites/` (`test_phase8`) |
| PWA and offline | Ph 3 | Installable web app (manifest, icons, service worker) | Done | `pwa.py`, `/manifest.webmanifest`, `/sw.js` |
| PWA and offline | Ph 9 | Offline page when a page load fails | Done | Inline page in `sw.js`, versioned |
| PWA and offline | Ph 9 | Offline caching of pages and data | Missing | Stretch; the worker deliberately caches nothing |
| Error pages | Ph 12+ | 404, 403, 500, form-timed-out and rate-limited pages in plain words | Done | `templates/404.html` ... `registration/rate_limited.html`; `test_phase20l_error_pages` |
| Demo data and deployment | Ph 15 | `seed_demo --full`: 54 buildings, 48 clubs, 214 events, 132 tips, 18 reports; idempotent; drift check | Done | `seed_demo`, `check_seed_drift` |
| Demo data and deployment | Ph 15 | `--refresh` to re-base times | Partly | No such option; `roll_demo_dates` (run by `build.sh`, optionally daily) covers events and showtimes but not tips |
| Demo data and deployment | Ph 3/E | Live on Render | Partly | The latest deploy of `main` built but timed out at startup ('no open ports'). Local production-like runs on SQLite and Postgres start in 0.3 s; the cause is not in the code and needs the Render log |
| Demo data and deployment | Ph E | Lint, tests and checks in CI | Done | `ci.yml`: black, ruff, `manage.py check`, pytest. No `makemigrations --check` step |
| Demo data and deployment | §5/§12 | README current, clean-clone check, release tag | Missing | README still says 'Phase 1 complete' and lists most features as Planned; no release tag yet |

### Where the build and the plan disagree

- **Email.** Plan section 7 puts "email of any kind" out of scope and says notifications are in-app only. The build agrees: the app collects an email at sign-up but never sends one; the only email feature is a `mailto:` link in the admin report queue and on club pages. No conflict, but there is no password recovery as a result.
- **Sign-up domain.** The plan keeps student ID verification out of scope. Phase 19h added a domain check (`charlotte.edu`, `uncc.edu`) that the plan does not mention; it checks the text only, with no verification.
- **Nav.** Plan Phase 18 lists Explore, Clubs, Events, Saved, Profile. The app has Resources (renamed from Explore in Phase 20f), Clubs, Events, **Study groups**, Saved, Profile. Friends is not in the nav; it is a button on the Study page.
- **Notification scroll.** Plan Phase 5 says older notifications load on scroll; the build uses a "Load older" link on purpose (works without JavaScript).
- **Demo generator.** Plan Phase 15 asks for a `--refresh` option; it was replaced by `roll_demo_dates`, which does not cover tips.
- **Parking in production.** Plan Phase 8 says the simulation runs against the live site; `render.yaml` needs a paid cron service for that.
- **Off-campus search.** The plan's stack table listed an external key for it; nothing used it, and the row is now removed.
- **Stack.** README says PostgreSQL 15+, the plan says 18.
- **Where the plan was updated.** Explore to Resources (note in Phase 11), tip confirm extension 30 minutes (Phase 10).

## 6. Leftovers

**Dead or unlinked.** No unreferenced templates and no unreferenced CSS or JS files. `403_csrf.html` is found by Django by name (only tests mention it, which is expected).

**Unused CSS classes** (no reference in templates, scripts or views; "likely" means removed earlier and now orphaned):
- likely dead: `cc-carousel`, `cc-carousel-buttons`, `cc-round-button`, `cc-section-head`, `cc-feature*` (6), `cc-interest*` (4) from the removed Clubs carousel and tiles; `cc-more-clubs` (old "Show more clubs"); `cc-post-menu` (old Post event dropdown); `cc-club-role` (old shared club card).
- unconfirmed (may be built from a variable): `cc-ico--food`, `cc-ico--rest`, `cc-coming-soon`, `cc-notify-head`, `cc-notify-row`, `cc-star-note`, `cc-tip-body`, `cc-title-row`, `cc-form-error`, `cc-popup-actions`, `cc-popup-link`, `cc-vote`.

**Unused Python.**
- `postable_clubs` and `_clubs_user_can_post_for` in `event_views.py`: computed on every Events page (a query) and not read by any template since Post event became one button.
- `ALREADY_REQUESTED` (`clubs.py`), `CALENDAR_SOURCE_URL` (`access_schedule_data.py`, with a TODO that it names the 2025-26 page), `FACILITY_ID_HOURS` (`service_hours_data.py`).

**TODO / FIXME.** One: the `CALENDAR_SOURCE_URL` TODO above.

**Feature flags and settings.** `DEMO_MODE` and `DEMO_AUTO_ROLL` (off unless set; not in `render.yaml`). `ALLOWED_EMAIL_DOMAINS` works but is a constant, not an environment variable. `TRUSTED_PROXY_HOPS` is read from the environment (default 1 on Render) and is not documented. No setting was found that has no effect, apart from the constants above.

**Stale "Explore" wording.** No user-facing label says Explore. Six code comments do (`map.html`, `_tip_votes.html`, `base.html`, `tip-votes.js`, `map.js`, `resource_map.js`); `docs/redesign/*` file names keep the board names.

**Config that differs between `render.yaml` and the code.**
- The web service is free, the cron job is `starter` (paid). Only the parking command is scheduled; reminders and completion are not.
- `DEMO_MODE` is not set, so the daily roll hook is off.
- `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` are `sync: false` (set by hand); the code falls back to `RENDER_EXTERNAL_HOSTNAME` for the host.
- `PYTHON_VERSION` is `3.12.13` on Render and `3.12` in `.python-version` and CI.
- Rate-limit counters for login and sign-up live in local memory, per process: they reset on every deploy and when the free service sleeps, and each worker counts alone. The 25-per-week submission limit counts database rows and is exact.
- Uploaded photos live on Render's ephemeral disk and vanish on redeploy (`docs/setup.md` says to commit seed photos instead).

## 7. The five professor features

| Feature | Pages and endpoints | Commands for the demo |
|---|---|---|
| **Interactive map** | `/map/` (pins, badges, panels, chips, search, Near me, Not full), `/buildings/<id>/`, `/resources/<id>/`; JS-off list at `/map/` | `python manage.py seed_demo --full` then `python manage.py check_seed_drift` |
| **Near Me ranking** | The Near me button on `/map/`; `/api/near-me/?lat&lng` or `?building=`; `/resources/<id>/` for the inputs | `python manage.py rank_nearby Atkins --category Food --limit 5` prints each score's inputs; `ranking.py` holds every weight in one block |
| **Tips and availability** | Tip forms and votes on `/resources/<id>/` and `/buildings/<id>/`; `/api/tips/feed/`; crowd dot; `/map/?hide_full=1` | `Tip.objects.active()` in `manage.py shell` shows what is live; see the crowding note below |
| **Saved, reports, accounts** | `/signup/`, `/accounts/login/`, `/profile/`, `/profile/edit/`, `/saved/`, `/reports/new/`; admin queue at `/admin/resources/report/` (filters, stale flag, contact link) | Demo accounts `test-0001` and similar (password shown on the login page) |
| **Clubs, events, study sessions** | `/clubs/`, `/clubs/<id>/` (Manage tab by role), `/events/`, `/events/new/`, `/events/mine/`, `/study/`, `/study/new/`, `/friends/` | `roll_demo_dates --dry-run`, `send_session_reminders`, `complete_past_events` |

**Where crowding is stored and filtered.** In the `Tip` model: `tip_type = availability`, `availability_signal` (empty, moderate or full), `expires_at` (3 hours by default, confirms add 30 minutes, capped at 6 hours) and `status`. A tip counts only while it is active and unexpired, recomputed on every read. `resources/crowd.py` is the only reader; ranking, the map payload, the Not full filter and the dot all call it. Parking is separate: simulated from `ParkingFacility.occupied_spaces` and `total_spaces`. The filter is `?hide_full=1` (also the older `?notfull=1`).

**How events link to buildings and resources.** `Event.building` and `Event.resource` are both optional foreign keys, with `location_detail` as free text. A club event or study session with a building gets a map pin (only if it starts within the next 7 days); one without a building or resource is on the Events and Study pages only. A building's page and panel list its events; a resource's page lists events with that resource and links back from the event. Study sessions are events with no club (`club` null).

## 8. Risks before freeze

**Would break on a fresh Render deploy or a fresh database.**
- The current startup timeout (item 1 above), unresolved.
- First deploy needs `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` set by hand, or the `RENDER_EXTERNAL_HOSTNAME` fallback.
- On a **completely empty database** 25 key pages return no server error for a visitor, a student and an admin (checked). The map, clubs and events pages are simply empty.
- `build.sh` (collectstatic, migrate, `seed_demo --full`, `roll_demo_dates`) runs in about 4 seconds locally on both SQLite and Postgres, and the seed is safe to run twice.
- Render's free tier has platform limits that are worth checking in the dashboard: a free Postgres database can expire after a fixed period (check its expiry date against the 8 Dec poster session) and a free web service sleeps when idle, so expect a slow first request after a quiet spell.
- The demo password is shown on the public login page by decision (BUG-3), so anyone can sign in as a demo user.

**Pages and views without a test.**
- No page template is untested. Six POST views have no view-level test (list in section 2).
- JavaScript (`map.js` is about 3,000 lines) is covered only by string-contract tests; the behaviour checks were manual Playwright passes. There is no browser test in CI.

**Features that depend on demo data.**
- Featured clubs need an event in the next 7 days (kept current by `build.sh`).
- Crowd dot, Not full and the Near Me availability bonus need live tips, which expire about 3 hours after seeding.
- Parking movement needs the cron job; the study "in progress" counts and session reminders need sessions near now and a scheduled command.
- Building and resource access status needs the seeded access windows and the 10 calendar periods (Fall 2026 to Summer 2027).
- Friends activity rests on 5 seeded friendships; Saved and the favourites analytics rest on 0 seeded favourites.
- Seed size for reference: 54 buildings, 80 resources, 29 parking lots, 48 clubs, 214 events (204 club, 10 study sessions), 513 registrations, 132 tips (68 availability), 357 votes, 18 reports, 41 users (11 can sign in), 126 showtimes, 135 access windows.
