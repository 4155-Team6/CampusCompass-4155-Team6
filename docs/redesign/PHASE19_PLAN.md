# Phase 19: UI refresh (Group B templates and CSS)

> **Naming update (Phase 20f, 2026-10-22):** the nav item, page title, breadcrumbs and Saved link that this plan calls "Explore" now read **Resources**. The route (`/map/`) and the url name `map` are unchanged. The rest of this document keeps the original wording.

Source of truth for visuals: the "Campus Compass Redesign" canvas (Version 20). Feature freeze is Nov 9, so each step below ships as its own small PR, in this order. If time runs short, stop after step 5 and the site is still coherent.

## Decisions locked in
- Explore uses the full map with floating search (7a). The side panel opens only on click. Hovering a pin shows a small card with the name, open or closed, today's hours and the active-tip count.
- The last "Near me" results stay in the floating search card (saved with time, Refresh and Hide) so the user does not search again each visit.
- Study groups is its own desktop top-bar link. On phones it sits inside Events as an "Events | Study groups" switch.
- Clubs gets its own nav icon, right of Explore. A compass icon sits on the "Campus Compass" title.
- Notifications rail: All, Events, Clubs, Study groups, Tips. Tips never count toward the bell.
- Theme: Light, Dark, Match device. Default is Match device, saved per browser (localStorage) and, when signed in, on the profile.
- Profile: remove "Signed in as", remove the "Club officer" tag. Add an optional short intro (bio). Photo is optional (see estimate).
- Unread notifications keep the dot at the end of the row.

## Profile photo: what it looks like and what it costs
- Look: the round avatar shows initials by default, with a small camera button on its corner. Upload photo, Remove, and four initials colors sit in a "Photo and intro" card.
- Cheap version (about half a day): initials plus a choice of color. A `avatar_color` field, no file storage. Recommended.
- Full photo upload (about 1.5 to 2 days): `ImageField`, Pillow, resize to 256 px, size and type validation, and storage. Render's disk is wiped on each deploy, so uploads need Cloudinary or S3 (new secrets, new dependency, new failure mode). Moderation is also a question when anyone can upload an image. Recommend after the freeze.
- Bio (about 1 hour): one `bio` TextField, max 160 characters, shown on the profile card.

## Order of work

| Step | PR | What | Size |
|---|---|---|---|
| 1 | 19a | Theme tokens (cc.css values into the site's CSS variables), the AA contrast fixes, theme switch (Light, Dark, Match device) and Profile selector | M |
| 2 | 19b | base.html nav: compass logo tile, Clubs icon right of Explore, Study groups link, bell; phone tab bar | M |
| 3 | 19c | Resource detail: availability banner and Active tips first, tabs (Overview, Hours and access, Events here, Reports), side column | L |
| 4 | 19d | Events: filter rail, big month grid, bordered chips and Previous/Next, Browse clubs and Post event at the top; phone layout | L |
| 5 | 19e | Explore: floating search, panel on click, hover card, saved Near me list | L |
| 6 | 19f | Saved cards, Report place search, Notifications (Tips filter), Profile (bio, no officer tag) | M |
| 7 | 19g | Study groups cards (after the freeze if needed) | S |

Rules for every PR: no new dependencies, keep existing URLs and view names, templates and CSS only unless a step says otherwise (19a, 19f add one small model field and migration each), run the existing test suite, check light and dark at desktop and phone width.

## Contrast changes required (from the theme sheet)
- Light muted text `#85867E` becomes `#6B6C65` (the old color is 3.7:1 on white).
- Light "rest" green `#2F7D4F` becomes `#2A7048` (5.1:1 on its tint).
- Any `color: #fff` on a green fill becomes the accent-ink token, since the dark accent is light.

## CLI prompts

Paste one at a time, after the previous PR is merged. Each starts by reading the code, because the exact file names may differ from what I assume.

### Prompt 19a: theme tokens and switch
```
Create branch group-b/phase19a-theme from main.

Goal: add a light/dark/match-device theme to Campus Compass using CSS variables.

1. Find the existing CSS variables (they already have a dark set). List them and the file they live in before changing anything.
2. Make the tokens match this set. Light: --bg #F7F7F4, --surface #FFFFFF, --surface-2 #EFEFEA, --line #DEDED7, --line-strong #C4C4BB, --ink #1B1C1A, --ink-2 #55564F, --ink-3 #6B6C65, --accent #005035, --accent-bg #E2EDE8, --accent-ink #FFFFFF, --rest #2A7048, --food #B26A00, --quiet #2B5C9B, --warn #A4442B. Dark: --bg #131513, --surface #1C1F1D, --surface-2 #252925, --line #333833, --line-strong #4A504A, --ink #E9EAE5, --ink-2 #A9ABA3, --ink-3 #8D8F87, --accent #5FBF8D, --accent-bg #1E3329, --accent-ink #0E1610, --rest #62BC85, --food #D99A3C, --quiet #6C9FD8, --warn #D97A5C. Keep any extra variables the site already uses.
3. Selector rules: :root and [data-theme="light"] use light; [data-theme="dark"] uses dark; when <html> has no data-theme and the device prefers dark, use dark (prefers-color-scheme).
4. Replace hard-coded colors that break in dark mode (grep for #fff, #ffffff, white, and green hex values on fills) with tokens. Use var(--accent-ink) for text on accent fills.
5. Add a small inline script in the <head> of base.html that reads localStorage "cc-theme" (light, dark, system) before first paint and sets data-theme on <html>, to avoid a flash. "system" or missing means no data-theme attribute.
6. Add a Theme selector (Light, Dark, Match device) to the Profile page. It writes localStorage and updates data-theme immediately. No model change in this PR.
7. Add a template test or a manual checklist in the PR body covering: toggling, reload persistence, device-dark with no saved choice.

Commit in small steps. Do not touch layout. Open a draft PR.
```

### Prompt 19b: navigation
```
Create branch group-b/phase19b-nav from main (after 19a is merged).

Read templates/base.html and the nav CSS first.

1. Brand: add a compass icon in a rounded 34px square tile (background var(--accent), icon color var(--accent-ink)) before the text "Campus Compass". Inline SVG: circle r 9.5 plus the needle path "m15.8 8.2-2.1 5.5-5.5 2.1 2.1-5.5z", viewBox 0 0 24 24, stroke 1.8, no fill.
2. Nav order: Explore, Clubs, Events, Study groups, Saved, Profile. Each link gets an inline SVG icon (18px, stroke currentColor) before its label. Clubs uses a two-people icon. Remove the old small Clubs link.
3. Active link: background var(--accent-bg), color var(--accent). Bell stays at the far right with the unread badge.
4. Under 760px width, hide the top nav links and show a fixed bottom tab bar: Explore, Events, Clubs, Saved, Profile. Study groups is reached from an "Events | Study groups" switch at the top of the Events page (add the switch to the events and study group templates, as links).
5. All links must be real <a href>. Keep existing URL names. Keyboard focus rings must be visible.

Run the tests, check light and dark, desktop and phone. Open a draft PR with before/after screenshots.
```

### Prompt 19c: resource detail
```
Create branch group-b/phase19c-resource-detail from main.

Read the resource detail template, its view and the tips partials first.

Layout (desktop, two columns; stacked on phone):
- Header: name, type pill, live status pill, Save star, Directions (Google and Apple), Report.
- Directly under the header, before anything else: the availability banner (if an availability tip is live) and the "Active tips" card. Each tip row shows the vote control, a type pill, text, age and expiry. Hide expired tips from this card.
- Tabs under that: Overview, Hours and access, Events here, Reports. Use real links with ?tab= so the page works without JavaScript; highlight the active tab. Move existing sections into these tabs without changing their content.
- Side column: small map, directions buttons, today's hours, events this week, facilities contact.

Do not change tip logic or models. Keep the existing tests green and add a test that the Active tips card appears before the tabs in the rendered HTML. Open a draft PR with screenshots (light, dark, phone).
```

### Prompt 19d: events
```
Create branch group-b/phase19d-events from main.

Read the events list template, view and CSS first.

Desktop: two columns. Left rail (about 260px, full height): search, sort, "Show" toggles (my events only, past events), then the club filter list. Right: a header row with "Browse clubs" and "Post event" buttons at the top, the month title, bordered "Previous month / Today / Next month" buttons, a List/Week/Month toggle, and a large month grid.
- Each event in a day cell is a bordered chip (1px border, 7px radius, small time then title), colored by type; overflow shows "+N more" linking to that day.
- Today's date number is a filled circle in the accent color.
Phone: an "Events | Study groups" switch, search field, Browse clubs icon, a horizontal week strip, then event cards.
Keep existing query parameters and URLs. Real links only. Run tests; open a draft PR with screenshots in light, dark and phone width.
```

### Prompt 19e: explore map
```
Create branch group-b/phase19e-explore from main.

Read the explore template, the Leaflet JS and map.css first.

1. Map fills the whole content area under the top bar.
2. Floating search card at top left (440px): search input, category chips (Rest, Food, Quiet, Parking). A "Near me" button sits bottom left.
3. Near me results: when Near me runs, store the ranked results and the time in localStorage ("cc-nearme"). Show them in the floating card under the chips as "Near me, saved 2:14 PM" with a numbered list, a Refresh link and a Hide link. They stay until refreshed or cleared, so users do not have to search again.
4. Hover: on desktop, hovering a marker shows a small card (name, Open or Closed pill, today's hours, number of active tips). Do not include more. On touch devices, tapping selects instead.
5. Click: opens a right-hand panel (about 384px) with name, walk time, Directions, Details, Report, Active tips first, then "Inside", then "This week". Close returns to the map.
6. Phone: the panel becomes a bottom sheet; the tab bar stays visible.
Keep marker data and endpoints unchanged. Run tests; open a draft PR with screenshots and a short screen recording.
```

### Prompt 19f: saved, report, notifications, profile
```
Create branch group-b/phase19f-pages from main. Do these as four separate commits.

A. Saved: replace the list with a card grid (name, type icon, live status pill, newest tip, remove). Add type filters and sort, a small map of saved places, and an empty state with a link to Explore.
B. Report: step 1 is a search-first place picker (search input, results grouped by Buildings and Places, recent places on top); step 2 is the issue type and details. Keep the existing form fields and POST target.
C. Notifications: left rail All, Events, Clubs, Study groups, Tips, with counts; Tips never counts toward the bell. Unread rows have a tinted background and a dot at the end of the row. "Mark all as read" button. Group by Today and Earlier.
D. Profile: remove the "Signed in as" line and the "Club officer" tag. Add an optional bio (max 160 characters) with a migration and an "Edit intro" link, an initials avatar with a color choice (avatar_color field, 4 options), the Theme selector from 19a, Event reminders and Tips on saved places toggles, My clubs, My events.
Do NOT add photo upload in this PR. Run tests; open a draft PR.
```

### Prompt 19h: self-service sign-up and log in
```
Create branch group-b/phase19h-accounts from main (after 19a is merged).

Read the current user model, auth settings, login template and URLs first. List what exists before changing anything.

Goal: students can create their own account. Match the "Log in" and "Create your account" boards.

Model (one migration):
- Use or extend the existing user model. Fields: first_name, last_name, middle_name (optional, blank allowed), username (unique, case-insensitive, letters/numbers/underscore, 3 to 30 characters), email (unique, case-insensitive), password (Django's normal hashing), email_verified (bool, default False), campus_id (integer, unique, not editable).
- campus_id is the "Campus Compass ID", NOT the UNCC 49er ID. Assign it inside the signup transaction as max(campus_id) + 1, starting at 100001, using select_for_update or a database sequence so two simultaneous sign-ups can never get the same number. The unique constraint is the final guard; retry once on IntegrityError.
- Backfill campus_id for existing seeded users in the migration, in order of date joined.

Sign-up:
- /signup/ with the fields: first name, last name, middle name (optional), username, email, password, confirm password.
- Live "username available" check is nice-to-have; server-side validation is required.
- Use Django's password validators (min length 10, not common, not all numeric, not similar to username).
- Email must end in @charlotte.edu or @uncc.edu (make the allowed domains a setting). After sign-up, send a verification link (signed token, expires in 24 hours). Unverified users can browse but cannot post tips, register for events or join study groups; show a banner with "Resend email".
- On success, log the user in and send them to their profile where the Campus Compass ID is shown.
- Rate-limit sign-up and login attempts per IP (django-ratelimit or a small cache-based counter). If you need a new package, say so in the PR first.

Log in:
- Username plus password. Error text must not say which one was wrong. "Forgot your password" uses Django's built-in reset flow.
- Use the same layout, theme tokens and dark-mode support as the rest of the site. Real <a> links, labels tied to inputs, visible focus rings.

Tests: unique campus_id under repeated and concurrent creation, duplicate username/email (different case), disallowed email domain, optional middle name, unverified-user restrictions, login error message. Keep seeded demo users working (mark them email_verified=True). Open a draft PR with screenshots in light and dark.
```

## Notes
- All names, counts and sample content on the mockups are placeholders.
- phase10-tips-ui, phase11 and group-a/phase11-13 are merged, so Phase 19 can start from main.
