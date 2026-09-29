from django.db import migrations


def rename_or_merge_parking_category(apps, schema_editor):
    """Fold any leftover "Parking" category into "Parking Amenity".

    A plain rename in resources/seed_demo_data.py isn't enough by itself:
    seed_demo's category loader matches by name via get_or_create, so on any
    environment where seed_demo already ran against the old data (before
    this migration existed), it created a *new* "Parking Amenity" row rather
    than renaming the old one in place — leaving the old "Parking" row
    behind, orphaned and empty, still showing up as a duplicate filter chip.
    This handles both cases: a clean rename when only the old name exists,
    and a merge (reassign any straggling resources, then drop the
    duplicate) when both already exist.
    """
    Category = apps.get_model("resources", "Category")
    old = Category.objects.filter(name="Parking").first()
    if old is None:
        return

    new = Category.objects.filter(name="Parking Amenity").first()
    if new is None:
        old.name = "Parking Amenity"
        old.icon_key = "parking-amenity"
        old.save(update_fields=["name", "icon_key"])
        return

    for resource in old.resources.all():
        resource.categories.add(new)
    old.delete()


class Migration(migrations.Migration):

    dependencies = [
        ("resources", "0006_club_role_membership"),
    ]

    operations = [
        migrations.RunPython(rename_or_merge_parking_category, migrations.RunPython.noop),
    ]
