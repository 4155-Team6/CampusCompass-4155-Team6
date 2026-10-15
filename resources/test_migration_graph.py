"""Guards the migration graph against parallel branches.

Two groups building on the same parent migration (e.g. phase 10's
0013_tip_overhaul and phase 14's study sessions) merge cleanly in git but leave
two leaf nodes, which makes `migrate` refuse to run. `manage.py check` does not
catch it, so CI only failed once pytest tried to build the test database.
"""

from django.db.migrations.loader import MigrationLoader


def test_each_app_has_a_single_migration_leaf():
    # MigrationLoader(None) reads the migration files only; no database needed.
    conflicts = MigrationLoader(None, ignore_no_migrations=True).detect_conflicts()

    assert conflicts == {}, (
        f"Multiple leaf migrations: {conflicts}. Point the newer migration's "
        "dependency at the current leaf, or run `makemigrations --merge`."
    )
