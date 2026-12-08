"""Changes nothing. The time this is recorded as applied is the default for
``REPORTS_PUBLIC_FROM``: reports filed before then were written for staff only.

If migrations are ever squashed, keep this record or set ``REPORTS_PUBLIC_FROM``; without it no
report is public.
"""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("resources", "0040_require_report_title")]

    operations = []
