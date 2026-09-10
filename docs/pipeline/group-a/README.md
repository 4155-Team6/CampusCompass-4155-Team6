# Group A — Backend & Core Logic

## State
- Current phase: 1
- Current round: 2 complete + Phase 1 sign-off issued (2026-09-10). Nothing
  committed — the owner reviews and commits personally.
- Status: **CONDITIONAL SIGN-OFF for Tasks 1–2.** Every acceptance criterion
  verifiable without a Render account is MET, including a full `migrate` + model
  probe + DB-level constraint check against real PostgreSQL 18 (build notes
  "Round 2 — §5 (B)"). Round 2 fix list fully discharged (BUG-A1/A2/A3/A4/A6,
  MGR-1, MGR-2, MGR-3, §6 nit). No regressions or scope creep from Round 2. One
  acceptance criterion — "deployed Render URL loads" — is OPEN as a human-owned
  trailing follow-up (no Render account in the pipeline); it does not block
  committing Tasks 1–2 or starting Tasks 3–5.
- **Tasks 3–5 are cleared to start.**
- Awaiting from the owner:
  1. Commit the Round 2 work (owner's own action, per process).
  2. **Render Blueprint deploy** + confirm `GET /` on the deployed URL returns
     the landing page; paste URL + response into build notes "Round 2 — §6".
     Until then the Phase 1 "deployed URL loads" criterion stays OPEN and Phase 1
     as a whole is not fully signed off. Done-condition in the manager review
     §7.2.
  3. Optional: fold the §7.4 residual (`ALLOWED_HOSTS=""` explicit-empty edge)
     into the Group E hardening pass.

## Files
- `01-task1-2-build-notes.md` — coder build notes, Phase 1 Tasks 1 & 2. Includes
  "Round 2 — fix round", "Round 2 — §5 (A)" (verbatim fresh-clone SQLite
  transcript), "Round 2 — §5 (B)" (real PostgreSQL 18 `migrate` + model probe +
  `\d` constraint check), and the "Round 2 — §6" status table.
- `01-task1-2-bug-report.md` — tester report, Phase 1 Round 1 (Blocker 0 ·
  Major 1 · Minor 3 · Nit 2).
- `01-task1-2-manager-review.md` — manager review + **Phase 1 sign-off (§7,
  2026-09-10)**. Verdict: **conditional sign-off for Tasks 1–2** — accepted and
  ready to commit; Render deploy carried as a human-owned follow-up; Tasks 3–5
  cleared. Round 1 findings (§2–§6) annotated with Round 2 outcomes; BUG-A1
  closed by owner ruling; manager-caught MGR-1/2/3 all resolved.
