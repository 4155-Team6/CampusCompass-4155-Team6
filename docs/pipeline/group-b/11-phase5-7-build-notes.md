# Group B — build notes: Phase 5/6 leftovers and Phase 7A shells

Written 2026-10-05. Branch `group-b/phase-7`, cut from `origin/main` `9358c61`.
All changes are **uncommitted** and waiting for the owner's review. Nothing is
pushed. Plan: `10-phase7-plan.md` (§2 Phase L, §3 Phase 7A), with the owner's
decisions for this round applied over it (§1 below).

- **Group:** B
- **Tasks:** master plan Phase 5 task 9 (notification bell), the Phase 4/5
  "recent report" rule (owner C2), Phase 6 leftover L5 (club list label), and
  Phase 7 tasks 9–11 as **7A shells only** (Group A's `Event` model doesn't
  exist).

---

## 1. Owner decisions applied this round

| # | Decision | What was done |
|---|---|---|
| C1 | Keep the demo credentials on the login page | `login.html` untouched. README line corrected to match. |
| C2 | Tips count as "recent" for 2 hours, one constant, no N+1 | `ranking.RECENT_TIP_WINDOW = timedelta(hours=2)`. `rank_resources` prefetches only recent tips (still 3 queries). `latest_availability` also checks the age, so it gives the same answer without the prefetch. The resource page's "Latest tip" uses the same window. |
| L1/L2 | Wait for Group A's tip and favourite helpers | No new write paths. The tip form, stars and Saved are unchanged shells. |
| Bell | Read-only list at `/notifications/` | Built as specified (§2.1). |
| L5 | "Awaiting a new president" on `/clubs/` | Reads Group D's `Club.awaiting_president_confirmation`. That field is set and cleared by D's succession functions. |
| 7.1 | Events tab: newest day first | Default sort is "Newest first" (`?order=latest`). `group_by_day(..., newest_first=True)` is what the tab will call in 7B. |
| Tiebreak | Leave latest-tip tie-breaking alone | Not changed. No flaky test was edited. |
| Phase 7 | Shells only, nothing writes | §2.4 to §2.8. |

---

## 2. What was built

### 2.1 Notification bell list (`student_views.notifications_list`)
- `GET /notifications/` is signed-in only (anonymous → `/accounts/login/?next=/notifications/`) and GET/HEAD only (POST → 405).
- It shows only `Notification.objects.filter(user=request.user)`, ordered `-created_at, -id`, `NOTIFICATIONS_PAGE_SIZE = 20` per page.
- `?before=<id>` returns the 20 rows strictly older than that row by `(created_at, id)`. Ties on `created_at` are paged by id. It returns 404 when the id isn't one of the viewer's own rows, doesn't exist, or isn't a number. That means another user's ids can't be probed.
- `?partial=1` returns only the `<li>` rows plus the new footer (`_notification_page.html`). `static/resources/notifications.js` fetches it when the "Load older" link scrolls into view (`IntersectionObserver`) or is clicked, appends the rows and swaps in the footer. Without JS, "Load older" is an ordinary link to `?before=<id>`. The last page says "That's everything."
- Icons (`NOTIFICATION_ICONS`, drawn like the design reference's sprite in `_notification_icon.html`, `data-icon` attribute):

  | type | icon |
  |---|---|
  | `club` (Group D's nomination notices, the only real caller today) and `president_nominated` | `i-crown` |
  | `event_waitlist_promoted` and `waitlist` (from the model's comment) | `i-up` |
  | `event_cancelled` | `i-calx` |
  | `club_joined` | `i-usercheck` |
  | anything else | `i-bell` |

  Only `club` is sent today. The others are the vocabulary proposed to Group A (A-E12).
- The message is auto-escaped text. `safe_site_path()` links a row only when `link_url` starts with `/`, doesn't start with `//`, and passes `url_has_allowed_host_and_scheme(url, allowed_hosts=set())`. That last check also rejects `/\host` and `/<tab>/host`. Times are `timesince` "… ago" inside `<time datetime>`.
- Empty state: "Nothing here yet. Club and event updates will show up here, newest first." There is no unread count and no read state.

### 2.2 Recent tip window (`ranking.py`, `student_views.resource_detail`)
- New in `ranking.py`: `RECENT_TIP_WINDOW`, `recent_tip_cutoff(now=None)`, `recent_tips(now=None)`, and `latest_availability(resource, now=None)`.
- `rank_resources` uses `Prefetch("tip_set", queryset=recent_tips(now))`, so it is still one prefetch query and has no N+1.
- `resource_detail` shows a "Latest tip" only when the tip is less than 2 hours old.

### 2.3 Club list label
`club_list.html`: "<N> members · Awaiting a new president" when D's flag is set.

### 2.4 Event display helpers (`resources/event_display.py`, new)
- `EVENT_MAP_WINDOW = 7 days`.
- `in_map_window(start, end, status, now)`.
- `day_label(day, today)`: "Today · Wed 14 Oct" / "Tomorrow · Thu 15 Oct" / "Fri 16 Oct", with the year added when it differs from today's.
- `time_parts(dt)`: ("6:00", "PM") in America/New_York.
- `location_text(building_name, location_detail)`.
- `capacity_text(capacity=, waitlist_cap=, registered_count=, waitlisted_count=, status=, ended=)`: "Cancelled" / "<N> went" / "no cap" / "12 of 30 going" / "full" / "full, 3 on waitlist" / "full, waitlist full".
- `group_by_day(events, today, *, newest_first=False)` → list of `DayGroup(day, label, events)`, grouped by local date.
- They take plain values and attributes. The tests run them on `SimpleNamespace` doubles shaped like `seed_demo_data.EVENTS`. The fixture is neither imported nor seeded.

### 2.5 Event form (`resources/event_forms.py`, new)
- `EventForm(forms.Form)` with these fields: `title`, `description`, `building` (`"<name> (<campus_number>)"`, empty label "No building — outdoor or off-site"), `location_detail`, `start_time` / `end_time` (`datetime-local`, `%Y-%m-%dT%H:%M`, read in campus time), `capacity` (min 0, blank = no cap), `waitlist_cap` (min 0, initial 0), `members_only` (its label names the club).
- It checks input types only. Event rules are Group A's.

### 2.6 Event form page and its gate (`resources/event_pages.py`, new; route `clubs/<int:club_id>/events/new/`, name `event_create`)
- `require_safe` then `login_required`, so POST from anyone → 405.
- Anonymous → login with `next`. A club that isn't approved, or doesn't exist → 404 (`Club.objects.visible()`).
- `not user_can_post_events(user, club)` (Group D) → 403. In D's role set that means President, Vice President and Officer get 200. Treasurer, Member, a requester and an outsider get 403.
- `event_form.html` lays out every field inside `<fieldset disabled>`, has a disabled "Post event" button, no `<form>` element, and shows "Coming soon: posting events opens once club events launch."

### 2.7 Entry points
- `club_extras.can_post_events` (`{% can_post_events club as can_post %}`) wraps D's function. Group D's `club_detail` view is unchanged.
- The club page has a new "Events" section with "Club events are coming soon." and, only for allowed viewers, a "Post an event" button.
- Profile → My clubs shows "· Post an event" next to each club the user can post for.

### 2.8 Events tab shell (`student_views.events_placeholder`, `events.html`)
- Chip links All / My clubs / This week (`?show=`), a search box (`?q=`, trimmed, max 100), and a sort with Newest first (default) and Soonest first (`?order=latest|soonest`).
- The links keep each other's state. Unknown values fall back to the defaults. The active chip and sort carry `aria-current="true"`, so the nav's single `aria-current="page"` stays unique.
- Empty states: "No upcoming events.", "No events match “<q>”." (escaped), and, for anonymous visitors on My clubs, "Sign in to see your clubs' events." with a sign-in link. All show "Club events are coming soon."
- A "My events" link (signed in) points to `/events/` until 7C, as the plan says. Browse clubs and Register a club stay.
- GET/HEAD only. `@require_safe` was added, so POST is now 405 where it used to be 200.

### 2.9 Dormant map event layer (`map.js`, `map.css`)
- `data.events = data.events || []`. Events are indexed per building, and events whose building isn't on the map get no pin.
- One 24px calendar pin per building, 22px up and left of the building pin's centre, with a count badge when the building has more than one event.
- Pins within 32px of each other on screen merge into one count pin (a greedy pass in building-id order), recomputed on every `refreshPins()` (zoom or filter change).
- Tapping a cluster below max zoom calls `fitBounds` on its buildings. At max zoom it lists the events in the sheet. Tapping a single pin opens the building panel.
- Event pins are hidden while any category chip is active. Near Me doesn't touch them.
- The building panel shows "This week (N)" rows (title; "day_time · place · capacity_text"; link to `url`) when there are events. Otherwise it keeps the existing hint "Events will appear here once club events launch."
- All event text is inserted with `textContent`.
- The server sends no `events` key, so nothing changes on the map today.
- A node smoke run with a stubbed DOM and Leaflet, with and without fake events, raised no errors in the event paths. It confirmed clustering, zoom-to-split, the max-zoom list, the single-pin panel, text-only titles and no pin for an unknown building. This is not a browser check (§6).

---

## 3. Files

**Created**
- `resources/event_display.py`: Phase 7 display rules.
- `resources/event_forms.py`: `EventForm`.
- `resources/event_pages.py`: `event_create` (7A gate and shell).
- `resources/templates/resources/event_form.html`: event form layout.
- `resources/templates/resources/_notification_rows.html`, `_notification_foot.html`, `_notification_icon.html`, `_notification_page.html`: bell rows, footer, icons, and the partial fragment.
- `static/resources/notifications.js`: load older on scroll.
- `resources/test_phase5_ui.py`: bell, recent window, club label (25 tests).
- `resources/test_events_ui.py`: helpers, form, gate, entry points, Events tab, dormant map layer (41 tests).
- `docs/pipeline/group-b/11-phase5-7-build-notes.md`: this file.

**Modified (all Group B files)**
- `resources/ranking.py`: `RECENT_TIP_WINDOW` and the helpers; recent-only prefetch.
- `resources/student_views.py`: `events_placeholder` (tab shell context, `require_safe`), `resource_detail` (window), `notifications_placeholder` → `notifications_list`, plus `safe_site_path` and the icon map.
- `resources/urls.py`: added the `event_create` route. The `notifications/` line now points at `student_views.notifications_list` (see §5, D1).
- `resources/templatetags/club_extras.py`: `can_post_events` tag.
- Templates: `events.html`, `notifications.html`, `club_detail.html` (Events section), `profile.html` (Post an event links), `club_list.html` (label).
- `static/resources/map.js`: dormant event layer; `static/css/map.css`: event pin styles; `static/css/site.css`: bell list, chip links, event form.
- `resources/tests.py`: only Group B's `test_notifications_placeholder_is_signed_in_only_and_read_only`, renamed `test_notifications_page_is_signed_in_only_and_read_only`. It now expects the empty state instead of "Coming soon".
- `docs/pipeline/group-b/README.md`: state, what students see, waiting-on and files updated. This also fixes the wrong "Group B owns the event backend" line (plan C-3).

`git diff origin/main` on `models.py`, migrations, `clubs.py`, `forms.py`, `notifications.py`, `rate_limit.py`, `admin.py`, `seed_demo_data.py`, `management/`, `campus_compass/`, `templates/registration/`, other groups' test files and `docs/pipeline/shared/` is **empty**. Group D's views in `views.py` are untouched, and so is Group B's `campus_map`/`map_payload`.

---

## 4. Interfaces each shell waits on (exact calls planned)

| Shell | Will call (owner) | Ref |
|---|---|---|
| Events tab rows (`events_placeholder` → `event_pages.events_list` in 7B) | `Event.objects.visible_to(request.user).with_counts().select_related("club", "building")`, then `event_display.group_by_day(..., newest_first=(order == "latest"))`, `time_parts`, `location_text(event.building.name if event.building else None, event.location_detail)`, `capacity_text(capacity=, waitlist_cap=, registered_count=e.registered_count, waitlisted_count=e.waitlisted_count, status=e.status, ended=e.end_time <= now)`. `show=week` filters with `in_map_window`; `show=mine` filters `club__memberships__user=user, status="active"` on top of `visible_to`; `q` is applied on top of `visible_to`. | A-E1, A-E2, A-E3 |
| Event form submit (7D) | `create_event(actor=request.user, club=club, **form.cleaned_data)` / `update_event(actor=, event=, **cleaned_data)` → `Event`, raising `ValidationError` (dict → field errors). The page wraps the existing fields in `<form method="post">` with CSRF. | A-E8 |
| Gate (live now) | `resources.clubs.user_can_post_events(user, club)` (Group D) | done |
| Map payload `events` (7B) | Group B's `campus_map` adds `payload["events"] = event_pins_payload(request.user, now)` from `visible_to(user).with_counts()` filtered by `in_map_window` and `building__isnull=False`. Items: `id, title, club, building_id, start, day_time, place, capacity_text, url`. `map.js` already reads exactly these keys. | A-E1–A-E3 |
| Building panel "This week" | Fed by the same payload; no extra call. | — |
| Club page event list (7B) | Inclusion tag `club_events` from `visible_to(user).filter(club=club)`. | A-E2 |
| Event detail / register / My events (7B/7C) | `registration_for`, `overlapping_registrations`, `register_for_event`, `unregister_from_event`, `registrations_for` | A-E4–A-E7, A-E14 |
| Officer tools (7D) | `cancel_event`, `reactivate_event`, `remove_attendee`, `admit_past_cap`, `user_can_manage_event`, `attendees` | A-E9–A-E11 |
| Bell links and icons | `notify(type=..., link_url="/events/<id>/")`, with a fixed `type` vocabulary. `link_url` is a `URLField`, so a site path fails `full_clean()` (A-E12). Group D: add `link_url=f"/clubs/{club.pk}/"` to `_notify_nomination` so nomination rows link (D-E3). | A-E12, D-E3 |
| Tip form, stars, Saved | Group A's tip and favourite helpers (names not yet agreed: `create_tip`, `toggle_favorite`, `favorite_ids`, `favorites_for` proposed) | Q-L1/Q-L2 → wait |

---

## 5. Deviations and flags

- **D1. `urls.py`: one existing Group B line was changed, not only added to.** The `notifications/` route now points at `student_views.notifications_list`, because the view stopped being a placeholder. The stale comment above it was also updated. The URL, name and behaviour for anonymous visitors are unchanged. If the owner wants `urls.py` strictly add-only, the alternative is to keep the old function name; it's a one-line revert. The Events route still points at `student_views.events_placeholder` (it is still a shell), so that line is untouched.
- **D2. `capacity_text` includes the "ended → <N> went" rule** from plan §3.2, although Q-7.4 (show or hide past attendance) is open. No page uses it yet. It's one `if` to remove.
- **D3. The sort control exists** (Q-7.2 is open). The owner's 7.1 decision made "Newest first" the default. The option values are `latest` / `soonest`.
- **D4. Icon vocabulary.** Besides D's real `club` type, the map includes the A-E12 proposed names and `waitlist` (from the model's comment). It needs Group A to confirm.
- **D5. The event form uses a `<select>` for building** (as planned). It's on `/clubs/<id>/events/new/`, not the club page, and the existing "no `<select>` on club pages" tests still pass.
- **D6. `/events/` now has `@require_safe`** (POST → 405, was 200).
- **D7. `test_latest_availability_reads_the_most_recent_tip` was not changed.** Its tips are created "now", inside the window, so its assertions still hold. It stays flaky on timestamp ties, as it was.
- Event pins are rebuilt (new `L.marker`s) on each refresh. That's fine at campus scale, and it was noted rather than optimised.
- The stale comment in `urls.py` "transfer is a disabled shell until Group D adds transfer_presidency" (plan C-4) was left alone. It is a Group B comment, but it wasn't in scope.

---

## 6. Tests, lint, checks

Commands (`SP` = the scratchpad venv):

    SECRET_KEY=x DEBUG=True "$SP/venv/Scripts/python" -m pytest -q -p no:cacheprovider
    "$SP/venv/Scripts/ruff" check .
    "$SP/venv/Scripts/black" --check .
    SECRET_KEY=x DEBUG=True "$SP/venv/Scripts/python" manage.py makemigrations --check --dry-run
    SECRET_KEY=x DEBUG=True "$SP/venv/Scripts/python" manage.py check

- **Baseline:** 288 tests, 284 passed and 4 failed (timestamp ties). My own baseline run on this machine gave 286 passed and 2 failed, same cause.
- **After:** 354 tests (+66 new). Three full runs: 353 passed and 1 failed, then 352 passed and 2 failed, twice.
  - Every failure was a known timestamp-tie flake: `test_notification_creation_default_ordering_and_str`, `test_reports_are_ordered_newest_first`, and in one run Group A's `test_tip_creation_and_default_ordering`, which has the same `created_at` tie cause and wasn't touched.
  - The 66 new tests pass every time (about 1 s).
- `ruff`: all checks passed. `black --check`: clean. `makemigrations --check --dry-run`: "No changes detected". `manage.py check`: no issues.
- The full-dataset ranking test (`< 1 s`, ≤ 3 queries) passes unchanged. A new test checks ≤ 3 queries with tips on every resource.

**How to test by hand** (seeded DB: `python manage.py seed_demo`; sign in as the demo accounts):
- `/notifications/` as test-0001 → empty state. Have test-0001 leave Robotics through the leave-confirm page. Then the nominee (next-ranked member) sees "You've been nominated as president of Charlotte Robotics Club…" with a crown, and `/clubs/` shows "Awaiting a new president" on Robotics.
- `/clubs/<robotics>/events/new/` as test-0001 (President) → the form, with a disabled button. As test-0002 (Robotics Treasurer) → 403.
- `/events/`, `/events/?show=week&order=soonest`, `/events/?q=<b>x</b>`, and `/events/?show=mine` signed out.

---

## 7. Manual checks still needed (not done here: no browser on this run)
- `/map/` desktop and 375px: unchanged (pins, chips, search, Near Me, building panel "This week" hint), and no console errors.
- `/notifications/` with 25+ rows: rows load on scroll; with JS off, "Load older" pages; "That's everything." at the end.
- Event form layout at 375px: the disabled fields read clearly, and the `datetime-local` inputs render on iOS Safari and Android Chrome.
- The event-pin visual check (cluster "2" at zoom 16, split at 19, dark mode) can only happen once the payload carries events (7B).

---

## 8. Cross-group flags
- **Group A:** A-E1 to A-E14 (plan §3.1) are unchanged. A-E12 matters now that the bell is live: `link_url` is a `URLField`, and the `type` vocabulary needs agreeing. The tip and favourite helper names are still needed (owner: wait).
- **Group D:** D-E3 (nomination `link_url`) would make bell rows clickable. D-E2/A-E13 is the event hook in `leave_club` / `remove_member`.
- **Seed owner:** S-E1 (wire `EVENTS`, add times of day and registrations) once A-E1 lands.
- Group A's `test_tip_creation_and_default_ordering` is flaky on timestamp ties too, like the other three. Group A should know.

## 9. Open items for the owner
- D1: is the one-line change to the `notifications/` route acceptable?
- Q-7.2 (sort control), Q-7.3 (cancelled events visible), Q-7.4 ("<N> went"), Q-7.5 to Q-7.8: still open from `10-phase7-plan.md`.
- Q-L3 (the succession banner's `<select>`) and Q-C3 (others editing Group B files): still open.
- Send §4's interface list (with plan §3.1) to Groups A and D and to the seed owner.
- Git: nothing committed. A commit or PR from `group-b/phase-7` needs the owner's OK.
