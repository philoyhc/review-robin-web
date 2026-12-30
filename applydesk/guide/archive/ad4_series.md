# Apply Desk — the AD4 series: the applicant's side

**Opened:** 2026-11-28 · **Closed:** 2026-12-30 · **Roadmap:** AD4, *Applicant forms and portal* (`applydesk/guide/todo_master.md`, "MVP roadmap") · **Gates:** G1 and G4 (`applydesk/docs/archive/applydesk_functional_spec_v0.6b_agent_handoff.md` §15.2)

AD4 is a series of segments, as AD2 is (author, 2026-11-28), taken before AD2H. When it opened, an operator could build, save and lock a form, but no one could fill one in, and the `/me` pages were read-only views of sample data. Each segment below makes one part real, and each closes on its own.

## Rulings for the series (author, 2026-11-28)

Folded into `applydesk/spec/applications.md` and `applydesk/spec/architecture.md` on 2026-12-23 (AD2R), and what AD4F built on 2026-12-30. The specs are the live text; these are the record.

- **A submission writes its dossier at submit.** If a *Create dossiers* step has already made the applicant's dossier, the submission writes to it. Otherwise the submission creates the dossier and writes to it. This replaces ruling 81's "at submit or at the form's close, the operator's choice": there is no such setting.
- **A withdrawn submission frees a place** (G4): it does not count toward the Form's *Max dossiers per person*. While the form is open, the applicant may submit again.
- **Each application is a new record.** A second application starts fresh, with its own answers and dossier; earlier ones stay as they were. A withdrawn application is never reopened.
- **G1 is settled by what is built:** Apply Desk's own form engine (`applydesk/form_store.py`, the Form page's renderer), not a shared package with Review Robin. The series records any deviation from Review Robin's field rules where it occurs.

## Rulings for the series (author, 2026-11-29)

- **Order: the Form's submit first, then Create dossiers.** AD4B to AD4D come first. AD4G and AD4F follow.
- **Create dossiers may carry dossier fields beyond the Form.** It comes first, so the fields it fills are the dossier's own, and its CSV fills them as a Form's answers would be filled. Each field takes one of the Form's field types.
- **A pre-filled answer stays editable** by the applicant when a later Form shows it. *Amended (author, 2026-12-01): a question either pre-fills an editable box, whose submitted answer overwrites the dossier field, or shows the field only, not editable (AD4G).*
- **A person with several dossiers picks** which one a submission writes to.

## What every AD4 segment holds to

- AD2's rules (`applydesk/guide/ad2_series.md`, "What every AD2 segment holds to"): the database, localhost, the layering, people by tenant and object ID, every change audited, revision guards, and nothing hard-deleted.
- **The applicant is the signed-in person** (`people.resolve`). No page reads `sample_data.MINE` once AD4A closes.
- **What an applicant may do is checked on the server**, never only on the page: who may apply, the form's window, the per-person maximum, and withdrawal's limit (ruling 49).

## The segments, in order

| Segment | Lands | Plan |
|---|---|---|
| **AD4A — The User Lobby is the signed-in person's** | `/me` reads the signed-in person: their own applications from the store, and the exercises open to them by the Form's *Who may apply* (anyone signed in, the invite list, or the dossiers made for them). No page reads the sample `MINE`. **Closed 2026-11-28** | `applydesk/guide/archive/segment_AD4A_user_lobby.md` |
| **AD4B — The form as published** | Publishing the form's stage freezes a version of its questions. An application answers a version, and later edits never change what was asked | `applydesk/guide/archive/segment_AD4B_form_as_published.md` (closed 2026-11-29) |
| **AD4C — Drafts and submit** | The application page becomes a form: *Save draft*, and *Submit* within the window. Answers are stored and checked against the version's rules on the server (required, bounds, list options, Select people from the directory). Opens `/me` to every signed-in person | `applydesk/guide/archive/segment_AD4C_drafts_and_submit.md` (closed 2026-11-29) |
| **AD4D — Dossiers from submissions, and withdrawing** | At submit, the dossier is written to or created, as the series ruling says. *Withdraw*, and the operator's *Return to draft* (author, 2026-11-30), until a gate holding the dossier completes (ruling 49). *Max dossiers per person* is enforced at submit, race-safe, with withdrawn applications freeing a place | `applydesk/guide/archive/segment_AD4D_dossiers_and_withdrawing.md` (closed 2026-12-30) |
| **AD4G — Dossier fields at creation** | *Create dossiers* defines the dossier's own fields, each of a Form field type, and its CSV fills them by column (ruling of 2026-11-29). How a later Form's question takes its pre-fill from a dossier field is settled in that plan | `applydesk/guide/archive/segment_AD4G_dossier_fields.md` (closed 2026-12-01) |
| **AD4E — The photo answer** | The photo field (ruling 12; `applydesk/docs/photo_field_design.md`): taken, cropped to its ratio, and kept as the stated JPEG; a *Document* kept large enough to read an A4 page (author, 2026-12-08) | Closed 2026-12-15: `applydesk/guide/archive/segment_AD4E_photo_answer.md` |
| **AD4F — A later Form over existing dossiers** | Ruling 83's entry rule: a Form that follows *Create dossiers* admits the dossiers' people and writes to their dossiers. The applicant picks which of their dossiers a submission writes to, and the dossier's fields show pre-filled and editable (rulings of 2026-11-29) | `applydesk/guide/archive/segment_AD4F_later_form.md` (closed 2026-12-30) |
| **AD4H — The User Lobby, revamped** | A fuller revamp of `/me` after Review Robin's own participant lobby: the applicant's exercises and applications laid out as Review Robin lays out a participant's sessions (author, 2026-11-29: noted now; taken before AD4D, same day) | `applydesk/guide/archive/segment_AD4H_user_lobby_revamp.md` (closed 2026-11-29) |

**Order:** AD4A, then AD4B before AD4C (an answer needs a version to answer), then AD4D. Then AD4G before AD4F, since a later Form pre-fills from the dossier's fields. AD4E fits anywhere after AD4C. AD4H comes before AD4D (author, 2026-11-29).

## Outside the series

- What evaluators see of a dossier, and the evaluator's `/me` card: AD2V and AD5.
- Sending the applicant's emails (receipt, reminder): AD7.
- Conditional questions: deferred (`applydesk/guide/todo_master.md`, "Open decisions").
