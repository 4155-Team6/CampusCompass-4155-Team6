# Group B — Phase 10 Tasks 7-8 build notes (tips UI)

Branch: `group-b/phase10-tips-ui`, **stacked on top of**
`group-a/phase10-tips-overhaul` (not `main`). This branch calls Group A's
`create_tip`/`cast_vote`, `Tip.objects.active()` and the `TipVote` model,
which only exist on that branch until it merges. Open this branch's PR
against the Group A branch, or rebase onto `main` once Group A merges first.

## Task

`docs/pipeline/shared/01-plan.md`, "Phase 10 — Tips overhaul". Built to
the task text only:

- **Task 7:** a tip form with a type picker, an optional building/resource
  and an expiry choice; a badge for each type on every tip; Confirm and
  Resolved buttons that show counts; a filter by type.
- **Task 8:** a tip count on building and resource pins and panels, and a
  badge on the pin for the most severe active tip (issue, then heads_up,
  then everything else).

## Decisions made

- **"Optional building/resource":** both detail pages have the form. The
  resource page's form attaches the tip to that resource. The building
  page's form attaches it to the building, with an optional "About"
  select for one resource inside it. Without a form on the building page,
  a building tip couldn't be left at all.
- **Voting is a plain POST plus redirect** (`/tips/<id>/vote/`), the same
  as the detail pages' other forms. Group A's rejections (already
  resolved, expired) are shown as an error message. `next` is checked the
  same way `favorite_toggle` checks it.
- **Severity among "the rest":** the plan only fixes issue first and
  heads_up second. The remaining types are ranked accessibility,
  availability, then recommendation (`tip_display.TIP_SEVERITY`).
- **Pin counts only include tips attached directly.** A tip on a resource
  inside a building counts on the resource's pin, not the building's,
  unless the tip names the building too.
- **Detail pages still list the 10 newest tips**, as the Phase 5B page
  did. They now list active tips only.

## Not built (outside tasks 7-8)

- The `floor_room` field on the form. Group A's model and `create_tip`
  support it.
- A Reactivate button for `reactivate_tip`.
- Showing the viewer's own vote as pressed or disabled.
- Hiding the availability question for other types, and a hint listing
  each type's default lifetime.

## What was built

- `resources/tip_display.py` (new): `tip_summaries()` gives each building
  and resource its count and most severe type from one query.
  `tips_for_page()` returns active tips with confirm and resolved counts.
- `resources/student_forms.py`: `TipForm` with `tip_type`,
  `availability_signal` (required only for availability tips), an optional
  `resource` field (building page only), `text` and `expiry`.
- `resources/student_views.py`: shared tip context and render helpers,
  `submit_building_tip`, and `tip_vote`. Group A's placeholder
  `tip_type=AVAILABILITY` line is gone.
- `resources/urls.py`: `submit_building_tip`, `tip_vote`.
- Templates: `_tip_form.html` and `_tip_list.html` (new, shared), included
  by `resource_detail.html` and `building_detail.html`.
- `resources/views.py` (`map_payload`): `tip_count` and `top_tip_type` on
  every building and resource.
- `static/resources/map.js`: `tipPinHtml` draws the count badge at the
  top-left of building and resource pins, coloured by the most severe
  type, so it never collides with the hidden-resource badge at the
  top-right. `tipSummary` adds the "N active tips" line in the resource
  popup and the building panel.
- CSS: `--tip-*` tokens and the `.cc-tip-*` styles in `site.css`;
  `.cc-tip-pin` in `map.css`.

## Testing performed

- `resources/test_phase10_tips_ui.py` (new, 24 tests) covers:
  - form validation and expiry presets
  - building-only tips, building plus resource tips, and a resource from
    another building being rejected
  - that expired and resolved tips are absent from the list
  - the type badges and the type filter
  - vote counts, and that anonymous visitors get no buttons
  - a confirm vote on an availability tip extending it by 2 hours
  - a second vote replacing the first
  - the author's resolved vote removing the tip from the page
  - the message shown when voting on a resolved tip
  - that `next` can't redirect off-site, and that voting needs sign-in and
    POST
  - severity order
  - that `map_payload` counts match `.active()`
  - the map.js wiring
- `resources/tests.py`:
  - The three tests whose expected behaviour changed on purpose were
    updated: the old "Recent reports" heading, the tip POST now sending
    `tip_type`, and `test_building_page_has_no_tip_form` replaced by
    `test_building_page_has_a_tip_form`.
  - Both map query-count budgets went up by one, for the single
    `tip_summaries` query.
- black, ruff and `node --check static/resources/map.js` all pass.
- The full suite gives 466 passed and 3 failed on local SQLite. The three
  failures are the existing `threading.Barrier` concurrency tests
  (`test_club_succession`, `test_events`, `test_tip_votes`). They need
  Postgres row locks, and they fail identically with this branch's changes
  stashed.
- **Not done:** a live browser pass of the pin badges and page layout.

## For Group A (not changed here)

- `cast_vote` re-runs `_extend_expiry` when the same user sends `confirm`
  again, so pressing Confirm repeatedly keeps pushing the tip's expiry
  back. The fix belongs in `cast_vote`: only extend when the vote is new
  or changes kind.
