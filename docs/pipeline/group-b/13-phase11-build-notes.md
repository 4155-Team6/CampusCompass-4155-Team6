# Group B — Phase 11 build notes (tasks 1, 2, 5, 6, 8)

Branch: `group-b/phase11`, off `main`. It is independent of
`group-b/phase10-tips-ui`, and both edit `site.css` and `map.js`, so expect
small merge conflicts at the end of `site.css` (each adds the
`a.cc-chip` / `.cc-chip[aria-current]` rule) when the second one merges.

## Task status

| Task | State |
|---|---|
| 1. Rename "Map" to "Explore" (renamed again to "Resources" in Phase 20f) | Done: nav tab label and page title. The route (`/map/`, url name `map`) is unchanged so links and installed PWAs keep working. The PWA manifest has no shortcuts, so there was nothing to rename there. |
| 2. Month grid, week view, compact list; list default on narrow screens | Views done. **Study sessions and the club events / study sessions / all filter wait on Phase 14** (Group A's `group-a/phase14-study-sessions`, not merged; owner decision). |
| 5. Near Me category filter client-side | Done. |
| 6. Dark theme with a toggle that remembers the choice | Done. |
| 8. Promotion notification and unread badge (`notifications_seen_at`) | Already on `main` before this branch: `_promote_next_waitlisted` notifies (`resources/events.py`), and the bell badge reads `NotificationState.notifications_seen_at` (PR #55). Nothing added. |

## Decisions made

- **Task 2:**
  - Views are picked with `?view=list|week|month`. Weeks run Sunday to
    Saturday. The month and week views page with `?month=YYYY-MM` and
    `?week=YYYY-MM-DD`, and keep the search, club, type, past and sort
    filters.
  - **With no view chosen, the page carries both the list and the month
    grid, and CSS picks one at the 720px breakpoint the nav already
    uses.** That keeps the list as the default on narrow screens without
    JS. Wide screens default to the month grid.
  - All three views read the same filtered queryset, so an event shows
    the same way in each, and a past event stays hidden in the grid unless
    "Include past events" is on.
- **Task 5:**
  - Near Me now fetches the unfiltered top 20 (`NEAR_ME_LIMIT`) once, and
    the category chips narrow that list in the browser with no re-fetch.
  - As the task specifies, a category with nothing in the top 20 shows
    "None of the nearby places match", even if a farther match exists.
  - `near_me` still accepts `category` params; map.js just doesn't send
    them.
- **Task 6:**
  - The toggle lives on the Profile page, signed in or out. The nav keeps
    its four tabs.
  - With no saved choice, the theme follows the device's
    `prefers-color-scheme`, as the map page already did.
  - The choice is remembered per browser in `localStorage`, not per
    account. That needs no new model field, which would be Group A's.
  - `static/theme.js` loads in `<head>` without `defer`, so a saved
    choice applies before first paint.
  - Dark values are map.css's existing dark palette, now applied
    site-wide. This replaces the earlier "dark mode only on the map" owner
    decision, as the plan's task 6 requires.

## Files

- `templates/base.html` (Explore label, theme script)
- `resources/templates/resources/map.html` (page title)
- `resources/event_views.py`, `resources/templates/resources/events.html`
  (task 2)
- `static/resources/map.js` (task 5)
- `static/theme.js`, `resources/templates/resources/_theme_toggle.html`,
  `resources/templates/resources/profile.html` (task 6)
- `static/css/site.css`, `static/css/map.css` (dark tokens, calendar)
- `resources/test_phase11_ui.py` (new, 16 tests, 21 cases with parameters)

## Testing performed

- `resources/test_phase11_ui.py` covers:
  - **Task 1:** the nav says Explore on five pages, and the title.
  - **Task 2:**
    - the both-views default
    - the same event in list, week and month
    - week and month date bounds
    - filters carried across views
    - past events hidden in the grid
    - bad parameters falling back
    - Sunday week start
  - **Task 5**, against the map.js source: no category params in the
    fetch, chips re-render without re-fetching, and results are filtered
    by `matchesFilter`.
  - **Task 6:** the script loads in `<head>` without defer, the toggle is
    on Profile signed in and out, theme.js reads and writes `localStorage`,
    and both CSS files carry the device and toggle rules.
- black, ruff, and `node --check` on `map.js` and `theme.js` all pass.
- The full suite gives 421 passed and 2 failed on local SQLite. The two
  failures are the existing Postgres-only concurrency tests
  (`test_club_succession`, `test_events`), which fail the same way on
  `main`.
- **Not done:** a live browser pass of:
  - the month grid's width inside `.cc-page`
  - dark mode on every page
  - the toggle's no-flash load
  - Near Me filtering on a phone

## Waiting on other groups

- **Group A, Phase 14:** study sessions, so task 2 can list them with the
  club events / study sessions / all filter.
