# Apply Desk — the data and visibility model (draft)

**Status:** a draft, collected on 2026-11-21 from the author's rulings. It becomes a spec in `applydesk/spec/` once the store is built: AD2 for the tables, AD4 for the form, AD5 for dossiers. Until then the rulings in `applydesk/guide/todo_master.md` are the authority. This file gathers them in one place and says how they fit together; where the two differ, the ruling wins. Ruling numbers below are that file's.

## 1. Three places the data lives

Apply Desk's data comes from three sources:
- **Applicants** submit it through the form.
- **Evaluators** answer in Review Robin, and Apply Desk pulls the answers back.
- **Operators** type it in.

Some of it is derived from those: a gate's results, and an outcome's value and combined result. It lives in three places, each with one job (ruling 69).

| | Place | What it is for | Who reads it |
|---|---|---|---|
| 1 | **The store**: the database tables | The one source of truth. Everything collected or derived is kept here. | Apply Desk itself; people only through 2 and 3 |
| 2 | **The dossier**: a page per candidate | What people need to read on screen, item by item, each item shown by the views that name it | Operators, applicants and evaluators, as the views allow |
| 3 | **Extraction**: CSV files | Data taken offline. By default the dossier's content; it may carry more from the store | Operators only |

The rule between them:
- Everything goes into the store.
- Only what must be read on screen goes into the dossier, each item marked at setup with who sees it and from when.
- Extraction follows the dossier by default and may add more from the store, for operators.

## 2. The store

Every value is kept, whatever is shown of it.

- **The dossier is its own record, with or without an application** (rulings 32, 81). As built, the `dossier` table holds it: its own ID (never the application's), its exercise and its source, a *Create dossiers* entry or an application, or both. Pairs and cells hang off it as built; results, parts and the alias key will, not the application's. Retiring sets `retired_at`; nothing is deleted. From the form it is to be minted at submit or at the form's close, the operator's choice, so a draft has none (AD4; until then the only form dossiers are the samples', recorded by the seed). From *Create dossiers* it is minted when the exercise is published and on each later add.
- **The pair is who evaluates which dossier at a gate** (rulings 27, 34, 82). As built, the `pair` table holds one row per gate, dossier and evaluator: the source that gave the evaluator (a panel, or *Nominated*), whether the fill or a hand made it, and when. The `gate_dossier` table holds each dossier's standing at the gate: approved (by whom, when), edited by hand (a removal too, so a removed pair is never filled back) and flagged (why a recompute left it alone). Each gate's `pairs_revision` moves with every change to its pairs, so a page can tell that another change won.
  - The fill proposes once. A change recomputes only the dossiers it touches: one newly entered, one whose evaluator left its source or is now its own candidate, one short of a minimum. An approved or hand-edited dossier is never changed under any mode, fill pairs included; when a change makes its pairs wrong it is flagged, with the reason. A dossier no longer entered that a hand kept stays, flagged, until the operator releases it.
  - Nothing is recomputed once the gate's session has opened.
  - Where the evaluators are read: an evaluator is a person (their Panels roster row, else the pending person their address keeps), so the pairs answer "who is paired with whom" by a query, for Extract, the Review Robin hand-off and the pages. No page re-runs the fill.
- **What writes a dossier** (rulings 26, 77, 81, 83): an application submitted through the form, or the *Create dossiers* item, an entry per dossier (the `candidate` table; *Candidates* in code), when it is the first item of the first stage. A Form may follow it and writes to the dossiers already made (AD4's entry rule; until then nothing joins them); a Form first creates its own, so *Create dossiers* is not offered after one. A candidate with two applications has two dossiers.
- **How entries are made** (ruling 83, author 2026-11-27):
  - *Add people* takes pills of names or addresses, as the Form's *Add invitees* does, and *Add* makes *Dossiers per person* entries (1 to 20) for each, titled *Dossier 1*, *Dossier 2* and on; a CSV gives one entry a row, with an optional title.
  - There is **no per-person maximum** on *Create dossiers*: *Max dossiers per person* is the Form's alone (`exercise.dossiers_per_person`, saved with Process).
  - Removing an entry retires its dossier; adding the person again makes a new entry, never a revival.
  - A new exercise starts with a blank first stage, so the operator chooses between a Form and *Create dossiers*. Publishing the first stage needs one of them first (`timeline_checks`).
- **Where the entries are seen:** on the Dossiers page, which is one table. A minted entry is its dossier's row, marked *Created by hand* with its title and a *By hand* chip; one not yet minted (before publishing) is a *No dossier yet* row. A dossier made this way has no page of its own yet (AD2V). The Form's invitees are the Invitees tab's.
- **Form answers**, as submitted. The one upload is a photo question's picture, a photo or a document scan (AD4E): kept as a JPEG in `application_photo`, read as the question's visibility says, and kept until the exercise is archived (ruling 85; the deletion not built yet). Nothing else is uploaded (ruling 3).
- **Evaluators' responses**, pulled from Review Robin.
  - Review Robin keeps nothing visible after its window (ruling 26).
  - A gate's responses become final when the operator pulls them after the session closes (ruling 57).
  - A gate is keyed by a stable per-exercise key, not its number (ruling 37).
- **A gate's life in Review Robin, and what it was sent** (rulings 24, 29, 48, 57, 58). As built, three stores hold it:
  - `gate.rr_state` is the session's state as last known: none, *set up*, *sent*, *opened*, *closed*, *detached* or *results in*, each step stamped once. *Not ready* and *Ready* are Apply Desk's own view of a gate not yet sent, derived on read and never stored. A gate counts as opened from *opened* on, which is what locks its pairs and its settings.
  - `gate_transfer` is a row per transfer: a set-up, a send or a re-send, with the sender's transfer ID, its status (`pending` until the browser brings Review Robin's answer back), the session's name and code, who and when, Review Robin's receipt and **the four files as sent** (reviewers, reviewees, relationships, settings) with their digest. Nothing is ever changed or deleted. The latest send is the gate's frozen copy (ruling 25): *Re-send* and *Changed since sent* compare against it, and it holds what Review Robin received even when the pairs have since moved.
  - `gate_progress` is a row per paired evaluator: their pairs and how many are done, as the last pull reported. The gate's line is added up from these rows, never kept as text.
  - A pull is how the gate learns its state: it records what Review Robin reports and replaces the progress rows. A gate *closed* in Review Robin has its final results pulled (ruling 57) and is then *results in*, unless that pull finds the session reverted to draft; a gate *detached* there is concluded by hand (ruling 58). The operator's browser relays Review Robin's status with each pull, and its `results.csv` with *Pull final results*, which writes each derived result to `gate_result_value` (AD6).
  - A sample exercise's gates are simulated on the server behind one adapter (`review_robin.py`); a made exercise's reach Review Robin.
- **Derived values**:
  - **A gate's results:** up to three per gate, each derived from one response field. The derivation sets the result's type (ruling 21). As built (AD2H), `gate_result_value` holds one row per dossier and result: a number, or text for a list's value or joined comments. The headline result's text doubles as the gate's note on Dossiers. The seed writes a sample's; a made exercise's *Pull final results* writes its own (AD6). Dossiers never does.
  - **A dossier's entry at a gate and its value at an outcome:** `gate_entry` (*Entered* or *Not entered*) and `outcome_decision`, one row each per dossier and gate or outcome, keyed on the dossier. Each records how it was set (`rule`, `hand`, `csv` or `seed`), an optional reason, who and when. No row is *—* at a gate, *Pending* at an outcome. Dossiers' *Lock* writes them, guarded by `exercise.dossiers_revision`.
  - **An outcome's value and combined result:** *Decided* is derived, not stored (`stages.decided`: some dossier holds a value and none reached is *Pending*). Release is recorded per audience, each with its own time (ruling 38), in `outcome_release`; withdrawing sets `withdrawn_at` and deletes nothing. A notes column is never stored: Dossiers derives each cell's note on read.
- **Operator entries:** values set by hand on Dossiers, the panels and their people (ruling 4), and the setup on Process and Form. An operator entry is either a dossier item, with grants like the rest, or store-only. Both kinds exist (ruling 70).

## 3. The dossier

The page a candidate's readers open. It is displayable; what each reader sees of it is set where they read (ruling 79).

- **Whose it is** (ruling 70): a dossier belongs to a **candidate**, the person or people it is about. An **applicant** is a candidate who submitted through a Form. A candidate from *Create dossiers* is not an applicant.
- **What it holds** (ruling 68): every section of the submitted form (when there is one), every gate's results and every outcome, plus any operator entry marked as a dossier item (ruling 70).
- **A photo is an item like any other** (rulings 70, 71): shown as the views say, even in a blind exercise. Blind review's redaction (ruling 6) covers the name and identifiers, not a photo, because a blind exercise may ask for a photo or screenshot that does not identify anyone. An operator who wants a face hidden from evaluators leaves it out of their views, or sets its ceiling to *never to evaluators*.
- **Who sees an item, and when, is set where people read** (ruling 79, superseding the per-item grants of rulings 26, 33, 68 and 71), on the Visibility page (`applydesk/spec/applications.md`, "The Visibility page"):
  - **Each gate** has one view, whatever panel an evaluator came from: what its evaluators see of the dossiers they are paired with, during the gate's review window.
  - **Each outcome** has two views, *Candidates* and *Past evaluators*, from its release to that audience (ruling 38) until a later outcome changes it. Each *Continues* the outcome before, *Adds* to it or *Resets* it. A past evaluator reopens a dossier read-only and sees what the current *Past evaluators* view names, not what their own gate showed them.
  - **A candidate always sees their own submitted form.** A view adds to it a gate's results and entry, a dossier field or an outcome's reason, for the outcomes decided for them.
  - **A new item starts hidden from every view**; the page flags an item no view shows.
  - **Each form question's and dossier field's ceiling** (*Never to evaluators*, *Never to candidates*, *Operators only*) is set on the Visibility page, and no view passes it.
  - **Until the views are first saved**, each gate's view is its seed: what the retired *Shown to evaluators* switch showed. An outcome's views start empty.
- **Operators see every item** (rulings 9, 68).
- **Which dossiers an evaluator may open at all:** only those they are paired with at a gate (ruling 9), matched by their address, while that gate is sent, opened, closed or detached (AD5). The dossier page, its photo route and the `/me` exercise page's *Dossiers to review* card share one rule (`evaluators.access`). Their gate's view then says what they see on it.
- **A gate's panel reads a frozen version** (ruling 25): deferred (author, 2026-12-09). An evaluator reads the dossier as it stands; the live test runs its gates after the form closes, so answers do not change under them.
- **Blind and confidential identity:**
  - A blind exercise's dossier redacts the applicant's name and identifiers (ruling 6).
  - A confidential gate shows Dossier IDs on its page and in its files (ruling 42).
  - Review Robin receives the Dossier ID in place of the application ID in a blind exercise or at a confidential gate (ruling 43), and the application ID otherwise.
- **Release is per audience** (ruling 38). An outcome's view for candidates opens at its release to them.
- **Not the dossier:** the applicant's timeline shows only the stages ticked *Shown to applicants* (ruling 46). That is the stage's visibility, not an item's.

## 4. Extraction

Files for offline work, for operators only.

- **In the dossier or not is set on the field** (ruling 71). Every field is set one way or the other where it is defined: a form section, a gate's result, an outcome, an operator entry. A field in the dossier is then meant to be seen: at least one view shows it (ruling 79). Dossier-mode extraction follows that setting; process-mode extraction carries what the store holds.
- **Two primary modes** (ruling 70), and both exist:
  - **Following dossiers:** organized around the data collected, one candidate's items as columns.
  - **Following the process:** organized around the exercise's stages, gates and outcomes.

  Either may carry more than any dossier shows, from the store. The exercise's settings are the clearest case: they are no candidate's item.
- **Identity follows the exercise's confidentiality.**
  - Files can carry Dossier IDs in place of names.
  - The *Alias key* maps Dossier IDs back to applicants. Review Robin never sees it (ruling 43).
- **File names use the gate's stable key** (ruling 37).
- **Downloads are to be logged** once the store exists.
- **Today** Extract data is built on sample data, card by card (`applydesk/spec/applications.md`, *Extract data*):
  - *By gate* and *Extract setup* are already process-shaped.
  - *Applications* and *Outcomes* sit nearer the dossier mode, but are not yet organized per dossier item.
  - *Alias key* serves both.

## 5. The rulings collected

| Ruling | What it adds to this model |
|---|---|
| 3 | No uploads in MVP applications: form answers only |
| 4 | Apply Desk keeps the rosters (panels), not Review Robin |
| 6 | A blind exercise's dossier redacts name and identifiers |
| 9 | An evaluator opens only the dossiers they are paired with; operators open all |
| 21 | A gate yields up to three results, each derived from a response field |
| 25 | The dossier is the record a panel opens; sending a gate freezes what its panel sees |
| 26 | A dossier per candidate entry, written in parts by the form, gates and outcomes, each with an audience and a from-stage; *Create dossiers* (`candidate`) where no form comes first |
| 32 | The dossier is its own table at AD2 |
| 33 | One vocabulary for what a reader sees, per dossier part (refined by 68) |
| 37 | A gate's stable key names its URL and its files |
| 38 | *Decided* is derived; release is per audience |
| 42 | A confidential gate hides names on its page and files |
| 43 | The confidential identity is the Dossier ID; the *Alias key* maps it back |
| 46 | *Shown to applicants* is per stage, for the timeline |
| 57 | A gate's results are final when its final results are pulled |
| 68 | Grants per dossier item (form section, gate result, outcome), each from a stage; operators see all; set on Form and Process |
| 69 | The three places: the store, the dossier, extraction |
| 70 | Extraction's two modes; operator entries of both kinds; *candidate* and *applicant*; a photo subject to grants |
| 71 | The first grant is *Candidate*; a photo follows its grants in a blind exercise too; in-dossier or not is set on each field, and an in-dossier field needs grants (grants superseded by 79) |
| 79 | Visibility set where people read: each gate for its window, each outcome for candidates and past evaluators (continue, add or reset); a candidate sees their own form; new items start hidden; each field keeps its ceiling |
| 81 | The dossier is its own record, with or without an application; minted at submit or form close, or at publish from *Create dossiers* |
| 82 | A change recomputes only the pairs of dossiers it touches that are neither approved nor hand-edited; none once the session opens |
| 83 | The first item populates dossiers: a Form (a dossier per submission) or *Create dossiers* (an entry per dossier, a person may hold several, as many as are added); a later Form adds to existing dossiers through an entry rule (AD4); the Form's *Max dossiers per person* is the Form's alone |

**Superseded and not to be built:**
- Ruling 5's "the dossier shows only the *Shown to reviewers* section" became ruling 26's parts, then ruling 68's grants per item, then ruling 79's views where people read.
- Ruling 10's per-handoff alias key became ruling 43's Dossier ID.
- Form's per-card *Shown to evaluators* switch is retired: the Visibility page replaces it.

## 6. Open questions

- **The extraction page's shape:** one card per mode, or a mode chosen per file. This is a layout question for the build that stores dossiers, not a ruling.
