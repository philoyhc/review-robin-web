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
  (a draft: *started* and when) on the line below, at phone width too. Each page's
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

### The form closing on its date (AD3 rung 1)

On *Community Project Grant 2027*, as its operator:

- [ ] *Close form* on Home, then *Reopen form* beside the line saying when it
  closed: the *Form* row reads *Closed*, then *Open*.
- [ ] On Process, move the form's stage's end to a few minutes ahead and
  save. Once it passes, Home's *Form* row says *Closed on its date* and its
  line says how to open it again; Process shows the stage *Completed*, not
  *Overdue*; the applicant's page says *Applications closed on* that time.
- [ ] Move the end later again and save: Home says *Open* with no button
  pressed, and the applicant can submit.

### Submitted again after a gate was sent (AD3 rung 3)

On an exercise whose gate you have sent to Review Robin since AD3 rung 2, with
a submitted application of your own entered at it:

- [ ] On Dossiers, *Return to draft* on that row: the prompt warns that the gate
  has already been sent, naming it. Accept.
- [ ] As the applicant, change an answer and submit again. Dossiers says
  *Submitted again on …* under the gate's cell, naming versions 1 and 2;
  Evaluations counts it; the gate's page lists it.
- [ ] The dossier's page has *Earlier versions*: version 1 opens with the old
  answer. *View as evaluators see it* shows only the new one.

### Closing and reopening an exercise (AD3 rung 5)

On a published exercise you own, with an application of your own submitted:

- [ ] *Close exercise* on Home lists what is outstanding and asks for a tick and
  a reason. Close it: the card reads *Exercise closed* with the time and your
  name, and every page of the exercise says it is read-only.
- [ ] On Details, *Unlock* is off; saving on Process is refused and says why;
  a file on Extract data still downloads.
- [ ] As the applicant: the exercise page says it is closed, the application is
  still there with no *Withdraw*.
- [ ] *Reopen exercise*: everything is as it was, the form included.
- [ ] On an exercise whose form closed on its date and whose later gate has its
  results in, move the form's stage's end later on Process: the date changes,
  and Home says the form stays closed and names the gate.

### Archiving (AD3 rung 6)

On an exercise with a photo question and a submitted application holding a
picture. **The pictures go for good, so use one made for this.**

- [ ] While it is published, tick it on the Lobby: *Purge and archive* is off and
  a note says to close it first. Close it on its Home.
- [ ] Tick it again and press *Purge and archive*: the panel asks, giving the
  number of pictures and their size. *Archive and delete pictures* is off until
  you tick the box. *Keep it* puts the question away.
- [ ] Archive it, then *Restore* it from the Archive: it comes back closed. The
  dossier says *Picture deleted* and when; the applicant's page also gives the
  file's name.
- [ ] Before restoring it, open it from the Archive: every page says *Archived:
  read-only* and links the Archive, and none says to reopen it.
- [ ] An exercise with no pictures archives without asking.
- [ ] On another made for this, holding a picture: tick *Yes, delete* and press
  *Delete*. The panel asks the same way, and *Delete with its pictures* is off
  until you tick the box. With no pictures, the browser asks as before.

### Results expected, and changes for applicants (AD3 rung 7)

On a published exercise whose form is open, with an application of your own
submitted:

- [ ] On Details, *Unlock*, type *Results expected* (*Early March 2027*), *Lock*.
  The exercise page says *Results expected Early March 2027 (an estimate)*.
- [ ] Home gains a *Changes for applicants* card, saying what changed, when, by
  you, and how many people it concerns. The exercise page lists the same
  change under *What has changed*, without your name.
- [ ] Move the form's stage's end on Process: a second line appears on both.
  Move it back: that line goes.
- [ ] Move the end later again, and have someone start an application (withdraw
  yours and start another, where the Form allows it). Move it back: Home says
  *Closing date is … again*, concerning 1 person, and only that person's
  exercise page lists it.
- [ ] Clear *Results expected* and *Lock*: its line goes too, as nobody was told.

### Evaluations before publishing (AD3 rung 8)

- [ ] On a draft exercise with a saved gate, Evaluations lists the gate and says
  the exercise is a draft. Its page opens to read: *Set up in Review Robin* and
  every other control are off, saying *Once the exercise is published*.
- [ ] The gate's card on Process links that page before publishing.
- [ ] After publishing, the same page's controls work as before. Files from
  Extract data and a gate's page still download.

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

### Dossiers' grid and past evaluators (AD2H, AD4D, #4480)

- [ ] **The grid.** On RA-2027's Dossiers, Shortlisting reads *Decided*, its
  cells dated, one *Set by hand: panel request*; each gate's column shows
  its result line. No row offers *Return to draft*.
- [ ] **Release and Decided.** *Unlock*, set one Shortlisting cell to
  *Pending* and untick the column's *Released*, *Lock*: it says what was saved;
  *Decided* is gone and *Released* reads *Not yet*. Put both back.
- [ ] **Dossiers you reviewed.** *Switch to Divya Petrova*: the User Lobby
  shows *Dossiers reviewed* on RA-2027, and its page a *Dossiers you
  reviewed* card that opens one read-only.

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

### An application submitted again

On the open local exercise, as its operator, with its gate not yet sent.

- [ ] **Undecided again.** Enter a submitted dossier at the gate and *Lock*.
  Return it to draft: the prompt says it goes back to undecided at every gate
  not yet sent. Submit it again as its applicant: its cell on Dossiers is *—*,
  and the gate's page counts it among the entries to decide.
- [ ] **A sent gate keeps it.** Do the same at a gate already sent: the cell
  stays *Entered*, with the warning that it was submitted again.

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
