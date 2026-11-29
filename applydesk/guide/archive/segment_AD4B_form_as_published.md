# Segment AD4B — The form as published

**Opened:** 2026-11-29 · **Theme:** publishing the Form's stage freezes a version of its questions, and an application answers that version · **Related:** `applydesk/guide/ad4_series.md`, rulings 35 and 74 (`applydesk/guide/todo_master.md`), `applydesk/spec/applications.md` ("The Form page", "The lobbies and the applicant's application")

## Opportunity

- **Nothing records what an applicant was asked.** The form is one set of live rows (`form_card`), and `form_store.save` replaces them. Publishing a stage refuses edits (`form_store.save`'s `published` check). A revert to draft (ruling 35), though, lets the Form be edited and published again. Any answer stored before that would then point at questions that have changed or retired.
- **`Application.form_revision`** records the exercise's form revision at submit. No stored form exists per revision, so the number cannot be read back into questions.
- **AD4C needs a fixed target.** Its server-side checks (required, bounds, list options, Select people) must check an answer against the questions the applicant saw, not the live form.

## Decision

- **A `form_version` table**: one row per frozen form.
  - Its columns are the exercise, a number (1, 2, …), the `form_revision` it froze, the time, the actor, and the cards as JSON: the same fields `FormCard` holds, in order, keys included.
  - It is written once and never changed or deleted (ruling 74).
- **Publishing the Form's stage freezes it.** The process save that moves the stage holding the Form to *Published* calls `form_store.freeze`, in the same transaction.
  - If the latest version already froze this `form_revision`, that version is kept and no new one is written.
  - Otherwise the next version is written and audited as `form.version_frozen`.
- **An application answers a version.** A new nullable `application.form_version_id` names the version.
  - AD4C sets it when a draft starts.
  - In AD4B, only the seed's applications carry one.
  - The applicant's application page shows that version's questions when the application names one.
- **`form_store.current_version(exercise)`** returns the latest version. It is what AD4C's *Save draft* and *Submit* will answer.

**Rejected:**
- **A copy of `form_card` rows per version (a `form_version_card` table).** A version is always read whole and never queried by question, and it never changes. JSON holds it in one row, as `gate.rule` already holds its rule, and needs no second set of column widths kept in step.
- **Freezing when the form opens rather than at publish.** The series ruling ties the version to publishing. The Form is already locked from publish on, so the two never differ in what they freeze.
- **Retiring `Application.form_revision` now.** Existing rows and the seed carry it. It goes, if ever, when AD4C has written versions everywhere.

## Semantics

- **No stored form** (`form_revision` 0: a sample exercise's form is the sample's). Publishing freezes nothing. The pages keep the sample's, as now.
- **Revert to draft, edit, publish again.** The edit raised `form_revision`, so publishing writes version n+1. Applications on version n keep it.
- **Revert to draft and publish again with no edit.** The same `form_revision`, so no new version.
- **A stage published without a Form item** (a gates-only stage). Nothing is frozen.
- **The cards' JSON** is what `form_store.load` builds for the page, field by field, so a reader needs no live row. Retired cards are not in it.
- **Concurrent publishes** are already serialized by the exercise lock the process save route takes (`panels_store.lock`). The version number is the next one under that lock, unique per exercise (`uq_form_version_number`).

## Judgment calls — decided

- **The version holds what the applicant sees**, section and page-break cards included, not fields only: AD4C renders from it (2026-11-29).
- **`form.version_frozen` is audited**, with the version number and counts of cards and fields. Reusing a version writes no event (2026-11-29).

## Blast radius (measured)

Taken 2026-11-29 at `d26e728`.

| What | Count | Command |
|---|---|---|
| Non-test lines reading the stored form | 2 | `grep -rn "form_store.load\|form_store.stored" applydesk --include=*.py --include=*.html \| grep -v /tests/ \| wc -l` |
| Non-test lines naming `form_revision` (migrations aside) | 13 | `grep -rn "form_revision" applydesk --include=*.py \| grep -v /tests/ \| grep -v alembic \| wc -l` |
| Non-test lines naming the `"published"` status | 13 | `grep -rn '"published"' applydesk --include=*.py \| grep -v /tests/ \| wc -l` |
| Test files on the form store or its revision | 12 | `grep -rln "form_store\|form_revision" applydesk/tests \| wc -l` |
| Specs naming the form revision or a version | 2 | `grep -rln "form_revision\|freez\|version" applydesk/spec` |

## Status

Closed 2026-11-29 (#4293 plan, #4294, #4295); the author's browser check passed, together with AD4C's.

- **The ladder held.** Rung 2: the version and its service. Rung 3: the process save freezes, and the applicant's page reads the version.
- **As built:**
  - The audit event is `exercise.form_frozen` (beside `exercise.form_saved`), not the plan's `form.version_frozen`. It names the row it wrote (`refs.form_version_id`).
  - A version holds the form's title and description with its cards.
  - Any Process save that leaves the Form's stage *Published* freezes, so an exercise published before AD4B gets version 1 at its next save. The form is locked from publish on, so the content never differs.
  - `freeze` raises `Refused` rather than asserting when a saved form cannot be read.
- **Reads.** One cumulative `diff-reviewer` read at rung 3 (base `7bf4050c0`) found no defects and 5 small points, all acted on: two Semantics tests through the process save, the event's refs, the assert, and the migration's wording. Codex on #4295 found that the sample answers still read the live form. The answer helpers now take the version's cards.
- **Spec pass:** `applications.md` and `architecture.md` written for what shipped; its flags (the version's title and description, the event name) are recorded above.



1. **Plan** (this file), its README row, the series' AD4B row, and the series' rulings of 2026-11-29. Prose only.
2. **The version.**
   - The `form_version` model and migration, and `application.form_version_id`.
   - `form_store.freeze` and `current_version`, with `form.version_frozen` registered in `EVENT_SCHEMAS`.
   - Tests over freeze, reuse and revert.
   - Must not touch: the process save or any page.
3. **Publishing freezes; the page reads it.**
   - The process save calls `freeze` when the Form's stage becomes *Published*.
   - The seed's and the local seed's applications name their version.
   - The applicant's application page shows the version's questions.
   - **Last build rung:** `diff-reviewer` on the cumulative diff from rung 2's base.
4. **Close:** `spec-writer` on the specs below, Status compacted, and the plan archived.

## Definition of done

- Publishing a stage that holds a stored Form writes version 1. Publishing again with no edit writes nothing. Revert, edit and publish writes version 2, and an application on version 1 still shows version 1's questions (tests).
- The migration upgrades and downgrades on SQLite and on Postgres (`ci-postgres`).
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD4B` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- None were open.

## Out of scope

- *Save draft*, *Submit* and checking answers (AD4C). Dossiers from submissions and the per-person maximum (AD4D).
- Showing the operator which version an application answered, or a diff between versions. Revisit if a revert after submissions proves common.

## Doc impact

- `applydesk/spec/applications.md` — publishing the Form's stage freezes a version; the applicant's page shows the version an application answered.
- `applydesk/spec/architecture.md` — `form_version` and `application.form_version_id`; `form_store.freeze` and `current_version`; the `form.version_frozen` audit event.
- `applydesk/guide/ad4_series.md` — the AD4B row (at plan and close).
- `applydesk/README.md` — the plan's row.
