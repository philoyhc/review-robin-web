# Apply Desk architecture

> **Built:** everything below. The pages read the database. Still sample data: the seeded answers of a sample's applications, every exercise's per-pair answers in Extract, the *Institution-wide* pool in Form's Preview, and a sample gate's simulated Review Robin.

How `applydesk/` is laid out, what it may import, and how its tests run.
Its contract with the host is `applydesk/spec/applications.md`.

## Package layout

| Path | Holds |
|---|---|
| `applydesk/main.py` | The factory, `create_app` |
| `applydesk/routes_health.py` | `/health` |
| `applydesk/routes_account.py` | The account menu's three pages, `/about`, `/guide` and `/operator/settings`: a router with `Depends(signed_in)`; Settings answers 404 to a non-operator |
| `applydesk/routes_home.py`, `routes_operator.py`, `routes_me.py` | The entry points (landing by role), the operator's pages and the participant's, which include the applicant's posts and the *Select people* typeahead |
| `applydesk/routes_admin.py`, `allowlist.py` | The pages of Admins and the platform super-admin, `/admin/…`, behind `gate.require_admin`: Admin → Accounts Management, the operator list. `routes_admin.py` is the thin route, also for the Exercises Diagnostics and System Status scaffolds, whose tabs share `admin/_tabs.html`; `allowlist.py` is the page's adapter: `accounts` (Workspace users: a category per person from `CATEGORIES`, the counts, the `ROLES` filter and the search), the Overview's counts, `Me` / `me()` (the signed-in super-admin's read-only *(self)* row), the people search (people on record, then the directory) and `suggest` / `suggestions` (the typeahead's offers, listed people left out before the limit, labels unique), and *Admit* (a directory pick is found again by address and matched on its object ID, nothing taken from the form), `bulk` (*Admit*, *Revoke*, *Promote* or *Demote* every ticked row, a refusal skipping that person) through `operators.py`, the actions named in `BULK_ACTIONS`; `actor_for` builds the acting `Actor` |
| `applydesk/team.py` | An exercise's *Owners and operators* card on Home, the adapter between `routes_operator.py` and `operators.py`: the card (current operators, Owners first, whether the viewer may change them, the viewer's own row, whether the exercise has a row), the add search (the operator list only, current operators left out) and add, remove, transfer, make Owner, demote, step down and leave |
| `applydesk/lookups.py` | Path lookups the routes share: an ID's shape checked, then a 404 or the record |
| `applydesk/gate.py` | Who reaches the pages. `require_exercise_operator` on the operator router: 404 unless the viewer is the super-admin or on the allowlist and, on a path with an `exercise_id`, holds a current grant on that exercise (the super-admin's reach is their grants too). `require_admin` on the admin router: the super-admin or an Admin. `landing` on `/` and `/operator`: any operator, else anyone signed in (`signed_in`). `signed_in` on the `/me` router: 404 unless there is an identity, each page then answering only whom it concerns. `web.render` offers the switcher's *User Lobby* to anyone signed in. The dossier page has no gate of its own: `routes_me._admitted` asks `gate.operates`, then `evaluators.access`. `viewer` resolves the viewer once per request, binding them (`people.resolve`), and keeps the answer on `request.state`; `is_operator` and `operates` read it; `forget_viewer` drops it after the viewer's grants change |
| `applydesk/db.py` | Apply Desk's own database, `applydesk` ("The database"); `is_busy` and `lost_a_race` tell a concurrent change (SQLite busy, or a unique clash) from a bug |
| `applydesk/models.py` | Its tables, on Apply Desk's own `Base`: `person`, `exercise`, `exercise_tag`, `exercise_operator`, `audit_event`, and the Process, Candidates (Create dossiers' entries), Dossier, Panels, Form and `form_version` tables ("The database") |
| `applydesk/exercises.py` | An exercise's stored settings and the rules over them ("Exercises"): `overlay` and `stored` read them over the sample, `save_details` is Details' *Lock*, `save_panel`, `retag`, `archive`, `restore`, `delete` and `copy_settings` are the Lobby's, `make` is *New exercise* and *Duplicate settings only* (the row and its Owner in one transaction, `MAKE_REFUSALS`, the `MOST_MADE` cap), `from_row`, `ordinary` and `ordinaries` read an ordinary exercise (every live row that is not a sample) as a blank Draft, `record_sample` is the seed's. Flushes, never commits; refuses with `Refused` and its `key` |
| `applydesk/clock.py` | The one clock (`today`, `midday`; `moment`, now as a stored moment, which a release is dated and opens by) and the date wording (`short`, `span`, `day_and_time`, `stamp`): no page reads the wall clock or words a date itself |
| `applydesk/lobby.py` | The Operator Lobby's and the Archive's query string: `Query` (`sort`, `dir`, `tag`, `any`, `q`) and `apply` / `matches`, which sort and filter the rows |
| `applydesk/alembic.ini`, `applydesk/alembic/` | Its migration history ("The database") |
| `applydesk/people.py` | People and their binding: `resolve` at sign-in, `from_directory` for a directory find, `pending` for an address the directory did not find ("Binding") |
| `applydesk/directory.py` | The people search every place that adds people uses: people on record first, then the directory through `cordware/graph.py`; a failed directory search is reported, never read as nobody there. `for_request` is the request's directory; a local run's fake one finds Cordware's fake accounts first, then `local_directory.PEOPLE` |
| `applydesk/directory_check.py` | Addresses an upload takes in, looked up in the directory (segment AD2Y): `look_up` asks each distinct address once through `cordware.graph.look_up_all` and counts the answers (`Counts`: by mail, by UPN, not found, ambiguous, not checked, and `held` for *Recheck* only; `unchecked_reason`; `stop` when Graph refused an expired sign-in), touching no database; `bind` binds each resolved address's person (`people.from_directory`) in the caller's transaction. Not found stays the caller's to keep pending. `pending_addresses` names a list's people no account binds yet; `recheck` binds those a lookup found, counts one found on an account another person holds as held, and audits `exercise.directory_rechecked` |
| `applydesk/operators.py` | The rules of who may operate and who operates each exercise: the allowlist (`admit`, `revoke`), the Admin tier (`promote`, `demote`; `is_admin`; `is_protected` marks a super-admin's row, which no Revoke, Promote or Demote acts on; `keeps_the_list` says who admits and revokes, `makes_admins` who promotes and demotes) and an exercise's Owners and operators (`create_exercise`, `add_operator`, `remove_operator`, `transfer`, `adopt`, `can_operate`, `is_owner`, `owners_of`; `owner_labels` names each exercise's Owners, comma-separated, for the Owners columns). `Actor` is the person, whether they are the super-admin, and `platform`, the seed acting as no one with every exercise, never built from a sign-in. Refusing with `Refused` and its `key` ("Operators"); `_allowed` re-reads the allowlist row, under `FOR SHARE` where a change rests on it |
| `applydesk/audit.py` | `write_event` in Review Robin's envelope, copied, and `EVENT_SCHEMAS` ("Audit") |
| `applydesk/local_directory.py` | The directory a local run searches (segment AD2X): `PEOPLE`, the RA exercise's panels' 48 people as (name, email) pairs, written out as data, never derived from `sample_data` |
| `applydesk/local_seed.py` | Localhost's scenario exercises (segment AD2X): `seed_local()` builds each of `SCENARIOS` by posting what the pages post to Apply Desk's own routes, in process, signed in as Cordware's fake identity, so each runs the pages' checks and leaves their audit trail. A scenario is found by name among the exercises its owner made and skipped; a half-built one is refused (`Refused`), pointing at `--reset`. Refused unless `APP_ENV=local` with fake auth on |
| `applydesk/seed.py` | `python -m applydesk.seed`: by default `local_seed.seed_local()`; `--samples` (and `seed()`, which the tests use) the sample exercises' rows, their settings, their applications, their stored timelines and cells (`cells.store_sample_timeline`, then `cells.record_samples`) and their Owner; refused unless `APP_ENV=local`. `--reset` first runs Apply Desk's own Alembic chain down to base and up to head, and only on SQLite or a localhost URL; `--blank N` (at most 50) adds N drafts named *Blank exercise n*, Owned by the seed's person, through `exercises.make` |
| `applydesk/ids.py` | Public IDs: generation and the shape check; `row_id` and `RowId` for a database row ID in a form or path |
| `applydesk/web.py` | Templates, mount-aware URLs (`url()`, `is_here()`, `host_url()`), `app_version()` (`APPLYDESK_VERSION`, else `APP_VERSION`, else `dev`), `back_link(return_to, fallback)` (the *← Back to …* target and label, shared by Admin and the account pages), the page chrome and `MAX_BODY`, the largest post an operator page takes (256 KiB) |
| `applydesk/applications.py` | An exercise's applications in the database: `of` (an exercise's, in the order they came in) and `with_ids` read them as `sample_data.Application`, built by `from_row`, in a session of their own; `day` words a stored time as the pages show it, in the exercise's timezone; `record_samples` is the seed's (each application naming the form's current version), and `sample_day` turns a sample's day into noon UTC. An application's `answers` are its saved ones by question key (None for one holding none: a sample's, derived by `sample_data.answers`), and `answered_form` reads the form its `form_version_id` names, as published (None for one naming none). Flushes, never commits |
| `applydesk/sample_data.py` | The sample exercises, the samples' applications as written (`sample_applications`, which the seed records, each carrying its dossier ID, which `dossiers.record_samples` stores), form cards and panels (`Panel`: key, name, members; ruling 19). It holds no assignment model: who evaluates which dossier is `pair`. `applications_of`, `application` and `by_dossier` read the stored applications. The signed-in person's are `participant`'s, never `sample_data`'s. `setup_missing` is what a draft still lacks before publishing (its dates, a form with questions: no code or description; a blank code shows as the exercise's ID). `SAMPLE_IDS` and `is_sample` tell a sample from an ordinary exercise; `sample` reads one with no database read; `exercise` and `exercises()` return a sample, else an ordinary exercise's row (`exercises()`: ordinary ones newest first, then the samples) |
| `applydesk/stages.py` | Stages, gates, outcomes and their rules; each row's cells; evaluators, assignments and pairs. `plan_of` reads the stored timeline (`process_store.stored_stages`) once Process has saved the exercise, else the sample (a new exercise's one stage); `gate_keyed` and `gate_numbered` find a gate by its key or its old number; `form_window` is the form's open and close, the dates of the stage holding it; `problems` is the timeline's shape (a stage holds one item or gates running together; at most one Form and one Create dossiers stage, the latter first; the first stage holds no gate or outcome), and `opens_text` and `closes_text` word it (*Not set* when none), which Home's timeline, the `$closes` email field, the applicant's page and Admin's table read in place of any sample-only date; `rule_problems` is what a rule reads amiss |
| `applydesk/pairs.py` | A gate's pairs, kept (segment AD2P; "Pairs"): `reconcile` (the proposer), `edit` (the gate page's saves, raising `Refused` with a `key`), `stored`, `revision` and `departed` (the readers) |
| `applydesk/process_store.py` | An exercise's timeline in the database ("Process"): `load` and `stored_stages` build the dataclasses the pages read, `save` keeps a page's snapshot whole (the revision guard, keys, the references check, the audit), `move_form` is Home's *Open form*, *Close form* and *Reopen form*; a save leaving the Form's stage *Published* calls `form_store.freeze`. Flushes, never commits; refuses with `Refused` and its `key` |
| `applydesk/cells.py` | The Dossiers grid's cells in the database ("Cells"): `store_sample_timeline` and `record_samples` are the seed's, `rows_of` the reader (`stages.plan_of` calls it), `save` the writer (a Lock's changed cells, texts and releases, guarded by `revision`), `Change`, `TextChange` and `Release` what a Lock sends, `texts_of` the texts' reader, `Refused` what it cannot keep. Flushes, never commits |
| `applydesk/rules.py` | The rule engine, the only rule evaluator: `propose` answers what each rule would change in a table of dossiers (Dossiers' *Apply rules…*), over `Dossier`, `Column` and `Cell` rows built by `columns_of` and `rows_of`. Pure: reads no database |
| `applydesk/candidates.py` | An exercise's entries, shown as *Create dossiers* (`Candidate` in code; "Candidates"): `listing`, `add`, `add_many` and `remove`; `set_per_person`, the Form's *Max dossiers per person*; `read_csv`, the CSV reader the invitees' import shares, and `csv_addresses`, a CSV's *Email* values for the route to look up before an upload; `person_ids`, the people *Recheck* looks at. Create dossiers' own CSV is `dossier_upload`'s. Flushes, never commits |
| `applydesk/dossier_fields.py` | A Create dossiers dossier's own fields (segment AD4G): `listing` and `of` (the live fields, in a caller's session or a session of their own), `save` and `save_for` (Process's *Save* calls it), `fixed` (the stage is published), `check` (a value under its field's rules, by `submissions.problem`), `fits` and `prefill_problems` (a Form question's link to a field), and the readers `by_dossier`, `rule_view` and `rule_values`. Refuses with `Refused` and its `key`. Flushes, never commits |
| `applydesk/visibility.py` | Who sees what of a dossier (segment AD2V, ruling 79): `Views` (what `of` reads: `saved`, each view's item keys, each outcome view's mode, each item's ceiling), `of`, `gate_view`, `current` (an audience's view after the released outcomes, each *Continue*, *Add* or *Reset* resolved in Process order), `seed` and `seed_sample` (store the seed, once), `revision` and `save` (the Visibility page's whole grid; refuses with `Refused` and its `key`). Flushes, never commits |
| `applydesk/visibility_grid.py` | The Visibility page's grid (`grid`, `applies`, `shows`, `unseen`, `past_ceiling`, `offers`, `ceilinged`) and what the readers draw from it: `reader_keys` (an evaluator's `/me` dossier page), `candidate_view` (an applicant's page), `opened_again` (a past evaluator's), `released_to`, `viewed_results` (earlier gates' and outcomes' values a view names), `evaluators_split` (the answers any gate's view names and those none does), `dossier_answers` (a Create dossiers dossier's fields and answers), `ceiling_labels` (the Form and Create dossiers cards' ceilings) |
| `applydesk/dossier_upload.py` | A Create dossiers CSV (segment AD4G): `preview` (what *Upsert* and *Replace* would each do, or the file's bad rows; writes nothing) and `apply` (the upload as one mode, refused whole with `BadRows` when any row is bad). Flushes; the route commits |
| `applydesk/dossiers.py` | An exercise's dossiers ("Dossiers"): `record_samples` (the seed's), `feeds_gates`, `sync_candidates` (mints), `retire_for`, and the readers Process and Dossiers draw rows from (`candidate_rows`, `hand_rows`, `verified_emails`). Flushes, never commits |
| `applydesk/invitees.py` | A Form's invite list ("Invitees"): `listing`, `full`, `add`, `remove` and `import_csv`, sharing `candidates.read_csv`; `person_ids`, the people *Recheck* looks at; `tab_shown`, whether the Setup row shows the Invitees tab. Flushes, never commits |
| `applydesk/eligibility.py` | Who may apply (segment AD4A; ruling 84): `may_apply` answers why a person may apply to an exercise (`open`, `invited`, `dossier`) or None, by the Form's *Who may apply* as stored, Create dossiers' entries when it is on the timeline. Reads only |
| `applydesk/participant.py` | The signed-in person on `/me` (segment AD4A): `signed_in` binds the identity to a person (`people.resolve`); `my_applications`, `open_to`, `archived_ids`, `on_me` (with `ON_ME`) and `lobby` give the exercises that admit them (with why) and the applications they hold; `may_see` and `owns` gate the exercise and application pages. Never shows an archived exercise |
| `applydesk/me_lobby.py` | The User Lobby's rows: who has one, the current stage and the pills; `rows`, `current_stage`, `pills`. And what an application goes by on its applicant's own pages: `names`, `since`. The templates draw them and decide nothing |
| `applydesk/timeline_checks.py` | The timeline checked as saved, whole: the errors and warnings Process's Outline shows, the rules that need the timeline whole or what publishing waits on, where `stages.problems` holds the shape a save refuses (`NO_FIRST_ITEM`, `POPULATE_NOT_FIRST`, `NO_ENTRIES`, `NO_INVITEES`, `NO_LAST_OUTCOME`) |
| `applydesk/workflow.py` | Each item's state, the status row, the emails owed, the counts and the steps. Its email readers read `email_store`, else the sample's: `sends` (the stored ticks), `template_text` (subject, body and version from one read) and `emails` |
| `applydesk/locks.py` | A stage's status and what a published stage fixes (ruling 35); `status_tally`, the exercises counted by status |
| `applydesk/timeline.py` | The timeline Home and the applicant's page share: nothing operator-only |
| `applydesk/closing.py` | What Home's *Close exercise* card shows (segment AD3, R8): what is outstanding and which gates are out, or when it was closed and by whom |
| `applydesk/changes.py` | The changes a published exercise's applicants are told about (segment AD3, R5): `note` and `note_reopened` record one inside the save that makes it, `untold` is Home's list and `concerning` one applicant's. Flushes, never commits |
| `applydesk/exercise_lock.py` | The one way to lock an exercise: `take` (by public ID, None when gone) and `hold` (one already loaded, `shared` for an application started, saved or submitted), each reading the row afresh. `applydesk/tests/test_lock_wiring.py` fails on any other |
| `applydesk/standing.py` | Whether an exercise takes changes (segment AD3, R8): `read_only`, asked under the lock by every store an operator writes through, and `MOVES`, the states *Close*, *Reopen*, *Archive* and *Restore* start from |
| `applydesk/home_ops.py` | The operator's part of Home's timeline |
| `applydesk/extract.py` | Extract data's files: names, columns and rows |
| `applydesk/downloads.py` | The record of a downloaded file (segment AD3): `record` audits it in a session of its own, `rows_in` counts its rows |
| `applydesk/handoff.py` | The bundle a gate is sent to Review Robin with: the reviewers, reviewees, relationships and settings CSVs |
| `applydesk/review_robin.py` | The simulated Review Robin, for the sample exercises' gates alone: `transfer` (a set-up, send or re-send) and `pull`, answered on the server from seeded reports ("Review Robin") |
| `applydesk/rr_store.py` | A gate's Review Robin life in the database ("Review Robin"): `step` (prepare), `receive` (record), `pull` and `conclude` (the card's saved steps), `envelope` (what the browser sends), `discards`, `seed_samples`, and the readers `kept`, `card` and `creating`. Flushes, never commits |
| `applydesk/results.py` | What applicants read of their released results, corrected and withdrawn ones included (`mine`), and what each said before, for operators (`before`) |
| `applydesk/results_in.py` | A made exercise's gate results brought in at *Pull final results*: `derive` (one result for one dossier) and `fill` (replaces the gate's `gate_result_value` rows from `results.csv`'s answers). Flushes, never commits |
| `applydesk/evaluators.py` | Which dossiers an evaluator may open and at which gates ("Evaluators' dossiers"): `access`, `reviewing`, `reopened` and `listed` (the gates in their window and those a released outcome reopens, in one pass), `gates_for`, `past_gates_for`, `counts` (the User Lobby's, with whether any is reviewed now), `addresses`, and `record_view` (the `dossier.viewed` audit, in a session of its own) |
| `applydesk/photos.py` | A photo question's answer ("Photo answers"): `process` (decode, orient, check the frame, crop and turn, sRGB, JPEG with no metadata), `keep`, `remove`, and the readers `held`, `held_by` and `read`. Flushes, never commits |
| `applydesk/process_save.py` | Process's *Save*, before the store: the page's snapshot shape-checked and built back into stages (`build`), minting the keys of what the page added; `build(checking=True)` serves the rules check |
| `applydesk/form_store.py` | An exercise's form in the database: `parse`, `load`, `stored`, `revision`, `save` (under `panels_store.lock`, guarded by `exercise.form_revision`; "Form"); `freeze` (the form kept as a `form_version` when its stage is published), `current_version` (the latest) and `as_form` (a version in the pages' shape) |
| `applydesk/picking.py` | Which of a person's Create dossiers dossiers an application is for (segment AD4F): `offered` (theirs, each free or not) and `first_answers` (a draft's *Pre-fill, editable* answers, from the dossier's fields), and for a page `free_of`; at submit `entry_of` and `write_back` (the answers over the entry's fields); `held`, what an application's page reads of its dossier. Never commits |
| `applydesk/versions.py` | An application's submitted versions: `keep` writes the numbered copy at each submit, `entered` works out what a gate's send notes; `newer` the dossiers submitted again since, by gate; `earlier` what the operator's dossier page shows under the current answers |
| `applydesk/submissions.py` | An applicant's application ("Applications"): `start`, `save` and `submit` (each checks `eligibility.may_apply` and `is_open`, refusing with `Refused` and its `key`), `withdraw`, `return_to_draft` and `return_many` (the operator's), `held` (the count against *Max dossiers per person*), `problems` (submit's checks over a version's cards), `from_post`, and the readers the routes and pages use: `draft_of`, `start_refusal`, `workable`, `people_pools`, `pool_members`, `pool_search` and `known_in` (whom a *Select people* answer may name, the directory asked only by the caller). Flushes, never commits |
| `applydesk/email_store.py` | An exercise's emails in the database (segment AD2L): `sends`, `stored_sends` and `save_sends` (Process's ticks, in its transaction); `templates`, `stored_templates` and `save_template` (one card, under `panels_store.lock`, the owed check made under the lock, guarded by the template's `version`; "Emails") |
| `applydesk/messages.py` | The emails an exercise sends (segment AD7B, "Emails"): `queue` and `receipt` queue one, `cancel`, `stop` and `try_again` move them, `listing` is the Messages page's rows and `troubled` Home's count. Flushes, never commits |
| `applydesk/notices.py` | The emails an exercise's own events cause (segment AD7B, "Emails"): `opened`, `decided`, `changed` and `withdrawn` in a Lock's transaction; `due`, what the clock finds, committing each exercise's; `tell` and `dismiss`, Home's *Email everyone concerned* and *Nothing to send*, and `changes_for`, what one person's says; `told`, whom a release would email; `showing` and `open_to_evaluators`, asked again as one is written |
| `applydesk/entries.py` | What an operator adds to the timeline (segment AD7B): `post` and `take_down`, which flush and never commit; `on_timeline`, what `timeline.of` draws; `card`, Messages' form and list; `values`, asked again as its email is written |
| `applydesk/gate_mail.py` | A gate's emails to its evaluators (segment AD7B, "Emails"): `draft`, what a press would send; `send`, which queues it; `lines`, the card's *Invited* and *Reminded*; `values`, asked again as one is written. Flushes, never commits |
| `applydesk/mail_clock.py` | The loop that writes and sends them (segment AD7B, "Emails"): `run_pass` is one pass, `holding` why this server does not send. Commits its own work |
| `applydesk/panels_store.py` | An exercise's panels and the Panels roster in the database (segment AD2E): `load`, `stored`, `revision`, `lock`, `save` (guarded by `exercise.panels_revision`) and `adopt` for the panels Form and Process make; `unbound_addresses`, the members no bound person holds (what a save asks the directory); `bound_among`, which addresses a bound person holds (the table's pills); `person_ids`, the people *Recheck* looks at (`applydesk/spec/applications.md`, "The Panels page") |
| `applydesk/tones.py` | Each state's chip tone, one map for every page |
| `applydesk/paging.py` | A long table's pages, 200 rows each, and its sort read from the query |
| `applydesk/spec_registry.py` | `SPEC_COVERAGE`, the spec that governs each routing module, and `INFRASTRUCTURE_MODULES`, those with none; `tests/unit/test_package_spec_coverage.py` holds it to the routes |
| `applydesk/templates/applydesk/` | Its templates; `base.html` carries the favicon and the bar |
| `applydesk/tests/` | Apply Desk's tests, a package with its own `__init__.py`; `_host.py` builds the Cordware host with the real registry |
| `applydesk/docs/`, `applydesk/guide/`, `applydesk/spec/` | Prose, as RRW's three folders |

## Layering

RRW's three-layer split (`spec/architecture.md` "Three-layer split"),
with SQLAlchemy 2.x models and no Postgres-only types:

- **Routes** (`routes_admin.py`, `routes_operator.py`) parse the request, call
  `allowlist.py` or `team.py`, and turn the outcome into a redirect or a page.
  A refusal's `Refused.key` selects a status line from a fixed map in the
  route (`SAID`, `OPS_SAID`); text never travels in a URL.
- **`allowlist.py` and `team.py`** shape a page's lists and searches and call
  the rules; they hold none.
- **The rules** are `operators.py`, `people.py` and `directory.py`, over
  `models.py` and `audit.py`. They flush and never commit: the caller owns
  the transaction and rolls back on `Refused`.
- **`gate.py`** is the one place that decides who reaches a page, from
  `people` and `operators`.
- A route calls Graph (a directory search or lookup) off the event loop
  (`run_in_threadpool`) and reads the form body on it.

## The database

Apply Desk has its own database, `applydesk`, laid out as Utilities'.

- `db.py`: the URL is `APPLYDESK_DATABASE_URL`, defaulting to
  `sqlite:///./applydesk.db`. The engine is made on first use, so the factory
  and `/health` open none. `get_session` is a request's session and
  `new_session` one for code outside a request; the caller closes it.
- SQLite engines hand transactions to the engine, not the driver (`BEGIN` on
  begin), so savepoints nest as on Postgres. Keep this: without it a
  savepoint opened after a read has no transaction round it, and releasing it
  commits.
- Deployed with no URL set, Apply Desk falls back to its SQLite default; the
  App Setting must exist before it is relied on.
- Migrations: `alembic -c applydesk/alembic.ini`, version table
  `applydesk_alembic_version`. `include_name` limits comparison to Apply
  Desk's own tables, since another application's tables share CI's Postgres.
  The history is `ad2a1foundations` (the four tables), `ad2a2oneowner`,
  `ad2a3onepending`, `ad2w1firstsignin`, `ad2m1admins` (`person.is_admin`),
  `ad2m2manyowners` (drops `uq_exercise_one_owner`), `ad2b1exercisesettings`
  (the `exercise` columns below, `uq_exercise_live_code` and `exercise_tag`)
  `ad2c1process` (the Process and Candidates tables and
  `exercise.process_revision`; new tables only) and `ad2e1_panels.py`
  (revision `ad2e1panels`: `panel`, `roster_entry` and `panel_member`,
  `exercise.panels_revision`, and `person.display_name_key`, backfilled with
  Python's casefold), `ad2d1_form.py` (`ad2d1form`) and `ad2l1_emails.py`
  (revision `ad2l1emails` after `ad2d1form`: `email_send`, `email_template`
  and `exercise.sends_saved`) and `ad2s1_gate_scale.py`
  (revision `ad2s1gatescale` after `ad2l1emails`: `gate_field.scale` and
  `gate_field.scale_labels`) and `ad2j1_applications.py` (revision
  `ad2j1applications`: `application`) and `ad2f1_dossiers.py` (revision
  `ad2f1dossiers`: `dossier`) and `ad2k1_entries.py` (revision
  `ad2k1entries` after `ad2f1dossiers`: `candidate.title` and
  `ix_candidate_person` in place of `uq_candidate_pair`,
  `exercise.dossiers_per_person`, and `ck_dossier_a_source` in place of
  `ck_dossier_one_source`) and `ad2i1_invitees.py` (revision
  `ad2i1invitees` after `ad2k1entries`: `invitee`, and the data move: each
  person on an *Invitation only* exercise's live Create dossiers entries, where
  a stage holds both it and the Form, becomes an invitee from their earliest
  entry, which stays) and `ad4b1_form_versions.py` (revision
  `ad4b1formversions` after `ad2i1invitees`: `form_version` and
  `application.form_version_id`) and `ad4c1_answers.py` (revision
  `ad4c1answers` after `ad4b1formversions`: `application.answers` and
  `application.revision`) and `ad2z1_stage_kind.py` (revision
  `ad2z1stagekind` after `ad4c1answers`: `stage.kind`, below) and
  `ad2z2_gate_shown.py` (revision `ad2z2gateshown` after `ad2z1stagekind`:
  `gate.shown`, each gate taking its stage's) and `ad4g1_dossier_fields.py`
  (revision `ad4g1dossierfields` after `ad2z2gateshown`: `dossier_field` and
  `candidate.fields`) and `ad4g2_form_card_prefill.py` (revision
  `ad4g2formcardprefill` after `ad4g1dossierfields`: `form_card.prefill` and
  `form_card.prefill_mode`) and `ad2h1_cells.py` (revision `ad2h1cells` after
  `ad4g2formcardprefill`: `gate_entry`, `gate_result_value`,
  `outcome_decision`, `outcome_release.withdrawn_at` and
  `exercise.dossiers_revision`; existing exercises hold no cells) and
`ad2p1_pairs.py` (revision `ad2p1pairs` after `ad2h1cells`: `pair`,
`gate_dossier` and `gate.pairs_revision`; existing gates hold no pairs) and
`ad2t1_gate_lifecycle.py` (revision `ad2t1gatelifecycle` after `ad2p1pairs`:
`gate.rr_state`, the six step timestamps and `gate.rr_revision`, `gate_transfer`
and `gate_progress`; existing gates hold no state, transfer or progress) and
`ad4e1_application_photo.py` (revision `ad4e1applicationphoto` after
`ad2t1gatelifecycle`: `application_photo`; existing applications hold none) and
`ad4e2_form_card_kept_as.py` (revision `ad4e2formcardkeptas` after
`ad4e1applicationphoto`: `form_card.kept_as`; existing cards are photos) and
`ad2v1_views.py` (revision `ad2v1views` after `ad4e2formcardkeptas`:
`visibility`, `view_item`, `view_mode`, and `ceiling` on `form_card` and
`dossier_field`) and `ad2v2_shown_retired.py` (revision `ad2v2shownretired`
after `ad2v1views`: the seed, and `shown` dropped from both, "Visibility") and
`ad6d1_session_round.py` (revision `ad6d1sessionround` after
`ad2v2shownretired`: `gate.rr_round` and `gate_transfer.session_round`; every
existing row is round 1) and `ad4f1_application_dossier.py` (revision
`ad4f1applicationdossier` after `ad6d1sessionround`: `application.dossier_id`;
existing applications name none), `ad3a1_application_version.py` (revision
`ad3a1applicationversion` after `ad4f1applicationdossier`:
`application_version` and `gate_transfer.versions`; each submitted or
withdrawn application holding answers takes version 1 from them, and
existing transfers have no note), `ad3b1_exercise_closed.py` (revision
`ad3b1exerciseclosed` after `ad3a1applicationversion`: `exercise.closed_at` and
`closed_by_id`; no existing exercise is closed), `ad3c1_picture_deleted.py`
(revision `ad3c1picturedeleted` after `ad3b1exerciseclosed`:
`application_photo.content` may be NULL, beside a new `deleted_at`),
`ad3d1_exercise_change.py` (revision `ad3d1exercisechange` after
`ad3c1picturedeleted`: `exercise_change` and `exercise.expected_outcome`; the
three samples that showed an estimate keep it, where their settings are
recorded), `ad3e1_change_since.py` (revision `ad3e1changesince` after
`ad3d1exercisechange`: `exercise_change.since`, an earlier entry taking its last
change's time, and `uq_exercise_change_untold` leaving out one moved back) and
`ad7a1_timed_release.py` (revision `ad7a1timedrelease` after `ad3e1changesince`:
`outcome_release.opens_at` and `reason`, one live row a pair; going down keeps
one row a pair and drops a release still to open) and
`ad7a2_result_changes.py` (revision `ad7a2resultchange` after
`ad7a1timedrelease`: `result_change` and `outcome_decision.result_at`, empty on
existing rows, which read as shown since their release) and
`ad7a3_outcome_texts.py` (revision `ad7a3outcometexts` after
`ad7a2resultchange`: `outcome_text`, and `result_change.note` and
`next_steps`, blank on existing rows) and
`ad7a4_release_reaches.py` (revision `ad7a4releasereaches` after
`ad7a3outcometexts`: `outcome.reaches_applicants` and `reaches_evaluators`,
existing rows taking the audiences Process emails, or applicants) and
`ad7b1_message.py` (revision `ad7b1message` after `ad7a4releasereaches`:
`message`, empty: nothing is queued for what came before it) and
`ad7b2_release_notified.py` (revision `ad7b2releasenotified` after
`ad7b1message`: `outcome_release.notified_at`, existing rows taking
`released_at`, so none made before it sends its notices) and
`ad7b3_timeline_entry.py` (revision `ad7b3timelineentry` after
`ad7b2releasenotified`: `timeline_entry`, empty).

| Table (model) | Holds |
|---|---|
| `person` (`Person`) | Tenant ID and object ID, null while pending; email, `email_key` (the casefolded address), UPN and display name as snapshots, `display_name_key` (the name casefolded, kept in step by the model; three times the name's width, as casefolding can lengthen a name, and searched by the directory and the allowlist in place of `lower(display_name)`, which folds ASCII only on SQLite); `bound_at`; `first_signed_in_at` (the first sign-in, set once; a directory pick is bound without one); `created_at`. The allowlist is on it: `may_operate`, `admitted_by_id`, `admitted_at`, `revoked_at`, `is_admin` (an Admin, always also listed) |
| `exercise` (`Exercise`) | `public_id`, unique, and `created_at`; `name`, `code` and `code_key` (the code casefolded), `description`, `eligibility` (`open`, `invitation` or NULL), `blind`, `help_contact` and `timezone` (NULL takes the operator settings' default), `expected_outcome` (*Results expected*, as typed; NULL when unset), `created_by_id` (the person who made it), `closed_at` and `closed_by_id` (an Owner's *Close exercise*, cleared by *Reopen*; segment AD3), `archived_at`, `deleted_at`, `revision` ("Exercises") and `process_revision` ("Process") and `panels_revision` (0 until Panels is first saved) and `dossiers_revision` ("Cells"; 0 until Dossiers is first saved) and `sends_saved` ("Emails"; false until Process first records its ticks), and `dossiers_per_person` (the Form's *Max dossiers per person*, 1 to 20, 1 by default), and the form's `form_title`, `form_description` and `form_revision` ("Form") |
| `application` (`Application`) | One application: `public_id` (unique), `exercise_id`, `person_id` (the applicant; a pending person until they sign in), `name` (as the applicant gave it; a pending person has none), `title`, `state` (`draft`, `submitted` or `withdrawn`), `started_at`, `submitted_at` (kept when withdrawn), `withdrawn_at`, `withdraw_reason`, `form_revision` (the exercise's when it was submitted; NULL for a draft), `form_version_id` (the `form_version` it answers; NULL for one from before versions), `answers` (JSON: question key to text, or a list for a *Choose any* or *Select people* answer; NULL for a seeded one, whose answers are derived) and `revision` (0 at start, raised by every save: the guard against a save from an older page) and `dossier_id` (the Create dossiers `dossier` it is for, set at start and never changed; NULL where the Form is the first item, and on one older than the column). Rows are in the order applications came in (`id`); none is deleted. Migration `applydesk/alembic/versions/ad2j1_applications.py`, revision `ad2j1applications` after `ad2s1gatescale` |
| `application_version` (`ApplicationVersion`) | An application as it was submitted: `application_id`, `number` (1, 2, … per application; (application, `number`) unique, `uq_application_version_number`), `answers`, `pictures` (each photo question's `sha256`, not the picture), `form_version_id` and `submitted_at`. Written by `versions.keep` in the submit's own transaction, never changed or deleted; a sample's application, whose answers are derived, has none |
| `application_photo` (`ApplicationPhoto`) | A photo question's answer ("Photo answers"): `application_id`, `question_key` (`q<n>`; (application, key) unique, `uq_application_photo_question`), `file_name` (the upload's own name, never a path), `kept_as` (`photo` or `document`: the size it was kept at), `content_type` (`image/jpeg`), `width`, `height`, `sha256` (the JPEG's, its `ETag`), `content` (the JPEG, `LargeBinary`; NULL once deleted), `saved_at` and `deleted_at` (set exactly when `content` is NULL, `ck_application_photo_deleted`: when the exercise was archived or deleted). Migrations `applydesk/alembic/versions/ad4e1_application_photo.py` and `ad3c1_picture_deleted.py` |
| `form_version` (`FormVersion`) | A form as published: `exercise_id`, `number` (1, 2, … per exercise; (exercise, `number`) unique, `uq_form_version_number`), `form_revision` (the exercise's it froze), `frozen` (JSON: `title`, `description` and `cards`, each card's `FormCard` fields in order, keys included), `frozen_at`, `frozen_by_id`. Written once by `form_store.freeze`, never changed or deleted; an application answers one (`application.form_version_id`). Migration `applydesk/alembic/versions/ad4b1_form_versions.py` |
| `exercise_change` (`ExerciseChange`) | A change applicants are told about: `exercise_id`, `kind` (`closing_date`, `form`, `results_expected` or `closed`), `before` and `after` (the closing moment in UTC, the form version's number, the estimate as typed, or `open` / `closed`; "" for none), `since` (when it first moved from `before`), `changed_at`, `changed_by_id`, `told_at` (when it was emailed; those told together share it) and `dismissed_at` (*Nothing to send*). (exercise, `kind`) unique while neither is set and `before` and `after` differ (`uq_exercise_change_untold`): a closing date moved back leaves an entry with them alike |
| `exercise_tag` (`ExerciseTag`) | One tag on an exercise: `exercise_id`, `label` (the case first typed) and `label_key` (casefolded); (exercise, `label_key`) unique |
| `exercise_operator` (`ExerciseOperator`) | A grant: (exercise, person) unique, `is_owner`, `added_by_id`, `added_at`, `removed_at` |
| `audit_event` (`AuditEvent`) | `at`, `event_type`, `actor_id`, `exercise_id`, `detail` (JSON) |
| `stage` (`Stage`) | One stage: `key` (`s<n>`), `position`, `name`, `starts_at` and `ends_at` (NULL when unset), `status` (`draft` or `published`), `shown`; `kind` (`form`, `candidates`, `outcome`, `gates`, or empty while the stage holds nothing), which the server derives from the items a save carries; on the stage holding the form, its state (`form_state`: `draft`, `open`, `closed`; NULL elsewhere) with `form_opened_at` and `form_closed_at`; `retired_at`. (exercise, `key`) unique. The form's window is the stage's own `starts_at` and `ends_at`; an outcome's stage is a milestone, its one date `ends_at` with `starts_at` NULL; Create dossiers' stage is undated and `shown` false. Migration `applydesk/alembic/versions/ad2z1_stage_kind.py`, revision `ad2z1stagekind` after `ad4c1answers`, which carries each one-kind stage's rows across and drops `holds_form`, `holds_candidates`, `form_opens_at` and `form_closes_at` |
| `gate` (`Gate`) | One gate: its `stage_id`, `key` (`g<n>`), `position` in its stage, `label`, `via`, `description`, `confidential`, `mode`, `total_min` and `total_max`, `review_from` and `review_to` (used only in a stage of several gates, blank meaning the stage's), `shown` (its own *Shown to candidates*, default true; a stage of several gates is shown while one of its gates is, a lone gate takes its stage's), `rule` (JSON), `pairs_revision` (integer, 0 until the gate's pairs are first reconciled; moves with every change to them), `retired_at`. (exercise, `key`) unique. Its number is computed, for display only. `shown` is migration `applydesk/alembic/versions/ad2z2_gate_shown.py`, revision `ad2z2gateshown` after `ad2z1stagekind`, backfilled from each gate's stage. `rr_state` (`""` for none, else one of `models.RR_STATES`: `set_up`, `sent`, `opened`, `closed`, `detached`, `results_in`), the timestamps `set_up_at`, `sent_at`, `opened_at`, `closed_at`, `detached_at` and `concluded_at` (each stamped once, when the gate first reaches or passes that step), and `rr_revision` (integer, 0 until a card step first changes it; moves with every one) and `rr_round` (integer, 1 for the gate's first Review Robin session, raised by a *Detached* gate's new set-up). *Not ready* and *Ready* are derived, never stored ("Review Robin") |
| `gate_field` (`GateField`) | A response field: `gate_id`, `key` (`f<n>`), `position`, `label`, `type`, `min`, `max`, `step`, `options`, `scale` (boolean: a Review Robin scale on an Integer or Decimal) and `scale_labels` (`start\|middle\|end`, "" for none), `required`, `help`, `retired_at`. (gate, `key`) unique |
| `gate_result` (`GateResult`) | A result: `gate_id`, `key` (`r<n>`), `position` (1 is the headline), `name`, `field_id` (the `gate_field` it collates, nullable), `derive`, `value`, `at_least`, `ignore_zero`, `retired_at`. (gate, `key`) unique |
| `gate_source` (`GateSource`) | An evaluator source: `gate_id`, `rank`, `kind`, `ref` (a panel key or a Form question key), `min`, `max`, `all_members` |
| `pair` (`Pair`) | One evaluator on one dossier at one gate: `gate_id`, `dossier_id`, `person_id`, `source_kind` (`panel` or `nominated`), `source_ref` (the panel's or question's key), `source_rank` (the source row's place among the gate's sources, so a panel named on two rows is two sources), `position` among the dossier's evaluators, `made_by` (`fill` or `hand`; `models.PAIR_MADE_BY`) and `made_at`. (gate, dossier, person) unique (`uq_pair_triple`). The evaluator's person is the one their Panels roster row names, else the pending person their address keeps |
| `gate_dossier` (`GateDossier`) | A dossier's standing at a gate, a row made when first needed: `gate_id`, `dossier_id`, `approved_at` and `approved_by_id` (ruling 34), `edited_at` (set by any hand change, a removal included, so a removed pair is never filled back) and `flagged` (the reason a recompute left the dossier alone, "" for none). (gate, dossier) unique (`uq_gate_dossier_pair`) |
| `gate_transfer` (`GateTransfer`) | One transfer to Review Robin: `gate_id`, `transfer_id` (the sender's UUID, unique), `kind` (`set_up`, `send` or `resend`), `session_name` and `session_code` as sent, `digest` (the bundle's), the files as sent as CSV text (`reviewers_csv`, `reviewees_csv`, `relationships_csv`, `settings_csv`; a set-up holds `settings_csv` alone), the receipt (`status`: `pending` while the browser has yet to send it or bring Review Robin's answer back; then Review Robin's word, `created`, `already_created`, `updated` or `already_updated` for one received, else the refusal it closed with, or `expired`; a simulated transfer is received at once), `session_home_url` (set once received), `made_by_id` and `made_at`, `session_round` (the gate's session round it belongs to, from 1), and `versions` (JSON: the application and version each dossier entered with, by Dossier ID; NULL for a set-up and for a transfer from before versions). A row changes only by its `status` and `session_home_url`, and is never deleted; a gate's latest received send or re-send is its frozen copy |
| `gate_progress` (`GateProgress`) | One paired evaluator's progress at a gate as the last pull reported it: `gate_id`, `person_id` (unique together), `pairs`, `done` (never above `pairs`) and `pulled_at`. A pull replaces a gate's rows |
| `form_card` (`FormCard`) | One card of an exercise's form: `exercise_id`, `key` (`q<n>`, server-minted, never reused), `position`, `kind` (`field`, `section`, `pagebreak`), `type`, `label`, `help`, `min`, `max`, `step`, `options`, `exclusive`, `ratio_w`, `ratio_h`, `kept_as` (`photo` or `document`, `photo` by default; migration `applydesk/alembic/versions/ad4e2_form_card_kept_as.py`, travelling with a card into `form_version.frozen`), `pool` (a panel key or `institution`), `required`, `ceiling` (`""` for no limit, else `evaluators`, `candidates` or `both`; set on Visibility, "Visibility"), `prefill` (a dossier field's key, `d<n>`, "" for none) and `prefill_mode` (`edit` or `show`, "" with no `prefill`), `retired_at`. (exercise, `key`) unique. `prefill` and `prefill_mode` are migration `applydesk/alembic/versions/ad4g2_form_card_prefill.py`, revision `ad4g2formcardprefill`, and travel with a card into `form_version.frozen`. The exercise's `form_title`, `form_description` and `form_revision` (0 until Form is first saved) sit on `exercise`; migration `applydesk/alembic/versions/ad2d1_form.py`, revision `ad2d1form` after `ad2e1panels` |
| `panel` (`Panel`) | A panel: `exercise_id`, `key` (`panel-<n>`, server-minted, never reused), `name` and `name_key` (casefolded), `position`, `retired_at`. (exercise, `key`) unique; (exercise, `name_key`) unique among live panels (`uq_panel_live_name`) |
| `roster_entry` (`RosterEntry`) | One person on an exercise's Panels table, on a panel or none: `exercise_id`, `person_id`, `name` (as typed; blank when it equals the address), `note` (one per person), `position`, `retired_at`. (exercise, person) unique, so removing and re-adding revives the row |
| `panel_member` (`PanelMember`) | A roster entry on a panel: `panel_id`, `roster_entry_id`, `retired_at`; (panel, entry) unique, so unticking and ticking again revives the row |
| `outcome` (`Outcome`) | `stage_id`, `key` (`o<n>`), `label`, `rule` (JSON), `reaches_applicants` and `reaches_evaluators` (whom its release reaches, Process's *Update timeline* ticks), `retired_at`. (exercise, `key`) unique. Its date is its stage's `ends_at` (`stages.Outcome.due_at` reads it) |
| `outcome_value` (`OutcomeValue`) | A value of an outcome: `outcome_id`, `key` (`v<n>`), `position`, `label`, `advances`, `retired_at`. (outcome, `key`) unique |
| `outcome_weight` (`OutcomeWeight`) | A weight in an outcome's combined result: `outcome_id`, `gate_id`, `result_key`, `weight`. (outcome, gate, result) unique |
| `outcome_release` (`OutcomeRelease`) | Who released an outcome to which audience, when: `outcome_id`, `audience` (`applicants` or `reviewers`), `released_at`, `released_by_id`, `opens_at` (when it opens; NULL for one open from `released_at`), `withdrawn_at` (set when the release is withdrawn; the row stays, and one made again is a new row) and `reason` (why it was withdrawn; empty for one taken off before it opened), and `notified_at` (when its notices were dealt with, any queued or not; NULL while they are still to be; cleared when a waiting release is set again; a sample's is set from the start). (outcome, `audience`) unique among live rows (`uq_outcome_release_live`). Migration `applydesk/alembic/versions/ad7a1_timed_release.py`, revision `ad7a1timedrelease` after `ad3e1changesince`. Written by Dossiers' Lock (`cells.save`) and the seed, `notified_at` also by the clock (`notices.opened`); one still to open is also moved by a new timezone in Details (`process_store.move_releases`) and made to follow Process's ticks by its Save (`process_store._follow_ticks`) |
| `gate_entry` (`GateEntry`) | A dossier at a gate: `dossier_id`, `gate_id`, `entered` (*Entered* or *Not entered*; no row is *—*), `how` (`rule`, `hand`, `csv` or `seed`; `models.CELL_HOW`), `reason` (text, "" when none), `set_by_id` (nullable), `set_at`. (dossier, gate) unique (`uq_gate_entry_pair`) |
| `gate_result_value` (`GateResultValue`) | A gate's finished result for a dossier, one row per result: `dossier_id`, `gate_result_id`, `number` (nullable), `text` ("" when none), `set_at`. (dossier, result) unique (`uq_gate_result_value_pair`). The headline result's `text` is its note on Dossiers. Written by the seed (a sample's) and by *Pull final results* (`results_in.fill`, which replaces a gate's rows); no Lock does |
| `outcome_decision` (`OutcomeDecision`) | A dossier's value at an outcome: `dossier_id`, `outcome_id`, `value_id` (an `outcome_value`), `how`, `reason`, `set_by_id`, `set_at` as `gate_entry`; `result_at` (when the result became what it is; `set_at` moves with how it was set too; NULL for one set before segment AD7A, or seeded); no row is *Pending*. (dossier, outcome) unique (`uq_outcome_decision_pair`) |
| `outcome_text` (`OutcomeText`) | A dossier's note and next steps at an outcome (segment AD7A): `dossier_id`, `outcome_id`, `note`, `next_steps`, `set_by_id`, `set_at`. Kept apart from `outcome_decision`, which a *Pending* result has no row in; both blank deletes the row. (dossier, outcome) unique (`uq_outcome_text_pair`) |
| `result_change` (`ResultChange`) | A released result that stopped showing (segment AD7A): `dossier_id`, `outcome_id`, `value_id` and its `label` as it read, its `note` and `next_steps`, `to_applicant` (whether it was released to applicants), `shown_from`, `shown_until`, `kind` (`corrected` or `withdrawn`), `reason`, `changed_by_id`. Written by Dossiers' Lock (`cells.save`), never changed after |
| `email_send` (`EmailSend`) | An email Process ticks: `exercise_id`, `item` (`receipt`, `reminder` or an outcome's key), `audience` (`Applicants` or `Evaluators`), `retired_at` (an unticked pair is retired, never deleted, and revived if ticked again). (exercise, `item`, `audience`) unique (`uq_email_send_pair`). Recorded whole with each Process save; `exercise.sends_saved` is false until the first, and a sample keeps its own ticks until then |
| `email_template` (`EmailTemplate`) | An email's template: `exercise_id`, `item`, `audience`, `subject` (at most 300 characters), `body`, `version` (how many times it was saved) and `saved_at`. (exercise, `item`, `audience`) unique (`uq_email_template_pair`). A card never saved has no row. The row of an email Process retires stays |
| `timeline_entry` (`TimelineEntry`) | What an operator added to the timeline (segment AD7B): `exercise_id`, `title`, `text`, `on_day` (NULL for an announcement), `audience` (`everyone` or `submitted`), `emailed` (how many were queued), and by whom and when it was posted and taken down. Written by `entries`; never edited or deleted |
| `message` (`Message`) | An email to one person (segment AD7B): `exercise_id`, `person_id`, `application_id` (NULL where none), `kind`, the template's `item` and `audience`, `occasion` (unique, `uq_message_occasion`), `state` (`waiting`, `sending`, `sent`, `may_have_gone`, `not_sent` or `canceled`), `attempts`, `queued_at`, `due_at`, `claimed_at`, `finished_at`, `why` (a key of `messages.WHY`), and `address`, `subject` and `body` as sent, blank until first tried. Deleted only by the purge, once built |
| `invitee` (`Invitee`) | One person a Form invites: `exercise_id`, `person_id`, `via` (`search` or `csv`), `added_by_id`, `added_at`, `removed_at`. (exercise, `person_id`) unique (`uq_invitee_pair`), so removing sets `removed_at` and adding again clears it on the same row. Migration `applydesk/alembic/versions/ad2i1_invitees.py` |
| `candidate` (`Candidate`) | One entry on an exercise's Create dossiers, one dossier each: `exercise_id`, `person_id`, `via` (`search` or `csv`), `title` (what tells a person's entries apart; *Dossier n* when none is given), `added_by_id`, `added_at`, `removed_at`, `fields` (JSON, nullable: the dossier fields' values by key, `{"d1": "Physics"}`, a list for a choose-any List; written by a CSV upload and by a submit's write-back, `picking.write_back`). A person may hold several, so no pair is unique (`ix_candidate_person` is an index); removing sets `removed_at`, and adding the person again is a new row |
| `dossier_field` (`DossierField`) | One field a Create dossiers dossier carries: `exercise_id`, `key` (`d<n>`, server-minted past every key the exercise has held, never reused), `position`, `label` (at most 200 characters), `type` (`string`, `integer`, `decimal` or `list`), `min`, `max`, `step`, `options` (comma-separated), `exclusive` (a List's choose one), `required`, `ceiling` (as on `form_card`), `retired_at`. (exercise, `key`) unique (`uq_dossier_field_key`). Removing sets `retired_at` and keeps the values stored on entries, unread. Migration `applydesk/alembic/versions/ad4g1_dossier_fields.py`, revision `ad4g1dossierfields` after `ad2z2gateshown`, which also adds `candidate.fields` |
| `dossier` (`Dossier`) | A dossier as its own record (ruling 81): `public_id` (unique, never the application's), `exercise_id`, `application_id` and `candidate_id` (each FK, each unique, at least one set: `ck_dossier_a_source`; an application for a candidate's dossier names it by `application.dossier_id`), `created_at`, `retired_at` (set when its entry is removed; nothing is deleted). Migrations `applydesk/alembic/versions/ad2f1_dossiers.py` and `applydesk/alembic/versions/ad2k1_entries.py` |
| `visibility` (`Visibility`) | An exercise's views, once saved: `exercise_id` (unique), `revision` (a save names the one it opened at and is refused past it), `saved_at`. No row until the Visibility page is first saved |
| `view_item` (`ViewItem`) | One item a view shows: `exercise_id`, `view` (a gate's key; `<outcome key>:candidates` or `<outcome key>:evaluators`; or `*`, the seed), `item` (`q<n>`, `d<n>`, `<gate>.<result>`, `<gate>.entry`, `<outcome>.reason`). (exercise, `view`, `item`) unique (`uq_view_item`). A save replaces every row; until one, each gate's view reads the `*` rows and an outcome's is empty |
| `view_mode` (`ViewMode`) | How an outcome's view follows the previous outcome's for the same audience: `exercise_id`, `view`, `mode` (`continue`, `add` or `reset`). (exercise, `view`) unique (`uq_view_mode`). No row means `continue` |

The database enforces what a race could otherwise break, each as a partial
unique index defined identically for SQLite and Postgres:

- `uq_person_tenant_object`: one person per (tenant, object ID).
- `uq_person_pending_email` (`email_key` where `object_id` is null): one
  pending person per address. Bound people may share an address, theirs being
  a snapshot.
- `uq_exercise_live_code` (`code_key` where it is set and the exercise is
  neither archived nor deleted): one live exercise per code, ignoring case.

An exercise may have several Owners, so there is no one-Owner index: changes
to its Owners and operators take its row lock (`exercise_lock.hold`) instead,
and an Owner is never removed directly.

### Exercises

`applydesk/exercises.py` reads and writes an exercise's settings. The pages
keep `sample_data.Exercise`'s shape: `overlay` lays the stored settings over
the sample's, whose stages and form stay sample data (its applications are stored), and
`lookups.exercise_or_404` is the one reader, a 404 for a deleted exercise.
`revision` 0 means no settings are recorded and the sample's stand; the seed,
or the first change, records them (`exercise.settings_recorded`).

- **NULL is unset.** "Not set" is a page word, never stored. Choosing the
  default timezone or help contact stores NULL.
- **Revision.** It rises on every saved change; a save names the revision its
  page opened at and is refused, saving nothing, if a newer one exists.
- **Code.** Unique among live exercises, ignoring case, by
  `uq_exercise_live_code`; a clash is refused naming the holder. Archiving or
  deleting frees it; restoring is refused if it is taken.
- **Tags.** Trimmed, unique per exercise ignoring case, at most 20 an exercise
  and 40 characters each.
- **Only pictures are hard-deleted.** Delete sets `deleted_at`: the row, its
  grants and its audit trail stay, and the exercise leaves every page. Archive
  and Delete remove its applications' pictures for good ("How long" below).
- **Owner-only.** Archive, restore and delete require an Owner
  (`operators.is_owner`); a ticked set is done whole or not at all.
- **Locks.** Each change takes the exercise's row lock (`exercise_lock`). The route, not the
  service, refuses what the page locks: a published exercise's code, and
  blind review once a gate's stage is published or its session has opened. Who may apply is the Form's,
  refused while its stage is published (`exercises.set_eligibility`), and
  a published stage's gates are not reordered (`process_store`).
- **Dates.** `applydesk/clock.py`: today is the wall clock's in the
  exercise's timezone, and a sample exercise's a fixed day (`clock.FROZEN`);
  pages ask `sample_data.today` and `sample_data.midday`.

### Process

`applydesk/process_store.py` keeps an exercise's timeline. The pages keep
`stages`' dataclasses, which `load` builds; `stages.plan_of` reads the stored
timeline once the exercise has one (`process_revision` of 1 or more) and
otherwise the sample's (or, for an ordinary exercise not yet saved, a new
one's). Dossiers' cells are read from the store (`cells.rows_of`, "Cells").

- **One save replaces the draft.** `save` takes the exercise's row lock,
  refuses a closed or archived exercise (`standing.read_only`), refuses a snapshot built on an older
  `process_revision` (`Refused`, key `stale`), checks it whole, writes it and
  raises the revision, in the caller's transaction with the audit event. The
  route reports a lost race (`db.lost_a_race`) as a concurrent change.
- **Keys** are per exercise and never reused: a stage, gate or outcome the
  snapshot drops is retired (`retired_at`), never deleted, and a retired key
  is refused if sent again. A gate's fields and results are parts of
  their gate and revive on return; an outcome's value that returns takes a
  new key. Sources and weights are
  replaced on each save. `taken_keys` includes a sample's own keys, which its
  cells are keyed by.
- **References.** A rule stores every target by key; an outcome value is its
  key, read back as its label by the pages. `check_references` refuses a
  rule naming a gate, result or outcome the snapshot lacks, an outcome
  weighing one, and a gate's rule reading a gate. Other problems are
  `stages.rule_problems`', flagged and saved as left.
- **Published stages** (`status` `published`): the save refuses removing one,
  changing its name, start or `shown` (a gate's too), adding an item to it or
  taking one off, and changing a gate's or an outcome's settings or the emails
  its form or outcome sends, each but for what "The Process page" leaves open
  in `applydesk/spec/applications.md`; an opened gate keeps its settings
  whatever its stage's status. A revert to draft is audited with its reason.
- **Dates.** Unset is NULL, never text; a reversed pair is refused.
- **The form's state** is `stage.form_state`. `move_form` takes the lock,
  records an unsaved timeline first, and moves `draft` to `open` (the
  exercise published), `open` to `closed` or `closed` back to `open`
  (*Reopen form*), stamping `form_opened_at` or `form_closed_at` and clearing
  the latter on a reopening; each is refused past the stage's end. An `open`
  form past that end reads *Closed* and nothing is written
  (`workflow.form_state`).
- **The rule engine** is `rules.py` and nothing else: no template evaluates
  a rule. A Process snapshot posted to `…/process/problems` is answered by
  `stages.rule_problems` for the page's flags, and a Dossiers table posted to
  `…/dossiers/proposal` by `rules.propose`; neither writes.

### Cells

`applydesk/cells.py` keeps the Dossiers grid's cells in `gate_entry`,
`gate_result_value` and `outcome_decision`, each keyed on `dossier.id` (never
the application). One shape per kind of cell, so a gate's entry, a result's
number or text and an outcome's value never share a column. Absence is the one
"nothing": no row is *—* at a gate and *Pending* at an outcome. A result's
note and next steps are in `outcome_text`, and a released result that stops
showing is kept in `result_change` (`applydesk/spec/applications.md`, "The
Dossiers page").

- **The seed** stores each sample's timeline first, as Process would
  (`cells.store_sample_timeline`, with each outcome's releases), then records
  its cells once (`cells.record_samples`, `how` `seed`, or `hand` for a
  hand-set sample cell), audited `cell.seeded` with counts. An exercise already
  holding any cell or result is not seeded again. A draft has no dossier, so
  no cells.
- **The reader** is `cells.rows_of`, called by `stages.plan_of` for every
  exercise whose timeline is stored. A stored cell shows as it is; a cell with
  no row is blank unless its dossier reaches the column (enterable, and taken
  on by every outcome before it, `stages.going_on`), then *—* or *Pending*.
  Rows of a retired gate or outcome are not read. `how` `hand` and `csv` show as
  by hand. A note is derived: a hand change's reason (*Set by hand: …*), else a
  gate's headline result's text or an outcome's decision day.
- **The writer** is `cells.save` (`submissions._undecide` also clears entries, raising
  the revision, when an application is returned or submitted again), in the route's transaction
  (`routes_operator.dossiers_cells`), audited `cell.saved` with counts (gates,
  outcomes, texts, released, withdrawn, corrected, emails queued). It takes the exercise's lock, then reads the table
  and checks everything before it writes:
  `exercise.dossiers_revision` is raised by a conditional update that must
  match the page's revision, so a concurrent Lock fails whole (`Refused`, 409;
  a database race is reported the same way). A cell cleared deletes its row;
  a release off sets `withdrawn_at`, never deleting; one at a set time counts
  as released in the audit event. Results are never written
  by it. Both audit events are registered in `audit.EVENT_SCHEMAS`.

### Pairs

`applydesk/pairs.py` keeps a gate's evaluator-dossier pairs in `pair` and each
dossier's standing there in `gate_dossier` (rulings 27, 34, 82). The fill
(`stages.fill`) proposes; nothing on a request path asks it again.

- **`reconcile(session, exercise, actor, *, seeding, only)`** brings every live
  gate of the stored timeline to what its inputs say, in the caller's session
  (it reads what the caller has not yet committed), and flushes. Run twice it
  changes nothing. For each dossier entered at a gate:
  - an approved or hand-edited one is never changed; when a change makes its
    pairs wrong (an evaluator its source no longer offers, its own candidate,
    over a maximum, short of a minimum a refill could meet) `gate_dossier.flagged`
    says why, and is cleared when they stand again;
  - any other whose pairs still stand keeps them;
  - one left short or invalid is refilled alone, its load counted from every
    pair kept.

  A dossier no longer entered loses its pairs unless approved or hand-edited,
  when it is flagged and kept. An *Assigned by the operator* gate fills nothing.
  A gate whose Review Robin session has opened is skipped, except by the
  seed, which records a gate's pairs once. A withdrawn or drafted application
  is no longer entered; a Create dossiers dossier stays entered whatever its
  application's state. `only` limits it to one gate.
- **It runs in the writer's own transaction** from Dossiers' *Lock*
  (`cells.save`, when a gate cell moved), Panels' save (`panels_store.save`),
  Process's save (`process_store.save`), withdraw and *Return to draft*
  (`submissions`), a retired dossier (`dossiers.retire_for`), submit, and the
  seed (once per sample). Minting a dossier reconciles nothing: it has no
  entry at a gate until a *Lock*.
- **`gate.pairs_revision`** moves, in SQL, with every change a reconcile or an
  edit makes; a reconcile that changes nothing leaves it. A reconcile is audited
  `pair.reconciled` (`pair.seeded` by the seed), a counts envelope
  (`added`, `removed`, `flagged`, `cleared`).
- **`edit(session, exercise_id, gate_key, revision, op, actor, …)`** is the gate
  page's save ("The Evaluations page"; `op`: `add`, `remove`, `approve`,
  `unapprove`, `release`). Under the exercise's row lock it refuses, raising
  `Refused` with a `key` (the route answers 409 with it): an archived, closed or gone
  exercise, a gate gone or opened, a stale `revision`, an approval where the gate
  is not *Suggested, then approved*, and what its rules forbid (an evaluator no
  source offers, the dossier's own candidate, one already on it, a max). A gate
  at revision 0 is reconciled first, alone. It returns the new revision, audited
  `pair.edited` (a counts envelope: `added`, `removed`, `approved`,
  `unapproved`; `context.op`, `context.revision`).
- **The readers**: `stored` (a gate's pairs by Dossier ID, the dossiers approved,
  each flag, the revision; None at revision 0, which `stages.assignments` then
  fills), `revision`, and `departed` (the dossiers no longer entered that still
  hold pairs or a flag). Each reads in a session of its own.
- **Nominated sources** read `sample_data.nominees`: the applicant's saved
  answer to the question, by address, in the order given, read in the caller's
  session; no one where nothing was saved. Only a sample's application with
  nothing saved has its nominees made up, seeded. The proposer does not care
  where its offers come from.

### Review Robin

`applydesk/rr_store.py` keeps a gate's life in Review Robin in `gate.rr_state`,
`gate_transfer` and `gate_progress`. A made exercise's gates reach the real
Review Robin from the operator's browser (`spec/handoffs.md` §1), never from
the server; `applydesk/review_robin.py` is the simulated one, answering the
sample exercises' gates alone (`rr_store.simulated`). The card's contract is
`applydesk/spec/applications.md`, *The Evaluations page*.

- **States and moves.** `rr_state` is none, then `set_up` (a set-up), then
  `sent` (a send, which may come first). A pull moves `sent` to `opened`,
  `opened` to `closed`, any of the three to `detached` (unlinked in Review
  Robin, before it opened too), and `opened` back to `sent` when Review
  Robin reports the session reverted to draft (from `closed` too); a made
  exercise's pull places the session's lifecycle state by `rr_store.LIFECYCLE`.
  `closed` becomes `results_in` by a pull that still reports it closed;
  `detached` by `conclude`, or back to `set_up` by a new set-up (a new session
  round, below). `workflow.gate_opened` reads `opened`, `closed`,
  `detached` and `results_in` as opened, so `locks`, `pairs` and `extract`
  follow the stored state. `workflow.gate_sent` reads it through
  `rr_store.kept`, its line counted from `gate_progress`, "18 of 27
  reviewed", never stored.
- **Prepare, send, record.** For a made exercise `step(session, sample,
  gate_key, revision, kind, name, code, make_bundle, actor)` (`kind`: `set_up`,
  `send`, `resend`) checks the step and stores the transfer `pending`;
  `envelope` builds the body to post from what the row stored, so a retry
  sends the same bytes (a create to `sessions`, an update to
  `<creating transfer>/update`); the browser posts it and the answer to
  **`receive`**, which moves the gate on a received word, leaves the transfer
  pending on a retryable one (`RETRY`), and closes it on any other, auditing
  `gate.refused`. A transfer pending past `PENDING_FOR` is closed `expired` by
  the next `step`. `receive` refuses (`stale`) a transfer that is not pending,
  or whose gate was retired. A re-send and a send after a set-up name the
  transfer that created the draft (`creating`), and carry the name and code
  and the settings the `linked` profile owns (`handoff.owned_settings`).
  **Session rounds:** a `detached` gate's `set_up` starts the next round
  (`gate.rr_round` + 1, stored on the transfer as `session_round`). When Review
  Robin's receipt is recorded the gate's step stamps (`sent_at` to
  `detached_at`) and its `gate_progress` rows are cleared; its pairs, entries,
  settings and `gate_result_value` rows stay. A pending transfer of the
  detached round is closed `expired` by that set-up, and `conclude` is refused
  `pending` while any transfer is pending (an expired one is closed first). The
  creator, `card`'s set-up and send, and a re-send's comparison read the
  current round alone; `envelope` reads the creator of its own transfer's
  round, so a retry of a pending new session's set-up is a create. The
  simulated Review Robin knows a sample gate's first session alone
  (`review_robin.pull` answers None for a later round).
  For a sample `step` calls `review_robin.transfer` and records the receipt in
  the same call. `discards` builds, for each set-up gate a Process save removed
  (`set_up_only`, read before the save), the discard of its empty draft for the
  page to send.
- **`step`**, **`pull(…)`** and **`conclude(…)`** each lock the exercise's
  row, then the gate's, and refuse with `Refused` and a `key` (the route
  answers 409 with it) a stale `revision`, an archived, closed or gone exercise or
  gate, and what the card's contract refuses. A pull, a conclude
  and a transfer's recorded answer, received or refused, raise
  `gate.rr_revision`; a made exercise's `step`, which only stores the pending
  transfer, does not. A recorded transfer writes its `gate_transfer` row, in the caller's
  transaction with the audit event. `make_bundle` runs once both locks are held,
  so a Process or pairs save, which takes the exercise's lock too, cannot land
  between the files read and the send recorded. A re-send compares digest, name
  and code with the latest received send's row. Each transfer has its own
  `transfer_id`.
- **`pull`** takes, for a made exercise, what the browser read (`Reported`: the
  lifecycle state and each reviewer's completed count by address, or
  `not_linked`, and at the final pull the answered rows) and refuses
  `unreadable` what it cannot place; at the final pull it calls
  `results_in.fill`, which writes the gate's `gate_result_value` rows, and
  refuses `unmatched` when there are answers and none is for a dossier here.
- **`record`** applies a report: sets `rr_state`, stamps each step the gate
  passed once, and replaces the gate's `gate_progress` rows, one per paired
  evaluator, `done` capped at their pairs. `seed_samples` records each sample
  gate's report once (a gate already holding a state is left), after the
  seed has stored the pairs; a gate whose session the adapter does not know is
  left with none. The simulated pull answers a `Report` (state and each
  evaluator's done count by person ID) from the samples' seeded reports, each
  evaluator's done count that share of their pairs, or None for a session it
  does not know, which stays unopened.
- **Readers.** `kept(public_id, gate_key)` answers the state, each evaluator's
  done count by casefolded email, and the totals; `card(public_id, gate_key)`
  the revision, the current round and its latest received set-up and send (a
  re-send counts as a send; a pending or refused transfer is passed over);
  `creating` the transfer that created the current round's draft. Each reads in a session of its own.
- **Audit.** `gate.seeded` (counts: `gates`; the seed), `gate.set_up` and
  `gate.sent` (counts: `files`; `refs.gate_id`, `refs.transfer_id`;
  `context`: `gate`, `kind`, `code`, and `round` on a new session's set-up; a send and a re-send are both
  `gate.sent`, told apart by `context.kind`; written when a transfer is
  received), `gate.refused` (a changes envelope, `status`: `pending` to the
  word it closed with or `expired`; `refs.gate_id`; `context`: `gate`, `kind`,
  `transfer_id`), `gate.pulled` (counts: `evaluators`, `done`, `results`
  when a final pull wrote them, and `unmatched` for reviewees with no dossier; `refs.gate_id`; `context`: `gate`, `from`, `to`,
  and `missing` for field keys no answer carried) and `gate.concluded` (a
  changes envelope, `rr_state`: `detached` to `results_in`; `refs.gate_id`;
  `context.gate`).

### Evaluators' dossiers

`applydesk/evaluators.py` answers, for one identity and exercise, which
dossiers it may open and at which gates; the dossier route and its photo
route, the `/me` exercise page's card and the User Lobby's count all ask it,
so they cannot disagree. Operators are not asked: `gate.operates` admits them
first. Contract: `applydesk/spec/applications.md` ("The dossier");
`applydesk/spec/permissions.md` §4.

- **Paired**: a pair of a gate's `stages.assignments` rows whose evaluator
  address, casefolded, is one of the identity's UPN, mail or email
  (`addresses`), never a `Person` match, since a pair's evaluator may be pending
  while the signed-in one is bound to another row. A Create dossiers dossier
  is offered as any other (segment AD4F).
- **In its window**: the gate's stored state is in `OPEN_STATES` (*sent*,
  *opened*, *closed*, *detached*). `access` returns the gates admitting the
  viewer, plus the gates whose results are in where a released outcome's
  *Past evaluators* view reopens the dossier (`past_gates_for`), or None.
- **Audit.** `dossier.viewed` (`refs.dossier_id`; `context`: `dossier`, `gates`,
  `by`, the identity's addresses), written by `record_view` as an evaluator's page
  renders, once per view and never for an operator.

### Photo answers

`applydesk/photos.py` keeps a photo question's answer in `application_photo`,
one row per application and question key; the routes (`routes_me.py`) parse
the post and call it, and "Applying" in `applydesk/spec/applications.md` is the
contract.

- **The pipeline** is a copy of Utilities' photo proof of concept
  (`utilityapps/photo_poc/service.py`), as Apply Desk copies RRW's ID alphabet:
  no package imports another. `process` decodes the upload (formats `ACCEPTED_FORMATS`,
  at most `MAX_PIXELS`, at most `MAX_UPLOAD_BYTES[kept_as]`), applies its EXIF
  orientation, checks the `Frame` (the frame's center, width and turn in the
  oriented picture's pixels, with the question's ratio) lies over it, cuts out
  and turns what it shows (`MAX_PIECE_PIXELS` bounds the piece), converts it to
  sRGB, resizes to `kept_size` and re-encodes a JPEG with no metadata. With no
  frame sent, `fitted` is the largest centered frame of the ratio. A refusal is
  `PhotoRefused`, its message the applicant's.
- **The kept size** is `LONGER_SIDE[kept_as]`: 600 px for `photo`, 1754 for
  `document`, the other side by the ratio rounded half up; a ratio whose short
  side rounds to nothing keeps none. `sample_data.kept_size`, which the builder's
  summary reads, calls it.
- **`keep` and `remove`** are refused (`PhotoRefused`) for an application that is
  not a draft; `keep` replaces the row's bytes in place, so a replaced picture is
  deleted, and `remove` deletes the row. Both flush and never commit: the
  picture is written in the transaction of the save it belongs to, after
  `submissions.guard` has locked the application and checked its revision, and
  `submissions.save` then records the file name as the answer
  (`application.answers[<key>]`), so Extract and *Required* read the answers
  alone.
- **Reading.** Each route reads the bytes in a session of its own (`read`, None
  for a key that is no question's) and answers through `web.picture_response`:
  `private, no-store`, an `ETag` of the picture's SHA-256 and 304 for an
  unchanged one. Who may read is each route's: the applicant's checks
  `participant.owns` and that the exercise is on `/me`; the operator's rides the
  exercise router's operator gate and refuses a draft's dossier; the `/me`
  dossier's asks `routes_me._admitted`, refuses a draft, and serves only a key
  among the answers the viewer's views show (`extract.viewed_answers`).
- **Audit.** `application.photo_kept` (`refs`: `application_id`, `photo_id`;
  `context`: `question`, `kept_as`, `replaced`) and `application.photo_removed`
  (`refs.application_id`; `context.question`). No event carries bytes.
- **How long.** A submitted application's pictures are kept while its exercise
  lives, withdrawn or not; only a draft's may be replaced or removed.
  `exercises.archive` and `exercises.delete` delete every one its applications hold
  (`photos.delete_in`, under the exercise's lock), leaving the rows
  (`applydesk/spec/applications.md`, the Lobby's panel); a backup of the database
  taken earlier keeps its copy until the backup expires. An exercise archived
  before 2026-12-30 kept its pictures and loses them if archived again or
  deleted; one deleted before 2026-12-31 keeps them.

### Form

The form engine is Apply Desk's own, not a package shared with Review Robin;
where a field rule differs from Review Robin's, the section stating the rule says
so. `applydesk/form_store.py` keeps an exercise's form. The pages keep
`sample_data.FormCard`, now with `key`, which `load` builds from the live
`form_card` rows and the exercise's heading. Nothing is deleted: a card a save
drops is retired.

- **`parse`** checks the page's snapshot card by card (kinds, types, text
  widths, toggles, a pool the exercise has, at most 200 cards), each card with
  the key it was sent.
- **`load`, `stored`, `revision`.** `load` reads in the caller's session and
  is None until Form is first saved (`form_revision` 0); `stored` and
  `revision` open a session of their own, for readers no route hands one.
- **`save`** takes `panels_store.lock`, refuses an archived or closed exercise, a
  published form (`published`, read under the lock) and a snapshot built on an
  older `form_revision` (`Refused`, key `stale`), refuses a save dropping or
  retyping a question the process reads (`in_use`, also read under the lock:
  `stages.form_reads` of the plan), writes it and raises the revision, in the
  caller's transaction with the audit event. It returns the new revision.
- **Keys** are `q<n>`, minted past every key the exercise has held, retired
  ones and the sample's (`sample_data.sample_form`) included. A card keeps the
  key it was sent only if the form the page opened held it live; any other is
  given a fresh one.
- **The readers** in `sample_data` (`form_cards`, `form_heading`,
  `form_is_empty`) read `stored`, else the sample's. Questions are named by key
  throughout: `list_questions`, `answers` (seeded per application and key),
  `nominees` and `field_key` (which reads a label stored before keys through to
  its key); `stages.form_keyed`, in `plan_of` and `process_store`, maps a rule's
  form condition and a nominated source to keys; `stages.form_reads` names the
  keys a plan reads. Extract reads answers by key under the label's header.
- **`freeze`** is called by Process's save when it leaves the Form's stage
  *Published*, in its transaction and under the exercise's lock. It writes the
  next `form_version` unless the latest froze this `form_revision` already (that
  one is returned); it writes nothing, returning None, while `form_revision` is
  0. **`current_version`** is the latest; **`as_form`** rebuilds a version in
  `Form`'s shape from its JSON alone, ignoring a key `FormCard` no longer has.
- **Audit.** `exercise.form_saved`: a counts envelope and `context.revision`.
  `exercise.form_frozen`: a counts envelope (`cards`, `fields`),
  `refs.form_version_id` and `context` (`version`, `revision`); a reuse writes
  none.

### Applications

`applydesk/submissions.py` moves an applicant's application; the routes
(`routes_me.py`) parse the post and call it. The contract is "Applying" in
`applydesk/spec/applications.md`; what binds the module:

- **Every move checks the applicant**, on the server: `eligibility.may_apply`,
  then `is_open` (Home's *Open form* and a stored close time not passed, to
  the minute in the exercise's zone). `Refused` carries a `key`:
  `not_admitted`, `closed`, `no_form`, `stale`, `not_yours`, `not_draft`,
  `at_most`, and where the Form follows Create dossiers `pick`,
  `not_your_dossier`, `dossier_taken`, `none_free` and `no_dossier`, and at submit
  `dossier_removed`. Withdrawing and returning to draft are not held to these two checks;
  their own refusals are `not_submitted`, `gone_to_gate` and `has_draft`.
- **Locks.** `start` and `submit` take the person's row `FOR NO KEY UPDATE`, so
  one person's starts and submits take turns and two cannot pass the maximum;
  `save` and `withdraw` take the application's row `FOR UPDATE`, read afresh, so
  the second sees the first. `return_many` holds the exercise's row, refuses an
  archived, closed or deleted exercise whole (`archived`, `exercise_closed`, `gone`), and returns each
  application in its own savepoint. `application.revision` refuses a save from
  an older page. A start, save, withdrawal or return that loses a race
  (`db.lost_a_race`) changes nothing and says to try again.
- **`start`** returns the applicant's open draft or makes one on
  `form_store.current_version`. Where the Form follows Create dossiers it makes
  one for the dossier named by its ID, or for the only one free, kept on
  `application.dossier_id` and started with `picking.first_answers`: one live
  application per dossier, *Max dossiers per person* not applied; **`save`** keeps the answers by key (shape and
  size only) and moves a draft to the current version; **`submit`** saves,
  then `problems` checks the answers against the version's cards, and with none
  broken, and under *Max dossiers per person* (else `at_most`, the save kept by
  the route), sets `state` `submitted`, `submitted_at` and `form_revision`,
  makes the dossier (`dossiers.for_application`) and reconciles pairs. For a
  Create dossiers dossier it takes the entry's row `FOR UPDATE` (`picking.entry_of`),
  refuses a removed one (`dossier_removed`, the save kept by the route), and
  writes the answers back (`picking.write_back`) in place of the maximum's check.
- **`withdraw`** (the applicant's) and **`return_to_draft`** (the operator's, over
  many by `return_many`) change the state and keep the dossier; `withdraw` and
  `return_many` then reconcile the exercise's pairs (`pairs.reconcile`). A return takes the applicant's row before
  the application's, as `start` and `submit` do, and raises the revision.
- **Whom a *Select people* answer may name** is the caller's: `known_in` takes
  the directory's finder from the request, so no module here asks the
  directory itself, and the institution pool is the directory's people alone.
- **Audit.** `application.started` (`refs.application_id`, `refs.dossier_id` where it names one, `context.version`),
  `application.saved` (a counts envelope, `answered`; `context.revision`,
  `moved_version`) and `application.submitted` (`answered`; `context.revision`, `undecided`);
  no answer is in any event. `application.withdrawn` and
  `application.returned_to_draft` carry `refs.application_id` and the `reason`,
  if one was given; the latter `context.undecided` too. A photo question is answered by `application_photo`
  ("Photo answers"), the file's name standing in `answers`.

### Emails

`applydesk/email_store.py` keeps an exercise's emails: the ticks Process
records and each card's template. Nothing is deleted.

- **The ticks.** `sends` reads the live (item, audience) pairs, None until
  Process first records them (`exercise.sends_saved`), so a sample keeps its
  own; `stored_sends` opens a session of its own, for readers no route hands
  one. `save_sends` replaces them with a Process save's (`process_save.build`'s
  second value), in that save's transaction under its lock: a pair no longer
  ticked is retired, one ticked again revived.
- **A template.** `templates` and `stored_templates` read each saved template
  by (item, audience); one never saved is absent. `save_template` takes
  `panels_store.lock`, refuses an archived or closed exercise (`Refused`, key
  `archived` or `exercise_closed`), an email the caller's `owed` check, read under the lock, says
  Process no longer owes, with the Process revision the page opened at
  (`not_owed`), and a template whose `version` is not the one the card opened
  at (`stale`; the route answers 409). A subject over 300 characters or a body
  over 20,000 is `long`. It writes the text, raises `version` and audits
  `exercise.email_saved`, in the caller's transaction. It returns the new
  version. A first save of one template racing another meets
  `uq_email_template_pair`, which the route reports as a lost race.
- **Queuing** (segment AD7B). `messages` adds a `message` row in the
  transaction of what caused it, so a submit that fails queues nothing. Its
  `occasion` is unique, so one cause queues one email:
  `receipt:<application>:<version>`, `reminder:<application>`,
  `outcome:<release>:<application>:<times changed>`,
  `outcome:<release>:person:<person>`, `correction:<result_change>`,
  `change:<last change>:<person>`, `gate-invite:<gate>:<session round>:<person>`,
  `gate-remind:` likewise, ending in the press, and `timeline:<entry>:<person>`.
- **Releases.** `notices.opened` queues a release's emails once it is open and
  sets `notified_at`, under the exercise's lock: in the Lock that opens it, or
  in the clock's pass (`notices.due`) for one set for later. `cells.save` also
  queues those for results first decided in an open release and for results
  changed, and a submit those its applicant missed while in draft
  (`notices.submitted`). A notice replaces a correction not yet written. `due` takes one exercise at a time, so one that fails is logged and
  holds up no other.
- **The clock.** `mail_clock.run_forever` starts with the application where
  `APPLYDESK_MAIL_CLOCK_SECONDS` is set. A pass claims an email with one
  conditional update, committed before it is written, so two servers never
  send the same one; reads again whether it still applies (`mail_clock._values`;
  else *canceled*), under the exercise's shared lock, so a save under way is
  waited for and never half told; fills the template (`workflow.fill`), commits the text
  as it will go, then hands it to `cordware.app_mail`. It claims none while 25 were
  in the last minute, counted from `claimed_at` across servers; two counting at
  once may pass that by one each.
- **After a failure.** Before the send step, or *throttled* at it, nothing
  went: it waits 1, 4, 15 then 40 minutes, and the pass ends. A network or
  server error at the send, anything unexpected there, or a claim ten minutes old, *may have gone* and is
  never retried by itself. A refusal there, or an email that cannot be written, is *not sent*. A mail service not set
  up raises before any claim.
- **The readers** in `workflow` read these, else the sample's: `sends`,
  `template_text` (subject, body and version from one read, so a card's text
  and version agree) and `emails` (a template is written once it has a
  subject and a body; one never saved is the sample's default, or owed for an
  ordinary exercise).

### Invitees

`applydesk/invitees.py` lists the people a Form invites (`exercise.eligibility`
`invitation`, shown as *Invitees*). `add` and `remove` flush and audit
(`invitee.added`, `invitee.removed`); a person is listed once
(`uq_invitee_pair`), and removing then adding revives the same row. `import_csv`
reads with `candidates.read_csv`, with the route's directory `lookup`. The list is kept as each change is made, not by
Process's save, through `GET …/invitees/search` and `POST …/invitees`. An
archived, closed or deleted exercise refuses every change. `timeline_checks` warns when
the Form is for invitees and none is listed.

The list has a page, the Invitees tab (`…/invitees`, segment AD2N), in the
Setup row after Process while `tab_shown` holds: *Invitees* saved and no
Create dossiers on the timeline. `web.exercise_nav` drops the tab otherwise;
the route answers either way. Process and Invitees draw their lists with one macro
(`_process_cards.html` `people_list`), Process, Invitees and the Dossiers
page's *Add people* row share one script
(`templates/applydesk/operator/_people_list_js.html`), keyed by
`data-cand-kind`; Process shows a count line and a link in place of the
table.

### Candidates

`applydesk/candidates.py` keeps Create dossiers' entries, one dossier each; a
person may hold several, as many as are added (*Max dossiers per person* is the
Form's alone). `add` titles an entry *Dossier n* after the ones the person
holds unless a title is given; `add_many` adds a count of them (Add's
*Dossiers per person*, 1 to 20). `add` and `remove` flush and audit; removing
sets `removed_at` and retires the entry's dossier, and adding the person again
is a new entry. `add` takes the entry's `fields` when a CSV gives them. An
archived, closed or deleted exercise refuses every change. Its CSV is
`dossier_upload`'s, below.

### Dossier fields

`applydesk/dossier_fields.py` keeps the `dossier_field` table, and
`applydesk/dossier_upload.py` reads the CSV that fills `candidate.fields`.
Fields are saved by Process's *Save* (`process_save.dossier_field_list`,
`dossier_fields.save_for`), in its transaction and under the exercise's lock,
and by no other route.

- **Keys.** `save` keeps the key a sent field carries when that key is live,
  else mints `d<n>` past every key the exercise has held, retired ones
  included, and never reuses one; a live field not sent is retired. A rename
  keeps the key, so a rule or a Form question naming it follows. More than
  `MAX_FIELDS` (40) is refused.
- **Shape.** Refused with `Refused` and its `key`: no label; a label past
  200 characters or one of *Email*, *Name* and *Title* (any case); two fields
  of one label (any case); a type outside String, Integer, Decimal and List; a
  List with no options; a bound that is not a number or a minimum above its
  maximum. A String takes a maximum length alone.
- **Fixed.** Once the *Create dossiers* stage is published (`fixed`) a save
  that changes any field is refused. The fields are fixed only while the stage
  is published both before and after the save: a save that reverts it to
  draft may change them, so Process saves them before the stages while the
  stage is unpublished, and after them otherwise, then checks the rules
  again (`process_store.recheck_rules`) against the fields it left.
- **In use.** A field whose live entries hold a value refuses a type change
  and any change that would break a held value (narrowed options, a tighter
  bound or length), naming one (`key` `in_use`). A blank is not held, so
  widening and *Required* stay open.
- **Values** are checked by the Form's own rules (`submissions.problem`,
  through `check`).
- **A Form question's link.** `fits` is the same type and, for a List, the
  same options in any order and the same choose one or any;
  `prefill_problems` names a link to a field no longer kept, one not of the
  question's type and a *Show only* question that is *Required*.
  `form_store.save` refuses the first of them (`key` `prefill`), and
  `locks.publish_problems` names them when the Form's stage is published.
- **The upload.** `dossier_upload.apply` locks the exercise, binds the
  directory's people (`directory_check.bind`), then reads the whole file
  against the live entries before writing anything. A row matches the live
  entry of the person it names, by address or sign-in name, with its title
  (case ignored); an address the directory resolves names that account's
  person first. Of several live entries of one title, each row takes one in
  turn. *Replace* removes each live entry no row took, through
  `candidates.remove`. An unmatched row adds an entry as `csv`, to the person
  the reader named, else a pending one (`people.pending`), and dossiers are
  minted once for the file (`dossiers.sync_candidates`). `preview` runs
  `apply` as *Replace* in a savepoint and rolls it back, so its counts and bad
  rows are the upload's own. Any bad row refuses the file with `BadRows`,
  nothing written.
- **Readers.** `by_dossier` reads each live Create dossiers dossier's values
  by Dossier ID; `rule_values` is `rule_view` of each over the live fields
  alone (a retired field's values stay stored and unread), the values a rule's
  form-answer condition reads. `sample_data.rule_lists(exercise_id, fields)`
  is what that condition may read: the form's choose-one List questions
  (`list_questions`), then the dossier's choose-one List fields, keyed `d<n>`;
  `fields` are those a caller's own session holds, so a save checks the fields
  it is saving. Extract's `application_header` and `applications` add a
  column per field (`extract`).
- **A later Form's application** (segment AD4F). `sample_data.Application`
  carries `for_dossier`, the Dossier ID it is for ("" once retired, None for a
  first Form's), and `stages.plan_of` puts it on that dossier's row as
  `Dossier.later` (`applications.by_dossier`: its live one, else the latest
  withdrawn), never as a row of its own. The row's key stays the Dossier ID,
  which its cells, pairs and handoff go by. Readers of answers take
  `Dossier.answered`: the application that made the dossier, or a submitted
  later one. `stages.row_of` finds a row by either's ID.

### Visibility

`applydesk/visibility.py` keeps `visibility`, `view_item` and `view_mode`; the
ceilings sit on `form_card.ceiling` and `dossier_field.ceiling`. Migration
`applydesk/alembic/versions/ad2v1_views.py`, revision `ad2v1views` after
`ad4e2formcardkeptas`, creates the tables and the ceilings;
`applydesk/alembic/versions/ad2v2_shown_retired.py`, revision
`ad2v2shownretired`, copies each never-saved exercise's *Shown to evaluators*
questions (retired ones too, less any a published version kept from
evaluators) into `view_item` rows under `*`, then drops `form_card.shown` and
`dossier_field.shown`. A sample's seed is stored by `seed_sample`; a new
exercise starts with an empty seed.

- **Save.** `POST …/visibility` (`routes_operator.exercise_visibility_save`)
  sends the whole grid with the revision the page opened at; `save` locks the
  exercise (`panels_store.lock`), refuses a stale revision, an archived or
  closed exercise, an unknown mode or ceiling, a cell the page does not offer and a
  cell its item's ceiling bars, and a ceiling on a question the Form never
  saved. A view on *Continue* keeps no items of its own. It replaces every
  `view_item` and `view_mode` row and raises `visibility.revision`.
- **Reads.** A stored item is read against the live grid, so one removed, or
  moved to at or after its view, leaves it. A ceiling bounds every read
  (`gate_view`, `current`).
- **Audit.** `exercise.visibility_saved`: a counts envelope (`items`,
  `ceilings`, `modes`) and `context.revision`. `exercise.visibility_seeded`:
  a counts envelope (`items`), written once when a seed is stored.

### Dossiers

`applydesk/dossiers.py` keeps the `dossier` table. `sync_candidates` mints a
dossier for each live entry without one, in the exercise's and applications'
ID namespace, when Create dossiers is the first stage's item (`feeds_gates`)
and a stage is published: at publish (Process's save) and on each add. The
seed records the samples' dossiers by the IDs they carry
(`record_samples`). `stages.plan_of` reads them as `stages.Row`s whose
`Dossier` view carries the ID, the person's name and address and its
application or None; Dossiers' grid, gate pages, Extract, rules and the handoff
read that view. `hand_rows` gives the Dossiers page the entries to draw as
rows, and `verified_emails` the addresses it shows as a pill: a bound
applicant's or entry's, unless a pending person on the exercise shares it. `for_application` makes a
submission's dossier at submit where the Form is the first item, and keeps one
already held. Dossier events are `dossier.seeded`, `dossier.created` (a
submission's), `dossier.minted` (counts) and
`dossier.retired` (`refs.dossier_id`).

`timeline_checks.check` (errors block publishing the first stage through
`locks.publish_problems`; both show on the Outline) holds the rules for the
first item: the first stage holds a Form or Create dossiers; Create dossiers
only first (`POPULATE_NOT_FIRST`). `stages.problems`, which a save enforces
(`Refused`), holds the shape: a stage holds one item or gates, one Form stage,
one Create dossiers stage, and no gate or outcome in the first stage
(`FIRST_HOLDS_COLUMNS`); a blank first stage saves and is left to
`NO_FIRST_ITEM` at publishing.

### Binding

A signed-in identity is bound by (tenant, object ID); an identity with no
tenant or object ID cannot be bound and has no person.

- `resolve`: the bound person; else the one pending person whose `email_key`
  matches the UPN, then the mail, who is bound and audited; else a new bound
  person. Once bound, email is a snapshot and nothing matches on it again.
  Only a pending person is ever matched by address.
  A bound person with no `first_signed_in_at` has it stamped once, by a
  conditional update so two first requests agree, and audited
  (`person.signed_in`) by whoever stamped it.
- Two different pending people matching (one by UPN, one by mail) fail
  closed: neither is bound, and a new bound person is made without their
  access, for the super-admin to settle.
- `from_directory` stores a directory find bound (the searcher's tenant, the
  find's object ID); an existing bound row is reused and a matching pending
  one bound. `pending` makes or reuses a pending person for an address the
  directory did not find.
- A binding is a conditional update or a savepointed insert, retried a few
  times when another request took the row first.

### Operators

- An Admin or the platform super-admin keeps the allowlist (`admit`, `revoke`). Only
  an allowlisted person may make an exercise, be added to one or own one; the
  super-admin needs no allowlisting but needs a person row, so one whose
  sign-in cannot be bound cannot make an exercise.
- Every check re-reads the allowlist row, so a revoke another request
  committed counts. A check a change rests on (an add, a handover, making an
  exercise) reads it `FOR SHARE`, so a revoke committing meanwhile waits for
  the change. Revoking ends access at once and keeps the grants. Admit and
  revoke are conditional updates: of two at once, one changes the row and is
  audited, the other is refused.
- Each change to an exercise's operators takes the exercise's row lock,
  checks fresh rows, and restates its rule in a conditional update; the loser
  of two concurrent changes is refused. A change and its audit event share
  one transaction. A route binds the actor (`people.resolve`) and commits
  before taking the lock, so no person row is held while it waits.
- A route reports a lost race (`db.lost_a_race`) as a concurrent change, not
  an error; any other integrity or operational error propagates.
- Making an exercise makes its Owner's grant in the same transaction. An
  exercise always has at least one current Owner; adopting adds one, and a
  handover clears the handing-over Owner's flag before setting the new one's.

### Audit

`write_event` takes one payload envelope (`changes`, `snapshot`, `counts` or
`set_changes`) and any of `reason`, `refs` (integer values, keys ending in
`_id`) and `context` (scalars). Each event type's allowed keys are in
`EVENT_SCHEMAS`: a new emitter registers its type there. Under pytest a
detail that breaks its schema raises; otherwise the row is written and the
breach logged by name. The detail names an exercise by its public ID.

Events: `person.created`, `person.bound`, `person.signed_in`, `person.admitted`,
`person.revoked`, `exercise.created`, `exercise.operator_added`,
`exercise.operator_removed`, `exercise.ownership_handed_over`,
`exercise.owner_added`, `exercise.owner_demoted` (`context.stepped_down`),
`exercise.operator_left`, `exercise.adopted`, `person.promoted`, `person.demoted`,
`exercise.settings_recorded` (a snapshot), `exercise.details_changed` (a
changes envelope and the new `revision`, from Details' *Lock* and the Lobby's
*Save* and tag actions), `exercise.archived`
(`counts.pictures_deleted` when any were), `exercise.restored`,
`exercise.closed` (`counts.outstanding`, and the `reason` when anything was),
`exercise.reopened`, `exercise.change_noted` (a changes envelope naming the
kind, "Changes for applicants"), `exercise.file_downloaded` (`counts.rows`;
`context`: `file`, `named` (applicants are), and a ZIP's `carries` or a gate
file's `gate`),
`exercise.deleted` (`counts.pictures_deleted` likewise) and `exercise.duplicated` (`refs.source_exercise_id`),
`exercise.process_saved` (a counts envelope: stages, gates and outcomes kept
and `retired`; `context.revision`), `exercise.stage_reverted` (`reason`,
`refs.stage_id`), `exercise.form_opened`, `exercise.form_closed`,
`exercise.form_reopened`,
`exercise.panels_saved` (a counts envelope: panels and people kept and
`retired`; `context.revision`), `exercise.form_saved` (a counts envelope:
`cards`, `fields`, `retired`; `context.revision`), `exercise.form_frozen`
(a counts envelope: `cards`, `fields`; `refs.form_version_id`; `context`:
`version`, `revision`), `application.started`, `application.saved` and
`application.submitted`, `application.withdrawn` and
`application.returned_to_draft` ("Applications"), `application.photo_kept` and
`application.photo_removed` ("Photo answers"), `dossier.viewed` ("Evaluators'
dossiers"), `exercise.email_saved`
(`context`: `item`, `audience`, `version`, `written`), `exercise.emails_sent` (a counts envelope, one a pass and exercise, by how each ended; no actor), `exercise.emails_retried` (a counts envelope: `emails`), `exercise.changes_told` (a counts envelope: `changes`, `emails`), `exercise.changes_dismissed` (a counts envelope: `changes`), `candidate.added` (`refs.person_id`, `refs.candidate_id`, `context.via`), `candidate.removed`
(`refs.person_id`, `refs.candidate_id`), `candidate.fields_written` (a counts envelope, `changed`; `refs.application_id`, `refs.candidate_id`; `context.fields`, the keys, never a value), `exercise.dossiers_per_person_set` (a changes envelope), `invitee.added` (`refs.person_id`, `context.via`) and `invitee.removed`
(`refs.person_id`), `candidate.imported` (a counts envelope: `added`, `changed`, `already` (matched entries left as they were), `removed`, `bad` (always 0: a bad row refuses the
file) and the directory's `directory_*` counts; `context.mode`, `upsert` or `replace`, and `context.directory_unchecked` when any address went unchecked), `invitee.imported` (a counts
envelope: `added`, `already`, `bad` and the directory's `directory_*` counts;
`context.directory_unchecked` when any address went unchecked), `dossier_field.saved` (a counts envelope: `added`, `changed`, `retired`; written when a save changed anything), `exercise.visibility_saved` and `exercise.visibility_seeded` ("Visibility") and
`exercise.directory_rechecked` (the directory's counts, `directory_held`
when any; `context.list`: `candidates`, `invitees` or `panels`),
`gate.seeded`, `gate.set_up`, `gate.sent`, `gate.refused`, `gate.pulled` and
`gate.concluded` ("Review Robin"), `exercise.timeline_posted` (`counts.emails`; `refs.timeline_entry_id`; `context`: `audience`, `on_day`), `exercise.timeline_taken_down` (`refs.timeline_entry_id`), `gate.evaluators_emailed` (`counts.emails`; `refs.gate_id`; `context`: `gate`, `kind`), `application.seeded` ("The seed"),
`dossier.seeded`, `dossier.created`, `dossier.minted` and `dossier.retired`
("Dossiers"), `cell.seeded` and `cell.saved` ("Cells"), and `pair.seeded`,
`pair.reconciled` and `pair.edited` ("Pairs"). A directory find is audited to the searcher, not the
person found.

### The seed

There are two seeds (segment AD2X). **Localhost's**, `python -m
applydesk.seed`, builds the scenario exercises (`local_seed.py`), each
through the pages' own requests as Local Operator:

- **Scenario 1, an open application form**: the Form published, its
  window opened ten days before the run and closing 30 days after it,
  two panels of its own (Local Operator on one), and six directory
  people's applications, four submitted and two drafts, each applicant
  bound as their sign-in would bind them, and each submitted one holding
  its dossier as a submit gives it. The second fake account's is
  the first, submitted (`cordware/spec/identity.md` "The second fake
  account"); that account sits on no panel.
- **Scenario 2, Create dossiers**: two dossiers per person for five
  people, Local Operator among them, entered as the page's CSV, and two
  panels of its own.
- **Scenario 3, a Form after Create dossiers** (`later_form`): dossier fields,
  two dossiers each for three people, Local Operator among them, and a
  published Form drawing on the fields, open for 30 days; no applications.
- **Scenario 4, results** (`results_out`, segment AD7A): a closed Form with
  scenario 1's six people, then two published outcomes decided by hand that
  email nobody. The first is released, its text to the second fake account;
  the second waits to open at 09:00 a week from the run and reaches
  evaluators too.
- **Scenario 5, emails** (`emails`, segment AD7B): an open Form with scenario
  1's six people that emails a receipt, a reminder (due three hours before the
  run) and its *Selection*; and one milestone, emailed to the six. They go
  once `APPLYDESK_MAIL_CLOCK_SECONDS` is set, to the local stand-in.

**The tests'**, `seed()` (and the CLI's `--samples`), loads the sample
exercises, as below. `--owner EMAIL` goes with `--samples` only.

`seed()` is idempotent and refused unless `APP_ENV=local`.
It goes through `people` and `operators`, so its rows are matched and
audited as any others: it binds Cordware's fake identity (or, with
`--owner EMAIL`, leaves that address pending), admits the person as the
platform (`Actor(platform=True)`, the one actor with every exercise), and
makes each sample exercise's row with them its Owner. It records each
sample's applications (`applications.record_samples`, each once, in their
order), the applicant of each the pending person of their address
(`people.pending_many`), with `form_revision` set on a submitted one and `form_version_id` naming the form's current version where one is published; the
event is `application.seeded` (`counts.added`). It then records each submitted
or withdrawn sample application's dossier (`dossiers.record_samples`, the ID
the sample carries, `dossier.seeded`). Tests seed through the same
function.

## Import boundaries

Read from the source by `cordware/tests/test_import_boundary.py`, at any
depth and including literal dynamic imports.

- `applydesk` imports none of `app` (Review Robin), `residentialapps` and
  `utilityapps`, and none of them imports it. It may import `cordware`,
  never `cordware.main`, except in `applydesk/tests/`, which builds the
  host.
- `cordware` imports it only through the registry's factory string.
- Shared conventions with Review Robin, such as the public-ID alphabet,
  are copied, not imported.

## Packaging, tests and CI

- `pyproject.toml` lists `applydesk*` in `packages.find`, `applydesk/tests`
  in pytest's `testpaths`, and `applydesk` in pyright's strict include,
  with a relaxed execution environment for `applydesk/tests`, as each
  application's tests have.
- Both CI workflows' unit shards run `applydesk/tests`. In `ci-postgres.yml` they run against Postgres: each worker's database is derived from `TEST_DATABASE_URL` as `rrw_ad` and `rrw_ad_gw0` on (`applydesk/tests/conftest.py`), and `applydesk/tests/test_postgres_locks.py` exercises the row locks, which SQLite cannot show; `applydesk/tests/test_close_race.py` sends each post route that changes an exercise a post during a close, and fails on a route it neither races nor gives a reason for. `ci-postgres.yml` also round-trips Apply Desk's history (`upgrade head`, `downgrade base`, `upgrade head`, `check`) on Postgres, beside RRW's and Utilities', sharing the database through its own version table.
- `tools/ci_lanes.py` lists `applydesk/` in `APP_DIRS`: its `docs/`,
  `guide/`, `spec/` and `README.md` are prose, and a change to its code alone
  runs the `applydesk` lane: its own tests, the host's, the prose lane's and
  any other that imports it or reads its folder, and on Postgres its
  migrations and tests (`postgres (applydesk)`).
