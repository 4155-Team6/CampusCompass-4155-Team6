# Campus Compass — Meeting Demo Cheat Sheet

**Setup, before the meeting starts:**
```bash
source venv/bin/activate
python manage.py shell
```

---

## 1. Set up the problem (say this first, no typing)

> "Students need to find what's around them right now — food, parking, a
> place to study — and that information is scattered across different UNCC
> pages that don't rank or filter it for you. What I'm about to show is real
> data, in a real database, queried through Python — which is what we were
> asked to demonstrate."

---

## 2. The data is real, not a mockup

```python
from resources.models import Building
Building.objects.get(name="Atkins").campus_number
```
**Expect:** `'0004'`

> "This isn't sample data — `0004` is Atkins's actual UNCC building number,
> pulled from the university's own systems."

---

## 3. A real relationship, working

```python
from resources.models import Resource
Resource.objects.filter(categories__name="Food").values_list("name", "building__name")
```
**Expect:** a list of real vending machines and restaurants, each paired with
its real building — two entries (Subway, Wild Blue) show `None` for building,
which is intentional.

> "A resource can belong to more than one category, and can optionally live
> inside a building — this join is a real many-to-many relationship. Subway
> and Wild Blue show `None` on purpose — that's a standalone resource, one
> that isn't inside any of our currently-seeded buildings, and the model
> supports that by design."

---

## 4. A constraint holding, from testing

```python
from resources.models import Category
Category.objects.filter(name__iexact="rest")
```
**Expect:** `<QuerySet [<Category: Rest>]>`

> "This finds 'Rest' whether you search 'rest', 'Rest', or 'REST' — a
> database-level constraint we specifically wrote a test for, since two
> categories differing only by capitalization would silently break the data
> downstream."

---

## 5. Real-world weight

```python
from resources.models import ParkingFacility
ParkingFacility.objects.filter(total_spaces__isnull=False).values(
    "name", "total_spaces", "occupied_spaces"
)
```
**Expect:** five decks, each with real published capacity —
Union Deck 1,012 spaces, East Deck 1 588, East Deck 2 539,
Snyder Deck 1,320, South Village Deck 1,225.

> "These aren't placeholder numbers — this is UNCC's own published parking
> capacity, sourced directly from Parking and Transportation Services.
> `occupied_spaces` is a simulated value for the demo, clearly labeled as
> such in the app — a real live feed is a stretch goal, not something we're
> claiming to have."

---

## 6. Point forward

> "What's not built yet is the ranking layer on top of this — the Near Me
> algorithm that takes a student's location and this data and returns a
> weighted, sorted list, factoring in category priority, distance, and
> crowd-reported availability. That's the project's computational
> component, and it's next on the plan."

---

## Backup queries, if there's time or questions

```python
# All resources inside one specific building
Resource.objects.filter(building__name="Woodward Hall")

# Everything in the "Rest" category, count only
Resource.objects.filter(categories__name="Rest").count()

# A resource with no building at all (the standalone path)
Resource.objects.filter(building__isnull=True).values_list("name", flat=True)

#listing users
from django.contrib.auth.models import User
User.objects.select_related("profile").values(
  "username", "first_name", "last_name", "profile__student_id")

#listing parking facilities
from resources.models import ParkingFacility
ParkingFacility.objects.values("name", "total_spaces", "occupied_spaces")

#listing buildings
from resources.models import Building
Building.objects.all().values(
  "name", "campus_number", "latitude", "longitude", "building_type", "arcgis_objectid")

#Ordered
for b in Building.objects.all().order_by("name"):
  print(f"{b.name:30} {b.latitude}, {b.longitude}   ({b.building_type})")
```

## If something doesn't work live

- `ModuleNotFoundError` → venv not activated. `source venv/bin/activate`
- Empty querysets → data may not be seeded. `python manage.py seed_demo`
- Anything else → fall back to reading this sheet's "Expect" lines aloud
  and showing the code instead of running it live.
