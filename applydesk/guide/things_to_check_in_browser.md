# Things to check in a browser: Apply Desk

Browser checks owed on merged Apply Desk changes that the test suite cannot
settle: layout, in-browser behavior and what a page shows. Every PR that
owes one adds a section here, as Review Robin's register does
(`guide/things_to_check_in_browser.md`). Tick a row when it is checked;
once every row in a section is ticked, delete the section, so this file
lists only what is owed.

Run them locally at `http://127.0.0.1:8000/applydesk/` (`uvicorn`, fake
auth). Most need the samples loaded first:
`alembic -c applydesk/alembic.ini upgrade head`, then
`python -m applydesk.seed`.

## Run order (2026-11-23)

The sections below, grouped by the setup each needs, so each setup is
made once. Tick rows in their own sections as they pass; this section goes
when they are all ticked.

1. **Seeded, as the super-admin** (`.env` as `docs/local_setup.md`; then
   `alembic -c applydesk/alembic.ini upgrade head` and
   `python -m applydesk.seed`). Most rows:
   - Run headless on 2026-11-23 (`041d436d6`): Admin's layout, Owners on
     record and Details saved passed whole and are gone; the rows ticked
     below passed too. Left for a person: *The panel, several* (Enter in
     its Tags box, then *All tags to all* and *Remove from all*).
   - *Process: Candidates, the form's moves, published stages and outcome
     values*, on RA-2027 and the samples it names.
   - *Dossiers saves* and *The Review Robin card saved*, each after
     `python -m applydesk.seed --reset`.
   - *Home's timeline*, *Hovers, tables and empty states*: a pass of
     every operator page at 1300px and 390px, light and dark, in one go.
   - *Owners and operators*, **Your role**, **The panel** and **Archived is
     read-only**: these need no second person.
2. **A second person.** As Local Operator, on Accounts Management, add
   `jane.tan@example.edu` (Jane Tan, from the fake directory) as an
   operator. Then sign in as her once: restart with
   `FAKE_AUTH_EMAIL=jane.tan@example.edu`, `FAKE_AUTH_NAME=Jane Tan` and
   `FAKE_AUTH_PRINCIPAL_ID=11111111-1111-4111-8111-111111111111` (her
   fake-directory ID; people are matched by tenant and that ID, not by
   address), and load the Lobby. Restart as Local Operator, with
   `FAKE_AUTH_PRINCIPAL_ID` back to `local-dev`, and on RA-2027's Home
   *Add operator* Jane. Then:
   - *Owners and operators*: **The card**, **Make Owner, then Step down**,
     **Leave**, **Transfer**. Do Transfer on a scratch exercise, since it
     makes Jane the only Owner.
   - *Admins and adopting*: *Promote to Admin* on Jane (the first half of
     **Promote and Demote**), then **Revoke skips an Admin**. Leave her an
     Admin for sitting 3.
3. **An Admin, not the super-admin.** Local Operator cannot promote its own
   row, so the Admin is Jane: restart as Jane (her three values from
   sitting 2) with `FAKE_AUTH_SUPER_ADMIN=false`: **An Admin's view**, read
   as Jane rather than Local Operator. Then restart as Local Operator
   (`local-dev`, `FAKE_AUTH_SUPER_ADMIN=true`) and *Demote from Admin* on
   Jane, the second half of **Promote and Demote**.
4. **A fresh database, unseeded.** Stop the server (super-admin still on:
   a fresh database keeps no Admin role, and Exercises Diagnostics needs
   one), move `applydesk.db` aside,
   run `alembic -c applydesk/alembic.ini upgrade head` only, and start the
   server: **Unseeded**.
5. **Seeded for someone else.** On that database, run
   `python -m applydesk.seed --owner pat@example.edu`: **Manage adopts,
   asking first**. Afterwards, restore the moved `applydesk.db` (or
   re-seed) for everyday use.

## Wide tables on a phone (AD1U Item 2)

- [ ] **Panels and Exercises Diagnostics at 390px.** The page does not
  scroll sideways; the table scrolls inside its card.

## Dossiers saves (AD2H: #4343–#4346)

Reseed first (`python -m applydesk.seed --reset`): a database seeded before
rung 3 holds no gate-note text.

- [ ] **The model's grid.** On `wa9juxbc2t`'s Dossiers, the cells read as
  before AD2H: Shortlisting's dates (*6 Nov*), the one *Set by hand: panel
  request*, each gate's result line; no placeholder line.
- [ ] **Lock saves.** Unlock, change a gate chip and an outcome, *Lock*:
  "2 cells saved"; reload and they hold, the outcome dated today. A second
  tab's *Lock* from before is refused, asking for a reload.
- [ ] **Release and Decided.** Shortlisting shows *Decided*; set one of its
  cells to *Pending* and it goes. Untick its *Released*, *Lock*, reload:
  *Not yet*. Tick it again: today's date.

## The Review Robin card saved (AD2T: #4360–#4364)

Reseed first (`python -m applydesk.seed --reset`): a database seeded before
rung 2 holds no stored gate state. Each step below is simulated; nothing
reaches Review Robin.

- [ ] **The samples read as before.** On TEA-2026's gates' Evaluations
  pages: Gate 1 reads *Sent*, its progress line showing on load; Gate 2 is
  *Closed*, its button reading *Pull final results*; Gate 3 is *Detached*,
  with *Mark concluded* showing. RA-2027's Gates 1 and 2 read *Results in*.
- [ ] **Set up, send, re-send.** On RA-2027's Gate 3 (never sent):
  *Set up in Review Robin*, reload, and it still reads set up. *Send
  rosters*: it reads *Sent*. Change one of its settings on Process, save,
  and *Re-send* sends it; an unchanged *Re-send* is refused. A second tab's
  move from before is refused, asking for a reload.
- [ ] **Process's set-up.** On a published exercise's unsent gate card,
  *Create Review Robin session* sets up; that gate's Evaluations page then
  reads set up.
- [ ] **Pulls.** Gate 1's *Pull results*: the page reloads and says what was
  pulled once; it stays open. Gate 2's *Pull final results*: it reads
  *Results in*, and a second pull is refused.
- [ ] **Mark concluded.** On Gate 3, *Mark concluded*: it reads *Results
  in*, its progress as last pulled; the button is gone.
- [ ] **Widths and themes.** The card's buttons and message at 1300px and
  390px, light and dark.

## Who sees what of a dossier (AD2V: #4461–#4467)

Seeded with the samples and their views:
`python -m applydesk.seed --reset --samples --visibility`. The RA sample
*wa9juxbc2t* then has its views saved: each gate shows six form questions
and what earlier gates wrote; *Shortlisting* (released to applicants, and
by the seed to reviewers too) adds Peer review's result and entry. As Local
Operator unless a row says otherwise.

- [ ] **The Visibility page.** Setup › *Visibility* (after Process) draws
  the grid: Form, then each gate's and outcome's items in Process order; a
  gate's own results never tickable in its own column; *Continue* greys an
  outcome's cells; *Seen by no one* flags the unticked items. Tick a cell,
  *Save*, reload: kept. Open the page in a second tab, save in one, save
  in the other: refused as stale.
- [ ] **Ceilings.** Save the Form once (Setup › *Form*, *Save*), then set
  *Never to evaluators* on a question on Visibility: its gate cells grey
  and a ticked one is refused on Save. The question's Form card shows the
  ceiling as a chip and in its "Who reads it is set on Visibility" line.
- [ ] **The Form card.** No *Shown to evaluators* switch, chip or outline
  chip is left; each question card links to *Visibility*; Preview no longer
  says "Evaluators see your answer."
- [ ] **Create dossiers.** On the Peer Mentor scenario (plain
  `python -m applydesk.seed`), Process › Create dossiers' field rows have
  no *Shown to evaluators* box, link to *Visibility*, and name a ceiling
  in their summary once one is set; Dossiers' field columns read "Who
  reads it: Visibility" or the ceiling.
- [ ] **The operator's dossier.** Dossiers › `p3bd7kq2wx`: *Shown to
  evaluators* holds what some gate's view names, *Not shown to evaluators*
  the rest. *View as evaluators see it* adds *From earlier stages* (every
  gate's view: results, entries, Shortlisting's reason).
- [ ] **A past evaluator.** Switch to the second fake account, *Divya
  Petrova* (reviewed at Peer review; its results are in).
  `/applydesk/me/exercises/wa9juxbc2t/dossiers/p3bd7kq2wx` opens again,
  read-only, with *From earlier stages* (Peer review's and Office checks'
  results and entries). Switch back.
- [ ] **The applicant.** Restart as *Aisha Bello*:
  `FAKE_AUTH_EMAIL=aisha.bello@example.edu`, `FAKE_AUTH_NAME=Aisha Bello`,
  `FAKE_AUTH_PRINCIPAL_ID=33333333-3333-4333-8333-333333333333` and
  `FAKE_AUTH_SUPER_ADMIN=false`. Her application,
  `/applydesk/me/exercises/wa9juxbc2t/applications/m3qx8vkt2n`, shows
  *Shown to evaluators* / *Not shown to evaluators* and *From the
  evaluation*: *Peer review · Mean score* 3.81 and *Peer review · Entry*
  Entered. Restore the four to switch back.
- [ ] **Widths and themes.** The Visibility grid, the Form card's line and
  the two new cards at 1300px and 390px, light and dark.

## The real Review Robin handoff (AD6: #4444–#4448)

Both applications on one local host (`uvicorn cordware.main:app`), Apply
Desk at `/applydesk/`, Review Robin at `/reviewrobin/`, seeded
(`python -m applydesk.seed --reset`). Use *Community Project Grant 2027*,
an ordinary exercise (the samples keep the simulated card): its *Review*
stage holds the gate *Readers' rating*, read by the Readers panel, Local
Operator among them, so one person can play both sides. Local Operator
must be an operator in Review Robin (fake auth's super-admin is).

- [ ] **Set up.** On the gate's Evaluations page, *Set up in Review Robin*:
  a tab opens on Review Robin's holding page and moves to the new draft's
  Session Home. The card reads *Linked; set up, its rosters not yet sent*,
  with no *(simulated)*.
- [ ] **Send rosters.** Bring the gate to Ready (the card says what it waits
  on: the form closed and the dossiers entered, the pairs approved), then
  *Send rosters*. In Review Robin the draft holds the reviewers, the
  reviewees (each *ProfileLink* to the `/applydesk/me` dossier) and the
  pairs, and its instrument the *Rating* field.
- [ ] **Re-send and rename.** Change the session name on the card, and a
  field's help on Process; *Re-send*: both reach the draft in Review Robin.
- [ ] **Refusals said.** Take a session code another session holds and
  send: the card says so plainly. Pressing a step twice quickly sends one
  transfer.
- [ ] **Review and pull.** In Review Robin, activate the session and, as
  Local Operator, rate your assigned applications (open one through its
  *ProfileLink*: the dossier opens, AD5). Back on the card, *Pull results*:
  the gate reads opened, with each Reader's progress.
- [ ] **Final results.** Close the session in Review Robin; *Pull results*
  (closed), then *Pull final results*. Dossiers' column for the gate shows
  each application's *Mean rating* with its note, e.g. *4.5 from 2 of 2*.
- [ ] **Unlinked.** On a second sent gate, *Unlink* in Review Robin, then
  *Pull results*: the gate reads *Detached*, and *Mark concluded* ends it.
- [ ] **Discard.** On a gate only set up, remove it on Process and *Save*:
  the message after *Saved.* says its draft in Review Robin was discarded,
  and it is gone from Review Robin's sessions.
- [ ] **A blocked tab.** With the browser blocking pop-ups, *Set up*: it is
  still recorded, and the card says to use *Open in Review Robin ↗*.

## Evaluators open their dossiers (AD5: #4450–#4452)

Seeded (`python -m applydesk.seed --reset`). The blind sample *k7mfr3pq8z*
has its gates opened, closed and detached, and pairs Priya Rao with
dossiers `t8nv4hzm2c` and `e6xp2rfk9m` at each. Sign in as her: restart
with `FAKE_AUTH_EMAIL=priya.rao@example.edu`, `FAKE_AUTH_NAME=Priya Rao`
and `FAKE_AUTH_PRINCIPAL_ID=22222222-2222-4222-8222-222222222222`, a
principal of her own (as *Run order* step 2 does for Jane Tan): keeping
Local Operator's `local-dev` would resolve to the samples' Owner, whom the
operator rule admits to every dossier. Restore all three to switch back.

- [ ] **The Lobby.** `/applydesk/me` lists the exercise with a *Dossiers to
  review · 2* pill; it opens the exercise page.
- [ ] **The card.** The exercise page's *Dossiers to review* card lists
  each gate with her two dossiers by Dossier ID and no name (blind). Each
  link opens the dossier: *Redacted* for the applicant, *Shown to
  evaluators* answers only.
- [ ] **Refused.** Another dossier of the exercise, typed into the address
  bar (any Dossier ID from the operator's Dossiers), answers *Not found*.
  So does `/applydesk/me/exercises/wa9juxbc2t/dossiers/p3bd7kq2wx`.
- [ ] **From Review Robin.** With a real gate sent (AD6's check), a
  reviewee's *ProfileLink* in Review Robin opens the dossier for its
  evaluator, and *Not found* for another reviewer of the session.
- [ ] **The operator.** Back as Local Operator, a dossier's *View as
  evaluators see it* opens the same page.
- [ ] **Widths and themes.** The card and the Lobby pill at 1300px and
  390px, light and dark.

## The photo answer and document scans (AD4E: #4438–#4441)

Reseed first (`python -m applydesk.seed --reset`): *Community Project Grant
2027*'s form now ends with *Photo* (shown to evaluators) and *Proof of
residence* (a document, kept from them). As Local Operator, who has not
applied.

- [ ] **The builder.** On the exercise's Form page (unpublished, on a new
  exercise), a photo question's *Kept as*: *Document* sets the ratio to
  210 : 297 and the note reads 1240 × 1754, a readable A4 page; *Photo*
  sets 4 : 5 and 480 × 600. A ratio of `4.5` is refused at *Save*.
- [ ] **Framing.** From `/applydesk/me`, *Start*. Choose a photo: the frame
  shows it, drag moves it, the bars zoom and rotate (snapping at −90°, 0°,
  90°), the arrow keys nudge it. *Save draft*: the field reads *Kept:* with
  a thumbnail of exactly what the frame showed.
- [ ] **A phone and an A4 page.** On a phone, *Proof of residence*: take a
  picture of a printed A4 page, pinch and twist to fit it, *Save draft*.
  Open the kept picture: the body text is readable.
- [ ] **Refusals.** A GIF, a file over the limit (5 MB for *Photo*, 10 MB
  for the document) and a non-picture renamed `.jpg` are each refused with
  their reason under the question; the rest of the draft is saved.
- [ ] **Replace and remove.** Choose another photo and save: the thumbnail
  changes. Tick *Remove this photo* and save: it goes.
- [ ] **Submitted, and read back.** Submit with both. The application page
  shows each picture. On the operator's Dossiers, open the dossier: *Shown
  to evaluators* shows the photo, *Not shown to evaluators* the scan. *View
  as evaluators see it*: the photo only.
- [ ] **Widths and themes.** The field, the cropper and the dossier cards at
  1300px and 390px, light and dark.

## Dossiers from submissions, and withdrawing (AD4D: #4328–#4331)

Reseed first (`python -m applydesk.seed --reset`). On *Community Project
Grant 2027* (the open form; *Max dossiers per person* is 1), as Local
Operator, who has not applied; *Switch to …* in the account menu is the
second account.

- [ ] **Submit makes the dossier.** From `/applydesk/me`, *Start*, answer,
  *Submit*. The operator's Dossiers shows a new *Submitted* row with a
  Dossier ID, and Extract's dossiers file has it.
- [ ] **The maximum.** Back on the lobby, *Start* is gone. The exercise page
  says you already hold the most applications this exercise allows.
- [ ] **Withdraw.** On the application, *Withdraw* opens its confirm, with
  an optional reason; *Withdraw application*. The page reads *You withdrew
  this application*; the lobby's pill reads *Withdrawn* and *Start* is
  back; Dossiers shows the row *Withdrawn*. A second tab's *Withdraw* from
  before is refused and redrawn.
- [ ] **Return to draft, one row.** Submit a new application. On Dossiers,
  its row's *Return to draft* asks first, with an optional reason. The row
  reads *Draft* with no Dossier ID; as the applicant, edit and *Submit*
  again: the same Dossier ID comes back.
- [ ] **Return ticked to draft.** Tick that row and a seeded *Submitted*
  one, *Return ticked to draft*: both go, or the refused one is named (an
  applicant already holding a draft).
- [ ] **After a gate's results.** Where a gate holding the dossier reads
  *Results in* (RA-2027's Gates 1 and 2, on the samples), its Dossiers rows
  offer no *Return to draft*.
- [ ] **Widths and themes.** The application page's *Withdraw* confirm and
  Dossiers' prompt at 1300px and 390px, light and dark.

## Process: Candidates, the form's moves, published stages and outcome values (AD2C: #4158, #4161)

- [x] **The form's move on Home.** A draft exercise's *Open form* is
  disabled and says why. On `r6tm4kq9wz` (form open), *Close form* closes
  it and Home says so. Publish a draft exercise's first stage on Process,
  save, and its Home's *Open form* is enabled.
- [ ] **Candidates.** On a stage holding Candidates, the search finds
  someone and *Add* lists them; *Remove* takes them off (two in a row
  both go); a CSV adds its good rows and lists the rest. None of it marks
  Process unsaved. The Outline names the item *Candidates*.
- [ ] **Candidates moved and replicated.** *Take Candidates off this
  stage*, then *+ Candidates* on another draft stage: the list is as it
  stands. *Replicate* a stage holding Candidates: the copy has none.
- [ ] **Published stages.** Extend a published stage's *Ends* and save: it
  saves. *Revert to draft* asks for a reason; after saving, its name and
  start are editable.
- [ ] **Outcome values.** Values show one row each with *Remove* and
  *+ Value*. Rename one a rule names: the rule line and any later rule
  reading it follow, with no warning. Swap two labels (each typed into the
  other's row): the decisions swap with them. Save and reload: values and
  rules are as left.


## Owners and operators, and *Your role* (AD2O: #4144, #4145, #4146)

- [ ] **The card.** On an exercise's Home, the card reads *Owners and
  operators*, Owners first. As its only Owner, your row offers no *Step
  down* and says why; another operator's row offers *Make Owner*,
  *Transfer ownership* and *Remove*, the last two asking first.
- [ ] **Make Owner, then Step down.** Make a colleague an Owner: both rows
  say Owner. *Step down* on your row: you are an operator, they the Owner,
  and your row now offers only *Leave*.
- [ ] **Leave.** As an operator, *Leave* asks, then lands on the Lobby
  without that exercise.
- [ ] **Transfer.** *Transfer ownership* asks, then you are an operator and
  they the only Owner.
- [x] **Your role.** The Lobby and the Archive show *Your role* (Owner or
  Operator) where *Created by* was; the Lobby sorts by it.
- [ ] **The panel.** Tick an exercise you only operate: *Purge and archive*
  and *Delete* are disabled and the note names it; untick it and they
  return.
- [ ] **Archived is read-only.** On an archived exercise's Home, the card's
  moves are refused with *Archived: restore it to change who runs it.*

## The Lobby wired, and the Archive (AD2B: #4139, #4140)

- [x] **Sorting.** Click a header: the rows sort by it, its arrow shows the
  way; click again to flip it. Reload: the order stays.
- [x] **Tags and the filter.** Click two tag chips: only exercises carrying
  both show; click *OR*: either. Type in the filter and press Enter: name,
  code or tag matches. *Clear* empties each.
- [x] **The panel, one exercise.** Tick a row, change its name, code and
  tags, *Save*: it says *Saved.* A code another live exercise holds is
  refused. *Duplicate settings only* opens "Copy of …"'s Home.
- [ ] **The panel, several.** Tick two, type tags, *All tags to all*, then
  *Remove from all*. Press Enter in that Tags box: it does not post Save.
- [x] **Archive and Restore.** *Purge and archive* moves an exercise to
  *Go to Archive*; *Restore* brings it back, unless another exercise has
  taken its code meanwhile.
- [x] **Delete.** Without *Yes, delete* ticked it says so; ticked, it asks,
  then the exercise is gone from the Lobby, Admin's Diagnostics and `/me`.

## Admins and adopting an exercise (AD2M: #4131, #4132)

- [ ] **Promote and Demote.** On Admin → Accounts Management, tick
  someone who has signed in and click *Promote to Admin*: the row's
  *Admin* reads *Admin* and they move under the *Admins* chip. Tick them
  again and click *Demote from Admin*: it asks first, then they read *no*
  and stay an operator.
- [ ] **Revoke skips an Admin.** Tick an Admin and click *Revoke*: the
  status line counts them as skipped.
- [ ] **An Admin's view.** With `FAKE_AUTH_SUPER_ADMIN=false` and Local
  Operator promoted: the account menu reads *admin*, the Admin pages
  open, and the bulk bar has no *Promote* or *Demote*.
- [ ] **Manage adopts, asking first.** On a fresh database seeded with
  `python -m applydesk.seed --owner pat@example.edu`, the Lobby lists no
  sample. On Admin → Exercises Diagnostics, *Manage* on one asks first;
  after it the exercise's Home opens, the Lobby lists it, and *Owners*
  reads `pat@example.edu, Local Operator`.
- [ ] **Unseeded.** With no seed run, *Manage* says the exercise is not in
  the database yet and names the command.

## Home's timeline and the copy sweep (AD1S: #4101, #4102)

Moved from `applydesk/guide/todo_master.md` (deferred 2026-11-21).

- [ ] **The timeline.** Exercise Home's timeline in both layouts, at
  1300px and 390px, and the applicant's `/me` exercise page.
- [ ] **The copy sweep.** Read the pages #4102 touched; restore any cut
  line still needed (`applydesk/guide/removed_help_lines.md`).

## Hovers, tables and empty states (AD1R: #4096, #4097, #4098)

Moved from `applydesk/guide/todo_master.md` (deferred 2026-11-21).
Tweaks it finds land as their own PRs.

- [ ] **Hovers and tables** on every operator page.
- [ ] **The blank draft's empty states** (*Graduate Travel Grant 2027*).
- [ ] **Widths and themes.** Extract, Dossiers, Panels, Form, Home and the
  gate page at 1300px and 390px, light and dark.

