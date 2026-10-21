"""Shared helper for tests that run a data migration against historical models.

``migrate_to`` moves the test database to a migration state and returns the
historical apps registry for it. Always restore the latest schema in a
``finally`` (``migrate_to_latest``): pytest-django only flushes rows between
tests, so a test that stops at an old migration would break every later one.
"""

from django.db import connection
from django.db.migrations.executor import MigrationExecutor


def migrate_to(*targets):
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(list(targets))
    return executor.loader.project_state(list(targets)).apps


def migrate_to_latest():
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(executor.loader.graph.leaf_nodes())
