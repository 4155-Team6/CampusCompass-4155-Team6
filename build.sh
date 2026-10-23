#!/usr/bin/env bash
# Render build step for Campus Compass.
# Referenced by render.yaml as buildCommand. Run from the repo root.

set -o errexit  # abort the build on the first failing command

pip install -r requirements.txt
python manage.py collectstatic --no-input
# Render free tier has no preDeployCommand; migrations and seed run here
# in the build step. seed_demo is idempotent and updates drifted rows; --full adds the expanded demo data.
python manage.py migrate
python manage.py seed_demo --full
# Keep the demo's dates current: a no-op right after the seed, which already anchors them to today.
python manage.py roll_demo_dates
