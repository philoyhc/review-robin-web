# Things to check in a browser: Apply Desk

Browser checks owed on merged Apply Desk changes that the test suite cannot
settle: layout, in-browser behavior and what a page shows. Every PR that
owes one adds a section here, as Review Robin's register does
(`guide/things_to_check_in_browser.md`). Tick a row when it is checked;
once every row in a section is ticked, delete the section, so this file
lists only what is owed.

Run them locally at `http://127.0.0.1:8000/applydesk/` (`uvicorn`, fake
auth), as Local Operator, the super-admin. A second person needs no
restart: *Switch to …* in the account menu.

## Run order (2026-12-23)

Two sittings, one per seed. The sections below are in walking order. Tick
rows in their own sections as they pass; this section goes when they are
all ticked. **Stop the server before each seed**; `--reset` empties the
local Apply Desk database first.

1. **The ordinary exercises.** *Community Project Grant 2027* and *Peer
   Mentor Nominations 2027*, on the real day:

   ```
   alembic -c applydesk/alembic.ini upgrade head
   python -m applydesk.seed --reset
   ```

2. **The samples.** RA-2027 (*Recruitment and Selection of Residential
   Assistants*), TEA-2026 and three more, on their fixed day, 17 Nov 2026,
   with Review Robin simulated:

   ```
   python -m applydesk.seed --reset --samples --visibility
   ```

## Sitting 1: the ordinary exercises

### Telling one's applications apart

- [ ] On *Community Project Grant 2027* at `/applydesk/me`, submit an
  application, withdraw it and start another. The *Apply* card lists two
  links, *Application 1* and *Application 2*, each with its state and when
  (a draft: *started* and when) on the line below, at phone width too. A double
  line parts the two, and them from what follows. Each page's
  heading and breadcrumb carry the same name.

### Nominated evaluators (#4495)

On *Community Project Grant 2027*. Change `/operator/exercises/` in its
address to `/me/exercises/` for the applicant's page, and submit an
application there naming `vera.sato@example.edu` as *Mentor*.

- [ ] **The gate's evaluators are whom the applicant named.** On Process,
  Gate 1's *Evaluators*: *Kind* *Nominated*, its question *Mentor*, *Min*
  0, *Max* 1, *Total* 0 to 1; *Save*. On Dossiers, *Unlock*, tick the
  *Submitted* rows, set *Gate 1 · Readers' rating* to *Entered*, *Set
  ticked rows*, *Lock*. The gate's Evaluations page pairs Local Operator
  with Vera Sato, *Source* *Nominated*; applicants who named nobody read
  *None yet*.

### The real day (#4496)

- [ ] **Home and Process.** *Community Project Grant 2027*'s timeline puts
  *Now* on today, and each stage's chip (*Published*, *Overdue*,
  *Completed*, *Draft*) fits its dates.
- [ ] **Emails, for the release.** On Emails, *Start from the default* and
  *Save* each card *Award* owes: *Saved.*, and a reload keeps it. With a
  card open in two tabs, the second tab's *Save* is refused, once. (#4183)
- [ ] **Dates recorded.** On Dossiers, *Unlock*, set every *Award* to
  *Awarded*, tick its *Released*, *Lock*: both are dated today. *Download
  all (ZIP)* on Extract data has today's date in its name.

### An applicant's results, ruled off (AD7A)

- [ ] On *Residence Arts Fund 2027*, as Divya Petrova at `/applydesk/me`:
  *Your result · Shortlisting* heads its result in the style of *Note*, and a
  line parts it from *Applications closed on …*.

### Messages and its emails (AD7B)

The author reads this section's review sheet and does not walk it (author,
2027-01-01). To walk it, start the server with the emails switched on; on a
local run they are written and marked *Sent*, and go nowhere:

```
APPLYDESK_MAIL_CLOCK_SECONDS=1 CORDWARE_PUBLIC_ORIGIN=http://127.0.0.1:8000 uvicorn cordware.main:app
```

The second setting gives the links in the emails their address, as it does on Azure.

On *Study Trip Bursary 2027*, as Local Operator:

- [ ] **The table.** *Messages* lists six *Added to the timeline* and two
  *Reminder* emails, each *Sent*, its person and address above one another.
  A *Reminder* opened shows its text: the closing date, a link, and who to ask.
- [ ] **A receipt.** Open the exercise's own page for applicants,
  `/applydesk/me/exercises/<its ID>`, apply and submit. *Messages* then has a
  *Receipt* to Local Operator at the top, *Sent*, naming the application's ID.
- [ ] **The milestone.** *Briefing for everyone travelling* is on Home's timeline and on the
  applicant's page, under *Selection*, with its day, title and text apart.
- [ ] **Adding to the timeline.** Under *Add to the timeline*, a title and a
  text of two lines, no date, *Only those who have submitted*, and *Also email
  it*: the line beside it says how many people. *Post*. *Posted* lists it first, as
  an *Announcement*, with how many emails; it is on the applicant's page with
  today's date.
- [ ] **Taking it down.** *Take down* asks beneath the entry, in words; *Take
  it down*. Its row stays, saying who took it down and when, and it is gone from
  the applicant's page.
- [ ] **Results that email.** On Dossiers, *Unlock*, set two dossiers'
  *Selection* to *Awarded*, and tick *Released*: the question says it emails 2
  applicants. *Lock*. *Messages* has two *Outcome · Applicants*, *Sent*, whose text
  gives the result.
- [ ] **A correction.** *Unlock*, change one of the two to *Not awarded*, *Lock*: the
  question has an *Email the applicant affected* tick, and asks for a reason.
  *Messages* has a *Result changed* to them: *corrected*, and the new result.
- [ ] **A change to the exercise.** On Process, move *Applications*' end a day
  later and *Save*. Home's *Changes for applicants* lists it and how many it concerns.
  *Email everyone concerned*: the card says they are queued, and *Messages* has an
  *Exercise changed* for each, giving both dates.
- [ ] **Their wording.** *Emails* ends with *Results: Corrected or withdrawn*,
  *Exercise: Something changed* and *Exercise: Added to the timeline*, each
  *Written*, saying when it goes, its default text in it.

### Buttons that wait for their tick (AD3, after its checks)

- [ ] *Close exercise* on Home, with something outstanding, is off until *Close
  it with these outstanding* is ticked.
- [ ] The Lobby panel's *Delete* and *Delete all* are off until *Yes, delete* is
  ticked; ticking or unticking a row clears it.
- [ ] On Dossiers, *Return to draft* and *Return ticked to draft* are off until
  *Unlock*; with a cell changed, pressing one says to lock or discard it first.
- [ ] A clear gap follows the bulleted list under *What has changed* (an
  applicant's exercise page) and *Still outstanding* (Home).

### A new exercise and Process (AD2C, AD2G, AD1R: #4161, #4186, #4187, #4235, #4332)

- [ ] **New exercise.** On the Lobby, *New exercise*, name it, *Create*: its
  Home opens. Its Home, Process, Form, Panels, Dossiers and Extract data
  read well with nothing in them.
- [ ] **Process.** Add stages, a gate and an outcome with a rule. *+Stage*'s
  label sits centered in its button. Rename a value the rule names, *Save*
  and reload: the rule reads the new name.
- [ ] **Published.** *Publish stage*, *Save*: later its *Ends* can still
  move, and *Revert to draft* asks for a reason. While it is published, the
  code is fixed in the Lobby's panel and in Home's Details.
- [ ] **Its emails.** On Process, tick and untick an outcome's email, saving
  each time: its card appears on Emails and goes. (#4183)

### Accounts and adopting (AD2M: #4124, #4131, #4132)

- [ ] **Accounts Management.** *Switch to Divya Petrova*, then to Priya Rao,
  then back, so both have signed in. On Admin → Accounts Management, *Add
  an operator* suggests each as you type; *Add*. The chips and *Exercise
  role* filter the list, and *Revoke* then *Admit* works on one of them.
- [ ] **Admins.** Tick both, *Promote to Admin*. *Revoke* on an Admin counts
  them as skipped. *Demote from Admin* on Priya asks first, and they stay an
  operator. (The last Admin cannot be demoted.)
- [ ] **An Admin's view.** *Switch to Divya Petrova*: the account menu reads
  *admin*, the Admin pages open, and the bulk bar has no *Promote to Admin*
  or *Demote from Admin*.
- [ ] **Manage adopts.** Still as Divya, on Exercises Diagnostics, *Manage*
  on *Peer Mentor Nominations 2027* asks first, then opens its Home with
  them among the Owners.

### The Lobby and the Operators card (AD2B, AD2O: #4140, #4142, #4144–#4146)

*Switch to Local Operator* first, who made the new exercise.

- [ ] **Several at once.** On the Lobby, tick two exercises, type tags, *All
  tags to all*, then *Remove from all*. Enter in the *Tags* box does not
  save the panel.
- [ ] **Owners and operators.** On the new exercise's Home, *Add operator*
  finds Divya Petrova; *Make Owner*, then *Step down to operator* on your
  own row: your row now offers only *Leave*. On the Lobby, tick it: *Purge
  and archive* and *Delete* are disabled and the note names it.
- [ ] **Transfer.** *Switch to Divya Petrova*: they *Transfer ownership* to
  Local Operator, which asks first, and are left an operator. *Leave* then
  lands them on the Lobby without it.
- [ ] **Archived.** Back as Local Operator, *Purge and archive* it and open
  it from *Go to Archive*: Home says it is read-only, *Unlock* is disabled,
  and a move on *Owners and operators* is refused.

## Sitting 2: the samples

### A gate's emails (AD7B)

With `APPLYDESK_MAIL_CLOCK_SECONDS=1`, as above; also read from the sheet.

- [ ] On RA-2027's Gate 3, *Interviews*: *Approve all*, then *Send rosters*.
  *Invite evaluators* shows, under the buttons, whom it goes to, by name, and
  the email, with a link to Review Robin. *Send*: *Invited* says how many and
  when. *Messages* has an *Invitation · Evaluators* for each person paired,
  *Sent*.
- [ ] On TEA-2026's Gate 1, which is open, *Remind those not done* does the same
  for those with reviews left.

### Dossiers' grid and past evaluators (AD2H, AD4D, #4480)

- [ ] **The grid.** On RA-2027's Dossiers, Shortlisting reads *Decided*, its
  cells dated, one *Set by hand: panel request*; each gate's column shows
  its result line. No row offers *Return to draft*.
- [ ] **Dossiers you reviewed.** *Switch to Divya Petrova*: the User Lobby
  shows *Dossiers reviewed* on RA-2027, and its page a *Dossiers you
  reviewed* card that opens one read-only.
- [ ] **Release and Decided.** *Unlock*, set one Shortlisting cell to
  *Pending* and untick the column's *Released*: a panel above the table
  asks for a reason; *Withdraw*, *Lock*: it says what was saved; *Decided* is
  gone and *Released* reads *Not yet*. Put both back.
- [x] **A release at a set time (AD7A).** *Unlock*, tick Selection's
  *Released* and choose *At a set time*: a past time is refused, a later one
  reads *Opens …* under the column, and *Lock* keeps it. Home says *opens* and
  when beside *Pending*; the applicant's page (`/me`) says nothing of it.
  *Unlock* and untick it: it goes without asking. (A sample's clock is fixed,
  so it never opens here; on an ordinary exercise, set one a few minutes on
  and reload after it.) If Selection's *Released* is off, write its emails first.
- [x] **Changing a released result (AD7A).** With Shortlisting released,
  *Unlock*, change Aisha Bello's result and *Lock*: a panel lists it, from and
  to, and does not save without a reason. Give one and *Save and lock*. Her
  dossier's page lists the earlier result, who changed it and why. Sign in as
  Aisha Bello (`applydesk/README.md` says how; it needs a restart): her page on
  `/me` shows the new result, *Corrected* and when, and neither the earlier one
  nor the reason.
- [x] **Withdrawing a result (AD7A).** As the operator, put the same result
  back to *Pending*, with a reason. Her page says it was withdrawn, when, and
  whom to ask.
- [x] **A note and next steps (AD7A).** As the operator, *Unlock*, tick two
  dossiers, choose *Selection: Note* in *Set ticked rows*, type two lines and
  set it: each cell says *Note*. *Lock*. *Download CSV* has the text beside
  Selection; uploaded back, nothing would change. Set *Shortlisting: Next
  steps* on Aisha's: *Lock* asks for a reason, and her page shows the text
  under the result. The evaluators' page of the dossier has neither.
- [x] **A released outcome on Process (AD7A).** *Revert to draft*
  Selection, then Interviews, then Shortlisting's stage, and open *Values*: the values and their *Remove* are
  off, with a line saying why; *+Value* works. Leave
  without saving.

### A gate's page (AD2P: #4356)

*Switch to Local Operator* first. On RA-2027's Gate 3, from Evaluations.

- [ ] **Saves keep your place.** Scroll down, *Approve* one row, then add a
  pair with *+Pair* and *Remove* one: the page reloads each time and comes
  back where you were.
- [ ] **No longer entered.** On Dossiers, take one you approved: *Unlock*,
  tick its row, set *Gate 3 · Interviews* to *Not entered*, *Set ticked
  rows*, *Lock*. The gate's page lists it under *No longer entered*;
  *Release* clears it.

### States the pages say (#4527)

- [ ] **Panels.** On localhost there is no directory: select a row, change
  its email and press Enter. The line says it was not checked, and the row
  reads *Not checked in the directory*, not *Not found*.
- [ ] **Dossiers.** *Unlock*, tick a draft and a submitted row, set *Gate 1*
  and *Set ticked rows*: the line names the rows it skipped, once per reason.
- [ ] **An archived exercise's Home.** *Owners and operators*' buttons are
  disabled, the reason in each title.

### An opened gate stays (#4525)

On RA-2027's Process, unlocked.

- [ ] **Its stage's *Delete*.** Revert the stage holding Gate 1 to draft: its
  *Delete* stays disabled, the reason in its title. Home's Details says
  *Blind review* is fixed because a gate's Review Robin session has opened.

### A published stage keeps its settings (#4532)

On a copy of the sample data, unlocked.

- [ ] **Revert, edit, publish.** On RA-2027's Process, change only an end and
  *Save*: it saves. Revert a published stage to draft, change a setting in it
  and *Publish* it again before saving: *Save* is refused, naming the stage.
  Revert it, *Save*, then edit and publish: both saves go through.

### Every page, once (AD1U Item 2, AD1S, AD1R, AD2T, AD4D)

At 1300px and 390px, light and dark. Tweaks land as their own PRs.

- [ ] **Operator pages.** On RA-2027: Home, with its timeline both
  *Horizontal* and *Vertical*, Process, Form, Panels, Emails, Dossiers,
  Extract data and Gate 3's page with *Review Robin* open. Then Admin's
  pages. Hover rows and buttons as you go. At 390px a wide table scrolls
  inside its card, not the page.
- [ ] **Applicant pages.** RA-2027's `/me` page with its timeline. In
  sitting 1, the application page with *Withdraw* open.
- [ ] **The copy.** Read the same pages for a line that is missed; the cut
  ones are in `applydesk/guide/removed_help_lines.md`.

## On Azure, after an import: real email (AD7B)

Needs the mail settings and `APPLYDESK_MAIL_CLOCK_SECONDS=30`
(`docs/deployment.md`). One exercise, and only your own address in it.

- [ ] Apply and submit. The receipt arrives within a minute or so, from the
  notifications mailbox, once. Its link opens the exercise, and a reply goes to
  the exercise's help contact. *Messages* says *Sent*.
