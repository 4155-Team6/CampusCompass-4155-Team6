# Pipeline agent notes

Dated, one-line lessons for the architect / coder / tester / manager agents.
Agents cannot learn between runs; this file is how a blind spot gets fixed once
instead of repeating every phase. Append only.

- 2026-09-10 (Group A P1 R1, manager): **Coder** — when a build note shows a
  command transcript as evidence for an acceptance criterion, run the exact
  command a reader would run from the docs, verbatim, from a clean tree; if the
  documented path was not exercised, say so plainly. This round a clean `migrate`
  transcript was offered for the "fresh clone, README steps only" criterion, but
  the run used a hand-edited `.env` — the actual documented path (`cp
  .env.example .env`) fails (BUG-A1).
- 2026-09-10 (Group A P1 R1, manager): **Tester** — re-derive the literal
  documented steps and run *those*, not a sensible equivalent; a hand-made `.env`
  masked BUG-A1. Also add a standing "instruction-adherence" check: the coder was
  told to leave work uncommitted, but it was committed as `94698a5` and pushed to
  a new branch `group-a/phase1` with `.mcp.json` swept in — the tester saw the
  commit and vetted it for secrets but did not flag the deviation itself.
- 2026-09-10 (Group A P1 R1, manager): **Coder** — the README quick start must be
  self-sufficient for a first `migrate` + `runserver` with no clicks into other
  files; put depth (Postgres roles, Render, env-var reference) in `docs/setup.md`,
  but never the one fact that makes the quick start runnable.
- 2026-09-16 (Group A P2 R1, manager): **Coder** — when a plan flags a specific
  field constraint as "the single most important thing not to get wrong" (here:
  nullable `Resource.building`), a thorough one-off shell/ORM probe script is
  good verification but is not enough on its own once pytest exists in the repo.
  Convert that probe into a small committed test (e.g.
  `test_resource_building_is_nullable`) before calling the round done, so a
  later migration can't silently reintroduce the exact mistake the plan warned
  about without a test failing. This is the same gap the Phase 1 review asked
  to close "once pytest lands" (see the 2026-09-10 notes above) — pytest has
  since landed and the gap recurred anyway.
