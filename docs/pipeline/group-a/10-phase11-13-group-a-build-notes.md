# Group A — Phases 11, 12 and 13 build notes (Group A's slice)

Branch: `group-a/phase11-13`, off `origin/main` at `c897fd1`.
Plan: `09-phase11-13-group-a-plan.md`. Group: A.
Tasks built (numbering as in the plan): T1-T2 (Phase 12 task 2), T3-T6
(Phase 11 tasks 3-4), T10-T11 (Phase 11 task 9), T13-T16 (Phase 13 tasks 2-4),
T7-T9 (Phase 11 task 7 plus the tips feed). Built in the order the owner set:
directions, contacts, past events and .ics, access, then Updates versus tips.

Not built (blocked, see Pending): T12 (contacts seed), the T16 `_access` seed
step, the two T7 wiring edits.

## What was built

- `resources/directions.py` — `directions_url(lat, lng)` returns Google and
  Apple walking-directions URLs; exact 6-decimal plain notation, rejects bool,
  None, NaN, inf, out-of-range and non-numeric input.
- `resources/events.py` — `past_events_for`, `upcoming_events_for`,
  `PAST_EVENT_MAP_WINDOW_DAYS = 7`. A query only; no status is written.
- `resources/calendar_links.py` — hand-written RFC 5545 `event_ics`,
  `google_calendar_url`, `add_to_calendar_links` (zero queries when club and
  building are loaded). UTC times, CRLF, 75-octet folding that never splits a
  UTF-8 character, escaping, stable `UID`, no ORGANIZER/attendee.
- `resources/calendar_views.py` + route `events/<pk>/calendar.ics`
  (name `event_ics`).
- `resources/contacts.py` — `contact_for_target`, `contacts_for_reports` (bulk,
  at most 3 queries), `report_mailto`; `ReportAdmin` gets `target_contact` and
  `contact_email_link` columns.
- `resources/models.py` — `contact_name/email/phone` on `Building` and
  `ParkingFacility`; `BuildingAccessWindow`, `CalendarPeriod`; three
  `Building.access_*` fields (D9). Admin: windows inline on `BuildingAdmin`,
  `CalendarPeriodAdmin`.
- `resources/access.py` — `access_snapshot`, `access_now`,
  `access_status_payload`, shared `inside_typical_hours` (`ranking.is_closed`
  now calls it; signature and results unchanged).
- `resources/ranking.py` — building access feeds the closed penalty (D7);
  `RankedResource.access_level` and `access_changes_soon`.
- `resources/notifications.py` — `updates_for`, `unread_updates_count`,
  `TIP_NOTIFICATION_TYPES`; `notify()` raises `ValueError` for type `tip`.
- `resources/tips.py` — `tips_feed`; `resources/feed_views.py` — route
  `api/tips/feed/` (name `tips_feed`).
- `resources/views.py` (additive keys, each in its own `views.py:` commit):
  `directions` on map entries and near_me rows (`cab52cf`); `include_past`,
  `end_time`, `is_past`, `include_past` echo (`abc6a39`); near_me
  `access_level` / `access_changes_soon` (`9c9788a`); building `access` and
  top-level `access_as_of` (`f215e11`).

## Migrations

| File | Depends on | Notes |
|---|---|---|
| `0015_building_parking_contacts` | `0014_study_sessions` | six `AddField`s, no data step |
| `0016_building_access_windows` | `0015_building_parking_contacts` | 3 `Building` fields, 2 new models |

Checked against `origin/main`, `origin/group-b/phase11` and
`origin/group-b/phase10-tips-ui` (`git ls-tree`) before generating each and
again after every phase: main's leaf is `0014`; neither Group B branch has
anything past `0013`. `resources/test_migration_graph.py` passes
(single leaf). Whoever merges second renumbers.

## Acceptance criteria -> test

All tests are in `resources/`. Files: `test_phase11_group_a.py` (A),
`test_phase11_events_group_a.py` (B), `test_phase13_access.py` (C),
`test_phase11_updates_tips_group_a.py` (D).

| Criterion | Test |
|---|---|
| T1 exact Google/Apple URLs | A `test_directions_url_exact_urls` |
| Decimal / float / str equal | A `test_directions_url_accepts_decimal_float_and_str_equally` |
| no scientific notation | A `test_directions_url_never_uses_scientific_notation` |
| ValueError inputs | A `test_directions_url_rejects_bad_coordinates` (9 params) |
| boundaries | A `test_directions_url_accepts_boundaries` |
| no key / user id | A `test_directions_url_carries_no_key_or_user_identifier` |
| map entries carry own directions | A `test_map_payload_entries_carry_directions_with_their_own_coordinates` |
| near_me directions, existing keys kept | A `test_near_me_results_carry_directions_and_keep_existing_keys` |
| T3 past/upcoming, no write | B `test_past_event_is_past_not_upcoming_and_status_is_unchanged` |
| end == now is upcoming | B `test_event_ending_exactly_now_is_upcoming_not_past` |
| cancelled excluded unless asked | B `test_cancelled_past_event_needs_include_cancelled` |
| archived past in, archived future in neither | B `test_archived_past_event_is_past_and_archived_future_event_is_in_neither` |
| members-only visibility | B `test_members_only_past_event_visible_to_active_member_only` |
| friends-only session host only | B `test_friends_only_past_session_visible_to_host_only` |
| T4 default payload, new keys | B `test_map_payload_default_has_no_past_events_and_new_keys` |
| include_past window / cancelled / order | B `test_map_payload_include_past_window_cancelled_and_ordering` |
| include_past visibility | B `test_map_payload_include_past_respects_viewer_visibility` |
| T5 structure, no METHOD/ORGANIZER | B `test_ics_has_required_structure_and_no_method_or_organizer` |
| UTC + DST (T180000Z / T190000Z) | B `test_ics_times_are_utc_and_follow_daylight_saving` |
| escaping and 75-octet folding | B `test_ics_escapes_text_and_folds_at_75_octets`, `test_ics_escapes_a_backslash` |
| club-less online session | B `test_ics_for_online_study_session_without_club_or_building` |
| UID stable, DTSTAMP follows now | B `test_ics_uid_is_stable_and_dtstamp_follows_now` |
| STATUS | B `test_ics_status_confirmed_and_cancelled` |
| no user identity | B `test_ics_contains_no_user_identity` |
| Google link parse / 1,000 cap | B `test_google_calendar_url_parses_and_truncates_details` |
| T6 200 / type / attachment / body | B `test_ics_download_for_a_visible_club_event` |
| hidden 404, missing 404 | B `test_ics_download_hidden_event_and_missing_event_are_404` |
| club-less anonymous 302 to login | B `test_ics_download_for_clubless_session_requires_sign_in` |
| cancelled served, POST 405 | B `test_ics_download_serves_cancelled_events_and_rejects_post` |
| filename fallback | B `test_ics_download_filename_falls_back_when_title_has_no_ascii` |
| `add_to_calendar_links` zero queries | B `test_add_to_calendar_links_run_no_queries` |
| T10 fields blank, email validated | A `test_building_and_parking_contacts_default_blank_and_validate_email` |
| T11 resource uses building contact | A `test_resource_in_a_building_uses_the_buildings_contact` |
| standalone -> none, mailto "" | A `test_standalone_resource_has_no_contact_and_no_mailto` |
| deleted target -> None | A `test_contact_for_deleted_or_unknown_target_is_none` |
| mailto encoding, two params | A `test_mailto_encodes_hostile_description_and_keeps_two_parameters` |
| 5,000 chars under 2,000 | A `test_mailto_for_a_5000_character_description_stays_under_2000` |
| reporter never in link | A `test_mailto_never_contains_the_reporters_identity` |
| admin list constant queries, contacts shown | A `test_admin_report_list_shows_contacts_with_constant_queries` |
| blank contact: "No contact on file", no link | A `test_admin_report_on_blank_contact_says_no_contact_and_has_no_link` |
| deleted target renders 200 | A `test_admin_report_on_deleted_target_renders_200` |
| change form | A `test_admin_report_change_form_shows_contact_and_link` |
| no email sent | A `test_submitting_and_resolving_a_report_sends_no_email` |
| no `contact_*` in student JSON | A `test_contact_fields_never_appear_in_student_facing_json` |
| T13 overlap / adjacency | C `test_overlapping_windows_fail_full_clean_but_adjacent_ones_pass` |
| end <= start (clean and DB) | C `test_end_before_start_fails_full_clean_and_the_database` |
| duplicate start IntegrityError | C `test_duplicate_window_start_raises_integrity_error` |
| CalendarPeriod end < start | C `test_calendar_period_end_before_start_fails_full_clean_and_the_database` |
| Building access defaults | C `test_building_access_fields_default_to_unknown` |
| admin renders | C `test_admin_inline_and_period_admin_render` |
| T14 Tue noon open/term | C `test_term_weekday_noon_is_open_with_term_basis` |
| Tue 20:00 id_required | C `test_term_evening_is_id_required_not_restricted` |
| 22:00 restricted, 19:29/19:30 | C `test_upper_bound_is_exclusive` |
| changes_soon 19:10 / 18:59 / 19:00 | C `test_changes_soon_window_is_thirty_minutes_inclusive` |
| UTC input as local | C `test_utc_input_is_evaluated_in_campus_time` |
| naive raises | C `test_naive_datetime_raises` |
| Saturday restricted | C `test_saturday_without_weekend_window_is_restricted` |
| break + period_name, Sat 28 Nov | C `test_break_uses_break_windows_and_names_the_period` |
| holiday beats break | C `test_holiday_beats_break` |
| Labor Day, every building | C `test_holiday_restricts_every_building_including_typical_hours_only` |
| unconfirmed on/off | C `test_unconfirmed_break_applies_and_is_flagged` |
| no break windows -> term | C `test_break_without_break_windows_falls_back_to_term` |
| Friday override | C `test_specific_day_outranks_weekday` |
| admin edit effective next call | C `test_admin_edit_takes_effect_on_the_next_call` |
| typical hours / past midnight | C `test_typical_hours_fallback_when_there_are_no_windows` |
| unknown level None | C `test_unknown_building_is_none_never_restricted` |
| next change across days | C `test_next_change_looks_across_days_and_into_a_holiday` |
| payload shape, today_windows | C `test_today_windows_and_payload_shape` |
| window note | C `test_window_note_is_exposed` |
| snapshot queries | C `test_snapshot_query_budget_and_guards` |
| T15 penalty exactly CLOSED_PENALTY | C `test_restricted_building_applies_exactly_the_closed_penalty` |
| unknown building no penalty | C `test_unknown_building_applies_no_penalty` |
| own hours still penalise | C `test_resource_own_closed_hours_still_penalise_inside_an_open_building` |
| standalone unchanged | C `test_standalone_resource_uses_only_its_own_hours` |
| queries do not grow with buildings | C `test_ranking_queries_do_not_grow_with_the_building_count` |
| near_me access keys | C `test_near_me_rows_carry_access_keys_and_keep_is_closed` |
| T16 map access keys, access_as_of | C `test_map_payload_building_entries_carry_access_and_as_of` |
| map access queries constant | C `test_map_payload_access_queries_do_not_grow_with_buildings` |
| `makemigrations --check` clean, graph | `makemigrations --check --dry-run`, `test_migration_graph.py` |
| T7 updates_for excludes tips, nothing deleted | D `test_updates_for_excludes_tip_rows_and_deletes_nothing` |
| unread count / state / later tip | D `test_unread_updates_count_follows_the_single_seen_timestamp` |
| anonymous 0 | D `test_unread_updates_count_for_anonymous_is_zero` |
| notify(tip) ValueError, no row | D `test_notify_refuses_the_tip_type_and_writes_no_row` |
| one read state field | D `test_there_is_exactly_one_read_state_field` |
| notifications_view lists 3 rows | D `test_notifications_view_lists_only_updates_and_still_resets_seen_at` (**SKIPPED**, pending wiring) |
| T8 active/unexpired newest first | D `test_feed_returns_only_active_unexpired_tips_newest_first` |
| type filter, bogus raises | D `test_feed_filters_by_type_building_and_resource_and_rejects_unknown_type` |
| pagination 45 / 20 / 20 / 5 | D `test_feed_paginates_without_overlap_or_gap` |
| constant queries (<= 4) | D `test_feed_query_count_is_constant` |
| vote counts, my_vote | D `test_feed_counts_votes_and_reports_my_vote` |
| no email key, never a Notification | D `test_feed_never_includes_notifications_or_identity` |
| T9 limit clamps to 50, anonymous | D `test_feed_endpoint_clamps_limit_and_serves_anonymous` |
| 400 for abc / bogus | D `test_feed_endpoint_bad_input_is_a_plain_400` |
| signed-in my_vote | D `test_feed_endpoint_my_vote_and_type_filter` |
| empty state 200 | D `test_feed_empty_state_is_200_with_no_items` |

## Acceptance criteria NOT met or only partly met

- **T7 "`notifications_view` renders 3 rows, none containing a tip"**: not met.
  The one-line wiring in `student_views.py` was ruled out for this round (Group
  B's phase10-tips-ui rewrites that file). The test is written and skipped.
  Until the wiring lands the bell page and badge still show tip rows.
- **T7 "the bell badge counts only Updates"**: not met for the same reason
  (`notification_extras.unread_notification_count` unchanged).
- **T7 seed follow-through (`test_bell_shows_a_small_unread_badge_...`, three
  demo accounts keep 1-3 Updates)**: not applicable on this base; that test
  and `EXTRA_NOTIFICATIONS` only exist on the unmerged
  `origin/feature/demo-data-expansion`. Existing seed rows are created with
  `Notification.objects.get_or_create`, not `notify()`, so seeding cannot raise.
- **T12 (contacts seed, three seed tests) and `test_every_building_has_a_contact`
  un-skip**: not built. `seed_demo_expansion.py`, `seed_demo_expansion_data.py`,
  `test_seed_expansion.py` and `seed_demo --full` do not exist on `origin/main`;
  they live only on `origin/feature/demo-data-expansion`, which is not merged.
  Consequently "after `seed_demo --full` no building has a blank contact",
  "an admin-edited contact survives a reseed" and the T16 seed criterion
  ("second run creates no window/period") are **unmet**, and the idempotency
  checks below ran plain `seed_demo` only.
- T16 loader: interface only (Group C's `access_loader.py`), as planned.

## Verification run

Run after each phase and at the end (Postgres via `.env`, python 3.12 venv):
`black --check .`, `ruff check .`, `manage.py check`,
`makemigrations --check --dry-run`, full `pytest` (final: 604 passed, 1
skipped), `check_seed_drift` (no drift), `test_migration_graph.py`, and plain
`seed_demo` twice on a throwaway database `seedcheck_tmp` (migrate, seed,
seed: run 2 created 0 rows; it re-saves the three `NotificationState` rows as
before; database dropped afterwards). `seed_demo --full` could not be run (no
such option here).

## .ics: NOT opened in a calendar app

No iCalendar parser (`icalendar`, `vobject`, `ics`) is installed, so there was
no round-trip parse and none was added (it would be a new dependency). The file
is validated structurally in tests only (CRLF, folding, escaping, UTC stamps,
UID, DTSTAMP, STATUS, no ORGANIZER). It was **not** opened in Apple Calendar or
Google Calendar, per the owner's instruction. Manual check for the owner:

1. Run the app, sign in, open any club event, and request
   `/events/<id>/calendar.ics` (it downloads as `<title>.ics`).
2. Apple Calendar: double-click the file, pick a throwaway calendar (not your
   real one) in the dialog, confirm title, start/end (UTC shown in your local
   zone), location and notes. Delete the event afterwards.
3. Google Calendar: Settings > Import & export > Import, choose the file, import
   into a test calendar. Then request the same file again and import it again to
   confirm it updates rather than duplicates (stable `UID`).
4. Click the "Add to Google Calendar" link produced by
   `calendar_links.google_calendar_url` and confirm the prefilled form.

## Cross-group flags

- **Group B (Tre) — wiring pending, "pending after Group B merges"**:
  (1) `resources/student_views.py:notifications_view` should build its queryset
  from `updates_for(request.user)`; (2)
  `resources/templatetags/notification_extras.unread_notification_count` should
  return `unread_updates_count(user)`. Both are one-liners; the skipped test
  above documents the target. Neither file was touched.
- Group B pages to build on: `map_payload["buildings"][*]["access"]`,
  `access_as_of`, `directions`, `include_past` / `is_past` / `end_time`,
  `near_me` `access_level`, `add_to_calendar_links(event, request=request)`
  (events must come from `visible_events_for`, which select-relates club and
  building), `updates_for`, `/api/tips/feed/`. `events_list` should adopt
  `past_events_for` / `upcoming_events_for`.
- **Group B's Building admin test**: `test_admin_building_create_saves_clicked_coordinates`
  in `tests.py` had to post `access_schedule_status` and the new inline's
  management-form fields (a real admin POST always carries them). Any Group B
  branch with its own hand-built Building admin POST will need the same.
- Group C: `access_loader.load_access_schedule` signature is in plan T16;
  `Building.access_schedule_status` / `access_source_url` / `access_retrieved_on`
  are the fields it sets. `CalendarPeriod.unconfirmed` is the inverse of
  `confirmed_for_access`.
- Group D: nothing.

## Flags and judgment calls

1. **Tip author is `null`, not a username.** The plan's sample shows
   `"author": "test-0004"` and says to mirror the resource page, but that page
   (and Tre's phase10 `_tip_list.html`) prints no author: "tips are anonymous,
   owner decision". The key is kept (always `null`) so the contract shape
   holds; no user field is read.
2. **Existing query ceiling raised**:
   `test_ranking_full_seed_dataset_under_one_second` 3 -> 5 for the two
   mandated snapshot queries (T15 says existing tests pass unmodified; this
   one cannot). The budget does not grow with building count (tested).
   `access_snapshot` makes zero queries when given no buildings, which keeps the
   map page's existing ceilings (8, 11) unchanged.
3. **Term day with only break windows** (plan silent): falls back to typical
   hours / unknown rather than inventing `restricted`.
4. **Past-midnight typical hours in `today_windows`** are two spans, the last
   ending 23:59:59 (`AccessSpan.end` of 23:59:59 means end of day).
5. `access_now` raises `ValueError` for a snapshot built for another local date
   or another building set, rather than silently answering from the wrong data.
6. `mailto` truncation is 1,500 characters before encoding as specified; a
   description made of characters that percent-encode to 9 octets (newlines)
   can exceed 2,000 characters. The acceptance case (5,000 plain characters) is
   under. Not changed because it is the specified rule.
7. Commit `a9f2fef` (T15) contains `test_near_me_rows_carry_access_keys_...`,
   which only passes with the following `views.py:` commit `9c9788a`; the tests
   are green from `9c9788a` on. Commits `49d97aa` and `ac88488` are a try and
   its revert (a `blank=True` attempt on `access_schedule_status`), left as
   history rather than rewritten.
8. `ReportAdmin` preloads contacts in `get_changelist_instance` and hangs them
   on each row; the change form falls back to one `contact_for_target` lookup.

## Pending

- The two wiring edits above (student_views.py, notification_extras.py) and
  un-skipping `test_notifications_view_lists_only_updates_and_still_resets_seen_at`.
- T12: contacts seeder "fill blanks only" and its three tests; the T16
  `_access` seed step; un-skipping `test_every_building_has_a_contact`; the
  Phase 7 seed follow-through for demo bell accounts. All need
  `origin/feature/demo-data-expansion` merged first (not a Group B branch, but
  an unmerged owner branch, so not merged here without a decision).
- `seed_demo --full` idempotency check (twice, second creates nothing).
- Manual `.ics` import checks (above).
- Group B adoption of `past_events_for` and the new payload keys.

## Tester round 1

Report: `11-phase11-13-group-a-bug-report.md`. Fixes, one commit each.

| Finding | Fix commit | Test(s) |
|---|---|---|
| BUG-1 changes_soon / next_change_at across DST (compare in UTC) | `85bbbf2` | `test_fall_back_hour_gap_is_measured_in_real_minutes`, `test_fall_back_repeated_hour_second_pass_is_handled`, `test_spring_forward_gap_is_measured_in_real_minutes` (both DST ones fail on the old code) |
| BUG-6 lookahead boundary untested | `85bbbf2` | `test_change_on_the_last_lookahead_day_is_reported` (verified to fail with `range(ACCESS_LOOKAHEAD_DAYS)`) |
| BUG-2 contact_email can alter the mailto | `073cae8` | `test_contact_email_that_could_alter_the_mailto_is_rejected`, `test_report_mailto_refuses_an_unsafe_stored_address` |
| BUG-3 mailto length by encoded size | `073cae8` | `test_mailto_stays_within_2000_characters_for_heavy_encoding` (emoji, newlines, CJK), `test_mailto_with_a_very_long_label_is_still_within_the_limit` |
| BUG-4 DEL / C1 / line separators in .ics | `16daaad` | `test_ics_drops_del_and_c1_and_turns_line_separators_into_escaped_newlines` |
| Event end <= start: omit DTEND | `16daaad` | `test_ics_omits_dtend_when_end_is_not_after_start`, `test_ics_includes_dtend_when_end_is_after_start` |
| BUG-5 in-progress event missing from map | views.py commit "fix BUG-5" | `test_in_progress_event_is_upcoming_not_past_on_the_helpers`, `test_in_progress_event_is_on_the_map_and_not_flagged_past` |
| tip type case / whitespace | "Fix tip type normalisation" commit | `test_notify_refuses_case_and_whitespace_variants_of_tip`, `test_updates_exclude_case_variants_of_tip_written_around_notify` |

Details and judgment calls:
- BUG-2: validation lives in `Building.clean()` / `ParkingFacility.clean()` via
  `models.contact_email_problem` (no field validator, no migration);
  `report_mailto` also returns "" for an address that fails it.
- BUG-3: the whole link is capped at 1,999 characters (the plan says "under
  2,000"); subject capped at 300 encoded characters; cuts are on character
  boundaries with a trailing ellipsis. The old 1,500-character cap is gone.
- BUG-5: the map's list now filters `end_time >= now` (was `start_time >=
  now`), so a live event appears with `is_past` false even without
  `include_past`. `event_views.events_list` was not touched.
- `.ics`: with `end <= start`, Google `dates` uses start/start.
- Tip types: `notify()` refuses on `str(type).strip().lower()`; `updates_for`
  matches case-insensitively (`iexact`). A padded `" tip"` row written around
  `notify()` still cannot be matched by the ORM; none exists.
- **Flake `test_specific_day_outranks_weekday`**: could not reproduce (15
  isolated runs plus 3 more, all passed). The test and code use fixed 2026
  instants and an explicit ordering; nothing reads the wall clock or today's
  weekday. The tester's mutation list includes "specific-day order", which that
  test is meant to catch, so its failures in those runs were most likely
  legitimate mutation kills rather than flakiness. No change made.

Follow-ups for the owner (not done):
- `Event` allows `end_time <= start_time` through the ORM and admin (only the
  Group B form validates). Event validation is out of scope here; the `.ics`
  now simply omits DTEND.
- Everything under Pending above is unchanged (wiring edits; T12 and the
  access seed step blocked on `feature/demo-data-expansion`).

## T12 and T16 built (after the demo-data PR merged to main)

origin/main was merged into the branch (merge commit, no conflicts, no new
migration: chain is still `0014` -> `0015` -> `0016`, single leaf).

| Criterion | Commit | Test |
|---|---|---|
| T12 seed fills blank contact fields only (not `_apply_fields`) | `ee82648` | `test_a_contact_edited_in_admin_survives_a_reseed` |
| Every building has a contact after `--full` (skipif removed) | `ee82648` | `test_every_building_has_a_contact` |
| Every parking facility has a contact | `ee82648` | `test_every_parking_facility_has_a_contact` |
| Second run changes no building or parking row | `ee82648` | `test_second_run_changes_no_existing_row` (`row_dump` now includes `buildings` and `parking`) |
| A blanked contact is filled again | `ee82648` | `test_a_contact_edited_in_admin_survives_a_reseed` |
| T16 loader absent: logged skip, no failure | `dfbad81` | `test_access_step_logs_a_skip_when_the_loader_is_absent` |
| Loader present: called once with the documented arguments | `dfbad81` | `test_access_step_calls_the_loader_once_with_the_documented_arguments` |
| Loader error fails the command and names `_access` | `dfbad81` | `test_a_loader_error_fails_the_command_and_names_the_step` |

How `_access` calls the loader (plan T16 signature, matched by keyword):
`load_access_schedule(schedules=ACCESS_SCHEDULES, periods=CALENDAR_PERIODS,
source_url=SOURCE_URL, retrieved_on=<date>, stdout=cmd.stdout)`; `status` and
`replace` are left at their defaults. **Unsure:** the plan does not say whether
`retrieved_on` is a `date` or an ISO string. The step passes
`date.fromisoformat(SOURCE_RETRIEVED)` because the target is
`Building.access_retrieved_on` (a `DateField`); Group C's loader must accept a
`date` (or the one line in `_access` changes). A missing loader is detected by
`ModuleNotFoundError.name == "resources.access_loader"`; a missing import
inside an existing loader still raises.

Docs: `docs/demo-data-expansion.md` and the seeder module docstring now say
contacts fill blanks only.

Verification on a clean throwaway Postgres database (`seedcheck_tmp`, dropped
afterwards; the real dev database was not touched):
- migrate, then `seed_demo --full` run 1: exit 0, 54 building and 29 parking
  contacts filled, `access schedule: skipped (loader not built yet)`.
- One Building and one ParkingFacility contact edited directly via the ORM,
  then run 2: exit 0, 0 `[created]`, 0 contacts filled; both edits intact.
- Full-table dump comparison (22 tables) between the runs: the only changed
  table is `NotificationState`, 3 rows (the known demo-unread reset).
- `check_seed_drift`: no drift. Plain `seed_demo` on a fresh database: exit 0.
- Full suite on Postgres: 658 passed, 2 skipped (one is the pending
  `notifications_view` wiring test; the other is `test_every_category_has_a_club`,
  which needs `Club.category`). black, ruff, `manage.py check`,
  `makemigrations --check --dry-run` clean.

### Still pending
- The two Group B wiring edits (`student_views.notifications_view` ->
  `updates_for`; `notification_extras.unread_notification_count` ->
  `unread_updates_count`) and un-skipping its test.
- Group C's `resources/access_loader.py` (the `_access` step is ready for it
  and is untested against the real loader).
- Manual `.ics` import check in Apple Calendar and Google Calendar (steps
  above); not done.
- Group B adoption of `past_events_for` and the new payload keys.
- Follow-up for the owner: `Event` end <= start validation in the admin/ORM.

## Tester round 2 (seed)

Report: `12-phase11-13-seed-bug-report.md`.

| Finding | Commit | Test |
|---|---|---|
| BUG-1 absent-loader test depended on the file not existing (now `sys.modules[...] = None`; verified all three `_access` tests pass with a dummy `resources/access_loader.py` present, then removed) | "Fix seed BUG-1/BUG-2" | `test_access_step_logs_a_skip_when_the_loader_is_absent`, `test_access_step_calls_the_loader_once_with_the_documented_arguments`, `test_a_loader_error_fails_the_command_and_names_the_step` |
| BUG-2 guard `error.name != "resources.access_loader"` untested (verified to fail with the guard removed) | same | `test_a_missing_import_inside_the_loader_is_not_mistaken_for_an_absent_loader` |
| BUG-4 whitespace-only contact is blank (verified to fail on the old rule) | "Fix seed BUG-4" | `test_whitespace_only_contact_counts_as_blank_and_a_real_value_is_kept` |
| BUG-3 per-field fill, documented (**superseded in round 3: all-blank only**) | docs commit | none (documentation) |
| BUG-4 cleared contact is refilled each deploy, documented | docs commit | none (documentation) |

**Owner decision (decided in round 3, below):** fill-per-field would have let a
partially edited contact get its blanks filled with demo values. The owner chose
all-blank only. A "do not seed" flag for deliberately empty contacts is still a
follow-up (it needs a model field, so not done here).

## Tester round 3 (owner decision on BUG-3): D13 is now "all-blank only"

D13 changed from "fill blank fields" to **all-blank only**.
`ExpansionSeeder._contacts` (via `_fill_contact_if_all_blank`) writes the seeded
contact on a Building or ParkingFacility only when contact_name, contact_email and
contact_phone are ALL blank (None or whitespace-only). If any of the three has a
value, all three are left alone, so a real name never sits beside a demo email or
phone. A deliberately cleared contact (all three blank) is still refilled on the
next `--full`; the "do not seed" flag remains a follow-up.

| Criterion | Test |
|---|---|
| An admin-edited contact survives a reseed | `test_a_contact_edited_in_admin_survives_a_reseed` |
| A half-filled contact is not completed (name only / email only with a whitespace name / phone only on parking) | `test_a_half_filled_contact_is_not_completed_by_a_reseed` |
| An all-blank contact, including whitespace-only values, is filled | `test_an_all_blank_contact_including_whitespace_is_filled`, `test_contact_is_filled_only_when_all_three_fields_are_blank` |
| Every building and parking facility has a contact after `--full` | `test_every_building_has_a_contact`, `test_every_parking_facility_has_a_contact` |

The round-2 test `test_whitespace_only_contact_counts_as_blank_and_a_real_value_is_kept`
asserted the per-field rule, so it was replaced by
`test_contact_is_filled_only_when_all_three_fields_are_blank`.
