# Group B: Phase 19 build notes (19f A-D, 19g, 19h-1)

- **Group:** B
- **Plan:** `docs/pipeline/group-b/17-phase19-remaining-plan.md` (§9 one-pass order),
  with `docs/redesign/PHASE19_PLAN.md` (P19), the `docs/redesign/*.dc.html` boards and
  `cc.css`, and `docs/pipeline/shared/01-plan.md` (MP).
- **Branch:** `group-b/phase-19f` (main `d1da2b6` + Phase 8 `f1f1eea` + Phase 13
  `1de716d`). Everything is **uncommitted**, waiting for review. No commits, pushes or
  other git writes (the plan's "commit per phase" step was overridden by the
  orchestrator).
- **Date:** 2026-10-21/22.
- **Not built: 19h-2** (email verification, unverified-user restrictions, password-reset
  email). Orchestrator decision: MP §7 lists "Email of any kind" as out of scope. It stays
  documented future work (plan Phase 7, owner question O-1). Nothing sends mail;
  `UserAccount.email_verified` is stored but nothing reads it.

## Result per sub-step

| Step | State | Summary |
|---|---|---|
| 19f A Saved cards | **Done** | Card grid, type chips with counts, Recently saved / A-Z, Remove star, newest active tip, mini Leaflet map, empty states. Parking included. |
| 19f B Report picker | **Done** | Search-first picker (Buildings / Places, `<mark>` highlight, recent places), issue chips, Group D's form fields and POST target unchanged; no-JS path unchanged. |
| 19f C Notifications rail | **Done** | Rail (All, Events, Clubs, Study groups, Tips) with counts, Today / Earlier, tinted unread rows with end dot + hidden "Unread", Mark all as read, tips aside. Bell contract unchanged. |
| 19f D Profile | **Done** | `UserAccount` (bio, avatar colour), initials avatar, intro form, stats, settings card, My clubs (no officer tag), My events. |
| 19g Study cards | **Done** | Compact filter bar (same field names), session cards with seats, host avatar, status pill and Join / Leave / waitlist / Manage / Respond / Sign in. |
| 19h-1 Accounts | **Done** | `/signup/`, Campus Compass ID, restyled Log in, per-IP limits on failed log ins and sign-ups. No email. |
| 19h-2 Email | **Not built** (out of scope, see above) | |

## Migrations added

| File | What |
|---|---|
| `resources/migrations/0024_useraccount.py` | New one-to-one `UserAccount` (`bio` CharField 160, `avatar_color` green/blue/amber/red). Depends on `0023_screening` (latest on this branch). |
| `resources/migrations/0025_useraccount_campus_id.py` | `campus_id` added nullable → `middle_name`, `email_verified` → RunPython: a row for every user without one, IDs 100001… in `(date_joined, id)` order, all existing rows `email_verified=True` (reverse no-op) → `campus_id` unique, non-null, not editable. On Postgres it runs `SET CONSTRAINTS ALL IMMEDIATE` before the AlterField so the deferred FK checks from the inserts don't block it ("pending trigger events"). |

Checked on a throwaway seeded DB: `migrate resources 0024` and `0023` both unapply
cleanly, forwards again gives 41 accounts with IDs 100001, 100002, 100003… and none
unverified. `makemigrations --check --dry-run`: "No changes detected". No other model,
field, setting, seed or other group's migration was touched. If another branch lands a
`0024_*` first, renumber and re-point (plan R-3); `test_migration_graph` will catch two
leaves.

## Files

New:
- `static/css/redesign.css`: `--rd-*` aliases (`var(--<cc token>, <cc.css value>)`,
  light / device-dark / forced-dark blocks copied from site.css's selector shape) and the
  `cc-rd-` components; 900px / 560px breakpoints; phone tap targets ≥40px.
- `resources/saved_display.py`, `resources/notification_display.py`,
  `resources/profile_display.py`, `resources/study_display.py`: read-only shaping.
- `resources/accounts.py` (`allocate_campus_id`, `account_for`, `create_student`,
  `allowed_email_domains`), `resources/account_forms.py` (`SignupForm`),
  `resources/auth_rate_limit.py` (`limit_login`, `limit_signup`, `client_ip`),
  `resources/account_views.py` (`signup`).
- Templates: `resources/_rd_place_icon.html`, `resources/_notification_rows.html`,
  `resources/_session_card.html`, `registration/signup.html`,
  `registration/rate_limited.html`.
- JS (ES5, theme.js style): `static/resources/saved-map.js`,
  `static/resources/report-picker.js`, `static/resources/profile-prefs.js`.
- Tests: `resources/test_phase19f_saved.py`, `test_phase19f_report.py`,
  `test_phase19f_notifications.py`, `test_phase19f_profile.py`,
  `test_phase19g_study_cards.py`, `test_phase19h_accounts.py`.

Modified:
- `resources/models.py`: `UserAccount` added after `NotificationState` (nothing else).
- `resources/admin.py`: `UserAccountAdmin` (list user / colour, search by username, bio
  read-only).
- `resources/student_forms.py`: `ProfileIntroForm`.
- `resources/student_views.py`: `saved_view`, `profile` (+ `_profile_context`),
  new `profile_intro`, `notifications_view` (rail, `since`, `kind`, tips), new
  `notifications_mark_read`.
- `resources/event_views.py`: `study_list` adds `cards` and `your_sessions` only.
- `resources/urls.py`: `profile/intro/`, `notifications/read/`, `signup/` (additions).
- `campus_compass/urls.py`: login route is `limit_login(StudentLoginView.as_view())`,
  same path and name; Group D's class untouched.
- Templates rewritten: `saved.html`, `report_form.html`, `notifications.html`,
  `profile.html`, `study.html` (title row and sub line byte-identical; only the Host
  link's class changed), `registration/login.html`.
- `resources/tests.py`: Group B's own assertions updated (see J-9, J-37, J-21 below).

Not touched (checked with `git diff --stat`, empty): `templates/base.html`,
`static/css/site.css`, `static/theme.js`, `resources/_theme_toggle.html`.

## Gates vs baseline

| Gate | Baseline (start of session) | Now |
|---|---|---|
| pytest | 933 passed, 1 skipped, 6 failed | **1036 passed, 2 skipped, 7 failed** (+103 new tests, +1 Postgres-only skip) |
| ruff check . | clean | clean |
| black --check . | clean | clean |
| makemigrations --check | clean | clean (after 0024/0025) |

Failures, all machine-flaky and not in code this work touches:
`test_favorites_for_resolves_to_real_objects_newest_first`,
`test_notification_creation_default_ordering_and_str`,
`test_bell_badge_counts_only_notifications_after_notifications_seen_at` (timestamp ties),
`test_concurrent_presidency_transfers_never_leave_two_presidents`,
`test_concurrent_registrations_for_the_last_seat_never_oversell_capacity`,
`test_concurrent_resolved_votes_resolve_the_tip_exactly_once` (SQLite locking), and in
the last run also `test_phase8.py::test_step_all_facilities_only_touches_tracked_facilities`,
which is time-of-day dependent (its own comment: "barring exact luck"; the run was
around 1am, when the simulated target is near 0). It passes 3/3 when re-run alone;
Group A's parking simulation was not touched. An earlier full run in this session hit
`test_tip_creation_and_default_ordering` (timestamp tie) instead.

## Acceptance criteria

### 19f A Saved — all pass
- Signed out prompt with `href="/accounts/login/?next=/saved/"`: pass (existing + new test).
- No favourites: "Nothing saved yet", "Open Explore" → `/map/`, no `cc-saved-map`, no Leaflet: pass.
- Building 25 + resource inside it + parking 16/6: names, "All 3 / Buildings 1 /
  Resources 1 / Parking 1", "Building 25", access label equal to `access_display` at a
  frozen `at`, "10 of 16 spaces free" + "Simulated": pass.
- `?type=parking` only parking + `aria-current`; `?type=bogus` = all: pass.
- `?sort=name` case-insensitive; default newest-saved: pass.
- "Full" pill; "Elevator out" + "Heads up" badge; expired never shown; no author: pass.
- Remove posts and returns to `/saved/?type=…&sort=…`: pass.
- No `typical_open_time` clock text or "score": pass.
- redesign.css: no hex outside the alias block, no `#fff`, no `white` colour; only
  `--rd-*` custom properties defined: pass.
- `saved.html` loads `css/redesign.css`; base.html / site.css unchanged: pass.
- ≤25 queries for 10 saved places (R-8): pass.
- Screenshots: pass (desktop 3-column grid + right map; phone one column, map below;
  dark has no light cards, pills readable).

### 19f B Report — all automated pass; manual pass
- Anonymous redirect unchanged; exactly two named fields, no `action`; preselected
  "About Resource — …" and `selected` option; create + redirect to `/map/`; 9-char
  min-length error; cap message inside `role="alert"`; picker markup, label, chips,
  script; JS source checks: pass.
- Manual with JS (headless Chrome, scripted): typing "wood" lists Woodward Hall under
  Buildings with `<mark>Wood</mark>`; picking shows "You picked Woodward Hall" and moves
  focus to step 2's heading; "Closed or broken" then "Safety or access" leaves the text
  starting "Safety or access: " once; after sending, `/reports/new/` shows Woodward Hall
  under Recent places; no match shows `No places match "qqqqzz".`: pass.
- JS off: the select and textarea show and work: pass (screenshot `report-nojs`).
- Screenshots: pass; on phone the aside stacks below step 2.

### 19f C Notifications — all pass
- Scenario T: "3 new", Events 2, Clubs 1, Study groups 0; first three rows
  `cc-rd-unread` with the dot as last element, other two neither.
- GET resets seen-at, `unread_updates_count` 0; `since=<T>` keeps the tint.
- Kind filters; `report` under All only; `nonsense` = All; future / garbage / naive
  `since` ignored.
- Saved-place tip counts "Tips 1", bell unchanged; unsaved and expired tips nowhere.
- `?kind=tips`: newest first, place linked, no username; 21 → 20 + "Load older", page 2 →
  1 + "That's everything.".
- Mark all as read: sets seen-at, redirects to `?kind=clubs`, no tint after; GET 405;
  anonymous → login.
- Midnight boundary (00:01 today / 23:59 yesterday); unsafe links unlinked; "Nothing here
  yet." / "That's everything." kept.
- Screenshots: pass; on phone the rail is a horizontally scrolling chip row, no sideways
  page overflow.

### 19f D Profile — all pass (one criterion superseded by 19h-1, see J-38)
- Migration checks: pass (above).
- No-row user: "JT", `cc-rd-avatar--green`, "No intro yet.", "Submissions this week: 3 of
  25", theme toggle markup: pass. "GET creates no row" is superseded by 19h-1's
  `account_for` (plan Phase 6 task 9); an invalid intro post still creates no row.
- No "Signed in as", no "Club officer"; President sees "President" text, no Officer pill.
- POST intro → row, `/profile/#intro`, shows bio and `--blue`; 161 chars / "purple" → 200 +
  error, no change; GET 405; anonymous → login.
- My events: Going / Joined / Waitlisted / Cancelled, past hidden, max 3, "See all" →
  `/events/mine/`. Stats 2 / 1 / 1.
- "30 minutes" from `SESSION_REMINDER_LEAD_MINUTES`; Tips switch `role="switch"`,
  `data-pref`, `hidden`. "Clubs I registered" texts unchanged.
- Screenshots: pass; avatar initials checked in dark on all four colours (computed
  colours are the cc.css pill pairs, e.g. dark red `#D97A5C` on `#35211B`).

### 19g Study — all pass
- Every existing `/study/` test unchanged and passing.
- "3 of 5 seats taken" + 5 dots / 3 filled; "Full · 2 on waitlist" + Join waitlist form;
  waitlist 0 → disabled "Full", no register form.
- "You're in" + Leave form; host "Manage"; anonymous "Sign in to join" →
  `/accounts/login/?next=/study/`; waitlisted "Leave waitlist"; invited "Respond".
- "Starts in 40 min" and "Happening now" with a frozen now.
- Host colour from `UserAccount` (blue) else green.
- Friends-only never leaks into cards or "Your sessions" (including a stale registration).
- Query count: baseline measured on an export of HEAD with the same 10-session fixture
  (2 signed out, 6 signed in); test asserts ≤ baseline + 3: pass.
- No "Events | Study groups" switch markup.
- Screenshots: pass; phone one column, filter bar wraps.

### 19h-1 Accounts — all pass (Postgres concurrency test skipped on SQLite)
- Migration: 3 users joined out of id order get 100001-100003 in join order, all
  verified; backwards to 0024 and forwards again (test + manual run).
- Sign-up Jeremy Karr / jkarr_1 / JKarr@Charlotte.edu: email lowercased, ID = max + 1,
  `email_verified=False`, `middle_name=""`, logged in, → `/profile/` showing "Campus
  Compass ID <n>". No mail in `mail.outbox`.
- `JKARR_1` taken; `jkarr@CHARLOTTE.EDU` taken; gmail / evilcharlotte.edu /
  charlotte.edu.evil.com refused; `override_settings(CAMPUS_EMAIL_DOMAINS=("example.edu",))`
  works.
- Passwords: 9 chars, `password12`, `1234567890`, `jkarr_1jkarr`, mismatch all refused
  with no user created.
- Usernames `ab`, `a-b-c`, 31 chars refused; 30 chars accepted.
- 20 sequential sign-ups → 20 consecutive IDs. Clash retry tested deterministically
  (patched allocator returns a taken ID once → retried, succeeds; twice → IntegrityError,
  nothing left behind); username race → "That username is taken.". Real two-thread test
  is `skipif(connection.vendor != "postgresql")`.
- `account_for(seed_user)` creates the next ID, verified; second call same row.
- Wrong password and unknown user give the same Django message; existing
  `test_login_redirects_to_map_or_a_safe_next` passes.
- Rate limits (cache cleared around every test): 11th POST after 10 failures → 429 even
  with the right password, another `REMOTE_ADDR` → 302; successful log ins not counted;
  6th sign-up in an hour → 429.
- Log in page: "Create an account" → `/signup/`, labels on both fields, Group D's demo
  line kept. Sign-up page: label per input, "It is not your UNCC 49er ID.".
- Seeded `test-0001` logs in and sees a Campus Compass ID and "Test account".
- Screenshots: pass (nav present, J-32).

## Manual checks (headless Chrome, scratch DB, 1280x800 and 390x844, light and dark)

Throwaway SQLite DB in the session scratchpad, `migrate` + `seed_demo --full`, a
password-free check user with saved places, tips, notifications and registrations
(session cookie set directly, no password used). Dev server on 127.0.0.1:8777, stopped
afterwards. 28 shots + interaction runs saved in the scratchpad only (not committed):
`…/scratchpad/p19/shots/`. Per shot the script reported horizontal page overflow
(0 on every page) and interactive elements under 32px tall; after the phone CSS
fixes the only ones left on phones are inline text links (exempt) and Leaflet's own
zoom buttons. No JS exceptions on any page.

## Judgement calls (new in the build; the plan's J-1…J-36 were followed)

| # | Decision | Source |
|---|---|---|
| J-37 | `test_notifications_page_is_signed_in_only_and_read_only` (Group B's) asserted `<div class="cc-notify-head">` and no `<form>` in main. Updated to the visible `<h1>` and exactly one form, the Mark-all-as-read POST. | Same reasoning as plan J-9: our own test of a page P19 tells us to change (19f C "Mark all as read"). |
| J-38 | 19f D "a GET never creates a row" is superseded by 19h-1 `account_for` on Profile GET; an invalid intro post still creates nothing (it re-renders read-only). | Plan Phase 6 task 9, R-6. |
| J-39 | Log in `<title>` stays "Sign in — Campus Compass"; the page heading and button say "Log in". Group D's `test_student_facing.py::test_login_page_loads` asserts "Sign in" and is not ours to edit. | Orchestrator rule (no other groups' tests); J-36. Flag D-4 below. |
| J-40 | The demo-accounts line is kept exactly as Group D's view passes it, including the shared password variable (it was already on the page). | Orchestrator: "demo-accounts line stays"; J-31; `StudentLoginView` docstring. |
| J-41 | The report picker starts in "You picked" only for an option the server marked `selected`. D's select has no empty option, so the browser otherwise auto-selects the first place; with JS, a submit with nothing picked is blocked with "Pick a place first." | Found in the screenshot check; avoids silently reporting the first building. No-JS behaviour is unchanged (D's). |
| J-42 | Saved parking cards link to `/map/` (Explore): parking has no detail page and the map has no deep link. | `urls.py`, `map.js`. |
| J-43 | Study `time_text`: a same-day range ("4:00 to 6:00 PM"), otherwise date + start; when the pill says "You're in" / "On the waitlist" the date is prefixed, since the pill no longer shows it. | `Study-Groups.dc.html` (Tre's card shows "Sun 18 Oct, 3:00 PM"). |
| J-44 | `session_cards` reads the sessions' open registration rows once (counts and viewer status together) instead of two queries, to stay within baseline + 3. | Plan acceptance (query budget) over its task wording. |
| J-45 | `redesign.css` makes `[hidden]` win inside `.cc-rd-wide` (`display: none !important`), because site.css's `display` rules on labels/chips would otherwise show hidden picker parts. | Scoped to our pages; site.css untouched. |
| J-46 | The colour tests strip the alias block before checking for `#fff`/`white`, because cc.css's own light `--on-warn` fallback is `#FFFFFF`. "white" is matched as a word, so `white-space` is allowed. | Plan Phase 1 task 1 (values copied exactly from cc.css). |
| J-47 | Phone (≤560px) buttons, chips, the Remove star and swatches get min-height/size 40px; the switch grows to 52x32. | Plan §2.5 phone check. |
| J-48 | Notification "Unread" text is a visually hidden "Unread: " prefix on the message. Templates avoid the substrings `tip-` / `update-` in rendered class names, because older Phase 11 tests search the HTML for them. | Plan §2.8; `test_phase11_updates_wiring.py`. |

## Coordination requests (still open)

- **A-1** (Group A): FYI/ack for `UserAccount` + migrations 0024/0025 + admin. **A-2**:
  reminders opt-out, if wanted. **A-3**: FYI sign-up on built-in auth.
- **D-1** (Group D): login route wrapped by `limit_login`; your class untouched; page copy
  changed, demo line kept. **D-2**: per-IP throttling in `auth_rate_limit.py`. **D-3**:
  optional real `issue_type`. **D-4 (new)**: `test_login_page_loads` pins "Sign in";
  if you change it to "Log in" we will retitle the page (J-39).
- **E-1** (Group E): optional `CAMPUS_EMAIL_DOMAINS` in settings/.env.example (code has a
  default); confirm the client-IP header on Render (U-2) and `WEB_CONCURRENCY` (R-5,
  LocMem counters are per process).
- **M-1** (Monkpeh): keep `extra_head` / `extra_body` blocks and the
  `_theme_toggle.html` slot; `profile.html` and `study.html` will conflict with 19a/19b
  (plan §7).
- **O-1** (owner): email stays out (19h-2 unbuilt). **O-3**: merge order; this branch
  still carries the Phase 8 and 13 commits.

## Known gaps

- 19h-2 not built (verification link, unverified restrictions, reset email, banner).
  Until then the `@charlotte.edu` check is not proof of ownership and "Forgot your
  password" means "ask the team".
- The AA muted-text fix and three-way theme selector are 19a's; the nav redesign is 19b's.
- Rate-limit counters are per process and reset on deploy (R-5); `X-Forwarded-For`'s
  first entry can be set by a client (U-2).
- The Tips switch is per browser only; Event reminders is read-only text.
