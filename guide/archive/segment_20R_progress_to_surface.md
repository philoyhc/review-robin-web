# Segment 20R — From the Invitations table to a reviewer's surface

**Opened:** 2026-12-02 · **Theme:** one click from a reviewer's progress to their surface · **Related:** `spec/operations_pages.md`, `spec/operator_button_audit.md`, `spec/ui_elements.md`

## Opportunity

Operators use **Open reviewer surface** to see how a reviewer is getting on (author, 2026-12-02). Today that link lives only on the per-reviewer drill-in's Review Progress card (`session_invitations_reviewer_detail.html`; `spec/operator_button_audit.md` row 87b). So checking one reviewer takes:
1. a click on the name;
2. a page load;
3. a click on the button.

Checking ten takes thirty steps. The table already shows what the operator is checking, in each row's **Progress** pill (`not started` / `in progress` / `submitted`, with done and total). It just doesn't lead anywhere.

## Decision

**The Progress pill becomes the link.** Where a row's Progress has a total, its pill is an `<a>` to the same address the drill-in's button uses, opened in a new tab:
- **Address:** `/operator/sessions/{id}/preview-surface/1?reviewer_email=…`.
- **New tab:** `target="_blank" rel="noopener"`.

It reads as a control by the rules that already exist for one:
- **The edge:** it wears the chip edge, a 2px accent drawn as the border plus a 1px inset shadow. A pill that offers a click carries it (`spec/ui_elements.md` §9 "Label or control"), as the `/me` dashboard's role pills do (`a.pill.pill-role-*`).
- **The fill stays the state's**, so amber still says not started.
- **The underline** shows on hover only.
- **A small ↗ after the count** says it opens elsewhere.
- **The accessible name** is *Open {name}'s reviewer surface (new tab)*.

**Rejected:**
- **An ↗ icon button in the action column.** That cell already holds Send and Remind, and no `.btn` role (`spec/ui_elements.md` §6) fits an icon-only link.
- **The name opening the surface.** The name is the way into the drill-in, which operators also use (email previews, the invite link).
- **A *Surface* column.** That is a full column of width, on an already wide table, for one link per row.

## Semantics

- **A row with no assignments** keeps its `—` pill, as plain text. The drill-in shows its button under the same rule (`row.review_progress_total > 0`), so the two agree on which reviewers have a surface to see.
- **Sorting** is unchanged: `data-sort-value` stays on the `<td>`, and the anchor only wraps the pill.
- **A linked session** (segment 23F) keeps the link, as the drill-in does. Only sending is locked there.
- **What the surface shows** is unchanged: the inert operator preview, with the reviewer's saved responses (`spec/operator_ui_concept.md`).
- **The drill-in's button stays.** It is reached from the name, and the Guide teaches it.

## Judgment calls — decided

- **The arrow is ↗, part of the link's text** and not a CSS `::after`. It is copied with the label and survives a screencap, and the accessible name says *new tab* anyway.
- **One modifier class** (`.pill-link`) wears the edge, rather than listing the three state classes beside the role selectors. A later linked pill reuses it.
- **The arrow is held to the count by a no-break space** (2026-12-02, the author's browser check). A narrow Progress cell left the ↗ alone on a line; it now wraps with `(0/4)`.

## Blast radius (measured)

Taken 2026-12-02 at `54aabe06b`.

| What | Count | Command |
|---|---|---|
| Templates linking the preview surface | 2 | `grep -rln "preview-surface" app/web/templates` |
| Live specs naming *Open reviewer surface* | 4 | `grep -rln "Open reviewer surface" spec docs \| grep -v archive` |
| Guide mentions | 2 | `grep -n "Open reviewer surface" app/web/templates/guide.html` |
| Tests on the Invitations pages | 4 files | `grep -rln "invitations/reviewers/" tests` |

## Status

Closed 2026-12-02. Plan #4349; build #4350 (rung 2, the only build rung); the author's layout fix #4351; close.

- **As planned:**
  - the Progress pill with a total links to the reviewer's preview surface in a new tab;
  - `.pill-link` gives it the chip edge;
  - a zero total stays the plain `—`;
  - the drill-in's button is unchanged.
- **Two corrections to the Decision, kept as written above:**
  - *not started* is blue (`pill-info`), not amber; *in progress* is amber.
  - The accessible name built is the visible text, then *: open {name}'s reviewer surface (new tab)*. It keeps the label in the name (WCAG 2.5.3), where the Decision's shorter form would drop it.
- **Beyond the plan's tests:**
  - `test_chip_edge.py` pins the `.pill-link` rule;
  - `test_reserved_shade.py` allows it the reserved shade;
  - `tools/theme_customizer.html` was regenerated.
- **#4351** joined the ↗ to the count with `&nbsp;` after the author saw it wrap alone.
- **Reads: one.** `diff-reviewer` read rung 2's cumulative diff (base `54aabe06b`). It found:
  - one test gap, the edge rule untested, fixed in #4350;
  - the two plan corrections above;
  - the Guide's Invitations screencaps, which still show the plain pill (left to the author).

  Codex: clean on all three PRs.
- **`spec-writer` at the close** found four older lines naming the drill-in as the preview's only door, in `operations_pages.md`, `operator_button_audit.md`, `operator_ui_concept.md` and `reviewer-surface.md`. All are corrected; the last two are added to Doc impact.

## PR ladder

1. **Plan** (this file), its README row and its `guide/todo_master.md` entry. Prose only.
2. **The build** (the only build rung, so it takes the `diff-reviewer` read).
   - **Lands:**
     - the Progress cell's link in `app/web/templates/operator/session_invitations.html`;
     - `.pill-link` in `base.html`;
     - tests in `tests/integration/test_invitations.py`: the link where there is a total, none at a zero total, and its address, target and accessible name.
   - **Must not touch:** the drill-in, the preview route, or the table's other columns.
3. **Close:**
   - `spec-writer` over the Doc impact files, and the Guide's two lines;
   - `close_check`;
   - the plan archived.

## Definition of done

- On `/operator/sessions/{id}/invitations`, a row whose Progress has a total renders its pill as an `<a>` to that reviewer's preview surface, with `target="_blank"` and `rel="noopener"`. A zero total renders the plain `—` pill. Both are asserted in `tests/integration/test_invitations.py`.
- `tests/integration/test_url_crawl.py` and `tests/unit/test_contrast_audit.py` pass unchanged.
- `## Doc impact` section present and current
- `python3 tools/close_check.py 20R` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- None.

## Out of scope

- **The drill-in's button and its card** are unchanged.
- **Other tables** (Validate, Assignments) gain no surface links. Operators check progress on Invitations.

## Doc impact

- `spec/operations_pages.md` — the Invitations table's Progress column (row 7) links to the reviewer's surface in a new tab; `—` stays plain.
- `spec/operator_button_audit.md` — a row beside 87b for the Progress pill's link, and its role (a linked pill, not a `.btn`).
- `spec/ui_elements.md` — §9 "Label or control" lists `.pill-link` among the pills that wear the chip edge.
- `app/web/templates/guide.html` — its two *Open reviewer surface* lines also name the Progress pill.
- `spec/operator_ui_concept.md` — the preview-surface route is reached from the Progress pill as well as the drill-in (found at the close).
- `spec/reviewer-surface.md` — the operator preview's doors are the Progress pill and the drill-in (found at the close).
