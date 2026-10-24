# Demo data expansion

`python manage.py seed_demo --full` loads the expanded demo data on top of the original seed. `build.sh` uses `--full`, so every deploy looks populated. Plain `seed_demo` stays small, which the existing tests rely on. Everything is idempotent: a second run creates nothing.

## What it creates (checked by `resources/test_seed_expansion.py`)

| Data | Plain seed | With --full |
|---|---|---|
| Users | 3 | 40 (`test-0001` to `test-0040`, all "Testuser"). Ten can log in with the shared demo password; the rest have unusable passwords, which keeps seeding fast |
| Clubs | 8 | 48 (43 approved, 5 pending) across 11 categories |
| Active memberships | about 10 | 558, with every role filled, plus 36 pending join requests for the Manage tab |
| Events | 10 | 91: club events, campus events hosted by the Student Activities Board, 7 study sessions (one always in progress), 16 past events, one cancelled |
| Registrations | 3 | 511, including two on waitlists |
| Tips | 12 | 132, including every Phase 10 tip type and 357 confirm votes; the availability ones are re-based on every seed and by `roll_demo_dates` so they stay live (see `docs/setup.md`) |
| Favourites | 0 | 23 saved places for `test-0001` to `test-0008` (buildings, resources and parking) |
| Reports | 0 | 18 (2 more are in the data and load once `Report` can target a tip), covering open, in progress, resolved and dismissed, two older than 14 days |
| Resources | 71 | 80: eight Atkins study areas and the Student Union Theater |
| Notifications | 7 | 60, with a small unread badge for test-0001 to test-0003 |

## Fields it fills when they exist

The loader skips what is not built yet and logs it. These start working the day the migration lands:

- `Club.category`, `description`, `contact_email`, `meeting_info`
- `contact_name`, `contact_email`, `contact_phone` on `Building` and `ParkingFacility`: filled only when all three are blank, so a contact an admin set (even partly) is never touched by a re-run
- `Event.resource`
- `Screening` (title, rating, runtime_minutes, synopsis, start_time): 126 showtimes over 42 days (six weeks) at the Student Union Theater

All of these were tested against a throwaway copy of the models that added exactly those fields.

## Notes

- A failing section does not stop the others, but the command then exits non-zero and names the failed sections, so `build.sh` stops the deploy instead of shipping a half-seeded site. Sections run in their own transactions, so a failed one leaves no partial rows.
- Re-running is safe for hand edits: existing events keep their `status` (their times are re-anchored to today), and notification state is only written when it is first created. The exception is `test-0001` to `test-0003`, whose bell is reset on every run so they keep the small unread badge.
- Times are relative to the day you run the command, so redeploy or rerun before a demo to put the "this week" events in the right week.
- Contacts are fictional (`example.edu`, 555-01xx). Replace them with real office contacts in the admin; the seed only fills a contact whose three fields are all blank, so your edit survives every deploy.
- `check_seed_drift` covers the expanded seed too (Phase 18 task 11, `resources/seed_drift_expansion.py`) and now exits non-zero on drift. It checks expansion users, friendships, extra categories and resources, clubs with their default roles and members, join requests, club info, that `featured_clubs()` is not empty, events (including their resource link), registrations (not for an event that has already ended, which the seed cannot register anyone for), the Student Union Theater screenings, and the door-access windows and calendar periods. It does not check tips, reports, notifications, contacts or an event's `status`, which people edit. Dates are not compared with today: the seed anchors events to the day it runs and `roll_demo_dates` moves them on by whole weeks, so an event passes if it is at the right time of day and on the seed's day or a whole number of weeks from it, and a showtime if it is at one of the seed's slots with a film the seed puts there. A lean seed (no `--full`) skips these checks.
- Each phase should add its own section to the generator, as Phase 15 already says.
- Files: `resources/seed_demo_expansion_data.py` (data), `resources/seed_demo_expansion.py` (loader), `resources/test_seed_expansion.py` (tests).

## Contacts and re-seeding: two things to know

- **All-blank only.** The seed fills a building's or parking facility's contact
  only when contact_name, contact_email and contact_phone are all blank. If any of
  the three has a value, all three are left alone, so a real name never sits next to
  a demo email or phone. (A whitespace-only value counts as blank.) The flip side:
  a half-filled contact stays half-filled, so fill in all three fields.
- **A cleared contact comes back.** `seed_demo --full` runs on every deploy
  (`build.sh`), so a contact an admin deliberately blanks is refilled with the demo
  value on the next deploy. To keep one effectively empty, enter a placeholder such
  as "No contact (see Student Affairs)". A real "do not seed" flag is a follow-up
  for the owner; it would need a model field.
