# Apply Desk — rulings 1 to 85, and what became of each

> **Archived 2026-12-23 (segment AD2R).** The specs in `applydesk/spec/` are the contract; this file is the record behind them. First the disposition of each part, then the rulings word for word, under "Rulings, as written".

**Taken:** 2026-12-23 at `5a5a9b1a8`, by reading the specs and the code; no page was run. **Plan:** `applydesk/guide/archive/segment_AD2R_fold_rulings.md`, which defines the dispositions.

It covers rulings 1–85 (below) and the AD4 series' eight (`applydesk/guide/archive/ad4_series.md`, in file order), split into 292 parts: 191 in the spec, 74 retired, 27 not built. Every *not built* part has a line in `applydesk/guide/todo_master.md`: "Kept, by stage", "Open decisions" or "Follow-ups from closed plans".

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

The destination spec's requirements the app does not meet. K1 to K20 were ruled as written here (author, 2026-12-23); the other rows were already settled or had a stage. The kept ones are in `applydesk/guide/todo_master.md`, "Kept, by stage". File names are under `applydesk/`.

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

## Found on the way

Not this segment's; each needs a code change of its own.

- **Today was fixed at 17 Nov 2026** for every exercise (`applydesk/clock.py`, `FROZEN`), so a real exercise's timeline, stage status and recorded dates were wrong. Fixed 2026-12-23: the samples alone keep the fixed day.
- **Conflict C1,** fixed by #4495.

## The destination spec's gates

| Gate | What it asks | Settled or open | By what / which stage must settle it | Evidence |
|---|---|---|---|---|
| G1 | How far form fields follow Review Robin's; shared package or fork | **Settled** | Applicant forms: AD4 series ruling (2026-11-28), Apply Desk's own engine, deviations recorded as they occur. Assessor instruments: ruling 1 puts them in Review Robin. Branching is deferred (author, 2026-11-12), not open | baseline l.450; `applydesk/guide/archive/ad4_series.md` l.12; `form_store.py`, `handoff.py:settings_csv` |
| G2 | What a published exercise may change; who is told, and how | **Open**, part settled | AD3 decides material against trivial edits, the audience, batching and failures; AD7 sends. Settled: frozen form versions, what publishing locks, audited revert (ruling 35) | baseline l.451; `models.py:FormVersion`, `locks.py:stage_lock`, audit `exercise.stage_reverted`. No announcement code |
| G3 | When review starts; what ends withdrawal; which version a review is of | **Open**, part settled | AD3: the form closing and next stage opening by themselves; closing the exercise. Also open: which version a review binds to (ruling 25's frozen version deferred, 2026-12-09), and whether an old response stands after resubmission. Settled: ruling 35 (stage status), 76 (open/close form), 45 and 49 (withdrawal and return end at *Results in*) | baseline l.452; `submissions.py:is_open`, `workflow.py:withdrawal_closed_by`, `submissions.py:return_to_draft` |
| G4 | Whether a withdrawn application uses the allowance; reuse of the record; races | **Settled** | AD4 series ruling (2026-11-28): it frees its place, and each application is a new record. AD4D is built and awaits only its browser check | baseline l.453; `submissions.py:held`, `_at_most`, `_lock` |
| G5 | Who sends, with whose permission; retries, audience, limits | **Open**, narrower than todo says | AD7. IT's half is answered: application `Mail.Send` on one notifications mailbox was granted 2026-12-04 and the host has a sender. todo's "Unattended send (AD7)" still calls it an open IT question. Left to rule: which mail goes from the operator and which from the mailbox, retries, reminders | baseline l.454; `cordware/app_mail.py`, `cordware/graph.py:mailer_for`, `guide/todo_master.md` (item 14G). Nothing in `applydesk/` calls either sender |
| G6 | CSV formats, bad rows, assignment merging, duplicates | **Settled** | AD2E (panels), AD4G (a file with a bad row is refused whole), rulings 27 and 82 (pairs). Assessor assignment by CSV is retired by rulings 1 and 27 | baseline l.455; `dossier_upload.py:BadRows`, `panels_store.py`, `pairs.py:reconcile` |
| G7 | Embargo time and zone; correcting or withdrawing a release | **Open**, part settled | AD7. Settled and built: release per audience, dated and withdrawable (ruling 38), blocked while its emails are owed | baseline l.456; `models.py:OutcomeRelease`, `cells.py:save`, `locks.py:release_lock`. No embargo or publication-time column |
| G8 | Revoking an invitation once an application exists; storage, scanning, retention | **Open**, part settled | Storage: Later, with IT. Retention: photos ruled (85, deletion due in AD3), the rest after AD7 (ruling 74). Revocation is built and in the spec, but no ruling records it: a removed invitee's draft can be read, not saved or submitted; a submitted application stays | baseline l.457; `submissions.py:_allowed`, `eligibility.py:may_apply`, `models.py:ApplicationPhoto`; `applydesk/spec/permissions.md` §4 |

## What became of each

*applications*, *architecture* and *permissions* are the files of `applydesk/spec/`. The evidence names files of `applydesk/`.

| Ruling | What it decides | Disposition | Where, or by what | Evidence |
|---|---|---|---|---|
| 1a | Assessment runs in Review Robin: rosters pushed, results pulled back | in spec | *applications* "The Evaluations page" | `rr_store.py:step`, `rr_store.py:pull`, `results_in.py:fill` |
| 1b | No native assessor instruments, engine or assessor CSV import | in spec | *applications* "The Evaluations page" | `stages.py:GATE_TYPES` (Review Robin types only) |
| 2 | Referees native to Apply Desk, set aside until Blob storage | not built | Later (G8) | no referee table or route; spec says only "Referees are not a source." |
| 3a | Applications hold form answers only; a photo is the one upload | in spec | *applications* "The Form page"; *architecture* "Photo answers" | `photos.py:keep`, `submissions.py:submit` |
| 3b | Attachments come with Blob storage | not built | Later (G8) | no file question type |
| 4a | Apply Desk keeps the roster of evaluators | in spec | *applications* "The Panels page" | `panels_store.py:save` |
| 4b | Apply Desk decides what each evaluator may view | in spec | *permissions* "Who reads which dossier item" | `evaluators.py:access` |
| 4c | To Review Robin they are ordinary reviewers; it holds no authorization | in spec | *permissions* "Who reads which dossier item" | `handoff.py:reviewers_csv` (no tags), `evaluators.py:access` |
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
| 13h | Weighted average; a gate not entered drops out, rest re-weighted | in spec | *applications* "The Process page" (*Combined results*) | `stages.py:combined`, `rules.py:combined` |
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
| 15i | An outcome is optional | in spec | *applications* "The Process page" | `timeline_checks.py:NO_LAST_OUTCOME` (a warning, never blocks) |
| 15j | One application in parts across several form stages, each stage naming its form, with a status per part | not built | No stage: todo_master "Open decisions" (Applications in parts) | `stages.py:problems` refuses a second form; `models.py:Application` holds one state |
| 15k | The sample's four stages | retired | Ruling 30 | `sample_data.py` |
| 15l | Current stage worked out from the next step, not stored | in spec | *applications* "The Process page" | `workflow.py:current_stage` |
| 15m | Setup and Close are the exercise's state, not stages | in spec | *applications* "The Process page" | `workflow.py:steps` (group *Close*), `locks.py:exercise_status` |
| 15n | Process is stage cards; the last cannot be deleted | in spec | *applications* "The Process page" | `templates/applydesk/operator/_process_cards.html` |
| 15o | A new exercise's one card offers the form and an outcome | retired | Ruling 83. *applications* "The lobbies and the applicant's application" still says it: S1 | `stages.py:plan_of` |
| 16a | Process ticks whom to email; Emails lists each template owed | in spec | *applications* "The Emails page" | `workflow.py:emails`, `email_store.py:save_sends` |
| 16b | An outcome with an owed email is not ready to release | in spec | *applications* "The Process page" (*Emails*) | `locks.py:release_lock` |
| 16c | *Update timeline* tick per audience | not built | AD7 (AD-09). *applications* "The Process page" presents it as working: S2 | `process_save.py` (tick not read) |
| 16d | The label *Panel evaluators* | retired | Ruling 44 (*Evaluators*) | `workflow.py:Email` |
| 17a | The name is *Apply Desk* on every page and title | in spec | *applications* "The registry entry" | `web.py:APP_NAME` |
| 17b | Identifiers stay `applydesk`; new prose writes *Apply Desk* | in spec | *applications* "The registry entry" | `web.py:APP_NAME`; old form left in comments only (`ids.py`, `main.py`) |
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
| 24r | A gate with no result is such a problem | not built | todo_master "Kept, by stage", small (C5) | `locks.py:publish_problems` does not name it; `workflow.py:gate_readiness` does |
| 24d | Open, then close the form; no-form exercise loads candidates | in spec | *applications* "The form's state", "The Process page" | `workflow.py:form_action` |
| 24e | Dossiers made at submit or close, the operator's choice | retired | `applydesk/guide/archive/ad4_series.md` (author, 2026-11-28): at submit. Spec line due at AD4D's close | `dossiers.py:for_application`, `submissions.py:submit` |
| 24f | Who enters is decided on Dossiers, every row decided | in spec | *applications* "The Dossiers page" | `workflow.py:gate_readiness` |
| 24g | What makes a gate Ready | in spec | *applications* "The Process page" ("exercise published" is now its stage, ruling 35) | `workflow.py:gate_readiness` |
| 24h | A gate may be sent before its stage's dates | in spec | *applications* "The Evaluations page" | `workflow.py:gate_readiness`, `rr_store.py:step` (no date check) |
| 24i | Bundle shown first: name, code, reviewers, reviewees, prescribed field keys | in spec | *applications* "The Evaluations page" | `handoff.py:bundle` |
| 24j | Operator builds the instrument by hand in Review Robin | retired | Rulings 26, 28, 36, 80 (settings are sent) | `handoff.py:settings_csv` |
| 24k | Operator prepares the session in Review Robin; activating is Review Robin's | in spec | *applications* "The Evaluations page" | `rr_store.py:pull`, `rr_store.py:LIFECYCLE` (state only read) |
| 24q | Operator sets assignments and the schedule in Review Robin | retired | Ruling 27 (pairs are sent) and segment AD6 (the window is sent) | `handoff.py:relationships_csv`, `handoff.py:settings_csv` (`scheduled_activate_at`, `deadline`) |
| 24l | Operator invites in Review Robin | retired | Ruling 55; Apply Desk's sending is AD7 | no sender in `applydesk/` |
| 24m | Re-send until the session opens, then change in Review Robin | in spec | *applications* "The Evaluations page" | `rr_store.py:step`, `workflow.py:gate_opened` |
| 24n | Results pulled by field key, derived, fill Dossiers' column | in spec | *applications* "The Evaluations page" | `results_in.py:derive`, `results_in.py:fill` |
| 24o | A missing key asks for a mapping | retired | Segment AD6 (`applydesk/guide/archive/segment_AD6_review_robin_handoff.md`): the key is named, results left blank | `results_in.py:fill` |
| 24p | Apply Desk makes the pairs and sends `relationships.csv` | in spec | *applications* "The Evaluations page"; *architecture* "Pairs" | `handoff.py:relationships_csv` |
| 25a | A dossier is what a panel opens, own ID; an application is one source | in spec | *applications* "The URL map" (*The dossier*), "The Dossiers page" | `applydesk/models.py:Dossier`; `applydesk/dossiers.py:for_application` |
| 25b | A gate may come first, before any form | retired | Ruling 83 (AD2Z rung 7h): the first stage holds the Form or Create dossiers | `applydesk/stages.py:FIRST_HOLDS_COLUMNS` |
| 25c | A Dossiers item, at most one per stage, makes dossiers | retired | Ruling 26, then 77, 81 and 83 (*Create dossiers*) | `applydesk/dossiers.py:for_application`, sync_candidates |
| 25d | A dossier reads its sources as they change | in spec | *applications* "The URL map" (*The dossier*) | `applydesk/visibility_grid.py:viewed_results`, reader_keys; `applydesk/stages.py:assignments` (read per request) |
| 25e | Sending a gate freezes the version its panel sees | not built | Deferred (author, 2026-12-09): `applydesk/guide/todo_master.md` "What a linked Review Robin gate still needs". No roadmap stage owns it | No snapshot in `applydesk/handoff.py` or `applydesk/models.py:GateTransfer` (files sent only); the page reads live |
| 25f | A gate is not Ready until every entered row has a dossier | in spec | *applications* "The Process page" (*fixed* / *Ready*) with "The Dossiers page" (a row with *No dossier yet* cannot be entered) | `applydesk/cells.py:save` (refuses a row with no dossier); `applydesk/workflow.py:gate_readiness` |
| 25g | The Applications page becomes Dossiers, a row per dossier | in spec | *applications* "The URL map", "The Dossiers page" | `applydesk/routes_operator.py` (`dossiers` section) |
| 25h | Open: Create dossiers' states for a Workflow card | retired | The Workflow card went (author, 2026-11-15, "The Process page"); the item has its stage's status (ruling 35) | `applydesk/locks.py:stage_status` |
| 26a | One dossier per entry; two applications, two dossiers | in spec | *applications* "The URL map" (*The dossier*: one per submitted application) | `applydesk/dossiers.py:for_application` |
| 26b | Parts, each with audiences and when it becomes visible | retired | Ruling 79 (AD2V) | `applydesk/visibility_grid.py:reader_keys` |
| 26c | Each form section names its part | retired | Ruling 33, then 79 (AD2V retired the per-card switch) | `applydesk/visibility_grid.py:grid` |
| 26d | The form writes its parts at submit or at close, by choice | retired | AD4 series ruling, 2026-11-28 (`applydesk/guide/archive/ad4_series.md`): always at submit | `applydesk/dossiers.py:for_application` |
| 26e | A gate writes each evaluator's raw responses | not built | `applydesk/guide/todo_master.md` "Follow-ups from closed plans" (*Extract's per-pair answers*). No roadmap stage owns it; *applications* "Extract data" says they are not stored | `applydesk/results_in.py:fill` stores derived results only (`applydesk/models.py:GateResultValue`) |
| 26f | RR releases nothing after the window; Apply Desk decides who sees results | in spec | *applications* "The Evaluations page" (*What is sent*), "The Visibility page" | `applydesk/handoff.py:settings_csv`; `applydesk/visibility_grid.py:viewed_results` |
| 26g | An outcome writes its value and combined result as parts | retired | Ruling 79 as AD2V built it: a release shows the value; views name only the decision's reason (`applydesk/guide/archive/segment_AD2V_dossier_visibility.md`) | `applydesk/stages.py:released_results`, combined; `applydesk/visibility_grid.py:grid` |
| 26h | Create dossiers uploads candidates; Add dossiers takes late entries | retired | Rulings 77, 81 and 83 | `applydesk/dossiers.py:sync_candidates` |
| 26i | Apply Desk sends the session's settings, instrument and schedule with rosters | in spec | *applications* "The Evaluations page" (*What is sent*); dates amended by ruling 66 | `applydesk/handoff.py:settings_csv`; `applydesk/stages.py:window` |
| 27a | Ranked sources with min/max and Total; distinct counts; filling; even spread | in spec | *applications* "The Process page" (*Evaluators*) | `applydesk/stages.py:fill`, sources_of, total_problem |
| 27b | Nominated evaluators are those the candidate named in *Select people* | in spec | *applications* "The Process page" (C1, fixed by #4495) | `applydesk/sample_data.py:nominees`, read by `applydesk/pairs.py:_offers` and `applydesk/stages.py:assignments` |
| 27c | Three assignment modes; Ready only when assigned or approved | in spec | *applications* "The Evaluations page" (*Operations*), "The Process page" | `applydesk/workflow.py:gate_readiness`; `applydesk/pairs.py:edit` |
| 27d | Pairs go as relationships.csv and decide who opens which dossier | in spec | *applications* "The Evaluations page" (*What is sent*), "The URL map" (*The dossier*) | `applydesk/handoff.py:relationships_csv`; `applydesk/evaluators.py:access` |
| 27e | Referees are not yet a source | in spec | *applications* "The Process page" (*Evaluators*); referees are stage Later (G8) | `applydesk/stages.py:sources_of` (panel and nominated only) |
| 28a | A gate is one run with up to three results | in spec | *applications* "The Process page" (*A gate*) | `applydesk/stages.py:Gate` |
| 28b | Type menu fixed at Review Robin session | retired | Ruling 36 (two types) | `applydesk/stages.py:GATE_TYPES` |
| 28c | Nothing in Apply Desk keys in a gate's results; operators decide by outcome | in spec | *applications* "The Evaluations page" (C2, as ruled) | `applydesk/cells.py:save` writes no result; only `applydesk/results_in.py:fill` and the seed do; `applydesk/routes_operator.py:2415`, 2418 |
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
| 32b | A dossier is minted at submit; a draft has none | in spec | *applications* "The lobbies and the applicant's application" (its "Not built here" line is stale; owed at AD4D's close) | `applydesk/dossiers.py:for_application` |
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
| 42b | A confidential gate leaves its evaluators' dossier naming the applicant | in spec | *applications* "The URL map" (*The dossier*) | `applydesk/templates/applydesk/me/dossier.html` redacts on exercise.blind alone |
| 43 | Blind or confidential: Dossier ID is the reviewee key; an alias key extracts | in spec | *applications* "The Evaluations page" (*What is sent*), "Extract data" | `applydesk/handoff.py:reviewee_key`; `applydesk/extract.py:alias_key` |
| 44 | One term, *evaluator*; the root stays *Operator Lobby* | in spec | *applications* "One look across pages" (the root is in spec already) | Only visible *Reviewers* is Review Robin's file name, `applydesk/templates/applydesk/operator/gate_evaluations.html:56` |
| 45a | Withdrawal ends when a gate holding the dossier is sent | retired | Ruling 49 | `applydesk/workflow.py:closed_by` |
| 45b | Withdraw (Outline-amber, confirm); Return to draft per row and ticked | in spec | *applications* "The lobbies and the applicant's application", "The Dossiers page" (both say disabled; owed at AD4D's close) | `applydesk/submissions.py:withdraw`, return_to_draft, return_many; `applydesk/routes_operator.py:dossiers_redraft` |
| 45c | *Generate dossiers* goes | retired | Done; superseded by minting at submit (AD4D) | No such control in any template |
| 46 | *Shown to applicants* is per stage | in spec | *applications* "The Process page" (*Shown to candidates*; per gate in a group) | `applydesk/stages.py:Stage`.shown, Gate.shown |
| 47 | Pills pick many; a segmented control picks one; no other variant | in spec | *applications* "One look across pages" (*Controls*); stated only for Extract's chips today | `.pn-show` and `.seg` in templates/applydesk/ |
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
| 58b | A detached gate's results may be entered on Dossiers | retired | By C2 as ruled: never by hand | `applydesk/cells.py:save` writes no result; `applydesk/routes_operator.py:_PULL_SAID` promises it |
| 58c | A detached gate may set up a new session, code `-2` | in spec | *applications* "The Evaluations page" (*A Detached gate sets up a new session*) | `applydesk/rr_store.py:step` |
| 58d | A detached gate is never re-linked to its old session | in spec | *applications* "The Evaluations page" (*Detached*) | `applydesk/rr_store.py:step` offers a new session only |
| 59 | A scratch exercise lives in server memory, per browser | retired | Ruling 74, built by AD2B and AD2G Item 1: *New exercise* makes a stored draft (*applications* "The lobbies and the applicant's application") | `applydesk/exercises.py:make`, `ordinary` |
| 60 | Evaluations shows a gate once saved, before the exercise is published | not built | AD3. The spec states today's opposite: "The Evaluations page", "A draft exercise shows neither" | `applydesk/routes_operator.py:_gate_or_404` 404s a draft |
| 61 | A gate's card on Process links to its Review Robin card | in spec | *applications* "The Process page" (*Its page*; *Set up in Review Robin*) | `applydesk/templates/applydesk/operator/_process_cards.html` |
| 62 | *All* takes a whole panel; Total follows the sources, never flagged | in spec | *applications* "The Process page" (*Evaluators*) | `applydesk/stages.py:sources_of`, `_whole_panel`, `fill` |
| 63 | Every toggle one rounded shape and height; row toggles keep button shape | in spec | *applications* "One look across pages" (only "Extract data" states it now, for its own chips) | `applydesk/templates/applydesk/base.html`: `--tog-h` on `.pn-show`, `.seg`, `.tl-switch`, `.theme-toggle`; `.btn-toggle` apart |
| 64a | One family with Review Robin: palette, uppercase pills, table headers, badges | in spec | *applications* "One look across pages" | `applydesk/tones.py:tone`; `applydesk/templates/applydesk/base.html` |
| 64b | Apply Desk need not match Review Robin exactly | in spec | *applications* "One look across pages" | Dates, chips and toggles differ by design: `applydesk/clock.py`, `applydesk/templates/applydesk/base.html` |
| 64c | A lone setting in a form is a native checkbox | in spec | *applications* "One look across pages" (*Controls* names only *Required* and *Released*) | `applydesk/templates/applydesk/operator/_form_cards.html`: *Required* checkbox |
| 64d | Primary first, for the page's one affirmative act; Save is Secondary | in spec | *applications* "One look across pages" (*Buttons*) (C4, as ruled) | Secondary in `applydesk/templates/applydesk/operator/_process.html`, `applydesk/templates/applydesk/operator/_form.html`, `applydesk/templates/applydesk/operator/_panels.html`, `applydesk/templates/applydesk/operator/_emails.html`; Primary in `applydesk/templates/applydesk/operator/_visibility.html` |
| 64e | *Upload CSV* / *Download CSV*; ISO dates on operator pages | in spec | *applications* "One look across pages" (*Controls*; *Dates*) | `applydesk/clock.py:stamp` |
| 64f | A dossier has an operator page | in spec | *applications* "The Dossiers page" (*A dossier's operator page*) | `applydesk/templates/applydesk/operator/dossier.html` |
| 65 | Process, gate page and Emails link both ways; the gate card's layout | in spec | *applications* "The Process page" (*Links in*; *Its page*), "The Evaluations page" (*The Review Robin card*), "The Emails page" | `applydesk/templates/applydesk/operator/gate_evaluations.html`; `applydesk/workflow.py:email_anchor` |
| 66a | A gate's own window, else its stage's, is what Review Robin receives | in spec | *applications* "The Process page" (*Dates are typed*; *What Review Robin receives*) | `applydesk/stages.py:window`; `applydesk/handoff.py:settings_csv` |
| 66b | Any gate may carry its own dates | retired | AD2Z (2026-11-29): only a gate in a group; a lone gate's window is its stage's | `applydesk/stages.py:window` |
| 67a | *String* stays the field type's name | in spec | *applications* "The Form page" (types table) | `applydesk/templates/applydesk/operator/_form_cards.html` |
| 67b | The switcher keeps *All applications* | in spec | *applications* "The URL map" (*The chrome*) | `applydesk/templates/applydesk/base.html` |
| 67c | Form's *Shown* control waits for ruling 33's parts | retired | Ruling 79, built in AD2V, which dropped the control | `applydesk/visibility.py`; no `shown` on `FormCard` in `applydesk/models.py` |
| 67d | Extract says how `panels.csv` differs from Panels' own CSV | in spec | *applications* "Extract data" (*Setup CSVs*) | `applydesk/templates/applydesk/operator/_extract.html` |
| 68a | A dossier holds every form section, gate result and outcome | in spec | `applydesk/spec/data_and_visibility.md`, what a dossier is | `applydesk/visibility_grid.py:grid` |
| 68b | Each item carries its own grants, set on Form and Process | retired | Ruling 79: views, set on one Visibility page | `applydesk/visibility.py:save` |
| 68c | Operators see every item | in spec | *permissions* "Who reads which dossier item" | `applydesk/routes_me.py:_admitted` |
| 69a | The store is the one source of truth, holding everything collected and derived | in spec | `applydesk/spec/data_and_visibility.md` | `applydesk/models.py`: `Application`, `GateResultValue`, `OutcomeDecision`, `Pair` |
| 69b | The dossier holds what is read on screen, as the views say | in spec | `applydesk/spec/data_and_visibility.md` | `applydesk/visibility_grid.py:reader_keys`, `candidate_view` |
| 69c | Extraction is for operators and may carry more than any view shows | in spec | *applications* "Extract data" (*The route*: the files are the operator's, visibility governs only applicants and evaluators) | `applydesk/extract.py:applications` reads no view |
| 69d | Extraction follows the dossier by default | retired | With C3 (author, 2026-12-23) | `applydesk/extract.py:applications`, `all_zip` |
| 70a | Extraction has two primary modes: following dossiers, following the process | retired | With C3 (author, 2026-12-23) | `applydesk/extract.py:applications`, `gate`, `outcomes`, `setup` |
| 70b | An operator entry is either a dossier item or store-only | retired | C3: the switch is dropped (author, 2026-12-23) | `applydesk/visibility_grid.py:grid` makes every entry and reason an item |
| 70c | *Candidate* is whom a dossier is about; *applicant*, one who submitted a Form | in spec | `applydesk/spec/data_and_visibility.md` | `applydesk/models.py`: `Candidate`, `Application`, joined by `Dossier` |
| 70d | A photo is subject to visibility like any item | in spec | *applications* "The Visibility page" (*Rows*; *An evaluator*) | `applydesk/extract.py:viewed_answers` |
| 71a | The audience is *Candidate*, not *Applicant* | in spec | *applications* "The Visibility page" (*Columns*); *permissions* "4. Participants". The observers paragraph there still lists ruling 68's three audiences; correct it when folding | `applydesk/visibility_grid.py:grid` |
| 71b | A photo follows its views in a blind exercise too | in spec | *applications* "The Visibility page" (*Blind and Confidential are unchanged*) | `applydesk/extract.py:viewed_answers` |
| 71c | Whether a field goes into the dossier is set on the field | retired | C3: the switch is dropped (author, 2026-12-23) | No such column in `applydesk/models.py`: `FormCard`, `DossierField`, `GateResult`, `Outcome` hold at most `ceiling` |
| 71d | A dossier item is meant to be seen: at least one view | in spec | *applications* "The Visibility page" (*Seen by no one but operators*, a flag, not a refusal) | `applydesk/visibility_grid.py:unseen` |
| 72a | Operators set only outcomes by hand, never a gate's results | in spec | *applications* "The Dossiers page" (*What is kept*); *architecture* "Cells". Two other passages contradict it: C2 | `applydesk/cells.py:save` |
| 72b | A manual gate, whose result an operator enters, may come later | not built | No stage (the roadmap's Later) | `applydesk/stages.py:GATE_TYPES` has the two Review Robin types only |
| 72c | Review Robin gives no visibility grants; who sees what is Apply Desk's | in spec | `applydesk/spec/data_and_visibility.md` | `applydesk/handoff.py:settings_csv` (its docstring: "Never observers, release…"); `applydesk/visibility.py:save` |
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
| 79f | Each field keeps its in-the-dossier switch | retired | C3: the switch is dropped (author, 2026-12-23) | As 71c |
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
| 83j | Warnings: Create dossiers has no entries; no outcome follows the last gate | in spec | *applications* "The Process page", after the stage-shape rules | `applydesk/timeline_checks.py:NO_ENTRIES`, `NO_LAST_OUTCOME` |
| 83k | *+Create dossiers* is not offered once a Form exists | retired | Ruling 84's amendment (2026-11-30): refused only after the Form | `applydesk/stages.py:problems` |
| 84a | Three ways in; *Who may apply*: *Anyone signed in*, *Invitees*, *Dossiers* | in spec | *applications* "The Process page" (*Who may apply*) | `applydesk/eligibility.py:may_apply`; `applydesk/exercises.py:set_eligibility` |
| 84b | An invitee's dossiers are made only as they submit, up to a maximum | in spec | *applications* "The Process page" (*Invitees*) | `applydesk/submissions.py:submit`, `_at_most` |
| 84c | Details' *Who may apply* is retired | in spec | *applications* "Details" | `applydesk/templates/applydesk/operator/_details.html` |
| 84d | Until a Form or Create dossiers exists, only those two are offered | in spec | *applications* "The Process page" (*The Kind dropdown*) | `applydesk/stages.py:problems`; `applydesk/templates/applydesk/operator/_process.html` |
| 84e | Grips reorder a stage's items | retired | AD2Z (one item a stage): only gates in a group reorder; "The Process page" (*Gates reorder within their group*) | `applydesk/process_store.py:_reorders` |
| 84f | A later Form's submissions join the dossiers made | not built | AD4F | As 83c |
| 84g | A blank first stage before a Form may take Create dossiers | in spec | *applications* "The Process page" (*A stage holds one item*; *The Kind dropdown*) | `applydesk/stages.py:problems` |
| 85a | Photos and scans are kept, withdrawn or not, while the exercise lives | in spec | *architecture* "Photo answers" (it states only the unbuilt deletion) | `applydesk/submissions.py:withdraw` leaves pictures; `applydesk/photos.py:remove` takes a draft's only |
| 85b | They are deleted when the exercise is archived | not built | AD3; *architecture* "Photo answers" already says so | `applydesk/exercises.py:archive` deletes nothing |
| AD4-1a | A submission creates its dossier at submit | in spec | *applications* "The lobbies and the applicant's application" (*Applying*, *Submit*); *architecture* "Dossiers" | `applydesk/submissions.py:submit`; `applydesk/dossiers.py:for_application` |
| AD4-1b | It writes to the dossier Create dossiers already made, if any | not built | AD4F | As 83c |
| AD4-2 | A withdrawn submission frees a place under *Max dossiers per person* | in spec | Same heading (*Applying*). The User Lobby states only when it offers a start | `applydesk/submissions.py:held`, `_at_most` |
| AD4-3 | Each application is a new record; a withdrawn one is never reopened | in spec | Same heading (*Applying*) | `applydesk/submissions.py:start`, `withdraw`, `return_to_draft` |
| AD4-4 | Apply Desk keeps its own form engine, not a shared package (G1); deviations from Review Robin's field rules are recorded where they occur | in spec | *architecture* "Form" | `applydesk/form_store.py` imports only `applydesk` modules |
| AD4-5 | Build order: the Form's submit first, then Create dossiers | retired | Process, followed: AD4B to AD4D's build, then AD4G; AD4F remains. Nothing for a spec | `applydesk/guide/archive/ad4_series.md` |
| AD4-6 | Create dossiers carries its own typed fields, filled by its CSV | in spec | *applications* "The Process page" (*Dossier fields*). AD4G narrowed the types: no Photo or Select people | `applydesk/dossier_fields.py:save`; `applydesk/candidates.py:read_csv` |
| AD4-7a | A Form question links to a dossier field: pre-fill, or show only | in spec | *applications* "The Form page" (*From the dossier*) | `applydesk/dossier_fields.py:prefill_problems` |
| AD4-7b | The form draws the value; a pre-filled answer overwrites the field | not built | AD4F; "The Form page" already says so | `applydesk/templates/applydesk/me/_answer_form.html` reads no `prefill` |
| AD4-8 | A person with several dossiers picks which one to write to | not built | AD4F | `applydesk/submissions.py:start` takes no dossier |

## Rulings, as written (author, from 2026-11-12)

Moved verbatim from `applydesk/guide/todo_master.md`. A later ruling may replace an earlier one: the table above says which.

These stand while Apply Desk's major building runs, and a plan cites
them by number. They fold into the spec they govern, or are recorded as
retired, at the first major juncture: the end of the UI prototyping
phase, AD1 to AD2, when pages start to persist (RRW
`rrw_sdd_in_practice.md` §6.1, ruled 2026-11-20). A segment close cites
the rulings it relied on but does not move them.

1. **No native assessment engine in the MVP.** Assessment runs in Review
   Robin: ApplyDesk pushes rosters to it and pulls results back, on the
   handoff that segments 23A and 23B proved (`spec/handoffs.md`). The
   spec's native assessor instruments, panels and assessor CSV import
   (§4.1, §7.6–§7.8) are not built for the MVP.
2. **Referees are native to ApplyDesk, but set aside** until the Blob
   storage questions are settled with IT (spec §5.3, G8).
3. **No uploads in MVP applications**: form answers only. Attachments
   come with Blob storage, alongside referees.
4. **ApplyDesk keeps the roster of recognized assessors and referees, and
   what each may view.** To Review Robin they are ordinary reviewers; it
   holds no ApplyDesk authorization.
5. **Reviewers read an application on ApplyDesk's dossier** (*the parts
   their panel may see: ruling 26*)
   (the profile page, renamed by rulings 13 and 25), linked as each reviewee's `ProfileLink` in the handoff.
   ApplyDesk decides each view itself, from the signed-in Cordware
   identity and its own roster. The page shows only the *Shown to
   reviewers* section.
6. **Blind review is possible**: in a blind exercise the dossier
   redacts the applicant's name and identifiers.
7. **Every exercise has a 10-character public ID**, in RRW's alphabet
   (`app/db/models/review_session.py`, `PUBLIC_ID_ALPHABET`).
8. **The URL map follows RRW's.** Operators work under
   `/applydesk/operator/exercises` and
   `/applydesk/operator/exercises/<id>/…`; participants under
   `/applydesk/me` and `/applydesk/me/exercises/<id>/…`.
9. **A reviewer opens only the dossiers of the applications they are
   asked to review** (AD5). ApplyDesk's roster holds that permission.
   **The exercise's operators open every dossier** (author, 2026-11-12).
   How the same pairs reach Review Robin's assignments, through reviewer,
   reviewee or relationship tags, is decided at AD6. *(Settled by 23F and
   ruling 27: a linked gate sends `relationships.csv`.)*
10. **A blind exercise sends Review Robin an alias key** in place of the
    application ID, minted per handoff and mapped back only by
    ApplyDesk (AD6), since RRW shows `RevieweeEmail` under each name.
11. **The operator's pages are Home, Setup, Form, Applications, Panels,
    Review and Reports** (author, 2026-11-12; *the tabs superseded by
    ruling 14*: Process, Gates, Evaluations and Extract data take them). Home shows the timeline and
    the current stage; Setup holds the timeline's setup; Form builds and
    previews the application form; Applications generates application
    files (ruling 13). **Panels holds the rosters ApplyDesk keeps (ruling 4)**:
    assessment panels, a reviewer pool applicants choose from on the form,
    and interviewers. Ruling 1's "panels" are the native assessment
    engine's, still out of the MVP; these are rosters. **Reports collates
    every evaluation response**, Review Robin's included, beside the data
    export. *(Reports became Extract data, ruling 14; AD1J built the
    bundle.)*

12. **A photo is a question type in the MVP** (author, 2026-11-12): the
    one upload ruling 3 allows, since it needs no Blob storage (the
    applicant frames it, the server keeps a re-encoded JPEG;
    `applydesk/docs/photo_field_design.md`). Its aspect ratio is set per
    question.

13. **Evaluation runs in rounds of gates and outcomes, driven from the
    Applications page** (author, 2026-11-12; *the page renamed Dossiers by
    ruling 25*; *rounds and the timeline's
    stages became one, the stage, in ruling 15*):
    - A **round** is sequential; a round holds one or more **gates**,
      which may run at the same time. A gate is who evaluates (a Panels
      roster), what they see (which sections), how (a Review Robin
      session, or results the operator enters), who enters, and a window
      of dates.
    - An **outcome** (shortlisted, finalist, awarded …) sits after a
      gate or at the end. It is a point on the Timeline, with its own
      date; each outcome has a *Released* switch, and what a release does
      (to applicants, to reviewers, by email) is set on Process.
    - Rounds, gates, outcomes and their dates are set up on **Setup**
      and the Timeline (*stages, on Process: rulings 14, 15*). **Dossiers** (*Applications* until ruling 25) is the control surface: who
      enters each gate (*—* for no status yet, *Entered*, *Not entered*;
      author, 2026-11-13) and each
      outcome's value, set by hand, by the column's rule, or uploaded as
      a CSV keyed by application ID. **Rules are set on Setup, not here**
      (author, 2026-11-13): Dossiers applies them, and the operator
      overrides any cell by hand. A gate's rule reads the application's
      status, whether it is the applicant's last submitted, and earlier
      outcomes, never another gate; an outcome's reads the gates in its
      scope (those since the previous outcome) and earlier outcomes. An
      outcome may be a function of its gates' results: a weighted
      average (e.g. 30% / 70%), a gate not entered dropping out and the
      rest re-weighted; conditions combine with AND. A rule or an upload
      is a proposal the operator reviews before saving.
    - ~~The word **stage** stays with the exercise's timeline (Setup,
      Application, Review …); evaluation steps are **rounds**.~~ One word,
      the **stage**, since ruling 15.
    - An applicant may send more than one application; the page shows
      all of them, or each applicant's last **submitted** one.
    - What a reviewer opens is the **dossier** (ruling 25), one per
      application, or per candidate where there is none (ruling 5's
      "profile page"); it keeps its own ID apart
      from the application ID, for ruling 10's blind exercises.
14. **An exercise's pages follow the operator's workflow, in Review
    Robin's chrome** (author, 2026-11-13; segment AD1D):
    - **Home**, then a **Setup** row: *Process* (stages, gates, outcomes,
      dates, every rule, what a release does), *Form*, *Gates* (one card
      per gate, its panel roster on it; *a panel picked from Panels: ruling 19*), *Emails* (every template to
      applicants, kept in one place; Process sets which steps send one,
      and when; *who it is to and how templates are named: ruling 16*); then
      an **Operations** row: *Dossiers* (*Applications* until ruling 25), *Evaluations* (each gate's
      progress and results), *Extract data*. Panels folds into Gates,
      Review becomes Evaluations, Reports becomes Extract data, Setup
      becomes Process. Ruling 13's "Setup and the Timeline" is Process.
      *Panels came back as its own tab after Gates: ruling 19; Gates
      folded into Process, Panels in its slot: ruling 20.*
    - **Each item goes live on its own**: the form (*Draft → Open →
      Closed*), each gate (*Not ready → Ready → Sent → Results in*), each
      outcome (*Pending → Decided → Released*), then the exercise is
      closed and archived. An item locks when it goes live; the rest
      stays editable, so a later gate can be set up just in time.
    - ~~**A Workflow card** on Home and every Operations page steps
      through them in timeline order, the next one carrying its action
      and what blocks it~~ (*removed, author 2026-11-15: derivative of the
      other pages, it can wait*); there is no Validate tab.
15. **The exercise's timeline is built of stages** (author, 2026-11-13;
    segment AD1D), one word for ruling 13's rounds and the timeline's
    stages:
    - A **stage** has dates and a name the operator gives it, *Stage N*
      until then. Stages run one after another.
    - A stage holds **the form** (the application form: *Form* names
      what a stage holds, so *application* means only the record an
      applicant submits; author, 2026-11-13), or **one or more gates**,
      and may hold an **outcome**: never the form and a gate together.
      Any stage may also hold a **Dossiers** item (ruling 25).
      Only one stage holds the form, anywhere in the timeline (a
      gate stage may come first, its outcome deciding who may apply
      *(superseded: the first stage holds the Form or Create dossiers,
      rulings 83 and 84; refused at Save from AD2Z rung 7h)*); an
      exercise may have none, its candidates collected upstream and
      loaded as dossiers (ruling 25). A stage may hold only an
      outcome: an offline gate, as the model exercise's *Decision*,
      where the reviews and interviews are collated for discussion
      before the final decision.
    - **An outcome is optional** (author, 2026-11-13): it officially
      notes a result that updates the timeline, and may tell reviewers,
      applicants and others. It sits naturally in the stage whose gates
      it is based on, though it need not: the sample could equally run
      Application, Review, Shortlist for interview, Interview, Finalists,
      Decision, each outcome a stage of its own.
    - **Next extension, not the MVP: one application in parts**
      (author, 2026-11-13). An exercise has one application per applicant,
      which may come in parts across stages: the stage holding the
      application creates it, and later form stages add a part (a full
      proposal after an expression of interest, a finalist's budget or
      referees, an award's acceptance). A later form stage admits by an
      earlier outcome, as a gate does, and opens its form only to those;
      its Dossiers column runs *Not invited → Invited → Draft →
      Submitted*; Form picks between the forms; the dossier
      joins the parts. Until then, ruling 15's one application stage
      stands; each form-holding stage names its form and an application
      keeps a status per part, so the extension adds without reworking.
    - The sample's stages are *Call for applications*, *Review*,
      *Interview* and *Decision*. *(The model exercise now has three:
      Applications, Review, Interviews; ruling 30.)* The exercise's current stage is worked out from the
      timeline (the one holding its next step), not stored. Setup (a
      draft) and Close are the exercise's state, not stages.
    - **Process is a stack of stage cards**, as Form is of question
      cards: a new exercise starts with one stage card offering the
      form and an outcome (an outcome is optional: the sample's
      Call for applications has none); stages are added, moved and deleted,
      but the last one cannot be deleted.
16. **Process says who is emailed; Emails lists every template owed**
    (author, 2026-11-13; segment AD1E):
    - On **Process** an item ticks whom it emails and never picks a
      template: the form, its applicants' receipt and reminder; an
      outcome's release, *Applicants* and *Panel evaluators*, each with
      *Update timeline* (the timeline they see on signing in to their
      participant page) and *Send email*.
    - **Emails** lists one template for each item and audience ticked,
      named for its stage: *Review: Outcome · Applicants*, *Review:
      Outcome · Panel evaluators*, *Call for applications: Receipt ·
      Applicants*. Each is *Written* or *Owed*; an outcome with one owed
      is not ready to release.
    - So Process is set up in full without visiting Emails first; the
      templates are written after, against the list it makes.
17. **The name is *Apply Desk*** (author, 2026-11-13), two words, as
    *Review Robin* and *Support Logs* are. It is what every page, title
    and spec says. The URL, the package and every identifier stay
    `applydesk`. New prose writes *Apply Desk*; older plans and docs keep
    *ApplyDesk* until edited, as the US-spelling rule handles a word.
18. **Apply Desk's lobbies are Review Robin's** (author, 2026-11-13): the
    switcher offers the *Operator Lobby* (`/operator/exercises`, operators
    only) and the *User Lobby* (`/me`), each page titled so; `/` and
    `/operator` land by role. An operator is the super-admin or someone
    on the operator list (segment AD2A, ruling 75).
19. **Panels is its own Setup tab, after Gates** (author, 2026-11-13;
    segment AD1F), superseding ruling 14's fold of Panels into Gates:
    - The Setup row is *Process · Form · Gates · Panels · Emails*
      (*Process · Form · Panels · Emails* since ruling 20). A
      **panel** is a named roster of people kept by Apply Desk (ruling 4):
      an assessment panel, the reviewer pool, the interviewers.
    - **Form and Gates pick a panel** where they need one (a *Select
      people* question's *Chosen from*, a gate's evaluators), and may make
      one there: *+ New panel*, a name and pasted emails, with *Edit on
      Panels →*. So Setup still runs forward without going back.
    - **Panels** holds the rosters in tables, Review Robin's roster page
      style (a table per panel, or everyone in one with a column per
      panel: open, AD1F), for the adjustments made after: rows added,
      edited and removed, a CSV in and out, a *Used by* line, *Copy
      panel*; a panel is retired only when nothing uses it. A gate already
      sent keeps the roster it was sent with.

20. **Gates folds into Process; Panels takes its slot** (author,
    2026-11-13; segment AD1F), amending rulings 14 and 19:
    - The Setup row is *Process · Form · Panels · Emails*. Process's
      items (the form, a gate, an outcome) collapse inside their stage
      card, and a gate item picks its panel there (*Evaluators*, with
      *+ New panel*).
    - **Panels is one table**: a row per person, a column per panel
      ticking who sits on it, and a control card floating on the right.
      *(Superseded by rulings 22 and 23: Manage panels above the table.)*
21. **A gate yields up to three results, each derived** (author,
    2026-11-14; segment AD1F; *amended by ruling 28: response fields and
    results are separate lists, and no gate runs as* Results entered here):
    - A gate item on Process holds its name, *Runs as*, entry rule,
      evaluators, and up to three **results**. A result has a name, the
      **response field** each evaluator fills in (String, Integer,
      Decimal or List, with Review Robin's bounds: Min, Max, Step,
      options), and a **derivation** that turns the responses into the
      gate's result for an application.
    - **The derivation sets the result's type**; there is no second
      definition. Numeric fields: mean or median (Decimal), min or max
      (the field's type), sum, count. List fields: share choosing a
      value (a percentage) or most common (the list) — never mapped to
      numbers: a numeric scale is a numeric field, explained in its
      help text. String fields: all, joined, for reading. Count is any
      field's (author, 2026-11-14). A result
      *Entered here* takes the field's type as it is. A result needs a
      minimum number of responses, else it has none yet.
    - **The fields are Review Robin's setup**: the gate lists what its
      session's instrument must ask; the handshake itself is AD6's.
    - Result 1 is the gate's headline (Dossiers' chip). Outcome rules
      and weights read a gate's named result; only numbers are weighed
      or compared, a list is matched, a string is read only (a count of
      either is a number).
22. **People are entered as Residential's and Review Robin's are**
    (author, 2026-11-14; segment AD1F), across Apply Desk:
    - **A box that takes several people** works and looks as the boxes on
      Residential's `/residentialops/rosters/assignments` do: names or
      emails typed, separated by commas, each found in the directory
      (Graph; the sample institution until AD4) a pill with ×; what is not
      found stays in the box, said why.
    - **A table of people with more about each** (a panel's roster) is
      Review Robin's roster table: a row is edited by selecting it, its
      cells then edit boxes; several rows may be selected at once; an
      unselected row is inert, its ticks too, so nothing is changed by
      accident. A verified email is a pill; a name is typed.
23. **How an edit is kept depends on the surface's shape** (author,
    2026-11-14; segment AD1F), so nothing waits out of sight:
    - **A roster table** (Panels): a row is ticked to edit, its ✓ keeps
      it (Enter too), and unticking without ✓ puts it back; no page Save.
    - **A control surface** (Dossiers), worked down its columns
      rather than along a row: the whole table is locked, and *Unlock*
      opens every cell, *Set ticked rows*, the rules, the CSV and the
      releases; *Lock* keeps what changed and *Undo changes* puts the
      table back as it was unlocked, a count of the changes showing
      meanwhile and a warning on leaving with any pending. Ticks only
      choose rows.
    - **A builder of cards that depend on each other** (Form, Process):
      one Save, in the Outline card that stays in view, with an *Unsaved
      changes* marker and a warning on leaving with changes pending.
    - **Cards that stand alone** (Emails): a Save on each card.
    - **A card of actions** (Manage panels, as Review Robin's Unlock
      panel): its buttons act at once, but what changes the panels' list
      (a name typed, a panel added or retired) waits for the card's own *Save*
      (Enter too), *Cancel* takes it back, neither closing the card, and
      *Close* asks first while any waits (author, 2026-11-14, replacing
      a ✓ by each box; *Add panel* an outline button, Save the card's
      one primary).
24. **A gate run in Review Robin is sent from Apply Desk** (author,
    2026-11-15): the session is Review Robin's, created through Apply
    Desk's handoff (`spec/handoffs.md`), and Apply Desk keeps the link.
    The sequence, set-up done (Process, Panels, Form):
    - **Publish** the exercise, refused while Process's Outline names a
      problem (a Review Robin gate with no panel, an empty panel, no
      result). **Open** the form, applicants apply, **close** it; an
      exercise with no form loads its candidates as dossiers instead.
    - **Dossiers** are made as the stage's Dossiers item says (ruling
      25; *the Dossiers item struck by ruling 26*): from the form at submit or when it closes, the operator's
      choice, or from an upload or an earlier outcome's list.
    - **Who enters the gate** is decided on Dossiers (the entry
      rule as a proposal, cells by hand or CSV, *Lock* keeping it),
      every row *Entered* or *Not entered*.
    - **The gate is Ready** once the exercise is published, its entry is
      decided with at least one entered, every row entered has a dossier
      (ruling 25), its panel has members and it has a result. It may be sent **before its stage's dates**, which
      guide.
    - **Send to Review Robin** shows the bundle first: the session's
      name and code; reviewers, the panel; reviewees, the entered
      rows (the application ID, or the dossier's own where there is no
      application, or ruling 10's alias, as `RevieweeEmail`; the dossier as `ProfileLink`); and *For
      Review Robin*, each result's field **with the field key Apply Desk
      prescribes**. Sent, Apply Desk keeps the transfer, the session and
      who was sent; the tab lands on the draft's Session Home.
    - **In Review Robin** the operator builds the instrument to that
      list (until Apply Desk sends it, ruling 26), the field keys as given, then sets assignments and the
      schedule, validates, invites and activates.
    - **Changes after Send**: while the session has not opened, made in
      Apply Desk and sent again to the same draft (a contract Review
      Robin's handoff does not offer yet); once it has opened, made in
      Review Robin.
    - **Results** come back on Evaluations by *Pull results*, matched on
      the prescribed field keys (a missing key asks for a mapping),
      each result derived as its gate says, filling the gate's column on
      Dossiers.
    - **Who reviews which dossier** is ruling 27's: Apply Desk makes the
      pairs and sends them as `relationships.csv`.

25. **What a panel opens is the dossier, made by a Dossiers item**
    (author, 2026-11-15), since an exercise need not start with an
    application: a nomination gate may come first *(superseded: the
    first stage holds the Form or Create dossiers, ruling 83; AD2Z rung
    7h)*, its outcome the invitees, or candidates from an upstream process may go straight
    through gates with no form at all.
    - **The dossier** is the record a panel opens about one candidate
      or proposal (rulings 5, 6, 9 and 13's *application file*, renamed),
      with its own ID; an **application** is only what an applicant
      submits through Form, one source of a dossier.
    - *Superseded by ruling 26: the form and gates write dossiers
      themselves; the one Dossiers item left is Create dossiers.* ~~**A
      Dossiers item** is a new kind of item a stage holds, beside
      the form, gates and an outcome, one at most per stage. It says
      where its dossiers come from (the form's submissions, at submit
      or when it closes; an upload of candidates; an earlier outcome's
      list) and what they show (the *Shown to reviewers* answers,
      uploaded fields, earlier gate results and outcomes as ticked).~~
    - **A dossier reads its sources as they change**, but sending a gate
      **freezes the version its panel sees**: a later form part or gate
      result adds to it without changing what an earlier panel read.
    - A gate is not Ready until every row entered at it has a dossier.
    - **The Applications page becomes Dossiers** (author, 2026-11-15),
      at `/operator/exercises/<id>/dossiers`: a row per dossier, an
      application's where it has one.
    - **Open:** Create dossiers' states, for when a Workflow card
      returns (ruling 14).
26. **A dossier is written in parts, by the form, gates and outcomes**
    (author, 2026-11-15), amending ruling 25:
    - **A dossier** is the complete, readable file on one candidate's
      one entry: a candidate with two applications has two dossiers.
    - ~~**It is made of parts**, each with an **audience**, any of:
      *Operators*; *Candidate*; a panel's *all members*; a panel's
      *assigned evaluators only*. And each with **when it becomes
      visible**: the stage from which its audience sees it. A part
      that opens to different audiences at different times is two
      parts.~~ *Who sees what, and when, is set where people read:
      ruling 79.*
    - **The form writes parts**: each section names its part (replacing
      *Shown to reviewers* / *Not shown*), written at submit or at the
      form's close (ruling 24's choice).
    - **A gate writes its raw results**: each evaluator's responses, as
      the parts it names, when it concludes. A Review Robin session run
      through Apply Desk releases nothing after its window; who sees
      results is the parts' audiences, on Apply Desk.
    - **An outcome writes the derived**: its value and combined result,
      as the parts it names.
    - **Create dossiers** is the one Dossiers item: an upload of
      candidates from upstream (an ID column and fields mapped to parts),
      in a stage before the first gate that needs them, where no form
      comes first. *Add dossiers* on the Dossiers page takes late or
      paper entries by the same upload, outside the timeline.
      *Both absorbed by the Candidates item: rulings 77, 81.*
    - **Apply Desk sends Review Robin the session's settings** with its
      rosters: the instrument (a field per result, its key prescribed),
      visibility releasing nothing after the window, and the schedule
      from the window of the stage holding the gate (a gate has no dates of
      its own: author, 2026-11-15; *amended by ruling 66*) as its start and end. Review Robin's
      handoff takes them since its segment 23D; its 23E (planned) marks
      the session as Apply Desk's, turning off Review Robin's release.
27. **A gate's evaluators come from ranked sources; Apply Desk makes the
    pairs** (author, 2026-11-15). Process sets the rules on the gate;
    the **Evaluations** page shows each gate's evaluator-by-candidate
    assignments and carries their operations.
    - **Sources**, ranked in order on the gate, each with a **min** and a
      **max** per dossier: **nominated evaluators** (named by the candidate
      in a *Select people* question on Form; referees, ruling 2, are not
      yet) and **panels**, one or more, each giving members to a
      dossier. A last row, **Total**, sets the overall min and max per
      dossier, within what the sources allow: its min no lower than the
      sources' mins together, its max no higher than their maxes.
    - **Counts are of distinct evaluators**: someone in two sources counts
      once, for the higher-ranked.
    - **Filling a dossier**: sources are taken in rank order, each giving
      as many as it has, up to its max; lower-ranked sources then supply
      what is still needed to reach the Total's min, never fewer than
      their own min; nothing passes the Total's max. With *nominated: 0-2*,
      *Panel A: 1-3* and *Total: 3-3*, a candidate who nominated no one
      gets three from Panel A, and one who nominated two gets one. A
      dossier that cannot be filled is not ready for the gate.
    - **Automatic assignment** gives every dossier its counts, spreads the
      work evenly across each panel's members, and never pairs a known
      conflict (a nominated evaluator who is also on the panel counts
      once; the candidate themselves never).
    - **Three modes**, set on the gate: **automatic**; **Apply Desk
      suggests, the operator approves** (on Evaluations); **the operator
      assigns** (on Evaluations). A gate is Ready only when every entered
      dossier is assigned, or approved.
    - **The pairs go to Review Robin** as `relationships.csv`, the
      instrument keeping only those pairs; they are a gate's *assigned
      evaluators* audience (ruling 26) and decide who opens which dossier
      (ruling 9). After Send, ruling 24: edited in Apply Desk until the
      session opens, then in Review Robin.

28. **A gate is one Review Robin run, and its card follows what that run
    needs** (author, 2026-11-17), amending rulings 21 and 24:
    - A gate puts those it enters through **one** evaluation run, yielding
      up to three results. More runs are more gates.
    - **Every gate runs in Review Robin** for now. The card's **Type** is a
      menu fixed at *Review Robin session*, kept for other kinds later.
      *Runs as* and *Results entered here* go: nothing in Apply Desk keys
      in a gate's results. An operator's decision needs no gate: it is an
      outcome *Decided by hand*, keyed on Dossiers.
    - **The card**, in order: a collapsible **Gate** card (Name and Type,
      Description, **Confidential**, Entry rule); a collapsible
      **Evaluators** card (sources, Total, members, Assignment); then
      **Response fields**, what each evaluator answers (type, bounds or
      options, required, help); then **Results**, up to three. Both cards
      start collapsed, each saying what it holds.
    - **A result names the response field it collates** and its
      derivation, which still sets its type (ruling 21); fields and
      results are no longer one row.
    - **Start and End are the stage's**, not the gate's. *Amended by
      ruling 66: a gate may carry its own, defaulting to the stage's.*
29. **A sent gate can be changed and re-sent until its session opens**
    (author, 2026-11-17), settling the open question below: its card
    stays editable while sent and unopened, each change re-sent; once the
    session opens it is fixed in Apply Desk (a linked session stays
    locked: changes then come by revert-and-re-send or Unlink, in Review
    Robin). **The model exercise is mid-stage**: its Review stage's gates
    are sent and their results in; its Interview stage is under way, its
    gate entered but not yet sent, its pairs being worked on Evaluations
    (AD1G rung 6), so no interview results or finalists yet.
30. **The model exercise is the author's residential assistants'
    recruitment** (author, 2026-11-17; segment AD1H), mid Stage 3, its
    staff interview gate entered and its pairs being approved. It needs,
    and so gets: rules with **ordered branches**, a condition on a **form
    answer**, and **the best N** by a result, the app proposing and the
    operator approving; a mean **ignoring 0** (a *Don't know* score); and
    **a page per gate** under Evaluations, its assignments paged 200 at a
    time, since one gate pairs 30 reviewers with 100 applicants. Its
    sample drops nominations; Gate 3's pairs are *Suggested, then
    approved*; *not Major concerns* means no one chose it.

31. **The rule engine stays in the MVP** (author, 2026-11-18, on the
    assessment's AD-61 to AD-63): branching rules, *the best N* and
    Automatic's even spread are confirmed, overriding the functional
    spec's "no decision engine" (§15.3) and "no balancing" (§7.7). How
    it is evaluated, and where (a server-side evaluator at AD2), needs
    thinking through before AD2.
32. **The dossier is its own table at AD2** (author, 2026-11-18; AD-44):
    pairs, cells, results, parts and the alias key hang off it, not the
    application. Proposed: minted at submit, so a draft has none. *When it
    is minted, with or without an application: ruling 81.*
33. **What a reader sees is set per dossier part** (author, 2026-11-18;
    AD-64): ~~the parts of ruling 26, each with its audiences, are the one
    vocabulary;~~ per-card *shown* and section *Shown / Not shown* go, and
    the terms are standardized to *part*. *Who sees a part is set by
    ruling 79's views, not on the part.*
34. **Approval is per dossier** (author, 2026-11-18; AD-47): under
    *Suggested, then approved*, the operator approves a dossier's
    evaluators together, not pair by pair.
35. **Each stage has its own status: Draft, Published, Completed**
    (author, 2026-11-18): what locks, locks when its stage is published
    (blind review among it, AD-05). A published stage may be reverted to
    draft, audited.
36. **A Review Robin gate comes in two types** (author, 2026-11-18):
    *Review Robin*, the default, its instrument locked as today; and
    *Review Robin Session (custom)*, whose instrument starts with the gate's
    response fields, which Review Robin may not delete, but may reorder,
    require or not, add fields to and branch between (e.g. a
    *Familiarity* rating, Score and Comments shown only above a
    threshold). Built and closed 2026-11-25:
    `guide/archive/segment_23G_linked_custom_instrument.md`.
37. **A gate's handle is a stable key** (author, 2026-11-18; AD-48): its
    URL and Extract file names use a per-exercise key that never moves;
    the number is for display only. Built at AD2, when gates are stored.
38. **An outcome's *Decided* is derived; release is per audience**
    (author, 2026-11-18; AD-34, AD-21): *Decided* shows when every reached
    cell has a value, and is not stored; release is recorded for each
    audience (applicants, reviewers) with its own time.
39. **Every panel is generic** (author, 2026-11-18; AD-50): what a panel
    does comes from where it is used; the sample's *pool* and
    *interviewers* keys lose any special meaning at AD2.
40. ***Results expected* is free text** (author, 2026-11-18; AD-56): typed
    on Details, shown to applicants as an estimate, never computed.
41. **A Closed exercise stays on `/me`, read-only** (author, 2026-11-18;
    AD-37, AD-28): the operator closes it after the last release, and
    applicants keep seeing it with their released results; Archived drops
    it from `/me`.
42. **A confidential gate hides names on its page and files** (author,
    2026-11-18; AD-65, completing ruling 35's open part): its page and
    files show Dossier IDs, as blind review does exercise-wide; its
    evaluators' dossier is unchanged.
43. **The confidential identity is the Dossier ID** (author, 2026-11-18;
    AD-67): Review Robin receives the Dossier ID in place of the
    application ID; Extract's *Alias key* maps it back. No per-handoff
    alias.
44. **One term: *evaluator*; the root stays *Operator Lobby*** (author,
    2026-11-18; AD-89, AD-90, AD-102): operators and applicants alike
    read *evaluator*.
45. **Withdrawal ends when a gate holding the dossier is sent** (author,
    2026-11-18; AD-30, AD-08): until then an applicant may withdraw
    (Outline-amber, with a confirm). The operator's *Return to draft* is
    a per-row action on Dossiers, and in bulk through the ticks;
    *Generate dossiers* goes.
46. ***Shown to applicants* is modelled per stage** (author, 2026-11-18;
    AD-09): a stage left unticked is hidden from the applicant's
    timeline.
47. **Pills pick many, a segmented control picks one** (author,
    2026-11-18; AD-68, AD-69): multi-select chips use the `.pn-show`
    pill, one-of choices the `.seg` control; no other variant.
48. **A gate reverts to draft until it completes** (author, 2026-11-18):
    as a Review Robin session, a gate may go back to draft while it is
    not closed or completed (*Results in*): not advisable, but kept for
    the extreme case. What is locked is an evaluator fill that is not
    idempotent: once made, it is never regenerated, only edited by hand.
    *Amended by ruling 82: a change recomputes the untouched dossiers it
    reaches, until the session opens.*
49. **Withdrawal and Return to draft follow the gate** (author,
    2026-11-18, amending ruling 45): an applicant may withdraw, and the
    operator return an application to draft, until a gate holding its
    dossier completes, not merely once it is sent.
50. **Checkboxes stay for now; a UI consistency sweep comes later**
    (author, 2026-11-18): the assessment's consistency rows (AD-69's
    checkboxes, AD-70 to AD-86, AD-91 to AD-98) wait for that sweep.
51. **A gate page's pairs can be ticked** (author, 2026-11-19): ticked
    rows narrow *Approve* and *Discard* to themselves, their labels
    saying so (*Approve ticked (n)*, *Discard ticked (n)*); a row's own
    buttons sit at its end, flush right.
52. **Dossiers' columns sort** (author, 2026-11-19): under the stages,
    an information row (kind, counts, rule, lock, *Released*) and then
    the column headers on one line, each with a sort handle. Dossier by
    ID, Applicant by name, Status in its order then date, a gate by its
    chip then its headline result (highest first), an outcome by its
    values in Process's order then date; ties keep the page's order;
    the sort is kept in the tab.
53. **One body per template; paragraphs with a small gap** (author,
    2026-11-19, on AD1L's open question): a template has one subject
    and one body, `[Outcome]` naming the value, never a body per value.
    The body holds paragraphs, separated by a blank line, each shown
    with a small gap (Preview now, the sent email at AD7); a single line
    break stays a line break.
54. **Merge tags are Review Robin's** (author, 2026-11-19): `$tag` or
    `${tag}`, `$$` a literal `$`, an unknown tag left as typed, and a
    default body dropping a line whose tag comes out empty
    (`spec/email_template_editor.md` §6). Apply Desk keeps its refusal of
    another kind's tag (an evaluator's email must never name an
    applicant) and a description beside each tag in *Insert field*.
55. **Layer B is simulated in the tab** (author, 2026-11-19): Send,
    Re-send, Status, Results, link state, Invite and Remind work on sample
    data and are kept in the tab; the bundle is built for real; nothing
    reaches Review Robin until AD2 stores a transfer record and AD6 makes
    the calls (segment AD1M). **Amended** (author, 2026-12-03, segment
    AD2T): Set up, Send, Re-send, the pulls and *Mark concluded* are
    saved on the server, with Review Robin simulated there behind
    `applydesk/review_robin.py` until AD6; Invite and Remind stay in the
    tab until AD7 sends them.
56. **A gate's session name and code are derived and editable**
    (author, 2026-11-19): *exercise name — gate label* and *public
    ID*`-g`*n*, editable until its session opens; a taken code is
    refused as Review Robin's `session_code_conflict`.
57. **A gate concludes when the operator pulls its final results**
    (author, 2026-11-19): after Review Robin's session closes, *Pull
    final results* writes the results and marks the gate *Results in*;
    an earlier pull reads progress only.
58. **A detached gate is concluded by hand** (author, 2026-11-19): a gate
    unlinked in Review Robin (*Detached*) never reaches *Results in* by a
    pull, so the operator marks it concluded on Apply Desk; its results
    are what was last pulled, or entered on Dossiers. Until then it holds
    its stage and the exercise open, as `locks` and `timeline` have it.
    - **Amended** (author, 2026-12-14; AD6's browser check): a *Detached*
      gate may also set up a new Review Robin session, its code proposed
      `<id>-g<n>-2`, its pairs, entries, settings and pulled results kept,
      the unlinked session left alone. Re-linking is not wanted. Built in
      AD6D (closed 2026-12-16,
      `applydesk/guide/archive/segment_AD6D_detached_new_session.md`).
59. **A scratch exercise is held in memory, per browser** (author,
    2026-11-19): until AD2, *New exercise* makes a blank draft the
    operator sets up page by page, each page's *Save* keeping it in the
    server's memory for that browser (an opaque cookie), never on disk,
    lost on a restart or deploy; every page reads it, so the setup flow
    can be walked whole (segment AD1N).
60. **Evaluations is open once a gate is saved** (author, 2026-11-20):
    once AD2 stores exercises, the Evaluations page and a gate's page show
    a gate's evaluators and pairs as soon as the gate is saved on Process,
    not only once the exercise is published. Today they wait for a
    published exercise (`routes_operator._gate_or_404`); AD2/AD3 lift that.
61. **A gate reaches its Review Robin card from Process** (author,
    2026-11-20): the gate's *Gate* card on Process links to its Review
    Robin card on its Evaluations page (segment AD1O).
62. **A panel source may take the whole panel** (author, 2026-11-20): an
    *All* toggle after a panel source's Min and Max gives each dossier
    every member of the panel, the two boxes disabled while it is on, its
    count following the panel as members join or leave (segment AD1O).
    **Amended** (author, 2026-11-20): "adding or removing panel members
    won't make a difference — that gate will simply take all panel
    members as evaluators." Beside an *All* source, each other source
    gives as many as it has, up to its max (the author's choice of three,
    2026-11-20); the Total is then the sources' bounds, disabled, never
    retyped or flagged.
63. **Every toggle has one shape** (author, 2026-11-20, opening the UI
    review): a toggle follows the same rounded sides and height as the
    others, pills (`.pn-show`), segmented choices (`.seg`) and switches
    (`.tl-switch`, `.theme-toggle`) alike, at `--tog-h`; unless it is an
    on/off toggle among a row of buttons, as *All* among a source's
    controls, which keeps the Toggle button's shape (`.btn-toggle`).
64. **The UI review's rulings, checked against Review Robin** (author,
    2026-11-20): Apply Desk need not match Review Robin exactly, but both
    are recognizably one family. The register in
    `applydesk/guide/archive/segment_AD1P_ui_consistency.md` (rows U1–U25) holds
    each ruling; among them RRW's state palette and uppercase pills, a
    native checkbox for a lone setting in a form, Primary first and
    sparingly, RRW's table headers and sort badges, Upload / Download,
    RRW's ISO dates on operator pages, and an operator dossier page.
65. **Links between Process, a gate and its emails, and the gate page's
    layout** (author, 2026-11-20, from mockups): a gate card on Process
    opens its gate page (*Open Gate N →*) and the gate page links back
    (*Set on Process →*); each email ticked on Process links its template
    (*Template →*) and each template links back. The gate page's Review
    Robin card is laid out in two columns, its four files as 2 × 2 tiles
    and its progress, actions first, as a full-width panel
    (`applydesk/guide/archive/segment_AD1Q_gate_links.md`).
66. **A gate may carry its own dates** (author, 2026-11-20, settling the
    corpus sweep's finding S1), amending rulings 26 and 28: a gate's
    *From* and *To* are optional, and an empty pair takes its stage's
    window. What Review Robin receives as Start and End is the gate's
    window, else the stage's (`stages.window`). The spec and the code
    already did this; the ruling records it.
67. **The 2026-11-18 register's last UI rows** (author, 2026-11-21, opening
    AD1R): "String" stays the field type's name, as Review Robin's editor
    has it (AD-92, ruling 64); the switcher's *All applications* stays,
    the host chrome being one contract across three apps (AD-98); Form's
    per-card *Shown* control and its chip words wait for ruling 33's parts
    rather than being reworked first (AD-69, AD-93); Extract's setup card
    says how its `panels.csv` differs from the Panels export rather than
    the two being made one shape (AD-84).
68. **Who sees each dossier item** (author, 2026-11-21), refining
    rulings 26 and 33: a candidate's dossier holds every section of the
    submitted form (when there is one), every gate's results and every
    outcome. ~~Each of those items is shown only to the grants set on it:
    *Applicant* (*Candidate*, ruling 71); *Assigned evaluators*, from named panels or from all;
    *Evaluators*, from named panels or from all. Each grant opens from a
    stage, as ruling 26's parts did; an item opening to two audiences at
    different times carries two grants.~~ Operators see every item, whatever
    its grants. ~~Grants are set on the item itself: a form section's on
    Form, a gate's results and an outcome's on Process.~~ *Who sees an
    item, and when, is set by ruling 79's views.* Recorded now; built
    with the store (AD4 for the form, AD5 for dossiers), and Form's per-card
    *Shown* control (AD-69, AD-93) goes when it is.
69. **The data lives in three places** (author, 2026-11-21): the store,
    the database tables, is the one source of truth and holds everything
    collected (the form, evaluators' responses through Review Robin,
    operator entries) and derived (results, outcomes); the dossier holds
    what must be read on screen, each item shown as ruling 79's views say;
    extraction, for operators, follows the dossier by default and may
    carry more from the store. Now a spec,
    `applydesk/spec/data_and_visibility.md` (AD2R).
70. **The model's first answers** (author, 2026-11-21, on ruling 69's
    open questions): extraction has two primary modes, following dossiers
    (around the data collected) and following the process (around the
    exercise's stages, gates and outcomes), and either may carry what no
    dossier shows, the exercise's settings the clearest case; an operator
    entry is either a dossier item or store-only, and both kinds exist;
    *candidate* is the person or people a dossier is about, an *applicant*
    a candidate who submitted through a Form; a photo is subject to
    visibility grants like any other item.
71. **The model's second answers** (author, 2026-11-21), amending
    rulings 6 and 68: ruling 68's first grant is *Candidate*, not
    *Applicant*, for consistency with ruling 70; a photo follows its
    grants in a blind exercise too, as blind review's redaction covers
    name and identifiers and a photo or screenshot asked for need not
    identify anyone; whether a field goes into the dossier is set on the
    field itself (a form section, a gate's result, an outcome, an operator
    entry), and a field in the dossier ~~needs its visibility grants~~
    is meant to be seen by someone: at least one of ruling 79's views
    shows it.
72. **Scores by hand, and grants live in Apply Desk** (author,
    2026-11-21): an operator sets only outcomes by hand for now; a
    *manual gate*, whose result an operator enters, may come later. Review
    Robin gives no visibility grants at all: who sees what is Apply
    Desk's, through its dossiers (rulings 68–71, 79).
73. **An exercise's Owner and its operators** (author, 2026-11-21): the
    Owner is one of the exercise's operators; there may be others, who do
    everything else on it. Only the Owner adds and removes operators and
    hands ownership to another operator. The Owner cannot be removed,
    only replaced by a handover. Whoever makes an exercise is its Owner;
    the platform super-admin reaches every exercise. People are bound by
    tenant and object ID; one known only by email waits as a pending
    person, bound at first sign-in or straight away from a directory
    search.
74. **How AD2 stores** (author, 2026-11-21): AD2 is a series of segments
    (`applydesk/guide/ad2_series.md`), its database checkable on
    localhost as Review Robin's is. The sample exercises are seeds for
    localhost and tests, never production; a scratch exercise becomes a
    draft exercise in the database. A save names the revision it started
    from and is refused if a newer one exists. Audit uses Review Robin's
    envelope, copied. Nothing is hard-deleted; retention of applicants'
    data comes after AD7. Versions are stored from AD2; what a published
    exercise fixes is AD3's (G2).
75. **Adding people, and who may operate** (author, 2026-11-21): every
    place that adds a person searches by name or email, people already on
    record first, then the institution's directory through Graph, as
    Review Robin's pickers do (`cordware/graph.py`, `search_users`).
    Who may be an operator, and so an Owner, is an allowlist the
    platform super-admin keeps on Apply Desk's admin page, as Review
    Robin's *Users* page admits and revokes operators; an Owner adds
    operators only from it.
76. ***Open form* and *Close form* are Home's next step** (author,
    2026-11-22; AD2C): the action `workflow.steps` already words
    (*Open form…*, *Close form…*) becomes live there, not a button on
    Process.
77. **Candidates is a stage item** *(renamed Populate Dossiers, its role recast: ruling 83)* (author, 2026-11-22; AD2C, replacing
    an invitee list for AD-52): a list of people the operator keeps by
    hand, added through the people search (ruling 75) or a CSV upload.
    It can be a form's roster (who may apply to an *Invitation only*
    exercise) or feed gates directly (ruling 24's exercise with no form,
    its candidates loaded as dossiers).
    At most one per exercise; it may share a stage with the form or with
    gates, or stand alone (ruling 15 otherwise unchanged).
78. **The rule engine runs on the server only** (author, 2026-11-22;
    AD2C, answering ruling 31): rules are evaluated by one server-side
    service, the pages ask it for proposals and checks, and the pages'
    JS evaluator retires.
79. **Visibility is set where people read, not where data is written**
    (author, 2026-11-23), superseding the per-item grants of rulings 26,
    33, 68 and 71:
    - **Each gate × panel** sets what that panel's evaluators see of the
      dossier during the gate, its assigned evaluators and the whole
      panel apart (ruling 68's distinction). Its window is the gate's
      review window, nothing before or after: once its gate closes, an
      evaluator sees nothing of it unless an outcome opens it to them.
    - **Each outcome** sets what becomes visible to candidates and to
      evaluators of past gates, from its release to that audience
      (ruling 38) until the next outcome updates it, or the end of the
      exercise. The next outcome either **continues** what was shown,
      **adds** to it, or **resets** it to what it names alone.
    - **A candidate always sees their own submitted form**, before any
      outcome.
    - **A new item starts hidden from every view**, and the page flags
      an item in the dossier that no view shows: an item in the dossier
      is meant to be seen by someone (ruling 71).
    - **Each field keeps its own switch** (ruling 71): whether it goes
      into the dossier, and a ceiling the views cannot pass (*never to
      candidates*, *never to evaluators*).
    - **Operators see every item**, as before (ruling 68).
    - Built in AD2V (closed 2026-12-11,
      `applydesk/guide/archive/segment_AD2V_dossier_visibility.md`): one
      view per gate, not per gate × panel (author, 2026-12-10); a past
      evaluator reads what the outcome's *Past evaluators* view decides
      (author, 2026-12-11).
80. **A gate's Review Robin session is set up before its rosters**
    (author, 2026-11-25): the gate's page has two steps.
    - *Set up in Review Robin* creates the linked draft from the gate's
      settings and instrument, with no rosters. From then on the Review
      Robin card shows *Open in Review Robin ↗*, a new tab at Review
      Robin's `session_home_url`. A custom gate's instrument is built
      there, at design time.
    - *Send rosters* sends the reviewers, reviewees and pairs once the
      gate is *Ready*.

    The step is manual, offered once the exercise is published, and both
    gate types take it. A gate removed after set-up has its empty draft
    discarded in Review Robin. Amended (author, 2026-11-25): the step is
    also *Set up in Review Robin* at the end of the Process gate
    card, active once the gate's set-up fields are complete, which opens
    the new session's home in a new tab; and *Open in Review Robin ↗*
    goes to the session by its code, through Review Robin's
    `/operator/sessions/by-code/<code>`. Its own segment:
    `guide/archive/segment_23J_linked_setup_first.md`. The link needs no stored
    `session_home_url` now; Apply Desk keeps the gate's transfer record
    (AD2T) and makes the real calls with AD6.

81. **A dossier is its own record, with or without an application** *(its Candidates test, "no form", replaced by "the first item": ruling 83)*
    (author, 2026-11-26; AD-44), settling ruling 32's proposal and
    amending rulings 26 and 77:
    - **From the form**, a dossier is minted at submit or at the form's
      close, the operator's choice (ruling 24); a draft application has
      none.
    - **From Candidates** (ruling 77), where the item feeds gates rather
      than a form's roster, each candidate's dossier is minted when the
      exercise is published, and on each later add. A Candidates item that
      is only a form's roster mints nothing.
    - **Candidates absorbs *Create dossiers* and *Add dossiers*** (ruling
      26): its people search and CSV are the one way in for a candidate
      with no application.
    - **Candidates feed gates when the timeline holds no form** (author,
      2026-11-26, ruling 24's exercise with no form); with a form, they are
      its roster. The at-submit or at-close choice comes with AD4.
    - Built in segment AD2F (`applydesk/guide/archive/segment_AD2F_dossiers.md`).
82. **A change recomputes only the pairs it touches** (author,
    2026-11-26; AD-47), amending ruling 48:
    - **What recomputes:** a dossier the change touches (an evaluator
      leaving a panel, a dossier entered or withdrawn, a dossier now short
      of its min) that is neither approved (ruling 34) nor edited by hand.
      Every other dossier keeps its pairs.
    - **Approved or hand-edited dossiers** are flagged on the gate's page,
      never changed silently.
    - **Nothing recomputes once the session opens** (ruling 29).
    - Built in segment AD2P (`applydesk/guide/archive/segment_AD2P_pairs.md`).

83. **The first item populates dossiers: a Form, or Populate Dossiers**
    (author, 2026-11-26), amending rulings 24, 26, 77 and 81:
    - **Candidates is renamed *Populate Dossiers*.** Each entry on it is one
      dossier, with its person and an optional title: one person may hold
      more than one dossier, so an entry is a dossier, not a person.
    - **An exercise's first item is either a Form or Populate Dossiers**,
      and that item populates the dossier roster. A first Form mints a
      dossier per submission; Populate Dossiers mints one per entry, at
      publish and on each later add (ruling 81).
    - **A Form that is not first adds to dossiers already populated**,
      never mints one: its submission becomes a part of an existing
      dossier (ruling 26). Who it invites is an entry rule over the
      roster, as a gate's, defaulting to every dossier. Someone not on the
      roster cannot apply.
    - **"Invitation only" stops being an eligibility setting**: it is
      Populate Dossiers first, then a Form with an entry rule. A first Form
      is open.
    - **The populating item sets dossiers per person**: one, or up to a
      maximum the operator sets (replacing AD-38's allowance per
      applicant).
    - **Validation** (Process's Outline, publishing, Home's Validate):
      errors when the first item is neither, when Populate Dossiers comes
      after a Form, when a later Form has no entry rule (at most one Form
      and one Populate Dossiers stand); warnings when Populate Dossiers
      has no entries, and when no outcome follows the last gate.
    - **Built**: the rename, the per-person setting, a dossier populated
      and later linked to an application, and validation in segment AD2K
      (`applydesk/guide/archive/segment_AD2K_populate_dossiers.md`); a later Form's entry rule and its
      submissions joining dossiers with AD4.
    - **Amended** (author, 2026-11-27): the item is *Create dossiers*.
      Once a Form exists, *+Create dossiers* is not offered: the Form
      creates the dossiers *(superseded: refused only after the Form,
      ruling 84 as amended 2026-11-30)*. *Create dossiers* may be followed by a Form,
      on its own stage or a later one, which writes to the dossiers it
      made; the Form follows its dossiers per person. A Form after it is
      no longer an error: its entry rule defaults to every dossier (AD4).

84. **The Form chooses who may apply; Create dossiers only creates**
    (author, 2026-11-27), amending ruling 83's amendment:
    - **Three ways in.** (1) *Create dossiers*, then a Form that writes to
      the dossiers made and invites from them. (2) A Form open to anyone
      signed in, creating dossiers as it receives submissions. (3) A Form
      with an invite list, creating dossiers only for invitees who submit.
      In (2) and (3), *+Create dossiers* is not offered *(as amended
      below: not after the Form)*.
    - **The Form's *Who may apply*** is a dropdown: *Anyone signed in*,
      *Invitees*, *Dossiers*. *Dossiers* is greyed out without a Create
      dossiers earlier; with one, the box shows *Dossiers* and cannot be
      changed. *Invitees* shows the invite list (search and CSV, one row
      per person). Dossiers per person bounds each invitee's submissions,
      so no one's dossiers are made in advance.
    - **Details' *Who may apply* retires now**: the Form's dropdown is the
      one place it is set.
    - **Until a Form or Create dossiers exists**, a stage offers only those
      two: *+Gate* and *+Outcome* wait.
    - **Grip handles reorder a stage's items, within the stage**, refused
      with the reason when a move breaks the rules above (the first stage
      begins with a Form or Create dossiers; Create dossiers never after a
      Form).
    - **Built** in segment AD2I (closed 2026-11-27, `applydesk/guide/ad2_series.md`); a Form's
      submissions joining dossiers stay AD4's.
    - **Amended** (author, 2026-11-30): *Create dossiers* is refused only
      after the Form, never before it. A blank first stage ahead of an
      existing Form may take it, turning that Form to way (1); a Form for
      invitees asks first, since its invite list stops applying. Built in
      segment AD2Z rung 7f.
85. **Uploaded photos and scans are kept until the exercise is archived**
    (author, 2026-12-10; answering AD4E's open question on retention):
    an application's photo and document answers are kept, withdrawn or
    not, while its exercise lives, and deleted when the exercise is
    archived. Amends ruling 74's "nothing is hard-deleted" for these
    files only. Not built: archiving deletes nothing yet; the deletion
    comes with the exercise's archive (AD3).
