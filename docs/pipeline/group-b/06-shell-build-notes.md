# Group B — Phase 6-UI shell build notes (for the tester)

- **Group:** B
- **Phase:** 6-UI of `docs/pipeline/group-b/05-06-plan.md` (club membership
  screens), built as **page shells only**. Branch `group-b/phase-6`, built
  on top of `group-b/phase-5a`.
- **Owner decision (2026-09-29):** Group D's Phase 6 tasks 6–8 functions and
  permission helpers (plan §4 D2–D3) don't exist yet. So the pages and their
  layout are built and read only existing data (`Club`, `ClubRole`,
  `ClubMembership`, `Club.objects.visible()`). Every membership action is a
  visibly disabled button with a "Coming soon: … opens once club membership
  is switched on." note. There are no POST handlers and no `<form>`
  elements on these pages. Nothing creates, updates or deletes a `Club` or
  `ClubMembership` row. Group D's rules are **not** reimplemented.

## How to run it

Same as 5A (`05a-build-notes.md`): `migrate`, `seed_demo`, `runserver`. No
new migrations, settings or dependencies; `makemigrations --check` is clean.
To see the president views, sign in as a user who holds an active rank-1
membership on an approved club (or any staff user). Seeded accounts need
Group A's A0 before they can sign in; locally, use `createsuperuser` (staff).

Tests: `pytest`. The new ones are at the end of `resources/tests.py`, under
"Phase 6-UI shells (Group B)". There are 87 cases, counting parametrize.

## What exists

| URL | Who sees what |
|---|---|
| `/clubs/<id>/` | 404 unless approved (unchanged). **Anonymous:** "Sign in to join" → `/accounts/login/?next=/clubs/<id>/`. **Signed in, no membership (or `removed`):** disabled "Request to join" + note. **Requested:** "Join request pending", no button. **Active member:** "You're <role>", disabled "Leave club" + note. **President or staff:** also a "Members" link. The page never lists members. |
| `/clubs/<id>/members/` | Anonymous → login redirect. Non-approved club → 404 (even for staff). Fails the check → 403 (the body has no member data). Passes: "Active members" (full name, username, role title; by role rank, then username) with a disabled **Remove** on every row except rank-1 rows and the viewer's own row; "Pending requests" (the `requested` rows, read-only) with disabled **Approve** / **Decline**; a disabled "Add member by username" input and button; links to Transfer presidency and back to the club. There is no role picker. |
| `/clubs/<id>/transfer/` | Same access rules as members. It lists the club's active members, except the viewer and rank-1 holders, as disabled radio buttons inside a disabled fieldset, with a disabled "Transfer presidency" button. The empty state is "There are no other active members to hand the presidency to." |
| `/clubs/<id>/leave/` | Anonymous → login redirect. Non-approved → 404. **Active member (including the president):** "Leave <club>?" with a disabled "Leave club" button and a "Stay in the club" link. **Anyone else signed in** (requested, removed, no membership, staff non-member): **302 to `/clubs/<id>/`** (chosen over 403 because the club page shows their real state, and the redirect reveals nothing more than it). |
| `/profile/` "My clubs" | Each club name links to `/clubs/<id>/`. A "Members" link to `/clubs/<id>/members/` appears where the check passes. |
| Succession | `_succession_banner.html` ("Awaiting a new president", and for the nominee disabled **Accept** / **Pass it on**) is included on the club page. It is driven by `awaiting_president_confirmation` and `is_nominee`, which `club_detail` **always sets to False** (commented as waiting on D's `Club.awaiting_president_confirmation` / `Club.nominated_president`). So nothing shows today. |

Every club view (`club_list`, `club_detail` and the three new ones) is
wrapped in `require_safe`, so any POST (or PUT and so on) is a 405 before
anything else runs, for every user.

## The placeholder permission check

`resources/club_pages.py` → `is_president_or_staff(user, club)`:

- True for `user.is_staff`, or for an **active** membership on that club
  whose role has **rank 1**, read directly from `ClubMembership` / `ClubRole`.
- False for everyone else, anonymous included.

It is deliberately narrower than the real rules. A Vice President, who has
`can_approve_members` / `can_manage_members` in D's default roles, gets a
403 today. That's safe (no member data leaks), but a VP can't see the
members page until D's helpers land. It is the only access check, used by
the members page, the transfer page, the club page's Members link and the
profile's Members links. Swap it out when D lands:

- members page, club-page link, profile link →
  `user_can_approve_members(user, club) or user_can_manage_members(user, club)` (D3)
- transfer page → the president check that goes with `transfer_presidency`
  (D2/D3; D hasn't named it yet)

## What each disabled control will call (plan §4 D2–D3)

| Control | Page | Group D function (becomes a POST form) | Shown only when (D3) |
|---|---|---|---|
| Request to join | club page | `request_to_join(user, club)` | signed in, `user_membership(user, club)` is None (or re-joinable, per D) |
| Leave club | club page → `/leave/` | a link to the confirm page, then `leave_club(user, club)` | active member |
| Approve / Decline | members | `approve_request(approver, membership)` / `decline_request(approver, membership)` | `user_can_approve_members` |
| Pending requests list | members | reads `pending_requests(club)` | `user_can_approve_members` |
| Add member by username | members | `add_member(officer, club, username)` | `user_can_add_members` |
| Remove | members | `remove_member(officer, membership)` | `user_can_manage_members`; never the president's or viewer's own row |
| Transfer presidency | transfer | `transfer_presidency(president, club, new_president)` | the president |
| Accept / Pass it on | club page (banner) | `accept_nomination(user, club)` / `pass_nomination(user, club, to_user)` | `club.awaiting_president_confirmation` and the viewer is `club.nominated_president` |

Each will turn D's `ValidationError` into an on-page message, per the plan.

## Acceptance criteria (shell versions, as briefed)

| Criterion | Status | Covered by |
|---|---|---|
| Access rules: anonymous / non-member / requester / member / VP / president / staff / non-approved | Met | `test_members_and_transfer_pages_are_president_or_staff_only`, `test_membership_shell_pages_send_anonymous_visitors_to_sign_in`, `test_membership_shell_pages_are_404_for_a_club_that_is_not_approved`, `test_leave_page_shows_a_disabled_confirm_to_an_active_member`, `test_leave_page_redirects_anyone_who_is_not_an_active_member_to_the_club` |
| No page's POST changes rows (405) | Met | `test_club_pages_refuse_posts_and_change_no_rows` (5 pages × 4 viewers, snapshot of all Club and ClubMembership rows) |
| Buttons render disabled; no `<form>` on shell pages | Met | `test_club_page_shows_a_disabled_request_to_join_…`, `…_disabled_leave_button_…`, `…_neither_button_while_a_request_is_pending`, `test_members_page_lists_members_and_requests_with_every_action_disabled`, `test_transfer_page_lists_other_active_members_as_a_disabled_choice` |
| Remove never on the president's or viewer's own row | Met | `test_members_page_never_offers_remove_on_the_president_or_the_viewer` |
| Member data never shown to someone failing the check | Met | `test_member_data_is_never_shown_to_someone_who_fails_the_check`, `test_club_page_links_to_members_only_for_the_president_or_staff` |
| Succession banner hidden | Met | `test_succession_banner_stays_hidden_until_group_d_adds_the_flag` (plus `test_succession_partial_renders_disabled_nominee_controls_when_flagged`, which renders the partial with the flags on) |
| DB text escaped | Met | `test_club_and_member_names_are_escaped_on_the_shell_pages` (club name and member first name) |
| Profile links; no role picker | Met | `test_profile_my_clubs_links_to_club_pages_and_members_where_allowed`, plus `<select` absence on the members page |

The plan's real Phase 6-UI criteria (a request creates a row, approval makes
it active, and so on) are **not met by design**. They need D2–D3.

## Manual checks

1. On a phone width (375px) and on desktop: the members page rows wrap
   cleanly, and disabled buttons read as disabled (grey, not-allowed cursor).
2. The club page as each kind of user: the right single button, the note,
   and the Members link only for president or staff.

## Deviations and decisions to confirm

- **`require_safe` on the existing `club_list` and `club_detail` too**
  (Group B's own 5A views): POST there is now 405 instead of rendering the
  page. Nothing posted to them before.
- **The club page's "Leave club" is a disabled button, not a link to the
  leave page** (as briefed). So `/clubs/<id>/leave/` is reachable only by
  typing the URL for now. When D lands, the button becomes a link to it.
- **Leave page for non-members: 302 to the club page** rather than 403.
- **Transfer page is linked from the members page** ("Transfer presidency")
  so it's reachable without typing a URL. The brief didn't name an entry
  point.
- **Transfer list leaves out rank-1 holders and the viewer.** That's display
  only. D's `transfer_presidency` stays the rule.
- **A `removed` member sees the disabled "Request to join".** D hasn't said
  whether a removed user may re-request (D2). Since the button is disabled,
  this doesn't commit to anything.
- **A VP gets 403 on the members page** until D's helpers replace the
  placeholder (see above).
- The `/clubs/` list row doesn't show "Awaiting a new president" yet (plan
  task 4 mentions it). It can be added with the real flag.

## Cross-group flags

- **Group D (D2, D3):** everything above waits on these. D's answers are
  still needed on what a declined request becomes, whether `removed` users
  may re-request, which flag lets officers add members
  (`user_can_add_members`), and the name of the president check for transfer.
- **Group A (A3):** the nomination notification. The banner only needs D's
  flag, but the plan's succession criterion also needs the bell (5C).
- The known flaky Group D test `test_reports_are_ordered_newest_first` is
  untouched.
