"""Phase 19h-1 (Group B): Campus Compass ID, middle name and email_verified.

``campus_id`` is added nullable, every existing user gets a ``UserAccount``
and an ID from 100001 in join order (``date_joined``, then ``id``), every
existing row is marked ``email_verified`` (the seeded and admin accounts
predate sign-up; P19 19h "mark them email_verified=True"), and only then is
the column made unique and non-null. Reversing drops the three fields; the
backfilled rows themselves are left (a no-op RunPython reverse), since 0024's
model is still valid without these fields.
"""

from django.conf import settings
from django.db import migrations, models

CAMPUS_ID_START = 100001


def backfill_campus_ids(apps, schema_editor):
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    UserAccount = apps.get_model("resources", "UserAccount")
    have_rows = set(UserAccount.objects.values_list("user_id", flat=True))
    UserAccount.objects.bulk_create(
        [
            UserAccount(user_id=user_id)
            for user_id in User.objects.exclude(pk__in=have_rows).values_list("pk", flat=True)
        ]
    )
    next_id = CAMPUS_ID_START
    accounts = UserAccount.objects.select_related("user").order_by(
        "user__date_joined", "user__id"
    )
    for account in accounts:
        account.campus_id = next_id
        account.email_verified = True
        account.save(update_fields=["campus_id", "email_verified"])
        next_id += 1
    if schema_editor.connection.vendor == "postgresql":
        # The inserts above leave deferred foreign-key checks pending, and
        # Postgres refuses the AlterField below ("pending trigger events")
        # until they have run. Run them now, inside this same transaction.
        schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")


class Migration(migrations.Migration):

    dependencies = [
        ("resources", "0024_useraccount"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="useraccount",
            name="campus_id",
            field=models.PositiveIntegerField(editable=False, null=True),
        ),
        migrations.AddField(
            model_name="useraccount",
            name="middle_name",
            field=models.CharField(blank=True, max_length=150),
        ),
        migrations.AddField(
            model_name="useraccount",
            name="email_verified",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(backfill_campus_ids, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="useraccount",
            name="campus_id",
            field=models.PositiveIntegerField(editable=False, unique=True),
        ),
    ]
