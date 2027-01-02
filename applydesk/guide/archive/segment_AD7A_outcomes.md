# Segment AD7A — Outcomes: a set release time, corrections, and notes to applicants

**Opened:** 2026-12-31 · **Theme:** an outcome opens to people when the operator says, and changing one afterwards leaves a record · **Related:** `applydesk/guide/archive/segment_AD7B_messages.md` (built after this one), `applydesk/guide/todo_master.md` (gate G7), `guide/archive/segment_24A_browser_checks.md` (Item 2)

**Ruled.** The author accepted **R1** to **R8** as recommended (2026-12-31). The author split AD7 in two on 2026-12-31. This half sends no email.

## Opportunity

- **A release cannot be timed.** *Released* takes effect at *Lock*. To open results at 9:00 on Monday, someone has to press it at 9:00 on Monday.
- **A changed result leaves no trace.** After a release, *Unlock*, another value and *Lock* change what the applicant reads at once. `outcome_decision` is overwritten, the page still gives the original release date, and the audit event holds only counts. Nobody can say what the applicant was first told.
- **Releasing again loses the first release.** `outcome_release` has one row per outcome and audience, reused with a new `released_at`.
- **A result can vanish.** Renaming an outcome's value on Process retires the old value, and `stages.released_results` skips a value the outcome no longer lists. The applicant's result disappears without a word. (From reading the code; rung 3 starts with a test that shows it.)
- **A release has no real time.** *Lock* stores midday of the exercise's day (`sample_data.midday`), whatever the hour.
- **An applicant gets one word.** There is nowhere to say why, or what to do next.
- **Process's *Update timeline* ticks do nothing** (AD-09). Whom a release reaches is taken from who is emailed.

## Decision

### Release (G7)

**R1. A release is now, or at a set date and time.** Ticking *Released* on Dossiers asks *Now* or *At* a date and time, on the day or later. Until then only operators see it, as *Opens 5 Mar 2026, 09:00*. The time is checked whenever a page is read, so nothing has to run at 9:00. One time serves applicants and evaluators.
*Rejected:* a time per audience: evaluators learning a result first is the leak an embargo prevents. Also a time per dossier, which the baseline allowed: no use for it has come up.

**R2. The time is in the exercise's time zone.** If the time zone changes before the release, 09:00 stays 09:00, as a closing date does. A release that has already opened never moves.
*Rejected:* keeping the same instant: the operator typed 09:00 and would find 08:00.

**R3. Before it opens, anything may change freely.** Values, the time and the release itself are edited as now, and applicants are told nothing, as they saw nothing.

### After it has opened (G7)

**R4. A correction asks for a reason and keeps the old result.** When *Lock* would change results people can already see, it first lists them (*3 released results will change*) and asks for a reason, for operators only. The applicant sees the new result with *Corrected 4 Mar 2026, 10:12*. The page does not repeat the earlier result. Operators see each earlier result on the dossier's page: what it said, from when to when, who changed it and why.
*Rejected:* refusing the change until the whole release is withdrawn: one typo would hide everyone's result. Also showing the applicant the earlier result: someone who had not yet looked would learn what they nearly got.

**R5. A withdrawn release says so.** Withdrawing asks for a reason. Each applicant whose result was showing sees *This result was withdrawn on 4 Mar 2026* and the help contact, until it is released again. Setting one applicant's result back to *Pending* does the same for that applicant.
*Rejected:* the result just disappearing, as now: the applicant would think they had misread it.

**R6. A released outcome's values are fixed on Process.** While released or waiting to open, its values cannot be renamed, removed or reordered; one may be added at the end. Process says to withdraw the release first.
*Rejected:* carrying the change through to results already shown: a hundred people's results would change from a setup page.

### What applicants read

**R7. Each result may carry a note and next steps.** Two optional plain-text boxes per applicant and outcome. They are filled by *Upload CSV*, through two more columns per outcome (`Selection: Note`, `Selection: Next steps`), or by *Set ticked rows* for many at once. *Download CSV* writes them too. Applicants see them under the result; evaluators never do. Once released, changing one is a correction (R4).
*Rejected:* one text per outcome value on Process: it cannot say anything to one person, and there would be two places to look. Also a separate import page: *Upload CSV* already matches by ID, lists unknown IDs and changes nothing until *Apply*.

**R8. *Update timeline* decides who a release reaches.** Ticked for Applicants by default; for Evaluators, wherever they are emailed today, so nothing changes for existing exercises. *Send email* needs it ticked, as an email must not point to a page that shows nothing. An outcome with neither ticked cannot be released.
*Rejected:* removing the ticks (evaluators could then be shown a result only by emailing them).

## Semantics

Spec: `applydesk/spec/applications.md` "The Dossiers page" and "The Process page", unless said.

- **What "released" means in code.** `stages.Outcome.released` stays empty until the time has passed, so its 11 readers are safe as they are; a new field carries a release still to come. Applicants, evaluators, Visibility and downloads therefore all open together.
- **Before opening, applicants see nothing of it.** The timeline keeps saying *expected*; the set time is for operators.
- **Editing across the opening moment.** The server decides under the exercise's lock. If the release opened while the table was unlocked, a change to it without a reason is refused, saying it has just opened.
- **A time already past** is refused. So is a change of time zone that would bring a waiting release forward into the past.
- **A result first set after the release** (it was *Pending*) is not a correction. It shows from when it was set, not from the release date.
- **A value changed and changed back before *Lock*** is no change, as now. Changed back in a later *Lock*, it is a second correction.
- **Released again after a withdrawal:** a new release row. A result that differs from the one last shown reads *Corrected*; the same one reads as released on the new date.
- **A correction to a result later gates depend on.** The prompt counts the dossiers already entered in a later gate. The entries stay; the operator decides.
- **Emails owed** hold back a timed release as they do one made now.
- **Closing the exercise** with a release still to open: *Close exercise* lists it with its time as outstanding, and it still opens then. Corrections need the exercise reopened.
- **Notes.** Up to 2,000 characters each, line breaks kept, no formatting or merge tags. A blank CSV cell leaves the text alone and `-` clears it, as for values. A note on a *Pending* result is kept and shown to nobody. A value cleared to *Pending* keeps its note.
- **CSV columns.** An exact match to an outcome or gate label wins over the `: Note` form.
- **Storage** (`applydesk/spec/architecture.md` "Cells"). `outcome_release` gains `opens_at` (empty: at once) and `reason`, and holds one live row per outcome and audience with the withdrawn ones kept. `outcome_decision` gains `note` and `next_steps`. A new `result_change` holds each result that stopped showing: dossier, outcome, value and its label, texts, shown from and until, corrected or withdrawn, by whom, why. It is written in the same transaction as the change.
- **Existing releases** stay open and keep their dates. Their time of day was never recorded, so only the day is shown.
- **Samples** use their fixed day, as now.

## Judgment calls — decided

- History is written when something changes, not when a release opens: nothing runs at that moment.
- Corrections show at once. A mistake people are reading should not wait for a set time.
- The reason is required for corrections and withdrawals, though it is optional for a hand-set cell today: these are the ones asked about later.

## Blast radius (measured)

Taken 2026-12-31 at `3172e8c40`.

| What | Count | Command |
|---|---|---|
| Modules reading a release | 11 (25 lines) | `grep -rlE "\.released\b\|released_results\|released_to\(" applydesk/*.py` |
| Modules using the two tables | 5 | `grep -rlE "OutcomeRelease\|OutcomeDecision" applydesk/*.py` |
| Templates showing or setting one | 5 | `grep -rlE "\.released\|results\(\|data-ap-release\|data-rel=" applydesk/templates` |
| Test files on releases and cells | 8 | `grep -rlE "released_results\|OutcomeRelease\|OutcomeDecision\|dossiers/cells\|release_lock" applydesk/tests` |
| Calls dating something at midday | 3 | `grep -rnE "sample_data.midday\(" applydesk/*.py` |

## Status

**Closed 2027-01-01**, on the author's word. Built as planned, one PR a rung (#4570 to #4574), then two after the browser checks: #4575, five fixes, and #4576, the applicant's results ruled off.

Where it differs from the plan:

- **R7's storage.** The note and next steps are in a table of their own, `outcome_text`: a *Pending* result has no decision row, and its note is kept.
- **R8's ticks** are two columns on `outcome`. Existing outcomes keep the audiences their emails named, so one that emailed evaluators alone still reaches evaluators alone. A change is read at the next release; one still to open follows the ticks as Process saves them (R3).
- **A correction lists what stays** (#4575). The panel names the note and next steps an applicant will go on reading under a changed result.

**Reads.** `diff-reviewer` read three times. Rungs 1 to 3, past 1,500 lines: a browser test left failing, the help contact missing from a withdrawn result, a downgrade that lost when a timed release opened. Rungs 4 and 5: a release still to open did not follow changed ticks. #4575: a label still over a date that wraps to three lines. All fixed.

**The agent's run** passed seven of nine steps; the two that differed were the list's wording. Two agents looking at its pictures, with the run, gave 27 findings. Five were fixed in #4575; the rest went to the author.

**The author's walk** (24A Item 2's first unit). The author read the review sheet, then walked all nine steps in the app by hand; they passed. **The walk found nothing that the sheet should have shown and did not.** The author's one finding, that an applicant's results ran together, came from a picture in the sheet; the run and both looking agents had passed over it. The author called the trial a success, noting that what a manual check catches is usually something visual, and asked that the sheet be larger and read strictly top to bottom: on a laptop, pictures side by side were small and confusing.

**`spec-writer` at the close** made six small corrections and raised two points. A release that reaches evaluators alone also asks for a reason when changed: kept, and the spec says so. An email Process adds to a release already waiting is not checked, so it can open with that email unwritten: nothing is sent yet, so it goes to AD7B's open questions.

## PR ladder

1. **PR 1 — Scaffold.** Lands: the release, correction and withdrawal prompts on Dossiers, with inert controls. Records `main`'s SHA. Must not touch: what is saved.
2. **PR 2 — A timed release** (R1 to R3). Lands: the migration for `outcome_release`, real times, the check on read, Home's and Dossiers' *Opens …*. Must not touch: changes to released results.
3. **PR 3 — Corrections and withdrawals** (R4 to R6). Lands: `result_change`, the reasons, the applicant's lines, the dossier page's history, Process's fixed values.
4. **PR 4 — Notes and next steps** (R7). Lands: the two columns, *Upload CSV*, *Download CSV*, *Set ticked rows*, the applicant's page.
5. **PR 5 — Who a release reaches** (R8), and the last build rung: a local scenario with one release open and one waiting, the browser checks, and the `diff-reviewer` read.

Then the trial in 24A Item 2: the agent's run and review sheet, the author reads the sheet, then walks the list. No rung.

## Definition of done

- A result with a time still ahead is absent from `/me`, the dossier pages and every participant download, and present a minute after it, with nothing run between (test, both audiences)
- Correcting, withdrawing, clearing and re-releasing each leave the earlier result, its times, who and why (test)
- Renaming a released value is refused (test)
- Upload, download and upload again changes nothing, notes included (test)
- The migration runs up, down and up on SQLite and Postgres with released, withdrawn and re-released rows in place
- `Status` records what the author's walk found that the review sheet did not
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD7A` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `applydesk/guide/todo_master.md` entries deleted; plan moved to `applydesk/guide/archive/` + index row

## Open questions

None. R1 to R8 ruled 2026-12-31, as recommended.

## Out of scope

- Any email, including telling people of a correction: AD7B.
- Announcements and milestones: AD7B.
- Renaming an outcome's value while keeping its key: it waits on a different values editor (`applydesk/process_store.py`).
- A reason for each cell set by hand, and how long the history is kept (after AD7, with the purge).

## Doc impact

- `applydesk/spec/applications.md` — "The Dossiers page", "The Process page", "Exercise Home", the applicant's exercise and application pages: timed releases, corrections, withdrawals, notes, the two CSV columns, *Update timeline*.
- `applydesk/spec/architecture.md` — "The database", "Cells", "Audit": the columns, `result_change`, the events.
- `applydesk/spec/data_and_visibility.md` — who sees what: notes to applicants only; earlier results to operators only.
- `applydesk/spec/permissions.md` — "What each may do on an exercise": correcting and withdrawing, any operator, as releasing.
- `applydesk/guide/things_to_check_in_browser.md` — the browser checks.
- `applydesk/guide/ad3_plus_deferred_findings.md` — strike AD-09.
- `applydesk/README.md` — the plan's row, moved to the archive at the close.
- `applydesk/guide/todo_master.md` — G7 and this half's entries, deleted at the close.
