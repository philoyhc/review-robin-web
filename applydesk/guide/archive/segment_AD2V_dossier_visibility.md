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

**Closed 2026-12-11** after the author's browser check. Built in #4460–#4468: plan, scaffold, store, the page wired, evaluators' views, outcomes, the switch retired, the check's data and its fixes.

Intended versus done:

- **The seed** (rungs 3 and 7): planned as a migration writing each gate's view from `shown`. Rung 3 read the views through `shown` until the first save instead; rung 7 stored that seed as `view_item` rows under the view `*` (`visibility.SEED`), every gate's view until the first save, then dropped `form_card.shown` and `dossier_field.shown` (`ad2v2shownretired`). It copies questions *Shown to evaluators*, retired ones too, less any a published version kept from evaluators; dossier fields are not seeded, as no evaluator page draws them until AD4F. Samples store theirs through `seed()` (`sample_data.sample_seen`), localhost's scenarios through `local_seed._seed_views`; a new exercise starts empty.
- **Readers** (rungs 5–6): an evaluator reads their admitting gates' views, items read against the live grid; earlier gates' results and entries and outcomes' reasons show under *From earlier stages*. A candidate reads, under *From the evaluation*, what the current candidate view names of outcomes released to candidates and decided for them. A past evaluator (results in) is readmitted read-only once views are saved and an outcome released to reviewers after their gate names something. Outcome views resolve in Process order, each outcome's own items admitted at its own place (Codex on #4465).
- **Dropped**: the operator dossier page's "each item's views" (the Visibility page shows them; the page's answers carry no keys). It and the applicant's page split *Shown / Not shown* by what any gate's view names (`visibility_grid.evaluators_split`).
- **Added**: Extract's `form.csv` loses `shown_to_evaluators`; seeding audited (`exercise.visibility_seeded`); `seed --samples --visibility` saves the RA sample's views and keeps its form for the browser check; a styled *Not found* page for Apply Desk's 404s a browser asks for (the check).
- **Reads**: two `diff-reviewer` reads. The cumulative read at rung 6 (base `7600c8fb8`) found no leak and nine fixes, acted on in #4465. Rung 7's own read (it reopened `applydesk/`) verified the migration on SQLite and Postgres 16 and found the seed following the live card alone, so an answer an applicant was told stays hidden could show; fixed in #4466.
- **Not built**: the Semantics' line on hand-made dossiers. AD5's ruling (author, 2026-12-09) stands: such a dossier has no `/me` page, operators only, so no view reaches it (spec-writer's flag at the close).
- **Left**: `operator/_form.html`'s comment still says the Outline shows each card's visibility as a chip; it draws none (fix with the next change to that file). A past evaluator's reopened dossier is not listed on *Dossiers to review* (reached by its link); a gate's view may name a dossier field, listed under *Shown to evaluators* on a Create dossiers dossier though no evaluator page draws it until AD4F; the downgrade restores `shown` from the seed alone.
- Decisions confirmed at build: *Continue* keeps the previous outcome's view and names nothing of its own; the first outcome's *Continue* shows nothing.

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
- `applydesk/README.md` — a row for this plan while open, removed at close.
- `applydesk/guide/todo_master.md` — ruling 79 marked built (at close).
