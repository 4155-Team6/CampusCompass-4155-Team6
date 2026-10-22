# Group B: Phase 18 tasks 8, 9 and 10 (club page, Manage tab, showtimes)

Written 2026-10-22 on branch `group-b/phase-18-task-7-9`, which is at the same commit as
`origin/main` `da6fb56`. That commit includes the Phase 19a to 19f redesign and Phase 18
task 7. The owner asked for questions to be answered from the docs instead of asked.
Section 7 lists every judgement call with the document it came from.

> **Note for the coder (master plan section 15, copied as required).** UI work is built
> against the design reference in `docs/design/<area>/design-spec.md`. Open the listed
> pictures before writing templates, use the existing CSS variables and components, and
> compare screenshots at 390x844 and 1280x800 against the reference before reporting
> done. If the design changes, re-export into `docs/design/clubs/` in the same pull
> request.
>
> **Pictures for these tasks:**
> - Task 8: `docs/design/clubs/screens/club-page-desktop.png`, `docs/design/clubs/screens/club-page-phone.png`
> - Task 9: `docs/design/clubs/screens/club-manage-officer-desktop.png`
> - Static versions for measuring: `docs/design/clubs/html/club-page-desktop.html`,
>   `club-page-phone.html` and `club-manage-officer-desktop.html`. The mockups are
>   900x700 (desktop) and 390x844 (phone), drawn at 2x. Never copy their markup.
> - Task 10 has no reference picture. Build it inside the Phase 19c resource page
>   (`resources/templates/resources/resource_detail.html`) with that page's components.

---

## 1. Project summary

This is a Group B sub-plan for master-plan Phase 18, tasks 8, 9 and 10 ("Clubs discovery,
club page and Manage tab", Revision 3.1 addendum, section 14). Task 8 rebuilds each club's
page. It gets a green header with the club's name and a join button, and tabs for
Overview, Events, Members, Announcements and Manage. On computers a column of club facts
stays fixed on the left; on phones it folds into a "Club info" row. Task 9 is the Manage
tab. Club leaders use it to edit the club's details, run its events, handle members and
join requests, and post announcements. Only the President can hand over the presidency.
Each leader sees only the parts their role allows, and the server refuses anything their
role does not allow. The master plan gives task 9 to Group D, but the owner asked Group B
to build it on this branch. Task 10 adds the coming week's film showtimes to the Student
Union Theater's page.

Tech stack: per `docs/pipeline/shared/01-plan.md`, no changes. No new dependencies. No
migrations (section 7, J-12).

---

## 2. What exists today (audit)

### 2.1 Interfaces from other groups (all merged on `main`)

| Thing | Where | State |
|---|---|---|
| `Club.category` (11 choices), `description`, `contact_email`, `meeting_info` | `resources/models.py` `Club` (Group A, task 1) | Done. `Club.clean()` checks `contact_email` with `contact_email_problem`. |
| Officer gains `can_edit_club_info`; Treasurer keeps it | `resources/clubs.py` `DEFAULT_CLUB_ROLES`, migration 0021 (Group A, task 2) | Done. |
| `user_can_edit_club_info(user, club)` | `resources/clubs.py` | Done but **unused**. Nothing in the app lets anyone edit club info. |
| `featured_clubs` | `resources/club_discovery.py` (task 3) | Done. The Clubs home uses it (task 7, merged). |
| `Event.resource` + `upcoming_events_at_resource` | models, `resources/events.py` (task 4) | Done. Shown on the resource page's "Events here" tab. |
| `Screening(resource, title, rating, runtime_minutes, synopsis, start_time)`, ordered by `start_time, title`, related name `resource.screenings` | `resources/models.py` (task 5) | Done, admin only, **no UI**. `seed_demo --full` loads 42 showtimes (14 days x 3) at "Student Union Theater" (category "Entertainment", icon_key `movie`). |
| `user_has_club_permission(user, club, flag)`, with a President fallback for the two member flags | `resources/clubs.py` (Group D) | Done. |
| `user_can_post_events` | `resources/clubs.py` | Done. |
| `user_can_post_announcements`, `post_announcement`, `visible_announcements_for` | `resources/announcements.py` (Phase 17) | Done. |
| `add_member`, `approve_join_request`, `decline_join_request`, `remove_member`, `transfer_presidency`, `leave_club`, nomination functions | `resources/clubs.py` | Done. There is **no** function to change a member's role and **no** way to archive a club (`Club.Status` is only pending, approved or rejected). |
| `cancel_event`, `user_can_manage_event` | `resources/events.py` | Done. |

### 2.2 Views and routes

| Action | URL name | View | Permission check | What a signed-in user **without** the permission gets today |
|---|---|---|---|---|
| Club page | `club_detail` | `views.club_detail` (D) | none (it is a page) | 200; a pending or rejected club is 404 for everyone |
| Post announcement | `club_post_announcement` | `views.club_post_announcement` (D) | inside `post_announcement` | **302** back to the club page with an error message |
| Add member | `club_add_member` | `views.club_add_member` (D) | inside `add_member` | **302** + message |
| Approve request | `club_approve_member` | `views.club_approve_member` (D) | inside `approve_join_request` | **302** + message |
| Decline request | `club_decline_member` | `views.club_decline_member` (D) | inside `decline_join_request` | **302** + message |
| Remove member | `club_remove_member` | `views.club_remove_member` (D) | inside `remove_member` (removing yourself counts as leaving) | **302** + message |
| Transfer page | `club_transfer` | `club_pages.club_transfer` (B) | rank 1 | **403** (already right) |
| Transfer submit | `club_transfer_submit` | `views.club_transfer_submit` (D) | inside `transfer_presidency` | **302** + message |
| New event | `event_create` | `event_views.event_create` (B) | `user_can_post_events` | **403** (already right) |
| Edit event | `event_edit` | `event_views.event_edit` (B) | `user_can_manage_event` | **403** (already right) |
| Cancel event | `event_cancel` | `event_views.event_cancel` (B) | inside `cancel_event` | **302** + message |
| Edit club info | none | none | none | **does not exist** |

Every one of these already sends a signed-out visitor to the login page and returns 404
for a club that is not approved. That stays.

### 2.3 Templates and CSS

- `resources/templates/resources/club_detail.html` is still the single-column Phase 6
  page. It has an h1, the member count, Officers, Announcements, a Members roster for
  active members and the join controls. Below those is a `<section id="manage">` with a
  Post an event link, the announcement form, Pending requests with Approve and Decline,
  Add member, and a Transfer presidency link. None of the Phase 18 layout exists: no
  header strip, tabs, sidebar, Club info row, club info form, list of events to manage,
  role note or danger zone.
- `resources/templatetags/club_extras.py` (B) has the filters `active_member_count`,
  `can_post_events`, `can_post_announcements`, `officers` (ranks 1-4, shown to everyone),
  `is_active_member` and `roster` (all active members, shown only to active members).
- `resources/club_pages.py` (B): `_spots_text(event, registered)` and
  `_event_place(event)` already produce the lines the design wants: "Open to everyone",
  "N spots left" or "Full, waitlist open", and the resource name or the building plus
  location detail.
- `static/css/site.css` has these 19a tokens: `--accent`, `--accent-bg`, `--accent-ink`,
  `--uncc-gold`, `--surface`, `--surface-2`, `--line`, `--line-strong`, `--ink*` and
  `--warn`. It also has these components:
  - `.cc-card`
  - `.cc-button` (+ `--quiet`, `--small`)
  - `.cc-pill` (+ `--mute`, `--warn`, `--acc`)
  - `.cc-subtabs`, the 19c tabs, which become a segmented control on phones
  - `.cc-subtab-long` / `.cc-subtab-short`
  - `.cc-datebox`, `.cc-event-row(s)`, `.cc-kv`, `.cc-label`, `.cc-empty`, `.cc-form`,
    `.cc-banner`, `.cc-visually-hidden`
  - `.cc-feature-strip` / `.cc-feature-logo` from the Clubs home

  `.cc-nav` is `position: sticky; top: 0`. The desktop/phone breakpoint is 760px
  (`max-width: 759px`).
- `templates/base.html` highlights the Clubs nav item only on `club_list`, not on a club
  page.
- Resource page (19c): `student_views._render_resource` calls
  `resource_page.build_resource_page(...)`. The template has the header, then the Active
  tips card, then a tab card beside a side column. The tabs are real links
  (`?tab=overview|hours|events|reports`) and work without JS.

### 2.4 Existing tests that pin behaviour the redesign must keep

These come from Group B's Phase 6 section of `resources/tests.py` and from
`test_club_membership.py`, `test_club_succession.py`, `test_phase17_announcements.py` and
`test_phase7_events_ui.py`:

- Every page test fetches the plain `/clubs/<id>/` URL and expects Manage content in it.
  `_p6_manage()` slices that content from `id="manage"` to the **first** `</section>`
  after it.
- Exact markup: `<button type="submit" class="cc-button">Request to join</button>` and
  `<button type="submit" class="cc-button cc-button--quiet">Withdraw request</button>`.
- Text: "Sign in to join", "Join request pending", "You're President" / "You're Member",
  "No pending requests.", "Pending requests", "Awaiting a new president" (the succession
  banner), "1 member".
- Signed out: no `<form` anywhere inside `<main>` and no `id="manage"`.
- Non-members see officer names, but plain members' names and every username stay hidden.
  There is no link containing `/clubs/<id>/members/` inside `<main>`.
- The Vice President's page has exactly one `>Remove</button>`, on the plain member's row.
- The President's page links to `club_transfer`. The Vice President's does not.
- No `<select` anywhere on the club page (`test_club_pages_have_no_role_picker...`).
- Profile links to `/clubs/<id>/#manage`, and that link must keep opening Manage.
- `/clubs/<id>/members/` redirects to `/clubs/<id>/#manage`.

Four of these must change on purpose (section 5.4). Everything else must pass unchanged.

---

## 3. Gaps, per task

**Task 8 (club page).** All the visual work is missing:
- The full-width green header strip: logo tile, category, name, meta line and one action
  that depends on the viewer's state.
- The tab bar.
- On desktop, a 250px left sidebar that stays in place (Quick facts, Officers, Members
  preview).
- On phones, the collapsible "Club info" row.
- Overview: pinned announcement, upcoming events with Register or Join waitlist, About.
- The Events, Members and Announcements tabs.
- The design spec's "States to build": no events, a full event, a cancelled event, a past
  event, and a pending club that only its submitter can see.
- The Clubs nav highlight on a club page.

**Task 9 (Manage tab).** Missing:
- The club info form and its server action (nothing uses `user_can_edit_club_info` yet).
- An events list ("Events you can manage" with registrations, Edit, Cancel, New event).
- The danger zone.
- The "Your role" card, the section nav and the note about hidden sections.
- Gating per section that hides a section rather than greying it out.
- The phone accordion.
- A **403** instead of "302 with a message" on six existing actions.
- One test per flag.

Already there and reused unchanged: the announcement form and `post_announcement`, Add
member, Approve, Decline, Remove, the transfer page with `transfer_presidency`, and the
event create and edit pages.

**Task 10 (showtimes).** No UI reads `Screening` yet. Missing: a read-only helper, a
"Showtimes" section on the resource page, and tests.

---

## 4. Role and flag matrix (task 9)

The default roles come from `DEFAULT_CLUB_ROLES` in `resources/clubs.py`. "Shown" means the
section is in the HTML at all. A hidden section is not rendered at all (design spec: "Hide,
do not grey out").

| Manage section (HTML id) | Gate | President | Vice President | Officer | Treasurer | Member | Signed out / non-member |
|---|---|---|---|---|---|---|---|
| Club info (`manage-info`) | `can_edit_club_info` | shown | shown | shown | shown | - | - |
| Events (`manage-events`) | `can_post_events` | shown | shown | shown | - | - | - |
| Members (`manage-members`) | `can_manage_members` | shown | shown | - | - | - | - |
| Join requests (`manage-requests`) | `can_approve_members` | shown | shown | - | - | - | - |
| Announcements (`manage-announcements`) | `can_post_announcements` | shown | shown | shown | - | - | - |
| Danger zone (`manage-danger`) | active membership with role rank 1 (not a flag) | shown | - | - | - | - | - |
| **Manage tab itself** (`manage`) | any of the six rows above, and the club is approved | shown | shown | shown | shown | - | - |

Flags are always read through `user_has_club_permission`. A custom role with a flag
switched on in the admin therefore gets that section, and the President fallback for the
two member flags keeps working. The code never compares role titles.

Server actions after this work (signed-in user, approved club):

| Action | URL name | Gate | Without the gate | Notes |
|---|---|---|---|---|
| Save club info (new) | `club_edit_info` | `can_edit_club_info` | 403 | new |
| New event (GET and POST) | `event_create` | `can_post_events` | 403 | unchanged |
| Edit event | `event_edit` | `user_can_manage_event` | 403 | unchanged |
| Cancel event | `event_cancel` | `user_can_manage_event` | 403 for a club event | was 302; study sessions unchanged (J-9) |
| Add member | `club_add_member` | `can_manage_members` | 403 | was 302 |
| Remove member | `club_remove_member` | `can_manage_members` | 403 | was 302; removing **yourself** stays allowed (it is D's "leave" path) |
| Approve request | `club_approve_member` | `can_approve_members` | 403 | was 302 |
| Decline request | `club_decline_member` | `can_approve_members` | 403 | was 302 |
| Post announcement | `club_post_announcement` | `can_post_announcements` | 403 | was 302 |
| Transfer page | `club_transfer` | rank 1 | 403 | unchanged |
| Transfer submit | `club_transfer_submit` | rank 1 | 403 | was 302 |

Every one of these views runs its checks in this order:
1. Signed out: redirect to login (unchanged).
2. Club not approved: 404 (unchanged).
3. Gate fails: `raise PermissionDenied` (403). This happens **before any read of the
   target and before any write**.
4. The existing method check and action.

Refusals raised inside D's functions still come back as 302 with a message, as today. Two
examples are "already a member" and "cannot remove the president".

---

## 5. Phased breakdown

There are three phases, one per task, in this order. Building task 9's server part first
is tempting, but the Manage tab lives inside the new page, so the page comes first. Each
phase ends with a working page the owner can open.

### Phase A: Club page (task 8)

**Goal:** the club page looks and behaves like `club-page-desktop.png` and
`club-page-phone.png`. The old Manage section moves, unchanged, into a Manage tab.

**Deliverable:** `/clubs/<id>/` with the header strip, the tabs, the sidebar / Club info
row and all five tab panels. At the end of this phase the Manage panel still holds the
existing Phase 6 content (announcement form, Pending requests, Add member, Transfer link).
It is restyled only enough to sit in the panel.

**Tasks** (strict order; 3 can run in parallel with 2)

1. **New presentation module `resources/club_page.py`** (Group B, read-only, like
   `resource_page.py`). No writes and no model changes. Phase B task 1's helper
   `clubs.user_is_club_president` is needed here, so add it to `resources/clubs.py` at
   the start of this step (as specified in Phase B task 1). Functions:
   - `logo_letter(club)`: the first character of `club.name` for which `str.isalnum()`
     is true, upper-cased, or `"?"` if there is none.
   - `header_meta(club, member_count)`: `"1 member"` or `"N members"`. Append
     `" · " + club.meeting_info` when `meeting_info` is not blank.
   - `club_events(viewer, club, now)` returns `{"upcoming": [...], "past": [...],
     "upcoming_count": int}`.
     - Upcoming: `visible_events_for(viewer).filter(club=club, end_time__gt=now)
       .exclude(status=Event.Status.ARCHIVED)`, with `select_related("building",
       "resource")`, ordered by `start_time, id`, at most 20.
     - Past: the same base with `end_time__lte=now`, ordered by `-start_time`, at most 5.
     - `upcoming_count`: the number of upcoming rows whose status is `active`.
     - Each row is a dict: `event`, `place` (`club_pages._event_place`), `spots`
       (`club_pages._spots_text`) and `state`.
     - Queries: **one** grouped `EventRegistration` query for the registered and
       waitlisted counts of all listed events, and **one** more for the viewer's own
       registrations.
     - `state` is the first of these that applies:

       | `state` | When |
       |---|---|
       | `"cancelled"` | status is cancelled |
       | `"past"` | `end_time <= now` |
       | `"registered"` | the viewer has a `registered` row |
       | `"waitlisted"` | the viewer has a `waitlisted` row |
       | `"register"` | capacity is null, or registered < capacity |
       | `"waitlist"` | registered >= capacity and waitlisted < `waitlist_cap` |
       | `"full"` | anything else |
   - `pinned_announcement(announcements)`: the first item with `pinned=True`, or None.
   - `new_announcement_count(announcements, now)`: the number created in the last 7 days
     (`NEW_ANNOUNCEMENT_DAYS = 7`). See J-6.
   - `members_preview(club, viewer)`: for an active member of the club, the first 3 rows
     of `club_extras.roster(club)` and `more = count - 3` (never negative). For anyone
     else, `None`, because names are for members only (J-5).
   - `manage_flags(user, club)`: a dict with
     - `can_edit_info`, `can_post_events`, `can_manage_members`, `can_approve_members`,
       `can_post_announcements`, each through `user_has_club_permission` or its existing
       wrappers;
     - `is_president`, from `clubs.user_is_club_president`;
     - `any`: true when any of the six above is true **and** `club.status == APPROVED`.
   - `build_club_page(club, viewer, *, announcements, member_count, now=None)` returns
     everything above in one dict for the template.
2. **D's view `club_detail` in `resources/views.py`.** Keep the edit minimal. Nothing
   changes in behaviour except the pending-club state.
   - Move the context dict into `_club_page_context(request, club, **extra)`. Add
     `context.update(build_club_page(...))` and `"is_pending": club.status == PENDING`,
     and pass `extra` through. Phase B uses `extra` for a bound club info form and for
     `initial_tab`. `club_detail` becomes: look up the club, then render it with
     `_club_page_context`.
   - Lookup: approved clubs for everyone. Also return a **pending** club when
     `request.user.is_authenticated and club.submitted_by_id == request.user.id`.
     A rejected club stays 404 for everyone. Use `Q` (import from `django.db.models`).
     See J-7.
3. **Nav highlight.** In `templates/base.html`, give both the `.cc-nav` and the
   `.cc-tabbar` Clubs links `aria-current="page"` when
   `current == "club_list" or current == "club_detail"`. Nothing else in base.html
   changes.
4. **Rewrite the template `resources/templates/resources/club_detail.html`.** Update its
   header comment. Set `{% block body_class %}cc-content cc-club-body{% endblock %}` and
   make the outer element `<section class="cc-page cc-club">`. Structure, top to bottom:
   - **Succession banner.** `{% include "resources/_succession_banner.html" %}`, the
     unchanged partial, above the header so the "Awaiting a new president" tests still
     pass.
   - **Pending banner** when `is_pending`: a `.cc-banner` reading "Waiting for approval.
     Only you can see this page until a site admin approves the club." A pending page has
     no join controls, no Manage tab and no Register buttons.
   - **Header** `<header class="cc-club-head">`. It holds the logo tile (`logo_letter`,
     `aria-hidden="true"`), the category label in small caps
     (`club.get_category_display`), the club name in `<h1>`, and the meta line
     (`header_meta`). The action area follows:

     | Viewer | Action |
     |---|---|
     | signed out | `<a class="cc-button" href="{% url 'login' %}?next={{ request.path\|urlencode }}">Sign in to join</a>` |
     | no membership, or removed | the existing join form with exactly `<button type="submit" class="cc-button">Request to join</button>` |
     | requested | a pill reading "Join request pending", plus the existing withdraw form with exactly `<button type="submit" class="cc-button cc-button--quiet">Withdraw request</button>` |
     | active | a pill reading "You're {{ membership.role.title\|default:'a member' }}", plus a `<details class="cc-club-menu">` whose `<summary>` is labelled "Membership options" (drawn as a 44px "..." button) and contains `<a href="{% url 'club_leave_confirm' club.pk %}">Leave club</a>` |

     Style every header button through `.cc-club-head .cc-button` (white surface, accent
     text) so the class attributes stay exactly as above.
   - **Tab bar** `<nav class="cc-subtabs cc-subtabs--line cc-club-tabs" aria-label="Club sections">`
     with real anchors:
     - `#overview` "Overview".
     - `#events` "Events", with a `.cc-pill--mute` count (`upcoming_count`; left out
       when it is 0).
     - `#members` "Members", with a count pill (the active-member count).
     - `#announcements`, labelled
       `<span class="cc-subtab-long">Announcements</span><span class="cc-subtab-short">News</span>`,
       with a `.cc-count cc-count--warn` badge holding `new_announcement_count` and
       visually hidden text " new". The badge is left out when the count is 0.
     - `#manage` "Manage", only when `manage.any`, pushed to the right on desktop.

     The tabs do not use `?tab=` (J-1).
   - **Layout** `<div class="cc-club-layout">`: the sidebar, then the panels.
   - **Sidebar** `<aside class="cc-club-aside" aria-label="Club info">` containing one
     `<details class="cc-club-info" open>`:
     - `<summary>`: the label "Club info", the line "Officers · Quick facts · Members N",
       and a chevron. The summary is hidden at >= 760px.
     - "Quick facts" card (`.cc-card`, with a `.cc-label` heading and two-column rows):
       Category; Meets (`meeting_info`, or "Not listed"); Contact (a `mailto:` link of
       `contact_email` when set, or "Not listed"); Members (the count). See J-4.
     - "Officers" card: `club|officers` rows showing the name
       (`get_full_name|default:username`, as today) and the role title, or "No officers
       yet." when there are none.
     - "Members · N" card. Active members see the `members_preview` names (full name,
       falling back to username), "+ N more" when more > 0, and a "View all" link to
       `#members`. Never link to `/clubs/<id>/members/`. Everyone else sees only
       "Members · N" and the line "Only members can see who is in the club."
   - **Panels.** Each is a `<section class="cc-club-panel" id="..." aria-labelledby="...-tab">`
     with a visually hidden `<h2>` (Overview, Events, Members, Announcements, Manage).
     - `overview`:
       - The pinned announcement card: a `.cc-label` "Pinned announcement" in `--warn`,
         then the title and body. On phones the label is "Pinned", only the title shows,
         and CSS hides the body.
       - The "Upcoming events" card: an "All events" link to `#events` ("See all N" on
         phones, via the long/short spans), then the first 3 upcoming rows
         (`_club_event_row.html`, below), or "No upcoming events".
       - The "About" card: `club.description` with `linebreaksbr`, or "No description
         yet."
     - `events`: every upcoming row, then a "Past events" heading and the past rows when
       there are any. Show "No upcoming events" when there are none.
     - `members`: the "Officers" list (public). Active members also see the full roster
       (`club|roster`: full name, username in `.cc-muted`, role title or "Member").
       Everyone else sees "Only members can see the full member list." **No Remove
       buttons here.** They live only in Manage.
     - `announcements`: every row of `announcements`, with the title, a "Pinned" pill, a
       "Members only" pill when `audience == "members"`, the date (`M j`) and the body.
       Show "No announcements yet." when there are none.
     - `manage`, only when `manage.any`. In this phase it holds the existing Phase 6
       manage content, moved in as-is and wrapped in
       `<section id="manage" class="cc-club-panel">`. **Inside it use only `<div>` and
       `<details>`, never a nested `<section>`,** so `_p6_manage()` keeps slicing the
       whole panel.
   - **New partial `resources/templates/resources/_club_event_row.html`.** It shows a
     `.cc-datebox` (month `M` upper-case and day `j`), then the title linking to
     `event_detail`, then the line `g:i A · place · spots`, then an action. When
     `state == "cancelled"` the title is wrapped in `<s>` and followed by a
     `.cc-pill--warn` "Cancelled" badge. Action by state:

     | `state` | Action |
     |---|---|
     | `register` | a form that POSTs to `event_register`, with `<button type="submit" class="cc-button">Register</button>` |
     | `waitlist` | the same form with `cc-button cc-button--quiet`, labelled "Join waitlist" (short label "Waitlist" on phones) |
     | `registered` | a pill reading "Registered" |
     | `waitlisted` | a pill reading "On the waitlist" |
     | `full` | the text "Full" |
     | `cancelled`, `past` | nothing |

     **Signed out:** for `register` and `waitlist`, render
     `<a class="cc-button" href="login?next=<club page>">` with the same label instead of
     a form, so there is no `<form>` in `<main>` for signed-out visitors. On a pending
     club no action renders at all.
5. **New script `static/resources/club_page.js`.** No library. Load it with `defer` from
   the template's `extra_head`. About 80 lines, wrapped in an IIFE like `static/clubs.js`.
   - **Tabs.** Panel ids match the tab hrefs. On load, pick the active tab in this order:
     1. the hash, if it equals a panel id;
     2. `manage`, if the hash starts with `manage-`, and scroll that section into view;
     3. `data-initial-tab` on `.cc-club-layout`, if set (Phase B);
     4. otherwise `overview`.

     Showing a tab does three things: it sets `hidden` on every other panel, moves
     `aria-current="page"` to that tab's link, and sets `data-tab="<id>"` on
     `.cc-club-layout`. Clicking a tab link calls `preventDefault`, runs
     `history.replaceState(null, "", "#" + id)` and shows the tab without scrolling. Also
     listen to `hashchange`. With JS off, every panel shows stacked and the anchors jump
     (J-1).
   - **Club info row.** On load, remove `open` from `.cc-club-info` when
     `matchMedia("(max-width: 759px)")` matches.
   - **Reduced motion.** Every `scrollIntoView` uses `behavior: "auto"` when
     `prefers-reduced-motion: reduce` matches, else `"smooth"`.
6. **CSS in `static/css/site.css`.** Add one new block headed
   `/* ---- Club page (Phase 18 tasks 8-9), docs/design/clubs/ ---- */`. Use tokens only.
   Add one new token, `--uncc-gold-ink: #1b1c1a;`, in `:root` only (it does not change
   with the theme), for the letter on the gold tile (J-11). Rules:
   - **Full bleed.** `.cc-club-body main { padding: 0; }` and
     `.cc-page.cc-club { max-width: none; }`, so the strip and the tab bar run edge to
     edge. Pad the inner content 24px on desktop and 16px on phones, with a centred
     content width of at most 72rem.
   - **Header.**
     - `.cc-club-head`: background `--accent`, color `--accent-ink`, padding 18px 28px
       (16px on phones), a flex row with gap 16px.
     - Its `h1` uses `--accent-ink`, overriding the global `.cc-page h1` accent color;
       1.6rem on desktop, 1.35rem on phones.
     - Category: 0.75rem, bold, letter-spacing 0.06em, uppercase.
     - Logo tile: 64px on desktop, 52px on phones, radius 14px, background
       `--uncc-gold`, color `--uncc-gold-ink`, 1.6rem bold.
     - On phones the action area wraps onto its own full-width row, and its buttons are
       `width: 100%`.
   - **Header controls.**
     - `.cc-club-head .cc-button`: background `--surface`, color `--accent`, radius 8px,
       min-height 44px.
     - `.cc-club-head .cc-pill`: transparent background, a 1px solid `--accent-ink`
       border, color `--accent-ink`, 0.85rem, min-height 2rem. Its contrast is the same
       as the header text.
   - **Tabs.**
     - `.cc-subtabs--line` keeps the underline style at every width. It undoes the 19c
       phone segmented-control rules for this modifier only.
     - It also sets `overflow-x: auto`, `scrollbar-width: none`, background `--surface`
       and a `--line` bottom border, and every link has a min-height of 44px.
     - At >= 760px, add `.cc-club-tabs a[href="#manage"] { margin-left: auto; }`.
   - **Announcements badge.** `.cc-count--warn`: background `--warn`, color
     `--accent-ink`, min-width 1.25rem, radius 999px, 0.75rem bold, centred text.
     Contrast: white on `#a4442b` (light) is about 6.1:1, and `#0e1610` on `#d97a5c`
     (dark) is about 6.0:1.
   - **Layout.**
     - `.cc-club-layout` is a one-column grid. At >= 760px it becomes
       `grid-template-columns: 250px minmax(0, 1fr)`, gap 20px, `align-items: start`.
     - At >= 760px, `.cc-club-aside` is
       `position: sticky; top: calc(var(--cc-nav-height) + 12px)`, because `.cc-nav` is
       sticky. This is the design's sidebar that "stays in place".
     - `.cc-club-layout[data-tab="manage"] .cc-club-aside { display: none; }`. The Manage
       panel spans both columns, because it gets its own left column in Phase B.
   - **Club info row.** `.cc-club-info > summary` is hidden at >= 760px. On phones it is
     a card row at least 44px tall, and its chevron rotates when open. Cards have radius
     12px, a `--line` border and a `--surface` background.
   - **Event rows.** Reuse `.cc-event-row` and `.cc-datebox`. Add `.cc-club-event` only
     for the bordered inner card and the right-aligned action. `s` gets `--ink-3`.
   - **Width.** Nothing may scroll the page sideways at 360px. Only the tab strip may
     scroll.

**Acceptance criteria (Phase A)**

- [ ] `GET /clubs/<id>/` for an approved club returns 200 for signed-out, outsider,
      member and officer viewers. A pending club returns 404 for everyone except its
      `submitted_by` user. That user gets 200 with the text "Waiting for approval", no
      `club_join` form and no `id="manage"`. A rejected club returns 404 for everyone,
      including its submitter.
- [ ] The page contains, in this order: `class="cc-club-head"`, the tab nav
      (`aria-label="Club sections"`), `class="cc-club-aside"`, then panels with ids
      `overview`, `events`, `members` and `announcements` (plus `manage` when allowed).
- [ ] The header shows the logo letter (the name's first alphanumeric character,
      upper-cased), the category label, the name in `<h1>`, and "N members" followed by
      " · meeting_info" when set. A club with `meeting_info=""` shows only "N members".
- [ ] The header action matches the viewer's state:
  - signed out: a link reading "Sign in to join" to `/accounts/login/?next=/clubs/<id>/`;
  - outsider: the exact Request to join button;
  - requested: "Join request pending" and the exact Withdraw request button;
  - active: "You're <role title>", with a `club_leave_confirm` link inside
    `<details class="cc-club-menu">`.
- [ ] Tabs:
  - Events shows the count of active upcoming events the viewer can see.
  - Members shows the active-member count.
  - Announcements shows a badge equal to the number of visible announcements created in
    the last 7 days, and no badge when that number is 0.
  - Manage appears only as section 4 says (Treasurer: yes; Member: no).
- [ ] Overview: with a pinned visible announcement, its title appears inside
      `id="overview"`; with none, there is no "Pinned announcement" label. With 0
      upcoming events the text "No upcoming events" appears. With 5 upcoming events,
      Overview has exactly 3 event rows and Events has 5.
- [ ] Event row states, one test case each:
  - capacity 30 with 14 registered: a "Register" button posting to `event_register`, and
    the text "16 spots left";
  - capacity 2, 2 registered, `waitlist_cap` 3: "Join waitlist";
  - capacity 2, 2 registered, `waitlist_cap` 0: "Full" and no form;
  - cancelled: the title in `<s>`, a "Cancelled" badge, no form;
  - ended: listed under "Past events", with no form;
  - viewer already registered: "Registered" and no form.

  Signed out, there is no `<form` inside `<main>` even when events exist; the Register
  control is a link to the login page.
- [ ] Members-only events are not listed for non-members (they come from
      `visible_events_for`).
- [ ] Sidebar:
  - Quick facts shows Category, Meets, Contact (a `mailto:` link when `contact_email` is
    set) and Members.
  - Officers lists the rank 1-4 names to every viewer.
  - The members preview lists names only to active members. Non-members see the count and
    "Only members can see who is in the club."
  - For non-members there is no `/clubs/<id>/members/` link anywhere in `<main>`.
- [ ] No Remove button appears outside `id="manage"`.
- [ ] Nav: on `/clubs/<id>/` both the top-bar and the tab-bar Clubs links carry
      `aria-current="page"`.
- [ ] The page runs the same number of SQL queries with 3 and with 10 upcoming events,
      each with registrations (`CaptureQueriesContext`).
- [ ] Every existing test in section 2.4 passes unchanged, except the four listed in
      section 5.4 (which change in Phase B).
- [ ] Screenshots S-1 to S-4 (section 6) show no difference that is not listed under
      "Known differences".

### Phase B: Manage tab (task 9)

**Goal:** the Manage tab matches `club-manage-officer-desktop.png`, and each section is
gated as section 4 says. Every Manage action requested without the permission returns
403 and changes nothing.

**Deliverable:** a working Manage tab for each role, the new club info edit action, and
403s on the eight actions in section 4 that need them.

**Tasks** (strict order; 4 and 5 can run in parallel after 3)

1. **`resources/clubs.py`** (Group D's file, edited with the owner's permission). Add
   these; change nothing that exists:
   - `CANNOT_EDIT_CLUB_INFO = "You cannot edit this club's info."`
   - `user_is_club_president(user, club) -> bool`: true when
     `_active_membership(user, club)` exists and its role rank is 1. This is the same rule
     `transfer_presidency` and `club_pages._transfer_shell_allowed` use; do not change
     either of those. (Written at the start of Phase A, step 1.)
   - `update_club_info(*, actor, club, description, category, contact_email,
     meeting_info) -> Club`:
     1. raise `ValidationError(CANNOT_EDIT_CLUB_INFO)` unless
        `user_can_edit_club_info(actor, club)`;
     2. set the four fields, stripping the three text fields;
     3. call `club.clean()` (the contact email check);
     4. call `club.save(update_fields=[...])` with the four field names;
     5. return the club.

     Name, status and roles are never touched, and no notification is sent (J-13).
2. **`resources/forms.py`** (Group D's file; addition only). Add
   `ClubInfoForm(ModelForm)` with `model = Club` and
   `fields = ("description", "category", "contact_email", "meeting_info")`. Labels:
   Description, Category, Contact email, "When and where you meet". The `description`
   widget is `Textarea(rows=4)`. `category` keeps the default `<select>` (J-3).
3. **`resources/views.py`** (Group D's views; keep the edits minimal).
   - Import `PermissionDenied`, `ClubInfoForm`, `update_club_info` and
     `user_is_club_president`.
   - Add three helpers:
     - `_forbid_without(request, club, flag)` raises `PermissionDenied` unless
       `user_has_club_permission(request.user, club, flag)`.
     - `_forbid_unless_president(request, club)` does the same with
       `user_is_club_president`.
     - `_manage_url(club, section="manage")` returns
       `reverse("club_detail", args=[club.pk]) + "#" + section`.
   - Insert the gate right after the club lookup in these views:

     | View | Gate |
     |---|---|
     | `club_post_announcement` | `can_post_announcements` |
     | `club_add_member` | `can_manage_members` |
     | `club_approve_member`, `club_decline_member` | `can_approve_members` |
     | `club_remove_member` | `can_manage_members`, **skipped when `user_id == request.user.pk`** |
     | `club_transfer_submit` | president |

     Nothing else in those views changes, except one thing. After a POST, whether it
     succeeds or is refused, `club_post_announcement`, `club_add_member`,
     `club_approve_member`, `club_decline_member` and `club_remove_member` redirect to
     `_manage_url(club, <their section id>)` instead of the bare club page (J-8).
     `club_join`, `club_leave`, `club_transfer_submit` and the nomination views keep their
     current redirects.
   - New view `club_edit_info(request, club_id)`:
     1. `_require_signed_in`.
     2. Approved club, or 404.
     3. `_forbid_without(request, club, "can_edit_club_info")`.
     4. Not a POST: redirect to `_manage_url(club, "manage-info")`.
     5. POST: build `ClubInfoForm(request.POST, instance=Club.objects.get(pk=club.pk))`.
        The separate instance means a rejected edit never shows up in the header.
     6. Valid: call `update_club_info(actor=request.user, club=club,
        **form.cleaned_data)`, add the message "Club info saved.", and redirect to
        `_manage_url(club, "manage-info")`.
     7. Invalid: render `club_detail.html` with
        `_club_page_context(request, club, club_info_form=form, initial_tab="manage")`
        and status 200.
   - `_club_page_context` passes `club_info_form`: the bound form if one was given,
     otherwise `ClubInfoForm(instance=club)` when the viewer may edit info, otherwise
     None. It renders `initial_tab` as `data-initial-tab` on `.cc-club-layout`.
4. **`resources/urls.py`.** Add `path("clubs/<int:club_id>/info/", views.club_edit_info,
   name="club_edit_info")` next to the other club routes.
5. **`resources/event_views.py`** (Group B). In `event_cancel`, before `cancel_event`, add
   `if event.club_id is not None and not user_can_manage_event(request.user, event):
   raise PermissionDenied`. Study sessions keep today's 302 + message.
   `event_reactivate`, `event_attendee_remove` and `event_attendee_admit` are unchanged
   (J-9).
6. **`resources/club_page.py`.** Add three helpers and include their output in
   `build_club_page`:
   - `manage_events(club, now)`: when the viewer can post events, the club's events with
     `status=active` and `end_time > now`, ordered by `start_time`, at most 20. Get each
     event's `registered` and `waitlisted` counts from one grouped query. The line text
     is `"Oct 15 · 6:00 PM · 16 registered"`, or `"Oct 22 · 5:30 PM · Full, 3 on the
     waitlist"` when the event is full.
   - `role_note(flags, role_title)`:
     - "You can " + the abilities the role has, in this order: "edit club info", "post
       events", "post announcements", "approve join requests", "manage members". Join
       them as "a, b and c" and end with a full stop.
     - Add " Member tools need a Vice President or the President." when the viewer has
       neither member flag.
     - For a President, add " You can also transfer the presidency." (J-10)
   - `hidden_note(flags)`:
     - The hidden sections, in this order: events, members, join requests,
       announcements, the danger zone.
     - One hidden: "X is hidden because your role does not include it."
     - More than one: "X, Y and Z are hidden because your role does not include them."
     - Capitalise the first letter. Return None when nothing is hidden.
     - For the default Officer this gives exactly "Members, join requests and the danger
       zone are hidden because your role does not include them." (the design-spec copy).
7. **The Manage panel in `club_detail.html`.** This replaces the Phase A carry-over. Use
   `<section id="manage" class="cc-club-panel cc-manage-panel">` with a two-column grid:
   a 250px left column and the content on the right at >= 760px, stacked on phones.
   - **Left column:**
     - a "Your role" card (`.cc-label`, the role title in bold, `role_note`);
     - a section nav card with one link for each section that is **shown**, with the
       first one highlighted with `--accent-bg`:

       | Link | Text |
       |---|---|
       | `#manage-info` | Club info |
       | `#manage-events` | Events |
       | `#manage-members` | Members |
       | `#manage-requests` | Join requests |
       | `#manage-announcements` | Announcements |
       | `#manage-danger` | Danger zone |
     - `hidden_note` below, in `--ink-3`.
   - **Right column:** one `<details class="cc-card cc-manage-section" id="manage-..." open>`
     per shown section, with no nested `<section>`. Each `<summary>` holds the section
     heading.
     - `manage-info`: the heading "Club info" and the hint "Visible to everyone on the
       club page".
       - The form has `method="post" action="{% url 'club_edit_info' club.pk %}"` and the
         CSRF token.
       - Fields: Description (full width); Category select and Contact email side by
         side (stacked on phones); "When and where you meet" (full width).
       - Field errors appear under their field.
       - Buttons, right-aligned:
         `<button type="reset" class="cc-button cc-button--quiet">Cancel</button>` and
         `<button type="submit" class="cc-button">Save changes</button>`.
     - `manage-events`: the heading "Events you can manage" and a `New event` button
       linking to `event_create`. Then the rows from `manage_events`. Each row has:
       - the title, linking to `event_detail` (managers already see registrations and
         the waitlist there);
       - the line text;
       - an `Edit` link to `event_edit`;
       - a `Cancel` form that POSTs to `event_cancel`, whose button is styled as a
         `--warn` link (`.cc-link-button`, still 44px tall).

       With no rows, show "No upcoming events. Post one with New event."
     - `manage-members`: the heading "Members", then the roster (name, username, role).
       Every row gets the existing Remove form except rank 1 and the viewer's own row,
       exactly the Phase 6 rule. Then the existing Add member form (`add_form`). No role
       picker (J-2).
     - `manage-requests`: the heading "Join requests", then the existing pending list
       with Approve and Decline forms, or "No pending requests." when it is empty.
     - `manage-announcements`: the heading "Announcements", then the existing
       announcement form unchanged (title, body, audience radios, pinned), with the
       button "Post announcement".
     - `manage-danger`: the heading "Danger zone", with a `--warn` left border.
       - A "Transfer presidency" link (`cc-button cc-button--quiet`) to `club_transfer`,
         with the line "Hand the club to another active member. You become a regular
         member."
       - Then the line "Archiving a club is done by a site admin." (J-12)
   - **Phone accordion, in `club_page.js`.** On phones (`max-width: 759px`), close every
     `.cc-manage-section` except the first on load. When one opens, close the others, so
     only one is open at a time. On desktop the summaries look like plain headings
     (`list-style: none`, no marker), and every section stays open.
8. **CSS**, in the same block as Phase A:
   - `.cc-manage-panel`: the grid.
   - `.cc-manage-nav a`: 44px rows; the active link uses `--accent-bg` / `--accent`.
   - `.cc-manage-section`: radius 12-14px, padding 16-20px, gap 12px.
   - The two-column field row at >= 760px.
   - `.cc-link-button`: a reset button made to look like a link (underline, `--warn`),
     min-height 44px.
   - The danger card: a 3px `--warn` left border.
   - A visible focus ring (`2px solid var(--accent)`) on every control.

**Acceptance criteria (Phase B)**, each mapped to a test in section 5.3

- [ ] Officer (default role, rank 3), `GET /clubs/<id>/`:
  - contains `id="manage"`, `id="manage-info"`, `id="manage-events"` and
    `id="manage-announcements"`;
  - contains none of `id="manage-members"`, `id="manage-requests"` or
    `id="manage-danger"`;
  - the Manage panel contains no `club_remove_member`, `club_add_member`,
    `club_approve_member`, `club_decline_member` or `club_transfer` URL;
  - the page contains the text "Members, join requests and the danger zone are hidden
    because your role does not include them."
- [ ] Vice President: also contains `id="manage-members"` and `id="manage-requests"`, but
      not `id="manage-danger"` or a `club_transfer` link.
- [ ] President: contains all six section ids, and a `club_transfer` link inside
      `id="manage-danger"`.
- [ ] Treasurer: contains `id="manage"` and `id="manage-info"` only (no events,
      announcements, members, requests or danger sections).
- [ ] A plain member, an outsider, a requester, a removed member, a staff user without a
      membership and a signed-out visitor all get no `id="manage"` and no Manage tab
      link.
- [ ] One test per flag (section 5.3). Turning the flag on for the Member role makes a
      plain member see exactly that section. With it off, a direct request to each
      action that flag guards returns **403**. A snapshot of the `Club`,
      `ClubMembership`, `ClubAnnouncement`, `Event` and `EventRegistration` rows is the
      same before and after.
- [ ] Club info:
  - An Officer POSTs description "New text", category `arts`, contact `club@example.edu`
    and meeting info "Fridays 5pm, Student Union 200" to `club_edit_info`. The response
    is a 302 to `/clubs/<id>/#manage-info`, the four fields are saved, and the club page
    then shows "Arts" in the header and "New text" in About.
  - An invalid email ("not-an-email") gives 200 with an error next to Contact email. The
    Manage tab is the initial tab (`data-initial-tab="manage"`), and the club row is
    unchanged.
  - A blank category gives 200 with a field error, and the row is unchanged.
  - A GET by an Officer gives a 302 to `#manage-info` and changes nothing.
- [ ] `update_club_info`, called directly by a Member, raises `ValidationError` with
      `CANNOT_EDIT_CLUB_INFO` and saves nothing. Called by a Treasurer, it saves.
- [ ] Removing yourself through `club_remove_member` (with no member flags) still works
      as today, because it is D's leave path: 302, and your membership becomes removed.
- [ ] Cancelling a study session works as today for its host and for an outsider (the
      outsider gets 302 with a message, and the session stays active).
- [ ] A signed-out POST to any action in section 4 still redirects to the login page
      (302) and changes nothing.
- [ ] After success, each action redirects to its section:

  | Action | Redirect |
  |---|---|
  | approve | `/clubs/<id>/#manage-requests` |
  | decline | `/clubs/<id>/#manage-requests` |
  | add | `/clubs/<id>/#manage-members` |
  | remove | `/clubs/<id>/#manage-members` |
  | post announcement | `/clubs/<id>/#manage-announcements` |
- [ ] `python manage.py makemigrations --check --dry-run` reports no changes.
- [ ] Every existing test passes except the four in section 5.4, which are updated as
      described there.
- [ ] Screenshots S-5 to S-8 (section 6) show no difference that is not listed under
      "Known differences".

### Phase C: Showtimes (task 10)

**Goal:** the Student Union Theater page lists the coming week's showtimes.

**Deliverable:** a "Showtimes" section on the Overview tab of any resource page whose
resource has screenings. In the data that is only the Student Union Theater.

**Tasks**

1. **`resources/resource_page.py`** (Group B). Add `SHOWTIMES_DAYS = 7` and
   `showtimes(resource, now)`:
   - Return None when `not resource.screenings.exists()`.
   - Otherwise take the screenings with `now <= start_time`, up to the start of local
     today + 7 days, ordered by `start_time, title`.
   - Group them by `timezone.localtime(start_time).date()`. Each group is
     `{"label": ..., "rows": [{"time", "title", "rating", "runtime", "synopsis"}]}`,
     where `label` is "Today", "Tomorrow" or a date like "Fri, Oct 24".
   - `runtime` is `"1 hr 44 min"`, `"2 hr"`, `"45 min"`, or `""` when unknown.
   - Use at most 2 queries.

   Add `"showtimes": showtimes(resource, now)` to what `build_resource_page` returns.
2. **Template `resource_detail.html`.** Inside `{% if tab == "overview" %}`, after the
   `.cc-kv` block, add a section when `showtimes is not None`:
   - a `<div class="cc-showtimes" id="showtimes">` with a visible
     `<h2 class="cc-label">Showtimes</h2>`;
   - for each day, a day heading and its rows. Each row shows the time (`g:i A`), the
     title in bold, the rating as a `.cc-pill--mute` when set, the runtime in
     `.cc-muted`, and the synopsis as a muted line (clamped to 2 lines on phones);
   - with an empty list: "No showtimes in the next 7 days."

   Nothing is added to the Events here tab or the side column.
3. **`_category_icon.html`.** Add a `movie` branch, the Tabler "movie" outline (a rect at
   4,4 sized 16x16 plus the film-strip lines), so the theater's header and pill show a
   film icon instead of the fallback pin. Use the same stroke settings as the other
   icons.
4. **CSS:** lay out `.cc-showtimes` rows as a simple grid, with a 5.5rem time column and
   then the text, separated by `--line` borders. No sideways scroll at 360px.

**Acceptance criteria (Phase C)**

- [ ] A resource with screenings at now + 2 hours and now + 1 day shows, on
      `?tab=overview` and on the default tab: `id="showtimes"`, the text "Showtimes",
      the group labels "Today" and "Tomorrow", both titles, the rating pill, and the
      runtime text ("1 hr 44 min" for 104 minutes).
- [ ] A screening that started 1 minute ago is not shown, and neither is one starting 8
      days from now.
- [ ] A resource whose screenings are all in the past shows "No showtimes in the next 7
      days." A resource with no screening rows has no `id="showtimes"` and no
      "Showtimes" text.
- [ ] `?tab=hours`, `?tab=events` and `?tab=reports` do not contain `id="showtimes"`. The
      Events here tab's count and list do not change (screenings are not events).
- [ ] The resource page runs the same number of queries with 3 and with 21 screenings in
      the week.
- [ ] Titles and synopses are escaped (`<b>` in a title renders as `&lt;b&gt;`).
- [ ] Screenshot S-9, at 390x844 and 1280x800, shows no sideways scroll and a section
      styled like the rest of the 19c tab card.

### 5.3 Tests to write

The new files use pytest with `pytestmark = pytest.mark.django_db` and the autouse
`plain_static_files` fixture copied from `test_phase19b_clubs_home.py`.

`resources/test_phase18_club_page.py` (task 8): one test per Phase A acceptance item. The
event-state item is one parametrized test with six cases. The query-count test uses
`CaptureQueriesContext`.

`resources/test_phase18_manage_tab.py` (task 9):

- `test_officer_sees_club_info_and_events_but_nothing_about_members`
- `test_vice_president_also_sees_members_and_join_requests`
- `test_only_the_president_sees_the_danger_zone` (parametrized over President, Vice
  President, Officer, Treasurer, Member)
- `test_treasurer_sees_only_club_info`
- `test_non_leaders_see_no_manage_tab` (outsider, requester, removed, staff, signed out)
- **One test per flag**, each parametrized over the actions that flag guards. For a flag
  `F` that guards section `S`:
  1. make a plain Member and check their page has no `S`;
  2. send each action as that member, and check for 403 and an unchanged row snapshot;
  3. set `F=True` on that club's Member role and reload the page;
  4. check that `S` is now present, send one action, and check that it succeeds.

  | Test | Section | Actions |
  |---|---|---|
  | `test_can_edit_club_info_flag` | `manage-info` | POST `club_edit_info` |
  | `test_can_post_events_flag` | `manage-events` | GET and POST `event_create`, GET `event_edit`, POST `event_cancel` (club event) |
  | `test_can_manage_members_flag` | `manage-members` | POST `club_add_member`, POST `club_remove_member` (another member) |
  | `test_can_approve_members_flag` | `manage-requests` | POST `club_approve_member`, POST `club_decline_member` |
  | `test_can_post_announcements_flag` | `manage-announcements` | POST `club_post_announcement` |
  | `test_president_only_danger_zone` | `manage-danger` | the Vice President (all flags, but not rank 1) gets 403 on GET `club_transfer` and POST `club_transfer_submit`, and the presidency does not change |

  `test_can_manage_members_flag` also keeps at least one other active role holding the
  flag (the default Vice President), so D's President fallback cannot interfere. The plain
  member is never rank 1, so the fallback never applies to them anyway.
- `test_club_info_edit_saves_and_shows_on_the_page`
- `test_club_info_edit_rejects_a_bad_email_and_changes_nothing`
- `test_club_info_edit_get_redirects_to_the_section`
- `test_update_club_info_refuses_a_member`
- `test_removing_yourself_needs_no_flag`
- `test_study_session_cancel_is_unchanged`
- `test_signed_out_manage_posts_still_go_to_login`
- `test_manage_actions_redirect_to_their_section`
- `test_role_note_and_hidden_note_text` (unit tests of the two helpers for each default
  role)

`resources/test_phase18_showtimes.py` (task 10): one test per Phase C acceptance item.

### 5.4 Existing tests that change on purpose (and nothing else)

1. `resources/tests.py`, `test_a_plain_members_direct_approve_post_changes_nothing`:
   expect `status_code == 403` and `_p6_rows() == before`. Drop the redirect and message
   assertions, and change the docstring to "returns 403 and changes no row".
2. `resources/test_phase7_events_ui.py`,
   `test_event_cancel_view_refuses_a_non_officer_with_a_flashed_message_not_a_crash`:
   rename it to `test_event_cancel_view_refuses_a_non_officer_with_403`, and expect 403
   with the event still active.
3. `resources/tests.py`, `test_club_pages_have_no_role_picker_and_no_succession_banner`:
   replace `assert "<select" not in content` with
   `assert content.count("<select") == content.count('<select name="category"')` and
   `assert 'name="role"' not in content`. The only select allowed is the club info
   Category field (J-3).
4. `resources/tests.py`, `test_president_approves_a_request_from_the_manage_section`:
   change `"Pending requests"` to `"Join requests"`, the section name in the design spec.

If any other existing test fails, the code change is wrong, not the test.

---

## 6. Screenshot checks

**Setup.**
1. Run `python manage.py seed_demo --full`, then `runserver`.
2. Sign in with the seeded test accounts. Their password is `TEST_ACCOUNT_PASSWORD` in
   `resources/seed_demo_data.py`. Never write it into docs or screenshot filenames.
3. Check who holds which role. In the base seed:
   - Charlotte Robotics Club: test-0001 is President, test-0002 Treasurer, test-0003
     Member.
   - test-0003 is Officer of Debate & Discourse Society and Vice President of Charlotte
     Hiking Society.

   The `--full` expansion may add members, so confirm with a shell query after seeding.
4. Use Playwright if it is on the machine (the design spec says it is), as an outside
   tool only. Do not add it to requirements. Otherwise use browser device mode at the
   same sizes.
5. Keep screenshots outside the repo or in the PR description. Use the light theme
   unless the table says otherwise.

| # | Page, viewer, state | Size | Compare with |
|---|---|---|---|
| S-1 | Charlotte Robotics Club, signed out, Overview | 1280x800 | `docs/design/clubs/screens/club-page-desktop.png` |
| S-2 | Same, signed out | 390x844 | `docs/design/clubs/screens/club-page-phone.png` (Club info row closed) |
| S-3 | Same, phone, Club info row opened | 390x844 | `club-page-phone.png` (layout only) |
| S-4 | Same, desktop, dark theme | 1280x800 | `club-page-desktop.png` (contrast check only) |
| S-5 | Debate & Discourse Society, test-0003 (Officer), `#manage` | 1280x800 | `docs/design/clubs/screens/club-manage-officer-desktop.png` |
| S-6 | Same, Officer, `#manage` | 390x844 | no picture: a stacked list, one section open at a time |
| S-7 | Charlotte Hiking Society, test-0003 (Vice President), `#manage` | 1280x800 | `club-manage-officer-desktop.png`, plus the Members and Join requests sections |
| S-8 | Charlotte Robotics Club, test-0001 (President), `#manage`, scrolled to Danger zone | 1280x800 | `club-manage-officer-desktop.png` style |
| S-9 | Student Union Theater resource page, Overview | 1280x800 and 390x844 | the 19c resource page (`docs/redesign/Resource-Detail*.dc.html`) |

Also check one club page and the Manage tab at 360x740: nothing scrolls sideways except
the tab strip.

**Known differences (not bugs):**
- Sample names, counts, dates and times.
- Quick facts shows Category, Meets, Contact and Members instead of Founded and Dues
  (J-4).
- The members preview shows names only to members (J-5).
- The top bar has Study groups between Events and Saved (Phase 19b decision).
- The header pill reads "You're Officer" instead of "You are an Officer" (J-14).
- The Announcements badge counts posts from the last 7 days (J-6).
- The Officer's role note also says "post announcements" (J-10).
- Icons are the project's own.

---

## 7. Judgement calls (with sources)

| # | Decision | Why | Source |
|---|---|---|---|
| J-1 | The tabs are in-page anchors (`#overview` to `#manage`), and a small script shows one panel at a time. Every panel is in the HTML; with JS off they stack. This differs from 19c's `?tab=`. | Profile links and the old members URL already point at `/clubs/<id>/#manage`, and about 20 existing tests read Manage content from the plain club URL. A `?tab=` design would break both. The page still works without JS, which is the 19c rule. | `docs/redesign/PHASE19_PLAN.md` 19c ("real links ... works without JavaScript"); `resources/club_pages.py` `club_members`; `profile.html` line 65; `resources/tests.py` `_p6_manage` |
| J-2 | No role picker. The design spec's "change role" under Members is not built, and role changes stay in the Django admin. | This is a standing owner decision (D4), repeated in later plans and pinned by a test. Phase 18's acceptance does not require it. | `docs/pipeline/group-b/05-06-plan.md` D4; `07-pwa-and-phase6-plan.md` owner block ("Role changes are admin-only"); `tests.py` `test_club_pages_have_no_role_picker...` |
| J-3 | The Category field is a `<select>`, and the no-select test is narrowed to role selects. | The reference picture shows a dropdown, and eleven radio buttons would not match it. The test exists to rule out a role picker. | `club-manage-officer-desktop.png`; the `forms.py` comment on `ClubAnnouncementForm` (why that form uses radios) |
| J-4 | Quick facts shows Category, Meets, Contact and Members, with no Founded or Dues. | Neither field exists. `created_at` is when the row was made, not when the club was founded, and adding fields needs a migration on a shared model. The spec says sample values may differ. | design-spec "How to build" item 5 and "Data bindings"; `models.py` `Club` |
| J-5 | Member names in the sidebar preview and the Members tab show only to active members. Officers show to everyone. Usernames never show to non-members. | This was an earlier owner decision, and tests pin it. | `club_extras.py` docstrings (`officers`, `roster`); `tests.py` `test_non_active_viewers_see_officers...` |
| J-6 | The Announcements "unread" badge counts visible announcements from the last 7 days, with hidden text " new". | No per-user read state exists for announcements, and adding one needs a model and a migration. | design-spec "Club page" ("badge for unread"); `models.py` (no read-state model); task brief ("prefer no migrations") |
| J-7 | A pending club's page is visible to its submitter, read-only, with a banner. A rejected club stays 404. | The spec lists it under "States to build". The existing 404 test uses a signed-out visitor, so it still passes. Every action still returns 404 on a club that is not approved. | design-spec "States to build"; `tests.py` `test_club_detail_is_404_unless_approved` |
| J-8 | Manage actions redirect to `/clubs/<id>/#manage-<section>`. Join, leave, transfer and nomination keep their redirects. | The person acting should land back where they acted. No existing test pins the Location header for these views. | design-spec "Manage tab"; a search of the tests for `Location` on these views |
| J-9 | Only `event_cancel` changes to 403, and only for club events. Create and edit already return 403. Reactivate and the attendee actions are untouched, and study sessions are unchanged. | Of the event actions listed under Manage > Events, cancel is the only one that does not already return 403. Sessions are not club Manage actions. | design-spec Manage table ("create, edit, cancel, see registrations"); master plan Phase 18 acceptance; `event_views.py` |
| J-10 | The role note is built from the viewer's flags. For an Officer it reads "You can edit club info, post events and post announcements. Member tools need a Vice President or the President." | The spec's copy was written before Officers had the announcements flag; the same picture shows Announcements in the Officer's nav. Text that matches the role is better than text that matches the mockup. The hidden-sections note still matches the spec copy exactly. | design-spec "Copy"; `clubs.py` `DEFAULT_CLUB_ROLES`; `club-manage-officer-desktop.png` |
| J-11 | One new token, `--uncc-gold-ink`, for the letter on the gold tile. | On gold, `--ink` fails 4.5:1 in dark mode (it turns light), and `--accent-ink` fails in light mode (it is white). | design-spec "Tokens" and accessibility checklist; `site.css` tokens |
| J-12 | The danger zone has Transfer presidency (a link to the existing page) and the line "Archiving a club is done by a site admin." There is no archive action. | `Club.Status` has no archived value, and adding one changes a shared model and needs a migration. Phase 18's tasks and acceptance do not require archiving ("only the President sees the danger zone"). | design-spec Manage table; `models.py` `Club.Status`; master plan section 14 acceptance; task brief ("Migrations only if truly needed") |
| J-13 | `update_club_info` goes in `resources/clubs.py`, `ClubInfoForm` in `resources/forms.py`, and `club_edit_info` in `resources/views.py`, at URL `clubs/<id>/info/`. Editing sends no notification and does not count toward the submission cap. | This matches every other club action ("pages are Group B's; logic is Group D's"). The cap only applies to new rows (`Club.save` checks `_state.adding`). | `docs/pipeline/group-b/README.md` ("Pages are Group B's; logic is Group D's"); `clubs.py`; `models.py` `Club.save` |
| J-14 | The header pill reads "You're <role title>". | Existing tests assert "You're President" and "You're Member". | `tests.py` `test_club_detail_shows_member_count...` |
| J-15 | Showtimes appear on any resource that has screening rows, rather than matching the name "Student Union Theater". They sit in the Overview tab, cover the next 7 days, and are grouped by day. | The model is generic (its tests use a "Second Theater"), and a name match breaks if an admin renames the resource. Overview is the default tab, so the theater's main content is seen first. The Events tab is kept free of showtimes on purpose, and a fifth tab would not fit the 19c phone segmented control. | master plan section 17 ("so 40+ showtimes do not flood the Events tab"); `test_phase18_screening.py`; `resource_page.py` `TABS`; PHASE19_PLAN 19c |
| J-16 | Signed-out visitors see Register and Join waitlist as links to sign in, not as forms. | The existing test requires no `<form>` in `<main>` for signed-out visitors, and `event_register` requires sign-in anyway. | `tests.py` `test_club_page_offers_anonymous_visitors_sign_in...`; `event_views.event_register` (`@login_required`) |
| J-17 | Signed-out requests to Manage actions keep redirecting to login (302), not 403. | All of these views already do this, and it is Django's normal behaviour. The acceptance line is about a signed-in user without a flag. | `views.py` `_require_signed_in`; master plan Phase 18 acceptance |
| J-18 | The Profile "Manage" link keeps using the member flags (`can_see_members`). An Officer or Treasurer therefore has the Manage tab but no Profile shortcut. | Changing it is outside tasks 8-10, and its tests pin the current rule. | `student_views.py`; `tests.py` `test_profile_manage_link_follows_group_ds_rule...` |

---

## 8. Coordination notes

- **Group D:** for task 9, with the owner's permission, this branch edits three of D's
  files:
  - `resources/views.py`: gates, redirects, `_club_page_context`, the pending lookup and
    `club_edit_info`;
  - `resources/clubs.py`: `user_is_club_president`, `update_club_info` and one message
    constant;
  - `resources/forms.py`: `ClubInfoForm`.

  Nothing that already exists in `clubs.py` or `forms.py` changes. Tell Group D in the PR
  description. The 403 change is the one behaviour change in their views.
- **Group E (task 11):** their role-matrix tests cover the permission functions, and ours
  cover the page and the views. Neither replaces the other. Any Group E test written
  against the old 302 may now get a 403; point them to this plan.
- **Group A:** this work only reads `Screening`, `Event.resource`, the club fields and
  `user_can_edit_club_info`. None of their code changes.
- **Shared docs:** do not edit `docs/pipeline/shared/01-plan.md`, `testqueries.md` or
  other groups' docs. Build notes go in a new Group B file,
  `docs/pipeline/group-b/20-phase18-tasks-8-10-build-notes.md`.
- **Design files:** if the build changes the design, re-export into `docs/design/clubs/`
  in the same PR (master plan section 15). This is not expected.
- **Git:** do not push or open the PR without the owner.

## 9. Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| The redesign breaks the many Phase 6 tests that read club page markup | High | Medium | Section 2.4 lists every pinned string. Keep the exact button markup and ids, and never nest a `<section>` inside `#manage`. Run `pytest resources/tests.py -k "club or p6"` after each template step. |
| Changing D's 302s to 403 breaks tests in other groups' unmerged branches | Medium | Low | Only signed-in requests without the flag change. Say so in the PR body and in section 8. |
| With the hash tabs, all panels show stacked for a moment before the deferred script runs | Medium | Low | Accepted. The script is small and runs before the first interaction. Add no extra CSS hiding, so the page still works without JS. |
| The full-bleed header fights `main`'s centring and padding | Medium | Low | The rule is scoped to `.cc-club-body main`. Check that other pages are unchanged at the screenshot sizes. |
| The header pill, warn badge or gold tile fails contrast in dark mode | Medium | Medium | Dark screenshot S-4, the J-11 token, and a 4.5:1 check in devtools. |
| The query count grows with events or members | Medium | Medium | Grouped counts, and the query-count tests in Phases A and C. |
| The President fallback in `user_has_club_permission` confuses the per-flag tests | Low | Low | The tests use a plain member as the subject and keep the default Vice President in the club. |
| Task 10 is first on the cut list and time runs out | Medium | Low | It is last in the order below and does not depend on the others; cut it cleanly if needed (master plan section 15). |

**Unknowns:**
- Whether `seed_demo --full` changes the test accounts' club roles. Check with a shell
  query before taking screenshots. This only blocks section 6.
- Whether Playwright is on the coder's machine. The fallback is browser device mode.

**Decisions for the owner.** None of these block the build; the defaults above apply:
- archiving a club (J-12): needs a `Club.Status` value and a migration on a Group A/D
  model;
- a role picker (J-2);
- real unread state for announcements (J-6);
- a Profile Manage link for Officers and Treasurers (J-18).

## 10. Out of scope

- Changing a member's role from the site, archiving or deleting a club, editing the club
  name, and club logos or photos (the tile is a letter).
- Editing or deleting announcements, and announcement read state.
- A founded year, dues or any other new club field, and any migration.
- Changes to the event registration rules, the event form, the event page, reactivate,
  or attendee remove/admit.
- Study-session permissions or responses.
- Showtimes anywhere except the resource page's Overview tab: not on the map, the Events
  tab, Near Me or the Clubs home. Ticketing, and editing showtimes outside the admin.
- The Profile Manage link rule, the Clubs home (task 7, done), and Group E's task 11.
- Any change to `docs/pipeline/shared/`, `testqueries.md` or other groups' docs.

---

## 11. One-pass order for the coder

1. Read `docs/design/clubs/design-spec.md`, open the three PNGs and the three HTML
   mockups, then read sections 2.4 and 4 of this plan.
2. Run the full test suite once on the clean branch and note the count.
3. **Phase A.**
   1. Add `user_is_club_president` to `clubs.py`, then build `club_page.py` (task 1).
   2. Tasks 2 (the view) and 3 (the nav) together.
   3. Task 4 (the template and `_club_event_row.html`), then 5 (`club_page.js`), then 6
      (CSS).
   4. Write `test_phase18_club_page.py` as you go, and run the club tests after the
      template step.
   5. Screenshots S-1 to S-4.
4. **Phase B.**
   1. Task 1 (the rest of `clubs.py`) and task 2 (`forms.py`).
   2. Tasks 3 and 4 (views and URL), then 5 (`event_cancel`).
   3. The four test edits in section 5.4.
   4. Tasks 6-8 (helpers, Manage template, JS, CSS).
   5. Write `test_phase18_manage_tab.py`, then run `makemigrations --check`.
   6. Screenshots S-5 to S-8.
5. **Phase C.** Tasks 1-4 and `test_phase18_showtimes.py`, then screenshot S-9.
6. Run the full suite and the repo's formatter and linter (`ruff` or whatever it uses),
   then the 360px check and the dark-theme check. Write
   `20-phase18-tasks-8-10-build-notes.md`, listing every difference found in the
   screenshots.
7. Commit locally in small steps. Do not push.

**The most important thing to get right:** every Manage action must refuse a signed-in
user who lacks the permission with a 403 **before** it reads or writes anything, and the
page must not render a section the role lacks. Hiding a section protects nothing; the
server check does.
