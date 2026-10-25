"""
Send one test email through the configured provider (task 10), to check the setup.

Prints what happened and exits with an error if the send failed, so it can be run after setting
EMAIL_PROVIDER, the API key and DEFAULT_FROM_EMAIL on a deploy. The email is also listed in the
admin Outbox. With the default console provider it just prints the message.

Usage:
    python manage.py send_test_email you@example.com
"""

from django.core.management.base import BaseCommand, CommandError

from resources.emailing import configured_provider, send_app_email


class Command(BaseCommand):
    help = "Send a test email through the configured provider."

    def add_arguments(self, parser):
        parser.add_argument("to", help="The address to send the test to.")

    def handle(self, *args, **options):
        provider = configured_provider()
        row = send_app_email(
            "test",
            options["to"],
            "Campus Compass test email",
            "email/test.html",
            {"provider": provider},
        )
        if row is None:
            raise CommandError(
                "The email could not even be recorded; check the database and the log."
            )
        if row.status != row.Status.SENT:
            raise CommandError(f"The {provider} send did not work ({row.status}): {row.error}")
        self.stdout.write(
            self.style.SUCCESS(f"Sent through {provider} to {row.to}. See the Outbox in the admin.")
        )
