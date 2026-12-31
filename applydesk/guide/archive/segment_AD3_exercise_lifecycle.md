# Segment AD3 — An exercise's close, its form's close, and changes after publishing

**Opened:** 2026-12-30 · **Theme:** what happens by itself, what an operator does, and what people are told, from publishing to the archive · **Related:** `applydesk/guide/todo_master.md` (the AD3 row, gates G2 and G3, "Kept, by stage"), `applydesk/guide/archive/rulings_ad1_ad4.md` (rulings 14, 15, 25, 40, 41, 60, 85), `applydesk/spec/applications.md`

**Ruled.** The author accepted **R1** to **R9** below as recommended (2026-12-30).

**Closed 2026-12-31.** See `Status`.

## Opportunity

- **The form does not close when it says it does.** At its stage's end, submitting stops (`submissions.is_open`), but the form still reads *Open* and its stage turns *Overdue* until an operator presses *Close form*. Once pressed, that is final: a form closed by mistake cannot be reopened, even by moving the end date.
- **A submitted version is lost on resubmission.** *Return to draft* and the save after it overwrite `Application.answers`. If a gate was already sent, nobody can see what its evaluators read, or that it has changed.
- **An exercise cannot be closed.** The pages know *Closed* (`/me` keeps such an exercise read-only, ruling 41), but nothing sets it. Archiving takes the exercise off `/me` with no step between.
- **Archiving keeps every photo and scan**, against ruling 85.
- **Applicants are not told of a change.** A closing date moved after publishing shows only as the new date.
- **Smaller:** *Results expected* cannot be typed (ruling 40); Evaluations hides a draft exercise's gates (ruling 60); downloads leave no audit event.

## Decision

This settles two gates: G3 (R1 to R4) and G2 (R5 to R7). R8 and R9 cover closing and archiving, whose outline was ruled before.

### G3: the form's close, and versions

**R1. The form closes by itself at its stage's end.** Its state is worked out from the date, so it reads *Closed* at the minute submitting stops, and the stage turns *Completed*. Moving the end later opens it again. *Close form* stays, for closing early.
*Rejected:* waiting for *Close form* (today: the page says *Open* while submitting is refused). Also a timed job that writes the state: the package runs none, and a missed run would leave it wrong.

**R2. Nothing else happens by itself.** The next stage begins by its own dates. A gate is still sent by the operator, who decides which dossiers enter first. Drafts stay drafts, unsubmitted.
*Rejected:* sending the next gate automatically: rows may be undecided, and sending creates a Review Robin session.

**R3. Every submitted version is kept, and a gate notes which version it was sent.** Each submit stores a numbered copy of the answers. Evaluators go on reading the latest submitted version, as they do now.
*Rejected:* freezing what evaluators read at the send (ruling 25's first form, deferred 2026-12-09). They would review an application its applicant has since corrected at the operator's own request.

**R4. An earlier response stands after a resubmission, and the operator is warned.** Where a dossier was submitted again after its gate was sent, Evaluations and Dossiers say so, naming both versions; the operator decides whether to ask for another review. *Return to draft* gives a stronger warning once a sent gate holds the dossier.
*Rejected:* discarding the response: it throws away an evaluator's work, perhaps over a typo. Also asking the operator to confirm each one before results can be pulled: it holds up a whole gate.

### G2: changes to a published exercise

**R5. Four changes count as worth telling people about:**

| Change | Who is told |
|---|---|
| The date applications close moves | Everyone with a draft or submitted application; on an invitation-only exercise, also invitees who have not started |
| The form is published again with its questions changed | Everyone with a draft or submitted application |
| *Results expected* changes | Everyone with a submitted application |
| The exercise is closed before its last release | Everyone with a draft or submitted application |

Everything else (name, description, help contact, wording of emails, panels, a gate's own dates) counts as an edit. Evaluators are not in the table: a gate's dates reach them from Review Robin.
*Rejected:* announcing every edit (the baseline calls this noise), or letting the operator mark any edit as important, which makes what applicants hear depend on who edited.

**R6. AD3 records and shows each change; AD7 emails it.** The applicant's exercise page lists the changes that concern them (*Closing date moved from 3 March to 10 March*, with when). Home lists the same for the operator. When AD7 arrives, the operator sends everything not yet told as **one** email, when they choose; *Nothing to send* clears the list.
*Rejected:* sending at each save. Three saves in ten minutes would be three emails.

**R7. A failed send never undoes the change.** It is listed on Home as not sent, by person, with *Try again*. AD7 builds this; it is ruled here because it settles what AD3 stores.

### Closing and archiving

**R8. An Owner closes an exercise from Home, and can reopen it until it is archived.** *Close exercise…* is offered once every stage is Completed. Before that it is still there, but lists what is outstanding (a gate still out, an outcome not released) and asks for a tick and a reason, for an exercise called off. A closed exercise is read-only for operators; downloads still work; `/me` stays as ruling 41 has it, and withdrawal ends.
*Rejected:* closing by itself after the last release: a release can be withdrawn and corrected.

**R9. A published exercise is closed before it is archived, and archiving deletes its photos and scans at once, for good.** The confirmation gives the number of pictures and says *Restore* does not bring them back. Their record stays (file name, size, when deleted). A draft exercise is archived directly, as now.
*Rejected:* a waiting period before deletion: it needs a timed job. Also deletion at the close: a closed exercise can be reopened.

## Semantics

- **Form state** (spec: "The form's state"). *Closed* if stored closed, or stored open and past the end in the exercise's timezone. A form with no end closes only by *Close form*. *Reopen form* (new) undoes *Close form*: refused past the end (move the end first), once a gate after the form has *Results in*, or once the exercise is closed. Closing by date writes no audit event, as nobody acted; Home says *Closed on its date*.
- **Two operators at once:** `move_form` keeps its lock and its check on the state it moves from.
- **Versions.** Numbered from 1 per application, written in the submit's own transaction, never changed. A copy holds the answers, the form version, when, and each picture's `sha256`, not the picture: a replaced picture is not kept, and the older version says *picture since replaced*. The migration writes version 1 for each submitted or withdrawn application from what it holds now; earlier overwritten versions cannot be recovered. Samples keep deriving theirs.
- **A gate's note.** At each send, the transfer stores each entered dossier's version number. A dossier with no application behind it has none. A transfer from before AD3 has no note, and no warning is shown for it.
- **The warning says what is known:** *Submitted again on 4 March, after this gate was sent (version 1 sent, version 2 now)*. It does not say which version an evaluator read, as Review Robin does not report when each response was written.
- **Changes.** One row per change: kind, before, after, who, when, and told or dismissed when. Compared with the last value people were told or shown: moved and moved back before anyone is told, it leaves the list. Recorded only once the form has opened; a republish of an unedited form is no change.
- **Exercise states.** Draft, Published and Completed stay worked out from the stages; Closed and Archived are stored (`closed_at` beside `archived_at`). One transition table: Published or Completed to Closed, Closed to Published or Completed (reopen), Closed or Draft to Archived, Archived back to where it was (restore). Everything else is refused with a key.
- **Already archived before AD3:** untouched by the migration. Its pictures stay until someone restores and archives it again.
- **Archiving several at once** (the Lobby's panel): one published, unclosed exercise refuses the lot, naming it, as an Owner's check does today.
- **An unfinished gate at the close:** its Review Robin session is left alone, and the confirmation says so. Its evaluators lose their dossier pages, and its results cannot be pulled until the exercise is reopened.

## Judgment calls — decided

- "Closed" is qualified wherever both could be meant: *Applications closed*, *Exercise closed* (AD-37).
- An Owner closes and reopens, as an Owner archives; any operator closes the form.
- *Results expected* is free text of at most 80 characters and stays editable after publishing.
- Ruling 60 shows a draft's gates read-only, with *Set up* off and the reason given.
- An export's audit event records who, which file and how many rows; never contents.
- Once a gate after the form has *Results in*, moving the form stage's end later no longer opens the form (author, 2026-12-30, amending R1): the date changes, the form stays closed, and Home says why.
- The exercise also stores who closed it (`closed_by_id`), as the accepted mock-up names them (2026-12-30).
- A deleted picture's "size" is its width and height, which the row already kept; dossiers leave its file name out, as it could name a blind exercise's applicant (2026-12-30).
- *Duplicate settings only* does not copy *Results expected*: it is the original's date (2026-12-30).
- A new timezone moves the closing date, so it is recorded as that change (2026-12-30).
- The two CSVs a page makes in the browser (Dossiers, Panels) are not audited: nothing reaches the server (2026-12-30).
- A closing date's change is hidden, not deleted, while the form or the exercise is closed by hand, or its stage is in draft (2026-12-30).

## Blast radius (measured)

Taken 2026-12-30 at `4b9922535`, from `applydesk/`.

| What | Count | Command |
|---|---|---|
| Modules and templates reading the form's state | 9 | `grep -rln "form_state(" *.py templates` |
| Readers of the exercise's status | 5 | `grep -rln "exercise_status(" *.py` |
| Modules refusing or filtering on `archived_at`, each to treat a close too | 15 | `grep -rln "archived_at" --include=*.py --exclude-dir=tests --exclude-dir=alembic .` |
| Places naming `expected_outcome` | 9 | `grep -rn "expected_outcome" *.py templates` |
| Download routes to audit | 2 | `grep -n 'name="applydesk_gate_bundle_file"\|name="applydesk_extract_file"' routes_operator.py` |
| Test files naming the form's close | 2 | `grep -rl "form_closed\|Close form\|form/move" --include=*.py tests` |
| Test files naming return to draft | 5 | `grep -rl "return_to_draft\|returned_to_draft" --include=*.py tests` |
| Test files naming archive | 13 | `grep -rl "archive" --include=*.py tests` |

Schema: two new tables (submitted versions; changes), three new columns (`exercise.closed_at`, `exercise.expected_outcome`, the gate transfer's versions), and `application_photo.content` made nullable beside a new deleted-at column. Three migrations, on Apply Desk's own chain.

## Status

**Closed 2026-12-31.** The eight rungs landed in the ladder's order, one PR each (#4548 to #4555), the plan before them (#4547). Four follow-ups and the fixes from the author's checks came after.

Intended vs done:

- **As planned:** R1 to R9, three migrations, no page of its own; nothing is emailed (AD7).
- **R1 amended:** a later end does not reopen the form once a gate after it has *Results in* ("Judgment calls").
- **Added after rung 8:** one way to lock an exercise (`applydesk/exercise_lock.py`) with a check that every store uses it (#4556), and each post that changes an exercise raced against its close (#4557); a closing date moved back is told to whoever began in between (#4558); the Lobby's *Delete* removes pictures as an archive does (the author, 2026-12-31; #4559).
- **From the author's browser checks (2026-12-31, all passed):** *Close exercise*, *Delete* and *Delete all* are off until their box is ticked, as Review Robin's; Dossiers' two return buttons wait for *Unlock*; space under the two bulleted lists.
- **R4 narrowed at the checks** (the author, 2026-12-31): an application submitted again goes back to undecided at each gate not yet sent, so the operator looks at the new version. A gate already sent keeps its entry with R4's warning, since clearing it would hold up a review (#4561).

The 35 steps were also run by the agent in a headless Chromium: 34 passed, and the other was a fault in the list's wording.

Reads: six `diff-reviewer` reads. Rungs 1 to 3, seven findings, all handled; rungs 4 to 6, five and some nits, all fixed; rungs 7 and 8, nine and some nits, eight fixed and one ruled by the author; #4557 to #4559, points fixed. The fixes after the checks took one more: in two parts, six findings, five fixed and one in a checklist section deleted here. The resubmission rule took the sixth: five findings, among them a send still waiting for its answer counted as not sent, all handled. `spec-writer` at close: two one-line gaps fixed (`architecture.md`'s audit events, `permissions.md` §3).

## PR ladder

1. **The form closes on its date** (R1, R2). `workflow.form_state` derives it; *Reopen form*; Home's and `/me`'s wording. No migration.
2. **Versions kept** (R3). The table, its backfill, the write at submit, the transfer's note. No page changes.
3. **The version warnings** (R4). Evaluations, Dossiers, *Return to draft*'s prompt, and the earlier versions readable on the operator's dossier page.
4. **Scaffold: closing.** Home's *Close exercise* card and the archive confirmation, real copy, inert controls. The author checks the shape before rung 5.
5. **Close and reopen** (R8). `closed_at`, the transition table, every refusal, `/me`. Must not touch archiving.
6. **Archiving** (R9). Close first; the pictures deleted; the pages' *picture deleted*.
7. **Results expected and changes** (R5, R6; ruling 40). The Details field, the change record, the two lists. Sends nothing.
8. **Evaluations before publishing; downloads audited** (ruling 60 and "Kept, by stage").

`diff-reviewer` reads at rungs 3, 6 and 8: the whole would pass 1,500 changed lines.

## Definition of done

- A test sets the clock past the form's end: the form reads *Closed*, the stage *Completed*; moving the end later reads *Open* again.
- A test submits, returns, edits and submits again: two versions are held, the first unchanged, and the gate sent between them shows the warning.
- A test walks the transition table: every pair not in it is refused.
- A test archives an exercise with pictures: no picture bytes remain, the records do, and *Restore* leaves them deleted.
- Each new audit event type is in `EVENT_SCHEMAS`; both download routes write one.
- `applydesk/guide/things_to_check_in_browser.md` has a section for rungs 1, 3, 5, 6, 7 and 8.
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD3` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- None. R1 to R9 accepted as recommended (author, 2026-12-30).

## Out of scope

- Sending any email: AD7.
- Purging applications, dossiers or the audit log, and retention generally: after AD7 (ruling 74h).
- More time for one applicant after applications close: no request for it; moving the end is the route.
- Telling Review Robin that an exercise closed: a cross-app change with no need shown.
- Warning evaluators themselves of a newer version: they always read the latest; revisit if asked.
- C2, C4 and C5: they stay on `applydesk/guide/todo_master.md`'s small list.

## Doc impact

- `applydesk/spec/applications.md` — "The form's state", "Exercise Home", "Details", "Dossiers", "The Evaluations page", "Extract data", the Archive and `/me`: the close, versions, changes, *Results expected*, ruling 60.
- `applydesk/spec/architecture.md` — the new tables and columns, the transition table, "Photo answers", the audit events.
- `applydesk/spec/data_and_visibility.md` — kept versions, pictures deleted at archive, downloads recorded.
- `applydesk/spec/permissions.md` — who closes and reopens an exercise and its form.
- `applydesk/guide/ad3_plus_deferred_findings.md` — strike AD-37.
- `applydesk/guide/things_to_check_in_browser.md` — a section per rung with something to see.
- `applydesk/README.md` — the plan's row, moved to the archive index at close.
- `applydesk/guide/todo_master.md` — the AD3 row, gates G2 and G3, and AD3's kept list, deleted at close; G2's sending half moves to AD7.
