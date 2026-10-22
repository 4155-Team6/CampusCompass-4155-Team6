"""Phase 19f B (Group B): the "Report a problem" place picker.

docs/pipeline/group-b/17-phase19-remaining-plan.md Phase 2. Group D's
submit_report view and ReportForm are unchanged; these tests pin that the
new template still renders exactly D's two fields and POST target, and that
the picker markup and script the browser enhances are present.
"""

import re
from decimal import Decimal
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse

from resources.models import Building, Report, Resource
from resources.rate_limit import SUBMISSION_CAP

User = get_user_model()


def _user(username="reporter19"):
    return User.objects.create_user(username=username)


def _building(name="Woodward Hall"):
    return Building.objects.create(
        name=name,
        campus_number="25",
        latitude=Decimal("35.307"),
        longitude=Decimal("-80.735"),
        building_type="academic",
    )


def _resource(name="Vending machine"):
    return Resource.objects.create(
        name=name, latitude=Decimal("35.306"), longitude=Decimal("-80.733")
    )


def _form(content):
    start = content.index('<form method="post" class="cc-form')
    return content[start : content.index("</form>", start)]


@pytest.mark.django_db
def test_anonymous_visitors_still_go_to_log_in(client):
    response = client.get(reverse("report_new"))
    assert response.status_code == 302
    assert response.url == "/accounts/login/?next=/reports/new/"


@pytest.mark.django_db
def test_form_keeps_exactly_ds_two_fields_and_post_target(client):
    _building()
    client.force_login(_user())
    content = client.get(reverse("report_new")).content.decode()
    form = _form(content)
    assert "action=" not in form.split(">", 1)[0]
    names = set(re.findall(r'name="([^"]+)"', form)) - {"csrfmiddlewaretoken"}
    assert names == {"target", "description"}
    assert '<select name="target"' in form
    assert '<textarea name="description"' in form


@pytest.mark.django_db
def test_preselected_target_names_it_and_selects_the_option(client):
    resource = _resource()
    client.force_login(_user())
    content = client.get(
        reverse("report_new"), {"target_type": "resource", "target_id": resource.pk}
    ).content.decode()
    assert "About Resource — Vending machine" in content
    assert f'<option value="resource:{resource.pk}" selected>' in content


@pytest.mark.django_db
def test_posting_creates_a_report_and_short_text_shows_ds_error(client):
    building = _building()
    client.force_login(_user())
    response = client.post(
        reverse("report_new"),
        {"target": f"building:{building.pk}", "description": "Door is broken again"},
    )
    assert response.status_code == 302
    assert response.url == "/map/"
    assert Report.objects.count() == 1

    short = client.post(
        reverse("report_new"), {"target": f"building:{building.pk}", "description": "Too short"}
    )
    assert short.status_code == 200
    assert "Ensure this value has at least 10 characters" in short.content.decode()
    assert Report.objects.count() == 1


@pytest.mark.django_db
def test_the_submission_cap_message_is_an_alert(client):
    user = _user()
    building = _building()
    for i in range(SUBMISSION_CAP):
        Report.objects.create(
            user=user, target_type="building", target_id=building.pk, description=f"report {i}"
        )
    client.force_login(user)
    content = client.post(
        reverse("report_new"),
        {"target": f"building:{building.pk}", "description": "One more report over the cap."},
    ).content.decode()
    alert = content[content.index('<ul class="errorlist" role="alert">') :]
    alert = alert[: alert.index("</ul>")]
    assert "Submission limit" in alert


@pytest.mark.django_db
def test_page_has_the_picker_issue_chips_and_script(client):
    _building()
    client.force_login(_user())
    content = client.get(reverse("report_new")).content.decode()
    assert "data-report-picker hidden" in content
    assert '<label for="cc-report-search">Search places</label>' in content
    assert 'id="cc-report-search"' in content
    for issue in ("Closed or broken", "Wrong information", "Safety or access"):
        assert f'data-issue="{issue}" aria-pressed="false">{issue}</button>' in content
    assert "data-issues hidden" in content
    assert "resources/report-picker.js" in content
    assert "css/redesign.css" in content.split("</head>")[0]
    assert "Who gets this report" in content
    assert "Nothing is emailed automatically." in content
    assert 'href="/map/">Back to Explore</a>' in content


def test_report_picker_js_reads_options_recent_places_and_group_headings():
    js = (Path(settings.BASE_DIR) / "static" / "resources" / "report-picker.js").read_text(
        encoding="utf-8"
    )
    assert '"cc-report-recent"' in js
    assert "localStorage.getItem(RECENT_KEY)" in js
    assert "localStorage.setItem(RECENT_KEY" in js
    assert "select.options" in js
    assert '"Buildings"' in js and '"Places"' in js
    assert "innerHTML" not in js  # results are built with createElement and textContent
