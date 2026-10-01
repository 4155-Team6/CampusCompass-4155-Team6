# Group B — Phase 4 live and phone checklist (for the owner)

Run this after `group-b/phase-6` is merged to `main` and Render has
deployed. Nothing here needs code. Record each row as pass/fail with the
device, OS version and browser, then copy the results into a "Live
verification" section of `README.md` in this folder.

Live site: https://campus-compass-hz5d.onrender.com (the free instance sleeps
after about 15 minutes idle; open it once and wait about a minute first).

Browsers only share location over HTTPS, so the location rows only work on
the live site, not on a laptop's `localhost` from a phone.

## Before you start
- [ ] One iPhone (Safari) and one Android phone (Chrome).
- [ ] Location services on for the browser (Settings → Privacy → Location
      on iOS; site settings in Chrome on Android).
- [ ] On campus if possible. Off campus works too: the panel says you seem to
      be off campus and suggests picking a building.

## API (any browser, desktop is fine)
- [ ] N4a. `/api/near-me/?building=<any building id>` returns JSON with
      1–20 `results`, each with an `id` that is a resource (open
      `/resources/<id>/` for one to confirm), never a parking facility.
- [ ] N4b. `/api/near-me/?lat=abc&lng=1` returns status 400 with an `error`.

## On each phone, in the browser
- [ ] N1. Open `/map/`, tap **Near me**. The location prompt appears; allow
      it. A ranked list with walk times appears, and a blue dot marks you.
- [ ] N1b. Expand a result: it shows Priority (tier), Distance and
      Availability. There is **no score** and **no open/close time**.
- [ ] N1c. "Show on map" flies to that resource and opens its popup.
- [ ] N2. Deny location (or turn it off for the browser), tap Near me again:
      the panel says location is off and shows the "From" building menu.
      Pick a building: a ranked list appears.
- [ ] N3. Select the **Food** chip, then Near me: only food is listed. Clear
      the chip: the list re-ranks with everything.
- [ ] N5. Tap a parking pin first, then Near me: the Near me panel replaces
      the parking panel and works the same.

## On each phone, in the installed app (after the PWA is live)
- [ ] Repeat N1 and N2 inside the home-screen app. On iOS the app asks for
      location separately from Safari; that's expected.

## Desktop sanity check
- [ ] Chrome desktop at `/map/`: Near me with location allowed, then from a
      building. No errors in DevTools → Console.

## Record
| Row | Device / OS / browser | Pass/fail | Notes |
|---|---|---|---|
| N4a | | | |
| N4b | | | |
| N1 | | | |
| N1b | | | |
| N1c | | | |
| N2 | | | |
| N3 | | | |
| N5 | | | |
| Installed app N1/N2 | | | |
