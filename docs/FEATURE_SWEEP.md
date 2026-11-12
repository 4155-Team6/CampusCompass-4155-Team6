# Feature sweep of `main`

Rebuilt on 2026-11-12 from `main` at `5be5fae`, after the 9 Nov feature freeze, for the release. It replaces the 23 October sweep (`b16451d`). Nothing in the app, tests, templates or migrations was changed to produce it.

**How it was made.** The route list comes from the live URL configuration (88 named routes outside the admin). The 25 routes that did not exist on 23 October were requested as a visitor, a student, a club officer and an admin against a seeded database, so the "who can use it" column is measured, not assumed; the older rows were kept. The Tests column was recounted for every route: the number of test files that name the route or write its path, and the number of references. Every status in section 5 was checked against the code, the tests, `render.yaml`, `build.sh` and `docs/setup.md`. Seed sizes come from running `seed_demo --full` in a fresh clone. The suite has 3,454 tests and the app has 37 migration files.

**What this could not check.**
- The project requirements and user stories are not in the repo; the build plan (`docs/pipeline/shared/01-plan.md`) is the only requirements document here, so "the plan" below means that.
- The Render dashboard and logs, and whether the scheduled-jobs service is running there. The live site was fetched once and answered.
- Anything that needs a real browser beyond the Playwright passes done with each earlier change.

## 1. Summary

| Area | Done | Partly | Missing | Cut |
|---|---|---|---|---|
| Resources and map | 8 | 0 | 2 | 1 |
| Parking | 4 | 0 | 1 | 0 |
| Tips and reports | 5 | 0 | 0 | 0 |
| Notifications and email | 5 | 0 | 2 | 0 |
| Events and calendar | 7 | 0 | 2 | 0 |
| Clubs | 7 | 0 | 1 | 0 |
| Study sessions and rooms | 5 | 1 | 0 | 1 |
| Friends | 1 | 0 | 0 | 0 |
| Profile and accounts | 6 | 0 | 0 | 0 |
| Admin | 2 | 0 | 0 | 0 |
| PWA and offline | 2 | 0 | 1 | 0 |
| Error pages | 1 | 0 | 0 | 0 |
| Demo data and deployment | 4 | 1 | 1 | 0 |
| **Total (71 rows)** | **57** | **2** | **10** | **2** |

Counts come from the 71 requirement rows in section 5. **Cut** means decided against and kept in the docs as a record; **Missing** means wanted, not built.

## 2. Open items

| # | What | Why it matters | Effort |
|---|---|---|---|
| 1 | CI does not run `makemigrations --check` | A forgotten migration would pass CI. One line in `ci.yml`; the README lists it as a manual check | XS |
| 2 | `event_reactivate` has no view-level test | Its logic is tested; the view is not reached by name or path in any test | S |
| 3 | Atkins room slots end at 10 PM | The library's own hours are later, but exist only as text; fixing it is a data decision | S |
| 4 | A few CSS classes are defined and never used | See section 6; harmless, left alone in a docs-only pass | S |
| 5 | The v1.0.0 tag and release notes | The team cuts the release (README, Cutting a release) | XS |

## 3. Cut or parked

- **Phase 16: walk-in presence (task 9).** Cut. Its five design questions in the plan (who can see you, how long it lasts, where it shows, what the row is, the limits) were never answered. Bookable study rooms (tasks 1 to 8) are done.
- **Off-campus search.** Was in the stack table and README with no code and no task; removed from the docs.
- **Phase 9 stretch:** offline caching, Web Push, in-app routes, walking time, edit history, Center City. None started.
- **Board-only features never built:** "Add all to calendar" as a one-off download, event reports, the live Preview and "Good to know" cards on Post event, the "Name is free" check on Club register, "Member since" on My clubs, the "Show 12 more" button, the Rust avatar color (the model has Gray).
- **Atkins and Cone "49er ID only" hours.** The data was never read by the app and has been deleted.
- **`seed_demo --refresh`.** Replaced by `roll_demo_dates`.

## 4. Inventory by area

Access was measured by requesting each GET route as: visitor (not signed in), student (no role in the sample club), plain member, Officer, President and admin. "Tests" is files / references that name the route; **none** means no test reaches the route by name. A count of 1 can be a link check rather than a test of the action: the one reference to `event_invite_accept` only checks that its form action appears on My events, which is why it is listed among the six untested POST views in section 2.

### Resources and map

| Route | Who can use it | Main actions | Tests (files / refs) |
|---|---|---|---|
| `/map/` (`map`) | Everyone (no sign-in) | Leaflet map of buildings, resources, parking and event pins; category chips, search, Near me, Not full chip; panels for tips, access, directions; JS-off place list | 23 / 93 |
| `/api/near-me/` (`near_me`) | Everyone; 400 without lat/lng or building | JSON ranked resources (`?lat&lng` or `?building`, `category`, `hide_full`) | 6 / 16 |
| `/buildings/<pk>/` (`building_detail`) | Everyone (no sign-in) | Building page: access status, tabs (overview, inside, hours, events, study rooms, reports), tips, favourite, directions, report, crowd dot; the Study rooms tab books a room | 26 / 59 |
| `/resources/<pk>/` (`resource_detail`) | Everyone (no sign-in) | Resource page: tips card with votes, availability banner and crowd dot, hours, events here, showtimes, directions, report | 15 / 42 |

### Tips and reports

| Route | Who can use it | Main actions | Tests (files / refs) |
|---|---|---|---|
| `/api/tips/feed/` (`tips_feed`) | Everyone (no sign-in) | JSON feed of active tips (filters by type, building, resource; cursor paging) | 2 / 6 |
| `/resources/<pk>/tip/` (`submit_tip`) | Signed-in students (POST) | Post a tip on a resource (type, availability signal, expiry) | 4 / 10 |
| `/buildings/<pk>/tip/` (`submit_building_tip`) | Signed-in students (POST) | Post a tip on a building | 3 / 6 |
| `/tips/<pk>/vote/` (`tip_vote`) | Signed-in students (POST) | Confirm / resolved vote, clear vote (author's resolve is immediate; 10 votes resolve) | 6 / 24 |
| `/reports/new/` (`report_new`) | Signed-in students | Report incorrect information about a building, resource or parking lot (feeds the admin queue) | 10 / 43 |

### Notifications

| Route | Who can use it | Main actions | Tests (files / refs) |
|---|---|---|---|
| `/notifications/` (`notifications`) | Signed-in students | Updates list (20 per page, Load older), new-since-last-visit tint; opening it marks the bell seen | 11 / 46 |
| `/api/notifications/summary/` (`notifications_summary`) | Signed-in students; 401 JSON for visitors | Unread count and newest updates for the bell and live toasts (polled by notify-live.js) | 2 / 3 |
| `/notifications/read/` (`notifications_mark_read`) | Signed-in students (POST) | Mark the bell seen | 2 / 7 |

### Events and calendar

| Route | Who can use it | Main actions | Tests (files / refs) |
|---|---|---|---|
| `/events/` (`events`) | Everyone (no sign-in) | Filter rail (search, type, clubs multi-select, past, sort), list / week / month views, Post event button, My events link | 39 / 133 |
| `/events/<pk>/` (`event_detail`) | Everyone; members-only, friends-only and unlisted events 404 for others | Event page: register, waitlist, unregister, calendar links, share link, officer manage (cancel, reactivate, remove, admit), session invites | 32 / 57 |
| `/events/<pk>/calendar.ics` (`event_ics`) | Everyone who can see the event | Download .ics | 4 / 10 |
| `/events/<pk>/register/` (`event_register`) | Signed-in students (POST) | Register / join waitlist (overlap warning, members-only and removal rules) | 11 / 34 |
| `/events/<pk>/unregister/` (`event_unregister`) | Signed-in students (POST) | Leave; promotes the first waitlisted person | 7 / 14 |
| `/events/<pk>/invite/` (`event_invite`) | Session host (POST) | Invite a friend to a study session | 2 / 3 |
| `/events/<pk>/invite/accept/` (`event_invite_accept`) | Invited student (POST) | Accept a session invite | 2 / 2 |
| `/events/<pk>/invite/decline/` (`event_invite_decline`) | Invited student (POST) | Decline a session invite | 1 / 1 |
| `/events/<pk>/edit/` (`event_edit`) | Officers with the event permission, or the session host; 403 for everyone else, admin included | Edit a club event or a session | 11 / 21 |
| `/events/<pk>/cancel/` (`event_cancel`) | Same as edit (POST) | Cancel; notifies every registrant | 5 / 11 |
| `/events/<pk>/reactivate/` (`event_reactivate`) | Event manager (POST) | Reactivate an archived or cancelled event | **none** |
| `/events/<pk>/attendees/<user_id>/remove/` (`event_attendee_remove`) | Event manager (POST) | Remove an attendee (cannot re-register) | 2 / 4 |
| `/events/<pk>/attendees/<user_id>/admit/` (`event_attendee_admit`) | Event manager (POST) | Admit someone past capacity | 1 / 1 |
| `/events/<pk>/attendees/` (`event_attendees`) | Event managers (officer or session host); 403 for others, admin included | Attendee list with the registered, waitlisted and removed | 2 / 4 |
| `/events/<pk>/attendees/<user_id>/<action>/confirm/` (`event_attendee_confirm`) | Event managers; 403 for others | Confirmation page before removing or admitting an attendee, then redirects back to the list | 1 / 1 |
| `/events/new/` (`event_create_pick`) | Signed-in students; explanation if no club role can post | One create-event page with a club picker (`?club=` preselects; one club is fixed); chips and a Members only switch | 8 / 15 |
| `/clubs/<club_id>/events/new/` (`event_create`) | Officers whose role can post for that club; 403 for others | Create a club event for one club (older URL, kept) | 8 / 17 |
| `/events/mine/` (`my_events`) | Signed-in students | Upcoming / Hosting / Past / Waitlist tabs, month, Clubs I can post for; also flips ended registrations to completed | 10 / 26 |
| `/notifications/activity/<event_id>/` (`activity_group`) | Event managers; 403 for others | One event's activity: who joined, left or joined the waitlist, newest first; opening it marks that group read | 1 / 2 |

### Clubs

| Route | Who can use it | Main actions | Tests (files / refs) |
|---|---|---|---|
| `/clubs/` (`club_list`) | Everyone (no sign-in) | Clubs home: search, interest chips, Featured this week, All clubs sorted by next event, Join / Joined / Requested | 21 / 118 |
| `/clubs/<club_id>/` (`club_detail`) | Everyone for approved clubs; the submitter sees their pending club | Club page tabs About / Events / Announcements / Members / Manage (Manage only with a role flag), Officer view card | 25 / 116 |
| `/clubs/register/` (`club_register`) | Signed-in students | Register a club (one name field), steps, your pending requests | 6 / 19 |
| `/clubs/<club_id>/join/` (`club_join`) | Signed-in students (POST) | Request to join | 7 / 17 |
| `/clubs/<club_id>/leave/` (`club_leave`) | Members (POST) | Leave, or withdraw a request; a president leaving starts succession | 3 / 11 |
| `/clubs/<club_id>/leave/confirm/` (`club_leave_confirm`) | Active members; others redirect to the club page | Confirm page (president warning and Transfer link) | 3 / 17 |
| `/clubs/<club_id>/members/` (`club_members`) | Redirect | Old members URL, redirects to the Manage tab | 3 / 10 |
| `/clubs/<club_id>/members/<user_id>/approve/` (`club_approve_member`) | Role flag can_approve_members (POST) | Approve a join request | 3 / 7 |
| `/clubs/<club_id>/members/<user_id>/decline/` (`club_decline_member`) | Role flag can_approve_members (POST) | Decline a join request | 3 / 6 |
| `/clubs/<club_id>/members/<user_id>/remove/` (`club_remove_member`) | Role flag can_manage_members (POST) | Remove a member | 2 / 6 |
| `/clubs/<club_id>/members/invite/` (`club_invite_member`) | Role flag can_manage_members (POST); 403 otherwise | Invite a student to the club (20 an hour per officer); they are told in the app and by email | 6 / 10 |
| `/clubs/<club_id>/invites/<invite_id>/accept/` (`club_invite_accept`) | The invited student (POST) | Accept an invite; works for 14 days; makes the membership | 1 / 5 |
| `/clubs/<club_id>/invites/<invite_id>/decline/` (`club_invite_decline`) | The invited student (POST) | Decline an invite | 1 / 1 |
| `/clubs/<club_id>/invites/<invite_id>/cancel/` (`club_invite_cancel`) | Role flag can_manage_members (POST) | Withdraw a pending invite | 1 / 2 |
| `/clubs/<club_id>/info/` (`club_edit_info`) | Role flag can_edit_club_info (POST) | Edit category, description, contact email, meeting info | 3 / 8 |
| `/clubs/<club_id>/announcements/` (`club_announcements_manage`) | Role flag can_post_announcements; 403 for other students and admin | Manage announcements: search, filter, page; post a new one (members or public); edit, delete, pin and unpin links work without JavaScript | 7 / 20 |
| `/clubs/<club_id>/announcements/<pk>/<action>/` (`club_announcement_action`) | Role flag can_post_announcements (POST) | Edit, delete, pin (at most 3) or unpin one announcement | 3 / 4 |
| `/clubs/<club_id>/announcements/<pk>/report/` (`club_announcement_report`) | Active members of the club (POST) | Report an announcement to the admin queue (once each, not your own) | 2 / 6 |
| `/clubs/<club_id>/transfer/` (`club_transfer`) | President only; 403 for others | Pick the next president | 6 / 19 |
| `/clubs/<club_id>/transfer/submit/` (`club_transfer_submit`) | President only (POST) | Hand the presidency over (the outgoing president becomes a member) | 5 / 8 |
| `/clubs/<club_id>/nomination/accept/` (`club_accept_nomination`) | The nominated member (POST) | Accept a presidency nomination after succession | 2 / 3 |
| `/clubs/<club_id>/nomination/pass/` (`club_pass_nomination`) | The nominated member (POST) | Pass the nomination to the next member | 1 / 1 |

### Study sessions

| Route | Who can use it | Main actions | Tests (files / refs) |
|---|---|---|---|
| `/study/` (`study`) | Everyone (no sign-in) (friends-only sessions only to the host and friends) | Session cards, filters (search, course tag, mode, building, when, open seats, friends), Your sessions panel, Host a session | 20 / 67 |
| `/study/suggest/` (`study_suggest`) | Everyone (no sign-in) | JSON suggestions for the search box (course tags, buildings, titles; max 8) | 3 / 9 |
| `/study/new/` (`session_create`) | Signed-in students | Host a study session (mode, visibility, course tag, link, capacity) | 9 / 29 |

### Study rooms

| Route | Who can use it | Main actions | Tests (files / refs) |
|---|---|---|---|
| `/rooms/<pk>/book/` (`room_book`) | Signed-in students (POST) | Book one or two 30-minute slots in a row; creates the study session and makes the booker its host | 4 / 13 |
| `/rooms/bookings/<pk>/move/` (`room_booking_move`) | The booking's host (POST) | Move to another room or time in one step; if the new slot is taken the old booking stays | 4 / 9 |
| `/rooms/bookings/<pk>/cancel/` (`room_booking_cancel`) | The booking's host (POST) | Cancel the booking and its session; the slot is free at once | 3 / 5 |

Students browse rooms and pick slots on a building's **Study rooms** tab (`/buildings/<pk>/?tab=rooms`) and see their own under `/profile/rooms/` (listed under Profile and accounts). Staff create rooms and blocks in the admin.

### Friends

| Route | Who can use it | Main actions | Tests (files / refs) |
|---|---|---|---|
| `/friends/` (`friends`) | Signed-in students | Find people, pending requests, friend list | 12 / 36 |
| `/friends/request/` (`friend_request`) | Signed-in students (POST) | Send a request | 3 / 6 |
| `/friends/<user_id>/accept/` (`friend_accept`) | Addressee (POST) | Accept | 2 / 2 |
| `/friends/<user_id>/decline/` (`friend_decline`) | Addressee (POST) | Decline | 1 / 1 |
| `/friends/<user_id>/remove/` (`friend_remove`) | Either friend (POST) | Remove a friend | 2 / 2 |

### Profile and accounts

| Route | Who can use it | Main actions | Tests (files / refs) |
|---|---|---|---|
| `/` (`landing`) | Everyone (no sign-in) | Home page: hero over the campus photo, feature cards, how it works, tutorial video (or a placeholder), screenshots, links to the map, clubs, log in and About | 6 / 10 |
| `/accounts/login/` (`login`) | Everyone (no sign-in) | Sign in (10 failed tries per IP address per 15 minutes, then a 429 page); Forgot password link; a suspended account sees the suspended page; demo accounts shown | 40 / 87 |
| `/signup/` (`signup`) | Visitors (signed-in users redirect to Profile) | Create an account (charlotte.edu or uncc.edu email, 5 per IP address per hour); sends a confirmation email | 5 / 28 |
| `/accounts/logout/` (`logout`) | Signed-in students | Sign out | 8 / 13 |
| `/profile/` (`profile`) | Everyone (no sign-in) (visitors see a sign-in prompt) | Profile card, My clubs, My events and My study rooms previews, shortcuts, Clubs I registered, theme | 23 / 70 |
| `/profile/edit/` (`profile_edit`) | Signed-in students | Edit intro: avatar color cards and a bio with counter | 2 / 20 |
| `/profile/email/` (`email_settings`) | Signed-in students | Notifications and email: which optional emails to get, the private calendar address with webcal and Google / Apple / Outlook links | 4 / 18 |
| `/profile/email/calendar-link/create/` (`calendar_link_create`) | Signed-in students (POST) | Make the private calendar address (the page itself never writes) | 2 / 5 |
| `/profile/email/calendar-link/new/` (`calendar_link_regenerate`) | Signed-in students (POST) | Replace the calendar address; the old one returns 404 | 1 / 4 |
| `/cal/<token>.ics` (`calendar_feed`) | Anyone who has the private address (no sign-in); 404 for an unknown or replaced address, or a suspended student | Calendar feed of the events a student registered for or hosts; times in America/New_York; refreshed by calendar apps every few hours | 4 / 15 |
| `/profile/rooms/` (`my_room_bookings`) | Signed-in students | My study rooms: upcoming and past bookings with Move and Cancel | 4 / 10 |
| `/accounts/confirm/` (`email_confirm_sent`) | Signed-in students who have not confirmed (visitors go to sign in, confirmed students to Profile) | Check your email page after sign-up | 5 / 13 |
| `/accounts/confirm/resend/` (`email_confirm_resend`) | Signed-in students (POST) | Send the confirmation link again (once a minute, five an hour) | 1 / 9 |
| `/accounts/confirm/<token>/` (`email_confirm`) | Anyone with the link | A page with a Confirm my email button; the button (a POST) confirms, so a mail scanner cannot use the link up; links last 24 hours | 1 / 1 |
| `/accounts/email/` (`email_change`) | Signed-in students | Change the email address: a link goes to the new address first, the account keeps the old one until it is used | 3 / 13 |
| `/accounts/password-reset/` (`password_reset`) | Everyone | Ask for a reset link; the answer is the same whether or not the address has an account | 4 / 11 |
| `/accounts/reset/<uidb64>/<token>/` (`password_reset_confirm`) | Anyone with the link | Choose a new password; the link works once and lasts 1 hour | 2 / 5 |
| `/accounts/reset/done/` (`password_reset_complete`) | Everyone | Password changed page | 1 / 1 |
| `/about/` (`about`) | Everyone (no sign-in) | About: the course, the team and who is in charge of what, how we worked, timeline | 2 / 13 |
| `/profile/clubs/` (`my_clubs`) | Signed-in students | My clubs with I lead / Member / Pending filters and paging | 6 / 30 |
| `/saved/` (`saved`) | Everyone (no sign-in) (visitors see a sign-in prompt) | Saved places, tips and parking | 11 / 32 |
| `/favorites/toggle/` (`favorite_toggle`) | Signed-in students (POST) | Save / unsave a building, resource or parking lot | 3 / 9 |

### PWA and offline

| Route | Who can use it | Main actions | Tests (files / refs) |
|---|---|---|---|
| `/manifest.webmanifest` (`pwa_manifest`) | Everyone (no sign-in) | Web app manifest | 1 / 4 |
| `/sw.js` (`service_worker`) | Everyone (no sign-in) | Service worker: network only, shows the offline page when a page load fails; versioned | 2 / 8 |

### Parking

No parking-specific pages: parking lots are pins and panels on `/map/`, can be saved (`favorite_toggle`) and reported (`/reports/new/`), and the Not full filter hides a lot with no space free. Data: `ParkingFacility` (29 seeded, all tracked). Commands: `step_parking_occupancy`, run every 10 minutes by `run_scheduled_jobs`. Display rules: `parking_display.py` (plenty / filling up / nearly full, "Full" at zero free, "not tracked" when `total_spaces` is empty).

### Admin

Only staff can reach `/admin/`: a student, a plain member, an Officer and a President (all non-staff) get the login redirect. 27 models are registered, including Users, Account suspensions (suspend and lift, with notices), the Email Outbox (`/admin/resources/emaillog/`, every email attempt with its status), Study rooms, Room blocks, and Room bookings (staff cancel a booking or hand its session to another student). `BuildingAccessWindow` is edited inline on a Building. One custom page: `/admin/analytics/favorites/`. Deleting a user in the admin works for users who booked rooms (their sessions are handed to the earliest member or the slot is freed). Note a superuser is not a club officer: an admin gets 403 on a club's event edit and Manage actions and must use the Django admin instead.

### Error pages

`404.html`, `403.html`, `500.html` (plain HTML, no template tags), `403_csrf.html` (plain HTML), `registration/rate_limited.html` (429), `registration/account_banned.html` (the suspended page) and the offline page inside `sw.js`. With `DEBUG` on, Django's own technical pages still show.

### Management commands

`seed_demo [--full]`, `check_seed_drift`, `roll_demo_dates [--dry-run]`, `rank_nearby <building>`, `make_pwa_icons`, `send_test_email <address>`, and the scheduled jobs `step_parking_occupancy`, `send_session_reminders`, `send_room_reminders` and `complete_past_events`. `run_scheduled_jobs` runs the four scheduled jobs in order and is the one command the Render cron service runs every 10 minutes. `build.sh` runs `seed_demo --full` and `roll_demo_dates` on every deploy.

## 5. Requirements and plan, one row each

Done, Partly, Missing or Cut. Phase references are to `01-plan.md`.

| Area | Plan | Requirement | Status | Evidence or what is missing |
|---|---|---|---|---|
| Resources and map | Ph 3 | Leaflet map with building, resource and parking pins, badge counts, panel, category chips, search grouped under buildings | Done | `/map/`; `map.js`; many tests (`test_phase19e_explore`, `tests.py`). Needs the Leaflet CDN; the no-JavaScript place list is the fallback |
| Resources and map | Ph 4 | Near Me ranking (tier, walk minutes, availability, closed penalty; buildings excluded; best tier wins) | Done | `ranking.py`, `/api/near-me/`, `rank_nearby`; tests include the worked example |
| Resources and map | Ph 4 | Near me control and a manual building selector when location is denied | Done | `map.js` startNearMe / nearMeFromBuilding |
| Resources and map | Ph 11 | Near Me category filter, saved results, Not full filter | Done | client-side in `map.js` |
| Resources and map | Ph 12 | Directions button (Google / Apple, no API key) | Done | `directions.py`; buttons on map panels, detail pages and Near Me rows |
| Resources and map | Ph 13 | Building access and open-now (windows, breaks, holidays, changes-soon, ranking penalty only when restricted) | Done | `access.py`, 135 windows, 10 calendar periods. The unused 49er-ID-only hours for Atkins and Cone were removed rather than wired up |
| Resources and map | Ph 7/11 | Event pins limited to the coming week; building and resource pages list their events | Done | `map_payload` (7-day window); `Event.building`, `Event.resource` |
| Resources and map | Ph 18 | Showtimes on the Student Union Theater | Done | `Screening` (126 seeded), rolled forward by `roll_demo_dates` |
| Resources and map | Plan §2 | Off-campus search | Cut | Had no code and no phase task; removed from the docs |
| Resources and map | Ph 9 | In-app walking routes / walking time from a routing API | Missing | Stretch, not started (the Directions hand-off exists) |
| Resources and map | Ph 9 | Edit history on resources; Center City campus | Missing | Stretch / out of scope, not started |
| Parking | Ph 2 | ParkingFacility model, seeded decks and lots, admin with a map widget | Done | 29 lots seeded, all tracked |
| Parking | Ph 8 | Simulation, every figure labelled simulated, untracked shows 'not tracked' | Done | `step_parking_occupancy`, `parking_display.py`, tests |
| Parking | Ph 8 | Numbers move over the day on the live site | Done | `run_scheduled_jobs` runs `step_parking_occupancy` every 10 minutes from the Render cron service in `render.yaml`. Whether that service is running is a Render setting, not something the repo can show |
| Parking | Ph 8 | Parking pins and panel, favourite and report a lot, Not full hides a lot with no space free | Done | `map.js`; `parking_availability()['full']` |
| Parking | Plan | Live parking data | Missing | Not built. All figures are simulated; a request for PaTS data is pending |
| Tips and reports | Ph 5/10 | Tips with types, expiry, confirm / resolved votes, 10-vote resolve, filter by type, counts on pins | Done | `tips.py`, `tip_display.py`, `tip-votes.js` |
| Tips and reports | Ph 5 | Availability tips feed Near Me; the crowd dot and Not full filter read the same live tip | Done | `crowd.py` is the single reader |
| Tips and reports | Ph 5/10 | Reports with admin queue, filters, stale flag, contact link; members can report a club announcement | Done | `ReportAdmin`; `club_announcement_report` |
| Tips and reports | Ph 5 | Rate limits: 25 submissions per 7 days; per-IP limits on sign-in (10 failures per 15 minutes), sign-up (5 per hour) and password reset (10 per hour) | Done | `rate_limit.py` (database rows, exact); `auth_rate_limit.py` (cache counters, per process: they reset on restart and each worker counts alone) |
| Tips and reports | Ph 15 | Demo crowding stays current | Done | `seed_demo` and `roll_demo_dates` re-base the seed's own availability tips (`demo_tips.py`); `docs/setup.md`, Keeping the demo's dates current |
| Notifications and email | Ph 5 | Notification model and Updates list, newest first, Load older | Done | `notifications` page; 'Load older' is a plain link on purpose (works without JavaScript), not an infinite scroll |
| Notifications and email | Ph 11 | Unread badge, live toasts, tips never mixed into Updates | Done | `notify-live.js`, `toasts.js` |
| Notifications and email | Later | Activity page for one event (joined, left, waitlist), marks its group read | Done | `activity_views.py` |
| Notifications and email | Later | Email through Brevo or Resend: confirm email, password reset, event, club and reminder emails; per-kind preferences; daily cap; Outbox in the admin | Done | `emailing.py`, `email_kinds.py`, `EmailLog`; `docs/setup.md`, Email. Default is the console backend, which sends nothing |
| Notifications and email | Ph 14 | Reminders: study sessions, event emails (an hour before, the day before for those who opted in) and booked rooms | Done | `run_scheduled_jobs` runs `send_session_reminders` and `send_room_reminders` every 10 minutes |
| Notifications and email | Ph 16 | Emails for room bookings | Missing | Room notifications are in the app only; there is no room email kind (a session's own change and cancel emails still go out) |
| Notifications and email | Ph 9 | Web Push; SMS | Missing | Not built |
| Events and calendar | Ph 7 | Events, registration, waitlist with promotion, overlap warning, members-only, cancel notifies, removal rules | Done | `events.py`, `event_views.py`, large test suites |
| Events and calendar | Ph 7 | Ended registrations become completed | Done | `complete_past_events` runs every 10 minutes in `run_scheduled_jobs`; My events also does it when opened |
| Events and calendar | Ph 7/11 | Events tab: list, week and month views, filters, sort, club multi-select with Mine tags | Done | `events_list`, `events-club-filter.js` |
| Events and calendar | Ph 11 | Add to calendar: .ics and Google link | Done | `calendar_links.py`, `event_ics` |
| Events and calendar | Later | Private calendar feed to subscribe to, with updates and cancellations recognised | Done | `/cal/<token>.ics`; SEQUENCE from `Event.modified_at`; `docs/setup.md`, Calendar subscription |
| Events and calendar | Ph 7/20k | Create / edit forms gated by role; one create page with club picker, chips and switch | Done | `event_create_pick`, `event_create`, `event_edit`; server-side 403 |
| Events and calendar | Ph 7/20k | A student's own events: upcoming, hosting, past, waitlist, invites; attendee list with remove and admit | Done | `my_events`, `event_attendees` |
| Events and calendar | Board | 'Add all to calendar' as a one-off download on My events | Missing | Not built; the calendar feed covers subscribing, not a single download |
| Events and calendar | Board | Report an event | Missing | A report can target a building, resource, parking facility or club announcement, not an event |
| Clubs | Ph 6 | Register, approve (admin), reject with reason, unique names, president role | Done | `register_club`, `ClubAdmin`; tests |
| Clubs | Ph 6 | Roles, join requests, approve / remove / leave, voluntary transfer, succession, admin force-transfer | Done | `clubs.py`; `test_club_succession`, `test_club_membership` |
| Clubs | Later | Club invites: an officer invites, the student accepts or declines (14 days), by app and email | Done | `club_invites.py`; replaces adding a member without asking |
| Clubs | Ph 17 | Members-only announcements with pinning (up to 3), permission flag, notifications, a manage page and reporting | Done | `announcements.py`, `club_announcement_views.py` |
| Clubs | Ph 18 | Clubs home: search, interests, Featured this week, paging, Join / Joined / Requested | Done | `club_pages.club_list` |
| Clubs | Ph 18 | Club page with tabs; Manage tab gated per role flag (403 without it); club website link | Done | `test_phase18_role_matrix`, `test_phase18_manage_tab`; `Club.website` (https only) |
| Clubs | Ph 18 | My clubs with filters; register page steps and pending list | Done | `my_clubs`, `club_register` |
| Clubs | Board | Live Preview and 'Good to know' cards on Post event; 'Name is free' check on Club register; 'Member since' on My clubs | Missing | Board details, not built |
| Study sessions and rooms | Ph 14 | Club-less sessions: modes, visibility, course tag, https link, capacity, waitlist | Done | `StudySessionForm`, `session_create` |
| Study sessions and rooms | Ph 14 | Study page: search, filters, suggestions, forgiving course match, Your sessions | Done | `study_list`, `study-suggest.js` |
| Study sessions and rooms | Ph 14 | Invite a friend; share link; friends-only invisible to others | Done | `event_invite*`, `visible_events_for` |
| Study sessions and rooms | Ph 14 | 'N studying now, M coming up' on a building; friend check-in rule; Near Me friend bonus | Done | `session_counts_for_building`, `visible_checked_in_attendees`, `FRIEND_REGISTERED_BONUS` |
| Study sessions and rooms | Ph 16 | Bookable study rooms: a booked slot is a study session; the first booker hosts; others join from the slot grid; when the host leaves the earliest member takes over; Move; My study rooms; staff blocks and reassignment | Done | `rooms.py`, `room_rules.py`, `room_views.py`, `rooms.js`. Two slots in a row at most, three active bookings, no two hosted rooms at once. No-overlap exclusion constraint on PostgreSQL only |
| Study sessions and rooms | Ph 16 | Atkins rooms offer slots until the library closes | Partly | Slots come from structured hours, 7 AM to 10 PM; the library's own hours run to 2 AM Monday to Thursday and exist only as text (`docs/setup.md`, Study rooms) |
| Study sessions and rooms | Ph 16 | Walk-in 'studying here now' presence (task 9) | Cut | Never started: five design questions in the plan were never answered. Cut before the freeze |
| Friends | Ph 14 | Friend requests, accept, decline, remove, search, friends page, notifications | Done | `friends.py`, `friends_page` |
| Profile and accounts | Ph 5 | Sign in, sign up (charlotte.edu or uncc.edu email), seeded fictional test accounts | Done | `login`, `signup`; `test-0001` to `test-0010` can sign in |
| Profile and accounts | Later | Email confirmation (24-hour link, confirm by button), change email, password reset (1-hour link, once) | Done | `email_confirmation.py`, `email_account_views.py`; admin can mark users verified; `EMAIL_VERIFICATION_REQUIRED` is the safety switch |
| Profile and accounts | Later | Account suspension: signed out of every session, suspended page, notice email, club leaders told, lift restores | Done | `AccountSuspension`, `SignOutSuspendedMiddleware` (cached for 30 seconds per process), `docs/setup.md` |
| Profile and accounts | Ph 5/20 | Profile, edit intro, My clubs / My events / My study rooms, theme toggle, notifications and email settings | Done | `profile`, `profile_edit`, `email_settings`, `theme.js` |
| Profile and accounts | Ph 5 | Favourites (resources, buildings, parking) and a saved view | Done | `saved`, `favorite_toggle`; the seed saves 23 favourites |
| Profile and accounts | Later | About page with the team and a footer link | Done | `about_page.py`, `about_team.py` |
| Admin | Ph 2-8 | Every model in the Django admin; click-a-map coordinates; approvals; report queue; Outbox; suspensions; room bookings | Done | 27 models registered; deleting a user who booked rooms works |
| Admin | Ph 8 | Most-favourited analytics page | Done | `/admin/analytics/favorites/` |
| PWA and offline | Ph 3 | Installable web app (manifest, icons, service worker) | Done | `pwa.py`, `/manifest.webmanifest`, `/sw.js` |
| PWA and offline | Ph 9 | Offline page when a page load fails | Done | Inline page in `sw.js`, versioned |
| PWA and offline | Ph 9 | Offline caching of pages and data | Missing | Stretch; the worker deliberately caches nothing |
| Error pages | Ph 12+ | 404, 403, 500, form-timed-out, rate-limited and suspended pages in plain words | Done | `test_phase20l_error_pages` |
| Demo data and deployment | Ph 15 | `seed_demo --full` (54 buildings, 48 clubs, 230 events, 14 rooms), idempotent, drift check | Done | `seed_demo`, `check_seed_drift` |
| Demo data and deployment | Ph 15 | Demo dates stay current | Done | `roll_demo_dates` (run by `build.sh`; daily with `DEMO_MODE=True`) covers events, showtimes and tips |
| Demo data and deployment | Ph 3/E | Live on Render | Done | The site answered 200 in under a second when checked on 2026-11-12; a free web service sleeps, so the first request after a quiet spell is slow |
| Demo data and deployment | Ph E | Lint, tests and checks in CI | Partly | `ci.yml` runs Black, Ruff, `manage.py check`, `migrate` and pytest on PostgreSQL 18; it does not run `makemigrations --check` (the README lists it as a manual check) |
| Demo data and deployment | §5/§12 | README current and a clean-clone check | Done | README rewritten and every command run in a fresh clone with a fresh virtualenv |
| Demo data and deployment | §5/§12 | Release tag v1.0.0 | Missing | Not cut yet; the team tags after merging (README, Cutting a release) |

### Where the build and the plan disagree

- **Email.** Plan section 7 puts "email of any kind" out of scope and says notifications are in-app only. The build went further: sign-up confirmation, password reset, event and club emails and reminders go out through Brevo or Resend, and every attempt is kept in the admin Outbox. With no provider configured nothing is sent.
- **Sign-up.** The plan keeps student ID verification out of scope. Sign-up checks the email domain (`charlotte.edu`, `uncc.edu`) and the student confirms by link; there is no university identity check.
- **Nav.** Plan Phase 18 lists Explore, Clubs, Events, Saved, Profile. The app has Resources (renamed from Explore in Phase 20f), Clubs, Events, Study groups, Saved, Profile. Friends is a button on the Study page.
- **Notification scroll.** Plan Phase 5 says older notifications load on scroll; the build uses a "Load older" link on purpose (works without JavaScript).
- **Demo generator.** Plan Phase 15 asks for a `--refresh` option; `roll_demo_dates` replaced it and also covers tips.
- **Parking in production.** The simulation moves only while the scheduled-jobs cron service runs; Render has no free tier for cron jobs.
- **Rooms.** Plan Phase 16 task 6 says a session "may be attached to a booking"; as built, a booking always is a session (the room host model). Task 9 (walk-in) was cut.
- **Stack.** The plan says PostgreSQL 18; the README says 15 or newer to run locally (CI runs 18).

## 6. Leftovers

**Dead or unlinked files.** No unreferenced file under `static/`; every template is rendered or found by name (`403_csrf.html` is found by Django by name). `static/images/uncc-campus.png`, which nothing referenced, was removed. The 689 screenshots in `docs/redesign/shots` were removed.

**CSS defined but not used** (no reference in templates, scripts or views; not removed): `cc-carousel`, `cc-carousel-buttons`, `cc-section-head`, the `cc-feature*` and `cc-interest*` classes. `cc-ico--food` and `cc-ico--rest` may be built from a variable.

**Unused Python.** None found: the names the October sweep listed (`postable_clubs`, `ALREADY_REQUESTED`, `CALENDAR_SOURCE_URL`, `FACILITY_ID_HOURS`) were removed and a test (`test_cheap_cleanups`) keeps them out.

**TODO / FIXME.** None.

**Feature flags and settings.** `DEMO_MODE` and `DEMO_AUTO_ROLL` are off unless set (not in `render.yaml`). `SIGNUP_EMAIL_ALLOWED_DOMAINS` is unset by default and for testing only. `TRUSTED_PROXY_HOPS` defaults to 1 on Render and is in `docs/setup.md`. Every variable the settings read is in the README table.

**Config that differs between `render.yaml` and the code.**
- The web service is free; the database (`basic-256mb`) and the cron service (`starter`) are paid. The cron service runs `run_scheduled_jobs` and has its own environment variables (README, Deployment).
- `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` are `sync: false` (set by hand); the code falls back to `RENDER_EXTERNAL_HOSTNAME` for the host.
- `PYTHON_VERSION` is `3.12.13` on Render and `3.12` in `.python-version` and CI.
- Sign-in, sign-up and password-reset counters, the club invite limit and the 30-second suspension cache live in local memory, per process; `render.yaml` runs one worker. The 25-per-week submission limit counts database rows and is exact.
- Uploaded photos live on Render's ephemeral disk and vanish on redeploy; commit seed photos instead.

## 7. The five professor features

| Feature | Pages and endpoints | Commands for the demo |
|---|---|---|
| **Interactive map** | `/map/` (pins, badges, panels, chips, search, Near me, Not full), `/buildings/<id>/`, `/resources/<id>/`; the no-JavaScript list at `/map/` | `python manage.py seed_demo --full` then `python manage.py check_seed_drift` |
| **Near Me ranking** | The Near me button on `/map/`; `/api/near-me/?lat&lng` or `?building=`; `/resources/<id>/` for the inputs | `python manage.py rank_nearby Atkins --category Food --limit 5` prints each score's inputs; `ranking.py` holds every weight in one block |
| **Tips and availability** | Tip forms and votes on `/resources/<id>/` and `/buildings/<id>/`; `/api/tips/feed/`; crowd dot; `/map/?hide_full=1` | `Tip.objects.active()` in `manage.py shell` shows what is live |
| **Saved, reports, accounts** | `/signup/`, `/accounts/login/`, `/profile/`, `/profile/edit/`, `/saved/`, `/reports/new/`; admin queue at `/admin/resources/report/` | Demo accounts `test-0001` to `test-0010` (password shown on the login page) |
| **Clubs, events, study sessions and rooms** | `/clubs/`, `/clubs/<id>/` (Manage tab by role), `/events/`, `/events/new/`, `/events/mine/`, `/study/`, a building's Study rooms tab, `/profile/rooms/`, `/friends/` | `roll_demo_dates --dry-run`, `run_scheduled_jobs` |

**Where crowding is stored and filtered.** In the `Tip` model: `tip_type = availability`, `availability_signal` (empty, moderate or full), `expires_at` (3 hours by default, confirms add 30 minutes, capped at 6 hours) and `status`. A tip counts only while it is active and unexpired, recomputed on every read. `resources/crowd.py` is the only reader; ranking, the map payload, the Not full filter and the dot all call it. Parking is separate: simulated from `ParkingFacility.occupied_spaces` and `total_spaces`. The filter is `?hide_full=1` (also the older `?notfull=1`).

**How events link to buildings and resources.** `Event.building` and `Event.resource` are both optional foreign keys, with `location_detail` as free text. A club event or study session with a building gets a map pin (only if it starts within the next 7 days); one without a building or resource is on the Events and Study pages only. Study sessions are events with no club (`club` null); a booked study room's session is one of them.

## 8. Risks

**Would break on a fresh Render deploy or a fresh database.**
- First deploy needs `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` set by hand, or the `RENDER_EXTERNAL_HOSTNAME` fallback.
- The cron service needs its own copy of the email variables (`EMAIL_PROVIDER`, the key, `DEFAULT_FROM_EMAIL`, `SITE_URL`, `EMAIL_VERIFICATION_REQUIRED`, `SUPPORT_EMAIL`); without them reminders are skipped and the run fails (README, Deployment).
- If the old `campus-compass-step-parking-occupancy` cron service still exists it must be deleted by hand, or parking moves twice as fast.
- On a completely empty database the public pages return no server error; the map, clubs and events pages are simply empty.
- `build.sh` (collectstatic, migrate, `seed_demo --full`, `roll_demo_dates`) is safe to run twice.
- A free Render web service sleeps when idle, so expect a slow first request after a quiet spell. Warm it before a demo.
- The demo password is shown on the public login page by decision, so anyone can sign in as a demo user.

**Pages and views without a test.**
- No page template is untested. `event_reactivate` has no view-level test.
- JavaScript (`map.js` is about 3,000 lines) is covered only by string-contract tests; the behaviour checks were manual Playwright passes. There is no browser test in CI.

**Features that depend on demo data.**
- Featured clubs need an event in the next 7 days (kept current by `build.sh` and `roll_demo_dates`).
- Crowd dot, Not full and the Near Me availability bonus need live tips; the seed and `roll_demo_dates` re-base the seed's tips, so on a site that sits for more than two days with `DEMO_MODE` off they can be empty.
- Parking movement and all reminders need the scheduled-jobs cron service.
- Building and resource access status needs the seeded access windows and the 10 calendar periods (Fall 2026 to Summer 2027).
- Seed size for reference (`seed_demo --full`): 54 buildings, 80 resources, 29 parking lots, 48 clubs, 230 events (204 club events and 26 study sessions, 16 of them room sessions), 529 registrations, 132 tips (68 availability), 357 votes, 18 reports, 40 users, 126 showtimes, 135 access windows, 14 study rooms with 16 bookings, 23 favourites, 5 friendships, 60 notifications.
