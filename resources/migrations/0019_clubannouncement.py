from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def grant_announcement_permission(apps, schema_editor):
    ClubRole = apps.get_model("resources", "ClubRole")
    ClubRole.objects.filter(rank__in=(1, 2, 3)).update(can_post_announcements=True)


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("resources", "0018_eventregistration_invited"),
    ]

    operations = [
        migrations.AddField(
            model_name="clubrole",
            name="can_post_announcements",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(grant_announcement_permission, migrations.RunPython.noop),
        migrations.CreateModel(
            name="ClubAnnouncement",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("title", models.CharField(max_length=200)),
                ("body", models.TextField(blank=True)),
                ("pinned", models.BooleanField(default=False)),
                (
                    "audience",
                    models.CharField(
                        choices=[("members", "Members"), ("public", "Public")],
                        default="members",
                        max_length=20,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "author",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="club_announcements",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "club",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="announcements",
                        to="resources.club",
                    ),
                ),
            ],
            options={
                "ordering": ["-pinned", "-created_at"],
            },
        ),
        migrations.AlterField(
            model_name="report",
            name="target_type",
            field=models.CharField(
                choices=[
                    ("building", "Building"),
                    ("resource", "Resource"),
                    ("parking", "Parking facility"),
                    ("announcement", "Club announcement"),
                ],
                max_length=20,
            ),
        ),
    ]
