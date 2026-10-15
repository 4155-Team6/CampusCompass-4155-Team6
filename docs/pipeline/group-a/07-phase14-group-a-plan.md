# Group A — Phase 14 build plan (friends and study sessions, Group A's slice)

> Sub-plan. Elaborates `docs/pipeline/shared/01-plan.md`, "Phase 14 — Friends
> and study sessions," tasks 2, 3, 6, 9, 10 (tagged `[Group A]`) plus the
> parts of tasks 4 and 5 that don't require Group D's `Friendship` model.
> Task 1 (`Friendship` itself, `[Group D]`), task 7 (Study page UI,
> `[Group B]`) and task 8 (Friends page UI, `[Group B]`) are **not** in this
> plan. Nothing in `docs/pipeline/shared/01-plan.md` is relitigated here —
> tech stack, models owned by other groups, and the Phase 14 design notes
> (8-9 Oct) are all treated as settled.

## A note on how this plan was produced

The owner's instructions for this round say the architect "has AskUserQuestion"
and should ask the owner directly about the open calls below rather than
guessing. No such interactive tool was available in this session. Given a
hard deadline schedule and an explicit standing instruction elsewhere in this
project to make the reasonable call and keep moving rather than stall on a
question nobody's there to answer, every genuinely open call below was
**decided**, not left blank, using the same "owner decision during planning"
pattern `03-phase7-registration-build-notes.md` already used for Phase 7's
equivalent gap (event-management permission reusing `can_post_events`). Each
one is called out explicitly in section 4 so the real owner can overturn it
with a one-line correction instead of having to reverse-engineer intent from
code. None of them touches another group's models or contracts — if they had,
they'd block the plan instead of being decided here.

---

## 1. Project summary

This is Group A's slice of Phase 14: the backend and data model changes that
let students create and join study sessions — scheduled get-togethers tied to
a time and, optionally, a place — reusing the same `Event`/`EventRegistration`
machinery Phase 7 already built for club events. A study session has no club:
anyone signed in can host one, invite people, and see who's coming, the same
way a club officer manages a club event today. Five of the ten Phase 14 tasks
(4, 5, 6, 9, 10) also need to know who is friends with whom, and the
`Friendship` model that answers that question is Group D's, not yet built.
This plan builds everything that doesn't need it now, and designs — without
implementing — the exact interface the rest will plug into once Group D's
model lands.

Tech stack: per `docs/pipeline/shared/01-plan.md` — no changes.

---

## 2. What already exists, read in full before this was written

- `resources/models.py` — `Event`/`EventRegistration` (Phase 7). `club` is a
  **required** `ForeignKey(Club, on_delete=CASCADE)`. `building` and
  `location_detail` are already nullable/optional. `event_type` already has a
  `STUDY` choice meaning "a club's own study-themed event," distinct from what
  Phase 14 needs.
- `resources/events.py` — all Phase 7 registration/waitlist/overlap/
  notification/archive-on-departure logic. Every management action
  (`officer_remove_attendee`, `admit_past_capacity`, `cancel_event`,
  `reactivate_event`) gates on `user_can_post_events(actor, event.club)`
  **called directly**, four times, with no branch for `event.club is None`.
  Because `.filter(club=None)` matches zero `ClubMembership` rows rather than
  raising, every one of those four calls would silently return "not allowed"
  for literally everyone — including the session's own host — if `club` just
  became nullable with no other change. This is the real gap task 2 has to
  close, not a side issue.
- `resources/clubs.py` — `user_can_post_events(user, club)` (line 155):
  requires a real `Club`, checks `ClubMembership`/`ClubRole.can_post_events`.
  No code path anywhere in this project currently answers "may this user
  manage this thing" without a club in the picture.
- `resources/events.py`'s `visible_events_for(user)` starts from
  `Event.objects.filter(club__status=Club.Status.APPROVED)` — this **excludes
  every row with a null `club` outright**. Left as-is, a club-less session
  would be invisible everywhere (Events tab, map, search, its own detail
  page) the instant `club` became nullable. This is the second real gap.
- `resources/views.py`'s `map_payload()` builds each map pin's event entry
  with `"club_name": event.club.name` — an **unguarded attribute access**
  that raises `AttributeError` the first time a club-less event with a
  building reaches that list comprehension.
- `resources/templates/resources/event_detail.html` line 136:
  `{% url 'club_detail' event.club.pk %}` — a club-less event hits this
  unconditionally (it's outside any `{% if event.club %}` block) and Django's
  `{% url %}` tag raises `NoReverseMatch` (unlike a plain `{{ event.club.name
  }}` variable lookup elsewhere in the same template, which fails silently to
  an empty string). This file is Group B's per its own header comment, but a
  Group A migration landing first would make this page 500 for any visible
  club-less event, so it's flagged here rather than discovered live.
- `resources/event_views.py` / `resources/event_forms.py` — both headed
  "Group B" in their own docstrings. `event_create(request, club_id)` always
  requires a club in the URL; there is no club-less creation entry point
  today. `EventForm.Meta.fields` lists the current club-event fields only.
- `resources/notifications.py` — `notify(user=, type=, message=, link_url=)`,
  a thin `Notification.objects.create(...)` wrapper. No read state, no
  dedup — callers decide when to call it.
- `resources/ranking.py` — Phase 4's weighted score. Task 10's "friend has
  registered" bonus would need a resource-id → friend-registration lookup
  that doesn't exist and is explicitly `[confirm]` in the master plan itself.
- `resources/test_phase7_models.py`, `resources/test_events.py`,
  `resources/test_phase7_events_ui.py` — every `Event.objects.create(...)` in
  these three files passes `club=` explicitly; none currently exercises
  `club=None`. `test_event_creation_and_default_ordering` asserts
  `str(sooner) == f"Sooner meetup ({club.name})"` — this still passes
  unchanged (that test's club is never null) but is the exact line that shows
  `Event.__str__` needs a null-club guard before anything else does.
- Confirmed by direct search: no `Friendship`, `BuildingAccessWindow`,
  `CalendarPeriod`, `StudyRoom`, `RoomBooking` or `RoomBlock` model exists
  anywhere in `resources/models.py` today.

---

## 3. Phased breakdown

### Phase 14a — Group A, buildable now

**Deliverable:** a signed-in student can create a study session with no club
attached, host it, manage it (edit, cancel, reactivate, remove an attendee),
and have other students register/check in and get notified — for an **open**
session. A **friends-only** session exists in the schema and fails closed
(visible and joinable only by its host) until Phase 14b lands; it does not
leak to anyone it shouldn't. Every acceptance criterion below is testable
today with `pytest`, no UI required (Group B's Study page, task 7, is a
separate branch stacked on this one, same relationship Phase 7's UI branch
had to its own registration-logic branch).

**Tasks**

1. **`Event`/`EventRegistration` model changes** (plan task 2, minus the
   friends-only enforcement itself).
   - Migration: `club` becomes `null=True, blank=True` (keep
     `on_delete=CASCADE` — deleting an actual club still cascade-deletes its
     own events, unchanged; a session's `club` is always `None` from
     creation and never transitions, so this doesn't change that behavior).
     No backfill needed — every existing row already has a club.
   - New `Event.EventType.STUDY_GROUP = "study_group", "Study group"` —
     **distinct** from the existing `STUDY` choice (a club's own
     study-themed event; `ranking.py`/event-type filters elsewhere must keep
     telling the two apart, which they will automatically since these are
     two different string values in the same enum).
   - New fields on `Event`:
     - `meeting_mode` — `CharField`, choices `IN_PERSON` / `ONLINE` /
       `HYBRID`, default `IN_PERSON` (harmless default for the ~10 existing
       seeded club events, which are all in person; new sessions should pick
       explicitly, but the field can't be required at the DB level without
       breaking the migration on existing rows).
     - `visibility` — `CharField`, choices `OPEN` / `FRIENDS_ONLY`, default
       `OPEN`.
     - `course_tag` — `CharField(max_length=50, blank=True)`.
     - `external_link` — `URLField(blank=True)`.
   - `Event.clean()` (new): reject `external_link` that doesn't start with
     `https://` (message constant `EXTERNAL_LINK_MUST_BE_HTTPS`); reject
     `members_only=True` when `club_id is None` (message constant
     `MEMBERS_ONLY_REQUIRES_CLUB` — `members_only` is a club-membership
     concept, meaningless without a club, and must not be confused with the
     new `visibility` field). `rel="noopener noreferrer"` on the rendered
     link is Group B's template concern, not enforced here.
   - `Event.__str__` guarded: `f"{self.title} ({self.club.name if self.club_id else 'study session'})"`.
     This is the single most important line in this task not to get wrong —
     every `str(event)` call in Django admin, logging, and the existing test
     suite goes through it, and it is the first thing that breaks the moment
     `club` becomes nullable.
   - New `EventRegistration.reminder_sent = models.BooleanField(default=False)`
     — see task 4 below (session reminders). Flagged as a data-model change
     beyond what the master plan's task 2 literally names; see section 4.
   - `EventAdmin`: add `meeting_mode`, `visibility` to `list_display` and
     `list_filter`. No crash risk from a null `club` in `list_display` —
     Django admin already renders a null FK as `-`.

2. **Permission helper for a club-less event** (closes the real gap above).
   - New `events.py` function:
     ```python
     def user_can_manage_event(actor, event: Event) -> bool:
         """Whoever may cancel, edit, reactivate, or manage attendees for
         this event. A club event still goes through
         `user_can_post_events` unchanged. A club-less study session has no
         officer role to check — its host (`event.created_by`) may always
         manage their own session, full stop, no role lookup (owner
         decision, Phase 14 planning; see section 4 — checked, no existing
         precedent in clubs.py or events.py covers a club-less permission
         check, so there was nothing to reuse here)."""
         if event.club_id is None:
             return (
                 actor is not None
                 and getattr(actor, "is_authenticated", False)
                 and actor.id == event.created_by_id
             )
         return user_can_post_events(actor, event.club)
     ```
   - Swap all four existing direct calls to `user_can_post_events(actor,
     event.club)` inside `officer_remove_attendee`, `admit_past_capacity`,
     `cancel_event`, `reactivate_event` for `user_can_manage_event(actor,
     event)`. This is the only change those four functions need — see task 3
     below.
   - Event **creation** needs no permission check at all for a session
     (`login_required` is sufficient: any authenticated student may host
     one). This is a spec note for whichever branch builds the club-less
     creation entry point (Group B, task 7) — not Group A code, called out
     here so it isn't rediscovered. See "For Group B" below.

3. **Host removal reuses `removed_by_officer` semantics** (plan task 3).
   No new logic — this is the direct, tested consequence of task 2's
   permission swap: once `officer_remove_attendee` gates on
   `user_can_manage_event`, a session host calling it on their own
   club-less session is already allowed, and the removed attendee already
   can't re-register (`REMOVED_CANNOT_REREGISTER`, unchanged, generic to
   every event). Gets its own acceptance criteria below so it's verified
   explicitly rather than assumed.

4. **Visibility and registration rules for a session** (plan tasks 4's
   non-friend parts and 5's scaffolding; the friend-dependent parts of both
   are in Phase 14b).
   - Rewrite `visible_events_for(user)`:
     ```python
     events = Event.objects.filter(
         Q(club__isnull=True) | Q(club__status=Club.Status.APPROVED)
     ).select_related("club", "building")
     ```
     then, for the authenticated branch, OR together the existing
     club-event rule (`members_only` / active membership, unchanged) with a
     session rule: an `OPEN` session is visible to anyone; a `FRIENDS_ONLY`
     session is visible **only to its own host** until Phase 14b (fail
     closed — see `_can_view_friends_only_session` below). For the
     anonymous branch: club events keep today's `members_only=False` rule;
     sessions are visible only when `OPEN`.
   - `register_for_event`: add a session-specific guard, checked the same
     place the existing `members_only` guard is checked:
     ```python
     if (
         event.club_id is None
         and event.visibility == Event.Visibility.FRIENDS_ONLY
         and (user is None or user.id != event.created_by_id)
     ):
         raise ValidationError(FRIENDS_ONLY_SESSION)
     ```
     Fails closed the same way the visibility filter does — a friends-only
     session can only be joined by its own host until Phase 14b, never by
     a stranger who happens to guess its URL. New message constant
     `FRIENDS_ONLY_SESSION = "This session is only open to the host's friends."`
   - "A shareable session link... honours visibility" (task 4, non-friend
     part): already true automatically, for an **open** session, through
     the existing `event_detail` view, because it already does
     `get_object_or_404(visible_events_for(request.user)..., pk=pk)` — once
     `visible_events_for` is fixed above, a stranger following a link to an
     open session sees it; a stranger following a link to a friends-only
     session gets the existing "hidden means 404" behavior the rest of the
     site already uses for a pending club. The plan's "login required" for
     this link is a Group B view-layer requirement (`event_detail` is
     currently `@require_safe`, not `@login_required`) — see "For Group B"
     below; no Group A code changes for it.
   - New read helper for Group B's Study page (task 7) to filter and search
     against, so that work doesn't reinvent `visible_events_for`'s rules:
     ```python
     def study_sessions_for(
         user, *, query=None, course_tag=None, meeting_mode=None,
         building_id=None, open_only=False,
     ):
         """Every session (club_id is None) this viewer may see, via
         visible_events_for, further filtered. `open_only` means 'has an
         open seat', not Event.Visibility.OPEN."""
     ```
   - "Host invites a friend" (task 4's other non-Join path) is entirely
     friend-dependent — no buildable-now slice. Deferred whole, see 14b.
   - "The host invites a friend... or decline" / "walk-in" note: the
     walk-in idea is explicitly parked for team discussion in the master
     plan itself — not planned here at all, by design.

5. **Session reminder notifications** (the one piece of plan task 9 that
   needs neither Friendship nor friend data — a reminder is about the
   registrant's own session).
   - Constants block in `events.py`: `SESSION_REMINDER_LEAD_MINUTES = 30`.
   - New function:
     ```python
     def send_session_reminders() -> int:
         """Notifies every student with an open registration
         (registered/waitlisted — a waitlisted student still wants the
         heads-up) for a club-less session starting within
         SESSION_REMINDER_LEAD_MINUTES, that hasn't already gotten one.
         Marks EventRegistration.reminder_sent so a repeat run doesn't
         double-notify. Bulk, no row lock — same reasoning as
         complete_past_events: a one-way flag flip, never racing a
         capacity decision."""
     ```
   - New management command `send_session_reminders`, same thin-wrapper
     shape as `complete_past_events.py`. No scheduler exists in this
     project (same gap `03-phase7-registration-build-notes.md` already
     recorded for `complete_past_events`; not a new problem, the same one).
     Flagged for Group E in section 4 — getting a real periodic job onto
     Render is their territory (`docs/pipeline/shared/01-plan.md` task-group
     table), not something this plan can resolve.
   - Message: `f"{event.title} starts in {SESSION_REMINDER_LEAD_MINUTES} minutes."`,
     `type="session_reminder"`.

6. **"Removed from a session" notification** (the other buildable-now piece
   of plan task 9).
   - Add one `notify(...)` call inside `officer_remove_attendee`, for the
     removed user themselves, right after the existing promotion logic:
     `type="event_removed"`, message
     `f"You were removed from {event.title}."`
   - This is a **behavior change for existing club events too** —
     `officer_remove_attendee` currently notifies nobody when an officer
     removes a club-event attendee (only a promoted waitlister gets
     notified). Extending it to the removed person themselves is
     backward-compatible (an added notification, nothing removed or
     changed) and was an explicit, deliberate call made in section 4, not
     an accident of reusing shared code.

7. **"N studying now, M coming up" — aggregate counts only** (the
   non-friend-dependent half of plan task 6; the names-reveal half is
   entirely friend-dependent, see 14b).
   - New function:
     ```python
     def session_counts_for_building(building) -> dict:
         """{'studying_now': int, 'coming_up': int} — open registrations
         (status=REGISTERED) for active, club-less sessions at this
         building. 'Studying now' = session in progress
         (start_time <= now < end_time); 'coming up' = session hasn't
         started yet. A session that has ended counts toward neither.
         Booked-room counts (Phase 16) aren't added here — that model
         doesn't exist yet."""
     ```

8. **`map_payload()` fix** (regression prevention, not a new feature — the
   unguarded `event.club.name` access documented in section 2).
   - `"club_name": event.club.name if event.club_id else "Study session"`.
   - No other change needed to the events portion of `map_payload`: the
     existing `building__isnull=False` filter already satisfies "only a
     session with a building gets a map pin," and the existing
     `visible_events_for(viewer)` call automatically becomes friends-only-safe
     once task 4 above lands, with no further change inside `map_payload`
     itself.

**For Group B — exact shape of what their Phase 14 tasks will call, written
down now so it isn't rediscovered**

- A club-less session creation entry point needs its own URL, something like
  `path("study-sessions/new/", event_views.session_create, name="session_create")`
  — no `club_id` in the path, `@login_required` only, no permission check
  (any authenticated student may host). The `EventForm` equivalent needs
  `meeting_mode`, `visibility`, `course_tag`, `external_link` added to
  `Meta.fields` and `event_type` forced to `STUDY_GROUP` / `club` forced to
  `None` server-side (`form.save(commit=False)` then set both), mirroring how
  `event_create` today sets `event.club = club` after `form.save(commit=False)`.
- `event_edit`/`event_cancel`/`event_reactivate`/attendee-remove/admit views
  should call `events.user_can_manage_event(request.user, event)` instead of
  `clubs.user_can_post_events(request.user, event.club)` once a club-less
  event can reach them — the gate in those views today is the direct
  `user_can_post_events` call, not `events.py`'s internal one, so this is a
  separate line to change per view.
- `event_detail.html` line 136 (`{% url 'club_detail' event.club.pk %}`,
  unguarded) will `NoReverseMatch` the first time a visible club-less event
  reaches it. Needs an `{% if event.club %}` guard before Phase 14a's
  migration goes live where students can see it — flagged here as a risk in
  section 4, since this plan's own migration is what exposes it.
- `event_detail` needs to require login specifically for a club-less event's
  share link (`event.club_id is None and not request.user.is_authenticated`
  → redirect to login) — club events stay viewable anonymously, unchanged.
- `events.study_sessions_for(...)` (task 4 above) is the function to call for
  the Study page's search/filter, the same way `events.visible_events_for`
  is already the one the Events tab, map and search all share.

**Acceptance criteria (Phase 14a)**

- Creating an `Event` with `club=None` succeeds; `str(event)` reads
  `"<title> (study session)"` and does not raise.
- `full_clean()` on an `Event` with `club=None, members_only=True` raises
  `ValidationError`; the same event with `members_only=False` does not.
- `full_clean()` on an `Event` with `external_link="http://example.com"`
  raises `ValidationError`; `"https://example.com"` does not.
- `Event.EventType.STUDY_GROUP` and `Event.EventType.STUDY` are different
  values; an event created with one does not satisfy a filter for the other.
- A club-less, `visibility=OPEN` event is returned by `visible_events_for`
  for an anonymous viewer, an unrelated authenticated viewer, and the host.
- A club-less, `visibility=FRIENDS_ONLY` event is returned by
  `visible_events_for` **only** for its host — anonymous and every other
  authenticated viewer get an empty result for it.
- `register_for_event` on a `FRIENDS_ONLY` club-less session succeeds for
  the host and raises `ValidationError` for every other user, including an
  anonymous one.
- `register_for_event` on an `OPEN` club-less session succeeds for any
  authenticated user, instantly (no waitlist unless capacity is already
  reached, unchanged Phase 7 behavior).
- The host of a club-less session (not a club officer, no `ClubRole`
  anywhere) can call `officer_remove_attendee`, `admit_past_capacity`,
  `cancel_event`, and `reactivate_event` on their own session successfully;
  a different authenticated, non-staff user calling any of those four on
  that same session gets `ValidationError(CANNOT_MANAGE_EVENT)`.
- A student removed from a club-less session by its host cannot register
  for it again (`ValidationError(REMOVED_CANNOT_REREGISTER)`), and receives
  exactly one `event_removed` notification at the moment of removal.
- Cancelling a club-less session notifies every open registrant
  (`event_cancelled`, unchanged existing behavior, verified again here for
  a club-less event specifically).
- `send_session_reminders()` notifies every registrant of a session
  starting within 30 minutes exactly once; running it twice in a row sends
  no duplicate.
- `session_counts_for_building(building)` returns `studying_now=1,
  coming_up=0` for a session currently in progress at that building, and
  `studying_now=0, coming_up=1` for one that hasn't started yet, for
  registered (not waitlisted, not cancelled) students only.
- `map_payload()` does not raise for a club-less event with a building, and
  its `"club_name"` reads `"Study session"` for that entry.
- Every existing Phase 7 acceptance criterion (`docs/pipeline/shared/01-plan.md`,
  Phase 7) still passes unchanged — in particular, a club event's
  `members_only` visibility rule, capacity/waitlist behavior, and
  `user_can_post_events`-gated management are untouched by anything above.

---

### Phase 14b — blocked on Group D's `Friendship`, designed but not built

Nothing below is implemented in this round. Each item names exactly what it
needs from Group D and the exact shape Group A's code will plug it into, so
picking this up later costs a re-read of this section only, not the whole
feature.

**What Group D's `Friendship` needs to expose, for Group A to consume**

Two read functions, the same way `clubs.py` already exposes
`user_can_post_events` for `events.py` to import directly (no new indirection
layer needed — that pattern already works in this codebase):

```python
# wherever Group D puts Friendship's logic (resources/friends.py suggested,
# mirroring resources/clubs.py's relationship to resources/events.py)
def are_friends(user_a, user_b) -> bool:
    """True once a Friendship between these two is status=accepted, in
    either direction (requester/addressee don't matter once accepted)."""

def friend_ids_of(user) -> "QuerySet[int]":
    """User ids of every user with an accepted Friendship with `user`,
    either direction. Used for bulk lookups (task 6, task 10) where
    calling are_friends() in a loop would be one query per candidate."""
```

**Task 4 — the friend-dependent half**

- "The host invites a friend (friend accepts or declines)" needs a new,
  small model or reuse of `EventRegistration` with an `invited` status —
  **not designed here**, because its shape depends on decisions Group D's
  `Friendship` model makes (e.g., does an invite reuse `Friendship`'s
  request/accept/decline machinery, or is it its own thing keyed off
  `Event`?). Revisit once `Friendship` exists and its accept/decline API is
  visible.
- The "shareable session link... honours visibility" friends-only half:
  replace `FRIENDS_ONLY_SESSION`'s guard in `register_for_event` (Phase 14a,
  task 4) —
  `user.id != event.created_by_id` becomes
  `not are_friends(user, event.created_by) and user.id != event.created_by_id`
  — one line, already isolated by Phase 14a's design.

**Task 5 — the visibility-of-check-ins helper itself**

- `visible_events_for`'s `FRIENDS_ONLY` branch (Phase 14a, task 4): replace
  the fail-closed "host only" clause with
  `Q(created_by=user) | Q(created_by__in=friend_ids_of(user))`.
- New function, the "one query helper used by every view" the plan asks for:
  ```python
  def visible_checked_in_attendees(viewer, event):
      """Registrations (status=REGISTERED) for `event` whose user the
      viewer may see by name: themselves, or a friend — and only once the
      viewer has their own open registration for this same event (design
      note: 'a friend's check-in is visible to you only after you have
      also checked in'). Returns an empty queryset for a viewer with no
      registration on this event, regardless of who else is registered."""
  ```
  Every view that lists session attendees by name (event detail, the future
  Study page) calls this one function — not `event.registrations.all()`
  directly — so the friend rule can't be forgotten in a second place later.

**Task 6 — the names-reveal half**

- `session_counts_for_building` (Phase 14a, task 7) stays as the aggregate;
  a **separate**, new function surfaces names for the signed-in viewer only:
  ```python
  def studying_friends_at_building(viewer, building):
      """Friends of viewer (via friend_ids_of) currently checked in
      (REGISTERED, session in progress) at this building. Names only —
      the aggregate counts in session_counts_for_building already cover
      the non-friend total."""
  ```

**Task 9 — the two friend-dependent notification types**

- "Friend request received/accepted" — entirely Group D's `Friendship`
  accept/decline flow; Group A has no part in this one at all, not even a
  stub, since the notification fires from Group D's own accept/decline
  functions the same way `notify(...)` already fires from inside
  `clubs.py`'s succession functions today.
- "Invited to a session" — depends on task 4's invite model/flow above;
  no shape decided yet for the same reason.

**Task 10 — Near Me friend bonus `[confirm]`**

- Explicitly marked `[confirm]` in the master plan itself — i.e., even the
  plan isn't sure this should ship. Not designed further here. Once
  `Friendship` exists and if the owner confirms this should happen: the
  shape would be a small bonus in `ranking.py`'s `score()` function, gated
  behind a new named constant in that file's existing weights block (e.g.
  `FRIEND_REGISTERED_BONUS`), fed by a bulk `friend_ids_of(viewer)` lookup
  joined against open registrations for upcoming sessions at each
  candidate resource's building — not a per-resource query. Revisit
  `docs/pipeline/shared/01-plan.md`'s own `[confirm]` tag before building
  this at all.

---

## 4. Risks, unknowns and decisions

**Risks**

- *`event_detail.html` line 136 will `NoReverseMatch` for a club-less event
  the moment Phase 14a's migration is live and a club-less event becomes
  visible to anyone but its creator in the admin or a direct URL.*
  Likelihood: certain, if this lands before Group B patches the template.
  Impact: a 500 on a real page, not a cosmetic bug. Mitigation: flagged to
  Group B above; recommend Phase 14a's migration and Group B's one-line
  template guard land in the same pull request or merge window, not
  sequentially with a gap in between. This plan does not fix the template
  itself — it is Group B's file, and the fix is one `{% if %}`, not a
  design decision.
- *Fail-closed friends-only sessions are invisible and unjoinable to
  everyone but the host until Phase 14b.* This is correct and safe (no
  leak), but it means a demo of "friends-only sessions" specifically cannot
  show anything beyond the host's own view until Group D's model lands.
  Likelihood: certain, by design. Impact: low if the team knows this going
  into a demo; flagged so nobody is surprised live. Mitigation: none needed
  beyond this note — `visibility=OPEN` sessions are fully demoable now.
- *Extending `officer_remove_attendee` to notify the removed user is a
  behavior change for existing club events, not just new sessions.*
  Likelihood: certain (it's deliberate). Impact: low — purely additive, no
  existing acceptance criterion forbids it, no existing test asserts
  "nobody is notified on removal." Mitigation: called out explicitly here
  rather than slipped in silently, per this project's own standing
  engineering convention about not changing shared behavior quietly inside
  another task.
- *No scheduler exists in this project for `send_session_reminders`,* the
  same gap Phase 7's `complete_past_events` already has. Likelihood:
  certain. Impact: a reminder only fires when the command is actually run
  or a page calls it opportunistically — on Render today, that means
  "sometimes, not reliably within the 30-minute window." Mitigation: same
  as Phase 7's existing accepted tradeoff; a real periodic job is Group E's
  territory (deployment), not resolved by this plan.

**Unknowns**

- Exact shape of "the host invites a friend" (task 4's invite flow) —
  genuinely cannot be designed sensibly before `Friendship`'s own
  accept/decline API exists and its shape is visible. Must be answered
  before Phase 14b's task 4 starts, not before Phase 14a.
- Whether task 10's Near Me friend bonus should ship at all — the master
  plan itself marks it `[confirm]`. Must be answered before Phase 14b's
  task 10 starts; does not block anything else in this plan.

**Decisions made during this planning round (not asked interactively — see
the note at the top of this document), each stated so the owner can
overturn any one of them with a one-line correction**

1. **Event-management permission for a club-less event is "the host, full
   stop, no role lookup."** Checked for precedent first (per the
   instructions for this round) — none exists; every permission check in
   `clubs.py` and `events.py` assumes a club. Recommendation: keep this
   call. Alternative considered and rejected: inventing a lightweight
   per-event "co-host" role — adds a model and a migration for a capability
   nothing in the Phase 14 plan asks for yet.
2. **New `EventType.STUDY_GROUP` value is `"study_group"`**, matching the
   master plan's own literal text for task 2 verbatim — not actually an
   open question, included here only because the orchestrating instructions
   for this round flagged it as one to double check; the master plan had
   already settled it.
3. **`club` migration mechanics**: one combined migration, `AlterField` on
   `club` (nullable) plus the new fields and `event_type` choice plus
   `EventRegistration.reminder_sent`, no backfill. Recommendation: keep —
   it's one coherent feature landing together, matching how Phase 10 added
   several `Tip` fields in one migration.
4. **`EventRegistration.reminder_sent` is a new field the master plan's
   task 2/9 text doesn't literally name.** Flagged per this project's
   standing convention of not changing a data model silently inside another
   task. Recommendation: keep it — without some per-registration marker,
   "notify once, not every time the command runs" has no other home that
   doesn't require a second new model. Alternative considered and rejected:
   dedupe by checking `Notification` rows for a matching message, which is
   fragile (text-matching) and does an extra query per candidate instead of
   one `update()`.
5. **Fail-closed default for `visibility=FRIENDS_ONLY`, both in
   `visible_events_for` and in `register_for_event`, is "host only, nobody
   else," not "treat as open" and not "raise/refuse to save."** Recommendation:
   keep — it's the only option that can never leak a friends-only session to
   a non-friend, and it degrades gracefully to "basically unusable until
   Phase 14b" rather than failing loudly in a way that would block creating
   friends-only sessions at all today.
6. **Group D's `Friendship` module should expose `are_friends(a, b)` and
   `friend_ids_of(user)`** as the two functions Group A's deferred code
   imports directly, the same way `events.py` already imports
   `user_can_post_events` from `clubs.py`. This is the one call in this list
   that **does** touch another group's contract — it is not Group A's to
   finalize unilaterally. Recommendation: Group D confirms this exact pair
   of signatures (or proposes different ones) before Phase 14b starts, since
   every Phase 14b function above is written against this exact interface.

---

## 5. Out of scope (this plan specifically)

- The `Friendship` model itself (plan task 1) — Group D's.
- The Study page UI, Friends page UI, and the club-less session creation
  form/template (plan tasks 7, 8, and the view half of task 2) — Group B's,
  though the exact shape they need from this plan is written down above so
  it isn't rediscovered.
- Any part of tasks 4, 5, 6, 9, 10 that requires knowing who is friends with
  whom — see Phase 14b.
- Group chat — explicitly deferred in the master plan's own design notes.
- The "studying here now" unscheduled walk-in — explicitly parked for team
  discussion in the master plan, not designed here at all.
- Phase 16's study rooms counting toward "studying now" — that model
  doesn't exist yet; `session_counts_for_building`'s docstring says so
  plainly rather than pretending to account for it.
- A real periodic-job scheduler for `send_session_reminders` or
  `complete_past_events` — Group E's territory (deployment), not resolved
  here, same as Phase 7 left it.
- Fixing `event_detail.html` line 136 — Group B's file; flagged as a risk,
  not fixed by this plan.
- Any change to Phase 7's existing club-event behavior beyond the one
  deliberate addition in task 6 (the removal notification) — everything
  else about club events is untouched.

---

## 6. Handoff to the coder

Start a new branch, suggested name `group-a/phase14-study-sessions`, off
`main` (clean as of this plan). Read, in this order: `docs/pipeline/shared/01-plan.md`'s
Phase 14 section (design notes and all ten tasks, for context this plan
deliberately doesn't repeat in full), then this plan's section 2 (what
already exists) before touching any code, then build Phase 14a's eight
tasks in the order listed — task 1 (model/migration) and task 2 (permission
helper) block everything else in this plan; the rest can proceed in any
order once those two land. Phase 14b is not a coding task yet; it's the
reference to re-read in full once Group D's `Friendship` (and its
`are_friends`/`friend_ids_of` pair) actually exists, so this doesn't need
re-deriving from scratch.

The single most important thing not to get wrong: `visible_events_for`'s
rewrite and `register_for_event`'s new friends-only guard must both fail
**closed**, not open. A bug that makes a friends-only session briefly
visible to a non-friend is a privacy leak in a real, deployed app with real
(if fictional-account) students using it; a bug that makes it briefly
invisible to its own host is just an annoying ticket. When in doubt between
those two failure directions while implementing or testing Phase 14a, pick
the one that hides more, not less.
