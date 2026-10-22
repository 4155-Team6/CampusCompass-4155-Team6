# Group B: Phase 19 remaining work (19f, 19g, 19h) build plan

- **Group:** B (sub-plan). **Date:** 2026-10-21. **Feature freeze:** 9 Nov 2026
  (`docs/pipeline/shared/01-plan.md` §15).
- **Branch:** `group-b/phase-19f` = `origin/main` `d1da2b6` + Phase 8 `f1f1eea` +
  Phase 13 `1de716d`. Every task below was checked against the code on this branch.
- **Source of truth:** `docs/redesign/PHASE19_PLAN.md` (abbreviated **P19** below), the
  mockups `docs/redesign/*.dc.html` and `cc.css`, and `docs/pipeline/shared/01-plan.md`
  (**MP** below).
- **Owner instruction:** I was told to answer my own questions from the documentation
  and not stop to ask. Each judgement call is in §6 with its doc source. Items that
  really do need the owner are in §4.3. None of them blocks 19f or 19g.

---

## 0. Status of 19a to 19h

| Step | What | State on 21 Oct | Where |
|---|---|---|---|
| 19a | Theme tokens, AA fixes, Light/Dark/Match switch | Built by Monkpeh, **not merged** | Monkpeh's branch. Not in main and not in this branch. We do not merge it (owner). |
| 19b | Nav: compass tile, six links, phone tab bar, Events / Study groups switch, Clubs home | Built by Monkpeh, **not merged** | Same |
| 19c | Resource detail: Active tips first, tabs | Built by Monkpeh, **not merged** | Same |
| 19d | Events: filter rail, month grid, phone week strip | Built by Monkpeh, **not merged** | Same |
| 19e | Explore: full map, floating search, saved Near me, hover card, panel | Built by Monkpeh, **not merged** | Same |
| 19f A | Saved cards | Not started | **This plan, Phase 1** |
| 19f B | Report place picker | Not started | **This plan, Phase 2** |
| 19f C | Notifications rail | Not started | **This plan, Phase 3** |
| 19f D | Profile (bio, avatar color, toggles, My clubs, My events) | Not started. Two items are already true on this branch: the profile has no "Signed in as" line and no "Club officer" tag (grep of `templates/` and `resources/templates/` finds neither). | **This plan, Phase 4** (one migration) |
| 19g | Study groups cards | Not started. P19 says "after the freeze if needed". | **This plan, Phase 5** |
| 19h | Self-service sign-up and log in | Not started. It is **not in P19's "Order of work" table**, which lists only 19a to 19g, and it **conflicts with MP §7 "Email of any kind" is out of scope**. | **This plan, Phases 6 and 7.** Phase 7's email features stay switched off until the owner decides (§4.3 O-1). |

### What can be built now, without 19a or 19b

All of 19f, 19g and 19h-1 can be built now. 19h-2 can be built now too, but stays
switched off. The method:

- **No edits to `templates/base.html` or `static/css/site.css`.** Monkpeh's 19a and 19b
  both rewrite those two files, and they are the main conflict risk (§7). All new CSS
  goes in a new file, `static/css/redesign.css`. Each page loads it through the existing
  `{% block extra_head %}` in `base.html`.
- **Token bridge.** `redesign.css` uses the tokens main already has (`--bg`, `--surface`,
  `--surface-2`, `--line`, `--line-strong`, `--ink`, `--ink-2`, `--ink-3`, `--accent`,
  `--accent-bg`, `--accent-ink`, `--warn`). The cc.css tokens main lacks (`--rest`,
  `--food`, `--quiet`, the `-bg` / `-line` tints, `--acc-line`, `--on-warn`, `--hl`,
  `--park`, `--shadow`) are reached through private aliases, for example
  `--rd-rest: var(--rest, #2A7048)`. Before 19a merges, the fallback (the cc.css value)
  applies. After 19a merges, its `--rest` wins automatically. We never redefine a token
  19a owns, so there is no specificity fight.
- **Theme switch.** Profile keeps the existing Phase 11 toggle
  (`resources/_theme_toggle.html` + `static/theme.js`, localStorage `cc-theme`) and does
  not edit either file. When 19a merges, its three-way selector takes that slot.

### What really needs 19a or 19b first

- **The three-way Theme selector** on Profile (19f D) is 19a's deliverable. Until 19a
  merges, Profile shows today's Dark/Light toggle.
- **The AA contrast fix** (`--ink-3` `#85867E` → `#6B6C65`, `--rest` `#2A7048`) is 19a's.
  Until it lands, muted text on our pages is 3.7:1 on white. That is a known, accepted gap.
- **The "Events | Study groups" switch** at the top of the Study page is 19b's
  (P19 prompt 19b step 4). 19g must **not** add it.
- **A site-wide "confirm your email" banner** (19h) needs a one-line include in
  `base.html`. It is deferred until 19b merges (§6 J-27). Until then the banner shows on
  Profile and next to the blocked actions.
- **The redesigned nav and bell look** (compass tile, six links) is 19b's. Our pages show
  the current four-tab nav until then.

---

## 1. Project summary

This is a Group B sub-plan for the rest of Phase 19, the visual refresh of Campus
Compass. It covers P19 steps 19f, 19g and 19h. Phase 19 is not in the master plan, so its
authority is `docs/redesign/PHASE19_PLAN.md`. The students who already use the site
will get a card grid of their saved places with live status, and a report form that
starts by searching for the place. They also get a notifications page sorted into
Events, Clubs, Study groups and Tips, and a profile with a short intro and a colored
initials badge. Study groups get cards that show seats taken and a Join button. Last,
new students can create their own account and get a "Campus Compass ID". Sending email
(to confirm an address or reset a password) is built but stays switched off until the
owner decides, because the master plan lists email as out of scope.

Tech stack: per `docs/pipeline/shared/01-plan.md`, no changes. No new dependencies
(P19 rule). Leaflet 1.9.4 from unpkg is reused exactly as `map.html` loads it.

---

## 2. Rules for every phase (from P19 "Rules for every PR")

1. No new packages. `requirements*.txt` stay unchanged.
2. Keep every existing URL path and URL name. New URLs are additions only (listed per
   phase).
3. Templates and CSS only, except where a phase below says otherwise. P19 allows 19f
   one model change (Phase 4). 19h is a model-plus-views step by its own prompt.
   Read-only display context in Group B's own views counts as the template layer
   (§6 J-3).
4. Run the full suite: `pytest`, `ruff check .`, `black --check .`,
   `python manage.py makemigrations --check` (except in the phase that adds a migration).
   Baseline on this branch (`16-phase13-build-notes.md`): 935 passed, 1 skipped, 4
   failed. The 4 failures are machine-flaky concurrency or ordering tests and are not
   ours: `test_favorites_for_resolves_to_real_objects_newest_first`,
   `test_concurrent_presidency_transfers_never_leave_two_presidents`,
   `test_concurrent_registrations_for_the_last_seat_never_oversell_capacity`,
   `test_concurrent_resolved_votes_resolve_the_tip_exactly_once`. Any other failure
   blocks the phase.
5. **Screenshot check for every page touched:** light and dark × desktop 1280x800 and
   phone 390x844, so four shots per page. Use headless Chrome (the same scratch CDP
   approach as `16-phase13-build-notes.md`), on a throwaway DB after `migrate` +
   `seed_demo --full`. Save the shots in the session scratchpad and do not commit them.
   Force dark by setting `localStorage["cc-theme"]="dark"` before load. Force light with
   `"light"`. Compare each shot with the matching mockup. Phones have no mockups for these
   pages, so the phone check is "stacked, nothing cut off sideways, no horizontal page
   scroll, tap targets at least 40px".
6. Every new interactive element is a real `<a href>`, `<button>` or form control. Labels
   are tied to inputs, and keyboard focus is visible:
   `:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }` in
   `redesign.css`.
7. Text on an accent fill is always `var(--accent-ink)`, never `#fff` (P19 contrast
   rule 3).
8. Status is never shown by colour alone. Every pill has words, and unread rows have a
   visually hidden "Unread" label as well as the dot.
9. Never write the seed password in docs, pages or tests (team rule; README "Sign in").
10. Commit locally, one commit per phase (19f is four commits per P19 prompt 19f). Do not
    push.

---

## 3. Phased breakdown

### Phase 1 (19f A): Saved cards, plus the shared `redesign.css`

**Goal:** `/saved/` shows saved places as a card grid with live status and the newest
tip, plus type filters, sort, a small map and an empty state.

**Deliverable:** a signed-in student with saved buildings, resources and parking sees a
grid like `Saved.dc.html` that filters by type, sorts, removes a place, and shows the
saved pins on a mini map. `redesign.css` exists and later phases build on it.

**Tasks** (in order; 2 and 3 can run in parallel after 1)

1. **Create `static/css/redesign.css`.**
   - **Token bridge.** Copy the `:root` / `@media (prefers-color-scheme: dark)
     { :root:not([data-theme="light"]) }` / `:root[data-theme="dark"]` selector shape
     from `site.css` lines 10-71. Define only `--rd-*` aliases:
     - `rest`, `rest-bg`, `rest-line`
     - `food`, `food-bg`, `food-line`, `food-ink`
     - `quiet`, `quiet-bg`, `quiet-line`
     - `warn-bg`, `warn-line`, `on-warn`
     - `acc-line`, `park`, `hl`, `shadow`

     Each alias is written as `var(--<cc.css name>, <cc.css light or dark value>)`, with
     values copied exactly from `docs/redesign/cc.css` lines 2-23. Do not define any
     unprefixed token.
   - **Components.** Each is prefixed `cc-rd-` so it cannot collide with whatever
     19a-19e add:
     - `.cc-rd-wide`: page container. `max-width: 75rem`, used with `.cc-page`.
     - `.cc-rd-pill` with `--rest|--food|--quiet|--warn|--mute|--acc`: cc.css `.pill`.
     - `.cc-rd-ico` with the same tones: cc.css `.ico`, 36px.
     - `.cc-rd-seg`: segmented links, cc.css `.seg`. The active one has
       `aria-current="true"` and is painted `--accent` / `--accent-ink`.
     - `.cc-rd-grid`: `display: grid; grid-template-columns: repeat(auto-fill,
       minmax(15rem, 1fr)); gap: 1rem`.
     - `.cc-rd-card`: cc.css `.card` + `.pad`.
     - `.cc-rd-lbl`: cc.css `.lbl`.
     - `.cc-rd-fine`: cc.css `.fine`.
     - `.cc-rd-empty`: the dashed empty state.
     - `.cc-rd-dot`: 9px accent dot.
     - `.cc-rd-switch`: the toggle switch, a `button[role=switch]` styled like cc.css
       `.sw`.
     - `.cc-rd-avatar` with `--green|--blue|--amber|--red`: Profile `.av`.
     - The focus-ring rule from §2.6.
   - **Layout.** At `max-width: 900px`, two-column layouts (`.cc-rd-split`) stack. At
     `max-width: 560px`, `.cc-rd-grid` becomes one column. Do not use the nav's
     720px/760px breakpoints (§6 J-6).
   - No hex colour outside the alias block.
2. **Create `resources/saved_display.py`.** It is Group B's read-side helper, the same
   pattern as `parking_display.py`.
   - `saved_cards(user, *, at) -> dict` returns
     `{"cards": [...], "counts": {"all": n, "building": n, "resource": n, "parking": n}}`.
   - Input: `favorites.favorites_for(user)` (Group A, unchanged). Parking **is included**
     (§6 J-7).
   - Each card is a dict with these keys: `kind`, `obj`, `url`, `name`, `subtitle`,
     `icon_tone`, `status` (a list of `{"text", "tone"}`), `newest_tip`
     (`{"type", "type_label", "text", "created_at"}` or None), `lat`, `lng`, `saved_at`.
   - **Building:**
     - subtitle `"Building {campus_number}"`
     - status from `access_display(access_now(b, at), at=at,
       schedule_status=b.access_schedule_status)`
     - the level's label, tone `open`→rest, `id_required`→quiet, `restricted`→warn,
       unknown→mute
     - a second pill "Changes soon", tone food, when flagged
     - `icon_tone` acc
   - **Resource:**
     - subtitle `"{building.name}, floor {floor}"`, or the building name, or
       `"Outdoors"` when there is no building
     - status is the building's access pill (standalone: none), plus the latest
       availability signal from `tips.latest_signals([ids], now=at)`: empty→rest
       "Empty", moderate→food "Moderate", full→warn "Full"
     - `icon_tone` from the first category's `icon_key`: rest-type keys→rest,
       food→food, quiet/study→quiet, otherwise mute. The coder lists the real `icon_key`
       values from the seed and writes the mapping as one dict constant.
   - **Parking:**
     - subtitle `"Parking · {get_facility_type_display}"`
     - status from `parking_availability(total, occupied)`: the "N of T spaces free"
       text plus a mute "Simulated" pill. Untracked gives "Availability not tracked",
       tone mute.
     - `icon_tone` mute
   - **Newest tip:** a single query, `Tip.objects.active(now=at)` filtered to
     `resource_id__in` / `building_id__in` the saved ids, ordered `-created_at`. Pick the
     first per place in Python. Parking has no tips. Text is cut at 90 characters with
     "…". No author, ever: tips are anonymous (`tips.py` `tips_feed` docstring).
   - **Never output** `typical_open_time`, `typical_close_time` or any Near Me score
     (README rule). Test this.
3. **`resources/student_views.py` `saved_view`.**
   - Signed out: unchanged.
   - Signed in:
     - read `type` (`all|building|resource|parking`, anything else→`all`) and `sort`
       (`saved|name`, anything else→`saved`)
     - call `saved_cards`, filter by type, sort by `saved_at` descending (the
       `favorites_for` order) or by `name` case-insensitively
     - context `cards`, `counts`, `selected_type`, `selected_sort`, and `map_points`
       (a list of `{"name","url","lat","lng","kind"}` for cards with coordinates)
     - keep the existing `buildings` and `resources` context keys so nothing else breaks
4. **Rewrite `resources/templates/resources/saved.html`.**
   - Wrap in `<section class="cc-page cc-rd-wide">`, with `{% block extra_head %}`
     loading `redesign.css`. Only when `map_points` exists, also load the Leaflet CSS
     (same unpkg 1.9.4 URL as `map.html`).
   - Header: `h1` "Saved" and the sub line "{n} places you starred, with what is open
     right now". The mockup's "how busy" is left out on purpose: availability only exists
     where tips exist.
   - Sort `.cc-rd-seg` with links `?type=<t>&sort=saved` "Recently saved" and
     `?sort=name` "A–Z".
   - Chip row: `<a class="cc-chip" href="?type=…&sort=…">` "All 5", "Buildings 2",
     "Resources 2", "Parking 1". The selected chip has `aria-current="true"`.
   - Grid of cards. Each card:
     - `.cc-rd-ico` icon (reuse the SVG paths from `Saved.dc.html`)
     - the name as an `<a href>` (the card itself is not a link, because it holds a form)
     - subtitle `.cc-rd-fine`
     - status pills
     - newest tip line: the `.cc-tip-badge` type badge, the text and
       `{{ created_at|timesince }} ago`, or the fine text "No active tips"
     - top-right: a filled star `<button>` inside the existing Remove form (POST
       `favorite_toggle`, hidden `target_type`, `target_id`,
       `next={{ request.get_full_path }}`), with `aria-label="Remove {name} from Saved"`
       and visible text "Remove" beside the star
   - Last grid cell: `.cc-rd-empty` "Star more places" / "Tap the star on any building,
     resource or parking lot. It shows up here." / `<a class="cc-button" href="{% url
     'map' %}">Open Explore</a>`.
   - With zero favourites: no grid, no aside. The empty card shows with the heading
     "Nothing saved yet".
   - With favourites but none of the selected type: the fine text "No saved {type label}
     yet." above the empty card.
   - Aside (desktop right, 380px; stacks below on phone):
     `<div id="cc-saved-map" hidden>` with height 360px desktop and 220px phone, plus
     `{{ map_points|json_script:"cc-saved-map-data" }}`, the heading "Your saved places
     on the map" and the fine text "Tap a pin to open the place."
   - `{% block extra_body %}`: the Leaflet JS (unpkg 1.9.4) and
     `static/resources/saved-map.js`.
5. **Create `static/resources/saved-map.js`** (plain ES5, the same style as
   `theme.js`).
   - Reads the JSON. If there are no points or Leaflet is missing, it returns and leaves
     the map `hidden`.
   - Otherwise it unhides the map and builds an OSM tile layer (same URL and attribution
     as `map.js`).
   - Each point becomes an `L.circleMarker`, with the colour read from computed
     `--accent` (building), `--rd-quiet` (resource) or `--rd-park` (parking), and a popup
     that links the name to `url`.
   - Calls `fitBounds` with 24px padding, capped at `maxZoom: 17`.
   - No geolocation, and no "you" dot (§6 J-8).
6. **Tests:** create `resources/test_phase19f_saved.py`, and update the two old
   assertions in `resources/tests.py` (§6 J-9).

**Acceptance criteria**

- [ ] Signed out, `GET /saved/` returns 200 and contains `href="/accounts/login/?next=/saved/"`
      (existing test unchanged and passing).
- [ ] Signed in with no favourites, the page contains "Nothing saved yet" and
      `href="/map/"` with the text "Open Explore". It has no `cc-saved-map` element.
- [ ] Signed in with one saved building (campus number 25), one saved resource inside it
      and one saved parking facility (total 16, occupied 6):
  - [ ] all three names appear
  - [ ] the chip texts read "All 3", "Buildings 1", "Resources 1", "Parking 1"
  - [ ] the building card reads "Building 25" and shows the access label `access_display`
        returns at that instant (tested with a frozen `at`)
  - [ ] the parking card shows "10 of 16 spaces free" and "Simulated"
- [ ] `?type=parking` shows only the parking card, and that chip carries `aria-current="true"`.
      `?type=bogus` behaves as `all`.
- [ ] `?sort=name` orders cards A–Z (case-insensitive). The default orders newest-saved first.
- [ ] A saved resource with an active availability tip `full` shows a "Full" pill. With an
      active heads-up tip "Elevator out" it shows "Elevator out" and the "Heads up" badge.
      An expired tip is never shown. No username of the tip author appears.
- [ ] Posting the card's Remove form removes the favourite and redirects to the same
      `/saved/?type=…&sort=…` URL.
- [ ] The rendered HTML never contains a resource's `typical_open_time` formatted as a
      clock time (reuse the pattern of
      `test_detail_pages_never_show_structured_open_close_times_or_scores`).
- [ ] `redesign.css` contains no hex colour outside the `--rd-` alias block (test: regex over
      the file after stripping that block), and contains no `#fff`/`#ffffff`/`white`.
- [ ] `saved.html` loads `css/redesign.css`. `base.html` and `site.css` are byte-identical
      to `d1da2b6` (a `git diff --stat` check at review, not a test).
- [ ] Screenshots: four shots compared with `Saved.dc.html`.
  - [ ] Desktop has the three-column grid and the right map.
  - [ ] Phone has one column, with the map below.
  - [ ] Dark mode shows no white card backgrounds or unreadable pills.

---

### Phase 2 (19f B): Report a problem, search-first place picker

**Goal:** step 1 picks a place by searching. Step 2 is the issue and details. Group D's
form fields and POST target do not change.

**Deliverable:** on `/reports/new/` with JS, the student types "wood" and sees matching
results grouped under **Buildings** and **Places**, with recent places on top. They pick
one, choose an issue chip, write the details and send. Without JS the page works exactly
as today (the select and the textarea).

**Tasks**

1. **Rewrite `resources/templates/resources/report_form.html`.** It is still rendered
   by Group D's `submit_report` with D's `ReportForm`. No view change.
   - Wrap in `.cc-page.cc-rd-wide` and `.cc-rd-split`, and load `redesign.css`.
   - Keep `h1` "Report a problem". The sub line is "Tell us what is wrong and where.
     Staff see every report in the admin queue."
   - **Step 1 card**
     - `.cc-rd-step` "1" and `h2` "Where is the problem?"
     - D's `{{ form.target }}` `<select>` and its label stay in the form, unchanged
       (this is the no-JS path)
     - a `<div data-report-picker hidden>` holding:
       - `<label for="cc-report-search">Search places</label>` and an
         `<input type="search" id="cc-report-search" autocomplete="off">`
       - `<div data-recent hidden>` with `.cc-rd-lbl` "Recent places" and chips
       - `<div data-results>` containing two `<section>`s, each headed with an
         `h3` ("Buildings", "Places")
       - `<div data-picked hidden>` with `.cc-rd-lbl` "You picked", the name,
         and `<button type="button">Change</button>`
     - the fine text "Pick from the list, or use the Report link on a place's page and
       this step is already filled in."
     - Keep the existing "About {label}" line whenever a value is preselected (existing
       test at `tests.py:1861`).
   - **Step 2 card**
     - `h2` "What is wrong?"
     - three `<button type="button" class="cc-chip" data-issue="Closed or broken">`
       chips ("Closed or broken", "Wrong information", "Safety or access"), hidden
       without JS
     - D's description label and textarea, plus their errors
     - the existing muted line about the weekly limit
     - `Send report`
   - Keep `form.non_field_errors` (D's limit message) at the top of the form with
     `role="alert"`.
   - **Aside**
     - card "Who gets this report": "Staff see your report in the admin queue, along
       with the contact for that place. Nothing is emailed automatically." This is true
       per MP Phase 11 task 9 (§6 J-12).
     - the existing "Back to map" link, retitled "Back to Explore" (§6 J-13)
2. **Create `static/resources/report-picker.js`.**
   - On `DOMContentLoaded`, find `[data-report-picker]` and the target `<select>`.
   - Build an index from `select.options`, skipping the empty option. Group by value
     prefix: `building:` → Buildings; `resource:` and `parking:` → Places. The display
     name is the label with its `"Building — "` / `"Resource — "` / `"Parking — "`
     prefix removed. Keep the kind as a small pill (Building / Resource / Parking).
   - Unhide the picker, the issue chips and the step 2 dimming. Visually hide the select
     but keep it in the form, with the `cc-visually-hidden` class (on main).
   - **Search:**
     - on `input`, case-insensitive substring match on the display name
     - up to 8 results per group, each wrapped in `<mark>` around the match
     - a group with no matches is hidden
     - no matches at all gives "No places match "{q}"." as `aria-live="polite"` text
     - an empty query shows recent places plus the first 8 of each group
   - **Each result** is a `<button type="button">`. Clicking it:
     - sets `select.value`
     - shows `[data-picked]` with the name
     - hides the results
     - removes the step 2 dimming
     - moves focus to step 2's heading (`tabindex="-1"`)

     "Change" reverses this and focuses the search input.
   - **Recent places:** localStorage `cc-report-recent`, a JSON array of option values,
     newest first, at most 5, unique. Written on the form's `submit` event. Values no
     longer present in the select are ignored. Each one renders as a chip button that
     picks it.
   - **Preselected:** if `select.value` is non-empty on load, start in the picked state.
   - **Issue chips:** clicking one sets the textarea to `"{Issue}: "` + the existing text,
     with any previous issue prefix (one of the three, followed by ": ") replaced. The
     chip gets `aria-pressed="true"` and the others get `"false"`. The text is visible
     and editable, and is posted as part of D's `description` (§6 J-11).
   - Any `localStorage` exception is ignored, the same pattern as `theme.js`.
3. **Tests:** create `resources/test_phase19f_report.py`.

**Acceptance criteria**

- [ ] Signed out, `GET /reports/new/` still redirects to `/accounts/login/?next=/reports/new/`
      (existing test).
- [ ] The rendered form still has exactly two named fields, `target` (a `<select>`) and
      `description` (a `<textarea>`), and posts to the same URL (`method="post"`, no
      `action` change).
- [ ] `GET /reports/new/?target_type=resource&target_id=<id>` contains
      "About Resource — <name>" (existing test), and the select has that option `selected`.
- [ ] POST `target=building:<id>`, `description="Door is broken again"` creates one `Report`
      and redirects to `/map/` (D's behaviour, unchanged). A 9-character description
      re-renders with D's min-length error.
- [ ] At the 25-submission cap, D's limit message is shown inside a `role="alert"` list.
- [ ] The page contains `data-report-picker`, `id="cc-report-search"` with a `<label for>`,
      the three issue chips with the exact texts above, and loads `resources/report-picker.js`.
- [ ] `report-picker.js` (source test, same approach as `test_phase11_ui.py`) reads and
      writes `cc-report-recent`, references `select.options`, and contains the group
      headings "Buildings" and "Places".
- [ ] Manual, with JS:
  - [ ] typing "wood" lists Woodward Hall under Buildings with "Wood" highlighted
  - [ ] picking it shows "You picked Woodward Hall"
  - [ ] sending a report and reopening `/reports/new/` shows Woodward Hall under
        "Recent places"
  - [ ] clicking "Closed or broken" then "Safety or access" leaves the textarea starting
        with "Safety or access: " exactly once
- [ ] Manual, with JS off: the select and textarea are visible and a report can be sent.
- [ ] Screenshots: four, compared with `Report.dc.html`. On phone the aside stacks below
      step 2.

---

### Phase 3 (19f C): Notifications rail

**Goal:** `/notifications/` gets a left rail (All, Events, Clubs, Study groups, Tips)
with counts, tinted unread rows with an end dot, "Mark all as read", and Today / Earlier
groups. Tips never count toward the bell.

**Deliverable:** the page looks like `Notifications.dc.html`. Each rail link filters the
list. Tips lists tips on the student's saved places. The bell badge is unchanged by tips.

**Tasks**

1. **Create `resources/notification_display.py`.** It is Group B's display mapping and
   never writes.
   - `NOTIFICATION_KINDS`: an ordered dict. Each kind has its type set, an icon and a link
     label:
     - `"events"`: `{"waitlist","event_removed","event_cancelled"}`, label "View event"
     - `"clubs"`: `{"club","club_removed","club_approved","president_nominated"}`,
       label "View club"
     - `"study"`: `{"session_reminder","session_invite","friend"}`, label "Open"
   - Types are matched case-insensitively. Any other type (for example seed `"report"`)
     is listed only under All, label "Open". The list of types comes from
     `grep notify(` plus the seed data on this branch (§6 J-15).
   - `kind_of(type) -> str | None`.
   - `unread_counts(user, cutoff) -> {"all": n, "events": n, "clubs": n, "study": n}`
     makes one `updates_for(user).filter(created_at__gt=cutoff)` query
     (`.values("type").annotate(Count("id"))`) and folds the result. With no cutoff,
     every row counts.
   - `saved_place_tips(user, *, now)` returns the queryset
     `Tip.objects.active(now=now).filter(Q(resource_id__in=…)|Q(building_id__in=…))`.
     The ids come from `favorites.favorite_ids(user)`. It is ordered `-created_at, -id`
     and uses `select_related("resource","building")`.
2. **`student_views.notifications_view`** (Group B's view; keep `@require_safe`,
   `@login_required`, the `?before=` cursor, page size 20 and `_safe_notification_link`):
   - Before the existing `update_or_create`, read
     `previous_seen_at = NotificationState...notifications_seen_at` (None if no row).
     **The GET still resets `notifications_seen_at` to now**, so the badge contract from
     PR #55 is unchanged (§6 J-16).
   - `since` param: an ISO 8601 aware datetime (`django.utils.dateparse.parse_datetime`).
     Accept it only if it parses, is aware, and is ≤ now. Otherwise ignore it.
     `cutoff = since or previous_seen_at`. Rail links, "Load older" and the
     "Mark all as read" redirect carry `since` so the tint survives filter clicks within
     one visit (§6 J-16).
   - `kind` param: `all|events|clubs|study|tips`, anything else→`all`.
   - For `kind` other than tips: filter `updates_for(user)` by the kind's type set
     (`type__iexact` OR-chain or `type__in` with lowercase), then apply the existing
     cursor. Rows gain `unread` (`cutoff is None or created_at > cutoff`), `kind`,
     `link_label` and `day` (`"today"` if `timezone.localdate(created_at) ==
     timezone.localdate()`, else `"earlier"`).
   - For `kind=tips`: page the `saved_place_tips` queryset with the same `(created_at,
     id)` cursor on `Tip` and 20 per page. Rows are tips (type badge, place name linked to
     `building_detail`/`resource_detail`, text, age, expiry "expires in …" when
     `expires_at` is set). No author.
   - `tips_new` = the count of `saved_place_tips` with `created_at > cutoff` (all of them
     if the cutoff is None). It goes into the rail only and is **never** added to the
     bell.
   - `tips_preview` = the first 3 of `saved_place_tips`, for the aside on the non-tips
     views.
   - Context: `rows`, `has_more`, `next_before`, `kind`, `counts`, `tips_new`,
     `tips_preview`, `since_param` (`cutoff.isoformat()` or ""), and `any_unread`.
3. **Add `notifications_mark_read`.** A new view and URL, `path("notifications/read/",
   student_views.notifications_mark_read, name="notifications_mark_read")`, with
   `@login_required` and `@require_POST`. It sets `notifications_seen_at = now` with
   `update_or_create`, adds no message, and redirects to
   `reverse("notifications") + "?kind=<kind>"` (kind taken from POST, validated, no
   `since`), so every row renders read.
4. **Rewrite `resources/templates/resources/notifications.html`.**
   - `.cc-page.cc-rd-wide`, three columns: rail 220px, list, aside 320px. Load
     `redesign.css`.
   - **Rail** (`<nav aria-label="Notification types">`):
     - `h1` "Notifications" (now visible; it was `cc-visually-hidden`)
     - links `?kind=…&since=…` "All" (badge "N new" when `counts.all` > 0), "Events",
       "Clubs", "Study groups", "Tips", each with its count badge, the icons from the
       mockup, and `aria-current="page"` on the selected one
     - the fine text "Tips never count toward the bell."
     - a separator, then a `<form method="post" action="{% url 'notifications_mark_read'
       %}">` with a hidden `kind` and `<button class="cc-button cc-button--quiet">Mark
       all as read</button>`, disabled when `any_unread` is false
   - **List:**
     - `.cc-rd-lbl` "Today" and a card of today's rows, then "Earlier" and a card of the
       rest. A group with no rows is omitted.
     - Each row: icon tile (tone by kind: events quiet, clubs acc, study rest, other
       mute), message, fine `{{ created_at|timesince }} ago`, the link button
       `.cc-button--small` with `link_label` when `row.link`
     - Unread rows: class `cc-rd-unread` (background `--accent-bg`), then
       `<span class="cc-rd-dot" aria-hidden="true"></span>` as the **last child** and
       `<span class="cc-visually-hidden">Unread</span>`.
     - Footer: keep "Load older" (`?before=<id>&kind=…&since=…`) and "That's
       everything." exactly.
     - Empty: keep "Nothing here yet." The Tips kind with no tips gets "No active tips
       on your saved places." and a link to Saved.
   - **Aside** (all kinds except tips), `data-tips-aside`:
     - `h2` "Tips near your places", the pill "Separate from updates", and the fine text
       "New tips on places you saved. They do not count toward the bell."
     - up to 3 `tips_preview` rows, then "Open tips" → `?kind=tips`
     - with no saved places: "Save places to see their tips here." + link to `/saved/`
5. **Phone (CSS only):** at ≤900px the rail becomes a horizontally scrollable row of
   chips above the list (the `h1` stays on top), and the aside moves below the list.
6. **Tests:** create `resources/test_phase19f_notifications.py`. Check that every
   existing notification test in `tests.py` still passes (lines around 3200-3250).

**Acceptance criteria**

- [ ] With `notifications_seen_at` = T and rows: `waitlist` at T+1m, `event_cancelled` at
      T+2m, `president_nominated` at T+3m, `club_approved` at T-1d and `session_reminder`
      at T-4d:
  - [ ] `GET /notifications/` shows "3 new" on All, "2" on Events, "1" on Clubs and "0" on
        Study groups
  - [ ] the first three rows carry `cc-rd-unread` and a `cc-rd-dot` as their last element;
        the other two carry neither
- [ ] After that GET, `NotificationState.notifications_seen_at` is ≈ now. The bell
      (`unread_updates_count`) returns 0. A follow-up rail link carrying
      `since=<T iso>` still tints the same three rows.
- [ ] `?kind=events` lists only the two events rows. `?kind=clubs` lists only the
      president/approved rows. `?kind=study` lists only the reminder. `?kind=nonsense`
      equals All. A `report`-typed row appears under All only.
- [ ] `since` with a future time, or garbage, is ignored (the tint falls back to the
      previous seen-at).
- [ ] An active tip created after T on a saved resource gives "Tips 1" in the rail and
      leaves the bell count unchanged (0) and `unread_updates_count` unchanged. A tip on
      an unsaved resource is counted nowhere. An expired tip is listed nowhere.
- [ ] `?kind=tips` lists the saved-place tips newest first with the place name linked and
      no username. 21 tips give 20 rows plus "Load older", and the second page gives 1 row
      and "That's everything."
- [ ] `POST /notifications/read/` with `kind=clubs` sets seen-at ≈ now and redirects to
      `/notifications/?kind=clubs`. The page then has no `cc-rd-unread`. A GET to
      `/notifications/read/` returns 405. Anonymous POST redirects to login.
- [ ] Rows created today (local time) sit under "Today" and older ones under "Earlier".
      Midnight boundary test: a row at 00:01 local today is "Today", 23:59 yesterday is
      "Earlier".
- [ ] A notification with `link_url="javascript:alert(1)"` or `"//evil.example"` renders with
      no link (existing safety, re-asserted on the new template).
- [ ] "Nothing here yet." and "That's everything." still appear in their cases (existing tests).
- [ ] Screenshots: four, compared with `Notifications.dc.html`. On phone the rail is a
      chip row and nothing overflows sideways.

---

### Phase 4 (19f D): Profile (bio, initials avatar color, settings, My clubs, My events)

**Goal:** Profile matches `Profile.dc.html` without photo upload. One migration adds an
optional bio (160 characters) and an avatar color (4 options).

**Deliverable:** a signed-in student sees an initials avatar in their chosen color, their
intro with "Edit intro", counts (Saved, Clubs, Events), an "Appearance and alerts" card,
My clubs (no officer tag), My events, and a "Photo and intro" card where they can save the
intro and color.

**Tasks**

1. **Model.** Add `UserAccount` to `resources/models.py`, placed after
   `NotificationState` (§6 J-18; coordination A-1):

   ```python
   class UserAccount(models.Model):
       class AvatarColor(models.TextChoices):
           GREEN = "green", "Green"
           BLUE = "blue", "Blue"
           AMBER = "amber", "Amber"
           RED = "red", "Red"
       user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                   related_name="account")
       bio = models.CharField(max_length=160, blank=True)
       avatar_color = models.CharField(max_length=10, choices=AvatarColor.choices,
                                       default=AvatarColor.GREEN)
   ```

   Docstring: why it is not `StudentProfile` (required, unique, fabricated `student_id`;
   the same reason given in `NotificationState`'s docstring). A row is created lazily,
   only when the student saves the intro form. **A missing row means an empty bio and
   green.**
2. **Migration** `resources/migrations/0024_useraccount.py` (`makemigrations resources -n
   useraccount`). It depends on `0023_screening`. Rename it if another 0024 lands first
   (§7 R-M).
3. **Register `UserAccount` in the admin.** `resources/admin.py`, with `list_display
   user, avatar_color` and the bio read-only searchable by username. This is one small
   block; skip it if admin registration is Group A's call and they say so (A-1).
4. **`resources/student_forms.py`:** add `ProfileIntroForm(forms.ModelForm)`, model
   `UserAccount`, fields `bio` (Textarea rows 3, `maxlength="160"`) and `avatar_color`
   (`RadioSelect`). Labels: "Short intro (optional)" and "Initials color".
5. **Create `resources/profile_display.py`.**
   - `initials(user)`: first letter of the first name plus first letter of the last name,
     uppercase. Fall back to the first two characters of the username, uppercase.
   - `my_events(user, *, now, limit=3)`: `EventRegistration` for the user with status in
     (registered, waitlisted) and `event.end_time >= now`, ordered by
     `event__start_time`, using `select_related("event","event__building","event__club")`.
     Each row gives:
     - date tile `D` uppercase (e.g. "FRI") and day number
     - title, `g:i A` time, and the place (`building.name`, else `location_detail`, else
       "study group" when the club is null, else "")
     - pill:
       - cancelled event: "Cancelled" (warn)
       - waitlisted: "Waitlisted" (food)
       - registered on a club-less session: "Joined" (acc)
       - otherwise: "Going" (rest)
   - `stats(user, *, now)`: `{"saved": Favorite count, "clubs": active approved
     memberships count, "events": count of the same upcoming registrations}`.
6. **`student_views.profile`.**
   - Signed-out branch unchanged.
   - Signed in: add `account` (`UserAccount.objects.filter(user=user).first()`, read-only;
     a GET never creates a row), `initials`, `avatar_color` (`account.avatar_color` or
     `"green"`), `intro_form` (`ProfileIntroForm(instance=account)` or unbound with
     initial green), `my_events`, `stats`. Keep every existing context key.
   - Factor the context building into `_profile_context(request, intro_form=None)`, so
     task 7 can re-render with errors.
7. **New view `profile_intro`.** `path("profile/intro/", student_views.profile_intro,
   name="profile_intro")`, with `@login_required` and `@require_POST`.
   - It binds `ProfileIntroForm` to `UserAccount.objects.get_or_create(user=…)[0]`.
     Strictly, it saves only if valid: `get_or_create` runs inside the valid branch, and
     the form is validated against an unsaved instance first.
   - Valid: message "Intro saved." and redirect to `reverse("profile") + "#intro"`.
   - Invalid: re-render `profile.html` with status 200, the bound form's errors, and no
     row created.
8. **Rewrite the signed-in half of `profile.html`.** Use `.cc-page.cc-rd-wide` with a
   320px left column and a main column. Load `redesign.css`.
   - **Left card:**
     - `.cc-rd-avatar.cc-rd-avatar--{{ avatar_color }}` 72px with the initials, `role="img"`,
       `aria-label="{{ initials }}"`. No camera button (§6 J-20).
     - `h1` full name or username
     - fine `@{{ user.username }} · Test account`. Keep the "Test account" wording until
       19h (existing test `tests.py:1709`; §6 J-21).
     - bio text, or fine "No intro yet."
     - `<a href="#intro">Edit intro</a>`
     - separator and the stats row (Saved / Clubs / Events)
     - fine "Submissions this week: {{ submissions_used }} of {{ submission_cap }}" plus
       the existing explanation line (existing tests)
   - Below the left card: the Sign out POST form (unchanged route), and small links
     Friends, Report a problem (§6 J-22).
   - **"Appearance and alerts" card** (`h2`), three `.cc-rd-setting` rows:
     1. Theme: "Follows your device by default." plus
        `{% include "resources/_theme_toggle.html" %}` inside
        `<div class="cc-rd-theme-slot">`. In `redesign.css`, flatten the partial's own
        card: `.cc-rd-theme-slot > .cc-card { margin:0; padding:0; border:0;
        background:none }` and hide its first `<p>`. Do **not** edit the partial or
        `theme.js` (§6 J-19).
     2. Event reminders: "Study session reminders arrive 30 minutes before they start."
        and the fine text "Always on for now." No switch (§6 J-23; A-2). Read the 30 from
        `events.SESSION_REMINDER_LEAD_MINUTES` through the context, not hard-coded.
     3. Tips on saved places: "Show new tips for places you starred on your
        Notifications page." plus `<button type="button" class="cc-rd-switch"
        role="switch" aria-checked="true" data-pref="cc-tips-on-saved" hidden>`. It is
        hidden without JS (§6 J-24).
   - **Two cards side by side** (stacked ≤900px):
     - **My clubs.** Header link "Browse clubs" → `club_list`. Rows: icon, the club name
       linked, fine role title or "Member", or "Request pending" plus a "Pending" pill
       (food). Keep the "Manage" link logic exactly as now. **No "Officer"/"Club officer"
       pill.** Empty: "You're not in any clubs yet." (existing text). Below it, the
       sub-heading "Clubs I registered" with the existing rows and texts unchanged
       (existing tests; §6 J-22).
     - **My events.** Header link "See all" → `my_events`. Up to 3 rows from
       `my_events`. Empty: "No upcoming events." plus a link to Events.
   - **"Photo and intro" card** `id="intro"`, with `h2` and the pill "Optional":
     - The avatar preview.
     - `<form method="post" action="{% url 'profile_intro' %}">` with
       `{{ intro_form.non_field_errors }}`.
     - The avatar color radios as four 28px swatches. Each `<label>` holds a visually
       hidden color name, and the radios stay keyboard-operable.
     - The bio textarea with the counter `<span data-bio-count>0 / 160</span>`.
     - `Save intro`.
     - No Upload/Remove photo buttons (P19 prompt 19f: "Do NOT add photo upload").
   - Signed-out half: unchanged, apart from the `redesign.css` load.
9. **Create `static/resources/profile-prefs.js`.**
   - Updates `[data-bio-count]` on input (`value.length + " / 160"`).
   - For every `[data-pref]` switch: read localStorage (default `"on"`), set
     `aria-checked`, unhide it, and toggle it on click.
   - On any page with `[data-tips-aside]`, hide that aside when `cc-tips-on-saved` is
     `"off"`.
   - Load it from `profile.html` and from `notifications.html` (`{% block extra_body %}`).
     `try/catch` around storage.
10. **Tests:** create `resources/test_phase19f_profile.py`.

**Acceptance criteria**

- [ ] `makemigrations --check` reports no changes after the migration. `migrate` forwards and
      backwards (`migrate resources 0023`) both succeed.
- [ ] A signed-in user with no `UserAccount` row:
  - [ ] GET `/profile/` returns 200, creates no row, and shows the initials "JT" for
        Jordan Testuser and `cc-rd-avatar--green`
  - [ ] it shows "No intro yet.", "Test account", "Submissions this week: 3 of 25" (with
        3 reports) and `data-theme-toggle aria-pressed="false" hidden` (existing Phase 11
        test)
- [ ] The rendered profile contains neither "Signed in as" nor "Club officer". A user who is a
      club's President sees "President" as the role text and no "Officer" pill.
- [ ] POST `/profile/intro/` with `bio="CS junior."`, `avatar_color="blue"` creates one row,
      redirects to `/profile/#intro`, and the profile then shows "CS junior." and
      `cc-rd-avatar--blue`.
- [ ] POST with a 161-character bio returns 200 with an error and creates or changes no row.
      `avatar_color="purple"` returns 200 with an error. GET `/profile/intro/` returns 405.
      Anonymous POST redirects to login.
- [ ] My events: a registered upcoming club event shows "Going". A club-less session shows
      "Joined". A waitlisted one shows "Waitlisted". A past event does not appear. At most 3
      rows, with "See all" linking to `/events/mine/`.
- [ ] Stats read the right numbers for 2 favourites, 1 active approved membership and 1
      upcoming registration: "2", "1", "1".
- [ ] The Event reminders row text contains "30 minutes". The Tips switch exists with
      `role="switch"`, `data-pref="cc-tips-on-saved"` and `hidden`.
- [ ] "Clubs I registered" rows keep the texts "Approved", "Waiting for approval" and
      "Not approved: <reason>" (existing test `tests.py:1725`).
- [ ] Screenshots: four, compared with `Profile.dc.html`, minus the camera button and the
      upload buttons. In dark mode the avatar initials are readable on all four colors
      (check each).

---

### Phase 5 (19g): Study groups cards

**Goal:** `/study/` lists sessions as cards: course pill, time pill, title, place, host
avatar, seats, and a Join/Leave button. There is a compact filter bar and a side column
("Your sessions", "How it works").

**Deliverable:** the page looks like `Study-Groups.dc.html`, minus the Events | Study
groups switch, which belongs to 19b. Every existing filter still works.

**Tasks**

1. **Create `resources/study_display.py`** (Group B read-side).
   - `session_cards(viewer, sessions, *, now) -> list[dict]`.
   - One `EventRegistration.objects.filter(event_id__in=ids).values("event_id",
     "status").annotate(n=Count("id"))` for registered and waitlisted counts.
   - One query for the viewer's own registrations on those ids (when signed in).
   - Host: `created_by` (add `select_related("created_by", "created_by__account")` by
     iterating in Python over the list `study_sessions_for` returns: re-fetch with
     `Event.objects.filter(pk__in=ids).select_related(...)` and keep the order).
   - Each card has:
     - `event`, `course_tag`
     - `place`: building name + `location_detail`, else `location_detail`, else the
       meeting mode display
     - `host_name`: host first name, else username
     - `host_initials`, `host_color` (`account.avatar_color` or green)
     - `time_text`: "4:00 to 6:00 PM" on the same day, else "Sat 17 Oct, 10:00 AM"
     - `taken`, `capacity`, `waitlisted`
     - `dots`: a list of booleans when `capacity` is set and ≤ 12, else None
     - `seats_text`:
       - "3 of 5 seats taken"
       - "Full · 2 on waitlist"
       - "Full"
       - when the capacity is None: "N going"
     - `viewer_status`: `host|registered|waitlisted|invited|none|anonymous`
     - `status_pill`, in priority order:
       - registered: "You're in" (acc)
       - waitlisted: "On the waitlist" (food)
       - `start ≤ now < end`: "Happening now" (rest)
       - starts within 60 min: "Starts in N min" (rest)
       - otherwise a mute date: "Today, 6:30 PM" / "Tomorrow, 9:00 AM" /
         "Sat 17 Oct, 10:00 AM"
     - `action`:
       - host: link "Manage" → `event_detail`
       - registered: POST `event_unregister` "Leave" (danger)
       - waitlisted: POST `event_unregister` "Leave waitlist"
       - invited: link "Respond" → `event_detail`
       - full and the waitlist not full (`waitlist_cap` > `waitlisted`): POST
         `event_register` "Join waitlist"
       - full and no waitlist room: disabled button "Full"
       - anonymous: link "Sign in to join" → `login?next=/study/`
       - otherwise: POST `event_register` "Join"
     - The capacity and waitlist rule here is display-only. Group A's
       `register_for_event` stays the authority and the view's message reports its
       decision.
   - `your_sessions(viewer, *, now, limit=3)`: the viewer's registered, club-less,
     not-ended sessions, soonest first.
2. **`event_views.study_list`** (Group B's view, Phase 14 task 7). After the existing
   filtering and sort, add the context `cards` and `your_sessions`. **Keep every existing
   context key and filter behaviour.** No change to `study_sessions_for` (Group A).
3. **Change `resources/templates/resources/study.html`.** Leave the header block lines
   that 19b also edits (title row, sub line) **byte-identical** (§7). Load `redesign.css`
   via `extra_head`.
   - Replace the `<form method="get" class="cc-form cc-card">` block with a compact bar
     with the same field names (`q`, `building`, `when`, `open`, `course_tag`,
     `meeting_mode`, `friends`) and the same `id`s:
     - search input (primary) and the Building select
     - `when` as three chip-styled radios: "Any time" / "Today" / "This week"
       (`<label class="cc-chip">` + visually hidden `<input type="radio" name="when">`;
       checked = `aria-current`-style highlight)
     - "Open seats" as a chip-styled checkbox
     - `<details>` "More filters" containing course tag, meeting mode, and Friends'
       sessions (signed in)
     - the Apply button
   - Replace the `<ul class="cc-rows">` loop with `.cc-rd-split`: a two-column card grid
     plus the aside. Each card comes from `{% include "resources/_session_card.html" %}`.
     The card is **not** an `<a>`; the title is the link to `event_detail`.
   - `_session_card.html` (new) contains the course pill (quiet), status pill, title
     link, place, the host avatar (28px `.cc-rd-avatar--{{ host_color }}`) with
     "Hosted by {name} · {time_text}", the seat dots (`aria-hidden`) with `seats_text` as
     the real text, the action, and "Friends only" as a mute pill when
     `visibility == "friends_only"`.
   - Keep "No sessions match those filters." for the empty case.
   - Aside:
     - "Your sessions": `.cc-rd-lbl` and rows (title link, fine date · place), each with
       an "Add to calendar" link → `event_ics`. Signed out or none: "Sessions you join
       show up here."
     - "How it works": "Hosts set the course, the place and how many seats. If a session
       fills up and the host allows a waitlist, new people join it and move up when
       someone leaves."
   - "Host a session" becomes a primary button (signed in) next to the title, **inside**
     the existing `{% if user.is_authenticated %}` line (change its class only).
   - Keep the "All events" link at the bottom.
4. **Tests:** create `resources/test_phase19g_study_cards.py`.

**Acceptance criteria**

- [ ] Every existing `/study/` test passes unchanged (query, course tag, meeting mode,
      building, open seats, friends, today/week, past, friends-only invisibility).
- [ ] A session with capacity 5 and 3 registered shows "3 of 5 seats taken" and five dot
      elements, three of them filled. Capacity 5, 5 registered, `waitlist_cap` 3 and 2
      waitlisted shows "Full · 2 on waitlist" and a "Join waitlist" POST form to
      `/events/<pk>/register/`. Capacity 5, 5 registered, `waitlist_cap` 0 shows a
      disabled "Full" button and no register form.
- [ ] A viewer registered for a session sees "You're in" and a "Leave" form posting to
      `/events/<pk>/unregister/`. The host sees "Manage" linking to `/events/<pk>/`.
      Anonymous sees "Sign in to join" linking to `/accounts/login/?next=/study/`.
- [ ] A session starting in 40 minutes shows "Starts in 40 min" (frozen now). One in
      progress shows "Happening now".
- [ ] The host's avatar uses the host's `UserAccount.avatar_color` when set ("blue" →
      `cc-rd-avatar--blue`), otherwise green.
- [ ] A friends-only session the viewer may not see never appears in the cards or in
      "Your sessions" (re-assert with the existing friends-only fixture).
- [ ] The query count for `/study/` with 10 sessions is ≤ the baseline + 3
      (`django_assert_max_num_queries`).
- [ ] The page has no "Events | Study groups" switch markup (it is 19b's).
- [ ] Screenshots: four, compared with `Study-Groups.dc.html`. On phone the cards are one
      column and the filter bar wraps.

---

### Phase 6 (19h-1): Self-service sign-up, Campus Compass ID, log in page

**Goal:** a student can create an account at `/signup/` with a UNCC address and gets a
unique Campus Compass ID. The log in page matches `Login.dc.html`. Sign-up and failed log
ins are rate-limited per IP. **No email is sent in this phase.**

**Deliverable:** fill the form → signed in → land on Profile, which shows "Campus Compass
ID 100001" (or the next number). Seeded demo users still sign in as before.

**Tasks**

1. **Model.** Add to `UserAccount`:
   - `campus_id = models.PositiveIntegerField(unique=True, editable=False)`
   - `middle_name = models.CharField(max_length=150, blank=True)`
   - `email_verified = models.BooleanField(default=False)`

   Docstring: `campus_id` is the "Campus Compass ID", **not** a UNCC 49er ID, and it is
   not student-ID verification (MP §6 "Student ID verification … is out of scope").
2. **Migration `0025_useraccount_campus_id`.** One file:
   1. `AddField campus_id` with `null=True`
   2. `AddField middle_name` and `email_verified`
   3. `RunPython`: create a `UserAccount` for every `User` without one, then assign
      `campus_id` 100001, 100002, … across **all** users ordered by `(date_joined, id)`,
      and set `email_verified=True` for every existing row (P19: "mark them
      email_verified=True"). Reverse is a no-op.
   4. `AlterField campus_id` to `unique=True`, non-null, `editable=False`
3. **Create `resources/accounts.py`** (Group B's account helpers; coordination A-3):
   - `CAMPUS_ID_START = 100001`.
   - `allocate_campus_id()` must be called inside `transaction.atomic()`.
     `UserAccount.objects.select_for_update().order_by("-campus_id").first()` returns
     `max(CAMPUS_ID_START, last.campus_id + 1)`, or `CAMPUS_ID_START` when there is no
     row.
   - `account_for(user)`: get the row, or create it with `allocate_campus_id()` and
     `email_verified=True`. This covers accounts not made through sign-up: seed, admin,
     `createsuperuser` (§6 J-28). Wrap it in `atomic()`, and **retry once** on
     `IntegrityError` (inside a savepoint).
   - `create_student(*, first_name, last_name, middle_name, username, email, password)`:
     inside `atomic()`, `User.objects.create_user(username, email.lower(), password,
     first_name=…, last_name=…)`, then `UserAccount.objects.create(user=…,
     campus_id=allocate_campus_id(), middle_name=…, email_verified=False)`. Retry the
     whole block once on an `IntegrityError` that names `campus_id`. Any other
     `IntegrityError` (a username race) re-raises as `ValidationError("That username is
     taken.")`.
   - `ALLOWED_EMAIL_DOMAINS = getattr(settings, "CAMPUS_EMAIL_DOMAINS", ("charlotte.edu",
     "uncc.edu"))`, read at call time through a function so `override_settings` works.
     It is a setting with a default, so `settings.py` needs no edit now (E-1).
4. **Create `resources/account_forms.py`:** `SignupForm(forms.Form)` with these fields:
   - `first_name`, `last_name`: required, max 150
   - `middle_name`: optional
   - `username`: regex `^[A-Za-z0-9_]{3,30}$`, with the error "Use 3 to 30 letters,
     numbers or underscores."; `clean_username` rejects
     `User.objects.filter(username__iexact=…)` with "That username is taken."
   - `email`: `EmailField`; `clean_email` lowercases it, checks that the domain part
     after the last `@` is exactly one of the allowed domains (so `x@evilcharlotte.edu`
     and `x@charlotte.edu.evil.com` fail) with the error "Use your @charlotte.edu or
     @uncc.edu email." (built from the setting), and rejects `email__iexact` duplicates
     with "An account already uses that email."
   - `password1`, `password2`: `clean()` checks they match ("The two passwords don't
     match."), then calls `password_validation.validate_password(password1,
     user=User(username=…, first_name=…, last_name=…, email=…),
     password_validators=SIGNUP_PASSWORD_VALIDATORS)`

   `SIGNUP_PASSWORD_VALIDATORS = get_password_validators([...])` holds the four Django
   validators with `MinimumLengthValidator` `min_length=10` (§6 J-30).
5. **Create `resources/auth_rate_limit.py`** (coordination D-2).
   - Constants: `LOGIN_FAILURES_PER_WINDOW = 10`, `LOGIN_WINDOW_SECONDS = 15 * 60`,
     `SIGNUPS_PER_WINDOW = 5`, `SIGNUP_WINDOW_SECONDS = 60 * 60`.
   - `client_ip(request)`: the first `X-Forwarded-For` entry stripped, else
     `REMOTE_ADDR` (U-2).
   - Uses Django's default cache (`cache.add` + `cache.incr`; no `CACHES` setting exists,
     so this is LocMem per process, R-5).
   - `limit_login(view)` decorator. Before handling a POST, return 429 with
     `registration/rate_limited.html` if the counter is ≥ the limit. After a POST
     response with status 200 (the form re-rendered, meaning failure), increment. A 302
     (success) does not increment.
   - `limit_signup(view)` counts every POST.
   - The 429 page text: "Too many attempts from this network. Try again in {N} minutes."
6. **Create `resources/account_views.py`:**
   - `signup` (GET/POST). A signed-in user is redirected to `profile`. Valid:
     `create_student`, then `login(request, user,
     backend="django.contrib.auth.backends.ModelBackend")`, message "Welcome to Campus
     Compass.", redirect to `profile`. Wrapped with `limit_signup`.
7. **URLs.**
   - `resources/urls.py`: `path("signup/", account_views.signup, name="signup")`.
   - `campus_compass/urls.py`: the login route becomes `path("accounts/login/",
     limit_login(StudentLoginView.as_view()), name="login")`. Same path, same name, and
     Group D's view class untouched (D-1).
8. **Templates.**
   - `templates/registration/signup.html` (new), per `Signup.dc.html`:
     - a 520px card: `h1` "Create your account" and the sub line "Takes a minute. You
       get a Campus Compass ID automatically."
     - First/Last name in a two-column grid, and Middle name with "(optional)"
     - Username with the help text "This is what you log in with. Letters, numbers and
       underscores."
     - "UNCC email" with the help text "Use your @charlotte.edu or @uncc.edu address."
     - Password with the four rule lines as static help text, and Confirm password
     - "Create account", then "Already have an account? Log in"
     - an aside 300px "After you sign up": the Campus Compass ID text, "It is not your
       UNCC 49er ID.", and "Add a short intro and photo color later from your profile."
       The mockup's "Confirm your email" item shows only when verification is on
       (Phase 7).
     - every `<label for>` tied, and errors under each field with
       `aria-describedby`
   - `templates/registration/login.html` (rewrite), per `Login.dc.html`:
     - a 420px card: `h1` "Log in" and the sub line "Find a quiet spot, check events,
       save your places."
     - Username, Password, the button "Log in", then "New here? <a href="{% url 'signup'
       %}">Create an account</a>"
     - "Forgot your password?" shows as the fine text "Ask the team to reset it." while
       verification email is off (Phase 7 turns it into the reset link)
     - keep the `next` hidden input and `non_field_errors` (`role="alert"`)
     - keep Group D's demo line ("Demo accounts (fictional): …") below the card as fine
       print (§6 J-31). Remove the "Sign in with a test account provided by the team"
       sentence.
   - `templates/registration/rate_limited.html` (new): `h1` "Slow down" and the message.
   - The site nav stays on these pages (§6 J-32).
9. **Profile.**
   - `student_views.profile` calls `accounts.account_for(user)` (creating lazily) and
     passes `campus_id`.
   - `profile.html` left card fine line: `Campus Compass ID {{ campus_id }}` with
     `title="Not your UNCC 49er ID"`.
   - "Test account" now shows only when the user has a `StudentProfile`
     (`hasattr(user, "profile")`, seeded fictional accounts). Update `tests.py:1709`'s
     fixture or assertion to match (§6 J-21).
10. **Tests:** create `resources/test_phase19h_accounts.py`. Update the two login-copy
    tests in `tests.py` (lines ~1675 and ~2823: they assert "Sign in with a test account
    provided by the team" and no "Sign up"). The new versions assert "Create an account"
    links to `/signup/`, and that "password_reset" is absent while verification is off.

**Acceptance criteria**

- [ ] Migration: on a DB with 3 users joined at t1 < t2 < t3, after migrate their campus IDs
      are 100001, 100002 and 100003 in join order, all `email_verified=True`.
      `makemigrations --check` is clean. Backwards to 0024 works.
- [ ] POST `/signup/` with `first_name=Jeremy`, `last_name=Karr`, `middle_name=""`,
      `username=jkarr_1`, `email=JKarr@Charlotte.edu` and a valid 12-character password
      twice:
  - [ ] creates a `User` with email `jkarr@charlotte.edu` and a `UserAccount` with
        `campus_id` = previous max + 1, `email_verified=False`, `middle_name=""`
  - [ ] logs in (session has `_auth_user_id`) and redirects to `/profile/`
  - [ ] the profile shows "Campus Compass ID <n>"
- [ ] The same POST with `username=JKARR_1` fails with "That username is taken."; with
      email `jkarr@CHARLOTTE.EDU` fails with "An account already uses that email."; with
      `x@gmail.com`, `x@evilcharlotte.edu` or `x@charlotte.edu.evil.com` fails with the
      domain error; and with `override_settings(CAMPUS_EMAIL_DOMAINS=("example.edu",))`
      `x@example.edu` succeeds.
- [ ] Passwords: 9 characters fails (min 10); `"password12"` fails (common); `"1234567890"`
      fails (numeric); `"jkarr_1jkarr"` for username `jkarr_1` fails (similar); mismatch
      fails. In every failure no `User` is created.
- [ ] Username `ab` fails, `a-b-c` fails, and a 31-character name fails. A 30-character
      name passes.
- [ ] Creating 20 users one after another through `create_student` gives 20 distinct
      consecutive IDs. A Postgres-only test (`pytest.mark.skipif(connection.vendor !=
      "postgresql")`) with two threads signing up at once gives two different IDs and no
      exception.
- [ ] `account_for(seed_user)` on a user without a row creates one with the next ID and
      `email_verified=True`. A second call returns the same row.
- [ ] Login: a wrong password and an unknown username both show the same message ("Please
      enter a correct username and password…", Django's default) and the page does not
      say which field was wrong. The existing `test_login_redirects_to_map_or_a_safe_next`
      passes.
- [ ] Rate limit (with `cache.clear()` in setup):
  - [ ] after 10 failed POSTs from one IP, the 11th returns 429 (even with correct
        credentials), and a different `REMOTE_ADDR` still gets 200/302
  - [ ] a successful login does not increment
  - [ ] the 6th signup POST in an hour from one IP returns 429
- [ ] The log in page has `href="/signup/"` text "Create an account", `<label for>` on both
      fields, and still shows Group D's demo usernames line. The sign-up page has a
      `<label for>` per input and the text "It is not your UNCC 49er ID."
- [ ] A seeded demo user (via `seed_demo`) can still log in, and sees a Campus Compass ID on
      Profile.
- [ ] Screenshots: log in and sign up, four each, compared with the two boards (the nav is
      present, §6 J-32).

---

### Phase 7 (19h-2): Email verification, restrictions, password reset (built, switched off)

**Goal:** everything in P19 19h that needs email is built and tested, behind one setting
that is **off** until the owner lifts MP §7 "Email of any kind" and Group E configures
mail (O-1, E-1).

**Deliverable:** with `CAMPUS_EMAIL_VERIFICATION=True` (tests and local runs with the
console backend):
- sign-up sends a signed 24-hour link
- opening it verifies the account
- unverified users can browse but cannot post tips, register for events or join study
  groups, and they see a "Confirm your email" banner with "Resend email"
- the log in page offers Django's password reset

With it off (the default), behaviour equals Phase 6.

**Tasks**

1. **`accounts.py` additions:**
   - `verification_enabled()`: `getattr(settings, "CAMPUS_EMAIL_VERIFICATION", False)`.
   - `make_token(user)`: `signing.dumps({"u": user.pk, "e": user.email},
     salt="cc-verify-email")`.
   - `read_token(token)`: `signing.loads(token, salt=…, max_age=24*3600)`. It returns
     the user only if the pk exists and the stored email still matches.
   - `send_verification(request, user)`: `send_mail` with the subject "Confirm your
     Campus Compass email" and a plain-text body holding the absolute link
     `request.build_absolute_uri(reverse("verify_email", args=[token]))`, through the
     configured `EMAIL_BACKEND`.
   - `is_verified(user)`: True if verification is off, or there is no `UserAccount` row,
     or `account.email_verified`.
2. **Views** in `account_views.py`:
   - `verify_email(request, token)` (GET): valid → set `email_verified=True`, message
     "Email confirmed.", redirect to `profile`. Expired or bad → render
     `registration/verify_failed.html` with status 400, saying "That link has expired or
     is not valid." plus a Resend button for a signed-in user.
   - `verify_email_resend` (POST, `login_required`): it is rate-limited through
     `auth_rate_limit` (3 per hour per user), sends, adds the message "We sent a new link
     to {email}.", and redirects to `next` (safe-checked) or `profile`.
   - `signup` sends the link after creating the account when verification is on.
3. **URLs:**
   - `path("accounts/verify/<str:token>/", account_views.verify_email,
     name="verify_email")`
   - `path("accounts/verify/resend/", account_views.verify_email_resend,
     name="verify_email_resend")`

   Put the resend path first so it doesn't match `<token>`.
4. **Restrictions:** add a `verified_email_required` decorator in `accounts.py`. When
   `is_verified` is false, it adds the error message "Confirm your email to do that.
   Check your inbox or resend the link." and redirects back (to `next`, or the page the
   form lives on), changing nothing. Apply it to these Group B views only:
   - `student_views.submit_tip`, `submit_building_tip`
   - `event_views.event_register`, `event_invite_accept`

   Study groups join through `event_register`. Group D's `club_join` is **not** gated,
   because P19 lists tips, events and study groups only.
5. **Banner** partial `resources/_verify_banner.html`: "Confirm your email to post tips
   and join events." plus a Resend POST form. Include it on `profile.html`, above
   `_tip_form.html` in both detail templates, and above the Register button in
   `event_detail.html`, only when `not is_verified(user)`. Expose this through a tiny
   template filter in a new `resources/templatetags/account_extras.py`. A site-wide
   include in `base.html` is deferred until after 19b merges (§6 J-27).
6. **Password reset.** In `campus_compass/urls.py`, add Django's `PasswordResetView`,
   `PasswordResetDoneView`, `PasswordResetConfirmView` and `PasswordResetCompleteView`
   under `accounts/password/reset/…`, using Django's default names (`password_reset`,
   `password_reset_done`, `password_reset_confirm`, `password_reset_complete`). Wrap
   `PasswordResetView` with `limit_signup`-style per-IP limiting. Templates go in
   `templates/registration/password_reset_*.html`, styled with `redesign.css`. The log
   in page shows "Forgot your password? Reset it" → `password_reset` **only when
   `verification_enabled()`**.
7. **Tests:** append to `test_phase19h_accounts.py`, using
   `override_settings(CAMPUS_EMAIL_VERIFICATION=True)`. Django's test runner uses the
   locmem backend, so read `mail.outbox`.

**Acceptance criteria**

- [ ] With verification **off** (the default):
  - [ ] signup sends no mail (`len(mail.outbox) == 0`)
  - [ ] an unverified new user can post a tip and register for an event
  - [ ] the log in page has no `password_reset` link
- [ ] With verification **on**:
  - [ ] signup puts 1 message in `mail.outbox` to the lowercased address, and its body
        contains `/accounts/verify/`
  - [ ] GET of that link sets `email_verified=True` and redirects to `/profile/`
  - [ ] the same link after `freezegun`-free time travel (patch
        `django.core.signing.time.time` + 24h + 1s) returns 400 and leaves the user
        unverified
  - [ ] a tampered token returns 400
  - [ ] a token for a user whose email changed returns 400
- [ ] With verification on, an unverified user:
  - [ ] POST `/resources/<id>/tip/` creates no `Tip` and shows "Confirm your email to do
        that."
  - [ ] POST `/events/<id>/register/` creates no `EventRegistration`
  - [ ] invite accept is likewise refused
  - [ ] GET of `/map/`, `/events/`, `/study/` and a detail page all return 200
  - [ ] POST `/clubs/<id>/join/` still works (not gated)
- [ ] A seeded user (migration-verified or `account_for`-created) is never blocked.
- [ ] The resend POST sends one mail. The 4th resend within an hour is refused with a 429
      or message, and sends nothing.
- [ ] With verification on, the log in page links "Reset it" to `/accounts/password/reset/`.
      Posting a known email puts 1 mail in the outbox. Posting an unknown email shows the
      same "done" page (no account enumeration, Django default).
- [ ] The banner with "Resend email" appears on Profile and the resource page for an
      unverified user, and not for a verified one.

---

## 4. Risks, unknowns and decisions

### 4.1 Risks

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R-1 | Merge conflicts with Monkpeh's 19a/19b in `base.html`/`site.css` | High if we edited them | High | We do not edit either file (only `extra_head`/`extra_body` blocks are used). See §7 for each file. |
| R-2 | 19a renames or removes tokens our aliases fall back from, or 19b renames `extra_head` | Low | Medium | Aliases fall back to cc.css values, so pages still render. After each Monkpeh merge, re-run the screenshot set. Check that `{% block extra_head %}` still exists in `base.html` (a test asserts `redesign.css` is in each page's HTML, so a lost block fails CI). |
| R-3 | Migration number collision (another branch adds `0024_…`) | Medium | Low | Before merging, `git fetch` and check `resources/migrations/`. If needed, renumber and re-point `dependencies`, or add a `makemigrations --merge` migration. Never edit another group's migration. |
| R-4 | 19h is too big for the freeze (P19 does not schedule it) | Medium | Medium | Ordered last. Phase 6 is shippable without Phase 7. If 19g or 19h is not merged by **5 Nov**, stop and leave it for after the freeze (P19: "If time runs short, stop after step 5"). |
| R-5 | Rate limit counters are per gunicorn process (LocMem, no `CACHES`) | Certain | Low | Acceptable for a class project. Each worker enforces its own limit. E-1 asks Group E whether `WEB_CONCURRENCY` is >1 on Render. |
| R-6 | Lazy `account_for` writes on a Profile GET | Certain | Low | It is one insert per user, ever, idempotent, with the same precedent as `notifications_view` writing `NotificationState` on GET. |
| R-7 | Report picker issue prefix changes Group D's `description` text | Certain (by design) | Low | Visible and editable before sending. D can add a real field later (D-3). |
| R-8 | Saved page `access_now` per building is N queries | Low | Low | Saved lists are small. Add `django_assert_max_num_queries(25)` for 10 saved places. |
| R-9 | This branch carries the unmerged Phase 8 and 13 commits, so a 19f PR from here would include them | Certain | Medium | The Phase 8 and 13 PRs must merge first (O-3). Otherwise rebase 19f's commits onto main before opening the PR (owner does the git). |

### 4.2 Unknowns

| # | Unknown | How to find out | Blocks |
|---|---|---|---|
| U-1 | Exact token names and selectors in Monkpeh's 19a (for example whether `--rest-bg` exists) | Read the 19a branch diff once the owner allows it (fetch only, no merge) | Nothing. The aliases work either way. Used only to delete redundant fallbacks later. |
| U-2 | Which header carries the real client IP on Render (`X-Forwarded-For` first entry vs `True-Client-IP`) | Group E logs `request.META` on a live request | Phase 6 rate limit correctness on live. The default (first XFF entry) never locks everyone out together. |
| U-3 | Real `Category.icon_key` values, for the Saved icon tones | `Category.objects.values_list("icon_key")` after `seed_demo --full` | Phase 1 task 2 |
| U-4 | Whether 19a already changed `profile.html` / `_theme_toggle.html` | Read the 19a diff (fetch only) | Merge resolution only (§7) |

### 4.3 Decisions needed from the owner (none blocks 19f or 19g)

- **O-1: Email for 19h (verification link, password reset).**
  - The conflict: MP §7 lists "Email of any kind" as out of scope. MP Phase 11 task 9's
    acceptance says "the app sends no email", and MP §6 says notifications are in-app
    only. P19's 19h requires a verification email. The two documents conflict, and only
    the owner can lift MP §7.
  - Options:
    - (a) Keep email out. Phase 7 stays switched off, and sign-up works with
      unverified emails.
    - (b) Allow it. Group E adds SMTP settings and secrets (a provider account, a new
      failure mode) and flips `CAMPUS_EMAIL_VERIFICATION=True`.
  - **Recommendation: (a) until after the freeze.** Built-but-off costs nothing to
    switch on later.
  - Consequence of (a): the `@charlotte.edu` check is not proof of ownership, and
    "Forgot your password" means "ask the team".
- **O-2: Is 19h in scope before 9 Nov at all?** It is missing from P19's order-of-work
  table. **Recommendation: yes for Phase 6, only after 19f and 19g merge.** Phase 7 code
  is optional before the freeze.
- **O-3: Merge order.** The Phase 8 (`f1f1eea`) and Phase 13 (`1de716d`) PRs go before any
  19f PR, and Monkpeh's 19a and 19b go before or after ours (see §7). **Recommendation:**
  Phase 8 → Phase 13 → 19a → 19b → our 19f → 19c/19d/19e in Monkpeh's order → 19g → 19h.
  Our work does not depend on 19c-19e.
- **O-4: The new `UserAccount` model in Group A's `models.py`.** P19 authorises the
  field(s). I chose a new one-to-one model over Group A's `StudentProfile` (§6 J-18).
  **Recommendation: approve. Group A informed (A-1).**

---

## 5. Out of scope (the manager checks against this)

- Photo upload, image storage, Pillow resizing, Cloudinary/S3 (P19 "Recommend after the
  freeze").
- Saving the theme choice on the profile/server. Theme stays localStorage (P19 prompt 19a
  says "No model change"; it is 19a's anyway).
- The three-way Theme selector itself (19a), the nav, compass logo, six links and phone
  tab bar (19b), and the Events | Study groups switch (19b).
- Any change to 19c, 19d or 19e pages: resource detail, events, Explore and map files.
- Saved: walking time ("4 min walk"), sort by nearest, the blue "you" dot, the Cards/List
  switch, and an Events filter or saved events (favourites do not support events).
- Report: the "Near me" chip, a per-place contact name in the aside, and a real
  `issue_type` field (D-3).
- Notifications: inline Confirm / Pass it on buttons for succession rows (the existing
  banner on the club page handles them), auto-load on scroll, and push or email
  notifications.
- Profile: a working Event reminders on/off switch (A-2), editing name, username or email,
  and deleting the account.
- Study groups: changing registration, capacity or waitlist rules (Group A), a sort
  menu, and chat.
- Sign-up: the live "username available" check (P19: nice-to-have), the show-password
  eye toggle, social or SSO login, real 49er ID verification (MP §6), a custom user
  model or `AUTH_USER_MODEL` swap, and changing the global `AUTH_PASSWORD_VALIDATORS`
  (E-1).
- Sending any real email from the deployed site (O-1).
- Editing `templates/base.html`, `static/css/site.css`, `static/theme.js`,
  `_theme_toggle.html`, any other group's views, models' existing fields, seed or docs.

---

## 6. Judgement calls (each with its doc source)

| # | Decision | Source |
|---|---|---|
| J-1 | 19a-19e are done elsewhere and are not merged or reproduced here. Our work must look right before and after they land. | Caller brief. P19 "Order of work" (19f is step 6, after 1-5). |
| J-2 | New CSS goes in `static/css/redesign.css`, loaded via `extra_head`. No `site.css` or `base.html` edits. | P19 rule "templates and CSS only". 19a commit title ("tokens instead of hard-coded white text…") and 19b's ("navigation…") show both rewrite those files. `13-phase11-build-notes.md` already recorded `site.css` end-of-file conflicts between parallel branches. |
| J-3 | Read-only display context added in Group B's own views (`saved_view`, `notifications_view`, `profile`, `study_list`) counts as the template layer. Shaping lives in `*_display.py` helpers. | P19 prompt 19f/19g items need data the current context lacks (newest tip, counts, seats). The `parking_display.py` / `access_display.py` precedent (`14-`, `16-` build notes). README "Pages are Group B's". |
| J-4 | `--rd-*` aliases use `var(--<cc token>, <cc.css value>)` so 19a's tokens win once merged. | P19 prompt 19a step 2 (token values = cc.css). `cc.css` lines 2-23. |
| J-5 | Use the existing `.cc-chip` and `.cc-button` (19a retokens them) and add only new `cc-rd-` components. | `13-phase11-build-notes.md` (`a.cc-chip`, `.cc-chip[aria-current]` exist). P19 "keep existing… view names". |
| J-6 | Layout breakpoints 900px / 560px, not the nav's 720px (main) or 760px (19b). | P19 prompt 19b step 4 moves the nav break to 760px. Content layout should not depend on which nav is live. |
| J-7 | Saved includes parking. | `student_views.favorite_toggle` docstring: the Q12 hold ended, and only the Saved page's parking section was left unbuilt. `Saved.dc.html` shows a Parking chip and card. README Phase 8: "The Saved page still has no parking section." |
| J-8 | No walking time, no "you" dot, no "nearest" sort on Saved. | The server has no location. The Near Me location is browser-only (README Phase 4). P19 19f A lists "type filters and sort" without naming nearest. |
| J-9 | Replace the old "No saved buildings." / "No saved resources." assertions (`tests.py:1605-1627`) with the new empty-state texts. | These are Group B's own tests of the page P19 tells us to replace ("replace the list with a card grid"). |
| J-10 | The Report picker is progressive enhancement over D's `<select>`. No-JS behaviour is unchanged. | P19 19f B "Keep the existing form fields and POST target". README "Group D's `submit_report` and `ReportForm`". P19 19b/19c "Real links… works without JavaScript" spirit. |
| J-11 | The issue type is a visible prefix in `description`, not a new field. | `ReportForm` has only `target` and `description` (`resources/forms.py`). A field would be a Group D model change (MP §3 "D: … reports"). |
| J-12 | "Who gets this report" is generic text plus "Nothing is emailed automatically." | `Report.dc.html` aside. MP Phase 11 task 9 ("The app sends no email"). D's view passes no per-target contact. |
| J-13 | "Back to map" becomes "Back to Explore". | MP Phase 11 task 1 "Rename Map to Explore everywhere". |
| J-14 | Recent places come from localStorage, written on submit. | P19 19f B "recent places on top". No server field exists, and localStorage is the theme precedent (`theme.js`). |
| J-15 | Kind mapping: events = waitlist/event_removed/event_cancelled; clubs = club/club_removed/club_approved/president_nominated; study = session_reminder/session_invite/friend; others are All only. | `notify(` call sites (`events.py`, `clubs.py`, `announcements.py`, `friends.py`) and seed types (`seed_demo_data.py` ~1835-1871). Friends belong with Study groups per 19b's commit ("Friends on Study groups page"). |
| J-16 | GET still resets `notifications_seen_at`. The unread tint uses the previous value, carried across rail clicks by a `since` param. "Mark all as read" POSTs to set it to now. | `notifications_view` docstring and the PR #55 badge contract. P19 decision "Unread notifications keep the dot at the end of the row". |
| J-17 | The Tips rail and aside read `Tip.objects.active()` on saved places, and are never added to the bell. | P19 decision "Tips never count toward the bell". `notifications.py` (`updates_for` excludes tips; tips are their own feed). MP Phase 11 task 7. |
| J-18 | Bio and avatar color go on a **new** `UserAccount` one-to-one model, not on `StudentProfile`. | `StudentProfile.student_id` is required, unique and fabricated for seeded accounts (`models.py` docstring; MP Phase 5 task 1). The `NotificationState` docstring gives the same reason for its own model. P19 "19f add one small model field and migration" (two fields in one new model is the smallest honest form; flagged O-4). |
| J-19 | Profile includes the existing `_theme_toggle.html` unedited, flattened by CSS. 19a's selector replaces it on merge. | P19 19f D "the Theme selector from 19a". 19a is not merged (caller). Editing the partial would conflict with 19a. |
| J-20 | No camera button on the avatar. | P19 "Photo… Recommend after the freeze". P19 19f D "Do NOT add photo upload". A camera button implies upload. |
| J-21 | Keep "Test account" in 19f. In 19h, show it only for users with a `StudentProfile`. | `tests.py:1709`. Before 19h every account is a test account (`login.html` comment). After 19h, self-made accounts are real. |
| J-22 | Keep "Submissions this week", "Clubs I registered", the Friends and Report links. | Existing tests (`tests.py:1702-1760`). README Profile section. The mockup omits them, but P19 names no removal other than "Signed in as" and "Club officer". |
| J-23 | Event reminders is read-only text, not a switch. | `events.send_session_reminders` (Group A) has no opt-out, and a switch that does nothing would mislead. P19 Notes: mockup content is placeholder. Coordination A-2. |
| J-24 | "Tips on saved places" is a localStorage switch that hides the Notifications tips aside. Hidden without JS. | `Profile.dc.html` copy ("Show new tips for places you starred in the tips feed"). Only one model change is allowed (P19 rules). Precedent: the theme toggle is hidden without JS (`_theme_toggle.html`). |
| J-25 | `bio` is `CharField(max_length=160)`, not `TextField`. | P19 "max 160 characters". A CharField enforces it in the DB as well. A TextField's `max_length` is form-only. |
| J-26 | 19g keeps all filters (adds no new parameters) and never reimplements visibility or capacity rules. | `study_list` / `study_sessions_for` docstrings (Group A's helper; "never re-filters"). MP Phase 14 acceptance. |
| J-27 | The unverified banner shows on Profile and next to blocked actions, not site-wide, until 19b merges. | 19b rewrites `base.html` (caller). P19 19h "show a banner with Resend email" sets no location. |
| J-28 | Accounts not made through sign-up are treated as verified, and get a lazily created `UserAccount`. | P19 19h "Keep seeded demo users working (mark them email_verified=True)". Seed runs after migrate on every deploy (`docs/pipeline/group-e/README.md`: `build.sh` runs `seed_demo`), so a backfill alone misses users seeded later. |
| J-29 | Campus ID uses `select_for_update` on the max row plus a unique constraint plus one retry. | P19 19h wording, verbatim. |
| J-30 | The 10-character minimum is applied in the sign-up form, and global `AUTH_PASSWORD_VALIDATORS` is left alone. | `settings.py` is shared (Group E deployment, MP §3). P19 lists the four validators. E-1 asks E to raise the global minimum. |
| J-31 | Keep Group D's demo-account line on the log in page as fine print. | `StudentLoginView` docstring ("the team has chosen not to revisit it"). README "Sign in". Removing it is D's call. |
| J-32 | Log in and sign-up keep the site nav (the mockups show a bare top bar). | Avoids a `base.html` block that 19b would conflict with (J-2). |
| J-33 | Email features are built behind `CAMPUS_EMAIL_VERIFICATION` (default off), with no SMTP settings. | MP §7 "Email of any kind" out of scope vs P19 19h. Routed to the owner as O-1. |
| J-34 | Login rate limiting wraps D's view in `campus_compass/urls.py` and does not edit the class. | P19 19h "Rate-limit sign-up and login… small cache-based counter". MP §3 (D owns rate limiting) → D-1/D-2. P19 "no new dependencies" rules out django-ratelimit. |
| J-35 | The username rule applies to sign-up only. Seeded `test-0001`-style names keep working. | P19 19h username rule. Seed usernames contain "-" (`seed_demo.py` `TEST_USERS`). |
| J-36 | Log in page wording "Log in" (mockup). Other pages' "Sign in" links are not renamed. | P19 19h "Match the 'Log in' and 'Create your account' boards". Renaming site-wide is outside 19h. |

---

## 7. Merge-order risks with Monkpeh's 19a to 19e

Our files compared with what each Monkpeh branch is known (from its commit title and P19
prompt) to change:

| File | 19a | 19b | 19c | 19d | 19e | Ours | Risk / resolution |
|---|---|---|---|---|---|---|---|
| `templates/base.html` | head script, maybe tokens | nav rewrite | — | — | — | **not edited** | None from us. After 19b: confirm `extra_head` / `extra_body` blocks survive. Phase 7's site-wide banner is a one-line follow-up then. |
| `static/css/site.css` | tokens, `#fff` → accent-ink | nav CSS | likely | likely | likely | **not edited** | None from us. Their mutual conflicts are theirs. |
| `static/css/redesign.css` | — | — | — | — | — | new | None. After 19a: optionally delete fallbacks that 19a now defines (U-1). |
| `static/theme.js`, `_theme_toggle.html` | rewritten (3-way) | — | — | — | — | **not edited** | None. Profile picks up 19a's selector through the include. Check the flatten CSS still fits (screenshot). |
| `resources/templates/resources/profile.html` | adds Theme selector (P19 19a step 6) | may move Friends/Study links | — | — | — | **rewritten** | **Conflict certain.** Resolve by taking ours, then making sure 19a's selector markup lives in `_theme_toggle.html` (or moving it there). Keep the include line. Re-run `test_phase11_ui` and `test_phase19f_profile`. Merging 19a before our 19f is easier: rebase ours, re-include. |
| `resources/templates/resources/study.html` | — | adds the Events / Study groups switch and Friends | — | — | — | filter form and list replaced; header lines untouched | **Conflict likely but small.** 19b's hunks sit in the header and ours in the form/list. If git still conflicts, keep 19b's header and our body. |
| `resources/templates/resources/events.html` | — | adds switch | — | rewritten | — | not touched | None. |
| `resources/templates/resources/notifications.html`, `saved.html`, `report_form.html` | maybe `#fff` fixes in CSS only | — | — | — | — | rewritten | Low. If 19a touched them, take ours and re-check tokens. |
| `templates/registration/login.html` | maybe tokens | maybe nav | — | — | — | rewritten (Phase 6) | Low/medium. Take ours. |
| `resources/student_views.py` | Profile selector? ("No model change") | — | resource detail context | — | — | `saved_view`, `profile`, `notifications_view`, new views | Import-block conflict only (trivial). Function bodies are disjoint from 19c's `_render_resource`. |
| `resources/event_views.py` | — | maybe | — | `events_list` | — | `study_list` context only | Low. Disjoint functions. |
| `resources/urls.py`, `campus_compass/urls.py` | — | Clubs home route? | maybe `?tab=` (no route) | — | — | add `profile/intro/`, `notifications/read/`, `signup/`, verify, reset; wrap login | Low. Additive lines. Keep alphabetical-by-feature placement next to related routes to avoid adjacent-line conflicts. |
| `resources/models.py` + migrations | — (prompt: no model change) | Phase 18 task 7 (no model) | — | — | — | `UserAccount`, `0024`, `0025` | Low with Monkpeh. Medium with Group A or C branches (R-3). |
| `static/resources/map.js`, `map.css`, `map.html`, `resource_detail.html`, `building_detail.html` | tokens | — | detail rewrite | — | Explore rewrite | **not touched by 19f/19g** (Phase 7 adds one include line to both detail pages, behind a flag) | Phases 8 and 13 on this branch **do** touch these. Monkpeh's 19c and 19e will conflict with them, whoever merges second. Not caused by this plan. Flag to the owner with O-3. Phase 7's banner include is tiny and goes in last. |

**Order to merge** (O-3): Phase 8 → Phase 13 → 19a → 19b → 19f (four commits) → 19c,
19d, 19e (Monkpeh) → 19g → 19h-1 → 19h-2. If the owner merges our 19f before 19a and 19b,
everything still works: tokens fall back, the old toggle and the old nav show. The only
consequence is the `profile.html` conflict landing on Monkpeh's side.

---

## 8. Coordination requests

| ID | To | Request | Blocking? |
|---|---|---|---|
| A-1 | Group A (models owner, MP §3) | FYI and acknowledgement: a new `UserAccount` one-to-one model in `resources/models.py` (19f: `bio`, `avatar_color`; 19h: `campus_id`, `middle_name`, `email_verified`) with migrations 0024 and 0025, plus its admin registration. Tell us if you prefer these on `StudentProfile` (that would need `student_id` to become optional). | No. P19 authorises it. |
| A-2 | Group A | If the "Event reminders" switch should work, `send_session_reminders` needs to read a per-user preference (a field on `UserAccount` or yours). Until then the Profile row is read-only text. | No |
| A-3 | Group A (auth, MP Phase 5 task 1) | FYI: 19h adds self-service sign-up on Django's built-in auth (no user model swap) in `resources/accounts.py`, `account_forms.py` and `account_views.py`. | No |
| D-1 | Group D (login view, rate limiting) | FYI and veto: the login route in `campus_compass/urls.py` is wrapped with `limit_login(StudentLoginView.as_view())`, with the same path and name and your class untouched. The log in template copy changes, and your demo-accounts line is kept as fine print. | No |
| D-2 | Group D | FYI: per-IP auth throttling lives in a new `resources/auth_rate_limit.py`, separate from your 25-per-week `rate_limit.py`, which is unchanged. Tell us if you'd rather own it. | No |
| D-3 | Group D | Optional: a real `issue_type` on `Report` / `ReportForm` (Closed or broken / Wrong information / Safety or access) and a per-target contact in `submit_report`'s context. Until then the picker prefixes the description. | No |
| E-1 | Group E (settings, deployment) | (1) Optionally add `CAMPUS_EMAIL_DOMAINS` and `CAMPUS_EMAIL_VERIFICATION=False` to `settings.py` / `.env.example`; the code already reads both with defaults. (2) Only if the owner approves O-1: `EMAIL_BACKEND` and SMTP secrets on Render. (3) Optionally raise the global `MinimumLengthValidator` to 10. (4) Confirm the client-IP header on Render (U-2) and `WEB_CONCURRENCY` (R-5). | No (Phase 7 stays off) |
| C-1 | Group C (seed) | None required: seeded users get a `UserAccount` lazily. Optional: seed a few demo bios and colors in `seed_demo --full`. | No |
| M-1 | Monkpeh (Group B, 19a-19e) | Keep `{% block extra_head %}` / `{% block extra_body %}` in `base.html`. Keep `_theme_toggle.html` as the Profile theme slot (or tell us its new name). Tell us whether 19a defines the cc.css `-bg`/`-line` tints so we can drop fallbacks. | No |
| O-1 to O-4 | Owner | §4.3 | O-1 blocks enabling Phase 7 only |

---

## 9. One-pass task order for the coder

1. Read: this file, `docs/redesign/PHASE19_PLAN.md` (rules + prompts 19f/19g/19h),
   `docs/redesign/cc.css`, then each mockup named in the phase. Read
   `resources/student_views.py`, `notifications.py`, `favorites.py`, `tips.py`
   (`active`, `latest_signals`), `access_display.py`, `parking_display.py`,
   `event_views.study_list`, `events.study_sessions_for`, `forms.ReportForm`,
   `views.submit_report`, `StudentLoginView`. Run the baseline suite and note the 4
   known failures.
2. Phase 1: `redesign.css` → `saved_display.py` → `saved_view` → `saved.html` →
   `saved-map.js` → tests (new file and `tests.py` lines 1605-1627) → suite → four
   screenshots → commit "Phase 19f A: Saved cards".
3. Phase 2: `report_form.html` → `report-picker.js` → tests → suite → screenshots (JS on
   and off) → commit "Phase 19f B: Report place picker".
4. Phase 3: `notification_display.py` → `notifications_view` (`previous_seen_at`, `since`,
   `kind`, tips) → `notifications_mark_read` and URL → `notifications.html` → tests
   (re-run the existing notification tests) → suite → screenshots → commit "Phase 19f C:
   Notifications rail".
5. Phase 4: `UserAccount` (bio, avatar_color) → `0024_useraccount` → admin →
   `ProfileIntroForm` → `profile_display.py` → `profile` / `_profile_context` /
   `profile_intro` and URL → `profile.html` → `profile-prefs.js` (also wired into
   `notifications.html`) → tests → `makemigrations --check` → suite → screenshots →
   commit "Phase 19f D: Profile intro, avatar color, settings, My events".
6. Write `docs/pipeline/group-b/18-phase19f-build-notes.md` (the house format of 16-) and
   add a short "Phase 19f" section to the Group B README.
7. Phase 5: `study_display.py` → `study_list` context → `_session_card.html` and
   `study.html` (header lines untouched) → tests (query count) → suite → screenshots →
   commit "Phase 19g: Study groups cards".
8. **Checkpoint:** if the date is past 5 Nov, stop here (R-4).
9. Phase 6: `UserAccount` fields → `0025` (AddField null → RunPython backfill →
   AlterField) → `accounts.py` → `account_forms.py` → `auth_rate_limit.py` → `signup`
   view and URL → login wrap in `campus_compass/urls.py` → `signup.html`, `login.html`,
   `rate_limited.html` → profile Campus Compass ID and the "Test account" condition →
   tests (new file and the two login-copy tests in `tests.py`; Postgres-only concurrency
   test with skipif) → suite → screenshots → commit "Phase 19h-1: self-service sign-up
   and log in".
10. Phase 7: token, verify and resend views and URLs → `verified_email_required` on the
    four Group B views → `_verify_banner.html` and the `account_extras` filter → includes
    → password reset routes and templates → tests with
    `override_settings(CAMPUS_EMAIL_VERIFICATION=True)` → suite → commit "Phase 19h-2:
    email verification and reset (off by default)".
11. Update the build notes and README with the 19g and 19h sections, and list the
    coordination IDs from §8 that are still open.

---

## Handoff note to the coder

Start at **Phase 1 (19f A)**, task 1, on `group-b/phase-19f`. Read this file first,
then `docs/redesign/PHASE19_PLAN.md` and `docs/redesign/cc.css`, then `Saved.dc.html`.
The master plan `docs/pipeline/shared/01-plan.md` is background only. Phase 19 is not in
it, except that feature freeze is 9 Nov and email is out of scope.

The single most important thing: **do not touch `templates/base.html` or
`static/css/site.css`** (and do not edit `theme.js` / `_theme_toggle.html`). Monkpeh's
unmerged 19a and 19b rewrite those files. Every new colour goes through a `--rd-*`
alias that falls back to the cc.css value, so the pages look right now and keep looking
right when 19a's tokens land.
