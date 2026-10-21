from django.db import migrations


def officers_can_edit_club_info(apps, schema_editor):
    """Phase 18 task 2: Officer gains can_edit_club_info (the new default in
    clubs.DEFAULT_CLUB_ROLES). seed_default_roles only creates missing roles, so
    clubs that already exist keep the old False until this runs. Treasurer
    already has the flag and is not touched. Titles come from the fixed seeded
    set, so title plus rank identifies an Officer role."""
    ClubRole = apps.get_model("resources", "ClubRole")
    ClubRole.objects.filter(title="Officer", rank=3, can_edit_club_info=False).update(
        can_edit_club_info=True
    )


class Migration(migrations.Migration):

    dependencies = [
        ("resources", "0020_club_info_fields"),
    ]

    operations = [
        # Reverse is a no-op on purpose: the old default no longer exists to
        # restore, and a club that deliberately granted the flag would lose it.
        migrations.RunPython(officers_can_edit_club_info, migrations.RunPython.noop),
    ]
