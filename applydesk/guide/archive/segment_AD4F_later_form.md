# Segment AD4F — A later Form over existing dossiers

**Opened:** 2026-12-08 · **Theme:** a Form that follows *Create dossiers* writes to the dossiers made, the applicant picks which, and the dossier's fields are drawn into the form and written back · **Related:** `applydesk/guide/ad4_series.md`, `applydesk/guide/archive/segment_AD4G_dossier_fields.md`, `applydesk/guide/archive/segment_AD4D_dossiers_and_withdrawing.md`, `applydesk/spec/applications.md`

## Opportunity

- **A later Form's submission reaches no dossier.** `dossiers.for_application` mints only where the Form is first (`form_first`). After *Create dossiers*, a submission links to nothing, so its answers reach no gate, Dossiers row or Extract line (AD4D, Semantics).
- **A person with several dossiers cannot say which one they are applying for.** Create dossiers may give a person up to *Dossiers per person* entries (ruling 83), each with its own title, and the series rules that the person picks (2026-11-29).
- **The Form's *From the dossier* links are stored and checked but not drawn.** AD4G records `form_card.prefill` and `prefill_mode` and freezes them with the version; the applicant's form ignores them, and no answer is written back (`applydesk/spec/applications.md`, "writing back at submit are not built (AD4F)").
- **Evaluators cannot open a Create dossiers dossier.** Its `/me` page answers 404 (AD4G), and its fields marked *Shown to evaluators* show nowhere outside the operator's page. AD4G gave this to AD4F (author, 2026-12-01).

## Decision

- **The application names its dossier at *Start*.** A new nullable `application.dossier_id` records the Create dossiers dossier the application is for. It is set at start and never changed. A first Form's applications keep AD4D's model: the dossier is minted at submit and points at its application (`dossier.application_id`).
- **The person picks at *Start*.** The exercise page lists the person's dossiers that are free, by title (*Dossier n* where untitled), each with its own *Start*. With exactly one free, *Start* goes straight to it, as today. A dossier is free when no application for it is a draft or submitted.
- **One live application per dossier.** *Start* is refused for a dossier with a draft or submitted application, with its own `start_refusal` key. A withdrawn application frees its dossier, and the person may apply for it again while the form is open (series ruling: a withdrawn one frees a place). The per-person maximum is the number of dossiers, so the Form's own maximum is not applied (ruling 83, as amended 2026-11-27: the Form follows its dossiers per person).
- **The form is drawn from the dossier at *Start*.** For each question linked *Pre-fill, editable*, the draft's answer starts as the field's value; for each *Show only* question, the page shows the field's current value, read when the page is drawn.
- **Write-back at submit.** In the submit's transaction, each *Pre-fill, editable* answer overwrites its field on the entry (`candidate.fields`), checked by the field's rules. It is audited once per submit with the keys changed. A blank answer clears the field. The application keeps its answer too.
- **The readers follow the link.** Dossiers shows one row per Create dossiers dossier, with its application's state and *Submitted* date once it has one; Extract carries the application's answers on that dossier's row; rules, pairs and gates read it as the dossier they already hold.
- **Evaluators open the dossier.** The `/me` dossier page serves a Create dossiers dossier to whoever its placeholder gate admits today (`participant.may_see`): the entry's title, the fields marked *Shown to evaluators*, and the *Shown to evaluators* answers of its submitted application.

**Rejected:**
- **Linking at submit, through `dossier.application_id`.** The dossier would hold only the latest application, so a withdrawn one would lose its dossier on Dossiers and in Extract. The draft also needs its dossier before submit, to draw the pre-fill.
- **Reading a *Pre-fill* field live on every page load.** An answer box would change under the applicant whenever a CSV is uploaded. Copying it once at *Start* keeps the draft the applicant's own; *Show only* is read live because it takes no answer.
- **Writing back at save.** A draft is not yet the applicant's answer, and a draft abandoned would have changed the dossier.

## Semantics

- **Which dossiers are offered.** The person's live entries whose dossier is minted (its stage published) and not retired, in the order added. An entry whose dossier is not yet minted is not offered. With none free, the exercise page says the person's dossiers all have an application.
- **Eligibility stays as built:** a person holding a live entry may apply (`eligibility.may_apply`). The Form's own entry rule over the roster (ruling 83) is the default, every live dossier (author, 2026-12-08).
- **An entry removed after *Start*.** Its dossier retires (AD4G). A draft for it is refused at submit with its own reason; a submitted application is kept and reads *Dossier removed* on the applicant's page.
- **Return to draft** (AD4D) keeps the link: the draft still names its dossier, and submitting again writes back again.
- **Write-back checks.** An answer that passes the question's rules but fails the field's (narrower options after a re-upload) refuses the submit, naming the question; the draft keeps the answers.
- **A CSV re-upload after submit** may overwrite a written-back field (AD4G's upload rules stand). The application's own answer is unchanged.
- **A Form first** is unchanged: no `dossier_id`, the dossier minted at submit (AD4D).

## Judgment calls — decided

- **The link is fixed at *Start*** (2026-12-08): changing dossier mid-draft would leave pre-filled answers belonging to another dossier. No *Discard draft* is built (author, 2026-12-08).
- **One audit event per submit for write-back** (2026-12-08), not one per field: the submit is the act.
- **An application started before AD4F keeps no dossier** (2026-12-30): several may fit, so the migration guesses none. It is held to the Form's own maximum as before, and leaves the person's dossiers free.
- **A return to draft is refused for another open draft only where the returned one names no dossier** (2026-12-30): one draft at a time is each dossier's.
- **The seed's Form after Create dossiers is a scenario of its own**, *Peer Mentor Reports 2027* (2026-12-30), landed in rung 3 so the browser checks have something to run on; *Peer Mentor Nominations 2027* stays without a Form.
- **Rung 2 touched the exercise page after all** (2026-12-30): its card read *Applications have closed* for the two new refusals, so it gained their words.
- **A draft moved to a newer version takes the field's value for a question linked since** (2026-12-30): left blank, the same submit would have cleared a field its applicant was never shown.
- **A blank answer does not clear a field its question no longer fits** (2026-12-30), for the same reason: the draft never had its value.
- **A gate before the Form closes neither withdrawal nor *Return to draft*** (2026-12-30): it held the dossier before there was an application.
- **A *Show only* question is no column, view row or rule question of its own** (2026-12-30): its field already is one, with its own ceiling, and two could disagree.
- **Evaluators' `/me` page opens for every Create dossiers dossier** (2026-12-30), with an application or none: AD5's operators-only (author, 2026-12-09) held only until this rung, and an evaluator paired with one had nothing to open.
- **A gate before the Form cannot name its answers** (2026-12-30), as no view names what is written after its gate.
- **A removed dossier's application is on no operator list** (2026-12-30), as its dossier is on none; the applicant's own page keeps it, and the status row still counts it as submitted.
- **An answer to a question relinked from one field to another stands** (2026-12-30): it answers the question, whichever field it is written to.

## Blast radius (measured)

Taken 2026-12-08 at `4d5fbdd`.

| What | Count | Command |
|---|---|---|
| Non-test callers of `eligibility.may_apply` | 4 (`process_save`, `routes_operator`, `participant`, `submissions`) | `grep -rln "may_apply(" applydesk --include=*.py \| grep -v tests` |
| Non-test callers of `dossiers.for_application` | 2 (`submissions`, `local_seed`) | `grep -rn "for_application(" applydesk --include=*.py \| grep -v tests \| grep -v "def "` |
| Non-test files naming `prefill` | 10 | `grep -rln "prefill" applydesk --include=*.py --include=*.html \| grep -v tests` |
| Non-test modules joining a dossier to its source | 5 | `grep -rln "Dossier.application_id\|Dossier.candidate_id" applydesk --include=*.py \| grep -v tests` |
| Test files calling `submissions` or `eligibility` | 14 | `grep -rln "submissions\.\|eligibility\." applydesk/tests` |

## Status

**Closed 2026-12-30** (#4437 plan, #4540–#4543 rungs 2–5, #4544 the Visibility warning, then the close). The ladder ran as planned. The author's browser checks, all passed, were on 2026-12-30.

Where it moved from the plan:

- **The seed's scenario landed in rung 3**, not at the close, as an exercise of its own.
- **Rung 2 touched the exercise page**, for the words of its two refusals.
- **A warning was added after the browser check** (author, 2026-12-30). A question's ceiling does not bind the field its answer is written to: each keeps its own setting. The Visibility page flags a field shown to someone the question's ceiling bars.

**Reads:** three by `diff-reviewer`, no blockers.
- Rungs 2–4: six findings, five fixed; declined, that an answer to a relinked question should not stand ("Judgment calls").
- Rung 5: seven findings, five fixed, one recorded as a judgment call, one put to the author, who ruled the warning above.
- The warning: three findings, all fixed (a long title could not wrap; an untitled question was flagged by the server and not the script; the module map).

**Codex** found one defect, in rung 4: a draft from before the link lost its form when no dossier was free. Fixed there.

**`spec-writer` at close:** no contradiction. It corrected lines the later Form had made untrue: the per-person maximum and one draft at a time hold only where the Form is first, and a field's values come from submit as well as the CSV.

## PR ladder

1. **Plan** (this file), its README row and the series' AD4F row. Prose only.
2. **The link.** `application.dossier_id` (model and migration, round-tripped on Postgres); `submissions.start` takes the chosen dossier, refuses one not the person's, not free or not minted, and copies the *Pre-fill* answers into the draft. Must not touch: any page. Record rung 2's base SHA in its PR body for the cumulative read.
3. **Picking at *Start*.** The exercise page's list of free dossiers, each with its *Start*; the lobby's *Start* going to it when more than one is free; the new `start_refusal` keys and their words. Tests at one, several and none free.
4. **The form drawn, and write-back.** The application page draws *Pre-fill* from the draft and *Show only* from the field; submit writes back under the field's rules, audited; a retired dossier refused at submit. Must not touch: Dossiers.
5. **The readers.** Dossiers' one row per Create dossiers dossier with its application's state; Extract; rules and pairs reading the linked answers; the `/me` dossier page for a Create dossiers dossier. **Last build rung:** `diff-reviewer` on the cumulative diff from rung 2's base.
6. **Close** after the author's browser check: the local seed's Create dossiers scenario gains a Form; `spec-writer` on the specs below; Status compacted; the plan archived.

## Definition of done

- A Form after *Create dossiers* starts an application for one of the person's free dossiers, picked on the exercise page; a dossier with a live application is refused, a withdrawn one freed (tests).
- *Pre-fill, editable* questions start with the field's value; *Show only* questions show it and take no answer (tests).
- Submit writes each editable answer back to its field, checked and audited; a failing one refuses the submit and keeps the draft (tests).
- Dossiers, Extract, rules and the `/me` dossier page read a Create dossiers dossier with its application (tests).
- `alembic upgrade head` and `downgrade base` pass on Postgres (`ci-postgres`).
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD4F` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- Answered (author, 2026-12-08): the Form's entry rule is the default only, every live dossier, as `eligibility.may_apply` reads now.
- Answered (author, 2026-12-08): no *Discard draft*; the dossier picked at *Start* stands for the draft.

## Out of scope

- A rule choosing which dossiers a later Form admits (author, 2026-12-08: the default only), and a *Discard draft*.
- A second Form after *Create dossiers*: ruling 83 allows at most one Form.
- The applicant's receipt and reminder emails: AD7.
- What each gate × panel sees of a dossier: AD2V.

## Doc impact

- `applydesk/spec/applications.md` — "The lobbies and the applicant's application": picking a dossier at *Start*, the form drawn from the dossier, write-back at submit; "The Form page": the *From the dossier* "not built" line goes; "The Dossiers page": one row per Create dossiers dossier with its application; the `/me` dossier page for a Create dossiers dossier.
- `applydesk/spec/architecture.md` — `application.dossier_id`; `submissions` holding the pick and write-back; the new audit event; `dossiers.for_application` unchanged for a first Form.
- `applydesk/spec/data_and_visibility.md` — section 2: a Form after *Create dossiers* writes to the dossiers made.
- `applydesk/spec/permissions.md` — section on evaluators: a Create dossiers dossier's `/me` page is served.
- `applydesk/guide/ad4_series.md` — the AD4F row's plan pointer, then its archive pointer (at close).
- `applydesk/README.md` — a row for this plan while open.
