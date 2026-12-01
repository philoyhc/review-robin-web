# Segment AD4G — Dossier fields at creation

**Opened:** 2026-12-01 · **Theme:** *Create dossiers* defines the dossier's own fields, each of a Form field type, its CSV fills them by column, and a later Form's question can name the field it pre-fills from · **Related:** `applydesk/guide/ad4_series.md`, `applydesk/candidates.py`, `applydesk/form_store.py`, `applydesk/spec/applications.md` ("The Process page", "The Dossiers page")

## Opportunity

- **A dossier made by *Create dossiers* holds only a person and a title.** `Candidate` stores who, how they came (`via`), a title and when. Anything else the operator knows about each dossier — a department, a nomination's category, a score from an earlier round — has nowhere to go, so a gate's evaluators and a rule cannot see it.
- **The CSV already has columns, and drops the rest.** `candidates.read_csv` reads *Email*, *Name* and *Title* and ignores every other column.
- **AD4F needs something to pre-fill from.** A later Form over these dossiers shows "the dossier's fields pre-filled and editable" (ruling of 2026-11-29). The series sets AD4G before AD4F for this reason, and leaves "how a question takes its pre-fill" to this plan.

## Decision

- **The dossier's fields are defined on the *Create dossiers* item**, in a *Dossier fields* sub-card, as the gate's *Response fields* are. Each field has a label, a type, the type's bounds or options, *Required* and *Shown to evaluators*. The types are the Form's that a CSV cell can carry: *String*, *Integer*, *Decimal* and *List* (choose one or any).
- **Stored as rows, keyed for life.** A new `dossier_field` table, one row per field per exercise, keyed `d<n>` by the server and never reused, as `form_card`'s `q<n>`. Removing one sets `retired_at` (ruling 74). The values sit on the entry, `candidate.fields`, a JSON map from key to value, as `application.answers` holds answers.
- **Saved with Process**, under its revision and the exercise's lock, as the item's other settings are (`process_save`). Fields are fixed once the *Create dossiers* stage is published, as the Form's questions are once its stage is (AD4B): its dossiers then carry them.
- **The CSV fills them by column.** A column whose header matches a field's label (any case, trimmed) fills that field. A cell is checked against its field's rules (`submissions`' checks, shared). A row with a bad cell is a bad row, listed back with its column, and adds no entry. A missing column leaves the field blank, which *Required* refuses row by row. Unknown columns are still ignored, and the upload says which.
- **The readers.**
  - Dossiers shows a column per field.
  - The dossier page shows each field under *Shown to evaluators* or *Not shown*, by its flag.
  - Extract's applications file carries them.
  - A rule may read a dossier field as it reads a Form answer.
- **A later Form's question pre-fills from a field it names.** The Form builder gains *Pre-fill from* on a question when the exercise has dossier fields. It offers only the fields of the question's type: same type and, for a list, the same options. The link is stored on the card (`form_card.prefill`, the field's key) and frozen with the version (AD4B). AD4G records and checks the link; AD4F reads it, showing the value pre-filled and editable (series ruling).

**Rejected:**
- **Fields as a second Form on Create dossiers.** A form brings sections, page breaks, photo and help text that a CSV cell cannot carry, and a builder twice over.
- **Values in a row per field (`candidate_field_value`).** They are read and written whole with their entry and never queried across entries by value, as answers are not (AD4C's reason).
- **A row with a bad cell added without it.** An entry would then exist with a gap no one sees, and *Required* would mean nothing.

## Semantics

- **Keys.** `d<n>`, minted per exercise, never reused after a field retires; a rename keeps the key, so a rule or a pre-fill naming it follows.
- **Type change.** Allowed until the stage is published and while no entry holds a value for the field; otherwise the save names the field and refuses.
- **Matching columns.** By label, case and surrounding spaces ignored. Two fields may not share a label (a save refuses it). *Email*, *Name* and *Title* stay the entry's own and cannot be field labels.
- **An entry added through the search** has every field blank. Filling one by hand is the open question below.
- **Pre-fill.** One field per question, of the same type (a list: the same options, in any order). A field retired after a question names it leaves the link dangling: the Form's check names it, as a rule naming a removed gate is named (AD-62).
- **Visibility.** *Shown to evaluators* follows the Form's flag: blind review hides the person, not the fields.

## Judgment calls — decided

- **Photo and Select people are not dossier field types** (2026-12-01): a CSV cell carries neither a picture nor a resolved person.
- **A bad cell rejects its row** (2026-12-01): see Rejected.

## Blast radius (measured)

Taken 2026-12-01 at `60e4ee6`.

| What | Count | Command |
|---|---|---|
| Non-test modules calling `candidates.` | 6 | `grep -rln "candidates\." applydesk --include=*.py \| grep -v tests` |
| Non-test callers of the CSV reader | 3 (`candidates`, `invitees`, `routes_operator`) | `grep -rln "read_csv\|import_csv" applydesk --include=*.py \| grep -v tests` |
| Non-test modules naming `FormCard` / `form_card` | 8 | `grep -rln "form_card\|FormCard" applydesk --include=*.py \| grep -v tests \| wc -l` |
| Test files naming a candidate | 27 | `grep -rln "candidate" applydesk/tests --include=*.py \| wc -l` |
| Spec lines naming *Create dossiers* | 33 (`applications.md`) | `grep -c -i "create dossiers" applydesk/spec/applications.md` |

## PR ladder

1. **Plan** (this file), its README row and the series' AD4G row. Prose only.
2. **The store.** `dossier_field` and `candidate.fields` (model and migration, round-tripped on Postgres); a service holding the fields' checks and keys; audit events registered. Must not touch: any page.
3. **The sub-card, scaffold.** *Dossier fields* on the Create dossiers item: its rows, *+Field*, the type's boxes, inert. Must not touch: saving.
4. **The sub-card, wired.** Saved with Process under its revision; fixed once the stage is published; the label and type checks. Must not touch: the CSV.
5. **The CSV and the readers.** Columns fill fields, bad cells listed back; Dossiers' columns, the dossier page, Extract, and rules reading a field. Must not touch: the Form.
6. **Pre-fill from.** The Form builder's selector, `form_card.prefill`, frozen with the version, checked on save and at publish. **Last build rung:** `diff-reviewer` on the cumulative diff from rung 2's base.
7. **Close** after the author's browser check: `spec-writer` on the specs below, Status compacted, the plan archived.

## Definition of done

- An operator defines String, Integer, Decimal and List fields on Create dossiers, saved with Process and fixed once its stage is published (tests).
- A CSV fills the fields by column; a row with a bad cell is listed back and adds nothing (tests).
- Dossiers, the dossier page and Extract show the fields; a rule reads one (tests).
- A Form question names a dossier field of its type to pre-fill from, frozen with the version; a mismatched or retired one is named (tests).
- `alembic upgrade head` and `downgrade base` pass on Postgres (`ci-postgres`).
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD4G` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- **Filling a field by hand.** A person added through the search has blank fields, and a CSV row cannot be corrected in place. Proposed: a field's value is editable per entry on Dossiers, by the operator, until the stage's dossiers are sent to a gate; or leave it to a re-upload (a new entry). The author decides.
- **Does a submitted answer write back to the dossier field it was pre-filled from?** Proposed: no — the answer is the application's, the field keeps what Create dossiers gave, and the dossier page shows both under their own headings. This is AD4F's to build, but the shape is set here.

## Out of scope

- Showing and submitting pre-filled answers, and the applicant picking which dossier: AD4F.
- Photo and Select people fields on a dossier (judgment call above).

## Doc impact

- `applydesk/spec/applications.md` — "The Process page": the *Dossier fields* sub-card; the Create dossiers CSV's field columns; "The Dossiers page" and the dossier page showing the fields; the Form builder's *Pre-fill from*.
- `applydesk/spec/architecture.md` — `dossier_field`, `candidate.fields`, `form_card.prefill`; the new audit events.
- `applydesk/guide/ad4_series.md` — the AD4G row's plan pointer, then its archive pointer (at close).
- `applydesk/README.md` — a row for this plan while open.
