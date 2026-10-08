# Group B — map popup/panel favourite star (build notes)

- **Group:** B
- **Branch:** `group-b/phase5b-map-favorites`, on top of `main` (which
  already has `resources/tips.py`/`resources/favorites.py` (A-1/A-3), the
  tip form, and the detail-page stars and Saved view — see
  `07-pwa-and-phase6-plan.md` §4.2 B-5B tasks 1, 3–5, now all done).
- **Plan:** `07-pwa-and-phase6-plan.md` §4.2 B-5B task 4 (the map half of
  the star) and the Q12 decision (parking-favourite hold).
- **Scope:** only the star. B-5B task 2 ("latest signal on the map") is
  **not** built here — `map_payload()` carries no tip data, and nothing in
  `map.js` reads one. That stays a separate, not-yet-built follow-up.

## What changed

- **`resources/views.py`** — `map_payload()` takes an optional
  `favorite_ids` keyword (the dict `favorites.favorite_ids()` returns) and
  stamps `is_favorited` onto every building, resource and parking entry.
  `campus_map()` computes it from `request.user` when signed in (`None`
  otherwise, so an anonymous visit costs no extra query) and adds
  `favorite_toggle_url`, `is_authenticated` and `login_url` to the payload.
- **`resources/student_views.py`** — `favorite_toggle` no longer 404s for
  `target_type=parking` (Q12, resolved below) and returns
  `JsonResponse({"favorited": bool})` when the request's `Accept` header
  asks for `application/json`, instead of always redirecting. Existing
  form-POST callers (the detail-page star, the Saved page's Remove
  buttons) are unaffected — they don't send that header, so they still get
  the 302.
- **`resources/templates/resources/map.html`** — a standalone
  `{% csrf_token %}` before the embedded JSON payload, so `map.js` always
  has a CSRF value to send without needing `ensure_csrf_cookie` or reading
  the cookie directly.
- **`static/resources/map.js`** — `starShell()` goes from an always-disabled
  placeholder to `starShell(targetType, targetId)`: signed out, a plain
  `<a>` to sign in (same treatment as the detail pages'
  `_star_shell.html`); signed in, a real `<button>` that POSTs to
  `favorite_toggle_url` over `fetch` (`Accept: application/json`,
  `X-CSRFToken` from the new hidden input) and flips its own state from
  the JSON response — no page reload, no re-fetching the map. A
  `favoriteIds` set per target type (seeded from `map_payload`'s
  `is_favorited` flags) tracks state client-side so reopening a panel, or a
  second pin for the same place, still shows the right star without asking
  the server again. The three call sites (resource popup, building panel,
  parking panel) now pass their own `(type, id)`.
- **`static/css/map.css`** — `.cc-star` is a real pointer-cursor control
  now (was `cursor: not-allowed`), plus `.cc-star--active` (filled, uses
  `var(--accent)` from `site.css`, which `map.html` always loads first via
  `base.html`).
- **Q12 (parking-favourite UI hold), resolved 2026-10-08:** the plan's own
  recommendation was "(b) after the midterm" once A-3 shipped — both are
  now true, so the hold lifts. `favorite_toggle` and the map's parking
  panel star work for parking exactly like buildings and resources. The
  Saved page's parking section is still a separate, not-yet-built UI piece
  — parking favouriting today is reachable only through the map star and
  the function layer (`favorites.toggle_favorite`/`favorites_for`), not
  through `/saved/`.

## How to run it

Same as the rest of the project: `python manage.py migrate`,
`python manage.py seed_demo`, `python manage.py runserver`. No new
dependency, no settings change, no migration
(`makemigrations --check --dry-run` says "No changes detected").

Sign in as `test-0001` / `test-0002` / `test-0003` (password in
`resources/seed_demo_data.py`), open `/map/`, tap a building pin, a
resource pin's popup, or a parking pin, and click the star. It should fill
in place with no reload; reopening the panel (or the page) keeps the
filled state; `/saved/` lists the building/resource afterward (not
parking, by design — see above).

Tests: `pytest -k map` covers the new payload fields
(`test_map_payload_marks_anonymous_pins_unfavorited_and_has_no_login_url`,
`test_map_payload_marks_the_signed_in_users_own_favorites`), the fixed
query count signed in
(`test_map_page_query_count_does_not_grow_when_signed_in_with_favorites`),
the JS wiring itself
(`test_map_has_a_favourite_star_on_buildings_resources_and_parking`), and
`favorite_toggle`'s JSON path and the parking unblock
(`test_favorite_toggle_returns_json_when_asked_instead_of_redirecting`,
`test_favorite_toggle_works_for_parking`). Full suite: 330 passed.

## Manual check performed

Verified live in a browser against this branch, signed in as `test-0001`:
toggled the star on a parking lot panel, a building panel and a resource
popup — each filled immediately with no console errors, no page reload,
and the two non-parking favourites then appeared on `/saved/`. Signed out,
the same three stars render as a "Sign in to save places" link instead of
a button (`find` confirmed the link's accessible name). Test favourites
created during this check were deleted afterward so they don't linger in
the local seed data.

## Deviations and decisions

- **CSRF via a hidden input, not the cookie.** `campus_map` wasn't
  decorated with `ensure_csrf_cookie` and nothing on `/map/` rendered
  `{% csrf_token %}` before this, so the `csrftoken` cookie wasn't
  guaranteed to exist on a direct visit to the map. A standalone
  `{% csrf_token %}` (same trick `saved.html`'s Remove forms rely on,
  just not inside a `<form>`) sidesteps that without adding a decorator.
- **No optimistic UI.** The star disables itself for the duration of the
  fetch and only changes state from the server's response; on a failed
  request it just re-enables in its last known-good state rather than
  flipping and rolling back. Simpler, and failures here are cheap to retry
  (just click again).
- **`favoriteIds` is client-side, per-pageload state**, not re-synced from
  the server after a toggle — reasonable for a single map session; a
  second tab or a second device won't see the change until its own next
  load, same as the rest of this app's non-realtime pages.

## Cross-group flags

- None. Both of this task's dependencies (A-3, and the midterm passing)
  were already met; nothing here is blocked on another group.
- B-5B task 2 (latest signal on the map) is still open and is the natural
  next piece if the team wants the map to show live availability, not just
  favourites.
