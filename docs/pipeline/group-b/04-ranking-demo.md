# Group B — Ranking demo (midterm)

A script for demonstrating the Near Me ranking (Phase 4). It follows on from
the shared cheat sheet, `resources/testqueries.md`, and doesn't replace any of
it.

**Setup, before the meeting starts:**
- The database is seeded: `python manage.py seed_demo` (safe to re-run).
- If the demo has to show Postgres, `DATABASE_URL` in `.env` points at the
  local Postgres database (see `docs/setup.md`). Without it, Django uses
  SQLite.
- For the map part, run `python manage.py runserver` and open
  `http://127.0.0.1:8000/map/`. The ranking isn't on the live site until
  `group-b/phase-4` is merged.

---

## 1. What the ranking is for (say this first, no typing)

> "The map answers 'what's where'. Near Me answers 'what should I go to right
> now'. It doesn't just sort by distance; it weighs what kind of place it is
> against how far away it is."

---

## 2. The formula

```
score = (4 − rank_tier) × 10 − walk_minutes × 1.5 + availability_bonus − closed_penalty
```

- **Tier** comes from the category: Rest is tier 1 (30 points), Food is tier 2
  (20), and Quiet Study, Charging and Parking Amenity are tier 3 (10). A
  resource in several categories uses its best tier.
- **Walk minutes** are the straight-line (Haversine) distance at 2.5 mph, so
  1 mile is 24 minutes. Each minute costs 1.5 points.
- **Availability** is +5 if students last reported the spot empty, −8 if
  full. It's 0 until students can submit tips (Phase 5).
- **Closed penalty** is 20 when the current time is outside the resource's
  usual hours.
- Buildings are never ranked, only the resources inside them.

> "The tier lives on the Category row, so changing the priority order is a
> data change, not a code change."

---

## 3. Distance can beat tier

From `python manage.py shell`:

```python
from resources.ranking import score
score(tier=2, minutes=1, availability="empty")   # café, 1 min away
score(tier=1, minutes=9, availability="empty")   # lounge, 9 min away
```
**Expect:** `23.5` and `21.5`.

> "Rest outranks food at the same distance. But a café one minute away beats
> a lounge nine minutes away, which is what a student actually wants."

This is the worked example from the design reference, and it's also covered
by an automated test.

---

## 4. The ranking against the real database

Exit the shell (`exit()`), then:

```bash
python manage.py rank_nearby Atkins --limit 5
```
**Expect:** five resources, highest score first, with tier and walk time.
Rest spots inside or right next to Atkins score 30.0 and top the list.

Narrow it to one category:

```bash
python manage.py rank_nearby "Student Union" --category Food --limit 3
```
**Expect:** the three nearest food spots, the closest scoring highest.

Or the same thing from the shell, to show it's plain Python over the ORM:

```python
from resources.models import Building
from resources.ranking import rank_resources
atkins = Building.objects.get(name="Atkins")
for r in rank_resources(atkins.latitude, atkins.longitude, limit=5):
    print(f"{r.score:5.1f}  tier {r.tier}  {r.walk_minutes:4.1f} min  {r.resource.name}")
```

---

## 5. Near Me on the map

On `/map/`:
1. Click **Near me** (bottom right, above the zoom buttons). The browser asks
   for location.
2. On a laptop, location is often blocked or unavailable. The panel says so
   and shows a **From** menu. Pick **Atkins**.
3. The ranked list appears, best first. Click a result to show its score
   inputs (tier, distance, availability), then **Show on map**. Students
   never see the score number itself; use `rank_nearby` (section 4) to show
   the numbers.
4. Select the **Food** chip. The list re-ranks to food only.

> "If a student allows location, this ranks from where they're standing. If
> they don't, they pick the nearest building instead. Either way it's the
> same function we just ran from the command line."

---

## If something doesn't work live

- `Unknown command: 'rank_nearby'` → you're not on `group-b/phase-4`.
- `No building matches` → check the spelling. Partial names work, but a name
  that matches several buildings (e.g. "hall") asks you to be more specific.
- Empty results → the database isn't seeded. Run `python manage.py seed_demo`.
