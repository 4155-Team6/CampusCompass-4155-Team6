"""Sending email (task 10): one function, ``send_app_email``, used everywhere the app emails someone.

Which service carries the message is set by the ``EMAIL_PROVIDER`` environment variable:

* ``brevo`` or ``resend``: the provider's HTTPS API (the sender and API key come from the environment).
  Render blocks SMTP ports 25, 465 and 587, so there is no SMTP option.
* unset or ``console``: Django's configured email backend (the console in development, the in-memory
  outbox in tests), so nothing is ever sent by accident.

Every attempt is recorded in an ``EmailLog`` row, which the admin Outbox lists. A failed send never
breaks the request that asked for it: the failure is logged, the row is marked ``failed`` and the
caller carries on.
"""

import json
import logging
import re
import threading
import urllib.error
import urllib.request
import uuid
from email.utils import parseaddr
from html import unescape

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.mail import EmailMultiAlternatives
from django.db import close_old_connections
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.html import strip_tags

from .accounts import email_is_confirmed
from .email_kinds import kind_for
from .models import EmailLog, EmailPreference

logger = logging.getLogger(__name__)

PROVIDERS = ("console", "brevo", "resend")
REQUEST_TIMEOUT_SECONDS = 8  # a slow provider must not hold a page for long
ERROR_BODY_CHARS = 300  # how much of a provider's error answer is kept


class ProviderError(Exception):
    """The provider refused or could not be reached; the message is safe to store and show."""


def configured_provider() -> str:
    """The provider named by ``settings.EMAIL_PROVIDER``; an unknown name is a configuration error
    (a typo must not quietly mean "send nothing")."""
    name = (getattr(settings, "EMAIL_PROVIDER", "") or "console").strip().lower()
    if name not in PROVIDERS:
        raise ImproperlyConfigured(f"EMAIL_PROVIDER={name!r} is not one of {', '.join(PROVIDERS)}.")
    return name


def absolute_url(path: str) -> str:
    """``path`` on this site's public address (``settings.SITE_URL``), for links inside an email."""
    return settings.SITE_URL.rstrip("/") + path


def html_to_text(html: str) -> str:
    """A plain-text version of an email's HTML: links become "label (address)", paragraphs and list
    items become lines, tags and style blocks vanish."""
    text = re.sub(r"<(script|style)\b.*?</\1>", "", html, flags=re.S | re.I)

    def link(match):
        label = " ".join(strip_tags(match.group(2)).split())
        return (
            match.group(1)
            if not label or label == match.group(1)
            else f"{label} ({match.group(1)})"
        )

    text = re.sub(r'<a\s[^>]*href="([^"]+)"[^>]*>(.*?)</a>', link, text, flags=re.S | re.I)
    text = re.sub(r"</(p|div|h[1-6])>", "\n\n", text, flags=re.I)
    text = re.sub(r"<br\s*/?>|</(li|tr)>", "\n", text, flags=re.I)
    lines = [" ".join(line.split()) for line in unescape(strip_tags(text)).splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def render_email(kind, template, context):
    """``(html, text)`` for ``template`` with the links and footer every email shares added to
    ``context``."""
    full = {
        "site_url": settings.SITE_URL.rstrip("/"),
        "settings_url": absolute_url(reverse("email_settings")),
        "mandatory": not kind.can_turn_off,
        **(context or {}),
    }
    html = render_to_string(template, full)
    return html, html_to_text(html)


def _preference(user, kind) -> bool:
    """Whether ``user`` gets ``kind``: their saved choice, else the kind's default."""
    if user is not None:
        saved = EmailPreference.objects.filter(user=user, kind=kind.key).values_list(
            "enabled", flat=True
        )
        for enabled in saved:
            return enabled
    return kind.default_on


def _over_daily_cap() -> bool:
    start = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    sent_today = EmailLog.objects.filter(status=EmailLog.Status.SENT, created__gte=start).count()
    return sent_today >= settings.EMAIL_DAILY_CAP


def _scrub(text: str) -> str:
    """``text`` with any API key removed, so an error stored or logged can never carry one."""
    for key in (settings.BREVO_API_KEY, getattr(settings, "RESEND_API_KEY", "")):
        if key:
            text = text.replace(key, "[key hidden]")
    return text


def _post_json(provider, url, headers, payload):
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS):
            return
    except urllib.error.HTTPError as error:
        detail = error.read(ERROR_BODY_CHARS).decode("utf-8", "replace")
        raise ProviderError(f"{provider} answered {error.code}: {detail}") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise ProviderError(f"Could not reach {provider}: {error}") from error


def _send_brevo(*, to, subject, html, text, idempotency_key):
    # Brevo has no idempotency header, so the key is only recorded.
    if not settings.BREVO_API_KEY:
        raise ProviderError("BREVO_API_KEY is not set.")
    name, address = parseaddr(settings.DEFAULT_FROM_EMAIL)
    sender = {"email": address, **({"name": name} if name else {})}
    _post_json(
        "Brevo",
        "https://api.brevo.com/v3/smtp/email",
        {"api-key": settings.BREVO_API_KEY},
        {
            "sender": sender,
            "to": [{"email": to}],
            "subject": subject,
            "htmlContent": html,
            "textContent": text,
        },
    )


def _send_resend(*, to, subject, html, text, idempotency_key):
    if not settings.RESEND_API_KEY:
        raise ProviderError("RESEND_API_KEY is not set.")
    _post_json(
        "Resend",
        "https://api.resend.com/emails",
        {"Authorization": f"Bearer {settings.RESEND_API_KEY}", "Idempotency-Key": idempotency_key},
        {
            "from": settings.DEFAULT_FROM_EMAIL,
            "to": [to],
            "subject": subject,
            "html": html,
            "text": text,
        },
    )


def _send_console(*, to, subject, html, text, idempotency_key):
    message = EmailMultiAlternatives(subject, text, settings.DEFAULT_FROM_EMAIL, [to])
    message.attach_alternative(html, "text/html")
    message.send(fail_silently=False)


_SENDERS = {"brevo": _send_brevo, "resend": _send_resend, "console": _send_console}


def _record(**fields):
    """Saves the ``EmailLog`` row; if even that fails (the database is down) it is logged and the
    caller still carries on."""
    try:
        return EmailLog.objects.create(**fields)
    except Exception:
        logger.exception(
            "Could not record the %s email to %s in the outbox.", fields["kind"], fields["to"]
        )
        return None


def run_in_background(function, *args):
    """Run ``function(*args)`` after the response is on its way, so a page that sometimes sends an
    email and sometimes does not (the password reset form) takes the same time either way. With
    ``settings.EMAIL_IN_BACKGROUND`` off (tests) it simply runs now. An exception is logged."""
    if not settings.EMAIL_IN_BACKGROUND:
        function(*args)
        return

    def work():
        try:
            function(*args)
        except Exception:
            logger.exception("A background email job failed.")
        finally:
            close_old_connections()  # a thread opens its own database connection; let go of it

    threading.Thread(target=work, daemon=True).start()


def send_app_email(kind, to, subject, template, context=None, *, user=None):
    """Email ``to`` (an address) a message built from ``template`` and ``context``; returns the
    ``EmailLog`` row, or None when it could not even be recorded.

    ``kind`` is a key of ``email_kinds.KINDS``. For a kind the student may turn off, pass ``user`` so
    their choice is honoured (without a user only kinds that are on by default are sent); account
    kinds ignore choices and the daily cap. Nothing here raises for a failed send: the row is marked
    ``failed`` with the reason. A kind that does not exist or a template that does not render is a bug
    in the caller, so with ``DEBUG`` on it raises; otherwise it is logged and recorded as failed.
    """
    try:
        kind_info = kind_for(kind)
    except ValueError:
        if settings.DEBUG:
            raise
        logger.exception("send_app_email called with an unknown kind.")
        return _record(
            kind=str(kind)[:40], to=to, subject=subject, status=EmailLog.Status.FAILED,
            error="Unknown email kind.",
        )  # fmt: skip
    provider = configured_provider()
    base = {"kind": kind_info.key, "to": to, "subject": subject[:300], "provider": provider}

    try:
        html, text = render_email(kind_info, template, context)
    except Exception as error:
        if settings.DEBUG:
            raise
        logger.exception("The %s email template %s did not render.", kind_info.key, template)
        return _record(
            **base, status=EmailLog.Status.FAILED, error=_scrub(f"Template error: {error}")
        )

    if kind_info.can_turn_off:
        if user is not None and not email_is_confirmed(user):
            return _record(
                **base, body=text, status=EmailLog.Status.SKIPPED,
                error="The student has not confirmed their email address.",
            )  # fmt: skip
        if not _preference(user, kind_info):
            return _record(
                **base, body=text, status=EmailLog.Status.SKIPPED,
                error="The student has turned this kind of email off.",
            )  # fmt: skip
        if _over_daily_cap():
            return _record(
                **base, body=text, status=EmailLog.Status.SKIPPED,
                error=f"The daily cap of {settings.EMAIL_DAILY_CAP} emails was reached.",
            )  # fmt: skip

    key = uuid.uuid4().hex
    try:
        _SENDERS[provider](to=to, subject=subject, html=html, text=text, idempotency_key=key)
    except Exception as error:
        message = _scrub(str(error))
        logger.error(
            "Sending the %s email to %s through %s failed: %s", kind_info.key, to, provider, message
        )
        return _record(
            **base, body=text, status=EmailLog.Status.FAILED, error=message, idempotency_key=key
        )
    return _record(**base, body=text, status=EmailLog.Status.SENT, idempotency_key=key)
