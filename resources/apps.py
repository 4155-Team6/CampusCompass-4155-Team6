from django.apps import AppConfig


class ResourcesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "resources"

    def ready(self):
        from . import (
            account_signals,  # noqa: F401 — every new user gets a ProfileDetails row
            clubs,  # noqa: F401 — registers the succession pre_delete signal
        )
