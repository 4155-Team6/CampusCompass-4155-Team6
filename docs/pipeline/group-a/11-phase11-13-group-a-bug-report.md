# Phase 11-13 Group A - tester bug report (round 1)

Branch `group-a/phase11-13` at 2c13365. Tested by running the full suite, black, ruff,
makemigrations --check, migrate/reverse/seed on a throwaway Postgres database, hand-written
probe tests (kept in the scratchpad, not in the repo) and 18+ mutations on a scratch copy.

**Verdict:** the slice is solid. No critical bugs. The full suite passes (604 passed, 1 skipped),
lint is clean, migrations apply and reverse. Four real defects (3 minor, 1 major-ish edge) and
three coverage gaps.

**Count by severity:** critical 0, major 1, minor 4. (Carried over from earlier rounds: none.)

---

### BUG-1: changes_soon and next_change_at are wrong across the fall-back DST hour

**Severity:** major (limited blast radius: only boundaries between 01:00 and 03:00 local on the
transition day)
**Category:** edge case
**Location:** resources/access.py, `access_now` (`next_change_at - local` and `moment <= local`)
**Cross-group:** no

**What broke**
`local` and `moment` share the same `ZoneInfo` object, so Python compares and subtracts them by
naive wall-clock time, ignoring the UTC offset. On 2026-11-01 (clocks go back at 02:00) the
reported gap is wrong.

**Steps to reproduce**
1. Building with `typical_open_time=22:00`, `typical_close_time=02:00`, no windows.
2. `access_now(b, datetime(2026,11,1,1,50, tzinfo=ZoneInfo("America/New_York")))` (01:50 EDT,
   fold 0).

**Expected:** next change is 70 real minutes away (02:00 EST), so `changes_soon` is false.
**Actual:** `changes_soon=True`, `next_change_at=2026-11-01 02:00-05:00` (actual delta 1:10:00).
The same happens for a `sunday` 00:00-02:00 window at 01:45 (actual 1:15, reports True).
Spring-forward (2027-03-14) was fine in the probes.

**Notes:** compute the difference in UTC (`.astimezone(timezone.utc)`) for both the `<=` test and
the subtraction. No test covers a DST day for access.

### BUG-2: contact_email accepts a value that breaks the mailto structure

**Severity:** minor (admin-entered, admin-only)
**Category:** edge case / security
**Location:** resources/contacts.py `report_mailto` (`mailto:{contact.email}?...` unencoded)

**What broke / Steps**
`Building(contact_email="x?bcc=evil@y.com")` passes `full_clean()` (Django's EmailValidator allows
`?`, `=`). `report_mailto` then produces `mailto:x?bcc=evil@y.com?subject=...&body=...`, a second
`?` and an attacker-chosen `bcc` header.

**Expected:** only subject and body parameters, per plan T11. **Actual:** as above.
**Notes:** `quote(contact.email, safe="@")` or refuse to build the link if the email contains
`?`, `&`, `=` or whitespace. Description and label injection (CR/LF, `&`, `?`) are handled
correctly.

### BUG-3: mailto link far exceeds the 2,000 character limit for non-ASCII or newline-heavy reports

**Severity:** minor
**Category:** edge case
**Location:** resources/contacts.py `MAX_REPORT_CHARS_IN_MAILTO` and `report_mailto`

**What broke / Steps**
Truncation counts characters, not encoded length. `report_mailto(t, "\U0001F600"*1500)` is 18,121
characters; 1,500 newlines gives 4,621; CJK text is about 9 characters per character.
**Expected:** link under 2,000 characters (plan T11 acceptance, and the module comment).
**Actual:** only the plain-ASCII 5,000 character case is under. The build notes admit the newline
case (flag 6); emoji/CJK is not mentioned.
**Notes:** truncate on the encoded length instead (loop until `len(link) < 2000`).

### BUG-4: control characters other than C0 survive into .ics text

**Severity:** minor
**Category:** edge case
**Location:** resources/calendar_links.py `_escape_text`

**What broke / Steps**
Description containing `\x7f` (DEL) and ` ` (LINE SEPARATOR) is written verbatim.
`_escape_text` strips only characters below U+0020. RFC 5545 TEXT excludes all CONTROL
characters (includes 0x7F), and some parsers treat U+2028/U+0085 as a line break.
**Expected:** no raw control or line-separator characters in the file.
**Actual:** output contained `0x7f` and `0x2028` (probe). CRLF header injection through titles and
locations is correctly neutralised (they become a literal `\n`, no extra property).

### BUG-5: an event in progress is on neither the map's upcoming list nor its past list

**Severity:** minor
**Category:** edge case / integration
**Location:** resources/views.py `map_payload` (upcoming `start_time__gte=now`; past `end_time__lt=now`)

**What broke / Steps**
Active event with `start_time = now - 1h`, `end_time = now + 1h`, in a building:
`map_payload(include_past=True)["events"]` does not contain it. The pre-existing `start_time >= now`
filter now also leaves a gap beside the new past definition, so with `include_past=True` the map
loses events that are happening right now.
**Expected:** a live event should be listed (is_past false) or the gap documented.
**Notes:** the plan did not specify this; flagging because `is_past` and the helper definitions
make the gap visible. Filter upcoming on `end_time__gte=now` instead.

### BUG-6 (coverage gap, not a runtime defect): access lookahead range is untested

**Severity:** minor
**Category:** unit
Mutation `range(ACCESS_LOOKAHEAD_DAYS + 1)` -> `range(ACCESS_LOOKAHEAD_DAYS)` in `access_now`
leaves all 376 tests green. Add a test that the change on day 7 is found.

### Observations (not filed as bugs)

- Notification types are free text: `notify(type="Tip")`, `" tip"`, `"TIP"` are accepted and show
  in Updates (plan specifies exact `"tip"`). Worth a one-line normalisation.
- `Event` allows `end_time <= start_time` via the ORM/admin; the `.ics` then has
  DTEND before DTSTART (probe: `DTSTART 20261016T181220Z`, `DTEND 20261015T181220Z`). The Group B
  form validates; the admin does not.
- `limit=1_0` and `limit=%20%205` are accepted as ints (Python int parsing); harmless.
- Two later mutation runs listed `test_specific_day_outranks_weekday` among failures that had
  nothing to do with the mutation; possible time-dependence/flakiness in that test (see
  "could not run").

---

## Acceptance criteria

All built criteria in plan sections Phase 1-5 have a named test that passes, except:

- T7 `notifications_view` renders 3 rows and badge counts only Updates: **not met by design**
  (wiring deliberately pending; test skipped). Not filed as a bug.
- T12 seed criteria and T16 seed step: not built (blocked); not tested.
- Everything else: pass. Mutation spot-check (each mutation was caught by the named test):
  changes_soon `<=`, fold width (two variants), updates exclude, notify guard, past `<=`,
  upcoming `>`, mailto safe chars, ranking `or`->`and`, feed `active()`, naive tz, holiday
  precedence, UTC conversion, my_vote, limit clamp, STATUS, unconfirmed flag, 6 dp, specific-day
  order, anonymous-session redirect, UID, mailto truncation, typical past midnight.
  One mutation survived (BUG-6).

## What held up well

- No tip row can reach `updates_for` or `unread_updates_count` (exact type "tip"); legacy rows are
  kept; a single read state; anonymous gives 0; a future `seen_at` gives 0.
- Feed: all bad inputs 400 with plain messages, huge integers do not 500, anonymous 200, POST 405,
  HEAD 200, `Vary: Cookie`, no email key, author null.
- .ics: CRLF, every line <= 75 octets (multibyte folded on character boundaries, round trip
  unfolds to the original), `,` `;` `\` escaped, CRLF injection neutralised, filename slug safe
  (`etcpasswd-x-y.ics`), members-only and anonymous club-less handled, 404 for missing, POST 405.
- Admin queue: contact fields HTML-escaped (script/img/b), non-staff and anonymous get 302,
  no email sent (outbox 0), no `contact` in map_payload or near_me JSON.
- Access precedence, boundaries (19:29/19:30, 21:59/22:00, 18:59/19:00 inclusive), unknown
  building -> None, unconfirmed flag, empty CalendarPeriod table, snapshot misuse raises.
- Migrations 0015/0016 apply, reverse to 0013 and re-apply cleanly on Postgres; existing
  rows get `access_schedule_status=unknown` and blank contacts; `makemigrations --check` clean;
  `seed_demo` twice and `check_seed_drift` ("No drift found") on a throwaway DB.
- Full suite 604 passed, 1 skipped; black and ruff clean.

## What I could not run

- `.ics` in a calendar app (instructed not to); no third-party iCalendar parser installed, so only
  structural validation.
- `seed_demo --full`, T12, T16 `_access` seed step (not on this base).
- The `notifications_view` / bell badge wiring (Group B files, pending).
- The "escape semicolon" mutation did not apply (pattern mismatch), so `;` escaping rests on the
  existing test only.
- A non-ASCII summary through a real browser/mail client for BUG-3.
- Flakiness check for `test_specific_day_outranks_weekday` not completed.
