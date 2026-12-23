# What becomes of each ruling (AD2R rung 1)

**Taken:** 2026-12-23 at `5a5a9b1a8`, by reading the specs and the code; no page was run. **Plan:** `applydesk/guide/segment_AD2R_fold_rulings.md`, which defines the dispositions.

This table moves nothing. It covers rulings 1–85 (`applydesk/guide/todo_master.md`) and the AD4 series' eight (`applydesk/guide/ad4_series.md`, in file order), split into 292 parts: 159 in the spec, 29 to fold, 68 retired, 28 not built, 8 in conflict.

## Conflicts, as ruled

The author accepted every suggestion on 2026-12-23. C1, C2, C4 and C5 each need a code change outside this segment, whose rungs are prose only.

| | The two sides | Ruled |
|---|---|---|
| C1 | **Nominated evaluators** (27b). Ruling 27 and *applications* "The Process page": the people the applicant named. The code (`applydesk/sample_data.py`, `nominees`) draws them at random from the question's pool, on real exercises too, for the gate's pairs and so for what Review Robin is sent. (Extract reads the stored answer.) The applicant's answers have been stored since AD4C; no open plan makes the switch | The ruling stands; fix the code in its own PR, before any real gate uses a *Nominated* source |
| C2 | **A detached gate's results** (28c, 58b). Ruling 58, two passages of *applications* "The Evaluations page" and the page's own messages: entered by hand on Dossiers. Rulings 28 and 72, *applications* "The Dossiers page" and the code: never entered by hand | Never by hand: a detached gate keeps what was last pulled, or sets up a new session. Correct the spec here and the messages in a follow-up |
| C3 | **A field's own in-the-dossier switch** (70b, 71c, 79f). Rulings 70, 71 and 79 give each field one. AD2V built the ceilings alone and does not say why | Retire the switch: *Operators only*, or no view ticked, already keeps an item from every reader. Ruling 69's "extraction follows the dossier by default" (69d) and ruling 70's two extraction modes (70a) then retire with it |
| C4 | **Visibility's *Save*** (64d). Ruling 64 (U6): a page's *Save* is Secondary. Visibility's is Primary | The ruling stands; a one-word follow-up |
| C5 | **Publishing a gate with no result** (24r). Ruling 24 refuses it. *applications* "The Process page" (*Stage status*) and the code let the stage publish; the gate then waits at *No result yet*, and adding one means reverting the stage | The ruling stands: name it before publishing, as an outcome with no values already is; a small follow-up |

## Unbuilt requirements: keep or drop, as ruled

The destination spec's requirements the app does not meet. K1 to K20 were ruled as written here (author, 2026-12-23); the other rows were already settled or had a stage. Rung 5 carries the kept ones into the roadmap. File names are under `applydesk/`.

### Already ruled KEEP by the author

| Section | Requirement (<= 20 words) | Why unbuilt | Keep or drop | One-line reason |
|---|---|---|---|---|
| 4.1, 7 | Referees: up to five per application, letter or narrative, own sign-in | Waiting: Later (ruling 2) | **KEEP** (ruled) | No referee model exists in `models.py` |
| 5.3, 4(5) | Applicant attachments in private Blob storage, with scanning and quotas | Waiting: Later, G8 with IT (ruling 3) | **KEEP** (ruled) | Only a photo question's JPEG is stored (`photos.py`, `ApplicationPhoto`) |
| 8 | Operator dashboard: counts by state, late reviews, submissions by date, export history | Waiting: AD8 | **KEEP** (ruled) | Today: Home's and the status row's counts only (`workflow.py:status_row`, `home_ops.py`) |

### Already ruled out: no decision needed

| Section | Requirement (<= 20 words) | Why unbuilt | Keep or drop | One-line reason |
|---|---|---|---|---|
| 4.1, 7.6, 7.7 | Native assessor instruments, whole-panel assignment, assignment CSV, assessor work queue | Ruled out by rulings 1, 27, 62 | Drop: already ruled out | Review Robin runs assessment; Apply Desk makes the pairs (`pairs.py`, `handoff.py`) |
| 4(6), 4(7), 7.7 | Caps: 50 assessors, 3 instruments, 5 panels of 200 | Ruled out by rulings 1, 27; author's caps in AD2E (2026-11-23) | Drop: already ruled out | A gate's min/max/Total replace them; 50 panels and 2,000 people (`panels_store.py`) |
| 5.1 | Form split into two sections, shown and not shown to reviewers | Ruled out by rulings 33, 79 | Drop: already ruled out | Set per question by gate views and ceilings (`visibility.py`) |
| 6, 14, 15.3 | Application stage's end bars every return to draft | Ruled out by rulings 15, 35, 49 | Drop: already ruled out | Return is allowed until *Results in*, even with the form closed; a submit after close is still refused (`submissions.py:is_open`) |
| 6, 14 | Withdrawal open until the timeline is completed | Ruled out by rulings 45, 49 | Drop: already ruled out | Ends when a gate holding the dossier has *Results in* |
| 4, 6 | One to five applications per applicant | Changed by ruling 83 (AD2K) | Drop the number: already ruled out | 1 to 20 (`candidates.py:MAX_PER_PERSON`) |
| 7.6 | Conditional questions on the applicant form | Deferred (author, 2026-11-12) | Keep deferred: already ruled | todo "Open decisions" says when to look again |

### Waiting for a stage

| Section | Requirement (<= 20 words) | Why unbuilt | Keep or drop | One-line reason |
|---|---|---|---|---|
| 7.4, 9.2 | Send receipts, reminders, outcome notices, evaluator invitations; record attempts and retry safely | AD7 (G5; ruling 55) | Keep, AD7 | Templates exist, nothing sends (`models.py:EmailTemplate`); Admin's Outbox is a disabled placeholder |
| 4, 9.1 | A change to a published exercise triggers an announcement email | G2: rule in AD3, send in AD7 | Keep, narrowed: **K1** which edits count (G2) | The baseline requires it; an email per small edit would be noise |
| 4 | Exercise closes, then archives; the form closing opens the next stage | AD3 (rulings 15, 41) | Keep, AD3 | Archive, restore and delete exist (`exercises.py`); *Closed* does not |
| 9, 9.1 | Operator-defined milestones and narrative announcements to applicants | AD7 | Keep, AD7 | The timeline shows stages, form close and outcomes only (`timeline.py:_items`) |
| 4(2), 9.1 | An anticipated outcome date, shown as an estimate | Ruled (40), not built; no stage named | Keep, AD3 | Applicants' page can show it, but no field sets it: `exercises.py:from_row` always gives "Not set" |
| 8.2 | Embargo and scheduled release, enforced on read | AD7 (G7) | Keep, AD7 | A release is immediate at *Lock* (`cells.py:save`) |
| 8.2 | Import outcomes with applicant-facing text and next steps | AD7 | Keep, AD7 | Dossiers' CSV sets an outcome's value only; `OutcomeDecision` has a reason, no applicant text |
| 8.2 | Correcting a released outcome keeps the earlier value, times and who was affected | AD7 (G7) | Keep, AD7; the riskiest gap here | Changing a released value overwrites it, and a re-release overwrites its date; `cell.saved` audits counts only |
| 5.3, 11 | Retention and purge of applications, reviews, exports and audit | Photos AD3 (ruling 85); the rest after AD7 (ruling 74) | Keep | Archiving deletes nothing today |
| 5.2, 6 | Keep each submitted version; warn when a review was of an earlier one | Ruling 25's frozen version deferred (2026-12-09); G3 | Keep: **K2** when | After a return to draft, saving overwrites the submitted answers (`Application.answers`); no snapshot is kept |

### Never decided

| Section | Requirement (<= 20 words) | Why unbuilt | Keep or drop | One-line reason |
|---|---|---|---|---|
| 7.5 | Reviewers write confidential and non-confidential sections; operator releases whole sections | Never decided; ruling 79's *Candidates* view partly covers it | **K3**: drop for evaluators, hold for referees | A released outcome can already open a chosen gate result to the candidate |
| 7.5 | Applicant may waive the right to see a reference, locked at submission | Never decided | **K4**: hold with referees, else drop | It only makes sense for references |
| 7.1 | Applicant ranks nominees; separate caps; the submitted order kept unchanged | Partly built, never decided as ranking | **K5**: drop for evaluators, hold for referees | *Select people* has min/max, and the fill takes nominees in the order given (`stages.py:fill`); the page never says order matters |
| 7.2, 7.4 | Applicant sends invitations from their own mailbox; three dispatch routes | Never decided | **K6**: drop for evaluators, hold for referees | Ruling 55 has Apply Desk invite evaluators |
| 7.3 | Invited reviewers accept or decline; a replacement is suggested | Never decided | **K7**: drop for evaluators, hold for referees | An operator can change a gate's pairs by hand; nothing records a decline |
| 6, 7.8 | Planning estimate of 1 to 200 applicants, with a warning above the tested size | Never decided | **K8**: drop | It decides nothing; no such setting exists |
| 7.8 | Lists, bulk actions and exports load-tested at 200 applications, 5,000 assignments | AD2G Item 2 retired unbuilt (2026-12-01), now a follow-up | **K9**: keep one test before the first large exercise | No load test in `applydesk/tests/`; Dossiers has no paging |
| 8.1 | Export each evaluator's own answers | Follow-up #4471, no stage | **K10**: keep, give it a stage | Real exercises export **invented** answers (`extract.py:_answer`); the page says so |
| 8.1, 11 | Audit every export and download | Promised "from AD2", never built | **K11**: keep, AD3 | No download event in `audit.py:EVENT_SCHEMAS` |
| 8.1 | Export manifest states time, form version and filters used | Never decided | **K12**: keep, small, AD8 | `manifest.csv` has file, rows and note only (`extract.py:_zip`) |
| 5.1 | Applicants see, while filling in the form, what reviewers will read | Built only after submission | **K13**: keep, small | `templates/applydesk/me/_answer_form.html` marks nothing; the two cards appear once it is no longer an open draft |
| 6 | Extra warning when returning an application already under review | Never decided | **K14**: keep, small, AD3 | The prompt is the same at any point (`templates/applydesk/operator/_dossiers.html:redraft`) |
| 6 | Alert the operator when an application is withdrawn after assignment | Never decided | **K15**: keep as a dashboard line, AD8 | Pairs are recomputed and the row reads *Withdrawn*; no one is alerted |
| 11 | Sensitive pages are never cached | Never decided | **K16**: keep, small | Only photos and one Admin reply send `no-store` (`web.py`, `routes_admin.py`) |
| 11 | Rate limits on directory search, uploads and exports | Never decided | **K17**: drop until needed | Size and row caps exist, and Graph throttling is handled; no per-person limit |
| 2.1, 14, 15.5 | Match reviewers by Entra account, never by email | Built the other way (AD5) | **K18**: drop for evaluators | `evaluators.py:addresses` matches by address, as Review Robin does; people themselves are bound by tenant and object ID |
| 2, 13.2(10) | A policy on conflicts of interest and holding several roles | Never decided beyond ruling 27 | **K19**: drop | Built: no one evaluates their own dossier (`stages.py:fill`) |
| 1, 3 | Operator chooses the public words for *application* and *exercise* | Never decided | **K20**: drop | Labels are fixed; names and descriptions are the operator's |

**Checked and found built**, so not listed: invitation-only access and its CSV; individual and bulk return to draft; withdrawal with a reason; form versions; post origin checks; formula-guarded CSVs; preview as evaluators see it; audit of evaluators' dossier views. §10 is technical placement; §§12 to 15 restate the rows above.

**Also noticed** (not a baseline requirement): `clock.py:FROZEN` still fixes today at 17 Nov 2026 for every exercise, so the applicant timeline's *Now* and *Next* are wrong on real ones. The form's closing uses the real clock (`submissions.py:is_open`).

## Spec lines to correct, no ruling needed

The code and a ruling or a recorded plan agree; one passage does not. Rungs 3 and 4 correct these.

| | Passage | Correct |
|---|---|---|
| S1 | *applications* "The lobbies and the applicant's application" (*What one reads*): a new exercise has "one stage holding the form" | One blank stage (ruling 83) |
| S2 | *applications* "The Process page" (*When released*): *Update timeline* reads as working | The tick is not saved (AD7) |
| S3 | *applications* "The timeline": "Closing and archiving themselves are not built" | Closing only |
| S4 | *applications* "The Form page": *+New panel…*'s members are "found in the directory" | Checked against the sample institution, as "The Panels page" says |
| S5 | *applications* "The Evaluations page" (the Automatic row): "never re-run" | A change refills the dossiers it touches, never one edited by hand, until the session opens (ruling 82) |
| S6 | *applications* "The Process page" (*Create dossiers*): "feeding gates as dossiers is not built" | Built, as the same section says later |
| S7 | *permissions* "4. Participants": ruling 68's three audiences | Ruling 79's views |
| S8 | Lines calling AD4D's work unbuilt: *Withdraw*, *Return to draft*, the dossier made at submit, the per-person maximum, and their audit events | Built. Written with folds 32b, 45b and AD4-1 to AD4-3; AD4D's close then checks them |

## Found on the way

Not this segment's; each needs a code change of its own.

- **Today is fixed at 17 Nov 2026** for every exercise (`applydesk/clock.py`, `FROZEN`), so *Now* and *Next* on a real exercise's timeline are wrong. The form's window reads the real clock. The specs are right and stay as written: *applications* (*Dates*) and *architecture* (*Dates*) give a stored exercise the wall clock.
- **Conflict C1.**

## The destination spec's gates

| Gate | What it asks | Settled or open | By what / which stage must settle it | Evidence |
|---|---|---|---|---|
| G1 | How far form fields follow Review Robin's; shared package or fork | **Settled** | Applicant forms: AD4 series ruling (2026-11-28), Apply Desk's own engine, deviations recorded as they occur. Assessor instruments: ruling 1 puts them in Review Robin. Branching is deferred (author, 2026-11-12), not open | baseline l.450; `applydesk/guide/ad4_series.md` l.12; `form_store.py`, `handoff.py:settings_csv` |
| G2 | What a published exercise may change; who is told, and how | **Open**, part settled | AD3 decides material against trivial edits, the audience, batching and failures; AD7 sends. Settled: frozen form versions, what publishing locks, audited revert (ruling 35) | baseline l.451; `models.py:FormVersion`, `locks.py:stage_lock`, audit `exercise.stage_reverted`. No announcement code |
| G3 | When review starts; what ends withdrawal; which version a review is of | **Open**, part settled | AD3: the form closing and next stage opening by themselves; closing the exercise. Also open: which version a review binds to (ruling 25's frozen version deferred, 2026-12-09), and whether an old response stands after resubmission. Settled: ruling 35 (stage status), 76 (open/close form), 45 and 49 (withdrawal and return end at *Results in*) | baseline l.452; `submissions.py:is_open`, `workflow.py:withdrawal_closed_by`, `submissions.py:return_to_draft` |
| G4 | Whether a withdrawn application uses the allowance; reuse of the record; races | **Settled** | AD4 series ruling (2026-11-28): it frees its place, and each application is a new record. AD4D is built and awaits only its browser check | baseline l.453; `submissions.py:held`, `_at_most`, `_lock` |
| G5 | Who sends, with whose permission; retries, audience, limits | **Open**, narrower than todo says | AD7. IT's half is answered: application `Mail.Send` on one notifications mailbox was granted 2026-12-04 and the host has a sender. todo's "Unattended send (AD7)" still calls it an open IT question. Left to rule: which mail goes from the operator and which from the mailbox, retries, reminders | baseline l.454; `cordware/app_mail.py`, `cordware/graph.py:mailer_for`, `guide/todo_master.md` (item 14G). Nothing in `applydesk/` calls either sender |
| G6 | CSV formats, bad rows, assignment merging, duplicates | **Settled** | AD2E (panels), AD4G (a file with a bad row is refused whole), rulings 27 and 82 (pairs). Assessor assignment by CSV is retired by rulings 1 and 27 | baseline l.455; `dossier_upload.py:BadRows`, `panels_store.py`, `pairs.py:reconcile` |
| G7 | Embargo time and zone; correcting or withdrawing a release | **Open**, part settled | AD7. Settled and built: release per audience, dated and withdrawable (ruling 38), blocked while its emails are owed | baseline l.456; `models.py:OutcomeRelease`, `cells.py:save`, `locks.py:release_lock`. No embargo or publication-time column |
| G8 | Revoking an invitation once an application exists; storage, scanning, retention | **Open**, part settled | Storage: Later, with IT. Retention: photos ruled (85, deletion due in AD3), the rest after AD7 (ruling 74). Revocation is built and in the spec, but no ruling records it: a removed invitee's draft can be read, not saved or submitted; a submitted application stays | baseline l.457; `submissions.py:_allowed`, `eligibility.py:may_apply`, `models.py:ApplicationPhoto`; `applydesk/spec/permissions.md` §4 |

## Rulings

*applications*, *architecture* and *permissions* are the files of `applydesk/spec/`. The evidence names files of `applydesk/`.

| Ruling | What it decides | Disposition | Where, or by what | Evidence |
|---|---|---|---|---|
| 1a | Assessment runs in Review Robin: rosters pushed, results pulled back | in spec | *applications* "The Evaluations page" | `rr_store.py:step`, `rr_store.py:pull`, `results_in.py:fill` |
| 1b | No native assessor instruments, engine or assessor CSV import | to fold | *applications* "The Evaluations page" | `stages.py:GATE_TYPES` (Review Robin types only) |
| 2 | Referees native to Apply Desk, set aside until Blob storage | not built | Later (G8) | no referee table or route; spec says only "Referees are not a source." |
| 3a | Applications hold form answers only; a photo is the one upload | in spec | *applications* "The Form page"; *architecture* "Photo answers" | `photos.py:keep`, `submissions.py:submit` |
| 3b | Attachments come with Blob storage | not built | Later (G8) | no file question type |
| 4a | Apply Desk keeps the roster of evaluators | in spec | *applications* "The Panels page" | `panels_store.py:save` |
| 4b | Apply Desk decides what each evaluator may view | in spec | *permissions* "Who reads which dossier item" | `evaluators.py:access` |
| 4c | To Review Robin they are ordinary reviewers; it holds no authorization | to fold | *permissions* "Who reads which dossier item" | `handoff.py:reviewers_csv` (no tags), `evaluators.py:access` |
| 4d | A roster of recognized referees | not built | Later (G8) | none |
| 5a | Reviewers read on the dossier, linked as `ProfileLink` | in spec | *applications* "The Evaluations page" | `handoff.py:reviewees_csv` |
| 5b | View decided from the signed-in identity and own roster | in spec | *permissions* "Who reads which dossier item" | `routes_me.py:_admitted` |
| 5c | Page shows only the one *Shown to reviewers* section | retired | Rulings 26, 68, then 79 (per-gate views) | `extract.py:viewed_answers` |
| 6 | A blind exercise's dossier redacts name and identifiers | in spec | *permissions* "Who reads which dossier item" | `templates/applydesk/me/dossier.html` |
| 7 | Every exercise has a 10-character public ID, RRW's alphabet | in spec | *applications* "The URL map" | `ids.py:generate_public_id` |
| 8 | URL map follows RRW's: `/operator/exercises`, `/me` | in spec | *applications* "The URL map" | `routes_operator.py`, `routes_me.py` |
| 9a | Reviewers open only paired dossiers; the exercise's operators open every one | in spec | *permissions* "Who reads which dossier item" | `evaluators.py:access`, `routes_me.py:_admitted` |
| 9b | How the pairs reach Review Robin (settled: `relationships.csv`) | in spec | *applications* "The Evaluations page" | `handoff.py:relationships_csv` |
| 10 | Blind exercise sends an alias key minted per handoff | retired | Ruling 43 (the Dossier ID is the confidential identity) | `handoff.py:reviewee_key` |
| 11a | Tab list Home, Setup, Form, Applications, Panels, Review, Reports | retired | Rulings 14, 19, 20 | `web.py:SETUP_PAGES`, `web.py:OPERATIONS_PAGES` |
| 11b | Home shows the timeline and current stage | in spec | *applications* "Exercise Home", "The timeline" | `workflow.py:current_stage` |
| 11c | Panels holds assessment panels, applicants' reviewer pool, interviewers | in spec | *applications* "The Panels page", "The Form page" | `panels_store.py:save`, `sample_data.py:people_pools` |
| 11d | Collate every evaluation response, Review Robin's included | not built | No stage named: todo_master "Follow-ups from closed plans", Extract's per-pair answers | `extract.py:_answer` (answers seeded) |
| 12 | Photo is a question type; server re-encodes; ratio per question | in spec | *applications* "The Form page"; *architecture* "Photo answers" | `photos.py:process`, `photos.py:keep` |
| 13a | Rounds as the word for evaluation steps | retired | Ruling 15 (one word, *stage*) | `stages.py:Stage` |
| 13b | Several gates may run at the same time | in spec | *applications* "The Process page" | `stages.py:problems` |
| 13c | A gate may be results the operator enters | retired | Ruling 28; but see C2 | `stages.py:GATE_TYPES`; `cells.py:save` |
| 13d | What evaluators see is set on the gate | retired | Ruling 79 (the Visibility page) | `visibility.py` |
| 13e | Outcome is a dated point with *Released*; release effects on Process | in spec | *applications* "The Process page", "The Dossiers page" | `stages.py:on`, `locks.py:release_lock` |
| 13f | Dossiers is the control surface: —, Entered, Not entered; hand, rule, CSV | in spec | *applications* "The Dossiers page" | `cells.py:save`, `routes_operator.py:dossiers_cells` |
| 13g | Rules set on Setup; what each may read; conditions AND | in spec | *applications* "The Process page" (rule editor) | `rules.py:propose` |
| 13h | Weighted average; a gate not entered drops out, rest re-weighted | to fold | *applications* "The Process page" (*Combined results*) | `stages.py:combined`, `rules.py:combined` |
| 13i | A rule or upload is a proposal reviewed before saving | in spec | *applications* "The Dossiers page" | `routes_operator.py:dossiers_proposal` |
| 13j | Several applications per person; view all or last submitted | in spec | *applications* "The Dossiers page" | `stages.py:last_submitted` |
| 13k | One dossier per application or candidate, with its own ID | in spec | *applications* "The URL map"; *architecture* "Dossiers" | `dossiers.py:for_application`, `dossiers.py:sync_candidates` |
| 14a | Home, a Setup row, an Operations row, in Review Robin's chrome | in spec | *applications* "The URL map" | `web.py:exercise_nav` |
| 14b | *Gates* tab; Panels folded into it | retired | Rulings 19 and 20 | `web.py:SETUP_PAGES` |
| 14c | Form, gate and outcome each have their own live states | in spec | *applications* "The form's state", "The Evaluations page", "The Dossiers page" | `workflow.py:form_state`, `workflow.py:gate_state` |
| 14d | The exercise is then closed and archived (closing) | not built | AD3, closing only; archiving is built. *applications* "The timeline" says neither is: S3 | `workflow.py:steps` (*Close…* step only); `exercises.py:archive` |
| 14e | An item locks when it goes live | retired | Rulings 35 (a published stage locks) and 29 (an opened gate) | `locks.py:stage_lock`, `locks.py:item_lock` |
| 14f | A Workflow card on Home and Operations pages | retired | Struck in ruling 14 (author, 2026-11-15); spec "The Process page" says so | `workflow.py:steps` (not drawn) |
| 14g | There is no Validate tab | in spec | *applications* "The URL map" lists the tabs, with no Validate. The "Validate" in AD3's roadmap row is ruling 83's check, not a tab; rung 5 rewords it | `web.py:SETUP_PAGES` (none) |
| 15a | A stage has dates and a name, *Stage N* until given | in spec | *applications* "The Process page" | `stages.py:Stage.label` |
| 15b | Stages run one after another | in spec | *applications* "The Process page" (*Stage status*: published in order). Overlapping dates are neither refused nor flagged | `locks.py:publish_problems`, `stages.py:date_problems` |
| 15c | A stage holds the form or gates, plus perhaps an outcome | retired | Segment AD2Z: one item per stage, or gates together | `stages.py:problems` |
| 15d | Any stage may also hold a Dossiers item | retired | Rulings 26 and 83 (Create dossiers, first only) | `timeline_checks.py:check` |
| 15e | Only one stage holds the form | in spec | *applications* "The Process page" | `stages.py:problems` |
| 15f | A gate stage may come first | retired | Rulings 83, 84 | `stages.py:problems` |
| 15g | No form needed; candidates loaded as dossiers | in spec | *applications* "The Process page"; *architecture* "Dossiers" | `dossiers.py:sync_candidates` |
| 15h | A stage may hold only an outcome | in spec | *applications* "The Process page" | `stages.py:problems` |
| 15i | An outcome is optional | to fold | *applications* "The Process page" | `timeline_checks.py:NO_LAST_OUTCOME` (a warning, never blocks) |
| 15j | One application in parts across several form stages, each stage naming its form, with a status per part | not built | No stage: todo_master "Open decisions" (Applications in parts) | `stages.py:problems` refuses a second form; `models.py:Application` holds one state |
| 15k | The sample's four stages | retired | Ruling 30 | `sample_data.py` |
| 15l | Current stage worked out from the next step, not stored | in spec | *applications* "The Process page" | `workflow.py:current_stage` |
| 15m | Setup and Close are the exercise's state, not stages | to fold | *applications* "The Process page" | `workflow.py:steps` (group *Close*), `locks.py:exercise_status` |
| 15n | Process is stage cards; the last cannot be deleted | in spec | *applications* "The Process page" | `templates/applydesk/operator/_process_cards.html` |
| 15o | A new exercise's one card offers the form and an outcome | retired | Ruling 83. *applications* "The lobbies and the applicant's application" still says it: S1 | `stages.py:plan_of` |
| 16a | Process ticks whom to email; Emails lists each template owed | in spec | *applications* "The Emails page" | `workflow.py:emails`, `email_store.py:save_sends` |
| 16b | An outcome with an owed email is not ready to release | in spec | *applications* "The Process page" (*Emails*) | `locks.py:release_lock` |
| 16c | *Update timeline* tick per audience | not built | AD7 (AD-09). *applications* "The Process page" presents it as working: S2 | `process_save.py` (tick not read) |
| 16d | The label *Panel evaluators* | retired | Ruling 44 (*Evaluators*) | `workflow.py:Email` |
| 17a | The name is *Apply Desk* on every page and title | in spec | *applications* "The registry entry" | `web.py:APP_NAME` |
| 17b | Identifiers stay `applydesk`; new prose writes *Apply Desk* | to fold | *applications* "The registry entry" | `web.py:APP_NAME`; old form left in comments only (`ids.py`, `main.py`) |
| 18a | *Operator Lobby* and *User Lobby* in the switcher and titles | in spec | *applications* "The URL map" | `web.py` |
| 18b | `/` and `/operator` land by role | in spec | *applications* "The URL map" | `gate.py:landing` |
| 18c | An operator is the super-admin or on the operator list | in spec | *applications* "The URL map" | `gate.py:is_operator` |
| 19a | Panels is its own Setup tab; a panel is a named roster | in spec | *applications* "The Panels page" | `web.py:SETUP_PAGES`, `panels_store.py:save` |
| 19b | The tab sits after Gates | retired | Ruling 20 | `web.py:SETUP_PAGES` |
| 19c | Form and gates pick a panel, or make one there | in spec | *applications* "The Form page", "The Process page" | `templates/applydesk/operator/_panel_pick_js.html` |
| 19d | Tables, CSV, *Used by*, copy; retired only when unused | in spec | *applications* "The Panels page" | `panels_store.py:save` |
| 19e | A gate already sent keeps the roster sent | retired | Ruling 29 (re-sendable until opened, then fixed) | `workflow.py:panels_sent`, `workflow.py:gate_opened` |
| 20a | Gates fold into Process; evaluators picked on the gate item | in spec | *applications* "The Process page" | `web.py:SETUP_PAGES` |
| 20b | Items collapse inside their stage card | retired | Segment AD2Z (one item per stage, drawn flat) | `templates/applydesk/operator/_process_cards.html` |
| 20c | Panels is one table, a column per panel | in spec | *applications* "The Panels page" | `panels_store.py:save` |
| 20d | A control card floating on the right | retired | Rulings 22, 23 | Panels template |
| 21a | Up to three results; derivation fixes type; minimum responses | in spec | *applications* "The Process page" (Results) | `stages.py:DERIVATIONS`, `stages.py:ALLOWED`, `results_in.py:derive` |
| 21b | Result 1 is the headline; only numbers weighed, lists matched | in spec | *applications* "The Process page" | `stages.py:comparable` |
| 21c | The gate lists the fields its session must ask | in spec | *applications* "The Process page", "The Evaluations page" | `handoff.py:settings_csv` |
| 21d | Field and result are one row; *Runs as* | retired | Rulings 28, 36 | `stages.py:GATE_TYPES` |
| 21e | A result may be *Entered here* by the operator | retired | Ruling 28; but see C2 | `cells.py:save` |
| 22a | People boxes: typed, comma-separated, found ones become pills | in spec | *applications* "One look across pages" | `templates/applydesk/operator/_directory_js.html` |
| 22b | Roster table rows edited by selecting; verified email a pill | in spec | *applications* "The Panels page" | Panels template |
| 22c | *+New panel…* members found in the directory, not the sample institution | not built | No stage. *applications* "The Form page" says it is built, "The Panels page" that it is deferred: S4 | `templates/applydesk/operator/_panel_pick_js.html` (`directory()`) |
| 23a | Roster table: ✓ keeps a row, no page Save | retired | Segment AD2E (✓ keeps on the page; the page's *Save* stores) | `panels_store.py:save` |
| 23b | Dossiers: *Unlock*, *Lock*, pending count, warning on leaving | in spec | *applications* "The Dossiers page" | `routes_operator.py:dossiers_cells` |
| 23c | The button is *Undo changes* | retired | Ruling 64 (*Discard changes*) | Dossiers template |
| 23d | Form and Process: one Save in the Outline, *Unsaved changes* | in spec | *applications* "The Form page", "The Process page" | `process_save.py` |
| 23e | Emails: a Save on each card | in spec | *applications* "The Emails page" | `email_store.py` |
| 23f | Manage panels: list changes wait for the card's *Save*; *Close* asks | in spec | *applications* "The Panels page" | Panels template |
| 24a | Session created through the handoff; Apply Desk keeps the link | in spec | *applications* "The Evaluations page"; *architecture* "Review Robin" | `rr_store.py:receive` |
| 24b | Publish the whole exercise | retired | Ruling 35 (each stage is published) | `locks.py:exercise_status` |
| 24c | Publishing refused while a problem is named: no panel, an empty panel | in spec | *applications* "The Process page" (*Stage status*) | `locks.py:publish_problems` |
| 24r | A gate with no result is such a problem | conflict | C5 | `locks.py:publish_problems` does not name it; `workflow.py:gate_readiness` does |
| 24d | Open, then close the form; no-form exercise loads candidates | in spec | *applications* "The form's state", "The Process page" | `workflow.py:form_action` |
| 24e | Dossiers made at submit or close, the operator's choice | retired | `applydesk/guide/ad4_series.md` (author, 2026-11-28): at submit. Spec line due at AD4D's close | `dossiers.py:for_application`, `submissions.py:submit` |
| 24f | Who enters is decided on Dossiers, every row decided | in spec | *applications* "The Dossiers page" | `workflow.py:gate_readiness` |
| 24g | What makes a gate Ready | in spec | *applications* "The Process page" ("exercise published" is now its stage, ruling 35) | `workflow.py:gate_readiness` |
| 24h | A gate may be sent before its stage's dates | to fold | *applications* "The Evaluations page" | `workflow.py:gate_readiness`, `rr_store.py:step` (no date check) |
| 24i | Bundle shown first: name, code, reviewers, reviewees, prescribed field keys | in spec | *applications* "The Evaluations page" | `handoff.py:bundle` |
| 24j | Operator builds the instrument by hand in Review Robin | retired | Rulings 26, 28, 36, 80 (settings are sent) | `handoff.py:settings_csv` |
| 24k | Operator prepares the session in Review Robin; activating is Review Robin's | to fold | *applications* "The Evaluations page" | `rr_store.py:pull`, `rr_store.py:LIFECYCLE` (state only read) |
| 24q | Operator sets assignments and the schedule in Review Robin | retired | Ruling 27 (pairs are sent) and segment AD6 (the window is sent) | `handoff.py:relationships_csv`, `handoff.py:settings_csv` (`scheduled_activate_at`, `deadline`) |
| 24l | Operator invites in Review Robin | retired | Ruling 55; Apply Desk's sending is AD7 | no sender in `applydesk/` |
| 24m | Re-send until the session opens, then change in Review Robin | in spec | *applications* "The Evaluations page" | `rr_store.py:step`, `workflow.py:gate_opened` |
| 24n | Results pulled by field key, derived, fill Dossiers' column | in spec | *applications* "The Evaluations page" | `results_in.py:derive`, `results_in.py:fill` |
| 24o | A missing key asks for a mapping | retired | Segment AD6 (`applydesk/guide/archive/segment_AD6_review_robin_handoff.md`): the key is named, results left blank | `results_in.py:fill` |
| 24p | Apply Desk makes the pairs and sends `relationships.csv` | in spec | *applications* "The Evaluations page"; *architecture* "Pairs" | `handoff.py:relationships_csv` |
| 25a | A dossier is what a panel opens, own ID; an application is one source | in spec | *applications* "The URL map" (*The dossier*), "The Dossiers page" | `applydesk/models.py:Dossier`; `applydesk/dossiers.py:for_application` |
| 25b | A gate may come first, before any form | retired | Ruling 83 (AD2Z rung 7h): the first stage holds the Form or Create dossiers | `applydesk/stages.py:FIRST_HOLDS_COLUMNS` |
| 25c | A Dossiers item, at most one per stage, makes dossiers | retired | Ruling 26, then 77, 81 and 83 (*Create dossiers*) | `applydesk/dossiers.py:for_application`, sync_candidates |
| 25d | A dossier reads its sources as they change | to fold | *applications* "The URL map" (*The dossier*) | `applydesk/visibility_grid.py:viewed_results`, reader_keys; `applydesk/stages.py:assignments` (read per request) |
| 25e | Sending a gate freezes the version its panel sees | not built | Deferred (author, 2026-12-09): `applydesk/guide/todo_master.md` "What a linked Review Robin gate still needs". No roadmap stage owns it | No snapshot in `applydesk/handoff.py` or `applydesk/models.py:GateTransfer` (files sent only); the page reads live |
| 25f | A gate is not Ready until every entered row has a dossier | in spec | *applications* "The Process page" (*fixed* / *Ready*) with "The Dossiers page" (a row with *No dossier yet* cannot be entered) | `applydesk/cells.py:save` (refuses a row with no dossier); `applydesk/workflow.py:gate_readiness` |
| 25g | The Applications page becomes Dossiers, a row per dossier | in spec | *applications* "The URL map", "The Dossiers page" | `applydesk/routes_operator.py` (`dossiers` section) |
| 25h | Open: Create dossiers' states for a Workflow card | retired | The Workflow card went (author, 2026-11-15, "The Process page"); the item has its stage's status (ruling 35) | `applydesk/locks.py:stage_status` |
| 26a | One dossier per entry; two applications, two dossiers | in spec | *applications* "The URL map" (*The dossier*: one per submitted application) | `applydesk/dossiers.py:for_application` |
| 26b | Parts, each with audiences and when it becomes visible | retired | Ruling 79 (AD2V) | `applydesk/visibility_grid.py:reader_keys` |
| 26c | Each form section names its part | retired | Ruling 33, then 79 (AD2V retired the per-card switch) | `applydesk/visibility_grid.py:grid` |
| 26d | The form writes its parts at submit or at close, by choice | retired | AD4 series ruling, 2026-11-28 (`applydesk/guide/ad4_series.md`): always at submit | `applydesk/dossiers.py:for_application` |
| 26e | A gate writes each evaluator's raw responses | not built | `applydesk/guide/todo_master.md` "Follow-ups from closed plans" (*Extract's per-pair answers*). No roadmap stage owns it; *applications* "Extract data" says they are not stored | `applydesk/results_in.py:fill` stores derived results only (`applydesk/models.py:GateResultValue`) |
| 26f | RR releases nothing after the window; Apply Desk decides who sees results | in spec | *applications* "The Evaluations page" (*What is sent*), "The Visibility page" | `applydesk/handoff.py:settings_csv`; `applydesk/visibility_grid.py:viewed_results` |
| 26g | An outcome writes its value and combined result as parts | retired | Ruling 79 as AD2V built it: a release shows the value; views name only the decision's reason (`applydesk/guide/archive/segment_AD2V_dossier_visibility.md`) | `applydesk/stages.py:released_results`, combined; `applydesk/visibility_grid.py:grid` |
| 26h | Create dossiers uploads candidates; Add dossiers takes late entries | retired | Rulings 77, 81 and 83 | `applydesk/dossiers.py:sync_candidates` |
| 26i | Apply Desk sends the session's settings, instrument and schedule with rosters | in spec | *applications* "The Evaluations page" (*What is sent*); dates amended by ruling 66 | `applydesk/handoff.py:settings_csv`; `applydesk/stages.py:window` |
| 27a | Ranked sources with min/max and Total; distinct counts; filling; even spread | in spec | *applications* "The Process page" (*Evaluators*) | `applydesk/stages.py:fill`, sources_of, total_problem |
| 27b | Nominated evaluators are those the candidate named in *Select people* | conflict | C1 | `applydesk/sample_data.py:nominees`, read by `applydesk/pairs.py:_offers` and `applydesk/stages.py:assignments` |
| 27c | Three assignment modes; Ready only when assigned or approved | in spec | *applications* "The Evaluations page" (*Operations*), "The Process page" | `applydesk/workflow.py:gate_readiness`; `applydesk/pairs.py:edit` |
| 27d | Pairs go as relationships.csv and decide who opens which dossier | in spec | *applications* "The Evaluations page" (*What is sent*), "The URL map" (*The dossier*) | `applydesk/handoff.py:relationships_csv`; `applydesk/evaluators.py:access` |
| 27e | Referees are not yet a source | in spec | *applications* "The Process page" (*Evaluators*); referees are stage Later (G8) | `applydesk/stages.py:sources_of` (panel and nominated only) |
| 28a | A gate is one run with up to three results | in spec | *applications* "The Process page" (*A gate*) | `applydesk/stages.py:Gate` |
| 28b | Type menu fixed at Review Robin session | retired | Ruling 36 (two types) | `applydesk/stages.py:GATE_TYPES` |
| 28c | Nothing in Apply Desk keys in a gate's results; operators decide by outcome | conflict | C2 | `applydesk/cells.py:save` writes no result; only `applydesk/results_in.py:fill` and the seed do; `applydesk/routes_operator.py:2415`, 2418 |
| 28d | Gate card order; Gate and Evaluators cards collapsed | retired | AD2Z's sub-cards, as in "The Process page" | `applydesk/templates/applydesk/operator/_process_cards.html` |
| 28e | A result names the response field it collates and its derivation | in spec | *applications* "The Process page" (*Results*) | `applydesk/stages.py:averaged`; `applydesk/results_in.py:fill` |
| 28f | A gate's start and end are the stage's | retired | Ruling 66 (a gate may carry its own) | `applydesk/stages.py:window` |
| 29a | A sent gate is changed and re-sent until its session opens, then fixed | in spec | *applications* "The Process page" (*The gate is fixed…*). Ruling 35 amends: its stage must be reverted to draft first | `applydesk/locks.py:item_lock`; `applydesk/workflow.py:gate_opened` |
| 29b | The model exercise is mid-stage | retired | Ruling 30's sample content | `applydesk/sample_data.py` (sample only) |
| 30a | Ordered rule branches, a form-answer condition, best N | in spec | *applications* "The Process page" (*The rule editor*) | `applydesk/rules.py:propose` |
| 30b | A mean may ignore 0 | in spec | *applications* "The Process page" (*Results*) | `applydesk/stages.py:averaged` |
| 30c | A page per gate, paged by pair | in spec | *applications* "The Evaluations page" (*Paging*) | `applydesk/paging.py`; `applydesk/routes_operator.py` |
| 30d | What the model exercise contains | in spec | *applications* "The Evaluations page" (*The model exercise*, at its end). Sample content, not checked line by line | `applydesk/sample_data.py`; `applydesk/stages.py` |
| 31a | The rule engine, best N and even spread stay | in spec | *applications* "The Process page" (*The rule editor*, *Evaluators*) | `applydesk/rules.py:propose`; `applydesk/stages.py:fill` |
| 31b | Where rules are evaluated | retired | Ruling 78, in spec at "The Process page" (*Checked on the server*) | `applydesk/rules.py:propose` |
| 32a | A dossier has its own table; cells and pairs hang off it | in spec | *architecture* "Cells", "Pairs", "Dossiers" | `applydesk/models.py:Dossier`, GateEntry, OutcomeDecision |
| 32b | A dossier is minted at submit; a draft has none | to fold | *applications* "The lobbies and the applicant's application" (its "Not built here" line is stale; owed at AD4D's close) | `applydesk/dossiers.py:for_application` |
| 33a | The per-card *Shown* / *Not shown* switch goes | in spec | *applications* "The Form page" (*Visibility*) | `applydesk/visibility_grid.py:grid` |
| 33b | *Part* is the one visibility vocabulary | retired | Ruling 79 (views name items) | `applydesk/visibility_grid.py:reader_keys` |
| 34 | Approving any pair approves the dossier's whole set | in spec | *applications* "The Evaluations page" (*Operations*) | `applydesk/pairs.py:edit` |
| 35 | Stage status and what publishing locks, blind review included | in spec | *applications* "The Process page" (*Stage status*), "Details" (*Blind review*) | `applydesk/locks.py:stage_status`, blind_lock |
| 36 | Two gate types: linked, or custom Review Robin session | in spec | *applications* "The Process page" (*Method*) | `applydesk/stages.py:GATE_TYPES`; `applydesk/handoff.py:settings_csv` |
| 37 | Stable gate keys name routes and files | in spec | *applications* "The Process page" (*Keys*), "Extract data" | `applydesk/stages.py:gate_keyed` |
| 38 | Decided is derived; release is per audience with its own time | in spec | *applications* "The Dossiers page" (*Decided*, *Release per audience*) | `applydesk/stages.py:decided`; `applydesk/models.py:OutcomeRelease` |
| 39 | Every panel is generic; no key has a special role | in spec | *applications* "The Panels page" | `pool` and `interviewers` keys only in `applydesk/sample_data.py` |
| 40 | *Results expected* is free text typed on Details, an estimate for applicants | not built | AD3 (exercise configuration) is the nearest stage; none names it. AD2B left it a sample value (`applydesk/guide/archive/segment_AD2B_exercises.md`) | `applydesk/exercises.py:79` sets NOT_SET for every made exercise; shown in `applydesk/templates/applydesk/me/exercise.html:34` and `applydesk/timeline.py:105` |
| 41a | A Closed exercise stays on /me read-only; Archived drops off | in spec | *applications* "The timeline" and "The lobbies and the applicant's application" | `applydesk/participant.py:on_me` |
| 41b | The operator closes the exercise after the last release | not built | AD3 | No close action found in `applydesk/routes_operator.py` |
| 42a | A confidential gate hides names on its page and files | in spec | *applications* "The Evaluations page"; *permissions* "Who reads which dossier item" | `applydesk/handoff.py:confidential`; `applydesk/extract.py:names_by_default` |
| 42b | A confidential gate leaves its evaluators' dossier naming the applicant | to fold | *applications* "The URL map" (*The dossier*) | `applydesk/templates/applydesk/me/dossier.html` redacts on exercise.blind alone |
| 43 | Blind or confidential: Dossier ID is the reviewee key; an alias key extracts | in spec | *applications* "The Evaluations page" (*What is sent*), "Extract data" | `applydesk/handoff.py:reviewee_key`; `applydesk/extract.py:alias_key` |
| 44 | One term, *evaluator*; the root stays *Operator Lobby* | to fold | *applications* "One look across pages" (the root is in spec already) | Only visible *Reviewers* is Review Robin's file name, `applydesk/templates/applydesk/operator/gate_evaluations.html:56` |
| 45a | Withdrawal ends when a gate holding the dossier is sent | retired | Ruling 49 | `applydesk/workflow.py:closed_by` |
| 45b | Withdraw (Outline-amber, confirm); Return to draft per row and ticked | to fold | *applications* "The lobbies and the applicant's application", "The Dossiers page" (both say disabled; owed at AD4D's close) | `applydesk/submissions.py:withdraw`, return_to_draft, return_many; `applydesk/routes_operator.py:dossiers_redraft` |
| 45c | *Generate dossiers* goes | retired | Done; superseded by minting at submit (AD4D) | No such control in any template |
| 46 | *Shown to applicants* is per stage | in spec | *applications* "The Process page" (*Shown to candidates*; per gate in a group) | `applydesk/stages.py:Stage`.shown, Gate.shown |
| 47 | Pills pick many; a segmented control picks one; no other variant | to fold | *applications* "One look across pages" (*Controls*); stated only for Extract's chips today | `.pn-show` and `.seg` in templates/applydesk/ |
| 48a | A gate reverts to draft until it completes | in spec | *applications* "The Evaluations page" (*A gate's Review Robin state*) | `applydesk/rr_store.py`; `applydesk/workflow.py:gate_opened` |
| 48b | An evaluator fill, once made, is never regenerated | retired | Ruling 82. One cell of *applications* "The Evaluations page" still says it: S5 | `applydesk/pairs.py:reconcile` |
| 49 | Withdrawal and Return to draft end when a gate holding the dossier completes | in spec | *applications* "The lobbies and the applicant's application", "The Dossiers page" | `applydesk/workflow.py:closed_by`, withdrawal_closed_by |
| 50 | Checkboxes stay; a consistency sweep comes later | retired | Process, done: rulings 63, 64 and 67; AD1P and AD1R (`applydesk/guide/archive/segment_AD1R_ui_rows.md`). AD-69 and AD-93 went with ruling 79; the plan's first pass lists it as not built | Templates' checkboxes match "One look across pages" (*Controls*) |
| 51a | Ticked rows narrow Approve; a row's buttons sit at its end | in spec | *applications* "The Evaluations page" (*Ticks*) | `applydesk/pairs.py:edit`; `applydesk/templates/applydesk/operator/gate_evaluations.html` |
| 51b | *Discard ticked* | retired | AD2P: each operation saves at once, no *Discard changes* | `applydesk/pairs.py:edit` |
| 52 | Dossiers' columns sort; the information row above the headers | in spec | *applications* "The Dossiers page" (*The header*, *Sorting*) | `applydesk/templates/applydesk/operator/_dossiers.html` |
| 53a | One subject and body per template; paragraphs with a small gap | in spec | *applications* "The Emails page" (*Paragraphs*) | `applydesk/templates/applydesk/operator/_emails.html` |
| 53b | The sent email carries the same gap | not built | AD7 | No sender in the package |
| 54 | Merge tags per email kind, checked; Preview fills them | in spec | *applications* "The Emails page" (*Merge tags*, *Preview*) | `applydesk/workflow.py:EMAIL_FIELDS`, foreign_tags |
| 55a | Set up, Send, Re-send, pulls and link state kept in the tab | retired | Ruling 55's own amendment (2026-12-03, AD2T), then AD6's real calls. Now in *applications* "The Evaluations page" (*The steps are saved on the server*) | `applydesk/rr_store.py:step`, `receive`, `pull`, `conclude` |
| 55b | A sample's gates are answered by a simulated Review Robin on the server | in spec | *applications* "The Evaluations page" (*A sample exercise's gates never call out*); *architecture* "Review Robin" | `applydesk/review_robin.py:transfer`, `pull`; `applydesk/rr_store.py:simulated` |
| 55c | Invite and Remind stay in the tab until they are really sent | in spec | *applications* "The Evaluations page" (*Only Invite and Remind remain in the tab*) | `applydesk/templates/applydesk/operator/_rr_js.html`: `LOG` in `sessionStorage` |
| 55d | Invitations and reminders are emailed | not built | AD7 | `applydesk/templates/applydesk/operator/gate_evaluations.html`: *Send (simulated)*, no route |
| 55e | The bundle is built for real | in spec | *applications* "The Evaluations page" (*What is sent*; *Prepare*) | `applydesk/handoff.py:bundle` |
| 56 | Session name and code derived, editable until opened; taken code refused | in spec | *applications* "The Evaluations page" (*The Review Robin card*; *Refusals*) | `applydesk/handoff.py:session_name`, `session_code`; `applydesk/rr_store.py:step` |
| 57 | *Pull final results* after close concludes the gate; earlier pulls read progress | in spec | *applications* "The Evaluations page" (*A gate's Review Robin state*) | `applydesk/rr_store.py:pull`; `applydesk/results_in.py:fill` |
| 58a | An operator marks a detached gate concluded, on what was last pulled | in spec | *applications* "The Evaluations page" (*Mark concluded*) | `applydesk/rr_store.py:conclude` |
| 58b | A detached gate's results may be entered on Dossiers | conflict | C2 | `applydesk/cells.py:save` writes no result; `applydesk/routes_operator.py:_PULL_SAID` promises it |
| 58c | A detached gate may set up a new session, code `-2` | in spec | *applications* "The Evaluations page" (*A Detached gate sets up a new session*) | `applydesk/rr_store.py:step` |
| 58d | A detached gate is never re-linked to its old session | to fold | *applications* "The Evaluations page" (*Detached*) | `applydesk/rr_store.py:step` offers a new session only |
| 59 | A scratch exercise lives in server memory, per browser | retired | Ruling 74, built by AD2B and AD2G Item 1: *New exercise* makes a stored draft (*applications* "The lobbies and the applicant's application") | `applydesk/exercises.py:make`, `ordinary` |
| 60 | Evaluations shows a gate once saved, before the exercise is published | not built | AD3. The spec states today's opposite: "The Evaluations page", "A draft exercise shows neither" | `applydesk/routes_operator.py:_gate_or_404` 404s a draft |
| 61 | A gate's card on Process links to its Review Robin card | in spec | *applications* "The Process page" (*Its page*; *Set up in Review Robin*) | `applydesk/templates/applydesk/operator/_process_cards.html` |
| 62 | *All* takes a whole panel; Total follows the sources, never flagged | in spec | *applications* "The Process page" (*Evaluators*) | `applydesk/stages.py:sources_of`, `_whole_panel`, `fill` |
| 63 | Every toggle one rounded shape and height; row toggles keep button shape | to fold | *applications* "One look across pages" (only "Extract data" states it now, for its own chips) | `applydesk/templates/applydesk/base.html`: `--tog-h` on `.pn-show`, `.seg`, `.tl-switch`, `.theme-toggle`; `.btn-toggle` apart |
| 64a | One family with Review Robin: palette, uppercase pills, table headers, badges | in spec | *applications* "One look across pages" | `applydesk/tones.py:tone`; `applydesk/templates/applydesk/base.html` |
| 64b | Apply Desk need not match Review Robin exactly | to fold | *applications* "One look across pages" | Dates, chips and toggles differ by design: `applydesk/clock.py`, `applydesk/templates/applydesk/base.html` |
| 64c | A lone setting in a form is a native checkbox | to fold | *applications* "One look across pages" (*Controls* names only *Required* and *Released*) | `applydesk/templates/applydesk/operator/_form_cards.html`: *Required* checkbox |
| 64d | Primary first, for the page's one affirmative act; Save is Secondary | conflict | C4; otherwise to fold into *applications* "One look across pages" (*Buttons*) | Secondary in `applydesk/templates/applydesk/operator/_process.html`, `applydesk/templates/applydesk/operator/_form.html`, `applydesk/templates/applydesk/operator/_panels.html`, `applydesk/templates/applydesk/operator/_emails.html`; Primary in `applydesk/templates/applydesk/operator/_visibility.html` |
| 64e | *Upload CSV* / *Download CSV*; ISO dates on operator pages | in spec | *applications* "One look across pages" (*Controls*; *Dates*) | `applydesk/clock.py:stamp` |
| 64f | A dossier has an operator page | in spec | *applications* "The Dossiers page" (*A dossier's operator page*) | `applydesk/templates/applydesk/operator/dossier.html` |
| 65 | Process, gate page and Emails link both ways; the gate card's layout | in spec | *applications* "The Process page" (*Links in*; *Its page*), "The Evaluations page" (*The Review Robin card*), "The Emails page" | `applydesk/templates/applydesk/operator/gate_evaluations.html`; `applydesk/workflow.py:email_anchor` |
| 66a | A gate's own window, else its stage's, is what Review Robin receives | in spec | *applications* "The Process page" (*Dates are typed*; *What Review Robin receives*) | `applydesk/stages.py:window`; `applydesk/handoff.py:settings_csv` |
| 66b | Any gate may carry its own dates | retired | AD2Z (2026-11-29): only a gate in a group; a lone gate's window is its stage's | `applydesk/stages.py:window` |
| 67a | *String* stays the field type's name | in spec | *applications* "The Form page" (types table) | `applydesk/templates/applydesk/operator/_form_cards.html` |
| 67b | The switcher keeps *All applications* | in spec | *applications* "The URL map" (*The chrome*) | `applydesk/templates/applydesk/base.html` |
| 67c | Form's *Shown* control waits for ruling 33's parts | retired | Ruling 79, built in AD2V, which dropped the control | `applydesk/visibility.py`; no `shown` on `FormCard` in `applydesk/models.py` |
| 67d | Extract says how `panels.csv` differs from Panels' own CSV | in spec | *applications* "Extract data" (*Setup CSVs*) | `applydesk/templates/applydesk/operator/_extract.html` |
| 68a | A dossier holds every form section, gate result and outcome | to fold | The new data-and-visibility spec (from `applydesk/docs/data_and_visibility_model.md`), what a dossier is | `applydesk/visibility_grid.py:grid` |
| 68b | Each item carries its own grants, set on Form and Process | retired | Ruling 79: views, set on one Visibility page | `applydesk/visibility.py:save` |
| 68c | Operators see every item | in spec | *permissions* "Who reads which dossier item" | `applydesk/routes_me.py:_admitted` |
| 69a | The store is the one source of truth, holding everything collected and derived | to fold | The new data-and-visibility spec | `applydesk/models.py`: `Application`, `GateResultValue`, `OutcomeDecision`, `Pair` |
| 69b | The dossier holds what is read on screen, as the views say | to fold | The new data-and-visibility spec | `applydesk/visibility_grid.py:reader_keys`, `candidate_view` |
| 69c | Extraction is for operators and may carry more than any view shows | in spec | *applications* "Extract data" (*The route*: the files are the operator's, visibility governs only applicants and evaluators) | `applydesk/extract.py:applications` reads no view |
| 69d | Extraction follows the dossier by default | not built | No stage. It depends on the in-dossier switch (71c, C3); every form answer is extracted | `applydesk/extract.py:applications`, `all_zip` |
| 70a | Extraction has two primary modes: following dossiers, following the process | not built | No stage. the data model draft §4 says the cards are only nearer one or the other | `applydesk/extract.py:applications`, `gate`, `outcomes`, `setup` |
| 70b | An operator entry is either a dossier item or store-only | conflict | C3 | `applydesk/visibility_grid.py:grid` makes every entry and reason an item |
| 70c | *Candidate* is whom a dossier is about; *applicant*, one who submitted a Form | to fold | The new data-and-visibility spec | `applydesk/models.py`: `Candidate`, `Application`, joined by `Dossier` |
| 70d | A photo is subject to visibility like any item | in spec | *applications* "The Visibility page" (*Rows*; *An evaluator*) | `applydesk/extract.py:viewed_answers` |
| 71a | The audience is *Candidate*, not *Applicant* | in spec | *applications* "The Visibility page" (*Columns*); *permissions* "4. Participants". The observers paragraph there still lists ruling 68's three audiences; correct it when folding | `applydesk/visibility_grid.py:grid` |
| 71b | A photo follows its views in a blind exercise too | in spec | *applications* "The Visibility page" (*Blind and Confidential are unchanged*) | `applydesk/extract.py:viewed_answers` |
| 71c | Whether a field goes into the dossier is set on the field | conflict | C3 | No such column in `applydesk/models.py`: `FormCard`, `DossierField`, `GateResult`, `Outcome` hold at most `ceiling` |
| 71d | A dossier item is meant to be seen: at least one view | in spec | *applications* "The Visibility page" (*Seen by no one but operators*, a flag, not a refusal) | `applydesk/visibility_grid.py:unseen` |
| 72a | Operators set only outcomes by hand, never a gate's results | in spec | *applications* "The Dossiers page" (*What is kept*); *architecture* "Cells". Two other passages contradict it: C2 | `applydesk/cells.py:save` |
| 72b | A manual gate, whose result an operator enters, may come later | not built | No stage (the roadmap's Later) | `applydesk/stages.py:GATE_TYPES` has the two Review Robin types only |
| 72c | Review Robin gives no visibility grants; who sees what is Apply Desk's | to fold | The new data-and-visibility spec | `applydesk/handoff.py:settings_csv` (its docstring: "Never observers, release…"); `applydesk/visibility.py:save` |
| 73a | Owners are operators; only an Owner adds, removes or hands over; maker owns | in spec | *permissions* "3. Exercise roles" | `applydesk/operators.py:add_operator`, `remove_operator`, `transfer`, `create_exercise` |
| 73b | One Owner, replaced only by handover | retired | Author, 2026-11-22 (AD2O): one or more Owners; *permissions* "The ownership moves" | `applydesk/operators.py:make_owner`, `demote_owner` |
| 73c | The platform super-admin reaches every exercise | retired | AD2M (2026-11-22): they adopt an exercise first; *permissions* "5. What each kind of account may do" | `applydesk/operators.py:can_operate`, `adopt` |
| 73d | People bound by tenant and object ID; email-only people wait pending | in spec | *architecture* "Binding" | `applydesk/people.py:resolve`, `pending`, `from_directory` |
| 74a | AD2 is a series, its database checkable on localhost | retired | Process, done: the series ran (`applydesk/guide/ad2_series.md`); nothing for a spec | `applydesk/seed.py:main` |
| 74b | Samples are seeded on localhost and in tests, never production | in spec | *architecture* "Package layout" (`seed.py`: refused unless `APP_ENV=local`) and "The seed" | `applydesk/seed.py:seed` raises `SeedRefused`; pages list only granted exercises, `applydesk/gate.py:operates` |
| 74c | The sample data itself is off production | not built | No stage: `applydesk/guide/todo_master.md` "Follow-ups from closed plans" (*Loading at scale*) | `applydesk/sample_data.py:exercises` always appends `EXERCISES` |
| 74d | A scratch exercise becomes a draft in the database | in spec | *applications* "The lobbies and the applicant's application" (Ordinary exercises) | `applydesk/exercises.py:make` |
| 74e | A save names its starting revision; refused if a newer one exists | in spec | *architecture* "Exercises" (*Revision*), and each store's section | `applydesk/exercises.py:save_details`; `applydesk/process_store.py:save` |
| 74f | Audit uses Review Robin's envelope, copied | in spec | *architecture* "Audit" | `applydesk/audit.py:write_event`, `EVENT_SCHEMAS` |
| 74g | Nothing is hard-deleted | in spec | *architecture* "Exercises", "Process", "Form", "Emails". Its exceptions are stated where they occur: cleared cells ("Cells"), replaced sources and weights, replaced pictures ("Photo answers") | `applydesk/exercises.py:delete`; `applydesk/cells.py:save` |
| 74h | Retention of applicants' data comes after AD7 | not built | After AD7 | No retention code found in `applydesk/` |
| 74i | Versions are stored | in spec | *architecture* "Form" (*freeze*) | `applydesk/form_store.py:freeze` |
| 74j | What a published exercise fixes is settled later (G2) | retired | Ruling 35 settled it, stage by stage: *applications* "The Process page" (*Stage status*). Which changes are announced stays open: K1 | `applydesk/locks.py:publish_problems`, `item_lock` |
| 75a | Adding a person searches people on record, then the directory | in spec | *applications* "One look across pages" (*find people* box), "The Process page" (*Search*) | `applydesk/directory.py:search` |
| 75b | The same search in *+New panel…*'s members box | not built | No stage: "The Panels page" says deferred | `applydesk/templates/applydesk/operator/_panel_pick_js.html:directory` reads the sample institution |
| 75c | Operators come from an allowlist; Owners add only from it | in spec | *permissions* "2. Workspace roles", "8. Guards". Amended by AD2M: Admins keep the list too | `applydesk/operators.py:admit`, `keeps_the_list`, `add_operator` |
| 76 | *Open form* and *Close form* are Home's next step, not Process's | in spec | *applications* "The form's state" | `applydesk/workflow.py:form_action`; `applydesk/routes_operator.py:form_move` |
| 77a | A hand-kept list of people, by search or CSV, one per exercise | in spec | *applications* "The Process page" (*The Create dossiers item*) | `applydesk/candidates.py:add`, `read_csv`; `applydesk/stages.py:problems` |
| 77b | The list can be an *Invitation only* form's roster | in spec | *applications* "The Process page" (*Who may apply: Dossiers*), in ruling 84's words | `applydesk/eligibility.py:may_apply`, `from_dossiers` |
| 77c | It may share a stage with the form or gates | retired | AD2Z (2026-11-29): one item a stage, and it is the first | `applydesk/stages.py:problems`, `mixed` |
| 78 | Rules are evaluated by one server-side service only | in spec | *applications* "The Process page" (*Checked on the server*) | `applydesk/rules.py:propose`; `applydesk/stages.py:rule_problems` |
| 79a | A view per gate × panel, assigned evaluators and whole panel apart | retired | Author, 2026-12-10 (AD2V): one view per gate; *applications* "The Visibility page" (*Columns*) | `applydesk/visibility_grid.py:grid` |
| 79b | A gate's view lasts its review window, unless an outcome reopens it | in spec | *permissions* "Who reads which dossier item" | `applydesk/evaluators.py:access`, `OPEN_STATES` |
| 79c | Each outcome continues, adds to or resets what audiences see, from release | in spec | *applications* "The Visibility page" (*Columns*; *Who reads what*) | `applydesk/visibility.py:current`; `applydesk/visibility_grid.py:opened_again` |
| 79d | A candidate always sees their own submitted form | in spec | *permissions* "Who reads which dossier item" | `applydesk/routes_me.py`; `applydesk/participant.py:owns` |
| 79e | New items start hidden; an item no view shows is flagged | in spec | *applications* "The Visibility page" (*Seen by no one but operators*) | `applydesk/visibility_grid.py:unseen` |
| 79f | Each field keeps its in-the-dossier switch | conflict | C3 | As 71c |
| 79g | A field's ceiling, which no view may pass | in spec | *applications* "The Visibility page" (*Ceilings*) | `applydesk/visibility.py:CEILINGS`, `save` |
| 79h | Operators see every item | in spec | *permissions* "Who reads which dossier item" | `applydesk/routes_me.py:_admitted` |
| 80a | Set up in Review Robin first, then *Send rosters* when *Ready* | in spec | *applications* "The Evaluations page" (*Set up in Review Robin*) | `applydesk/rr_store.py:step`; `applydesk/workflow.py:gate_readiness` |
| 80b | A removed gate's empty draft is discarded in Review Robin | in spec | *applications* "The Process page" (*Removing a gate set up in Review Robin*) | `applydesk/rr_store.py:discards` |
| 80c | *Set up* also on Process; *Open* links by session code | in spec | *applications* "The Process page" (*Set up in Review Robin*) | `applydesk/templates/applydesk/operator/_process.html`: `data-rr-by-code` |
| 80d | *Open* goes to the stored `session_home_url` | retired | Ruling 80's own amendment (2026-11-25): by code. The column is still written, but the link does not read it | `applydesk/routes_operator.py` (by-code link); `applydesk/models.py:GateTransfer` |
| 81a | A dossier is its own record, with or without an application | in spec | *architecture* "The database" (`dossier` table) | `applydesk/models.py:Dossier` |
| 81b | From a form, minted at submit or at close, the operator's choice | retired | AD4-1: at submit, no setting | `applydesk/submissions.py:submit` |
| 81c | A draft application has no dossier | in spec | *applications* "The Dossiers page". Exception to add: a submission returned to draft keeps its dossier (fold AD4-3) | `applydesk/dossiers.py:for_application` |
| 81d | Candidates' dossiers are minted at publish and on each later add | in spec | *applications* "The Process page" (*Dossiers*); *architecture* "Dossiers" | `applydesk/dossiers.py:sync_candidates` |
| 81e | Candidates' search and CSV replace *Create dossiers* and *Add dossiers* | in spec | *applications* "The Process page" (*The Create dossiers item*; the item later took that name) | `applydesk/candidates.py:add_many`, `read_csv` |
| 81f | Candidates feed gates only when the timeline holds no form | retired | Ruling 83: when it is the first item | `applydesk/dossiers.py:feeds_gates` |
| 82 | A change recomputes only touched pairs; approved or edited flagged; none after opening | in spec | *architecture* "Pairs" | `applydesk/pairs.py:reconcile` |
| 83a | The item is renamed; each entry is one dossier with a title | in spec | *applications* "The Process page" (*The Create dossiers item*). The name is now *Create dossiers* (amended 2026-11-27) | `applydesk/candidates.py:add` |
| 83b | The first item is a Form or Create dossiers, and it makes dossiers | in spec | *applications* "The Process page" (*A stage holds one item*). One line there denies that it feeds gates: S6 | `applydesk/timeline_checks.py:check`; `applydesk/dossiers.py:form_first`, `feeds_gates` |
| 83c | A later Form writes to existing dossiers, never makes one | not built | AD4F | `applydesk/dossiers.py:for_application` makes none, and nothing links the submission; `applydesk/models.py:Application` has no dossier link |
| 83d | A later Form admits only people on the roster | in spec | *applications* "The Process page" (*A Form after it invites from these dossiers*) | `applydesk/eligibility.py:may_apply`, `from_dossiers` |
| 83e | A later Form's entry rule over the roster | not built | AD4F, which keeps the default (every live dossier) and plans no editable rule | `applydesk/eligibility.py:may_apply` |
| 83f | *Invitation only* stops being a setting; a first Form is open | retired | Ruling 84: *Who may apply* offers *Invitees* | `applydesk/exercises.py:set_eligibility` |
| 83g | The item that makes dossiers sets the most per person | retired | Author, 2026-11-27: the Form's alone; *applications* "The Process page" (*No most per person*) | `applydesk/candidates.py:set_per_person` |
| 83h | Errors: first item is neither; Create dossiers not first | in spec | *applications* "The Process page"; *architecture* "Dossiers" | `applydesk/timeline_checks.py:NO_FIRST_ITEM`, `POPULATE_NOT_FIRST` |
| 83i | Error: a later Form has no entry rule | retired | Ruling 83's amendment (2026-11-27): it defaults to every dossier | No such check in `applydesk/timeline_checks.py` |
| 83j | Warnings: Create dossiers has no entries; no outcome follows the last gate | to fold | *applications* "The Process page", after the stage-shape rules | `applydesk/timeline_checks.py:NO_ENTRIES`, `NO_LAST_OUTCOME` |
| 83k | *+Create dossiers* is not offered once a Form exists | retired | Ruling 84's amendment (2026-11-30): refused only after the Form | `applydesk/stages.py:problems` |
| 84a | Three ways in; *Who may apply*: *Anyone signed in*, *Invitees*, *Dossiers* | in spec | *applications* "The Process page" (*Who may apply*) | `applydesk/eligibility.py:may_apply`; `applydesk/exercises.py:set_eligibility` |
| 84b | An invitee's dossiers are made only as they submit, up to a maximum | in spec | *applications* "The Process page" (*Invitees*) | `applydesk/submissions.py:submit`, `_at_most` |
| 84c | Details' *Who may apply* is retired | in spec | *applications* "Details" | `applydesk/templates/applydesk/operator/_details.html` |
| 84d | Until a Form or Create dossiers exists, only those two are offered | in spec | *applications* "The Process page" (*The Kind dropdown*) | `applydesk/stages.py:problems`; `applydesk/templates/applydesk/operator/_process.html` |
| 84e | Grips reorder a stage's items | retired | AD2Z (one item a stage): only gates in a group reorder; "The Process page" (*Gates reorder within their group*) | `applydesk/process_store.py:_reorders` |
| 84f | A later Form's submissions join the dossiers made | not built | AD4F | As 83c |
| 84g | A blank first stage before a Form may take Create dossiers | in spec | *applications* "The Process page" (*A stage holds one item*; *The Kind dropdown*) | `applydesk/stages.py:problems` |
| 85a | Photos and scans are kept, withdrawn or not, while the exercise lives | to fold | *architecture* "Photo answers" (it states only the unbuilt deletion) | `applydesk/submissions.py:withdraw` leaves pictures; `applydesk/photos.py:remove` takes a draft's only |
| 85b | They are deleted when the exercise is archived | not built | AD3; *architecture* "Photo answers" already says so | `applydesk/exercises.py:archive` deletes nothing |
| AD4-1a | A submission creates its dossier at submit | to fold | *applications* "The lobbies and the applicant's application" (*Applying*, *Submit*); *architecture* "Dossiers" | `applydesk/submissions.py:submit`; `applydesk/dossiers.py:for_application` |
| AD4-1b | It writes to the dossier Create dossiers already made, if any | not built | AD4F | As 83c |
| AD4-2 | A withdrawn submission frees a place under *Max dossiers per person* | to fold | Same heading (*Applying*). The User Lobby states only when it offers a start | `applydesk/submissions.py:held`, `_at_most` |
| AD4-3 | Each application is a new record; a withdrawn one is never reopened | to fold | Same heading (*Applying*) | `applydesk/submissions.py:start`, `withdraw`, `return_to_draft` |
| AD4-4 | Apply Desk keeps its own form engine, not a shared package (G1); deviations from Review Robin's field rules are recorded where they occur | to fold | *architecture* "Form" | `applydesk/form_store.py` imports only `applydesk` modules |
| AD4-5 | Build order: the Form's submit first, then Create dossiers | retired | Process, followed: AD4B to AD4D's build, then AD4G; AD4F remains. Nothing for a spec | `applydesk/guide/ad4_series.md` |
| AD4-6 | Create dossiers carries its own typed fields, filled by its CSV | in spec | *applications* "The Process page" (*Dossier fields*). AD4G narrowed the types: no Photo or Select people | `applydesk/dossier_fields.py:save`; `applydesk/candidates.py:read_csv` |
| AD4-7a | A Form question links to a dossier field: pre-fill, or show only | in spec | *applications* "The Form page" (*From the dossier*) | `applydesk/dossier_fields.py:prefill_problems` |
| AD4-7b | The form draws the value; a pre-filled answer overwrites the field | not built | AD4F; "The Form page" already says so | `applydesk/templates/applydesk/me/_answer_form.html` reads no `prefill` |
| AD4-8 | A person with several dossiers picks which one to write to | not built | AD4F | `applydesk/submissions.py:start` takes no dossier |

## Sentences to fold

Drafts for rungs 2 to 4, checked again when written. "New spec" is rung 2's.

- **1b**, *applications* "The Evaluations page": "Every gate is assessed in Review Robin. Apply Desk has no assessment instrument or scoring page of its own, and no import of assessors' scores."
- **4c**, *permissions* "Who reads which dossier item": "To Review Robin a gate's evaluators are ordinary reviewers. It holds no Apply Desk permission: being a reviewer there opens no dossier here."
- **13h**, *applications* "The Process page", *Combined results*: "The combined result is the weighted average of the gates' results. A gate the dossier was not entered into is left out and the other weights are rescaled; a gate it was entered into with no result yet, or whose entry is undecided, leaves the combined result blank (`stages.combined`)."
- **15i**, *applications* "The Process page", after the stage's shape: "An outcome is optional. A timeline whose last gate no outcome follows is warned about on the Outline, and still publishes."
- **15m**, *applications* "The Process page", beside `workflow.steps`: "Setting up and closing are the exercise's state, not stages: neither has a stage card, and *Close and archive* is a step after the last stage."
- **17b**, *applications* "The registry entry": "The name is *Apply Desk*, two words, on every page, title and spec. The URL, the package and every identifier are `applydesk`. New prose writes *Apply Desk*; an older *ApplyDesk* is corrected when its line is edited."
- **24h**, *applications* "The Evaluations page": "A Ready gate may be sent before its stage's dates; the dates are not checked at *Send*."
- **24k**, *applications* "The Evaluations page": "After *Send*, the operator checks and prepares the session in Review Robin. A gate with dates sends its window, so a prepared session activates at the window's start (`spec/handoffs.md`); otherwise the operator activates it there. Apply Desk never activates it, and learns its state from a pull." (The scheduled activation is read from `spec/handoffs.md` line 103 and `handoff.py:settings_csv`, not run.)
- **25d**, *applications* "The URL map", *The dossier*: "The page reads its sources as they stand at each view: a gate result pulled or an outcome decided since shows at the next load, where a view names it. Nothing is frozen when a gate is sent."
- **32b**, *applications* "The lobbies and the applicant's application", replacing "Not built here: the per-person maximum and the dossier written at submit, and *Withdraw*": "Submitting writes the application's dossier, with its own ID, where the Form is the exercise's first item (`dossiers.for_application`). A draft has none. An application returned to draft and submitted again keeps the dossier it had." AD4D's close should also cover the maximum there.
- **42b**, *applications* "The URL map", *The dossier*, after the blind sentence: "A confidential gate does not redact it: the gate hides names on its own page and files, and its evaluators' dossier still names the applicant."
- **44**, *applications* "One look across pages": "A person who evaluates at a gate is an *evaluator* on every page, the operator's and the applicant's. *Reviewers* and *reviewees* appear only as the names of Review Robin's files." The Visibility page's "released to reviewers" (lines 1924 and 1926) becomes "released to evaluators"; the stored audience value stays `reviewers`.
- **45b**, two places in *applications*:
  - "The lobbies and the applicant's application", replacing "(Outline-amber, disabled until AD4D)": "*Withdraw* (Outline-amber) opens a confirm with an optional reason of up to 500 characters. Withdrawing keeps the dossier, read as withdrawn, reconciles its gates' pairs as any entry change does, and cannot be undone; the applicant may start a new application while the form is open."
  - "The Dossiers page", replacing "both disabled until AD4": "Each takes a submitted application back to a draft its applicant may edit and submit again while the form is open. It is refused while that applicant holds another draft in the exercise. Of the ticked rows, those that can be returned are, and each refused one says why."
  - "One look across pages" uses "*Withdrawing is not built yet*" as its example of a disabled control; it needs another.
- **47**, *applications* "One look across pages", *Controls*: "Where several may be chosen, each is a `.pn-show` pill; where one is chosen, a `.seg` control. There is no other variant."
- **63** → *applications* "One look across pages": "**Toggles** share one shape: rounded sides at one height, `--tog-h`, for a pill (`.pn-show`), a segmented choice (`.seg`) and a switch (`.tl-switch`, `.theme-toggle`) alike. An on/off toggle in a row of buttons, as *All* among a source's controls, keeps the button's shape (`.btn-toggle`)."
- **64b** → same heading, its first sentence: "Apply Desk's pages share Review Robin's look and vocabulary (`spec/ui_elements.md`), so the two read as one family; they need not match exactly, and a difference is stated here."
- **64c** → same heading, *Controls*: "A lone on/off setting in a form is a native checkbox."
- **64d** (once C4 is settled) → same heading, *Buttons*: "Primary comes first in its row and is kept for the page's one affirmative act; a page's *Save* is Secondary, but for Manage panels'."
- **68a** → new spec, what a dossier is: "A dossier holds every section of the submitted form, when there is one, its dossier fields, every gate's entry and results, and every outcome's value and reason."
- **69a** → new spec: "The database is the one source of truth. It keeps everything collected (applications, dossier fields, operators' entries) and derived (gate results, outcomes), whoever may see it. Evaluators' own answers stay in Review Robin; Apply Desk keeps the results drawn from them."
- **69b** → new spec: "The dossier is what is read on screen. Evaluators and candidates read the items their views name; operators read all of it."
- **70c** → new spec: "A *candidate* is the person a dossier is about. An *applicant* is a candidate who submitted through a Form; a candidate on Create dossiers need not be one."
- **72c** → new spec: "Who sees what is decided in Apply Desk alone. Review Robin is sent no visibility setting, observer or release, and gives no access to a dossier."
- **83j** → *applications* "The Process page", after the stage-shape rules: "The Outline also warns, without blocking publication, when Create dossiers has no one on it, and when no outcome follows the last gate, since its results then decide nothing."
- **85a** → *architecture* "Photo answers": "A submitted application's pictures are kept while its exercise lives, withdrawn or not. Only a draft's may be replaced or removed."
- **AD4-1a** → *applications* "The lobbies and the applicant's application", *Applying*, *Submit*, replacing "Not built here": "Where the Form is the first item, submitting makes the application's dossier in the same transaction, with an ID of its own (`dossiers.for_application`); there is no setting to make it later. An application that already holds one keeps it." In *architecture* "Dossiers": "`for_application` makes a submission's dossier at submit, audited `dossier.created`." Leave the later Form out: it makes no dossier, and joining one is AD4F's.
- **AD4-2** → same *Applying* heading: "A person may hold as many submitted applications as *Max dossiers per person* allows (one when unset). *Start* and *Submit* both refuse one more (`at_most`). A withdrawn application does not count, so withdrawing frees a place while the form is open."
- **AD4-3** → same *Applying* heading: "Each application is a new record with its own answers and dossier; starting another leaves earlier ones as they were. A withdrawn application is never reopened, and its dossier is kept. An operator's *Return to draft* is different: the same application becomes a draft again and keeps its dossier and ID."
- **AD4-4** → *architecture* "Form": "The form engine is Apply Desk's own, not a package shared with Review Robin; where a field rule differs from Review Robin's, the section stating the rule says so."
- **58d** → *applications* "The Evaluations page", *Detached*: "A detached gate is not linked again to the session it left."

## The data model draft's stale spots

For rung 2.

Lines are of `applydesk/docs/data_and_visibility_model.md`.

| # | Line and quote | Correct statement | Evidence |
|---|---|---|---|
| 1 | l.3 "It becomes a spec … once the store is built: AD2 for the tables, AD4 for the form, AD5 for dossiers. Until then the rulings … are the authority." | All three are built; AD2R makes it a spec, and the specs become the authority | `models.py`, `submissions.py`, `evaluators.py`; `applydesk/guide/segment_AD2R_fold_rulings.md` |
| 2 | l.9 "Evaluators answer in Review Robin, and Apply Desk pulls the answers back"; l.42 "**Evaluators' responses**, pulled from Review Robin" | The final pull carries the answers, but only each gate's derived results are stored; the answers are discarded | `results_in.py:fill`, `models.py:GateResultValue`; `extract.py:_answer` |
| 3 | l.16 "Everything collected or derived is kept here"; l.21 "Everything goes into the store"; l.27 "Every value is kept" | Not evaluators' answers (row 2), nor a submitted answer or outcome value once overwritten | `results_in.py:fill`, `submissions.py:save`, `cells.py:save` |
| 4 | l.22 "each item marked at setup with who sees it and from when" | Items carry no audience or start; each gate's and outcome's view names items (ruling 79) | `models.py:ViewItem`, `ViewMode`; `visibility.py:gate_view`, `current` |
| 5 | l.18 "By default the dossier's content"; l.23 "Extraction follows the dossier by default" | Extraction ignores the views: `applications.csv` carries every question and dossier field | `extract.py:applications`, `application_header` |
| 6 | l.29 "Pairs and cells hang off it as built; results, parts and the alias key will" | Results do too; parts are retired (ruling 79); the alias key is a file made on request, not stored | `models.py:GateResultValue.dossier_id`; `extract.py:alias_key` |
| 7 | l.29 "it is to be minted at submit or at the form's close, the operator's choice … (AD4; until then the only form dossiers are the samples' …)" | Minted at submit, with no choice, where the Form is first; kept through a return to draft | `dossiers.py:for_application`; `applydesk/guide/ad4_series.md` |
| 8 | l.34 "writes to the dossiers already made (AD4's entry rule; until then nothing joins them)" | Still not built, but it is AD4F's: the applicant picks the dossier at *Start*, and the entry rule is only the default (2026-12-08) | `dossiers.py:for_application` (returns None); `applydesk/guide/segment_AD4F_later_form.md` |
| 9 | l.36 "a CSV gives one entry a row, with an optional title" | The CSV also fills dossier fields, and *Upsert* or *Replace* matches entries by address and title | `dossier_upload.py:preview`, `apply` |
| 10 | l.40 "A dossier made this way has no page of its own yet (AD2V)" | Operators have its page (AD4G); evaluators do not, and that is AD4F's | `routes_operator.py:operator_dossier`; `evaluators.py:_paired` |
| 11 | l.50 "a gate *detached* there is concluded by hand (ruling 58)" | Or it sets up a new Review Robin session, pairs and results kept (ruling 58, amended 2026-12-14) | `models.py:Gate.rr_round`; `rr_store.py` |
| 12 | l.56 "either a dossier item, with grants like the rest, or store-only. Both kinds exist" | Grants are gone (ruling 79). Dossier fields are the built operator-entered item, shown by views; there is no store-only switch | `models.py:DossierField`; `visibility_grid.py:grid` |
| 13 | l.63 "every section of the submitted form …, every gate's results and every outcome" | Items are per question, plus dossier fields, each gate's results and entry, and each outcome's reason; an outcome's value shows by its release | `visibility_grid.py:grid`; `stages.py:released_results` |
| 14 | l.66 "during the gate's review window" | From the gate's send until its results are in, whatever its dates (l.73 has it right) | `evaluators.py:OPEN_STATES` |
| 15 | l.78 "and the application ID otherwise" | A *Create dossiers* dossier has no application, so its Dossier ID is always sent | `handoff.py:reviewee_key`; `stages.py:Dossier.key` |
| 16 | l.80 "only the stages ticked *Shown to applicants* (ruling 46). That is the stage's visibility"; l.119 "per stage" | The control reads *Shown to candidates*, and each gate in a stage has its own | `models.py:Gate.shown`; `timeline.py:_items` |
| 17 | l.86 "**In the dossier or not is set on the field** … Dossier-mode extraction follows that setting" | No such setting was built. A field has a ceiling, and the page flags an item no view shows | `models.py:DossierField.ceiling`; `visibility_grid.py:unseen` |
| 18 | l.87 "**Two primary modes** (ruling 70), and both exist"; l.137 "for the build that stores dossiers" | Extract has six cards by file and no mode; dossiers are stored and the layout question remains | `extract.py:of`; `applydesk/spec/applications.md` "Extract data" |
| 19 | l.96 "**Downloads are to be logged** once the store exists" | The store exists; downloads are still not logged | `routes_operator.py:extract_file`; `audit.py:EVENT_SCHEMAS` |
| 20 | l.97 "**Today** Extract data is built on sample data" | It reads the stored exercise; only the per-pair answers are invented | `extract.py:applications`, `_answers`, `_answer` |
| 21 | l.106 "No uploads in MVP applications: form answers only" | Except a photo question's picture (ruling 12), as l.41 says | `photos.py`; `models.py:ApplicationPhoto` |
| 22 | l.111 "sending a gate freezes what its panel sees" | Deferred (2026-12-09), as l.74 says; evaluators read the dossier as it stands | `routes_me.py:dossier` |
| 23 | l.112 "written in parts …, each with an audience and a from-stage; *Create dossiers* where no form comes first" | Parts, audiences and from-stages are superseded by ruling 79; *Create dossiers* must be the first stage (ruling 83) | `visibility.py`; `timeline_checks.py:check` |
| 24 | l.114 "per dossier part (refined by 68)"; l.121 "Grants per dossier item …, each from a stage; … set on Form and Process" | Both superseded by ruling 79; set on the Visibility page | `visibility.py:save` |
| 25 | l.123 "a photo subject to grants" | Subject to views and its ceiling | `visibility_grid.py:reader_keys`; `routes_me.py:dossier_photo` |
| 26 | l.124 "in-dossier or not is set on each field" | Not built (row 17) | `models.py:DossierField`, `FormCard` |
| 27 | l.126 "minted at submit or form close" | At submit only (row 7) | `dossiers.py:for_application` |
| 28 | l.128 "a later Form adds to existing dossiers through an entry rule (AD4)" | AD4F's, not built; the applicant picks at *Start* (row 8) | `applydesk/guide/segment_AD4F_later_form.md` |
