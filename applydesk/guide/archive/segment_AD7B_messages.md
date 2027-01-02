# Segment AD7B — Messages: Apply Desk sends its email, and says what was sent

**Opened:** 2026-12-31 · **Theme:** the emails operators already write go out, each with a record of whether it went · **Related:** `applydesk/guide/archive/segment_AD7A_outcomes.md` (built first, closed 2027-01-01), `applydesk/guide/todo_master.md` (gates G2 and G5), `cordware/app_mail.py`, `guide/archive/segment_24A_browser_checks.md` (Item 2)

**Ruled.** The author accepted **R1** to **R9** as recommended (2026-12-31). The author split AD7 in two on 2026-12-31. One review sheet covers the whole of it.

## Opportunity

- **Apply Desk sends nothing.** Operators write a receipt, a reminder and outcome notices on Emails, and a release waits until they are written, but no applicant ever gets one.
- **Inviting evaluators is pretend.** *Invite evaluators* and *Remind those not done* record a simulated send in the browser tab. Review Robin emails nobody on a linked session, so evaluators hear nothing.
- **Changes are listed but not told.** Home's *Changes for applicants* fills up, and nothing can clear it (AD3, R6 and R7).
- **Operators cannot post to the timeline.** There is no way to say *Interviews will be held in the week of 9 March*.
- **What sending needs is there.** The host sends from the Cordware notifications mailbox with nobody signed in (`cordware/app_mail.py`).

## Decision

### Who sends, and when (G5)

**R1. All of it goes from the notifications mailbox, with replies going to the exercise's help contact.** With no help contact set, the email says it cannot be replied to.
*Rejected:* sending as the operator: it works only while they are signed in, so a receipt or a timed release could not go. Also a mix of the two: applicants would get one exercise's mail from two addresses.

**R2. Some emails go by themselves; the rest wait for a button.**

| Email | Goes |
|---|---|
| Receipt | By itself, at each submission |
| Reminder to a draft | By itself, 7 days before applications close, once per application |
| Outcome notice | By itself, when the release opens. The release prompt says how many people it will email |
| Corrected or withdrawn result | With the correction, if *Email the people affected* is ticked in its prompt (ticked to start with) |
| Changes to the exercise | When the operator presses *Email everyone concerned* on Home (ruled, AD3 R6) |
| Invitation or reminder to evaluators | When the operator presses it on the gate's page (ruling 55) |
| Announcement | When posted, if *Also email it* is ticked |

*Rejected:* a second press to send outcome notices: with a release set for 9:00, somebody would have to be there at 9:00.

**R3. Apply Desk gets a clock that sends what is waiting.** It runs inside the app every 30 seconds, like the one Utilities has. **It is off until switched on for each server**, so merging this sends nothing to anyone. While it is off, Messages says so and emails wait.
*Rejected:* sending while the applicant's page loads: a slow mail service would hold up their submission. Also sending when an operator next opens a page: a 9:00 notice would go whenever someone looked.

**R4. A failed email is tried again only when that is safe.** If the mail service was busy or could not be reached before the message was handed over, it is retried by itself, up to 5 times over about an hour. If the connection broke while handing it over, it may have gone, so it is not retried: Messages lists it as *May have gone*, and the operator decides. A refusal is *Not sent*. *Try again* works on both, for one person or all ticked.
*Rejected:* retrying everything (some would get two), and retrying nothing (one busy minute would leave a hundred people to chase by hand).

### What operators see

**R5. A new page, *Messages*, in each exercise's Operations row.** It shows what is waiting, sent and not sent, by person, with filters, *Try again*, and each email as it was sent. Home shows a line only when something failed, linking there. This changes AD3's R7, which put the list on Home itself.
*Rejected:* the full list on Home: 300 receipts would bury the rest.

**R6. *Sent* means the mail service took it.** The page says that this does not prove it arrived.
*Rejected:* *Delivered*: the service does not tell us.

**R7. Three more emails get a template on Emails.** *Something changed* (one for the exercise), *Your result was corrected or withdrawn* (one for the exercise), and each gate's invitation and reminder. All start from a default text, so they are never owed and never hold anything back.
*Rejected:* fixed wording: operators would find out what was sent only afterwards.

### The timeline

**R8. One form on Messages, *Add to the timeline*, makes both announcements and milestones.** It has a title, a text, an optional date and *Also email it*. With a coming date it shows as a milestone; without one, as an announcement on the day it is posted. It reaches everyone with a draft or submitted application and anyone invited or named, or only those who submitted. It is not edited once posted: it is taken down and posted again.
*Rejected:* milestones as a kind of stage on Process: every rule about stages, dates and publishing would have to allow for something with nothing in it. Also editing in place: an email already sent would no longer match.

**R9. Each email is kept as it was sent**, readable by the exercise's operators. It goes with the exercise's other data when that is purged.
*Rejected:* keeping only that it was sent: "what did you tell me?" could not be answered once a template changes.

## Semantics

Spec: a new "The Messages page" in `applydesk/spec/applications.md`, and "Emails" in `applydesk/spec/architecture.md`.

- **One person, one email at a time.** Never several people in *To*, so nobody sees another applicant's address.
- **Queued with the thing that caused it.** The waiting email is saved in the same transaction as the submission or the button. If the submission fails, there is no receipt; if the email fails, the submission stands.
- **Never twice.** A unique key per occasion (this receipt, this release and dossier, this change and person) stops a second copy from two servers, a double click or a restart. A server claims an email before sending it. One claimed and not finished after 10 minutes, because the server stopped, is *May have gone*.
- **Written when sent.** Merge tags are filled at the moment of sending. A result corrected while its notice waits is sent corrected; a release withdrawn first cancels its waiting notices.
- **Timed releases.** The clock finds a release that has opened and queues its notices once. If the clock was off at that moment, they go when it next runs.
- **The reminder** goes to those still in draft at that moment. If applications close in under 7 days when it would first apply, or its time passed over a day ago, it is not sent. Moving the closing date later does not send a second one: *Something changed* covers that.
- **Several applications, several emails.** Results and receipts are per application. *Something changed* is one email per person, listing only what concerns them.
- **Told.** *Email everyone concerned* marks the changes told as it queues them; *Nothing to send* dismisses them after asking. A failed email to one person does not bring the change back; that person is on Messages.
- **Blind review.** Emails to evaluators name no applicant, as now. Messages is for operators only.
- **No address on record:** *Not sent*, with that reason.
- **Closed exercise:** what is waiting still goes, and *Try again* works. **Archived:** what is waiting is canceled.
- **Nothing from the past.** The migration marks releases, submissions and gate sends made before this segment as dealt with. Changes still untold stay for the operator to send or dismiss.
- **Samples never send.** On localhost the host's stand-in is used, and Messages shows what would have gone.
- **Pace.** At most 25 a minute from Apply Desk, so 500 people take about 20 minutes, and Messages gives the estimate. The mailbox is shared with the host's other applications. Rung 2 checks the figure against Microsoft's published limit. *(Checked 2027-01-01: a mailbox may send [30 a minute](https://learn.microsoft.com/en-us/office365/servicedescriptions/exchange-online-service-description/exchange-online-limits) and reach 10,000 recipients in 24 hours.)*
- **What an email says.** The result itself, where the operator's template has `$outcome`, and a link. AD7A's note and next steps are not in it: they are read after signing in.
- **Storage.** `message`: exercise, person, address, kind, occasion key, state, attempts, times, the failure's kind, the subject and body as sent. `timeline_entry`: title, text, date, audience, posted and taken down, by whom.

## Judgment calls — decided

- The clock only sends. No state of an exercise depends on it, which keeps AD3's reason for having none.
- A copy of Utilities' clock and claim, not a shared module: three small loops do not yet justify one, and the host must not learn about exercises.
- An applicant first decided after the release opened is emailed then: otherwise nobody would tell them. *(2027-01-01)*
- Someone with a dossier and no application gets no outcome email: they have no page to read the result on. *(2027-01-01)*
- Evaluators are those paired at a sent gate since the outcome before, once each. *(2027-01-01)*
- A release set before this segment for a later time sends no notices unless its time is set again: its operator was told that no email is sent. Someone first decided in it afterwards is emailed then, as in any. *(2027-01-01)*
- Someone whose application was in draft when a result's email went is told once they submit again, unless they have had an email about it. *(2027-01-01, cold read)*
- A mailbox or a sign-in the mail service refuses (401, 403) is tried again like a busy one: it is not a refusal of that email. *(2027-01-01, cold read)*
- *Nothing to send* clears Home's list only: those concerned still see the changes on their exercise page. *(2027-01-01)*
- *Something changed* is on Emails for every exercise, so that page is never empty. *(2027-01-01)*
- An invitation goes once to each person paired, for each session a gate has; pressing again reaches only those paired since. A second copy is *Try ticked again* or a reminder. *(2027-01-01)*
- An entry on the timeline sits in the stage its day falls in, not as a stage of its own. *(2027-01-01)*
- Whoever it is for is asked each time the page opens; its email goes to those it is for when posted. *(2027-01-01)*
- Messages posts and takes down on a closed exercise: there may be more to say. *(2027-01-01)*
- The setting is per server, not per exercise: Process's *Send email* ticks already choose per exercise.

## Blast radius (measured)

Taken 2026-12-31 at `3172e8c40`.

| What | Count | Command |
|---|---|---|
| Lines in Apply Desk calling a mailer | 0 | `grep -rnE "AppMessage\|app_mailer\|GraphMailer" applydesk --include=*.py` |
| Modules on templates and what is owed | 5 | `grep -rlE "EMAIL_FIELDS\|DEFAULT_TEMPLATES\|email_store\|outcome_emails\|workflow\.emails\(" applydesk/*.py` |
| Test files on them | 10 | `grep -rlE "EMAIL_FIELDS\|DEFAULT_TEMPLATES\|email_store\|/emails" applydesk/tests` |
| Modules on recorded changes | 4 | `grep -rlE "ExerciseChange\|changes\.(untold\|concerning)" applydesk/*.py` |
| Files naming the simulated send's log | 2 | `grep -rlE "applydesk-rr-log" applydesk/templates applydesk/tests applydesk/spec` |
| Files drawing the timeline | 9 | `grep -rlE "_timeline.html\|timeline\.of" applydesk --include=*.py --include=*.html` |

## Status

**Closed 2027-01-02**, on the author's word. Built as planned, one PR a rung (#4579 to #4584).

Where it differs from the plan:

- **A mailbox or sign-in the mail service refuses** is retried like a busy service, not listed as a refusal.
- **Evaluators are called as Panels names them** on a gate's page, on Messages and in the email, not by address, when they have never signed in.
- **With every stage hidden from applicants**, what was posted is their timeline on its own (Codex on #4584).

**Reads.** `diff-reviewer` read three times. Rungs 1 to 3: six defects; the worst were an email written while a *Lock* was still open giving the old result with no correction after it, and two emails for a result withdrawn and given again before the clock ran. Rungs 4 to 6: nobody emailed wrongly or twice; after a refused *Post*, Messages' filters led to an error, and five smaller ones. The browser run's fixes: four small ones. All fixed, but for two behaviors the spec states: *Invite* goes to those paired when it is sent, and an entry's email is not sent to someone who went back to draft before it was written.

**The agent's run** passed all eleven steps, after its first runs found faults that were fixed in rung 6: evaluators called by address, two clocks in different formats, text tight under buttons, and the practice data's links and contact. An agent looked at its pictures; older faults it saw on other pages went to the author.

**The author's look** (24A Item 2's second unit). The author read the review sheet, 57 pictures, and did not walk the list: **every picture was accepted, and nothing was asked for.** What the sheet could not settle:

- real email, the author's check on Azure (`applydesk/guide/things_to_check_in_browser.md`);
- the timeline with every stage hidden, built after the sheet was made: the agent looked at a picture of it, and a test holds it.

**Ruled at the sheet** (2027-01-02): evaluators may be invited once the rosters are sent, before the Review Robin session opens, and see the exercise while they wait. A waiting release still opens on time when Process adds an email nobody has written.

**`spec-writer` at the close** made four small corrections and left nothing to decide.

## PR ladder

1. **PR 1 — Scaffold.** Lands: the *Messages* tab and page with placeholder rows, Home's two buttons, *Add to the timeline*, all inert. Records `main`'s SHA. Must not touch: what is saved.
2. **PR 2 — The queue and the clock, with receipts** (R1, R3 to R6, R9). Lands: `message`, the clock and its setting (off), retries, Messages reading real rows.
3. **PR 3 — Outcome notices, corrections and the reminder** (R2, R7).
4. **PR 4 — Changes to the exercise** (AD3 R6). Lands: *Email everyone concerned*, *Nothing to send*, the template.
5. **PR 5 — Evaluators' invitations and reminders** (ruling 55). Lands: the gate templates, real sends in place of the simulated ones. Must not touch: what is sent to Review Robin.
6. **PR 6 — The timeline's entries** (R8), and the last build rung: the local scenario, the browser checks, and the `diff-reviewer` read. Past about 1,500 changed lines, an earlier read is taken after PR 3.

Then the trial in 24A Item 2, on the whole segment: the agent's run and review sheet, which the author reads in place of walking the list (author, 2027-01-01). Real email is the author's check on Azure, after an import and with the clock switched on: one exercise, only the author's own address.

## Definition of done

- Two clocks running at once send each email once (test, on Postgres)
- A break while handing over is never retried by itself; a busy service is (test)
- With the setting off, nothing is sent and Messages says so (test)
- No email is queued for anything that happened before the migration (test)
- A release set for later queues its notices only once it has opened, and none if withdrawn first (test)
- *Send (simulated)* and its log in the tab are gone
- `Status` records what the author found in the review sheet, and anything it could not settle
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD7B` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `applydesk/guide/todo_master.md` entries deleted; plan moved to `applydesk/guide/archive/` + index row

## Open questions

- R1 to R9: ruled 2026-12-31, as recommended.
- A release waiting for its time, to which Process then adds an email nobody has written: kept as built (author, 2027-01-02). The release opens on time, the email is *Not sent: its wording is not written*, and the operator writes it and presses *Try ticked again*.
- When to switch the clock on for a server: the author, after the check on Azure.

## Out of scope

- Proof that an email arrived, or was opened: the service gives neither.
- Attachments, formatted email, and a choice of days for the reminder: not asked for.
- Emailing evaluators about resubmitted applications (AD3): they always read the latest.
- Review Robin's own scheduled email: `guide/segment_14G_scheduled_email.md`.

## Doc impact

- `applydesk/spec/applications.md` — "The URL map", "The Emails page", "Changes for applicants", "The timeline", "The Evaluations page", a new "The Messages page": sending, the templates, the timeline's entries.
- `applydesk/spec/architecture.md` — "Package layout", "The database", "Emails", "Audit": the clock, `message`, `timeline_entry`, the events.
- `applydesk/spec/data_and_visibility.md` — emails kept as sent, and who reads them.
- `applydesk/spec/permissions.md` — "What each may do on an exercise": sending, trying again, posting to the timeline.
- `docs/deployment.md` — the clock's setting.
- `applydesk/guide/things_to_check_in_browser.md` — the browser checks, and the one on Azure.
- `applydesk/README.md` — the plan's row, moved to the archive at the close.
- `applydesk/guide/todo_master.md` — G2, G5, "What a linked Review Robin gate still needs" and this half's entries, deleted at the close.
