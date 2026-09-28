# Group E — Quality, Process & Deployment

## State
- Current phase: —
- Status: Phase 1 support complete — pre-commit (Black + Ruff), GitHub
  Actions CI, pytest scaffold, Dependabot, Render, and setup docs.
- Seed data exists on `main`. `build.sh` now runs `python manage.py seed_demo`
  after migrate so a Render deploy is not an empty database. There is still
  no separate seed-*reset* command (wipe then reseed); `seed_demo` updates
  in place.

## Files
See `docs/setup.md`, `.github/workflows/ci.yml`, `.pre-commit-config.yaml`,
`pyproject.toml`, `build.sh`, and `render.yaml`.
