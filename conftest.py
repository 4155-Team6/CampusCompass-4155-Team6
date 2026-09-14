"""Shared pytest configuration."""

from django.test import override_settings

TEST_STORAGES = override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)


def pytest_configure():
    TEST_STORAGES.enable()
