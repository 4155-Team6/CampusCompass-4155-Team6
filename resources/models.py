"""Core data models for campus resources.

`Category` groups resources by type (rest, food, parking, quiet study, ...).
`Resource` is a single physical spot on campus. A resource can belong to more
than one category, so `Resource.categories` is a ManyToManyField from the first
migration on purpose: Phase 2 seeding and the Phase 3 "Near Me" ranking tiers
both assume a resource can sit in several categories at once, and changing this
later would mean re-seeding every resource.
"""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Lower


class Category(models.Model):
    """A resource type shown as a filter and a map icon group.

    Kept intentionally minimal for Phase 1: just a unique display name. A
    per-category map icon is a Phase 2 (Group B) concern and can be added as a
    new field then without disturbing anything here.

    Uniqueness is enforced case-insensitively (the ``Lower("name")`` constraint)
    so "Food" and "food" cannot both exist — the category name is the canonical
    key for Phase 2 seed data and filter chips. ``unique=True`` is kept as well:
    it is a cheap exact-match index and a clearer error for the common
    exact-duplicate case.
    """

    name = models.CharField(max_length=100, unique=True)

    class Meta:
        verbose_name_plural = "categories"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(Lower("name"), name="category_name_ci_unique"),
        ]

    def __str__(self) -> str:
        return self.name


class Resource(models.Model):
    """A single campus resource at a fixed location.

    Coordinates use ``DecimalField`` rather than ``FloatField`` so stored values
    are exact (no binary-float drift) and compare predictably. six decimal
    places is roughly 0.11 m of precision, far finer than campus navigation
    needs.
    """

    name = models.CharField(max_length=200)

    # ManyToMany from day one — see module docstring. blank=True so partially
    # entered resources and staged seed data are allowed; downstream code
    # (Phase 3 ranking) treats an uncategorised resource as "other" tier.
    categories = models.ManyToManyField(Category, related_name="resources", blank=True)

    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )

    # Free-form because campus floors are not all numbers: "G", "M", "2", "LL".
    floor = models.CharField(max_length=10, blank=True)

    hours = models.TextField(blank=True)
    description = models.TextField(blank=True)

    # Optional; ImageField pulls in Pillow. Stored under MEDIA_ROOT.
    photo = models.ImageField(upload_to="resource_photos/", blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name
