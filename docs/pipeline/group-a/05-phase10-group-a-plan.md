# Group A — Phase 10 plan (tips overhaul, tasks 1-5)

Master plan: `docs/pipeline/shared/01-plan.md`, Revision 3 addendum,
"Phase 10 — Tips overhaul" (and section 11's revision-log rows for Phase 10:
buildings can now receive tips; `availability_signal` is no longer
always-required). This is a sub-plan for **Group A's slice only** — master
tasks 1-5. Master tasks 6 (Group D, stale-report flag), 7-8 (Group B, UI) and
9 (Group C, seed data) are not planned here; this document says explicitly
what each of those three groups will need from Group A's work so their tasks
have a clean surface to build against.

Tech stack: per `docs/pipeline/shared/01-plan.md` — no changes.

---

## 1. Project summary

`Tip` already exists (Phase 5): a signed-in student reports how busy a
resource is right now. Phase 10 opens that up — a tip can now also be an
issue report, a heads-up, an accessibility note, or a recommendation, not
just an availability signal; it can attach to a building instead of (or as
well as) a resource; and it expires or gets marked resolved on its own,
without anyone running a cleanup job. Group A's job is the model, the voting
and resolution logic, the expiry rules, and wiring the "Near Me" ranking to
read the new shape — not the tip form, not the map pins, not new seed data.
This is week-9 priority work (video due 15 Oct) and nothing it needs is
blocked.

---

## 2. Design decisions (resolved before task breakdown)

These were genuinely open after reading the master plan and the existing
code. Each is resolved below with a recommendation and rationale, so the
coder isn't re-deriving them mid-build. None of them touch another group's
owned files or contracts.

### 2.1 Where the new logic lives: `resources/tips.py`, no new module

This project's convention is one business-logic module per model domain —
`clubs.py`, `events.py`, `parking.py`, `favorites.py`, `rate_limit.py`,
`notifications.py` each own one thing. `tips.py` already owns `Tip`
(`create_tip`, `latest_signals`). `TipVote`, the resolution rule, and the
expiry constants table are all still "tip logic" — they extend the same
module rather than starting a second one. `tips.py` will grow from ~60 lines
to somewhere around 250-300; `clubs.py` is already 580+, so this is not out
of line for the codebase.

### 2.2 Backfilling existing seeded `Tip` rows: no data migration needed

`resources/seed_demo_data.py`'s `SAMPLE_TIPS` (and any tips a real session
has created against the live Render Postgres instance) were all created
through the *old* required fields: every existing row already has a non-null
`resource` and a non-null `availability_signal`. Given that:

- `tip_type` gets a model-level default of `Tip.TipType.AVAILABILITY`. Every
  existing row is, factually, an availability tip — this default makes that
  true without touching a single row.
- `resource` becomes nullable, but no existing row needs changing — they all
  already have one, which alone satisfies the new "resource, building, or
  both" constraint.
- `status` defaults to `Tip.Status.ACTIVE` — matches what every existing row
  already behaviourally is (nothing resolves or expires them today).
- `expires_at` defaults to `null` — existing rows simply never expire until
  something sets it. This is a deliberate, accepted gap, not an oversight:
  Group C's master task 9 ("seed tips of every type, including expired and
  resolved examples") is expected to replace `SAMPLE_TIPS` wholesale with
  data that exercises every new field properly. Patching legacy demo rows
  with a computed `expires_at` (`created_at` + the default lifetime for their
  type) would make them instantly "expired" on deploy, which is *also* a
  reasonable choice, but adds a `RunPython` data migration for rows that are
  about to be superseded anyway. Recommendation: don't write one. If the
  owner wants the legacy rows visibly expired instead of immortal in the
  interim between this branch landing and Group C's reseed, say so and it's
  a five-line addition to the migration — flagged below as a decision, not
  blocking.

Net effect: a plain Django migration (`AddField`/`AlterField` with the
defaults above, then `AddConstraint`) is sufficient. No `RunPython`, no
manual backfill script, nothing to run against the live database beyond
`migrate` itself.

### 2.3 "At least one of resource/building" and "signal required for availability": DB constraint *and* `clean()`/`save()`, matching existing precedent exactly

Checked precedent in this codebase before deciding:

- True cross-field invariants that must never be violated get a DB-level
  `UniqueConstraint`/`CheckConstraint` *and* a Python-level check — e.g.
  `Category`/`Club`'s case-insensitive name uniqueness
  (`UniqueConstraint(Lower("name"), ...)`), `Favorite`'s
  `(user, target_type, target_id)` uniqueness, `EventRegistration`'s
  `(user, event)` uniqueness.
- The submission-cap check (`assert_can_submit`) isn't a DB constraint — it's
  a business rule that changes over time (today's count, not today's
  schema) — so it only lives in `clean()` (for the admin "Add" form,
  surfaced as a normal validation error) and `save()` (mirrored, not
  delegated, so the ORM-direct path is covered too), the same two places,
  checking the same thing twice on purpose.

"A tip must attach to a resource, a building, or both" and "an availability
tip needs a signal" are the first kind — a genuine, permanent data
invariant, not a point-in-time count — so they get **both**:

- A `CheckConstraint` on `Tip.Meta.constraints`, so no path (admin, shell,
  a future script) can ever write an invalid row.
- The identical check duplicated in `Tip.clean()` and `Tip.save()`, exactly
  mirroring how the submission cap is already done on this same model, so
  the admin "Add Tip" form shows a clean validation error instead of an
  `IntegrityError` traceback.

Unlike the submission cap (which only fires `if self._state.adding`), these
two checks run on **every** save, add or edit — they're invariants about
what a tip *is*, not something that only matters at creation.

### 2.4 `TipVote` does not join the 25-per-7-days submission cap

`resources/rate_limit.py` is Group D's module (master plan's task-groups
table: Group D owns "reports, rate limiting"), even though `Tip.save()`
calls into it. The master plan's cap is explicitly enumerated as "tips,
reports and club registrations" — confirming or resolving a tip is a
lighter-weight engagement action the plan doesn't name, and folding it in
would mean a student who's near the cap can no longer confirm or resolve
anyone else's tip, which reads like an accident, not a design goal.
**Decision: `cast_vote` does not call `assert_can_submit`, and this plan
makes no change to `resources/rate_limit.py`.** Recorded as a decision below
in case the owner disagrees, but it isn't blocking — it's the conservative,
reversible default and touches no other group's file.

### 2.5 `Tip.resource` and `Tip.building` both stay `on_delete=CASCADE`

A tip can now point at a resource, a building, or both. If `building` used
`SET_NULL` (matching `Resource.building`'s own pattern), a building-only tip
would end up with both fields null the moment its building is deleted —
violating the "at least one" invariant from a path that bypasses
`create_tip` entirely (a cascading delete, not a `save()`). Keeping both FKs
`CASCADE` means deleting either parent always takes the tip with it, so the
invariant can never be violated by a delete. This exactly preserves
`test_tip_deleting_its_resource_or_user_cascades`' existing behaviour for
`resource`, and does the same thing for `building`. The accepted trade-off —
a tip attached to **both** a resource and a building disappears if *either*
one is deleted, even though the other still exists — is flagged in Risks
below; it's a rare, admin-only action, and avoiding it would mean either an
orphan-cleanup query this phase doesn't ask for, or a `pre_delete` signal
with its own failure modes. Simplest thing that satisfies the requirement.

### 2.6 `status = "expired"` is a schema value Phase 10 code never writes

The master plan lists `Tip.status` choices as `active` / `resolved` /
`expired`, but also says expiry is "applied at query time... so no scheduled
job is needed." Those two statements only both hold if `"expired"` is a
reserved value nothing in this phase's code path actually sets — the
column stays `"active"` forever unless a vote resolves it; whether a tip is
*effectively* expired is always recomputed from `expires_at` vs. "now" at
read time, never read off the `status` column. This is called out explicitly
here (and again in Risks) because it's exactly the kind of thing a coder
reasonably infers should be a cron job, and the plan is explicit that it
should not be. `"expired"` exists in the choices for schema completeness and
for a possible future admin cleanup job — out of scope, not built here.

---

## 3. Tasks

Dependency order. Tasks 2 and 4 can run in parallel once task 1 is merged
(both build on `Tip`'s new shape, neither depends on the other). Task 3
depends on task 2. Task 5 depends on task 4. Task 6 depends on task 1. Task
7 depends on tasks 1-4. Task 8 runs alongside every other task, not after.

### Task 1 — Extend `Tip`, migrate, backfill-free (master task 1)

In `resources/models.py`:

- Add `Tip.TipType` (`TextChoices`): `ISSUE`, `HEADS_UP`, `AVAILABILITY`,
  `RECOMMENDATION`, `ACCESSIBILITY`.
- Add `tip_type = models.CharField(max_length=20, choices=TipType.choices, default=TipType.AVAILABILITY)`.
- Change `resource` to `null=True, blank=True` (keep `on_delete=CASCADE`, keep
  the default reverse accessor `tip_set` — `seed_demo.py`'s `_seed_tips`
  checks `hasattr(Resource, "tip_set")`, don't add a `related_name` that
  breaks that).
- Add `building = models.ForeignKey(Building, on_delete=models.CASCADE, null=True, blank=True, related_name="tips")`.
- Change `availability_signal` to `null=True, blank=True` (keep `choices=AvailabilitySignal.choices`).
- Add `floor_room = models.CharField(max_length=100, blank=True)` — free text,
  e.g. "3rd floor, room 310"; no coupling to `resource`/`building`.
- Add `expires_at = models.DateTimeField(null=True, blank=True)`.
- Add `Tip.Status` (`TextChoices`): `ACTIVE`, `RESOLVED`, `EXPIRED` (see
  §2.6 — `EXPIRED` is never written by this phase's code).
- Add `status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)`.
- Add to `Tip.Meta.constraints`:
  ```python
  models.CheckConstraint(
      check=models.Q(resource__isnull=False) | models.Q(building__isnull=False),
      name="tip_requires_resource_or_building",
  ),
  models.CheckConstraint(
      check=models.Q(tip_type="availability", availability_signal__isnull=False)
      | ~models.Q(tip_type="availability"),
      name="tip_availability_signal_required_for_availability_type",
  ),
  ```
- Rewrite `Tip.clean()` and `Tip.save()` to check, unconditionally (not
  gated by `_state.adding` — these hold on every save, not just creation):
  1. `resource_id` or `building_id` set, else `ValidationError` with the
     message constant from task 2's module (see below).
  2. if `tip_type == AVAILABILITY`: `availability_signal` set, else
     `ValidationError`.
  Keep the existing submission-cap check in both methods unchanged (still
  `if self._state.adding and self.user_id`).
- Update the model's docstring: it currently says "Tips attach to resources
  only, not buildings or parking" — that line is now false per the Phase 10
  revision log; rewrite it to describe the new shape and point at
  `tips.py`'s module docstring for the business rules.

Run `python manage.py makemigrations resources -n tip_overhaul`. Confirm by
reading the generated file that field changes precede `AddConstraint`
operations (standard for a combined `makemigrations` run; verify, don't
assume). `python manage.py makemigrations --check --dry-run` must then be
clean. No `RunPython` step (§2.2).

**Acceptance criteria**
- `Tip.objects.create(user=u, availability_signal="full")` (no resource, no
  building) raises `IntegrityError` at the DB level.
- `Tip(user=u, availability_signal="full").full_clean()` (same, via the
  model's `clean()`) raises `ValidationError`, not an unhandled
  `IntegrityError` — i.e. the admin "Add Tip" form shows a normal field
  error.
- `Tip.objects.create(user=u, building=b, tip_type="issue", text="door stuck")`
  (no resource, no signal) succeeds.
  `Tip.objects.create(user=u, building=b, tip_type="availability")` (no
  signal) raises both at `clean()` and at the DB constraint.
- Every pre-existing seeded `Tip` row still exists and is schema-valid after
  `migrate` runs against a database seeded under the old schema (test this
  against a copy of the current seed, not just an empty DB).
- `test_tip_deleting_its_resource_or_user_cascades`
  (`resources/test_phase5_models.py`) passes unchanged.
- `makemigrations --check --dry-run` is clean after the migration is
  committed.

### Task 2 — `TipVote` model (master task 2)

In `resources/models.py`, after `Tip`:

```python
class TipVote(models.Model):
    class Kind(models.TextChoices):
        CONFIRM = "confirm", "Confirm"
        RESOLVED = "resolved", "Resolved"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tip_votes")
    tip = models.ForeignKey(Tip, on_delete=models.CASCADE, related_name="votes")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "tip"], name="tipvote_user_tip_unique"),
        ]
```

Same migration as task 1, or its own immediately-following one — either is
fine; just don't block task 1's constraints on this model landing.

**Acceptance criteria**
- `(user, tip)` is unique at the DB level: a second
  `TipVote.objects.create(user=u, tip=t, kind="confirm")` for the same pair
  raises `IntegrityError`.
- Deleting a `Tip` deletes its votes; deleting a `User` deletes their votes
  (both via `CASCADE`, confirmed with a test matching
  `test_tip_deleting_its_resource_or_user_cascades`'s style).

### Task 3 — Vote casting and the resolution rule (master task 3)

In `resources/tips.py`, add:

```python
TIP_RESOLVE_THRESHOLD = 10

TIP_ALREADY_RESOLVED = "This tip has already been marked resolved."
TIP_EXPIRED = "This tip has expired and can no longer be voted on."
UNKNOWN_VOTE_KIND = "Not a valid vote kind."
ONLY_AUTHOR_OR_ADMIN_CAN_REACTIVATE = "Only the tip's author or a site admin can reactivate it."
TIP_NOT_RESOLVED = "Only a resolved tip can be reactivated."

_VALID_VOTE_KINDS = {choice for choice, _label in TipVote.Kind.choices}


def cast_vote(*, user, tip: Tip, kind: str) -> TipVote:
    """Record or replace this user's vote on ``tip``. A second vote from the
    same user replaces the row (the unique (user, tip) constraint allows no
    other outcome) — never two rows.

    Raises ``ValidationError`` for an unknown ``kind``, for voting on a tip
    that's already resolved or has expired (query-time, via ``is_expired``),
    for anyone, including the author.

    Locks the ``Tip`` row for the duration of the check-then-write — the
    same race-prevention pattern ``resources/clubs.py`` uses for club
    succession (BUG-12) and ``resources/events.py`` uses for the last seat
    at capacity: two users' `resolved` votes landing at the same moment must
    not both read "9 others" and both miss closing the tip at 10.
    """
    if kind not in _VALID_VOTE_KINDS:
        raise ValidationError(UNKNOWN_VOTE_KIND)
    with transaction.atomic():
        tip = Tip.objects.select_for_update().get(pk=tip.pk)
        if tip.status == Tip.Status.RESOLVED:
            raise ValidationError(TIP_ALREADY_RESOLVED)
        if is_expired(tip):
            raise ValidationError(TIP_EXPIRED)
        vote, _created = TipVote.objects.update_or_create(
            user=user, tip=tip, defaults={"kind": kind}
        )
        if kind == TipVote.Kind.CONFIRM:
            _extend_expiry(tip)
        else:
            _apply_resolution(tip, user)
        return vote


def _apply_resolution(tip: Tip, voter) -> None:
    if voter.pk == tip.user_id:
        tip.status = Tip.Status.RESOLVED
        tip.save(update_fields=["status"])
        return
    distinct_others = (
        TipVote.objects.filter(tip=tip, kind=TipVote.Kind.RESOLVED)
        .exclude(user_id=tip.user_id)
        .count()
    )
    if distinct_others >= TIP_RESOLVE_THRESHOLD:
        tip.status = Tip.Status.RESOLVED
        tip.save(update_fields=["status"])


def _extend_expiry(tip: Tip) -> None:
    extension = TIP_CONFIRM_EXTENSION.get(tip.tip_type)
    if extension is None:  # recommendation: no expiry, confirm is a no-op on it
        return
    base = tip.expires_at or timezone.now()
    tip.expires_at = base + extension
    tip.save(update_fields=["expires_at"])


def reactivate_tip(*, actor, tip: Tip) -> Tip:
    """The author or a site admin reactivates a resolved tip (master task 3:
    "a later confirm does not reopen a tip; the author or an admin may
    reactivate it"). Resets expires_at to a fresh default-lifetime window
    from now — the old value may be long past and reactivating with a stale
    expiry would make the tip vanish from active views again immediately.
    """
    if not (actor.pk == tip.user_id or getattr(actor, "is_staff", False)):
        raise ValidationError(ONLY_AUTHOR_OR_ADMIN_CAN_REACTIVATE)
    with transaction.atomic():
        tip = Tip.objects.select_for_update().get(pk=tip.pk)
        if tip.status != Tip.Status.RESOLVED:
            raise ValidationError(TIP_NOT_RESOLVED)
        tip.status = Tip.Status.ACTIVE
        tip.expires_at = resolve_expiry(tip.tip_type, EXPIRY_PRESET_DEFAULT, now=timezone.now())
        tip.save(update_fields=["status", "expires_at"])
        return tip
```

Note the resolution/expiry order inside `cast_vote`: a `resolved` vote never
also extends expiry (only `confirm` does); a `confirm` vote never resolves
anything. These are mutually exclusive per vote, matching the master plan's
wording ("a `confirm` vote extends by...", listed as a separate row from the
resolution rule).

Does **not** call `rate_limit.assert_can_submit` — see §2.4.

**Acceptance criteria**
- The author's own `resolved` vote sets `status` to `resolved` immediately,
  regardless of how many other votes exist (0, or 9, or 50).
- 9 distinct `resolved` votes from 9 different non-author users leave the
  tip `active`; the 10th distinct non-author `resolved` vote sets it to
  `resolved`.
- A second `resolved` vote from a user who already cast one `resolved` vote
  does not double-count — `TipVote` rows for `(user, tip)` never exceed one,
  and the resolution check always recomputes from current rows, not a
  stored counter.
- A user who voted `resolved` and later changes to `confirm` (before the
  tip resolves) removes their vote from the resolved count — recomputed
  fresh, no stale tally.
- A `confirm` vote on a tip with `tip_type="availability"` and
  `expires_at` 1 hour from now moves `expires_at` to 3 hours from now (1
  hour remaining + 2 hour extension).
- A `confirm` vote on a `tip_type="recommendation"` tip (which has no
  expiry) leaves `expires_at` as `None`.
- Casting any vote on an already-`resolved` tip raises `ValidationError`
  and changes nothing.
- Casting any vote on a tip whose `expires_at` is in the past raises
  `ValidationError` and changes nothing.
- A concurrency test using `threading.Barrier` (same pattern as
  `test_events.py`'s `test_concurrent_registrations_for_the_last_seat...`
  and `test_club_succession.py`'s BUG-12 regression test): 10 distinct users
  casting `resolved` votes on the same tip at the same moment (the 10th and
  11th racing) results in the tip resolved exactly once, never twice, never
  left `active` by a lost update.
- `reactivate_tip` by the author or a staff user on a `resolved` tip sets it
  back to `active` with a fresh `expires_at`; by anyone else raises
  `ValidationError`; on a tip that isn't `resolved` raises `ValidationError`.

### Task 4 — Expiry constants and query-time filtering (master task 4)

In `resources/tips.py`:

```python
from datetime import timedelta

EXPIRY_PRESET_DEFAULT = "default"
EXPIRY_PRESET_24H = "24h"
EXPIRY_PRESET_1W = "1w"
EXPIRY_PRESET_NEVER = "never"
_VALID_EXPIRY_PRESETS = {
    EXPIRY_PRESET_DEFAULT, EXPIRY_PRESET_24H, EXPIRY_PRESET_1W, EXPIRY_PRESET_NEVER,
}
UNKNOWN_EXPIRY_PRESET = "Not a valid expiry choice."

# Default lifetime from creation, and how much a `confirm` vote extends it by.
# None means "no expiry" / "not applicable" — recommendation tips never expire
# and a confirm on one is a no-op (see _extend_expiry in task 3).
TIP_DEFAULT_LIFETIME = {
    Tip.TipType.AVAILABILITY: timedelta(hours=3),
    Tip.TipType.ISSUE: timedelta(days=4),
    Tip.TipType.ACCESSIBILITY: timedelta(days=4),
    Tip.TipType.HEADS_UP: timedelta(hours=24),
    Tip.TipType.RECOMMENDATION: None,
}
TIP_CONFIRM_EXTENSION = {
    Tip.TipType.AVAILABILITY: timedelta(hours=2),
    Tip.TipType.ISSUE: timedelta(days=3),
    Tip.TipType.ACCESSIBILITY: timedelta(days=3),
    Tip.TipType.HEADS_UP: timedelta(hours=24),
    Tip.TipType.RECOMMENDATION: None,
}


def resolve_expiry(tip_type: str, preset: str, *, now) -> "datetime | None":
    """``expires_at`` for a new or reactivated tip. ``preset`` is one of the
    four ``EXPIRY_PRESET_*`` values — "default" resolves per ``tip_type``
    from ``TIP_DEFAULT_LIFETIME``; the other three are the same for every
    type (the author's explicit override, per master task 4).
    """
    if preset not in _VALID_EXPIRY_PRESETS:
        raise ValidationError(UNKNOWN_EXPIRY_PRESET)
    if preset == EXPIRY_PRESET_NEVER:
        return None
    if preset == EXPIRY_PRESET_24H:
        return now + timedelta(hours=24)
    if preset == EXPIRY_PRESET_1W:
        return now + timedelta(weeks=1)
    lifetime = TIP_DEFAULT_LIFETIME.get(tip_type)
    return now + lifetime if lifetime else None


def is_expired(tip: Tip, *, now=None) -> bool:
    now = now or timezone.now()
    return tip.expires_at is not None and tip.expires_at <= now
```

And on `Tip` itself (`resources/models.py`), a custom manager so "active and
unexpired" is one call everywhere it's needed (Group B's panels, this task's
own ranking rewire in task 5):

```python
class TipQuerySet(models.QuerySet):
    def not_expired(self, *, now=None):
        now = now or timezone.now()
        return self.filter(models.Q(expires_at__isnull=True) | models.Q(expires_at__gt=now))

    def active(self, *, now=None):
        """Status active *and* not expired — "active views" per the plan.
        Always recomputed from expires_at vs. now; status is never flipped
        to "expired" by any code in this phase (see the model/module
        docstrings) — there is deliberately no job to run.
        """
        return self.filter(status=Tip.Status.ACTIVE).not_expired(now=now)


# on Tip:
objects = TipQuerySet.as_manager()
```

Confirm (quick check during implementation, not a design decision to make
blind) that Django's related manager for `resource.tip_set` /
`building.tips` picks up this custom queryset's `.active()` /
`.not_expired()` methods automatically (it does, by default, as long as
`objects` stays the first/default manager — no `Meta.base_manager_name`
needed here) — if a sanity check in the shell shows otherwise, expose the
same two methods as plain functions in `tips.py` instead and say so in the
build notes.

`create_tip` gains `tip_type` (required, no default — the caller must be
explicit) and `expiry_preset` (default `EXPIRY_PRESET_DEFAULT`), and
`resource`/`building` both become optional (default `None`):

```python
def create_tip(
    *, user, tip_type, resource=None, building=None, availability_signal=None,
    text="", floor_room="", expiry_preset=EXPIRY_PRESET_DEFAULT,
) -> Tip:
    if tip_type not in _VALID_TIP_TYPES:
        raise ValidationError(UNKNOWN_TIP_TYPE)
    if resource is None and building is None:
        raise ValidationError(TIP_REQUIRES_RESOURCE_OR_BUILDING)
    if tip_type == Tip.TipType.AVAILABILITY:
        if availability_signal not in _VALID_SIGNALS:
            raise ValidationError(AVAILABILITY_SIGNAL_REQUIRED)
    else:
        availability_signal = None
    now = timezone.now()
    return Tip.objects.create(
        user=user, tip_type=tip_type, resource=resource, building=building,
        availability_signal=availability_signal, text=text.strip(),
        floor_room=floor_room.strip(),
        expires_at=resolve_expiry(tip_type, expiry_preset, now=now),
    )
```

This is a breaking signature change — every existing caller of `create_tip`
must now pass `tip_type`. There is exactly one: `resources/student_views.py`
`submit_tip`. See task 6.

**Acceptance criteria**
- `resolve_expiry("availability", "default", now=T)` returns `T + 3h`;
  `resolve_expiry("issue", "default", now=T)` returns `T + 4d`;
  `resolve_expiry("recommendation", "default", now=T)` returns `None`;
  `resolve_expiry("recommendation", "24h", now=T)` returns `T + 24h` (an
  explicit override still works even though the type's default is "never").
- `resolve_expiry(anything, "bogus", now=T)` raises `ValidationError`.
- `Tip.objects.active(now=T)` excludes a tip with `expires_at < T`, includes
  one with `expires_at > T`, includes one with `expires_at=None`, excludes
  one with `status="resolved"` regardless of `expires_at`.
- `create_tip(user=u, tip_type="availability", resource=r)` (no signal)
  raises `ValidationError` and creates no row.
- `create_tip(user=u, tip_type="issue", building=b, text="door jammed")`
  succeeds with `availability_signal=None` and `expires_at` ≈ now + 4 days.
- `create_tip(user=u, tip_type="heads_up", resource=r, expiry_preset="never")`
  succeeds with `expires_at=None` even though `heads_up`'s default is 24h.
- An expired tip (`expires_at` in the past) is absent from
  `Tip.objects.active()` without any job having run — confirmed by creating
  one with a past `expires_at` directly (bypassing `create_tip`, simulating
  time having passed) and checking it's excluded.

### Task 5 — Wire Near Me's availability bonus to the new shape (master task 5)

Rewrite `resources/tips.py`'s `latest_signals` to read the new fields
instead of the old `RECENT_WINDOW` time-box, and update
`resources/ranking.py` to match:

```python
def latest_signals(resource_ids, *, now=None) -> dict:
    """{resource_id: (signal, created_at)} for whichever of resource_ids
    have a current availability tip — tip_type="availability", status
    "active", and not expired as of `now`. One query regardless of how many
    ids are passed, same approach as before: order by (resource_id,
    -created_at) and keep only the first row seen per resource_id.

    Replaces the old RECENT_WINDOW time-box entirely (removed) — expiry is
    now the only "how current is this" rule, via Tip.objects.active().
    """
    now = now or timezone.now()
    rows = (
        Tip.objects.active(now=now)
        .filter(tip_type=Tip.TipType.AVAILABILITY, resource_id__in=resource_ids)
        .order_by("resource_id", "-created_at")
        .values_list("resource_id", "availability_signal", "created_at")
    )
    result = {}
    for resource_id, signal, created_at in rows:
        if resource_id not in result:
            result[resource_id] = (signal, created_at)
    return result
```

Remove the module-level `RECENT_WINDOW` constant entirely — nothing should
import it after this task.

In `resources/ranking.py`: remove the `from .tips import RECENT_WINDOW as
RECENT_AVAILABILITY_WINDOW` import and the `since=now -
RECENT_AVAILABILITY_WINDOW` argument to `latest_signals` in
`rank_resources` — call `latest_signals([r.id for r in resource_list],
now=now)` instead. Update the docstring reference to "only counts a tip
within its `RECENT_WINDOW`" accordingly. No other change to `ranking.py` —
the bonus table (`AVAILABILITY_BONUS`), the formula, and "buildings never
rank" are all untouched; a building-attached availability tip (with no
`resource`) simply never appears in `latest_signals`' results, which is
correct and needs no special-casing.

**Acceptance criteria** (these are existing Phase 4/5 acceptance criteria,
now exercised against the new model — must still hold)
- A resource with a recent, active, unexpired `availability` tip signalling
  `full` ranks lower in Near Me than the same resource with one signalling
  `empty`, all else equal.
- A resource whose only availability tip has `status="resolved"` or
  `expires_at` in the past scores neutral (as if there were no tip at all),
  not using the stale signal.
- A resource's `issue`/`heads_up`/`recommendation`/`accessibility` tips never
  affect its score, confirmed by a test that creates one of each type on a
  resource with no availability tip and checks the score is identical to the
  same resource with zero tips.
- `resources/test_phase5_backend.py`'s and `resources/tests.py`'s existing
  `latest_signals`/`rank_resources` tests are updated for the new
  signature/behaviour (see task 8) and pass.

### Task 6 — Compatibility shim: keep the existing tip form and tests green

Not a master-plan task number of its own — necessary glue so the branch
doesn't leave the build red between Group A's merge and Group B's Phase 10
task 7 (the real new tip form). Phase 10 is the first phase that changes an
*existing*, already-shipped-with-UI model (Phase 7-8 added new models with
no prior UI to break).

- `resources/student_views.py`'s `submit_tip` view: add
  `tip_type=Tip.TipType.AVAILABILITY` to its one `create_tip(...)` call.
  This is the only required change — the existing `TipForm`
  (`resources/student_forms.py`) and `resource_detail.html` template keep
  asking for an availability signal only, which is still a fully valid tip
  under the new schema. Group B's task 7 replaces this form properly (type
  picker, optional building, expiry choice); this one line just keeps today's
  behaviour working unchanged in the meantime.
- Do **not** touch `TipForm`, the template, or the view beyond that one
  keyword argument — those files are Group B's per this project's existing
  ownership split (`student_forms.py`'s own docstring: "Forms for Group B's
  student-facing pages"). Leave a comment at the call site pointing at
  master Phase 10 task 7 so whoever picks that up knows this is a
  placeholder, not the finished integration.

**Acceptance criteria**
- `resources/tests.py`'s existing `test_resource_page_has_a_real_tip_form_for_a_signed_in_student`
  and `test_submit_tip_rejects_an_invalid_signal_without_crashing` pass
  unchanged.
- Submitting the existing resource-detail tip form end to end (as today)
  creates a `Tip` with `tip_type="availability"`, `resource` set,
  `building=None`, and an `expires_at` of now + 3 hours.

### Task 7 — Admin

`resources/admin.py`:
- `TipAdmin`: add `tip_type`, `building`, `status`, `expires_at` to
  `list_display`; add `tip_type` and `status` to `list_filter`; add
  `building__name` to `search_fields`.
- Register `TipVoteAdmin`: `list_display = ("user", "tip", "kind", "created_at")`,
  `list_filter = ("kind",)`, `search_fields = ("user__username",)`,
  `readonly_fields = ("created_at",)`.

**Acceptance criteria**
- `/admin/resources/tip/` shows the new columns and filters work.
- `/admin/resources/tipvote/` lists votes and the filter/search work.
- Adding a `Tip` through the admin "Add" form with neither resource nor
  building selected shows a field/form error, not a 500.

### Task 8 — Test suite updates (runs throughout, not after)

- `resources/test_phase5_models.py`: existing `Tip` tests stay as direct
  model-level coverage; add tests for the two new `CheckConstraint`s, the
  `clean()`/`save()` mirrors, `tip_type`/`status` defaults, and the
  `building`-only creation path (no resource). Add a `TipVote` section
  mirroring `Favorite`'s unique-constraint test style.
- `resources/test_phase5_backend.py`: update every `create_tip(...)` call to
  pass `tip_type="availability"` (unless specifically testing a different
  type) — the signature is now mandatory. Add coverage for the new
  `tip_type`/`resource`/`building`-optional/`expiry_preset`
  parameters and every new `ValidationError` path.
- New file `resources/test_tip_votes.py` (own file, same end-of-file-conflict
  reasoning as `test_pwa.py`/`test_club_membership.py`/`test_phase8.py`):
  `cast_vote`, `_apply_resolution`, `_extend_expiry`, `reactivate_tip`, and
  the `threading.Barrier` concurrency test from task 3's acceptance
  criteria.
- `resources/tests.py`: rewrite
  `test_rank_resources_ignores_a_tip_older_than_the_recent_window` — it
  currently backdates `created_at` past `ranking.RECENT_AVAILABILITY_WINDOW`,
  which no longer exists. Rewrite it to set `expires_at` in the past
  directly (bypassing `create_tip`) and assert the tip is excluded from
  `latest_signals`/`rank_resources`. Rename it to reflect what it now tests
  (e.g. `test_rank_resources_ignores_an_expired_tip`). The other three
  `rank_resources`/`Tip` tests in that file (`test_rank_resources_reads_the_
  most_recent_tip`, `test_a_resource_with_a_recent_full_tip_ranks_lower_...`)
  need no behavioural change, just confirm they still pass (their
  `Tip.objects.create(...)` calls already supply `availability_signal`,
  satisfying the new constraint via the `tip_type` default from §2.2).
- Run the full suite: `black --check`, `ruff check`, `manage.py check`,
  `makemigrations --check --dry-run`, full `pytest`, `seed_demo` run twice
  locally against Postgres (idempotent, no drift via `check_seed_drift`).

**Acceptance criteria**
- Every acceptance criterion listed under tasks 1-6 above has a
  corresponding passing test, named so the criterion it covers is
  identifiable from the test name alone.
- Full `pytest` run is green with no skipped Tip/ranking tests.
- `check_seed_drift` is clean after two consecutive `seed_demo` runs.

---

## 4. Risks, unknowns and decisions

**Risks**
- *Deleting a building or resource that a tip is also attached to via the
  other field silently deletes the tip* (§2.5's `CASCADE`/`CASCADE` choice).
  Likelihood low (building/resource deletion is rare and admin-only),
  impact low (a tip, not a structural record, is lost). Mitigation: none
  built — accepted trade-off, documented so it isn't rediscovered as a
  surprise later.
- *A vote-count race on the resolution threshold*, the same bug class as
  BUG-12 (two concurrent `resolved` votes both reading "9 others" and both
  missing the 10th-vote close). Likelihood: real under concurrent load —
  this is exactly the scenario `select_for_update` on the `Tip` row in
  `cast_vote` exists to prevent. Mitigation: the lock, plus the
  `threading.Barrier` regression test in task 3's acceptance criteria,
  modelled directly on the test that caught BUG-12 and the Phase 7 seat-race
  test.
- *Breaking the live, already-shipped tip form* between this branch merging
  and Group B's Phase 10 task 7 landing. Mitigation: task 6's one-line
  compatibility shim, verified by the existing (unmodified) view-level tests
  in `resources/tests.py` staying green.

**Unknowns**
- Whether Django's related-manager descriptor for `resource.tip_set` /
  `building.tips` automatically exposes `TipQuerySet.active()`/
  `.not_expired()` (it does, by current Django's documented behaviour, as
  long as `objects` stays the default manager) — flagged in task 4 as a
  "confirm during implementation, don't assume" check, not a design
  decision, because getting it wrong silently (falling back to a plain
  `Manager`) would be a confusing `AttributeError` for Group B to hit later,
  not now.

**Decisions from the owner (resolved before implementation started)**
- **`TipVote` and the submission cap** (§2.4): **confirmed — votes do not
  count toward the 25-per-7-days cap.** `resources/rate_limit.py` (Group D's
  file) stays untouched, matching the recommendation above.
- **Legacy seeded-tip `expires_at` backfill** (§2.2): **confirmed — no
  backfill.** The migration is a plain `AddField`/`AlterField`/
  `AddConstraint` sequence, no `RunPython` step. Legacy demo tips stay
  immortal until Group C's task 9 reseed.

---

## 5. Out of scope

- Any UI: the tip form, type picker, expiry-choice selector, Confirm/Resolved
  buttons, tip-type filter, pin badges, or panel tip counts (master tasks
  7-8, Group B).
- The stale-report flag and `REPORT_STALE_DAYS` (master task 6, Group D) —
  `Report` is untouched by this plan.
- New seed data for the new tip types, expired examples, or resolved examples
  (master task 9, Group C) — `SAMPLE_TIPS` is untouched by this plan beyond
  what §2.2 already covers (nothing, by default).
- Notifications for votes, resolution, or reactivation — the master plan's
  Phase 10 task list does not ask for any, unlike event registration's
  waitlist-promotion notifications; none are added here.
- Any change to `resources/rate_limit.py` (§2.4).
- A scheduled job that writes `status="expired"` (§2.6) — explicitly not
  needed per the master plan, and not built.
- Changing how `Report` or `Favorite` use the `target_type`/`target_id`
  pattern — `Tip` uses real FKs for `resource`/`building` instead, which is
  an intentional, pre-existing difference (a tip's parent set is `{resource,
  building}`, closed and small; `Report`/`Favorite`'s is `{building,
  resource, parking}` today and was built that way before Phase 10 — not a
  deviation introduced by this plan, and not revisited here).

---

## Handoff to the coder

Start at Task 1 — it's what every other task in this plan builds on, and
it's the one that touches the schema, so get it migrated and merged (or at
least stable on the branch) before starting tasks 2-5 in parallel. Read, in
this order: this document in full, then `resources/models.py`'s current
`Tip` class, then `resources/tips.py`, then `resources/clubs.py`'s
`transfer_presidency` docstring (the canonical `select_for_update` writeup
on this project — task 3's vote-threshold lock is the same pattern), then
`resources/events.py` for the established module style (message constants,
one function per plan task, `transaction.atomic()` + `select_for_update()`
on the row with the race-prone counter).

**The single most important thing not to get wrong:** task 4's expiry
constants table and task 5's ranking rewire must completely replace the old
`RECENT_WINDOW` time-box, not sit alongside it. It's tempting to leave
`RECENT_WINDOW` in place "for safety" and add expiry on top — don't; the
master plan is explicit that expiry is now the *only* recency rule, and
having both would mean a tip could be hidden by whichever rule is stricter
at the moment, which is exactly the kind of two-sources-of-truth bug this
rewrite exists to prevent. Delete `RECENT_WINDOW`, don't deprecate it.
