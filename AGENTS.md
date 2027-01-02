# CLAUDE.md / AGENTS.md

Guidance for Claude Code (claude.ai/code), OpenAI Codex, Cursor, and any
other AI coding agent working in this repository.

> **`AGENTS.md` and `CLAUDE.md` are byte-identical twins.** Edit one,
> then run `cp CLAUDE.md AGENTS.md` (or the reverse) before committing.
> `tests/unit/test_doc_references.py` fails if they diverge.

## Project conventions

- Use Python 3.12+.
- Use FastAPI for the backend.
- Use Pydantic for request/response schemas.
- Use SQLAlchemy 2.x declarative style with `Mapped[]` and `mapped_column`.
  Do not import from `sqlalchemy.dialects.postgresql` in `app/db/models/` —
  Postgres-specific column types are deferred infrastructure (`guide/deferred_consolidated.md`).
- Keep route handlers thin.
- Put business logic in service modules.
- Add or update tests for every behavior change.
- Prefer explicit types and clear names.
- Do not introduce a full frontend framework unless explicitly requested.
- When working on a page, migrate its inline-styled buttons to the
  canonical `.btn` roles in `spec/ui_elements.md` §6 (Primary / Secondary /
  Destructive [outline red] / Outline-amber [serious but recoverable] /
  Toggle). If a button fits none of them, ask; don't invent a role. The
  retired names are checked in `spec/` and `docs/` prose by
  `tests/unit/test_doc_conventions.py`; the migration itself is not.
- Do not implement Microsoft authentication in app code unless
  explicitly requested; assume Azure App Service Easy Auth will provide
  authenticated identity headers in deployed environments.
- **US spelling in new prose** (*color*, *behavior*, *anonymized*).
  Existing prose is left alone: fix a form only when editing that line,
  never as a sweep; deliberately, no test enforces this. Never rename
  identifiers, filenames, DB columns or shipped labels for spelling.
  **Where prose names a control, quote the control** (the visibility modes
  are `Anonymized` / `Summarized`, `app/services/visibility_policies.py`).
- Keep changes small and PR-sized.

## Working approach

Land changes as small, reviewable slices. The natural unit is one
coherent feature step — a migration + its seed code, a service helper
set + the routes that call it, a template refactor + its tests — sized
so a reviewer can model the full contract in one sitting.

When a segment plan in `guide/` calls out internal slices, land them in
order across multiple PRs rather than collapsing them; use the plan's
"land X first as a self-contained Y" risk notes as the cut points. Don't
bundle independent changes (e.g. an unrelated bug fix) into the same PR.

**Do what was asked, and check it once.** List other work worth doing at
the end and leave it alone. Don't re-run tests that already passed on the
same tree, and don't benchmark or compare old against new, unless asked
or a gate below requires it. A bug that is hard to reproduce, or a change
to migrations, auth or deployment, gets as much checking as it needs.
Judge each Codex, `diff-reviewer` and `spec-writer` finding on its
merits: fix it, or say why not; another agent's objection is not a ruling.

**Merge your own PRs without asking** once all of these hold on the head
commit: every CI job that applies has passed, Codex has reviewed it with no
valid finding left unfixed, any `diff-reviewer` or `spec-writer` pass owed
is done, and there are no conflicts or unresolved comments. Then tell the
author in one line. Ask first when the PR:

- touches migrations (`alembic/`, a package's chain), `app/db/`, auth, or
  deployment and CI configuration;
- deletes or overwrites data, or could expose personal data or credentials;
- changes this rule, `constitution.md`, or anything the author has not yet
  decided;
- needs a check only the author can do, such as layout or in-browser
  behavior;
- was opened by someone else.

**"Build it" covers the whole build.** Told to build a plan, an item or a
set of slices, follow the `babysit-merge` skill: keep merging each PR as its
gates pass, Codex included, and pause only for rulings. Migrations, auth or
deployment changes that the plan covers don't pause it, and browser checks
follow the run; the other kinds above still do.

"Don't merge" or "wait" wins. This covers merging only: a segment close, a
release or an import is still the author's call.

**Consequential UI lands scaffold-first.** When a change adds a new
page, a new card, or a new navigation affordance, land the scaffold as
its own reviewable slice before wiring any behavior: the nav / button
plus the page with every card as a static placeholder — real copy and
layout, inert controls. Iterate the page shape on that placeholder, then
wire each card / action in follow-up slices.

**Write the `guide/` artefact shorter than feels complete.** A plan, a
sweep record or a findings register is read under pressure by someone
checking one thing. Budgets: a segment plan under ~250 lines, an item
under ~120, one line per file in a sweep record. `## Status` and
answered open questions **compact at close** rather than accumulating
(the `segment-plan` skill, "Revising a plan" and "Closing a segment"
step 4). Say it once, in the section that owns it; keep the conclusion
and the command that proves it, not the search that found it; cite a
section rather than reproducing it.

## Common commands

Run all of these from the repository root with the project virtualenv activated (`pip install -e .[dev]` once).

```bash
pytest                                   # full suite (SQLite; takes minutes, use -n auto)
pytest tests/integration/test_X.py       # one file
pytest tests/integration/test_X.py::test_name   # one test
pytest -k "expression"                   # match by name
ruff check .                             # lint (configured in pyproject.toml)
ruff format --check .                    # formatting (ruff format . fixes it)
pyright                                  # type check: strict on app code, tests relaxed (venv active)

alembic upgrade head                     # apply migrations to local SQLite (./review_robin_web.db)
alembic downgrade -1                     # roll back one
alembic revision --autogenerate -m "..." # after editing models — ALWAYS hand-review the file

uvicorn cordware.main:app --reload       # local dev server; RRW at http://127.0.0.1:8000/reviewrobin/
```

Pyright honours no `# type: ignore`: to silence a rule on one line, write `# pyright: ignore[<rule>]  -- <reason>`, and prefer fixing the type. An ignore or a `# noqa` that silences nothing is an error.

`pytest` collection imports `app/`; outside the venv, prefix `PYTHONPATH=.`. Tests use an in-memory SQLite built from the ORM metadata (`tests/conftest.py`), so they never run the migrations: CI's `ci-postgres` job round-trips RRW's chain on every PR in the `rrw` or `full` lane, and a package's own chain in its lane.

**Migration portability matters.** Migrations must run on SQLite and Postgres 16, in both directions: `ci-postgres` runs `alembic upgrade head`, then `downgrade base` and `upgrade head` again. SQLite hides these Postgres failures:

- `BOOLEAN DEFAULT 1`: use `sa.true()` / `sa.false()`.
- `WHERE bool_col = 1`: use `IS TRUE`.
- FKs at `DROP TABLE`: drop them explicitly first, or recreate them on downgrade.
- Index / FK names that differ between upgrade and downgrade: use the *original* names, so downgrades further back can drop them.

Local auth shortcut: set `ALLOW_FAKE_AUTH=true` plus `FAKE_AUTH_EMAIL`/`FAKE_AUTH_NAME` in `.env` (Cordware's settings, `cordware/settings.py`). In deployed environments Azure Easy Auth supplies the identity headers, and the host refuses to start with this flag on outside `APP_ENV=local`.

## Architecture at a glance

A server-rendered FastAPI + Jinja monolith with a strict three-layer
split, plus a fourth seam. `spec/architecture.md` carries the layering
in full, including the per-package module map; the rules that bind
every change are:

1. **Route handlers** (`app/web/routes_*.py`, plus the
   `app/web/routes_operator/` and `app/web/routes_reviewer/` packages)
   parse the request, resolve identity via dependencies, and call
   services. **No business rules** — a scoped entity lookup that
   resolves a path parameter is fine and common; a floor, a quota, a
   cascade, or a multi-row computation that a service or a view would
   otherwise own is not (`spec/architecture.md` "Three-layer split").
   New operator routes belong in
   their feature-area sub-module; slices import only from `_shared.py`
   and from outside the package — **no slice-to-slice imports**.
2. **Service modules** (`app/services/`) hold all business logic. Routes
   import these; templates never do.
3. **Models** (`app/db/models/`) are SQLAlchemy 2.x declarative
   (`Mapped[]` / `mapped_column`). **No `sqlalchemy.dialects.postgresql`
   imports here** — Postgres-specific column types are deferred
   infrastructure (`guide/deferred_consolidated.md`).
4. **`app/web/views/`** — the fourth seam — holds view-shape adapters — anything between a
   business rule and markup (e.g. computing a status label from
   instrument state) lives here, not in a service or a template.

### Audit events

Every mutating service writes an `audit_events` row via
`app.services.audit.write_event(...)`. The `detail` JSON follows the
canonical envelope schema documented in `spec/architecture.md`
"Audit-event detail schema" — pick exactly one payload envelope
(`audit.changes(...)` / `.snapshot(...)` / `.counts(...)` /
`.set_changes(...)`), pass `session=` for top-level identity slots,
and use the orthogonal slots (`reason=` / `refs=` / `context=`) for
event-triggering cause / cross-entity int PKs / descriptive scalars.
A per-event-type allowlist in `EVENT_SCHEMAS` validates each emit
on write — strict mode in tests fails any drift; production mode
logs and writes through. **When you add a new emitter, register its
event_type in `EVENT_SCHEMAS`** or the strict-mode test gate will
reject it.

### Identity and auth

- Cordware interprets identity (segment 21C): `cordware/identity.py` parses Azure Easy Auth headers (`X-MS-CLIENT-PRINCIPAL` and friends), injects the fake user when `ALLOW_FAKE_AUTH=true`, and decides the platform super-admin. `app/auth/identity.py` re-exports it under RRW's names (`AuthenticatedUser`, `get_current_user`). The host refuses to start with fake auth on outside `APP_ENV=local`.
- `get_current_user` (re-exported by `app/auth/identity.py`) and `get_or_create_user` (in `app/web/deps.py`, which ensures the auth principal has a row in `users`) are the dependencies routes use, not the headers directly.
- **Operator authorization** goes through `require_session_operator` (in `deps.py`), which combines `get_or_create_user` with a per-session permission check from `app/services/permissions.py`.
- **Participant authorization** goes through `require_reviewee_with_current_grant` (19F) or `require_observer_in_session` (W3) for the reviewee `/me/sessions/{id}/results` and observer `/me/sessions/{id}/collation` surfaces. Both match the signed-in user's email (case-insensitive) against the session's roster + gate on `Reviewee.status` / `Observer.status` being `"active"`; the reviewee gate does that through `require_reviewee_in_session` (W2), then 404s unless a visibility grant currently resolves (`visibility_policies.reviewee_has_current_grant`). Reviewees with non-email identifiers (anonymous IDs for analysis-only sessions) fail the reachability check — flagged on the Validate page by the `reviewees.unreachable_for_results` soft warning (W8).

### Templating conventions

- Templates extend `app/web/templates/base.html`. The base owns inline CSS for the entire app (no separate stylesheet, no JS build step beyond targeted progressive-enhancement scripts inline in templates). When adding new visual primitives, add a class to `base.html` rather than inline styles on individual templates.
- **Static assets** live in `app/web/static/`, served by the single `StaticFiles` mount at `/static` in `app/main.py`. It exists for the Guide's screencaps (`app/web/static/guide/`) — the first assets too large to inline — and is deliberately not a general asset pipeline; CSS stays inline in `base.html`. `app/` ships wholesale in the deploy artefact, so anything added here is shipped: `tests/integration/test_guide_screencaps.py` fails on a referenced-but-missing file *and* on a committed-but-unreferenced one.
- The canonical `.btn` roles and the `.page-grid` / `.bottom-grid` layout patterns live in `spec/ui_elements.md` — buttons in §6, layout primitives in §10. Refer to those roles when editing UI; see also `spec/operator_ui_concept.md` for page-level chrome.
- Operator pages render breadcrumbs via `app/web/breadcrumbs.py` helpers (`operator_root`, `operator_session_child`). Don't hand-roll breadcrumb HTML — call these.
- **Never write a root-path URL.** RRW is served under a prefix (`/reviewrobin`, segments 21B and 21D), so an app path stays app-relative until it is emitted, and it is emitted through `app/web/urls.py`:
  - templates write `url('/…')`, and `{{ url('/…') | tojson }}` in a script;
  - templates compare the current page with `here()` / `is_here()`;
  - routes return `urls.redirect(request, …)`;
  - cookies take `path=urls.cookie_path(request, …)`.

  `tests/unit/test_url_leaks.py` fails on a literal that skips these. `tests/integration/test_url_crawl.py` fails on a page that emits one under the mount, and on a new GET route it does not visit.

### Database

- One `database_url` in `app/config.py` (Pydantic settings). Production reads Azure Postgres via `psycopg[binary]`; local dev uses SQLite. The same `alembic env.py` works for both.
- `.github/workflows/ci-postgres.yml` runs the migrations and the suite, less `tests/browser/`, on a real `postgres:16` for every PR in the `rrw` or `full` lane and every push to `main`; a PR touching only `applydesk/` or `utilityapps/` runs `postgres (<lane>)` instead. `CONTRIBUTING.md` says when a merge must wait for it.

## Where to look

- **`spec/README.md`** / **`docs/README.md`** / **`guide/README.md`** — the full, current index of each folder. Start here when the entry below isn't specific enough.
- **`spec/architecture.md`** — domain entities, layering, the per-package module map.
- **`spec/operator_ui_concept.md`** — operator chrome, setup nav, cross-page conventions.
- **`spec/ui_elements.md`** — the canonical `.btn` roles (§6) and layout primitives (§10).
- **`spec/session_home.md`** / **`spec/sessions_overview.md`** — Session Home and the lobby.
- **`spec/setup_pages.md`** — the six Setup pages: shared body shape, column orders.
- **`spec/assignments.md`** — assignment engine + the Assignments page.
- **`spec/instruments.md`** — Instrument entity + the per-session Instruments page.
- **`spec/settings_inventory.md`** — every persisted setting, plus browser-local UI state.
- **`spec/visibility_policy.md`** — the 3 × 2 audience × phase grid and `resolve_mode`.
- **`spec/participant_model.md`** — reviewee `/results` + observer `/collation` contracts.
- **`spec/audience_and_identity_model.md`** — audience taxonomy and auth posture.
- **`spec/lifecycle.md`** — the five-state session machine and its transitions.
- **`guide/todo_master.md`** — open work only: queued segments, stubs, sequencing. A segment's close deletes its entries.
- **`guide/segment_*.md`** — current and upcoming segment plans; shipped ones in `guide/archive/`.
- **`guide/codebase_assessment_*.md`** — latest code-vs-spec snapshot, with its `guide/findings_<date>_assessment.md` register: the checklist fixes strike off, one row per defect or drift, filed with every snapshot (standard practice).
- **`guide/deferred_consolidated.md`** — everything scoped but not scheduled.
- **`CONTRIBUTING.md`** — what gates a merge here (the merge policy, and why it is not branch protection).
- **`docs/unenforced_conventions.md`** — the conventions deliberately left as guidance rather than a check, each with its reason, plus the queue of ones that could be derived now.
- **`constitution.md`** — the six rules every change is held to (plan in / spec out; gates derived only from what the repository states; maker ≠ checker; human verifier, no autonomous loop; reasoning travels with the change; retire rather than mechanise badly). Derived from `rrw_sdd_in_practice.md` §6.
- **`docs/security_posture.md`** / **`docs/database.md`** — deeper dives on those subsystems.
- **`docs/local_setup.md`** / **`docs/deployment.md`** — developer setup, and what RRW needs from the host that serves it.

## Where work runs

- The author runs the app locally (`uvicorn` with fake auth, per
  `docs/local_setup.md`) and checks changes in a browser at
  `http://127.0.0.1:8000/reviewrobin/`. The agent's container is the gate
  before a push.
- **While building, run what the change reaches.** Between edits, run the
  test files named for the module you changed
  (`tests/integration/test_<area>.py`, `tests/unit/test_<area>.py`), plus
  `pytest tests/unit` when prose or a template changed. For a template
  change, `tests/integration/test_inline_scripts_parse.py` and
  `tests/integration/test_url_crawl.py` also apply; the lane run covers
  them.
- **Before every push, the lane's tests run once and pass**, with
  `pytest -n auto` over the targets this prints on stdout (the lane goes
  to stderr):

  ```bash
  git diff --name-only --no-renames origin/main...HEAD | python3 tools/ci_lanes.py --event pull_request --tests
  ```

  One package (`app/`, `alembic/` and `tests/` are RRW's) runs its own
  lane; the host (`cordware/`), anything shared, or two packages at once
  is `full`. CI runs the same lanes; `CONTRIBUTING.md` lists the jobs.
- **`ruff check .`, `ruff format --check .` and `pyright` must pass too**,
  with `.venv` active: without it pyright reports every import missing.
- **Read the skip list, not just the exit code.** Without `node`,
  `tests/integration/test_inline_scripts_parse.py` skips silently. Without
  a Chromium build, `tests/browser/` and every `*_browser.py` in a
  package's `tests/` skip (`tests/unit/test_browser_gated_names.py` holds
  that naming). CI sets `RRW_REQUIRE_BROWSER=1`, so a missing browser
  fails there.
- **A green `ruff` is not evidence.** Only `pytest` runs the gates that
  read prose and templates: `tests/unit/test_doc_references.py` (the
  twins, backticked repo paths, `§N` pointers, cited test ids),
  `tests/unit/test_doc_conventions.py`, `tests/unit/test_guide_indexes.py`
  (a README row per `guide/` document), `tests/unit/test_index_currency.py`
  (no queued-work pointer to an archived plan; a `Blast radius` section
  states the commit or date of its numbers),
  `tests/unit/test_generated_tools_are_current.py` and
  `tests/unit/test_contrast_audit.py`.
- **Deleting a file can fail a doc gate in the rung that deletes it**: a
  backticked path to it in live prose dangles at once, so plan that edit
  into the same rung. Deleting a whole routing module trips
  `tests/unit/test_spec_coverage.py` (a package's,
  `tests/unit/test_package_spec_coverage.py`) the same way.
- **If the suite could not run at all, say so in the PR body** and name
  what did.
- **The install belongs in whatever step has network**: `pip install -e
  .[dev]`, not `requirements.txt`, which is the Azure deploy manifest and
  has no `pytest`. In a web session `.claude/hooks/session-start.sh` has
  already built `.venv/` and put it on PATH.
- **Don't stamp commits with `Instruction-Received`** unless a pace figure
  is being re-taken; then put it on the slice's first commit, in the final
  trailer block (`rrw_sdd_in_practice.md` §6.4, `tools/README.md`).
- **`diff-reviewer` reads once per closing unit**: a segment with no items,
  or each item of one whose items close independently. The reasons are in
  `rrw_sdd_in_practice.md` §6.4.
  - **Prose-only slices take no read** (nothing under `app/`, `tests/` or
    `alembic/`).
  - **Code slices inside a ladder** share one read at the unit's last build
    rung, before it is marked ready for review, on the cumulative diff:
    `git diff <main SHA before the unit's rung 1 merged>..HEAD`. Record that
    SHA in the rung-1 PR body, and act on the findings in the last rung's
    PR. Past about 1,500 changed lines, read at a rung boundary and start a
    new base. A later rung that reopens `app/` or `tests/` takes its own
    read.
  - **A rung that only adjusts layout or copy** after the author's browser
    check takes no read; one that changes logic or tests counts toward the
    unit's.
  - **A code slice outside any ladder** (a one-off fix, a CI repair, a
    scaffold) takes a read on its own diff before it is marked ready.
  - **At each close**, the unit's `Status` records how many reads it took
    and what they found.
- **`spec-writer` runs at the close** (`segment-plan`, "Closing a segment"
  step 3), and earlier only when the slice touches `spec/` or a path its
  plan's `Doc impact` names. Outside a close it reports divergence and does
  not re-align the spec. A package's plan (`<pkg>/guide/`) closes the same
  way, into `<pkg>/spec/`.
- **Pushing early is fine; the readers come before ready, not before
  push.** An unpushed commit in an ephemeral container can be lost. The
  test, lint and type gates are owed on every push.
- **The agent runs the browser checklist first** (the `browser-check`
  skill): once per closing unit that changes what a person sees, after its
  last build rung, headless and on a throwaway local copy
  (`tools/browser_check.py`). It hands over the review sheet, what differed
  and what needs a person, and ticks no register row. The skill says how
  much is checked for each kind of unit.
- **The author reads the sheet before the unit closes; walking the list is
  their choice** (ruled 2027-01-02). Still done by hand: anything on Azure, a new page or flow
  once, and any step the sheet could not show. Name those when handing over.
- End-to-end verification is the author's: layout, in-browser behavior and
  redirects from the sheet or locally; real Easy Auth, deployed
  configuration and the network on Azure. When a change touches UI or
  anything the suite can't exercise, say so in the PR description rather
  than claiming it was verified, and in the same PR add the check to
  `guide/things_to_check_in_browser.md` (a package's, in `<pkg>/guide/`).
- If dependencies or tooling change, update `README.md`.
