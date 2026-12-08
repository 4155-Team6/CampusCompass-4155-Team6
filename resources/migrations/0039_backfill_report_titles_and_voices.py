"""Give every existing report a title and its author's voice.

The title is the first 80 characters of the description, or the issue type and place name when the
description is empty. Reversing blanks the titles and removes the authors' voices.

``status_changed_at`` and ``fixed_at`` are left empty: when an old report changed is not known.
"""

from django.db import migrations
from django.db.models import F

TITLE_MAX = 80
PLACE_MODELS = {
    "building": ("Building", "name"),
    "resource": ("Resource", "name"),
    "parking": ("ParkingFacility", "name"),
    "announcement": ("ClubAnnouncement", "title"),
}
ISSUE_LABELS = {
    "closed_or_broken": "Closed or broken",
    "wrong_information": "Wrong information",
    "safety_or_access": "Safety or access",
}


def _fallback_title(apps, report):
    model_name, field = PLACE_MODELS[report.target_type]
    model = apps.get_model("resources", model_name)
    place = model.objects.filter(pk=report.target_id).values_list(field, flat=True).first()
    kind = ISSUE_LABELS.get(report.issue_type, "Problem")
    return f"{kind}: {place or 'a removed place'}"[:TITLE_MAX]


def backfill(apps, schema_editor):
    Report = apps.get_model("resources", "Report")
    ReportVoice = apps.get_model("resources", "ReportVoice")
    for report in Report.objects.filter(title="").iterator():
        # One line: a title is shown in lists, and a description may have line breaks.
        title = " ".join(report.description.split())[:TITLE_MAX].rstrip()
        Report.objects.filter(pk=report.pk).update(title=title or _fallback_title(apps, report))
    for report in Report.objects.filter(user__isnull=False).iterator():
        voice, created = ReportVoice.objects.get_or_create(report=report, user_id=report.user_id)
        if created:
            # created_at is auto_now_add; the author's voice dates from the report itself.
            ReportVoice.objects.filter(pk=voice.pk).update(created_at=report.created_at)


def undo(apps, schema_editor):
    Report = apps.get_model("resources", "Report")
    ReportVoice = apps.get_model("resources", "ReportVoice")
    ReportVoice.objects.filter(user_id=F("report__user_id")).delete()
    Report.objects.update(title="")


class Migration(migrations.Migration):
    dependencies = [("resources", "0038_report_status_fields_and_voices")]

    operations = [migrations.RunPython(backfill, undo)]
