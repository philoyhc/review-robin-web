# Apply Desk — accounts and permissions

Who may be what, who may reach which page, and what each kind of account
may do (the author's rulings, 2026-11-22). Review Robin is the model
(`spec/audience_and_identity_model.md` §4, `spec/permissions.md`) except
where this file says otherwise; `guide/rrw_permissions_update.md` queues
bringing Review Robin to this file's per-exercise model.

This is the **target contract**. Each section marks what is built; the rest
is to build, and its plan will name this file in its `Doc impact`.
`spec/applications.md` describes the pages as they stand ("Who reaches
what", Accounts Management, the Owners and operators card, the Operator Lobby).

## 1. Principles

- **Identity comes from Cordware.** Easy Auth's headers become an
  `Identity` (`cordware/identity.py`); Apply Desk binds it to a person by
  tenant and object ID, as `spec/applications.md` "The people" says.
  A *pending* person, known only by address, reaches nothing until a
  sign-in binds them. *Built.*
- **Roles nest.** At workspace level, Super-admin ⊇ Admin ⊇ Operator; on an
  exercise, Owner ⊇ Operator. Every gate honors the nesting, so a higher
  role never needs the lower one granted separately.
- **Two layers.** A workspace role says what someone may be; a grant on an
  exercise says which exercises they work on, and as what.
- **Participants hold no role.** Applicants and evaluators reach `/me/…`
  because a record names them (an application, an invitation, a panel), not
  by a flag (§4).
- **Fail closed, and say nothing.** A page someone may not reach is a 404,
  so it does not admit to existing. An action refused is said in words, never
  carried out in part.
- **Every change is audited** (§9). No in-app action makes, demotes or
  removes a super-admin.

## 2. Workspace roles

| Role | Stored as | Granted by | Revoked by | Built |
|---|---|---|---|---|
| **Operator** | `person.may_operate` (the operator list) | *Admit*, by an Admin or the super-admin | *Revoke*, by an Admin or the super-admin | Yes (AD2A, AD2W) |
| **Admin** | `person.is_admin`, always with `may_operate` | *Promote*, by the super-admin (any Admin when none is configured) | *Demote*, likewise | Yes, after Review Robin's sys-admin |
| **Super-admin** | derived from Cordware's `SUPER_ADMIN_EMAILS`, never stored | deployer config | deployer config | Yes |

- An Operator may make exercises, and becomes the Owner of each they make.
  Being on the operator list opens no exercise by itself.
- An Admin reaches the Admin pages and manages Operators; an Admin is an
  Operator, so may make exercises. Every gate reads `may_operate or is_admin`.
- The super-admin reaches every Admin page and manages Admins. Their reach to
  exercises is their grants only, as an Admin's: an exercise they hold no role
  on, they adopt (§5). The Operator Lobby lists only what they own or operate
  (§7). Only the seed, acting as the platform (`Actor.platform`), holds every
  exercise.

## 3. Exercise roles

Every exercise has **one or more Owners**. Every Owner is also an operator of
it: **Owner ⊇ Operator**.

| Role | Stored as | Becomes one by | Stops by |
|---|---|---|---|
| **Operator** | an `exercise_operator` row | an Owner adding them | an Owner removing them, or leaving |
| **Owner** | the same row, `is_owner` true | making the exercise; an Owner making an operator an Owner; an Owner transferring ownership to them | an Owner demoting them to operator; transferring their own ownership away; stepping down |

*Built:* the rows, adding and removing operators, Make Owner, transfer,
demote, step down and leave, and the *Owners and operators* card. The
exercise's row lock serializes changes to its Owners.

An **acting Owner** is one who is signed in (bound) and either on the operator
list or the super-admin. An exercise always keeps at least one. Revoked and
pending Owners keep their rows but do not count.

### What each may do on an exercise

| Action | Operator | Owner |
|---|---|---|
| Open every page of the exercise | ✓ | ✓ |
| Set it up: Details, Form, Process, Visibility, Panels, Emails | ✓ | ✓ |
| Run it: open, close and reopen the form, send gates, decide outcomes, release, correct or withdraw released results, extract | ✓ | ✓ |
| Read the emails it sent, and try again one that did not go (Messages) | ✓ | ✓ |
| Email the changes that concern applicants, or clear them (Home) | ✓ | ✓ |
| Invite and remind a gate's evaluators | ✓ | ✓ |
| Post to the timeline, and take an entry down (Messages) | ✓ | ✓ |
| See every dossier item, whatever the views show (ruling 79) | ✓ | ✓ |
| In the Lobby: rename, tag | ✓ | ✓ |
| Duplicate its settings (the copy's Owner is whoever duplicates it) | ✓ | ✓ |
| Leave it (take themself off) | ✓ | ✓, not the last Owner |
| Add an operator | — | ✓ |
| Remove an operator | — | ✓ |
| Make an operator an Owner | — | ✓ |
| Demote an Owner to operator (another, or themself) | — | ✓, not the last Owner |
| Transfer ownership to an operator | — | ✓ |
| Close it, and Reopen a closed one | — | ✓ |
| Archive it, and Restore an archived one | — | ✓ |
| Purge it (with *Purge and archive*) | — | ✓ |
| Delete | — | ✓ |

*Built:* rename and tag in the Lobby, *Duplicate settings only*, the
ownership moves above, and Close, Reopen, Archive, Restore and Delete, each an Owner's alone: the server refuses an operator,
whatever the page offers (`applydesk/exercises.py`, checking
`operators.is_owner`). A ticked set is archived or deleted
whole or not at all. *To build:* the purge (after AD7: until then
*Purge and archive* deletes only the pictures) and duplicating the whole setup (a small
segment of its own); both in `applydesk/guide/todo_master.md`.

### The ownership moves

- **Make Owner**: an operator becomes an Owner; every Owner stays one. An
  Owner's alone.
- **Transfer**: an operator becomes an Owner and the Owner doing it becomes
  an operator, in one audited step. Transfer never leaves the exercise
  without an Owner, so the last Owner may transfer.
- **Demote**: an Owner turns an Owner (themself included: *Step down*, only
  on their own row) into an operator. Refused for the last acting Owner;
  demoting an Owner who does not act is not held.
- **Remove**: an Owner takes an **operator** off the exercise. An Owner is
  never removed directly: they are demoted first, then removed (the author's
  ruling, 2026-11-22). Their row is kept, ended, so re-adding them restores
  it, as today.
- **Leave**: an operator takes themself off, and lands on the Lobby. An Owner
  steps down first.
- **Archived and closed exercises** refuse every move, read under the row lock.
- **Who sees an exercise.** A made exercise (not a sample) is seen as any
  exercise is: by those holding a current grant on it, so every operator an
  Owner adds sees it, and nobody else does. Nothing is held by a browser.
- **Making one** is the Operator's, an Admin's or the super-admin's (§2),
  refused otherwise before the cap. A person may hold at most 50 live
  exercises of their making (archived and deleted ones, and the samples,
  do not count); the count is taken under a lock on their person row, so two
  makes at once cannot both pass.

## 4. Participants

| Kind | Recognized by | Reaches | Built |
|---|---|---|---|
| **Applicant** (*Candidate*, ruling 71) | their application | `/me`: the exercises open to them, their applications, and what is released to applicants, and what the released outcomes' *Candidates* views open of their own dossier | The pages read the signed-in person; `/me` is open to anyone signed in |
| **Invitee** | being on the invite list of a Form whose *Who may apply* is *Invitees* (`applydesk/invitees.py`; "The Process page" in `applydesk/spec/applications.md`) | as an Applicant, for that exercise | `/me` admits them by it (`applydesk/eligibility.py`), and it is checked again on every start, save and submit |
| **Evaluator** | a pair at a gate: their address (UPN, mail or email, casefolded) is the gate's pair for the dossier; membership of a panel a gate draws on is how the pairs are proposed | the dossiers they are paired with, `/me/…/dossiers/<id>` (a dossier's own ID, never its application's; one created by hand included), showing only what the views name ("Who reads which dossier item"), and the exercise page's *Dossiers to review* card, which also lists, read-only, those a released outcome reopens to them after their gate, with the value each outcome released to evaluators since then gave; outside a blind exercise it names the applicant, with their email; they respond in Review Robin, never in Apply Desk | AD2E, AD4, AD5, AD2V |
| **Observer** | named on an exercise as observing it (pre-positioned: the model has a place for them; nothing is built until a later segment) | `/me`: what the exercise grants observers, read-only, as Review Robin's observers read `/me/sessions/<id>/collation` | Later |

An observer, as in Review Robin (`spec/participant_model.md`), is a
participant on `/me`, not an operator: they read, never change, and hold no
role on the exercise's operator pages. What they read will be a view
of their own beside ruling 79's when they are built.

A participant may also be an operator; the two are independent. `/me` and the
exercise and application pages under it are open to anyone signed in
(`gate.signed_in`, else 404); the dossier page adds its own check ("Who
reads which dossier item"). Each page then answers the signed-in person's own
records:

- `/me` lists only the person's own applications, and an exercise only where they are invited, hold a dossier, hold an application, or have dossiers to review or reopened to them as an evaluator; an open call is listed once they start an application there. The exercise page itself still answers anyone its Form admits.
- The exercise page (`/me/exercises/<id>`) answers someone whose Form admits
  them (`eligibility.may_apply`), who has an application there
  (`participant.may_see`), or who is paired with a dossier at a gate in its
  window (`evaluators.reviewing`); anyone else has a 404. A paired evaluator
  gets the page and its card, not the right to start an application.
- The application page answers only its own applicant (`participant.owns`):
  anyone else, the super-admin included, has a 404.
- **Who may start, save or submit.** Only the application's own applicant,
  and on every move, not only the first: they must still be admitted
  (`eligibility.may_apply`) and the form must be open (*Open form* given, any
  stored close time not passed). After *Create dossiers*, *Start* takes only
  the person's own free dossier, and a removed one's draft cannot be submitted
  ("Applying"). A removed invitee's draft stays readable and
  can no longer be saved or submitted. Starting needs the exercise page's own
  reach (`participant.may_see`). Each is a same-site post, refused on the
  server whatever the page showed; a refusal is said in words, and a post for
  someone else's application is a 404. Starting, saving and submitting are
  audited (§9).
- ***Select people*'s typeahead** (`/me/exercises/<id>/people`) answers only
  someone who may see the exercise and may work on an application now, a
  draft of theirs or a new one, and only for a pool a *Select people* question of the published
  form names (else 404). A panel pool offers that panel's members; the
  institution pool offers the directory's people alone, never Apply Desk's own
  records. It cannot be used to list anyone a question does not name.

### Who reads which dossier item

Ruling 79; the Visibility page sets the views (`applydesk/spec/applications.md`, "The Visibility page"). What a dossier is and what its items are: `applydesk/spec/data_and_visibility.md`.

- **Who opens the dossier page** (`routes_me._admitted`): the exercise's operators, who open every dossier (ruling 9), and an evaluator paired with it (`applydesk/evaluators.py`, `access`), matched by address against the signed-in identity, never by a link (to Review Robin a gate's evaluators are ordinary reviewers, and being one there opens no dossier here): `ProfileLink` grants nothing by itself. The exercise must show on `/me`, and a draft application's dossier is 404 to everyone; a Create dossiers dossier whose application is a draft shows its fields alone. A blind exercise redacts what the page names, not who opens it. An evaluator's view is audited `dossier.viewed`; an operator's is not. The same check serves the dossier's pictures, which are further limited to the questions the viewer's views name.
- **An evaluator** reads, of a dossier they are paired with, the union of the views of the gates whose window admits them (`applydesk/evaluators.py`, `access`): from the gate's send until its results are in (*sent*, *opened*, *closed* or *detached*).
- **A past evaluator** (their gate's results are in) is readmitted, read-only, once the exercise's views are saved and an outcome released to evaluators comes after their gate and its current *Past evaluators* view names something. They read that view alone, not their old gate's; what the outcomes released to evaluators decided is on their table of dossiers.
- **A candidate** always reads their own submitted form, and beyond it the current *Candidates* view of the outcomes released to applicants that are decided for them.
- **Operators** read every item.
- **A ceiling** on a form question or dossier field bars it from every view of the audience it names; no view passes it.
- **A name is not an item**: a blind exercise redacts the applicant's name and email on evaluator pages, and a Confidential gate hides names on its own page and files, whatever the views name.
- **Before the views are first saved**, each gate's view is its seed and no outcome opens anything.

## 5. What each kind of account may do

✓ yes; ○ on the exercises where they hold that role; — no.

| Capability | Participant | Operator | Exercise operator | Exercise Owner | Admin | Super-admin |
|---|---|---|---|---|---|---|
| Their own `/me` pages | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| The Operator Lobby, listing what they own or operate | — | ✓ | ✓ | ✓ | ✓ | ✓ |
| Make an exercise, becoming its Owner | — | ✓ | ✓ | ✓ | ✓ | ✓, once bound |
| Set up and run an exercise; read every dossier item | — | — | ○ | ○ | via adopt | via adopt |
| Add or remove operators; Make Owner; demote; transfer | — | — | — | ○ | via adopt | via adopt |
| Close, reopen, archive, restore, purge or delete an exercise | — | — | — | ○ | via adopt | via adopt |
| Admin → Exercises Diagnostics: every exercise, its Owners, Outbox, Audit log | — | — | — | — | ✓ | ✓ |
| Admin → Accounts Management: Admit and Revoke Operators | — | — | — | — | ✓ | ✓ |
| Promote and demote Admins | — | — | — | — | only when no super-admin is configured | ✓ |
| Admin → System Status | — | — | — | — | ✓ | ✓ |

**Adopt** (built): from Exercises Diagnostics an Admin or the super-admin who
holds no role on an exercise may read its diagnostics, but must *adopt* it to
open its pages or change anything: an audited step (`exercise.adopted`) that
makes them an Owner of it. The row's *Manage* adopts, asking first, as Review
Robin's *Manage* self-adds a sys-admin; where the viewer already owns or
operates the exercise it only opens Home. The super-admin adopts too (the
author's ruling, 2026-11-22): nobody edits an exercise without a recorded
role, so every change has an Owner on record.
- Adopting one they already operate makes them an Owner; adopting one they
  already own changes nothing and audits nothing.
- It needs the exercise's row in the database and a person row for the actor
  (an unbound super-admin cannot adopt).
- Once adopted, they are an Owner as any other. A later Demote keeps the Owner
  rows they adopted, as Revoke keeps an operator's grants.
- Stepping down and leaving are §3's.

## 6. Who reaches which pages

| Pages | Reached by | Built |
|---|---|---|
| `/operator/…` (the Lobby, making an exercise) | an Operator, Admin or the super-admin | Yes |
| An exercise's pages, `/operator/exercises/<id>/…` | its operators and Owners, an Admin or the super-admin among them once adopted | Yes |
| Owner-only posts (operators, ownership, close, reopen, archive, restore, purge, delete) | its Owners | Operators and ownership, close, reopen, archive, restore and delete: yes. Purge: to build (after AD7) |
| `/admin/…` | Admins and the super-admin | Yes |
| `/me`, `/me/exercises/<id>/…` (not dossiers) | anyone signed in; then by their records (§4): the exercise page to those admitted or applied, an application to its applicant only, its posts and the typeahead to someone who may apply now | Yes |
| `/me/exercises/<id>/dossiers/<dossier>` and its photos | the exercise's operators, or an evaluator paired with the dossier at a gate in its window (§4, "Who reads which dossier item"); anyone else 404, on a local run too | Yes |
| `/` and `/operator` | an operator lands on the Lobby; anyone else signed in on the User Lobby (`gate.landing`) | Yes |

## 7. The Operator Lobby and Exercise Home

- **The Lobby lists only the exercises the viewer owns or operates**, the
  super-admin and Admins included (the author's ruling, 2026-11-22). Every
  exercise is seen on Admin → Exercises Diagnostics instead. On a local run
  the seeded person, Local Operator, owns the sample exercises in the
  ordinary way: the seed grants them (`applydesk/seed.py`), not their being
  super-admin.
- **Your role** replaces *Created by*, on the Lobby and the Archive: an
  *Owner* or *Operator* chip for the viewer on that exercise; the Lobby sorts
  by it as by the other columns, Owner first.
- **The tick panel follows the role.** *Purge and archive* and *Delete* are
  disabled when a ticked exercise is one the viewer only operates, and a note
  lists those exercises; the server refuses regardless. *Duplicate*, rename and
  tags are open to operators.
- **Exercise Home's card is *Owners and operators*.** Owners
  first, each marked *Owner*, then operators; a pending person says *Not yet
  signed in*. Each row offers only the moves the viewer may make:

  | Row | An Owner sees | An operator sees |
  |---|---|---|
  | Another operator | *Make Owner*, *Transfer ownership*, *Remove* | nothing |
  | Another Owner | *Make operator* | nothing |
  | Their own row | *Step down to operator* (not the last acting Owner) | *Leave* |

  An Owner also has *Add operator*, the operator-list search the card has now.
  *Transfer ownership*, *Remove* and *Leave* ask first and take the
  Outline-amber or Destructive role (`spec/ui_elements.md` §6); *Make Owner*
  and *Make operator* are Secondary. For an operator the card is otherwise
  read-only and says only Owners change who.
- **Exercises Diagnostics** names every Owner of each exercise (*Owners*), not
  one.

## 8. Guards

- **At least one acting Owner, always.** Demote and step down are refused
  (`last_owner`) for the last acting Owner; *Leave* is refused an Owner
  (`owner_leaving`); transfer always leaves one. The check runs under the
  exercise's row lock, so two Owners demoting each other at once cannot both
  succeed.
- **Owners and operators come from the operator list.** Adding an operator,
  making an Owner and transferring all require the person to be on it.
- **An Owner is demoted before removal** (§3): *Remove* refuses an Owner
  (`is_owner`).
- **Revoking from the operator list** ends the person's access at once and
  keeps their grants, so re-admitting restores them. It refuses an Admin, who
  is demoted first, and is refused (`sole_owner`) while they are the **only**
  acting Owner of a live exercise; ownership is handed over first, as Review
  Robin's `sole_owner` refuses.
  - It applies only when the person revoked counts as an acting Owner.
  - It locks each owned exercise before counting; after its update it
    re-checks under those locks and undoes the update if it would refuse.
  - Archived exercises do not hold it.
- **A super-admin's row is protected** (built): no Revoke, Promote or Demote
  acts on it, whoever acts, and nobody acts on their own row in Accounts
  Management. No in-app action deletes it either.
- **Admins** (built):
  - Promote and Demote are the super-admin's; with no super-admin configured,
    any Admin may (Review Robin's fallback).
  - Promote needs a bound person (a pending one is refused) and puts them on
    the operator list if they are not on it.
  - The last Admin is never demoted, a super-admin configured or not.
  - Demote keeps them on the operator list.
- **Deleting a person** is allowed only for one with no history: never signed
  in, no grants, never an audit actor (Review Robin's `has_history`).
- **A pending person** may be admitted and granted, and reaches nothing until
  bound; two pending matches for one sign-in fail closed (built).
- **A refusal** is said in words on the page it came from, with a status line
  key, never text from the URL (as Accounts Management's are).

## 9. Audit

Every change writes an `audit_event` with the actor. The table holds the
events about people and what they reach; the full list is in
`applydesk/spec/architecture.md`, "Audit".

| Event | When | Built |
|---|---|---|
| `person.created`, `person.bound`, `person.signed_in` | a person is made, bound, first signs in | Yes |
| `person.admitted`, `person.revoked` | onto and off the operator list | Yes |
| `exercise.created` | an exercise is made, its maker its Owner | Yes |
| `exercise.operator_added`, `exercise.operator_removed` | an operator added or removed | Yes |
| `exercise.ownership_handed_over` | a transfer | Yes |
| `exercise.owner_added` | Make Owner | Yes |
| `exercise.owner_demoted` | an Owner made an operator, or stepping down (`context.stepped_down`) | Yes |
| `exercise.operator_left` | an operator leaves | Yes |
| `exercise.adopted` | an Admin or the super-admin adopts an exercise as Owner (not when already an Owner) | Yes |
| `exercise.closed`, `exercise.reopened` | an Owner closes an exercise (with the reason when something was outstanding) or reopens it | Yes |
| `exercise.file_downloaded` | an operator downloads one of Extract data's files or a gate's four (who, which, how many rows; never contents) | Yes |
| `exercise.change_noted` | a change applicants are told about is made (the closing date, the form's questions, *Results expected*, an early close), beside the event of the save that made it | Yes |
| `gate.evaluators_emailed` | an operator invites a gate's evaluators or reminds those not done (which gate, how many; no address) | Yes |
| `exercise.timeline_posted`, `exercise.timeline_taken_down` | an operator adds an announcement or milestone to the timeline (which, for whom, how many emails; no text), or takes it down | Yes |
| `exercise.changes_told`, `exercise.changes_dismissed` | an operator emails those the listed changes concern, or clears the list with *Nothing to send* (how many; no address) | Yes |
| `exercise.archived`, `exercise.restored`, `exercise.deleted` | an Owner archives (*Purge and archive* too, which deletes its pictures), restores, or deletes (*Delete* on the Lobby's panel, which deletes its pictures too); deleting is Owner-only, with no exception | Yes |
| `candidate.added`, `candidate.removed` | an entry added to an exercise's Create dossiers (`context.via`: `search` or `csv`) or taken off | Yes |
| `dossier.viewed` | an evaluator's dossier page rendered, with the gates admitting it and the identity's addresses | Yes |
| `invitee.added`, `invitee.removed` | someone put on a Form's invite list (`context.via`: `search` or `csv`) or taken off | Yes |
| `person.promoted`, `person.demoted` | Admin granted, taken away; a Promote that lists someone also writes `person.admitted` | Yes |

## 10. Open

- **Observers**: what an exercise grants them (which dossier items, which
  outcomes), and who names them (its Owners, on Home, as Review Robin's
  operators name observers). Decided when they are built.

Decided 2026-11-22 (the author): the Admin tier is built; the super-admin
adopts as an Admin does; observers are participants on `/me`, pre-positioned
here and built later.
