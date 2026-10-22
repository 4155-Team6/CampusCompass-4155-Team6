# Group B: Phase 18 tasks 8, 9 and 10, build notes

Built 2026-10-22 on `group-b/phase-18-task-7-9` (at `origin/main` `da6fb56`), from
`19-phase18-tasks-8-10-plan.md` in its one-pass order (Phase A, B, C). **Nothing is
committed or pushed.** The plan's step 11.7 says "commit locally in small steps"; the
coder's brief for this run said not to commit, so the work is left uncommitted for review.

## 1. Result per task

| Task | Result |
|---|---|
| 8. Club page | **Done.** Green header, tab bar, sticky sidebar / phone "Club info" row, five panels, every "States to build" case, nav highlight. |
| 9. Manage tab | **Done.** Six gated sections, role note, section nav, hidden note, phone accordion, new club info edit action, 403 on the eight actions in plan section 4. |
| 10. Showtimes | **Done.** "Showtimes" on the Overview tab of any resource with screenings (the Student Union Theater in the seed), next 7 days, by day; film icon for `icon_key` `movie`. |

No models, no migrations, no new dependencies. Existing URLs and view names kept;
`/clubs/<id>/#manage` still opens Manage, `/clubs/<id>/members/` still redirects there.

## 2. Files

Added:
- `resources/club_page.py`: read-only helpers (`logo_letter`, `header_meta`, `club_events`, `pinned_announcement`, `new_announcement_count`, `members_preview`, `manage_flags`, `manage_sections`, `manage_events`, `role_note`, `hidden_note`, `build_club_page`).
- `resources/templates/resources/_club_event_row.html`: one event row with its state-dependent action.
- `static/resources/club_page.js`: tabs, Club info row, Manage accordion and section-nav highlight (no library, IIFE).
- `resources/test_phase18_club_page.py` (37 tests), `resources/test_phase18_manage_tab.py` (38), `resources/test_phase18_showtimes.py` (9).

Modified:
- `resources/templates/resources/club_detail.html`: rewritten.
- `resources/views.py` (Group D's, with owner permission): imports; `_forbid_without`, `_forbid_unless_president`, `_manage_url`; `_club_page_context`; `club_detail` (pending-submitter lookup); new `club_edit_info`; 403 gates and section redirects as plan section 5 Phase B task 3. Nothing else changed.
- `resources/clubs.py` (D's): added `CANNOT_EDIT_CLUB_INFO`, `user_is_club_president`, `update_club_info`. Nothing existing changed.
- `resources/forms.py` (D's): added `ClubInfoForm`.
- `resources/urls.py`: `clubs/<int:club_id>/info/` -> `club_edit_info`.
- `resources/event_views.py`: `event_cancel` raises 403 for a club event without `user_can_manage_event`; study sessions unchanged.
- `resources/resource_page.py`: `SHOWTIMES_DAYS`, `runtime_text`, `showtimes`, `"showtimes"` in `build_resource_page`.
- `resources/templates/resources/resource_detail.html`: Showtimes block in Overview.
- `resources/templates/resources/_category_icon.html`: `movie` branch (Tabler movie outline).
- `templates/base.html`: Clubs link current on `club_detail` too (both navs).
- `static/css/site.css`: `--uncc-gold-ink` token (light `:root` only); new "Club page (Phase 18 tasks 8-9)" block; Showtimes block.
- Tests changed on purpose (plan 5.4, exactly the four listed): `tests.py` `test_a_plain_members_direct_approve_post_changes_nothing` (403, rows unchanged), `test_president_approves_a_request_from_the_manage_section` ("Join requests"), `test_club_pages_have_no_role_picker_and_no_succession_banner` (only the Category select; no `name="role"`); `test_phase7_events_ui.py` renamed to `test_event_cancel_view_refuses_a_non_officer_with_403`.

## 3. Tests, lint, migrations

| Check | Baseline (before edits) | After |
|---|---|---|
| Full pytest | 1324 passed, 9 failed, 2 errors, 1 skipped | 1410 passed, 7 failed, 2 errors, 1 skipped |
| ruff check | clean | clean |
| black --check | clean | clean |
| makemigrations --check --dry-run | No changes | No changes |

Every failure/error after is in the known list for this machine and also failed (or is of the
same kind as one that failed) in the baseline:
- ordering-by-`created_at` ties: `test_phase19f_saved` sort, `test_phase5_backend` favorites newest-first, `test_phase5_models` notification ordering (baseline also had tips/reports/bell-badge ones, which passed this time);
- concurrency on SQLite: presidency transfers, tip votes, event last seat;
- Windows-only: `test_phase19b_clubs_home::test_each_card...` (`strftime("%-I")` is invalid on Windows) and the two `test_phase19a_theme_tokens` setup ERRORs (pytest's `PYTEST_CURRENT_TEST` env var over 32767 characters because the parametrize id is the whole CSS file).
None touched; none involve the club page, Manage or showtimes. +86 passing = the 84 new tests plus flakes that passed this run.

## 4. Acceptance criteria

### Phase A (task 8)
| Criterion | Result | Evidence |
|---|---|---|
| 200 for signed-out/outsider/member/officer; pending 404 except submitter (200, "Waiting for approval", no join form, no `id="manage"`); rejected 404 incl. submitter | Pass | `test_an_approved_club_page_opens_for_everyone`, `test_a_pending_club_is_visible_only_to_its_submitter_and_read_only`, `test_a_rejected_club_is_404_even_for_its_submitter`; old `test_club_detail_is_404_unless_approved` and D's `test_pending_club_has_no_public_detail_page` still pass |
| Order: head, tabs, aside, overview, events, members, announcements, manage | Pass | `test_the_page_has_header_tabs_sidebar_then_the_panels_in_order` |
| Logo letter, category, h1, "N members · meeting_info" / just "N members" | Pass | `test_the_header_shows_...`, `test_the_meta_line_is_just_the_count...`, `test_logo_letter_and_header_meta_helpers` |
| Header action per standing | Pass | `test_the_header_action_follows_the_viewers_standing` + the Phase 6 exact-markup tests |
| Tab counts, 7-day badge, Manage only for leaders (Treasurer yes, Member no) | Pass | `test_the_tab_counts`, `test_no_badges_when_there_is_nothing_to_count`, `test_the_manage_tab_shows_only_to_leaders` |
| Overview pinned / no pinned / "No upcoming events" / 3 vs 5 rows | Pass | `test_overview_*` |
| Six event-row states; signed-out no `<form` in main, Register is a login link | Pass | `test_each_event_row_state[6 cases]`, `test_signed_out_visitors_get_sign_in_links_not_forms` |
| Members-only events hidden from non-members | Pass | `test_members_only_events_are_listed_only_for_members` |
| Sidebar facts, public officers, member names for members only, no `/members/` link | Pass | `test_quick_facts`, `test_officers_are_public_and_member_names_are_for_members[4]` |
| No Remove outside `#manage` | Pass | `test_remove_buttons_appear_only_inside_manage`; Phase 6 VP test (exactly one Remove) |
| Both Clubs nav links `aria-current` | Pass | `test_the_clubs_nav_item_is_current_on_a_club_page` |
| Same query count with 3 and 10 events with registrations | Pass | `test_the_query_count_does_not_grow_with_events` |
| Section 2.4 tests unchanged except the four | Pass | full suite |
| Screenshots S-1..S-4 | Pass with the differences in section 5 | |

### Phase B (task 9): role/flag matrix as rendered

| Section id | President | Vice President | Officer | Treasurer | Member / outsider / requester / removed / staff / signed out |
|---|---|---|---|---|---|
| `manage` (tab + panel) | yes | yes | yes | yes | no |
| `manage-info` | yes | yes | yes | yes | no |
| `manage-events` | yes | yes | yes | no | no |
| `manage-members` | yes | yes | no | no | no |
| `manage-requests` | yes | yes | no | no | no |
| `manage-announcements` | yes | yes | yes | no | no |
| `manage-danger` | yes | no | no | no | no |

Tests: `test_officer_sees_club_info_and_events_but_nothing_about_members`,
`test_vice_president_also_sees_members_and_join_requests`,
`test_only_the_president_sees_the_danger_zone[5]`, `test_treasurer_sees_only_club_info`,
`test_non_leaders_see_no_manage_tab[6]`. The Officer test also checks the panel has no
remove/approve/decline/add/transfer URL and the exact hidden-sections copy.

403 checks (signed-in, approved club, flag missing; snapshot of Club, ClubMembership,
ClubAnnouncement, Event and EventRegistration rows equal before and after):

| Flag test | Requests that return 403 | After turning the flag on for the Member role |
|---|---|---|
| `test_can_edit_club_info_flag` | POST and GET `club_edit_info` | section shows; POST saves (302) |
| `test_can_post_events_flag` | GET + POST `event_create`, GET `event_edit`, POST `event_cancel` | section shows; GET create 200; cancel works |
| `test_can_manage_members_flag` | POST `club_add_member`, POST `club_remove_member` (another member) | section shows; add works |
| `test_can_approve_members_flag` | POST `club_approve_member`, POST `club_decline_member` | section shows; approve works |
| `test_can_post_announcements_flag` | POST `club_post_announcement` | section shows; post works |
| `test_president_only_danger_zone` | VP: GET `club_transfer`, POST `club_transfer_submit` | presidency unchanged |

Other Phase B criteria, all pass: club info save/redirect `#manage-info`/header "Arts"/About "New text"
(`test_club_info_edit_saves_and_shows_on_the_page`); bad email, mailto-unsafe email and blank
category give 200 with a field error, `data-initial-tab="manage"`, unchanged row and header
(`test_club_info_edit_rejects_a_bad_email_and_changes_nothing[3]`); GET redirects
(`..._get_redirects_to_the_section`); `update_club_info` refuses a Member, saves for a Treasurer;
self-removal still works (`test_removing_yourself_needs_no_flag`); study-session cancel unchanged;
signed-out POSTs to all ten actions go to login and change nothing; success redirects per section
(`test_manage_actions_redirect_to_their_section`); role/hidden note copy for every default role;
`makemigrations --check` clean. Screenshots S-5..S-8: section 5.

### Phase C (task 10)
All pass, `resources/test_phase18_showtimes.py` (clock pinned to local noon so Today/Tomorrow
never depend on run time): Today/Tomorrow groups, titles, rating pill, "1 hr 44 min" on default
and `?tab=overview`; started and 8-days-out screenings hidden; "No showtimes in the next 7 days.";
no section without screenings; none on hours/events/reports and the Events tab count/list
unchanged; same query count for 3 and 21 screenings; titles and synopses escaped. S-9: section 5.

## 5. Screenshot comparison

Headless Chrome over CDP (Playwright is not installed in the venv; not added). Throwaway DB
`p18.sqlite3` in the session scratchpad, `migrate` + `seed_demo --full`, server on 8778,
stopped afterwards. Signed in with session cookies made in `manage.py shell` (no passwords used
or written). Seeded roles confirmed by query, as the plan said: Charlotte Robotics Club
test-0001 President, test-0002 Treasurer, test-0003 Member; Debate & Discourse Society test-0003
Officer; Charlotte Hiking Society test-0003 Vice President. Screenshots are outside the repo.
`scrollWidth == clientWidth` on every shot, including 360x740 club page and Manage: nothing
scrolls sideways (only the tab strip scrolls).

| # | Compared with | Result |
|---|---|---|
| S-1 Robotics, signed out, 1280x800 | `club-page-desktop.png` | Matches layout: header strip, tabs with counts, 250px sticky sidebar, Upcoming events with Register buttons, About. Differences below. |
| S-2 phone 390x844 | `club-page-phone.png` | Matches: full-width action, tabs with "News", closed Club info row, "See all 3". |
| S-3 phone, Club info open | layout only | Facts, Officers and Members cards stack under the row. |
| S-4 dark 1280x800 | contrast | Header is `--accent` (light green) with `--accent-ink` (dark) text and a dark surface button; gold tile with dark letter (J-11). Readable. |
| S-5 Debate, Officer, `#manage` | `club-manage-officer-desktop.png` | Matches: Your role card, nav (Club info highlighted, Events, Announcements), hidden note copy exactly, Club info form with Category select + Contact email side by side, Cancel/Save changes, Events you can manage with New event on the heading row, Edit/Cancel links. |
| S-6 phone `#manage` | none | Stacked; Club info open, other sections closed with chevrons; one open at a time. |
| S-7 Hiking, VP | as S-5 plus Members/Join requests | Members list with Remove (not on President or own row), Add member, Join requests ("No pending requests."). Hidden note "The danger zone is hidden...". |
| S-8 Robotics, President, `#manage-danger` | style | Danger zone with `--warn` left border, Transfer presidency, archive line. |
| S-9 Student Union Theater 1280x800 and 390x844 | 19c resource page | Showtimes in the Overview card, day headings, time column, rating pill, runtime, synopsis clamped to 2 lines on phones. Film icon in the header tile. |

Known differences (all listed in plan section 6, or new and judged fine):
- Sample data (17 members, dates, times, the seeded Robotics club has no announcements so no pinned card or badge in S-1).
- Quick facts show Category, Meets, Contact, Members (J-4); members preview names only for members (J-5).
- Top bar includes Study groups (19b); pill "You're Officer" (J-14); role note includes "post announcements" (J-10).
- New: the event row line includes the place ("6:00 PM · EPIC · Room 2100 · 6 spots left"); the phone mockup drops the place. Kept per the plan's row spec; it wraps to 2-3 lines at 390px.
- New: the Events section has a one-line hint under its heading (J-B3 below). The mockup has none.
- New: header buttons are 8px-radius white tiles with green text, as the mockup; the rest of the site's `.cc-button` is pill-shaped. Inside the club page all buttons use the spec's 8px radius.

## 6. Judgement calls (beyond plan section 7)

| # | Decision | Why / source |
|---|---|---|
| J-B1 | Built the final Phase B Manage panel directly instead of the Phase A carry-over first. | One-pass delivery; the intermediate state was never a deliverable on its own. Plan 5 Phase B task 7 ("replaces the Phase A carry-over"). |
| J-B2 | `.cc-count--warn` text uses `--on-warn`, not `--accent-ink`. | `--on-warn` is the existing token for text on `--warn` (the bell badge, pinned by `test_phase19a_theme_tokens`); same values in light (white) and a near-black in dark, so contrast equals the plan's figures. |
| J-B3 | The Events section shows "Post an event, then edit or cancel it here. Registrations and the waitlist are on each event's page." under its heading. | `test_phase7_events_ui.py::test_club_page_offers_post_an_event_only_to_someone_who_can_post_events` requires the text "Post an event" for a poster, and plan 5.4 says no other test may change. The line also tells managers where registrations are (plan task 7 note). |
| J-B4 | `role_note(flags)` has no `role_title` parameter. | The note is built only from flags (J-10); an unused parameter would be noise. |
| J-B5 | Spots text shows only for register/waitlist/registered/waitlisted rows; a "full" row shows just "Full" as its action, cancelled and past rows show no spots. | `_spots_text` says "Full, waitlist open" whenever `waitlist_cap > 0`, which is wrong once the waitlist itself is full; "Full · Full" would repeat. |
| J-B6 | Renamed the page's card hook to `cc-club-box`. | `.cc-club-card` already exists on the Clubs home (task 7) and its rules broke the club page layout. |
| J-B7 | On phones, signed in, the club page drops the `.cc-bell ~ main` 3.5rem top padding and gives the title 2.6rem right padding, so the bell floats over the green header. | Otherwise a blank strip sits above the header, unlike `club-page-phone.png`. |
| J-B8 | Opening `/clubs/<id>/#manage` (or any tab hash) scrolls to the top so the header and tabs show; `#manage-<section>` scrolls to that section. | Matches the Manage reference picture, where the header is visible. |
| J-B9 | On desktop, a Manage section's summary does not toggle (clicks are cancelled); on phones it is the accordion. | Plan: "every section stays open" on desktop. |
| J-B10 | Manage > Members shows "N active" as its hint; the Members tab's roster card is titled "Everyone · N". | Plan names the content but not these headings. |

## 7. Coordination notes

- **Group D:** with the owner's permission, three D files were edited exactly as the plan said
  (section 2 above). The one behaviour change in D's views: a signed-in user without the flag now
  gets **403** (not 302 + message) on announcement post, add/remove member (removing yourself is
  still the leave path), approve, decline and transfer submit; and successful Manage actions now
  redirect to `#manage-<section>`. Refusals raised inside D's functions (already a member, can't
  remove the president) still come back as 302 + message. `club_detail` now also shows a pending
  club to its `submitted_by` user. Please mention in the PR description.
- **Group E (task 11):** any test written against the old 302 for those actions will now see 403.
- **Group A:** only reads `Screening`, `Event.resource`, club fields and `user_can_edit_club_info`.
- Shared docs, `testqueries.md` and other groups' docs not touched. No design re-export needed.

## 8. For the owner

- Open decisions unchanged from the plan (defaults applied): archiving a club (J-12), a role picker
  (J-2), real unread state for announcements (J-6), a Profile Manage link for Officers and
  Treasurers (J-18).
- Not committed (brief said not to); the plan's "commit locally" step is the owner's call.
- The Cancel link in Manage > Events cancels immediately and notifies registrants, the same as the
  existing "Cancel event" button on the event page (no confirm step anywhere).
- Long rosters make Manage > Members long (no paging); fine for demo-size clubs.
