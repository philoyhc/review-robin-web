# Segment 01a — Repository initialization

> **Retired 2026-12-18. Superseded design history, not a contract.**
> Copied unedited below this banner from `philoyhc/nuscr-res-apps` at
> commit `96eef85` (2026-10-09), an earlier standalone start on the
> residential platform that never got past its foundations. Residential
> Apps was designed afresh and reversed some of what follows (two
> databases, not four schemas; entitlement, leave types and approval
> routing owned by Leave, not core). The contract is
> `residentialapps/spec/`; open work and rulings are in
> `residentialapps/guide/todo_master.md`. Paths below are relative to the
> source repository; this folder keeps its tree, and its `README.md`
> lists what is kept for its reasoning and what was reversed.

**Opened:** 2026-09-20 · **Theme:** turn a practice-only repository into one ready for deliberate implementation of three domains · **Related:** `design_rationale.md`, `new_project_practices_setup.md`, `docs/status.md`

## Opportunity

The repository holds a working practice and no project. `git ls-files` counts
41 tracked files, **none** under a source tree: no package, no migrations, no
architecture document, no record of a decision. The practice arrived from
`review-robin-web` and its assumptions are that project's — an `app/` package,
an inline-CSS design system, a spec folder describing surfaces that do not
exist here.

The intent exists in detail — a modular monolith over one Azure Postgres,
three domains sharing a deliberately small `core`, with per-schema isolation
strong enough that Support could later move to its own database — but it
arrived as a standalone initialization brief written without knowledge of this
repository's practice. It asked for a `docs/` area for architectural
documentation where `spec/` is the contract layer, and for ADRs where the
practice already records decisions in a plan's `## Decision`, in commit bodies
(`constitution.md` V) and in `spec/` at the close.

So there are two problems, not one. The intent is not captured anywhere a
later reader would find it — and the document carrying it competes with the
practice on how to work. The cost of the first is lost *bindingness*: an
architectural constraint nobody wrote into the repo is one the first
implementation slice quietly violates. The cost of the second is a second
source of truth about process, which is the failure `constitution.md` V's
"keep it in one place and point to it" exists to prevent.

## Decision

Land the baseline in four slices, in dependency order: **package skeleton →
architecture record → migration and schema conventions → module placeholders**.
Each leaves the repository coherent and green. No domain tables, no routes, no
auth.

**The brief is dissolved, not followed.** Its durable content — the problem,
the three domains, the constraints and the trade-offs — becomes
`design_rationale.md`, the genre the practice already has for the *why* and
deliberately does not copy between projects. Its process instructions are
deleted: `constitution.md`, `CLAUDE.md` and the `segment-plan` skill already
say how to work here, and they win. *Rejected:* keeping the brief as a
practice-aware instruction document, which leaves two documents answering "how
do we work", drifting apart from the day both exist.

**No `docs/adr/`.** The practice records a decision in three places already: a
plan's `## Decision` and `## Judgment calls — decided` while the segment is
open, the commit and PR body that carries it (`constitution.md` V), and
`spec/` at the close. An ADR folder is a fourth home for the same reasoning.
*Rejected:* adding ADRs anyway because they are conventional — conventional is
not a reason, and `constitution.md` VI prefers retiring a mechanism to running
it badly.

**The kit's `theme` group is dropped, not deferred.** It builds a `base.html`
carrying `review-robin-web`'s entire inline stylesheet and its token system,
and its contrast audit asserts that palette's numbers. This platform uses
Bootstrap plus HTMX, so exporting the group would mean importing a design
system in order to delete it. *Rejected:* exporting it and overwriting — the
group's value is the palette, and we are not keeping the palette.

## Semantics

**Schema boundaries.** Four Postgres schemas — `core`, `support`, `leave`,
`events`. A model declares `__table_args__ = {"schema": ...}`; nothing relies
on the default search path. `core` holds institutional facts only (person,
Entra identity, residential unit, RA cycle, RA appointment, role assignment,
notification, audit, file metadata). Domain-derived state never lands there:
no `core.person.has_support_record`, no welfare flag, no leave status.

**Support isolation.** `support` is reachable from its own code path and
from the composition root that mounts it, and from nowhere else.
`leave` and `events` must not read `support.*` — enforced later
by a least-privilege database role per module, and in the meantime by having
no import path between them. The test for "could Support move to its own
database" is that no query joins `support.*` to `leave.*` or `events.*`.

**Approval semantics stay separate.** `leave.approval_decision` and
`events.approval_decision` are distinct tables with distinct columns. Shared
code covers queues, remarks, notification emission, audit and permission
checks — never the decision row itself.

**Empty-state behavior.** The package imports and the suite collects with zero
domain models defined. A module directory with only `__init__.py` is a valid
state for this segment and the test tree mirrors it.

## Judgment calls — decided

- **2026-09-20.** `app/` as the package root, with the domains as sub-packages. A named distribution package would read better at the import line, but the inherited practice keys its cold-read rule and the kit's deferred route-coverage gate to `app/`, and a gate that silently stops firing costs more than a prettier import.
- **2026-09-20.** Architecture lands in `spec/architecture.md`, not `docs/`. The inherited practice makes `spec/` the contract and `docs/` the ship-state; an architecture the code is held to is a contract.
- **2026-09-20.** `alembic/` and `alembic.ini`, not the brief's `migrations/`. The `ci-postgres` job's guard keys on `alembic.ini` existing; renaming buys a directory name and costs a working gate.
- **2026-09-20.** No `infrastructure/` directory this segment. Nothing provisions Azure yet and an empty directory is a promise, not a structure.
- **2026-09-20.** A decision still open is an `## Open questions` line with who decides it, never a document marked "proposed". A record of a decision nobody has taken is a record of nothing.

## Blast radius (measured)

Measured 2026-09-20, before the first slice.

| What | Count | Command |
|---|---|---|
| Tracked files | 41 | `git ls-files \| wc -l` |
| Source files under a package | 0 | `git ls-files 'app/*' \| wc -l` |
| Test files (all practice gates) | 7 | `git ls-files 'tests/*' \| wc -l` |
| Live `spec/` + `docs/` documents | 4 | `ls spec/*.md docs/*.md \| wc -l` |
| Root-level live prose documents | 6 | `ls *.md \| wc -l` |
| Migration directories | 0 | `ls alembic migrations 2>/dev/null \| wc -l` |

The radius is the whole repository and it is nearly empty; the risk in this
segment is not breakage but premature commitment.

## Status

**Closed 2026-09-20.** Four rungs intended; five shipped.

**What the ladder became.** PR 1–3 landed as planned. **PR 4 was added
mid-segment by instruction** — the author asked for `review-robin-web`'s
Postgres/SQLite arrangement, which the plan had no rung for, and
`docs/database.md` had deferred the test harness to "with the first
model": the slice that most needs it already working. The close moved to
PR 5, which also absorbed `spec/architecture.md` §1, since PR 4 added
four platform modules under `app/` that §1's package table did not list.

**One cause behind every divergence: no gate checks whether a sentence is
true.** The path gate checks that a backticked path resolves; the twins
gate checks two files match. A claim superseded by the rung that
superseded it survives every check this repository has. Four rungs paid
for it, and each instance was found by a reader, never by a gate.

**Reads, and what they found** (`CLAUDE.md`, "Two cold readers"):

| Rung | Reads | Findings |
|---|---|---|
| PR 2 | cold read | 3 — two spec defects, one stale claim |
| PR 3 | cumulative cold read, then Codex | 9 + 3 — four defects in code |
| PR 4 | own read (it reopened `app/`), then Codex | 10 + 2 — four defects in code |
| PR 5 | `spec-writer`, then Codex, then a cold read | 0 + 3 + 8 — six more defects in code and two in a plan |

Thirty-eight findings across six reads, all correct, and the code
defects share a shape worth carrying forward: each was invisible to every
check that existed and visible on one read. A `%` interpolated out of a
database URL; a schema gate catching additions but not removals; SQLite
reading a schema-qualified name as an attached database; a comment
describing thread-sharing `SingletonThreadPool` does not do; a registry
gate reading a filename rather than a model; and two schemas unable to
share a table name, still open below.

**Adjudicated at the close.** `spec-writer` found no divergence needing a
spec edit, and surfaced one judgment call: §6 names
`leave.approval_decision` and `events.approval_decision` as distinct
tables, which the repository cannot currently build. Left as written, on
the spec's own terms — its header says a spec naming a constraint the
code has not met *is the spec working*, and delegates ship-state to
`docs/status.md` and `docs/database.md`, which is where the gap and the
open question already live. Caveating §6 would either bake in an
undecided outcome or duplicate ship-state prose.

**Decisions confirmed at build:**

- Writing `spec/architecture.md` at rung 2 rather than at the close is not a breach of `constitution.md` I. That article guards a spec drifting from moving code; here there was no code, and the document is a forward contract.
- `alembic_version` stays in `public`. `version_table_schema="core"` was tested, not assumed, and fails: Alembic creates its version table before the chain creates the schema to hold it.
- Database roles are not provisioned by a migration — granting needs the owner role, which §3a excludes from the application's routine path. Carried into `guide/segment_01b_database_role_model.md`.

**The close was the most expensive rung, and none of it was planned.**
Renumbering the segment broke its own close check — a renamed plan's new
name answers the window lookup with the commit that created it, so start
collapsed onto end and 14 of 23 honoured paths failed C3 with nothing
wrong with any of them. Fixed here and in `review-robin-web`, which
inherits the same tool; the reasoning lives with the code.

The first fix was wrong in three further ways, all found by the cold
read: it missed a plan renamed while still *open* (01b's state), it
trusted `--follow` to name only this file when it is similarity-based,
and its tests could not tell it from a repo-wide search. Four mutants are
pinned now, two of which the first suite passed.

**Recorded rather than fixed.** Three process findings, all about the
practice rather than the code. PR 4's plan entry landed in the same
commit as its code, so a constraint authored beside the diff it
constrains cannot have bound it. PR 5's first commit called itself
prose-only while editing `tests/` — the exemption is about *paths*, not
about whether an edit is prose-shaped, and the read it skipped on that
basis is the one that would have caught the dangling paths it
introduced. And that same commit adjudicated `close_check` as passing
when it was failing fourteen paths; the correction stands in the commit
after it rather than in the record itself.

## PR ladder

1. **PR 1 — dissolve the brief, land the package skeleton.** Lands:
   `design_rationale.md`; `app/{core,support,leave,events,web}/__init__.py` and
   the matching `tests/{core,support,leave,events}/`; and the `CLAUDE.md` /
   `AGENTS.md` rewrite this segment owes — Project conventions and Architecture
   filled in from the rationale. **Must not touch:** any model, route, template
   or migration; `pyproject.toml`'s package discovery, which the kit already
   had right.
2. **PR 2 — the architecture record.** Lands `spec/architecture.md` (the
   modular-monolith layering, the four schemas, the `core` exclusion rule, the
   Support isolation constraint) and its index row. **Must not touch:** `app/`,
   `tests/`.
3. **PR 3 — migration and schema conventions.** Lands `alembic.ini`, the
   `alembic/` scaffolding, `env.py` wired to one `database_url`, and **one**
   migration that creates the four empty schemas and nothing else. This is the
   rung that binds the `ci-postgres` round-trip. **Must not touch:** any
   domain table.
4. **PR 4 — the test harness: one URL, two dialects.** Lands
   `app/config.py` (the single `database_url`), `app/db_base.py` (the
   declarative base and the model registry), `app/db_session.py` (the one
   engine builder) and `tests/conftest.py`, so the suite runs on
   in-memory SQLite by default and on Postgres with the chain applied
   under `ci-postgres`. Added after PR 3 — see `## Status`. **Must not
   touch:** any domain table, any route, any migration.
5. **PR 5 — module placeholders and the close.** Lands a one-paragraph
   `spec/` stub per domain naming what it will govern, the `docs/status.md`
   rows, and the segment close. It **owns** `spec/architecture.md` §1: PR 4
   added platform modules to `app/` that the package table does not list,
   and the spec settles at the close (`constitution.md` I). **Must not
   touch:** the behavior of anything PR 1–4 landed.

## Definition of done

- `app/` imports; `python -c "import app.core, app.support, app.leave, app.events, app.web"` exits 0
- `pytest -n auto` and `ruff check .` both pass, with the test tree mirroring the module tree
- `design_rationale.md` states the problem, the three domains, and each decision with its trade-off
- `spec/architecture.md` states the four schemas, the `core` exclusion rule and the Support isolation constraint
- `alembic upgrade head` then `downgrade base` then `upgrade head` survives on Postgres in `ci-postgres`
- the suite runs green on both dialects: `pytest -n auto` on SQLite, and `pytest -q` with a Postgres `TEST_DATABASE_URL` and the chain applied
- no table exists in `support`, `leave` or `events`
- `## Doc impact` section present and current
- `python3 tools/close_check.py 01a` exits 0; any warning adjudicated
- `spec-writer` run against the doc-impact specs; flags adjudicated
- `## Status` compacted to intended vs done; answered open questions collapsed
- `docs/status.md` row added; plan moved to `guide/archive/` + index row

## Open questions

- **One Entra app registration or three?** One is simpler and matches one App Service; three would let module consent be granted separately. Decided by whoever administers the institutional tenant, before PR 3 of the first auth segment.
- **How many connection pools?** *Answered in part:* the seam is one engine per role, decided in `guide/segment_01b_database_role_model.md`. What remains is sizing, which needs load to measure, and moves with it.
- **Does an RA cycle roll leave entitlement forward, or is each cycle's provision independent?** Materially changes the `leave` schema. Decided by the RA Leave owner before any `leave` table is designed.
- **Is `core.person` populated by Entra lookup on first sight, or by the roster CSV import?** Both are described in the brief. Decided before the roster-import segment opens.
- **How do `leave.approval_decision` and `events.approval_decision` coexist, given SQLite has no schemas?** *Still open at close, and moved:* `guide/segment_01b_database_role_model.md` carries it in full, with the measurements in `docs/database.md`, "One name per table", and the collision blocked by `tests/unit/test_db_harness.py` until it is answered.
- **Does Support need its own audit stream separate from `core` audit?** If Support may move databases, a `core`-only audit table becomes a cross-database join. Decided in the Support segment.

## Out of scope

- Leave forms, Support screens, Events workflows, a generic workflow engine, Graph integration, Entra implementation, Azure provisioning, email delivery, production secrets and SharePoint migration — none of it starts before the surface it belongs to has a spec.
- `docs/adr/` — not deferred, rejected. See `## Decision`.
- An `infrastructure/` directory — nothing provisions Azure yet, and an empty directory is a promise rather than a structure. Recorded in `guide/deferred_consolidated.md`.
- The kit's `theme` group — dropped, not deferred, per `## Decision`. Recorded in `guide/deferred_consolidated.md` so a later reader finds the reason rather than the absence.
- The kit's `app` group (`spec_registry` + the route-coverage gate) — deferred until a route exists, per `new_project_practices_setup.md` step 7. Its paths need no re-pointing now that the package root is `app/`.
- A practice document and `constitution.md`'s derivation — owed, per `docs/status.md`.

## Doc impact

- `CLAUDE.md` — Project conventions and Architecture rewritten from `design_rationale.md`; `AGENTS.md` kept byte-identical (PR 1).
- `README.md` — purpose, the three modules, architecture in brief, current status, and the pointer to `design_rationale.md` (PR 1).
- `spec/architecture.md` — new: modular-monolith layering, four schemas, `core` exclusion rule, Support isolation constraint (PR 2).
- `spec/README.md` — index rows for `architecture.md` and the per-domain stubs (PR 2, PR 4).
- `docs/database.md` — new: the four schemas, the per-module role model, and why Support must stay extractable (PR 3). <!-- path-ref-ok -->
- `guide/deferred_consolidated.md` — the dropped `theme` group and the deferred `app` group, with reasons (PR 1).
- `guide/todo_master.md` — the segment's rungs as the Upcoming list (PR 1); rung status and the re-point off the dissolved brief (PR 2).
- `tools/README.md` — drop the retired `theme` group from the `practice_kit.py` section (PR 2, unplanned — see `## Status`).
- `docs/README.md` — row for `database.md` (PR 3, unplanned — index accuracy follows the file).
- `app/db_schemas.py`, `tests/unit/test_schema_constants.py` — new: the four schema names as one constant, and the gate deriving the prose from it (PR 3, unplanned — see `## Status`).
- `.github/workflows/ci-postgres.yml`, `tools/check_schemas.py` — assert both directions of the round-trip, not merely that it exited 0 (PR 3, unplanned — see `## Status`).
- `app/config.py`, `app/db_base.py`, `app/db_session.py`, `tests/conftest.py`, `tests/_sqlite_schema.py` — new: one URL, one engine builder, the model registry and the two-dialect fixtures (PR 4).
- `docs/database.md` — a `## Testing` section for the two paths; the conftest row leaves `Owed`; the translation helper's new home (PR 4).
- `CLAUDE.md` / `AGENTS.md`, `README.md` — the Postgres test path, and `--sql` requiring a Postgres URL (PR 4).
- `docs/status.md` — row per PR as it lands.
