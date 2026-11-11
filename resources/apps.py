from django.apps import AppConfig


class ResourcesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "resources"

    def ready(self):
        from . import (
            account_signals,  # noqa: F401 — every new user gets a ProfileDetails row
            bans,  # noqa: F401 — registers the signal that refreshes the suspended-ids cache
            clubs,  # noqa: F401 — registers the succession pre_delete signal
            room_signals,  # noqa: F401 — a deleted room session frees its slot
        )
