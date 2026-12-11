# Segment AD2V — Who sees what of a dossier

**Opened:** 2026-12-10 · **Theme:** ruling 79 built: what each gate's evaluators see of a dossier during the gate, what each outcome opens to candidates and past evaluators, each field's ceiling, and the flag for an item no view shows, all set on one Visibility page · **Related:** `applydesk/guide/todo_master.md` (rulings 38, 42, 68, 71, 79, 85), `applydesk/guide/ad2_series.md` (the AD2V row), `applydesk/guide/segment_AD5_evaluator_dossiers.md`, `applydesk/docs/data_and_visibility_model.md`

## Opportunity

- **One switch for every audience.** A form question and a dossier field each carry one boolean, *Shown to evaluators* (`FormCard.shown`, `DossierField.shown`). Every gate's evaluators see the same items, whatever the gate; ruling 79 (2026-11-23) asked for a view per gate and per outcome, and `applydesk/spec/applications.md` says so under *Ruled, not built*.
- **Candidates see only an outcome's value.** `stages.released_results` shows a released outcome's value on `/me`; a gate's results, a dossier field or the reason given with a decision never reach the candidate, though the pilot needs some of them to (author, 2026-12-10).
- **A past evaluator sees nothing.** Once a gate's results are in, its evaluators' window closes (AD5); ruling 79 lets an outcome open the dossier to them again, and nothing does.
- **Nothing flags an item nobody sees.** An item in the dossier is meant to be seen by someone (ruling 71); the pages do not say when no view shows it.

## Decision

- **A view is a set of dossier items.** Three kinds of view, all per exercise:
  - **A gate's view** (author, 2026-12-10: per gate, not per gate × panel): what every evaluator paired at that gate sees of their dossiers during its window. One view whatever panel the evaluator came from; per-panel views wait until a pilot asks.
  - **An outcome's candidate view**: what the candidate sees of their own dossier from the outcome's release to candidates, beyond the outcome's value, which a release shows already (ruling 38).
  - **An outcome's evaluator view**: what the evaluators of the gates before it see of the dossiers they were paired with, from its release to evaluators. It reopens their access to those dossiers (ruling 79), read-only, as AD5's page.
- **An outcome's view continues, adds or resets** (ruling 79): *Continue* keeps what the previous outcome showed that audience; *Add* shows that and its own items; *Reset* shows its own items alone. The first outcome's *Continue* starts from nothing.
- **The items a view may name**, each by its stable key:
  - each form question (`q<n>`), a photo question included: each photo question is its own item with its own row (author, 2026-12-10);
  - each dossier field (`d<n>`);
  - each earlier gate's results, one item per result (`<gate>.<result>`), and its entry (entered or not, and the reason);
  - each earlier outcome's decision reason (`<outcome>.reason`).
  A gate's own results are never in its own view; an outcome's view names only gates and outcomes before it.
- **Each form question and dossier field has a ceiling** (ruling 71): *Never to evaluators*, *Never to candidates*, both, or neither. A view cannot name an item past its ceiling; the page greys the cell and says why.
- **One Visibility page on Setup**, after Process (author, 2026-12-10): a grid, dossier items as rows grouped by stage, views as columns in Process order, a checkbox per cell. Rows carry the ceiling; columns carry an outcome's *Continue / Add / Reset*. A row no column shows is flagged *Seen by no one but operators*.
- **Today's switch seeds the views, then retires** (author, 2026-12-10): the migration puts every item now *Shown to evaluators* into every existing gate's view, so nothing an evaluator sees changes on upgrade. Outcome views start empty. `FormCard.shown` and `DossierField.shown` are dropped once the readers have moved; the Form card and the dossier field card show the ceiling where the switch was.
- **Operators see every item** (ruling 79); the operator dossier page shows who sees each item, by view, in place of its *Shown / Not shown* split.
- **Blind and Confidential stay as ruled**: a blind exercise redacts the applicant's name on evaluator pages; a Confidential gate hides names on its own page and files and leaves its evaluators' dossier unchanged (ruling 42, kept 2026-12-10). A view governs answers, not the name.

Rejected: **settings on each Process card** (a checklist on each gate and outcome card). It sits beside what it governs, but no one place shows an item seen by nobody, or what a candidate will see across outcomes (author, 2026-12-10). **Keeping *Shown to evaluators* as each new gate's default** was rejected for the same reason ruling 79 gives: a new item starts hidden, and a default per item is a second place to set the same thing.

## Semantics

- **A new item** (question, field, gate, outcome) starts in no view. **A new gate** starts with an empty view. The page flags both.
- **A removed item** leaves the views it was in; a re-added question with a new key is a new item.
- **The candidate always sees their own submitted form** (ruling 79), whatever the views. So *Never to candidates* binds what an outcome may open: a dossier field loaded by CSV, or, on a dossier made by *Create dossiers* before the form, a question the candidate never answered.
- **Which view an evaluator reads**: on the `/me` dossier page, the union of the views of every gate in its window that admits them, and of the **current** evaluator view: the outcomes released to evaluators, applied in Process order with *Continue / Add / Reset* (as the candidate's), counted only for a past evaluator of a gate before the latest such outcome. A *Reset* drops what earlier outcomes showed; it is never unioned back. A photo is served when its question is in the result.
- **Which view a candidate reads**: their form, plus the current candidate view: the latest outcome released to candidates, applied in order with *Continue / Add / Reset*. A withdrawn or redrafted application reads as AD4D says.
- **Hand-made dossiers** (no application): an evaluator reads the dossier fields and earlier results the view names; there is no `/me` page for the candidate (AD5's ruling stands).
- **Concurrency**: the page saves with the exercise's revision, as Process does; a stale save is refused.

## Judgment calls — decided

- Ceilings are on form questions and dossier fields only; a gate's results and an outcome's reason have none, since their views are their only way out (ruling 71 names fields).
- An outcome's evaluator view reopens read-only access; it never reopens Review Robin.
- The migration seeds gate views only from `shown`, never outcome views: no one is shown anything new on upgrade.
- A past evaluator's reopened dossier shows what the outcome's *Past evaluators* column decides, not what their own gate showed them (author, 2026-12-11, at the browser check).

## Blast radius (measured)

Taken 2026-12-10 at `59738a887`.

- Python modules reading or writing `shown`: 10 (`grep -rln "\.shown\b\|\"shown\"\|shown=" applydesk/*.py`).
- Templates naming *Shown to evaluators* / *Not shown*: 8 (`grep -rl "Shown to evaluators\|Not shown" applydesk/templates`): `_dossiers.html`, `_form_cards.html`, `_form.html`, `dossier.html` (operator), `_process.html`, `_process_cards.html`, `me/dossier.html`, `me/application.html`.
- Readers of releases: 11 lines (`grep -rn "released_results\|OutcomeRelease" applydesk/*.py | grep -v models.py`).
- Tests mentioning `shown`: 39 files (`grep -rl "shown" applydesk/tests/*.py`).
- Specs and docs: `applydesk/spec/applications.md`, `applydesk/spec/permissions.md`, `applydesk/spec/architecture.md`, `applydesk/docs/data_and_visibility_model.md`.
- Setup nav: one entry added in `applydesk/web.py` (the Setup row, after *Process*).

## Status

- **Rung 2** (scaffold, #4461): as planned. The cumulative read's base is `7600c8fb8`.
- **Rung 3** (store): the seed is read, not written (2026-12-10). Until an exercise's views are first saved (a `visibility` row), each gate's view is read as the items *Shown to evaluators* and each outcome's as empty, as the samples read their form until Form saves it; the migration creates the tables and ceilings and writes no rows. Same effect on upgrade, no data migration. Rung 7 writes those read-through views for every unsaved exercise before it drops `shown`.
- **Rung 4** (page wired): the Visibility page saves its whole grid with the revision it opened at (`POST …/visibility`, `visibility.save`), audited as `exercise.visibility_saved`. A ceiling on a sample's question its Form never saved is refused ("Save the Form once…"): the ceiling lives on the stored question.
- **Rung 5** (evaluators read their gate's view): the `/me` dossier page and its photo route read `visibility`: before the exercise's views are first saved, the questions the *answered version* marks *Shown to evaluators* (as before: a version's own questions included); once saved, the union of the evaluator's admitting gates' views (an operator previewing it: every gate's). Earlier gates' results and entries and outcomes' reasons a view names show under *From earlier stages*. The operator dossier page's "each item's views" moved to rung 7, where its *Shown / Not shown* split retires with `shown`.
- **Rung 6** (outcomes open; the last build rung): a candidate's application page shows, under *From the evaluation*, what the current candidate view names of gate results, entries and outcome reasons (`visibility_grid.candidate_view`). A past evaluator (their gate's results in, `evaluators.past_gates_for`) reopens their dossier read-only when an outcome released to evaluators comes after their gate and the current evaluator view names something (`visibility_grid.opened_again`); views still unsaved open nothing. Releases are read from the outcome's released line (`released_to`): one naming no audience is to both. Dossier fields reach a candidate only where an application's dossier holds them, i.e. once AD4F writes them.
- **The cumulative read** (rung 6, base `7600c8fb8`): no leak or access hole; acted on in rung 6's PR: once views are saved the operator dossier page splits answers by the gates' views, not `shown`; dossier fields are no longer seeded into gate views (no evaluator page drew them, nor can until AD4F); stored items are read against the live grid (an item removed, or moved to at or after its view, leaves it); an outcome opens to a candidate only where it is decided for them, as their released results; access moved from the route into `evaluators.access` and `visibility_grid.reader_keys`; outcome modes checked against the grid's views; the save audited with counts; a reopened read audited as such; model server defaults matched. Left: the Form card's switch still reads as governing after a save (rung 7 retires it); a past evaluator's reopened dossier is not listed on *Dossiers to review* (reached by its link); the photo route's positive case after a save awaits a sample with a gate and a photo question.
- **Rung 7** (the switch retired; one PR, 7a and 7b together): the seed is stored, not read from `shown`. The migration (`ad2v2shownretired`) copies each never-saved exercise's *Shown to evaluators* questions, retired ones too (a question only an answered version asks), into `view_item` rows under the view `*` (`visibility.SEED`), every gate's view until the first save, then drops `form_card.shown` and `dossier_field.shown`. A sample's seed is stored by `seed()` from `sample_data.sample_seen`; localhost's scenarios store theirs (`local_seed._seed_views`). A new exercise starts with an empty seed: nothing reaches evaluators until the Visibility page shows it. Form and Create dossiers cards link to *Visibility* and name their ceiling; Extract's `form.csv` drops `shown_to_evaluators`. The operator dossier page, the applicant's own page and a Create dossiers dossier split their items by what any gate's view names (`visibility_grid.evaluators_split`). "Each item's views" on the operator dossier page is dropped: the Visibility page reads them; the page's answers carry no keys to hang them on. Before a save a Create dossiers dossier's fields read *Not shown*, as no evaluator page draws them (rung 6's read).
- **Rung 7's read** (it reopened `applydesk/` after the cumulative read): no leak or access hole; the migration verified on SQLite and Postgres 16. Acted on: the seed drops a question any published version kept from evaluators (it had followed the live card alone, so an answer an applicant was told stays hidden could show); seeding audited (`exercise.visibility_seeded`); the migration's copy tested; the samples' seed pinned to their labels, text blocks dropped from it. Left: once views are saved a gate's view may name a dossier field, which the operator's Create dossiers dossier lists under *Shown to evaluators* though no evaluator page draws it until AD4F; the downgrade restores `shown` from the seed alone.
- **The browser check** (author, 2026-12-11): every row passed. Asked for and fixed in one PR: a Form question's row on Visibility is its title alone, and the groups after Form read *Gate: …* / *Outcome: …*; *Saved.* sits under the button and a later change clears it; *Required* and the Visibility line share a centered row on Form and Create dossiers cards; a styled *Not found* page for Apply Desk's 404s; `seed --visibility` keeps the RA form, so a ceiling saves on a sample's question.
- Decisions confirmed at build: *Continue* keeps the previous outcome's view and names nothing of its own (the page greys its cells at rung 4); the first outcome's *Continue* shows nothing.

## PR ladder

1. **Plan** (this file; prose only).
2. **Scaffold** the Visibility page: the Setup nav entry and the page with the grid drawn from the exercise's items and views, every control inert. Touches no store.
3. **Store**: the migration (a `view_item` table, an outcome's *Continue / Add / Reset* per audience, a ceiling on form cards and dossier fields), seeded from `shown`; `applydesk/visibility.py` resolving a viewer's items. Readers unchanged. *(Seed read, not written: Status.)*
4. **The page wired**: saving cells, ceilings and modes, the *Seen by no one* flag, audited.
5. **Evaluators read their gate's view**: the `/me` dossier page and its photo route through `visibility`; the operator dossier page shows each item's views.
6. **Outcomes open to candidates and past evaluators**: `/me` application page shows the candidate view's items; an outcome's evaluator view reopens AD5's access (`evaluators`). **Last build rung**: the cumulative `diff-reviewer` read.
7. **The old switch retired**: Form and dossier field cards show the ceiling; `shown` dropped by migration. *(The seed stored as rows: Status.)*
8. **Close** after the author's browser check.

## Definition of done

- The Visibility page sets every view, ceiling and outcome mode, and flags an item no view shows.
- An evaluator's `/me` dossier and photo route show exactly their gates' and released outcomes' views; a candidate's `/me` application page shows their form and the current candidate view.
- No reader of `FormCard.shown` or `DossierField.shown` remains, and both columns are dropped.
- `applydesk/spec/applications.md` and `applydesk/spec/permissions.md` state the views, and *Ruled, not built* is gone.
- `## Doc impact` section present and current
- `python3 tools/close_check.py AD2V` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `guide/todo_master.md` entries deleted; plan moved to `guide/archive/` + index row

## Open questions

- Per-panel views within a gate: not now (author, 2026-12-10); revisit if a pilot's external panel must see less than its internal one.
- Answered (author, 2026-12-10): one view per gate; a Visibility page; candidates may be shown gate results, dossier fields and outcome reasons; today's switch seeds the gate views and retires.

## Out of scope

- Emails announcing a release (AD7).
- Review Robin's own visibility: what a reviewer sees in Review Robin is the session's, set by what is sent (AD6).
- Deleting photos at archive (ruling 85; AD3).

## Doc impact

- `applydesk/spec/applications.md` — the Visibility page; the Form card's and the dossier field's ceiling in place of *Shown to evaluators*; the evaluator and candidate `/me` pages reading views; *Ruled, not built* removed.
- `applydesk/spec/permissions.md` — an evaluator sees their gates' and released outcomes' views; a past evaluator's reopened access.
- `applydesk/spec/architecture.md` — `visibility.py` and the `view_item` table.
- `applydesk/docs/data_and_visibility_model.md` — the views as built.
- `applydesk/guide/ad2_series.md` — the AD2V row's plan pointer, then its archive pointer (at close).
- `applydesk/README.md` — a row for this plan while open.
- `applydesk/guide/todo_master.md` — ruling 79 marked built (at close).
