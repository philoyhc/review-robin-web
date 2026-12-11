# applydesk/

Apply Desk: applications, assessment through Review Robin, and applicant
communication, mounted under Cordware at `/applydesk`. Segments AD1 to
AD1K built every page of its URL map as a working scaffold on sample data;
the AD2 series moves it into its own database, segment by segment (AD2B:
an exercise's settings, Details and the Operator Lobby). Rulings and the MVP
roadmap are in `guide/todo_master.md`.

**On localhost** (segments AD2A and AD2X, ruling 74), from the repository
root with the virtualenv active and `APP_ENV=local`, `ALLOW_FAKE_AUTH=true`
in `.env`, build Apply Desk's database (a SQLite file, `applydesk.db`,
unless `APPLYDESK_DATABASE_URL` says otherwise) and seed it:

```bash
alembic -c applydesk/alembic.ini upgrade head
python -m applydesk.seed
```

The seed builds the scenario exercises (`local_seed.py`) as Local Operator,
by posting what the pages post:

- **Community Project Grant 2027**: a published Form, opened 10 days before
  the seeding and open for 30 days after it, that anyone signed in may apply to; six applications, four
  submitted and two drafts, answering the form's version 1 (their answers are
  derived; an applicant's own are stored, AD4C). Its form ends with a photo
  shown to evaluators and a document scan, *Proof of residence*, kept from
  them (AD4E).
- **Peer Mentor Nominations 2027**: *Create dossiers* alone, two dossiers a
  person; five people, Local Operator among them, ten dossiers in all.
- Each has two panels, *Readers* (Local Operator among them) and *Mentors*.

New capabilities add a scenario as they land. The tests keep the sample
exercises (`seed.seed()`); `--samples` loads those instead.

**Who sees what** (segment AD2V's browser check): `--samples --visibility`
also saves the RA sample's (`wa9juxbc2t`) views and releases its
*Shortlisting* to reviewers, and keeps its form as Form would, so a
question takes a ceiling. Its Visibility page then holds a saved grid;
*Aisha Bello* (`aisha.bello@example.edu`, application `m3qx8vkt2n`) reads
*From the evaluation* on her application; *Divya Petrova*, the second fake
account, a past evaluator at *Peer review*, reopens dossier `p3bd7kq2wx`
with *From earlier stages*. Sign in as Aisha by setting `FAKE_AUTH_EMAIL`,
`FAKE_AUTH_NAME`, `FAKE_AUTH_PRINCIPAL_ID` and `FAKE_AUTH_SUPER_ADMIN=false`,
then restart; the principal is the one her address derives, as the local
directory's, `103802ba-8d22-5413-ac0c-562e842231dc` (any other is refused
once she is bound).

Flags: `--reset` empties Apply Desk's local database first (its own tables
only), and `--blank N` adds N blank drafts Owned by the same person, as *New
exercise* makes them. The open form's window starts at the seeding, so
re-seed after a month with:

```bash
python -m applydesk.seed --reset
```

The seed is idempotent (a scenario already there is left alone) and refuses
to run unless `APP_ENV=local` with fake auth on. An operator's pages answer
the platform super-admin, or someone on the operator allowlist who operates
the exercise, and 404 otherwise (`gate.py`). With `FAKE_AUTH_SUPER_ADMIN=false`
the fake identity is an ordinary operator, the Owner the seed made it. A run
that fails part-way is refused next time, not skipped: `--reset` rebuilds.

**Two identities.** The account menu's *Switch to …* flips between Local
Operator and a second fake account, Divya Petrova (`FAKE_AUTH_ALT_*`), a plain
applicant who applied to the open form: Review Robin and the landing page
offer it too. Only on a local run with fake auth on.

The local people search finds Cordware's fake accounts and the 48 people of
`local_directory.py`, each with a name and an address
(`directory.for_request`).

| Path | Holds |
|---|---|
| `main.py`, `routes_*.py`, `lookups.py` | The factory, `/health`, the pages (the super-admin's operator list among them, AD2A), and the path lookups they share |
| `gate.py`, `ids.py`, `web.py`, `sample_data.py` | Who reaches the pages (operators by their grants, AD2A), public IDs, templates and chrome, sample data |
| `stages.py`, `workflow.py`, `locks.py` | Stages, gates, outcomes and rules; each item's state, the status row and emails owed; what a published stage fixes |
| `timeline.py`, `home_ops.py` | The timeline Home and the applicant's page share; Home's operator part |
| `extract.py`, `paging.py` | Extract data's files; a long table's pages and sort |
| `db.py`, `models.py`, `alembic.ini`, `alembic/`, `seed.py` | Apply Desk's own database, `applydesk` (segment AD2A): engine and session from `APPLYDESK_DATABASE_URL`, its tables, its migration history and the localhost seed |
| `templates/applydesk/` | Templates; `base.html` carries the favicon and the bar |
| `tests/` | Apply Desk's tests, with a host harness (`tests/_host.py`) |
| `docs/applydesk_functional_spec_v0.6b_agent_handoff.md` | The functional baseline (v0.6b, 2 November 2026); where a ruling in `guide/todo_master.md` differs, the ruling wins |
| `docs/data_and_visibility_model.md` | Draft of an eventual spec (2026-11-21): the store, the dossier and extraction, and who sees each dossier item; the related rulings gathered, with open questions |
| `docs/photo_field_design.md`, `docs/photo_field/` | The applicant photo field's design and mock-ups (2026-11-12), from Utilities' photo proof of concept; in the MVP since ruling 12, built on Form with a ratio per question |
| `docs/chrome/` | Mock-ups of the exercise chrome (2026-11-13), for segment AD1D; its Workflow card was removed on 2026-11-15 |
| `docs/home/` | Mock-ups of Exercise Home (2026-11-17), for segment AD1I: the timeline horizontal (v1, Details locked and unlocked), vertical (v2, desktop and phone) and equal-width (v3, three and five stages and a phone, the one built), and the operator's part below or beside it (v4) |
| `docs/me_lobby/` | Mock-ups of the User Lobby (2026-11-29), for segment AD4H: Exercise, Current stage and My participation, desktop and phone, and the empty state (v1, approved; its evaluator pills wait on AD5) |
| `docs/process_stages/` | Mock-up of Process with one item per stage (2026-11-29), for segment AD2Z: stages as cards, gates running together with one open at a time, *+Stage* by kind, a new stage opening where the last ends (v1, approved); v3 (2026-11-30, approved with tabs): a *Kind* dropdown per stage, single-item stages flat and named by their stage, a group of gates as tabs; v5 and v6 (2026-11-30, approved): every box on thirds, Publish stage at the card's foot, a gate's settings in five sub-cards |
| `docs/extract/` | Mock-ups of Extract data (2026-11-18), for segment AD1J: download cards after Review Robin's, desktop and phone (v1) |
| `spec/applications.md` | Apply Desk as the host sees it: registry entry, health, running alone, the URL map, and each page's contract |
| `spec/permissions.md` | Accounts and permissions, the target contract (2026-11-22): workspace roles (Operator, Admin, super-admin), an exercise's Owners and operators, participants, what each may do, guards and audit; each part marked built or to build |
| `spec/architecture.md` | Package layout, import boundaries, packaging, tests and CI |
| `guide/todo_master.md` | Rulings, the MVP roadmap and open decisions |
| `guide/ad2_series.md` | The AD2 series: what every AD2 segment holds to (its own database, checkable on localhost) and the segments AD2A–AD2G in order, each with the findings it takes |
| `guide/segment_AD1U_ui_adjustments.md` | AD1U: a standing segment for small UI adjustments the author asks for, each an item closing on its own; Item 1, Admin's pages take the operator pages' layout |
| `guide/ad4_series.md` | The AD4 series, the applicant's side (2026-11-28): what every AD4 segment holds to, the series' rulings (a submission writes its dossier at submit; a withdrawn one frees a place; each application a new record) and AD4A–AD4F in order |
| `guide/segment_AD4D_dossiers_and_withdrawing.md` | AD4D: a submission makes its dossier; *Max dossiers per person* held at submit and at start, race-safe; *Withdraw*, and the operator's *Return to draft*, until a gate holding the dossier completes (ruling 49) |
| `guide/segment_AD4E_photo_answer.md` | AD4E: the Form's photo question answered, framed in the browser and kept as a JPEG; *Kept as* *Photo* (600 px) or *Document* (1754 px, a readable A4 page); read back only by the applicant, the operators and evaluators shown it |
| `guide/segment_AD2V_dossier_visibility.md` | AD2V: ruling 79 built: a Visibility page setting what each gate's evaluators see of a dossier, what each outcome opens to candidates and past evaluators, each field's ceiling, and the flag for an item no view shows |
| `guide/segment_AD5_evaluator_dossiers.md` | AD5: an evaluator paired at a gate opens the dossiers they review, from Review Robin's `ProfileLink` or a *Dossiers to review* card on their `/me` exercise page, from the gate's send until its results are in; operators open every dossier; each evaluator view audited |
| `guide/segment_AD6_review_robin_handoff.md` | AD6: a gate's Review Robin steps made real from the operator's browser (prepare on the server, send from the browser, record the answer), pulls reading Review Robin's status, and *Pull final results* writing each result's derived value to Dossiers |
| `guide/segment_AD4F_later_form.md` | AD4F: a Form after *Create dossiers* writes to the dossiers made; the applicant picks which at *Start*; *From the dossier* drawn into the form and written back at submit; Dossiers, Extract and the `/me` dossier page read the linked application |
| `guide/segment_AD2X_local_seed.md` | AD2X: the localhost seed as scenario exercises built through the services (an open form with applications; Create dossiers with ten dossiers; two panels each), the local directory a fixed list, and switching between two identities on localhost; the samples stay as test fixtures |
| `guide/segment_AD2T_gate_lifecycle.md` | AD2T: a gate's Review Robin life in the database: its state with when each step happened, `gate_transfer` keeping what each send sent, progress counted from a pull, the card's steps saved on the server against a simulated Review Robin until AD6 |
| `guide/things_to_check_in_browser.md` | **Browser checks owed** on merged changes, one section per change, each row ticked and the section deleted once checked (2026-11-22, AD1R and AD1S's moved in from `guide/todo_master.md`) |
| `guide/ad2_deferred_findings.md` | The 2026-11-18 assessment's rows that wait on AD2's persistence and identity (28 rows, moved 2026-11-21); AD2's plan absorbs, rules or drops each |
| `guide/ad3_plus_deferred_findings.md` | The 2026-11-18 assessment's rows that wait on a stage after AD2: Layer B, AD3's lifecycle, AD4's dossier parts and AD7 (6 rows, moved 2026-11-21) |
| `guide/removed_help_lines.md` | A running tab of help lines taken off the pages: what each told the reader, kept until the author decides how such help is shown |
| `guide/archive/README.md` | Closed segment plans (AD2N the latest) and worked findings registers (the 2026-11-18 assessment's among them): AD1 (the package and URL map), AD1B (the Form page), AD1C (Dossiers), AD1D (the exercise's chrome), AD1E (Process), AD1F (Gates and Panels), AD1G (Evaluators and Evaluations), AD1H (the RA model exercise), AD1I (Exercise Home), AD1J (Extract data), AD1K (a status per stage, and what locks) |
