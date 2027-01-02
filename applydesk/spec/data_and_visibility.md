# Apply Desk — the data and who sees it

What Apply Desk keeps, what a dossier is, and who sees what of it. This file says how those fit together. The rest is said once elsewhere: each page's behavior in `applydesk/spec/applications.md`, each table and service in `applydesk/spec/architecture.md`, and who may open what in `applydesk/spec/permissions.md`.

*Built*, except where a line says otherwise.

## 1. Three places

| | Place | What it holds | Who reads it |
|---|---|---|---|
| 1 | **The store**, the database | Everything collected or derived, whoever may see it | Operators, on their pages; everyone else, only through the dossier |
| 2 | **The dossier**, one record per submission or entry | What is read on screen | Operators, every item; evaluators, on its page, the items their views name; the candidate, on their own application page, their form and what outcomes open to them |
| 3 | **Extraction**, files | Data taken offline | Operators only |

- **The store is the one source of truth.** It keeps what is collected (applications, dossier fields, operators' entries) and what is derived (gate results, outcomes).
- **A file the server makes is recorded:** the audit trail keeps who took it, which file and how many rows, never what it held. Dossiers' and Panels' own CSVs are made in the browser from the page already open, and are not recorded.
- **Extraction reads the store, not the views.** A file may hold what no reader of a dossier is shown (`applydesk/spec/applications.md`, "Extract data"). One exception: a gate file's answer columns are invented sample answers, on real exercises too, because the store keeps no evaluator's answers (§3).

## 2. The dossier

- **It is a record of its own,** with its own ID, never its application's. Pairs, gate entries, gate results and outcomes belong to the dossier, not to the application.
- **What makes one** is the exercise's first item:
  - **A Form:** submitting an application makes its dossier. An application never submitted has none. One returned to draft keeps its dossier, which answers 404 to everyone until it is submitted again.
  - ***Create dossiers*:** each entry makes one, once the exercise is published and on each later add.
  - **A Form after *Create dossiers*** makes none: each application is for one of the person's dossiers already made, picked when it is started, and submitting it writes its *Pre-fill, editable* answers over that dossier's fields.
- **A person may have several,** one per submitted application or entry.
- **Retiring keeps the row.** Removing a *Create dossiers* entry retires its dossier; adding the person again makes a new one.
- **Whom it is about.** A *candidate* is the person a dossier is about. An *applicant* is a candidate who submitted through a Form; a candidate on *Create dossiers* need not be one.
- **What it holds:** every section of the submitted form, when there is one; its dossier fields; every gate's entry and results; and every outcome's value, reason, note and next steps.
- **It is read as it stands.** Nothing is frozen when a gate is sent, so an evaluator sees a later change at the next load; the gate notes which version it was sent, and the operator is told of a later one. A frozen version per gate is deferred (author, 2026-12-09).

## 3. What the store does not keep

- **Evaluators' own answers.** They stay in Review Robin. Pulling a gate's final results reads them, works out the gate's results (up to three) and keeps only those, which may include comments joined as text.
- **Earlier values, but for a submitted application's and a released result's.** Each submit keeps its answers as a numbered version, which only the exercise's operators can read, on the dossier's page; a replaced picture is not kept, only its fingerprint, and every picture is deleted when its exercise is archived or deleted, leaving its file name, size and when. A released result that is corrected or withdrawn is kept too, with who changed it, when and why, for the exercise's operators on the dossier's page. A result's note and next steps are read by its applicant, once released to applicants, and by the exercise's operators; no evaluator's page has them. Saving over a draft's answers, an entry or an outcome's value that is not released replaces it; the audit trail records that a save happened, not the value before. For entries and outcomes it gives only how many cells changed.
- **A change applicants are told about** (the closing date, *Results expected*) keeps what it was and what it is now; a change of the form's questions keeps the two versions' numbers.
- **What is added to the timeline** is read by the exercise's operators and by those it is for ("The Messages page"). Taken down, only the operators still see it, on Messages.
- **An email is kept as it was sent,** with the address it went to, for the exercise's operators on Messages. One not yet tried holds no text. Nothing deletes it until the purge is built, which takes it with the exercise's other data.
- **What is worked out on read:** whom such a change concerns, whether an outcome is *Decided*, a combined result, a notes column, and whether an unsent gate is *Ready*.

What a gate was sent is the exception: each transfer keeps its files as sent, and nothing changes or deletes them.

## 4. Who sees what

- **Who sees what is decided in Apply Desk alone.** Review Robin is sent no visibility setting, observer or release, and being a reviewer there opens no dossier here.
- **It is set where people read,** on the Visibility page: a view for each gate's evaluators, and two for each outcome, its candidates and its past evaluators. An item carries no audience or start date of its own.
- **An item is one of:** a form question, a dossier field, a gate's result, a gate's entry with its reason, an outcome's reason. An outcome's value is not an item: a release that reaches applicants shows it to the candidate, and one that reaches evaluators shows it to the past evaluators its *Past evaluators* view readmits, in their table of dossiers (author, 2027-01-02).
- **A new item starts in no view,** and the page flags any item no view shows. There is no separate setting for whether a field is in the dossier.
- **A ceiling,** on a form question or a dossier field, bars an audience whatever the views say.
- **A photo is an item like any other,** in a blind exercise too: a photo or screenshot asked for need not identify anyone. An operator who wants a face kept from evaluators leaves it out of their views or sets its ceiling.
- **A candidate always reads their own submitted form.** Views only add to it.
- **Release is per audience:** an outcome's release to candidates and its release to evaluators are recorded separately, each with its time. One *Released* switch on Dossiers makes both, for the audiences Process ticks *Update timeline* for.

The views' rules are in `applydesk/spec/applications.md` ("The Visibility page"); who is admitted to a dossier, and when, is in `applydesk/spec/permissions.md` ("Who reads which dossier item"). A dossier from *Create dossiers* opens to its evaluators as any other does: its fields, and its submitted application's answers.

## 5. Names and IDs

Hiding a name is separate from the views, which govern items.

| Where | Blind exercise | Confidential gate |
|---|---|---|
| The dossier, to an evaluator | Name redacted in its heading and *Applicant* line; an answer that names the person still shows if a view names it | No effect: it still names the applicant |
| The evaluator's table of their dossiers | Dossier ID alone: no name, no email | No effect: name and email |
| The gate's own page, to operators | Dossier ID | Dossier ID |
| What Review Robin receives | Dossier ID | Dossier ID |

- **Otherwise** Review Robin receives the application ID, or the Dossier ID for a *Create dossiers* dossier, whatever application a later Form takes for it.
- **Extracted files** can name applicants or carry Dossier IDs, as the operator chooses. A gate's file starts on Dossier IDs; outcomes start on names unless the exercise is blind; *Extract all data* starts on names unless the exercise is blind or any gate is confidential. `applications.csv` always names them.
- **The *Alias key*** maps Dossier IDs back to applicants. It is a file made when asked for, for operators, never part of *Extract all data*, and Review Robin never receives it.
