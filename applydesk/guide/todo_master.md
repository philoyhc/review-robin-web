# ApplyDesk — rulings and open work

Open work only, as RRW's `guide/todo_master.md`. What Apply Desk does is in
`applydesk/spec/`. The functional baseline it was built from is archived
(`applydesk/docs/archive/applydesk_functional_spec_v0.6b_agent_handoff.md`);
its open gates and the parts of it still wanted are below.

## Rulings

Rulings 1 to 85 were folded into the specs on 2026-12-23 and are archived
with what became of each: `applydesk/guide/archive/rulings_ad1_ad4.md`. A number cited in
code, a test, a spec or a plan is looked up there. The live spec wins over an
archived ruling.

A new ruling folds into the spec at the close of the segment that builds it.
One that outlives its segment is listed here, numbered from 86, and names the
segment that will fold it. None stands now but the AD4 series' own
(`applydesk/guide/ad4_series.md`), already in the specs and kept there until
that series closes.

## What a linked Review Robin gate still needs

The sender is built (AD6, closed 2026-12-15,
`applydesk/guide/archive/segment_AD6_review_robin_handoff.md`), and
evaluators reach their dossiers (AD5, closed 2026-12-15). The list of
2026-11-16 is done but for these:
- **Invite and remind (AD7)**: Review Robin emails no one on a linked
  session; Apply Desk emails reviewers a link to Review Robin's `/me`,
  with the gate invitation and reminder templates (ruling 55).
- **The version frozen at send** (ruling 25): deferred (author,
  2026-12-09); the live test runs its gates after the form closes.
- **A pair on a blind gate** cannot leave out the candidate themself
  without saying which dossier is whose: the server checks the pair
  (AD1G rung 6b's cold read).

## MVP roadmap

Segments in order; each gets a plan in this folder when it starts.

| Segment | Lands | Gates and dependencies |
|---|---|---|
| AD2 — Database (a series) | The `applydesk` database, checkable on localhost, area by area: AD2A foundations (people, operators, audit; closed 2026-11-21, `applydesk/guide/archive/segment_AD2A_foundations.md`); AD2W, Accounts Management's table as Review Robin's Workspace users (closed 2026-11-21, `applydesk/guide/archive/segment_AD2W_workspace_users.md`); then exercises, Process (AD2C closed 2026-11-23, `applydesk/guide/archive/segment_AD2C_process.md`); next, in order (author, 2026-11-23): AD2E panels (closed 2026-11-23, `applydesk/guide/archive/segment_AD2E_panels.md`), AD2D version 1, the form's questions (closed 2026-11-23, `applydesk/guide/archive/segment_AD2D_form.md`), AD2L email templates (closed 2026-11-23, `applydesk/guide/archive/segment_AD2L_emails.md`), AD2G Item 1, the browser store removed and test exercises seeded (closed 2026-11-23; plan `applydesk/guide/archive/segment_AD2G_retire_simulation.md`, retired 2026-12-01 with its Item 2 a follow-up); then applications (AD2J, closed 2026-11-26, `applydesk/guide/archive/segment_AD2J_applications.md`), and, split four ways (author, 2026-11-26), dossiers (AD2F, closed 2026-11-27, with AD2K's *Create dossiers* and AD2N's lists off Process, `applydesk/guide/archive/`), gate entries and outcomes (AD2H, closed 2026-12-01, `applydesk/guide/archive/segment_AD2H_gate_entries.md`), pairs (AD2P, closed 2026-12-03, `applydesk/guide/archive/segment_AD2P_pairs.md`) and the gate lifecycle (AD2T, closed 2026-12-03, `applydesk/guide/archive/segment_AD2T_gate_lifecycle.md`), visibility (AD2V, closed 2026-12-11, `applydesk/guide/archive/segment_AD2V_dossier_visibility.md`) and the rest of the simulation's retirement (`applydesk/guide/ad2_series.md`) | Cordware: the database and its runtime principal (private), before AD2's first release |
| AD2R — Fold the rulings | The list above folded into the specs and archived, with the functional baseline (`applydesk/guide/segment_AD2R_fold_rulings.md`) | Before AD3 (author, 2026-12-23) |
| AD3 — Exercises | *Closed* between published and archived, Validate, the form closing and the next stage opening (ruling 15); and "Kept, by stage" below | G2 (published changes), G3 (stages) |
| AD4 — Applicant forms and portal | A series (author, 2026-11-28; taken before AD2H): `applydesk/guide/ad4_series.md`. The applicant form, versioned, each section carrying its visibility grants (ruling 68); drafts, submit, withdraw; who may apply | G1 and G4, both settled (the series' rulings) |
| AD7 — Timeline and outcomes | Milestones, announcements, outcome import, embargo on read, release, correction | G5 (sender), G7 (publication) |
| AD8 — Dashboard | Counts by state, late reviews, submissions by date, export history; the export bundle is Extract data, built in AD1J (ruling 14) | — |
| Later | Blob storage, then uploads and referees | G8, with IT |

## Open gates

The functional baseline's gates (its §15.2) still open; G1, G4 and G6 are
settled. A stage does not start on what its gate covers until the author
has ruled.

| Gate | Left to rule | Stage |
|---|---|---|
| G2 | Which edits to a published exercise count as changes worth telling people about, who is told, how several are batched, and what happens when a send fails | AD3 rules, AD7 sends |
| G3 | What the form's close does by itself; which version of an application a review is of, and whether an earlier response stands after a resubmission | AD3 |
| G5 | Which mail goes from the operator and which from the notifications mailbox; retries; reminders. IT's half is answered: the mailbox was granted on 2026-12-04 and the host has a sender (`cordware/app_mail.py`) | AD7 |
| G7 | The embargo's time and time zone; correcting or withdrawing a release | AD7 |
| G8 | Blob storage and scanning, with IT; how long anything but a photo is kept. What revoking an invitation does to an application already begun is built (`applydesk/spec/permissions.md` §4), not ruled | Later |

## Kept, by stage

Ruled or kept, and not built (author, 2026-12-23; AD2R). Each goes into its
stage's plan when that starts.

- **AD3:**
  - closing an exercise after its last release, and the close that comes
    before archiving (rulings 14, 41);
  - *Results expected* as free text typed on Details, shown to applicants as
    an estimate (ruling 40);
  - a gate shown on Evaluations once saved, before the exercise is published
    (ruling 60);
  - photos and scans deleted when the exercise is archived (ruling 85);
  - each submitted version kept, with a warning when a review was of an
    earlier one (with G3; ruling 25's version frozen at send);
  - an audit event for every export and download;
  - a stronger warning when returning an application already under review.
- **AD4F:** a later Form writes to dossiers already made, never makes one,
  and may be answered by everyone with a dossier (rulings 83, 84); a person
  with several picks which; the form draws the dossier's values and writes
  back over them (the AD4 series' rulings).
- **AD7:**
  - invitations, reminders, receipts and outcome notices sent, each attempt
    recorded and retried safely, in the email's own layout (rulings 53, 55);
  - *Update timeline* per audience (ruling 16);
  - operator-written milestones and announcements;
  - embargo and scheduled release, enforced on read;
  - outcomes imported with applicant-facing text and next steps;
  - a corrected outcome keeping its earlier value, times and who was
    affected. Today a changed value overwrites it: the riskiest gap here.
- **After AD7:** how long applicants' data is kept, and its purge (ruling 74).
- **AD8:**
  - each evaluator's own answers collated and exported (rulings 11, 26):
    "Follow-ups from closed plans", *Extract's per-pair answers*;
  - an export's manifest giving its time, form version and filters;
  - a line for an application withdrawn after it was paired.
- **Before the first large exercise:** one load test of lists, bulk actions
  and exports, at 200 applications and 5,000 pairs.
- **Small, no stage:**
  - while filling in the form, applicants see which answers evaluators will
    read;
  - pages holding personal data send `no-store`;
  - *+New panel…*'s members found in the directory, as on Panels (rulings 22,
    75);
  - publishing a stage names a gate with no result (ruling 24);
  - a detached gate's messages stop offering results by hand (ruling 58);
  - Visibility's *Save* is Secondary (ruling 64);
  - a release's line says *evaluators*, not *reviewers*.
- **Later, with referees and uploads (G8):** native referees, their roster,
  and attachments (rulings 2, 3, 4). Held with them: confidential and
  non-confidential sections, the applicant's waiver of the right to see a
  reference, ranked nominees with their order kept, invitations sent from the
  applicant's own mailbox, and accept or decline.
- **Later:** a manual gate, whose result an operator enters (ruling 72).

## Follow-ups from closed plans (AD-124)

- **Help that came off the pages:** decide how to show the lines in
  `applydesk/guide/removed_help_lines.md` (a help panel, tooltips, an
  *About this page*, or the Guide). Any PR that removes help text adds its
  rows there.
- **Browser checks owed** (AD1R, AD1S, AD2M and later): one register,
  `applydesk/guide/things_to_check_in_browser.md` (2026-11-22). A PR that
  owes one adds its section there.
- **Dossiers:** a list headline (Result 1) has no value on Dossiers (AD1F).
- **Process:** a panel used twice in one gate, or a max above its panel's
  size, is not flagged (AD1G).
- **AD2:** operator pages' dates as Review Robin's `YYYY-MM-DD HH:MM`
  through one helper, once dates are stored (U18; AD1P).
- **Form:** card drag has no Escape and no auto-scroll (AD1B).
- **Loading at scale** (AD2G Item 2, retired unbuilt 2026-12-01):
  request-scoped loading, SQL paging for the Lobby, Archive and Home
  (each reads every ordinary row before filtering by grant), and the
  sample exercises off production. Plan it when it is taken.
- **Evaluators** (AD5's close): the Lobby's count scans every live
  exercise's pairs; no test has a paired evaluator fetch a shown photo,
  or a gate whose pairs are filled. (A past evaluator's reopened dossier
  is now listed, #4480.)
- **Photo answers** (AD4E's close): a draft's photo is processed
  against the version the draft held, then the draft may move to the
  current one, so a later *Kept as* or ratio change could keep it at the
  old size; the server honors `__remove` on a *Required* photo (only the
  page omits the control), refused at *Submit*.
- **Extract's per-pair answers** are seeded for every exercise, real
  ones too, until Review Robin's handoff brings each pair's answers
  back (AD6 brings results only); *By gate* says so (#4471).
- **An open call's link:** `/me` lists an open call only once the person
  starts there (AD4H), so organizers send its link; where they find it
  (Home, or the Emails page) is the author's call.

## Open decisions

- **Back to Review Robin (AD1P):** should RRW adopt anything Apply Desk
  settled in its UI sweep, such as U10's link rules? The author. (Add
  buttons: Apply Desk follows Review Robin's `+Noun`, AD1U Item 5.)
- **Scratch exercises (AD1N): test applications**, so Dossiers and
  Evaluations can be walked on one too (*Add sample applicants*?), and
  the applicant's side with them; and **a sample exercise copied into
  a scratch one**, to edit the model exercise rather than start blank.
  The author decides.

- **Process's Preview** (AD1E): held until the builder is complete
  (author, 2026-11-13); what it shows is decided then.
- **What a gate before the form evaluates** (AD1D, AD1E): its rows
  before any application exists.
- **Applications in parts (ruling 15's next extension):** when it lands,
  and whether a part may be optional or repeated (references from more
  than one referee are their own case, with uploads and referees, G8).

- **The 23A open items** (stand as Review Robin records them, AD6): ~~`reviewees.unreachable_for_results` on
  every application ID~~ (not raised under the `release` lock, RRW 23F);
  two concurrent first posts of one transfer; the
  new-user race in `get_or_create_user` (`guide/archive/interoperability.md` §4).
- **The applicant photo field:** designed and saved
  (`applydesk/docs/photo_field_design.md`), from Utilities' photo proof of
  concept, which needs no Blob storage. It is in the MVP (ruling 12); how
  a blind exercise treats a face is still the author's (its Open
  questions).
- **Conditional questions: deferred** (author, 2026-11-12). A typical
  application form is linear; optional questions with help text cover
  the rest, and branching would reach Required, server checks, form
  versions, the dossier and exports. If needed, the smallest shape:
  a section shown when one earlier *Choose one* list has a given option,
  one condition per section, hidden answers discarded on submit.
  Revisit when a real exercise would otherwise need two near-identical
  forms, or operators keep writing "skip this if…" in help text.
- **A panel shared across exercises** (AD1F): an institution's standing
  pool, the author's when AD5 stores panels.
- **Raise early with IT:** Blob storage (G8).
