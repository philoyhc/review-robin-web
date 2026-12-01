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
- **The CSV alone fills them** (author, 2026-12-01: no editing by hand), by column. A column whose header matches a field's label (any case, trimmed) fills that field. A cell is checked against its field's rules (`submissions`' checks, shared). A row with a bad cell is a bad row, listed back with its column, and changes nothing. A missing column leaves the field blank, which *Required* refuses row by row. Unknown columns are still ignored, and the upload says which.
- **An upload is *Upsert* or *Replace*** (author, 2026-12-01). A row matches an entry by its address and *Title*, so a person's several dossiers stay apart.
  - *Upsert*: a matched entry's fields take the row's values; an unmatched row adds an entry; nothing is removed.
  - *Replace*: as *Upsert*, and every live entry the file does not hold is removed, as by hand (ruling 83: its dossier retired).
  - Either is refused whole, nothing changed, when the file has a bad row; the confirm says how many entries each would add, change and remove.
- **The readers.**
  - Dossiers shows a column per field.
  - The dossier page shows each field under *Shown to evaluators* or *Not shown*, by its flag.
  - Extract's applications file carries them.
  - A rule may read a dossier field as it reads a Form answer.
- **A later Form's question names the field it draws on, and how** (author, 2026-12-01). The Form builder gains *From the dossier* on a question when the exercise has dossier fields: the field, and one of two ways.
  - *Pre-fill, editable*: the answer box starts with the field's value; what the applicant submits overwrites the field. A box filled for the applicant is theirs to change.
  - *Show only*: the field's value is displayed, not an input, and the question takes no answer.

  It offers only the fields of the question's type: same type and, for a list, the same options. The link is stored on the card (`form_card.prefill`, the field's key, and `form_card.prefill_mode`) and frozen with the version (AD4B). AD4G records and checks it; AD4F draws the form from it and writes back at submit.

**Rejected:**
- **Fields as a second Form on Create dossiers.** A form brings sections, page breaks, photo and help text that a CSV cell cannot carry, and a builder twice over.
- **Values in a row per field (`candidate_field_value`).** They are read and written whole with their entry and never queried across entries by value, as answers are not (AD4C's reason).
- **A row with a bad cell added without it.** An entry would then exist with a gap no one sees, and *Required* would mean nothing.
- **Editing a field by hand on Dossiers** (author, 2026-12-01): the CSV is the one source, so a change is a re-upload.

## Semantics

- **Keys.** `d<n>`, minted per exercise, never reused after a field retires; a rename keeps the key, so a rule or a pre-fill naming it follows.
- **Type change.** Allowed until the stage is published and while no entry holds a value for the field; otherwise the save names the field and refuses.
- **Matching columns.** By label, case and surrounding spaces ignored. Two fields may not share a label (a save refuses it). *Email*, *Name* and *Title* stay the entry's own and cannot be field labels.
- **An entry added through the search** has every field blank until an upload fills it (an *Upsert* row with its address and title).
- **An upload while the stage is published** still fills fields and adds entries; *Replace*'s removals follow the rules of removing by hand.
- **From the dossier.** One field per question, of the same type (a list: the same options, in any order). A field retired after a question names it leaves the link dangling: the Form's check names it, as a rule naming a removed gate is named (AD-62). A *Show only* question cannot be *Required*.
- **Write-back** (AD4F's to build): an editable question's submitted answer becomes the field's value on that dossier, audited; the application keeps its answer too.
- **Visibility.** *Shown to evaluators* follows the Form's flag: blind review hides the person, not the fields.

## Judgment calls — decided

- **Photo and Select people are not dossier field types** (2026-12-01): a CSV cell carries neither a picture nor a resolved person.
- **A bad row refuses the whole upload** (2026-12-01): with *Replace* removing what the file lacks, a file read in part would remove entries its bad rows meant to keep.

## Blast radius (measured)

Taken 2026-12-01 at `60e4ee6`.

| What | Count | Command |
|---|---|---|
| Non-test modules calling `candidates.` | 6 | `grep -rln "candidates\." applydesk --include=*.py \| grep -v tests` |
| Non-test callers of the CSV reader | 3 (`candidates`, `invitees`, `routes_operator`) | `grep -rln "read_csv\|import_csv" applydesk --include=*.py \| grep -v tests` |
| Non-test modules naming `FormCard` / `form_card` | 8 | `grep -rln "form_card\|FormCard" applydesk --include=*.py \| grep -v tests \| wc -l` |
| Test files naming a candidate | 27 | `grep -rln "candidate" applydesk/tests --include=*.py \| wc -l` |
| Spec lines naming *Create dossiers* | 33 (`applications.md`) | `grep -c -i "create dossiers" applydesk/spec/applications.md` |

## Status

Open. Plan merged (#4333); the cumulative read's base is `583d0ae`.
- Rung 2 (2026-12-01): `dossier_field` and `candidate.fields` (`ad4g1_dossier_fields.py`); `applydesk/dossier_fields.py` (`listing`, `save`, `fixed`, `check`) with keys `d<n>`, the shape checks, the published lock and the type-change refusal; `submissions.problem` shared for a value's check; `dossier_field.saved` audited with counts.
- Rung 3 (2026-12-01): the *Dossier fields* sub-card on Create dossiers, drawn from the saved fields (`dossier_fields.of`), its rows (`dfield_row`) and *+Field* inert, its own `data-df-*` hooks apart from a gate's response fields.
- Rung 4 (2026-12-01): the fields travel with Process's *Save* (`process_save.dossier_field_list`, `dossier_fields.save_for`), saved before the stages so a save that publishes Create dossiers keeps the fields it defines; none sent leaves them. The sub-card's rows, *+Field* and *Remove* are live, each row's line and its type's boxes redrawn as it is edited, and the page marked unsaved; all fixed, with the reason, once Create dossiers is published.
- Rung 4, Codex and the cold read (2026-12-01):
  - The fields follow their stage on the page (`locksOf`), so a revert to draft opens them. They are fixed only while Create dossiers is published both before and after a save: saved before the stages while unpublished, after them otherwise.
  - Stale and archived saves are refused first (`process_store.precheck`). More than 40 fields says so.
  - A String takes a maximum length alone.
  - A change that held values would break is refused (author, 2026-12-01; built in 5b, below).
- Rung 5 cut in two at build (2026-12-01): **5a** the CSV, **5b** the readers, each a reviewable size.
- Rung 5a (2026-12-01): `applydesk/dossier_upload.py` reads a Create dossiers file whole (`preview`), then saves it as *Upsert* or *Replace* (`apply`); a bad row refuses it (`BadRows`). The upload asks first, with each mode's counts (`data-cand-confirm`). `candidates.import_csv` retired; `read_csv` stays the invitees' own. Decided at build: a row without a title is *Dossier n*, `n` its place among that person's rows in the file, so the same file matches again; a column absent leaves a matched entry's value; a blank cell clears it; a List cell separates its options with commas; a field's column twice refuses the file.
  - Diverged from Decision: a *Required* field's column absent refuses the file once, not row by row.
  - From the cold read: a row names the person on record by address or sign-in name, so an alias matches their entries. The exercise is locked before the file is matched, and a cut title is stripped as stored.
  - From Codex on #4337: an address the directory resolves matches the person it names before any stored address, in the preview as in the upload. Two live entries of one title are both kept, so *Replace* removes each the file lacks.
  - Codex's second pass: an unmatched row adds its entry to the person the reader named, so the next upload matches it. The preview runs the upload itself as *Replace* in a savepoint and rolls it back, so its counts are the upload's own.
  - The file is read strictly: a quote left open is a bad row, not the rows after it read into one cell (Codex on #4337).
  - The preview's bad rows are the upload's own too, read with the directory's people (Codex on #4337).
- Rung 5b (2026-12-01): Dossiers draws a column per field after *Status*, sortable, each saying *Shown to evaluators* or *Not shown*; Extract's applications file adds a column per field, and a row per Create dossiers dossier always (author, 2026-12-01); a rule's ruling-30 condition offers the choose-one List fields (`sample_data.rule_lists`), names them, flags one gone, and reads each dossier's values (`dossier_fields.rule_values`). Its dossier page: see the author's ruling below.
  - Author, 2026-12-01: a Create dossiers dossier has its own dossier page, linked from its Dossier ID on Dossiers. It shows its entry, its gates and outcomes, and its fields under *Shown to evaluators* and *Not shown*.
  - Author, 2026-12-01: a field whose entries hold values refuses any change those values would break (narrowed options, a tighter bound or length), naming one, as well as a type change. Widening stays open, and so does *Required*: a blank is not a held value, since an entry added through the search starts blank.
  - A rule reads a one-pick list, kept from when the field was choose-any, as its value (Codex on #4338).
  - The Outline's live rule check, and the rule editor's choices, read the dossier fields as the page holds them (Codex on #4338).
  - Extract's page lists the file's own columns, the fields included (`extract.application_header`; Codex on #4338).
  - From the cold read: Process's *Save* checks a rule against the fields as the save leaves them, read in its own session (`rule_lists(fields=)`), and names a dossier field a rule reads that is gone. A save that reverts Create dossiers saves its fields after the stages, its rules read against the fields it keeps, then checked again once they are saved (`process_store.save(fields=)`, `recheck_rules`); a retired field's stored values are never read (Codex on #4338).
- Rung 6 (2026-12-01): `form_card.prefill` and `prefill_mode` (`ad4g2_form_card_prefill.py`), kept in `sample_data.FormCard` and so frozen with the version. The Form builder's *From the dossier* offers only a field of the question's type (`dossier_fields.fits`; a List: the same options, any order, and the same choose one or any) and, once one is picked, *Pre-fill, editable* or *Show only*. `dossier_fields.prefill_problems` refuses a mismatched, retired or required *Show only* link at the Form's *Save*, and names one at publish (`locks.publish_problems`). A page sending no link saves none, and a mode with no field is dropped.
  - A question's link still draws with every dossier field gone, "(removed)", for *Save* to name (Codex on #4339).
  - From the cold read: only a new type drops a link on the page; an edit to the card, or options typed part-way, keeps it for *Save* to name.

## PR ladder

1. **Plan** (this file), its README row and the series' AD4G row. Prose only.
2. **The store.** `dossier_field` and `candidate.fields` (model and migration, round-tripped on Postgres); a service holding the fields' checks and keys; audit events registered. Must not touch: any page.
3. **The sub-card, scaffold.** *Dossier fields* on the Create dossiers item: its rows, *+Field*, the type's boxes, inert. Must not touch: saving.
4. **The sub-card, wired.** Saved with Process under its revision; fixed once the stage is published; the label and type checks. Must not touch: the CSV.
5. **The CSV and the readers.** Columns fill fields; the upload's *Upsert* and *Replace*, matched by address and title, with its counts in the confirm; a bad row refuses the file; Dossiers' columns, the dossier page, Extract, and rules reading a field. Must not touch: the Form.
6. **From the dossier.** The Form builder's field and way (*Pre-fill, editable* / *Show only*), `form_card.prefill` and `prefill_mode`, frozen with the version, checked on save and at publish. **Last build rung:** `diff-reviewer` on the cumulative diff from rung 2's base.
7. **Close** after the author's browser check: `spec-writer` on the specs below, Status compacted, the plan archived.

## Definition of done

- An operator defines String, Integer, Decimal and List fields on Create dossiers, saved with Process and fixed once its stage is published (tests).
- A CSV fills the fields by column; a row with a bad cell is listed back and adds nothing (tests).
- Dossiers, the dossier page and Extract show the fields; a rule reads one (tests).
- A CSV upload as *Upsert* or *Replace* matches entries by address and title, adds, changes and (*Replace*) removes as the confirm said; a bad row refuses the file (tests).
- A Form question names a dossier field of its type, *Pre-fill, editable* or *Show only*, frozen with the version; a mismatched or retired one is named (tests).
- `alembic upgrade head` and `downgrade base` pass on Postgres (`ci-postgres`).
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD4G` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- Answered (author, 2026-12-01): fields are filled by CSV only, as *Upsert* or *Replace*; none by hand.
- Answered (author, 2026-12-01): a field that fills an edit box is overwritable, so the submitted answer writes back; one not meant to be overwritten is *Show only*, displayed and not editable.

## Out of scope

- Drawing the form from the link, writing back at submit, and the applicant picking which dossier: AD4F.
- The evaluators' own dossier view showing the fields marked *Shown to evaluators*: AD4F (author, 2026-12-01).
- Editing a field by hand (author, 2026-12-01: CSV only).
- Photo and Select people fields on a dossier (judgment call above).

## Doc impact

- `applydesk/spec/applications.md` — "The Process page": the *Dossier fields* sub-card; the Create dossiers CSV's field columns; "The Dossiers page" and the dossier page showing the fields; the CSV's *Upsert* and *Replace*; the Form builder's *From the dossier*.
- `applydesk/spec/architecture.md` — `dossier_field`, `candidate.fields`, `form_card.prefill` and `prefill_mode`; the new audit events; the module map's `dossier_fields` and `dossier_upload` rows, and `candidates.import_csv` retired; `sample_data.rule_lists`.
- `applydesk/guide/ad4_series.md` — the AD4G row's plan pointer, then its archive pointer (at close).
- `applydesk/README.md` — a row for this plan while open.
