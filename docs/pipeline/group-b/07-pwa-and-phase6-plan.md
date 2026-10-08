# Group B — PWA, integration with main, and the rest of Phases 1–6

Revised 2026-09-30, the evening before the midterm demo (Thursday
2026-10-01, on the live site https://campus-compass-hz5d.onrender.com,
which deploys from `main`).

> **Owner decisions, 2026-09-30 (latest). These override everything below.**
> - **Group B only.** Plan and build Group B's work. Other groups' remaining
>   tasks appear only as dependencies or requests, not as work to plan in
>   detail.
> - **Q9 (Render and live admin access) is dropped.** It's unrelated to what's
>   being added.
> - **Pages are Group B's; logic is Group D's.** Group B's pages are the ones
>   students see. Group D's back-end functions and views do the work behind
>   them.
> - **No commits, pushes, pulls, merges or PRs without the owner's
>   permission, step by step.** The critical path below is a sequence to
>   propose, not to run unattended.
> - **Ignore the clock.** Drop every cutoff time and the "before the
>   midterm" deadline framing. Build properly, in order, and ask before each
>   git step.
> - **Parking favourites are back in scope** (Q12): they're unrelated to deck
>   fill counts. Group D's parking pins mean there's somewhere to click, so
>   the star goes in the parking-pin popup, plus a Parking section on Saved.
>   Space counts are still not shown until Phase 8, and there are still no
>   `/parking/` pages.
> - **Q10, member management:** a **Manage tab/section on the club page** (owner confirmed). The
>   design reference has no club-management screen (it only says officers
>   see attendee lists), so this follows the plan.
> - **Q13, the bell:** the design reference ("Notifications" section) shows
>   one chronological list in a card headed by a bell icon (`#i-bell`), with
>   type shown by icon (up-arrow, calendar-x, user-check, crown), relative
>   times, "Scroll for older", and in-app only. It does **not** say where the
>   bell sits, and its nav has four slots. So: a bell icon near the header,
>   not a tab, opening that list (owner confirmed).

Branch state when this was written:
- Local `group-b/phase-6` is at `cfca6c2`. That is published `group-b/phase-5a`
  (`5227774`) plus the Phase 6 shells. Both sit on `group-b/phase-4`
  (`4883c6f`), which sits on old main `8c3779a`.
- `origin/main` has Group D's PRs #37 (`fb945ed`) and #38 (`f968aeb`). The
  facts about main used here come from the "Appendix: R0 facts" at the bottom,
  which was checked against `origin/main`.

Order of authority: the owner decisions below, then the R0 appendix, then the
master plan `docs/pipeline/shared/01-plan.md`, then the rest of this file, then
`05-06-plan.md`.

> **Owner decisions, 2026-09-30.** These override anything below that disagrees.
>
> *New tonight:*
> 1. **Phase 4 is resumed.** The PR into `main`, the live-URL check and the
>    real-phone Near Me test are back on (Phase 4W below).
> 2. **The PWA is demoed at the midterm tomorrow.** It must be merged to
>    `main` and live before the demo. This replaces the old "merge after the
>    midterm" recommendation (old Q4). The same-day sequence is §0.
> 3. **PR shape (Q3): recommended, owner to confirm.** Two PRs, in this
>    order: (1) a small PWA PR from `group-b/pwa`, cut from `origin/main`;
>    (2) **one combined PR** from `group-b/phase-6` with Phase 4, 5A, the
>    Phase 6 shells and the integration with main. See §0 for why.
> 4. **Everything unfinished in master-plan Phases 1–6 is planned in §4**,
>    for all groups. Group B gets full tasks. For other groups, this plan gives
>    only the interfaces and acceptance criteria Group B needs.
>
> *Still in force (earlier today and 2026-09-29):*
> - **Group B's design wins, and Group D's code runs.** Where both groups built
>   the same thing, Group D's views, routes, forms and functions are the ones
>   that run. Group B supplies the templates, the nav and the CSS, and retires
>   its own duplicate `club_detail` view, report view, and login/logout
>   routes. Group B writes **no** POST handlers for club actions or reports.
>   - Club page: D's `club_detail` view renders Group B's redesigned
>     `resources/club_detail.html`, using D's context (`membership`,
>     `can_approve`, `can_manage`, `pending_requests`, `active_members`,
>     `add_form`).
>   - Actions: Group B's buttons post to D's `club_join`, `club_leave`,
>     `club_add_member`, `club_approve_member` and `club_remove_member`, and
>     use D's `AddMemberForm`.
>   - Reports: "Report a problem" links go to D's
>     `/reports/new/?target_type=…&target_id=…`, rendered with Group B's
>     redesigned `report_form.html`. D's form already handles parking.
>   - Login: D's `StudentLoginView` and the `accounts/login/` and
>     `accounts/logout/` routes in `campus_compass/urls.py` stay. Group B's
>     `registration/login.html` design is used.
>   - Nav: Group B's four tabs (Map, Events, Saved, Profile) replace D's nav
>     links. Sign in and sign out live on Profile. "Register a club" and
>     "Report" stay reachable from the clubs pages, Profile and the detail
>     pages.
>   - Still Group B's: the members, transfer and leave-confirm pages, and
>     Profile. They call D's read helper `user_has_club_permission`, which
>     replaces `is_president_or_staff`.
>   - Anything that would leave D code unused, or that needs D code changed,
>     goes to Group D as a coordination item. It is not worked around.
> - **Parking:** D's deck and lot pins stay on the map, with **no space
>   counts** until Phase 8. Parking pages, favourites and reports from Group
>   B's UI stay on hold. D's report form handling parking is fine.
> - **Login page:** no demo usernames or password, even though D's view passes
>   them.
> - **App name:** "Campus Compass", for both `name` and `short_name`.
> - Tips are anonymous. Role changes are admin-only. Near Me scores and
>   open/close times are never shown to students. Dark mode only on `/map/`.
> - Group B edits only its own files and `docs/pipeline/group-b/`. It does not
>   edit other groups' files, `resources/testqueries.md` or the shared plan.
>   Needed changes there are coordination items (§4.3).
>
> *Superseded by the above (kept here so nobody follows them by mistake):*
> the old Phase R "Group B routes shadow Group D's" approach, the template
> renames in old R1, Group B's own action handlers (old 6W "H1"), old Phase
> 6X, old Q4 "merge PWA after the midterm", old Q6, and the "Phase 4 wrap on
> hold" line in `05-06-plan.md`. Q5 is moot (sign-in goes to `/map/` on main).

> **What this plan could and could not check.** The planning session read
> the working tree of `group-b/phase-6` only, with no `git`. Facts about
> `origin/main` come from the R0 appendix. Things the appendix does not cover
> are listed as checks in task I0. Anything this plan says about main beyond
> the appendix is marked "(verify)". Follow the code, not this plan, if they
> disagree, and write the difference in the build notes.

---

## 0. Before the midterm (tonight and tomorrow morning)

**Goal for the demo:** the live site shows Group B's work (Near Me, the nav,
detail pages, Profile, club pages) running on Group D's merged code, and it
installs to a phone home screen as "Campus Compass".

**Why two PRs, PWA first (Q3).** The PWA is small, touches no Phase 4/5/6
code, and is the item the owner has promised to demo. Shipping it first from
`origin/main` means it is live even if the large PR runs out of time. The
large PR has to be one PR because `group-b/phase-6` already contains Phase 4
(`4883c6f`) and Phase 5A (`5227774`, published). Splitting Phase 4 out would
mean merging main into `phase-4` and then `phase-4` into `phase-6`: two
conflict sessions tonight instead of one, and the integration with Group D's
code (which is the hard part) happens on `phase-6` either way.

### 0.1 Critical path

Times assume one person driving a coding agent. "Cutoff" means: if the step
is not done by then, go to the fallback, don't push on.

| # | Step | Effort | Depends on |
|---|---|---|---|
| 0 | **Pre-flight.** Find out the demo start time (Q8). Confirm someone can open the Render dashboard tonight and tomorrow morning (for rollback), and that a live admin login exists (for approving a demo club) (Q9). `git fetch`. `git branch backup/phase-6-pre-sync cfca6c2`. `git config rerere.enabled true`. Open the live site and note what works now (the baseline). | 15 min | — |
| 1 | **Build the PWA** on `group-b/pwa` from `origin/main` (Phase P, tasks 1–5). | 1.5–2 h | 0 |
| 2 | **Check it locally**, including the production-static check in Phase P (a missing static file makes every page a 500 when `DEBUG=False`). | 20 min | 1 |
| 3 | **PWA PR**: push, open the PR, CI green (lint + Postgres tests, about 5 min), merge. Render auto-deploys (build is `pip install`, `collectstatic`, `migrate`, `seed_demo`; expect 3–8 min). | 30 min | 2 |
| 4 | **Verify the PWA live**: desktop DevTools check plus install on one iPhone and one Android phone (checklist §0.3, rows P1–P6). **Cutoff for steps 1–4: 22:30 tonight.** | 20 min | 3 |
| 5 | **Integrate** `group-b/phase-6` with `origin/main` (now including the PWA): Phase I, tasks I0–I8. Can start in parallel with steps 1–4 if a second person or agent is available (I0 reading and I1 merge don't depend on the PWA; merge main again after step 3, which only adds the PWA files). | 3–4 h | 0 (and 3 for the final main merge) |
| 6 | **Combined PR**: push, open the PR (open it as a draft early so CI runs on Postgres while you're still clicking through), CI green, merge, deploy. **Merge cutoff: 01:00 tonight. Absolute cutoff: 08:00 tomorrow or 3 hours before the demo, whichever is earlier.** Nothing merges to `main` after that. | 45 min | 5 |
| 7 | **Live checklist** §0.3, all rows, on the live URL. Record the results in `README.md` "Live verification" (Phase 4W). | 45 min | 6 |
| 8 | **Stage demo data on live**: an approved club whose president is a seeded test account, and a second test account that has not joined (§0.3 row C1). | 20 min | 6 (and Q9) |
| 9 | **Morning warm-up**, 60–90 min before the demo: open the live site (the free Render instance sleeps after about 15 min idle and takes about a minute to wake), then rerun the short checklist (rows marked *). Keep the phones' installed apps signed in. | 30 min | 7 |

**No Group B change needs a migration.** Phase 4, 5A, the Phase 6 shells,
the PWA and the integration add no models and no migration files. The only
migrations involved are Group D's, which are already on `main` and already
applied on the live database. Check this before each PR: `git diff
--name-only origin/main...HEAD -- resources/migrations` must print nothing,
and `python manage.py makemigrations --check --dry-run` must say "No changes
detected". This is what makes rollback safe: rolling back code never leaves
the database ahead of the code.

### 0.2 Fallbacks

| If… | Then |
|---|---|
| The PWA isn't merged and verified by 22:30 | Don't merge it tonight in a hurry. Demo installability locally: `runserver`, Chrome on the laptop at `http://localhost:8000` (service workers work on localhost), DevTools → Application → Manifest and the install icon. Say plainly that it isn't on the live site yet. Carry on with step 5. |
| The PWA deploy breaks the live site | Render dashboard → the service → Events → **Rollback** to the previous deploy (about 2 min, no rebuild). Then open a PR on GitHub that reverts the PWA merge so the next auto-deploy doesn't bring it back. If phones already installed a bad worker: deploy the kill-switch `sw.js` (Phase P risks). |
| The combined PR isn't green, or isn't verified locally, by the merge cutoff | **Don't merge.** Live stays as `main` + PWA. Demo Group B's Phase 4/5A/6 work from the laptop: `runserver` on `group-b/phase-6` with a seeded local database. Near Me works on desktop Chrome at `localhost` (allow location, or use the building selector). Phones can't reach a laptop's localhost over HTTPS, so show Near Me on phones only if it's live. `python manage.py rank_nearby` and `04-ranking-demo.md` still cover the ranking and the "ORM against Postgres" ask from the master plan's midterm row. |
| The combined PR is merged but the live site is broken | Render **Rollback** to the previous deploy at once (safe: no Group B migrations). Then a PR with `git revert -m 1 <merge commit>` on main, so the next deploy stays good. Note: re-merging that work later means first reverting the revert. Demo from the laptop as above. |
| Render's build itself fails (for example, `collectstatic` can't find a file) | The previous deploy keeps serving; nothing to roll back. Fix forward only if the fix is one line and CI is green before the cutoff. Otherwise revert the merge on main. |
| CI fails only on Group D tests that check markup Group B replaced by owner decision | See Q11. Without Group D's yes (or the owner's) tonight, the combined PR does not merge. Use the laptop fallback. |

### 0.3 Pre-demo live checklist

Run on the live URL after step 6, and again (rows marked *) in the morning.
Record each row as pass/fail with device, OS and browser.

**Pages (anonymous, phone and desktop)**
- [ ] *L1. `/` loads. Nav shows exactly Map, Events, Saved, Profile, and no
      Sign in, Register or Report links.
- [ ] *L2. `/map/` loads with building and resource pins and D's parking pins.
      A parking popup shows no space count. Chips filter. Search for a
      building name lists its resources under it. Tapping a building opens
      the panel with a "Details" link.
- [ ] L3. A building "Details" page and a resource "Details" page load. Each
      "Report a problem" link opens `/reports/new/?target_type=…&target_id=…`
      with Group B's styling (anonymous: goes to sign-in first, if D's view
      requires login (verify)).
- [ ] L4. `/clubs/` lists approved clubs. A club page loads and shows "Sign
      in to join".
- [ ] L5. `/events/` and `/saved/` show their placeholders. `/profile/` shows
      a Sign in button.
- [ ] L6. No page shows a Near Me score or open/close times.

**PWA**
- [ ] *P1. Desktop Chrome, DevTools → Application → Manifest: no errors, name
      "Campus Compass", three icons. Service Workers: `/sw.js` activated,
      scope `/`.
- [ ] P2. Android Chrome: menu → Install app (or Add to Home screen). The
      green compass icon appears, labelled "Campus Compass". It opens `/map/`
      with no address bar.
- [ ] P3. iOS Safari: Share → Add to Home Screen. The icon is the green
      compass, not a screenshot. The label reads "Campus Compass" (iOS may
      shorten it on the home screen; that's expected). It opens `/map/` with
      no Safari toolbar. The status bar is readable, and the tab bar sits
      above the home indicator.
- [ ] P4. In the installed app on both phones: the tabs work, and the app
      stays inside the app window when moving between pages.
- [ ] P5. Desktop DevTools → Network → Offline, reload `/map/`: "You're
      offline" appears, not an old copy of the map. Back online, reload shows
      the live map.
- [ ] *P6. Sign in inside the installed app (on iOS this is a separate sign-in
      from Safari; that's expected) and confirm Profile shows the account.

**Near Me (phone, installed app or browser)**
- [ ] *N1. Location allowed: tap Near me, the prompt appears, allow. A ranked
      list with walk times appears with a blue location dot. Expanding an
      entry shows tier, distance and availability, and no score.
- [ ] N2. Location denied (deny the prompt, or turn off location for the
      browser/app): the panel says so and shows the building selector.
      Choosing a building gives a ranked list.
- [ ] N3. With the Food chip selected, Near Me lists only food.
- [ ] N4. `GET /api/near-me/?building=<any id>` returns 200 JSON with 1–20
      results. `?lat=abc&lng=1` returns 400 with a JSON `error`.

**Sign-in and clubs** (use two seeded test accounts; the password is in
Group D's seed file, never written in Group B docs or on the login page)
- [ ] *S1. Login page shows Group B's copy and **no** username list or
      password. Signing in as test account A lands on `/map/`. A wrong
      password stays on the login page with an error.
- [ ] S2. Profile shows A's name, "Submissions this week: N of 25", My clubs,
      and a Sign out button. Sign out lands on the landing page.
- [ ] C1. Staging (step 8): account A owns an approved club. If the seed
      doesn't already create one (verify), sign in as A, register "Demo
      Club" from `/clubs/`, then approve it in `/admin/` (needs Q9). A is its
      President.
- [ ] *C2. As account B: open Demo Club, press **Request to join**. The page
      says the request was sent / pending. Pressing again doesn't create a
      second request.
- [ ] *C3. As account A: open Demo Club. The manage section lists B under
      pending requests. **Approve** → B is listed as an active member.
- [ ] C4. As account B: the club page shows "You're Member" (D's default
      role title) and a "Leave club" link. Leave → confirm → B is no longer a
      member and sees Request to join again.
- [ ] C5. As account A: Decline and Transfer presidency show as "Coming
      soon" (disabled). There is no role picker.

---

## 1. Project summary

This is a Group B sub-plan. It covers four things:

1. **Master-plan Phase 3 task 9:** a web app manifest, icons and a minimal
   service worker, so students can add Campus Compass to an iPhone or Android
   home screen and open it full-screen. It deliberately does not make the
   site work offline (that's Phase 9).
2. **Bringing Group B's Phase 4, 5A and 6-shell work onto `main`**, on top of
   Group D's merged club membership, sign-in, report form and parking pins.
   Group D's code does the work; Group B's pages are what students see.
3. **Finishing Phase 4**: checking Near Me on the live site and on real
   phones.
4. **A list of everything still unfinished in Phases 1–6, for every group**,
   with what Group B needs from each group and what Group B builds once it
   arrives (tips, favourites, the notification bell, and the remaining club
   screens).

## 2. Tech stack

Tech stack: per `docs/pipeline/shared/01-plan.md`, no changes. The PWA adds no
dependency (icons are drawn with Pillow, already in `requirements.txt`) and no
`settings.py` change.

## 3. Phased breakdown

```
P  (PWA, group-b/pwa from origin/main) ──► PR 1 ──► live          (tonight, first)
I  (integrate group-b/phase-6 with origin/main) ──► PR 2 ──► live (tonight, cutoff §0)
4W (Phase 4 live + phone verification)  after PR 2 is live
```

P and I share nothing except `templates/base.html` (P adds `<head>` lines,
I keeps Group B's `<body>` nav) and the end of the test suite (P puts its
tests in a new file to avoid that). Later Group B phases (5B, 5C, 6R) are in
§4, because each waits on another group.

Conventions (from `05-06-plan.md` §3, still in force):
- new Group B Python goes in Group B modules (`club_pages.py`,
  `student_views.py`, `student_forms.py`, and the new `pwa.py`)
- Group B adds or removes only its own lines in `resources/urls.py`
- all database text is escaped (template auto-escaping; `textContent` in JS)
- CI (black, ruff, pytest on Postgres) must be green before any merge

---

### Phase P: installable PWA (Phase 3 task 9)

**Goal:** the live site installs to an iOS or Android home screen and opens
full-screen, and never shows a stale page.

**Deliverable:** on the live URL, `/manifest.webmanifest` and `/sw.js` exist,
every page links them, Chrome reports the site installable, and the installed
app opens `/map/` with no browser address bar.

**Branch:** `group-b/pwa`, cut from `origin/main`, merged tonight as PR 1.

**Caching strategy (decided): no Cache Storage at all.** Page loads pass
through to the network; a failed page load gets a small "You're offline" page
built inside the worker. Why:
- Installability needs a manifest, icons, HTTPS and a registered service
  worker (older Chrome also wanted a `fetch` handler). It doesn't need
  offline caching.
- Pages here hold data that goes stale or is per-user: availability,
  membership state, CSRF tokens, signed-in state. A cached page would show a
  wrong club state or post an expired CSRF token (a 403). Doing caching
  safely is Phase 9 work.
- Static files are already fingerprinted by WhiteNoise
  (`CompressedManifestStaticFilesStorage`) with long cache headers, so the
  browser cache already gives the speed benefit.
- OpenStreetMap tiles are cross-origin and their usage policy is against bulk
  caching. The worker never touches them.

**Tasks** (1 first; 2 and 3 can run alongside it; 4 needs 1–3; 5 last)

1. **Icons.** New management command
   `resources/management/commands/make_pwa_icons.py` (Pillow).
   - `--output DIR`, default `static/icons/`. Deterministic output (same bytes
     every run).
   - Files: `icon-192.png` (192×192), `icon-512.png` (512×512),
     `icon-maskable-512.png` (512×512), `apple-touch-icon.png` (180×180),
     `favicon-32.png` (32×32).
   - Design: full-bleed square in UNCC green `#005035` (no transparency, no
     rounded corners); a white compass ring; a needle with a gold `#a49665`
     north half and a white south half.
   - Glyph size: inside a circle of radius 35% of the width for the "any" and
     Apple icons; 30% for the maskable icon (safe zone is 40%).
   - Draw at 4× and downsample with `Image.LANCZOS`. Save as RGB, not RGBA
     (iOS fills alpha with black).
   - Hand-write `static/icons/favicon.svg`, the same glyph as plain SVG
     shapes, under 2 KB.
   - Run the command once and **commit the PNGs**. The command stays so the
     icons can be regenerated.
2. **Manifest and service-worker views.** New module `resources/pwa.py`. Both
   views are `require_safe` (GET/HEAD), need no login, and touch no database.
   - `manifest(request)` returns a `JsonResponse` built from a dict, with
     `content_type="application/manifest+json"`. Icon `src` values come from
     `django.templatetags.static.static()` (hashed URLs in production).
     Fields:
     - `"id": "/map/"`, `"start_url": "/map/"`, `"scope": "/"`
     - `"name": "Campus Compass"`, `"short_name": "Campus Compass"` (owner
       decision; iOS and Android may shorten it on the home screen)
     - `"description": "Find places on campus worth going to right now."`
     - `"display": "standalone"`
     - `"background_color": "#f7f7f4"`, `"theme_color": "#005035"`
     - `"icons"`: `icon-192.png` 192x192 `"any"`, `icon-512.png` 512x512
       `"any"`, `icon-maskable-512.png` 512x512 `"maskable"`, all
       `"type": "image/png"`
     - no `orientation`, no `screenshots`
   - `service_worker(request)` renders the template
     `resources/templates/resources/pwa/sw.js` with
     `content_type="text/javascript; charset=utf-8"` and
     `Cache-Control: no-cache`, served at `/sw.js` so its scope is `/`.
3. **The service worker** (plain JS, no template variables except an
   optional version comment):
   - `install`: `self.skipWaiting()`.
   - `activate`: delete every key in `caches.keys()`, then
     `self.clients.claim()`.
   - `fetch`: only when `request.mode === "navigate"`, `request.method ===
     "GET"` and the URL's origin is `self.location.origin`, call
     `event.respondWith(fetch(request).catch(() => offlineResponse()))`.
     Everything else returns without `respondWith` (POSTs, `/api/near-me/`,
     static files, tiles, admin).
   - `offlineResponse()`: `new Response(<html>, {status: 503, headers:
     {"Content-Type": "text/html; charset=utf-8"}})`. About 10 lines: title
     "You're offline", text "Campus Compass needs a connection. Check your
     signal and try again.", a "Try again" link to `location.href`, inline
     light styles, no other files.
   - No `caches.open`, `cache.put` or `cache.add` anywhere.
4. **Wire into every page.**
   - Append to `resources/urls.py`:
     `path("manifest.webmanifest", pwa.manifest, name="pwa_manifest")` and
     `path("sw.js", pwa.service_worker, name="service_worker")`.
     (`resources.urls` is included at `""`, so these resolve at the root.)
   - In `templates/base.html` `<head>`, after the stylesheet. (On main this
     file currently has Group D's nav; P touches only `<head>`.)
     - `<link rel="manifest" href="{% url 'pwa_manifest' %}">`
     - `<meta name="theme-color" content="#005035">`
     - `<link rel="icon" href="{% static 'icons/favicon.svg' %}" type="image/svg+xml">`
     - `<link rel="icon" href="{% static 'icons/favicon-32.png' %}" sizes="32x32" type="image/png">`
     - `<link rel="apple-touch-icon" href="{% static 'icons/apple-touch-icon.png' %}">`
     - `<meta name="mobile-web-app-capable" content="yes">`
     - `<meta name="apple-mobile-web-app-capable" content="yes">`
     - `<meta name="apple-mobile-web-app-status-bar-style" content="default">`
       (not `black-translucent`, which would put the map under the clock)
     - `<meta name="apple-mobile-web-app-title" content="Campus Compass">`
     - `<script src="{% static 'pwa/register-sw.js' %}" data-sw-url="{% url 'service_worker' %}" defer></script>`
   - Make sure `base.html` loads `{% load static %}` (verify on main).
   - New `static/pwa/register-sw.js`: read `document.currentScript.dataset.swUrl`
     at the top of the script; if `"serviceWorker" in navigator`, register it
     on `window` `load`; on failure `console.warn` only. It must never break
     the page.
   - Admin pages don't extend `base.html`, so they don't register the worker.
     They are inside its scope once registered, which is harmless.
5. **Tests and notes.** Tests go in a **new file `resources/test_pwa.py`**
   (`pytest.ini` collects `test_*.py`). This deliberately differs from "append
   to `tests.py`": both PRs append to `tests.py`, and a separate file keeps
   tonight's second merge free of an end-of-file conflict. Write
   `docs/pipeline/group-b/P-pwa-build-notes.md`, including the device results.

**Settings and hosting (verified in the working tree, verify on main):**
WhiteNoise middleware and `CompressedManifestStaticFilesStorage` are set;
`build.sh` runs `collectstatic`; `conftest.py` swaps in plain
`StaticFilesStorage` for tests; production sets `SECURE_SSL_REDIRECT`. No
`settings.py` change. If any of that is wrong on main, stop and raise it with
Group E; don't edit settings.

**Acceptance criteria**
- [ ] `GET /manifest.webmanifest` (anonymous) → 200, `Content-Type` starts
      `application/manifest+json`. `json.loads` succeeds with
      `name == "Campus Compass"`, `short_name == "Campus Compass"`,
      `start_url == "/map/"`, `scope == "/"`, `display == "standalone"`,
      `theme_color == "#005035"`, `background_color == "#f7f7f4"`. `icons`
      has exactly one `192x192` `any`, one `512x512` `any` and one `512x512`
      `maskable`, each `type == "image/png"`.
- [ ] Every icon `src` starts with `/static/icons/`, and
      `django.contrib.staticfiles.finders.find()` locates each named file,
      plus `icons/favicon.svg`, `icons/favicon-32.png`,
      `icons/apple-touch-icon.png` and `pwa/register-sw.js`.
- [ ] `GET /sw.js` → 200, `Content-Type` starts `text/javascript`,
      `Cache-Control` contains `no-cache`, and `reverse("service_worker") ==
      "/sw.js"`. The body contains `addEventListener("fetch"` and
      `"navigate"`, and contains none of `caches.open`, `cache.put`,
      `cache.add`.
- [ ] `POST /sw.js` and `POST /manifest.webmanifest` → 405.
- [ ] The HTML of `/`, `/map/` and `/accounts/login/` each contain
      `rel="manifest" href="/manifest.webmanifest"`, `rel="apple-touch-icon"`,
      `name="apple-mobile-web-app-capable" content="yes"`,
      `name="theme-color" content="#005035"` and `data-sw-url="/sw.js"`.
- [ ] `apple-touch-icon.png` is 180×180 RGB; `icon-192`, `icon-512`,
      `icon-maskable-512` have their sizes and are RGB; `favicon-32.png` is
      32×32.
- [ ] `call_command("make_pwa_icons", output=<tmp_path>)` writes all five PNGs
      at their sizes; a second run produces byte-identical files.
- [ ] The maskable icon is `#005035` at the four corners and the four edge
      midpoints (outside a centred circle of radius 0.40 × width).
- [ ] Existing suites stay green; `python manage.py check` has no issues;
      `makemigrations --check --dry-run` says "No changes detected".
- [ ] **Production-static check (by hand, before the PR).** Tests use plain
      `StaticFilesStorage`, so they can't catch a file that `{% static %}`
      names but the production manifest lacks; in production that is a 500
      on every page. Check it with production storage: set `DEBUG=False`,
      `SECRET_KEY=x`, `ALLOWED_HOSTS=localhost,127.0.0.1`, run
      `python manage.py collectstatic --no-input` (must finish with no
      error), then `python manage.py runserver` and load `/`, `/map/` and
      `/accounts/login/`: each must return 200, not 500, and the icons must
      load (WhiteNoise serves the collected files). If the local setup can't
      run with `DEBUG=False` (for example `SECURE_SSL_REDIRECT` forces HTTPS
      on localhost), rely on Render's build log plus the live L1 check right
      after deploy, with the rollback ready.
- [ ] **Manual, desktop and devices:** rows P1–P6 of §0.3 pass on the live URL.

**Risks specific to P.** A bad service worker persists on phones once
installed. Mitigation: it never caches and only touches same-origin GET
navigations; `Cache-Control: no-cache` plus `skipWaiting` means a fixed
`sw.js` replaces a bad one on the next load. Kill switch: deploy a `sw.js`
whose `activate` calls `self.registration.unregister()` and does nothing else.

---

### Phase I: integrate Group B's branch with main (Group D's code runs)

Replaces old Phases R, 6W and 6X.

**Goal:** one branch, `group-b/phase-6`, containing `origin/main` (with the
PWA), where every URL reaches exactly one view, Group D's views handle every
club action, report and sign-in, and every student-facing page uses Group B's
design.

**Deliverable:** PR 2 merged to `main` and live, passing the §0.3 checklist.

**Strategy (decided):** one `git merge origin/main` into `group-b/phase-6`.
No rebase (`phase-4` and `phase-5a` are published). After the merge,
`group-b/phase-4` and `group-b/phase-5a` are frozen and superseded, not
deleted.

**Tasks** (in order; I3–I6 can run in parallel after I2)

**I0. Read main first (30 min).** `git show origin/main:<path>` for the files
below, and fill in the table in `docs/pipeline/group-b/I-integrate-build-notes.md`.
The R0 appendix already covers function signatures, flags, routes and login
settings; this is what it doesn't cover.

| Fact to record | Why |
|---|---|
| D's `club_detail` view: `template_name`, whether it needs login, whether it 404s for pending and rejected clubs, the exact context keys and what each holds (is `membership` the viewer's row or `None`; are `pending_requests` / `active_members` filled only for permitted viewers), how `can_approve` / `can_manage` are computed | I3 |
| D's action views: GET behaviour (expected 405), success redirect (R0: `club_detail`), how errors reach the user (`messages.error`? re-render?), and the POST field names `club_add_member` reads (via `AddMemberForm`) | I3 copy and tests |
| D's `report_new` view: `template_name`, login required or not, how it reads `target_type` / `target_id` (GET params, hidden fields?), the form class and field names, what it does with missing or bad params, success redirect and message, and how it shows `SubmissionLimitExceeded` | I4 |
| D's `StudentLoginView`: `template_name`; context keys besides `form` / `next` (`demo_usernames`, `demo_password`) | I6 |
| `templates/base.html` on main after PR 1: the `<head>` (with PWA lines), D's nav markup, and the messages block | I1 |
| D's tests (`resources/test_club_membership.py`, `resources/test_student_facing.py`): which ones GET a page and assert markup (nav links, login copy, demo password, club page text, report page text) | I7, Q11 |
| D's seed: test usernames, and whether it creates any club or membership | §0.3 C1 |
| Whether `resources/utils.py` (`distance_miles`) is on main | Phase 4 depends on it (§4, Group C) |

If a fact contradicts this plan, follow the code and note it.

**I1. Merge.** `git merge origin/main` on `group-b/phase-6` ("ours" = Group B,
"theirs" = main).

| File | Resolution |
|---|---|
| `templates/base.html` | Main's `<head>` (keeps the PWA lines) **plus** Group B's `<body>`: the four-tab nav, no Sign in / Register / Report links. Keep the `{% if messages %}` block (D's actions report through it if they use messages). |
| `templates/landing.html` | Ours. |
| `templates/registration/login.html` | Ours, checked against D's view context (I6). |
| `resources/templates/resources/club_detail.html` | Group B's design, rewritten against D's context (I3). |
| `resources/templates/resources/report_form.html` | Group B's design, rewritten against D's `report_new` context (I4). |
| `resources/urls.py` | Hand-merge per I2. |
| `resources/views.py` | Union. Keep every Group D function unchanged (club views, `report_new` view, `register_club_view`, parking payload code) and every Group B function (`campus_map`, `map_payload` with Details-link data, `near_me`). In `map_payload` keep both sides' keys. |
| `static/resources/map.js` | Union: Group B's Near Me, Details links, filter overlay and badge, plus D's parking-pin layer. Then, in the parking popup, **don't render any space count** (owner decision; `map.js` is Group B's file). Leave the payload as D wrote it. Check parking pins don't break the chip filter, the hidden-pin badge or Near Me (Near Me ranks `Resource` rows only). |
| `static/css/map.css` | Union: Group B's `--cc-nav-height` layout and dark tokens, plus D's parking-pin styles. |
| `static/css/site.css` | Ours for tokens and `.cc-nav`. Append D's rules only if they style markup that still renders after I3/I4 (under `/* from main (Group D) */`). Drop D's nav rules. No `prefers-color-scheme` block. |
| `resources/tests.py` | Union: keep both sides' appended sections. |
| `docs/pipeline/group-b/README.md` | Ours, then copy in (in Group B's words) any facts D's edit added. Coordination item D-9. |
| Everything else from main (`clubs.py`, `forms.py`, models, migrations, settings, `campus_compass/urls.py`, seed, D's tests, PWA files) | Theirs, as-is. |

Before committing the merge: `git diff HEAD^1 -- static/resources/map.js
resources/views.py` and `git diff HEAD^2 -- …` and read every removed line, so
neither side's code is silently dropped.

**I2. Routes in `resources/urls.py`.**
- **Remove Group B's:** `accounts/login/`, `accounts/logout/` and the
  `auth_views` import; `clubs/<int:pk>/` (`club_pages.club_detail`);
  `report/<target_type>/<int:pk>/` (Group B's report view).
- **Keep every Group D route unchanged:** `clubs/<int:club_id>/`
  (`club_detail`), `…/join/`, `…/leave/` (`club_leave`), `…/members/add/`,
  `…/members/<int:user_id>/approve/`, `…/members/<int:user_id>/remove/`,
  `reports/new/` (`report_new`), `clubs/register/`.
- **Move Group B's leave-confirm page** (currently `clubs/<int:pk>/leave/`,
  name `club_leave`, which clashes with D's path and name) to
  `clubs/<int:club_id>/leave/confirm/`, name `club_leave_confirm`.
- **Rename the kwarg** `pk` → `club_id` on Group B's remaining club routes
  (`members`, `transfer`, `leave/confirm`) to match D's.
- Group B's other routes stay (`events`, `saved`, `profile`, detail pages,
  `clubs/`, `api/near-me/`, the PWA routes).

**I3. Club page template** (`resources/club_detail.html`, rendered by D's
view). Uses only D's context. Forms are `method="post"` with
`{% csrf_token %}` and post to D's routes.
- Anonymous: "Sign in to join" → `{% url 'login' %}?next=<club page>`.
- Signed in, `membership` is `None` or its status is `removed`: a form to
  `club_join` with an enabled **Request to join** button. (D lets removed
  members re-request, R0.)
- `requested`: "Join request pending", no button.
- `active`: "You're <role title>" and a **Leave club** link to
  `club_leave_confirm`.
- **Manage section** (`id="manage"`), shown only when `can_approve` or
  `can_manage` (Q10):
  - when `can_approve`: "Pending requests" from `pending_requests`, each row
    with an **Approve** form to `club_approve_member` (user id in the URL),
    and a disabled **Decline** button (no form) with "Coming soon: declining
    requests opens once Group D adds it."
  - when `can_manage`: "Active members" from `active_members` (full name,
    username, role title); a **Remove** form to `club_remove_member` on each
    row except rank-1 rows and the viewer's own row (display only; D's
    function is the rule); and an **Add member** form rendering `add_form`
    posting to `club_add_member`.
  - for an active rank-1 member: a "Transfer presidency" link to the
    transfer shell.
- Keep `_succession_banner.html` included with its flags False.
- Never a `<select>` role picker. Never a member list for viewers without
  `can_approve` / `can_manage`.
- Delete `club_pages.club_detail` (Group B's view) and the code only it used.

**I4. Reports.**
- `building_detail.html` and `resource_detail.html`: "Report a problem" →
  `{% url 'report_new' %}?target_type=building&target_id={{ building.pk }}`
  (and `resource` likewise), matching how D's view reads them (I0).
- `report_form.html`: Group B's layout and copy, rendered from D's context:
  the target name if D supplies it, the form's fields and errors, and D's
  rate-limit message.
- Profile: add a "Report a problem" link to `{% url 'report_new' %}` only if
  D's view accepts no target (I0); otherwise leave it off and note it.
- Delete Group B's report view, its route and `ReportForm` in
  `student_forms.py` if nothing else uses it. No parking report links from
  Group B pages (parking still on hold).

**I5. Club helper pages** (`club_pages.py`, `student_views.py`):
- Replace `is_president_or_staff` with a thin wrapper `_can_see_members(user,
  club)` = anonymous → False, else `user_has_club_permission(user, club,
  "can_approve_members") or user_has_club_permission(user, club,
  "can_manage_members")`. Use it for the Profile "Members" link (pointing at
  `/clubs/<id>/#manage` under Q10 (a)) and for the members page.
- Members page under Q10 (a): `/clubs/<club_id>/members/` becomes a 302 to
  `/clubs/<club_id>/#manage` (kept so old links work). Under Q10 (b): it keeps
  its layout with forms posting to D's views, gated by `_can_see_members`.
- Transfer page: stays a read-only shell (`require_safe`), gated by the old
  rank-1 check renamed `_transfer_shell_allowed` (D has no transfer function
  or flag yet). Linked from the manage section.
- Leave-confirm page (`club_leave_confirm`, `require_safe`): an active member
  sees "Leave <club>?" with an enabled form posting to D's `club_leave`, and a
  "Stay in the club" link. Anyone else signed in → 302 to the club page. D's
  rule that a president can't leave shows as D's error message after posting.
- Profile sign-out: the POST form targets `{% url 'logout' %}` (D's route;
  lands on the landing page).

**I6. Login page.** `registration/login.html` renders `form`, errors and
`next` from D's `StudentLoginView`, keeps "Campus Compass is a class project.
Sign in with a test account provided by the team.", and does **not** render
`demo_usernames` or `demo_password`.

**I7. Tests** (Group B's tests only; at the end of `resources/tests.py` under
"Phase I integration (Group B)"; existing Group B tests updated where the
owner decisions changed behaviour):
- Update Group B tests that assumed Group B's own routes or views: the login
  and logout routes (logout now lands on the landing page), the report route
  (`/report/…` → `/reports/new/?…`), `club_pages.club_detail`, `require_safe`
  on the club page (D's view decides), `club_leave` → `club_leave_confirm`,
  `pk` → `club_id`, the members/transfer access check, the "every action
  disabled" shell tests.
- Build membership states through D's functions (`request_to_join`,
  `approve_join_request`, …) or D's role seeding, never by re-coding rules.
- **Don't edit, skip or `xfail` any Group D test.** For each Group D test that
  fails, record `test id → what it checks → which owner decision replaces
  it` in the build notes. If it checks a rule (a row's status, a redirect a
  rule depends on), Group B broke something: fix Group B's side.

**I8. Run it.** `python manage.py check`; `makemigrations --check --dry-run`;
`git diff --name-only origin/main...HEAD -- resources/migrations` (empty);
`black --check .`; `ruff check .`; `pytest`. If a local Postgres is available,
run `pytest` against it (`DATABASE_URL=…`) as CI does; otherwise open PR 2 as
a draft early so CI runs on Postgres 18. Then click through §0.3 locally with
`seed_demo` data. Write the build notes and update `README.md` (branch state,
what's on main, that test-account sign-in now comes from D's seed).

**Acceptance criteria**
- [ ] `git merge-base --is-ancestor origin/main group-b/phase-6` succeeds; no
      conflict markers in tracked files.
- [ ] `check` reports 0 issues; `makemigrations --check --dry-run` says "No
      changes detected"; no file under `resources/migrations/` differs from
      `origin/main`; `black` and `ruff` pass.
- [ ] `git diff origin/main -- resources/clubs.py resources/models.py
      resources/forms.py resources/migrations campus_compass/settings.py
      campus_compass/urls.py resources/rate_limit.py
      resources/management/commands/seed_demo.py` is empty.
- [ ] No URL pattern in the project shares a path or a name with another (a
      test walks `get_resolver().url_patterns`, including included ones).
      `resources/urls.py` has no `accounts/login/`, `accounts/logout/`,
      `report/` or second `clubs/<…>/` detail path.
- [ ] `resolve("/clubs/1/")` reaches D's `club_detail` view;
      `resolve("/accounts/login/")` reaches D's `StudentLoginView`;
      `resolve("/reports/new/")` reaches D's report view;
      `resolve("/clubs/1/leave/confirm/").url_name == "club_leave_confirm"`.
- [ ] Anonymous GET of `/`, `/map/`, `/clubs/` and `/accounts/login/`: the
      `<nav class="cc-nav">` contains exactly four tab links (`/map/`,
      `/events/`, `/saved/`, `/profile/`) and no link to `/reports/new/`,
      `/clubs/register/` or the login URL. Each page has the PWA `<head>` lines.
- [ ] The login page contains the class-project sentence, and contains
      neither any seeded test username nor the value of D's
      `TEST_ACCOUNT_PASSWORD` (the test imports the constant; no literal in
      Group B files). Valid credentials → 302 to `/map/`; `next=/profile/` →
      `/profile/`; `next=https://evil.example/` → `/map/`; wrong password →
      200 with an error, not signed in. POST logout → 302 to `/`.
- [ ] Club page, signed-in non-member U on approved club C: the page has a
      `<form method="post">` whose action is `reverse("club_join",
      args=[C.pk])`, a `csrfmiddlewaretoken` input and an enabled "Request to
      join" button. POSTing it → 302 to `/clubs/C/`; exactly one
      `ClubMembership(user=U, club=C)` with status `requested`; the next GET
      shows "Join request pending" and no join form. Posting again leaves
      exactly one row.
- [ ] Club page for the seeded president P of C with U requested: the manage
      section lists U with an Approve form to `club_approve_member`. POSTing
      it makes U `active` with D's default role; U's club page shows "You're
      <that role's title>" and a Leave club link to `club_leave_confirm`.
- [ ] A plain Member M of C (no approve/manage flag) sees no manage section,
      no username of another member, and no Approve, Remove or Add form.
      M's direct POST to `club_approve_member` changes no row (D's view
      decides the response; record it).
- [ ] A Vice President (D's default role has both flags) sees the manage
      section, Remove on a plain member's row, but not on the president's or
      their own row. POST remove → that member's status is `removed`.
- [ ] Add member: P submits `add_form` with an existing non-member's username
      → that user is `active` on C; with `nobody-here` → no new row and D's
      error text "No student with that username." appears on the page.
- [ ] Leave: active member M opens `/clubs/C/leave/confirm/`, sees an enabled
      form posting to `club_leave`; POSTing it sets M's row to `removed`, and
      M's club page shows Request to join again. P doing the same sees D's
      message containing "transfer ownership before leaving" and stays
      `active`. A signed-in non-member GET of the confirm page → 302 to the
      club page.
- [ ] Decline is a disabled `<button>` with no enclosing `<form>`;
      `/clubs/C/transfer/` POST → 405 and its controls are disabled; the
      succession banner never renders; no `<select>` on any club page.
- [ ] A club named `<b>Chess</b>` and a first name `<i>Ann</i>` render escaped
      on the club page and in any message.
- [ ] Reports: `/buildings/<id>/` links to
      `/reports/new/?target_type=building&target_id=<id>`, and
      `/resources/<id>/` likewise; the report page renders with Group B's
      layout (a Group B CSS class or heading present); a signed-in valid POST
      creates exactly one `Report` with that target. At 25 submissions in 7
      days, the page shows text containing "You can submit again on" and no
      row is created.
- [ ] Every Phase 5A criterion in `05a-build-notes.md` still passes, apart
      from the route and redirect changes listed in the build notes.
- [ ] `/map/` loads with no JS console errors; Near Me, Details links, chips,
      search and the empty-filter overlay behave as in 5A; D's parking pins
      render; no popup shows a space count, a Near Me score or open/close
      times.
- [ ] All Group B tests pass. All Group D tests pass, or each failing one is
      listed in the build notes with its reason and Q11 is answered before
      merging.
- [ ] `seed_demo` twice on an empty database: no duplicates.

---

### Phase 4W: Phase 4 live verification (resumed)

**Goal:** Near Me confirmed working on the live URL and on real phones.

**Tasks** (after PR 2 is live)
1. Run §0.3 rows N1–N4 on one iOS Safari device and one Android Chrome device,
   in the browser and in the installed app.
2. Record device, OS version, browser, and pass/fail per row in a "Live
   verification" section of `docs/pipeline/group-b/README.md`.

**Acceptance criteria** (from `05-06-plan.md` Phase 4-wrap)
- [ ] PR 2 merged; CI green on the merge commit.
- [ ] Live `GET /api/near-me/?building=<seeded id>` → 200 JSON with 1–20
      `results`, every `id` a Resource id. `?lat=abc&lng=1` → 400 with a JSON
      `error`.
- [ ] On both devices, Near Me with location allowed shows the prompt, a
      ranked list with walk times and a blue dot; expanding shows tier,
      distance and availability, and no score.
- [ ] On both devices, with location denied, the building selector appears and
      gives a ranked list.
- [ ] No result ever shows a numeric score or open/close times.

---

## 4. Remaining work, Phases 1–6 (all groups)

How to read this: **Status** is what the working tree and the R0 appendix
show. "(verify)" means it depends on `origin/main` contents this session
couldn't read. Group B builds only Group B rows; for other groups this plan
gives the interface and acceptance criteria Group B needs, not a design for
their models or rules.

### 4.1 Status by phase

| Phase / task | Owner | Status | What's left |
|---|---|---|---|
| **Phase 1** (all) | A, E | Complete | Nothing. (HSTS `W004` is deferred by Group A; not a Phase 1 criterion.) |
| **Phase 2** tasks 1–4, 9 | A | Done (PRs #27, #29) | Nothing. |
| Phase 2 tasks 5–7 | C | Done (PR #28) | Re-confirm the counts on live: ≥30 buildings (44 seen), ≥10 parking facilities (verify), ≥25 resources (49 seen), ≥3 with no building (verify). |
| Phase 2 task 8 "vending and charging spots the team has personally seen" | C | **Gap.** 7 resources in `seed_demo_data.py` are marked "Demo-only placeholder; not personally verified", including both charging spots in that block. Group C's own flag on main wasn't readable here (verify its wording). | C-1 below. |
| **Phase 3** tasks 1–7 | B | Done and merged; Phase 3 bug fixes (BUG-1 overlay, BUG-2 count, BUG-3) are on `group-b/phase-4`, not main | Ship in PR 2. |
| Phase 3 task 5 "events for the coming week" in the building panel | B | Placeholder | Phase 7 (out of this list). |
| Phase 3 task 8 Haversine | C | `resources/utils.py` `distance_miles` is in the working tree and Group B's ranking uses it; Group C's README says PR #31 is open | Verify it's on main (I0). If not, PR 2 must not land without it: ask Group C to merge #31 tonight, or PR 2 carries the file as already committed (C-2). |
| Phase 3 task 9 PWA | B | Not started | Phase P tonight. |
| Phase 3 task 10 deploy and verify | E | Done for the Phase 3 merge | Re-verify after PR 1 and PR 2 (E-1). |
| Phase 3 criterion "installs to iOS/Android and opens full-screen" | B | Unmet | Phase P + §0.3 P2–P3. |
| **Phase 4** tasks 1, 2, 5 (ranking) | B (moved from A by owner, 2026-09-29) | Built and tested on `group-b/phase-4` | Ship in PR 2. The shared plan still says Group A (shared-doc item S-1). |
| Phase 4 tasks 3–4 (Near Me UI, building selector) | B | Built | Ship in PR 2; Phase 4W live and phone checks. |
| **Phase 5** task 1 auth + test accounts | A (master plan) | Sign-in works on main through D's `StudentLoginView` and D's seed `TEST_ACCOUNT_PASSWORD` (R0). `StudentProfile` done. Old request A0 is superseded. | A-4 below (leftovers). |
| Phase 5 task 2 `Tip` | A | Not built (no model in the working tree; verify on main) | A-1. |
| Phase 5 task 3 tips into ranking | A (wiring into Group B's `ranking.py`) | Hook exists: `ranking.latest_availability()` returns `None` | A-2. |
| Phase 5 task 4 `Favorite` | A | Not built (verify) | A-3. |
| Phase 5 tasks 5–7 Report, admin queue, rate limit | D | Done | Tips must be added to the rate limit when `Tip` exists (D-6). |
| Phase 5 task 8 `Notification` | A | Not built (verify) | A-5. |
| Phase 5 task 9 bell | B | Blocked on A-5 | B-5C. |
| Phase 5 task 10 favourites view | B | Blocked on A-3 (`/saved/` is a placeholder) | B-5B. |
| Phase 5 criterion "favouriting a building, a resource **and a parking facility**" | A + B | Building/resource part blocked on A-3. **Parking part is held by owner decision** | Q12: this criterion stays unmet until the parking hold lifts. |
| **Phase 6** tasks 1–5 | D | Done (on main) | D-8: confirm the anonymous-registration bugs from `group-b-plus-d/04-post-merge-bug-report.md` (BUG-1 rate limit bypass, BUG-2 no president, BUG-3 race 500) are fixed (verify). |
| Phase 6 task 6 join / add / approve | D (rules), B (UI) | D's functions and views on main (R0). Group B UI is the shells | Phase I wires the UI tonight. |
| Phase 6 task 7 leave / remove | D, B | D's functions and views on main | Phase I. |
| Decline a join request (needed by the UI; implied by "approve") | D, B | **No function on main** (R0) | D-1, then B-6R. |
| Phase 6 task 8 voluntary transfer | D, B | Not on main | D-2, then B-6R. |
| Phase 6 task 8 departing president → nomination, notification, "awaiting confirmation" | D (+ A-5), B | Not on main. **D's `leave_club` currently refuses a president** ("must transfer ownership before leaving"), which differs from the master plan's "a president who leaves has their role removed" | D-3, then B-6R. |
| Phase 6 task 8 admin force-transfer | D | Not on main | D-4 (admin only; no Group B UI). |
| Phase 6 criterion "member without `can_post_events` cannot reach the event form" | B (Phase 7 form) | `user_can_post_events` exists (D) | Phase 7. Out of this list. |

### 4.2 Group B's dependent work (after Phase I)

Each phase below is independently deployable once its dependency lands.
Files and conventions as in `05-06-plan.md`; the task lists there for 5B and
5C still apply except where changed here.

#### B-5B: tips and favourites (buildings and resources)

**Waits on:** A-1 (Tip + `create_tip`), D-6 (tips counted in the rate limit),
A-3 (Favorite + functions). Tip tasks (1–2) and favourite tasks (3–5) are
independent.

**Tasks**
1. **Done.** **Tip form and recent tips on `/resources/<id>/`.** Files:
   `student_forms.py`
   (`TipForm`: `availability_signal` radio Empty / Moderate / Full,
   required; `text` optional, max 500), `student_views.py` (POST
   `/resources/<id>/tip/`, login required, calls A's `create_tip`),
   `resource_detail.html`. On `SubmissionLimitExceeded` or `ValidationError`,
   re-render with the message. "Recent reports" lists the 10 newest tips:
   signal label, text, relative time, **no author**. No tip form on building
   pages.
2. **Not built.** **Latest signal on the map.** `map_payload()` adds
   `latest_signal` and `latest_signal_at` per resource from A's bulk helper;
   the building panel and resource popup subtitle read "<category> ·
   reported <signal> <time> ago" when there's a recent tip, nothing
   otherwise. Still open — a separate follow-up from the star wiring below.
3. **Done.** **Favourite toggle** POST `/favorites/toggle/` (login
   required, CSRF): `target_type` (`building`, `resource` or `parking` — Q12
   lifted the hold 2026-10-08, so parking is no longer 404'd) and
   `target_id`; calls A's `toggle_favorite`; JSON `{"favorited": bool}` for
   fetch (`Accept: application/json`), otherwise 302 to a safe `next`.
4. **Done.** **Stars** on the building and resource detail pages (a POST
   form, works without JS) and in the map's building panel, resource popup
   and parking panel (fetch, with a standalone `{% csrf_token %}` on
   `map.html` read by `map.js` rather than the CSRF cookie).
   `map_payload()` includes the signed-in user's favourite ids
   (`is_favorited` per pin) and the toggle URL; anonymous, the star is a
   sign-in link instead of a button. Details in
   `10-map-favorites-build-notes.md`.
5. **Done**, parking section still excluded (separate UI task). **Saved
   view** `/saved/`: Buildings and Resources sections, newest first, each
   linking to its page with a Remove button. Anonymous: sign-in prompt, no
   redirect.
6. Tests at the end of `resources/tests.py`; build notes.

The tip and favourite POST handlers are Group B's: no other group is building
a view for them (Group A builds the models and functions only). If Group A
ships views instead, the "the other group's code runs" rule applies to them
too: Group B supplies templates and drops its own handler.

**Acceptance criteria:** as `05-06-plan.md` Phase 5B, plus:
- [ ] A user with 20 `Report` rows and 5 `Tip` rows in 7 days POSTs a tip →
      200 with "You can submit again on" and no new Tip (needs D-6).
- [ ] With A-2 wired: the same resource ranks lower in `/api/near-me/` after
      a recent `full` tip than after a recent `empty` tip, all else equal
      (master-plan Phase 5 criterion; joint with Group A).
- [ ] `/map/` issues the same number of queries with tips on 10 resources as
      on all of them (`django_assert_max_num_queries`).

#### B-5C: notification bell

**Waits on:** A-5 (Notification + `notify()`), and Q13 (where the bell sits,
given the four-tab nav).

**Tasks and acceptance criteria:** as `05-06-plan.md` Phase 5C (20 newest,
`?before=<id>` for older, infinite scroll with a "Load older" link, safe
`link_url` only, escaped messages, no unread count), with the bell placed per
Q13 instead of as a nav slot.

#### B-6R: decline, transfer and succession UI

**Waits on:** D-1 (decline), D-2 (transfer), D-3 (succession; also A-5 for
the notification). Each part ships when its function lands. Group B writes no
POST handler if Group D supplies a view for it (owner decision); if D supplies
only a function, ask D for the view (coordination), don't write one.

**Tasks**
1. **Decline:** the disabled Decline on the club page's manage section becomes
   a form posting to D's decline route, shown when `can_approve`.
2. **Transfer:** `/clubs/<club_id>/transfer/` becomes a confirm page: choose
   an active member (radio list, not the viewer), then post to D's transfer
   route. Gate the page on the check D names for transfer (replaces
   `_transfer_shell_allowed`).
3. **Succession:** feed `_succession_banner.html` from D's
   `Club.awaiting_president_confirmation` and nominee field. The club page and
   its `/clubs/` row show "Awaiting a new president". The nominee sees
   **Accept** and **Pass it on** (choose a member), posting to D's routes.
4. Tests; build notes.

**Acceptance criteria**
- [ ] Decline: P declines U's request through the club page; U's row ends in
      D's documented state; U's club page reflects it (Request to join again
      if D allows re-requests).
- [ ] Transfer (master plan): P transfers to active member X through the
      transfer page. X's club page shows "You're President"; P's shows
      "You're <plain member title>".
- [ ] Departing president (master plan): when the president leaves, the
      next-ranked member's bell lists the nomination, the club page and its
      `/clubs/` row show "Awaiting a new president", and the nominee sees
      Accept / Pass it on. Accepting clears the banner and makes them
      President. Passing it on moves the nomination to the chosen member.
- [ ] Only the nominee sees Accept / Pass it on; anyone else posting to those
      routes gets D's refusal and no change.

### 4.3 What Group B needs from other groups (interfaces and acceptance criteria only)

Group B does not build any of these. Names are proposals; whatever the owning
group agrees is what Group B builds against.

**Group A**
- **A-1 `Tip`** (Phase 5 task 2): fields per the master plan
  (`user`, `resource`, `text` blank allowed, `availability_signal` choices
  `empty` / `moderate` / `full`, `created_at`). The `resource` FK must keep
  the default reverse name `tip_set` (the seed's `_seed_tips` checks
  `hasattr(Resource, "tip_set")` and skips sample tips otherwise). Functions:
  `create_tip(*, user, resource, availability_signal, text="") -> Tip`
  (raises `SubmissionLimitExceeded` at the cap, `ValidationError` for a bad
  signal), and `latest_signals(resource_ids, *, since) -> dict[int, (signal,
  created_at)]` in one query. One constant for "recent" (proposal: 2 hours).
  *Accept when:* creating a tip at 25 combined submissions raises
  `SubmissionLimitExceeded` (with D-6); `latest_signals` for 50 resources is
  one query; `seed_demo` creates its sample tips.
- **A-2 tips into ranking** (Phase 5 task 3): `resources/ranking.py` is Group
  B's file (owner decision), so this lands as a Group A PR that Group B
  reviews. Replace the per-resource `latest_availability()` call in
  `rank_resources` with one bulk `latest_signals` lookup. *Accept when:* the
  master-plan criterion holds (recent `full` ranks below recent `empty`, all
  else equal); a tip older than "recent" scores 0; full-dataset ranking
  stays under 1 second with tips on every resource; Group B's existing
  ranking tests pass unchanged.
- **A-3 `Favorite`** (Phase 5 task 4): `user`, `target_type` (same values as
  `Report.TargetType`: `building`, `resource`, `parking`), `target_id`,
  `created_at`, unique per user + target. Functions: `toggle_favorite(user,
  target_type, target_id) -> bool`, `favorite_ids(user) -> dict[str,
  set[int]]`, `favorites_for(user) -> dict[str, list]` (newest first, deleted
  targets left out). Favourites don't count toward the 25/week cap. *Accept
  when:* toggling twice leaves nothing; an unknown target raises
  `ValidationError`; a parking favourite works at the function level (the UI
  stays on hold).
- **A-4 auth leftovers** (Phase 5 task 1): confirm with Group D that D's
  `StudentLoginView` and D's seed password count as Phase 5 task 1, and close
  the request A0 that `05-06-plan.md` raised. After the midterm, consider
  letting an environment variable override the hard-coded
  `TEST_ACCOUNT_PASSWORD` so the live password isn't public (the seed is
  shared by Groups A, C and D). *Accept when:* each seeded test account
  (`test-0001`-style username, fictional name, `StudentProfile` with a
  fabricated 9-digit ID starting with 8) can sign in on a fresh seeded
  database.
- **A-5 `Notification`** (Phase 5 task 8): `user`, `type` (fixed choices;
  proposal `waitlist_promoted`, `event_cancelled`, `club_joined`,
  `club_removed`, `president_nominated`, `president_transferred`,
  `club_approved`, `club_rejected`, `other`), `message` (plain text),
  `link_url` (a site path starting `/`, or blank), `created_at`; index on
  `(user, -created_at)`. One function `notify(user, type, message,
  link_url="")`. Group B never creates notifications. *Accept when:*
  `notify` creates one row; rows read newest first with an `id` tie-break.

**Group C**
- **C-1 Phase 2 task 8 personal observation.** Replace or confirm the 7
  "Demo-only placeholder; not personally verified" resources, so the seed
  has vending and charging spots the team has personally seen. *Accept
  when:* at least one vending and one charging resource carry a description
  saying who on the team saw it and when; no resource description says "not
  personally verified" (or the owner records that the remaining placeholders
  are accepted for now); `check_seed_drift` is clean; the Phase 2 counts
  still hold.
- **C-2 Haversine on main.** Confirm `resources/utils.py` `distance_miles` is
  on `main` (PR #31). If not, merge it before PR 2, since Phase 4 imports it.

**Group D**
- **D-1 decline:** `decline_join_request(*, actor, club, user)`, gated by
  `can_approve_members` (via `user_has_club_permission`), plus a POST view
  and route in D's style (`clubs/<club_id>/members/<user_id>/decline/`,
  name `club_decline_member`, redirect to `club_detail`). Say what the row
  becomes. *Accept when:* a declined requester has no `requested` row; a
  non-approver's POST changes nothing.
- **D-2 transfer presidency:** `transfer_presidency(*, actor, club, user)` and
  a view/route (`clubs/<club_id>/transfer/` is Group B's page path; propose
  `clubs/<club_id>/transfer/submit/`, name `club_transfer_submit`), plus the
  check Group B should gate the page with. *Accept when (master plan):* the
  outgoing president becomes a plain member and the target becomes rank 1.
- **D-3 succession:** `Club.awaiting_president_confirmation` and a nominee
  field; a president leaving removes their role, nominates the next-lowest
  rank, calls `notify()` (A-5), and flags the club; `accept_nomination(*,
  user, club)` and `pass_nomination(*, user, club, to_user)` with views and
  routes. This changes D's current `leave_club` behaviour for presidents.
  *Accept when (master plan):* a departing president's role is removed, the
  next-ranked member gets a notification, and the club shows as awaiting
  confirmation.
- **D-4 admin force-transfer:** an admin action that makes a chosen member
  president of any club. *Accept when:* a site admin can force-transfer
  ownership of any club (master plan), including when no ranked member
  remains.
- **D-5 tests that check replaced markup** (Q11): rewrite or retire D tests
  that assert D's nav links, D's login copy or the displayed demo password,
  D's club page markup, or D's report page markup, now that Group B's
  templates render those views.
- **D-6 tips in the rate limit:** add a tip source to `SUBMISSION_SOURCES`
  in `resources/rate_limit.py` once A-1 lands. *Accept when:* 20 reports + 5
  tips → the 26th submission of any kind is refused with the retry date.
- **D-7 parking popups:** Group B hides space counts in the popup (in
  `map.js`); tell D so they don't re-add them before Phase 8.
- **D-8 earlier bugs and requests:** confirm whether anonymous club
  registration is now refused (old BUG-1/BUG-2) and the same-name race
  returns a form error instead of a 500 (old BUG-3), and whether D1
  (anonymous → login with `next`, success → `/profile/`) landed.
- **D-9 docs:** PR #38 edited `docs/pipeline/group-b/README.md`. Ask that
  Group B docs are edited only by Group B; Group B has copied the facts.

**Group E**
- **E-1 tonight:** keep CI green on both PRs; confirm Render auto-deploys from
  `main`; someone with Render dashboard access on call for rollback (Q9);
  re-verify the live URL after each deploy (Phase 3 task 10).
- **E-2:** check the free Render Postgres instance's expiry date in the
  dashboard (free databases expire after a fixed period; this plan can't see
  when this one was created). If it expires before the interim release,
  plan the upgrade or re-create.
- **E-3 (optional):** a CI step that runs `collectstatic` with the production
  storage, so a missing static file fails CI instead of the live site.

**Shared plan** (whoever owns `docs/pipeline/shared/01-plan.md`)
- **S-1:** Phase 4 tasks 1, 2 and 5 now belong to Group B (owner decision
  2026-09-29).
- **S-2:** §3 says event backend is Group A's; Group B's README says Group B's.
  One of them needs correcting before Phase 7.
- **S-3:** Phase 6 login, report form and nav are Group D's code with Group
  B's templates (owner decision 2026-09-30).

---

## 5. Risks, unknowns and decisions

### Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Merging a large PR (Phase 4 + 5A + 6 + integration) the night before a demo breaks the live site | Medium | High | PWA ships first on its own. Hard merge cutoff (§0). Draft PR early for CI. No Group B migrations, so Render rollback is safe. Laptop fallback rehearsed. |
| Group D tests assert markup Group B replaced (nav links, demo password, club page), so CI is red and PR 2 can't merge tonight | High | High | Run D's tests first thing in I7. Ask the owner (Q11) and Group D tonight. Don't edit, skip or `xfail` D's tests. |
| Group B's tests were run on SQLite; CI runs Postgres 18 (ordering, case, time-zone differences) | Medium | Medium | Run against local Postgres if available; open the PR as a draft early. |
| A static file referenced by `{% static %}` is missing from the manifest: every page 500s in production | Low | High | Production-static check in Phase P; finder test; live L1 check right after deploy; rollback. |
| A bad service worker persists on phones | Low | High | No caching, navigation-only, `no-cache` + `skipWaiting`, kill-switch worker. |
| Render free tier: slow build, instance asleep at demo time | High | Medium | Deploy well before cutoff; morning warm-up 60–90 min before. |
| D's view context or report view differ from what this plan assumes (I0 not covered by R0) | Medium | Medium | I0 is a hard gate; follow the code; note differences. |
| Merge silently drops one side's code in `map.js` / `views.py` | Medium | High | Diff each union file against both parents; §0.3 L2 and N1–N4. |
| D's `leave_club` refuses presidents, so a president's Leave shows an error | Certain | Low | Expected; it's D's rule. In the demo, use a plain member for Leave (C4). D-3 tracks the master-plan change. |
| The test-account password is public in the repo, and the demo uses the live site | Certain | Low (fictional data, 25/week cap) | Not Group B's file. Login page doesn't show it. A-4 after the midterm. |
| iOS installed apps keep cookies separately from Safari, so testers think sign-in is lost | High | Low | Expected; in the checklist and build notes. Sign in inside the app before the demo. |
| Free Render Postgres expires | Unknown | High | E-2. |

### Unknowns

| Unknown | How to find out | Blocks |
|---|---|---|
| U1. Demo start time | Ask the owner (Q8) | The cutoffs in §0 |
| U2. D's `club_detail`, action-view and `report_new` details (context, login, errors) | I0 | I3, I4 |
| U3. Which D tests check replaced markup | Run them after I1 | Q11, PR 2 |
| U4. Whether D's seed creates clubs or memberships | I0 | §0.3 C1 staging |
| U5. Whether `resources/utils.py` is on main | I0 | PR 2 (C-2) |
| U6. When Group A delivers Tip, Favorite, Notification; when Group D delivers decline, transfer, succession | Ask in the coordination messages | B-5B, B-5C, B-6R |
| U7. Free Render database expiry | Render dashboard | E-2 |

### Decisions needed from the owner

Decided and closed: Q1 (keep parking pins, no counts), Q2 (no demo password
on the login page), Q4 (PWA merges before the demo), Q5 (moot), Q6
(superseded: D's code runs), Q7 ("Campus Compass" for name and short name).

| # | Question | Options | Recommendation | Consequence |
|---|---|---|---|---|
| Q3 | PR shape | (a) PWA PR first, then one combined PR from `group-b/phase-6`. (b) PWA PR, a Phase 4-only PR, then the rest. (c) Everything in one PR. | **(a)** | (b) adds a second conflict session tonight. (c) ties the demoed PWA to the riskiest PR. |
| Q8 | When does the demo start tomorrow? | — | — | Sets the absolute merge cutoff (3 hours before, and no later than 08:00). |
| Q9 | Who can roll back on Render tonight and tomorrow, and is there a live admin login to approve a demo club? | — | — | Without Render access, rollback means a revert PR plus a 3–8 min rebuild. Without admin, the club demo needs a club D's seed already approves (U4). |
| Q10 | Where do club member management controls live, now that D's `club_detail` supplies `pending_requests`, `active_members` and `add_form`, and D's actions redirect to the club page? | (a) A "Manage" section on the club page; `/clubs/<id>/members/` redirects to `/clubs/<id>/#manage`. (b) Keep the separate members page with forms posting to D's views; the club page shows only status and a Members link. | **(a)**: uses D's context (no D code left unused), and D's success/error messages appear on the same page as the list. Default for tonight unless you say otherwise. | (b) leaves D's management context unused, and after each action the user lands on the club page rather than back on the list. |
| Q11 | If some Group D tests fail only because Group B's templates replaced D's markup by your decision, may they be changed tonight? | (a) Group D changes them tonight (or OKs Group B changing them in PR 2, named in the PR). (b) Leave them; PR 2 doesn't merge until D does it. | **(a)** with Group D's written OK. | (b) likely means no PR 2 before the demo (laptop fallback). |
| Q12 | The master plan's Phase 5 criterion includes favouriting a parking facility, which the parking hold blocks. | (a) Accept it as unmet for the interim release. (b) Lift the hold for parking favourites only, once A-3 lands. | **(b)** after the midterm: it's a star on a parking popup plus a Saved section; no counts involved. | (a) Phase 5 can't be called complete. |
| Q13 | Where does the notification bell go, given the nav is fixed at four tabs? | (a) An icon at the right of the desktop top bar, and on phones a bell button in the page header area (not a tab). (b) A "Notifications" entry on Profile only. (c) A fifth nav slot. | **(a)** | (b) hides it on phones. (c) breaks the four-tab decision. Not needed until A-5 lands. |

**Q12 resolved 2026-10-08** (owner, past the midterm): A-3 (`toggle_favorite`/
`favorites_for`) shipped, so both of option (b)'s conditions are now true and
the hold lifts. `favorite_toggle` no longer singles parking out, and the
map's parking panel gets the same working star as the building panel and
resource popup — see `10-map-favorites-build-notes.md`. Not included: a
parking section on the Saved page (`/saved/`), which is separate, not-yet-
built UI; parking favouriting works today only through the map star and the
function layer.

## 6. Out of scope

- Offline use: cached pages, map data or tiles, background sync (Phase 9).
- Web Push, custom install banners, app-store packaging.
- Any edit to Group D's `clubs.py`, models, migrations, `forms.py`,
  `rate_limit.py`, views or tests; to `settings.py`, `campus_compass/urls.py`
  or the seed; or to other groups' docs, the shared plan or
  `resources/testqueries.md`.
- Any Group B POST handler for club actions, reports or sign-in (D's views do
  these).
- Decline, transfer, nomination and force-transfer behaviour until D-1 to
  D-4 land (shells only; force-transfer stays in the admin).
- A role picker or role changes (admin-only); public member lists; club
  descriptions or editing.
- Staff-only shortcuts on student pages.
- Parking pages, parking favourites and parking report links from Group B
  pages, and any parking space count (Phase 8).
- Demo usernames or password on any Group B page.
- Faded buildings under filters, and chip single vs multi-select (parked).
- Tips, favourites and the bell before their Group A models exist.
- Phase 7 (events) and Phase 8 (parking simulation, analytics).

## Note to the coder

Tonight, in this order: §0 step 0, then **Phase P** on `group-b/pwa` from
`origin/main`, merged and checked live by 22:30. In parallel or right after,
**Phase I** on `group-b/phase-6`, starting with **I0** (read D's views, the
report view and D's tests on main). Read the owner-decisions block and the R0
appendix before anything else, then §0, then Phase I.

**The most important thing not to get wrong:** after the merge, every URL
reaches exactly one view, and that view is Group D's wherever Group D wrote
one. Group B changes templates, nav, CSS and its own helper pages only. If
you find yourself writing a POST handler for a club action, report or
sign-in, a permission rule, or an edit to a Group D file or test, stop: it's a
coordination item, not a fix. And if PR 2 isn't green and clicked-through by
the cutoff, don't merge it. The demo can run from the laptop; it can't run on
a broken live site.

---

## Appendix: R0 facts, checked against `origin/main` (2026-09-30)

Filled in from `git show origin/main:<path>`. **Where this table differs from
the plan above, this table wins.**

| Item | What main actually has |
|---|---|
| Function signatures (`resources/clubs.py`) | `request_to_join(*, user, club)`, `add_member(*, actor, club, user, role=None)`, `approve_join_request(*, actor, club, user)`, `leave_club(*, user, club)`, `remove_member(*, actor, club, user)`, `user_has_club_permission(user, club, flag)`. All raise `ValidationError` with a student-readable message. |
| Flags used | Approve: `can_approve_members`. Add and remove: `can_manage_members`. |
| President fallback (U2, C10) | Already inside `user_has_club_permission`. For `can_approve_members` and `can_manage_members`, an active rank-1 president may act when no active member holds the flag. **C10 isn't needed.** Use the helper for UI gates. |
| `add_member` input | Takes a **user object**, not a username. Main's `AddMemberForm` (in `forms.py`, Group D's) has a `username` field that resolves to a user, with the error "No student with that username." Group B should reuse that form, not write its own lookup. |
| Leave and remove (U3) | Both set the status to `removed` and clear the role. A **president can't leave** ("The president must transfer ownership before leaving") and **can't be removed**. `remove_member` on yourself calls `leave_club`. |
| Rejoining | `request_to_join` reuses a `removed` row and sets it back to `requested`, so **removed members can ask to rejoin**. A second request while one is pending returns the existing row and doesn't raise an error. |
| Rate limit (U4) | `request_to_join` does **not** call `assert_can_submit`. Only `register_club` does. The conditional 6W criterion is dropped. |
| Decline | **No decline function exists.** Keep Decline as a disabled shell (D-1). |
| Transfer and succession | Not on main (D-2, D-3). |
| Group D routes (`resources/urls.py`) | `clubs/<int:club_id>/` → `club_detail`; `join/` → `club_join`; `leave/` → `club_leave`; `members/add/` → `club_add_member`; `members/<int:user_id>/approve/` → `club_approve_member`; `members/<int:user_id>/remove/` → `club_remove_member`; `reports/new/` → `report_new`. The action views take POST and redirect to `club_detail`. |
| Login (U5) | `campus_compass/urls.py` has `accounts/login/` (`StudentLoginView`, which passes `demo_usernames` and `demo_password` to its template) and `accounts/logout/`. In settings: `LOGIN_URL = "login"`, `LOGIN_REDIRECT_URL = "map"`, `LOGOUT_REDIRECT_URL = "landing"`. Sign-in goes to `/map/`; sign-out goes to the landing page. |
| Group D tests | In `resources/test_club_membership.py` and `resources/test_student_facing.py`. |

### Working-tree facts checked for this revision (`group-b/phase-6`, 2026-09-30)

- `resources/models.py` has no `Tip`, `Favorite` or `Notification` model;
  migrations stop at `0007_rename_parking_category` (main has D's later ones).
- No Group B branch adds a migration; Group B's build notes for 5A and 6 say
  `makemigrations --check` is clean.
- `resources/ranking.py` `latest_availability()` returns `None` and is
  called once per resource in `rank_resources` (A-2 must make it a bulk
  lookup).
- `resources/rate_limit.py` `SUBMISSION_SOURCES` holds report and club
  registration sources only.
- `resources/utils.py` `distance_miles` exists in the working tree.
- `seed_demo.py` here calls `set_unusable_password()`; main's version uses
  `TEST_ACCOUNT_PASSWORD` (R0 brief).
- `seed_demo_data.py` has 7 resources described "Demo-only placeholder; not
  personally verified" (C-1).
- No PWA files exist yet (`resources/pwa.py`, `static/icons/`, `static/pwa/`).
- CI (`.github/workflows/ci.yml`) runs black and ruff, then `check`,
  `migrate` and `pytest` on Postgres 18. `build.sh` runs `pip install`,
  `collectstatic`, `migrate`, `seed_demo`. `render.yaml` uses the free plan
  for both the web service and the database.
- `pytest.ini` collects `tests.py`, `test_*.py` and `*_tests.py`.
- `templates/base.html` renders Django messages.

### R0 follow-up: "(verify)" items checked against `origin/main` (2026-09-30)

| Item | Finding |
|---|---|
| `resources/utils.py` `distance_miles` on main | **Yes.** Near Me's dependency is on main. |
| Clubs in the seed data | **None.** Neither `seed_demo_data.py` nor `seed_demo` creates clubs. The live demo club must be registered and approved by hand (admin login needed; see Q9). |
| Group D tests that check page text (the Q11 risk) | Few, and easy to keep passing with Group B's templates. In `test_student_facing.py`: the login page contains "Sign in", "username" and "password"; a wrong password shows "Please enter a correct"; the map search placeholder contains **"Search buildings, resources, and parking"**, so Group B's `map.html` must use that wording; the report form page shows the preselected target's name ("Atkins"); the report form shows "Submission limit" at the cap; the map payload includes a `parking` list (with `total_spaces`) and `report_new_url`; logout redirects to the landing page. `test_club_membership.py` checks behaviour only (status codes, redirects, rows), with no markup. **So Q11 is low risk:** keep those strings and payload keys, and no Group D test needs changing. |
| Space counts | Group D's payload sends `total_spaces`, and their test asserts it's in the payload. Keep the field in the payload and leave it **out of the popup** (Q1). |
